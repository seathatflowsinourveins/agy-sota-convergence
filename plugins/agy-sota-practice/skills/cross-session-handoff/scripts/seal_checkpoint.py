"""Seal the isolated task worktree's draft and atomically publish a hydratable checkpoint.

With --verify, check the published checkpoint and its linked artifacts' current bytes.
"""

import hashlib
import importlib
import json
import os
import stat
import sys
import uuid
from pathlib import Path


def checked_entry(name: str, *, directory: bool = False) -> os.stat_result:
    entry = os.lstat(name)
    expected_type = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected_type(entry.st_mode) or (
        getattr(entry, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise OSError(f"Unexpected checkpoint path type: {name}")
    return entry


def open_regular(name: str):
    entry = checked_entry(name)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    source = os.fdopen(os.open(name, flags | getattr(os, "O_NOFOLLOW", 0)), "rb")
    if not os.path.samestat(entry, os.fstat(source.fileno())):
        source.close()
        raise OSError(f"Checkpoint file changed: {name}")
    return source


def read_packet(name: str, limit: int) -> bytes:
    with open_regular(name) as source:
        raw = source.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Checkpoint exceeds handoff size limit")
    return raw


def linked_artifacts(root: str, packet: dict) -> int:
    """Require every completed artifact to be current, permitted bytes inside the worktree."""
    guard = importlib.import_module("pre_tool_fail_closed")
    for artifact in packet["completed_artifacts"]:
        name = artifact["path"]
        parts = name.split("/")
        if any(p in ("", ".", "..") or ":" in p or "\\" in p for p in parts) or (
            guard.is_protected_path(name, [root], is_write=False)
        ):
            raise ValueError(f"Artifact not locally resolvable or permitted: {name}")
        try:
            for depth in range(1, len(parts)):
                checked_entry(os.path.join(root, *parts[:depth]), directory=True)
            with open_regular(os.path.join(root, *parts)) as source:
                digest = hashlib.file_digest(source, "sha256").hexdigest()
        except FileNotFoundError:
            raise ValueError(f"Artifact missing: {name}") from None
        except PermissionError:
            raise ValueError(f"Artifact inaccessible: {name}") from None
        except OSError:
            raise ValueError(f"Artifact not locally resolvable: {name}") from None
        if digest != artifact["sha256"]:
            raise ValueError(f"Artifact digest mismatch: {name}")
    return len(packet["completed_artifacts"])


def main(verify: bool) -> None:
    # Use the validator shipped in this plugin, including with Python's isolated mode.
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
    hooks = importlib.import_module("cross_session_hooks")
    root = os.getcwd()
    # Anchor each relative operation to the actual directory entered, also on Windows.
    for name in (".agents", "scratch"):
        entry = checked_entry(name, directory=True)
        os.chdir(name)
        if not os.path.samestat(entry, os.stat(".")):
            raise OSError("Checkpoint directory changed")

    if verify:
        try:
            wire = read_packet("handoff_packet.json", hooks.MAX_HANDOFF_BYTES)
        except FileNotFoundError:
            raise ValueError("Checkpoint missing: .agents/scratch/handoff_packet.json") from None
        packet, status, detail = hooks.validate_handoff_packet(wire)
        if packet is None:
            raise ValueError(f"Invalid checkpoint ({status}): {detail}")
        count = linked_artifacts(root, packet)
        print(f"HANDOFF_VERIFIED_OK: {detail} ({count} linked artifacts)")
        return

    raw = read_packet("handoff_packet.draft.json", hooks.MAX_HANDOFF_BYTES)
    packet = json.loads(raw.decode("utf-8"))
    if not isinstance(packet, dict):
        raise ValueError("Expected a handoff object")
    packet["payload_sha256"] = hooks.canonical_payload_sha256(packet)
    wire = json.dumps(packet, indent=2, ensure_ascii=False).encode("utf-8")
    if len(wire) > hooks.MAX_HANDOFF_BYTES:
        raise ValueError("Sealed checkpoint exceeds handoff size limit")
    valid, status, detail = hooks.validate_handoff_packet(wire)
    if valid is None:
        raise ValueError(f"Invalid checkpoint ({status}): {detail}")
    linked_artifacts(root, valid)

    temp = Path(f".handoff-{uuid.uuid4().hex}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    fd = os.open(temp, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(wire)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, "handoff_packet.json")
    finally:
        temp.unlink(missing_ok=True)
    if os.name == "posix":
        try:
            fd = os.open(".", os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError as exc:
            raise OSError(
                f"Checkpoint {packet['payload_sha256']} published. "
                f"Directory durability unconfirmed: {exc}"
            ) from exc
    print("HANDOFF_SEALED:", packet["payload_sha256"])


if __name__ == "__main__":
    # Exactly no arguments publishes; exactly --verify only reads. Anything else touches nothing.
    if sys.argv[1:] not in ([], ["--verify"]):
        print("usage: seal_checkpoint.py [--verify]", file=sys.stderr)
        sys.exit(2)
    try:
        main(sys.argv[1:] == ["--verify"])
    except (OSError, ValueError, RecursionError) as error:
        sys.exit(str(error))
