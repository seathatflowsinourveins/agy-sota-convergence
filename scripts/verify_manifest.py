#!/usr/bin/env python3
"""Stdlib-only 18-gate sealer and verifier for the SOTA Convergence & Compounding Manifest.

Usage:
    python3 scripts/verify_manifest.py --seal
    python3 scripts/verify_manifest.py --verify
    python3 scripts/verify_manifest.py --verify --manifest <path> --schema <path> [--repo-root <dir>]

Zero third-party dependencies (Python 3 stdlib only). Exits 0 on full 18/18 pass,
and 1 on any schema, semantic, ADR MADR-4, ADR SHA-256 parity, clean-install coverage,
saturation proof, repo hygiene/anti-bloat ratchet, upstream registry/map parity,
repo scaffolding/portal integrity, native plugin pack/zero-wrapper contract,
security, sunset, placeholder, or root SHA-256 failure.
"""

from __future__ import annotations

import argparse
import copy
import functools
import hashlib
import importlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST = REPO_ROOT / "manifest" / "compounding_manifest.v2.json"
DEFAULT_SCHEMA = REPO_ROOT / "manifest" / "compounding_manifest.v2.schema.json"

EXPECTED_LAYERS = [f"L{i}" for i in range(11)]
EXPECTED_FLYWHEEL_STAGES = "capture distill deduplicate evaluate_gate promote_escalate consolidate_memory prune_gc_ratchet".split()
EXPECTED_ROUTE_IDS = "conversation_service sidecars_agentapi swarm_board dynamic_workflows subagents lifecycle_hooks remote_ssh_acp orca_heterogeneous a2a_v1".split()
EXPECTED_ADR_BIJECTION = [("ADR-0001", "META"), *((f"ADR-{i + 2:04d}", f"L{i}") for i in range(11))]
REQUIRED_FRONTMATTER_KEYS = "id layer status date decision-makers consulted informed".split()
_MADR4_H = "## Context and Problem Statement|## Decision Drivers|## Considered Options|## Decision Outcome|### Consequences|### Confirmation|## Pros and Cons of the Options|## Clean Upstream Installation & Adapter Boundary|## More Information"
REQUIRED_MADR4_HEADINGS = _MADR4_H.split("|")
ALLOWED_NON_ADR_DOCS_FILES: frozenset[str] = frozenset({"docs/adrs/CATALOG.md"})
_MD_FENCE_OPEN_RE = re.compile(r"^(`{3,}|~{3,})(.*)$")
_MD_ATX_HEADING_RE = re.compile(r"^#{1,6}(?:[ \t]|$)")
_MD_LIST_MARKER_RE = re.compile(r"^(?:[-*+]|([0-9]{1,9})[.)])(?=[ \t]|$)")
_MD_THEMATIC_BREAK_RE = re.compile(r"^(?:(?:-[ \t]*){3,}|(?:\*[ \t]*){3,}|(?:_[ \t]*){3,})$")
_MD_SETEXT_UNDERLINE_RE = re.compile(r"^(?:=+|-+)[ \t]*$")
_MD_RAW_HTML_OPEN_RE = re.compile(r"^<(?:pre|script|style|textarea)(?:[ \t>]|$)", re.I | re.A)
_MD_RAW_HTML_CLOSE_RE = re.compile(r"</(?:pre|script|style|textarea)>", re.ASCII | re.IGNORECASE)
VALID_RULE_TRIGGERS = {"always_on", "glob", "model_decision", "manual"}

AGENTS_MD_MAX_LINES, AGENTS_MD_MAX_CHARS = 45, 1600
SKILL_DESC_MAX_CHARS, RULE_FILE_MAX_BYTES = 1024, 24000

RETIRING_NOV30_RE = re.compile(
    r"(?i)\b(gemini[-_ ]?4[-_ ]?argon(?:[-_ ]?(?:low|medium|high|xhigh))?|"
    r"argon[-_ ]?(?:low|medium|high|xhigh)|(?:gemini[-_ ]pro[-_ ]orchestrator[-_ ]|orchestrator *[(])argon|"
    r"gemini[-_ ]?3[._-]8(?:[-_ ]?flash)?|gpt[-_ ]?oss[-_ ]?120b|"
    r"(?:claude[-_ ]?)?(?:sonnet|opus)[-_ ]?4[._-]6|claude[-_ ]?4[._-]6)(?:\b|_)"
)
CADENCE_LEGACY_MODEL_RE = re.compile(
    r"(?i)^(?:gpt[-_ ]?6[._-]2(?![0-9])|gemini[-_ ]?2[._-]5(?![0-9])|"
    r"(?:claude[-_ ]?)?(?:opus|sonnet|haiku)[-_ ]?4(?![0-9])|claude[-_ ]?4(?![0-9])|"
    r"claude[-_ ]?haiku(?:[-_ ]?5[._-]5)?(?![0-9])|(?:haiku|sol)$)"
)
PLACEHOLDER_RE = re.compile(r"(?i)\b(TBD|TODO|FIXME|XXX|PLACEHOLDER|latest)\b")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
HTTPS_RE = re.compile(
    r"^https://[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*(?::[0-9]{1,5})?(?:[/?#][^\s]*)?$"
)
UPSTREAM_ROW_RE = re.compile(
    r"^\|\s*\*\*(L(?:10|[0-9]))\*\*\s*\|\s*`([a-z0-9_]+)`\s*\|\s*"
    r"\[[^\]]+\]\((https://[^)\s]+)\)\s*\|\s*([^|]+?)\s*\|\s*`([^`]+)`\s*\|\s*([^|]+?)\s*\|$"
)
_SPDX_S = (
    "MIT Apache-2.0 PSF-2.0 GPL-3.0-or-later BSD-2-Clause BSD-3-Clause ISC MPL-2.0 Proprietary"
)
VALID_SPDX_LICENSES: frozenset[str] = frozenset(_SPDX_S.split())
VALID_ADR_IDS = {aid for aid, _ in EXPECTED_ADR_BIJECTION}
RUNTIME_PY_DIRS = ("scripts", "workflows", ".agents/scripts", "plugins/agy-sota-practice/skills")
OWNED_AGENTS_JSON_FILES = tuple(
    ".agents/hooks.json .agents/schemas/handoff_packet.schema.json .agents/templates/permissions.baseline.json .agents/templates/sidecar.scheduled.json .agents/templates/sidecar.relay.json".split()
)
RUNTIME_SLOC_CAPS: tuple[tuple[str, int, str], ...] = (
    (".agents/scripts/pre_tool_fail_closed.py", 220, "thin-adapter hook"),
    (".agents/scripts/cross_session_hooks.py", 220, "thin-adapter hook"),
    ("workflows/sota_convergence_audit.py", 300, "workflow adapter"),
    ("scripts/audit_ecosystem_hygiene.py", 800, "stdlib governance auditor"),
    ("scripts/verify_manifest.py", 2500, "stdlib governance verifier"),
)
ORCA_ALLOWED_TOP_KEYS = frozenset({"setupAgentStartupPolicy", "scripts", "worktree"})
ORCA_ALLOWED_SCRIPT_KEYS: frozenset[str] = frozenset({"setup", "archive"})
ORCA_ALLOWED_WORKTREE_KEYS: frozenset[str] = frozenset({"sharedDirectories"})
ORCA_ALLOWED_STARTUP_POLICIES: frozenset[str] = frozenset({"wait-for-setup", "start-immediately"})
YAML_NON_STRING_LITERALS: frozenset[str] = frozenset("null ~ true false yes no on off".split())
YAML_NUMBER_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d+)?|0x[0-9a-fA-F]+|0o[0-7]+)$")
YAML_BLOCK_SCALAR_RE = re.compile(r"^[|>][+-]?\d*$")
YAML_BAD_LINE_SEP_RE = re.compile(r"[\x0b\x0c\r\x1c-\x1e\x85\u2028\u2029]")
_SECRET_S = ".env auth.json config.json mcp_config.json mcp_oauth_tokens.json .git-credentials .netrc _netrc"
SECRET_BASENAMES: frozenset[str] = frozenset(_SECRET_S.split())
_SCAFFOLD_S = "LICENSE SECURITY.md .gitleaks.toml .gitignore orca.yaml Makefile scripts/check.sh UPSTREAM.md upstream-map.toml zensical.toml docs/adrs/CATALOG.md .github/CODEOWNERS .github/dependabot.yml .github/pull_request_template.md .github/workflows/sota-convergence-gates.yml .github/workflows/sota-docs-pages.yml"
REQUIRED_REPO_SCAFFOLDING_FILES = tuple(_SCAFFOLD_S.split())
WORKFLOW_USES_RE = re.compile(
    r"""^\s*(?:-\s*|\{\s*)?['"]?uses['"]?\s*:\s*['"]?([^\s#,'"}]+)['"]?"""
)
WORKFLOW_SHA_PIN_RE = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")
DOCKER_SHA_PIN_RE = re.compile(r"^docker://[^@\s]+@sha256:[0-9a-f]{64}$")
HARDEN_RUNNER_RE = re.compile(r"step-security/harden-runner@[0-9a-f]{40}\b")
PLUGIN_ROOT_REL = "plugins/agy-sota-practice"
PLUGIN_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_PLUGIN_KEYS_S = "$schema name displayName version description logo suggestedPrompts skills disabled author homepage repository license keywords extensions"
PLUGIN_ALLOWED_KEYS = set(_PLUGIN_KEYS_S.split())
PLUGIN_FORBIDDEN_BRAND_PREFIXES = ("antigravity", "gemini", "claude", "cursor")
_SHADOW_S = "hooks/hooks.json commands AGENTS.md GEMINI.md .mcp.json mcp.json mcp_config.json sidecars rules/AGENTS.md rules/GEMINI.md"
PLUGIN_FORBIDDEN_SHADOW_PATHS = tuple(_SHADOW_S.split())
PLUGIN_ALLOWED_RULE_TRIGGERS = {"model_decision", "glob", "manual"}
_AGENT_TOOLS_S = "read_file grep_search find_by_name list_dir run_command send_message"
PLUGIN_ALLOWED_AGENT_TOOLS = set(_AGENT_TOOLS_S.split())
_RO_AGENT_TOOLS = frozenset("read_file grep_search find_by_name send_message".split())
_AGENT_KEYS_S = "name description model mainAgent subagent commandExecutionPolicy inheritMcp tools"
PLUGIN_AGENT_ALLOWED_KEYS: frozenset[str] = frozenset(_AGENT_KEYS_S.split())
PLUGIN_AGENT_ROLE_BINDINGS: dict[str, tuple[str, frozenset[str]]] = {
    "adr-steward": ("off", _RO_AGENT_TOOLS),
    "sota-auditor": ("sandbox", _RO_AGENT_TOOLS | {"run_command"}),
}
_SYNC_S = ".agents/scripts/pre_tool_fail_closed.py:scripts/pre_tool_fail_closed.py .agents/scripts/cross_session_hooks.py:scripts/cross_session_hooks.py .agents/schemas/handoff_packet.schema.json:templates/handoff_packet.schema.json .agents/templates/permissions.baseline.json:templates/permissions.baseline.json .agents/templates/sidecar.scheduled.json:templates/sidecar.scheduled.json .agents/templates/sidecar.relay.json:templates/sidecar.relay.json workflows/workflow.json:workflows/workflow.json workflows/sota_convergence_audit.py:workflows/sota_convergence_audit.py"
PLUGIN_SYNC_PAIRS = tuple(
    (s, f"{PLUGIN_ROOT_REL}/{d}") for s, d in (x.split(":") for x in _SYNC_S.split())
)
BANNED_WRAPPER_RE = re.compile(
    r"(?i)\b(oh-my-claudecode|oh-my-codex|oh-my-opencode|oh-my-openagent|"
    r"oh-my-antigravity|claude-flow|ruflo|bmad-method|openclaw|omc|omx|omo)\b"
)
EXCLUDED_HARNESS_RE = re.compile(r"(?i)\boh-my-pi\b")
OMP_CMD_RE = re.compile(r"(?i)^(?:.*[/\\])?omp(?:\.(?:cmd|exe|ps1|bat|sh))?\Z")
SHELL_SEG_RE = re.compile(r"\$\(|&&|\|\||[;|`\r\n]")
_SH_SUB = r"""\\[\s\S]|`((?:\\[\s\S]|[^`\\])*)`|\$\((?!\()((?:[^()"'\\]|\\[\s\S]|'[^']*'|"(?:\\[\s\S]|[^"\\])*")*)\)"""
_SH_Q = r"""'[^']*'|"(?:\\[\s\S]|\$\((?!\()(?:[^()"'\\]|\\[\s\S]|'[^']*'|"(?:\\[\s\S]|[^"\\])*")*\)|\$(?!\((?!\())|[^"\\$])*"|\$'(?:\\[\s\S]|[^'\\])*'|\$\(\((?:[^()$`]|\([^()$`]*\))*\)\)|`((?:\\[\s\S]|[^`\\])*)`|\$\((?!\()((?:[^()"'\\]|\\[\s\S]|'[^']*'|"(?:\\[\s\S]|[^"\\])*")*)\)"""
_SH_T = rf"\\\n|(?P<op>[;&|()\n]+)|(?P<w>(?:{_SH_Q}|[<>]&|\\[\s\S]?|[^ \t\r\n;&|()'\"`\\#])(?:{_SH_Q}|[<>]&|\\[\s\S]?|[^ \t\r\n;&|()'\"`\\])*)|(?P<err>['\"`])|#[^\n]*"
CFG_PREFIX_RE = re.compile(r"""^\s*(?:-\s*)?(?:["']?(?P<k>[A-Za-z0-9_.-]+)["']?\s*[:=]\s*)?""")
_CONVERGENCE_S = "antigravity claude_code codex opencode pi orca oh_my_pi goose cline cursor hermes_agent omc_omx_omo_ruflo"
REQUIRED_CONVERGENCE_IDS: frozenset[str] = frozenset(_CONVERGENCE_S.split())
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
WORKSTATION_PATH_RE = re.compile(
    r"(?:/Users/|/home/|C:\\Users\\)[A-Za-z0-9._-]+/|antigravity/brain/[0-9a-f-]{36}"
)
FULL_LANDSCAPE_DOC_TARGET = "agy-harness-frameworks-and-full-landscape.md"
SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
CRON_BOUNDS: tuple[tuple[int, int], ...] = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))
_MONTHS_S = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC"
CRON_MONTH_NAMES: dict[str, int] = {m: i for i, m in enumerate(_MONTHS_S.split(), 1)}
CRON_DOW_NAMES: dict[str, int] = {d: i for i, d in enumerate("SUN MON TUE WED THU FRI SAT".split())}
CRON_MONTH_MAX_DAYS = {
    i: d for i, d in enumerate((31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31), 1)
}
ORCA_EXTRA_ARGS_ALLOWED_FLAGS: dict[str, frozenset[str]] = {
    "codex": frozenset({"--model", "-m", "-c", "--config"}),
    "claude": frozenset({"--model", "--effort", "--add-dir"}),
    "antigravity": frozenset({"--model", "--effort"}),
    "pi": frozenset({"--model", "--thinking"}),
    "opencode": frozenset(),
}
CODEX_ALLOWED_EFFORTS: frozenset[str] = frozenset({"minimal", "low", "medium", "high", "xhigh"})
ALLOWED_EFFORT_LEVELS = frozenset({"minimal", "low", "medium", "high", "xhigh", "max"})
_GATE_EXES_S = (
    "python3 python bash make skillevaluator inspect promptfoo uv npx ast-grep ruff ty zensical agy"
)
ALLOWED_GATE_EXECUTABLES: frozenset[str] = frozenset(_GATE_EXES_S.split())
GATE_SHELL_PUNCT_CHARS: frozenset[str] = frozenset(";|&<>")
_EVAL_BOOL_STR = "-h --help -v --verbose -q --quiet --json --dry-run --no-llm --strict --block-on-agent-eval --skip-baseline --skip-with-skill --stop-on-pass --no-stop-on-pass --fail-on-error --no-fail-on-error --sandbox-cleanup --no-sandbox-cleanup --no-cache --no-write --no-progress-bar"
EVAL_BOOL_FLAGS: frozenset[str] = frozenset(_EVAL_BOOL_STR.split())


def _is_secret_path(path: Path) -> bool:
    n = path.name.casefold()
    return (
        n in SECRET_BASENAMES or n.startswith(".env.") or n.endswith(("-auth.json", "_auth.json"))
    )


def _count_python_sloc(path: Path) -> int:
    """Count non-blank, non-comment lines in a Python source file."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return sum(1 for ln in lines if (s := ln.strip()) and not s.startswith("#"))


def _provider_vendor(provider: str) -> str | None:
    p = provider.strip().lower()
    return {"codex": "openai", "claude": "anthropic", "antigravity": "google"}.get(p)


_CADENCE_TOK_RE = re.compile(r"""`([^`]*)`|(?:'[^']*'|"[^"]*"|[^\s;&|<>()'"])+|[;&|<>()]+""")


_DOT_PFX_RE = re.compile(
    r"^(?:[a-z0-9-]+\.)+(?=(?:gpt|o[134]|codex|claude|opus|sonnet|haiku|gemini)(?:[-_.]|$))"
)


def _norm_model_parts(model: str) -> list[str]:
    low = model.strip().strip("\"'`").lower()
    return [_DOT_PFX_RE.sub("", p) for p in re.split(r"[/:]", low) if p]


def _unquote_cadence_val(v: str) -> str:
    try:
        parts = shlex.split(v)
        if len(parts) == 1:
            return parts[0].strip("\"'` ")
    except ValueError:
        pass
    return re.sub(r"""["'\\]""", "", v.strip("\"'` "))


