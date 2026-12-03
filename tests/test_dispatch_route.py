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
        self.worker_show = None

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
                f"if sys.argv[1:] == ['--version']: print({self.version!r})\n"
                f"elif sys.argv[1:] == ['status','--environment','local','--json']: print({json.dumps(status)!r})\n"
                f"elif sys.argv[1:] == ['account','list','--agent',{provider!r},'--json']: "
                f"print({json.dumps(data)!r})\n"
                f"elif sys.argv[1:] == ['orchestration','worker-show','--dispatch','ctx_old',"
                f"'--environment','local','--full','--json']: print({json.dumps(self.worker_show)!r})\n"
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
            worker = {"dispatchId": "ctx_old", "state": "ready", "startOptions": {"agent": "codex"}}
            dispatch = {
                "id": "ctx_old",
                "taskId": task,
                "status": "active",
                "hostScope": {"kind": "local", "hostId": "local"},
            }
            observation = {"status": "live", "exactWorker": True}
            detail = {
                "dispatch": dispatch,
                "worker": worker,
                "observation": observation,
                "handedOnTo": None,
                "terminal": None,
            }
            self.worker_show = {
                "ok": True,
                "_meta": {"runtimeId": "fixture-runtime"},
                "result": detail,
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
            # A stopped native-chat child still lacks proof that its session cannot resume.
            worker["state"] = dispatch["status"] = "failed"
            observation["status"] = "exited"
            self.assertEqual(self.native(changed, "codex", *retry), "hold")
            # An exact, exited PTY with a failed Dispatch is the narrower replacement path.
            worker["agentTerminalHandle"] = "term_fixture"
            terminal = {"handle": "term_fixture", "verdict": "exited"}
            detail["terminal"] = terminal
            self.assertEqual(self.native(changed, "codex", *retry), "selected")
            self.assertEqual(self.native(self.accounts("codex", "first"), "codex", *retry), "hold")
            for record, key, value in (
                (dispatch, "taskId", "another-task"),
                (dispatch, "hostScope", {"kind": "wsl", "hostId": "local", "distro": "Ubuntu"}),
                (worker, "dispatchId", "another-dispatch"),
                (worker, "startOptions", {"agent": "claude"}),
                (detail, "handedOnTo", "successor"),
                (terminal, "handle", "other-process"),
                (terminal, "verdict", "unverifiable"),
                (observation, "exactWorker", False),
            ):
                with self.subTest(key=key), patch.dict(record, {key: value}):
                    self.assertEqual(self.native(changed, "codex", *retry), "hold")
            self.caller_distro = "Ubuntu"
            dispatch["hostScope"] = {"kind": "wsl", "hostId": "local", "distro": "Ubuntu"}
            wsl_accounts = self.accounts("codex", "second", distro="Ubuntu")
            self.assertEqual(
                self.native(wsl_accounts, "codex", "--distro", "Ubuntu", *retry), "selected"
            )
