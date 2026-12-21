"""Project host-verified Orca metadata or a gateway allowlist into a dispatch decision.

Run from the cross-session-handoff skill. The native result describes a snapshot,
never a lease on a host default. This command cannot select an account or send a job.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import math
import os
import re
import sqlite3
import stat
import subprocess
import sys
import time
from contextlib import ExitStack, closing, contextmanager
from ctypes import wintypes
from pathlib import Path
from typing import Any

HOLD = {"decision": "hold"}
ACCOUNT_RUNTIME_FIELD = {"claude": "managedAuthRuntime", "codex": "managedHomeRuntime"}
MAC_ORCA_VERSION = "1.4.314"
WINDOWS_HOST_VERSION = "1.4.295"
# Fixture-tested compatibility for a Windows-managed distro with an exact caller match.
WINDOWS_DISTRO_COMPAT_VERSION = "1.4.285"
CALLER_SCOPE = ("launch", "workload", "workspace", "runtime_id")
ROUTE_SCOPE = ("provider", "model", "effort")
CLOCK_EXPIRING_AGENTS = ("codex", "opencode", "pi")
COHERENT_CATALOG = "agent-session.coherent-model-catalog.v1"
CATALOG_RELIST = "agent-session.model-catalog.relist.v1"
MAX_DISPATCH_FAILURES = 3
NON_TERMINAL_HANDLE_PREFIXES = ("structworker_", "orca_session_id:")
CERTIFIED_EXIT_KINDS = frozenset({"exited", "signaled", "operator_close"})
# Owner Ruling 551/e23006 (551/e23072): Anthropic's Fable pool already caps Fable at up to 50% of
# the shared weekly allowance and Orca reports fableWeekly.usedPercent on that 0-100% pool scale.
# Omit any automatic extra 50% cap by default (relying on Anthropic's 50% shared pool + 15% reserve
# floor, usedPercent <= 85%); explicit --fable-max-used-percent <N> is strictly opt-in.
DEFAULT_NATIVE_MAX_AGE_MS = 3_600_000
RECOVERABLE_ACTIVE_READ_ERRORS = frozenset(
    {
        "active-read-error",
        "stale-reading",
        "usage retry pending",
        "window-expired",
        "active-needs-signin",
        "active-reading-unavailable",
    }
)
STANDBY_UNREAD_STATUSES = frozenset({"not-read", "not_read"})


class WindowsStorage:
    """Pin local NTFS paths and verify their security descriptors by handle."""

    SYSTEM = "S-1-5-18"
    ADMINISTRATORS = "S-1-5-32-544"
    OWNER_RIGHTS = "S-1-3-4"
    TRUSTED_INSTALLER = "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464"
    # Ancestors may be shared for traversal and creation of siblings. Foreign
    # attribute writes, delete/delete-child and security changes are unsafe.
    ANCESTOR_MUTATION = 0x10000000 | 0x40000000 | 0xD0000 | 0x150

    def __init__(self):
        dll = getattr(ctypes, "WinDLL", None)
        last_error = getattr(ctypes, "get_last_error", None)
        if dll is None or last_error is None:
            raise OSError("Windows storage requires Win32")
        self.last_error = last_error
        self.win_error = getattr(ctypes, "WinError", OSError)
        kernel = dll("kernel32", use_last_error=True)
        security = dll("advapi32", use_last_error=True)
        ptr, dword, handle = ctypes.c_void_p, wintypes.DWORD, wintypes.HANDLE
        string, boolean = wintypes.LPCWSTR, wintypes.BOOL

        def bind(library, name, result, *args):
            function = getattr(library, name)
            function.restype = result
            function.argtypes = args
            return function

        self.open = bind(
            kernel, "CreateFileW", handle, string, dword, dword, ptr, dword, dword, handle
        )
        self.close = bind(kernel, "CloseHandle", boolean, handle)
        self.drive = bind(kernel, "GetDriveTypeW", wintypes.UINT, string)
        self.volume = bind(
            kernel,
            "GetVolumeInformationByHandleW",
            boolean,
            handle,
            ptr,
            dword,
            ptr,
            ptr,
            ptr,
            ptr,
            dword,
        )
        self.final_path = bind(
            kernel, "GetFinalPathNameByHandleW", dword, handle, ptr, dword, dword
        )
        self.info = bind(kernel, "GetFileInformationByHandle", boolean, handle, ptr)
        self.write = bind(kernel, "WriteFile", boolean, handle, ptr, dword, ptr, ptr)
        self.flush = bind(kernel, "FlushFileBuffers", boolean, handle)
        self.free = bind(kernel, "LocalFree", handle, handle)
        self.process = bind(kernel, "GetCurrentProcess", handle)
        self.open_token = bind(security, "OpenProcessToken", boolean, handle, dword, ptr)
        self.token_info = bind(
            security, "GetTokenInformation", boolean, handle, dword, ptr, dword, ptr
        )
        self.security = bind(
            security, "GetSecurityInfo", dword, handle, dword, dword, ptr, ptr, ptr, ptr, ptr
        )
        self.ace = bind(security, "GetAce", boolean, ptr, dword, ptr)
        self.sid_string = bind(security, "ConvertSidToStringSidW", boolean, ptr, ptr)
        token = handle()
        self.require(self.open_token(self.process(), 0x0008, ctypes.byref(token)))  # TOKEN_QUERY
        try:
            length = dword()
            self.token_info(token, 1, None, 0, ctypes.byref(length))  # TokenUser
            buffer = ctypes.create_string_buffer(length.value)
            self.require(self.token_info(token, 1, buffer, length.value, ctypes.byref(length)))
            self.owner = self.sid(ctypes.c_void_p.from_buffer(buffer))
        finally:
            self.close(token)

    def require(self, result):
        if not result:
            # use_last_error saves the failed call's code in ctypes before
            # restoring the thread's previous Win32 error.
            raise self.win_error(self.last_error())

    def sid(self, sid):
        string = ctypes.c_void_p()
        self.require(self.sid_string(sid, ctypes.byref(string)))
        try:
            return ctypes.wstring_at(string)
        finally:
            self.free(string)

    def check_acl(self, handle, *, private, directory, volume_root=False):
        owner, acl, descriptor = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
        # SE_FILE_OBJECT, OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION.
        error = self.security(
            handle,
            1,
            5,
            ctypes.byref(owner),
            None,
            ctypes.byref(acl),
            None,
            ctypes.byref(descriptor),
        )
        if error:
            raise self.win_error(error)
        try:
            administrators = {self.owner, self.SYSTEM, self.ADMINISTRATORS}
            if not owner.value or not acl.value:
                raise PermissionError("Unrestricted or unknown NTFS security descriptor")
            owners = {self.owner} if private else administrators
            if volume_root:
                # Windows Resource Protection can own the fixed drive root.
                # The exception does not grant access to the private objects.
                owners = owners | {self.TRUSTED_INSTALLER}
            if self.sid(owner) not in owners:
                raise PermissionError("Untrusted NTFS owner")
            inheritable = False
            count = ctypes.c_ushort.from_address(acl.value + 4).value  # ACL.AceCount
            for index in range(count):
                ace = ctypes.c_void_p()
                self.require(self.ace(acl, index, ctypes.byref(ace)))
                address = ace.value
                if address is None:
                    raise PermissionError("Unknown NTFS ACE")
                kind, flags = (ctypes.c_ubyte * 2).from_address(address)
                if kind == 1:  # ACCESS_DENIED_ACE_TYPE
                    continue
                if kind != 0:  # Only simple ACCESS_ALLOWED_ACE_TYPE is understood.
                    raise PermissionError("Unsupported NTFS ACE")
                mask = wintypes.DWORD.from_address(address + 4).value
                trusted = self.sid(address + 8) in administrators | {self.OWNER_RIGHTS}
                if trusted and flags & 1 and mask:  # OBJECT_INHERIT_ACE
                    inheritable = True
                if (
                    not trusted
                    and mask
                    and (private or (not flags & 8 and mask & self.ANCESTOR_MUTATION))
                ):
                    raise PermissionError("NTFS DACL grants access outside the owner boundary")
            if private and directory and not inheritable:
                raise PermissionError("NTFS private directory needs a file-inheritable DACL")
        finally:
            self.free(descriptor)

    @contextmanager
    def pin(self, path, *, directory=False, private=True, transient=False):
        # READ_CONTROL | FILE_READ_ATTRIBUTES. Hold the path against rename and
        # deletion, except for SQLite's transient rollback journal.
        handle = self.open(str(path), 0x20080, 7 if transient else 3, None, 3, 0x02200000, None)
        self.require(handle != ctypes.c_void_p(-1).value)
        try:
            info = (wintypes.DWORD * 13)()  # BY_HANDLE_FILE_INFORMATION
            self.require(self.info(handle, info))
            if (
                info[0] & (0x400 | 0x40)  # FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DEVICE
                or bool(info[0] & 0x10) != directory
                or (not directory and info[10] != 1)  # nNumberOfLinks
            ):
                raise PermissionError("Unsafe NTFS object")
            normalized = ctypes.create_unicode_buffer(32768)
            size = self.final_path(handle, normalized, len(normalized), 0)
            canonical = normalized.value.removeprefix("\\\\?\\")
            if not 0 < size < len(normalized) or Path(canonical) != path:
                raise PermissionError("NTFS path is not a direct local path")
            self.check_acl(
                handle,
                private=private,
                directory=directory,
                volume_root=not private and path == Path(path.anchor),
            )
            yield Path(canonical), handle
        finally:
            self.close(handle)

    @contextmanager
    def directory(self, raw):
        import ntpath

        if sys.version_info < (3, 13):
            raise PermissionError("Private NTFS storage requires Python 3.13 or later")
        path = Path(raw)
        if (
            not re.fullmatch(r"[A-Za-z]:\\", path.anchor)
            or path == Path(path.anchor)
            or any(
                ntpath.isreserved(part) or part in (".", "..")
                for part in raw.replace("/", "\\")[3:].split("\\")
                if part
            )
            or self.drive(path.anchor) != 3  # DRIVE_FIXED
        ):
            raise PermissionError("Expected a direct local NTFS directory")
        with ExitStack() as stack:
            for ancestor in reversed(path.parents):
                stack.enter_context(self.pin(ancestor, directory=True, private=False))
            canonical, handle = stack.enter_context(self.pin(path, directory=True))
            fs = ctypes.create_unicode_buffer(32)
            self.require(self.volume(handle, None, 0, None, None, None, fs, len(fs)))
            if fs.value != "NTFS":
                raise PermissionError("Expected NTFS")
            yield canonical

    def claim(self, path):
        # CREATE_NEW is atomic across processes. FILE_FLAG_WRITE_THROUGH and
        # FlushFileBuffers flush a marker before the caller can launch.
        handle = self.open(str(path), 0x40000000, 3, None, 1, 0x80200000, None)
        self.require(handle != ctypes.c_void_p(-1).value)
        try:
            self.check_acl(handle, private=True, directory=False)
            marker, written = ctypes.create_string_buffer(b"\n"), wintypes.DWORD()
            self.require(self.write(handle, marker, 1, ctypes.byref(written), None))
            if written.value != 1:
                raise OSError("Incomplete NTFS claim")
            self.require(self.flush(handle))
        finally:
            self.close(handle)


def _is_non_bool_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _certified_exit_cause(cause: Any, expected_kind: Any) -> bool:
    if (
        not isinstance(cause, dict)
        or not isinstance(expected_kind, str)
        or expected_kind not in CERTIFIED_EXIT_KINDS
    ):
        return False
    if cause.get("kind") != expected_kind:
        return False
    if expected_kind == "exited":
        code = cause.get("exitCode")
        return _is_non_bool_int(code) and code >= 0
    if expected_kind == "signaled":
        signal_num = cause.get("signal")
        return _is_non_bool_int(signal_num) and signal_num > 0
    return True


def _closed_terminal_ok(
    terminal: Any,
    handle: str,
    *,
    require_exit_cause: str | None = None,
    require_verdict: bool = False,
) -> bool:
    if not isinstance(terminal, dict):
        return False
    verdict_ok = (
        terminal.get("verdict") == "exited"
        if require_verdict
        else ("verdict" not in terminal or terminal.get("verdict") == "exited")
    )
    if (
        terminal.get("handle") != handle
        or terminal.get("connected") is not False
        or terminal.get("writable") is not False
        or not verdict_ok
    ):
        return False
    cause = terminal.get("exitCause")
    if require_exit_cause is not None:
        return _certified_exit_cause(cause, require_exit_cause)
    if cause is not None:
        kind = cause.get("kind") if isinstance(cause, dict) else None
        return _certified_exit_cause(cause, kind)
    return True


def local_result(envelope: Any, runtime_id: str) -> dict:
    if not isinstance(envelope, dict) or envelope.get("ok") is not True:
        return {}
    meta, state = envelope.get("_meta"), envelope.get("result")
    if not isinstance(meta, dict) or not runtime_id or meta.get("runtimeId") != runtime_id:
        return {}
    return state if isinstance(state, dict) else {}


def exited_terminal(
    args: argparse.Namespace,
    detail: dict,
    latest: dict,
    task_list: dict,
    *,
    require_verdict: bool = False,
) -> bool:
    """Require release-proven PTY exit and native --retry-of Task claim eligibility.

    Both builds can report a disconnected pane as exited. AGY requires a failed
    or blocked Task even where the Mac runtime also permits a ready Task claim.
    """
    dispatch = detail.get("dispatch")
    worker = detail.get("worker")
    observation = detail.get("observation")
    projection = detail.get("projection")
    resource = detail.get("terminalResource")
    if (
        not isinstance(dispatch, dict)
        or not isinstance(worker, dict)
        or not isinstance(observation, dict)
        or not isinstance(projection, dict)
        or not isinstance(resource, dict)
    ):
        return False
    liveness = projection.get("liveness")
    if not isinstance(liveness, dict) or liveness.get("verdict") != "exited":
        return False

    scope = {"kind": "local", "hostId": "local"}
    if args.distro is not None:
        scope.update(kind="wsl", distro=args.distro)
    run_id = dispatch.get("runId")
    failure_count = dispatch.get("failureCount")
    launch = worker.get("startOptions")
    handle = worker.get("agentTerminalHandle")
    if not (
        "server" not in detail
        and "handedOnTo" in detail
        and detail["handedOnTo"] is None
        and isinstance(run_id, str)
        and bool(run_id)
        and _is_non_bool_int(failure_count)
        and 0 <= failure_count < MAX_DISPATCH_FAILURES
        and dispatch.get("hostScope") == scope
        and dispatch.get("taskId") == args.task
        and dispatch.get("id") == worker.get("dispatchId") == args.retry_of
        and dispatch.get("status") == "failed"
        and isinstance(launch, dict)
        and launch.get("agent") == args.provider
        and isinstance(handle, str)
        and bool(handle)
        and not handle.startswith(NON_TERMINAL_HANDLE_PREFIXES)
        and "addressable" not in observation
        and resource.get("ownerDispatchId") == args.retry_of
        and resource.get("terminalHandle") == handle
    ):
        return False

    latest_dispatch = latest.get("dispatch")
    tasks = task_list.get("tasks")
    if not (
        isinstance(latest_dispatch, dict)
        and latest_dispatch.get("id") == args.retry_of
        and latest_dispatch.get("task_id") == args.task
        and latest_dispatch.get("run_id") == run_id
        and latest_dispatch.get("status") == "failed"
        and task_list.get("runId") == run_id
        and task_list.get("legacyReadOnly") is False
        and isinstance(tasks, list)
    ):
        return False
    matched_tasks = [t for t in tasks if isinstance(t, dict) and t.get("id") == args.task]
    if (
        len(matched_tasks) != 1
        or matched_tasks[0].get("run_id") != run_id
        or matched_tasks[0].get("status") not in ("failed", "blocked")
    ):
        return False

    state = worker.get("state")
    stage = worker.get("stage")
    terminal = detail.get("terminal")
    obs_status = observation.get("status")
    source = liveness.get("source")

    if (
        state in ("stopped", "failed")
        and (state != "stopped" or stage == "process_stopped")
        and resource.get("ownershipState") == "released"
        and resource.get("releaseState") == "released"
        and source == "resource_release"
    ):
        if terminal is None and obs_status == "missing":
            return True
        return (
            obs_status == "exited"
            and observation.get("exactWorker") is True
            and _closed_terminal_ok(terminal, handle, require_verdict=require_verdict)
        )

    reason = dispatch.get("terminationReason")
    return (
        state == "failed"
        and stage == "process_exited"
        and isinstance(reason, str)
        and source == "execution_host"
        and resource.get("ownershipState") in ("owned", "released")
        and obs_status == "exited"
        and observation.get("exactWorker") is True
        and _closed_terminal_ok(
            terminal, handle, require_exit_cause=reason, require_verdict=require_verdict
        )
    )


def _valid_saved_account_id(provider: str, account: Any) -> bool:
    return (
        isinstance(account, str)
        and bool(account)
        and account.strip() == account
        and account.isprintable()
        and not any(ch.isspace() for ch in account)
        and not account.startswith("-")
        and "@" not in account
        and account not in ("system", f"{provider}-system-default")
    )


EXEMPT_NON_FABLE_CLAUDE_ALIASES = frozenset({"opus", "sonnet", "haiku"})
EXEMPT_NON_FABLE_CLAUDE_PREFIXES = ("claude-opus-", "claude-sonnet-", "claude-haiku-")


def _is_exempt_non_fable_claude_model(model: object) -> bool:
    if not isinstance(model, str):
        return False
    norm = model.strip().casefold()
    if not norm:
        return False
    return norm in EXEMPT_NON_FABLE_CLAUDE_ALIASES or norm.startswith(
        EXEMPT_NON_FABLE_CLAUDE_PREFIXES
    )


def _switch_command(
    provider: str,
    account: str,
    orca: str,
    orca_args: list[str] | tuple[str, ...] = (),
) -> list[str]:
    if (
        provider not in ("claude", "codex", "antigravity")
        or not _valid_saved_account_id(provider, account)
        or not isinstance(orca, str)
        or not orca
        or not Path(orca).is_absolute()
    ):
        raise ValueError("account")
    return [
        orca,
        *orca_args,
        "account",
        "select",
        "--agent",
        provider,
        "--account",
        account,
        "--json",
    ]


def _resolve_fable_cap(args: argparse.Namespace, grant: dict | None = None) -> float | None:
    cli_val = getattr(args, "fable_max_used_percent", None)
    grant_val = grant.get("fableMaxUsedPercent") if isinstance(grant, dict) else None
    if cli_val is not None and not percentage(cli_val):
        raise ValueError("authorization")
    if grant_val is not None and not percentage(grant_val):
        raise ValueError("authorization")
    if cli_val is not None and grant_val is not None and float(cli_val) != float(grant_val):
        raise ValueError("authorization")
    resolved = grant_val if grant_val is not None else cli_val
    return float(resolved) if resolved is not None else None


def _recommend_standby_enabled(args: argparse.Namespace, grant: dict | None = None) -> bool:
    cli_flag = bool(getattr(args, "recommend_standby", False))
    if isinstance(grant, dict) and "recommendStandby" in grant:
        raw = grant["recommendStandby"]
        if type(raw) is not bool:
            raise ValueError("authorization")
        return cli_flag or raw
    return cli_flag


def _fable_requested(args: argparse.Namespace, grant: dict) -> bool:
    return (
        args.provider == "claude"
        and "fable" in str(grant.get("resolvedModel", args.model)).casefold()
    )


def _meta_has_reading_fault(meta: Any) -> bool:
    if not isinstance(meta, dict):
        return True
    return (
        any(
            meta.get(k)
            for k in (
                "failureKind",
                "authFailureAccount",
                "signedOutAt",
                "unverifiableOwner",
                "ownerNotSetUp",
            )
        )
        or ("apiKeyBilling" in meta and meta["apiKeyBilling"] is not False)
        or "chatBilledMethod" in meta
    )


def _collect_antigravity_standby_unread(
    data: dict, allowed_ids: Any, selected: str | None
) -> list[str]:
    """Identify Antigravity 1.4.312+ (#68348) inactive 'not-read' standbys distinct from broken creds."""
    limits = data.get("rateLimits")
    state = data.get("antigravity")
    if not isinstance(limits, dict) or not isinstance(state, dict):
        return []
    inactive_reads = limits.get("inactiveAntigravityReads")
    if not isinstance(inactive_reads, list):
        return []
    accounts = state.get("accounts")
    unread: list[str] = []
    seen: set[str] = set()
    for candidate in allowed_ids:
        if (
            candidate == selected
            or candidate in seen
            or not _valid_saved_account_id("antigravity", candidate)
        ):
            continue
        seen.add(candidate)
        acc_row = one_row(accounts, "id", candidate)
        if not acc_row or acc_row.get("needsSignIn") or acc_row.get("runsOnSystemDefault"):
            continue
        read_row = one_row(inactive_reads, "accountId", candidate)
        if not read_row:
            continue
        status = read_row.get("status")
        meta = read_row.get("usageMetadata", {})
        if (
            isinstance(status, str)
            and status.strip().lower() in STANDBY_UNREAD_STATUSES
            and read_row.get("error") is None
            and not _meta_has_reading_fault(acc_row)
            and not _meta_has_reading_fault(read_row)
            and not _meta_has_reading_fault(meta)
        ):
            unread.append(candidate)
    return sorted(unread)


def _validate_native_window(
    window: Any, now: int, *, antigravity_bucket: bool = False
) -> tuple[str, float | None, int | None]:
    """Validate a single native quota window. Returns (state, used_percent, future_reset_ms).

    state is 'ok', 'expired' (valid integer resetsAt <= now), or 'corrupt'.
    """
    if not isinstance(window, dict):
        return ("corrupt", None, None)
    used = window.get("usedPercent")
    if not percentage(used):
        return ("corrupt", None, None)
    if "windowMinutes" in window and (
        not _is_non_bool_int(window["windowMinutes"]) or window["windowMinutes"] < 0
    ):
        return ("corrupt", None, None)
    reset = window.get("resetsAt")
    unused_agy_reset = (
        antigravity_bucket
        and used == 0
        and (reset is None or (_is_non_bool_int(reset) and reset == 0))
    )
    if not unused_agy_reset:
        if not _is_non_bool_int(reset):
            return ("corrupt", None, None)
        if reset <= now:
            return ("expired", float(used), None)
        return ("ok", float(used), reset)
    return ("ok", float(used), None)


def _native_reading_has_integrity_fault(
    provider: str,
    reading: Any,
    account_id: str,
    slot: str,
    distro: str | None,
    now: int,
) -> bool:
    """Detect non-recoverable integrity/spoofing/corrupt-window faults on an active native reading."""
    if not isinstance(reading, dict):
        return False
    if reading.get("provider") not in (None, provider):
        return True
    meta = reading.get("usageMetadata", {})
    if not isinstance(meta, dict):
        return True
    if (
        any(meta.get(k) for k in ("unverifiableOwner", "ownerNotSetUp"))
        or ("apiKeyBilling" in meta and meta["apiKeyBilling"] is not False)
        or "chatBilledMethod" in meta
    ):
        return True
    expected_slot = {"accountId": account_id, "runtime": slot, "wslDistro": distro}
    if any(k in meta and meta[k] != expected_slot for k in ("readingAccount", "attemptedAccount")):
        return True
    if provider == "antigravity" and "account" in meta:
        if not isinstance(meta["account"], dict) or meta["account"].get("id") != account_id:
            return True
    if "retryAtMs" in meta and not _is_non_bool_int(meta["retryAtMs"]):
        return True
    if reading.get("status") == "ok" and reading.get("error") is None:
        if provider != "antigravity" and (
            meta.get("readingAccount") != expected_slot
            or meta.get("attemptedAccount") != expected_slot
        ):
            return True
        if provider == "antigravity":
            if reading.get("monthly") is not None:
                if _validate_native_window(reading["monthly"], now)[0] == "corrupt":
                    return True
            buckets = reading.get("buckets")
            if isinstance(buckets, list):
                for bucket in buckets:
                    if not isinstance(bucket, dict):
                        return True
                    dis = bucket.get("disabled", False)
                    if dis is True:
                        continue
                    if dis is not False:
                        return True
                    if (
                        _validate_native_window(bucket, now, antigravity_bucket=True)[0]
                        == "corrupt"
                    ):
                        return True
        else:
            for key in ("session", "weekly", "monthly", "fableWeekly"):
                win = reading.get(key)
                if win is not None and _validate_native_window(win, now)[0] == "corrupt":
                    return True
    return False


def _reading_summary_for_native(
    provider: str,
    reading: Any,
    now: int,
    *,
    account_id: str,
    slot: str,
    distro: str | None,
    fable_cap: float | None = None,
    enforce_fable: bool = False,
    max_age_ms: int = DEFAULT_NATIVE_MAX_AGE_MS,
) -> tuple[bool, float | None, int | None, bool]:
    """Check whether a native account-list rateLimits row is attributed, fresh, valid, and healthy."""
    if not isinstance(reading, dict):
        return (False, None, None, False)
    meta = reading.get("usageMetadata", {})
    if (
        reading.get("provider") not in (None, provider)
        or reading.get("status") != "ok"
        or reading.get("error") is not None
        or not isinstance(meta, dict)
        or _meta_has_reading_fault(meta)
        or not fresh(reading.get("updatedAt"), now, max_age_ms)
    ):
        return (False, None, None, False)
    expected_slot = {"accountId": account_id, "runtime": slot, "wslDistro": distro}
    if any(k in meta and meta[k] != expected_slot for k in ("readingAccount", "attemptedAccount")):
        return (False, None, None, False)
    if provider == "antigravity":
        if "account" in meta and (
            not isinstance(meta["account"], dict) or meta["account"].get("id") != account_id
        ):
            return (False, None, None, False)
    else:
        if (
            meta.get("readingAccount") != expected_slot
            or meta.get("attemptedAccount") != expected_slot
        ):
            return (False, None, None, False)
    if "retryAtMs" in meta and (not _is_non_bool_int(meta["retryAtMs"]) or meta["retryAtMs"] > now):
        return (False, None, None, False)
    used_values: list[float] = []
    resets: list[int] = []
    if provider == "antigravity":
        if reading.get("monthly") is not None:
            m_state, m_used, m_reset = _validate_native_window(reading["monthly"], now)
            if m_state != "ok" or m_used is None:
                return (False, None, None, False)
            used_values.append(m_used)
            if m_reset is not None:
                resets.append(m_reset)
        buckets = reading.get("buckets")
        if not isinstance(buckets, list) or not buckets:
            return (False, None, None, False)
        for bucket in buckets:
            if not isinstance(bucket, dict):
                return (False, None, None, False)
            dis = bucket.get("disabled", False)
            if dis is True:
                continue
            if dis is not False:
                return (False, None, None, False)
            b_state, b_used, b_reset = _validate_native_window(bucket, now, antigravity_bucket=True)
            if b_state != "ok" or b_used is None:
                return (False, None, None, False)
            used_values.append(b_used)
            if b_reset is not None:
                resets.append(b_reset)
    else:
        for key in ("session", "weekly", "monthly"):
            win = reading.get(key)
            if win is None:
                continue
            w_state, w_used, w_reset = _validate_native_window(win, now)
            if w_state != "ok" or w_used is None:
                return (False, None, None, False)
            used_values.append(w_used)
            if w_reset is not None:
                resets.append(w_reset)
        if provider == "claude" and (enforce_fable or fable_cap is not None):
            fable_win = reading.get("fableWeekly")
            f_state, f_used, f_reset = _validate_native_window(fable_win, now)
            if f_state != "ok" or f_used is None:
                return (False, None, None, False)
            if fable_cap is not None and f_used > fable_cap:
                return (False, f_used, None, True)
            used_values.append(f_used)
            if f_reset is not None:
                resets.append(f_reset)
    if not used_values:
        return (False, None, None, False)
    max_used = max(used_values)
    ok = (max_used <= 85.0) if enforce_fable else (max_used < 100.0)
    return (ok, max_used, min(resets) if resets else None, False)


def native_with_recommendations(args: argparse.Namespace, data: dict) -> dict:
    """Read-only native selection that surfaces named healthy standbys & AGY unread rows on fault."""
    try:
        fable_cap = _resolve_fable_cap(args)
    except ValueError:
        return reason("authorization")
    provider = args.provider
    model_arg = getattr(args, "model", None)
    fable_exempt = provider == "claude" and _is_exempt_non_fable_claude_model(model_arg)
    enforce_fable = provider == "claude" and not fable_exempt
    effective_fable_cap = None if fable_exempt else fable_cap
    state = data.get(provider)
    raw_limits_present = "rateLimits" in data
    raw_limits = data.get("rateLimits")
    if not isinstance(state, dict) or not isinstance(state.get("accounts"), list):
        return HOLD
    if raw_limits_present and raw_limits is not None and not isinstance(raw_limits, dict):
        return reason("evidence")
    limits = raw_limits if isinstance(raw_limits, dict) else {}
    now = time.time_ns() // 1_000_000
    slot = "host" if args.distro is None else "wsl"
    unread = (
        _collect_antigravity_standby_unread(data, args.allowed, state.get("selectedAccountId"))
        if provider == "antigravity"
        else []
    )
    if provider == "antigravity":
        if args.distro is not None:
            return HOLD
        selected = state.get("selectedAccountId")
        active_matches = selected == state.get("activeAccountId")
    else:
        lanes = state.get("activeAccountIdsByRuntime")
        if not isinstance(lanes, dict):
            return HOLD
        if slot == "wsl":
            distros = lanes.get("wsl")
            if not args.distro or not isinstance(distros, dict):
                return HOLD
            selected = distros.get(args.distro)
        else:
            selected = lanes.get("host")
        active_matches = True

    def _account_row_ok(account_id: str) -> bool:
        if not _valid_saved_account_id(provider, account_id) or account_id == args.failed:
            return False
        row = one_row(state["accounts"], "id", account_id)
        if not row or row.get("needsSignIn") or row.get("runsOnSystemDefault"):
            return False
        if provider != "antigravity":
            if (
                row.get(ACCOUNT_RUNTIME_FIELD[provider]) != slot
                or row.get("wslDistro") != args.distro
            ):
                return False
            if provider == "claude" and row.get("authMethod") != "subscription-oauth":
                return False
        return True

    active_fable_over_cap = False
    active_ok = (
        active_matches
        and isinstance(selected, str)
        and selected in args.allowed
        and _account_row_ok(selected)
    )
    if active_ok and isinstance(selected, str):
        if raw_limits_present:
            if not isinstance(raw_limits, dict):
                active_ok = False
            else:
                active_reading = limits.get(provider)
                if isinstance(active_reading, dict):
                    if _native_reading_has_integrity_fault(
                        provider, active_reading, selected, slot, args.distro, now
                    ):
                        return reason("evidence")
                    reading_ok, _, _, active_fable_over_cap = _reading_summary_for_native(
                        provider,
                        active_reading,
                        now,
                        account_id=selected,
                        slot=slot,
                        distro=args.distro,
                        fable_cap=effective_fable_cap,
                        enforce_fable=enforce_fable,
                    )
                    active_ok = reading_ok
                elif active_reading is None:
                    # Fail closed when rateLimits is present but the active provider reading is null/missing.
                    active_ok = False
                else:
                    return reason("evidence")
        elif enforce_fable:
            active_ok = False
    if active_ok and isinstance(selected, str):
        out: dict[str, Any] = {"decision": "selected", "account": selected}
        if unread:
            out["standby_unread"] = unread
        return out

    # Active seat failed, is stale/errored, or is outside --allowed: scan healthy --allowed standbys.
    if provider == "claude":
        inactive_rows = limits.get("inactiveClaudeAccounts", [])
    elif provider == "codex":
        inactive_rows = limits.get("inactiveCodexAccounts", [])
    else:
        inactive_rows = limits.get("antigravityAccounts", [])

    ranked: list[tuple[int, int, int, float, str]] = []
    seen: set[str] = set()
    for candidate in args.allowed:
        if candidate == selected or candidate in seen or not _account_row_ok(candidate):
            continue
        seen.add(candidate)
        cached = one_row(inactive_rows, "accountId", candidate)
        if not isinstance(cached, dict) or cached.get("isFetching") is True:
            continue
        if "updatedAt" in cached and not fresh(cached["updatedAt"], now, DEFAULT_NATIVE_MAX_AGE_MS):
            continue
        reading = cached.get("rateLimits")
        if reading is None:
            continue
        ok, max_used, reset_ms, _ = _reading_summary_for_native(
            provider,
            reading,
            now,
            account_id=candidate,
            slot=slot,
            distro=args.distro,
            fable_cap=effective_fable_cap,
            enforce_fable=enforce_fable,
        )
        if ok and max_used is not None and max_used <= 85.0:
            ranked.append(
                (
                    0,
                    0 if reset_ms is not None else 1,
                    reset_ms if reset_ms is not None else sys.maxsize,
                    max_used,
                    candidate,
                )
            )
    if ranked:
        ranked.sort()
        _, _, _, best_used, best_id = ranked[0]
        rec_out: dict[str, Any] = {
            "decision": "hold",
            "reason": "owner-selection-required",
            "recommended_account": best_id,
            "recommended_headroom_percent": round(100.0 - best_used, 2),
            "switch_command": _switch_command(provider, best_id, args.orca, args.orca_arg),
            "standby_unread": unread,
        }
        if active_fable_over_cap:
            rec_out["fable_cap_exceeded"] = True
        return rec_out
    if unread:
        return {
            "decision": "hold",
            "reason": "standby-unread",
            "standby_unread": unread,
        }
    hold_out: dict[str, Any] = {
        "decision": "hold",
        "reason": "no-eligible-alternate",
        "standby_unread": [],
    }
    if active_fable_over_cap:
        hold_out["fable_cap_exceeded"] = True
    return hold_out


def native(args: argparse.Namespace, state: dict) -> dict:
    if not isinstance(state.get("accounts"), list):
        return HOLD
    lanes = state.get("activeAccountIdsByRuntime")
    if not isinstance(lanes, dict):
        return HOLD
    slot = "host" if args.distro is None else "wsl"
    if slot == "wsl":
        distros = lanes.get("wsl")
        if not args.distro or not isinstance(distros, dict):
            return HOLD
        selected = distros.get(args.distro)
    else:
        selected = lanes.get("host")
    if not isinstance(selected, str) or selected in ("", "system", args.failed):
        return HOLD
    if selected not in args.allowed:
        return HOLD
    matched = [a for a in state["accounts"] if isinstance(a, dict) and a.get("id") == selected]
    if len(matched) != 1:
        return HOLD
    account = matched[0]
    if (
        account.get(ACCOUNT_RUNTIME_FIELD[args.provider]) != slot
        or account.get("wslDistro") != args.distro
    ):
        return HOLD
    if account.get("needsSignIn") or account.get("runsOnSystemDefault"):
        return HOLD
    if args.provider == "claude" and account.get("authMethod") != "subscription-oauth":
        return HOLD
    return {"decision": "selected", "account": selected}


def one_row(rows: Any, key: str, value: str) -> dict:
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        return {}
    matches = [row for row in rows if row.get(key) == value]
    return matches[0] if len(matches) == 1 else {}


def fresh(stamp: Any, now: int, max_age: int) -> bool:
    return _is_non_bool_int(stamp) and 0 <= now - stamp <= max_age


def percentage(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 100


def remaining(
    window: dict, now: int, minutes: int | None = None, *, antigravity_bucket: bool = False
) -> float:
    used = window["usedPercent"]
    reset = window["resetsAt"]
    unused_antigravity_reset = (
        antigravity_bucket
        and used == 0
        and (reset is None or (_is_non_bool_int(reset) and reset == 0))
    )
    if (
        not percentage(used)
        or not _is_non_bool_int(window["windowMinutes"])
        or window["windowMinutes"] < 0
        or (minutes is not None and window["windowMinutes"] != minutes)
        or (antigravity_bucket and window.get("disabled", False) is not False)
        # Enabled AGY buckets can report null (1.4.297 PR #59234) or Unix epoch 0 (1.4.295) while unused.
        or (not unused_antigravity_reset and not _is_non_bool_int(reset))
    ):
        raise ValueError("window")
    if not unused_antigravity_reset and reset <= now:
        raise ValueError("window-expired")
    return 100 - used


def available(
    provider: str,
    reading: dict,
    profile: dict,
    account: str,
    now: int,
    age: int,
    *,
    fable_max_used_percent: float | None = None,
) -> tuple[float, bool]:
    headroom, fits_windows, _, _ = available_details(
        provider,
        reading,
        profile,
        account,
        now,
        age,
        fable_max_used_percent=fable_max_used_percent,
    )
    return headroom, fits_windows


def available_details(
    provider: str,
    reading: dict,
    profile: dict,
    account: str,
    now: int,
    age: int,
    *,
    fable_max_used_percent: float | None = None,
) -> tuple[float, bool, int | None, bool]:
    meta = reading.get("usageMetadata", {})
    slot = {"accountId": account, "runtime": "host", "wslDistro": None}
    # Integrity, ownership, billing, attribution, and grant checks fail closed immediately (non-recoverable).
    if reading["provider"] != provider:
        raise ValueError("provider")
    if not isinstance(meta, dict):
        raise ValueError("metadata")
    if any(meta.get(k) for k in ("unverifiableOwner", "ownerNotSetUp")):
        raise ValueError("ownership")
    if ("apiKeyBilling" in meta and meta["apiKeyBilling"] is not False) or (
        "chatBilledMethod" in meta
    ):
        raise ValueError("billing")
    if not percentage(profile["allocationRemainingPercent"]):
        raise ValueError("allocation")
    if any(k in meta and meta[k] != slot for k in ("readingAccount", "attemptedAccount")):
        raise ValueError("identity")
    if provider == "antigravity" and "account" in meta:
        if not isinstance(meta["account"], dict) or meta["account"].get("id") != account:
            raise ValueError("identity")
    # Recoverable active-seat telemetry / auth / freshness faults may fail over to an authorized standby.
    if (
        reading["status"] != "ok"
        or reading["error"] is not None
        or any(meta.get(k) for k in ("failureKind", "authFailureAccount"))
    ):
        raise ValueError("active-read-error")
    if not fresh(reading["updatedAt"], now, age):
        raise ValueError("stale-reading")
    if "retryAtMs" in meta:
        if not _is_non_bool_int(meta["retryAtMs"]):
            raise ValueError("metadata")
        if meta["retryAtMs"] > now:
            raise ValueError("usage retry pending")
    allowances = []
    future_resets: list[int] = []
    fits_windows = True
    fable_cap_exceeded = False
    if provider == "antigravity":
        # Match AGY buckets by unique (group, name); 1.4.295+ also exports optional id and windowName.
        needed = {(w["group"], w["name"]): w["applicable"] for w in profile["buckets"]}
        if len(needed) != len(profile["buckets"]) or not all(
            type(v) is bool for v in needed.values()
        ):
            raise ValueError("bucket scope")
        if any(not isinstance(part, str) or not part for pair in needed for part in pair):
            raise ValueError("bucket name")
        if reading.get("monthly") is not None:
            allowances.append(remaining(reading["monthly"], now, 43200))
            m_reset = reading["monthly"].get("resetsAt")
            if _is_non_bool_int(m_reset) and m_reset > now:
                future_resets.append(m_reset)
        found = set()
        for bucket in reading["buckets"]:
            key = (bucket["group"], bucket["name"])
            if key in found or key not in needed:
                raise ValueError("bucket identity")
            found.add(key)
            if needed[key]:
                allowances.append(remaining(bucket, now, antigravity_bucket=True))
                b_reset = bucket.get("resetsAt")
                if _is_non_bool_int(b_reset) and b_reset > now:
                    future_resets.append(b_reset)
        if not any(needed.values()) or any(yes and k not in found for k, yes in needed.items()):
            raise ValueError("missing bucket")
    else:
        if meta["readingAccount"] != slot or meta["attemptedAccount"] != slot:
            raise ValueError("identity")
        if provider == "codex" and (not profile["plan"] or reading["planType"] != profile["plan"]):
            raise ValueError("plan")
        windows = profile["windows"]
        fields = {"session", "weekly", "monthly"}
        if provider == "claude":
            fields.add("fableWeekly")
        if (
            set(windows) != fields
            or not all(type(v) is bool for v in windows.values())
            or not any(windows.values())
        ):
            raise ValueError("window scope")
        if reading.get("buckets"):
            raise ValueError("unclassified pool")
        forecasts = profile.get("requiredByWindow", {})
        if (
            not isinstance(forecasts, dict)
            or not forecasts.keys() <= fields
            or not all(windows[k] and percentage(v) for k, v in forecasts.items())
        ):
            raise ValueError("window forecast")
        for field, required in windows.items():
            # A reported general plan window constrains every workload. Fable has a model-specific pool.
            if required or (field != "fableWeekly" and reading.get(field) is not None):
                minutes = {"session": 300, "weekly": 10080, "monthly": 43200, "fableWeekly": 10080}
                left = remaining(reading[field], now, minutes[field])
                allowances.append(left)
                w_reset = reading[field].get("resetsAt")
                if _is_non_bool_int(w_reset) and w_reset > now:
                    future_resets.append(w_reset)
                min_left = forecasts.get(field, 0)
                if field == "fableWeekly" and required and fable_max_used_percent is not None:
                    cap_floor = 100.0 - fable_max_used_percent
                    if left < cap_floor:
                        fable_cap_exceeded = True
                    min_left = max(min_left, cap_floor)
                fits_windows &= left >= min_left
    return (
        min(allowances),
        fits_windows,
        (min(future_resets) if future_resets else None),
        fable_cap_exceeded,
    )


def profile_meter(
    args: argparse.Namespace,
    snapshot: dict,
    grant: dict,
    account: str,
    *,
    active: bool,
    now: int,
    fable_max_used_percent: float | None = None,
) -> tuple[float, bool]:
    headroom, fits_windows, _, _ = profile_meter_details(
        args,
        snapshot,
        grant,
        account,
        active=active,
        now=now,
        fable_max_used_percent=fable_max_used_percent,
    )
    return headroom, fits_windows


def profile_meter_details(
    args: argparse.Namespace,
    snapshot: dict,
    grant: dict,
    account: str,
    *,
    active: bool,
    now: int,
    fable_max_used_percent: float | None = None,
) -> tuple[float, bool, int | None, bool]:
    profile = grant["profiles"][account]
    state, limits = snapshot[args.provider], snapshot["rateLimits"]
    row = one_row(state["accounts"], "id", account)
    if (
        account in ("system", f"{args.provider}-system-default")
        or not row
        or profile["entitled"] is not True
    ):
        raise ValueError("profile")
    fable_active = _fable_requested(args, grant)
    effective_fable_cap = fable_max_used_percent if fable_active else None
    if fable_active:
        included = profile["plan"] in {
            "max",
            "max-5x",
            "max-20x",
            "ultra",
            "team-premium",
            "enterprise-seat-premium",
        }
        offer = profile.get("offer", {})
        if not included:
            included = (
                profile["plan"] in {"pro", "team-standard", "enterprise-seat-standard"}
                and offer.get("included") is True
                and offer.get("model") == grant.get("resolvedModel", args.model)
                and _is_non_bool_int(offer.get("expiresAt"))
                and now < offer["expiresAt"]
            )
        if not included or not all(
            profile["windows"][k] is True for k in ("weekly", "fableWeekly")
        ):
            raise ValueError("plan or model window")
    if args.provider == "antigravity":
        cached = one_row(limits["antigravityAccounts"], "accountId", account)
        if (
            not cached
            or cached["active"] is not active
            or cached.get("selected", False) is not active
        ):
            raise ValueError("shared slot")
        if active:
            current = state["currentAccount"]
            if (
                current["identityKnown"] is not True
                or current.get("unread")
                or current.get("cannotRefresh")
                or current.get("expiredAt")
                or not current.get("subject")
                or current["subject"] != row["subject"]
                or state.get("chatUsesAgy") is not True
                or state.get("agyAdcAuth")
                or state.get("chatAgySignedOut")
                or state.get("chatKeyOnAgy")
                or state.get("chatGoogleSignInInUse", "agy") != "agy"
            ):
                raise ValueError("shared login")
        reading = cached["rateLimits"]
        if not isinstance(reading, dict):
            raise ValueError("active-reading-unavailable" if active else "inactive reading")
        cached_left, cached_fits, cached_reset, cached_fable = available_details(
            args.provider, reading, profile, account, now, grant["maxAgeMs"]
        )
        if not active:
            return cached_left, cached_fits, cached_reset, cached_fable
        live = limits[args.provider]
        if not isinstance(live, dict):
            raise ValueError("active-reading-unavailable")
        live_meta = live.get("usageMetadata")
        if live_meta is not None and not isinstance(live_meta, dict):
            raise ValueError("metadata")
        live_acc = live_meta.get("account") if isinstance(live_meta, dict) else None
        if live_acc is not None:
            if not isinstance(live_acc, dict) or live_acc.get("id") != account:
                raise ValueError("shared login attribution")
        elif live.get("status") == "ok" and live.get("error") is None:
            raise ValueError("shared login attribution")
        live_left, live_fits, live_reset, live_fable = available_details(
            args.provider, live, profile, account, now, grant["maxAgeMs"]
        )
        resets = [r for r in (cached_reset, live_reset) if r is not None]
        return (
            min(cached_left, live_left),
            cached_fits and live_fits,
            min(resets) if resets else None,
            cached_fable or live_fable,
        )
    else:
        if (
            row.get(ACCOUNT_RUNTIME_FIELD[args.provider]) != "host"
            or row.get("wslDistro") is not None
            or row.get("runsOnSystemDefault")
            or (args.provider == "claude" and row.get("authMethod") != "subscription-oauth")
        ):
            raise ValueError("saved slot")
        if row.get("needsSignIn"):
            raise ValueError("active-needs-signin" if active else "saved slot")
        if active:
            reading = limits[args.provider]
            if not isinstance(reading, dict):
                raise ValueError("active-reading-unavailable")
        else:
            rows = limits[
                "inactiveClaudeAccounts" if args.provider == "claude" else "inactiveCodexAccounts"
            ]
            cached = one_row(rows, "accountId", account)
            if cached["isFetching"] is not False or not fresh(
                cached["updatedAt"], now, grant["maxAgeMs"]
            ):
                raise ValueError("inactive reading")
            reading = cached["rateLimits"]
    return available_details(
        args.provider,
        reading,
        profile,
        account,
        now,
        grant["maxAgeMs"],
        fable_max_used_percent=effective_fable_cap,
    )


def valid_launch_scope(scope: dict) -> bool:
    return (
        isinstance(scope, dict)
        and set(scope) == set(CALLER_SCOPE + ROUTE_SCOPE)
        and all(
            isinstance(v, str) and v.strip() and v.isprintable() and not v.startswith("-")
            for v in scope.values()
        )
        and scope["provider"] in ("codex", "claude", "antigravity")
        and scope["launch"] in ("bot", "worker")
        and scope["model"].casefold() not in {"auto", "default"}
        and scope["workspace"].startswith(("id:", "folder:"))
        and bool(scope["workspace"].partition(":")[2].strip())
    )


def unique_object(pairs: list[tuple[str, Any]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate evidence")
    return result


def launch_policy() -> dict:
    """Accept the protected execution owner's grant, including any observation receipt."""
    if os.name == "posix":
        info = os.fstat(sys.stdin.fileno())
        if stat.S_ISREG(info.st_mode) and (
            info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600
        ):
            raise PermissionError("expected private launch policy")
    return json.load(sys.stdin.buffer, object_pairs_hook=unique_object)


def catalog_attestation_error(args: argparse.Namespace, grant: dict, catalog: dict) -> str | None:
    """Validate owner catalogReceipt against the 19-field contract; return diagnostic or None.

    The owner must verify the source before issuing a grant. Neither the picker
    action nor any number of finished CLI projections supplies this receipt.
    A shorter listing can retain an ID and a new ID observation can inherit an
    old effort. Both observation clocks must identify this exact listing.
    """
    if args.provider in CLOCK_EXPIRING_AGENTS:
        if "catalogReceipt" in grant:
            return f"catalogReceipt forbidden for clock-expiring provider '{args.provider}'"
        return None
    if args.provider not in ("antigravity", "claude"):
        return f"unsupported catalog attestation provider '{args.provider}'"
    # Only the Antigravity picker requests a forced relist. Claude needs direct
    # observation of a completed listing on the coherent catalog capability.
    relist = args.provider == "antigravity"
    stamp = catalog["fetchedAt"]
    if stamp > grant["verifiedAt"]:
        return "catalog.fetchedAt exceeds grant.verifiedAt"
    receipt = grant.get("catalogReceipt")
    if receipt is None:
        return "missing catalogReceipt"
    if not isinstance(receipt, dict):
        return "catalogReceipt must be a JSON object"
    expected = {
        "runtimeId": args.runtime_id,
        "hostId": "local",
        "worktree": args.workspace,
        "agent": args.provider,
        "capability": CATALOG_RELIST if relist else COHERENT_CATALOG,
        "mechanism": "Refresh models" if relist else "agentSession.modelCatalog",
        "waitForListing": True,
        "relist": relist,
        "verified": True,
        "success": True,
        "source": "latest-unmerged-listing",
        "origin": catalog["origin"],
        "model": args.model,
        "resolvedModel": grant.get("resolvedModel", args.model),
        "modelObservedAt": stamp,
        "retained": False,
        "effort": args.effort,
        "effortObservedAt": stamp,
        "inherited": False,
    }
    missing = sorted(set(expected) - set(receipt))
    if missing:
        return f"missing catalogReceipt field(s): {', '.join(missing)}"
    extra = sorted(set(receipt) - set(expected))
    if extra:
        return f"unexpected catalogReceipt field(s): {', '.join(extra)}"
    # Compare JSON types as well as values (True == 1 and int == float in Python).
    for key, exp_val in expected.items():
        if canonical(receipt[key]) != canonical(exp_val):
            return f"catalogReceipt.{key} mismatch"
    return None


def catalog_attested(args: argparse.Namespace, grant: dict, catalog: dict) -> bool:
    """Return True iff owner catalogReceipt passes the exact 19-field contract."""
    return catalog_attestation_error(args, grant, catalog) is None


def listed_route(args: argparse.Namespace, catalog: dict, expected_model: str) -> bool:
    # Pinned CLI projection fields. Extra scope, provenance or clock fields
    # are ambiguous until qualified, even on clock-expiring catalogs.
    model = one_row(catalog.get("models"), "id", args.model)
    effort = one_row(model.get("efforts"), "value", args.effort)
    return (
        catalog.keys()
        <= {
            "agent",
            "origin",
            "fetchedAt",
            "models",
            "fastModeSupport",
            "listingNamesConfiguredModel",
            "defaultHoldsInEveryWorkspace",
            "modelsDifferByWorkspace",
        }
        and catalog.get("agent") == args.provider
        and catalog.get("origin") in ("live-session", "probe")
        and model.keys()
        <= {
            "id",
            "label",
            "description",
            "isDefault",
            "defaultEffort",
            "declaredDefaultEffort",
            "efforts",
            "effortsKnown",
            "resolvedModel",
            "levelVariants",
            "chatEfforts",
            "supportsFastMode",
            "defaultFastMode",
            "supportsAutoMode",
            "serviceTiers",
        }
        and isinstance(expected_model, str)
        and bool(expected_model)
        and (args.model if model.get("resolvedModel") is None else model["resolvedModel"])
        == expected_model
        and model.get("effortsKnown", True) is True
        and bool(effort)
        and effort.keys() <= {"value", "label", "description"}
    )


def persistent_authorized(args: argparse.Namespace, grant: dict) -> bool:
    """Admit effort='persistent' only for bounded Codex coordinator bot grants."""
    budget = grant.get("persistentBudget")
    return (
        args.provider == "codex"
        and args.launch == "bot"
        and grant.get("complexity") == "complex"
        and grant.get("persistentCoordinatorAuthorized") is True
        and isinstance(budget, dict)
        and _is_non_bool_int(budget.get("maxGoalTokenBudget"))
        and budget["maxGoalTokenBudget"] > 0
    )


def capacity(args: argparse.Namespace, read: Any, grant: dict, *, preview: bool) -> dict:
    """Use a grant supplied by the execution owner, independently of the request on argv."""
    try:
        fable_cap = _resolve_fable_cap(args, grant)
        recommend = _recommend_standby_enabled(args, grant)
    except ValueError:
        return reason("authorization")
    scope = {key: getattr(args, key) for key in CALLER_SCOPE + ROUTE_SCOPE}
    if (
        grant["scope"] != scope
        or not valid_launch_scope(scope)
        or not _is_non_bool_int(grant["maxAgeMs"])
        or not 0 < grant["maxAgeMs"] <= 30 * 60 * 1000
        or not percentage(grant["requiredPercent"])
        or grant["launchSelectionFenced"] is not True
        or grant["complexity"] not in ("routine", "complex")
        or (args.effort == "persistent" and not persistent_authorized(args, grant))
        or (
            grant["complexity"] == "complex"
            and args.effort not in ("high", "xhigh", "max", "ultra", "persistent")
        )
        or (args.provider in ("claude", "antigravity") and grant["runningSessions"] != "keep")
        or (args.provider == "antigravity" and grant["sharedLoginSafe"] is not True)
    ):
        return reason("authorization")

    def result(*argv: str) -> dict:
        envelope = json.loads(read(*argv), object_pairs_hook=unique_object)
        if argv[0] == "agent" and (
            not isinstance(envelope, dict)
            or not envelope.keys() <= {"id", "ok", "_meta", "result"}
            or envelope.get("_meta") != {"runtimeId": args.runtime_id}
        ):
            return {}
        return local_result(envelope, args.runtime_id)

    def current(now: int) -> bool:
        return (
            fresh(grant["verifiedAt"], now, grant["maxAgeMs"])
            and _is_non_bool_int(grant["expiresAt"])
            and now < grant["expiresAt"]
        )

    if not current(time.time_ns() // 1_000_000):
        return reason("authorization")
    workspace = result(
        "worktree", "show", "--worktree", args.workspace, "--environment", "local", "--json"
    )["worktree"]
    if workspace["hostId"] != "local" or args.workspace not in (
        "id:" + workspace["id"],
        workspace["id"],
    ):
        return reason("workspace")
    catalog = result(
        "agent",
        "models",
        "--agent",
        args.provider,
        "--worktree",
        args.workspace,
        "--environment",
        "local",
        "--json",
    )
    if not catalog:
        return reason("evidence")
    if not listed_route(args, catalog, grant.get("resolvedModel", args.model)):
        return reason("model")
    age = grant["maxAgeMs"]
    if args.provider in CLOCK_EXPIRING_AGENTS:
        # The upstream listing expires at 15 minutes, even for a longer grant.
        age = min(age, 15 * 60 * 1000 - 1)
    if not fresh(catalog.get("fetchedAt"), time.time_ns() // 1_000_000, age):
        return reason("stale")
    if (cat_err := catalog_attestation_error(args, grant, catalog)) is not None:
        return {"decision": "hold", "reason": "catalog-unknown", "detail": cat_err}
    data = result("account", "list", "--json")
    now = time.time_ns() // 1_000_000
    if not current(now) or not fresh(catalog["fetchedAt"], now, age):
        return reason("stale")
    state, limits = data[args.provider], data["rateLimits"]
    if limits[args.provider + "Target"] != {"runtime": "host", "wslDistro": None}:
        return reason("host")
    if args.provider == "antigravity":
        selected = state["selectedAccountId"]
        if selected != state["activeAccountId"] or any(
            (row["active"] is not (row["accountId"] == selected))
            or (row.get("selected", False) is not (row["accountId"] == selected))
            for row in limits["antigravityAccounts"]
        ):
            return reason("shared-login")
    else:
        selected = state["activeAccountIdsByRuntime"]["host"]
    if (
        not isinstance(selected, str)
        or selected in ("", "system")
        or selected not in grant["profiles"]
    ):
        return reason("authorization")
    active_error: str | None = None
    active_fable_over_cap = False
    try:
        headroom, fits_windows, _, active_fable_over_cap = profile_meter_details(
            args, data, grant, selected, active=True, now=now, fable_max_used_percent=fable_cap
        )
    except ValueError as exc:
        err_msg = str(exc)
        if err_msg not in RECOVERABLE_ACTIVE_READ_ERRORS:
            raise
        active_error = err_msg
        headroom = -1.0
        fits_windows = False

    if active_error is not None or headroom < 15 or active_fable_over_cap:
        unread = (
            _collect_antigravity_standby_unread(data, grant["profiles"], selected)
            if args.provider == "antigravity"
            else []
        )
        ranked: list[tuple[int, int, float, str]] = []
        for account in grant["profiles"]:
            if account == selected or not _valid_saved_account_id(args.provider, account):
                continue
            try:
                candidate, fits, reset_ms, cand_fable_over_cap = profile_meter_details(
                    args,
                    data,
                    grant,
                    account,
                    active=False,
                    now=now,
                    fable_max_used_percent=fable_cap,
                )
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
            if (
                fits
                and not cand_fable_over_cap
                and candidate >= max(15, grant["requiredPercent"])
                and grant["profiles"][account]["allocationRemainingPercent"]
                >= grant["requiredPercent"]
            ):
                ranked.append(
                    (
                        0 if reset_ms is not None else 1,
                        reset_ms if reset_ms is not None else sys.maxsize,
                        -candidate,
                        account,
                    )
                )
        if ranked:
            ranked.sort()
            _, _, neg_headroom, best_account = ranked[0]
            if not recommend:
                return reason("owner-selection-required")
            out: dict[str, Any] = {
                "decision": "hold",
                "reason": "owner-selection-required",
                "recommended_account": best_account,
                "recommended_headroom_percent": round(-neg_headroom, 2),
                "switch_command": _switch_command(
                    args.provider, best_account, args.orca, args.orca_arg
                ),
                "standby_unread": unread,
            }
            if active_error is not None:
                out["active_read_error"] = active_error
            if active_fable_over_cap:
                out["fable_cap_exceeded"] = True
            return out
        if recommend:
            hold_out: dict[str, Any] = {
                "decision": "hold",
                "reason": "standby-unread" if unread else "no-eligible-alternate",
                "standby_unread": unread,
            }
            if active_error is not None:
                hold_out["active_read_error"] = active_error
            if active_fable_over_cap:
                hold_out["fable_cap_exceeded"] = True
            return hold_out
        if active_error is not None:
            raise ValueError(active_error)
        return reason("no-eligible-alternate")
    if (
        not fits_windows
        or min(headroom, grant["profiles"][selected]["allocationRemainingPercent"])
        < grant["requiredPercent"]
    ):
        return reason("allocation")
    if preview:
        return {"decision": "eligible"}
    # The owner provisions one durable directory per effect destination. All callers for the
    # same work share it. A crash after the exclusive claim needs destination reconciliation.
    root = grant["claimDirectory"]
    if not isinstance(root, str) or not os.path.isabs(root):
        return reason("claim")
    key = hashlib.sha256(args.workload.encode()).hexdigest()
    if sys.platform == "win32":
        storage = WindowsStorage()
        with storage.directory(root) as directory:
            storage.claim(directory / key)
    elif not claim_posix(root, key):
        return reason("claim")
    return {"decision": "admit"}


def claim_posix(root: str, key: str) -> bool:
    if sys.platform == "win32":
        return False
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            return False
        os.mkdir(key, mode=0o700, dir_fd=directory)
        os.fsync(directory)
        return True
    finally:
        os.close(directory)


def reason(code: str) -> dict:
    return {"decision": "hold", "reason": code}


def read_selection(
    args: argparse.Namespace, grant: dict | None = None, *, preview: bool = False
) -> dict:
    checking_capacity = args.mode == "capacity"
    recommend_native = bool(getattr(args, "recommend_standby", False)) and not checking_capacity
    if getattr(args, "fable_max_used_percent", None) is not None:
        try:
            _resolve_fable_cap(args)
        except ValueError:
            return reason("authorization")
        if not checking_capacity and not recommend_native:
            return reason("authorization")
    if checking_capacity and (
        args.provider not in ("claude", "codex", "antigravity") or args.distro is not None
    ):
        return reason("host")
    if not checking_capacity and (
        (
            args.provider not in ("claude", "codex", "antigravity")
            if recommend_native
            else args.provider not in ACCOUNT_RUNTIME_FIELD
        )
        or not args.allowed
    ):
        return HOLD
    retry = (args.failed, args.task, args.retry_of)
    if any(value is not None for value in retry) and not all(retry):
        return HOLD
    if any(isinstance(value, str) and value.startswith("-") for value in retry):
        return HOLD
    # Never consult the host slot from a distro or another distro's slot.
    caller_distros = {d for k in ("WSL_DISTRO_NAME", "ORCA_CLI_WSL_DISTRO") if (d := os.getenv(k))}
    try:
        caller_cwd = os.getcwd()
    except OSError:
        return HOLD
    for cwd in (caller_cwd, os.getenv("ORCA_CLI_CWD", "")):
        unc = re.match(r"^//(?:wsl\.localhost|wsl\$)/([^/]+)(?:/|$)", cwd.replace("\\", "/"), re.I)
        if unc:
            caller_distros.add(unc[1])
    if caller_distros != ({args.distro} if args.distro is not None else set()):
        return HOLD
    executable = Path(args.orca)
    if not executable.is_absolute():
        return HOLD
    if sys.platform == "win32":
        if executable.suffix.casefold() != ".exe" or (
            checking_capacity and sys.version_info < (3, 13)
        ):
            return HOLD
    elif executable.exists() and (not executable.is_file() or not os.access(executable, os.X_OK)):
        return HOLD

    def read(*argv: str) -> str:
        return subprocess.run(
            [args.orca, *args.orca_arg, *argv],
            executable=args.orca,
            stdin=subprocess.DEVNULL,
            encoding="utf-8",
            capture_output=True,
            check=True,
            timeout=15,
        ).stdout

    try:
        if args.distro is not None:
            platform, version = "win32", WINDOWS_DISTRO_COMPAT_VERSION
        elif checking_capacity and sys.platform == "win32":
            platform, version = "win32", WINDOWS_HOST_VERSION
        else:
            platform, version = "darwin", MAC_ORCA_VERSION
        if read("--version").strip() != version:
            return HOLD
        response = json.loads(
            read("status", "--environment", "local", "--json"), object_pairs_hook=unique_object
        )
        status = local_result(response, args.runtime_id)
        if status.get("target") != {"kind": "local"}:
            return HOLD
        runtime = status.get("runtime")
        if not isinstance(runtime, dict) or runtime.get("reachable") is not True:
            return HOLD
        if runtime.get("runtimeId") != args.runtime_id or runtime.get("appVersion") != version:
            return HOLD
        host = json.loads(
            read("host", "name", "--environment", "local", "--json"),
            object_pairs_hook=unique_object,
        )
        if local_result(host, args.runtime_id).get("platform") != platform:
            return HOLD
        if checking_capacity:
            capabilities = runtime.get("capabilities")
            if not isinstance(capabilities, list) or not all(
                isinstance(item, str) for item in capabilities
            ):
                return {
                    "decision": "hold",
                    "reason": "catalog-unknown",
                    "detail": "runtime.capabilities must be a list of strings",
                }
            if COHERENT_CATALOG not in capabilities:
                return {
                    "decision": "hold",
                    "reason": "catalog-unknown",
                    "detail": f"missing runtime capability {COHERENT_CATALOG}",
                }
            if args.provider == "antigravity" and CATALOG_RELIST not in capabilities:
                return {
                    "decision": "hold",
                    "reason": "catalog-unknown",
                    "detail": f"missing runtime capability {CATALOG_RELIST}",
                }
            return capacity(
                args, read, launch_policy() if grant is None else grant, preview=preview
            )
        if args.retry_of:
            prior = json.loads(
                read(
                    "orchestration",
                    "worker-show",
                    "--dispatch",
                    args.retry_of,
                    "--environment",
                    "local",
                    "--full",
                    "--json",
                )
            )
            detail = local_result(prior, args.runtime_id)
            dispatch = detail.get("dispatch")
            run_id = dispatch.get("runId") if isinstance(dispatch, dict) else None
            if not isinstance(run_id, str) or not run_id or run_id.startswith("-"):
                return HOLD
            latest = json.loads(
                read(
                    "orchestration",
                    "dispatch-show",
                    "--task",
                    args.task,
                    "--environment",
                    "local",
                    "--full",
                    "--json",
                )
            )
            tasks = json.loads(
                read(
                    "orchestration",
                    "task-list",
                    "--run",
                    run_id,
                    "--environment",
                    "local",
                    "--full",
                    "--json",
                )
            )
            if not exited_terminal(
                args,
                detail,
                local_result(latest, args.runtime_id),
                local_result(tasks, args.runtime_id),
                require_verdict=(platform == "darwin"),
            ):
                return HOLD
        if recommend_native:
            accounts = json.loads(
                read("account", "list", "--json"), object_pairs_hook=unique_object
            )
            return native_with_recommendations(args, local_result(accounts, args.runtime_id))
        accounts = json.loads(read("account", "list", "--agent", args.provider, "--json"))
        return native(args, local_result(accounts, args.runtime_id))
    except FileExistsError:
        return reason("already-claimed") if checking_capacity else HOLD
    except (
        AttributeError,
        KeyError,
        TypeError,
        OSError,
        ValueError,
        RecursionError,
        subprocess.SubprocessError,
    ):
        return reason("evidence") if checking_capacity else HOLD


def choose(args: argparse.Namespace, policy: dict) -> dict:
    """Check workload-authorized candidates through the same host gate as an explicit launch."""
    purpose = policy["purpose"]
    exclusions = policy["excludeFamilies"]
    families = {"openai", "anthropic", "google"}
    if (
        purpose not in ("heavy-general", "model-specific", "independent-review")
        or not isinstance(exclusions, list)
        or not set(exclusions) <= families
        or (
            purpose == "independent-review"
            and (
                policy.get("authorFamily") not in families
                or policy["authorFamily"] not in exclusions
            )
        )
        or (args.launch == "bot" and not args.configured)
    ):
        return reason("authorization")
    choices = []
    for grant in policy["candidates"]:
        scope = grant["scope"]
        if not valid_launch_scope(scope) or any(scope[k] != getattr(args, k) for k in CALLER_SCOPE):
            return reason("authorization")
        if grant["claimDirectory"] != policy["claimDirectory"]:
            return reason("claim")
        provider = scope["provider"]
        model = grant.get("resolvedModel", scope["model"])
        family = next(
            (
                family
                for prefix, family in (
                    ("claude-", "anthropic"),
                    ("gemini-", "google"),
                    ("gpt-", "openai"),
                )
                if model.startswith(prefix)
            ),
            None,
        )
        if family is None or family in exclusions:
            continue
        preferred = (provider, family) in (("codex", "openai"), ("antigravity", "google"))
        choices.append((purpose == "heavy-general" and not preferred, grant))
    last = reason("no-eligible-route")
    for _, grant in sorted(choices, key=lambda choice: choice[0]):
        candidate = argparse.Namespace(**vars(args))
        candidate.mode = "capacity"
        candidate.provider, candidate.model, candidate.effort = (
            grant["scope"][k] for k in ROUTE_SCOPE
        )
        preview = read_selection(candidate, grant, preview=True)
        if preview.get("decision") != "eligible":
            prev_reason = preview.get("reason")
            last_reason = last.get("reason")
            if last_reason != "owner-selection-required" and (
                prev_reason == "owner-selection-required" or last_reason != "standby-unread"
            ):
                last = preview if preview != HOLD else reason("host")
            continue
        route = {k: grant["scope"][k] for k in ROUTE_SCOPE}
        if args.configured and args.configured != list(route.values()):
            return reason("saved-route")
        # Re-read the winning route immediately before the single shared workload claim.
        admitted = read_selection(candidate, grant)
        if admitted == HOLD:
            return reason("host")
        if admitted["decision"] == "admit" and args.launch == "worker":
            return {**admitted, **route}
        return admitted
    return last


def gateway(args: argparse.Namespace) -> dict:
    # A single model name can have several backing credentials. Exclude mixed pools.
    denied = {route for kind, route in args.candidate if kind not in {"api-key", "local-model"}}
    eligible = set(args.allowed).difference(denied, args.tried)
    routes = list(dict.fromkeys(route for _, route in args.candidate if route in eligible))
    if args.binding not in {"bifrost", "omniroute-direct"} or not routes:
        return HOLD
    resolved = {tuple(pair) for pair in args.resolved}
    for route in routes:
        provider, _, model = route.partition("/")
        if (
            not model
            or (provider, model) not in resolved
            or not all(route.split("/"))
            or not route.isprintable()
            or any(c.isspace() for c in route)
        ):
            return HOLD
        if args.binding == "omniroute-direct" and provider.casefold() in {"auto", "combo"}:
            return HOLD
    if args.binding == "omniroute-direct":
        return {"model": routes[0]}
    return {"model": routes[0], "fallbacks": routes[1:]}


def label(value: Any) -> bool:
    return (
        isinstance(value, str)
        and 0 < len(value) <= 256
        and value.isprintable()
        and bool(value.strip())
    )


def amount(value: Any) -> bool:
    return _is_non_bool_int(value) and 0 <= value < 2**63


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def pool_headroom(
    db: sqlite3.Connection, pool: dict, product: str, now: int, grant: dict
) -> tuple[str, int]:
    org, key = pool["organization"], pool["grant"]
    if (
        not label(org)
        or not label(key)
        or pool["verified"] is not True
        or not label(pool["kind"])
        or pool["kind"].casefold() in {"unknown", "unverified", "unspecified"}
        or not isinstance(pool["products"], list)
        or not amount(pool["balanceMicros"])
        or not _is_non_bool_int(pool["expiresAt"])
        or not fresh(pool["verifiedAt"], now, grant["maxAgeMs"])
    ):
        return "funding-unknown", 0
    reflected = pool["reflectedCharges"]
    if not isinstance(reflected, dict) or not all(
        label(k) and amount(v) for k, v in reflected.items()
    ):
        return "funding-unknown", 0
    stamp = pool["verifiedAt"]
    digest = hashlib.sha256(canonical(pool).encode()).hexdigest()
    previous = db.execute(
        "SELECT stamp,digest FROM snapshots WHERE org=? AND pool=?", (org, key)
    ).fetchone()
    if previous and stamp < previous[0]:
        return "conflicting-balance", 0
    if previous and stamp == previous[0] and digest != previous[1]:
        db.execute("UPDATE snapshots SET digest='' WHERE org=? AND pool=?", (org, key))
        return "conflicting-balance", 0
    db.execute("INSERT OR REPLACE INTO snapshots VALUES(?,?,?,?)", (org, key, stamp, digest))
    if product not in pool["products"]:
        return "coverage", 0
    if pool["kind"] == "monthly-linked-console" and (
        pool.get("linkedOrganization") != org
        or product
        not in {"messages", "message-batches", "console-playground", "managed-agents", "agent-sdk"}
    ):
        return "coverage", 0
    if pool["expiresAt"] <= grant["finishBy"]:
        return "expiry", 0
    balance = pool["balanceMicros"]
    if balance == 0:
        return "zero-balance", 0
    for bound, cost, ref in db.execute(
        "SELECT bound,cost,ref FROM jobs WHERE org=? AND pool=?", (org, key)
    ):
        if cost is None:
            balance -= bound
        elif ref not in reflected:
            if cost > bound:
                return "funding-overrun", 0
            balance -= cost
        elif reflected[ref] != cost:
            return "conflicting-balance", 0
    return "insufficient-funds", balance


def reserve(db: sqlite3.Connection, args: argparse.Namespace, grant: dict, now: int) -> dict:
    if db.execute("SELECT 1 FROM jobs WHERE job=?", (args.workload,)).fetchone():
        return reason("already-reserved")
    budget = grant["maxCostMicros"]
    if (
        not isinstance(grant.get("requestSha256"), str)
        or re.fullmatch(r"[0-9a-f]{64}", grant["requestSha256"]) is None
        or not amount(budget)
        or not budget
        or not _is_non_bool_int(grant["finishBy"])
        or not now < grant["finishBy"] <= grant["expiresAt"]
    ):
        return reason("forecast")
    last = "funding-unknown"
    for index, route in enumerate(grant["routes"]):
        if (
            not isinstance(route, dict)
            or route.get("approved") is not True
            or route.get("grantBound") is not True
            or route.get("billingSurface") != "claude-platform"
            or (route.get("provider"), route.get("product"), route.get("model"))
            != ("anthropic", args.product, args.model)
        ):
            continue
        org, key = route.get("organization"), route.get("grant")
        pools = [
            p
            for p in grant["pools"]
            if isinstance(p, dict)
            and p.get("verified") is True
            and _is_non_bool_int(p.get("verifiedAt"))
            and (p.get("organization"), p.get("grant")) == (org, key)
        ]
        if not pools:
            continue
        latest = max(pools, key=lambda p: p["verifiedAt"])
        if any(
            canonical(p) != canonical(latest)
            for p in pools
            if p["verifiedAt"] == latest["verifiedAt"]
        ):
            if label(org) and label(key) and fresh(latest["verifiedAt"], now, grant["maxAgeMs"]):
                db.execute(
                    """INSERT INTO snapshots VALUES(?,?,?,'')
                           ON CONFLICT(org,pool) DO UPDATE SET stamp=excluded.stamp,digest=''
                           WHERE snapshots.stamp<=excluded.stamp""",
                    (org, key, latest["verifiedAt"]),
                )
            last = "conflicting-balance"
            continue
        try:
            code, left = pool_headroom(db, latest, args.product, now, grant)
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
        if left >= budget:
            db.execute(
                "INSERT INTO jobs(job,org,pool,product,model,bound,request) VALUES(?,?,?,?,?,?,?)",
                (args.workload, org, key, args.product, args.model, budget, grant["requestSha256"]),
            )
            return {"decision": "reserved", "route": index}
        if code != "funding-unknown":
            last = code
    return reason(last)


def reconcile(db: sqlite3.Connection, args: argparse.Namespace, receipt: dict) -> dict:
    saved = db.execute(
        "SELECT org,pool,product,model,receipt,request FROM jobs WHERE job=?", (args.workload,)
    ).fetchone()
    if not saved or (
        receipt["provider"] != "anthropic"
        or receipt["job"] != args.workload
        or receipt["requestSha256"] != saved[5]
        or (receipt["organization"], receipt["grant"], receipt["product"], args.model) != saved[:4]
        or args.product != saved[2]
        or (args.product == "message-batches" and receipt["custom_id"] != args.workload)
        or receipt["terminalVerified"] is not True
        or receipt["costVerified"] is not True
        or not amount(receipt["actualMicros"])
        or not label(receipt["reference"])
    ):
        return reason("attribution")
    outcome = receipt["outcome"]
    if outcome not in {"succeeded", "expired", "errored", "canceled"}:
        return reason("await-terminal")
    output = receipt.get("outputSha256")
    if outcome == "succeeded" and (
        receipt.get("outputVerified") is not True
        or not isinstance(output, str)
        or re.fullmatch(r"[0-9a-f]{64}", output) is None
    ):
        return reason("output")
    usage = None
    if outcome == "succeeded" or receipt["actualMicros"] or "usage" in receipt:
        if receipt.get("model") != args.model:
            return reason("attribution")
        counts = receipt["usage"]
        usage = {
            k: counts[k]
            for k in (
                "input_tokens",
                "output_tokens",
                "cache_read_input_tokens",
                "cache_creation_input_tokens",
            )
        }
        if not all(amount(v) for v in usage.values()):
            return reason("usage")
    elif "model" in receipt and receipt["model"] != args.model:
        return reason("attribution")
    # Only provider-verified terminal outcomes and charges may release the bound.
    digest = hashlib.sha256(canonical(receipt).encode()).hexdigest()
    if saved[4] is not None:
        return {"decision": "reconciled"} if saved[4] == digest else reason("conflicting-receipt")
    db.execute(
        "UPDATE jobs SET cost=?,ref=?,receipt=?,outcome=?,usage=?,output=? WHERE job=?",
        (
            receipt["actualMicros"],
            receipt["reference"],
            digest,
            outcome,
            canonical(usage),
            output if outcome == "succeeded" else None,
            args.workload,
        ),
    )
    return {"decision": "reconciled"}


def funded(args: argparse.Namespace, grant: dict) -> dict:
    root = Path(args.ledger_dir)
    if sys.platform == "win32":
        storage = WindowsStorage()
        try:
            with ExitStack() as stack:
                root = stack.enter_context(storage.directory(args.ledger_dir))
                file = root / "funding.sqlite3"
                for suffix in ("-wal", "-shm"):
                    # This ledger uses SQLite's rollback journal and has no WAL contract.
                    try:
                        file.with_name(file.name + suffix).lstat()
                    except FileNotFoundError:
                        continue
                    return reason("ledger")
                try:
                    with storage.pin(file.with_name(file.name + "-journal"), transient=True):
                        pass
                except FileNotFoundError:
                    pass
                if args.action == "init":
                    os.close(os.open(file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
                stack.enter_context(storage.pin(file))
                return funded_db(args, grant, file, str(root))
        except (FileNotFoundError, PermissionError):
            return reason("ledger")
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        return reason("ledger")
    directory = str(root.resolve())
    file = root / "funding.sqlite3"
    info = root.stat()
    if info.st_uid != os.geteuid() or info.st_mode & 0o077 or file.is_symlink():
        return reason("ledger")
    if args.action == "init":
        os.close(os.open(file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    info = file.stat() if file.is_file() else None
    if (
        info is None
        or not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_uid != os.geteuid()
        or info.st_mode & 0o077
    ):
        return reason("ledger")
    return funded_db(args, grant, file, directory)


def funded_db(args: argparse.Namespace, grant: dict, file: Path, directory: str) -> dict:
    if args.action == "init":
        # Exclusive creation also fences partial initialization. Only the owner may recover it.
        with closing(sqlite3.connect(file.as_uri() + "?mode=rw", uri=True)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE binding(directory TEXT NOT NULL, id TEXT NOT NULL)")
            generation = os.urandom(16).hex()
            db.execute("INSERT INTO binding VALUES(?,?)", (directory, generation))
            db.execute("""CREATE TABLE jobs(
                job TEXT PRIMARY KEY, org TEXT NOT NULL, pool TEXT NOT NULL, product TEXT NOT NULL,
                model TEXT NOT NULL, bound INTEGER NOT NULL, request TEXT NOT NULL, cost INTEGER,
                ref TEXT, receipt TEXT, outcome TEXT, usage TEXT, output TEXT, UNIQUE(org,ref))""")
            db.execute("""CREATE TABLE snapshots(
                org TEXT, pool TEXT, stamp INTEGER, digest TEXT, PRIMARY KEY(org,pool))""")
        return {"decision": "initialized", "ledgerId": generation}
    scope = {k: getattr(args, k) for k in ("workload", "product", "model")}
    if (
        grant["scope"] != scope
        or not all(label(x) for x in scope.values())
        or args.model.casefold() in {"default", "auto"}
        or args.product in {"interactive-claude-code", "claude-code", "extra-usage", "subscription"}
        or grant["authorized"] is not True
        or grant["useful"] is not True
        or grant["exclusiveFunding"] is not True
        or not _is_non_bool_int(grant["maxAgeMs"])
        or grant["maxAgeMs"] <= 0
        or not _is_non_bool_int(grant["expiresAt"])
    ):
        return reason("authorization")
    if grant["ledgerDirectory"] != directory:
        return reason("ledger")
    with closing(sqlite3.connect(file.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT directory, id FROM binding").fetchall() != [
            (directory, grant["ledgerId"])
        ]:
            return reason("ledger")
        now = time.time_ns() // 1_000_000
        if not fresh(grant["verifiedAt"], now, grant["maxAgeMs"]) or now >= grant["expiresAt"]:
            return reason("stale")
        if args.action == "reserve":
            return reserve(db, args, grant, now)
        return reconcile(db, args, grant["receipt"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    accounts = modes.add_parser("native", help="check the local provider's selected saved account")
    accounts.add_argument("--orca", required=True, help="executing host's trusted Orca executable")
    accounts.add_argument("--provider", required=True)
    accounts.add_argument("--runtime-id", required=True)
    accounts.add_argument("--distro", help="exact Windows-managed WSL distribution")
    accounts.add_argument("--failed", help="account of the proven failed attempt")
    accounts.add_argument("--task", help="original Task ID for a replacement")
    accounts.add_argument("--retry-of", help="failed terminal Dispatch ID for the same Task")
    accounts.add_argument(
        "--model",
        help="optional target model ID; on Claude --recommend-standby, only recognized non-Fable models/aliases (claude-opus-*, claude-sonnet-*, claude-haiku-*, opus, sonnet, haiku) are exempt from fableWeekly gating",
    )
    preflight = modes.add_parser(
        "capacity", help="claim one eligible new launch using the owner's grant on stdin"
    )
    for name in ("orca", "provider", "runtime-id", "workload", "workspace", "model", "effort"):
        preflight.add_argument("--" + name, required=True)
    preflight.add_argument("--launch", choices=("bot", "worker"), required=True)
    preflight.set_defaults(distro=None, failed=None, task=None, retry_of=None)
    choice = modes.add_parser("choose", help="admit a workload-authorized native route")
    for name in ("orca", "runtime-id", "workload", "workspace"):
        choice.add_argument("--" + name, required=True)
    choice.add_argument("--launch", choices=("bot", "worker"), required=True)
    choice.add_argument("--configured", nargs=3, metavar=("PROVIDER", "MODEL", "EFFORT"))
    choice.set_defaults(distro=None, failed=None, task=None, retry_of=None)
    for mode in (accounts, preflight, choice):
        mode.add_argument(
            "--orca-arg",
            action="append",
            default=[],
            help="fixed caller-supplied executable argument",
        )
        mode.add_argument(
            "--recommend-standby",
            action="store_true",
            default=False,
            help="surface named recommended_account, switch_command, and AGY standby_unread on hold",
        )
        mode.add_argument(
            "--fable-max-used-percent",
            type=float,
            default=None,
            help="opt-in ceiling against Orca's 0-100%% fableWeekly.usedPercent meter (omitted by default per Owner Ruling 551/e23006: relies on Anthropic's 50%% shared Fable pool + 15%% reserve floor; requires --recommend-standby on native; exempts non-Fable models like claude-opus-5-6, claude-sonnet-5-6, and claude-opus-5-5 when --model is supplied)",
        )
    api = modes.add_parser("gateway", help="emit request fields for the verified host binding")
    api.add_argument("--binding", required=True)
    api.add_argument(
        "--candidate", nargs=2, metavar=("CREDENTIAL_KIND", "MODEL"), action="append", default=[]
    )
    api.add_argument(
        "--resolved",
        nargs=2,
        metavar=("PROVIDER", "MODEL"),
        action="append",
        default=[],
        help="direct target resolved by the executing gateway owner",
    )
    api.add_argument("--tried", action="append", default=[], help="previously attempted route")
    for mode in (accounts, api):
        mode.add_argument("--allowed", action="append", default=[])
    credit = modes.add_parser("funded", help="reserve or reconcile an authorized API workload")
    credit.add_argument("action", choices=("init", "reserve", "reconcile"))
    credit.add_argument("--ledger-dir", required=True)
    for name in ("workload", "product", "model"):
        credit.add_argument("--" + name)
    args = parser.parse_args()
    if args.mode in ("native", "capacity", "choose"):
        # Read-only Orca children inherit the CLI environment without remote pairing defaults.
        for key in ("ORCA_ENVIRONMENT", "ORCA_PAIRING_CODE", "ORCA_REMOTE_PAIRING"):
            os.environ.pop(key, None)
    if args.mode in ("choose", "funded"):
        try:
            if args.mode == "choose":
                policy = launch_policy()
            else:
                policy = {} if args.action == "init" else json.load(sys.stdin.buffer)
            result = choose(args, policy) if args.mode == "choose" else funded(args, policy)
        except (
            ValueError,
            KeyError,
            AttributeError,
            TypeError,
            OSError,
            sqlite3.Error,
            RecursionError,
        ):
            result = reason("evidence")
    else:
        result = gateway(args) if args.mode == "gateway" else read_selection(args)
    if args.mode == "capacity" and result == HOLD:
        result = reason("host")
    print(json.dumps(result))
    return 3 if result.get("decision") == "hold" else 0


if __name__ == "__main__":
    sys.exit(main())
