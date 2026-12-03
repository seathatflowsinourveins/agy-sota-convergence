"""Project host-verified Orca metadata or a gateway allowlist into a dispatch decision.

Run from the cross-session-handoff skill. The native result describes a snapshot,
never a lease on a host default. This command cannot select an account or send a job.
"""

import argparse
import json
import os
import subprocess
import sys
from typing import Any

HOLD = {"decision": "hold"}
ACCOUNT_RUNTIME_FIELD = {"claude": "managedAuthRuntime", "codex": "managedHomeRuntime"}


def local_result(envelope: Any, runtime_id: str) -> dict:
    if not isinstance(envelope, dict) or envelope.get("ok") is not True:
        return {}
    meta, state = envelope.get("_meta"), envelope.get("result")
    if not isinstance(meta, dict) or not runtime_id or meta.get("runtimeId") != runtime_id:
        return {}
    return state if isinstance(state, dict) else {}


def exited_terminal(args: argparse.Namespace, detail: dict) -> bool:
    """A native chat can relaunch its exited child. Only an exact physical PTY qualifies."""
    dispatch, worker = detail.get("dispatch"), detail.get("worker")
    terminal, observation = detail.get("terminal"), detail.get("observation")
    if not isinstance(dispatch, dict) or not isinstance(worker, dict):
        return False
    if not isinstance(terminal, dict) or not isinstance(observation, dict):
        return False
    scope = {"kind": "local", "hostId": "local"}
    if args.distro is not None:
        scope.update(kind="wsl", distro=args.distro)
    launch = worker.get("startOptions")
    handle = worker.get("agentTerminalHandle")
    return (
        "server" not in detail
        and "handedOnTo" in detail
        and detail["handedOnTo"] is None
        and dispatch.get("hostScope") == scope
        and dispatch.get("taskId") == args.task
        and dispatch.get("id") == worker.get("dispatchId") == args.retry_of
        and dispatch.get("status") == worker.get("state") == "failed"
        and isinstance(launch, dict)
        and launch.get("agent") == args.provider
        and isinstance(handle, str)
        and bool(handle)
        and terminal.get("handle") == handle
        and terminal.get("verdict") == observation.get("status") == "exited"
        and observation.get("exactWorker") is True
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
    # Never consult the host slot from a distro or another distro's slot.
    caller_distros = {d for k in ("WSL_DISTRO_NAME", "ORCA_CLI_WSL_DISTRO") if (d := os.getenv(k))}
    if caller_distros != ({args.distro} if args.distro is not None else set()):
        return HOLD
    # Account APIs reject explicit remote targeting. Also exclude inherited pairing defaults.
    env = os.environ.copy()
    for key in ("ORCA_ENVIRONMENT", "ORCA_PAIRING_CODE"):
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
        if read("--version").strip() != "1.4.285":
            return HOLD
        response = json.loads(read("status", "--environment", "local", "--json"))
        if not isinstance(response, dict) or response.get("ok") is not True:
            return HOLD
        status = response.get("result")
        if not isinstance(status, dict) or status.get("target") != {"kind": "local"}:
            return HOLD
        runtime = status.get("runtime")
        if not isinstance(runtime, dict) or runtime.get("reachable") is not True:
            return HOLD
        if runtime.get("runtimeId") != args.runtime_id or runtime.get("appVersion") != "1.4.285":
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
            if not exited_terminal(args, local_result(prior, args.runtime_id)):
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
    for route in routes:
        provider, _, model = route.partition("/")
        if not provider or not model or any(c.isspace() for c in route):
            return HOLD
        if args.binding == "omniroute-direct" and provider in {"auto", "combo"}:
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
    api.add_argument("--tried", action="append", default=[], help="previously attempted route")
    for mode in (accounts, api):
        mode.add_argument("--allowed", action="append", default=[])
    args = parser.parse_args()
    result = gateway(args) if args.mode == "gateway" else read_selection(args)
    print(json.dumps(result))
    return 3 if result == HOLD else 0


if __name__ == "__main__":
    sys.exit(main())
