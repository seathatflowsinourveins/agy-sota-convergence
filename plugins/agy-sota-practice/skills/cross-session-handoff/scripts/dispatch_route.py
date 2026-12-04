"""Project host-verified Orca metadata or a gateway allowlist into a dispatch decision.

Run from the cross-session-handoff skill. The native result describes a snapshot,
never a lease on a host default. This command cannot select an account or send a job.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from typing import Any

HOLD = {"decision": "hold"}
ACCOUNT_RUNTIME_FIELD = {"claude": "managedAuthRuntime", "codex": "managedHomeRuntime"}
MAC_ORCA_VERSION = "1.4.288"
# Fixture-tested compatibility for a Windows-managed distro with an exact caller match.
WINDOWS_DISTRO_COMPAT_VERSION = "1.4.285"
MAX_DISPATCH_FAILURES = 3
NON_TERMINAL_HANDLE_PREFIXES = ("structworker_", "orca_session_id:")
CERTIFIED_EXIT_KINDS = frozenset({"exited", "signaled", "operator_close"})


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
    terminal: Any, handle: str, *, require_exit_cause: str | None = None
) -> bool:
    if not isinstance(terminal, dict):
        return False
    if (
        terminal.get("handle") != handle
        or terminal.get("connected") is not False
        or terminal.get("writable") is not False
        or terminal.get("verdict") in ("live", "unverifiable")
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


def exited_terminal(args: argparse.Namespace, detail: dict, latest: dict, task_list: dict) -> bool:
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
            and _closed_terminal_ok(terminal, handle)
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
        and _closed_terminal_ok(terminal, handle, require_exit_cause=reason)
    )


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
    return type(value) in (int, float) and 0 <= value <= 100


def remaining(
    window: dict, now: int, minutes: int | None = None, *, antigravity_bucket: bool = False
) -> float:
    used = window["usedPercent"]
    reset = window["resetsAt"]
    if (
        not percentage(used)
        or not _is_non_bool_int(window["windowMinutes"])
        or window["windowMinutes"] < 0
        or (minutes is not None and window["windowMinutes"] != minutes)
        or not _is_non_bool_int(reset)
        or (antigravity_bucket and window.get("disabled", False) is not False)
        # Enabled AGY buckets can report the exact Unix epoch while unused.
        or (reset <= now and not (antigravity_bucket and reset == 0 and used == 0))
    ):
        raise ValueError("window")
    return 100 - used


def available(
    provider: str, reading: dict, profile: dict, account: str, now: int, age: int
) -> float:
    meta = reading.get("usageMetadata", {})
    if (
        reading["provider"] != provider
        or reading["status"] != "ok"
        or reading["error"] is not None
        or any(
            meta.get(k)
            for k in ("failureKind", "authFailureAccount", "unverifiableOwner", "ownerNotSetUp")
        )
        or not fresh(reading["updatedAt"], now, age)
        or not percentage(profile["allocationRemainingPercent"])
    ):
        raise ValueError("reading")
    if "retryAtMs" in meta and (not _is_non_bool_int(meta["retryAtMs"]) or meta["retryAtMs"] > now):
        raise ValueError("usage retry pending")
    allowances = [profile["allocationRemainingPercent"]]
    slot = {"accountId": account, "runtime": "host", "wslDistro": None}
    if provider == "antigravity":
        if any(k in meta and meta[k] != slot for k in ("readingAccount", "attemptedAccount")) or (
            "account" in meta and meta["account"]["id"] != account
        ):
            raise ValueError("identity")
        # AGY discards its internal bucket ID before exporting. A (group, name) pair must be unique.
        needed = {(w["group"], w["name"]): w["applicable"] for w in profile["buckets"]}
        if len(needed) != len(profile["buckets"]) or not all(
            type(v) is bool for v in needed.values()
        ):
            raise ValueError("bucket scope")
        if any(not isinstance(part, str) or not part for pair in needed for part in pair):
            raise ValueError("bucket name")
        if reading.get("monthly") is not None:
            allowances.append(remaining(reading["monthly"], now, 43200))
        found = set()
        for bucket in reading["buckets"]:
            key = (bucket["group"], bucket["name"])
            if key in found or key not in needed:
                raise ValueError("bucket identity")
            found.add(key)
            if needed[key]:
                allowances.append(remaining(bucket, now, antigravity_bucket=True))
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
        for field, required in windows.items():
            # A reported general plan window constrains every workload. Fable has a model-specific pool.
            if required or (field != "fableWeekly" and reading.get(field) is not None):
                minutes = {"session": 300, "weekly": 10080, "monthly": 43200, "fableWeekly": 10080}
                allowances.append(remaining(reading[field], now, minutes[field]))
    return min(allowances)


def profile_meter(
    args: argparse.Namespace, snapshot: dict, grant: dict, account: str, *, active: bool, now: int
) -> float:
    profile = grant["profiles"][account]
    state, limits = snapshot[args.provider], snapshot["rateLimits"]
    row = one_row(state["accounts"], "id", account)
    if (
        account in ("system", f"{args.provider}-system-default")
        or not row
        or profile["entitled"] is not True
    ):
        raise ValueError("profile")
    if (
        args.provider == "claude"
        and "fable" in grant.get("resolvedModel", args.model).casefold()
        and profile["windows"]["fableWeekly"] is not True
    ):
        raise ValueError("model window")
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
        cached_remaining = available(
            args.provider, reading, profile, account, now, grant["maxAgeMs"]
        )
        if not active:
            return cached_remaining
        live = limits[args.provider]
        if live["usageMetadata"]["account"]["id"] != account:
            raise ValueError("shared login attribution")
        return min(
            cached_remaining,
            available(args.provider, live, profile, account, now, grant["maxAgeMs"]),
        )
    else:
        if (
            row.get(ACCOUNT_RUNTIME_FIELD[args.provider]) != "host"
            or row.get("wslDistro") is not None
            or row.get("needsSignIn")
            or row.get("runsOnSystemDefault")
            or (args.provider == "claude" and row.get("authMethod") != "subscription-oauth")
        ):
            raise ValueError("saved slot")
        if active:
            reading = limits[args.provider]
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
    return available(args.provider, reading, profile, account, now, grant["maxAgeMs"])


def capacity(args: argparse.Namespace, read: Any) -> dict:
    """Use a grant supplied by the execution owner, independently of the request on argv."""
    grant = json.load(sys.stdin)
    scope = {
        key: getattr(args, key)
        for key in ("launch", "workload", "workspace", "provider", "model", "effort", "runtime_id")
    }
    if (
        grant["scope"] != scope
        or not all(isinstance(v, str) and v and not v.startswith("-") for v in scope.values())
        or args.model.casefold() in {"auto", "default"}
        or not args.workspace.startswith(("id:", "folder:"))
        or not _is_non_bool_int(grant["maxAgeMs"])
        or not 0 < grant["maxAgeMs"] <= 30 * 60 * 1000
        or not percentage(grant["requiredPercent"])
        or grant["launchSelectionFenced"] is not True
        or grant["complexity"] not in ("routine", "complex")
        or (
            grant["complexity"] == "complex"
            and args.effort not in ("high", "xhigh", "max", "ultra")
        )
        or (args.provider in ("claude", "antigravity") and grant["runningSessions"] != "keep")
        or (args.provider == "antigravity" and grant["sharedLoginSafe"] is not True)
    ):
        return reason("authorization")

    def result(*argv: str) -> dict:
        return local_result(json.loads(read(*argv)), args.runtime_id)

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
    model = one_row(catalog["models"], "id", args.model)
    expected_model = grant.get("resolvedModel", args.model)
    if (
        catalog["agent"] != args.provider
        or catalog["origin"] not in ("live-session", "probe")
        or catalog.get("unavailable")
        or catalog.get("listingInProgress")
        or catalog.get("waitExpired")
        or not model
        or not isinstance(expected_model, str)
        or not expected_model
        or (model.get("resolvedModel") or args.model) != expected_model
        or model.get("effortsKnown") is False
        or not one_row(model["efforts"], "value", args.effort)
    ):
        return reason("model")
    if not fresh(catalog["fetchedAt"], time.time_ns() // 1_000_000, grant["maxAgeMs"]):
        return reason("stale")
    data = result("account", "list", "--json")
    now = time.time_ns() // 1_000_000
    if not current(now) or not fresh(catalog["fetchedAt"], now, grant["maxAgeMs"]):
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
    headroom = profile_meter(args, data, grant, selected, active=True, now=now)
    if headroom < 15:
        for account in grant["profiles"]:
            if account in (selected, "", "system"):
                continue
            try:
                candidate = profile_meter(args, data, grant, account, active=False, now=now)
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
            if candidate >= max(15, grant["requiredPercent"]):
                return reason("owner-selection-required")
        return reason("no-eligible-alternate")
    if headroom < grant["requiredPercent"]:
        return reason("allocation")
    # The owner provisions one durable directory per effect destination. All callers for the
    # same work share it. A crash after the exclusive claim needs destination reconciliation.
    root = grant["claimDirectory"]
    if not isinstance(root, str) or not os.path.isabs(root):
        return reason("claim")
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            return reason("claim")
        key = hashlib.sha256(args.workload.encode()).hexdigest()
        os.mkdir(key, mode=0o700, dir_fd=directory)
        os.fsync(directory)
    finally:
        os.close(directory)
    return {"decision": "admit"}


def reason(code: str) -> dict:
    return {"decision": "hold", "reason": code}


def read_selection(args: argparse.Namespace) -> dict:
    checking_capacity = args.mode == "capacity"
    if checking_capacity and (
        args.provider not in ("claude", "codex", "antigravity") or args.distro is not None
    ):
        return reason("host")
    if not checking_capacity and (args.provider not in ACCOUNT_RUNTIME_FIELD or not args.allowed):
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
    # Account APIs reject explicit remote targeting. Also exclude inherited pairing defaults.
    env = os.environ.copy()
    for key in ("ORCA_ENVIRONMENT", "ORCA_PAIRING_CODE", "ORCA_REMOTE_PAIRING"):
        env.pop(key, None)

    def read(*argv: str) -> str:
        return subprocess.run(
            [args.orca, *argv],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
            env=env,
        ).stdout

    try:
        platform, version = (
            ("darwin", MAC_ORCA_VERSION)
            if args.distro is None
            else ("win32", WINDOWS_DISTRO_COMPAT_VERSION)
        )
        if read("--version").strip() != version:
            return HOLD
        response = json.loads(read("status", "--environment", "local", "--json"))
        status = local_result(response, args.runtime_id)
        if status.get("target") != {"kind": "local"}:
            return HOLD
        runtime = status.get("runtime")
        if not isinstance(runtime, dict) or runtime.get("reachable") is not True:
            return HOLD
        if runtime.get("runtimeId") != args.runtime_id or runtime.get("appVersion") != version:
            return HOLD
        host = json.loads(read("host", "name", "--environment", "local", "--json"))
        if local_result(host, args.runtime_id).get("platform") != platform:
            return HOLD
        if checking_capacity:
            return capacity(args, read)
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
            ):
                return HOLD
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
    preflight = modes.add_parser(
        "capacity", help="claim one eligible new launch using the owner's grant on stdin"
    )
    for name in ("orca", "provider", "runtime-id", "workload", "workspace", "model", "effort"):
        preflight.add_argument("--" + name, required=True)
    preflight.add_argument("--launch", choices=("bot", "worker"), required=True)
    preflight.set_defaults(distro=None, failed=None, task=None, retry_of=None)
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
    args = parser.parse_args()
    result = gateway(args) if args.mode == "gateway" else read_selection(args)
    if args.mode == "capacity" and result == HOLD:
        result = reason("host")
    print(json.dumps(result))
    return 3 if result.get("decision") == "hold" else 0


if __name__ == "__main__":
    sys.exit(main())
