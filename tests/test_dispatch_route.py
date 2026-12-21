"""Run the handoff skill's admission commands against credential-free host fixtures."""

import argparse
import copy
import io
import json
import os
import re
import runpy
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr, redirect_stdout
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

SKILL = Path(os.environ.get("AGY_DISPATCH_FIXTURE_SKILL", HANDOFF_SKILL)).resolve()
CHECK = SKILL / "scripts/dispatch_route.py"
WIN32 = sys.platform == "win32"
HOST_ORCA_VERSION = "1.4.295" if WIN32 else "1.4.314"


def write_orca(path, source):
    path.write_text(source, encoding="utf-8")
    if not WIN32:
        path.chmod(0o700)


def orca_command(path):
    if WIN32:
        # An absolute native executable, with the same fixed caller argv for
        # the read-only preflight and subsequent recording launcher.
        return [sys.executable, "-IB", str(path)]
    return [str(path)]


def orca_options(path):
    executable, *prefix = orca_command(path)
    return ["--orca", executable, *(f"--orca-arg={arg}" for arg in prefix)]


def fixture_temp():
    # Native TemporaryDirectory creates its root with mode 0700. Use the
    # machine-local profile even if TMP redirects to a shared volume.
    return tempfile.TemporaryDirectory(dir=Path.home() if WIN32 else None)


def fixture_env():
    env = os.environ.copy()
    for key in ("WSL_DISTRO_NAME", "ORCA_CLI_WSL_DISTRO", "ORCA_CLI_CWD"):
        env.pop(key, None)
    return env


def expose_to_everyone(path):
    subprocess.run(
        [
            str(Path(os.environ["SystemRoot"]) / "System32/icacls.exe"),
            str(path),
            "/grant",
            "*S-1-1-0:(RX)",
        ],
        check=True,
        capture_output=True,
    )


def make_junction(link, target):
    subprocess.run(
        'cmd.exe /d /v:off /c mklink /J "%AGY_TEST_LINK%" "%AGY_TEST_TARGET%"',
        executable=str(Path(os.environ["SystemRoot"]) / "System32/cmd.exe"),
        env={**os.environ, "AGY_TEST_LINK": str(link), "AGY_TEST_TARGET": str(target)},
        check=True,
        capture_output=True,
    )


