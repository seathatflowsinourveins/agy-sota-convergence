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
    try:
        opened = os.fstat(source.fileno())
        if not entry.st_ino or not os.path.samestat(entry, opened):
            raise OSError(f"Checkpoint file changed: {name}")
    except BaseException:
        source.close()
        raise
    return source


def read_packet(name: str, limit: int) -> bytes:
    with open_regular(name) as source:
        raw = source.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Checkpoint exceeds handoff size limit")
    return raw


def _posix_open_flags() -> tuple[int, int] | None:
    """Return POSIX (dir_flags, file_flags) with O_NOFOLLOW, or None if unavailable."""
    if os.name != "posix":
        return None
    o_directory = getattr(os, "O_DIRECTORY", None)
    o_nofollow = getattr(os, "O_NOFOLLOW", None)
    if o_directory is None or o_nofollow is None:
        return None
    cloexec = getattr(os, "O_CLOEXEC", 0)
    dir_flags = os.O_RDONLY | o_directory | o_nofollow | cloexec
    file_flags = os.O_RDONLY | o_nofollow | getattr(os, "O_NONBLOCK", 0) | cloexec
    return dir_flags, file_flags


def _open_dir_nofollow(path: str, dir_flags: int, *, dir_fd: int | None = None) -> int:
    """Open a directory without following symlinks and verify the opened FD is a directory."""
    fd = os.open(path, dir_flags) if dir_fd is None else os.open(path, dir_flags, dir_fd=dir_fd)
    try:
        if not stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError(f"Unexpected checkpoint path type: {path}")
    except BaseException:
        os.close(fd)
        raise
    return fd


def _verify_stable_dir(path: str, expected: os.stat_result | None = None) -> os.stat_result:
    """Require a non-symlink, non-reparse directory with verifiable non-zero inode identity."""
    entry = checked_entry(path, directory=True)
    if not entry.st_ino:
        raise OSError(f"Cannot verify stable directory identity: {path}")
    if expected is not None and not os.path.samestat(expected, entry):
        raise OSError(f"Checkpoint directory changed: {path}")
    return entry


def open_artifact_regular(
    root: str,
    parts: list[str],
    *,
    root_fd: int | None = None,
    root_stat: os.stat_result | None = None,
):
    """Open an artifact inside root without following symlinks on root or intermediate directories.

    On POSIX, traverses relative path components directly from a retained O_DIRECTORY|O_NOFOLLOW
    root FD (when supplied by main before chdir) or a freshly opened O_NOFOLLOW root FD,
    transferring ownership of each newly opened child FD before closing the prior FD so close
    failures cannot leak descriptors or mask the original OSError with EBADF.

    On non-POSIX platforms lacking dir_fd/O_DIRECTORY/O_NOFOLLOW (e.g. Windows), steps through
    root and each parent via lstat/reparse verification + chdir anchoring + non-zero inode
    samestat validation, re-verifies every ancestor after opening the leaf file, and fails closed
    whenever parent stability or working-directory restoration cannot be guaranteed.
    """
    posix_flags = _posix_open_flags()
    if posix_flags is not None:
        dir_flags, file_flags = posix_flags
        owned_fd: int | None = None
        if root_fd is None:
            owned_fd = _open_dir_nofollow(root, dir_flags)
            parent_fd = owned_fd
        else:
            parent_fd = root_fd
        source = None
        try:
            for part in parts[:-1]:
                next_fd = _open_dir_nofollow(part, dir_flags, dir_fd=parent_fd)
                # Transfer ownership before closing the old FD so a close error does not
                # leak next_fd or trigger a double-close EBADF during finally cleanup.
                old_owned_fd = owned_fd
                owned_fd = next_fd
                parent_fd = next_fd
                if old_owned_fd is not None:
                    os.close(old_owned_fd)
            file_fd = os.open(parts[-1], file_flags, dir_fd=parent_fd)
            try:
                if not stat.S_ISREG(os.fstat(file_fd).st_mode):
                    raise OSError(f"Unexpected checkpoint path type: {'/'.join(parts)}")
                source = os.fdopen(file_fd, "rb")
            except BaseException:
                os.close(file_fd)
                raise
            return source
        finally:
            if owned_fd is not None:
                try:
                    os.close(owned_fd)
                except BaseException:
                    if source is not None:
                        source.close()
                    raise

    # Non-POSIX fallback: require verified stable non-symlink/non-reparse root and parents.
    saved_cwd = os.getcwd()
    saved_cwd_stat = os.stat(".")
    if not saved_cwd_stat.st_ino:
        raise OSError("Cannot verify stable working directory identity")
    anchor_root = os.path.abspath(root)
    source = None
    try:
        verified_dirs: list[tuple[str, os.stat_result]] = []
        cur_root = _verify_stable_dir(anchor_root, root_stat)
        os.chdir(anchor_root)
        entered_root = os.stat(".")
        if not entered_root.st_ino or not os.path.samestat(cur_root, entered_root):
            raise OSError("Checkpoint root directory changed")
        verified_dirs.append((anchor_root, cur_root))

        for depth, part in enumerate(parts[:-1], start=1):
            entry = _verify_stable_dir(part)
            os.chdir(part)
            entered = os.stat(".")
            if not entered.st_ino or not os.path.samestat(entry, entered):
                raise OSError(f"Checkpoint directory changed: {part}")
            verified_dirs.append((os.path.join(anchor_root, *parts[:depth]), entry))

        source = open_regular(parts[-1])
        # Re-verify every ancestor from root after opening to fail closed on parent swaps.
        for dir_path, expected_stat in verified_dirs:
            _verify_stable_dir(dir_path, expected_stat)
    except BaseException:
        if source is not None:
            source.close()
            source = None
        raise
    finally:
        try:
            os.chdir(saved_cwd)
            restored = os.stat(".")
            if not restored.st_ino or not os.path.samestat(saved_cwd_stat, restored):
                raise OSError("Failed to restore checkpoint working directory")
        except BaseException:
            if source is not None:
                source.close()
            raise
    return source


