"""Run the handoff skill's admission commands against credential-free host fixtures."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from test_hooks_and_handoff import HANDOFF_SKILL, _build_handoff_packet, _handoff_recipe, _run_hook

CHECK = HANDOFF_SKILL / "scripts/dispatch_route.py"


class TestDispatchRoute(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.orca = Path(tmp.name) / "orca"
        self.version = "1.4.285"
        self.runtime_version = self.version
        self.caller_distro = None
        self.worker_show: dict | None = None
        self.dispatch_show: dict | None = None
        self.task_list: dict | None = None

    def check_route(self, *args, data=None):
        if args[0] == "native":
            provider = args[args.index("--provider") + 1]
            status = {
                "ok": True,
                "result": {
                    "target": {"kind": "local"},
                    "runtime": {
                        "reachable": True,
                        "runtimeId": "fixture-runtime",
                        "appVersion": self.runtime_version,
                    },
                },
            }
            # The fixture host accepts exactly the read-only native CLI operations.
            self.orca.write_text(
                f"#!{sys.executable}\nimport sys\n"
                f"argv = sys.argv[1:]\n"
                f"if argv == ['--version']: print({self.version!r})\n"
                f"elif argv == ['status','--environment','local','--json']: print({json.dumps(status)!r})\n"
                f"elif argv == ['account','list','--agent',{provider!r},'--json']: "
                f"print({json.dumps(data)!r})\n"
                f"elif argv == ['orchestration','worker-show','--dispatch','ctx_old',"
                f"'--environment','local','--full','--json']: print({json.dumps(self.worker_show)!r})\n"
                f"elif len(argv) == 8 and argv[:3] == ['orchestration','dispatch-show','--task'] "
                f"and argv[4:] == ['--environment','local','--full','--json']: "
                f"print({json.dumps(self.dispatch_show)!r})\n"
                f"elif argv == ['orchestration','task-list','--run','run_fixture',"
                f"'--environment','local','--full','--json']: print({json.dumps(self.task_list)!r})\n"
                "else: sys.exit(41)\n"
            )
            self.orca.chmod(0o700)
            args = (*args, "--orca", str(self.orca))
        env = os.environ.copy()
        for k in ("WSL_DISTRO_NAME", "ORCA_CLI_WSL_DISTRO"):
            env.pop(k, None)
        if self.caller_distro:
            env["WSL_DISTRO_NAME"] = self.caller_distro
        proc = subprocess.run(
            [sys.executable, str(CHECK), *args],
            text=True,
            capture_output=True,
            env=env,
        )
        self.assertIn(proc.returncode, (0, 3), proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(proc.returncode == 3, result.get("decision") == "hold")
        return result

    def accounts(self, provider, selection, *, distro=None):
        lane = "wsl" if distro else "host"
        field = "managedHomeRuntime" if provider == "codex" else "managedAuthRuntime"
        return {
            "ok": True,
            "_meta": {"runtimeId": "fixture-runtime"},
            "result": {
                "activeAccountId": "host-selection",
                "activeAccountIdsByRuntime": {
                    "host": selection if not distro else "host-selection",
                    "wsl": {distro: selection} if distro else {},
                },
                "accounts": [
                    {
                        "id": account,
                        field: lane,
                        "wslDistro": distro,
                        "authMethod": "subscription-oauth",
                    }
                    for account in ("first", "second")
                ],
            },
        }

    def native(self, data, provider="codex", *extra):
        return self.check_route(
            "native",
            "--runtime-id",
            "fixture-runtime",
            "--provider",
            provider,
            "--allowed",
            "first",
            "--allowed",
            "second",
            *extra,
            data=data,
        )["decision"]

    def test_selected_account_on_exact_host_and_distro(self):
        self.caller_distro = "Ubuntu"
        for provider in ("claude", "codex"):
            state = self.accounts(provider, "second", distro="Ubuntu")
            self.assertEqual(self.native(state, provider, "--distro", "Ubuntu"), "selected")
            for args in ((), ("--distro", "Debian"), ("--distro", "Ubuntu", "--failed", "second")):
                self.assertEqual(self.native(state, provider, *args), "hold")
            field = "managedHomeRuntime" if provider == "codex" else "managedAuthRuntime"
            state["result"]["accounts"][1][field] = "host"
            self.assertEqual(self.native(state, provider, "--distro", "Ubuntu"), "hold")

    def test_refuses_other_executing_distro_or_runtime_version(self):
        self.caller_distro = "Debian"
        state = self.accounts("codex", "first", distro="Ubuntu")
        self.assertEqual(self.native(state, "codex", "--distro", "Ubuntu"), "hold")
        self.caller_distro = None
        self.runtime_version = "1.4.284"
        self.assertEqual(self.native(self.accounts("codex", "first")), "hold")

    def test_empty_unknown_or_ineligible_pool_and_host(self):
        state = self.accounts("codex", "first")
        state["result"]["accounts"] = []
        self.assertEqual(self.native(state), "hold")
        for selected in ("unapproved", "system", None):
            self.assertEqual(self.native(self.accounts("codex", selected)), "hold")
        for prop in ("needsSignIn", "runsOnSystemDefault"):
            state = self.accounts("claude", "second")
            state["result"]["accounts"][1][prop] = True
            self.assertEqual(self.native(state, "claude"), "hold")
        state = self.accounts("codex", "second")
        state["_meta"]["runtimeId"] = "other-host"
        self.assertEqual(self.native(state), "hold")
        self.assertEqual(self.native({}), "hold")
        self.assertEqual(self.native(self.accounts("codex", "second"), "devin"), "hold")
        self.version = "1.4.284"
        self.assertEqual(self.native(self.accounts("codex", "first")), "hold")

    def test_gateway_builds_only_the_approved_chain(self):
        args = ("gateway", "--binding", "bifrost", "--allowed", "openai/a", "--allowed", "local/b")
        body = self.check_route(
            *args,
            "--candidate",
            "api-key",
            "openai/a",
            "--candidate",
            "api-key",
            "other/c",
            "--candidate",
            "local-model",
            "local/b",
            "--candidate",
            "api-key",
            "openai/a",
        )
        self.assertEqual(body, {"model": "openai/a", "fallbacks": ["local/b"]})
        self.assertEqual(
            self.check_route(*args, "--candidate", "api-key", "other/c")["decision"], "hold"
        )
        self.assertEqual(
            self.check_route(*args, "--candidate", "oauth", "openai/a")["decision"], "hold"
        )
        self.assertEqual(
            self.check_route(
                *args, "--candidate", "api-key", "openai/a", "--candidate", "oauth", "openai/a"
            )["decision"],
            "hold",
        )
        self.assertEqual(self.check_route("gateway", "--binding", "unverified")["decision"], "hold")

    def test_wsl_direct_route_requires_permitted_untried_model(self):
        args = (
            "gateway",
            "--binding",
            "omniroute-direct",
            "--allowed",
            "provider/a",
            "--candidate",
            "api-key",
            "auto/best",
            "--candidate",
            "api-key",
            "provider/a",
            "--candidate",
            "local-model",
            "provider/b",
        )
        self.assertEqual(self.check_route(*args), {"model": "provider/a"})
        self.assertEqual(self.check_route(*args, "--tried", "provider/a")["decision"], "hold")
        self.assertEqual(
            self.check_route(*args, "--tried", "provider/a", "--allowed", "provider/b"),
            {"model": "provider/b"},
        )
        self.assertEqual(self.check_route(*args, "--allowed", "auto/best")["decision"], "hold")

    def test_resumable_write_once_fixture(self):
        # The entire external effect is publishing one Git ref. Git owns the atomic
        # creation and the durable outcome lookup, even across callback processes.
        task = "task-" + uuid.uuid4().hex
        ref = "refs/tasks/" + task
        with tempfile.TemporaryDirectory() as root:

            def git(*args, data=None):
                return subprocess.run(
                    ["git", *args], cwd=root, input=data, capture_output=True, text=True
                )

            git("init", "-q").check_returncode()
            blob = git("hash-object", "-w", "--stdin", data=task).stdout.strip()
            checkpoint = Path(root) / ".agents/scratch/handoff_packet.json"
            checkpoint.parent.mkdir(parents=True)
            packet = _build_handoff_packet("Publish one fixture ref")
            packet.update(handoff_id=task, idempotency_key=task)

            command = _handoff_recipe("HANDOFF_SEALED:")

            def save(candidate):
                checkpoint.with_suffix(".draft.json").write_text(json.dumps(candidate))
                return subprocess.run(
                    command,
                    cwd=root,
                    capture_output=True,
                    text=True,
                )

            save(packet).check_returncode()
            before = checkpoint.read_bytes()
            self.assertNotEqual(save({"status": "blocked"}).returncode, 0)
            self.assertEqual(checkpoint.read_bytes(), before)
            first = self.check_route(
                "native",
                "--runtime-id",
                "fixture-runtime",
                "--provider",
                "codex",
                "--allowed",
                "first",
                data=self.accounts("codex", "first"),
            )
            self.assertEqual(first["decision"], "selected")
            # Simulated launch attribution from the host, kept out of the portable packet.
            attempt = Path(root) / "host-attempt.json"
            attempt.write_text(json.dumps({"task": task, "account": first["account"]}))
            # A contended Git ref yields a real, known pre-effect transient failure.
            lock = Path(root) / ".git" / (ref + ".lock")
            lock.parent.mkdir(parents=True)
            lock.touch()
            failed = git("update-ref", ref, blob, "")
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("lock", failed.stderr)
            lock.unlink()
            self.assertNotEqual(git("show-ref", "--verify", "--quiet", ref).returncode, 0)
            packet.update(
                status="blocked",
                next_actions=["Retry the missing fixture ref after the host changes accounts"],
            )
            save(packet).check_returncode()
            hook = HANDOFF_SKILL.parents[1] / "scripts/cross_session_hooks.py"
            code, hydrated = _run_hook(
                hook,
                json.dumps(
                    {
                        "workspacePaths": [root],
                        "artifactDirectoryPath": str(Path(root) / "artifacts"),
                    }
                ),
                "session-start",
            )
            self.assertEqual(code, 0)
            self.assertIn(task, json.dumps(hydrated))
            saved = json.loads(checkpoint.read_text())
            attribution = json.loads(attempt.read_text())
            self.assertEqual(attribution["task"], saved["idempotency_key"])
            changed = self.accounts("codex", "second")
            self.assertEqual(
                self.native(changed, "codex", "--failed", attribution["account"]), "hold"
            )
            retry = ("--failed", attribution["account"], "--retry-of", "ctx_old", "--task", task)
            worker = {
                "dispatchId": "ctx_old",
                "state": "ready",
                "stage": "input_accepted",
                "agentTerminalHandle": "structworker_fixture",
                "startOptions": {"agent": "codex", "mode": {"mode": "structured"}},
            }
            dispatch = {
                "id": "ctx_old",
                "runId": "run_fixture",
                "taskId": task,
                "status": "dispatched",
                "failureCount": 0,
                "terminationReason": None,
                "hostScope": {"kind": "local", "hostId": "local"},
            }
            resource = {
                "ownerDispatchId": "ctx_old",
                "terminalHandle": "structworker_fixture",
                "ownershipState": "owned",
                "releaseState": "not_requested",
            }
            projection = {"liveness": {"verdict": "live", "source": "execution_host"}}
            observation = {"status": "live", "exactWorker": True, "addressable": True}
            detail = {
                "dispatch": dispatch,
                "worker": worker,
                "projection": projection,
                "terminalResource": resource,
                "observation": observation,
                "handedOnTo": None,
                "terminal": None,
            }
            self.worker_show = {
                "ok": True,
                "_meta": {"runtimeId": "fixture-runtime"},
                "result": detail,
            }
            latest_dispatch = {
                "id": "ctx_old",
                "task_id": task,
                "run_id": "run_fixture",
                "status": "dispatched",
            }
            self.dispatch_show = {
                "ok": True,
                "_meta": {"runtimeId": "fixture-runtime"},
                "result": {"dispatch": latest_dispatch},
            }
            task_row = {"id": task, "run_id": "run_fixture", "status": "dispatched"}
            self.task_list = {
                "ok": True,
                "_meta": {"runtimeId": "fixture-runtime"},
                "result": {
                    "runId": "run_fixture",
                    "legacyReadOnly": False,
                    "tasks": [task_row],
                    "count": 1,
                },
            }
            resumed = self.check_route(
                "native",
                "--runtime-id",
                "fixture-runtime",
                "--provider",
                "codex",
                "--allowed",
                "second",
                data=changed,
            )
            self.assertEqual(resumed, {"decision": "selected", "account": "second"})
            # The original's native continue is owed. Race its effect against a fresh
            # replacement preflight after the selected account has changed.
            barrier = Barrier(2, timeout=10)

            def replacement():
                barrier.wait()
                decision = self.native(changed, "codex", *retry)
                if decision == "selected":
                    git("update-ref", ref, blob, "").check_returncode()
                return decision

            with ThreadPoolExecutor(max_workers=1) as pool:
                alternate = pool.submit(replacement)
                barrier.wait()
                original = git("update-ref", ref, blob, "")
                self.assertEqual(alternate.result(), "hold")
            original.check_returncode()
            self.assertNotEqual(git("update-ref", ref, blob, "").returncode, 0)
            self.assertEqual(git("cat-file", "-p", ref).stdout, task)
            # Native/structured chats stay held even if their child exits or is stopped.
            worker["state"] = "stopped"
            worker["stage"] = "process_stopped"
            dispatch["status"] = latest_dispatch["status"] = "failed"
            task_row["status"] = "blocked"
            resource["ownershipState"] = resource["releaseState"] = "released"
            projection["liveness"] = {"verdict": "exited", "source": "resource_release"}
            observation.update(status="exited", exactWorker=True, addressable=False)
            self.assertEqual(self.native(changed, "codex", *retry), "hold")

    def _terminal_retry_fixtures(self, task="task_fixture", *, distro=None):
        scope = {"kind": "local", "hostId": "local"}
        if distro is not None:
            scope.update(kind="wsl", distro=distro)
        dispatch = {
            "id": "ctx_old",
            "runId": "run_fixture",
            "taskId": task,
            "status": "failed",
            "failureCount": 1,
            "terminationReason": "exited",
            "hostScope": scope,
        }
        worker = {
            "dispatchId": "ctx_old",
            "state": "failed",
            "stage": "process_exited",
            "agentTerminalHandle": "term_fixture",
            "startOptions": {"agent": "codex", "mode": {"mode": "terminal"}},
        }
        resource = {
            "ownerDispatchId": "ctx_old",
            "terminalHandle": "term_fixture",
            "ownershipState": "owned",
            "releaseState": "not_requested",
        }
        projection = {"liveness": {"verdict": "exited", "source": "execution_host"}}
        # Shipped Orca 1.4.285 omits terminal.verdict (ORCA_LAYOUT_OWNER_IS_MAIN is false).
        terminal = {
            "handle": "term_fixture",
            "ptyId": "pty_fixture",
            "connected": False,
            "writable": False,
            "exitCause": {"kind": "exited", "exitCode": 1},
        }
        observation = {"status": "exited", "exactWorker": True}
        detail = {
            "dispatch": dispatch,
            "worker": worker,
            "projection": projection,
            "terminalResource": resource,
            "observation": observation,
            "handedOnTo": None,
            "terminal": terminal,
        }
        latest_dispatch = {
            "id": "ctx_old",
            "task_id": task,
            "run_id": "run_fixture",
            "status": "failed",
        }
        task_row = {"id": task, "run_id": "run_fixture", "status": "blocked"}
        self.worker_show = {
            "ok": True,
            "_meta": {"runtimeId": "fixture-runtime"},
            "result": detail,
        }
        self.dispatch_show = {
            "ok": True,
            "_meta": {"runtimeId": "fixture-runtime"},
            "result": {"dispatch": latest_dispatch},
        }
        self.task_list = {
            "ok": True,
            "_meta": {"runtimeId": "fixture-runtime"},
            "result": {
                "runId": "run_fixture",
                "legacyReadOnly": False,
                "tasks": [task_row],
                "count": 1,
            },
        }
        return (
            detail,
            dispatch,
            worker,
            resource,
            projection,
            terminal,
            observation,
            latest_dispatch,
            task_row,
        )

    def test_terminal_retry_holds_disconnected_and_ready_states(self):
        retry = ("--failed", "first", "--retry-of", "ctx_old", "--task", "task_fixture")
        changed = self.accounts("codex", "second")
        (
            detail,
            dispatch,
            worker,
            resource,
            projection,
            terminal,
            observation,
            latest_dispatch,
            task_row,
        ) = self._terminal_retry_fixtures()
        self.assertNotIn("verdict", terminal)

        # Real pre-breaker PTY exit returns the Task to ready; --retry-of cannot claim ready,
        # even if the exited terminal was already released.
        with patch.dict(task_row, {"status": "ready"}):
            self.assertEqual(self.native(changed, "codex", *retry), "hold")
        with (
            patch.dict(task_row, {"status": "ready"}),
            patch.dict(resource, {"ownershipState": "released", "releaseState": "released"}),
            patch.dict(
                projection, {"liveness": {"verdict": "exited", "source": "resource_release"}}
            ),
            patch.dict(detail, {"terminal": None}),
            patch.dict(observation, {"status": "missing", "exactWorker": False}),
        ):
            self.assertEqual(self.native(changed, "codex", *retry), "hold")

        # Shipped Orca 1.4.285 maps disconnected connected:false panes to observation.status == exited.
        # Disconnected/unknown exits must stay held even if the Task is blocked or failed.
        for exit_cause in (
            None,
            {"kind": "unknown", "reason": "host_lost"},
            {"kind": "unknown", "reason": "stop_unverified"},
            {"kind": "unknown", "reason": "cause_unreported"},
            {"kind": "unknown", "reason": "host_status_unavailable"},
            {"kind": "exited", "exitCode": -1},
        ):
            with self.subTest(exit_cause=exit_cause):
                disconnected = {
                    "handle": "term_fixture",
                    "ptyId": "pty_fixture",
                    "connected": False,
                    "writable": False,
                }
                if exit_cause is not None:
                    disconnected["exitCause"] = exit_cause
                with (
                    patch.dict(detail, {"terminal": disconnected}),
                    patch.dict(dispatch, {"terminationReason": "unknown" if exit_cause else None}),
                    patch.dict(
                        projection,
                        {"liveness": {"verdict": "unverifiable", "reason": "missing_status"}},
                    ),
                ):
                    self.assertEqual(self.native(changed, "codex", *retry), "hold")
                # Even if liveness were externally asserted exited, unknown/missing exitCause holds.
                with patch.dict(detail, {"terminal": disconnected}):
                    self.assertEqual(self.native(changed, "codex", *retry), "hold")

        # Reported failure without terminal release or certified exit keeps the terminal live -> hold.
        with (
            patch.dict(worker, {"stage": "settled"}),
            patch.dict(dispatch, {"terminationReason": None}),
            patch.dict(task_row, {"status": "failed"}),
            patch.dict(terminal, {"connected": True, "writable": True}),
            patch.dict(observation, {"status": "live"}),
            patch.dict(projection, {"liveness": {"verdict": "live", "source": "execution_host"}}),
        ):
            self.assertEqual(self.native(changed, "codex", *retry), "hold")

        # Abandoned and stop_unknown workers never prove process exit.
        for bad_state in ("abandoned", "stop_unknown", "stopping", "ready"):
            with self.subTest(worker_state=bad_state), patch.dict(worker, {"state": bad_state}):
                self.assertEqual(self.native(changed, "codex", *retry), "hold")

        # Retry budget (circuit_broken / failureCount >= 3) and single-writer fences hold.
        with (
            patch.dict(dispatch, {"status": "circuit_broken", "failureCount": 3}),
            patch.dict(latest_dispatch, {"status": "circuit_broken"}),
            patch.dict(task_row, {"status": "failed"}),
        ):
            self.assertEqual(self.native(changed, "codex", *retry), "hold")
        with patch.dict(latest_dispatch, {"id": "ctx_successor"}):
            self.assertEqual(self.native(changed, "codex", *retry), "hold")

    def test_terminal_retry_admits_release_proven_exit_and_claim_paths(self):
        retry = ("--failed", "first", "--retry-of", "ctx_old", "--task", "task_fixture")
        changed = self.accounts("codex", "second")
        (
            detail,
            dispatch,
            worker,
            resource,
            projection,
            terminal,
            observation,
            latest_dispatch,
            task_row,
        ) = self._terminal_retry_fixtures()
        self.assertNotIn("verdict", terminal)

        # Positive path 1: certified execution-host exit (no terminal.verdict) + blocked/failed Task.
        self.assertEqual(self.native(changed, "codex", *retry), "selected")
        with patch.dict(task_row, {"status": "failed"}):
            self.assertEqual(self.native(changed, "codex", *retry), "selected")
        with (
            patch.dict(dispatch, {"terminationReason": "signaled"}),
            patch.dict(terminal, {"exitCause": {"kind": "signaled", "signal": 15}}),
        ):
            self.assertEqual(self.native(changed, "codex", *retry), "selected")
        with (
            patch.dict(dispatch, {"terminationReason": "operator_close"}),
            patch.dict(terminal, {"exitCause": {"kind": "operator_close"}}),
        ):
            self.assertEqual(self.native(changed, "codex", *retry), "selected")

        # Same failed account or any contract/custody/host mismatch stays held.
        self.assertEqual(self.native(self.accounts("codex", "first"), "codex", *retry), "hold")
        dispatch_show = self.dispatch_show
        task_list = self.task_list
        assert dispatch_show is not None and task_list is not None
        for record, key, value in (
            (dispatch, "taskId", "another-task"),
            (dispatch, "hostScope", {"kind": "wsl", "hostId": "local", "distro": "Ubuntu"}),
            (dispatch, "failureCount", 3),
            (worker, "dispatchId", "another-dispatch"),
            (worker, "startOptions", {"agent": "claude"}),
            (worker, "agentTerminalHandle", "orca_session_id:chat_1"),
            (detail, "handedOnTo", "successor"),
            (terminal, "handle", "other-process"),
            (terminal, "connected", True),
            (terminal, "writable", True),
            (terminal, "verdict", "unverifiable"),
            (observation, "exactWorker", False),
            (resource, "ownerDispatchId", "ctx_other"),
            (dispatch_show["_meta"], "runtimeId", "other-host"),
            (task_list["_meta"], "runtimeId", "other-host"),
            (task_list["result"], "legacyReadOnly", True),
        ):
            with self.subTest(key=key, value=value), patch.dict(record, {key: value}):
                self.assertEqual(self.native(changed, "codex", *retry), "hold")

        # Positive path 2: native worker-stop settled terminal worker (stopped + released + blocked).
        with (
            patch.dict(worker, {"state": "stopped", "stage": "process_stopped"}),
            patch.dict(dispatch, {"failureCount": 0, "terminationReason": None}),
            patch.dict(resource, {"ownershipState": "released", "releaseState": "released"}),
            patch.dict(
                projection, {"liveness": {"verdict": "exited", "source": "resource_release"}}
            ),
            patch.dict(detail, {"terminal": None}),
            patch.dict(observation, {"status": "missing", "exactWorker": False}),
            patch.dict(task_row, {"status": "blocked"}),
        ):
            self.assertEqual(self.native(changed, "codex", *retry), "selected")
            # A WSL-scoped stopped terminal worker requires matching caller and host distro.
            self.caller_distro = "Ubuntu"
            wsl_accounts = self.accounts("codex", "second", distro="Ubuntu")
            with patch.dict(
                dispatch, {"hostScope": {"kind": "wsl", "hostId": "local", "distro": "Ubuntu"}}
            ):
                self.assertEqual(
                    self.native(wsl_accounts, "codex", "--distro", "Ubuntu", *retry), "selected"
                )
            self.caller_distro = None

        # Positive path 3: failed worker report + confirmed worker-release (released + failed Task).
        with (
            patch.dict(worker, {"state": "failed", "stage": "settled"}),
            patch.dict(dispatch, {"failureCount": 0, "terminationReason": None}),
            patch.dict(resource, {"ownershipState": "released", "releaseState": "released"}),
            patch.dict(
                projection, {"liveness": {"verdict": "exited", "source": "resource_release"}}
            ),
            patch.dict(detail, {"terminal": None}),
            patch.dict(observation, {"status": "missing", "exactWorker": False}),
            patch.dict(task_row, {"status": "failed"}),
        ):
            self.assertEqual(self.native(changed, "codex", *retry), "selected")