class TestDispatchRoute(unittest.TestCase):
    def setUp(self):
        tmp = fixture_temp()
        self.addCleanup(tmp.cleanup)
        self.orca = Path(tmp.name) / "fixture orca"
        self.reads = Path(tmp.name) / "fixture-reads"
        self.set_runtime("darwin", "1.4.314")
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
        write_orca(
            self.orca,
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
            "else: sys.exit(41)\n",
        )

    def check_route(self, *args, data=None):
        if args[0] == "native":
            provider = args[args.index("--provider") + 1]
            self.write_orca_fixture(provider, data)
            args = (*args, *orca_options(self.orca))
        env = fixture_env()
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
        manifest = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        (pin,) = [
            row["pinned_version"]
            for row in manifest["clean_install_registry"]["entries"]
            if row["id"] == "l4_orca_cli"
        ]
        self.assertEqual(pin, f"v{self.version} (Mac)")
        document = (SKILL / "references/dispatch.md").read_text(encoding="utf-8")
        if WIN32:
            self.assertEqual(self.native(self.accounts("codex", "second")), "selected")
            self.assertEqual(
                self.check_route(
                    "gateway",
                    "--binding",
                    "bifrost",
                    "--allowed",
                    "openai/org/Model",
                    "--candidate",
                    "api-key",
                    "openai/org/Model",
                    "--resolved",
                    "openai",
                    "org/Model",
                ),
                {"model": "openai/org/Model", "fallbacks": []},
            )
            return
        recipes = re.findall(r"^```sh\n(.*?)^```$", document, flags=re.MULTILINE | re.DOTALL)
        fixture = self.orca.parent
        skill_dir = fixture / "installed skill"
        skill_dir.symlink_to(SKILL, target_is_directory=True)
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
            (None, "darwin", "1.4.314", "1.4.314", admitted),
            # Prior Mac pins and unpinned newer releases hold fail-closed.
            (None, "darwin", "1.4.312", "1.4.312", cli_hold),
            (None, "darwin", "1.4.308", "1.4.308", cli_hold),
            (None, "darwin", "1.4.304", "1.4.304", cli_hold),
            (None, "darwin", "1.4.297", "1.4.297", cli_hold),
            (None, "darwin", "1.4.295", "1.4.295", cli_hold),
            (None, "darwin", "1.4.295", "1.4.297", cli_hold),
            (None, "darwin", "1.4.295", "1.4.314", cli_hold),
            (None, "darwin", "1.4.297", "1.4.314", cli_hold),
            (None, "darwin", "1.4.304", "1.4.314", cli_hold),
            (None, "darwin", "1.4.308", "1.4.314", cli_hold),
            (None, "darwin", "1.4.312", "1.4.314", cli_hold),
            (None, "darwin", "1.4.305", "1.4.305", cli_hold),
            (None, "darwin", "1.4.306", "1.4.306", cli_hold),
            (None, "darwin", "1.4.307", "1.4.307", cli_hold),
            (None, "darwin", "1.4.309", "1.4.309", cli_hold),
            (None, "darwin", "1.4.310", "1.4.310", cli_hold),
            (None, "darwin", "1.4.311", "1.4.311", cli_hold),
            (None, "darwin", "1.4.313", "1.4.313", cli_hold),
            (None, "darwin", "1.4.315", "1.4.315", cli_hold),
            (None, "darwin", "1.4.306", "1.4.314", cli_hold),
            (None, "darwin", "1.4.307", "1.4.314", cli_hold),
            (None, "darwin", "1.4.311", "1.4.314", cli_hold),
            (None, "darwin", "1.4.313", "1.4.314", cli_hold),
            (None, "darwin", "1.4.315", "1.4.314", cli_hold),
            (None, "darwin", "1.4.314", "1.4.295", app_hold),
            (None, "darwin", "1.4.314", "1.4.297", app_hold),
            (None, "darwin", "1.4.314", "1.4.304", app_hold),
            (None, "darwin", "1.4.314", "1.4.308", app_hold),
            (None, "darwin", "1.4.314", "1.4.311", app_hold),
            (None, "darwin", "1.4.314", "1.4.312", app_hold),
            (None, "darwin", "1.4.314", "1.4.313", app_hold),
            (None, "darwin", "1.4.314", "1.4.315", app_hold),
            (None, "win32", "1.4.314", "1.4.314", platform_hold),
            (None, "linux", "1.4.314", "1.4.314", platform_hold),
            (None, "win32", "1.4.312", "1.4.312", cli_hold),
            (None, "linux", "1.4.312", "1.4.312", cli_hold),
            (None, "win32", "1.4.308", "1.4.308", cli_hold),
            (None, "linux", "1.4.308", "1.4.308", cli_hold),
            (None, "win32", "1.4.304", "1.4.304", cli_hold),
            (None, "linux", "1.4.304", "1.4.304", cli_hold),
            (None, "win32", "1.4.297", "1.4.297", cli_hold),
            (None, "linux", "1.4.297", "1.4.297", cli_hold),
            (None, "darwin", "1.4.288", "1.4.288", cli_hold),
            (None, "darwin", "1.4.288", "1.4.295", cli_hold),
            (None, "darwin", "1.4.295", "1.4.288", cli_hold),
            (None, "win32", "1.4.295", "1.4.295", cli_hold),
            (None, "linux", "1.4.295", "1.4.295", cli_hold),
            (None, "darwin", "1.4.287", "1.4.287", cli_hold),
            (None, "darwin", "1.4.287", "1.4.288", cli_hold),
            (None, "darwin", "1.4.288", "1.4.287", cli_hold),
            (None, "win32", "1.4.288", "1.4.288", cli_hold),
            (None, "linux", "1.4.288", "1.4.288", cli_hold),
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
            ("Ubuntu", "win32", "1.4.295", "1.4.295", cli_hold),
            ("Ubuntu", "linux", "1.4.295", "1.4.295", cli_hold),
            ("Ubuntu", "darwin", "1.4.295", "1.4.295", cli_hold),
            ("Ubuntu", "win32", "1.4.285", "1.4.295", app_hold),
            ("Ubuntu", "win32", "1.4.295", "1.4.285", cli_hold),
            ("Ubuntu", "win32", "1.4.297", "1.4.297", cli_hold),
            ("Ubuntu", "linux", "1.4.297", "1.4.297", cli_hold),
            ("Ubuntu", "darwin", "1.4.297", "1.4.297", cli_hold),
            ("Ubuntu", "win32", "1.4.304", "1.4.304", cli_hold),
            ("Ubuntu", "linux", "1.4.304", "1.4.304", cli_hold),
            ("Ubuntu", "darwin", "1.4.304", "1.4.304", cli_hold),
            ("Ubuntu", "win32", "1.4.308", "1.4.308", cli_hold),
            ("Ubuntu", "linux", "1.4.308", "1.4.308", cli_hold),
            ("Ubuntu", "darwin", "1.4.308", "1.4.308", cli_hold),
            ("Ubuntu", "win32", "1.4.312", "1.4.312", cli_hold),
            ("Ubuntu", "linux", "1.4.312", "1.4.312", cli_hold),
            ("Ubuntu", "darwin", "1.4.312", "1.4.312", cli_hold),
            ("Ubuntu", "win32", "1.4.314", "1.4.314", cli_hold),
            ("Ubuntu", "linux", "1.4.314", "1.4.314", cli_hold),
            ("Ubuntu", "darwin", "1.4.314", "1.4.314", cli_hold),
            ("Ubuntu", "win32", "1.4.285", "1.4.297", app_hold),
            ("Ubuntu", "win32", "1.4.297", "1.4.285", cli_hold),
            ("Ubuntu", "win32", "1.4.285", "1.4.304", app_hold),
            ("Ubuntu", "win32", "1.4.304", "1.4.285", cli_hold),
            ("Ubuntu", "win32", "1.4.285", "1.4.308", app_hold),
            ("Ubuntu", "win32", "1.4.308", "1.4.285", cli_hold),
            ("Ubuntu", "win32", "1.4.285", "1.4.312", app_hold),
            ("Ubuntu", "win32", "1.4.312", "1.4.285", cli_hold),
            ("Ubuntu", "win32", "1.4.285", "1.4.314", app_hold),
            ("Ubuntu", "win32", "1.4.314", "1.4.285", cli_hold),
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
                self.set_runtime("darwin", "1.4.314")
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

    def test_gateway_mixed_fallthrough_and_bifrost_combo_contract(self):
        # Mixed clean+oauth candidates on different routes fall through to clean surviving route,
        # while same-route oauth taint holds, and combo/* is unrestricted on --binding bifrost
        # (only blocked on --binding omniroute-direct). Pins ADR-0003:47/59/100/104/112.
        self.assertEqual(
            self.check_route(
                "gateway",
                "--binding",
                "omniroute-direct",
                "--allowed",
                "p/a",
                "--allowed",
                "p/b",
                "--candidate",
                "api-key",
                "p/a",
                "--candidate",
                "interactive-oauth",
                "p/a",
                "--candidate",
                "api-key",
                "p/b",
                "--resolved",
                "p",
                "a",
                "--resolved",
                "p",
                "b",
            ),
            {"model": "p/b"},
        )
        self.assertEqual(
            self.check_route(
                "gateway",
                "--binding",
                "bifrost",
                "--allowed",
                "combo/a",
                "--candidate",
                "api-key",
                "combo/a",
                "--resolved",
                "combo",
                "a",
            ),
            {"model": "combo/a", "fallbacks": []},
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

            command = _handoff_recipe("HANDOFF_SEALED")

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
            ) as pending:
                assert pending.stdin and pending.stdout
                try:
                    pending.stdin.write(f"start\ncreate {ref} {blob}\nprepare\n".encode("ascii"))
                    pending.stdin.flush()
                    self.assertEqual(pending.stdout.readline().rstrip(b"\r\n"), b"start: ok")
                    self.assertEqual(pending.stdout.readline().rstrip(b"\r\n"), b"prepare: ok")
                    self.assertNotEqual(git("update-ref", ref, blob, "").returncode, 0)
                finally:
                    pending.communicate(b"abort\n", timeout=10)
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
        # Darwin 1.4.312 always emits terminal.verdict via main-pane-verdict.ts;
        # split legacy Windows 1.4.295 / 1.4.285 omits terminal.verdict.
        terminal = {
            "handle": "term_fixture",
            "ptyId": "pty_fixture",
            "connected": False,
            "writable": False,
            "verdict": "exited",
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
        self.assertEqual(terminal.get("verdict"), "exited")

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
        self.assertEqual(terminal.get("verdict"), "exited")

        # Positive path 1: certified execution-host exit on Darwin 1.4.312 (always-on
        # terminal.verdict == "exited") + blocked/failed Task.
        self.assertEqual(self.native(changed, "codex", *retry), "selected")
        # Darwin 1.4.312 MUST hold fail-closed when terminal.verdict is omitted or explicit null.
        terminal_omitted_verdict = {k: v for k, v in terminal.items() if k != "verdict"}
        with patch.dict(detail, {"terminal": terminal_omitted_verdict}):
            self.assertEqual(self.native(changed, "codex", *retry), "hold")
        with patch.dict(terminal, {"verdict": None}):
            self.assertEqual(self.native(changed, "codex", *retry), "hold")
        # Split legacy Windows-managed WSL 1.4.285 retry path admits omitted terminal.verdict
        # or "exited", but MUST still hold explicit null or non-exited verdicts fail-closed.
        self.set_runtime("win32", "1.4.285")
        self.caller_env = {"WSL_DISTRO_NAME": "Ubuntu"}
        wsl_accounts = self.accounts("codex", "second", distro="Ubuntu")
        try:
            with patch.dict(
                dispatch, {"hostScope": {"kind": "wsl", "hostId": "local", "distro": "Ubuntu"}}
            ):
                with patch.dict(detail, {"terminal": terminal_omitted_verdict}):
                    self.assertEqual(
                        self.native(wsl_accounts, "codex", "--distro", "Ubuntu", *retry),
                        "selected",
                    )
                self.assertEqual(
                    self.native(wsl_accounts, "codex", "--distro", "Ubuntu", *retry),
                    "selected",
                )
                for bad_win_verdict in (None, "live", "unverifiable", "unknown"):
                    with patch.dict(terminal, {"verdict": bad_win_verdict}):
                        self.assertEqual(
                            self.native(wsl_accounts, "codex", "--distro", "Ubuntu", *retry),
                            "hold",
                        )
        finally:
            self.caller_env = {}
            self.set_runtime("darwin", "1.4.314")
        with patch.dict(task_row, {"status": "failed"}):
            self.assertEqual(self.native(changed, "codex", *retry), "selected")
        with (
            patch.dict(dispatch, {"terminationReason": "signaled"}),
            patch.dict(
                terminal, {"verdict": "exited", "exitCause": {"kind": "signaled", "signal": 15}}
            ),
        ):
            self.assertEqual(self.native(changed, "codex", *retry), "selected")
        with (
            patch.dict(dispatch, {"terminationReason": "operator_close"}),
            patch.dict(terminal, {"verdict": "exited", "exitCause": {"kind": "operator_close"}}),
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
            (terminal, "verdict", "live"),
            (terminal, "verdict", "unverifiable"),
            (terminal, "verdict", "stale-unknown"),
            (terminal, "verdict", 123),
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
            self.set_runtime("darwin", "1.4.314")

        # Positive path 3b: Orca 1.4.312+ always-on terminal.verdict == "exited" under resource_release
        # admits while omitted, null, "live", "unverifiable", and "unknown" stay held fail-closed.
        with (
            patch.dict(worker, {"state": "failed", "stage": "settled"}),
            patch.dict(dispatch, {"failureCount": 0, "terminationReason": None}),
            patch.dict(resource, {"ownershipState": "released", "releaseState": "released"}),
            patch.dict(
                projection, {"liveness": {"verdict": "exited", "source": "resource_release"}}
            ),
            patch.dict(observation, {"status": "exited", "exactWorker": True}),
            patch.dict(task_row, {"status": "failed"}),
        ):
            with patch.dict(terminal, {"verdict": "exited"}):
                self.assertEqual(self.native(changed, "codex", *retry), "selected")
            with patch.dict(detail, {"terminal": terminal_omitted_verdict}):
                self.assertEqual(self.native(changed, "codex", *retry), "hold")
            for bad_verdict in (None, "live", "unverifiable", "unknown"):
                with patch.dict(terminal, {"verdict": bad_verdict}):
                    self.assertEqual(self.native(changed, "codex", *retry), "hold")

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


class TestLaunchCapacity(unittest.TestCase):
    """Run the installed skill command, with the execution owner's grant separate from the request."""

    def setUp(self):
        tmp = fixture_temp()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.orca = self.home / "fixture orca"
        self.claims = self.home / "claims"
        self.claims.mkdir(mode=0o700)
        self.now = time.time_ns() // 1_000_000
        write_orca(
            self.orca,
            f"#!{sys.executable}\n"
            "import json, pathlib, sys\n"
            "root = pathlib.Path(__file__).parent\n"
            "args = sys.argv[1:]\n"
            "if args[:2] == ['orchestration','worker-start']:\n"
            "    if args != json.loads((root/'worker-args').read_text()): sys.exit(7)\n"
            "    with (root/'launches').open('a') as log: print('worker',file=log)\n"
            "    sys.exit(0)\n"
            "if args == ['--version']: name='version'\n"
            "elif args in (['status','--environment','local','--json'],"
            "['host','name','--environment','local','--json']): name=args[0]\n"
            "elif args[:2] == ['worktree','show']: name='workspace'\n"
            "elif args[:2] == ['agent','models']: name='catalog'\n"
            "elif args == ['account','list','--json']: name='accounts'\n"
            "else: sys.exit(9)\n"
            "with (root/'reads').open('a') as log: print(name,file=log)\n"
            "state=json.loads((root/'responses').read_text())\n"
            "if name=='catalog' and 'catalogs' in state: state[name]=state['catalogs'][args[3]]\n"
            "print(state[name] if name=='version' else json.dumps(state[name]))\n",
        )
        self.set_provider("codex")

    def window(self, left, minutes):
        return {
            "usedPercent": 100 - left,
            "windowMinutes": minutes,
            "resetsAt": self.now + 3600000,
            "resetDescription": None,
        }

    def set_provider(self, provider):
        models = {"codex": "gpt-6.3-astra", "claude": "fable", "antigravity": "gemini-fixture"}
        self.scope = {
            "runtime_id": "fixture-runtime",
            "launch": "worker",
            "workload": "task_fixture",
            "workspace": "id:fixture-worktree",
            "provider": provider,
            "model": models[provider],
            "effort": "medium",
        }
        self.profile: dict = {
            "entitled": True,
            "allocationRemainingPercent": 100,
            "plan": "fixture",
            "windows": {"session": True, "weekly": True, "monthly": False},
        }
        self.meter: dict = {
            "provider": provider,
            "updatedAt": self.now,
            "status": "ok",
            "error": None,
            "session": self.window(92, 300),
            "weekly": self.window(86, 10080),
            "monthly": None,
            "planType": "fixture",
        }
        slot = {"accountId": "sample-a", "runtime": "host", "wslDistro": None}
        self.meter["usageMetadata"] = {
            "readingAccount": slot.copy(),
            "attemptedAccount": slot.copy(),
        }

        def envelope(result):
            return {"ok": True, "_meta": {"runtimeId": self.scope["runtime_id"]}, "result": result}

        self.state: dict = {
            "accounts": [],
            "activeAccountIdsByRuntime": {"host": "sample-a", "wsl": {}},
        }
        self.limits: dict = {
            provider: self.meter,
            provider + "Target": {"runtime": "host", "wslDistro": None},
        }
        self.grant: dict = {
            "scope": self.scope.copy(),
            "profiles": {"sample-a": self.profile},
            "verifiedAt": self.now,
            "expiresAt": self.now + 60000,
            "maxAgeMs": 300000,
            "requiredPercent": 10,
            "complexity": "routine",
            "launchSelectionFenced": True,
            "claimDirectory": str(self.claims),
        }
        if provider in ("claude", "antigravity"):
            self.grant["runningSessions"] = "keep"
        if provider == "antigravity":
            self.grant["sharedLoginSafe"] = True
            self.state.update(
                activeAccountId="sample-a",
                selectedAccountId="sample-a",
                currentAccount={"identityKnown": True, "subject": "local-subject"},
                chatUsesAgy=True,
                chatGoogleSignInInUse="agy",
            )
            self.meter["usageMetadata"] = {"account": {"id": "sample-a", "email": None}}
            self.meter["weekly"] = self.window(36, 10080)
            self.meter["buckets"] = [
                {"group": "Gemini", "name": "Gemini · " + n, **w}
                for n, w in (("five-hour", self.meter["session"]), ("weekly", self.meter["weekly"]))
            ]
            self.profile["buckets"] = [
                {"group": w["group"], "name": w["name"], "applicable": True}
                for w in self.meter["buckets"]
            ]
            # Four saved rows; the three inactive rows carry no reading or selected flag.
            ids = ["sample-a", "sample-b", "sample-c", "sample-d"]
            cached = {k: v for k, v in self.meter.items() if k != "usageMetadata"}
            self.limits["antigravityAccounts"] = [
                {
                    "accountId": i,
                    "active": i == ids[0],
                    "email": None,
                    **(
                        {"selected": True, "rateLimits": cached}
                        if i == ids[0]
                        else {"rateLimits": None}
                    ),
                }
                for i in ids
            ]
        else:
            if provider == "claude":
                self.profile["plan"] = "max-20x"
                self.profile["windows"]["fableWeekly"] = True
                self.meter["fableWeekly"] = self.window(70, 10080)
            ids = (
                ["sample-a", "sample-b", "sample-c"]
                if provider == "codex"
                else ["sample-a", "sample-b", "sample-c", "sample-d", "sample-e"]
            )
            self.inactive: list[dict] = []
            self.limits[
                "inactiveCodexAccounts" if provider == "codex" else "inactiveClaudeAccounts"
            ] = self.inactive
            for i in [*ids[1:], provider + "-system-default"]:
                meter = copy.deepcopy(self.meter)
                meter["usageMetadata"] = {
                    "readingAccount": {
                        **slot,
                        "accountId": None if i.endswith("-system-default") else i,
                    },
                    "attemptedAccount": {
                        **slot,
                        "accountId": None if i.endswith("-system-default") else i,
                    },
                }
                if provider == "codex":
                    meter["weekly"] = None
                    meter["session"] = self.window(97 if i == ids[1] else 90, 300)
                else:
                    meter.update(status="error", error="unavailable")
                    meter["usageMetadata"] = {
                        **meter["usageMetadata"],
                        "failureKind": "stale-token",
                    }
                self.inactive.append(
                    {
                        "accountId": i,
                        "updatedAt": self.now,
                        "isFetching": False,
                        "rateLimits": meter,
                    }
                )
        for i in ids:
            self.state["accounts"].append(
                {
                    "id": i,
                    "managedHomeRuntime": "host",
                    "managedAuthRuntime": "host",
                    "wslDistro": None,
                    "authMethod": "subscription-oauth",
                    "subject": "local-subject" if i == ids[0] else i,
                }
            )
            self.grant["profiles"].setdefault(i, copy.deepcopy(self.profile))
        if provider == "codex":
            # The active weekly sample precedes the later inactive samples by about 3.5 minutes.
            self.meter["updatedAt"] = self.now - 212000
            self.meter["session"] = None
            self.profile["windows"]["session"] = False
        self.catalog: dict = {
            "agent": provider,
            "origin": "probe",
            "fetchedAt": self.now,
            "models": [
                {
                    "id": models[provider],
                    "label": "Fixture",
                    "efforts": [
                        {"value": "medium", "label": "Medium"},
                        {"value": "high", "label": "High"},
                    ],
                }
            ],
        }
        self.responses: dict = {
            "version": HOST_ORCA_VERSION,
            "status": envelope(
                {
                    "target": {"kind": "local"},
                    "runtime": {
                        "reachable": True,
                        "runtimeId": self.scope["runtime_id"],
                        "appVersion": HOST_ORCA_VERSION,
                        "capabilities": [
                            "agent-session.coherent-model-catalog.v1",
                            "agent-session.model-catalog.relist.v1",
                        ],
                    },
                }
            ),
            "host": envelope({"platform": "win32" if WIN32 else "darwin"}),
            "workspace": envelope({"worktree": {"hostId": "local", "id": "fixture-worktree"}}),
            "catalog": envelope(self.catalog),
            "accounts": envelope({provider: self.state, "rateLimits": self.limits}),
        }

        self.attest_listing()

    def attest_listing(self):
        """The owner witnessed the unmerged listing independently of the CLI projection."""
        scope = self.grant["scope"]
        if scope["provider"] == "codex":
            return
        relist = scope["provider"] == "antigravity"
        self.grant["catalogReceipt"] = {
            "runtimeId": scope["runtime_id"],
            "hostId": "local",
            "worktree": scope["workspace"],
            "agent": scope["provider"],
            "capability": "agent-session.model-catalog.relist.v1"
            if relist
            else "agent-session.coherent-model-catalog.v1",
            "mechanism": "Refresh models" if relist else "agentSession.modelCatalog",
            "waitForListing": True,
            "relist": relist,
            "verified": True,
            "success": True,
            "source": "latest-unmerged-listing",
            "origin": self.catalog["origin"],
            "model": scope["model"],
            "resolvedModel": self.grant.get("resolvedModel", scope["model"]),
            "modelObservedAt": self.now,
            "retained": False,
            "effort": scope["effort"],
            "effortObservedAt": self.now,
            "inherited": False,
        }

    def preview(self, *, elapsed=0):
        select = runpy.run_path(str(CHECK))["read_selection"]
        args = argparse.Namespace(
            **self.scope,
            mode="capacity",
            orca=sys.executable,
            orca_arg=[],
            distro=None,
            failed=None,
            task=None,
            retry_of=None,
        )
        reads = []

        def read(cmd, **kwargs):
            command = cmd[1]
            key = {
                "--version": "version",
                "worktree": "workspace",
                "agent": "catalog",
                "account": "accounts",
            }.get(command, command)
            reads.append(key)
            if key == "catalog":
                self.assertEqual(
                    tuple(cmd[1:]),
                    (
                        "agent",
                        "models",
                        "--agent",
                        self.scope["provider"],
                        "--worktree",
                        self.scope["workspace"],
                        "--environment",
                        "local",
                        "--json",
                    ),
                )
            out = self.responses[key] if key == "version" else json.dumps(self.responses[key])
            return subprocess.CompletedProcess(cmd, 0, stdout=out)

        with (
            patch.dict(os.environ, fixture_env(), clear=True),
            patch("subprocess.run", side_effect=read),
            patch(
                "time.time_ns",
                side_effect=lambda: (
                    (self.now + (elapsed if "accounts" in reads else 0)) * 1_000_000
                ),
            ),
        ):
            result = select(args, self.grant, preview=True)
        if result.get("reason") in ("catalog-unknown", "model"):
            self.assertNotIn("accounts", reads)
        return result

    def test_catalog_carried_histories(self):
        # Synthetic finished CLI replies. Short discovery/chat can restore an omitted
        # family. A menu from the other source can survive a bare or unknown replacement.
        for origin in ("probe", "live-session"):
            for change in ("omitted", "unknown", "empty"):
                with self.subTest(origin=origin, change=change):
                    self.set_provider("antigravity")
                    self.scope["effort"] = self.grant["scope"]["effort"] = "xhigh"
                    selected = self.catalog["models"][0]
                    selected["efforts"] = [{"value": "high"}, {"value": "xhigh"}]
                    other = {"id": "other", "efforts": []}
                    self.catalog.update(origin=origin, models=[other, selected])
                    self.attest_listing()
                    control = json.dumps(self.responses["catalog"])
                    self.assertEqual(self.preview(), {"decision": "eligible"})

                    # Only the latest unmerged inputs differ. A finished ID and the
                    # merged menu on the wire cannot distinguish the two histories.
                    previous = copy.deepcopy(selected)
                    latest = [other]
                    if change != "omitted":
                        # A probe after chat or chat after a probe. Unknown menus
                        # and explicitly empty menus carry the other source's levels.
                        latest.append({**selected, "efforts": []})
                        if change == "unknown":
                            latest[1]["effortsKnown"] = False
                    if len(latest) == 1:
                        carried = previous
                    elif latest[1].get("effortsKnown") is False:
                        carried = previous
                    else:
                        carried = {
                            **latest[1],
                            "efforts": latest[1]["efforts"] or previous["efforts"],
                        }
                    self.catalog["models"] = [other, carried]
                    self.assertEqual(json.dumps(self.responses["catalog"]), control)
                    del self.grant["catalogReceipt"]
                    self.assertEqual(
                        self.preview(),
                        {
                            "decision": "hold",
                            "reason": "catalog-unknown",
                            "detail": "missing catalogReceipt",
                        },
                    )
                    # Even a receipt showing a current ID is insufficient when
                    # the last effort observation predates this listing.
                    self.attest_listing()
                    old = self.now - self.grant["maxAgeMs"] - 1
                    self.grant["catalogReceipt"].update(
                        retained=change == "omitted",
                        modelObservedAt=old if change == "omitted" else self.now,
                        inherited=True,
                        effortObservedAt=old,
                    )
                    self.assertEqual(self.preview()["decision"], "hold")

    def test_catalog_replacement_controls(self):
        self.set_provider("antigravity")
        self.scope["effort"] = self.grant["scope"]["effort"] = "xhigh"
        self.attest_listing()
        row = self.catalog["models"][0]
        # Discovery alone then bare replacement has no prior live menu to inherit.
        # Explicit changed levels and equal-length replacement without the ID also hold.
        for menu in ([], [{"value": "low"}, {"value": "high"}]):
            row["efforts"] = menu
            self.assertEqual(self.preview()["reason"], "model")
        row["efforts"] = [{"value": "xhigh"}]
        self.assertEqual(self.preview()["decision"], "eligible")
        row["id"] = "replacement"
        self.assertEqual(self.preview()["reason"], "model")

    def test_catalog_bare_projection_cannot_launch(self):
        for provider in ("claude", "antigravity"):
            self.set_provider(provider)
            del self.grant["catalogReceipt"]
            self.decision("catalog-unknown")
            self.decision("catalog-unknown")
            if provider == "antigravity":
                policy = {
                    "purpose": "model-specific",
                    "excludeFamilies": [],
                    "claimDirectory": str(self.claims),
                    "candidates": [self.grant],
                }
                self.assertEqual(
                    self.choose(policy),
                    {
                        "decision": "hold",
                        "reason": "catalog-unknown",
                        "detail": "missing catalogReceipt",
                    },
                )
            self.assertNotIn("accounts", (self.home / "reads").read_text())
            self.assertFalse((self.home / "launches").exists())
            self.assertFalse(list(self.claims.iterdir()))

    def test_catalog_receipt_requires_independent_bound_observations(self):
        for provider in ("antigravity", "claude"):
            self.set_provider(provider)
            valid = self.grant["catalogReceipt"]
            self.assertEqual(self.preview()["decision"], "eligible")
            for field in valid:
                with self.subTest(provider=provider, missing=field):
                    self.grant["catalogReceipt"] = {k: v for k, v in valid.items() if k != field}
                    self.assertEqual(
                        self.preview(),
                        {
                            "decision": "hold",
                            "reason": "catalog-unknown",
                            "detail": f"missing catalogReceipt field(s): {field}",
                        },
                    )
            for field, value in (
                ("runtimeId", "foreign"),
                ("hostId", "peer"),
                ("worktree", "id:other"),
                ("agent", "codex"),
                ("model", "other"),
                ("resolvedModel", "other"),
                ("effort", "high"),
                ("capability", "unsupported"),
                ("mechanism", "synthetic"),
                ("verified", False),
                ("verified", 1),
                ("waitForListing", False),
                ("relist", not valid["relist"]),
                ("source", "projection"),
                ("origin", "live-session"),
                ("retained", True),
                ("inherited", True),
                ("success", False),
                ("modelObservedAt", self.now - 1),
                ("effortObservedAt", self.now - 1),
                ("modelObservedAt", self.now - 300001),
                ("effortObservedAt", self.now - 300001),
                ("modelObservedAt", self.now + 1),
                ("effortObservedAt", self.now + 1),
                ("modelObservedAt", float(self.now)),
                ("effortObservedAt", True),
            ):
                with self.subTest(provider=provider, field=field, value=value):
                    self.grant["catalogReceipt"] = {**valid, field: value}
                    self.assertEqual(
                        self.preview(),
                        {
                            "decision": "hold",
                            "reason": "catalog-unknown",
                            "detail": f"catalogReceipt.{field} mismatch",
                        },
                    )

    def test_catalog_protected_receipt_and_duplicate_keys(self):
        self.set_provider("antigravity")
        recipe = self.prepare()
        policy = self.home / "grant"
        if not WIN32:
            self.assertEqual(policy.stat().st_mode & 0o777, 0o600)
            policy.chmod(0o644)
            self.assertEqual(self.invoke(recipe).returncode, 3)
            policy.chmod(0o600)
        raw = policy.read_text().replace('"verified": true', '"verified": false, "verified": true')
        policy.write_text(raw)
        self.assertEqual(self.invoke(recipe).returncode, 3)
        self.assertFalse((self.home / "launches").exists())
        self.assertFalse(list(self.claims.iterdir()))

    def test_catalog_host_capability(self):
        for provider in ("codex", "antigravity", "claude"):
            self.set_provider(provider)
            runtime = self.responses["status"]["result"]["runtime"]
            coherent, relist = runtime.pop("capabilities")
            self.assertEqual(self.preview()["decision"], "hold")
            for unsupported in ([], [relist], coherent, [coherent, None]):
                runtime["capabilities"] = unsupported
                self.assertEqual(self.preview()["decision"], "hold")
            runtime["capabilities"] = [coherent]
            self.assertEqual(
                self.preview()["decision"], "hold" if provider == "antigravity" else "eligible"
            )

    def test_catalog_age_and_conflicts(self):
        for provider in ("codex", "antigravity", "claude"):
            self.set_provider(provider)
            for age, decision in (
                (0, "eligible"),
                (300000, "eligible"),
                (300001, "hold"),
                (-1, "hold"),
            ):
                with self.subTest(provider=provider, age=age):
                    self.catalog["fetchedAt"] = self.now - age
                    if provider != "codex":
                        self.grant["catalogReceipt"].update(
                            modelObservedAt=self.now - age, effortObservedAt=self.now - age
                        )
                    self.assertEqual(self.preview()["decision"], decision)
                    if age == 300000:
                        self.assertEqual(self.preview(elapsed=1)["decision"], "hold")
            self.catalog.pop("fetchedAt")
            self.assertEqual(self.preview()["decision"], "hold")
            self.catalog["fetchedAt"] = self.now
            self.attest_listing()
            row = self.catalog["models"][0]
            for target, key, value in (
                (self.catalog, "agent", "other"),
                (self.catalog, "worktree", "id:other"),
                (self.catalog, "hostId", "peer"),
                (self.catalog, "capability", "unverified"),
                (self.catalog, "listingInProgress", True),
                (self.catalog, "waitExpired", True),
                (self.catalog, "unavailable", {"reason": "missing"}),
                (self.catalog, "models", [row, {**row, "efforts": []}]),
                (row, "efforts", []),
                (row, "effortsKnown", False),
                (row, "efforts", [*row["efforts"], {"value": "medium", "label": "other"}]),
                (row, "retained", True),
                (row, "observedAt", self.now - 300001),
                (row["efforts"][0], "inherited", True),
                (row["efforts"][0], "observedAt", self.now - 1),
                (self.responses["catalog"], "ok", False),
                (self.responses["catalog"], "error", {"code": "failed"}),
                (self.responses["catalog"]["_meta"], "runtimeId", "foreign"),
                (self.responses["catalog"]["_meta"], "hostId", "peer"),
            ):
                with (
                    self.subTest(provider=provider, conflict=key),
                    patch.dict(target, {key: value}),
                ):
                    self.assertEqual(self.preview()["decision"], "hold")

    def test_catalog_expiring_agent_clock_and_reserve(self):
        self.grant["maxAgeMs"] = 1800000
        self.catalog["fetchedAt"] = self.now - 899999
        self.assertEqual(self.preview()["decision"], "eligible")
        self.assertEqual(self.preview(elapsed=1)["decision"], "hold")
        self.catalog["fetchedAt"] = self.now
        self.meter["extraUsage"] = {"enabled": True, "unit": "credits", "balance": 100}
        self.meter["weekly"]["usedPercent"] = 86
        self.assertEqual(self.preview()["decision"], "hold")

    def prepare(self):
        (self.home / "responses").write_text(json.dumps(self.responses))
        policy = self.home / "grant"
        policy.touch(mode=0o600)
        policy.write_text(json.dumps(self.grant))
        (self.home / "worker-args").write_text(
            json.dumps(
                [
                    "orchestration",
                    "worker-start",
                    "--task",
                    self.scope["workload"],
                    "--from",
                    "fixture-caller",
                    "--worktree",
                    self.scope["workspace"],
                    "--agent",
                    self.scope["provider"],
                    "--model",
                    self.scope["model"],
                    "--effort",
                    self.scope["effort"],
                    "--environment",
                    "local",
                    "--json",
                ]
            )
        )
        doc = (SKILL / "references/dispatch.md").read_text(encoding="utf-8")
        recipes = re.findall(r"^```sh\n(.*?)^```$", doc, flags=re.M | re.S)
        marker = (
            '--launch "$launch"'
            if self.scope["launch"] == "bot"
            else 'worker-start --task "$workload"'
        )
        return next(
            code
            for code in recipes
            if marker in code and ("worker-start" in code) == (self.scope["launch"] == "worker")
        )

    def invoke(self, recipe, caller=None):
        env = {
            **fixture_env(),
            **self.scope,
            "skill_dir": str(SKILL),
            "grant_file": str(self.home / "grant"),
            "orca_cli": str(self.orca),
            "caller": "fixture-caller",
            **(caller or {}),
        }
        if WIN32:
            choice = "route=$(python3" in recipe
            command = [sys.executable, "-IB", str(CHECK), "choose" if choice else "capacity"]
            command.extend(orca_options(self.orca))
            keys = ("runtime_id", "workspace", "workload", "launch")
            if not choice:
                keys += ("provider", "model", "effort")
            for key in keys:
                command.extend(("--" + key.replace("_", "-"), env[key]))
            with Path(env["grant_file"]).open("rb") as policy:
                result = subprocess.run(
                    command, stdin=policy, env=env, text=True, capture_output=True
                )
            if result.returncode:
                return result
            if "worker-start --task" in recipe:
                route = json.loads(result.stdout) if choice else env
                subprocess.run(
                    [
                        *orca_command(self.orca),
                        "orchestration",
                        "worker-start",
                        "--task",
                        env["workload"],
                        "--from",
                        env["caller"],
                        "--worktree",
                        env["workspace"],
                        "--agent",
                        route["provider"],
                        "--model",
                        route["model"],
                        "--effort",
                        route["effort"],
                        "--environment",
                        "local",
                        "--json",
                    ],
                    check=True,
                    env=env,
                    capture_output=True,
                )
            if "record" in env:
                with Path(env["record"]).open("a", encoding="utf-8") as record:
                    print("bot", file=record)
            return result
        return subprocess.run(["/bin/sh", "-c", recipe], env=env, text=True, capture_output=True)

    def decision(self, expected, caller=None):
        proc = self.invoke(self.prepare(), caller)
        self.assertFalse(proc.stderr)
        self.assertEqual(proc.returncode, 0 if expected == "admit" else 3)
        data = json.loads(proc.stdout)
        if expected == "catalog-unknown":
            self.assertEqual(data.get("decision"), "hold")
            self.assertEqual(data.get("reason"), "catalog-unknown")
            self.assertIsInstance(data.get("detail"), str)
            self.assertTrue(data["detail"])
        else:
            self.assertEqual(
                data,
                {"decision": "admit"}
                if expected == "admit"
                else {"decision": "hold", "reason": expected},
            )
        if expected == "admit":
            self.assertEqual(len(list(self.claims.iterdir())), 1)
            for path in self.claims.iterdir():
                if WIN32:
                    path.unlink()
                else:
                    path.rmdir()  # A new independent fixture scenario; deployed claims persist.
        return data

    def test_observed_antigravity_four_saved_rows_one_rated(self):
        # 2026-12-04 04:33 UTC, serving Mac 1.4.288. All identities and grants are synthetic.
        self.set_provider("antigravity")
        self.assertEqual(len(self.limits["antigravityAccounts"]), 4)
        self.assertEqual(
            sum(r["rateLimits"] is not None for r in self.limits["antigravityAccounts"]), 1
        )
        self.grant["requiredPercent"] = 36
        self.decision("admit")
        self.grant["requiredPercent"] = 37
        self.decision("allocation")
        self.grant["requiredPercent"] = 10
        self.meter["buckets"][1]["usedPercent"] = 86
        self.decision("no-eligible-alternate")
        self.meter["buckets"][1]["usedPercent"] = 64
        self.grant["sharedLoginSafe"] = False
        self.decision("authorization")
        self.grant["sharedLoginSafe"] = True
        self.grant["runningSessions"] = "ask"
        self.decision("authorization")
        self.grant["runningSessions"] = "keep"
        # Earlier 03:27:49 UTC 1.4.287 observation had zero inactive meters.
        self.limits["antigravityAccounts"] = []
        self.decision("evidence")

    def set_antigravity_four_pool_readings(self):
        """Antigravity with Gemini and Claude/GPT pools exporting optional bucket ids."""
        self.set_provider("antigravity")
        self.meter["buckets"] = [
            {
                "id": "gemini-weekly",
                "group": "Gemini Models",
                "name": "Gemini Models · Weekly",
                "windowName": "Weekly Limit Remaining",
                **self.window(91, 10080),
            },
            {
                "id": "gemini-5h",
                "group": "Gemini Models",
                "name": "Gemini Models · Five Hour",
                "windowName": "Five Hour Limit Remaining",
                **self.window(83, 300),
            },
            {
                "id": "3p-weekly",
                "group": "Claude and GPT models",
                "name": "Claude and GPT models · Weekly",
                "windowName": "Weekly Limit Remaining",
                **self.window(98, 10080),
            },
            {
                "id": "3p-5h",
                "group": "Claude and GPT models",
                "name": "Claude and GPT models · Five Hour",
                "windowName": "Five Hour Limit Remaining",
                **self.window(96, 300),
            },
        ]
        self.meter["usageMetadata"] = {
            "account": {"id": "sample-a", "email": None},
            "readingAccount": {"accountId": "sample-a", "runtime": "host", "wslDistro": None},
            "source": "cli",
            "credentialSource": "antigravity-cli",
        }
        self.profile["buckets"] = [
            {"group": "Gemini Models", "name": "Gemini Models · Weekly", "applicable": True},
            {"group": "Gemini Models", "name": "Gemini Models · Five Hour", "applicable": True},
            {
                "group": "Claude and GPT models",
                "name": "Claude and GPT models · Weekly",
                "applicable": False,
            },
            {
                "group": "Claude and GPT models",
                "name": "Claude and GPT models · Five Hour",
                "applicable": False,
            },
        ]
        for row in self.limits["antigravityAccounts"]:
            row["displayName"] = "Profile " + row["accountId"]
            row["rateLimits"] = {
                **copy.deepcopy(self.meter),
                "usageMetadata": {
                    "account": {"id": row["accountId"], "email": None},
                    "readingAccount": {
                        "accountId": row["accountId"],
                        "runtime": "host",
                        "wslDistro": None,
                    },
                },
            }

    def test_antigravity_14295_exported_bucket_ids_and_display_names(self):
        # 2026-12-07 v1.4.295 preserves optional bucket id/windowName and account displayName.
        self.set_antigravity_four_pool_readings()
        self.grant["requiredPercent"] = 83
        self.decision("admit")
        self.grant["requiredPercent"] = 84
        self.decision("allocation")
        self.grant["requiredPercent"] = 10
        # An unmapped bucket still holds fail-closed even when id and windowName are present.
        self.meter["buckets"].append(
            {
                "id": "unknown-pool",
                "group": "Unmapped",
                "name": "Unmapped · Weekly",
                "windowName": "Weekly Limit Remaining",
                **self.window(99, 10080),
            }
        )
        self.decision("evidence")
        self.meter["buckets"].pop()
        # Mismatched readingAccount holds fail-closed.
        self.meter["usageMetadata"]["readingAccount"]["accountId"] = "sample-b"
        self.decision("evidence")
        # 2026-12-08 v1.4.297 parseResetsAt normalizes zero-value 1970-01-01 reset_time to null.
        # Enabled unused Antigravity bucket (usedPercent=0, resetsAt=None) admits alongside a
        # measured healthy weekly bucket (matching live 3p-5h on Mac 1.4.297; the zero-to-null
        # mapping is unchanged on 1.4.304 and 1.4.308), while usedPercent>0
        # or boolean False holds fail-closed.
        self.meter["usageMetadata"]["readingAccount"]["accountId"] = "sample-a"
        self.profile["buckets"][2]["applicable"] = True
        self.profile["buckets"][3]["applicable"] = True
        self.meter["buckets"][3]["usedPercent"] = 0
        self.meter["buckets"][3]["resetsAt"] = None
        self.decision("admit")
        self.meter["buckets"][3]["usedPercent"] = 1
        self.decision("evidence")
        self.meter["buckets"][3]["usedPercent"] = 0
        self.meter["buckets"][3]["resetsAt"] = False
        self.decision("evidence")

    def test_antigravity_14304_gemini_only_summary_never_hides_third_party_pools(self):
        # 2026-12-10 v1.4.304 derives the Antigravity session/weekly summaries from the Gemini
        # pools alone when one exists, so a constrained Claude/GPT pool no longer shows there.
        # Admission reads the declared per-bucket pools and must keep holding on those.
        self.set_antigravity_four_pool_readings()
        self.meter["session"] = self.window(83, 300)
        self.meter["weekly"] = self.window(91, 10080)
        self.grant["requiredPercent"] = 10
        self.decision("admit")
        # An exhausted applicable third-party pool holds even though the summaries stay healthy.
        for index in (2, 3):
            pool = self.meter["buckets"][index]
            with self.subTest(pool=pool["id"]):
                used = pool["usedPercent"]
                self.profile["buckets"][index]["applicable"] = True
                pool["usedPercent"] = 100
                self.decision("no-eligible-alternate")
                pool["usedPercent"] = used
                self.decision("admit")
                self.profile["buckets"][index]["applicable"] = False
        # Dropping a declared third-party pool from the live reading cannot be hidden by the
        # Gemini-only summaries either.
        self.profile["buckets"][2]["applicable"] = True
        removed = self.meter["buckets"].pop(2)
        self.decision("evidence")
        self.meter["buckets"].insert(2, removed)
        self.decision("admit")

    def test_reading_with_signed_out_marker_holds_for_every_provider(self):
        # v1.4.304+ adds usageMetadata.signedOutAt to non-ok readings of a login last seen signed
        # out. Admission already requires an ok reading with no error, so the marker holds.
        for provider in ("codex", "claude", "antigravity"):
            with self.subTest(provider=provider):
                self.set_provider(provider)
                self.decision("admit")
                self.meter.update(status="unavailable", error="Not signed in")
                self.meter["usageMetadata"]["signedOutAt"] = self.now - 1000
                self.decision("evidence")

    def test_reading_with_api_key_billing_marker_holds_fail_closed(self):
        # v1.4.308 adds optional usageMetadata.apiKeyBilling on non-ok readings paired with
        # failureKind='usage-unavailable' (and optional apiSpend). Admission holds with 0 claims.
        for provider in ("codex", "claude"):
            with self.subTest(provider=provider):
                self.set_provider(provider)
                self.decision("admit")
                self.meter.update(
                    status="unavailable",
                    error="API-key billing has no subscription plan windows",
                    apiSpend={
                        "day": "2026-12-13",
                        "costUsd": 1.25,
                        "partlyUnpriced": False,
                        "tokens": 1000,
                        "pricesKnown": True,
                    },
                )
                self.meter["usageMetadata"]["failureKind"] = "usage-unavailable"
                self.meter["usageMetadata"]["apiKeyBilling"] = True
                self.decision("evidence")
                self.assertEqual(list(self.claims.iterdir()), [])

    def test_wave_b_api_key_billing_and_chat_billed_method_defense_in_depth(self):
        # PR #85 NB-2 + v1.4.312 prep: even if a synthetic reading reports status='ok',
        # usageMetadata.apiKeyBilling or usageMetadata.chatBilledMethod must hold fail-closed.
        for provider in ("codex", "claude"):
            for bad_val in (True, None, ""):
                with self.subTest(marker="apiKeyBilling", provider=provider, val=bad_val):
                    self.set_provider(provider)
                    self.decision("admit")
                    self.meter["usageMetadata"]["apiKeyBilling"] = bad_val
                    self.decision("evidence")
                    self.assertEqual(list(self.claims.iterdir()), [])
        for method in ("gemini-api-key", "agent-platform", "", None):
            with self.subTest(marker="chatBilledMethod", method=method):
                self.set_provider("antigravity")
                self.decision("admit")
                self.meter["usageMetadata"]["chatBilledMethod"] = method
                self.decision("evidence")
                self.assertEqual(list(self.claims.iterdir()), [])

    def test_wave_b_bounded_codex_persistent_coordinator_admission_and_unbounded_holds(self):
        self.set_provider("codex")
        self.catalog["models"][0]["efforts"].append({"value": "persistent", "label": "Persistent"})
        self.scope["launch"] = self.grant["scope"]["launch"] = "bot"
        self.scope["effort"] = self.grant["scope"]["effort"] = "persistent"
        self.grant["complexity"] = "complex"

        # Unbounded persistent requests without explicit coordinator authorization + budget hold.
        self.decision("authorization")
        self.assertEqual(list(self.claims.iterdir()), [])

        self.grant["persistentCoordinatorAuthorized"] = True
        self.decision("authorization")

        for bad_budget in (
            None,
            {},
            {"maxGoalTokenBudget": 0},
            {"maxGoalTokenBudget": -100},
            {"maxGoalTokenBudget": True},
            {"maxGoalTokenBudget": "250000"},
        ):
            with self.subTest(bad_budget=bad_budget):
                self.grant["persistentBudget"] = bad_budget
                self.decision("authorization")
                self.assertEqual(list(self.claims.iterdir()), [])

        # Authorized bounded Codex coordinator bot admits cleanly.
        self.grant["persistentBudget"] = {"maxGoalTokenBudget": 250000}
        self.decision("admit")

        # Worker launch or routine complexity with persistent effort stays held fail-closed.
        self.scope["launch"] = self.grant["scope"]["launch"] = "worker"
        self.decision("authorization")
        self.scope["launch"] = self.grant["scope"]["launch"] = "bot"
        self.grant["complexity"] = "routine"
        self.decision("authorization")

        # Non-Codex provider with persistent effort stays held even with coordinator flag + budget.
        self.set_provider("claude")
        self.catalog["models"][0]["efforts"].append({"value": "persistent", "label": "Persistent"})
        self.scope["launch"] = self.grant["scope"]["launch"] = "bot"
        self.scope["effort"] = self.grant["scope"]["effort"] = "persistent"
        self.grant["complexity"] = "complex"
        self.grant["persistentCoordinatorAuthorized"] = True
        self.grant["persistentBudget"] = {"maxGoalTokenBudget": 250000}
        self.decision("authorization")

    def test_antigravity_14312_issue68348_inactive_null_and_not_read_rows(self):
        # v1.4.312 (#68348) tags StoredAntigravityUsage.source ('active'|'inactive'), returns
        # rateLimits=None on inactive/untagged darwin host cache rows, and emits
        # rateLimits.inactiveAntigravityReads (status='not-read').
        self.set_provider("antigravity")
        self.meter["usageMetadata"]["source"] = "active"
        self.limits["antigravityAccounts"] = [
            {
                "accountId": "sample-a",
                "active": True,
                "selected": True,
                "rateLimits": copy.deepcopy(self.meter),
            },
            *[
                {
                    "accountId": f"sample-inactive-{i}",
                    "active": False,
                    "selected": False,
                    "rateLimits": None,
                }
                for i in range(1, 5)
            ],
        ]
        self.limits["inactiveAntigravityReads"] = [
            {"accountId": f"sample-inactive-{i}", "status": "not-read"} for i in range(1, 5)
        ]
        for i in range(1, 5):
            self.state["accounts"].append(
                {"id": f"sample-inactive-{i}", "subject": f"subj-inactive-{i}"}
            )
            self.grant["profiles"][f"sample-inactive-{i}"] = copy.deepcopy(self.profile)
        # Healthy active row admits cleanly alongside 4 inactive rateLimits=None / not-read rows.
        self.decision("admit")
        # When active headroom falls below 15%, inactive rateLimits=None rows prove no allowance
        # and hold fail-closed as no-eligible-alternate with 0 claims.
        self.claims = Path(self.claims.parent) / "claims-low"
        self.claims.mkdir(mode=0o700)
        self.grant["claimDirectory"] = str(self.claims)
        self.meter["buckets"][0]["usedPercent"] = 90
        self.limits["antigravityAccounts"][0]["rateLimits"]["buckets"][0]["usedPercent"] = 90
        self.decision("no-eligible-alternate")
        self.assertEqual(list(self.claims.iterdir()), [])

    def test_mac_14312_and_windows_14295_split_pin_compatibility(self):
        import importlib.util
        from contextlib import contextmanager

        spec = importlib.util.spec_from_file_location("dispatch_route_mod", CHECK)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        with patch.object(sys, "dont_write_bytecode", True):
            spec.loader.exec_module(mod)
        self.assertEqual(mod.MAC_ORCA_VERSION, "1.4.314")
        self.assertEqual(mod.WINDOWS_HOST_VERSION, "1.4.295")
        self.assertEqual(mod.WINDOWS_DISTRO_COMPAT_VERSION, "1.4.285")
        self.assertEqual(mod.CLOCK_EXPIRING_AGENTS, ("codex", "opencode", "pi"))
        # Behavioral check for upstream v1.4.312+ 'pi' clock-expiry parity without widening admission:
        # catalog_attested() applies CLOCK_EXPIRING_AGENTS rules to 'pi', while provider admission stays closed.
        pi_args = argparse.Namespace(provider="pi")
        self.assertTrue(mod.catalog_attested(pi_args, {}, {}))
        self.assertFalse(mod.catalog_attested(pi_args, {"catalogReceipt": "stale"}, {}))
        self.assertNotIn("pi", ("antigravity", "claude", "codex"))

        # Wrong runtimeId holds fail-closed on active host version.
        self.responses["status"]["result"]["runtime"]["runtimeId"] = "wrong-runtime-id"
        self.decision("host")
        self.responses["status"]["result"]["runtime"]["runtimeId"] = self.scope["runtime_id"]

        # Verify darwin/1.4.314 admits while stale darwin/1.4.312, 1.4.308, 1.4.304, 1.4.297, 1.4.295 hold fail-closed.
        mac_responses = copy.deepcopy(self.responses)
        mac_responses["version"] = "1.4.314"
        mac_responses["status"]["result"]["runtime"]["appVersion"] = "1.4.314"
        mac_responses["host"] = {
            "ok": True,
            "_meta": {"runtimeId": self.scope["runtime_id"]},
            "result": {"platform": "darwin"},
        }

        def fake_mac_run(cmd, **_kwargs):
            argv = cmd[1:]
            if argv == ["--version"]:
                out = mac_responses["version"] + "\n"
            elif argv[:2] == ["status", "--environment"]:
                out = json.dumps(mac_responses["status"])
            elif argv[:2] == ["host", "name"]:
                out = json.dumps(mac_responses["host"])
            elif argv[:2] == ["worktree", "show"]:
                out = json.dumps(mac_responses["workspace"])
            elif argv[:2] == ["agent", "models"]:
                out = json.dumps(mac_responses["catalog"])
            elif argv[:2] == ["account", "list"]:
                out = json.dumps(mac_responses["accounts"])
            else:
                raise AssertionError(f"Unexpected command: {argv}")
            return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

        mac_choose_args = mod.argparse.Namespace(
            mode="choose",
            orca="/trusted/orca",
            orca_arg=[],
            runtime_id=self.scope["runtime_id"],
            workload=self.scope["workload"],
            workspace=self.scope["workspace"],
            launch=self.scope["launch"],
            configured=None,
            distro=None,
            failed=None,
            task=None,
            retry_of=None,
        )
        mac_policy = {
            "purpose": "heavy-general",
            "excludeFamilies": [],
            "claimDirectory": str(self.claims),
            "candidates": [copy.deepcopy(self.grant)],
        }
        with (
            patch.object(mod.sys, "platform", "darwin"),
            patch.object(mod.subprocess, "run", side_effect=fake_mac_run),
            patch.object(mod, "claim_posix", return_value=True),
            patch.dict(mod.os.environ, {}, clear=False),
        ):
            for key in ("WSL_DISTRO_NAME", "ORCA_CLI_WSL_DISTRO", "ORCA_CLI_CWD"):
                mod.os.environ.pop(key, None)
            # Prior Mac pins (including stale 1.4.308 & 1.4.304), unpinned versions, and CLI/app mismatches hold.
            for cli_version, app_version in (
                ("1.4.295", "1.4.295"),
                ("1.4.297", "1.4.297"),
                ("1.4.304", "1.4.304"),
                ("1.4.305", "1.4.305"),
                ("1.4.306", "1.4.306"),
                ("1.4.307", "1.4.307"),
                ("1.4.308", "1.4.308"),
                ("1.4.309", "1.4.309"),
                ("1.4.310", "1.4.310"),
                ("1.4.311", "1.4.311"),
                ("1.4.312", "1.4.312"),
                ("1.4.313", "1.4.313"),
                ("1.4.315", "1.4.315"),
                ("1.4.314", "1.4.304"),
                ("1.4.314", "1.4.308"),
                ("1.4.314", "1.4.311"),
                ("1.4.314", "1.4.312"),
                ("1.4.314", "1.4.313"),
                ("1.4.312", "1.4.314"),
                ("1.4.308", "1.4.314"),
            ):
                mac_responses["version"] = cli_version
                mac_responses["status"]["result"]["runtime"]["appVersion"] = app_version
                self.assertEqual(
                    mod.choose(mac_choose_args, copy.deepcopy(mac_policy)),
                    {"decision": "hold", "reason": "host"},
                    msg=(cli_version, app_version),
                )
            self.assertEqual(list(self.claims.iterdir()), [])
            mac_responses["version"] = "1.4.314"
            mac_responses["status"]["result"]["runtime"]["appVersion"] = "1.4.314"
            self.assertEqual(
                mod.choose(mac_choose_args, copy.deepcopy(mac_policy)),
                {
                    "decision": "admit",
                    "provider": self.scope["provider"],
                    "model": self.scope["model"],
                    "effort": self.scope["effort"],
                },
            )

        # Verify win32/1.4.295 capacity preview and choose admission while win32/1.4.308 & 1.4.304 hold.
        win_responses = copy.deepcopy(self.responses)
        win_responses["version"] = "1.4.295"
        win_responses["status"]["result"]["runtime"]["appVersion"] = "1.4.295"
        win_responses["host"] = {
            "ok": True,
            "_meta": {"runtimeId": self.scope["runtime_id"]},
            "result": {"platform": "win32"},
        }
        win_claim = self.claims

        class FakeWindowsStorage:
            @contextmanager
            def directory(self, raw):
                yield Path(raw)

            def claim(self, path):
                path.write_text("\n", encoding="utf-8")

        def fake_run(cmd, **_kwargs):
            argv = cmd[1:]
            if argv == ["--version"]:
                out = win_responses["version"] + "\n"
            elif argv[:2] == ["status", "--environment"]:
                out = json.dumps(win_responses["status"])
            elif argv[:2] == ["host", "name"]:
                out = json.dumps(win_responses["host"])
            elif argv[:2] == ["worktree", "show"]:
                out = json.dumps(win_responses["workspace"])
            elif argv[:2] == ["agent", "models"]:
                out = json.dumps(win_responses["catalog"])
            elif argv[:2] == ["account", "list"]:
                out = json.dumps(win_responses["accounts"])
            else:
                raise AssertionError(f"Unexpected command: {argv}")
            return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

        fake_exe = str(self.home / "orca.exe") if WIN32 else "/trusted/orca.exe"
        choose_args = mod.argparse.Namespace(
            mode="choose",
            orca=fake_exe,
            orca_arg=[],
            runtime_id=self.scope["runtime_id"],
            workload=self.scope["workload"],
            workspace=self.scope["workspace"],
            launch=self.scope["launch"],
            configured=None,
            distro=None,
            failed=None,
            task=None,
            retry_of=None,
        )
        policy = {
            "purpose": "heavy-general",
            "excludeFamilies": [],
            "claimDirectory": str(win_claim),
            "candidates": [copy.deepcopy(self.grant)],
        }
        with (
            patch.object(mod.sys, "platform", "win32"),
            patch.object(mod.sys, "version_info", (3, 13, 0, "final", 0)),
            patch.object(mod.subprocess, "run", side_effect=fake_run),
            patch.object(mod, "WindowsStorage", FakeWindowsStorage),
            patch.dict(mod.os.environ, {}, clear=False),
        ):
            for key in ("WSL_DISTRO_NAME", "ORCA_CLI_WSL_DISTRO", "ORCA_CLI_CWD"):
                mod.os.environ.pop(key, None)
            # win32/1.4.314, win32/1.4.312, win32/1.4.308, win32/1.4.304, win32/1.4.302 (unqualified Windows builds) and
            # win32/1.4.288 must hold fail-closed until a separate Windows qualification.
            for bad_win_ver in (
                "1.4.314",
                "1.4.312",
                "1.4.308",
                "1.4.304",
                "1.4.302",
                "1.4.297",
                "1.4.288",
            ):
                win_responses["version"] = bad_win_ver
                win_responses["status"]["result"]["runtime"]["appVersion"] = bad_win_ver
                self.assertEqual(
                    mod.choose(choose_args, copy.deepcopy(policy)),
                    {"decision": "hold", "reason": "host"},
                )
            # win32/1.4.295 admits cleanly on choose.
            win_responses["version"] = "1.4.295"
            win_responses["status"]["result"]["runtime"]["appVersion"] = "1.4.295"
            admitted = mod.choose(choose_args, copy.deepcopy(policy))
            self.assertEqual(
                admitted,
                {
                    "decision": "admit",
                    "provider": self.scope["provider"],
                    "model": self.scope["model"],
                    "effort": self.scope["effort"],
                },
            )

    def test_antigravity_native_chat_route_without_optional_hint(self):
        self.set_provider("antigravity")
        del self.state["chatGoogleSignInInUse"]
        self.decision("admit")
        for key, value in (
            ("chatGoogleSignInInUse", "orca"),
            ("chatGoogleSignInInUse", None),
            ("chatAgySignedOut", True),
            ("agyAdcAuth", True),
            ("chatKeyOnAgy", True),
        ):
            with self.subTest(conflict=key, value=value):
                self.state[key] = value
                self.decision("evidence")
                del self.state[key]
        self.state["chatUsesAgy"] = False
        self.decision("evidence")
        del self.state["chatUsesAgy"]
        self.decision("evidence")
        self.state["chatUsesAgy"] = True
        current = self.state["currentAccount"]
        for key, value in (
            ("identityKnown", False),
            ("unread", True),
            ("subject", "other-subject"),
        ):
            with self.subTest(identity=key):
                original = current.copy()
                current[key] = value
                self.decision("evidence")
                current.clear()
                current.update(original)
        self.state["activeAccountId"] = "sample-b"
        self.decision("shared-login")
        self.state["activeAccountId"] = self.state["selectedAccountId"]
        self.profile["entitled"] = False
        self.decision("evidence")

    def test_antigravity_unused_epoch_requires_applicable_measured_bucket(self):
        self.set_provider("antigravity")
        buckets = self.meter["buckets"]
        for bucket, policy in zip(buckets, self.profile["buckets"], strict=True):
            bucket["group"] = policy["group"] = "Claude and GPT"
            bucket["name"] = policy["name"] = bucket["name"].replace("Gemini", "Claude and GPT")
        self.scope["model"] = self.grant["scope"]["model"] = "fixture-claude"
        self.catalog["models"][0]["id"] = self.scope["model"]
        self.attest_listing()
        weekly = buckets[1]
        for unused_reset in (None, 0):
            with self.subTest(unused_reset=unused_reset):
                weekly.update(usedPercent=0, resetsAt=unused_reset)
                buckets[0].update(usedPercent=0, resetsAt=unused_reset)
                self.grant["requiredPercent"] = 100
                self.decision("admit")  # Both enabled, authorized pools are genuinely unused.
        policy = self.profile["buckets"].pop()
        self.decision("evidence")
        self.profile["buckets"].append(policy)
        buckets[0].update(usedPercent=8, resetsAt=self.now + 3600000)
        for unused_reset in (None, 0):
            with self.subTest(unused_reset=unused_reset):
                weekly.update(usedPercent=0, resetsAt=unused_reset)
                self.grant["requiredPercent"] = 92
                self.decision("admit")  # Both windows apply; five-hour has 92% remaining.
        self.grant["requiredPercent"] = 93
        self.decision("allocation")
        self.grant["requiredPercent"] = 25
        self.profile["allocationRemainingPercent"] = 24
        self.decision("allocation")
        self.profile["allocationRemainingPercent"] = 100
        for reset in (False, 0.0, "0", self.now - 1):
            with self.subTest(reset=repr(reset)):
                weekly["resetsAt"] = reset
                self.decision("evidence")
        for unused_reset in (None, 0):
            with self.subTest(disabled_reset=unused_reset):
                weekly.update(resetsAt=unused_reset, disabled=True)
                self.decision("evidence")
        del weekly["disabled"]
        del weekly["resetsAt"]
        self.decision("evidence")
        for unused_reset in (None, 0):
            with self.subTest(used_reset=unused_reset):
                weekly.update(resetsAt=unused_reset, usedPercent=1)
                self.decision("evidence")
        weekly["resetsAt"] = self.now + 3600000
        self.decision("admit")
        weekly["usedPercent"] = 100
        self.decision("no-eligible-alternate")
        weekly.update(resetsAt=0, usedPercent=0)
        buckets.pop()
        self.decision("evidence")  # Orca omits disabled buckets from the projection.
        buckets.append(weekly)
        self.meter["usageMetadata"]["account"]["id"] = "sample-b"
        self.decision("evidence")
        self.meter["usageMetadata"]["account"]["id"] = "sample-a"
        self.meter["updatedAt"] = self.now - 600000
        self.decision("evidence")
        self.meter["updatedAt"] = self.now
        self.limits["antigravityAccounts"][0]["rateLimits"] = None
        self.decision("evidence")
        # General plan windows still require a future reset, even with zero usage.
        for non_agy_provider in ("codex", "claude"):
            for bad_reset in (0, None, False):
                with self.subTest(provider=non_agy_provider, bad_reset=bad_reset):
                    self.set_provider(non_agy_provider)
                    self.meter["weekly"].update(usedPercent=0, resetsAt=bad_reset)
                    self.decision("evidence")

    def test_observed_codex_weekly_and_independent_session_only_candidates(self):
        # At 04:33 UTC .288 had an attributed 86% weekly reading, two saved alternatives
        # with positive session readings and a separate system-default row.
        self.assertEqual(len(self.inactive), 3)
        self.grant["requiredPercent"] = 86
        self.decision("admit")
        self.grant["requiredPercent"] = 87
        self.decision("allocation")
        self.meter["weekly"]["usedPercent"] = 86
        self.grant["requiredPercent"] = 20
        self.decision("no-eligible-alternate")
        candidate = self.grant["profiles"]["sample-b"]
        candidate["windows"]["weekly"] = (
            False  # independent session-only allocation for this candidate
        )
        self.decision("owner-selection-required")
        candidate["entitled"] = False
        self.decision("no-eligible-alternate")
        candidate["entitled"] = True
        self.inactive[0]["rateLimits"]["usageMetadata"]["readingAccount"]["accountId"] = "sample-c"
        self.decision("no-eligible-alternate")
        del self.grant["profiles"]["sample-b"]
        self.decision("no-eligible-alternate")
        second = self.grant["profiles"]["sample-c"]
        second["windows"]["weekly"] = False
        second["allocationRemainingPercent"] = 19
        self.decision("no-eligible-alternate")
        second["allocationRemainingPercent"] = 20
        self.decision("owner-selection-required")
        del self.grant["profiles"]["sample-c"]
        self.decision("no-eligible-alternate")
        self.meter["weekly"] = self.window(98, 10080)
        self.decision("admit")

    def test_observed_claude_four_stale_alternates_and_fallback(self):
        # At 04:33 UTC .288 all four saved Claude alternates and the fallback had stale-token.
        self.set_provider("claude")
        self.assertEqual(len(self.inactive), 5)
        self.meter["weekly"] = self.window(0, 10080)
        self.decision("no-eligible-alternate")
        self.meter["weekly"] = self.window(
            86, 10080
        )  # Synthetic fresh reset for the model-window control.
        self.decision("admit")
        self.meter["fableWeekly"]["usedPercent"] = 89
        self.decision("no-eligible-alternate")
        other = self.inactive[0]["rateLimits"]
        other.update(status="ok", error=None)
        self.decision("no-eligible-alternate")  # retained stale-token classification
        other["usageMetadata"].pop("failureKind")
        self.decision("owner-selection-required")
        self.inactive[0]["updatedAt"] = self.now - 600000
        self.decision("no-eligible-alternate")
        self.meter["fableWeekly"]["usedPercent"] = 10
        # A catalog alias resolving to Fable still spends the Fable window.
        self.catalog["models"][0]["id"] = self.scope["model"] = self.grant["scope"]["model"] = (
            "alias"
        )
        self.catalog["models"][0]["resolvedModel"] = self.grant["resolvedModel"] = (
            "claude-fable-5-2"
        )
        self.attest_listing()
        self.profile["windows"]["fableWeekly"] = False
        self.decision("evidence")
        self.profile["windows"]["fableWeekly"] = True
        self.decision("admit")
        del self.catalog["models"][0]["resolvedModel"]
        self.decision("model")
        self.catalog["models"][0]["resolvedModel"] = self.grant["resolvedModel"]
        self.grant["runningSessions"] = "restart"
        self.decision("authorization")

    def test_threshold_freshness_allocation_and_scope(self):
        for left, expected in ((14.99, "no-eligible-alternate"), (15, "admit"), (15.01, "admit")):
            with self.subTest(left=left):
                self.meter["weekly"]["usedPercent"] = 100 - left
                self.decision(expected)
        self.meter["weekly"]["resetsAt"] = self.now - 1
        self.decision("evidence")
        self.meter["weekly"] = self.window(86, 10080)
        self.meter["updatedAt"] = self.now - 600000
        self.decision("evidence")
        self.meter["updatedAt"] = self.now
        self.decision("authorization", {"model": "different"})
        self.grant["complexity"] = "complex"
        self.decision("authorization")
        self.grant["scope"]["effort"] = self.scope["effort"] = "high"
        self.decision("admit")
        self.catalog["models"][0]["effortsKnown"] = False
        self.decision("model")
        self.catalog["models"][0].pop("effortsKnown")
        self.grant["profiles"]["sample-a"]["entitled"] = False
        self.decision("evidence")
        self.grant["profiles"]["sample-a"]["entitled"] = True
        self.limits["codexTarget"]["runtime"] = "wsl"
        self.decision("host")
        self.limits["codexTarget"]["runtime"] = "host"
        self.grant["launchSelectionFenced"] = False
        self.decision("authorization")
        self.grant["launchSelectionFenced"] = True
        self.profile["windows"].update(session=False, weekly=False, monthly=True)
        self.meter.update(session=None, weekly=None, monthly=self.window(15, 43200))
        self.decision("admit")
        self.meter["monthly"] = None
        self.decision("evidence")
        self.grant["expiresAt"] = self.now - 1
        self.decision("authorization")

    def test_cooperating_worker_prelaunch_deduplicates_or_holds_before_launcher(self):
        stale_versions = (
            ("1.4.287", "1.4.288", "1.4.297", "1.4.304", "1.4.308", "1.4.312", "1.4.314")
            if WIN32
            else (
                "1.4.287",
                "1.4.288",
                "1.4.295",
                "1.4.297",
                "1.4.304",
                "1.4.305",
                "1.4.306",
                "1.4.307",
                "1.4.308",
                "1.4.309",
                "1.4.310",
                "1.4.311",
                "1.4.312",
                "1.4.313",
                "1.4.315",
            )
        )
        mismatch_app = "1.4.288" if WIN32 else "1.4.304"
        for stale_version in stale_versions:
            with self.subTest(stale_version=stale_version):
                self.responses["version"] = stale_version
                self.responses["status"]["result"]["runtime"]["appVersion"] = stale_version
                self.decision("host")
                self.assertEqual(list(self.claims.iterdir()), [])
                self.assertFalse((self.home / "launches").exists())
        self.responses["version"] = HOST_ORCA_VERSION
        self.responses["status"]["result"]["runtime"]["appVersion"] = mismatch_app
        self.decision("host")
        self.responses["status"]["result"]["runtime"]["appVersion"] = HOST_ORCA_VERSION
        self.decision("host", {"WSL_DISTRO_NAME": "fixture-distro"})
        self.responses["catalog"]["_meta"]["runtimeId"] = "foreign-runtime"
        self.decision("evidence")
        self.assertNotIn("accounts", (self.home / "reads").read_text().splitlines())
        self.responses["catalog"]["_meta"]["runtimeId"] = self.scope["runtime_id"]
        if WIN32:
            # Match the shape of the measured Windows host slot. Entitlement
            # is synthetic here and must be true before the launch can proceed.
            self.profile.update(plan="free", entitled=False)
            self.profile["windows"].update(session=True, weekly=False)
            self.meter.update(planType="free", session=self.window(70, 300), weekly=None)
            self.decision("evidence")
            self.profile["entitled"] = True
            self.meter["usageMetadata"]["attemptedAccount"]["accountId"] = "different"
            self.decision("evidence")
            self.meter["usageMetadata"]["attemptedAccount"]["accountId"] = "sample-a"
            self.responses["accounts"]["result"].pop("rateLimits")
            self.decision("evidence")
            self.responses["accounts"]["result"]["rateLimits"] = self.limits

            shared = self.home / "shared claims"
            shared.mkdir(mode=0o700)
            expose_to_everyone(shared)
            junction = self.home / "claims junction"
            make_junction(junction, self.claims)
            try:
                for path in (shared, junction):
                    self.grant["claimDirectory"] = str(path)
                    self.decision("evidence")
                    self.assertEqual(list(path.iterdir()), [])
            finally:
                junction.rmdir()
                self.grant["claimDirectory"] = str(self.claims)
            self.assertFalse((self.home / "launches").exists())
        recipe = self.prepare()
        with ThreadPoolExecutor(max_workers=2) as pool:
            runs = list(pool.map(self.invoke, (recipe, recipe)))
        self.assertEqual(sorted(p.returncode for p in runs), [0, 3])
        self.assertEqual(
            {p.stdout.strip() for p in runs},
            {'{"decision": "admit"}', '{"decision": "hold", "reason": "already-claimed"}'},
        )
        self.assertEqual((self.home / "launches").read_text().splitlines(), ["worker"])
        self.assertEqual(self.invoke(recipe).returncode, 3)
        self.assertEqual((self.home / "launches").read_text().splitlines(), ["worker"])

    def test_scheduled_bot_command_is_an_exit_gate(self):
        self.grant["scope"]["launch"] = self.scope["launch"] = "bot"
        self.meter["weekly"]["usedPercent"] = 99
        recipe = self.prepare()
        launcher = " && printf 'bot\\n' >> \"$record\""
        record = self.home / "launches"
        self.assertEqual(
            self.invoke(recipe.rstrip() + launcher, {"record": str(record)}).returncode, 3
        )
        self.assertFalse(record.exists())
        self.meter["weekly"]["usedPercent"] = 0
        recipe = self.prepare()
        for expected in (0, 3):
            self.assertEqual(
                self.invoke(recipe.rstrip() + launcher, {"record": str(record)}).returncode,
                expected,
            )
        self.assertEqual(record.read_text().splitlines(), ["bot"])

    def test_fable_plan_and_independently_normalized_windows(self):
        self.set_provider("claude")
        self.profile.update(plan="max-20x", requiredByWindow={"weekly": 12, "fableWeekly": 24})
        # Shared-account observations at 05:21 and 05:35 UTC, never per-worker billing.
        for overall, fable in [(100, 100), (99, 98), (98, 97), (28, 26)]:
            self.meter.update(
                weekly=self.window(overall, 10080), fableWeekly=self.window(fable, 10080)
            )
            self.decision("admit")
        self.meter["fableWeekly"] = self.window(22, 10080)
        self.decision("allocation")
        for overall, fable in [(14, 100), (100, 14)]:
            self.meter.update(
                weekly=self.window(overall, 10080), fableWeekly=self.window(fable, 10080)
            )
            self.decision("no-eligible-alternate")
        self.meter["fableWeekly"] = self.window(100, 10080)
        self.profile["plan"] = "pro"
        self.decision("evidence")
        self.profile["offer"] = {"model": "fable", "included": True, "expiresAt": self.now + 60000}
        self.decision("admit")
        self.profile["offer"]["expiresAt"] = self.now - 1
        self.decision("evidence")
        self.profile.pop("offer")
        self.profile["plan"] = "max-20x"
        self.profile["windows"]["weekly"] = False
        self.meter["weekly"] = None
        self.decision("evidence")
        self.profile["windows"].update(weekly=True, fableWeekly=False)
        self.profile["requiredByWindow"] = {"weekly": 12}
        self.meter.update(weekly=self.window(99, 10080), fableWeekly=self.window(0, 10080))
        self.scope["model"] = self.grant["scope"]["model"] = self.catalog["models"][0]["id"] = (
            "claude-opus-5-5"
        )
        self.scope["effort"] = self.grant["scope"]["effort"] = "high"
        self.attest_listing()
        self.decision("admit")

    def choose(self, packet, **options):
        args = [sys.executable, "-IB", str(CHECK), "choose", *orca_options(self.orca)]
        for opt in ("workload", "workspace", "runtime_id", "launch"):
            args.extend(("--" + opt.replace("_", "-"), self.scope[opt]))
        for k, v in options.items():
            args.extend(("--" + k, *v))
        (self.home / "responses").write_text(json.dumps(self.responses))
        p = subprocess.run(
            args, input=json.dumps(packet), capture_output=True, text=True, env=fixture_env()
        )
        self.assertFalse(p.stderr, p.stderr)
        receipt = json.loads(p.stdout)
        self.assertEqual(p.returncode, 3 if receipt["decision"] == "hold" else 0)
        return receipt

    def test_workload_choice_family_and_exact_worker(self):
        grants = []
        catalogs = {}
        accounts = {"rateLimits": {}}
        for provider, model in [
            ("claude", "claude-opus-5-5"),
            ("codex", "gpt-6.3-astra"),
            ("antigravity", "gemini-4-neon"),
        ]:
            self.set_provider(provider)
            self.grant["scope"]["model"] = self.catalog["models"][0]["id"] = self.scope["model"] = (
                model
            )
            self.grant["scope"]["effort"] = self.scope["effort"] = "high"
            if provider == "claude":
                self.profile["windows"]["fableWeekly"] = False
            elif provider == "codex":
                self.meter["weekly"] = self.window(72, 10080)
            else:
                self.meter["buckets"][0]["usedPercent"] = 10
            self.grant["complexity"] = "complex"
            self.attest_listing()
            grants.append(self.grant)
            catalogs[provider] = self.responses["catalog"]
            accounts[provider] = self.state
            accounts["rateLimits"].update(self.limits)
        self.responses["accounts"]["result"] = accounts
        self.responses["catalogs"] = catalogs
        packet = {
            "purpose": "heavy-general",
            "excludeFamilies": [],
            "claimDirectory": str(self.claims),
            "candidates": grants,
        }

        def new_job():
            self.scope["workload"] += "x"
            for g in grants:
                g["scope"]["workload"] = self.scope["workload"]

        self.assertEqual(self.choose(packet)["model"], "gpt-6.3-astra")
        self.assertEqual(self.choose(packet)["reason"], "already-claimed")
        new_job()
        grants[1]["profiles"]["sample-a"]["entitled"] = False
        self.assertEqual(self.choose(packet)["model"], "gemini-4-neon")
        new_job()
        packet.update(
            purpose="independent-review", authorFamily="anthropic", excludeFamilies=["anthropic"]
        )
        self.assertEqual(self.choose(packet)["provider"], "antigravity")
        new_job()
        grants[2]["scope"]["model"] = catalogs["antigravity"]["result"]["models"][0]["id"] = (
            "claude-opus-5-5"
        )
        self.assertEqual(self.choose(packet)["decision"], "hold")
        grants[2]["catalogReceipt"].update(model="claude-opus-5-5", resolvedModel="claude-opus-5-5")
        packet["excludeFamilies"] = ["openai"]
        self.assertEqual(self.choose(packet)["reason"], "authorization")
        packet["authorFamily"] = "openai"
        self.assertEqual(self.choose(packet)["model"], "claude-opus-5-5")
        new_job()
        self.scope["launch"] = "bot"
        for g in grants:
            g["scope"]["launch"] = "bot"
        self.assertEqual(self.choose(packet)["decision"], "hold")
        self.assertEqual(
            self.choose(packet, configured=["codex", "gpt-6.3-astra", "high"])["decision"], "hold"
        )
        self.assertEqual(
            self.choose(packet, configured=["claude", "claude-opus-5-5", "high"]),
            {"decision": "admit"},
        )

    def test_choice_preflights_every_scope_before_caller_reads_or_launch(self):
        self.prepare()
        doc = (SKILL / "references/dispatch.md").read_text(encoding="utf-8")
        parent = next(
            recipe
            for recipe in re.findall(r"^```sh\n(.*?)^```$", doc, re.M | re.S)
            if "route=$(python3" in recipe and "worker-start --task" in recipe
        )
        policy = {
            "purpose": "heavy-general",
            "claimDirectory": str(self.claims),
            "excludeFamilies": [],
            "candidates": [self.grant],
        }
        # A later malformed candidate must hold even when the first could launch successfully.
        for field, value in (
            ("annotation", "unused"),
            ("orca", None),
            ("configured", []),
            ("effort", None),
            ("workspace", "id:other"),
            ("model", "--invalid"),
        ):
            with self.subTest(field=field):
                bad = copy.deepcopy(self.grant)
                bad["scope"][field] = value
                policy["candidates"] = [self.grant, bad]
                (self.home / "grant").write_text(json.dumps(policy))
                response = self.invoke(parent)
                self.assertEqual(
                    (response.returncode, json.loads(response.stdout)),
                    (3, {"decision": "hold", "reason": "authorization"}),
                )
                self.assertFalse((self.home / "reads").exists())
                self.assertFalse((self.home / "launches").exists())
        policy["candidates"] = [self.grant]
        (self.home / "grant").write_text(json.dumps(policy))
        self.assertEqual(self.invoke(parent).returncode, 0)
        self.assertEqual(
            (self.home / "reads").read_text().splitlines(),
            ["version", "status", "host", "workspace", "catalog", "accounts"] * 2,
        )
        self.assertEqual((self.home / "launches").read_text().splitlines(), ["worker"])

    def test_projected_claude_statusline_and_oauth_window_attribution(self):
        self.set_provider("claude")
        self.grant["scope"]["model"] = self.scope["model"] = self.catalog["models"][0]["id"] = (
            "claude-fable-5-2"
        )
        self.attest_listing()
        policy = {
            "purpose": "model-specific",
            "claimDirectory": str(self.claims),
            "excludeFamilies": [],
            "candidates": [self.grant],
        }
        slot = self.meter["usageMetadata"]["readingAccount"]
        # v1.4.288 getState() exposes this statusline metadata without adding an OAuth attempt.
        self.meter["usageMetadata"] = {
            "source": "live-session",
            "lastSuccessfulSource": "live-session",
            "credentialSource": "scoped-keychain",
            "authProvenance": "synthetic",
            "readingAccount": slot,
        }
        self.meter["fableWeekly"] = self.window(97, 10080)
        self.meter["weekly"] = self.window(98, 10080)
        self.assertEqual(self.choose(policy), {"decision": "hold", "reason": "evidence"})
        self.assertFalse(list(self.claims.iterdir()))
        # A successful OAuth read stamps both slots. Its wire metadata can omit source.
        self.meter["usageMetadata"] = {
            "credentialSource": "scoped-keychain",
            "authProvenance": "synthetic",
            "readingAccount": slot,
            "attemptedAccount": slot.copy(),
        }
        self.assertEqual(self.choose(policy)["decision"], "admit")
        self.scope["workload"] += "-opus"
        self.grant["scope"].update(workload=self.scope["workload"], model="claude-opus-5-5")
        self.catalog["models"][0]["id"] = "claude-opus-5-5"
        self.attest_listing()
        self.profile["windows"]["fableWeekly"] = False
        self.meter["fableWeekly"] = self.window(0, 10080)
        self.assertEqual(self.choose(policy)["model"], "claude-opus-5-5")

    def test_workload_choice_rotation_boundary_through_worker_parent(self):
        self.set_provider("claude")
        self.grant["scope"]["model"] = self.scope["model"] = self.catalog["models"][0]["id"] = (
            "claude-fable-5-2"
        )
        self.grant["scope"]["effort"] = self.scope["effort"] = "high"
        self.attest_listing()
        self.grant["complexity"] = "complex"
        packet = {
            "purpose": "model-specific",
            "claimDirectory": str(self.claims),
            "excludeFamilies": [],
            "candidates": [self.grant],
        }
        meter = self.inactive[0]["rateLimits"]
        meter.update(status="ok", error=None)
        del meter["usageMetadata"]["failureKind"]
        meter["weekly"] = self.window(99, 10080)
        meter["fableWeekly"] = self.window(98, 10080)
        doc = (CHECK.parents[1] / "references/dispatch.md").read_text()
        parent = next(
            code
            for code in re.findall(r"^```sh\n(.*?)^```$", doc, re.M | re.S)
            if "route=$(python3" in code and "worker-start --task" in code
        )
        for left, entitled, wanted in (
            (14.99, True, "owner-selection-required"),
            (14.99, False, "no-eligible-alternate"),
            (15.00, True, "admit"),
            (15.01, True, "admit"),
        ):
            with self.subTest(left=left, alternate_entitled=entitled):
                self.scope["workload"] += "x"
                self.grant["scope"]["workload"] = self.scope["workload"]
                self.grant["profiles"]["sample-b"]["entitled"] = entitled
                self.meter["fableWeekly"] = self.window(left, 10080)
                self.prepare()
                (self.home / "grant").write_text(json.dumps(packet))
                log = self.home / "launches"
                before = log.read_text().splitlines() if log.exists() else []
                proc = self.invoke(parent)
                self.assertFalse(proc.stderr, proc.stderr)
                self.assertEqual(proc.returncode, 0 if wanted == "admit" else 3)
                if wanted != "admit":
                    self.assertEqual(json.loads(proc.stdout)["reason"], wanted)
                after = log.read_text().splitlines() if log.exists() else []
                self.assertEqual(after, before + (["worker"] if wanted == "admit" else []))
                self.assertEqual(self.state["activeAccountIdsByRuntime"]["host"], "sample-a")
                self.assertEqual(self.grant["runningSessions"], "keep")
        self.scope["workload"] += "x"
        self.grant["scope"]["workload"] = self.scope["workload"]
        self.meter["fableWeekly"] = self.window(45, 10080)
        self.profile["allocationRemainingPercent"] = 14
        self.grant["requiredPercent"] = 15
        self.assertEqual(self.choose(packet)["reason"], "allocation")
        self.grant["runningSessions"] = "restart"
        self.assertEqual(self.choose(packet)["reason"], "authorization")
        # The same low-quota Task goes through a raw worker-start with no native admission hook.
        self.meter["fableWeekly"] = self.window(0, 10080)
        self.scope["workload"] += "x"
        self.prepare()
        raw = [*orca_command(self.orca), *json.loads((self.home / "worker-args").read_text())]
        subprocess.run(raw, check=True, capture_output=True)
        self.assertEqual((self.home / "launches").read_text().splitlines(), ["worker"] * 3)

    def test_folder_workspace_selector_validation(self):
        reads = self.home / "reads"
        # Empty folder: selector fails authorization before workspace, catalog, or account reads.
        self.scope["workspace"] = self.grant["scope"]["workspace"] = "folder:   "
        self.decision("authorization")
        self.assertEqual(
            reads.read_text(encoding="utf-8").splitlines(), ["version", "status", "host"]
        )

        # folder: selector mismatches a bare worktree.id that does not match literally.
        folder_sel = "folder:/fixture/workspace/repo"
        self.scope["workspace"] = self.grant["scope"]["workspace"] = folder_sel
        self.responses["workspace"]["result"]["worktree"] = {
            "hostId": "local",
            "id": "fixture-worktree",
        }
        self.decision("workspace")

        # Matching local worktree.id admits cleanly; non-local hostId holds workspace.
        self.responses["workspace"]["result"]["worktree"] = {
            "hostId": "local",
            "id": folder_sel,
        }
        self.decision("admit")
        self.responses["workspace"]["result"]["worktree"] = {
            "hostId": "remote-peer",
            "id": folder_sel,
        }
        self.decision("workspace")

    def test_usage_reader_attribution_and_retry_controls(self):
        # Codex/Claude reading attribution, slot runtime/distro, retryAtMs, and failure flags.
        for provider in ("codex", "claude"):
            with self.subTest(provider=provider):
                self.set_provider(provider)
                self.decision("admit")
                meta = self.meter["usageMetadata"]
                saved_attempted = copy.deepcopy(meta["attemptedAccount"])
                meta["attemptedAccount"]["accountId"] = "sample-b"
                self.decision("evidence")
                meta["attemptedAccount"] = saved_attempted

                meta["readingAccount"]["runtime"] = "wsl"
                self.decision("evidence")
                meta["readingAccount"]["runtime"] = "host"
                meta["readingAccount"]["wslDistro"] = "Ubuntu"
                self.decision("evidence")
                meta["readingAccount"]["wslDistro"] = None

                for bad_retry in (self.now + 60_000, True, "later"):
                    meta["retryAtMs"] = bad_retry
                    self.decision("evidence")
                meta["retryAtMs"] = self.now - 1
                self.decision("admit")
                del meta["retryAtMs"]

                for flag in ("authFailureAccount", "unverifiableOwner", "ownerNotSetUp"):
                    meta[flag] = "fixture-flag"
                    self.decision("evidence")
                    del meta[flag]

        # Antigravity attemptedAccount mismatch holds, and min(cached, live) constrains admission.
        self.set_provider("antigravity")
        self.decision("admit")
        self.meter["usageMetadata"]["attemptedAccount"] = {
            "accountId": "sample-b",
            "runtime": "host",
            "wslDistro": None,
        }
        self.decision("evidence")
        del self.meter["usageMetadata"]["attemptedAccount"]
        cached_buckets = self.limits["antigravityAccounts"][0]["rateLimits"]["buckets"]
        live_buckets = self.meter["buckets"]
        live_buckets[1]["usedPercent"] = 10
        cached_buckets[1]["usedPercent"] = 86  # 14% left in cached row < 15% rotation floor
        self.decision("no-eligible-alternate")
        cached_buckets[1]["usedPercent"] = 10
        self.decision("admit")

    def test_unused_pool_null_reset_on_inactive_alternate_and_non_agy(self):
        # Antigravity inactive alternate with fresh unused pool (usedPercent=0, resetsAt=None).
        self.set_provider("antigravity")
        self.meter["buckets"][1]["usedPercent"] = 90
        self.limits["antigravityAccounts"][0]["rateLimits"]["buckets"][1]["usedPercent"] = 90
        alt_meter = copy.deepcopy(self.meter)
        alt_meter.pop("usageMetadata", None)
        for bucket in alt_meter["buckets"]:
            bucket["usedPercent"] = 0
            bucket["resetsAt"] = None
        self.limits["antigravityAccounts"][1]["rateLimits"] = alt_meter
        self.decision("owner-selection-required")

        # Non-zero usage or disabled bucket with resetsAt=None disqualifies the alternate.
        alt_meter["buckets"][1]["usedPercent"] = 1
        self.decision("no-eligible-alternate")
        alt_meter["buckets"][1]["usedPercent"] = 0
        alt_meter["buckets"][1]["disabled"] = True
        self.decision("no-eligible-alternate")

        # Non-Antigravity alternates still require a future reset even when usedPercent=0.
        for provider in ("codex", "claude"):
            with self.subTest(provider=provider):
                self.set_provider(provider)
                self.meter["weekly"] = self.window(10, 10080)
                alt = self.inactive[0]["rateLimits"]
                alt.update(status="ok", error=None)
                alt["usageMetadata"].pop("failureKind", None)
                alt["weekly"] = {
                    "usedPercent": 0,
                    "windowMinutes": 10080,
                    "resetsAt": None,
                    "resetDescription": None,
                }
                if provider == "claude":
                    alt["fableWeekly"] = self.window(90, 10080)
                self.decision("no-eligible-alternate")

    def test_invalid_claim_directory_and_posix_owner_mode_checks(self):
        import importlib.util
        from types import SimpleNamespace

        # Relative and non-string claimDirectory values hold claim with zero claims written.
        self.grant["claimDirectory"] = "relative/claims"
        self.decision("claim")
        self.assertEqual(list(self.claims.iterdir()), [])
        self.grant["claimDirectory"] = 123
        self.decision("claim")
        self.assertEqual(list(self.claims.iterdir()), [])

        # Missing path, regular file, and symlink claimDirectory hold evidence fail-closed.
        missing_dir = self.home / "missing-claims"
        self.grant["claimDirectory"] = str(missing_dir)
        self.decision("evidence")
        file_target = self.home / "claim-file"
        file_target.write_text("not-a-dir", encoding="utf-8")
        self.grant["claimDirectory"] = str(file_target)
        self.decision("evidence")
        if not WIN32:
            link_target = self.home / "claim-link"
            link_target.symlink_to(self.claims)
            self.grant["claimDirectory"] = str(link_target)
            self.decision("evidence")

            # Group/world-accessible modes on POSIX hold claim; 0o700 admits.
            self.grant["claimDirectory"] = str(self.claims)
            for bad_mode in (0o755, 0o770):
                self.claims.chmod(bad_mode)
                self.decision("claim")
                self.assertEqual(list(self.claims.iterdir()), [])
            self.claims.chmod(0o700)
            self.decision("admit")

            # Direct POSIX owner check via mocked st_uid != geteuid() without plugin bytecode.
            spec = importlib.util.spec_from_file_location("dispatch_route_posix_check", CHECK)
            assert spec is not None and spec.loader is not None
            mod = importlib.util.module_from_spec(spec)
            with patch.object(sys, "dont_write_bytecode", True):
                spec.loader.exec_module(mod)
            wrong_owner = SimpleNamespace(st_uid=os.geteuid() + 1, st_mode=0o40700)
            with patch.object(mod.os, "fstat", return_value=wrong_owner):
                self.assertFalse(mod.claim_posix(str(self.claims), "owner-mismatch-key"))
            self.assertEqual(list(self.claims.iterdir()), [])

    def test_alternate_window_fit_required_by_window_and_choose_precedence(self):
        self.set_provider("claude")
        self.grant["scope"]["model"] = self.scope["model"] = self.catalog["models"][0]["id"] = (
            "claude-fable-5-2"
        )
        self.attest_listing()
        self.grant["requiredPercent"] = 15
        self.meter["fableWeekly"] = self.window(10, 10080)
        alt_meter = self.inactive[0]["rateLimits"]
        alt_meter.update(status="ok", error=None)
        alt_meter["usageMetadata"].pop("failureKind", None)
        alt_meter["weekly"] = self.window(80, 10080)
        alt_meter["fableWeekly"] = self.window(20, 10080)
        self.grant["profiles"]["sample-b"]["requiredByWindow"] = {"weekly": 12, "fableWeekly": 24}
        # Alternate has 20% headroom (>= 15%) but misses its own 24% fableWeekly requirement.
        self.decision("no-eligible-alternate")

        # Meeting requiredByWindow promotes the alternate to owner-selection-required.
        alt_meter["fableWeekly"] = self.window(24, 10080)
        self.decision("owner-selection-required")

        # In choose, owner-selection-required on candidate 1 is preserved even when candidate 2
        # holds with no-eligible-alternate, and zero claims are created.
        cand1 = copy.deepcopy(self.grant)
        cand2 = copy.deepcopy(self.grant)
        cand2["profiles"]["sample-b"]["requiredByWindow"] = {"weekly": 12, "fableWeekly": 40}
        policy = {
            "purpose": "model-specific",
            "claimDirectory": str(self.claims),
            "excludeFamilies": [],
            "candidates": [cand1, cand2],
        }
        chosen = self.choose(policy)
        self.assertEqual(chosen, {"decision": "hold", "reason": "owner-selection-required"})
        self.assertEqual(list(self.claims.iterdir()), [])

    def test_scrubbed_process_environment_across_native_capacity_and_choose(self):
        env_log = self.home / "child-env.jsonl"
        env_orca = self.home / "env-orca"
        write_orca(
            env_orca,
            f"#!{sys.executable}\n"
            "import json, os, pathlib, sys\n"
            "root = pathlib.Path(__file__).parent\n"
            "args = sys.argv[1:]\n"
            "seen = {\n"
            "    'argv': args,\n"
            "    'ORCA_ENVIRONMENT': os.environ.get('ORCA_ENVIRONMENT'),\n"
            "    'ORCA_PAIRING_CODE': os.environ.get('ORCA_PAIRING_CODE'),\n"
            "    'ORCA_REMOTE_PAIRING': os.environ.get('ORCA_REMOTE_PAIRING'),\n"
            "    'SAFE_FIXTURE_VAR': os.environ.get('SAFE_FIXTURE_VAR'),\n"
            "}\n"
            "with (root / 'child-env.jsonl').open('a', encoding='utf-8') as out:\n"
            "    out.write(json.dumps(seen) + '\\n')\n"
            "state = json.loads((root / 'responses').read_text(encoding='utf-8'))\n"
            "if args == ['--version']: print(state['version'])\n"
            "elif args == ['status', '--environment', 'local', '--json']: print(json.dumps(state['status']))\n"
            "elif args == ['host', 'name', '--environment', 'local', '--json']: print(json.dumps(state['host']))\n"
            "elif args[:2] == ['worktree', 'show']: print(json.dumps(state['workspace']))\n"
            "elif args[:2] == ['agent', 'models']: print(json.dumps(state['catalog']))\n"
            "elif args == ['account', 'list', '--json']: print(json.dumps(state['accounts']))\n"
            "elif args[:3] == ['account', 'list', '--agent']: print(json.dumps(state['native_accounts']))\n"
            "else: sys.exit(9)\n",
        )
        self.responses["native_accounts"] = {
            "ok": True,
            "_meta": {"runtimeId": self.scope["runtime_id"]},
            "result": self.state,
        }
        (self.home / "responses").write_text(json.dumps(self.responses), encoding="utf-8")
        tainted_env = {
            **fixture_env(),
            "ORCA_ENVIRONMENT": "remote-untrusted",
            "ORCA_PAIRING_CODE": "fixture-env-scrub-check",
            "ORCA_REMOTE_PAIRING": "1",
            "SAFE_FIXTURE_VAR": "kept",
        }
        # 1. native mode (on macOS/non-Windows host where MAC_ORCA_VERSION applies)
        if not WIN32:
            native_proc = subprocess.run(
                [
                    sys.executable,
                    "-IB",
                    str(CHECK),
                    "native",
                    *orca_options(env_orca),
                    "--runtime-id",
                    self.scope["runtime_id"],
                    "--provider",
                    "codex",
                    "--allowed",
                    "sample-a",
                ],
                env=tainted_env,
                text=True,
                capture_output=True,
            )
            self.assertEqual(native_proc.returncode, 0, native_proc.stderr)
            self.assertEqual(json.loads(native_proc.stdout)["decision"], "selected")

        # 2. capacity mode
        cap_proc = subprocess.run(
            [
                sys.executable,
                "-IB",
                str(CHECK),
                "capacity",
                *orca_options(env_orca),
                "--runtime-id",
                self.scope["runtime_id"],
                "--launch",
                self.scope["launch"],
                "--workload",
                "task_env_cap",
                "--provider",
                self.scope["provider"],
                "--workspace",
                self.scope["workspace"],
                "--model",
                self.scope["model"],
                "--effort",
                self.scope["effort"],
            ],
            input=json.dumps({**self.grant, "scope": {**self.scope, "workload": "task_env_cap"}}),
            env=tainted_env,
            text=True,
            capture_output=True,
        )
        self.assertEqual(cap_proc.returncode, 0, cap_proc.stderr)
        self.assertEqual(json.loads(cap_proc.stdout), {"decision": "admit"})

        # 3. choose mode
        choose_grant = {**self.grant, "scope": {**self.scope, "workload": "task_env_choose"}}
        choose_policy = {
            "purpose": "model-specific",
            "claimDirectory": str(self.claims),
            "excludeFamilies": [],
            "candidates": [choose_grant],
        }
        choose_proc = subprocess.run(
            [
                sys.executable,
                "-IB",
                str(CHECK),
                "choose",
                *orca_options(env_orca),
                "--runtime-id",
                self.scope["runtime_id"],
                "--workspace",
                self.scope["workspace"],
                "--workload",
                "task_env_choose",
                "--launch",
                self.scope["launch"],
            ],
            input=json.dumps(choose_policy),
            env=tainted_env,
            text=True,
            capture_output=True,
        )
        self.assertEqual(choose_proc.returncode, 0, choose_proc.stderr)
        self.assertEqual(json.loads(choose_proc.stdout)["decision"], "admit")

        records = [json.loads(line) for line in env_log.read_text(encoding="utf-8").splitlines()]
        self.assertGreaterEqual(len(records), 10)
        for rec in records:
            self.assertIsNone(rec["ORCA_ENVIRONMENT"], rec)
            self.assertIsNone(rec["ORCA_PAIRING_CODE"], rec)
            self.assertIsNone(rec["ORCA_REMOTE_PAIRING"], rec)
            self.assertEqual(rec["SAFE_FIXTURE_VAR"], "kept", rec)

    def test_non_ok_sign_out_reading_fail_closed_on_inactive_alternate_and_agy_cached(self):
        """Hold Orca non-ok sign-out readings (carrying usageMetadata.signedOutAt) via status/error.

        dispatch_route.py holds fail-closed on non-ok status/error rather than inspecting
        usageMetadata.signedOutAt alone, covering Orca sign-out readings on active and inactive
        accounts with zero claims created.
        """
        # Non-ok sign-out reading (carrying signedOutAt) on inactive alternate cannot be promoted
        # on Codex or Claude.
        for provider in ("codex", "claude"):
            with self.subTest(provider=provider):
                self.set_provider(provider)
                self.meter["weekly"] = self.window(10, 10080)
                alt = self.inactive[0]["rateLimits"]
                alt.update(status="ok", error=None, weekly=self.window(90, 10080))
                alt["usageMetadata"].pop("failureKind", None)
                if provider == "claude":
                    alt["fableWeekly"] = self.window(90, 10080)
                self.decision("owner-selection-required")
                alt.update(status="unavailable", error="Not signed in")
                alt["usageMetadata"]["signedOutAt"] = self.now - 5000
                self.decision("no-eligible-alternate")
                self.assertEqual(list(self.claims.iterdir()), [])

        # Antigravity non-ok sign-out cached row (carrying signedOutAt) holds no-eligible-alternate
        # on inactive accounts and evidence on the active account even if the live row looks ok.
        self.set_provider("antigravity")
        self.meter["buckets"][1]["usedPercent"] = 90
        self.limits["antigravityAccounts"][0]["rateLimits"]["buckets"][1]["usedPercent"] = 90
        alt_cached = copy.deepcopy(self.meter)
        alt_cached["buckets"][1]["usedPercent"] = 10
        alt_cached.update(
            status="unavailable",
            error="Not signed in",
            usageMetadata={"account": {"id": "sample-b", "email": None}, "signedOutAt": self.now},
        )
        self.limits["antigravityAccounts"][1]["rateLimits"] = alt_cached
        self.decision("no-eligible-alternate")

        self.meter["buckets"][1]["usedPercent"] = 10
        self.limits["antigravityAccounts"][0]["rateLimits"].update(
            status="unavailable",
            error="Not signed in",
            usageMetadata={"account": {"id": "sample-a", "email": None}, "signedOutAt": self.now},
        )
        self.decision("evidence")
        self.assertEqual(list(self.claims.iterdir()), [])

    def test_stale_probe_catalog_vs_fresh_usage_meter_fail_closed(self):
        thirty_min_ms = 30 * 60 * 1000
        reads = self.home / "reads"

        # 1. origin="probe" catalog >30m old (within upstream 24h probe TTL) + fresh meter -> stale
        # before reading account list.
        self.grant["maxAgeMs"] = thirty_min_ms
        self.catalog["origin"] = "probe"
        self.catalog["fetchedAt"] = self.now - (thirty_min_ms + 1)
        self.meter["updatedAt"] = self.now
        self.decision("stale")
        self.assertNotIn("accounts", reads.read_text(encoding="utf-8").splitlines())
        self.assertEqual(list(self.claims.iterdir()), [])

        # 2. Grant maxAgeMs > 30m ceiling fails authorization before workspace/catalog/account reads.
        reads.unlink()
        self.grant["maxAgeMs"] = thirty_min_ms + 1
        self.decision("authorization")
        self.assertEqual(
            reads.read_text(encoding="utf-8").splitlines(), ["version", "status", "host"]
        )

        # 3. Fresh origin="probe" catalog + stale meter (>30m) holds evidence.
        self.grant["maxAgeMs"] = thirty_min_ms
        self.catalog["fetchedAt"] = self.now
        self.meter["updatedAt"] = self.now - (thirty_min_ms + 1)
        self.decision("evidence")

        # 4. origin="fallback" catalog holds model before reading account list even when fresh.
        reads.unlink()
        self.meter["updatedAt"] = self.now
        self.catalog["origin"] = "fallback"
        self.decision("model")
        self.assertNotIn("accounts", reads.read_text(encoding="utf-8").splitlines())

    def _run_capacity_raw(self, *extra_args: str) -> tuple[int, dict]:
        (self.home / "responses").write_text(json.dumps(self.responses), encoding="utf-8")
        args = [sys.executable, "-IB", str(CHECK), "capacity", *orca_options(self.orca)]
        for opt in ("provider", "runtime_id", "launch", "workload", "workspace", "model", "effort"):
            args.extend(("--" + opt.replace("_", "-"), self.scope[opt]))
        args.extend(extra_args)
        proc = subprocess.run(
            args, input=json.dumps(self.grant), capture_output=True, text=True, env=fixture_env()
        )
        self.assertFalse(proc.stderr, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 0 if data.get("decision") == "admit" else 3)
        if data.get("decision") == "admit":
            for path in self.claims.iterdir():
                if WIN32:
                    path.unlink()
                else:
                    path.rmdir()
        return proc.returncode, data

    def test_wave43_active_read_error_scans_standbys_and_preserves_integrity_holds(self):
        self.set_provider("claude")
        self.grant["scope"]["model"] = self.scope["model"] = self.catalog["models"][0]["id"] = (
            "claude-opus-5-5"
        )
        self.grant["scope"]["effort"] = self.scope["effort"] = "high"
        self.profile["windows"]["fableWeekly"] = False
        self.grant["profiles"]["sample-b"]["windows"]["fableWeekly"] = False
        self.attest_listing()
        # Make standby sample-b healthy while active sample-a fails telemetry.
        alt = self.inactive[0]["rateLimits"]
        alt.update(status="ok", error=None, weekly=self.window(85, 10080))
        alt["usageMetadata"].pop("failureKind", None)

        # 1. Active stale-token error: legacy mode scans standby -> owner-selection-required;
        # --recommend-standby surfaces named recommended_account + exact switch_command (rc=3, 0 claims).
        self.meter.update(status="error", error="stale token")
        self.meter["usageMetadata"]["failureKind"] = "stale-token"
        self.decision("owner-selection-required")
        rc, rec = self._run_capacity_raw("--recommend-standby")
        self.assertEqual(rc, 3)
        self.assertEqual(rec["reason"], "owner-selection-required")
        self.assertEqual(rec["recommended_account"], "sample-b")
        self.assertEqual(
            rec["switch_command"],
            [
                *orca_command(self.orca),
                "account",
                "select",
                "--agent",
                "claude",
                "--account",
                "sample-b",
                "--json",
            ],
        )
        self.assertEqual(rec["active_read_error"], "active-read-error")
        self.assertEqual(list(self.claims.iterdir()), [])

        # 2. Active stale updatedAt, elapsed resetsAt, needsSignIn, and missing reading fail over cleanly.
        self.meter.update(status="ok", error=None)
        self.meter["usageMetadata"].pop("failureKind", None)
        self.meter["updatedAt"] = self.now - 600000
        _, rec_stale = self._run_capacity_raw("--recommend-standby")
        self.assertEqual(rec_stale["recommended_account"], "sample-b")
        self.assertEqual(rec_stale["active_read_error"], "stale-reading")

        self.meter["updatedAt"] = self.now
        self.meter["weekly"]["resetsAt"] = self.now - 1
        _, rec_win = self._run_capacity_raw("--recommend-standby")
        self.assertEqual(rec_win["recommended_account"], "sample-b")
        self.assertEqual(rec_win["active_read_error"], "window-expired")

        self.meter["weekly"] = self.window(80, 10080)
        self.state["accounts"][0]["needsSignIn"] = True
        _, rec_sign = self._run_capacity_raw("--recommend-standby")
        self.assertEqual(rec_sign["recommended_account"], "sample-b")
        self.assertEqual(rec_sign["active_read_error"], "active-needs-signin")
        self.state["accounts"][0].pop("needsSignIn")

        saved_meter = self.limits["claude"]
        self.limits["claude"] = None
        _, rec_none = self._run_capacity_raw("--recommend-standby")
        self.assertEqual(rec_none["recommended_account"], "sample-b")
        self.assertEqual(rec_none["active_read_error"], "active-reading-unavailable")
        self.limits["claude"] = saved_meter

        # 3. Adversarial integrity controls: spoofing/billing/ownership/corrupt-window/bad-grant
        # MUST fail closed immediately with evidence even when a healthy standby exists!
        integrity_cases = [
            (
                "attribution",
                lambda m, p: m["usageMetadata"]["readingAccount"].update(accountId="sample-b"),
            ),
            ("provider_spoof", lambda m, p: m.update(provider="codex")),
            ("api_key_billing", lambda m, p: m["usageMetadata"].update(apiKeyBilling=True)),
            ("unverifiable_owner", lambda m, p: m["usageMetadata"].update(unverifiableOwner=True)),
            ("corrupt_used_percent", lambda m, p: m["weekly"].update(usedPercent=150)),
            ("corrupt_retry_at", lambda m, p: m["usageMetadata"].update(retryAtMs="soon")),
            ("corrupt_allocation", lambda m, p: p.update(allocationRemainingPercent=-5)),
        ]
        for label, mutate in integrity_cases:
            with self.subTest(integrity_case=label):
                snap_meter = copy.deepcopy(self.meter)
                snap_prof = copy.deepcopy(self.profile)
                try:
                    mutate(self.meter, self.profile)
                    _, rec_int = self._run_capacity_raw("--recommend-standby")
                    self.assertEqual(rec_int, {"decision": "hold", "reason": "evidence"})
                finally:
                    self.meter.clear()
                    self.meter.update(snap_meter)
                    self.profile.clear()
                    self.profile.update(snap_prof)

    def test_wave43_deterministic_standby_ranking_switch_command_and_choose_preservation(self):
        # Codex: active sample-a exhausted (5% left), two healthy standbys sample-b (later reset, 90% left)
        # and sample-c (earlier reset, 70% left). Earliest future reset wins deterministically.
        self.meter["weekly"] = self.window(5, 10080)
        self.grant["profiles"]["sample-b"]["windows"]["weekly"] = False
        self.grant["profiles"]["sample-c"]["windows"]["weekly"] = False
        self.grant["profiles"]["sample-c"]["allocationRemainingPercent"] = 70
        self.inactive[0]["rateLimits"]["session"] = {
            "usedPercent": 10,
            "windowMinutes": 300,
            "resetsAt": self.now + 7200_000,
            "resetDescription": None,
        }
        self.inactive[1]["rateLimits"]["session"] = {
            "usedPercent": 30,
            "windowMinutes": 300,
            "resetsAt": self.now + 1800_000,
            "resetDescription": None,
        }
        # Inject unsafe option-looking / email / system keys into profiles: must never be recommended.
        self.grant["profiles"]["-evil"] = copy.deepcopy(self.grant["profiles"]["sample-c"])
        self.grant["profiles"]["user@example.invalid"] = copy.deepcopy(
            self.grant["profiles"]["sample-c"]
        )
        self.grant["recommendStandby"] = True
        rc, rec = self._run_capacity_raw()
        self.assertEqual(rc, 3)
        self.assertEqual(rec["reason"], "owner-selection-required")
        self.assertEqual(rec["recommended_account"], "sample-c")
        self.assertEqual(rec["recommended_headroom_percent"], 70.0)
        self.assertEqual(
            rec["switch_command"],
            [
                *orca_command(self.orca),
                "account",
                "select",
                "--agent",
                "codex",
                "--account",
                "sample-c",
                "--json",
            ],
        )

        # Equal reset tie-break -> higher headroom wins (sample-b 90% > sample-c 70%).
        self.inactive[0]["rateLimits"]["session"]["resetsAt"] = self.now + 1800_000
        _, rec_tie = self._run_capacity_raw()
        self.assertEqual(rec_tie["recommended_account"], "sample-b")
        self.assertEqual(rec_tie["recommended_headroom_percent"], 90.0)

        # In choose, owner-selection-required + recommended_account is preserved over a later hold.
        cand2 = copy.deepcopy(self.grant)
        cand2["profiles"]["sample-b"]["entitled"] = False
        cand2["profiles"]["sample-c"]["entitled"] = False
        policy = {
            "purpose": "model-specific",
            "claimDirectory": str(self.claims),
            "excludeFamilies": [],
            "candidates": [self.grant, cand2],
        }
        chosen = self.choose(policy)
        self.assertEqual(chosen["reason"], "owner-selection-required")
        self.assertEqual(chosen["recommended_account"], "sample-b")
        self.assertEqual(
            chosen["switch_command"],
            [
                *orca_command(self.orca),
                "account",
                "select",
                "--agent",
                "codex",
                "--account",
                "sample-b",
                "--json",
            ],
        )

    def test_wave43_decoupled_fable_50_cap_and_opus_55_independence(self):
        self.set_provider("claude")
        self.grant["scope"]["model"] = self.scope["model"] = self.catalog["models"][0]["id"] = (
            "claude-fable-5-2"
        )
        self.attest_listing()
        self.grant["fableMaxUsedPercent"] = 50
        self.grant["recommendStandby"] = True
        self.meter["weekly"] = self.window(90, 10080)
        alt = self.inactive[0]["rateLimits"]
        alt.update(status="ok", error=None, weekly=self.window(90, 10080))
        alt["usageMetadata"].pop("failureKind", None)

        # 1. Active Fable <= 50% used (51% and exact 50% left) -> ADMIT (active 0->50% preserved!).
        for used in (49, 50):
            with self.subTest(fable_used=used):
                self.meter["fableWeekly"] = self.window(100 - used, 10080)
                rc, res = self._run_capacity_raw()
                self.assertEqual((rc, res), (0, {"decision": "admit"}))

        # 2. Active Fable > 50% used (50.01% -> 49.99% left): fails over to compliant standby (20% used).
        self.meter["fableWeekly"] = self.window(49.99, 10080)
        alt["fableWeekly"] = self.window(80, 10080)
        rc, rec = self._run_capacity_raw()
        self.assertEqual(rc, 3)
        self.assertEqual(rec["reason"], "owner-selection-required")
        self.assertEqual(rec["recommended_account"], "sample-b")
        self.assertTrue(rec["fable_cap_exceeded"])
        self.assertEqual(
            rec["switch_command"],
            [
                *orca_command(self.orca),
                "account",
                "select",
                "--agent",
                "claude",
                "--account",
                "sample-b",
                "--json",
            ],
        )

        # 3. Standby ALSO over 50% Fable cap (55% used -> 45% left) -> rejected, no-eligible-alternate.
        alt["fableWeekly"] = self.window(45, 10080)
        rc_none, rec_none = self._run_capacity_raw()
        self.assertEqual(rc_none, 3)
        self.assertEqual(rec_none["reason"], "no-eligible-alternate")
        self.assertTrue(rec_none["fable_cap_exceeded"])

        # 4. Opus 5.5 completely decoupled: admits even when fableWeekly is 100% used AND cap=50 passed!
        self.grant["scope"]["model"] = self.scope["model"] = self.catalog["models"][0]["id"] = (
            "claude-opus-5-5"
        )
        self.grant["scope"]["effort"] = self.scope["effort"] = "high"
        self.profile["windows"]["fableWeekly"] = False
        self.meter["fableWeekly"] = self.window(0, 10080)
        self.attest_listing()
        rc_opus, res_opus = self._run_capacity_raw("--fable-max-used-percent", "50")
        self.assertEqual((rc_opus, res_opus), (0, {"decision": "admit"}))

        # 5. Invalid Fable caps & conflicting CLI/grant values fail closed as authorization.
        _, bad_conflict = self._run_capacity_raw("--fable-max-used-percent", "40")
        self.assertEqual(bad_conflict, {"decision": "hold", "reason": "authorization"})
        for bad_cap in (True, -1, 101, "50"):
            with self.subTest(bad_cap=bad_cap):
                self.grant["fableMaxUsedPercent"] = bad_cap
                _, bad_res = self._run_capacity_raw()
                self.assertEqual(bad_res, {"decision": "hold", "reason": "authorization"})
        self.grant["fableMaxUsedPercent"] = 50
        self.grant["recommendStandby"] = "yes"
        _, bad_rec = self._run_capacity_raw()
        self.assertEqual(bad_rec, {"decision": "hold", "reason": "authorization"})

    def test_wave43_antigravity_14312_standby_unread_and_native_recommend_standby(self):
        self.set_provider("antigravity")
        self.grant["recommendStandby"] = True
        self.meter["buckets"][1]["usedPercent"] = 95
        self.limits["antigravityAccounts"][0]["rateLimits"]["buckets"][1]["usedPercent"] = 95
        # 1. Orca 1.4.312 (#68348) not-read standby -> classified as standby-unread (not broken cred).
        self.limits["inactiveAntigravityReads"] = [
            {"accountId": "sample-b", "status": "not-read", "error": None, "usageMetadata": {}}
        ]
        rc, res = self._run_capacity_raw()
        self.assertEqual(rc, 3)
        self.assertEqual(res["reason"], "standby-unread")
        self.assertEqual(res["standby_unread"], ["sample-b"])

        # 2. Broken / signed-out standby (top-level OR usageMetadata faults) MUST NOT be misclassified.
        for bad_row in (
            {"accountId": "sample-b", "status": "error", "error": "auth"},
            {
                "accountId": "sample-b",
                "status": "not-read",
                "error": None,
                "failureKind": "stale-token",
                "signedOutAt": "2026-12-16T00:00:00Z",
            },
            {
                "accountId": "sample-b",
                "status": "not-read",
                "error": None,
                "usageMetadata": {"failureKind": "stale-token"},
            },
            {
                "accountId": "sample-b",
                "status": "not-read",
                "error": None,
                "usageMetadata": {"signedOutAt": self.now},
            },
        ):
            with self.subTest(bad_row=bad_row):
                self.limits["inactiveAntigravityReads"] = [bad_row]
                _, bad_res = self._run_capacity_raw()
                self.assertEqual(bad_res["reason"], "no-eligible-alternate")
                self.assertEqual(bad_res["standby_unread"], [])

        # 3. native --recommend-standby on Antigravity (surfaces standby_unread) and Codex failover.
        self.limits["inactiveAntigravityReads"] = [
            {"accountId": "sample-b", "status": "not-read", "error": None, "usageMetadata": {}}
        ]
        (self.home / "responses").write_text(json.dumps(self.responses), encoding="utf-8")
        proc_agy = subprocess.run(
            [
                sys.executable,
                "-IB",
                str(CHECK),
                "native",
                *orca_options(self.orca),
                "--runtime-id",
                self.scope["runtime_id"],
                "--provider",
                "antigravity",
                "--allowed",
                "sample-a",
                "--allowed",
                "sample-b",
                "--recommend-standby",
            ],
            capture_output=True,
            text=True,
            env=fixture_env(),
        )
        self.assertEqual(proc_agy.returncode, 0, proc_agy.stderr)
        self.assertEqual(
            json.loads(proc_agy.stdout),
            {"decision": "selected", "account": "sample-a", "standby_unread": ["sample-b"]},
        )

        # Codex native --recommend-standby with active seat stale/errored recommends healthy standby.
        self.set_provider("codex")
        self.meter.update(status="error", error="stale")
        self.meter["usageMetadata"]["failureKind"] = "stale-token"
        self.inactive[0]["rateLimits"]["session"]["usedPercent"] = 10
        self.inactive[0]["rateLimits"].pop("weekly", None)
        (self.home / "responses").write_text(json.dumps(self.responses), encoding="utf-8")
        proc_cdx = subprocess.run(
            [
                sys.executable,
                "-IB",
                str(CHECK),
                "native",
                *orca_options(self.orca),
                "--runtime-id",
                self.scope["runtime_id"],
                "--provider",
                "codex",
                "--allowed",
                "sample-a",
                "--allowed",
                "sample-b",
                "--recommend-standby",
            ],
            capture_output=True,
            text=True,
            env=fixture_env(),
        )
        self.assertEqual(proc_cdx.returncode, 3, proc_cdx.stderr)
        cdx_out = json.loads(proc_cdx.stdout)
        self.assertEqual(cdx_out["reason"], "owner-selection-required")
        self.assertEqual(cdx_out["recommended_account"], "sample-b")
        self.assertEqual(
            cdx_out["switch_command"],
            [
                *orca_command(self.orca),
                "account",
                "select",
                "--agent",
                "codex",
                "--account",
                "sample-b",
                "--json",
            ],
        )

        # Claude native --recommend-standby --fable-max-used-percent 50:
        # fails over when active fableWeekly > 50% (surfacing fable_cap_exceeded + Fable headroom)
        # and fails closed when active rateLimits.claude is None.
        self.set_provider("claude")
        self.meter["weekly"] = self.window(90, 10080)
        self.meter["fableWeekly"] = self.window(45, 10080)  # 55% used > 50% cap
        alt_cl = self.inactive[0]["rateLimits"]
        alt_cl.update(
            status="ok",
            error=None,
            weekly=self.window(90, 10080),
            fableWeekly=self.window(60, 10080),  # 40% used <= 50% cap
        )
        alt_cl["usageMetadata"].pop("failureKind", None)
        (self.home / "responses").write_text(json.dumps(self.responses), encoding="utf-8")
        proc_cl = subprocess.run(
            [
                sys.executable,
                "-IB",
                str(CHECK),
                "native",
                *orca_options(self.orca),
                "--runtime-id",
                self.scope["runtime_id"],
                "--provider",
                "claude",
                "--allowed",
                "sample-a",
                "--allowed",
                "sample-b",
                "--recommend-standby",
                "--fable-max-used-percent",
                "50",
            ],
            capture_output=True,
            text=True,
            env=fixture_env(),
        )
        self.assertEqual(proc_cl.returncode, 3, proc_cl.stderr)
        cl_out = json.loads(proc_cl.stdout)
        self.assertEqual(cl_out["reason"], "owner-selection-required")
        self.assertEqual(cl_out["recommended_account"], "sample-b")
        self.assertEqual(cl_out["recommended_headroom_percent"], 60.0)
        self.assertTrue(cl_out["fable_cap_exceeded"])

        self.limits["claude"] = None
        alt_cl["fableWeekly"] = self.window(40, 10080)  # standby also > 50% used
        (self.home / "responses").write_text(json.dumps(self.responses), encoding="utf-8")
        proc_cl_none = subprocess.run(
            [
                sys.executable,
                "-IB",
                str(CHECK),
                "native",
                *orca_options(self.orca),
                "--runtime-id",
                self.scope["runtime_id"],
                "--provider",
                "claude",
                "--allowed",
                "sample-a",
                "--allowed",
                "sample-b",
                "--recommend-standby",
                "--fable-max-used-percent",
                "50",
            ],
            capture_output=True,
            text=True,
            env=fixture_env(),
        )
        self.assertEqual(proc_cl_none.returncode, 3, proc_cl_none.stderr)
        self.assertEqual(json.loads(proc_cl_none.stdout)["reason"], "no-eligible-alternate")

    def test_wave43_native_recommend_standby_adversarial_probes(self):
        # Covers Wave 43D R1 adversarial probes 1-5 on native --recommend-standby:
        # Probe 1: 15d-stale & expired-window standby rejected (never recommended as 95% headroom).
        # Probe 2 & 3: Corrupt string ("CORRUPT") and out-of-range (105) windows fail closed (evidence).
        # Probe 4: Spoofed readingAccount / attemptedAccount / missing attribution fail closed (evidence).
        # Probe 5: Antigravity spoofed account.id & corrupt bucket fail closed (evidence).
        def run_native(provider: str, allowed: list[str]) -> tuple[int, dict]:
            (self.home / "responses").write_text(json.dumps(self.responses), encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable,
                    "-IB",
                    str(CHECK),
                    "native",
                    *orca_options(self.orca),
                    "--runtime-id",
                    self.scope["runtime_id"],
                    "--provider",
                    provider,
                    *[x for acc in allowed for x in ("--allowed", acc)],
                    "--recommend-standby",
                ],
                capture_output=True,
                text=True,
                env=fixture_env(),
            )
            return proc.returncode, json.loads(proc.stdout)

        # Probe 1a & 1b: Active exhausted, standby 15d stale OR expired resetsAt -> rejected!
        self.set_provider("codex")
        self.meter["weekly"] = self.window(0, 10080)  # 100% used active
        alt = self.inactive[0]["rateLimits"]
        alt["updatedAt"] = self.now - 15 * 86_400_000
        alt["weekly"] = {"usedPercent": 5, "windowMinutes": 10080, "resetsAt": self.now + 3600_000}
        self.inactive[0]["updatedAt"] = self.now
        rc_stale, out_stale = run_native("codex", ["sample-a", "sample-b"])
        self.assertEqual(rc_stale, 3)
        self.assertEqual(out_stale["reason"], "no-eligible-alternate")

        alt["updatedAt"] = self.now
        alt["weekly"] = {
            "usedPercent": 5,
            "windowMinutes": 10080,
            "resetsAt": self.now - 3 * 86_400_000,
        }
        rc_exp, out_exp = run_native("codex", ["sample-a", "sample-b"])
        self.assertEqual(rc_exp, 3)
        self.assertEqual(out_exp["reason"], "no-eligible-alternate")

        # Probes 2, 3, 4: Corrupt windows & spoofed/missing attribution on active Codex -> evidence hold!
        for label, mutate in (
            (
                "corrupt_str_window",
                lambda m: m.update(
                    weekly={
                        "usedPercent": "CORRUPT",
                        "windowMinutes": 10080,
                        "resetsAt": self.now + 3600_000,
                    }
                ),
            ),
            (
                "out_of_range_105",
                lambda m: m.update(
                    weekly={
                        "usedPercent": 105,
                        "windowMinutes": 10080,
                        "resetsAt": self.now + 3600_000,
                    }
                ),
            ),
            (
                "spoofed_reading_account",
                lambda m: m["usageMetadata"]["readingAccount"].update(accountId="other-9999"),
            ),
            (
                "spoofed_attempted_account",
                lambda m: m["usageMetadata"]["attemptedAccount"].update(accountId="other-9999"),
            ),
            ("missing_attribution", lambda m: m["usageMetadata"].pop("readingAccount")),
        ):
            with self.subTest(native_probe=label):
                self.set_provider("codex")
                self.meter["session"] = self.window(90, 300)
                self.meter["weekly"] = self.window(80, 10080)
                mutate(self.meter)
                rc_bad, out_bad = run_native("codex", ["sample-a", "sample-b"])
                self.assertEqual((rc_bad, out_bad), (3, {"decision": "hold", "reason": "evidence"}))

        # Probe 5 (AGY): Spoofed account.id & corrupt bucket on active Antigravity -> evidence hold!
        for label, mutate in (
            (
                "agy_spoofed_account",
                lambda m: m["usageMetadata"]["account"].update(id="other-9999"),
            ),
            ("agy_corrupt_bucket", lambda m: m["buckets"][0].update(usedPercent="CORRUPT")),
        ):
            with self.subTest(native_probe=label):
                self.set_provider("antigravity")
                mutate(self.meter)
                rc_agy, out_agy = run_native("antigravity", ["sample-a", "sample-b"])
                self.assertEqual((rc_agy, out_agy), (3, {"decision": "hold", "reason": "evidence"}))

    def test_wave43_p1_null_active_reading_native_and_p2_agy_live_error_failover(self):
        def run_native(provider: str, allowed: list[str]) -> tuple[int, dict]:
            (self.home / "responses").write_text(json.dumps(self.responses), encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable,
                    "-IB",
                    str(CHECK),
                    "native",
                    *orca_options(self.orca),
                    "--runtime-id",
                    self.scope["runtime_id"],
                    "--provider",
                    provider,
                    *[x for acc in allowed for x in ("--allowed", acc)],
                    "--recommend-standby",
                ],
                capture_output=True,
                text=True,
                env=fixture_env(),
            )
            return proc.returncode, json.loads(proc.stdout)

        # P1a: Codex null active meter in native --recommend-standby fails over to healthy standby.
        self.set_provider("codex")
        self.limits["codex"] = None
        self.inactive[0]["rateLimits"]["session"]["usedPercent"] = 10
        self.inactive[0]["rateLimits"].pop("weekly", None)
        rc_cdx, out_cdx = run_native("codex", ["sample-a", "sample-b"])
        self.assertEqual(rc_cdx, 3)
        self.assertEqual(out_cdx["reason"], "owner-selection-required")
        self.assertEqual(out_cdx["recommended_account"], "sample-b")
        self.assertEqual(
            out_cdx["switch_command"],
            [
                *orca_command(self.orca),
                "account",
                "select",
                "--agent",
                "codex",
                "--account",
                "sample-b",
                "--json",
            ],
        )

        # P1b: Antigravity null active meter in native --recommend-standby surfaces standby-unread.
        self.set_provider("antigravity")
        self.limits["antigravity"] = None
        self.limits["inactiveAntigravityReads"] = [
            {"accountId": "sample-b", "status": "not-read", "error": None, "usageMetadata": {}}
        ]
        rc_agy, out_agy = run_native("antigravity", ["sample-a", "sample-b"])
        self.assertEqual(rc_agy, 3)
        self.assertEqual(out_agy["reason"], "standby-unread")
        self.assertEqual(out_agy["standby_unread"], ["sample-b"])

        # P1c: Non-Fable Claude null active meter fails over without --fable-max-used-percent.
        self.set_provider("claude")
        self.limits["claude"] = None
        alt_cl = self.inactive[0]["rateLimits"]
        alt_cl.update(status="ok", error=None, weekly=self.window(85, 10080))
        alt_cl["usageMetadata"].pop("failureKind", None)
        rc_cl, out_cl = run_native("claude", ["sample-a", "sample-b"])
        self.assertEqual(rc_cl, 3)
        self.assertEqual(out_cl["reason"], "owner-selection-required")
        self.assertEqual(out_cl["recommended_account"], "sample-b")

        # P1d: Malformed non-dict active reading fails closed as evidence.
        self.set_provider("codex")
        self.limits["codex"] = "corrupt-reading"
        rc_bad, out_bad = run_native("codex", ["sample-a", "sample-b"])
        self.assertEqual((rc_bad, out_bad), (3, {"decision": "hold", "reason": "evidence"}))

        # P2a: Antigravity errored live reading omitting usageMetadata.account fails over cleanly.
        self.set_provider("antigravity")
        self.grant["recommendStandby"] = True
        self.meter.update(status="error", error="stale token")
        self.meter["usageMetadata"] = {"failureKind": "stale-token"}
        self.limits["inactiveAntigravityReads"] = [
            {"accountId": "sample-b", "status": "not-read", "error": None, "usageMetadata": {}}
        ]
        rc_err, out_err = self._run_capacity_raw()
        self.assertEqual(rc_err, 3)
        self.assertEqual(out_err["reason"], "standby-unread")
        self.assertEqual(out_err["active_read_error"], "active-read-error")
        self.assertEqual(out_err["standby_unread"], ["sample-b"])

        # P2b: Negative control — an "ok" Antigravity live reading missing account still holds evidence.
        self.set_provider("antigravity")
        self.grant["recommendStandby"] = True
        self.meter["usageMetadata"] = {}
        rc_ok_no_acc, out_ok_no_acc = self._run_capacity_raw()
        self.assertEqual(
            (rc_ok_no_acc, out_ok_no_acc), (3, {"decision": "hold", "reason": "evidence"})
        )

    def test_wave_b_opus55_p1_p2_native_fable_cap_model_reserve_catalog_and_posix_orca(self):
        """Folded Opus 5.5 audit fixes: plain native cap hold, --model Opus exemption, 15% standby floor, catalogReceipt details, POSIX absolute --orca."""

        def run_native_cli(*extra: str, orca_path: str | None = None) -> tuple[int, dict]:
            (self.home / "responses").write_text(json.dumps(self.responses), encoding="utf-8")
            orca_args = ["--orca", orca_path] if orca_path is not None else orca_options(self.orca)
            proc = subprocess.run(
                [
                    sys.executable,
                    "-IB",
                    str(CHECK),
                    "native",
                    *orca_args,
                    "--runtime-id",
                    self.scope["runtime_id"],
                    *extra,
                ],
                capture_output=True,
                text=True,
                env=fixture_env(),
            )
            return proc.returncode, json.loads(proc.stdout)

        # 1. P1: Plain `native` (without --recommend-standby) MUST refuse --fable-max-used-percent
        # fail-closed (authorization) for valid, zero, out-of-range, and NaN values, including --retry-of.
        self.set_provider("claude")
        for cap_val in ("50", "0", "999", "nan", "-1"):
            with self.subTest(case="plain_native_fable_cap", cap=cap_val):
                rc, out = run_native_cli(
                    "--provider",
                    "claude",
                    "--allowed",
                    "sample-a",
                    "--fable-max-used-percent",
                    cap_val,
                )
                self.assertEqual((rc, out), (3, {"decision": "hold", "reason": "authorization"}))
            with self.subTest(case="plain_native_retry_of_fable_cap", cap=cap_val):
                rc, out = run_native_cli(
                    "--provider",
                    "claude",
                    "--allowed",
                    "sample-a",
                    "--failed",
                    "sample-x",
                    "--task",
                    "task_1",
                    "--retry-of",
                    "ctx_1",
                    "--fable-max-used-percent",
                    cap_val,
                )
                self.assertEqual((rc, out), (3, {"decision": "hold", "reason": "authorization"}))
        for bad_cap in ("999", "nan", "-1"):
            with self.subTest(case="recommend_standby_invalid_fable_cap", cap=bad_cap):
                rc, out = run_native_cli(
                    "--provider",
                    "claude",
                    "--allowed",
                    "sample-a",
                    "--recommend-standby",
                    "--fable-max-used-percent",
                    bad_cap,
                )
                self.assertEqual((rc, out), (3, {"decision": "hold", "reason": "authorization"}))
            with self.subTest(case="recommend_standby_retry_of_invalid_fable_cap", cap=bad_cap):
                rc, out = run_native_cli(
                    "--provider",
                    "claude",
                    "--allowed",
                    "sample-a",
                    "--failed",
                    "sample-x",
                    "--task",
                    "task_1",
                    "--retry-of",
                    "ctx_1",
                    "--recommend-standby",
                    "--fable-max-used-percent",
                    bad_cap,
                )
                self.assertEqual((rc, out), (3, {"decision": "hold", "reason": "authorization"}))

        # 2. P2: `native --recommend-standby --model claude-opus-5-5` exempts Opus even when fableWeekly=100%,
        # while `--model claude-fable-5-2` enforces the cap and fails over to a compliant standby.
        self.set_provider("claude")
        self.meter["weekly"] = self.window(90, 10080)  # 10% used (healthy)
        self.meter["fableWeekly"] = self.window(0, 10080)  # 100% used (exhausted Fable)
        alt_cl = self.inactive[0]["rateLimits"]
        alt_cl.update(
            status="ok",
            error=None,
            weekly=self.window(85, 10080),  # 15% used
            fableWeekly=self.window(60, 10080),  # 40% used <= 50% cap
        )
        alt_cl["usageMetadata"].pop("failureKind", None)
        rc_opus, out_opus = run_native_cli(
            "--provider",
            "claude",
            "--model",
            "claude-opus-5-5",
            "--allowed",
            "sample-a",
            "--allowed",
            "sample-b",
            "--recommend-standby",
            "--fable-max-used-percent",
            "50",
        )
        self.assertEqual((rc_opus, out_opus), (0, {"decision": "selected", "account": "sample-a"}))

        rc_fable, out_fable = run_native_cli(
            "--provider",
            "claude",
            "--model",
            "claude-fable-5-2",
            "--allowed",
            "sample-a",
            "--allowed",
            "sample-b",
            "--recommend-standby",
            "--fable-max-used-percent",
            "50",
        )
        self.assertEqual(rc_fable, 3)
        self.assertEqual(out_fable["reason"], "owner-selection-required")
        self.assertEqual(out_fable["recommended_account"], "sample-b")
        self.assertTrue(out_fable["fable_cap_exceeded"])

        # 3. P2: `native --recommend-standby` enforces the strict 15% reserve floor (usedPercent <= 85.0)
        # on standby candidates, rejecting 99% used (1% left) and 85.01% used while accepting 85.0% used.
        self.set_provider("codex")
        self.meter.update(status="error", error="stale")
        self.meter["usageMetadata"]["failureKind"] = "stale-token"
        self.inactive[0]["rateLimits"].pop("weekly", None)
        for used_bad in (99, 85.01):
            with self.subTest(case="standby_below_15_reserve", used=used_bad):
                self.inactive[0]["rateLimits"]["session"]["usedPercent"] = used_bad
                rc_low, out_low = run_native_cli(
                    "--provider",
                    "codex",
                    "--allowed",
                    "sample-a",
                    "--allowed",
                    "sample-b",
                    "--recommend-standby",
                )
                self.assertEqual(rc_low, 3)
                self.assertEqual(out_low["reason"], "no-eligible-alternate")

        self.inactive[0]["rateLimits"]["session"]["usedPercent"] = 85.0
        rc_edge, out_edge = run_native_cli(
            "--provider",
            "codex",
            "--allowed",
            "sample-a",
            "--allowed",
            "sample-b",
            "--recommend-standby",
        )
        self.assertEqual(rc_edge, 3)
        self.assertEqual(out_edge["reason"], "owner-selection-required")
        self.assertEqual(out_edge["recommended_account"], "sample-b")
        self.assertEqual(out_edge["recommended_headroom_percent"], 15.0)

        # 4. P2: 19-field catalogReceipt diagnostics report exact failing field/reason (including forbidden
        # receipt on clock-expiring codex, extra fields, fetchedAt > verifiedAt, and missing capabilities).
        self.set_provider("codex")
        self.grant["catalogReceipt"] = {"agent": "codex"}
        res_cdx_cat = self.preview()
        self.assertEqual(res_cdx_cat["reason"], "catalog-unknown")
        self.assertIn("forbidden", res_cdx_cat["detail"])
        self.assertIn("codex", res_cdx_cat["detail"])

        self.set_provider("claude")
        self.grant["catalogReceipt"]["extraField"] = "unexpected"
        res_extra = self.preview()
        self.assertEqual(res_extra["reason"], "catalog-unknown")
        self.assertEqual(res_extra["detail"], "unexpected catalogReceipt field(s): extraField")

        self.set_provider("claude")
        self.grant["verifiedAt"] = self.now - 1000
        res_clock = self.preview()
        self.assertEqual(res_clock["reason"], "catalog-unknown")
        self.assertEqual(res_clock["detail"], "catalog.fetchedAt exceeds grant.verifiedAt")

        self.set_provider("antigravity")
        self.responses["status"]["result"]["runtime"]["capabilities"] = [
            "agent-session.coherent-model-catalog.v1"
        ]
        res_cap = self.preview()
        self.assertEqual(res_cap["reason"], "catalog-unknown")
        self.assertIn("agent-session.model-catalog.relist.v1", res_cap["detail"])

        # 5. P2 (548/e22757): Require an absolute executable path for --orca on POSIX (no PATH lookup).
        if not WIN32:
            self.set_provider("codex")
            for bad_orca in ("orca", "./fixture-orca", "../orca"):
                with self.subTest(case="posix_relative_orca", orca=bad_orca):
                    rc_rel, out_rel = run_native_cli(
                        "--provider",
                        "codex",
                        "--allowed",
                        "sample-a",
                        orca_path=bad_orca,
                    )
                    self.assertEqual((rc_rel, out_rel), (3, {"decision": "hold"}))
            non_exec = self.home / "not-executable-orca"
            non_exec.write_text("#!/bin/sh\necho 1.4.314\n", encoding="utf-8")
            non_exec.chmod(0o600)
            rc_nx, out_nx = run_native_cli(
                "--provider",
                "codex",
                "--allowed",
                "sample-a",
                orca_path=str(non_exec),
            )
            self.assertEqual((rc_nx, out_nx), (3, {"decision": "hold"}))

    def test_owner_ruling_551_fable_50_shared_pool_omit_extra_cap_matrix(self):
        """Owner Ruling 551/e23006 (551/e23072): omit default extra Fable cap; rely on 50% shared pool + 15% floor."""
        # Unused DEFAULT_FABLE_MAX_USED_PERCENT constant removed so no doc/code contradiction remains.
        self.assertNotIn("DEFAULT_FABLE_MAX_USED_PERCENT", runpy.run_path(str(CHECK)))

        # (a) Cap omitted + Fable at 60% of Fable pool (30/100 shared) -> admit.
        self.set_provider("claude")
        self.grant["requiredPercent"] = 15
        self.profile["windows"].update(weekly=True, fableWeekly=True)
        self.meter["weekly"] = self.window(70, 10080)  # 30% used
        self.meter["fableWeekly"] = self.window(40, 10080)  # 60% used (40% remaining >= 15%)
        rc_a, out_a = self._run_capacity_raw()
        self.assertEqual(rc_a, 0, msg=out_a)
        self.assertEqual(out_a["decision"], "admit")

        # (b) Cap omitted + Fable at 86% used (14% remaining < 15% reserve floor) -> hold.
        self.set_provider("claude")
        self.grant["requiredPercent"] = 15
        self.profile["windows"].update(weekly=True, fableWeekly=True)
        self.meter["weekly"] = self.window(70, 10080)  # 30% used
        self.meter["fableWeekly"] = self.window(14, 10080)  # 86% used
        self.inactive[0]["rateLimits"]["fableWeekly"] = self.window(10, 10080)  # 90% used
        rc_b, out_b = self._run_capacity_raw()
        self.assertEqual(rc_b, 3, msg=out_b)
        self.assertEqual(out_b["decision"], "hold")

        # (c) Shared weekly 100% used + Fable 10% used -> hold.
        self.set_provider("claude")
        self.grant["requiredPercent"] = 15
        self.profile["windows"].update(weekly=True, fableWeekly=True)
        self.meter["weekly"] = self.window(0, 10080)  # 100% used
        self.meter["fableWeekly"] = self.window(90, 10080)  # 10% used
        self.inactive[0]["rateLimits"]["weekly"] = self.window(0, 10080)  # 100% used
        rc_c, out_c = self._run_capacity_raw()
        self.assertEqual(rc_c, 3, msg=out_c)
        self.assertEqual(out_c["decision"], "hold")

        # (d) Opus + Fable 100% used -> admit (completely exempt from Fable pool).
        self.set_provider("claude")
        self.grant["requiredPercent"] = 15
        self.grant["scope"]["model"] = self.scope["model"] = self.catalog["models"][0]["id"] = (
            "claude-opus-5-5"
        )
        self.grant["scope"]["effort"] = self.scope["effort"] = "high"
        self.profile["windows"].update(weekly=True, fableWeekly=False)
        self.meter["weekly"] = self.window(70, 10080)  # 30% used
        self.meter["fableWeekly"] = self.window(0, 10080)  # 100% used
        self.attest_listing()
        rc_d, out_d = self._run_capacity_raw()
        self.assertEqual(rc_d, 0, msg=out_d)
        self.assertEqual(out_d["decision"], "admit")

        # (e) Explicit opt-in cap 50 + Fable 51% used -> hold.
        self.set_provider("claude")
        self.grant["requiredPercent"] = 15
        self.profile["windows"].update(weekly=True, fableWeekly=True)
        self.meter["weekly"] = self.window(70, 10080)  # 30% used
        self.meter["fableWeekly"] = self.window(49, 10080)  # 51% used > 50 opt-in cap
        self.inactive[0]["rateLimits"]["fableWeekly"] = self.window(45, 10080)  # 55% used
        rc_e, out_e = self._run_capacity_raw(
            "--recommend-standby", "--fable-max-used-percent", "50"
        )
        self.assertEqual(rc_e, 3, msg=out_e)
        self.assertEqual(out_e["decision"], "hold")
        self.assertTrue(out_e.get("fable_cap_exceeded"))

        # (f) Plain `native` and `--retry-of` with explicit cap do NOT silently ignore it.
        self.set_provider("claude")
        cmd_parts = orca_command(self.orca)
        orca_args = ["--orca", cmd_parts[0]]
        for arg in cmd_parts[1:]:
            orca_args.extend(["--orca-arg", arg])
        for extra in (
            ["--fable-max-used-percent", "50"],
            [
                "--failed",
                "sample-x",
                "--task",
                "task_551",
                "--retry-of",
                "ctx_551",
                "--fable-max-used-percent",
                "50",
            ],
        ):
            with self.subTest(case="native_explicit_cap_fail_closed", extra=extra):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-IB",
                        str(CHECK),
                        "native",
                        *orca_args,
                        "--runtime-id",
                        self.scope["runtime_id"],
                        "--provider",
                        "claude",
                        "--allowed",
                        "sample-a",
                        *extra,
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                    env=fixture_env(),
                )
                self.assertEqual(proc.returncode, 3, msg=proc.stdout + proc.stderr)
                self.assertEqual(
                    json.loads(proc.stdout),
                    {"decision": "hold", "reason": "authorization"},
                )

    def test_r1_p1_2_p2_4_nb2_native_fable_default_floor_fail_closed_model_and_abs_switch_cmd(self):
        """R1 P1-2, P2-4 & NB-2: default no-cap Fable 15% floor, fail-closed --model allowlist, absolute switch_command."""

        def run_native_cli(*extra: str, orca_bin: Path | None = None) -> tuple[int, dict]:
            (self.home / "responses").write_text(json.dumps(self.responses), encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable,
                    "-IB",
                    str(CHECK),
                    "native",
                    *orca_options(orca_bin or self.orca),
                    "--runtime-id",
                    self.scope["runtime_id"],
                    "--provider",
                    "claude",
                    "--allowed",
                    "sample-a",
                    "--allowed",
                    "sample-b",
                    "--recommend-standby",
                    *extra,
                ],
                capture_output=True,
                text=True,
                check=False,
                env=fixture_env(),
            )
            return proc.returncode, json.loads(proc.stdout)

        # P1-2 (Active seat, no explicit cap): 85% Fable used -> selected; 86/99/100% -> held/failover!
        self.set_provider("claude")
        self.meter["weekly"] = self.window(80, 10080)  # 20% weekly used
        alt = self.inactive[0]["rateLimits"]
        alt.update(status="ok", error=None, weekly=self.window(80, 10080))
        alt["usageMetadata"].pop("failureKind", None)

        self.meter["fableWeekly"] = self.window(15, 10080)  # 85% used -> meets 15% reserve floor
        rc_85, out_85 = run_native_cli("--model", "claude-fable-5-2")
        self.assertEqual((rc_85, out_85), (0, {"decision": "selected", "account": "sample-a"}))

        alt["fableWeekly"] = self.window(40, 10080)  # standby 60% Fable used (40% left)
        for used_over in (86, 99, 100):
            with self.subTest(case="active_no_cap_fable_over_85", used=used_over):
                self.meter["fableWeekly"] = self.window(100 - used_over, 10080)
                rc_over, out_over = run_native_cli("--model", "claude-fable-5-2")
                self.assertEqual(rc_over, 3, msg=out_over)
                self.assertEqual(out_over["reason"], "owner-selection-required")
                self.assertEqual(out_over["recommended_account"], "sample-b")
                self.assertEqual(out_over["recommended_headroom_percent"], 40.0)

        # P1-2 (Standby seat, no explicit cap): standby at 85% Fable used -> recommended (15.0% headroom);
        # standby at 86%, 99%, or 100% Fable used (even with weekly 20% used) -> rejected fail-closed!
        self.meter["fableWeekly"] = self.window(0, 10080)  # active 100% Fable used
        alt["fableWeekly"] = self.window(15, 10080)  # standby 85% used -> exactly 15.0% headroom
        rc_sb85, out_sb85 = run_native_cli("--model", "claude-fable-5-2")
        self.assertEqual(rc_sb85, 3, msg=out_sb85)
        self.assertEqual(out_sb85["reason"], "owner-selection-required")
        self.assertEqual(out_sb85["recommended_account"], "sample-b")
        self.assertEqual(out_sb85["recommended_headroom_percent"], 15.0)

        for sb_over in (86, 99, 100):
            with self.subTest(case="standby_no_cap_fable_over_85", used=sb_over):
                alt["fableWeekly"] = self.window(100 - sb_over, 10080)
                rc_sb, out_sb = run_native_cli("--model", "claude-fable-5-2")
                self.assertEqual(rc_sb, 3, msg=out_sb)
                self.assertEqual(out_sb["reason"], "no-eligible-alternate")

        # P2-4 (Fail-closed --model allowlist): unrecognized/generic aliases & omitted --model MUST
        # NOT bypass Fable gating when active Fable is 100% used, whereas recognized non-Fable models
        # (claude-opus-5-6, claude-sonnet-5-6, claude-opus-5-5, opus, claude-sonnet-5-5, sonnet, haiku) stay exempt!
        self.meter["weekly"] = self.window(80, 10080)  # 20% weekly used
        self.meter["fableWeekly"] = self.window(0, 10080)  # 100% Fable used
        alt["fableWeekly"] = self.window(0, 10080)  # standby also 100% Fable used
        for gated_args in (
            (),
            ("--model", "best"),
            ("--model", "default"),
            ("--model", "opusplan"),
            ("--model", "mythos"),
            ("--model", "fable"),
            ("--model", "claude-fable-5-2"),
        ):
            with self.subTest(case="fail_closed_model_not_exempt", extra=gated_args):
                rc_g, out_g = run_native_cli(*gated_args)
                self.assertEqual(rc_g, 3, msg=out_g)
                self.assertEqual(out_g["reason"], "no-eligible-alternate")

        for exempt_model in (
            "claude-opus-5-6",
            "claude-sonnet-5-6",
            "claude-opus-5-5",
            "opus",
            "claude-sonnet-5-5",
            "sonnet",
            "haiku",
        ):
            with self.subTest(case="recognized_non_fable_exempt", model=exempt_model):
                rc_ex, out_ex = run_native_cli("--model", exempt_model)
                self.assertEqual(
                    (rc_ex, out_ex), (0, {"decision": "selected", "account": "sample-a"})
                )
                rc_ex_cap, out_ex_cap = run_native_cli(
                    "--model", exempt_model, "--fable-max-used-percent", "50"
                )
                self.assertEqual(
                    (rc_ex_cap, out_ex_cap), (0, {"decision": "selected", "account": "sample-a"})
                )

        # NB-2: switch_command carries the validated absolute --orca path (even with spaces on POSIX)
        # and formats cleanly with shlex.join instead of emitting bare "orca".
        if not WIN32:
            spaced_dir = self.home / "Orca App Dir"
            spaced_dir.mkdir(exist_ok=True)
            spaced_orca = spaced_dir / "orca-bin"
            shutil.copy2(self.orca, spaced_orca)
            spaced_orca.chmod(0o700)
            alt["fableWeekly"] = self.window(50, 10080)
            (spaced_dir / "responses").write_text(json.dumps(self.responses), encoding="utf-8")
            rc_sp, out_sp = run_native_cli("--model", "claude-fable-5-2", orca_bin=spaced_orca)
            self.assertEqual(rc_sp, 3, msg=out_sp)
            self.assertEqual(
                out_sp["switch_command"],
                [
                    str(spaced_orca),
                    "account",
                    "select",
                    "--agent",
                    "claude",
                    "--account",
                    "sample-b",
                    "--json",
                ],
            )
            self.assertTrue(Path(out_sp["switch_command"][0]).is_absolute())
            self.assertIn(f"'{spaced_orca}'", shlex.join(out_sp["switch_command"]))