def _model_vendor(model: str) -> str | None:
    parts = _norm_model_parts(model)
    for p in reversed(parts):
        if p.startswith(("gpt-", "o1", "o3", "o4", "codex-")):
            return "openai"
        if p.startswith(("claude-", "opus", "sonnet", "haiku")):
            return "anthropic"
        if p.startswith("gemini-"):
            return "google"
    for p in reversed(parts):
        if p in {"openai", "anthropic", "google"}:
            return p
    return None


_CADENCE_SLUG_RE = re.compile(r"^[A-Za-z0-9._:/@-]+$")


def _cadence_model_tokens(
    raw: str, *, model_flags_only: bool = False, bad_slugs: list[str] | None = None
) -> list[str]:
    vals, skip = [], {"--spec", "--prompt", "--message", "--add-dir"}
    strict_fs = {"--model", "-m", "--profile"}
    flags = {"--model", "-m"} if model_flags_only else strict_fs | {"-p", "-c", "--config"}

    def _rec(t: str) -> list[str]:
        return _cadence_model_tokens(t, model_flags_only=model_flags_only, bad_slugs=bad_slugs)

    def _emit(uq: str, *, strict: bool = False) -> None:
        if strict and bad_slugs is not None and not _CADENCE_SLUG_RE.fullmatch(uq):
            bad_slugs.append(uq)
        vals.append(uq)

    cleaned = re.sub(
        r"((?:^|[\s=])(?:'[^']*'|\"[^\"]*\"))|(?<=[A-Za-z0-9])'(?=[A-Za-z0-9])|(?<=[A-Za-z0-9]s)'(?=\s|$|[.,:;])",
        lambda m: m.group(1) or "",
        raw,
    )
    ms, i = list(_CADENCE_TOK_RE.finditer(cleaned)), 0
    while i < len(ms):
        m = ms[i]
        if m.group(1) is not None:
            vals.extend(_rec(m.group(1)))
            i += 1
            continue
        tok = m.group(0)
        if len(tok) >= 2 and tok[0] in "'\"" and tok[-1] == tok[0]:
            inner = tok[1:-1]
            if any(c.isspace() for c in inner) or not inner.lstrip().startswith("-"):
                vals.extend(_rec(inner))
                i += 1
                continue
            tok = inner
        raw_f, eq_v = tok.split("=", 1) if "=" in tok else (tok, None)
        tok_f = re.sub(r"""["'\\]""", "", raw_f)
        if tok_f.startswith("-m") and len(tok_f) > 2:
            f, eq_v = "-m", tok_f[2:] + (f"={eq_v}" if eq_v is not None else "")
        elif tok_f.startswith("-c") and len(tok_f) > 2 and eq_v is not None:
            f, eq_v = "-c", f"{tok_f[2:]}={eq_v}"
        else:
            f = tok_f
        nxt_m = ms[i + 1] if (eq_v is None and i + 1 < len(ms)) else None
        nxt = (nxt_m.group(1) if nxt_m.group(1) is not None else nxt_m.group(0)) if nxt_m else ""
        nxt_c = re.sub(r"""["'\\]""", "", nxt)
        has_nxt = bool(nxt) and not nxt_c.startswith("-") and not re.fullmatch(r"[;&|<>()]+", nxt)
        if f in skip:
            i += 2 if (nxt_m is not None and (nxt_m.group(1) is not None or has_nxt)) else 1
            continue
        is_sh_c = f != "-c" and bool(re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", f))
        if f in flags or is_sh_c:
            raw_v = nxt if eq_v is None and has_nxt else (eq_v or "")
            val = raw_v.strip("\"'` ")
            i += 2 if (eq_v is None and has_nxt) else 1
            if f in {"-c", "--config"} or is_sh_c:
                ck, sep, cv = val.partition("=")
                cfg_k = "" if (is_sh_c or not sep or any(c.isspace() for c in val)) else ck.strip()
                if cfg_k and re.fullmatch(r"[A-Za-z0-9_.-]+", cfg_k):
                    if (
                        not model_flags_only
                        and cfg_k.lower().endswith(("model", "profile"))
                        and (uq := _unquote_cadence_val(cv))
                    ):
                        _emit(uq, strict=True)
                elif val:
                    vals.extend(_rec(val))
            elif val:
                if (
                    f not in strict_fs
                    and nxt_m
                    and nxt_m.group(1)
                    and any(c.isspace() for c in val)
                ):
                    vals.extend(_rec(val))
                elif uq := _unquote_cadence_val(raw_v):
                    _emit(uq, strict=f in strict_fs)
            continue
        i += 1
    return vals


@functools.lru_cache(maxsize=512)
def _check_install_command_shell_hygiene(icmd: str) -> str | None:
    """Verify install_command passes POSIX/bash syntax parsing with zero unquoted prose parens."""
    if shell_bin := (shutil.which("bash") or shutil.which("sh")):
        cmd = [shell_bin, "-n", "-c", icmd]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            err = (proc.stderr or "shell syntax error").strip().splitlines()[0]
            return f"failed {Path(shell_bin).name} -n syntax check ({err})"
        return None
    if "(" in icmd or ")" in icmd:
        return "contains parentheses prohibited in shell install_command"
    try:
        shlex.split(icmd)
    except ValueError as exc:
        return f"failed shell token check ({exc})"
    return None


def _parse_semver_tuple(version: str) -> tuple[int, int, int] | None:
    m = SEMVER_RE.match(version.strip())
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def _parse_ascii_cron_int(token: str) -> int | None:
    """Parse strictly 1-2 ASCII decimal digits (rejects non-ASCII digits and oversized ints)."""
    return int(token) if 1 <= len(token) <= 2 and token.isascii() and token.isdigit() else None


def _parse_cron_atom(
    atom: str, low: int, high: int, names: dict[str, int] | None = None
) -> int | None:
    val = _parse_ascii_cron_int(atom)
    if val is not None:
        return val if low <= val <= high else None
    if names is not None and atom.isascii():
        return names.get(atom.upper())
    return None


def _parse_cron_field(
    field: str, low: int, high: int, names: dict[str, int] | None = None
) -> set[int] | None:
    if not field or not field.isascii():
        return None
    values: set[int] = set()
    for segment in field.split(","):
        if not segment:
            return None
        base, sep, step_str = segment.partition("/")
        if sep and "/" in step_str:
            return None
        step = _parse_ascii_cron_int(step_str) if sep else 1
        if step is None or step < 1:
            return None
        if base == "*":
            if sep and step > (high - low):
                return None
            values.update(range(low, high + 1, step))
        elif "-" in base:
            bounds = base.split("-")
            if len(bounds) != 2:
                return None
            start = _parse_cron_atom(bounds[0], low, high, names)
            end = _parse_cron_atom(bounds[1], low, high, names)
            if start is None or end is None or start > end or (sep and step > max(1, end - start)):
                return None
            values.update(range(start, end + 1, step))
        else:
            start = _parse_cron_atom(base, low, high, names)
            if start is None or (sep and step > max(1, high - start)):
                return None
            values.update(range(start, (high if sep else start) + 1, step))
    return values or None


def _is_valid_5field_cron(expr: str) -> bool:
    if not expr or not expr.isascii():
        return False
    parts = expr.strip().split()
    if len(parts) != 5:
        return False
    field_names = (None, None, None, CRON_MONTH_NAMES, CRON_DOW_NAMES)
    parsed: list[set[int]] = []
    for part, (low, high), names in zip(parts, CRON_BOUNDS, field_names, strict=True):
        vals = _parse_cron_field(part, low, high, names)
        if vals is None:
            return False
        parsed.append(vals)
    dom_vals, month_vals = parsed[2], parsed[3]
    return any(day <= CRON_MONTH_MAX_DAYS[month] for month in month_vals for day in dom_vals)


def _is_safe_repo_relative_dir(raw_dir: str) -> bool:
    if not raw_dir or raw_dir.startswith(("/", "~", "\\")) or ":" in raw_dir:
        return False
    parts = Path(raw_dir).parts
    return bool(parts) and ".." not in parts


def _validate_extra_agent_args(
    provider: str,
    extra_args: str,
    cid: str,
    expected_model: str = "",
    expected_effort: str = "",
    reviewer_provider: str = "",
) -> list[str]:
    errors: list[str] = []
    err, stripped = errors.append, extra_args.strip()
    if provider == "opencode":
        msg = f"{cid}: provider 'opencode' does not support --extra-agent-args= in Orca automations"
        return [msg] if stripped else errors
    if not stripped:
        return [f"{cid}: provider {provider!r} requires non-empty extra_agent_args"]
    try:
        tokens = shlex.split(stripped)
    except ValueError as exc:
        return [f"{cid}: malformed extra_agent_args ({exc})"]

    allowed = ORCA_EXTRA_ARGS_ALLOWED_FLAGS.get(provider, frozenset())
    parsed_model = parsed_effort = None
    idx, ban = 0, ("-p=", "--profile=", "--reuse-session=")
    while idx < len(tokens):
        tok, nxt = tokens[idx], idx + 1
        if tok in {"-p", "--profile", "--reuse-session"} or tok.startswith(ban):
            err(f"{cid}: forbidden option {tok!r} in extra_agent_args")
        elif not tok.startswith("-"):
            err(f"{cid}: unexpected positional token {tok!r} in extra_agent_args")
        else:
            f, raw_val = tok.split("=", 1) if "=" in tok else (tok, None)
            if f not in allowed:
                err(f"{cid}: disallowed flag {f!r} for {provider!r} ({sorted(allowed)})")
            else:
                if raw_val is None:
                    if nxt >= len(tokens) or tokens[nxt].startswith("-"):
                        err(f"{cid}: flag {f!r} missing value in extra_agent_args")
                        idx = nxt
                        continue
                    v, nxt = tokens[nxt].strip(), idx + 2
                else:
                    v = raw_val.strip()
                if not v or v.startswith("-"):
                    err(f"{cid}: flag {f!r} invalid value {v!r} in extra_agent_args")
                elif f in {"--model", "-m"}:
                    if parsed_model is not None:
                        err(f"{cid}: duplicate model flag {f!r} in extra_agent_args")
                    parsed_model = v
                elif f in {"--effort", "--thinking"}:
                    if parsed_effort is not None:
                        err(f"{cid}: duplicate effort flag {f!r} in extra_agent_args")
                    if v not in ALLOWED_EFFORT_LEVELS:
                        err(f"{cid}: invalid effort {v!r} ({sorted(ALLOWED_EFFORT_LEVELS)})")
                    parsed_effort = v
                elif f == "--add-dir" and not _is_safe_repo_relative_dir(v):
                    err(f"{cid}: --add-dir {v!r} must be safe repo-relative path")
                elif provider == "codex" and f in {"-c", "--config"}:
                    if "=" not in v:
                        err(f"{cid}: codex {f!r} {v!r} needs model_reasoning_effort=<level>")
                    else:
                        ck, cv = (s.strip().strip('"').strip("'") for s in v.split("=", 1))
                        if ck != "model_reasoning_effort":
                            err(f"{cid}: disallowed codex config {ck!r} (effort only)")
                        elif cv not in CODEX_ALLOWED_EFFORTS:
                            err(
                                f"{cid}: invalid codex effort {cv!r} ({sorted(CODEX_ALLOWED_EFFORTS)})"
                            )
                        elif parsed_effort is not None:
                            err(f"{cid}: duplicate model_reasoning_effort in extra_agent_args")
                        else:
                            parsed_effort = cv
        idx = nxt

    if expected_model and parsed_model != expected_model:
        err(f"{cid}: extra model {parsed_model!r} != cycle.model {expected_model!r}")
    if expected_effort and parsed_effort != expected_effort:
        err(f"{cid}: extra effort {parsed_effort!r} != cycle.effort {expected_effort!r}")
    eff_m = parsed_model or expected_model
    mv = _model_vendor(eff_m) if eff_m else None
    vmap = {
        "codex": {None, "openai"},
        "claude": {None, "anthropic"},
        "antigravity": {None, "google", "anthropic"},
    }
    if provider in vmap and mv not in vmap[provider]:
        err(f"{cid}: {provider} provider incompatible with model {eff_m!r} ({mv})")
    rv, av = (
        (_provider_vendor(reviewer_provider) if reviewer_provider else None),
        (mv or _provider_vendor(provider)),
    )
    if av is not None and rv is not None and av == rv:
        err(f"{cid}: cross-vendor violated (vendor={av!r} matches {reviewer_provider!r})")
    return errors


def _scan_eval_args(rest: list[str]) -> tuple[list[str], bool]:
    pos, has_cfg, i = [], False, 0
    while i < len(rest):
        tok, nxt = rest[i], rest[i + 1] if i + 1 < len(rest) else ""
        if tok in {"-c", "--config"} and nxt and not nxt.startswith("-") and nxt.strip():
            has_cfg, i = True, i + 2
        elif tok.startswith(("-c=", "--config=")) and tok.split("=", 1)[1].strip():
            has_cfg, i = True, i + 1
        elif tok.startswith("-"):
            no_eq = (
                "=" not in tok and tok not in EVAL_BOOL_FLAGS and nxt and not nxt.startswith("-")
            )
            i += 2 if no_eq else 1
        else:
            if tok.strip():
                pos.append(tok.strip())
            i += 1
    return pos, has_cfg


def _validate_gate_command(gate_cmd: str, cid: str) -> list[str]:
    stripped = gate_cmd.strip()
    if not stripped:
        return [f"{cid}: gate_command must be a non-empty executable command"]
    if any(ch in stripped for ch in "\n\r`${}[]()*?~!#'\"\\"):
        return [
            f"{cid}: gate_command contains forbidden shell metacharacter (`$#{{}}[]()*?~!\\'\"\\\\/nl)"
        ]
    errors: list[str] = []
    err = errors.append
    try:
        lex = shlex.shlex(stripped, posix=True, punctuation_chars=";&|<>")
        lex.commenters, lex.whitespace_split = "", True
        raw_tokens = list(lex)
    except ValueError as exc:
        return [f"{cid}: malformed gate_command ({exc})"]

    subcommands: list[list[str]] = [[]]
    for tok in raw_tokens:
        if tok == "&&":
            if subcommands[-1]:
                subcommands.append([])
            else:
                err(f"{cid}: empty subcommand in gate_command={gate_cmd!r}")
        elif tok and all(ch in GATE_SHELL_PUNCT_CHARS for ch in tok):
            msg = f"{cid}: forbidden shell operator {tok!r} in gate_command={gate_cmd!r} (only '&&' chaining is permitted)"
            return [*errors, msg]
        else:
            subcommands[-1].append(tok)
    if not subcommands[-1]:
        err(f"{cid}: empty trailing subcommand in gate_command={gate_cmd!r}")
        subcommands.pop()

    _uv_tools = frozenset("ruff ty ast-grep zensical skillevaluator inspect promptfoo".split())
    _rule_s = "ruff check:--select --output-format|ruff format:--check|ty check:|ast-grep scan:--config --no-ignore|zensical build:--clean --strict|agy plugin:--strict --json|inspect eval:|promptfoo eval:-c --config --no-share --no-cache --no-write|skillevaluator tier1:--no-llm --output-dir --strict --json|skillevaluator tier3:--results-dir --env-mode --strict --tiers --n-attempts --block-on-agent-eval|skillevaluator validate:--tiers --block-on-agent-eval --n-attempts --strict --fail-on-error --json|skillevaluator similarity-check:--type --threshold -r -o --json"
    _gate_rules = {
        tuple(a.split()): frozenset(b.split())
        for p in _rule_s.split("|")
        for a, b in (p.split(":", 1),)
    }
    for tokens in subcommands:
        if tokens[:2] == ["uv", "run"] and len(tokens) >= 4 and tokens[2] in _uv_tools:
            tokens = tokens[2:]
        elif tokens[:2] == ["npx", "promptfoo"] and len(tokens) >= 3:
            tokens = tokens[1:]
        exe = tokens[0]
        if "=" in exe or exe not in ALLOWED_GATE_EXECUTABLES:
            err(f"{cid}: disallowed gate executable/prefix {exe!r} in gate_command={gate_cmd!r}")
        elif len(tokens) < 2:
            err(f"{cid}: gate subcommand {exe!r} missing required target/arguments")
        elif any(t == "--seal" or t.startswith("--seal=") for t in tokens[1:]):
            err(f"{cid}: '--seal' forbidden in cadence gate_command={gate_cmd!r}")
        elif exe == "make":
            if tokens[1:] not in (["sync-plugin"], ["check"], ["verify"]):
                err(
                    f"{cid}: 'make seal' / non-allowlisted target forbidden in gate_command={gate_cmd!r}"
                )
        elif exe == "bash":
            if len(tokens) != 2 or not re.fullmatch(r"scripts/[A-Za-z0-9_-]+\.sh", tokens[1]):
                err(f"{cid}: bash requires single scripts/*.sh target in gate_command={gate_cmd!r}")
        elif exe in {"python", "python3"}:
            flags = {t.split("=", 1)[0] for t in tokens[2:] if t.startswith("-")}
            is_vm = tokens[1] == "scripts/verify_manifest.py"
            ok_vm = tokens[2:] == ["--verify"] if is_vm else flags <= {"--json", "--strict"}
            if not re.fullmatch(r"scripts/[A-Za-z0-9_-]+\.py", tokens[1]) or not ok_vm:
                err(f"{cid}: {exe} requires allowlisted scripts/*.py in gate_command={gate_cmd!r}")
        elif exe in {"uv", "npx"}:
            err(f"{cid}: {exe} requires allowlisted non-shell tool in gate_command={gate_cmd!r}")
        else:
            sub, flags = tokens[1], {t.split("=", 1)[0] for t in tokens[2:] if t.startswith("-")}
            allowed, need = _gate_rules.get((exe, sub)), None
            bad_fmt = exe == "ruff" and sub == "format" and "--check" not in flags
            if allowed is None or (exe == "agy" and tokens[2:3] != ["validate"]):
                need = f"disallowed {exe} subcommand/flags {tokens[1:]!r}"
            elif exe == "skillevaluator":
                if sub == "tier3" and "--output-dir" in flags:
                    err(f"{cid}: skillevaluator tier3 uses '--results-dir', not '--output-dir'")
                rest = tokens[3:] if sub == "tier3" and tokens[2:3] == ["evaluate"] else tokens[2:]
                if not flags <= allowed:
                    need = f"disallowed skillevaluator flags {sorted(flags - allowed)!r}"
                elif not _scan_eval_args(rest)[0]:
                    need = f"skillevaluator {sub} requires a non-flag SKILL_PATH target"
            elif not flags <= allowed or bad_fmt:
                need = f"disallowed {exe} flags {sorted(flags - allowed) or tokens[1:]!r}"
            elif (exe, sub) == ("inspect", "eval") and not _scan_eval_args(tokens[2:])[0]:
                need = "inspect eval requires a task target path/name"
            elif (exe, sub) == ("promptfoo", "eval") and not any(_scan_eval_args(tokens[2:])):
                need = "promptfoo eval requires --config/-c or target"
            if need:
                err(f"{cid}: {need} in gate_command={gate_cmd!r}")
    return errors


def _validate_multi_hour_cadence(manifest: dict[str, Any]) -> list[str]:
    """Validate compounding_flywheel.multi_hour_cadence semantically (required for v3.3.0+)."""
    errors: list[str] = []
    err = errors.append
    ver_str = str(manifest.get("metadata", {}).get("manifest_version", ""))
    ver_tuple = _parse_semver_tuple(ver_str)
    cadence = manifest.get("compounding_flywheel", {}).get("multi_hour_cadence")
    if cadence is None:
        if ver_tuple is not None and ver_tuple >= (3, 3, 0):
            return [
                f"manifest_version {ver_str!r} >= 3.3.0 requires compounding_flywheel.multi_hour_cadence"
            ]
        return errors
    if not isinstance(cadence, dict):
        return ["compounding_flywheel.multi_hour_cadence must be an object"]
    _cbools = "cross_vendor_author_reviewer_required precheck_watermark_gating_required human_merge_required zero_global_hook_bloat"
    for bk in _cbools.split():
        if cadence.get(bk) is not True:
            err(f"multi_hour_cadence.{bk} must be true")
    cycles = cadence.get("cycles")
    if not isinstance(cycles, list) or len(cycles) < 4:
        return errors + ["multi_hour_cadence.cycles must contain at least 4 cycle entries"]

    seen_ids, seen_names, covered_stages = set(), set(), set()
    ckeys = "id automation_name provider model effort reviewer_provider host_scope deployment_state trigger_cron gate_command".split()
    for idx, cycle in enumerate(cycles):
        if not isinstance(cycle, dict):
            err(f"multi_hour_cadence.cycles[{idx}] must be an object")
            continue
        c = {k: str(cycle.get(k, "")).strip() for k in ckeys}
        cid, aname, prov, rev = c["id"], c["automation_name"], c["provider"], c["reviewer_provider"]
        hs, ds = c["host_scope"], c["deployment_state"]
        if not cid or cid in seen_ids:
            err(f"multi_hour_cadence.cycles[{idx}]: missing or duplicate id {cid!r}")
        else:
            seen_ids.add(cid)
        if not aname or aname in seen_names:
            err(f"multi_hour_cadence.cycles[{idx}]: missing or duplicate automation_name {aname!r}")
        else:
            seen_names.add(aname)
        av0, rv = _model_vendor(c["model"]) or _provider_vendor(prov), _provider_vendor(rev)
        ea, hc = str(cycle.get("extra_agent_args", "")), str(cycle.get("handoff_contract", ""))
        bad_slugs: list[str] = []
        hc_toks = _cadence_model_tokens(hc, bad_slugs=bad_slugs)
        if not prov or not rev or prov == rev or av0 is None or rv is None or av0 == rv:
            err(
                f"{cid}: cross-vendor review violated (provider={prov!r} == reviewer_provider={rev!r})"
            )
        if not _is_valid_5field_cron(c["trigger_cron"]):
            err(f"{cid}: invalid 5-field cron trigger_cron={c['trigger_cron']!r}")
        if c["model"] and not _CADENCE_SLUG_RE.fullmatch(c["model"]):
            bad_slugs.append(c["model"])
        all_mslugs = (
            c["model"],
            *_cadence_model_tokens(ea, bad_slugs=bad_slugs),
            *hc_toks,
            *_cadence_model_tokens(c["gate_command"], bad_slugs=bad_slugs),
        )
        for bad_s in bad_slugs:
            err(f"{cid}: non-literal/shell-expanded model/profile {bad_s!r} forbidden in cadence")
        for mslug in all_mslugs:
            if any(CADENCE_LEGACY_MODEL_RE.search(p) for p in _norm_model_parts(mslug)):
                err(f"{cid}: legacy/non-frontier model {mslug!r} forbidden in multi_hour_cadence")
        for hm in hc_toks:
            if (hmv := _model_vendor(hm)) is not None and av0 is not None and hmv == av0:
                err(
                    f"{cid}: handoff cross-vendor violated (author={av0!r} == handoff model={hm!r})"
                )
        errors.extend(_validate_extra_agent_args(prov, ea, cid, c["model"], c["effort"], rev))
        if hs == "mac_local" and ds != "active_mac":
            err(f"{cid}: host_scope='mac_local' incompatible with deployment_state={ds!r}")
        elif hs == "noesis_remote" and ds not in {"active_noesis", "queued_noesis"}:
            err(f"{cid}: host_scope='noesis_remote' incompatible with deployment_state={ds!r}")
        errors.extend(_validate_gate_command(c["gate_command"], cid))
        if isinstance(stages_val := cycle.get("flywheel_stages", []), list):
            covered_stages.update(st for st in stages_val if isinstance(st, str))

    if missing := [s for s in EXPECTED_FLYWHEEL_STAGES if s not in covered_stages]:
        err(f"multi_hour_cadence.cycles must cover all 7 flywheel stages; missing={missing}")
    return errors


def compute_canonical_digest(manifest: dict[str, Any]) -> tuple[str, int]:
    """Compute SHA-256 over canonical UTF-8 JSON excluding `integrity.sha256`."""
    payload = copy.deepcopy(manifest)
    integrity = payload.get("integrity")
    if not isinstance(integrity, dict):
        raise ValueError("Manifest missing object at root key 'integrity'")
    integrity.pop("sha256", None)
    canonical_bytes = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(canonical_bytes).hexdigest(), len(canonical_bytes)


def compute_file_sha256(path: Path) -> str:
    """Compute hex SHA-256 digest of exact file bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def infer_repo_root(manifest_path: Path, explicit_root: Path | None) -> Path:
    """Resolve repository root cleanly for both real repo and isolated temp copies."""
    if explicit_root is not None:
        return explicit_root.resolve()
    resolved_manifest = manifest_path.resolve()
    if resolved_manifest.parent.name == "manifest":
        return resolved_manifest.parent.parent
    return resolved_manifest.parent


def resolve_safe_repo_path(repo_root: Path, rel_file: str) -> Path | None:
    """Resolve a repo-relative path inside `repo_root`, blocking traversal outside root."""
    if not rel_file or rel_file.startswith("/") or ".." in Path(rel_file).parts:
        return None
    root_resolved = repo_root.resolve()
    candidate = (root_resolved / rel_file).resolve()
    return candidate if candidate.is_relative_to(root_resolved) else None


def parse_yaml_frontmatter(
    markdown_text: str, *, scalar_kinds: dict[str, str] | None = None
) -> tuple[dict[str, Any] | None, str]:
    """Parse standard YAML frontmatter (scalars, inline lists, block lists) using stdlib."""
    lines = markdown_text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].rstrip(" \t") != "---":
        return None, "missing opening '---' YAML frontmatter delimiter"
    end_idx = next((i for i in range(1, len(lines)) if lines[i].rstrip(" \t") == "---"), None)
    if end_idx is None:
        return None, "missing closing '---' YAML frontmatter delimiter"

    fm: dict[str, Any] = {}
    seen_keys: set[str] = set()
    current_list_key: str | None = None
    for raw_line in lines[1:end_idx]:
        if bad_sep := YAML_BAD_LINE_SEP_RE.search(raw_line):
            return (
                None,
                f"forbidden line-separator/control character {bad_sep.group(0)!r} in frontmatter",
            )
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "\t" in raw_line[: len(raw_line) - len(raw_line.lstrip())]:
            return None, f"tab indentation is invalid YAML: {raw_line!r}"
        if stripped.startswith("- ") and current_list_key is not None:
            if item := stripped[2:].strip().strip('"').strip("'"):
                fm[current_list_key].append(item)
            continue
        if ":" not in raw_line:
            return None, f"unparseable frontmatter line: {raw_line!r}"
        key, val = (part.strip() for part in raw_line.split(":", 1))
        norm = key[1:-1] if len(key) >= 2 and key[0] == key[-1] and key[0] in {'"', "'"} else key
        if key in fm or norm in seen_keys:
            return None, f"duplicate frontmatter key: {key!r}"
        seen_keys.add(norm)
        if not val:
            fm[key], current_list_key, kind = [], key, "list"
        elif val.startswith("[") and val.endswith("]"):
            inner, quote, idx, quoted_comma = val[1:-1].strip(), None, 0, False
            while idx < len(inner):
                ch = inner[idx]
                if quote:
                    if (quote == '"' and ch == "\\") or (
                        quote == "'" and ch == "'" and inner[idx + 1 : idx + 2] == "'"
                    ):
                        idx += 2
                        continue
                    if ch == ",":
                        quoted_comma = True
                    elif ch == quote:
                        quote = None
                elif ch in {'"', "'"}:
                    quote = ch
                idx += 1
            if quote is not None:
                return None, f"unterminated quote in flow list for {key!r}"
            if quoted_comma:
                return None, f"quoted flow-list item contains comma in {key!r}"
            if not inner:
                fm[key] = []
            else:
                raw_items = [x.strip() for x in inner.split(",")]
                if any(not x for x in raw_items):
                    return None, f"empty element in flow list for {key!r}"
                fm[key] = [x.strip('"').strip("'") for x in raw_items]
            current_list_key, kind = None, "list"
        elif val[0] in {'"', "'"}:
            bad_end = (
                (len(val) - 1 - len(val[:-1].rstrip("\\"))) % 2 == 1
                if val[0] == '"'
                else (len(val) - 1 - len(val[1:].rstrip("'"))) % 2 == 0
            )
            if len(val) < 2 or val[-1] != val[0] or bad_end:
                return None, f"unterminated quote in scalar for {key!r}"
            fm[key], current_list_key, kind = val[1:-1], None, "quoted"
        else:
            fm[key], current_list_key = val, None
            kind = "bool" if val in {"true", "false"} else "plain"
        if scalar_kinds is not None:
            scalar_kinds[key] = kind
    return fm, ""


def _resolve_ref(ref: str, root_schema: dict[str, Any]) -> dict[str, Any]:
    if not ref.startswith("#/"):
        raise ValueError(f"Unsupported external $ref: {ref}")
    node: Any = root_schema
    for part in ref[2:].split("/"):
        node = node[part]
    if not isinstance(node, dict):
        raise ValueError(f"$ref did not resolve to object: {ref}")
    return node


_SCHEMA_TYPE_MAP: dict[str, type | tuple[type, ...]] = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "integer": int,
    "number": (int, float),
    "null": type(None),
}


def _check_type(value: Any, expected_type: str) -> bool:
    if expected_type in {"integer", "number"} and isinstance(value, bool):
        return False
    target = _SCHEMA_TYPE_MAP.get(expected_type)
    return target is not None and isinstance(value, target)


def validate_against_schema(
    instance: Any,
    schema: dict[str, Any],
    root_schema: dict[str, Any],
    path: str = "$",
) -> list[str]:
    """Recursive Draft 2020-12 JSON Schema subset validator (stdlib-only)."""
    if "$ref" in schema:
        resolved = _resolve_ref(schema["$ref"], root_schema)
        return validate_against_schema(instance, resolved, root_schema, path)
    expected_type = schema.get("type")
    if isinstance(expected_type, str) and not _check_type(instance, expected_type):
        return [f"{path}: expected type '{expected_type}', got {type(instance).__name__}"]

    errors: list[str] = []
    err, ext = errors.append, errors.extend
    if "const" in schema and instance != schema["const"]:
        err(f"{path}: expected const {schema['const']!r}, got {instance!r}")
    if "enum" in schema and instance not in schema["enum"]:
        err(f"{path}: value {instance!r} not in enum {schema['enum']!r}")

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            err(f"{path}: string length {len(instance)} < minLength {schema['minLength']}")
        if "pattern" in schema:
            pat = schema["pattern"]
            py_pat = f"{pat[:-1]}\\Z" if pat.endswith("$") and not pat.endswith("\\$") else pat
            if not re.search(py_pat, instance):
                err(f"{path}: string {instance!r} does not match pattern {pat!r}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            err(f"{path}: value {instance} < minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            err(f"{path}: value {instance} > maximum {schema['maximum']}")

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            err(f"{path}: array length {len(instance)} < minItems {schema['minItems']}")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            err(f"{path}: array length {len(instance)} > maxItems {schema['maxItems']}")
        if schema.get("uniqueItems"):
            seen: list[str] = []
            for idx, item in enumerate(instance):
                key = json.dumps(item, sort_keys=True, ensure_ascii=False)
                if key in seen:
                    err(f"{path}[{idx}]: duplicate item violates uniqueItems")
                seen.append(key)
        if isinstance(item_schema := schema.get("items"), dict):
            for idx, item in enumerate(instance):
                ext(validate_against_schema(item, item_schema, root_schema, f"{path}[{idx}]"))

    if isinstance(instance, dict):
        props = schema.get("properties", {})
        for req_key in schema.get("required", []):
            if req_key not in instance:
                err(f"{path}: missing required property '{req_key}'")
        if schema.get("additionalProperties") is False:
            for key in instance:
                if key not in props:
                    err(f"{path}: unexpected additional property '{key}'")
        for key, val in instance.items():
            if key in props:
                ext(validate_against_schema(val, props[key], root_schema, f"{path}.{key}"))

    return errors


def _walk_strings(node: Any, path: str = "$") -> list[tuple[str, str]]:
    if isinstance(node, str):
        return [(path, node)]
    if isinstance(node, list):
        return [x for i, item in enumerate(node) for x in _walk_strings(item, f"{path}[{i}]")]
    if isinstance(node, dict):
        return [x for k, v in node.items() for x in _walk_strings(v, f"{path}.{k}")]
    return []


def _lead_ws(text: str, col: int = 0) -> tuple[int, str, int]:
    idx, start = 0, col
    while idx < len(text) and text[idx] in " \t":
        col += 1 if text[idx] == " " else 4 - (col % 4)
        idx += 1
    return col - start, text[idx:], col


def _strip_indent_cols(text: str, need: int, col: int = 0) -> tuple[str, int] | None:
    idx, start = 0, col
    while idx < len(text) and col - start < need:
        ch = text[idx]
        if ch == " ":
            col += 1
        elif ch == "\t":
            step = 4 - (col % 4)
            if col - start + step > need:
                return " " * (col - start + step - need) + text[idx + 1 :], start + need
            col += step
        else:
            return None
        idx += 1
    return (text[idx:], col) if col - start >= need else None


def _strip_bq_marker(text: str, col: int = 0) -> tuple[str, int] | None:
    lead, rest, mcol = _lead_ws(text, col)
    if lead > 3 or not rest.startswith(">"):
        return None
    rest, col = rest[1:], mcol + 1
    if rest[:1] in {" ", "\t"}:
        pad = "" if rest[0] == " " else " " * (3 - (col % 4))
        return pad + rest[1:], col + 1
    return rest, col


def _parse_fence_opener(rest: str) -> tuple[str, int] | None:
    if (m := _MD_FENCE_OPEN_RE.match(rest)) and (m.group(1)[0] == "~" or "`" not in m.group(2)):
        return m.group(1)[0], len(m.group(1))
    return None


def _strip_list_marker(
    text: str, col: int = 0, *, in_para: bool = False
) -> tuple[int, str, int, bool] | None:
    lead, rest, mstart = _lead_ws(text, col)
    if lead > 3 or _MD_THEMATIC_BREAK_RE.match(rest) or not (lm := _MD_LIST_MARKER_RE.match(rest)):
        return None
    after = rest[lm.end() :]
    if in_para and (not after.strip(" \t") or (lm.group(1) is not None and int(lm.group(1)) != 1)):
        return None
    mcol = mstart + lm.end()
    ws_cols, inner, icol = _lead_ws(after, mcol)
    if not inner:
        return lead + lm.end() + 1, "", mcol + 1, True
    if ws_cols > 4 and (res := _strip_indent_cols(after, 1, mcol)) is not None:
        return lead + lm.end() + 1, res[0], res[1], False
    return lead + lm.end() + ws_cols, inner, icol, False


def _match_containers(
    line: str, frames: list[tuple[str, int, bool]] | tuple[tuple[str, int, bool], ...]
) -> tuple[int, str, int]:
    cur, col = line, 0
    for i, (kind, need, _) in enumerate(frames):
        if not cur.strip(" \t"):
            while i < len(frames) and frames[i][0] == "list" and not frames[i][2]:
                i += 1
            return i, "", col
        res = _strip_bq_marker(cur, col) if kind == "bq" else _strip_indent_cols(cur, need, col)
        if res is None:
            return i, cur, col
        cur, col = res
    return len(frames), cur, col


def _has_unclosed_raw_comment(tail: str) -> bool:
    """Return True if a Type-2 HTML block closing-line suffix leaves a raw comment open."""
    pos = 0
    while (open_pos := tail.find("<!--", pos)) >= 0:
        if (close_pos := tail.find("-->", open_pos + 4)) < 0:
            return True
        pos = close_pos + 3
    return False


def _is_block_interrupt(text: str, col: int, *, in_para: bool, suffix_scan: bool = False) -> bool:
    lead, rest, _ = _lead_ws(text, col)
    if not rest:
        return not suffix_scan
    if lead > 3:
        return suffix_scan
    if (
        rest.startswith(">")
        or _MD_RAW_HTML_OPEN_RE.match(rest)
        or _parse_fence_opener(rest)
        or _strip_list_marker(text, col, in_para=in_para)
    ):
        return True
    if suffix_scan:
        return False
    return rest.startswith("<!--") or bool(
        _MD_ATX_HEADING_RE.match(rest) or _MD_THEMATIC_BREAK_RE.match(rest)
    )


def _extract_markdown_headings(markdown_text: str) -> list[str]:
    """Extract Markdown ATX headings outside frontmatter, code blocks, and HTML blocks/comments."""
    lines = markdown_text.replace("\r\n", "\n").split("\n")
    idx, n_lines = 0, len(lines)
    if lines and lines[0].rstrip(" \t") == "---":
        end_fm = next((i for i in range(1, n_lines) if lines[i].rstrip(" \t") == "---"), None)
        idx = end_fm + 1 if end_fm is not None else 0
    headings: list[str] = []
    containers: list[tuple[str, int, bool]] = []
    fence: tuple[str, int, tuple[tuple[str, int, bool], ...]] | None = None
    html_block: tuple[str, tuple[tuple[str, int, bool], ...]] | None = None

    def _close_block_comment(
        src: str, start_at: int, frames: tuple[tuple[str, int, bool], ...]
    ) -> int:
        nonlocal html_block
        if (end_pos := src.find("-->", start_at)) < 0:
            html_block = ("comment", frames)
            return idx + 1
        html_block = None
        next_idx, tail = idx + 1, src[end_pos + 3 :]
        while _has_unclosed_raw_comment(tail):
            close_k: int | None = None
            for k in range(next_idx, n_lines):
                m, sc, scol = _match_containers(lines[k], frames)
                if m < len(frames) or _is_block_interrupt(
                    sc, scol, in_para=False, suffix_scan=True
                ):
                    break
                if "-->" in sc:
                    close_k = k
                    break
            if close_k is None:
                break
            _, c_cur, _ = _match_containers(lines[close_k], frames)
            next_idx, tail = close_k + 1, c_cur[c_cur.find("-->") + 3 :]
        return next_idx

    while idx < n_lines:
        line = lines[idx]
        if fence is not None:
            fch, flen, frames = fence
            m, inner, icol = _match_containers(line, frames)
            if m < len(frames):
                fence = None
                continue
            lead, rest, _ = _lead_ws(inner, icol)
            if lead <= 3 and rest.startswith(fch * flen) and not rest.lstrip(fch).strip(" \t"):
                fence = None
            idx += 1
            continue
        if html_block is not None:
            kind, frames = html_block
            m, inner, _ = _match_containers(line, frames)
            if m < len(frames):
                html_block = None
                continue
            if kind == "comment":
                idx = _close_block_comment(inner, 0, frames)
                continue
            if _MD_RAW_HTML_CLOSE_RE.search(inner):
                html_block = None
            idx += 1
            continue
        matched, cur, col = _match_containers(line, containers)
        del containers[matched:]
        if not cur.strip(" \t"):
            idx += 1
            continue
        while True:
            if (bq := _strip_bq_marker(cur, col)) is not None:
                cur, col = bq
                containers.append(("bq", 0, False))
            elif (lm := _strip_list_marker(cur, col, in_para=False)) is not None:
                containers.append(("list", lm[0], lm[3]))
                cur, col = lm[1], lm[2]
            else:
                break
        lead, rest, _ = _lead_ws(cur, col)
        if not rest:
            idx += 1
            continue
        containers = [(k, n, False) for k, n, _ in containers]
        if lead >= 4 or _MD_THEMATIC_BREAK_RE.match(rest):
            idx += 1
            continue
        frames = tuple(containers)
        if (opened := _parse_fence_opener(rest)) is not None:
            fence, idx = (opened[0], opened[1], frames), idx + 1
            continue
        if rest.startswith("<!--"):
            idx = _close_block_comment(rest, 4, frames)
            continue
        if _MD_RAW_HTML_OPEN_RE.match(rest) is not None:
            if _MD_RAW_HTML_CLOSE_RE.search(rest) is None:
                html_block = ("raw", frames)
            idx += 1
            continue
        if _MD_ATX_HEADING_RE.match(rest):
            raw_lead, raw_rest, _ = _lead_ws(line, 0)
            if raw_lead <= 3 and _MD_ATX_HEADING_RE.match(raw_rest):
                headings.append(raw_rest.rstrip(" \t"))
            idx += 1
            continue
        j = idx + 1
        while j < n_lines:
            m, sc, scol = _match_containers(lines[j], frames)
            if m == len(frames):
                sl, sr, _ = _lead_ws(sc, scol)
                if not sr:
                    break
                if sl <= 3 and _MD_SETEXT_UNDERLINE_RE.match(sr):
                    j += 1
                    break
                if _is_block_interrupt(sc, scol, in_para=True):
                    break
            elif _is_block_interrupt(sc, scol, in_para=False):
                break
            j += 1
        idx = j
    return headings


def _is_negative_skill_eval_case(case: Any) -> bool:
    """Return True only for explicit negative skill eval cases (fail-closed local policy)."""
    if not isinstance(case, dict):
        return False
    if "should_trigger" in case:
        return case["should_trigger"] is False
    return "expected_skill" in case and case["expected_skill"] is None


def check_adr_governance(
    manifest: dict[str, Any], repo_root: Path
) -> tuple[tuple[str, bool, str], tuple[str, bool, str]]:
    """Gates [11] adr_12_bounded_bijection_and_madr4 and [12] adr_files_sha256_parity."""
    adr_gov = manifest.get("adr_governance", {})
    adrs, madr_errors, hash_errors = adr_gov.get("adrs", []), [], []
    merr, herr, verified_hashes = madr_errors.append, hash_errors.append, 0
    if not isinstance(adrs, list) or len(adrs) != 12:
        cnt = str(len(adrs)) if isinstance(adrs, list) else type(adrs).__name__
        return (
            ("adr_12_bounded_bijection_and_madr4", False, f"expected exactly 12 ADRs, got {cnt}"),
            (
                "adr_files_sha256_parity",
                False,
                "cannot verify 12/12 ADR SHA-256 parity without 12 ADR entries",
            ),
        )
    obs_pairs = [(str(a.get("id")), str(a.get("layer"))) for a in adrs if isinstance(a, dict)]
    if obs_pairs != EXPECTED_ADR_BIJECTION:
        merr(f"bijection mismatch: observed={obs_pairs} expected={EXPECTED_ADR_BIJECTION}")
    for k, exp in (
        ("standard", "MADR 4.0.0"),
        ("adr_directory", "docs/adrs"),
        ("bounded_max_count", 12),
    ):
        if adr_gov.get(k) != exp:
            merr(f"adr_governance.{k}={adr_gov.get(k)!r} != {exp!r}")
    if adr_gov.get("required_frontmatter_keys") != REQUIRED_FRONTMATTER_KEYS:
        merr("adr_governance.required_frontmatter_keys does not match canonical 7 MADR keys")
    if adr_gov.get("required_madr4_headings") != REQUIRED_MADR4_HEADINGS:
        merr("adr_governance.required_madr4_headings does not match canonical 9 MADR 4.0 headings")
    adr_dir, disk_adr_files = repo_root / "docs" / "adrs", []
    if adr_dir.is_dir():
        disk_adr_files = sorted(
            rel
            for p in adr_dir.rglob("*")
            if (p.is_file() or p.is_symlink())
            and not p.is_dir()
            and p.name.casefold().endswith(".md")
            and (rel := p.relative_to(repo_root).as_posix()) not in ALLOWED_NON_ADR_DOCS_FILES
        )
    manifest_adr_files = sorted(str(a.get("file", "")) for a in adrs if isinstance(a, dict))
    if disk_adr_files != manifest_adr_files:
        ex, ms = (
            sorted(set(disk_adr_files) - set(manifest_adr_files)),
            sorted(set(manifest_adr_files) - set(disk_adr_files)),
        )
        merr(
            f"docs/adrs disk-set mismatch (bounded 12-ADR invariant): extra_on_disk={ex}, missing_on_disk={ms}"
        )
    for entry in adrs:
        if not isinstance(entry, dict):
            merr("non-object ADR entry")
            herr("non-object ADR entry")
            continue
        aid, layer, rel_file, expected_date, recorded_sha = (
            str(entry.get(k, "")) for k in "id layer file date sha256".split()
        )
        adr_path = resolve_safe_repo_path(repo_root, rel_file)
        if adr_path is None or not adr_path.is_file():
            merr(f"{aid}: missing or unsafe file path {rel_file!r} under {repo_root}")
            herr(f"{aid}: file missing ({rel_file!r})")
            continue
        live_sha = compute_file_sha256(adr_path)
        if not SHA256_RE.match(recorded_sha) or live_sha != recorded_sha:
            herr(f"{aid} ({rel_file}): recorded={recorded_sha!r} != live={live_sha!r}")
        else:
            verified_hashes += 1
        text = adr_path.read_bytes().decode("utf-8")
        fm, fm_err = parse_yaml_frontmatter(text)
        if fm is None:
            merr(f"{aid} ({rel_file}): {fm_err}")
            continue
        for req_k in REQUIRED_FRONTMATTER_KEYS:
            if (val := fm.get(req_k)) is None or (isinstance(val, (str, list)) and not val):
                merr(f"{aid}: missing/empty frontmatter key '{req_k}'")
        for k, exp in (
            ("id", aid),
            ("layer", layer),
            ("status", "accepted"),
            ("date", expected_date),
        ):
            if fm.get(k) != exp:
                merr(f"{aid}: frontmatter {k}={fm.get(k)!r} != {exp!r}")
        headings = _extract_markdown_headings(text)
        if not any(h.startswith(f"# {aid}:") for h in headings):
            merr(f"{aid} ({rel_file}): missing H1 starting with {f'# {aid}:'!r}")
        last_pos = -1
        for heading in REQUIRED_MADR4_HEADINGS:
            if heading not in headings:
                merr(f"{aid} ({rel_file}): missing required MADR 4.0 heading {heading!r}")
            elif (pos := headings.index(heading)) < last_pos:
                merr(f"{aid} ({rel_file}): MADR 4.0 heading out of order: {heading!r}")
            else:
                last_pos = pos
    madr_ok, hash_ok = not madr_errors, not hash_errors and verified_hashes == 12
    m_ok = "12/12 bounded MADR 4.0.0 ADRs (ADR-0001 META + ADR-0002..0012 <-> L0..L10), frontmatter & 9 headings verified"
    h_ok = "12/12 ADR markdown files verified byte-for-byte SHA-256 parity"
    return (
        (
            "adr_12_bounded_bijection_and_madr4",
            madr_ok,
            m_ok if madr_ok else "; ".join(madr_errors),
        ),
        ("adr_files_sha256_parity", hash_ok, h_ok if hash_ok else "; ".join(hash_errors)),
    )


def _load_json_dict(
    path: Path, label: str, err: Any, *, non_empty: bool = False, loader: Any = None
) -> dict[str, Any] | None:
    if not path.is_file():
        err(f"missing {label}")
        return None
    fn, kind = (loader, "TOML") if loader else (json.loads, "JSON")
    try:
        raw = fn(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, tomllib.TOMLDecodeError) as exc:
        err(f"{label} invalid {kind}: {exc}")
        return None
    if not isinstance(raw, dict) or (non_empty and not raw):
        err(f"{label} must be a {'non-empty ' if non_empty else ''}{kind} object")
        return None
    return raw


def check_repo_hygiene_ratchet(repo_root: Path) -> tuple[str, bool, str]:
    """Gate [15] repo_hygiene_and_anti_bloat_ratchet."""
    errors: list[str] = []
    err = errors.append

    # 1. AGENTS.md <= 45 lines and <= 1,600 chars
    agents_md, agents_lines, agents_chars = repo_root / "AGENTS.md", 0, 0
    if not agents_md.is_file():
        err("AGENTS.md missing at repo root")
    else:
        agents_text = agents_md.read_text(encoding="utf-8")
        agents_lines, agents_chars = len(agents_text.splitlines()), len(agents_text)
        if agents_lines > AGENTS_MD_MAX_LINES:
            err(f"AGENTS.md has {agents_lines} lines > {AGENTS_MD_MAX_LINES}")
        if agents_chars > AGENTS_MD_MAX_CHARS:
            err(f"AGENTS.md has {agents_chars} chars > {AGENTS_MD_MAX_CHARS}")

    # 2. Every .agents/skills/*/SKILL.md has valid frontmatter, name==folder, description <= 1,024 chars
    skills_dir = repo_root / ".agents" / "skills"
    skill_files = sorted(skills_dir.glob("*/SKILL.md")) if skills_dir.is_dir() else []
    if not skill_files:
        err("no .agents/skills/*/SKILL.md found")
    for sf in skill_files:
        srel = sf.relative_to(repo_root)
        fm, fm_err = parse_yaml_frontmatter(sf.read_bytes().decode("utf-8"))
        if fm is None:
            err(f"{srel}: {fm_err}")
            continue
        if (name := fm.get("name")) != sf.parent.name:
            err(f"{srel}: frontmatter name={name!r} != dir {sf.parent.name!r}")
        desc = fm.get("description")
        if not isinstance(desc, str) or not desc.strip():
            err(f"{srel}: missing/empty description")
        elif len(desc) > SKILL_DESC_MAX_CHARS:
            err(f"{srel}: description length {len(desc)} > {SKILL_DESC_MAX_CHARS}")

    # 3. Every .agents/rules/*.md has snake_case trigger: and size <= 24,000 bytes
    rules_dir = repo_root / ".agents" / "rules"
    rule_files = sorted(rules_dir.glob("*.md")) if rules_dir.is_dir() else []
    if not rule_files:
        err("no .agents/rules/*.md found")
    for rf in rule_files:
        rrel = rf.relative_to(repo_root)
        if (size_bytes := rf.stat().st_size) > RULE_FILE_MAX_BYTES:
            err(f"{rrel}: size {size_bytes}B > {RULE_FILE_MAX_BYTES}B")
        fm, fm_err = parse_yaml_frontmatter(rf.read_bytes().decode("utf-8"))
        if fm is None:
            err(f"{rrel}: {fm_err}")
            continue
        trigger = fm.get("trigger")
        if not isinstance(trigger, str) or trigger not in VALID_RULE_TRIGGERS:
            err(
                f"{rrel}: invalid/non-snake_case trigger={trigger!r} "
                f"(expected one of {sorted(VALID_RULE_TRIGGERS)})"
            )

    # 4. .agents/hooks.json parses cleanly as JSON object
    _load_json_dict(repo_root / ".agents" / "hooks.json", ".agents/hooks.json", err, non_empty=True)

    # 5. Zero unexpanded tilde deny rules across explicit non-secret owned .agents JSON allowlist
    for rel_json in OWNED_AGENTS_JSON_FILES:
        jf = resolve_safe_repo_path(repo_root, rel_json)
        if jf is None or not jf.is_file() or _is_secret_path(jf):
            err(f"missing or forbidden owned config {rel_json!r}")
        elif re.search(r"\(\s*~/", jf.read_text(encoding="utf-8")):
            err(f"{rel_json}: contains unexpanded tilde rule '(~/'")

    # 6. Programmatic SLOC caps (thin-adapter hooks <= 220 SLOC; workflow <= 300; governance verifiers scoped explicitly)
    sloc_summary: list[str] = []
    for rel_py, max_sloc, role in RUNTIME_SLOC_CAPS:
        pf = resolve_safe_repo_path(repo_root, rel_py)
        if pf is None or not pf.is_file():
            err(f"missing runtime Python file for SLOC check: {rel_py!r}")
            continue
        sloc = _count_python_sloc(pf)
        sloc_summary.append(f"{pf.name}={sloc}/{max_sloc}")
        if sloc > max_sloc:
            err(f"{rel_py} ({role}): {sloc} SLOC exceeds cap {max_sloc}")

    ok = not errors
    ok_h = (
        f"AGENTS.md ({agents_lines}L/{agents_chars}c), {len(skill_files)} skill(s) <=1024c, "
        f"{len(rule_files)} rule(s) snake_case <=24KB, .agents/hooks.json valid, "
        f"0 tilde deny rules ({len(OWNED_AGENTS_JSON_FILES)} owned JSONs), SLOC ok ({', '.join(sloc_summary)})"
    )
    return ("repo_hygiene_and_anti_bloat_ratchet", ok, ok_h if ok else "; ".join(errors))


def _collect_nav_targets(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, (list, dict)):
        vals = node.values() if isinstance(node, dict) else node
        return [t for item in vals for t in _collect_nav_targets(item)]
    return []


def _is_test_py(rel: str) -> bool:
    return rel.startswith("tests/") and Path(rel).name.startswith("test_")


def _discover_non_test_py_files(repo_root: Path, err: Any) -> set[str] | None:
    if (repo_root / ".git").exists():
        if not (git_bin := shutil.which("git")):
            return err("git unavailable for tracked .py provenance check")
        try:
            git_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            cmd = [git_bin, "-C", str(repo_root), "ls-files", "-z"]
            proc = subprocess.run(cmd, capture_output=True, text=True, env=git_env, check=False)
        except OSError as exc:
            return err(f"git ls-files -z failed ({exc})")
        if proc.returncode != 0:
            return err(f"git ls-files -z failed (rc={proc.returncode})")
        return {p for p in proc.stdout.split("\0") if p.endswith(".py") and not _is_test_py(p)}
    skip, found = {".git", "__pycache__", "site", ".pytest_cache", ".ruff_cache"}, set()
    for dp, dns, fns in os.walk(repo_root, followlinks=False):
        dns[:] = [d for d in dns if d not in skip and not d.startswith(".venv")]
        found.update(
            rel
            for fn in fns
            if fn.endswith(".py")
            and not _is_test_py(rel := (Path(dp) / fn).relative_to(repo_root).as_posix())
        )
    return found


def check_upstream_registry_and_map_parity(
    manifest: dict[str, Any], repo_root: Path
) -> tuple[str, bool, str]:
    """Gate [16] upstream_registry_and_map_parity."""
    errors: list[str] = []
    err = errors.append
    reg_entries = manifest.get("clean_install_registry", {}).get("entries", [])
    manifest_layers_by_id, manifest_entries_by_id = {}, {}
    for entry in reg_entries if isinstance(reg_entries, list) else ():
        if isinstance(entry, dict) and entry.get("id"):
            wid = str(entry["id"])
            manifest_layers_by_id[wid] = str(entry.get("layer", ""))
            manifest_entries_by_id[wid] = entry
            if (icmd := str(entry.get("install_command", "")).strip()) and (
                sh_err := _check_install_command_shell_hygiene(icmd)
            ) is not None:
                err(f"clean_install_registry ({wid}) install_command: {sh_err}")

    # 1. UPSTREAM.md 1:1 parity with manifest clean_install_registry (layer, pinned_version, URL, SPDX)
    upstream_md, upstream_layers_by_id = repo_root / "UPSTREAM.md", {}
    if not upstream_md.is_file():
        err("UPSTREAM.md missing at repo root")
    else:
        for lineno, raw_line in enumerate(upstream_md.read_text("utf-8").splitlines(), start=1):
            if not (stripped := raw_line.strip()).startswith("| **L"):
                continue
            pfx = f"UPSTREAM.md:{lineno}"
            if not (match := UPSTREAM_ROW_RE.match(stripped)):
                err(f"{pfx}: malformed layer table row")
                continue
            layer, wid, url, spdx, pver, role = match.groups()
            sc, pv = spdx.strip(), pver.strip()
            if wid in upstream_layers_by_id:
                err(f"{pfx}: duplicate winner id {wid!r}")
                continue
            if not HTTPS_RE.match(url):
                err(f"{pfx}: invalid HTTPS URL {url!r}")
            if sc not in VALID_SPDX_LICENSES:
                err(f"{pfx}: unrecognized SPDX license {sc!r} for {wid!r}")
            if wid == "l4_orca_cli" and sc != "MIT":
                err(f"{pfx}: l4_orca_cli SPDX must be 'MIT', got {sc!r}")
            if not pv or PLACEHOLDER_RE.search(pv):
                err(f"{pfx}: unpinned/placeholder version {pv!r}")
            if not role.strip():
                err(f"{pfx}: empty role for {wid!r}")
            upstream_layers_by_id[wid] = layer
            if (me := manifest_entries_by_id.get(wid)) is not None:
                mv, mu = (str(me.get(k, "")).strip() for k in ("pinned_version", "official_url"))
                if pv != mv:
                    err(f"{pfx} version drift for {wid!r}: UPSTREAM.md={pv!r} != manifest={mv!r}")
                if url != mu:
                    err(f"{pfx} URL drift for {wid!r}: UPSTREAM.md={url!r} != manifest={mu!r}")
        if missing_up := sorted(set(manifest_layers_by_id) - set(upstream_layers_by_id)):
            err(f"UPSTREAM.md missing manifest winner IDs: {missing_up}")
        if extra_up := sorted(set(upstream_layers_by_id) - set(manifest_layers_by_id)):
            err(f"UPSTREAM.md contains undocumented winner IDs: {extra_up}")
        for wid, exp_l in manifest_layers_by_id.items():
            if (obs_l := upstream_layers_by_id.get(wid)) is not None and obs_l != exp_l:
                err(f"UPSTREAM.md layer mismatch for {wid!r}: {obs_l!r} != {exp_l!r}")

    # 2. upstream-map.toml 1:1 bijection over ALL tracked non-test .py files
    tracked_py = _discover_non_test_py_files(repo_root, err)
    adapter_paths, template_paths, mirror_py = set(), set(), set()
    um, upstream_map_path = "upstream-map.toml", repo_root / "upstream-map.toml"
    if not upstream_map_path.is_file():
        err(f"{um} missing at repo root")
    else:
        map_data = _load_json_dict(upstream_map_path, um, err, loader=tomllib.loads) or {}
        osi_spdx, downstream_ids = VALID_SPDX_LICENSES - {"Proprietary"}, set()
        raw_ds = map_data.get("downstream_osi_upstreams", {})
        if not isinstance(raw_ds, dict):
            err(f"{um} [downstream_osi_upstreams] must be a table")
        else:
            dks = "package pinned_version spdx official_url adr".split()
            for did, dentry in sorted(raw_ds.items()):
                dpfx = f"{um} downstream_osi_upstreams.{did}"
                if not isinstance(dentry, dict):
                    err(f"{dpfx}: not a table")
                    continue
                pkg, pver, spdx, durl, dadr = (str(dentry.get(k, "")).strip() for k in dks)
                n0 = len(errors)
                if did in manifest_layers_by_id:
                    err(f"{dpfx}: collides with active winner")
                if not pkg or not pver or PLACEHOLDER_RE.search(pver):
                    err(f"{dpfx}: invalid package/version")
                if spdx not in osi_spdx:
                    err(f"{dpfx}: non-OSI SPDX {spdx!r}")
                if not HTTPS_RE.match(durl):
                    err(f"{dpfx}: invalid HTTPS URL {durl!r}")
                if dadr not in VALID_ADR_IDS:
                    err(f"{dpfx}: invalid adr {dadr!r}")
                if len(errors) == n0:
                    downstream_ids.add(str(did))

        seen_all: set[str] = set()
        ekeys = "path layer adr upstream_contract adapter_boundary non_duplication_proof verification_command".split()

        def _check_sec(sec: str, valid_w: set[str], pfxs: tuple[str, ...]) -> set[str]:
            entries, out = map_data.get(sec), set()
            if not isinstance(entries, list) or not entries:
                err(f"{um} missing non-empty [[{sec}]] table array")
                return out
            for idx, entry in enumerate(entries):
                if not isinstance(entry, dict):
                    err(f"{um} {sec}[{idx}]: not a table")
                    continue
                rp, layer, adr, contract, boundary, non_dup, vcmd = (
                    str(entry.get(k, "")).strip() for k in ekeys
                )
                wins, res = entry.get("upstream_winners"), resolve_safe_repo_path(repo_root, rp)
                if res is None or not res.is_file() or (repo_root / rp).is_symlink():
                    err(f"{um} {sec}[{idx}]: missing/unsafe path {rp!r}")
                elif not rp.startswith(pfxs):
                    err(f"{um} {sec}[{idx}]: path {rp!r} outside allowed prefix")
                elif rp in seen_all:
                    err(f"{um} {sec}[{idx}]: duplicate path {rp!r}")
                else:
                    seen_all.add(rp)
                    out.add(rp)
                if layer not in EXPECTED_LAYERS:
                    err(f"{um} ({rp}): invalid layer {layer!r}")
                if adr not in VALID_ADR_IDS:
                    err(f"{um} ({rp}): invalid adr {adr!r}")
                if not isinstance(wins, list) or not wins:
                    err(f"{um} ({rp}): missing/empty upstream_winners")
                elif bad_w := [w for w in wins if not isinstance(w, str) or w not in valid_w]:
                    err(f"{um} ({rp}): unknown upstream winner {bad_w[0]!r}")
                if not HTTPS_RE.match(contract):
                    err(f"{um} ({rp}): invalid upstream_contract {contract!r}")
                if not boundary or not non_dup or not vcmd:
                    err(f"{um} ({rp}): missing boundary/non_duplication_proof/verification_command")
            return out

        active_ids = set(manifest_layers_by_id)
        pfxs = tuple(f"{d}/" for d in RUNTIME_PY_DIRS)
        adapter_paths = _check_sec("adapters", active_ids, pfxs)
        all_w = active_ids | downstream_ids
        template_paths = _check_sec("consumer_templates", all_w, ("templates/consumers/",))
        for src_rel, dst_rel in PLUGIN_SYNC_PAIRS:
            if not dst_rel.endswith(".py"):
                continue
            sp = resolve_safe_repo_path(repo_root, src_rel)
            dp = resolve_safe_repo_path(repo_root, dst_rel)
            bad_p = not (sp and dp and sp.is_file() and dp.is_file())
            if src_rel not in adapter_paths:
                err(f"plugin mirror {dst_rel!r} source {src_rel!r} missing from [[adapters]]")
            elif bad_p or (repo_root / dst_rel).is_symlink():
                err(f"plugin mirror missing/unsafe: {src_rel!r} -> {dst_rel!r}")
            elif compute_file_sha256(sp) != compute_file_sha256(dp):
                err(f"plugin mirror byte-parity drift: {src_rel!r} != {dst_rel!r}")
            else:
                mirror_py.add(dst_rel)

        accounted_py = adapter_paths | mirror_py | template_paths
        if tracked_py is not None:
            if unmapped := sorted(tracked_py - accounted_py):
                err(f"tracked non-test .py files missing from {um}: {unmapped}")
            if extra := sorted(accounted_py - tracked_py):
                err(f"{um} paths outside tracked non-test .py set: {extra}")

    ok, tot = not errors, len(tracked_py) if tracked_py is not None else 0
    n_a, n_m, n_t = len(adapter_paths), len(mirror_py), len(template_paths)
    ok_msg = f"UPSTREAM.md {len(upstream_layers_by_id)}/{len(manifest_layers_by_id)} manifest winners (SPDX + HTTPS verified); {um} {n_a} adapters + {n_m} plugin mirrors + {n_t} consumer_templates = {n_a + n_m + n_t}/{tot} tracked non-test .py exact 1:1 bijection"
    return ("upstream_registry_and_map_parity", ok, ok_msg if ok else "; ".join(errors))


def _parse_orca_inline_string(raw_val: str) -> tuple[str | None, str | None]:
    """Parse an inline YAML scalar and require a valid non-empty string."""
    s = raw_val.strip()
    if not s or s.startswith("#"):
        return (None, "empty value")
    if s[0] in {'"', "'"}:
        quote, chars, idx, closed = s[0], [], 1, False
        while idx < len(s):
            ch = s[idx]
            if quote == '"' and ch == "\\" and idx + 1 < len(s):
                chars.append(s[idx + 1])
                idx += 2
            elif quote == "'" and ch == "'" and s[idx + 1 : idx + 2] == "'":
                chars.append("'")
                idx += 2
            elif ch == quote:
                closed, idx = True, idx + 1
                break
            else:
                chars.append(ch)
                idx += 1
        if not closed:
            return (None, "unterminated quoted string")
        trailing = s[idx:].strip()
        if trailing and not trailing.startswith("#"):
            return (None, f"unexpected trailing content {trailing!r}")
        return (inner, None) if (inner := "".join(chars).strip()) else (None, "empty string")
    if not (val := re.split(r"\s+#", s, maxsplit=1)[0].strip()):
        return (None, "empty value")
    if val.startswith(("[", "{", "-", "!", "&", "*")):
        return (None, f"non-string YAML value {val!r}")
    if val.lower() in YAML_NON_STRING_LITERALS or YAML_NUMBER_RE.match(val):
        return (None, f"non-string YAML scalar {val!r}")
    return (val, None)


def _parse_orca_inline_list(raw_val: str) -> tuple[list[str] | None, str | None]:
    """Parse an inline YAML flow sequence `[a, b]` of non-empty strings."""
    s = raw_val.strip()
    if not s.startswith("["):
        return (None, "expected '['")
    parts, buf, quote, idx, closed = [], [], None, 1, False
    while idx < len(s):
        ch = s[idx]
        if quote:
            buf.append(ch)
            is_esc = (quote == '"' and ch == "\\") or (
                quote == "'" and ch == "'" == s[idx + 1 : idx + 2]
            )
            if is_esc and idx + 1 < len(s):
                buf.append(s[idx + 1])
                idx += 2
                continue
            if ch == quote:
                quote = None
        elif ch in {'"', "'"}:
            quote = ch
            buf.append(ch)
        elif ch == ",":
            parts.append("".join(buf))
            buf = []
        elif ch == "]":
            closed, idx = True, idx + 1
            break
        else:
            buf.append(ch)
        idx += 1
    if not closed or quote is not None:
        return (None, "unterminated inline list")
    if (trailing := s[idx:].strip()) and not trailing.startswith("#"):
        return (None, f"unexpected trailing content {trailing!r}")
    tail = "".join(buf)
    if not parts and not tail.strip():
        return ([], None)
    if tail.strip() or not parts:
        parts.append(tail)
    out: list[str] = []
    for raw_item in parts:
        ival, ierr = _parse_orca_inline_string(raw_item)
        if ierr is not None or ival is None:
            return (None, f"invalid list item ({ierr})")
        out.append(ival)
    return (out, None)


ORCA_KEY_LINE_RE = re.compile(r"""^(['"]?)([A-Za-z0-9_-]+)\1\s*:(?:\s+(.*)|\s*)$""")


def _load_orca_yaml_pyyaml(orca_text: str) -> tuple[bool, Any, list[str]]:
    """Parse orca.yaml via PyYAML SafeLoader + duplicate-key detection when available."""
    try:
        yaml_mod = importlib.import_module("yaml")
        yaml_resolver = importlib.import_module("yaml.resolver")
    except ModuleNotFoundError:
        return (False, None, [])
    dup_errors: list[str] = []
    strict_loader = type("_StrictOrcaYamlLoader", (yaml_mod.SafeLoader,), {})

    def _construct_unique(loader: Any, node: Any, deep: bool = False) -> dict[Any, Any]:
        mapping: dict[Any, Any] = {}
        for key_node, val_node in node.value:
            key = loader.construct_object(key_node, deep=deep)
            if key in mapping:
                scope = "top-level key" if key_node.start_mark.column == 0 else "scripts subkey"
                dup_errors.append(
                    f"orca.yaml:{key_node.start_mark.line + 1}: duplicate {scope} {key!r}"
                )
            mapping[key] = loader.construct_object(val_node, deep=deep)
        return mapping

    strict_loader.add_constructor(yaml_resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique)
    try:
        return (True, yaml_mod.load(orca_text, Loader=strict_loader), dup_errors)
    except Exception as exc:
        return (True, None, [f"orca.yaml: invalid YAML syntax ({exc})"])


def _load_orca_yaml_stdlib(orca_text: str) -> tuple[dict[str, Any], list[str]]:
    """Strict stdlib YAML block-mapping parser enforcing sibling indentation and duplicate bans."""
    doc, errors, current_top = {}, [], None
    nested_indent: dict[str, int] = {}
    active_block: tuple[str, str, int, int | None] | None = None
    active_list: tuple[str, str, int] | None = None
    block_lines: dict[tuple[str, str], list[str]] = {}
    err = errors.append

    for lineno, raw_line in enumerate(orca_text.splitlines(), start=1):
        if "\t" in raw_line:
            err(f"orca.yaml:{lineno}: tab indentation is invalid YAML")
            continue
        stripped, indent = raw_line.strip(), len(raw_line) - len(raw_line.lstrip(" "))
        if active_block is not None:
            bp, bk, bi, bmin = active_block
            if not stripped:
                continue
            if indent > bi:
                if bmin is not None and indent < bmin:
                    err(f"orca.yaml:{lineno}: {bp}.{bk} block indent {indent} < {bmin}")
                block_lines[(bp, bk)].append(raw_line[bi + 1 :])
                continue
            active_block = None
        if not stripped or stripped.startswith("#"):
            continue
        if active_list is not None:
            lp, lk, li = active_list
            if (
                indent > li
                and stripped.startswith("-")
                and (len(stripped) == 1 or stripped[1] == " ")
            ):
                ival, ierr = _parse_orca_inline_string(stripped[1:])
                if ierr is not None or ival is None:
                    err(f"orca.yaml:{lineno}: {lp}.{lk} item requires string ({ierr})")
                else:
                    doc[lp][lk].append(ival)
                continue
            active_list = None
        if indent == 0:
            if not (m_top := ORCA_KEY_LINE_RE.match(raw_line)):
                err(f"orca.yaml:{lineno}: unparseable top-level key")
                current_top = None
                continue
            key, rest = m_top.group(2), m_top.group(3) or ""
            if key in doc:
                err(f"orca.yaml:{lineno}: duplicate top-level key {key!r}")
            current_top = key
            if key in {"scripts", "worktree"}:
                rc = re.split(r"(?:^|\s+)#", rest.strip(), maxsplit=1)[0].strip()
                if rc and rc != "{}":
                    err(f"orca.yaml:{lineno}: {key} must be a YAML mapping, not {rc!r}")
                    doc.setdefault(key, rc)
                else:
                    doc.setdefault(key, {})
            else:
                val, verr = _parse_orca_inline_string(rest)
                if verr is not None or val is None:
                    if key == "setupAgentStartupPolicy":
                        err(f"orca.yaml:{lineno}: setupAgentStartupPolicy requires string ({verr})")
                    doc.setdefault(key, None)
                else:
                    doc.setdefault(key, val)
        elif current_top not in {"scripts", "worktree"}:
            err(f"orca.yaml:{lineno}: unexpected indented content under {current_top or 'root'}")
        elif not isinstance(doc.get(current_top), dict):
            err(f"orca.yaml:{lineno}: {current_top} is not a YAML mapping")
        else:
            exp_i = nested_indent.setdefault(current_top, indent)
            if indent != exp_i:
                err(
                    f"orca.yaml:{lineno}: inconsistent sibling indentation under {current_top} (got {indent}, expected {exp_i})"
                )
                continue
            if not (m_sub := ORCA_KEY_LINE_RE.match(raw_line[indent:])):
                err(f"orca.yaml:{lineno}: invalid entry under {current_top} mapping")
                continue
            skey, srest, target_map = m_sub.group(2), m_sub.group(3) or "", doc[current_top]
            if skey in target_map:
                err(f"orca.yaml:{lineno}: duplicate {current_top} subkey {skey!r}")
            srest_nc = re.split(r"(?:^|\s+)#", srest.strip(), maxsplit=1)[0].strip()
            if (current_top, skey) == ("worktree", "sharedDirectories") and (
                srest_nc == "" or srest.lstrip().startswith("[")
            ):
                if srest_nc == "":
                    target_map.setdefault(skey, [])
                    active_list = (current_top, skey, indent)
                else:
                    lval, lerr = _parse_orca_inline_list(srest)
                    if lerr is not None or lval is None:
                        err(f"orca.yaml:{lineno}: worktree.sharedDirectories ({lerr})")
                        target_map.setdefault(skey, None)
                    else:
                        target_map.setdefault(skey, lval)
            elif YAML_BLOCK_SCALAR_RE.match(srest_nc):
                digits = "".join(ch for ch in srest_nc if ch.isdigit())
                active_block = (current_top, skey, indent, indent + int(digits) if digits else None)
                block_lines[(current_top, skey)] = []
                target_map.setdefault(skey, "")
            else:
                sval, serr = _parse_orca_inline_string(srest)
                if serr is not None or sval is None:
                    err(f"orca.yaml:{lineno}: {current_top}.{skey} requires string ({serr})")
                    target_map.setdefault(skey, None)
                else:
                    target_map.setdefault(skey, sval)

    for (bp, bk), lines in block_lines.items():
        if joined := "\n".join(lines).strip():
            doc[bp][bk] = joined
        else:
            err(f"orca.yaml: {bp}.{bk} block scalar is empty")
    return (doc, errors)


def _is_valid_orca_shared_dir(raw: object) -> bool:
    """Match Orca 1.4.285 worktree.sharedDirectories safe relative path contract."""
    if not isinstance(raw, str) or not raw.strip():
        return False
    norm = raw.strip().replace("\\", "/").removeprefix("./").rstrip("/")
    if not norm or norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
        return False
    return not any(seg in {"", ".", "..", ".git"} for seg in norm.split("/"))


def _validate_orca_yaml_doc(doc: Any, errors: list[str]) -> list[str]:
    """Validate parsed orca.yaml mapping against strict 3-key + type + duplicate invariants."""
    if not isinstance(doc, dict) or not doc:
        return errors or ["orca.yaml declares no valid top-level mapping"]
    err, p = errors.append, "orca.yaml"
    for key in doc:
        if key == "defaultTabs":
            err(f"{p} must not declare forbidden 'defaultTabs:' key")
        elif key not in ORCA_ALLOWED_TOP_KEYS:
            err(f"{p}: unknown top-level key {key!r} (allowed: {sorted(ORCA_ALLOWED_TOP_KEYS)})")
    if "setupAgentStartupPolicy" not in doc:
        err(f"{p}: missing required lifecycle key 'setupAgentStartupPolicy'")
    elif not isinstance(pval := doc["setupAgentStartupPolicy"], str) or not pval.strip():
        if not any("setupAgentStartupPolicy" in e for e in errors):
            err(f"{p}: setupAgentStartupPolicy requires a non-empty string")
    elif pval not in ORCA_ALLOWED_STARTUP_POLICIES:
        err(
            f"{p}: invalid setupAgentStartupPolicy {pval!r} (allowed: {sorted(ORCA_ALLOWED_STARTUP_POLICIES)})"
        )
    if "scripts" not in doc:
        err(f"{p}: missing required top-level key 'scripts'")
    elif not isinstance(scripts_val := doc.get("scripts"), dict):
        if not any("scripts must be a YAML mapping" in e for e in errors):
            err(f"{p}: scripts must be a YAML mapping")
    else:
        al_s = sorted(ORCA_ALLOWED_SCRIPT_KEYS)
        for skey in scripts_val:
            if skey not in ORCA_ALLOWED_SCRIPT_KEYS:
                err(f"{p}: unknown scripts subkey {skey!r} (allowed: {al_s})")
        for rk in al_s:
            if rk not in scripts_val:
                err(f"{p}: missing required lifecycle key 'scripts.{rk}'")
            elif (not isinstance(scripts_val[rk], str) or not scripts_val[rk].strip()) and not any(
                f"scripts.{rk}" in e for e in errors
            ):
                err(f"{p}: scripts.{rk} requires a non-empty string")
    if "worktree" in doc:
        if not isinstance(wt_val := doc["worktree"], dict):
            if not any("worktree must be a YAML mapping" in e for e in errors):
                err(f"{p}: worktree must be a YAML mapping")
        else:
            al_w = sorted(ORCA_ALLOWED_WORKTREE_KEYS)
            for wkey, wval in wt_val.items():
                if wkey not in ORCA_ALLOWED_WORKTREE_KEYS:
                    err(f"{p}: unknown worktree subkey {wkey!r} (allowed: {al_w})")
                elif not (
                    isinstance(wval, list)
                    and len(wval) <= 100
                    and all(_is_valid_orca_shared_dir(i) for i in wval)
                ):
                    err(
                        f"{p}: worktree.sharedDirectories must be a list of <=100 safe relative paths"
                    )
    return errors


def _validate_orca_yaml(orca_text: str) -> list[str]:
    """Validate minimal upstream-parsed orca.yaml lifecycle keys, structure, types, and duplicates."""
    if not orca_text.strip():
        return ["orca.yaml is empty"]
    used_pyyaml, doc, parse_errors = _load_orca_yaml_pyyaml(orca_text)
    if not used_pyyaml:
        doc, parse_errors = _load_orca_yaml_stdlib(orca_text)
    return _validate_orca_yaml_doc(doc, parse_errors)


def check_repo_scaffolding_and_portal_integrity(repo_root: Path) -> tuple[str, bool, str]:
    """Gate [17] repo_scaffolding_and_portal_integrity."""
    errors: list[str] = []
    err = errors.append

    for rel_file in REQUIRED_REPO_SCAFFOLDING_FILES:
        if (rp := resolve_safe_repo_path(repo_root, rel_file)) is None or not rp.is_file():
            err(f"missing required repo scaffolding file {rel_file!r}")
    check_sh = repo_root / "scripts" / "check.sh"
    if check_sh.is_file() and not os.access(check_sh, os.X_OK):
        err("scripts/check.sh is not executable (+x required)")
    if (gitleaks_toml := repo_root / ".gitleaks.toml").is_file():
        _load_json_dict(gitleaks_toml, ".gitleaks.toml", err, loader=tomllib.loads)
    if (orca_yaml := repo_root / "orca.yaml").is_file():
        errors.extend(_validate_orca_yaml(orca_yaml.read_text(encoding="utf-8")))

    nav_targets: list[str] = []
    if (zensical_toml := repo_root / "zensical.toml").is_file():
        zdata = _load_json_dict(zensical_toml, "zensical.toml", err, loader=tomllib.loads) or {}
        project = zdata.get("project", {})
        if not isinstance(project, dict):
            err("zensical.toml missing [project] table")
        elif not isinstance(nav := project.get("nav"), list) or not nav:
            err("zensical.toml missing non-empty project.nav list")
        else:
            docs_dir = str(project.get("docs_dir", "docs")).strip()
            if not (nav_targets := _collect_nav_targets(nav)):
                err("zensical.toml project.nav resolved 0 document paths")
            for target in nav_targets:
                doc_rel = f"{docs_dir}/{target}"
                dp = resolve_safe_repo_path(repo_root, doc_rel)
                if dp is None or not dp.is_file():
                    err(f"zensical.toml nav target missing on disk: {doc_rel!r}")

    workflows_dir = repo_root / ".github" / "workflows"
    wfs = [p for p in workflows_dir.glob("*.y*ml") if p.is_file() and p.suffix in {".yml", ".yaml"}]
    workflow_files = sorted(wfs) if workflows_dir.is_dir() else []
    if not workflow_files:
        err("no .github/workflows/*.yml files found")
    for wf_path in workflow_files:
        wf_rel, has_harden_runner = wf_path.relative_to(repo_root).as_posix(), False
        wf_lines = wf_path.read_text(encoding="utf-8").splitlines()
        for lineno, raw_line in enumerate(wf_lines, start=1):
            if not (s := raw_line.strip()) or s.startswith("#"):
                continue
            if not (match := WORKFLOW_USES_RE.match(raw_line.split("#", 1)[0])):
                continue
            target = match.group(1).strip().strip('"').strip("'")
            if HARDEN_RUNNER_RE.match(target):
                has_harden_runner = True
            if target.startswith("./"):
                continue
            if target.startswith("docker://"):
                if not DOCKER_SHA_PIN_RE.match(target):
                    err(f"{wf_rel}:{lineno}: docker uses target {target!r} must pin @sha256:")
            elif not WORKFLOW_SHA_PIN_RE.match(target):
                err(f"{wf_rel}:{lineno}: unpinned uses target {target!r} (40-char SHA required)")
        if not has_harden_runner:
            err(f"{wf_rel}: missing active 40-char SHA-pinned step-security/harden-runner")

    ok = not errors
    ok_scaf = f"{len(REQUIRED_REPO_SCAFFOLDING_FILES)}/{len(REQUIRED_REPO_SCAFFOLDING_FILES)} repo scaffolding & GitHub governance files present, scripts/check.sh executable, .gitleaks.toml valid, orca.yaml clean (no defaultTabs), {len(workflow_files)}/{len(workflow_files)} workflows 40-char SHA-pinned + harden-runner, zensical.toml {len(nav_targets)}/{len(nav_targets)} nav docs verified"
    return ("repo_scaffolding_and_portal_integrity", ok, ok_scaf if ok else "; ".join(errors))


def check_agy_practice_plugin_and_zero_wrapper_contract(
    repo_root: Path, manifest: dict[str, Any] | None = None
) -> tuple[str, bool, str]:
    """Gate [18] agy_practice_plugin_and_zero_wrapper_contract."""
    errors: list[str] = []
    err, p = errors.append, PLUGIN_ROOT_REL
    plugin_root = repo_root / p

    # 18.1 Plugin manifest schema & metadata contract
    pj = f"{p}/plugin.json"
    plugin_meta = _load_json_dict(plugin_root / "plugin.json", pj, err) or {}

    if plugin_meta:
        if unknown_keys := sorted(set(plugin_meta) - PLUGIN_ALLOWED_KEYS):
            err(f"{pj} has unknown keys: {unknown_keys}")
        if plugin_meta.get("$schema") != "https://antigravity.google/schemas/v1/plugin.json":
            err(f"{pj} $schema must be 'https://antigravity.google/schemas/v1/plugin.json'")
        pname, dname = str(plugin_meta.get("name", "")), str(plugin_meta.get("displayName", ""))
        if not PLUGIN_NAME_RE.match(pname):
            err(f"{pj} invalid kebab-case name {pname!r}")
        for label, txt in (("name", pname), ("displayName", dname)):
            if any(txt.lower().startswith(pf) for pf in PLUGIN_FORBIDDEN_BRAND_PREFIXES):
                err(f"{pj} {label} {txt!r} uses forbidden prefix")
        if not dname:
            err(f"{pj} missing displayName")
        elif dname.lower().endswith(("plugin", "mcp")):
            err(f"{pj} displayName {dname!r} uses forbidden suffix")
        repo_url, logo_rel = plugin_meta.get("repository"), str(plugin_meta.get("logo", ""))
        if not isinstance(repo_url, str) or not HTTPS_RE.match(repo_url):
            err(f"{pj} repository must be a plain HTTPS string")
        logo_path = resolve_safe_repo_path(plugin_root, logo_rel)
        if not logo_rel or logo_path is None or not logo_path.is_file():
            err(f"{pj} missing bundled logo {logo_rel!r}")
        prompts = plugin_meta.get("suggestedPrompts")
        ok_pr = isinstance(prompts, list) and 1 <= len(prompts) <= 3
        if not ok_pr or not all(isinstance(x, str) and x.strip() for x in prompts):
            err(f"{pj} suggestedPrompts must have 1..3 non-empty strings")

    if not (plugin_root / "README.md").is_file():
        err(f"missing {p}/README.md")

    # 18.2 Strict native layout & zero shadow / always-on files
    for forbidden_rel in PLUGIN_FORBIDDEN_SHADOW_PATHS:
        if (plugin_root / forbidden_rel).exists():
            err(f"{p}/{forbidden_rel} is forbidden in native AGY plugin")

    # 18.3 Opt-in root hooks.json contract & executable ./scripts/*.py
    hooks_data = _load_json_dict(plugin_root / "hooks.json", f"{p}/hooks.json", err, non_empty=True)
    hook_group_count = len(hooks_data) if hooks_data else 0
    if hooks_data:
        for gname, gbody in hooks_data.items():
            if not isinstance(gbody, dict):
                err(f"{p}/hooks.json group {gname!r} must be an object")
            elif gbody.get("enabled") is not False:
                err(f'{p}/hooks.json group {gname!r} must ship opt-in ("enabled": false)')
        for _path, text in _walk_strings(hooks_data, "hooks"):
            for sm in re.finditer(r"\./(scripts/[A-Za-z0-9_.-]+\.py)\b", text):
                sp = resolve_safe_repo_path(plugin_root, script_rel := sm.group(1))
                if sp is None or not sp.is_file():
                    err(f"{p}/hooks.json references missing {script_rel!r}")
                elif not os.access(sp, os.X_OK):
                    err(f"{p}/{script_rel} must be executable (chmod 0755)")

    # 18.4 Progressive rules, Grade-A skills & least-privilege role-bound subagents
    rdir, sdir, adir = plugin_root / "rules", plugin_root / "skills", plugin_root / "agents"
    plugin_rules = sorted(rdir.glob("*.md")) if rdir.is_dir() else []
    if not plugin_rules:
        err(f"no progressive rules found under {p}/rules/*.md")

    def _parse_plugin_md(path: Path, *, strict_lt: bool = False) -> dict[str, Any] | None:
        rel, txt = path.relative_to(repo_root), path.read_bytes().decode("utf-8")
        sz = path.stat().st_size
        cap = "24,000B body cap" if strict_lt else f"{RULE_FILE_MAX_BYTES}B"
        if (sz >= RULE_FILE_MAX_BYTES) if strict_lt else (sz > RULE_FILE_MAX_BYTES):
            err(f"{rel}: exceeds {cap}")
        if HTML_COMMENT_RE.search(txt):
            err(f"{rel}: contains HTML comment")
        fm, fm_err = parse_yaml_frontmatter(txt)
        if fm is None:
            err(f"{rel}: {fm_err}")
        return fm

    for rf in plugin_rules:
        if (fm := _parse_plugin_md(rf)) is None:
            continue
        rel, trig = rf.relative_to(repo_root), fm.get("trigger")
        if not isinstance(trig, str) or trig not in PLUGIN_ALLOWED_RULE_TRIGGERS:
            err(f"{rel}: invalid progressive trigger={trig!r}")
        if trig == "glob" and not (isinstance(g := fm.get("globs"), str) and g.strip()):
            err(f"{rel}: trigger=glob requires comma-separated string 'globs:'")

    plugin_skills = sorted(sdir.glob("*/SKILL.md")) if sdir.is_dir() else []
    if not plugin_skills:
        err(f"no skills found under {p}/skills/*/SKILL.md")
    plugin_skill_evals: list[Path] = []
    for sf in plugin_skills:
        if (fm := _parse_plugin_md(sf, strict_lt=True)) is None:
            continue
        rel = sf.relative_to(repo_root)
        if fm.get("name") != sf.parent.name:
            err(f"{rel}: name != folder {sf.parent.name!r}")
        desc = fm.get("description")
        if not isinstance(desc, str) or not desc.strip() or len(desc) > SKILL_DESC_MAX_CHARS:
            err(f"{rel}: description invalid or >1024c")
        if (evals_json := sf.parent / "evals" / "evals.json").is_file():
            plugin_skill_evals.append(evals_json)
            erel = evals_json.relative_to(repo_root).as_posix()
            if (edata := _load_json_dict(evals_json, erel, err)) is None:
                continue
            cases = edata.get("evals")
            if edata.get("skill_name") != sf.parent.name:
                err(f"{erel}: skill_name != {sf.parent.name!r}")
            elif not isinstance(cases, list) or len(cases) < 10:
                err(f"{erel}: requires >=10 canonical eval cases")
            elif (neg_count := sum(1 for c in cases if _is_negative_skill_eval_case(c))) < 1:
                err(
                    f"{erel} ({sf.parent.name}): requires >=1 negative trigger case (found {neg_count})"
                )

    plugin_agents = sorted(adir.glob("*.md")) if adir.is_dir() else []
    if not plugin_agents:
        err(f"no subagents found under {p}/agents/*.md")
    seen_roles: set[str] = set()
    for af in plugin_agents:
        rel, role = af.relative_to(repo_root), af.stem
        kinds: dict[str, str] = {}
        fm, fm_err = parse_yaml_frontmatter(af.read_bytes().decode("utf-8"), scalar_kinds=kinds)
        if fm is None:
            err(f"{rel}: {fm_err}")
            continue
        if extra_keys := sorted(set(fm) - PLUGIN_AGENT_ALLOWED_KEYS):
            err(f"{rel}: disallowed frontmatter key(s): {extra_keys}")
        if missing_keys := sorted(PLUGIN_AGENT_ALLOWED_KEYS - set(fm)):
            err(f"{rel}: missing required frontmatter key(s): {missing_keys}")
        if RETIRING_NOV30_RE.search(str(fm.get("model", ""))):
            err(f"{rel}: retiring model {fm['model']!r}")
        for flag, want in (("subagent", "true"), ("mainAgent", "false"), ("inheritMcp", "false")):
            val, kind = fm.get(flag), kinds.get(flag)
            if kind != "bool" or val != want:
                err(f"{rel}: {flag} must be unquoted {want} (got {kind or 'missing'} {val!r})")
        cep = fm.get("commandExecutionPolicy")
        if not isinstance(cep, str) or cep not in {"off", "sandbox"}:
            err(f"{rel}: commandExecutionPolicy={cep!r} must be off|sandbox")
        tools, tool_set = fm.get("tools"), None
        if not isinstance(tools, list) or not tools:
            err(f"{rel}: missing tools allowlist")
        else:
            tool_set = {str(t) for t in tools}
            if bad_tools := sorted(tool_set - PLUGIN_ALLOWED_AGENT_TOOLS):
                err(f"{rel}: disallowed/write tools in verification subagent: {bad_tools}")
            elif len(tool_set) != len(tools):
                err(f"{rel}: duplicate tools in allowlist")
        if str(fm.get("name", "")) != role:
            err(f"{rel}: name={fm.get('name')!r} != role {role!r}")
        if role not in PLUGIN_AGENT_ROLE_BINDINGS:
            err(f"{rel}: unexpected unbound subagent role {role!r}")
            continue
        seen_roles.add(role)
        exp_cep, exp_tools = PLUGIN_AGENT_ROLE_BINDINGS[role]
        if cep != exp_cep:
            err(f"{rel}: role {role!r} requires commandExecutionPolicy={exp_cep!r}, got {cep!r}")
        if tool_set is not None and tool_set != exp_tools:
            err(f"{rel}: role {role!r} tools={sorted(tool_set)} != {sorted(exp_tools)}")
    if missing_roles := sorted(set(PLUGIN_AGENT_ROLE_BINDINGS) - seen_roles):
        err(f"{p}/agents: missing bound subagent role(s): {missing_roles}")

    # 18.5 Zero-duplication byte-for-byte SHA-256 parity across all 8 synced pairs
    parity_ok_count = 0
    for src_rel, dst_rel in PLUGIN_SYNC_PAIRS:
        src_p = resolve_safe_repo_path(repo_root, src_rel)
        dst_p = resolve_safe_repo_path(repo_root, dst_rel)
        if src_p is None or not src_p.is_file():
            err(f"missing canonical source for plugin sync: {src_rel!r}")
        elif dst_p is None or not dst_p.is_file():
            err(f"missing synced plugin copy: {dst_rel!r}")
        elif compute_file_sha256(src_p) != compute_file_sha256(dst_p):
            err(f"byte-parity drift: {src_rel!r} != {dst_rel!r} (run 'make sync-plugin')")
        else:
            parity_ok_count += 1

    # 18.6 Zero-wrapper daemon invariant & explicit non-secret owned plugin file scan
    plugin_cfg_rels = "plugin.json hooks.json templates/handoff_packet.schema.json templates/permissions.baseline.json templates/sidecar.scheduled.json templates/sidecar.relay.json workflows/workflow.json".split()
    for rel_cfg in (
        *"pyproject.toml mise.toml orca.yaml".split(),
        *OWNED_AGENTS_JSON_FILES,
        *(f"{p}/{r}" for r in plugin_cfg_rels),
    ):
        wp = resolve_safe_repo_path(repo_root, rel_cfg)
        if wp is None or not wp.is_file() or _is_secret_path(wp):
            continue
        wtext, rel_w = wp.read_text(encoding="utf-8", errors="ignore"), wp.relative_to(repo_root)
        scan_blobs = [wtext]
        try:
            doc = (
                _load_orca_yaml_stdlib(wtext)[0]
                if wp.suffix in {".yaml", ".yml"}
                else tomllib.loads(wtext)
                if wp.suffix == ".toml"
                else json.loads(wtext)
                if wp.suffix == ".json"
                else None
            )
            if doc is not None:
                scan_blobs.extend(s for _, s in _walk_strings(doc, "$"))
        except (tomllib.TOMLDecodeError, json.JSONDecodeError, ValueError):
            pass
        if wmatch := BANNED_WRAPPER_RE.search("\n".join(scan_blobs)):
            err(f"{rel_w}: banned meta-harness wrapper reference {wmatch.group(0)!r}")
        em = EXCLUDED_HARNESS_RE.search("\n".join(scan_blobs[1:]))
        if eref := _find_excluded_harness_ref(wtext, is_mise=wp.name == "mise.toml") or (
            em and em.group(0)
        ):
            err(f"{rel_w}: excluded standalone peer harness reference {eref!r}")

    m_path = resolve_safe_repo_path(repo_root, "manifest/compounding_manifest.v2.json")
    if manifest is None and m_path and m_path.is_file():
        manifest = _load_json_dict(m_path, "manifest/compounding_manifest.v2.json", lambda _: None)
    reg = manifest.get("clean_install_registry", {}) if isinstance(manifest, dict) else {}
    for re_entry in reg.get("entries", []) if isinstance(reg, dict) else []:
        if not isinstance(re_entry, dict):
            err("clean_install_registry: non-object entry")
            continue
        eid = str(re_entry.get("id", ""))
        rt = " ".join(
            str(re_entry.get(k, ""))
            for k in "id upstream_name install_command verify_command adapter_boundary".split()
        )
        if wm := BANNED_WRAPPER_RE.search(rt):
            err(f"clean_install_registry ({eid}): banned wrapper reference {wm.group(0)!r}")

    extra_plugin_rels = "README.md assets/logo.svg scripts/pre_tool_fail_closed.py scripts/cross_session_hooks.py workflows/sota_convergence_audit.py skills/cross-session-handoff/references/dispatch.md skills/cross-session-handoff/scripts/dispatch_route.py skills/cross-session-handoff/scripts/seal_checkpoint.py".split()
    owned_plugin_files = [*plugin_rules, *plugin_skills, *plugin_skill_evals, *plugin_agents]
    for rel in (*plugin_cfg_rels, *extra_plugin_rels):
        path = resolve_safe_repo_path(plugin_root, rel)
        if path is None or path != plugin_root / rel or not path.is_file() or _is_secret_path(path):
            err(f"{p}/{rel}: missing or unsafe bundled file")
        else:
            owned_plugin_files.append(path)
    for pf in owned_plugin_files:
        if not _is_secret_path(pf) and WORKSTATION_PATH_RE.search(pf.read_text("utf-8", "ignore")):
            err(f"{pf.relative_to(repo_root)}: contains workstation/brain path leak")

    if not (repo_root / "docs" / FULL_LANDSCAPE_DOC_TARGET).is_file():
        err(f"missing docs/{FULL_LANDSCAPE_DOC_TARGET}")
    if (zensical_toml := repo_root / "zensical.toml").is_file():
        try:
            zdata = tomllib.loads(zensical_toml.read_text(encoding="utf-8"))
            if FULL_LANDSCAPE_DOC_TARGET not in _collect_nav_targets(
                zdata.get("project", {}).get("nav", [])
            ):
                err(f"zensical.toml nav missing {FULL_LANDSCAPE_DOC_TARGET!r}")
        except tomllib.TOMLDecodeError:
            pass  # Reported by Gate [17]

    ok = not errors
    ok_18 = f"plugins/agy-sota-practice valid ({len(plugin_rules)} rules, {len(plugin_skills)} skills, {len(plugin_agents)} least-privilege agents, {hook_group_count} opt-in disabled hook groups, {parity_ok_count}/{len(PLUGIN_SYNC_PAIRS)} byte-parity synced files, 0 shadow files, 0 banned wrappers, full-landscape guide wired in zensical.toml)"
    return ("agy_practice_plugin_and_zero_wrapper_contract", ok, ok_18 if ok else "; ".join(errors))


MISE_SPECS = "tasks:bkt:run,run_windows,skip_if,shell,file task_templates:bkt:run,run_windows,skip_if,shell,file hooks:b:run,run_windows,shell,script,scripts shell_alias:bk: wrappers:bk:command tools:k:postinstall,preinstall watch_files::run,shell doctor.checks::run,run_windows,shell daemons::run,init,ready_cmd:command bootstrap.hooks:b:run,run_windows bootstrap.services::command bootstrap.remote.hosts::bootstrap_command bootstrap.compose:::command,engine_command bootstrap.users::shell bootstrap.macos.launchd.agents::program deps::run prepare::run history.reload:b: task_config:s:shell settings:s::unix_default_inline_shell_args,windows_default_inline_shell_args,unix_default_file_shell_args,windows_default_file_shell_args settings.node:s:make".split()


def _split_s(s: str) -> list[str]:
    try:
        return shlex.split(re.sub(r"\\(?![\"'\\$`\s;|&()])", r"\\\\", s))
    except ValueError:
        return s.strip("\"'").split()


def _match_omp_cmd(toks: list[str]) -> str | None:
    i = 0
    while i < len(toks):
        if toks[i] in {"[", "[["}:
            return None
        t = toks[i].strip("\"'()[]{},")
        b = re.split(r"[/\\]", t)[-1].lower()
        if not t or re.match(r"[A-Za-z_]\w*=", t) or (i > 0 and t.startswith("-")):
            i += 1
        elif b in {"env", "exec"}:
            vf = {"-u", "--unset", "-C", "--chdir", "-P", "-a", "--argv0"} if b == "env" else {"-a"}
            j = i + 1
            while j < len(toks) and (o := toks[j].strip("\"'")):
                if o == "--":
                    return _match_omp_cmd(toks[j + 1 :])
                if b == "env" and (o == "--split-string" or re.fullmatch(r"-[iv0]*S", o)):
                    toks, j = [*_split_s(toks[j + 1]), *toks[j + 2 :]] if toks[j + 1 :] else [], 0
                elif b == "env" and o.startswith(("--split-string=", "-S")) and len(o) > 2:
                    toks, j = [*_split_s(o[15 if o.startswith("--") else 2 :]), *toks[j + 1 :]], 0
                elif o.startswith("-"):
                    pat = r"-[iv0]+[uC]" if b == "env" else r"-[cl]+a"
                    j += 2 if o in vf or re.fullmatch(pat, o) else 1
                else:
                    return _match_omp_cmd(toks[j:])
            return None
        elif b in "! command nohup nice sudo xargs if then elif else do while until time".split():
            i += 1
        elif b == "mise" and toks[i + 1 : i + 2] in (["x"], ["exec"]) and "--" in toks[i + 2 :]:
            i = toks.index("--", i + 2) + 1
        elif b in {"cmd", "cmd.exe", "pwsh", "pwsh.exe", "powershell", "powershell.exe"}:
            fl = {"/c", "/k"} if b.startswith("cmd") else {"-c", "-command"}
            j = next((k for k, a in enumerate(toks[i + 1 :], i + 1) if a.lower() in fl), -1)
            return _scan_cmd_val(toks[j + 1 :], True) if j >= 0 else None
        elif b in {"sh", "bash", "zsh", "dash", "ash", "ksh", "fish"}:
            seen_c, j = False, i + 1
            while j < len(toks) and len(toks[j]) > 1 and toks[j][0] in "-+" and toks[j] != "--":
                seen_c |= bool(re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", toks[j]))
                j += 2 if toks[j] in {"-o", "+o"} else 1
            j += toks[j : j + 1] == ["--"]
            return _match_shell_omp(toks[j]) if seen_c and j < len(toks) else None
        else:
            return t if OMP_CMD_RE.match(t) else None
    return None


def _match_shell_omp(cmd: str) -> str | None:
    subs: list[str] = []

    def _unq(m: re.Match[str], dq: bool = False) -> str:
        s, i = m[0], m.lastindex
        if i:
            pat = r'\\([`$"\\])' if dq else r"\\([`$\\])"
            subs.append(re.sub(pat, r"\1", m[i]) if s[0] == "`" else m[i])
            return "x"
        if s[0] == "\\":
            esc = '"\\$`' if dq else "\"'\\$` \t\r;|&()#"
            return "" if s == "\\\n" else s[1] if s[1] in esc else s
        if s[0] == '"':
            return re.sub(_SH_SUB, lambda x: _unq(x, True), s[1:-1])
        if s[:3] == "$((":
            return "x"
        return s[1:-1] if s[0] == "'" else re.sub(r"\\([\s\S])", r"\1", s[2:-1])

    segs: list[list[str]] = [[]]
    for m in re.finditer(_SH_T, cmd):
        if m.lastgroup == "err":
            segs = [seg.split() for seg in SHELL_SEG_RE.split(cmd)]
            break
        if m.lastgroup == "op":
            segs.append([])
        elif m.lastgroup == "w":
            segs[-1].append(re.sub(rf"{_SH_Q}|\\[\s\S]", _unq, m[0]))
    return next((h for sub in subs if (h := _match_shell_omp(sub))), None) or next(
        (h for seg in segs if seg and (h := _match_omp_cmd(seg))), None
    )


def _scan_cmd_val(val: Any, argv: bool = False) -> str | None:
    if isinstance(val, str):
        return _match_shell_omp(val)
    if isinstance(val, dict):
        return _match_shell_omp(r) if isinstance(r := val.get("run"), str) else None
    if isinstance(val, list) and val:
        if argv:
            toks = [str(x) for x in val]
            return _match_shell_omp(toks[0]) if len(toks) == 1 else _match_omp_cmd(toks)
        return next((h for x in val if isinstance(x, str) and (h := _match_shell_omp(x))), None)
    return None


def _walk_mise_toml(data: dict[str, Any]) -> str | None:
    if isinstance(oci := data.get("oci"), dict):
        vec = [
            x
            for v in (oci.get("entrypoint"), oci.get("cmd"))
            for x in (v if isinstance(v, list) else [v] if isinstance(v, str) and v.strip() else ())
        ]
        if h := _scan_cmd_val(vec, True):
            return h
    for spec in MISE_SPECS:
        path, flags, fstr, *av = spec.split(":")
        cur: Any = data
        for seg in path.split("."):
            cur = cur.get(seg) if isinstance(cur, dict) else None
        if not isinstance(cur, (dict, list)):
            continue
        d = isinstance(cur, dict)
        ps = ((None, cur),) if "s" in flags else cur.items() if d else ((None, x) for x in cur)
        flds, aflds = fstr.split(",") if fstr else (), av[0].split(",") if av and av[0] else ()
        for k, val in ps:
            if "k" in flags and isinstance(k, str) and k.casefold() == "omp":
                return k
            for it in val if isinstance(val, list) else (val,):
                if isinstance(it, dict):
                    t = it.get("tools") if "t" in flags else None
                    if h := (
                        next((m for f in flds if (m := _scan_cmd_val(it.get(f)))), None)
                        or next((m for f in aflds if (m := _scan_cmd_val(it.get(f), True))), None)
                        or (_walk_mise_toml({"tools": t}) if isinstance(t, dict) else None)
                    ):
                        return h
                elif "b" in flags and (h := _scan_cmd_val(it)):
                    return h
    return None


def _find_excluded_harness_ref(text: str, *, is_mise: bool = False) -> str | None:
    if m := EXCLUDED_HARNESS_RE.search(text):
        return m.group(0)
    if is_mise:
        try:
            return _walk_mise_toml(tomllib.loads(text))
        except tomllib.TOMLDecodeError:
            pass
    for raw in text.splitlines():
        if not (s := raw.strip()) or s.startswith("#"):
            continue
        if (k := km.group("k") if (km := CFG_PREFIX_RE.match(s)) else None) and k.lower() == "omp":
            return k
        val = (s[km.end() :] if km else s).rstrip(",").strip()
        try:
            obj: Any = json.loads(val) if val[:1] in {'"', "["} else val
        except json.JSONDecodeError:
            obj = val
        if isinstance(obj, str) and obj[:1] == "'" == obj[-1:] and "'" not in obj[1:-1]:
            obj = obj[1:-1]
        if h := _scan_cmd_val(obj, not (is_mise or (k or "").lower() in {"run", "run_windows"})):
            return h
    return None


def _is_valid_https_url(val: Any) -> bool:
    if not isinstance(val, str) or not HTTPS_RE.fullmatch(val):
        return False
    try:
        p = urlparse(val)
        return p.scheme == "https" and bool(p.hostname) and (p.port is None or 1 <= p.port <= 65535)
    except ValueError:
        return False


def _validate_runtime_convergence_rationale(manifest: dict[str, Any]) -> list[str]:
    """Validate symmetric upstream runtime_convergence_rationale (required for v3.4.0+)."""
    ver = _parse_semver_tuple(str(manifest.get("metadata", {}).get("manifest_version", "")))
    if (block := manifest.get("runtime_convergence_rationale")) is None:
        need = ver is not None and ver >= (3, 4, 0)
        return ["manifest_version >= 3.4.0 requires runtime_convergence_rationale"] if need else []
    if not isinstance(block, dict):
        return ["runtime_convergence_rationale must be an object"]
    if not isinstance(decisions := block.get("decisions"), list) or not decisions:
        return ["runtime_convergence_rationale.decisions must be a non-empty list"]
    errors, seen_ids = [], set()
    skeys = "name verified_version verified_date license convergence_rationale".split()
    lkeys = (
        "sota_strengths verified_gaps_or_risks operational_guardrails primary_evidence_urls".split()
    )
    for idx, item in enumerate(decisions):
        if not isinstance(item, dict):
            errors.append(f"runtime_convergence_rationale.decisions[{idx}] must be an object")
            continue
        raw_id = item.get("id")
        rid = raw_id if isinstance(raw_id, str) and re.fullmatch(r"[a-z][a-z0-9_]*", raw_id) else ""
        if not rid or rid in seen_ids:
            errors.append(f"decisions[{idx}]: invalid or duplicate id {raw_id!r}")
        else:
            seen_ids.add(rid)
        if rid == "oh_my_pi" and (item.get("taxonomy"), item.get("decision")) != (
            "peer_standalone_harness",
            "defer_exclude",
        ):
            errors.append(
                "oh_my_pi must use taxonomy='peer_standalone_harness' and decision='defer_exclude'"
            )
        for sk in skeys:
            if not (isinstance(item.get(sk), str) and item[sk].strip()):
                errors.append(f"{rid or idx}: {sk} must be a non-whitespace string")
        if not _is_valid_https_url(item.get("upstream_url")):
            errors.append(f"{rid or idx}: upstream_url must be a valid HTTPS URL with hostname")
        for ak in lkeys:
            arr = item.get(ak)
            ok_arr = (
                isinstance(arr, list) and arr and all(isinstance(x, str) and x.strip() for x in arr)
            )
            if not ok_arr:
                errors.append(f"{rid or idx}: {ak} must be a non-empty list of non-blank strings")
            elif ak == "primary_evidence_urls" and not all(_is_valid_https_url(x) for x in arr):
                errors.append(f"{rid or idx}: primary_evidence_urls require valid HTTPS hostnames")
    if missing := sorted(REQUIRED_CONVERGENCE_IDS - seen_ids):
        errors.append(f"runtime_convergence_rationale missing required runtime IDs: {missing}")
    return errors


def check_semantic_and_saturation_invariants(
    manifest: dict[str, Any], repo_root: Path
) -> list[tuple[str, bool, str]]:
    """Run all semantic, cryptographic ADR, clean-install, saturation, and repo hygiene checks."""
    checks: list[tuple[str, bool, str]] = []

    def add(name: str, ok: bool, ok_m: str, bad_m: str) -> None:
        checks.append((name, ok, ok_m if ok else bad_m))

    # [3] Disjoint L0-L10 layer ownership (0 overlaps)
    layers = manifest.get("layers", [])
    layer_ids = [x.get("id") for x in layers if isinstance(x, dict)]
    layer_names = [x.get("name") for x in layers if isinstance(x, dict)]
    ownership_map, overlaps = {}, []
    for layer in (x for x in layers if isinstance(x, dict)):
        lid = str(layer.get("id"))
        for cap in layer.get("owns_exclusively", []):
            if cap in ownership_map:
                overlaps.append(f"'{cap}' claimed by {ownership_map[cap]} and {lid}")
            else:
                ownership_map[cap] = lid
    layers_ok = layer_ids == EXPECTED_LAYERS and len(set(layer_names)) == 11 and not overlaps
    ok_l = f"11 unique layers L0-L10, {len(ownership_map)} exclusive domains, 0 overlaps"
    add("disjoint_L0_L10_layers", layers_ok, ok_l, f"ids={layer_ids}, overlaps={overlaps}")

    def _walk_re(obj: Any, pfx: str, rx: re.Pattern[str]) -> list[str]:
        return [f"{p} matched {m[0]!r}" for p, t in _walk_strings(obj, pfx) if (m := rx.search(t))]

    # [4] Zero retiring Nov 30, 2026 models in active slots
    rhits: list[str] = []
    for rk, sec in manifest.items():
        if rk != "deprecations_and_sunsets":
            rhits.extend(_walk_re(sec, f"$.{rk}", RETIRING_NOV30_RE))
    ok_r = "0 retiring Nov 30, 2026 models in active slots (dot/hyphen/underscore normalized)"
    add("zero_retiring_nov30_models_active", not rhits, ok_r, "; ".join(rhits))

    # [5] Zero unpinned placeholders (TBD/TODO/FIXME/XXX/PLACEHOLDER/latest) anywhere
    ph_hits = _walk_re(manifest, "$", PLACEHOLDER_RE)
    ok_p = "0 TBD/TODO/FIXME/XXX/PLACEHOLDER/latest tokens across entire manifest"
    add("zero_unpinned_placeholders", not ph_hits, ok_p, "; ".join(ph_hits))

    # [6] All 9 cross-session routing mechanisms present uniquely
    routes = manifest.get("cross_session_routing", {}).get("routes", [])
    route_ids = [r.get("id") for r in routes if isinstance(r, dict)]
    routes_ok = sorted(route_ids) == sorted(EXPECTED_ROUTE_IDS)
    ok_rt = f"All {len(EXPECTED_ROUTE_IDS)} canonical cross-session routes present uniquely"
    add("cross_session_9_routes_complete", routes_ok, ok_rt, f"Found route_ids={route_ids}")

    # [7] Exact 7 compounding flywheel stages in order 1..7 + hard anti-bloat ratchets
    fw = manifest.get("compounding_flywheel", {})
    stages = [s for s in fw.get("stages", []) if isinstance(s, dict)]
    s_ids, s_ord = [s.get("id") for s in stages], [s.get("stage_order") for s in stages]
    rat, pro = fw.get("anti_bloat_ratchets", {}), fw.get("promotion_criteria", {})
    mcp_e, cad_err = rat.get("mcp_eager_max_tools"), _validate_multi_hour_cadence(manifest)
    fw_ok = (
        s_ids == EXPECTED_FLYWHEEL_STAGES
        and s_ord == [1, 2, 3, 4, 5, 6, 7]
        and rat.get("rule_file_max_bytes") == 24000
        and rat.get("rules_aggregate_budget_tokens") == 20000
        and isinstance(mcp_e, int)
        and mcp_e <= 3
        and rat.get("delete_to_add_policy") is True
        and rat.get("temporal_invalidation_required") is True
        and pro.get("skillevaluator_tier1_max_high_or_critical") == 0
        and pro.get("skillevaluator_tier1_min_score", 0) >= 70
        and pro.get("skillevaluator_tier3_min_per_dimension", 0) >= 0.50
        and pro.get("skillevaluator_tier3_min_skill_lift", 0) >= 0.05
        and not cad_err
    )
    co = fw.get("multi_hour_cadence")
    cc = co.get("cycles") if isinstance(co, dict) else None
    cn = ""
    if isinstance(cc, list):
        cn = f", multi_hour_cadence ({len(cc)} cycles, cross-vendor/cron/allowlist/host-scope verified)"
    ok_f = f"7 stages (1..7), promotion gates (T1>=70/0 HIGH+CRIT, T3>=0.50/lift>=0.05), ratchets (24KB/20k/<=3 eager/delete-to-add){cn}"
    f_err = f"stage_ids={s_ids}, orders={s_ord}, cadence_errors={cad_err}"
    add("compounding_7_stages_and_ratchets", fw_ok, ok_f, f_err)

    # [8] Security invariants
    sec = manifest.get("security_invariants", {})
    lp = str(sec.get("os_sandbox_primitives", {}).get("linux", ""))
    l0 = " ".join(layers[0].get("canonical_upstream_local", [])) if layers else ""
    dr = sec.get("standing_deny_rules_baseline", [])
    csr = manifest.get("cross_session_routing", {}).get("security_and_idempotency_invariants", {})
    _st = "os_sandbox_required hooks_fail_closed_wrapper_mandatory host_verified_facts_mandatory zero_committed_secrets"
    sec_ok = (
        all(sec.get(k) is True for k in _st.split())
        and sec.get("permission_precedence") == "Deny > Ask > Allow"
        and bool(dr)
        and all("(~/" not in str(r) for r in dr)
        and csr.get("messages_are_input_never_authority") is True
        and "bubblewrap" not in (lp + "\n" + l0).lower()
    )
    ok_s = "OS sandbox required (Linux namespaces/macOS Seatbelt/Win AppContainer), Deny>Ask>Allow, resolved deny paths, fail-closed hooks, host-verified facts, zero secrets"
    add(
        "security_and_sandbox_invariants",
        sec_ok,
        ok_s,
        "One or more mandatory security invariants failed",
    )

    # [9] AGY surface alignment
    surf = manifest.get("surfaces", {})
    exts = surf.get("antigravity_extensions", {}).get("integrations", [])
    eids = {e.get("id") for e in exts if isinstance(e, dict)}
    exp_e = set("vscode visual_studio jetbrains zed xcode eclipse android_studio".split())
    surf_ok = (
        surf.get("official_product_count") == 5
        and surf.get("antigravity_cli", {}).get("acp_subcommand") == "agy acp"
        and surf.get("antigravity_ide", {}).get("enterprise_supported") is False
        and eids == exp_e
    )
    ok_sf = "5 AGY products, 7 IDE extensions, `agy acp`, standalone IDE enterprise_supported=false"
    add("agy_5_surfaces_7_extensions", surf_ok, ok_sf, f"ext_ids={sorted(str(x) for x in eids)}")

    # [11] & [12] ADR 12-file bounded bijection, MADR 4.0.0 structure, and byte-for-byte SHA-256 parity
    checks.extend(check_adr_governance(manifest, repo_root))

    # [13] Clean-install registry coverage across ALL 11 layers L0-L10 with pinned versions & URLs
    reg_entries = manifest.get("clean_install_registry", {}).get("entries", [])
    reg_errors, covered_layers, seen_reg_ids = [], set(), set()
    rerr = reg_errors.append
    if not isinstance(reg_entries, list) or not reg_entries:
        rerr("clean_install_registry.entries is empty")
    else:
        ks = "id layer pinned_version install_command verify_command official_url".split()
        for idx, entry in enumerate(reg_entries):
            if not isinstance(entry, dict):
                rerr(f"entries[{idx}]: not an object")
                continue
            eid, elayer, pver, icmd, vcmd, url = (str(entry.get(k, "")) for k in ks)
            if not eid or eid in seen_reg_ids:
                rerr(f"entries[{idx}]: missing or duplicate id {eid!r}")
            else:
                seen_reg_ids.add(eid)
            if elayer in EXPECTED_LAYERS:
                covered_layers.add(elayer)
            else:
                rerr(f"entries[{idx}] ({eid}): invalid layer {elayer!r}")
            if not pver or PLACEHOLDER_RE.search(pver):
                rerr(f"entries[{idx}] ({eid}): unpinned/placeholder version {pver!r}")
            if not icmd or PLACEHOLDER_RE.search(icmd):
                rerr(f"entries[{idx}] ({eid}): missing/unpinned install_command {icmd!r}")
            if not vcmd:
                rerr(f"entries[{idx}] ({eid}): missing verify_command")
            if not HTTPS_RE.match(url):
                rerr(f"entries[{idx}] ({eid}): invalid official_url {url!r}")
    if missing_layers := [lid for lid in EXPECTED_LAYERS if lid not in covered_layers]:
        rerr(f"missing clean-install coverage for layers: {missing_layers}")
    ok_rg = f"11/11 layers (L0-L10) covered across {len(seen_reg_ids)} pinned clean-install upstream entries (0 unpinned/latest)"
    add("clean_install_registry_coverage", not reg_errors, ok_rg, "; ".join(reg_errors))

    # [14] Saturation proof invariants & symmetric runtime convergence rationale (v3.4.0+)
    sat = manifest.get("saturation_proof", {})
    adr_n = len(manifest.get("adr_governance", {}).get("adrs", []))
    rcr_err = _validate_runtime_convergence_rationale(manifest)
    rb = manifest.get("runtime_convergence_rationale")
    rd = rb.get("decisions") if isinstance(rb, dict) else None
    rn = (
        f", runtime_convergence_rationale ({len(rd)} symmetric upstream decisions)"
        if isinstance(rd, list)
        else ""
    )
    sat_ok = (
        sat.get("saturation_status") == "saturated"
        and sat.get("zero_self_invention_verified") is True
        and sat.get("unresolved_contradictions") == 0 == sat.get("unverified_claims")
        and sat.get("adr_count") == 12 == adr_n
        and sat.get("layer_count") == 11 == len(layers)
        and sat.get("disjoint_overlap_count") == 0 == len(overlaps)
        and sat.get("clean_install_layers_covered") == 11 == len(covered_layers)
        and not rcr_err
    )
    ok_st = f"saturation_status='saturated', zero_self_invention_verified=true, 0 contradictions, 0 unverified claims, 12/12 ADRs, 11/11 layers, 0 overlaps{rn}"
    st_err = f"saturation_proof invariant failed: rcr_errors={rcr_err}, sat={sat!r}"
    add("saturation_proof_invariants", sat_ok, ok_st, st_err)

    # [15]–[18] Hygiene, upstream provenance, portal integrity & zero-wrapper plugin contract
    checks.append(check_repo_hygiene_ratchet(repo_root))
    checks.append(check_upstream_registry_and_map_parity(manifest, repo_root))
    checks.append(check_repo_scaffolding_and_portal_integrity(repo_root))
    checks.append(check_agy_practice_plugin_and_zero_wrapper_contract(repo_root, manifest))
    return checks


def _verify_manifest_data(
    manifest: dict[str, Any],
    schema: dict[str, Any],
    effective_root: Path,
    manifest_path: Path,
    schema_path: Path,
) -> int:
    schema_draft = schema.get("$schema")
    schema_errors = validate_against_schema(manifest, schema, schema)
    semantic_checks = check_semantic_and_saturation_invariants(manifest, effective_root)
    expected_digest, payload_bytes = compute_canonical_digest(manifest)
    integrity = manifest.get("integrity", {})
    recorded_digest = integrity.get("sha256", "")
    seal_ok = (
        integrity.get("algorithm") == "sha256"
        and integrity.get("canonicalization") == "json-utf8-sort-keys-compact"
        and integrity.get("payload_scope") == "root_excluding_integrity_sha256"
        and bool(SHA256_RE.match(str(recorded_digest)))
        and recorded_digest == expected_digest
    )
    sc_msg = "0 errors" if not schema_errors else f"{len(schema_errors)} errors"
    sl_ok = f"verified ({payload_bytes} canonical bytes) sha256={expected_digest}"
    sl_err = f"mismatch recorded={recorded_digest!r} computed={expected_digest!r}"
    ordered_results: list[tuple[str, bool, str]] = [
        (
            "schema_draft_2020_12",
            schema_draft == "https://json-schema.org/draft/2020-12/schema",
            str(schema_draft),
        ),
        ("schema_validation", not schema_errors, sc_msg),
        *semantic_checks[:7],
        ("sha256_integrity_seal", seal_ok, sl_ok if seal_ok else sl_err),
        *semantic_checks[7:],
    ]
    print(f"Manifest  : {manifest_path}\nSchema    : {schema_path}\nRepo Root : {effective_root}")
    passed_count = sum(ok for _, ok, _ in ordered_results)
    for idx, (name, ok, detail) in enumerate(ordered_results, start=1):
        print(f"[{idx:02d}][{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        if name == "schema_validation":
            for err in schema_errors:
                print(f"  - SCHEMA ERROR: {err}")
    passed = passed_count == len(ordered_results)
    print(
        f"CHECKS    : {passed_count}/{len(ordered_results)} passed\nRESULT    : {'VERIFIED PASS' if passed else 'VERIFICATION FAILED'}"
    )
    return 0 if passed else 1


def _load_verify_inputs(
    manifest_path: Path, schema_path: Path, repo_root: Path | None
) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    return (
        infer_repo_root(manifest_path, repo_root),
        json.loads(schema_path.read_text(encoding="utf-8")),
        json.loads(manifest_path.read_text(encoding="utf-8")),
    )


def run_verify(manifest_path: Path, schema_path: Path, repo_root: Path | None = None) -> int:
    effective_root, schema, manifest = _load_verify_inputs(manifest_path, schema_path, repo_root)
    return _verify_manifest_data(manifest, schema, effective_root, manifest_path, schema_path)


def run_seal(manifest_path: Path, schema_path: Path, repo_root: Path | None = None) -> int:
    effective_root, schema, manifest = _load_verify_inputs(manifest_path, schema_path, repo_root)
    adr_gov = manifest.get("adr_governance")
    if not isinstance(adr_gov, dict) or not isinstance(adr_gov.get("adrs"), list):
        print("SEAL ERROR: manifest missing 'adr_governance.adrs' list", file=sys.stderr)
        return 1
    for entry in adr_gov["adrs"]:
        if not isinstance(entry, dict):
            print("SEAL ERROR: non-object entry in 'adr_governance.adrs'", file=sys.stderr)
            return 1
        rel_file = str(entry.get("file", ""))
        if (
            adr_path := resolve_safe_repo_path(effective_root, rel_file)
        ) is None or not adr_path.is_file():
            print(f"SEAL ERROR: cannot hash {rel_file!r} under {effective_root}", file=sys.stderr)
            return 1
        entry["sha256"] = compute_file_sha256(adr_path)
    if not isinstance(manifest.get("integrity"), dict):
        manifest["integrity"] = {}
    manifest["integrity"].update(
        algorithm="sha256",
        canonicalization="json-utf8-sort-keys-compact",
        payload_scope="root_excluding_integrity_sha256",
    )
    digest, payload_bytes = compute_canonical_digest(manifest)
    manifest["integrity"]["sha256"] = digest
    if _verify_manifest_data(manifest, schema, effective_root, manifest_path, schema_path) != 0:
        print("SEAL ABORTED: candidate failed verification; disk file untouched.", file=sys.stderr)
        return 1
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", "utf-8")
    print(
        f"SEALED: {manifest_path} ({payload_bytes} canonical bytes, 12 ADR SHA-256) sha256={digest}"
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Seal & verify manifest (18).", allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--seal", action="store_true", help="Embed 12 ADR SHA-256s, seal & verify.")
    mode.add_argument("--verify", action="store_true", help="Verify all 18 governance gates.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST, help="Manifest path.")
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA, help="Schema path.")
    parser.add_argument("--repo-root", type=Path, default=None, help="Repository root directory.")
    args = parser.parse_args()
    return (run_seal if args.seal else run_verify)(args.manifest, args.schema, args.repo_root)


if __name__ == "__main__":
    sys.exit(main())
