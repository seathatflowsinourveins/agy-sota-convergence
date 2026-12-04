"""Run the handoff skill's admission commands against credential-free host fixtures."""

import io
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from test_hooks_and_handoff import (
    HANDOFF_SKILL,
    REPO_ROOT,
    _build_handoff_packet,
    _handoff_recipe,
    _run_hook,
)

CHECK = HANDOFF_SKILL / "scripts/dispatch_route.py"


class TestDispatchRoute(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.orca = Path(tmp.name) / "fixture orca"
        self.reads = Path(tmp.name) / "fixture-reads"
        self.set_runtime("darwin", "1.4.288")
        self.caller_env = {}
        self.status_override: dict | None = None
        self.status_exit = 0
        self.worker_show: dict | None = None
        self.dispatch_show: dict | None = None
        self.task_list: dict | None = None

    def set_runtime(self, platform, version):
        self.version = self.runtime_version = version
        self.host = {
            "ok": True,
            "_meta": {"runtimeId": "fixture-runtime"},
            "result": {"platform": platform},
        }

    def write_orca_fixture(self, provider, data):
        status = {
            "ok": True,
            "_meta": {"runtimeId": "fixture-runtime"},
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
        self.reads.write_text("")
        self.orca.write_text(
            f"#!{sys.executable}\nimport os, sys\n"
            "if os.getenv('AGY_FIXTURE_ORCA_FAILURE'): sys.exit(41)\n"
            "if os.getenv('ORCA_REMOTE_PAIRING'): sys.exit(42)\n"
            f"argv = sys.argv[1:]\n"
            f"with open({str(self.reads)!r}, 'a') as log: print(argv[0], file=log)\n"
            f"if argv == ['--version']: print({self.version!r})\n"
            "elif argv == ['status','--environment','local','--json']:\n"
            f"    print({json.dumps(self.status_override if self.status_override is not None else status)!r})\n"
            f"    sys.exit({self.status_exit})\n"
            f"elif argv == ['host','name','--environment','local','--json']: print({json.dumps(self.host)!r})\n"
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

    def check_route(self, *args, data=None):
        if args[0] == "native":
            provider = args[args.index("--provider") + 1]
            self.write_orca_fixture(provider, data)
            args = (*args, "--orca", str(self.orca))
        env = os.environ.copy()
        for k in ("WSL_DISTRO_NAME", "ORCA_CLI_WSL_DISTRO", "ORCA_CLI_CWD"):
            env.pop(k, None)
        env.update(self.caller_env)
        proc = subprocess.run(
            [sys.executable, "-IB", str(CHECK), *args],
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

    def test_documented_dispatch_commands(self):
        manifest = json.loads((REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text())
        (pin,) = [
            row["pinned_version"]
            for row in manifest["clean_install_registry"]["entries"]
            if row["id"] == "l4_orca_cli"
        ]
        self.assertEqual(pin, f"v{self.version} (Mac)")
        document = (HANDOFF_SKILL / "references/dispatch.md").read_text(encoding="utf-8")
        recipes = re.findall(r"^```sh\n(.*?)^```$", document, flags=re.MULTILINE | re.DOTALL)
        fixture = self.orca.parent
        skill_dir = fixture / "installed skill"
        skill_dir.symlink_to(HANDOFF_SKILL, target_is_directory=True)
        (fixture / "python3").symlink_to(sys.executable)
        self.write_orca_fixture("codex", self.accounts("codex", "second"))
        shell = shutil.which("sh")
        assert shell is not None
        env = {
            "PATH": str(fixture),
            "orca_cli": str(self.orca),
            "runtime_id": "fixture-runtime",
            "agent": "codex",
            "saved_id": "second",
            "binding": "bifrost",
            "primary": "openai/org/Model",
            "alternate": "local/B",
            "primary_provider": "openai",
            "primary_model": "org/Model",
            "alternate_provider": "local",
            "alternate_model": "B",
        }
        for mode, expected in (
            ("native", {"decision": "selected", "account": "second"}),
            ("gateway", {"model": env["primary"], "fallbacks": [env["alternate"]]}),
        ):
            with self.subTest(mode=mode):
                (recipe,) = [code for code in recipes if f'dispatch_route.py" {mode} ' in code]
                self.assertTrue(recipe.startswith('python3 -IB "${skill_dir:?}/scripts/'))
                proc = subprocess.run(
                    [shell, "-c", recipe],
                    cwd=fixture,
                    env={**env, "skill_dir": str(skill_dir)},
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(json.loads(proc.stdout), expected)
                for missing in ({}, {"skill_dir": ""}):
                    proc = subprocess.run(
                        [shell, "-c", recipe],
                        cwd=fixture,
                        env={**env, **missing},
                        capture_output=True,
                        text=True,
                    )
                    self.assertNotEqual(proc.returncode, 0)
                    self.assertEqual(proc.stdout, "")
                    self.assertIn("skill_dir", proc.stderr)

    def test_selected_account_on_exact_host_and_distro(self):
        self.set_runtime("win32", "1.4.285")
        self.caller_env = {"WSL_DISTRO_NAME": "Ubuntu"}
        for provider in ("claude", "codex"):
            state = self.accounts(provider, "second", distro="Ubuntu")
            self.assertEqual(self.native(state, provider, "--distro", "Ubuntu"), "selected")
            for args in ((), ("--distro", "Debian"), ("--distro", "Ubuntu", "--failed", "second")):
                self.assertEqual(self.native(state, provider, *args), "hold")
            field = "managedHomeRuntime" if provider == "codex" else "managedAuthRuntime"
            state["result"]["accounts"][1][field] = "host"
            self.assertEqual(self.native(state, provider, "--distro", "Ubuntu"), "hold")

    def test_native_requires_matching_platform_cli_and_app_for_each_binding(self):
        cli_hold = ["--version"]
        app_hold = [*cli_hold, "status"]
        platform_hold = [*app_hold, "host"]
        admitted = [*platform_hold, "account"]
        for distro, platform, cli, app, expected_reads in (
            (None, "darwin", "1.4.288", "1.4.288", admitted),
            (None, "darwin", "1.4.287", "1.4.287", cli_hold),
            (None, "darwin", "1.4.287", "1.4.288", cli_hold),
            (None, "darwin", "1.4.288", "1.4.287", app_hold),
            (None, "win32", "1.4.288", "1.4.288", platform_hold),
            (None, "linux", "1.4.288", "1.4.288", platform_hold),
            (None, "darwin", "1.4.285", "1.4.285", cli_hold),
            (None, "darwin", "1.4.285", "1.4.287", cli_hold),
            (None, "darwin", "1.4.287", "1.4.285", cli_hold),
            (None, "win32", "1.4.287", "1.4.287", cli_hold),
            (None, "linux", "1.4.287", "1.4.287", cli_hold),
            (None, "linux", "1.4.285", "1.4.285", cli_hold),
            # Only the exact Windows-managed distro fixture may reach the account read.
            ("Ubuntu", "win32", "1.4.285", "1.4.285", admitted),
            ("Ubuntu", "win32", "", "1.4.287", cli_hold),
            ("Ubuntu", "win32", "1.4.287", "1.4.287", cli_hold),
            ("Ubuntu", "win32", "1.4.288", "1.4.288", cli_hold),
            ("Ubuntu", "linux", "1.4.288", "1.4.288", cli_hold),
            ("Ubuntu", "darwin", "1.4.288", "1.4.288", cli_hold),
            ("Ubuntu", "win32", "1.4.285", "1.4.288", app_hold),
            ("Ubuntu", "win32", "1.4.288", "1.4.285", cli_hold),
            ("Ubuntu", "win32", "1.4.285", "1.4.287", app_hold),
            ("Ubuntu", "win32", "1.4.287", "1.4.285", cli_hold),
            ("Ubuntu", "linux", "1.4.285", "1.4.285", platform_hold),
            ("Ubuntu", "darwin", "1.4.285", "1.4.285", platform_hold),
        ):
            with self.subTest(distro=distro, platform=platform, cli=cli, app=app):
                self.caller_env = {"WSL_DISTRO_NAME": distro} if distro else {}
                self.set_runtime(platform, cli)
                self.runtime_version = app
                args = ("--distro", distro) if distro else ()
                state = self.accounts("codex", "first", distro=distro)
                decision = "selected" if expected_reads == admitted else "hold"
                self.assertEqual(self.native(state, "codex", *args), decision)
                self.assertEqual(self.reads.read_text().splitlines(), expected_reads)
                if decision == "hold":
                    retry = (
                        "--failed",
                        "second",
                        "--task",
                        "task_fixture",
                        "--retry-of",
                        "ctx_old",
                    )
                    self.assertEqual(self.native(state, "codex", *args, *retry), "hold")
                    self.assertEqual(self.reads.read_text().splitlines(), expected_reads)

        # Even a qualifying fixture CLI cannot admit an unavailable saved route.
        self.set_runtime("win32", "1.4.285")
        self.caller_env = {"WSL_DISTRO_NAME": "Ubuntu"}
        state = self.accounts("codex", "first", distro="Ubuntu")
        self.assertEqual(self.native(state, "codex", "--distro", "Ubuntu"), "selected")
        self.status_override = {"ok": False, "error": {"code": "remote_runtime_unavailable"}}
        self.status_exit = 1
        self.assertEqual(self.native(state, "codex", "--distro", "Ubuntu"), "hold")
        self.assertEqual(self.reads.read_text().splitlines(), ["--version", "status"])

    def test_native_holds_when_working_directory_is_unavailable(self):
        main = runpy.run_path(str(CHECK))["main"]
        argv = [
            str(CHECK),
            "native",
            "--provider",
            "codex",
            "--runtime-id",
            "fixture-runtime",
            "--allowed",
            "first",
            "--orca",
            str(self.orca),
        ]
        for error in (FileNotFoundError, PermissionError):
            with (
                self.subTest(error=error),
                patch.object(sys, "argv", argv),
                patch("os.getcwd", side_effect=error),
                patch("subprocess.run", side_effect=AssertionError("Unexpected Orca call")),
                redirect_stdout(io.StringIO()) as output,
                redirect_stderr(io.StringIO()) as diagnostics,
            ):
                self.assertEqual(main(), 3)
                self.assertEqual(json.loads(output.getvalue()), {"decision": "hold"})
                self.assertEqual(diagnostics.getvalue(), "")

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

    def test_native_requires_authorized_unique_account_and_local_status(self):
        state = self.accounts("claude", "second")
        args = ("native", "--runtime-id", "fixture-runtime", "--provider", "claude")
        self.assertEqual(
            self.check_route(*args, "--allowed", "first", data=state)["decision"], "hold"
        )
        account = state["result"]["accounts"][1]
        system = self.accounts("claude", "system")
        system["result"]["accounts"][0]["id"] = "system"
        self.assertEqual(
            self.check_route(*args, "--allowed", "system", data=system), {"decision": "hold"}
        )
        for fields in ({"authMethod": "api-key"}, {"wslDistro": "foreign"}):
            with self.subTest(fields=fields), patch.dict(account, fields):
                self.assertEqual(self.native(state, "claude"), "hold")
        with patch.dict(state["result"], {"accounts": [account, account]}):
            self.assertEqual(self.native(state, "claude"), "hold")
        with patch.dict(os.environ, {"AGY_FIXTURE_ORCA_FAILURE": "1"}):
            self.assertEqual(self.native(state, "claude"), "hold")
        with patch.dict(os.environ, {"ORCA_REMOTE_PAIRING": "fixture"}):
            self.assertEqual(self.native(state, "claude"), "selected")
        status = {
            "ok": True,
            "_meta": {"runtimeId": "fixture-runtime"},
            "result": {
                "target": {"kind": "local"},
                "runtime": {
                    "runtimeId": "fixture-runtime",
                    "reachable": True,
                    "appVersion": self.version,
                },
            },
        }
        self.status_override = status
        for record, fields in (
            (status, {"ok": False}),
            (status["_meta"], {"runtimeId": "other"}),
            (self.host, {"ok": False}),
            (self.host, {"result": {}}),
            (self.host["_meta"], {"runtimeId": "other"}),
            (status["result"], {"target": {"kind": "remote"}}),
            (status["result"]["runtime"], {"reachable": False}),
            (status["result"]["runtime"], {"runtimeId": "other"}),
        ):
            with self.subTest(fields=fields), patch.dict(record, fields):
                self.assertEqual(self.native(state, "claude"), "hold")
                expected_reads = ["--version", "status"]
                if record is self.host or record is self.host["_meta"]:
                    expected_reads.append("host")
                self.assertEqual(self.reads.read_text().splitlines(), expected_reads)

    def test_native_requires_exact_caller_scope_before_reading_orca(self):
        host = self.accounts("codex", "second")
        distro = self.accounts("codex", "second", distro="Ubuntu")
        args = ("codex", "--distro", "Ubuntu")
        for key, value in (
            ("WSL_DISTRO_NAME", "Ubuntu"),
            ("ORCA_CLI_WSL_DISTRO", "Ubuntu"),
            ("ORCA_CLI_CWD", r"\\wsl.localhost\Ubuntu\work"),
            ("ORCA_CLI_CWD", "//WSL$/Ubuntu/work"),
        ):
            with self.subTest(key=key, value=value):
                self.set_runtime("darwin", "1.4.288")
                self.caller_env = {}
                self.assertEqual(self.native(host), "selected")
                self.caller_env = {key: value}
                self.assertEqual(self.native(host), "hold")
                self.assertEqual(self.reads.read_text(), "")

                self.set_runtime("win32", "1.4.285")
                self.assertEqual(self.native(distro, *args), "selected")
                self.caller_env = {key: value.replace("Ubuntu", "Debian")}
                self.assertEqual(self.native(distro, *args), "hold")
                self.assertEqual(self.reads.read_text(), "")

        # The same qualifying distro slot must hold if caller signals conflict or are absent.
        for caller in (
            {"WSL_DISTRO_NAME": "Ubuntu", "ORCA_CLI_CWD": "//WSL$/Debian/work"},
            {"WSL_DISTRO_NAME": "Debian", "ORCA_CLI_CWD": "//WSL$/Ubuntu/work"},
            {"WSL_DISTRO_NAME": "Ubuntu", "ORCA_CLI_WSL_DISTRO": "Debian"},
            {},
        ):
            with self.subTest(caller=caller):
                self.caller_env = caller
                self.assertEqual(self.native(distro, *args), "hold")
                self.assertEqual(self.reads.read_text(), "")

    def test_gateway_requires_exact_direct_resolution_and_well_formed_model(self):
        for binding in ("bifrost", "omniroute-direct"):
            args = ("gateway", "--binding", binding)
            for model in ("unresolved/a", "local/combo"):
                with self.subTest(binding=binding, model=model):
                    self.assertEqual(
                        self.check_route(
                            *args, "--candidate", "api-key", model, "--allowed", model
                        ),
                        {"decision": "hold"},
                    )
            nested = "openai/org/Model"
            approved = (*args, "--allowed", nested, "--candidate", "api-key", nested)
            for pair in (("openai/org", "Model"), ("OpenAI", "org/Model"), ("openai", "org/model")):
                with self.subTest(binding=binding, resolved=pair):
                    self.assertEqual(
                        self.check_route(*approved, "--resolved", *pair), {"decision": "hold"}
                    )
            self.assertEqual(
                self.check_route(*approved, "--resolved", "openai", "org/Model")["model"], nested
            )
            for model in ("", "bare", "/a", "a/", "a//", "a/b/", "a/b c", "a/b\u200b"):
                provider, _, name = model.partition("/")
                with self.subTest(binding=binding, model=model):
                    self.assertEqual(
                        self.check_route(
                            *args,
                            "--candidate",
                            "api-key",
                            model,
                            "--allowed",
                            model,
                            "--resolved",
                            provider,
                            name,
                        ),
                        {"decision": "hold"},
                    )

    def test_gateway_builds_only_the_approved_chain(self):
        args = (
            "gateway",
            "--binding",
            "bifrost",
            "--allowed",
            "openai/a",
            "--allowed",
            "ollama/b",
            "--resolved",
            "openai",
            "a",
            "--resolved",
            "ollama",
            "b",
        )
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
            "ollama/b",
            "--candidate",
            "api-key",
            "openai/a",
        )
        self.assertEqual(body, {"model": "openai/a", "fallbacks": ["ollama/b"]})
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
        self.assertEqual(
            self.check_route(
                "gateway",
                "--binding",
                "unverified",
                "--allowed",
                "openai/a",
                "--candidate",
                "api-key",
                "openai/a",
                "--resolved",
                "openai",
                "a",
            )["decision"],
            "hold",
        )

    def test_wsl_direct_route_requires_permitted_untried_model(self):
        args = (
            "gateway",
            "--binding",
            "omniroute-direct",
            "--resolved",
            "provider",
            "a",
            "--resolved",
            "provider",
            "b",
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
        for provider in ("auto", "Auto", "cOmBo"):
            with self.subTest(provider=provider):
                route = f"{provider}/best"
                candidate = ("--allowed", route, "--candidate", "api-key", route)
                self.assertEqual(
                    self.check_route(*args, *candidate, "--resolved", provider, "best"),
                    {"decision": "hold"},
                )

    def test_resumable_write_once_fixture(self):
        # The entire external effect is publishing one Git ref. Git owns the atomic
        # creation and the durable outcome lookup, even across callback processes.
        task = "task-" + uuid.uuid4().hex
        ref = "refs/tasks/" + task
        with tempfile.TemporaryDirectory() as root:
            # No inherited Git directories, object stores, hooks, or user config.
            git_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            git_env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
            if fmt := os.getenv("GIT_DEFAULT_REF_FORMAT"):
                git_env["GIT_DEFAULT_REF_FORMAT"] = fmt

            def git(*args, data=None):
                return subprocess.run(
                    ["git", *args],
                    cwd=root,
                    env=git_env,
                    input=data,
                    capture_output=True,
                    text=True,
                )

            git("init", "-q").check_returncode()
            blob = git("hash-object", "-w", "--stdin", data=task).stdout.strip()
            checkpoint = Path(root) / ".agents/scratch/handoff_packet.json"
            checkpoint.parent.mkdir(parents=True)
            packet = _build_handoff_packet("Publish one fixture ref")
            packet.update(handoff_id=task, idempotency_key=task)

            command = _handoff_recipe("seal_checkpoint.py")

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
            with subprocess.Popen(
                ["git", "update-ref", "--stdin"],
                cwd=root,
                env=git_env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
            ) as pending:
                assert pending.stdin and pending.stdout
                try:
                    pending.stdin.write(f"start\ncreate {ref} {blob}\nprepare\n")
                    pending.stdin.flush()
                    self.assertEqual(pending.stdout.readline(), "start: ok\n")
                    self.assertEqual(pending.stdout.readline(), "prepare: ok\n")
                    self.assertNotEqual(git("update-ref", ref, blob, "").returncode, 0)
                finally:
                    pending.communicate("abort\n", timeout=10)
                self.assertEqual(pending.returncode, 0)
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
            # Native continuation is owed, even after the host selection changes.
            self.assertEqual(self.native(changed, "codex", *retry), "hold")
            barrier = Barrier(2, timeout=10)

            def callback():
                barrier.wait()
                published = git("update-ref", ref, blob, "")
                receipt = git("cat-file", "-p", ref)
                receipt.check_returncode()
                return published.returncode == 0, receipt.stdout

            with ThreadPoolExecutor(max_workers=2) as pool:
                callbacks = [pool.submit(callback) for _ in range(2)]
                receipts = [future.result() for future in callbacks]
            self.assertCountEqual(receipts, [(True, task), (False, task)])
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
        # Both shipped versions omit terminal.verdict (ORCA_LAYOUT_OWNER_IS_MAIN is false).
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

        # AGY keeps a ready Task held, even on Mac where Orca could claim it.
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

        # Both versions map disconnected connected:false panes to observation.status == exited.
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

    def test_terminal_retry_requires_consistent_host_task_and_exit_evidence(self):
        retry = ("--failed", "first", "--task", "task_fixture", "--retry-of", "ctx_old")
        changed = self.accounts("codex", "second")
        detail, dispatch, worker, resource, projection, terminal, obs, latest, row = (
            self._terminal_retry_fixtures()
        )
        assert self.worker_show is not None and self.task_list is not None
        tasks = self.task_list["result"]
        for record, fields in (
            (detail, {"server": "remote"}),
            (obs, {"addressable": False}),
            (obs, {"status": "missing"}),
            (projection["liveness"], {"verdict": "unverifiable"}),
            (projection["liveness"], {"source": "worker_stop"}),
            (worker, {"stage": "settled"}),
            (resource, {"terminalHandle": "other"}),
            (latest, {"task_id": "other"}),
            (latest, {"run_id": "other"}),
            (latest, {"status": "dispatched"}),
            (dispatch, {"status": "dispatched"}),
            (dispatch, {"failureCount": True}),
            (dispatch, {"terminationReason": "signaled"}),
            (dispatch, {"terminationReason": None}),
            (tasks, {"runId": "other"}),
            (row, {"run_id": "other"}),
            (tasks, {"tasks": [row, row]}),
            (tasks, {"legacyReadOnly": None}),
            (terminal, {"exitCause": {"kind": "exited", "exitCode": False}}),
            (self.worker_show["_meta"], {"runtimeId": "other"}),
        ):
            with self.subTest(fields=fields), patch.dict(record, fields):
                self.assertEqual(self.native(changed, "codex", *retry), "hold")
        for key in ("structworker_chat", "orca_session_id:chat"):
            with (
                patch.dict(worker, {"agentTerminalHandle": key}),
                patch.dict(resource, {"terminalHandle": key}),
                patch.dict(terminal, {"handle": key}),
            ):
                self.assertEqual(self.native(changed, "codex", *retry), "hold")
        with patch.dict(detail):
            del detail["handedOnTo"]
            self.assertEqual(self.native(changed, "codex", *retry), "hold")
        for partial in (retry[:2], retry[2:4], retry[4:], retry[2:]):
            self.assertEqual(self.native(changed, "codex", *partial), "hold")

    def test_released_terminal_needs_release_source_and_no_conflicting_observation(self):
        retry = ("--failed", "first", "--task", "task_fixture", "--retry-of", "ctx_old")
        changed = self.accounts("codex", "second")
        detail, _, worker, resource, projection, terminal, obs, _, _ = (
            self._terminal_retry_fixtures()
        )
        worker.update(state="stopped", stage="process_stopped")
        resource.update(ownershipState="released", releaseState="released")
        projection["liveness"]["source"] = "resource_release"
        self.assertEqual(self.native(changed, "codex", *retry), "selected")
        for record, fields in (
            (worker, {"stage": "settled"}),
            (resource, {"releaseState": "not_requested"}),
            (resource, {"ownershipState": "owned"}),
            (obs, {"status": "missing"}),
            (obs, {"exactWorker": False}),
            (detail, {"terminal": None}),
            (terminal, {"exitCause": {"kind": "unknown"}}),
            (terminal, {"exitCause": {"kind": []}}),
            (terminal, {"connected": True}),
            (projection["liveness"], {"source": "worker_stop"}),
        ):
            with self.subTest(fields=fields), patch.dict(record, fields):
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
            self.set_runtime("win32", "1.4.285")
            self.caller_env = {"WSL_DISTRO_NAME": "Ubuntu"}
            wsl_accounts = self.accounts("codex", "second", distro="Ubuntu")
            with patch.dict(
                dispatch, {"hostScope": {"kind": "wsl", "hostId": "local", "distro": "Ubuntu"}}
            ):
                self.assertEqual(
                    self.native(wsl_accounts, "codex", "--distro", "Ubuntu", *retry), "selected"
                )
            self.caller_env = {}
            self.set_runtime("darwin", "1.4.288")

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