def _root_matches_fd(root: str, root_fd: int) -> bool:
    """Return True only when pathname root still identifies the retained root_fd without symlinks."""
    try:
        return os.path.samestat(os.fstat(root_fd), os.lstat(root))
    except OSError:
        return False


def _resolve_anchored_root(
    root: str,
    *,
    root_fd: int | None = None,
    root_real: str | None = None,
) -> str:
    """Resolve and verify the canonical worktree path bound to the retained root_fd."""
    if root_real is not None:
        return root_real
    candidate = os.path.realpath(root)
    if root_fd is not None:
        fd_stat = os.fstat(root_fd)
        if not os.path.samestat(fd_stat, os.lstat(root)) or not os.path.samestat(
            fd_stat, os.stat(candidate)
        ):
            raise OSError("Checkpoint root directory changed")
    return candidate


def _is_protected_anchored_path(
    guard: object,
    anchored_root: str,
    raw_root: str,
    parts: list[str],
) -> bool:
    """Enforce pre_tool_fail_closed read protections directly on anchored lexical components.

    Because open_artifact_regular refuses symlinks on root, every parent directory, and the leaf,
    evaluating protections against a non-existent sentinel root plus the anchored canonical
    worktree root and literal relative parts cannot be bypassed by replacing the worktree
    pathname with a decoy symlink targeting an unprotected file.
    """
    is_protected = getattr(guard, "is_protected_path", None)
    if callable(is_protected):
        sentinel_root = os.path.join(os.path.sep, f"__agy_anchored_{uuid.uuid4().hex}__")
        if is_protected("/".join(parts), [sentinel_root], is_write=False):
            return True
    else:
        return True

    protected_suffixes = getattr(guard, "PROTECTED_SUFFIXES", ())
    protected_prefixes = getattr(guard, "PROTECTED_PREFIXES", ())
    lexical_root = os.path.normpath(os.path.abspath(os.path.expanduser(raw_root)))
    candidate_bases = (
        (anchored_root,) if lexical_root == anchored_root else (anchored_root, lexical_root)
    )
    for base in candidate_bases:
        anchored_path = os.path.join(base, *parts)
        anchored_cf = anchored_path.casefold()
        anchored_posix = anchored_cf.replace("\\", "/")
        for sfx in protected_suffixes:
            if anchored_posix.endswith(sfx) or f"{sfx}/" in anchored_posix:
                return True
        for pfx in protected_prefixes:
            if anchored_cf == pfx or anchored_cf.startswith(pfx + os.sep):
                return True
    return False


