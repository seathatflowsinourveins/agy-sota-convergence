"""Seal the isolated task worktree's draft and atomically publish a hydratable checkpoint."""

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


def main() -> None:
    # Use the validator shipped in this plugin, including with Python's isolated mode.
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
    hooks = importlib.import_module("cross_session_hooks")
    # Anchor each relative operation to the actual directory entered, also on Windows.
    for name in (".agents", "scratch"):
        entry = checked_entry(name, directory=True)
        os.chdir(name)
        if not os.path.samestat(entry, os.stat(".")):
            raise OSError("Checkpoint directory changed")

    draft = "handoff_packet.draft.json"
    entry = checked_entry(draft)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(draft, flags | getattr(os, "O_NOFOLLOW", 0)), "rb") as source:
        if not os.path.samestat(entry, os.fstat(source.fileno())):
            raise OSError("Checkpoint draft changed")
        raw = source.read(hooks.MAX_HANDOFF_BYTES + 1)
    if len(raw) > hooks.MAX_HANDOFF_BYTES:
        raise ValueError("Draft exceeds handoff size limit")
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
    try:
        main()
    except (OSError, ValueError, RecursionError) as error:
        sys.exit(str(error))