class TestFundedAPI(unittest.TestCase):
    def setUp(self):
        self.tmp = fixture_temp()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        now = time.time_ns() // 1_000_000
        self.scope = {"workload": "job-a", "product": "messages", "model": "claude-opus-5-5"}
        self.route: dict = {
            "approved": True,
            "billingSurface": "claude-platform",
            "grantBound": True,
            "provider": "anthropic",
            "product": "messages",
            "model": self.scope["model"],
            "organization": "org-example",
            "grant": "cycle-one",
        }
        self.pool: dict = {
            "organization": "org-example",
            "grant": "cycle-one",
            "kind": "monthly-linked-console",
            "linkedOrganization": "org-example",
            "verified": True,
            "products": ["messages", "message-batches"],
            "balanceMicros": 100,
            "expiresAt": now + 3600000,
            "verifiedAt": now,
            "reflectedCharges": {},
        }
        self.data: dict = {
            "scope": self.scope,
            "authorized": True,
            "useful": True,
            "exclusiveFunding": True,
            "ledgerDirectory": str(self.root),
            "ledgerId": self.initialize(),
            "verifiedAt": now,
            "expiresAt": now + 300000,
            "maxAgeMs": 300000,
            "finishBy": now + 60000,
            "maxCostMicros": 60,
            "requestSha256": "b" * 64,
            "routes": [self.route],
            "pools": [self.pool],
        }
        self.now = now

    def initialize(self):
        run = subprocess.run(
            [sys.executable, "-IB", str(CHECK), "funded", "init", "--ledger-dir", str(self.root)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=True,
        )
        response = json.loads(run.stdout)
        self.assertEqual(response["decision"], "initialized")
        return response["ledgerId"]

    def call(self, action="reserve", data=None):
        packet = self.data if data is None else data
        args = [sys.executable, "-IB", str(CHECK), "funded", action, "--ledger-dir", str(self.root)]
        for k, v in packet["scope"].items():
            args.extend(("--" + k, v))
        p = subprocess.run(args, input=json.dumps(packet), capture_output=True, text=True)
        self.assertFalse(p.stderr, p.stderr)
        result = json.loads(p.stdout)
        self.assertEqual(p.returncode, 3 if result["decision"] == "hold" else 0)
        return result

    def receipt(self, job="job-a", cost=20):
        return {
            "job": job,
            "requestSha256": "b" * 64,
            "provider": "anthropic",
            "organization": "org-example",
            "grant": "cycle-one",
            "product": self.scope["product"],
            "model": self.scope["model"],
            "reference": "provider-" + job,
            "outcome": "succeeded",
            "terminalVerified": True,
            "outputVerified": True,
            "outputSha256": "a" * 64,
            "costVerified": True,
            "actualMicros": cost,
            "usage": {
                "input_tokens": 21,
                "output_tokens": 9,
                "cache_read_input_tokens": 5,
                "cache_creation_input_tokens": 7,
            },
        }

    def test_aliases_and_distinct_confirmed_pools(self):
        self.data["routes"] = [{**self.route, "grant": None} for _ in range(6)]
        self.assertEqual(self.call()["reason"], "funding-unknown")
        self.pool["balanceMicros"] = 0
        self.data["routes"].append(self.route)
        self.assertEqual(self.call()["reason"], "zero-balance")
        self.pool.update(balanceMicros=100, verifiedAt=self.now + 1)
        self.assertEqual(self.call(), {"decision": "reserved", "route": 6})
        self.scope["workload"] = "job-b"
        self.data["routes"].append(dict(self.route))
        self.data["pools"].append(dict(self.pool))
        self.assertEqual(self.call()["reason"], "insufficient-funds")
        self.data["routes"].append({**self.route, "grant": "cycle-two"})
        self.data["pools"].append({**self.pool, "grant": "cycle-two"})
        self.assertEqual(self.call(), {"decision": "reserved", "route": 8})

    def test_terms_coverage_authority_and_deadline(self):
        for index, (change, expected) in enumerate(
            (
                ({"expiresAt": self.now - 1}, "expiry"),
                ({"expiresAt": self.data["finishBy"]}, "expiry"),
                ({"verifiedAt": self.now - 500000}, "funding-unknown"),
                ({"kind": "unknown"}, "funding-unknown"),
                ({"products": ["other"]}, "coverage"),
                ({"linkedOrganization": "other"}, "coverage"),
                ({"verified": False}, "funding-unknown"),
                ({"balanceMicros": False}, "funding-unknown"),
            )
        ):
            with self.subTest(fields=list(change)):
                self.data["pools"] = [{**self.pool, "verifiedAt": self.now + index, **change}]
                self.assertEqual(self.call()["reason"], expected)
        self.data["pools"] = [self.pool]
        self.data["useful"] = False
        self.assertEqual(self.call()["decision"], "hold")
        self.data["useful"] = True
        self.data["exclusiveFunding"] = False
        self.assertEqual(self.call()["decision"], "hold")
        self.data["exclusiveFunding"] = True
        self.pool.update(kind="purchased", verifiedAt=self.now + 100)
        del self.pool["linkedOrganization"]
        self.assertEqual(self.call()["decision"], "reserved")
        self.scope.update(workload="job-b", product="interactive-claude-code")
        self.route["product"] = self.scope["product"]
        self.pool["products"].append(self.scope["product"])
        self.data["maxCostMicros"] = 10
        self.assertEqual(self.call()["decision"], "hold")

    def test_concurrency_retry_and_actual_attribution(self):
        other = copy.deepcopy(self.data)
        other["scope"]["workload"] = "job-b"
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda p: self.call(data=p), [self.data, other]))
        self.assertCountEqual([r["decision"] for r in results], ["reserved", "hold"])
        winner, loser = (
            (self.data, other) if results[0]["decision"] == "reserved" else (other, self.data)
        )
        self.assertEqual(self.call(data=winner)["reason"], "already-reserved")
        rec = self.receipt(winner["scope"]["workload"])
        for change in (
            {"provider": "other"},
            {"requestSha256": "c" * 64},
            {"model": "wrong"},
            {"organization": "other"},
            {"outcome": "pending"},
            {"costVerified": False},
            {"terminalVerified": False},
            {"outputSha256": "invalid"},
            {"outputVerified": False},
            {"usage": {"input_tokens": 1}},
        ):
            winner["receipt"] = {**rec, **change}
            self.assertEqual(self.call("reconcile", winner)["decision"], "hold")
            self.assertEqual(self.call(data=loser)["reason"], "insufficient-funds")
        winner["receipt"] = rec
        self.assertEqual(self.call("reconcile", winner)["decision"], "reconciled")
        self.assertEqual(self.call("reconcile", winner)["decision"], "reconciled")
        winner["receipt"] = {**rec, "actualMicros": 1}
        self.assertEqual(self.call("reconcile", winner)["reason"], "conflicting-receipt")
        self.assertEqual(self.call(data=loser)["decision"], "reserved")

    def test_batch_matches_workload_and_settles_terminal_outcomes(self):
        self.data["maxCostMicros"] = 40
        self.scope["product"] = self.route["product"] = "message-batches"
        for job in ("a", "b"):
            self.scope["workload"] = job
            self.assertEqual(self.call()["decision"], "reserved")
        for job, outcome in (("b", "expired"), ("a", "succeeded")):
            self.scope["workload"] = job
            r = self.receipt(job, 0 if outcome == "expired" else 10)
            r.update(custom_id="wrong", outcome=outcome)
            self.data["receipt"] = r
            self.assertEqual(self.call("reconcile")["decision"], "hold")
            r["custom_id"] = job
            if outcome == "expired":
                r.pop("model")
                r.pop("usage")
                r.pop("outputVerified")
            self.assertEqual(self.call("reconcile")["decision"], "reconciled")
            self.assertEqual(self.call()["reason"], "already-reserved")

    def test_fresh_billing_snapshot_and_cache_attribution(self):
        self.assertEqual(self.call()["decision"], "reserved")
        receipt = self.receipt(cost=30)
        self.data["receipt"] = receipt
        self.assertEqual(self.call("reconcile")["decision"], "reconciled")
        self.scope["workload"] = "job-b"
        self.data["maxCostMicros"] = 70
        self.pool.update(verifiedAt=self.now + 1, balanceMicros=70)
        self.assertEqual(self.call()["reason"], "insufficient-funds")  # debit not yet reflected
        self.pool.update(verifiedAt=self.now + 2, reflectedCharges={receipt["reference"]: 29})
        self.assertEqual(self.call()["reason"], "conflicting-balance")
        self.pool.update(verifiedAt=self.now + 3, reflectedCharges={receipt["reference"]: 30})
        self.assertEqual(self.call()["decision"], "reserved")  # do not deduct confirmed cost twice
        self.scope["workload"] = "job-c"
        self.pool.update(verifiedAt=self.now + 1, balanceMicros=1000)
        self.assertEqual(self.call()["reason"], "conflicting-balance")
        with closing(sqlite3.connect(self.root / "funding.sqlite3")) as db, db:
            usage, cost, output = db.execute(
                "SELECT usage,cost,output FROM jobs WHERE job=?", ("job-a",)
            ).fetchone()
        self.assertEqual(json.loads(usage), receipt["usage"])
        self.assertEqual((cost, output), (30, receipt["outputSha256"]))

    def test_grant_cannot_be_replayed_into_another_or_missing_ledger(self):
        database = self.root / "funding.sqlite3"
        alias = self.root / "second-name"
        os.link(database, alias)
        try:
            self.assertEqual(self.call(), {"decision": "hold", "reason": "ledger"})
        finally:
            alias.unlink()
        if WIN32:
            # No credential, no provider request. Exercise real NTFS alias
            # and ACL denials before trying the same grant against the ledger.
            original = self.root
            junction = original.parent / f"junction-{uuid.uuid4().hex}"
            make_junction(junction, original)
            try:
                self.root = junction
                self.assertEqual(self.call(), {"decision": "hold", "reason": "ledger"})
            finally:
                self.root = original
                junction.rmdir()
            journal = database.with_name(database.name + "-journal")
            os.link(database, journal)
            try:
                self.assertEqual(self.call(), {"decision": "hold", "reason": "ledger"})
            finally:
                journal.unlink()
        self.assertEqual(self.call()["decision"], "reserved")
        self.assertEqual(self.call("init")["decision"], "hold")
        original = self.root
        other = original / "other"
        other.mkdir(mode=0o700)
        shutil.copy2(original / "funding.sqlite3", other / "funding.sqlite3")
        self.root = other
        self.scope["workload"] = "job-b"
        self.data["maxCostMicros"] = 10
        self.assertEqual(self.call()["decision"], "hold")
        self.data["ledgerDirectory"] = str(other)
        self.assertEqual(self.call()["decision"], "hold")
        self.root = original
        self.data["ledgerDirectory"] = str(original)
        (original / "funding.sqlite3").rename(original / "unavailable")
        self.assertEqual(self.call()["decision"], "hold")
        self.assertFalse((original / "funding.sqlite3").exists())
        generation = self.initialize()
        self.assertEqual(self.call()["decision"], "hold")  # same path, different ledger generation
        if WIN32:
            self.data["ledgerId"] = generation
            expose_to_everyone(database)
            self.assertEqual(self.call(), {"decision": "hold", "reason": "ledger"})

    def test_other_approved_product_and_unproven_credential(self):
        self.scope["product"] = self.route["product"] = "managed-agents"
        self.pool["products"] = ["managed-agents"]
        self.route["grantBound"] = False
        self.assertEqual(self.call()["decision"], "hold")
        self.route["grantBound"] = True
        self.route["billingSurface"] = "interactive"
        self.assertEqual(self.call()["decision"], "hold")
        self.route["billingSurface"] = "claude-platform"
        self.assertEqual(self.call()["decision"], "reserved")