def linked_artifacts(
    root: str,
    packet: dict,
    *,
    root_fd: int | None = None,
    root_stat: os.stat_result | None = None,
    root_real: str | None = None,
) -> int:
    """Require every completed artifact to be current, unique, permitted bytes inside the worktree."""
    guard = importlib.import_module("pre_tool_fail_closed")
    seen_paths: set[str] = set()
    anchored_root: str | None = None
    for artifact in packet["completed_artifacts"]:
        name = artifact["path"]
        parts = name.split("/")
        if any(p in ("", ".", "..") or ":" in p or "\\" in p or "\x00" in p for p in parts):
            raise ValueError(f"Artifact not locally resolvable or permitted: {name}")
        if anchored_root is None:
            try:
                anchored_root = _resolve_anchored_root(root, root_fd=root_fd, root_real=root_real)
            except OSError:
                raise ValueError(f"Artifact not locally resolvable or permitted: {name}") from None
        if _is_protected_anchored_path(guard, anchored_root, root, parts):
            raise ValueError(f"Artifact not locally resolvable or permitted: {name}")
        if (root_fd is None or _root_matches_fd(root, root_fd)) and guard.is_protected_path(
            name, [anchored_root], is_write=False
        ):
            raise ValueError(f"Artifact not locally resolvable or permitted: {name}")
        try:
            with open_artifact_regular(root, parts, root_fd=root_fd, root_stat=root_stat) as source:
                digest = hashlib.file_digest(source, "sha256").hexdigest()
        except FileNotFoundError:
            raise ValueError(f"Artifact missing: {name}") from None
        except PermissionError:
            raise ValueError(f"Artifact inaccessible: {name}") from None
        except OSError:
            raise ValueError(f"Artifact not locally resolvable: {name}") from None
        if digest != artifact["sha256"]:
            raise ValueError(f"Artifact digest mismatch: {name}")
        if name in seen_paths:
            raise ValueError(f"Duplicate artifact path: {name}")
        seen_paths.add(name)
    return len(seen_paths)


def main(verify: bool) -> None:
    # Use the validator shipped in this plugin, including with Python's isolated mode.
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
    hooks = importlib.import_module("cross_session_hooks")
    root = os.getcwd()
    posix_flags = _posix_open_flags()
    root_fd: int | None = None
    root_stat: os.stat_result | None = None
    if posix_flags is not None:
        root_fd = _open_dir_nofollow(root, posix_flags[0])
    else:
        root_stat = _verify_stable_dir(root)
    success_line: str | None = None
    published_digest: str | None = None
    prior_exc: BaseException | None = None
    try:
        cwd_stat = os.stat(".")
        root_real = os.path.realpath(root)
        if root_fd is not None:
            root_fd_stat = os.fstat(root_fd)
            if not os.path.samestat(root_fd_stat, cwd_stat) or not os.path.samestat(
                root_fd_stat, os.stat(root_real)
            ):
                raise OSError("Checkpoint root directory changed")
        elif root_stat is not None and (
            not cwd_stat.st_ino
            or not os.path.samestat(root_stat, cwd_stat)
            or not os.path.samestat(root_stat, os.stat(root_real))
        ):
            raise OSError("Checkpoint root directory changed")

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
                raise ValueError(
                    "Checkpoint missing: .agents/scratch/handoff_packet.json"
                ) from None
            packet, status, detail = hooks.validate_handoff_packet(wire)
            if packet is None:
                raise ValueError(f"Invalid checkpoint ({status}): {detail}")
            count = linked_artifacts(
                root, packet, root_fd=root_fd, root_stat=root_stat, root_real=root_real
            )
            success_line = f"HANDOFF_VERIFIED_OK: {detail} ({count} linked artifacts)"
        else:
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
            linked_artifacts(root, valid, root_fd=root_fd, root_stat=root_stat, root_real=root_real)

            temp = Path(f".handoff-{uuid.uuid4().hex}")
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
            fd = os.open(temp, flags, 0o600)
            try:
                with os.fdopen(fd, "wb") as out:
                    out.write(wire)
                    out.flush()
                    os.fsync(out.fileno())
                os.replace(temp, "handoff_packet.json")
                published_digest = str(packet["payload_sha256"])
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
                        f"Checkpoint {published_digest} published. "
                        f"Directory durability unconfirmed: {exc}"
                    ) from exc
            success_line = f"HANDOFF_SEALED: {published_digest}"
    except BaseException as exc:
        prior_exc = exc
        raise
    finally:
        if root_fd is not None:
            try:
                os.close(root_fd)
            except OSError as close_exc:
                if published_digest is not None:
                    detail_msg = close_exc.strerror or str(close_exc)
                    msg = (
                        f"{prior_exc}; root directory cleanup also failed: {detail_msg}"
                        if prior_exc is not None
                        else f"Checkpoint {published_digest} published. "
                        f"Root directory cleanup failed: {detail_msg}"
                    )
                    if close_exc.errno is not None:
                        raise OSError(close_exc.errno, msg) from close_exc
                    raise OSError(msg) from close_exc
                raise
    if success_line is not None:
        print(success_line)


if __name__ == "__main__":
    # Exactly no arguments publishes; exactly --verify only reads. Anything else touches nothing.
    if sys.argv[1:] not in ([], ["--verify"]):
        print("usage: seal_checkpoint.py [--verify]", file=sys.stderr)
        sys.exit(2)
    try:
        main(sys.argv[1:] == ["--verify"])
    except (OSError, ValueError, RecursionError) as error:
        sys.exit(str(error))
