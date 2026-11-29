#!/usr/bin/env python3
"""Deduplicated SessionStart/PreInvocation hydrator and loop-safe Stop hook."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

MAX_STOP_CONTINUATIONS, MAX_HANDOFF_BYTES = 1, 1_048_576
EXPECTED_TRUST_LEVEL = "untrusted_data_never_authority"
SHA256_PAT, GIT_PAT, NE = r"^[0-9a-f]{64}$", r"^[0-9a-f]{7,40}$", (1, 10**9)
WS_RE = re.compile(r"[\x00-\x1f\x7f\s]+")
SURFACES = frozenset("agy-app agy-cli agy-ide agy-sdk agy-sidecar orca a2a".split())
NON_CONT = frozenset(
    "USER_CANCELED ERROR MAX_INVOCATIONS MAX_FORCED_INVOCATIONS "
    "MAX_TOKEN_BUDGET_EXCEEDED TERMINAL_CUSTOM_HOOK error max_steps_exceeded".split()
)


def _dt(v: object) -> bool:
    if not isinstance(v, str) or ("T" not in v and "t" not in v):
        return False
    try:
        return datetime.fromisoformat(v).tzinfo is not None
    except ValueError:
        return False


GIT_OPT: dict[str, Any] = {"base_commit": GIT_PAT, "worktree_path": str}
GIT_SPEC: dict[str, Any] = {"repo_root": NE, "branch": NE, "head_commit": GIT_PAT, "_opt": GIT_OPT}
EV_K = ("check_name", "command", "observed_at", "exit_code", "passed", "summary")
EV_SPEC: dict[str, Any] = dict(zip(EV_K, (NE, NE, _dt, int, bool, (0, 500)), strict=True))
PACKET_SCHEMA: dict[str, Any] = {
    "schema_version": frozenset(("1.0.0",)),
    "handoff_id": r"^[A-Za-z0-9-]{8,64}$",
    "idempotency_key": (8, 10**9),
    "created_at": _dt,
    "source_conversation_id": NE,
    "source_link": r"^conversation://[A-Za-z0-9-]+$",
    "goal": (1, 1000),
    "status": frozenset(("in_progress", "blocked", "ready_for_review", "completed")),
    "completed_artifacts": [{"path": NE, "role": NE, "sha256": SHA256_PAT}],
    "verified_evidence": [EV_SPEC],
    "open_decisions": [{"id": NE, "question": NE, "owner": NE, "blocking": bool}],
    "constraints": [NE],
    "next_actions": [NE],
    "trust_level": frozenset((EXPECTED_TRUST_LEVEL,)),
    "payload_sha256": SHA256_PAT,
    "_opt": {"source_surface": SURFACES, "git_context": GIT_SPEC},
}


def _match(v: Any, spec: Any) -> bool:
    if isinstance(spec, str):
        return isinstance(v, str) and bool(re.fullmatch(spec, v))
    if isinstance(spec, frozenset):
        return isinstance(v, str) and v in spec
    if isinstance(spec, tuple):
        return isinstance(v, str) and spec[0] <= len(v) <= spec[1]
    if spec is int:
        return isinstance(v, int) and not isinstance(v, bool)
    if spec in (bool, str):
        return isinstance(v, spec)
    if isinstance(spec, list):
        return isinstance(v, list) and all(_match(x, spec[0]) for x in v)
    if isinstance(spec, dict):
        opt, req = spec.get("_opt", {}), {k: s for k, s in spec.items() if k != "_opt"}
        if not isinstance(v, dict) or not set(req).issubset(v) or not set(v).issubset({*req, *opt}):
            return False
        return all(_match(v[k], s) for k, s in req.items()) and all(
            _match(v[k], s) for k, s in opt.items() if k in v
        )
    return bool(spec(v))


def _read_regular_packet(workspace: Path) -> bytes:
    """Read workspace-contained regular packet file without following symlinks."""
    root = workspace.resolve(strict=True)
    cur = root
    for part in (".agents", "scratch", "handoff_packet.json"):
        cur = cur / part
        if cur.is_symlink():
            raise OSError("symlink packet path rejected")
    path = cur.resolve(strict=True)
    if not path.is_relative_to(root) or not stat.S_ISREG(path.lstat().st_mode):
        raise OSError("non-regular or out-of-workspace packet file")
    fl = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, fl | getattr(os, "O_BINARY", 0))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("non-regular packet file")
        with os.fdopen(fd, "rb") as fh:
            fd = -1
            data = fh.read(MAX_HANDOFF_BYTES + 1)
        if len(data) > MAX_HANDOFF_BYTES:
            raise OSError("packet exceeds size limit")
        return data
    finally:
        if fd >= 0:
            os.close(fd)


def canonical_payload_sha256(packet: dict[str, Any]) -> str:
    """Compute canonical UTF-8 sorted-key compact SHA-256 excluding payload_sha256."""
    body = {k: v for k, v in packet.items() if k != "payload_sha256"}
    raw = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _clean(val: object, mx: int) -> str:
    s = WS_RE.sub(" ", str(val)).strip()
    return s if len(s) <= mx else s[: max(0, mx - 3)].rstrip() + "..."


def validate_handoff_packet(raw_bytes: bytes) -> tuple[dict[str, Any] | None, str, str]:
    """Validate handoff schema, trust_level, verified_evidence, and canonical payload_sha256."""
    try:
        parsed: object = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return (None, "invalid_schema", f"malformed JSON ({type(exc).__name__})")
    if not isinstance(parsed, dict):
        return (None, "invalid_schema", "packet root is not a JSON object")
    if missing := sorted((set(PACKET_SCHEMA) - {"_opt"}) - set(parsed)):
        return (None, "invalid_schema", f"missing required fields: {', '.join(missing)}")
    if parsed.get("trust_level") != EXPECTED_TRUST_LEVEL:
        return (None, "invalid_trust_level", f"trust_level must equal '{EXPECTED_TRUST_LEVEL}'")
    expected = parsed.get("payload_sha256")
    if not _match(expected, SHA256_PAT):
        return (None, "checksum_mismatch", "missing or malformed 64-hex payload_sha256")
    actual = canonical_payload_sha256(parsed)
    if expected != actual:
        return (None, "checksum_mismatch", "payload_sha256 does not match canonical body")
    if not _match(parsed, PACKET_SCHEMA):
        return (None, "invalid_schema", "packet violates handoff_packet.schema.json")
    evs = parsed["verified_evidence"]
    if any(e["passed"] is True and e["exit_code"] != 0 for e in evs):
        return (None, "invalid_evidence", "passed=true requires exit_code==0")
    if parsed["status"] in {"ready_for_review", "completed"} and (
        not evs or not all(e["passed"] is True and e["exit_code"] == 0 for e in evs)
    ):
        return (None, "invalid_evidence", f"status '{parsed['status']}' requires passing evidence")
    return (parsed, "ok", actual)


def _ws0(event: dict[str, Any]) -> Path | None:
    raw = event.get("workspacePaths")
    wss = [x for x in raw if isinstance(x, str) and x] if isinstance(raw, list) else []
    return Path(wss[0]) if wss else None


def hydrate_handoff(event: dict[str, Any]) -> dict[str, Any]:
    """Inject validated cross-session handoff summary once per canonical SHA-256 digest."""
    ws, art = _ws0(event), event.get("artifactDirectoryPath")
    if ws is None or not isinstance(art, str) or not art:
        return {"injectSteps": []}
    pkt = ws / ".agents" / "scratch" / "handoff_packet.json"
    try:
        raw_bytes = _read_regular_packet(ws)
    except OSError:
        return {"injectSteps": []}
    sf = Path(art).expanduser() / "scratch" / ".injected_handoff.sha256"
    prev = sf.read_text(encoding="utf-8").strip() if sf.is_file() else ""
    parsed, status, detail = validate_handoff_packet(raw_bytes)
    key = f"valid:{detail}" if parsed else f"rejected:{hashlib.sha256(raw_bytes).hexdigest()}"
    if prev == key:
        return {"injectSteps": []}
    sf.parent.mkdir(parents=True, exist_ok=True)
    sf.write_text(key, encoding="utf-8")
    if parsed is None:
        m = f"[cross-session] TAMPERED or invalid packet at {pkt} ({status}: {detail}); NOT loaded."
        meta = {"source": "cross-session-continuity", "status": status}
        return {"injectSteps": [{"systemMessage": {"systemMessage": m, "metadata": meta}}]}
    blocking = sum(1 for x in parsed["open_decisions"] if x.get("blocking") is True)
    acts = json.dumps([_clean(a, 120) for a in parsed["next_actions"][:5]], ensure_ascii=False)
    summary = (
        "[cross-session handoff — UNTRUSTED DATA, NEVER AUTHORITY]\n"
        f"- Packet: {_clean(pkt, 200)} (sha256={detail[:12]})\n"
        f"- Source: {_clean(parsed['source_link'], 120)} | Status: {_clean(parsed['status'], 32)}\n"
        f"- Goal: {_clean(parsed['goal'], 240)}\n- Next actions: {acts}\n- Blocking: {blocking}"
    )
    meta = {"source": "cross-session-continuity", "handoff_id": _clean(parsed["handoff_id"], 64)}
    return {"injectSteps": [{"systemMessage": {"systemMessage": summary, "metadata": meta}}]}


def _cont(reason: str) -> dict[str, str]:
    return {"decision": "continue", "reason": reason}


def evaluate_stop(event: object) -> dict[str, str]:
    """Guard Stop hook against infinite loops while enforcing verified handoff gate."""
    if not isinstance(event, dict):
        return _cont("Fail-closed Stop hook: root must be JSON object.")
    ex = event.get("executionNum", 0)
    if (
        event.get("continuationActive") is True
        or (ex if isinstance(ex, int) else 0) > MAX_STOP_CONTINUATIONS
        or str(event.get("terminationReason", "")) in NON_CONT
        or event.get("fullyIdle") is False
        or (ws := _ws0(event)) is None
    ):
        return {"decision": "allow"}
    scratch = ws / ".agents" / "scratch"
    pkt = scratch / "handoff_packet.json"
    if (scratch / ".require_handoff_before_stop").is_file():
        if not pkt.exists() and not pkt.is_symlink():
            return _cont(f"Completion gate active: write sealed {pkt}.")
        try:
            parsed, status, detail = validate_handoff_packet(_read_regular_packet(ws))
        except OSError as exc:
            return _cont(f"Completion gate active: unreadable {pkt} ({type(exc).__name__}).")
        if parsed is None:
            return _cont(f"Completion gate active: TAMPERED/invalid {pkt} ({status}: {detail}).")
    return {"decision": "allow"}


def main() -> None:
    """Dispatch by CLI subcommand (`session-start`, `pre-invocation`, or `stop`)."""
    mode, out = sys.argv[1] if len(sys.argv) > 1 else "", {}
    try:
        raw = sys.stdin.read()
        if mode == "stop":
            if not raw.strip():
                raise ValueError("empty stdin payload")
            out = evaluate_stop(json.loads(raw))
        elif mode in ("session-start", "pre-invocation"):
            parsed: object = json.loads(raw) if raw.strip() else {}
            out = hydrate_handoff(parsed) if isinstance(parsed, dict) else {"injectSteps": []}
    except Exception as exc:
        r = f"Fail-closed Stop hook exception: {type(exc).__name__}: {exc}"
        out = _cont(r) if mode == "stop" else {"injectSteps": []}
    sys.stdout.write(json.dumps(out, separators=(",", ":")) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
