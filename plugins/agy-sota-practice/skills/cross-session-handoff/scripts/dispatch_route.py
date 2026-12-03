"""Project host-verified Orca metadata or a gateway allowlist into a dispatch decision.

Run from the cross-session-handoff skill. The native result describes a snapshot,
never a lease on a host default. This command cannot select an account or send a job.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from typing import Any

HOLD = {"decision": "hold"}
ACCOUNT_RUNTIME_FIELD = {"claude": "managedAuthRuntime", "codex": "managedHomeRuntime"}
MAC_ORCA_VERSION = "1.4.287"
# Conditional compatibility for a Windows-managed distro. The observed Windows app is 1.4.287.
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


def read_selection(args: argparse.Namespace) -> dict:
    if args.provider not in ACCOUNT_RUNTIME_FIELD or not args.allowed:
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
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
        return HOLD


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
    print(json.dumps(result))
    return 3 if result == HOLD else 0


if __name__ == "__main__":
    sys.exit(main())
