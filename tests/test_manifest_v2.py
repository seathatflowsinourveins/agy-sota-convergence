"""Stdlib unittest suite for the 18-gate SOTA Convergence Manifest sealer & verifier.

Tests live 18/18 verification on the sealed repository manifest plus 17 isolated
temp-directory adversarial mutations that must all fail closed (exit code 1),
and isolated zero-secret host ecosystem hygiene scorecard validation.
"""

from __future__ import annotations

import contextlib
import copy
import errno
import hashlib
import importlib.util
import io
import itertools
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib
import unittest
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
RETIRING_SELECTOR_ALIASES = (
    "gemini-pro-orchestrator-argon",
    "Orchestrator (Argon)",
    "gemini_3_8_flash",
    "gemini_3_8_flash_high",
)


def _load_verifier_module() -> Any:
    script_path = REPO_ROOT / "scripts" / "verify_manifest.py"
    spec = importlib.util.spec_from_file_location("verify_manifest", script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load spec for {script_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vm: Any = _load_verifier_module()


def _run_quiet(fn: Any, *args: Any, **kwargs: Any) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        rc = fn(*args, **kwargs)
    return int(rc), buf.getvalue()


class TestCompoundingManifestV2(unittest.TestCase):
    """Verify live 18/18 pass, isolated adversarial mutation rejections, and CI/AST/hygiene parity."""

    def _copy_repo_to_temp(self) -> tuple[tempfile.TemporaryDirectory[str], Path, Path, Path]:
        td = tempfile.TemporaryDirectory()
        troot = Path(td.name)
        for rel_file in (
            "AGENTS.md",
            "LICENSE",
            "SECURITY.md",
            ".gitleaks.toml",
            ".gitignore",
            "orca.yaml",
            "Makefile",
            "pyproject.toml",
            "mise.toml",
            "UPSTREAM.md",
            "upstream-map.toml",
            "zensical.toml",
        ):
            shutil.copy2(REPO_ROOT / rel_file, troot / rel_file)
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "scratch")
        # Copy only owned public .agents subtrees/files (never ignored scratch/ or arbitrary local state)
        (troot / ".agents").mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / ".agents" / "hooks.json", troot / ".agents" / "hooks.json")
        for sub in ("rules", "schemas", "scripts", "skills", "templates"):
            shutil.copytree(REPO_ROOT / ".agents" / sub, troot / ".agents" / sub, ignore=ignore)
        shutil.copytree(REPO_ROOT / ".github", troot / ".github", ignore=ignore)
        shutil.copytree(REPO_ROOT / "docs", troot / "docs", ignore=ignore)
        shutil.copytree(REPO_ROOT / "plugins", troot / "plugins", ignore=ignore)
        shutil.copytree(REPO_ROOT / "scripts", troot / "scripts", ignore=ignore)
        shutil.copytree(REPO_ROOT / "templates", troot / "templates", ignore=ignore)
        shutil.copytree(REPO_ROOT / "workflows", troot / "workflows", ignore=ignore)
        (troot / "manifest").mkdir(parents=True, exist_ok=True)
        tmp_manifest = troot / "manifest" / "compounding_manifest.v2.json"
        tmp_schema = troot / "manifest" / "compounding_manifest.v2.schema.json"
        shutil.copy2(vm.DEFAULT_MANIFEST, tmp_manifest)
        shutil.copy2(vm.DEFAULT_SCHEMA, tmp_schema)
        # Ensure temp copies remain writable even when REPO_ROOT is read-only (chmod -R a-w sandbox)
        for root_dir, dirs, files in os.walk(troot):
            root_path = Path(root_dir)
            root_path.chmod(root_path.stat().st_mode | 0o200)
            for name in (*dirs, *files):
                entry = root_path / name
                if not entry.is_symlink():
                    entry.chmod(entry.stat().st_mode | 0o200)
        return td, troot, tmp_manifest, tmp_schema

    def test_00_live_manifest_passes_18_of_18_gates(self) -> None:
        rc, out = _run_quiet(vm.run_verify, vm.DEFAULT_MANIFEST, vm.DEFAULT_SCHEMA, REPO_ROOT)
        self.assertEqual(rc, 0, msg=out)
        self.assertIn("CHECKS    : 18/18 passed", out)
        self.assertIn("RESULT    : VERIFIED PASS", out)

    def test_agy_cli_pin_matches_clean_install_instructions(self) -> None:
        manifest = json.loads(vm.DEFAULT_MANIFEST.read_text(encoding="utf-8"))
        version = manifest["surfaces"]["antigravity_cli"]["version_github_and_local"]
        registry = manifest["clean_install_registry"]
        entry = next(e for e in registry["entries"] if e["id"] == "l2_agy_cli")
        self.assertEqual(entry["pinned_version"], version)
        self.assertEqual(
            entry["official_url"],
            f"https://github.com/google-antigravity/antigravity-cli/releases/tag/{version}",
        )
        self.assertEqual(entry["install_command"], f"mise use -g agy@{version}")
        self.assertEqual(
            entry["verify_command"],
            'agy_version=$(agy --version) && python3 -c \'import re,sys; m=re.fullmatch(r"(\\d+)\\.(\\d+)\\.(\\d+)",sys.argv[1]); sys.exit(0 if m and tuple(map(int,m.groups()))>=tuple(map(int,sys.argv[2].split("."))) else 1)\' "$agy_version" 1.5.22 && agy acp --help',
        )
        registry_doc = "docs/clean-install-registry.md"
        self.assertEqual(registry["registry_doc"], registry_doc)
        doc = (REPO_ROOT / registry_doc).read_text(encoding="utf-8")
        row = next(line for line in doc.splitlines() if line.startswith("| **Antigravity CLI ("))
        _, _, pin, install, verify, _, url = row.strip("|").split("|")
        self.assertTrue(pin.strip().startswith(f"`{version}` "))
        self.assertIn(f"`{entry['install_command']}`", install)
        self.assertEqual(verify.strip(), f"`{entry['verify_command']}`")
        self.assertEqual(url.strip(), f"`{entry['official_url']}`")
        workstation = next(line for line in doc.splitlines() if line.startswith("| **`agy`**"))
        _, local, registry_pin, _ = workstation.strip("|").split("|")
        self.assertTrue(local.strip().startswith(f"`{version}` "))
        self.assertEqual(registry_pin.strip(), f"`{version}`")

    def test_01_tampered_manifest_sha256_fails(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
            data["integrity"]["sha256"] = "0" * 64
            tmp_manifest.write_text(json.dumps(data), encoding="utf-8")
            rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc, 1, msg=out)
            self.assertIn("[10][FAIL] sha256_integrity_seal", out)
        finally:
            td.cleanup()

    def test_02_tampered_adr_file_byte_fails(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
            adr0 = troot / data["adr_governance"]["adrs"][0]["file"]
            adr0.write_text(
                adr0.read_text(encoding="utf-8") + "\n<!-- tamper -->\n", encoding="utf-8"
            )
            rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc, 1, msg=out)
            self.assertIn("[12][FAIL] adr_files_sha256_parity", out)
        finally:
            td.cleanup()

    def test_03_missing_adr_file_fails(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
            adr0 = troot / data["adr_governance"]["adrs"][0]["file"]
            adr0.unlink()
            rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc, 1, msg=out)
            self.assertIn("[11][FAIL] adr_12_bounded_bijection_and_madr4", out)
        finally:
            td.cleanup()

    def test_04_missing_madr4_section_fails_even_after_reseal(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
            adr0 = troot / data["adr_governance"]["adrs"][0]["file"]
            adr0.write_text(
                adr0.read_text(encoding="utf-8").replace("### Confirmation", "### Removed"),
                encoding="utf-8",
            )
            rc, out = _run_quiet(vm.run_seal, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc, 1, msg=out)
            self.assertIn("[11][FAIL] adr_12_bounded_bijection_and_madr4", out)
        finally:
            td.cleanup()

    def test_05_retiring_nov30_hyphenated_slug_fails(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
            data["surfaces"]["antigravity_sdk"]["default_model"] = "claude-sonnet-4-6"
            tmp_manifest.write_text(json.dumps(data), encoding="utf-8")
            rc, out = _run_quiet(vm.run_seal, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc, 1, msg=out)
            self.assertIn("[04][FAIL] zero_retiring_nov30_models_active", out)
        finally:
            td.cleanup()

    def test_06_latest_pin_in_clean_install_registry_fails(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
            data["clean_install_registry"]["entries"][1]["pinned_version"] = "latest"
            tmp_manifest.write_text(json.dumps(data), encoding="utf-8")
            rc, out = _run_quiet(vm.run_seal, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc, 1, msg=out)
            self.assertIn("[05][FAIL] zero_unpinned_placeholders", out)
            self.assertIn("[13][FAIL] clean_install_registry_coverage", out)
        finally:
            td.cleanup()

    def test_07_layer_disjoint_overlap_fails(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
            dup = data["layers"][0]["owns_exclusively"][0]
            data["layers"][1]["owns_exclusively"].append(dup)
            tmp_manifest.write_text(json.dumps(data), encoding="utf-8")
            rc, out = _run_quiet(vm.run_seal, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc, 1, msg=out)
            self.assertIn("[03][FAIL] disjoint_L0_L10_layers", out)
        finally:
            td.cleanup()

    def test_08_tilde_deny_path_fails(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
            data["security_invariants"]["standing_deny_rules_baseline"].append("read_file(~/.ssh)")
            tmp_manifest.write_text(json.dumps(data), encoding="utf-8")
            rc, out = _run_quiet(vm.run_seal, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc, 1, msg=out)
            self.assertIn("[08][FAIL] security_and_sandbox_invariants", out)
        finally:
            td.cleanup()

    def test_09_agy_linux_bubblewrap_claim_fails(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
            data["security_invariants"]["os_sandbox_primitives"]["linux"] = "bubblewrap"
            tmp_manifest.write_text(json.dumps(data), encoding="utf-8")
            rc, out = _run_quiet(vm.run_seal, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc, 1, msg=out)
            self.assertIn("[08][FAIL] security_and_sandbox_invariants", out)
        finally:
            td.cleanup()

    def test_10_unexpected_schema_property_fails(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            data = copy.deepcopy(json.loads(tmp_manifest.read_text(encoding="utf-8")))
            data["undocumented_root_key"] = True
            tmp_manifest.write_text(json.dumps(data), encoding="utf-8")
            rc, out = _run_quiet(vm.run_seal, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc, 1, msg=out)
            self.assertIn("[02][FAIL] schema_validation", out)
        finally:
            td.cleanup()

    def test_11_bloated_agents_md_fails(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            # Exceed >45 lines
            (troot / "AGENTS.md").write_text(
                "\n".join(f"line {i}" for i in range(50)), encoding="utf-8"
            )
            rc1, out1 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc1, 1, msg=out1)
            self.assertIn("[15][FAIL] repo_hygiene_and_anti_bloat_ratchet", out1)

            # Exceed >1,600 chars in <=10 lines
            (troot / "AGENTS.md").write_text("x" * 1650 + "\n", encoding="utf-8")
            rc2, out2 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc2, 1, msg=out2)
            self.assertIn("[15][FAIL] repo_hygiene_and_anti_bloat_ratchet", out2)
        finally:
            td.cleanup()

    def test_12_overlong_skill_description_fails(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            skill_md = troot / ".agents" / "skills" / "sota-convergence-audit" / "SKILL.md"
            overlong = "a" * 1050
            skill_md.write_text(
                f"---\nname: sota-convergence-audit\ndescription: {overlong}\n---\n\n# Audit\n",
                encoding="utf-8",
            )
            rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc, 1, msg=out)
            self.assertIn("[15][FAIL] repo_hygiene_and_anti_bloat_ratchet", out)
        finally:
            td.cleanup()

    def test_13_ecosystem_hygiene_scorecard_is_zero_secret_and_valid(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            agents_root = fake_home / ".agents"
            gemini_cfg = fake_home / ".gemini" / "config"
            (agents_root / "skills" / "demo-skill").mkdir(parents=True)
            (gemini_cfg / "skills").mkdir(parents=True)
            (fake_home / ".gemini" / "antigravity" / "mcp" / "demo-mcp").mkdir(parents=True)

            charter = agents_root / "AGENTS.md"
            charter.write_text(
                "# Charter\n\n1. Stay concise and fail closed.\n",
                encoding="utf-8",
            )
            (fake_home / ".gemini" / "GEMINI.md").symlink_to(charter)
            (agents_root / "skills" / "demo-skill" / "SKILL.md").write_text(
                "---\nname: demo-skill\ndescription: Use when testing isolated scorecard.\n---\n\n# Demo\n",
                encoding="utf-8",
            )
            (gemini_cfg / "skills" / "demo-skill").symlink_to(agents_root / "skills" / "demo-skill")
            (gemini_cfg / "hooks.json").write_text(
                json.dumps(
                    {
                        "sota-security-policy": {
                            "enabled": True,
                            "PreToolUse": [
                                {
                                    "matcher": "*",
                                    "hooks": [
                                        {
                                            "type": "command",
                                            "command": "python3 guard.py",
                                        }
                                    ],
                                }
                            ],
                        }
                    }
                ),
                encoding="utf-8",
            )
            (fake_home / ".gemini" / "antigravity" / "mcp" / "demo-mcp" / "tool_a.json").write_text(
                '{"name":"tool_a","description":"demo"}\n', encoding="utf-8"
            )

            proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"),
                    "--json",
                    "--strict",
                    "--home",
                    str(fake_home),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["schema_version"], "1.1.0")
            self.assertFalse(payload["security_boundary"]["secrets_accessed"])
            self.assertEqual(payload["summary"]["status"], "PASS")
            self.assertEqual(payload["summary"]["total_findings"], 0)

            sc = payload["context_manifest_scorecard"]
            self.assertEqual(sc["global_charter"]["html_comment_chars"], 0)
            self.assertTrue(sc["global_charter"]["within_45L_1600c"])
            self.assertEqual(sc["global_skills"]["count"], 1)
            self.assertEqual(sc["mcp_cached_servers"], {"demo-mcp": 1})
            self.assertEqual(sc["mcp_total_cached_tools"], 1)
            self.assertGreater(sc["total_startup_context_est_tokens"], 0)

            audit_path = REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"
            spec = importlib.util.spec_from_file_location("audit_ecosystem_hygiene", audit_path)
            self.assertIsNotNone(spec)
            assert spec is not None and spec.loader is not None
            hygiene = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(hygiene)

            env_path = fake_home / ".env"
            env_local_path = fake_home / ".env.local"
            self.assertIs(hygiene._is_forbidden_path(env_path), True)
            self.assertIs(hygiene._is_forbidden_path(env_local_path), True)
            with (
                mock.patch.object(
                    Path, "read_text", side_effect=AssertionError("disk read attempted")
                ),
                mock.patch.object(
                    Path, "read_bytes", side_effect=AssertionError("disk read attempted")
                ),
            ):
                with self.assertRaises(PermissionError):
                    hygiene._safe_read_text(env_path)
                with self.assertRaises(PermissionError):
                    hygiene._safe_sha256_prefix(env_path)

    def test_13b_ecosystem_hygiene_passes_without_custom_global_pretool_hook(self) -> None:
        for mode in ("no_hooks_file", "orca_telemetry_only"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as td:
                fake_home = Path(td)
                agents_root = fake_home / ".agents"
                gemini_cfg = fake_home / ".gemini" / "config"
                (agents_root / "skills" / "demo-skill").mkdir(parents=True)
                (gemini_cfg / "skills").mkdir(parents=True)
                charter = agents_root / "AGENTS.md"
                charter.write_text("# Charter\n\n1. Native sandbox first.\n", encoding="utf-8")
                (fake_home / ".gemini" / "GEMINI.md").symlink_to(charter)
                (agents_root / "skills" / "demo-skill" / "SKILL.md").write_text(
                    "---\nname: demo-skill\ndescription: Use when testing native sandbox mode.\n---\n\n# Demo\n",
                    encoding="utf-8",
                )
                (gemini_cfg / "skills" / "demo-skill").symlink_to(
                    agents_root / "skills" / "demo-skill"
                )
                if mode == "orca_telemetry_only":
                    (gemini_cfg / "hooks.json").write_text(
                        json.dumps(
                            {
                                "orca-status": {
                                    "enabled": True,
                                    "PreToolUse": [
                                        {
                                            "matcher": "*",
                                            "hooks": [
                                                {"type": "command", "command": "true"},
                                            ],
                                        }
                                    ],
                                }
                            }
                        ),
                        encoding="utf-8",
                    )

                proc = subprocess.run(
                    [
                        sys.executable,
                        str(REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"),
                        "--json",
                        "--strict",
                        "--home",
                        str(fake_home),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)
                payload = json.loads(proc.stdout)
                self.assertEqual(payload["summary"]["status"], "PASS")
                self.assertEqual(payload["summary"]["total_findings"], 0)
                self.assertFalse(payload["hooks"]["has_security_pretool_gate"])
                self.assertTrue(payload["hooks"]["native_sandbox_assumed"])

    def test_13c_unreadable_hooks_json_fails_closed(self) -> None:
        # On all OSes, a directory at hooks.json triggers OSError (IsADirectoryError on POSIX,
        # PermissionError on Windows NTFS); on POSIX we additionally test chmod(0o000).
        modes = ("dir_unreadable",) if os.name == "nt" else ("chmod_000", "dir_unreadable")
        for mode in modes:
            with self.subTest(unreadable_mode=mode), tempfile.TemporaryDirectory() as td:
                fake_home = Path(td)
                agents_root = fake_home / ".agents"
                gemini_cfg = fake_home / ".gemini" / "config"
                (agents_root / "skills" / "demo-skill").mkdir(parents=True)
                (gemini_cfg / "skills").mkdir(parents=True)
                charter = agents_root / "AGENTS.md"
                charter.write_text("# Charter\n\n1. Native sandbox first.\n", encoding="utf-8")
                (fake_home / ".gemini" / "GEMINI.md").symlink_to(charter)
                (agents_root / "skills" / "demo-skill" / "SKILL.md").write_text(
                    "---\nname: demo-skill\ndescription: Use when testing fail-closed hooks.\n---\n\n# Demo\n",
                    encoding="utf-8",
                )
                (gemini_cfg / "skills" / "demo-skill").symlink_to(
                    agents_root / "skills" / "demo-skill"
                )
                hooks_file = gemini_cfg / "hooks.json"
                if mode == "chmod_000":
                    hooks_file.write_text('{"orca-status": {"enabled": true}}\n', encoding="utf-8")
                    hooks_file.chmod(0o000)
                else:
                    hooks_file.mkdir()
                try:
                    proc = subprocess.run(
                        [
                            sys.executable,
                            str(REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"),
                            "--json",
                            "--strict",
                            "--home",
                            str(fake_home),
                        ],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                finally:
                    if mode == "chmod_000" and hooks_file.exists():
                        hooks_file.chmod(0o600)
                self.assertEqual(proc.returncode, 1, msg=proc.stderr or proc.stdout)
                payload = json.loads(proc.stdout)
                self.assertEqual(payload["summary"]["status"], "WARN")
                self.assertGreaterEqual(payload["summary"]["severity_counts"]["HIGH"], 1)
                self.assertFalse(payload["hooks"]["native_sandbox_assumed"])
                codes = {f["code"] for f in payload["findings"]}
                self.assertIn("HOOKS_JSON_UNREADABLE", codes)

    def test_13d_skillspector_global_baseline_template_schema_v2(self) -> None:
        bl = REPO_ROOT / ".agents" / "templates" / "skillspector.global-baseline.yaml"
        self.assertTrue(bl.is_file(), msg="Missing SkillSpector Schema v2 global baseline template")
        raw = bl.read_bytes()
        self.assertLessEqual(len(raw), 2 * 1024 * 1024)
        text = raw.decode("utf-8")
        self.assertRegex(text, r"(?m)^version:\s*2\s*$")
        self.assertRegex(text, r'(?m)^scanner_version:\s*"[0-9]+\.[0-9]+\.[0-9]+"\s*$')
        rules_block, fp_block = text.split("\nrules:\n", 1)[1].split("\nfingerprints:\n", 1)
        rules = rules_block.split("\n  - id:")
        entries = [r for r in rules if r.strip()]
        self.assertGreaterEqual(len(entries), 12)
        for entry in entries:
            self.assertIn("path:", entry)
            self.assertIn("message:", entry)
            self.assertIn("reason:", entry)
        self.assertIn("*VALIDATION-AND-REPORTING.md (partial)*", rules_block)
        fps = [f for f in fp_block.split("\n  - hash:") if f.strip()]
        self.assertEqual(len(fps), 5)
        for fp in fps:
            self.assertRegex(fp, r'"sha256:[0-9a-f]{64}"')
            self.assertIn("rule_id:", fp)
            self.assertIn("file:", fp)
            self.assertIn("reason:", fp)

    def test_14_unmapped_runtime_py_fails_gate_16(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            (troot / "scripts" / "rogue_unmapped.py").write_text(
                '"""Unmapped script."""\nprint("rogue")\n', encoding="utf-8"
            )
            rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc, 1, msg=out)
            self.assertIn("[16][FAIL] upstream_registry_and_map_parity", out)
        finally:
            td.cleanup()

    def test_14b_full_tracked_py_provenance_git_ls_files_and_consumer_templates_fail_closed(
        self,
    ) -> None:
        manifest = json.loads(vm.DEFAULT_MANIFEST.read_text(encoding="utf-8"))
        gate_name, gate_ok, gate_msg = vm.check_upstream_registry_and_map_parity(
            manifest, REPO_ROOT
        )
        self.assertEqual(gate_name, "upstream_registry_and_map_parity")
        self.assertTrue(gate_ok, msg=gate_msg)
        self.assertIn("9 adapters + 3 plugin mirrors + 5 consumer_templates = 17/17", gate_msg)

        umap = tomllib.loads((REPO_ROOT / "upstream-map.toml").read_text(encoding="utf-8"))
        tpls = {e["path"]: e for e in umap["consumer_templates"]}
        self.assertEqual(
            set(tpls),
            {
                "templates/consumers/dspy_gepa_optimize.py",
                "templates/consumers/durable_pydantic_dbos.py",
                "templates/consumers/inspect_multiturn_eval.py",
                "templates/consumers/marimo_duckdb_research.py",
                "templates/consumers/otel_genai_routing.py",
            },
        )
        self.assertEqual(tpls["templates/consumers/dspy_gepa_optimize.py"]["adr"], "ADR-0011")
        self.assertEqual(tpls["templates/consumers/durable_pydantic_dbos.py"]["adr"], "ADR-0008")
        self.assertEqual(tpls["templates/consumers/inspect_multiturn_eval.py"]["adr"], "ADR-0011")
        self.assertEqual(tpls["templates/consumers/marimo_duckdb_research.py"]["adr"], "ADR-0011")
        self.assertEqual(tpls["templates/consumers/otel_genai_routing.py"]["adr"], "ADR-0012")

        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            git_bin = shutil.which("git")
            self.assertIsNotNone(git_bin, msg="git binary required for git ls-files -z tests")
            assert git_bin is not None
            git_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            subprocess.run(
                [git_bin, "init", "-q"],
                cwd=troot,
                env=git_env,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                [git_bin, "add", "."],
                cwd=troot,
                env=git_env,
                check=True,
                capture_output=True,
                text=True,
            )
            # Positive: clean git-tracked tree passes Gate [16] and all 18/18 gates via git ls-files -z
            rc_ok, out_ok = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc_ok, 0, msg=out_ok)
            self.assertIn("17/17 tracked non-test .py exact 1:1 bijection", out_ok)

            # Negative 1: unmapped tracked non-test .py anywhere (incl. non-test file under tests/) fails Gate [16]
            for rel_rogue in (
                "misc/rogue_unmapped.py",
                "templates/consumers/unmapped_tpl.py",
                "plugins/agy-sota-practice/scripts/rogue_mirror.py",
                "tests/sneaky_helper.py",
            ):
                rogue = troot / rel_rogue
                rogue.parent.mkdir(parents=True, exist_ok=True)
                rogue.write_text('"""Rogue."""\n', encoding="utf-8")
                subprocess.run([git_bin, "add", rel_rogue], cwd=troot, env=git_env, check=True)
                _, ok_r, msg_r = vm.check_upstream_registry_and_map_parity(manifest, troot)
                self.assertFalse(ok_r, msg=f"Failed to block unmapped tracked {rel_rogue}")
                self.assertIn(rel_rogue, msg_r)
                subprocess.run(
                    [git_bin, "rm", "-qf", rel_rogue], cwd=troot, env=git_env, check=True
                )

            # Negative 2: byte-drifted plugin mirror fails Gate [16] directly
            mirror = troot / "plugins/agy-sota-practice/scripts/cross_session_hooks.py"
            orig_mirror = mirror.read_bytes()
            mirror.write_bytes(orig_mirror + b"\n# drift\n")
            _, ok_m, msg_m = vm.check_upstream_registry_and_map_parity(manifest, troot)
            self.assertFalse(ok_m, msg="Failed to block drifted plugin mirror in Gate [16]")
            self.assertIn("plugin mirror byte-parity drift", msg_m)
            mirror.write_bytes(orig_mirror)

            # Negative 3-5: invalid adr, unknown upstream_winners, and non-OSI downstream SPDX fail Gate [16]
            umap_path = troot / "upstream-map.toml"
            orig_umap = umap_path.read_text(encoding="utf-8")
            for label, mutated, needle in (
                (
                    "invalid_template_adr",
                    orig_umap.replace('adr = "ADR-0008"', 'adr = "ADR-0099"', 1),
                    "invalid adr",
                ),
                (
                    "unknown_template_winner",
                    orig_umap.replace('["l9_inspect_ai"]', '["l9_fake_winner"]', 1),
                    "unknown upstream winner",
                ),
                (
                    "proprietary_downstream_spdx",
                    orig_umap.replace(
                        'spdx = "Apache-2.0"\nofficial_url = "https://pypi.org/project/marimo/0.26.1/"',
                        'spdx = "Proprietary"\nofficial_url = "https://pypi.org/project/marimo/0.26.1/"',
                        1,
                    ),
                    "non-OSI SPDX",
                ),
            ):
                self.assertNotEqual(mutated, orig_umap, msg=f"Mutation {label} was a no-op")
                umap_path.write_text(mutated, encoding="utf-8")
                _, ok_u, msg_u = vm.check_upstream_registry_and_map_parity(manifest, troot)
                self.assertFalse(ok_u, msg=f"Failed to block {label}")
                self.assertIn(needle, msg_u, msg=f"Wrong diagnostic for {label}: {msg_u}")
            umap_path.write_text(orig_umap, encoding="utf-8")

            # Negative 6: git ls-files -z failure or missing git fails closed
            failed_proc = subprocess.CompletedProcess(
                args=["git", "ls-files", "-z"], returncode=128, stdout="", stderr="fatal"
            )
            with mock.patch.object(vm.subprocess, "run", return_value=failed_proc):
                _, ok_g1, msg_g1 = vm.check_upstream_registry_and_map_parity(manifest, troot)
            self.assertFalse(ok_g1, msg="Failed closed check on git ls-files rc=128")
            self.assertIn("git ls-files -z failed", msg_g1)

            with mock.patch.object(vm.shutil, "which", return_value=None):
                _, ok_g2, msg_g2 = vm.check_upstream_registry_and_map_parity(manifest, troot)
            self.assertFalse(ok_g2, msg="Failed closed check when git binary is unavailable")
            self.assertIn("git unavailable", msg_g2)
        finally:
            td.cleanup()

    def test_15_missing_upstream_winner_and_orca_default_tabs_fail(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            upstream_md = troot / "UPSTREAM.md"
            original_upstream = upstream_md.read_text(encoding="utf-8")
            stripped_lines = [
                ln for ln in original_upstream.splitlines() if "`l10_zensical`" not in ln
            ]
            upstream_md.write_text("\n".join(stripped_lines) + "\n", encoding="utf-8")
            rc1, out1 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc1, 1, msg=out1)
            self.assertIn("[16][FAIL] upstream_registry_and_map_parity", out1)

            # Restore UPSTREAM.md and test forbidden defaultTabs key in orca.yaml
            upstream_md.write_text(original_upstream, encoding="utf-8")
            orca_yaml = troot / "orca.yaml"
            orca_yaml.write_text(
                orca_yaml.read_text(encoding="utf-8") + "\ndefaultTabs:\n  - name: invalid\n",
                encoding="utf-8",
            )
            rc2, out2 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc2, 1, msg=out2)
            self.assertIn("[17][FAIL] repo_scaffolding_and_portal_integrity", out2)
        finally:
            td.cleanup()

    def test_16_unpinned_workflow_uses_or_missing_harden_runner_fails_gate_17(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            wf_path = troot / ".github" / "workflows" / "sota-docs-pages.yml"
            original_wf = wf_path.read_text(encoding="utf-8")

            # Mutation A: replace 40-char SHA checkout pin with floating @v4 tag
            unpinned_wf = original_wf.replace(
                "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1",
                "actions/checkout@v4",
            )
            self.assertNotEqual(unpinned_wf, original_wf)
            wf_path.write_text(unpinned_wf, encoding="utf-8")
            rc1, out1 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc1, 1, msg=out1)
            self.assertIn("[17][FAIL] repo_scaffolding_and_portal_integrity", out1)

            # Mutation B: strip step-security/harden-runner from workflow
            no_harden = "\n".join(
                ln for ln in original_wf.splitlines() if "step-security/harden-runner" not in ln
            )
            wf_path.write_text(no_harden + "\n", encoding="utf-8")
            rc2, out2 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc2, 1, msg=out2)
            self.assertIn("[17][FAIL] repo_scaffolding_and_portal_integrity", out2)
        finally:
            td.cleanup()

    def test_17_plugin_contract_violations_fail_gate_18(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            plugin_root = troot / "plugins" / "agy-sota-practice"

            skill = plugin_root / "skills/cross-session-handoff"
            for rel in (
                "references/dispatch.md",
                "scripts/dispatch_route.py",
                "scripts/seal_checkpoint.py",
            ):
                path = skill / rel
                original = path.read_bytes()
                path.write_bytes(original + b"\n# /home/fixture/work/\n")
                rc, output = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
                self.assertEqual(rc, 1, msg=output)
                self.assertIn(f"{rel}: contains workstation/brain path leak", output)
                path.unlink()
                rc, output = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
                self.assertIn(f"{rel}: missing or unsafe bundled file", output)
                self.assertEqual(rc, 1)
                path.write_bytes(original)

            # Mutation A: flip opt-in hooks.json group to enabled=true
            hooks_path = plugin_root / "hooks.json"
            orig_hooks = hooks_path.read_text(encoding="utf-8")
            hooks_path.write_text(
                orig_hooks.replace('"enabled": false', '"enabled": true', 1), encoding="utf-8"
            )
            rc1, out1 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc1, 1, msg=out1)
            self.assertIn("[18][FAIL] agy_practice_plugin_and_zero_wrapper_contract", out1)
            hooks_path.write_text(orig_hooks, encoding="utf-8")

            # Mutation B: add forbidden shadow hooks/hooks.json
            shadow_hooks = plugin_root / "hooks" / "hooks.json"
            shadow_hooks.parent.mkdir(parents=True, exist_ok=True)
            shadow_hooks.write_text("{}\n", encoding="utf-8")
            rc2, out2 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc2, 1, msg=out2)
            self.assertIn("[18][FAIL] agy_practice_plugin_and_zero_wrapper_contract", out2)
            shutil.rmtree(shadow_hooks.parent)

            # Mutation C: add forbidden always-on rules/AGENTS.md
            always_on = plugin_root / "rules" / "AGENTS.md"
            always_on.write_text("# Bloated always-on rule\n", encoding="utf-8")
            rc3, out3 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc3, 1, msg=out3)
            self.assertIn("[18][FAIL] agy_practice_plugin_and_zero_wrapper_contract", out3)
            always_on.unlink()

            # Mutation D: byte-drift packaged pre_tool_fail_closed.py
            pkg_hook = plugin_root / "scripts" / "pre_tool_fail_closed.py"
            orig_hook = pkg_hook.read_text(encoding="utf-8")
            pkg_hook.write_text(orig_hook + "\n# drift\n", encoding="utf-8")
            rc4, out4 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc4, 1, msg=out4)
            self.assertIn("[18][FAIL] agy_practice_plugin_and_zero_wrapper_contract", out4)
            pkg_hook.write_text(orig_hook, encoding="utf-8")

            # Mutation E: grant write tool to read-only adr-steward subagent
            steward = plugin_root / "agents" / "adr-steward.md"
            orig_steward = steward.read_text(encoding="utf-8")
            steward.write_text(
                orig_steward.replace("  - send_message", "  - send_message\n  - write_file"),
                encoding="utf-8",
            )
            rc5, out5 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc5, 1, msg=out5)
            self.assertIn("[18][FAIL] agy_practice_plugin_and_zero_wrapper_contract", out5)

            steward.write_text(
                orig_steward.replace("model: pro", "model: claude-sonnet-4-6"), encoding="utf-8"
            )
            rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc, 1, msg=out)
            self.assertIn("adr-steward.md: retiring model", out)
        finally:
            td.cleanup()

    def test_18_meta_harness_wrapper_in_config_fails_gate_18(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            pyproj = troot / "pyproject.toml"
            orig_pyproj = pyproj.read_text(encoding="utf-8")
            pyproj.write_text(
                orig_pyproj + "\n# forbidden wrapper: oh-my-claudecode\n", encoding="utf-8"
            )
            rc1, out1 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc1, 1, msg=out1)
            self.assertIn("[18][FAIL] agy_practice_plugin_and_zero_wrapper_contract", out1)
            pyproj.write_text(orig_pyproj, encoding="utf-8")

            orca_yaml = troot / "orca.yaml"
            orca_yaml.write_text(
                orca_yaml.read_text(encoding="utf-8") + "\n# oh-my-antigravity\n",
                encoding="utf-8",
            )
            rc2, out2 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc2, 1, msg=out2)
            self.assertIn("[18][FAIL] agy_practice_plugin_and_zero_wrapper_contract", out2)
        finally:
            td.cleanup()

    def test_19_multi_hour_cadence_semantic_mutations_fail_gate_07(self) -> None:
        mutations: list[tuple[str, Any]] = [
            (
                "same_vendor_reviewer",
                lambda d: d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0].__setitem__(
                    "reviewer_provider", "codex"
                ),
            ),
            (
                "invalid_cron_bounds",
                lambda d: d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0].__setitem__(
                    "trigger_cron", "99 * * * *"
                ),
            ),
            (
                "forbidden_profile_flag",
                lambda d: d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0].__setitem__(
                    "extra_agent_args", "-p sol --model gpt-6.2-sol"
                ),
            ),
            (
                "opencode_extra_agent_args",
                lambda d: (
                    d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0].__setitem__(
                        "provider", "opencode"
                    ),
                    d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0].__setitem__(
                        "extra_agent_args", "--model claude-fable-5-2"
                    ),
                ),
            ),
            (
                "duplicate_cycle_id",
                lambda d: d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][1].__setitem__(
                    "id",
                    d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0]["id"],
                ),
            ),
            (
                "host_scope_deployment_mismatch",
                lambda d: d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][4].__setitem__(
                    "deployment_state", "active_mac"
                ),
            ),
            (
                "bare_eval_gate_command",
                lambda d: d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][4].__setitem__(
                    "gate_command", "skillevaluator tier3 && inspect eval"
                ),
            ),
            (
                "targetless_tier3_evaluate_gate_command",
                lambda d: d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][4].__setitem__(
                    "gate_command", "skillevaluator tier3 evaluate --env-mode docker"
                ),
            ),
            (
                "tier3_wrong_output_dir_flag",
                lambda d: d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][4].__setitem__(
                    "gate_command",
                    "skillevaluator tier3 .agents/skills/sota-convergence-audit --output-dir /tmp/x",
                ),
            ),
            (
                "whitespace_only_gate_command",
                lambda d: d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0].__setitem__(
                    "gate_command", "   "
                ),
            ),
            (
                "cycles_null_no_typeerror",
                lambda d: d["compounding_flywheel"]["multi_hour_cadence"].__setitem__(
                    "cycles", None
                ),
            ),
            (
                "empty_model_value",
                lambda d: d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0].__setitem__(
                    "extra_agent_args", "--model="
                ),
            ),
            (
                "duplicate_model_flag",
                lambda d: d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0].__setitem__(
                    "extra_agent_args", "--model gpt-6.2-sol -m gpt-6.2-astra"
                ),
            ),
            (
                "disallowed_codex_config_key",
                lambda d: d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0].__setitem__(
                    "extra_agent_args", "--model gpt-6.2-sol -c approval_policy=never"
                ),
            ),
            (
                "oversized_cron_step",
                lambda d: d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0].__setitem__(
                    "trigger_cron", "*/60 * * * *"
                ),
            ),
            (
                "impossible_calendar_date_feb31",
                lambda d: d["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0].__setitem__(
                    "trigger_cron", "0 0 31 2 *"
                ),
            ),
            (
                "missing_cadence_on_v3_3",
                lambda d: d["compounding_flywheel"].pop("multi_hour_cadence", None),
            ),
        ]
        for label, mutate in mutations:
            with self.subTest(mutation=label):
                td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
                try:
                    data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
                    mutate(data)
                    tmp_manifest.write_text(json.dumps(data), encoding="utf-8")
                    rc, out = _run_quiet(vm.run_seal, tmp_manifest, tmp_schema, troot)
                    self.assertEqual(rc, 1, msg=f"{label}:\n{out}")
                    self.assertIn("[07][FAIL] compounding_7_stages_and_ratchets", out)
                finally:
                    td.cleanup()

    def test_20_schema_backward_compat_for_v3_2_without_cadence(self) -> None:
        with self.subTest(case="v3_2_1_without_cadence"):
            td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
            try:
                data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
                data["metadata"]["manifest_version"] = "3.2.1"
                data["metadata"]["schema_version"] = "2.1.0"
                data["compounding_flywheel"].pop("multi_hour_cadence", None)
                tmp_manifest.write_text(json.dumps(data), encoding="utf-8")
                rc, out = _run_quiet(vm.run_seal, tmp_manifest, tmp_schema, troot)
                self.assertEqual(rc, 0, msg=out)
                self.assertIn("[02][PASS] schema_validation: 0 errors", out)
                self.assertIn("[07][PASS] compounding_7_stages_and_ratchets", out)
            finally:
                td.cleanup()

        with self.subTest(case="orca_valid_cron_and_codex_config_alias"):
            td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
            try:
                data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
                cycle0 = data["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0]
                cycle0["trigger_cron"] = "5/15 8-18/2 * * MON-FRI"
                cycle0["extra_agent_args"] = (
                    f"--model={cycle0['model']} --config model_reasoning_effort=xhigh"
                )
                tmp_manifest.write_text(json.dumps(data), encoding="utf-8")
                rc, out = _run_quiet(vm.run_seal, tmp_manifest, tmp_schema, troot)
                self.assertEqual(rc, 0, msg=out)
                self.assertIn("[07][PASS] compounding_7_stages_and_ratchets", out)
            finally:
                td.cleanup()

    def test_21_rogue_adr_0013_on_disk_fails_gate_11(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            rogue = troot / "docs" / "adrs" / "ADR-0013-rogue-unbounded.md"
            rogue.write_text("# ADR-0013: Rogue\n", encoding="utf-8")
            rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc, 1, msg=out)
            self.assertIn("[11][FAIL] adr_12_bounded_bijection_and_madr4", out)
        finally:
            td.cleanup()

    def test_22_adversarial_cron_gate_command_vendor_model_and_active_noesis(self) -> None:
        # 1. Non-ASCII & 4301-digit cron expressions must return False cleanly (no ValueError)
        for bad_cron in (
            "² * * * *",
            "*/² * * * *",
            "٣ * * * *",
            "１５ * * * *",
            ("9" * 4301) + " * * * *",
        ):
            with self.subTest(bad_cron=bad_cron[:20]):
                self.assertFalse(vm._is_valid_5field_cron(bad_cron))

        # 2. gate_command shell wrapper & operator bypasses must fail Gate [07]
        for bad_gate in (
            "env skillevaluator tier3 .agents/skills/sota-convergence-audit --results-dir /tmp/x",
            "bash scripts/check.sh || true",
            "true | skillevaluator tier3 .agents/skills/sota-convergence-audit --results-dir /tmp/x",
            "FOO=1 bash scripts/check.sh",
            "timeout 60 bash scripts/check.sh",
            "bash scripts/check.sh; true",
            "bash scripts/check.sh && $(id)",
            "bash scripts/check.sh |& sh",
            "bash scripts/check.sh &> /tmp/pwn",
            "bash scripts/check.sh &>> /tmp/pwn",
            "bash scripts/check.sh 2>&1",
            "bash scripts/check.sh <<< 'hi'",
            "bash scripts/check.sh >| /tmp/pwn",
        ):
            with self.subTest(bad_gate=bad_gate):
                errs = vm._validate_gate_command(bad_gate, "cycle_test")
                self.assertTrue(errs, msg=f"Expected rejection for {bad_gate!r}")

        # 3. extra_agent_args vendor-model cross-check, --add-dir, invalid effort, flag-prefixed value
        arg_cases = [
            (
                "cross_vendor_agy_claude_vs_claude",
                "antigravity",
                "--model claude-fable-5-2 --effort high",
                "claude-fable-5-2",
                "high",
                "claude",
            ),
            (
                "claude_root_add_dir",
                "claude",
                "--model claude-fable-5-2 --effort high --add-dir /",
                "claude-fable-5-2",
                "high",
                "codex",
            ),
            (
                "invalid_effort_banana",
                "claude",
                "--model claude-fable-5-2 --effort banana",
                "claude-fable-5-2",
                "high",
                "codex",
            ),
            (
                "flag_prefixed_equals_value",
                "claude",
                "--model=--dangerously-skip-permissions --effort high",
                "claude-fable-5-2",
                "high",
                "codex",
            ),
            (
                "empty_extra_args_codex",
                "codex",
                "",
                "gpt-6.2-sol",
                "xhigh",
                "claude",
            ),
        ]
        for label, prov, extra, mod_id, eff, rev in arg_cases:
            with self.subTest(arg_case=label):
                errs = vm._validate_extra_agent_args(
                    prov,
                    extra,
                    "cycle_test",
                    expected_model=mod_id,
                    expected_effort=eff,
                    reviewer_provider=rev,
                )
                self.assertTrue(errs, msg=f"Expected rejection for {label}")

        # 4. active_noesis accepted for noesis_remote host_scope
        live_data = json.loads(vm.DEFAULT_MANIFEST.read_text(encoding="utf-8"))
        for cycle in live_data["compounding_flywheel"]["multi_hour_cadence"]["cycles"]:
            if cycle["host_scope"] == "noesis_remote":
                cycle["deployment_state"] = "active_noesis"
        self.assertEqual(vm._validate_multi_hour_cadence(live_data), [])

    def test_23_upstream_version_spdx_install_cmd_orca_yaml_and_atomic_seal(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            # A. UPSTREAM.md version drift fails Gate [16]
            upstream_md = troot / "UPSTREAM.md"
            orig_up = upstream_md.read_text(encoding="utf-8")
            upstream_md.write_text(orig_up.replace("`0.17.7`", "`0.17.5`", 1), encoding="utf-8")
            rc1, out1 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc1, 1, msg=out1)
            self.assertIn("[16][FAIL] upstream_registry_and_map_parity", out1)
            upstream_md.write_text(orig_up, encoding="utf-8")

            # B. Unquoted parenthesized prose in install_command fails Gate [16]
            self.assertIsNotNone(
                vm._check_install_command_shell_hygiene(
                    "npx -y @maximhq/bifrost@1.6.3 (strictly API-key only)"
                )
            )
            self.assertIsNone(
                vm._check_install_command_shell_hygiene(
                    "npx -y @maximhq/bifrost@1.6.3 --transport-version v2.7.0"
                )
            )
            self.assertTrue(vm._is_secret_path(Path("codex-auth.json")))
            self.assertTrue(vm._is_secret_path(Path("oauth_auth.json")))
            self.assertFalse(vm._is_secret_path(Path("plugin.json")))

            # C. Unknown top-level key and unknown scripts subkey in orca.yaml fail Gate [17]
            orca_yaml = troot / "orca.yaml"
            orig_orca = orca_yaml.read_text(encoding="utf-8")
            orca_yaml.write_text(orig_orca + "\nunknownTopKey: true\n", encoding="utf-8")
            rc2, out2 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc2, 1, msg=out2)
            self.assertIn("[17][FAIL] repo_scaffolding_and_portal_integrity", out2)

            orca_yaml.write_text(orig_orca + "\n  deploy: echo nope\n", encoding="utf-8")
            rc3, out3 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc3, 1, msg=out3)
            self.assertIn("[17][FAIL] repo_scaffolding_and_portal_integrity", out3)
            orca_yaml.write_text(orig_orca, encoding="utf-8")

            # D. --seal verifies in memory BEFORE writing to disk (broken manifest stays untouched)
            data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
            data["undocumented_root_key"] = True
            data["integrity"]["sha256"] = "0" * 64
            tmp_manifest.write_text(json.dumps(data), encoding="utf-8")
            before_bytes = tmp_manifest.read_bytes()
            rc_seal, out_seal = _run_quiet(vm.run_seal, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc_seal, 1, msg=out_seal)
            self.assertEqual(tmp_manifest.read_bytes(), before_bytes)
        finally:
            td.cleanup()

    def test_24_hygiene_auditor_blocks_forbidden_symlinks_and_upstream_skill_dir(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            ssh_dir = fake_home / ".ssh"
            ssh_dir.mkdir(parents=True)
            secret_key = ssh_dir / "id_ed25519"
            secret_key.write_text("PRIVATE_SSH_KEY_SENTINEL_NEVER_READ\n", encoding="utf-8")

            evil_skill = fake_home / ".agents" / "skills" / "evil-link"
            evil_skill.mkdir(parents=True)
            (evil_skill / "SKILL.md").symlink_to(secret_key)

            upstream_skill = fake_home / ".agents" / "skills" / "upstream"
            upstream_skill.mkdir(parents=True)
            (upstream_skill / "SKILL.md").write_text(
                "---\nname: upstream\ndescription: skipped safely\n---\n", encoding="utf-8"
            )

            proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"),
                    "--json",
                    "--strict",
                    "--home",
                    str(fake_home),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)
            self.assertNotIn("PRIVATE_SSH_KEY_SENTINEL_NEVER_READ", proc.stdout)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["skills"]["unique_user_skills"], 0)

    def test_25_programmatic_sloc_cap_ratchet_in_gate_15(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            hook = troot / ".agents" / "scripts" / "pre_tool_fail_closed.py"
            hook.write_text(
                hook.read_text(encoding="utf-8")
                + "\n"
                + "\n".join(f"x_{i} = {i}" for i in range(250)),
                encoding="utf-8",
            )
            rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc, 1, msg=out)
            self.assertIn("[15][FAIL] repo_hygiene_and_anti_bloat_ratchet", out)
        finally:
            td.cleanup()

    def test_26_duplicate_orca_yaml_keys_fail_gate_17(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            orca_yaml = troot / "orca.yaml"
            orig_orca = orca_yaml.read_text(encoding="utf-8")

            # Mutation A: duplicate top-level key fails Gate [17]
            orca_yaml.write_text(
                orig_orca + "\nsetupAgentStartupPolicy: wait-for-setup\n",
                encoding="utf-8",
            )
            rc1, out1 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc1, 1, msg=out1)
            self.assertIn("[17][FAIL] repo_scaffolding_and_portal_integrity", out1)
            self.assertIn("duplicate top-level key", out1)

            # Mutation B: duplicate scripts subkey fails Gate [17]
            orca_yaml.write_text(
                "setupAgentStartupPolicy: wait-for-setup\n"
                "scripts:\n"
                "  setup: echo a\n"
                "  setup: echo b\n",
                encoding="utf-8",
            )
            rc2, out2 = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc2, 1, msg=out2)
            self.assertIn("[17][FAIL] repo_scaffolding_and_portal_integrity", out2)
            self.assertIn("duplicate scripts subkey", out2)
        finally:
            td.cleanup()

    def test_27_orca_yaml_required_lifecycle_keys_and_string_types_gate_17(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            orca_yaml = troot / "orca.yaml"
            bad_cases: list[tuple[str, str, str]] = [
                (
                    "missing_policy",
                    "scripts:\n  setup: mise install\n  archive: rm -rf .cache\n",
                    "setupAgentStartupPolicy",
                ),
                (
                    "missing_scripts_setup",
                    "setupAgentStartupPolicy: wait-for-setup\nscripts:\n  archive: rm -rf .cache\n",
                    "scripts.setup",
                ),
                (
                    "missing_scripts_archive",
                    "setupAgentStartupPolicy: wait-for-setup\nscripts:\n  setup: mise install\n",
                    "scripts.archive",
                ),
                (
                    "invalid_policy_value",
                    "setupAgentStartupPolicy: invalid-policy\n"
                    "scripts:\n  setup: mise install\n  archive: rm -rf .cache\n",
                    "setupAgentStartupPolicy",
                ),
                (
                    "empty_setup_value",
                    "setupAgentStartupPolicy: wait-for-setup\n"
                    'scripts:\n  setup: ""\n  archive: rm -rf .cache\n',
                    "scripts.setup",
                ),
                (
                    "non_string_archive_list",
                    "setupAgentStartupPolicy: wait-for-setup\n"
                    "scripts:\n  setup: mise install\n  archive: []\n",
                    "scripts.archive",
                ),
                (
                    "non_string_setup_bool",
                    "setupAgentStartupPolicy: wait-for-setup\n"
                    "scripts:\n  setup: true\n  archive: rm -rf .cache\n",
                    "scripts.setup",
                ),
                (
                    "non_string_archive_null",
                    "setupAgentStartupPolicy: wait-for-setup\n"
                    "scripts:\n  setup: mise install\n  archive: null\n",
                    "scripts.archive",
                ),
                (
                    "non_string_setup_int",
                    "setupAgentStartupPolicy: wait-for-setup\n"
                    "scripts:\n  setup: 123\n  archive: rm -rf .cache\n",
                    "scripts.setup",
                ),
                (
                    "empty_block_scalar",
                    "setupAgentStartupPolicy: wait-for-setup\n"
                    "scripts:\n  setup: |\n  archive: rm -rf .cache\n",
                    "scripts.setup",
                ),
            ]
            for label, content, expected_token in bad_cases:
                with self.subTest(case=label):
                    orca_yaml.write_text(content, encoding="utf-8")
                    rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
                    self.assertEqual(rc, 1, msg=f"{label}: expected FAIL, got:\n{out}")
                    self.assertIn("[17][FAIL] repo_scaffolding_and_portal_integrity", out)
                    self.assertIn(expected_token, out)

            # Valid block scalar and quoted strings must PASS Gate [17]
            orca_yaml.write_text(
                'setupAgentStartupPolicy: "start-immediately"\n'
                "scripts:\n"
                "  setup: |\n"
                "    mise install\n"
                "  archive: 'rm -rf .cache'\n",
                encoding="utf-8",
            )
            rc_ok, out_ok = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc_ok, 0, msg=out_ok)
            self.assertIn("[17][PASS] repo_scaffolding_and_portal_integrity", out_ok)
        finally:
            td.cleanup()

    def test_28_orca_yaml_sibling_indentation_and_structural_parity_gate_17(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            orca_yaml = troot / "orca.yaml"
            bad_indents: list[tuple[str, str]] = [
                (
                    "over_indented_sibling",
                    "setupAgentStartupPolicy: wait-for-setup\n"
                    "scripts:\n"
                    "  setup: mise install\n"
                    "    archive: rm -rf .cache\n",
                ),
                (
                    "under_indented_sibling",
                    "setupAgentStartupPolicy: wait-for-setup\n"
                    "scripts:\n"
                    "    setup: mise install\n"
                    "  archive: rm -rf .cache\n",
                ),
                (
                    "post_block_scalar_mismatched_sibling",
                    "setupAgentStartupPolicy: wait-for-setup\n"
                    "scripts:\n"
                    "  setup: |\n"
                    "    mise install\n"
                    "   archive: rm -rf .cache\n",
                ),
                (
                    "leading_indented_root_key",
                    "  setupAgentStartupPolicy: wait-for-setup\n"
                    "scripts:\n"
                    "  setup: mise install\n"
                    "  archive: rm -rf .cache\n",
                ),
                (
                    "tab_indentation",
                    "setupAgentStartupPolicy: wait-for-setup\n"
                    "scripts:\n"
                    "\tsetup: mise install\n"
                    "\tarchive: rm -rf .cache\n",
                ),
            ]
            for label, content in bad_indents:
                with self.subTest(case=label):
                    orca_yaml.write_text(content, encoding="utf-8")
                    rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
                    self.assertEqual(rc, 1, msg=f"{label}: expected FAIL, got:\n{out}")
                    self.assertIn("[17][FAIL] repo_scaffolding_and_portal_integrity", out)
                    # Stdlib structural parser directly must also reject every case
                    _doc, stdlib_errs = vm._load_orca_yaml_stdlib(content)
                    self.assertTrue(
                        vm._validate_orca_yaml_doc(_doc, list(stdlib_errs)),
                        msg=f"{label}: stdlib structural parser unexpectedly passed",
                    )

            # Consistent 4-space sibling indentation must PASS Gate [17]
            valid_4sp = (
                "setupAgentStartupPolicy: wait-for-setup\n"
                "scripts:\n"
                "    setup: mise install\n"
                "    archive: rm -rf .cache\n"
            )
            orca_yaml.write_text(valid_4sp, encoding="utf-8")
            rc_ok, out_ok = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc_ok, 0, msg=out_ok)
            self.assertIn("[17][PASS] repo_scaffolding_and_portal_integrity", out_ok)
        finally:
            td.cleanup()

    def test_29_makefile_skill_eval_and_sbom_fail_closed_exit_propagation(self) -> None:
        # Deterministic Makefile fail-closed contract checks run on all platforms (incl. Win32 without make)
        makefile_text = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
        self.assertRegex(makefile_text, r"(?m)^SHELL\s*:=\s*/bin/bash\s*$")
        sbom_m = re.search(r"(?ms)^sbom:\n((?:\t.*\n)+)", makefile_text)
        skill_eval_m = re.search(r"(?ms)^skill-eval:\n((?:\t.*\n)+)", makefile_text)
        self.assertIsNotNone(sbom_m, msg="Makefile missing sbom target")
        self.assertIsNotNone(skill_eval_m, msg="Makefile missing skill-eval target")
        assert sbom_m is not None and skill_eval_m is not None
        sbom_body = sbom_m.group(1)
        skill_eval_body = skill_eval_m.group(1)

        self.assertIn("@set -euo pipefail;", sbom_body)
        self.assertIn("syft dir:.", sbom_body)
        self.assertIn("osv-scanner scan source --no-resolve", sbom_body)
        self.assertNotIn("|| true", sbom_body)

        self.assertIn("@set -euo pipefail;", skill_eval_body)
        self.assertIn("skillevaluator tier1", skill_eval_body)
        self.assertIn("skillevaluator tier3 validate", skill_eval_body)
        self.assertIn("nemotron-3.5-embed:8b-q8_0", skill_eval_body)
        self.assertIn("embeddinggemma-2:740m-mxfp8", skill_eval_body)
        self.assertIn('elif [ -z "$${CI:-}" ]; then', skill_eval_body)
        self.assertIn("exit 1;", skill_eval_body)
        self.assertNotIn("|| true", skill_eval_body)

        if os.name == "nt" and shutil.which("make") is None:
            return

        with tempfile.TemporaryDirectory() as td:
            bin_dir = Path(td)
            for name in ("skillevaluator", "curl", "syft", "osv-scanner"):
                stub = bin_dir / name
                stub.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
                stub.chmod(0o755)
            base_path = f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}"

            # 1. make skill-eval must propagate non-zero exit when skillevaluator & curl fail
            for ci_val in ("", "true"):
                env = dict(os.environ, PATH=base_path)
                if ci_val:
                    env["CI"] = ci_val
                else:
                    env.pop("CI", None)
                proc = subprocess.run(
                    ["make", "-C", str(REPO_ROOT), "skill-eval"],
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(
                    proc.returncode,
                    0,
                    msg=f"make skill-eval swallowed failure (CI={ci_val!r}):\n{proc.stdout}\n{proc.stderr}",
                )

            # 2. Local make skill-eval must fail closed when skillevaluator passes but Ollama curl fails
            (bin_dir / "skillevaluator").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            env_local = dict(os.environ, PATH=base_path)
            env_local.pop("CI", None)
            proc_ollama = subprocess.run(
                ["make", "-C", str(REPO_ROOT), "skill-eval"],
                env=env_local,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(
                proc_ollama.returncode, 0, msg=proc_ollama.stdout + proc_ollama.stderr
            )

            # 3. Local make skill-eval must fail closed when Ollama /api/tags omits embeddinggemma-2:740m-mxfp8
            (bin_dir / "curl").write_text(
                '#!/bin/sh\nout=""\nwhile [ $# -gt 0 ]; do\n'
                '  if [ "$1" = "-o" ]; then out="$2"; shift 2; continue; fi\n'
                "  shift\ndone\n"
                'printf \'{"models":[{"name":"nemotron-3.5-embed:8b-q8_0"}]}\' > "$out"\n',
                encoding="utf-8",
            )
            (bin_dir / "curl").chmod(0o755)
            proc_missing_model = subprocess.run(
                ["make", "-C", str(REPO_ROOT), "skill-eval"],
                env=env_local,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(
                proc_missing_model.returncode,
                0,
                msg=proc_missing_model.stdout + proc_missing_model.stderr,
            )
            self.assertIn("embeddinggemma-2:740m-mxfp8", proc_missing_model.stderr)

            # 4. make sbom must propagate non-zero exit when syft fails
            proc_sbom = subprocess.run(
                ["make", "-C", str(REPO_ROOT), "sbom"],
                env=env_local,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(proc_sbom.returncode, 0, msg=proc_sbom.stdout + proc_sbom.stderr)

    def test_30_pyproject_python_pins_all_exact_and_gate_13_osv_parity(self) -> None:
        data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        runtime_deps = data.get("project", {}).get("dependencies", [])
        self.assertEqual(
            runtime_deps,
            [],
            msg="stdlib-only repo must keep [project].dependencies empty (reference pins live in [dependency-groups])",
        )
        pins: list[str] = [str(d).strip() for d in runtime_deps]
        for _grp, deps in sorted(data.get("dependency-groups", {}).items()):
            pins.extend(str(d).strip() for d in deps)
        pin_re = re.compile(r"^[A-Za-z0-9._-]+(?:\[[A-Za-z0-9._,-]+\])?==[^\s,;*]+$")
        self.assertGreaterEqual(len(pins), 14, msg=f"Expected >=14 Python pins, got {len(pins)}")
        for spec in pins:
            self.assertRegex(spec, pin_re, msg=f"Unpinned pyproject.toml spec: {spec!r}")

        check_sh = (REPO_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
        ci_wf = (REPO_ROOT / ".github" / "workflows" / "sota-convergence-gates.yml").read_text(
            encoding="utf-8"
        )
        for label, text in (("scripts/check.sh", check_sh), ("sota-convergence-gates.yml", ci_wf)):
            self.assertIn("osv-scanner scan source --no-resolve", text, msg=label)
            self.assertIn("requirements.txt", text, msg=label)
            self.assertIn("python-pins.cdx.json", text, msg=label)

    def test_31_gate2_zero_skip_ci_parity_strict_zizmor_and_gate12_dual_embed(self) -> None:
        # Zero skip decorators permitted across tests/
        for tf in sorted((REPO_ROOT / "tests").glob("test_*.py")):
            txt = tf.read_text(encoding="utf-8")
            self.assertNotRegex(
                txt,
                r"(?m)^\s*@unittest\.skip",
                msg=f"{tf.name} must not declare a unittest skip decorator (zero-skip parity policy)",
            )

        check_sh = (REPO_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
        ci_wf = (REPO_ROOT / ".github" / "workflows" / "sota-convergence-gates.yml").read_text(
            encoding="utf-8"
        )
        self.assertFalse(
            (REPO_ROOT / ".github" / "workflows" / "reusable-agy-sota-practice-gate.yml").exists(),
            msg="duplicated reusable-agy-sota-practice-gate.yml must remain deleted",
        )

        test_defs = sum(
            len(re.findall(r"(?m)^\s+def test_", tf.read_text(encoding="utf-8")))
            for tf in sorted((REPO_ROOT / "tests").glob("test_*.py"))
        )
        self.assertGreaterEqual(
            test_defs, 109, msg=f"Expected >=109 test definitions, found {test_defs}"
        )

        for label, text in (("scripts/check.sh", check_sh), ("sota-convergence-gates.yml", ci_wf)):
            self.assertIn("MIN_UNITTESTS=109", text, msg=label)
            self.assertIn("skipped=", text, msg=label)
            self.assertIn("zizmor", text, msg=label)
            self.assertIn("--strict-collection --offline .github/workflows/", text, msg=label)
        # Hosted CI also runs zizmor's online audits; a missing token is unknown, not a pass.
        online = ci_wf.split("Check pinned Actions against their official upstreams", 1)[1]
        online = online.split("\n      - name:", 1)[0]
        self.assertIn("GH_TOKEN: ${{ github.token }}", online)
        self.assertIn('[[ -z "${GH_TOKEN:-}" ]]', online)
        self.assertIn("exit 1", online)
        self.assertIn("uvx zizmor==1.33.1 --strict-collection .github/workflows/", online)
        self.assertNotIn("--offline", online)
        self.assertNotIn("--no-online-audits", online)
        self.assertNotIn("native-agent-stack/.github", ci_wf)
        self.assertNotIn("native-agent-stack/.github", check_sh)

        # Gate 12 must enforce fail-closed model presence + JSON coverage/severity for Nemotron + EmbeddingGemma
        self.assertIn("nemotron-3.5-embed:8b-q8_0", check_sh)
        self.assertIn("--threshold 0.75", check_sh)
        self.assertIn("embeddinggemma-2:740m-mxfp8", check_sh)
        self.assertIn("--threshold 0.88", check_sh)
        self.assertIn("verify_ollama_models", check_sh)
        self.assertIn("verify_sim_json", check_sh)
        self.assertIn("selected_count", check_sh)
        self.assertIn("indexed_count", check_sh)
        self.assertNotIn("if grep -Fq '\"embeddinggemma-2:740m-mxfp8\"'", check_sh)

    def test_32_gate12_ollama_missing_model_and_sim_coverage_fail_closed(self) -> None:
        check_sh = (REPO_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
        ollama_m = re.search(
            r"(?ms)^verify_ollama_models\(\)\s*\{.*?<<'PY'\n(.*?)\nPY\n\}", check_sh
        )
        sim_m = re.search(r"(?ms)^verify_sim_json\(\)\s*\{.*?<<'PY'\n(.*?)\nPY\n\}", check_sh)
        self.assertIsNotNone(
            ollama_m, msg="scripts/check.sh missing verify_ollama_models Python body"
        )
        self.assertIsNotNone(sim_m, msg="scripts/check.sh missing verify_sim_json Python body")
        assert ollama_m is not None and sim_m is not None
        ollama_py = ollama_m.group(1)
        sim_py = sim_m.group(1)

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            req = ("nemotron-3.5-embed:8b-q8_0", "embeddinggemma-2:740m-mxfp8")

            # 1. verify_ollama_models must PASS when both required models are present and FAIL CLOSED if either is missing
            ollama_cases = [
                ("both_present", {"models": [{"name": req[0]}, {"name": req[1]}]}, 0, ""),
                ("missing_gemma", {"models": [{"name": req[0]}]}, 1, req[1]),
                ("missing_nemotron", {"models": [{"name": req[1]}]}, 1, req[0]),
                ("empty_models", {"models": []}, 1, req[0]),
            ]
            for label, payload, want_rc, want_err in ollama_cases:
                with self.subTest(ollama_case=label):
                    tags_file = tmp / f"tags_{label}.json"
                    tags_file.write_text(json.dumps(payload), encoding="utf-8")
                    proc = subprocess.run(
                        [sys.executable, "-c", ollama_py, str(tags_file), *req],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(proc.returncode, want_rc, msg=proc.stderr or proc.stdout)
                    if want_err:
                        self.assertIn(want_err, proc.stderr)

            # 2. verify_sim_json must require selected_count == 4, indexed_count == 4, skipped_count == 0, and 0 med/high/crit
            def _make_sim_report(
                *,
                selected: object = 4,
                indexed: object = 4,
                skipped_manifests: object = 0,
                include_coverage: bool = True,
                medium: int = 0,
                high: int = 0,
                res_passed: bool = True,
            ) -> dict[str, Any]:
                details: list[dict[str, Any]] = []
                if include_coverage:
                    details.append(
                        {
                            "check": "collection_coverage",
                            "metadata": {
                                "selected_count": selected,
                                "indexed_count": indexed,
                                "skipped_count": skipped_manifests,
                            },
                        }
                    )
                return {
                    "overall_passed": True,
                    "total_errors": 0,
                    "total_skipped": 0,
                    "incomplete_scans": [],
                    "severity_counts": {"critical": 0, "high": high, "medium": medium, "low": 0},
                    "results": [
                        {
                            "validator": "Similarity Check",
                            "passed": res_passed,
                            "skipped": False,
                            "success_details": details,
                        }
                    ],
                }

            sim_cases = [
                ("exact_4_of_4", _make_sim_report(), 0, ""),
                ("selected_3", _make_sim_report(selected=3, indexed=4), 1, "collection_coverage"),
                ("indexed_3", _make_sim_report(selected=4, indexed=3), 1, "collection_coverage"),
                (
                    "skipped_manifest_1",
                    _make_sim_report(skipped_manifests=1),
                    1,
                    "collection_coverage",
                ),
                (
                    "missing_coverage",
                    _make_sim_report(include_coverage=False),
                    1,
                    "missing collection_coverage",
                ),
                ("medium_finding", _make_sim_report(medium=1), 1, "fail-closed similarity gate"),
                ("result_not_passed", _make_sim_report(res_passed=False), 1, "failed or skipped"),
            ]
            for label, report_obj, want_rc, want_err in sim_cases:
                with self.subTest(sim_case=label):
                    rdir = tmp / f"sim_{label}"
                    rdir.mkdir()
                    (rdir / "report.json").write_text(json.dumps(report_obj), encoding="utf-8")
                    proc = subprocess.run(
                        [sys.executable, "-c", sim_py, str(rdir), f"test-model@{label}", "4"],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(proc.returncode, want_rc, msg=proc.stderr or proc.stdout)
                    if want_err:
                        self.assertIn(want_err, proc.stderr)

            for report, expected in (
                (_make_sim_report(selected=10, indexed=10, medium=4), 0),
                (_make_sim_report(selected=10, indexed=10, medium=4, high=1), 1),
                (_make_sim_report(selected=10, indexed=9, medium=4), 1),
            ):
                rdir = tmp / "portable-similarity"
                rdir.mkdir(exist_ok=True)
                (rdir / "report.json").write_text(json.dumps(report), encoding="utf-8")
                proc = subprocess.run(
                    [
                        "bash",
                        str(REPO_ROOT / "scripts/check.sh"),
                        "--verify-sim-json",
                        str(rdir),
                        "bge-small",
                        "10",
                        "advisory-medium",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, expected, msg=proc.stderr)

    def test_33_gate12_verify_sim_json_rejects_missing_or_malformed_severity_counts(self) -> None:
        check_sh = (REPO_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
        sim_m = re.search(r"(?ms)^verify_sim_json\(\)\s*\{.*?<<'PY'\n(.*?)\nPY\n\}", check_sh)
        self.assertIsNotNone(sim_m, msg="scripts/check.sh missing verify_sim_json Python body")
        assert sim_m is not None
        sim_py = sim_m.group(1)

        def _base_report() -> dict[str, Any]:
            return {
                "overall_passed": True,
                "total_errors": 0,
                "total_skipped": 0,
                "incomplete_scans": [],
                "severity_counts": {"critical": 0, "high": 0, "medium": 0, "low": 0},
                "results": [
                    {
                        "validator": "Similarity Check",
                        "passed": True,
                        "skipped": False,
                        "success_details": [
                            {
                                "check": "collection_coverage",
                                "metadata": {
                                    "selected_count": 4,
                                    "indexed_count": 4,
                                    "skipped_count": 0,
                                },
                            }
                        ],
                    }
                ],
            }

        cases: list[tuple[str, dict[str, Any], int, str]] = [
            ("valid_all_four_keys", _base_report(), 0, ""),
        ]
        omitted = _base_report()
        omitted.pop("severity_counts")
        cases.append(("omitted_severity_counts", omitted, 1, "missing required 'severity_counts'"))

        for bad_label, bad_sev in (("null_sev", None), ("list_sev", []), ("int_sev", 0)):
            rep = _base_report()
            rep["severity_counts"] = bad_sev
            cases.append((bad_label, rep, 1, "missing required 'severity_counts'"))

        for key in ("critical", "high", "medium", "low"):
            rep = _base_report()
            rep["severity_counts"].pop(key)
            cases.append((f"missing_{key}", rep, 1, f"missing required key {key!r}"))

        for bad_label, key, val in (
            ("bool_false_medium", "medium", False),
            ("bool_true_low", "low", True),
            ("str_high", "high", "0"),
            ("neg_critical", "critical", -1),
        ):
            rep = _base_report()
            rep["severity_counts"][key] = val
            cases.append((bad_label, rep, 1, "must be a non-negative integer"))

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for label, report_obj, want_rc, want_err in cases:
                with self.subTest(severity_case=label):
                    rdir = tmp / f"sev_{label}"
                    rdir.mkdir()
                    (rdir / "report.json").write_text(json.dumps(report_obj), encoding="utf-8")
                    proc = subprocess.run(
                        [sys.executable, "-c", sim_py, str(rdir), f"test-model@{label}", "4"],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(proc.returncode, want_rc, msg=proc.stderr or proc.stdout)
                    if want_err:
                        self.assertIn(want_err, proc.stderr)

    def test_34_makefile_skill_eval_validates_similarity_json_fail_closed(self) -> None:
        makefile_text = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
        skill_eval_m = re.search(r"(?ms)^skill-eval:\n((?:\t.*\n)+)", makefile_text)
        self.assertIsNotNone(skill_eval_m, msg="Makefile missing skill-eval target")
        assert skill_eval_m is not None
        skill_eval_body = skill_eval_m.group(1)

        self.assertIn("--verify-ollama-models", skill_eval_body)
        self.assertIn('--verify-sim-json "$$tmp_dir/sim-nemotron"', skill_eval_body)
        self.assertIn('--verify-sim-json "$$tmp_dir/sim-gemma"', skill_eval_body)

        if os.name == "nt" and shutil.which("make") is None:
            return

        with tempfile.TemporaryDirectory() as td:
            bin_dir = Path(td)
            (bin_dir / "curl").write_text(
                '#!/bin/sh\nout=""\nwhile [ $# -gt 0 ]; do\n'
                '  if [ "$1" = "-o" ]; then out="$2"; shift 2; continue; fi\n'
                "  shift\ndone\n"
                'printf \'{"models":[{"name":"nemotron-3.5-embed:8b-q8_0"},'
                '{"name":"embeddinggemma-2:740m-mxfp8"}]}\' > "$out"\n',
                encoding="utf-8",
            )
            (bin_dir / "curl").chmod(0o755)
            stub_script = (
                "#!/usr/bin/env python3\n"
                "import os, pathlib, sys\n"
                "if len(sys.argv) > 1 and sys.argv[1] == 'similarity-check':\n"
                "    out_dir = pathlib.Path(sys.argv[sys.argv.index('-o') + 1])\n"
                "    out_dir.mkdir(parents=True, exist_ok=True)\n"
                "    (out_dir / 'report.json').write_text(os.environ['FAKE_SIM_JSON'], encoding='utf-8')\n"
                "sys.exit(0)\n"
            )
            (bin_dir / "skillevaluator").write_text(stub_script, encoding="utf-8")
            (bin_dir / "skillevaluator").chmod(0o755)
            base_path = f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}"

            valid_rep: dict[str, Any] = {
                "overall_passed": True,
                "total_errors": 0,
                "total_skipped": 0,
                "incomplete_scans": [],
                "severity_counts": {"critical": 0, "high": 0, "medium": 0, "low": 0},
                "results": [
                    {
                        "validator": "Similarity Check",
                        "passed": True,
                        "skipped": False,
                        "success_details": [
                            {
                                "check": "collection_coverage",
                                "metadata": {
                                    "selected_count": 5,
                                    "indexed_count": 5,
                                    "skipped_count": 0,
                                },
                            }
                        ],
                    }
                ],
            }
            med_rep = copy.deepcopy(valid_rep)
            med_rep["severity_counts"]["medium"] = 1
            omit_sev = copy.deepcopy(valid_rep)
            omit_sev.pop("severity_counts")
            low_cov = copy.deepcopy(valid_rep)
            low_cov["results"][0]["success_details"][0]["metadata"]["selected_count"] = 4

            for label, payload, want_rc in (
                ("medium_finding_rejected", med_rep, 1),
                ("missing_severity_counts_rejected", omit_sev, 1),
                ("coverage_4_of_5_rejected", low_cov, 1),
                ("valid_5_of_5_passes", valid_rep, 0),
            ):
                with self.subTest(make_skill_eval_case=label):
                    env = dict(os.environ, PATH=base_path, FAKE_SIM_JSON=json.dumps(payload))
                    env.pop("CI", None)
                    proc = subprocess.run(
                        ["make", "-C", str(REPO_ROOT), "skill-eval"],
                        env=env,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    if want_rc == 0:
                        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
                    else:
                        self.assertNotEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)

    def test_35_orca_yaml_worktree_schema_rejects_unknown_keys_and_bad_paths_gate_17(self) -> None:
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            orca_yaml = troot / "orca.yaml"
            base = (
                "setupAgentStartupPolicy: wait-for-setup\n"
                "scripts:\n"
                "  setup: mise install\n"
                "  archive: rm -rf .cache\n"
            )
            bad_cases: list[tuple[str, str, str]] = [
                (
                    "extra_worktree_description",
                    base + "worktree:\n  description: undocumented\n",
                    "unknown worktree subkey 'description'",
                ),
                (
                    "extra_worktree_sibling_key",
                    base + "worktree:\n  sharedDirectories:\n    - .cache\n  extraKey: nope\n",
                    "unknown worktree subkey 'extraKey'",
                ),
                (
                    "shared_dirs_not_list",
                    base + "worktree:\n  sharedDirectories: .cache\n",
                    "worktree.sharedDirectories",
                ),
                (
                    "shared_dirs_parent_traversal",
                    base + "worktree:\n  sharedDirectories:\n    - ../outside\n",
                    "worktree.sharedDirectories",
                ),
                (
                    "shared_dirs_abs_path",
                    base + "worktree:\n  sharedDirectories:\n    - /tmp/shared\n",
                    "worktree.sharedDirectories",
                ),
                (
                    "shared_dirs_git_dir",
                    base + "worktree:\n  sharedDirectories:\n    - .git\n",
                    "worktree.sharedDirectories",
                ),
            ]
            for label, content, expected_token in bad_cases:
                with self.subTest(worktree_case=label):
                    orca_yaml.write_text(content, encoding="utf-8")
                    rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
                    self.assertEqual(rc, 1, msg=f"{label}: expected FAIL, got:\n{out}")
                    self.assertIn("[17][FAIL] repo_scaffolding_and_portal_integrity", out)
                    self.assertIn(expected_token, out)
                    # Stdlib structural parser directly must also reject every case
                    _doc, stdlib_errs = vm._load_orca_yaml_stdlib(content)
                    self.assertTrue(
                        vm._validate_orca_yaml_doc(_doc, list(stdlib_errs)),
                        msg=f"{label}: stdlib parser unexpectedly passed",
                    )

            # Valid Orca 1.4.285 worktree.sharedDirectories passes both Gate [17] and stdlib parser
            valid_wt = base + "worktree:\n  sharedDirectories:\n    - .cache\n    - node_modules\n"
            orca_yaml.write_text(valid_wt, encoding="utf-8")
            rc_ok, out_ok = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc_ok, 0, msg=out_ok)
            self.assertIn("[17][PASS] repo_scaffolding_and_portal_integrity", out_ok)
            sdoc, serrs = vm._load_orca_yaml_stdlib(valid_wt)
            self.assertEqual(vm._validate_orca_yaml_doc(sdoc, list(serrs)), [])
        finally:
            td.cleanup()

    def test_36_canonical_reusable_workflow_delegation_and_fixture_excludes_scratch(self) -> None:
        self.assertFalse(
            (REPO_ROOT / ".github" / "workflows" / "reusable-agy-sota-practice-gate.yml").exists(),
            msg="duplicated local reusable workflow must remain deleted",
        )
        ci_text = (REPO_ROOT / ".github" / "workflows" / "sota-convergence-gates.yml").read_text(
            encoding="utf-8"
        )
        check_sh = (REPO_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
        self.assertNotIn(
            "native-agent-stack/.github",
            ci_text,
            msg="sota-convergence-gates.yml must not reference retired native-agent-stack/.github",
        )
        self.assertNotIn(
            "canonical-agy-practice",
            ci_text,
            msg="sota-convergence-gates.yml must not declare retired canonical-agy-practice job",
        )
        self.assertNotIn(
            "native-agent-stack/.github",
            check_sh,
            msg="scripts/check.sh SEALED_ACTION_PINS must not retain retired native-agent-stack/.github",
        )

        td, troot, _tmp_manifest, _tmp_schema = self._copy_repo_to_temp()
        try:
            # Verify _copy_repo_to_temp never copies .agents/scratch
            self.assertFalse((troot / ".agents" / "scratch").exists())
            # Verify Gate 17 passes with 2/2 consolidated workflows
            name, passed, detail = vm.check_repo_scaffolding_and_portal_integrity(troot)
            self.assertEqual(name, "repo_scaffolding_and_portal_integrity")
            self.assertTrue(passed, msg=detail)
            self.assertIn("2/2 workflows 40-char SHA-pinned", detail)
        finally:
            td.cleanup()

    def test_36b_workflow_hardening_empty_permissions_instruction_models_and_tilde_controls(
        self,
    ) -> None:
        """Preserve per-job unconditional harden-runner, empty top-level permissions, owned Markdown retired-model scan, and whitespace-tolerant tilde deny-rule checks after retiring external reusable gate."""

        def _audit_workflow_yaml(wf_text: str) -> list[str]:
            errors: list[str] = []
            lines = wf_text.splitlines()
            top_perm_idx: int | None = None
            jobs_idx: int | None = None
            for i, raw in enumerate(lines):
                if not raw.strip() or raw.lstrip().startswith("#"):
                    continue
                indent = len(raw) - len(raw.lstrip(" "))
                if indent == 0:
                    key = raw.split(":", 1)[0].strip()
                    if key == "permissions":
                        top_perm_idx = i
                    elif key == "jobs":
                        jobs_idx = i
            if top_perm_idx is None:
                errors.append("missing top-level permissions: {}")
            else:
                val = lines[top_perm_idx].split(":", 1)[1].split("#", 1)[0].strip()
                has_child = False
                for nxt in lines[top_perm_idx + 1 :]:
                    if not nxt.strip() or nxt.lstrip().startswith("#"):
                        continue
                    if (len(nxt) - len(nxt.lstrip(" "))) > 0:
                        has_child = True
                    break
                if val != "{}" or has_child:
                    errors.append(f"top-level permissions must be empty {{}}, got {val!r}")

            if jobs_idx is None:
                errors.append("missing top-level jobs block")
            else:
                job_blocks: list[tuple[str, list[str]]] = []
                cur_job: str | None = None
                cur_lines: list[str] = []
                job_indent: int | None = None
                for raw in lines[jobs_idx + 1 :]:
                    if not raw.strip() or raw.lstrip().startswith("#"):
                        continue
                    indent = len(raw) - len(raw.lstrip(" "))
                    if indent == 0:
                        break
                    if job_indent is None:
                        job_indent = indent
                    if indent == job_indent and ":" in raw:
                        if cur_job is not None:
                            job_blocks.append((cur_job, cur_lines))
                        cur_job = raw.split(":", 1)[0].strip()
                        cur_lines = []
                    elif cur_job is not None:
                        cur_lines.append(raw)
                if cur_job is not None:
                    job_blocks.append((cur_job, cur_lines))

                for jname, jlines in job_blocks:
                    prop_indent = (
                        min(len(ln) - len(ln.lstrip(" ")) for ln in jlines) if jlines else 0
                    )
                    has_runs_on = any(
                        (len(ln) - len(ln.lstrip(" "))) == prop_indent
                        and ln.strip().startswith("runs-on:")
                        for ln in jlines
                    )
                    if not has_runs_on:
                        continue
                    steps_pos = next(
                        (
                            idx
                            for idx, ln in enumerate(jlines)
                            if (len(ln) - len(ln.lstrip(" "))) == prop_indent
                            and ln.strip().startswith("steps:")
                        ),
                        None,
                    )
                    if steps_pos is None:
                        errors.append(f"job {jname!r} missing steps block")
                        continue
                    step_lines: list[str] = []
                    first_step_indent: int | None = None
                    for sln in jlines[steps_pos + 1 :]:
                        s_indent = len(sln) - len(sln.lstrip(" "))
                        if s_indent <= prop_indent:
                            break
                        stripped = sln.strip()
                        if first_step_indent is None:
                            if stripped.startswith("- "):
                                first_step_indent = s_indent
                                step_lines.append(stripped[2:].strip())
                            else:
                                break
                        else:
                            if s_indent == first_step_indent and stripped.startswith("- "):
                                break
                            if s_indent > first_step_indent:
                                step_lines.append(stripped)
                    if not step_lines:
                        errors.append(f"job {jname!r} has empty steps list")
                        continue
                    step_kv: dict[str, str] = {}
                    for entry in step_lines:
                        if ":" in entry and not entry.startswith("#"):
                            k, v = entry.split(":", 1)
                            step_kv[k.strip()] = v.split("#", 1)[0].strip().strip('"').strip("'")
                    uses_val = step_kv.get("uses", "")
                    if not vm.HARDEN_RUNNER_RE.match(uses_val):
                        errors.append(
                            f"job {jname!r} first step must be SHA-pinned step-security/harden-runner"
                        )
                    if "if" in step_kv:
                        errors.append(
                            f"job {jname!r} harden-runner step must be unconditional (no if:)"
                        )
                    coe = step_kv.get("continue-on-error")
                    if coe is not None and coe.lower() != "false":
                        errors.append(
                            f"job {jname!r} harden-runner step must not set continue-on-error={coe!r}"
                        )

            if importlib.util.find_spec("yaml") is not None:
                yaml_mod = importlib.import_module("yaml")
                doc = yaml_mod.safe_load(wf_text)
                if not isinstance(doc, dict) or doc.get("permissions") != {}:
                    errors.append("PyYAML: top-level permissions must be {}")
                for jname, jcfg in (doc.get("jobs") or {}).items():
                    if isinstance(jcfg, dict) and "runs-on" in jcfg:
                        steps = jcfg.get("steps") or []
                        if not steps or not isinstance(steps[0], dict):
                            errors.append(f"PyYAML: job {jname!r} missing first step")
                            continue
                        first = steps[0]
                        if not vm.HARDEN_RUNNER_RE.match(str(first.get("uses", ""))):
                            errors.append(f"PyYAML: job {jname!r} first step not harden-runner")
                        if "if" in first:
                            errors.append(f"PyYAML: job {jname!r} harden-runner has if:")
                        if first.get("continue-on-error") not in (None, False):
                            errors.append(
                                f"PyYAML: job {jname!r} harden-runner has continue-on-error"
                            )
            return errors

        # 1. All live workflows pass unconditionally
        wf_files = sorted((REPO_ROOT / ".github" / "workflows").glob("*.yml"))
        self.assertEqual(len(wf_files), 2)
        for wf in wf_files:
            self.assertEqual(
                _audit_workflow_yaml(wf.read_text(encoding="utf-8")),
                [],
                msg=f"{wf.name} failed supply-chain hardening/permissions audit",
            )

        # 2. Negative controls on docs workflow copy
        docs_wf = (REPO_ROOT / ".github" / "workflows" / "sota-docs-pages.yml").read_text(
            encoding="utf-8"
        )
        self.assertTrue(
            _audit_workflow_yaml(
                docs_wf.replace(
                    "      - name: Harden runner egress telemetry\n",
                    "      - name: Harden runner egress telemetry\n        continue-on-error: true\n",
                    1,
                )
            ),
            msg="continue-on-error: true on harden-runner must fail",
        )
        self.assertTrue(
            _audit_workflow_yaml(
                docs_wf.replace(
                    "      - name: Harden runner egress telemetry\n",
                    "      - name: Harden runner egress telemetry\n        if: ${{ always() }}\n",
                    1,
                )
            ),
            msg="conditional if: on harden-runner must fail",
        )
        self.assertTrue(
            _audit_workflow_yaml(
                docs_wf.replace(
                    "permissions: {}",
                    "permissions:\n  contents: read",
                    1,
                )
            ),
            msg="non-empty top-level permissions must fail",
        )
        self.assertTrue(
            _audit_workflow_yaml(
                docs_wf.rstrip("\n")
                + "\n\n  unhardened:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo hi\n"
            ),
            msg="second runner job without harden-runner must fail",
        )

        # 3. Owned Markdown instructions & plugin docs contain zero retiring Nov-30 models (+ negative control)
        def _scan_owned_md_for_retiring(root: Path) -> list[str]:
            targets = [
                root / "AGENTS.md",
                *sorted((root / ".agents" / "rules").glob("*.md")),
                *sorted((root / ".agents" / "skills").rglob("SKILL.md")),
                *sorted((root / "plugins" / "agy-sota-practice").rglob("*.md")),
                *sorted((root / "templates").glob("*.md")),
            ]
            hits: list[str] = []
            for path in targets:
                if path.is_file() and not vm._is_secret_path(path):
                    matches = vm.RETIRING_NOV30_RE.findall(path.read_text(encoding="utf-8"))
                    if matches:
                        hits.append(f"{path.relative_to(root).as_posix()}: {matches}")
            return hits

        self.assertEqual(_scan_owned_md_for_retiring(REPO_ROOT), [])

        # 4. Negative controls: retiring model in .agents/rules + whitespace before ~/ in owned deny rules
        td, troot, _tmp_manifest, _tmp_schema = self._copy_repo_to_temp()
        try:
            rule_md = troot / ".agents" / "rules" / "adr-and-manifest-gates.md"
            rule_md.write_text(
                rule_md.read_text(encoding="utf-8") + "\nUse claude-opus-4-6 for verification.\n",
                encoding="utf-8",
            )
            self.assertTrue(
                _scan_owned_md_for_retiring(troot),
                msg="retiring model in owned .agents/rules Markdown must be detected",
            )
            perm_json = troot / ".agents" / "templates" / "permissions.baseline.json"
            perm_json.write_text(
                perm_json.read_text(encoding="utf-8").replace(
                    '"deny": [',
                    '"deny": ["edit_file( ~/private/)", ',
                    1,
                ),
                encoding="utf-8",
            )
            _gname, ok_hyg, detail_hyg = vm.check_repo_hygiene_ratchet(troot)
            self.assertFalse(ok_hyg, msg="whitespace-prefixed tilde deny rule must fail Gate 15")
            self.assertIn("unexpanded tilde rule", detail_hyg)
        finally:
            td.cleanup()

    def test_37_gate_13_sbom_osv_multiset_rejects_equal_count_mismatch(self) -> None:
        check_sh = (REPO_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
        ci_yml = (REPO_ROOT / ".github" / "workflows" / "sota-convergence-gates.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("scripts/check.sh --verify-sbom-osv", ci_yml)
        m = re.search(
            r"verify_sbom_osv\(\) \{.*?<<'PY'\n(.*?)\nPY\n\}",
            check_sh,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(m, msg="scripts/check.sh missing verify_sbom_osv()")
        assert m is not None
        sbom_py = m.group(1)

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            req = tmp / "requirements.txt"
            req.write_text(
                "PyYAML==6.0.3\nast_grep_cli==0.51.3\nskillevaluator[tier2,tier3]==1.2.1\n",
                encoding="utf-8",
            )
            repo_sbom = tmp / "sbom.cdx.json"
            repo_sbom.write_text(
                json.dumps({"components": [{"purl": "pkg:github/actions/checkout@abc"}]}),
                encoding="utf-8",
            )

            def _run_case(
                py_comps: list[dict[str, str]], osv_pkgs: list[dict[str, Any]]
            ) -> subprocess.CompletedProcess[str]:
                py_f = tmp / "py.cdx.json"
                osv_f = tmp / "osv.json"
                py_f.write_text(json.dumps({"components": py_comps}), encoding="utf-8")
                osv_f.write_text(
                    json.dumps(
                        {
                            "results": [
                                {"source": {"type": "lockfile"}, "packages": osv_pkgs},
                                {
                                    "source": {"type": "sbom"},
                                    "packages": [
                                        {
                                            "package": {
                                                "name": "actions/checkout",
                                                "version": "abc",
                                                "purl": "pkg:github/actions/checkout@abc",
                                            }
                                        }
                                    ],
                                },
                            ]
                        }
                    ),
                    encoding="utf-8",
                )
                return subprocess.run(
                    [
                        sys.executable,
                        "-c",
                        sbom_py,
                        str(repo_sbom),
                        str(py_f),
                        str(osv_f),
                        str(req),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )

            good_syft = [
                {"purl": "pkg:pypi/pyyaml@6.0.3", "name": "pyyaml", "version": "6.0.3"},
                {
                    "purl": "pkg:pypi/ast-grep-cli@0.51.3",
                    "name": "ast-grep-cli",
                    "version": "0.51.3",
                },
                {
                    "purl": "pkg:pypi/skillevaluator@1.2.1",
                    "name": "SkillEvaluator",
                    "version": "1.2.1",
                },
            ]
            good_osv = [
                {"package": {"name": "PyYAML", "version": "6.0.3"}},
                {"package": {"name": "ast-grep-cli", "version": "0.51.3"}},
                {"package": {"name": "skillevaluator", "version": "1.2.1"}},
            ]
            p_ok = _run_case(good_syft, good_osv)
            self.assertEqual(p_ok.returncode, 0, msg=p_ok.stderr)
            self.assertIn("3/3 exact normalized (name,version)", p_ok.stdout)

            # Equal count (3==3) with a version mismatch in Syft must FAIL closed
            bad_ver_syft = [
                good_syft[0],
                {
                    "purl": "pkg:pypi/ast-grep-cli@0.51.2",
                    "name": "ast-grep-cli",
                    "version": "0.51.2",
                },
                good_syft[2],
            ]
            p_bad_syft = _run_case(bad_ver_syft, good_osv)
            self.assertEqual(p_bad_syft.returncode, 1)
            self.assertIn("Syft Python pins multiset mismatch", p_bad_syft.stderr)

            # Equal count (3==3) with a swapped package name in OSV must FAIL closed
            bad_name_osv = [
                good_osv[0],
                {"package": {"name": "wrong-pkg", "version": "0.51.3"}},
                good_osv[2],
            ]
            p_bad_osv = _run_case(good_syft, bad_name_osv)
            self.assertEqual(p_bad_osv.returncode, 1)
            self.assertIn("OSV-Scanner Python pins multiset mismatch", p_bad_osv.stderr)

    def test_38_host_hygiene_auditor_fails_closed_on_unreadable_eligible_files(self) -> None:
        audit_script = REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"
        targets = (
            ("global_charter", Path(".gemini") / "GEMINI.md"),
            ("modular_rule", Path(".gemini") / "config" / "rules" / "unreadable_rule.md"),
            ("skill", Path(".agents") / "skills" / "broken-skill" / "SKILL.md"),
        )
        modes = ("dir_unreadable",) if os.name == "nt" else ("chmod_000", "dir_unreadable")
        for label, rel_path in targets:
            for mode in modes:
                with self.subTest(scope=label, mode=mode), tempfile.TemporaryDirectory() as td:
                    fake_home = Path(td)
                    target = fake_home / rel_path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if mode == "chmod_000":
                        target.write_text("# unreadable\n", encoding="utf-8")
                        target.chmod(0o000)
                    else:
                        target.mkdir()
                    try:
                        proc = subprocess.run(
                            [
                                sys.executable,
                                str(audit_script),
                                "--home",
                                str(fake_home),
                                "--json",
                                "--strict",
                            ],
                            capture_output=True,
                            text=True,
                            check=False,
                        )
                        self.assertEqual(proc.returncode, 1, msg=proc.stdout + proc.stderr)
                        rep = json.loads(proc.stdout)
                        self.assertIs(rep["summary"]["incomplete_coverage"], True)
                        self.assertEqual(rep["summary"]["status"], "WARN")
                        self.assertTrue(rep["summary"]["unreadable_files"])
                        codes = {f["code"] for f in rep["findings"]}
                        self.assertIn("UNREADABLE_ELIGIBLE_FILE", codes)
                    finally:
                        if mode == "chmod_000" and target.exists():
                            target.chmod(0o600)

    def test_39_gate_12_requires_incomplete_scans_present_and_empty_list(self) -> None:
        check_sh = (REPO_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
        m = re.search(
            r"verify_sim_json\(\) \{.*?<<'PY'\n(.*?)\nPY\n\}",
            check_sh,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(m, msg="scripts/check.sh missing verify_sim_json()")
        assert m is not None
        sim_py = m.group(1)

        def _base() -> dict[str, Any]:
            return {
                "overall_passed": True,
                "total_errors": 0,
                "total_skipped": 0,
                "incomplete_scans": [],
                "severity_counts": {"critical": 0, "high": 0, "medium": 0, "low": 0},
                "results": [
                    {
                        "validator": "Similarity Check",
                        "passed": True,
                        "skipped": False,
                        "success_details": [
                            {
                                "check": "collection_coverage",
                                "metadata": {
                                    "selected_count": 4,
                                    "indexed_count": 4,
                                    "skipped_count": 0,
                                },
                            }
                        ],
                    }
                ],
            }

        cases: list[tuple[str, dict[str, Any], int]] = [("empty_list_ok", _base(), 0)]
        omitted = _base()
        omitted.pop("incomplete_scans")
        cases.append(("omitted_key", omitted, 1))
        for label, bad_val in (
            ("null_val", None),
            ("empty_str", ""),
            ("int_zero", 0),
            ("bool_false", False),
            ("empty_dict", {}),
            ("nonempty_list", ["skill-a"]),
        ):
            rep = _base()
            rep["incomplete_scans"] = bad_val
            cases.append((label, rep, 1))

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for label, payload, want_rc in cases:
                with self.subTest(incomplete_scans_case=label):
                    rdir = tmp / f"inc_{label}"
                    rdir.mkdir()
                    (rdir / "report.json").write_text(json.dumps(payload), encoding="utf-8")
                    proc = subprocess.run(
                        [sys.executable, "-c", sim_py, str(rdir), f"test@{label}", "4"],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(proc.returncode, want_rc, msg=proc.stderr or proc.stdout)
                    if want_rc != 0:
                        self.assertIn("incomplete_scans", proc.stderr)

    def test_40_orca_yaml_inline_shared_directories_list_parity_gate_17(self) -> None:
        base = (
            "setupAgentStartupPolicy: wait-for-setup\n"
            "scripts:\n"
            "  setup: mise install\n"
            "  archive: rm -rf .cache\n"
        )
        valid_cases = (
            ("single_item", "worktree:\n  sharedDirectories: [node_modules]\n", ["node_modules"]),
            (
                "two_items_comment",
                "worktree:\n  sharedDirectories: [.cache, node_modules] # dirs\n",
                [".cache", "node_modules"],
            ),
            (
                "quoted_items",
                "worktree:\n  sharedDirectories: [\"node_modules\", '.cache']\n",
                ["node_modules", ".cache"],
            ),
            ("empty_inline", "worktree:\n  sharedDirectories: []\n", []),
        )
        invalid_cases = (
            ("traversal", "worktree:\n  sharedDirectories: [../outside]\n"),
            ("int_item", "worktree:\n  sharedDirectories: [123]\n"),
            ("bool_item", "worktree:\n  sharedDirectories: [true]\n"),
            ("unterminated", "worktree:\n  sharedDirectories: [node_modules\n"),
            ("empty_middle", "worktree:\n  sharedDirectories: [a,,b]\n"),
            ("nested_list", "worktree:\n  sharedDirectories: [[node_modules]]\n"),
        )
        td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
        try:
            orca_yaml = troot / "orca.yaml"
            for label, wt_yaml, expected_list in valid_cases:
                with self.subTest(valid_inline=label):
                    content = base + wt_yaml
                    sdoc, serrs = vm._load_orca_yaml_stdlib(content)
                    self.assertEqual(serrs, [], msg=f"{label}: {serrs}")
                    self.assertEqual(sdoc["worktree"]["sharedDirectories"], expected_list)
                    self.assertEqual(vm._validate_orca_yaml_doc(sdoc, list(serrs)), [])
                    # PyYAML parity when PyYAML is available
                    used_py, pdoc, perrs = vm._load_orca_yaml_pyyaml(content)
                    if used_py:
                        self.assertEqual(perrs, [])
                        self.assertEqual(pdoc["worktree"]["sharedDirectories"], expected_list)
                    orca_yaml.write_text(content, encoding="utf-8")
                    rc_ok, out_ok = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
                    self.assertEqual(rc_ok, 0, msg=out_ok)

            for label, wt_yaml in invalid_cases:
                with self.subTest(invalid_inline=label):
                    content = base + wt_yaml
                    sdoc, serrs = vm._load_orca_yaml_stdlib(content)
                    self.assertTrue(
                        vm._validate_orca_yaml_doc(sdoc, list(serrs)),
                        msg=f"{label}: stdlib unexpectedly passed",
                    )
                    orca_yaml.write_text(content, encoding="utf-8")
                    rc_bad, out_bad = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
                    self.assertEqual(rc_bad, 1, msg=out_bad)
                    self.assertIn("[17][FAIL] repo_scaffolding_and_portal_integrity", out_bad)
        finally:
            td.cleanup()

    def test_41_host_hygiene_auditor_fails_closed_on_unreadable_or_malformed_plugin_and_sidecar(
        self,
    ) -> None:
        audit_script = REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"
        targets = (
            ("plugin_root", Path(".gemini") / "config" / "plugins" / "demo-plugin" / "plugin.json"),
            (
                "plugin_nested",
                Path(".gemini")
                / "config"
                / "plugins"
                / "nested-plugin"
                / ".antigravity-plugin"
                / "plugin.json",
            ),
            ("sidecar", Path(".gemini") / "config" / "sidecars" / "demo-sidecar" / "sidecar.json"),
        )
        modes = (
            ("dir_unreadable", "invalid_json", "non_dict_json")
            if os.name == "nt"
            else ("chmod_000", "dir_unreadable", "invalid_json", "non_dict_json")
        )
        for label, rel_path in targets:
            for mode in modes:
                with self.subTest(scope=label, mode=mode), tempfile.TemporaryDirectory() as td:
                    fake_home = Path(td)
                    target = fake_home / rel_path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if mode == "chmod_000":
                        target.write_text('{"version": "1.0.0"}\n', encoding="utf-8")
                        target.chmod(0o000)
                    elif mode == "dir_unreadable":
                        target.mkdir()
                    elif mode == "invalid_json":
                        target.write_text("{broken json\n", encoding="utf-8")
                    else:
                        target.write_text('["not-an-object"]\n', encoding="utf-8")
                    try:
                        proc = subprocess.run(
                            [
                                sys.executable,
                                str(audit_script),
                                "--home",
                                str(fake_home),
                                "--json",
                                "--strict",
                            ],
                            capture_output=True,
                            text=True,
                            check=False,
                        )
                        self.assertEqual(proc.returncode, 1, msg=proc.stdout + proc.stderr)
                        rep = json.loads(proc.stdout)
                        self.assertIs(rep["summary"]["incomplete_coverage"], True)
                        self.assertEqual(rep["summary"]["status"], "WARN")
                        paths = {item["path"] for item in rep["summary"]["unreadable_files"]}
                        self.assertIn(str(target), paths)
                        codes = {f["code"] for f in rep["findings"]}
                        self.assertIn("UNREADABLE_ELIGIBLE_FILE", codes)
                    finally:
                        if mode == "chmod_000" and target.exists():
                            target.chmod(0o600)

        # Valid plugin and sidecar manifests pass --strict with complete coverage
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            p_ok = fake_home / ".gemini" / "config" / "plugins" / "good-plugin" / "plugin.json"
            p_ok.parent.mkdir(parents=True, exist_ok=True)
            p_ok.write_text('{"version": "1.2.3"}\n', encoding="utf-8")
            s_ok = fake_home / ".gemini" / "config" / "sidecars" / "good-sidecar" / "sidecar.json"
            s_ok.parent.mkdir(parents=True, exist_ok=True)
            s_ok.write_text(
                '{"builtin": false, "restart_policy": "on-failure"}\n', encoding="utf-8"
            )
            proc = subprocess.run(
                [sys.executable, str(audit_script), "--home", str(fake_home), "--json", "--strict"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
            rep = json.loads(proc.stdout)
            self.assertIs(rep["summary"]["incomplete_coverage"], False)
            self.assertEqual(rep["summary"]["unreadable_files"], [])
            self.assertEqual(rep["plugins"], [{"dir": "good-plugin", "version": "1.2.3"}])

    def test_42_gate_13_sbom_osv_reconciles_full_github_actions_purl_and_workflow_sets(
        self,
    ) -> None:
        check_sh = (REPO_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
        ci_yml = (REPO_ROOT / ".github" / "workflows" / "sota-convergence-gates.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn('".github/workflows"', ci_yml)
        m = re.search(
            r"verify_sbom_osv\(\) \{.*?<<'PY'\n(.*?)\nPY\n\}",
            check_sh,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(m, msg="scripts/check.sh missing verify_sbom_osv()")
        assert m is not None
        sbom_py = m.group(1)

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            req = tmp / "requirements.txt"
            req.write_text("PyYAML==6.0.3\n", encoding="utf-8")
            py_f = tmp / "py.cdx.json"
            py_f.write_text(
                json.dumps(
                    {
                        "components": [
                            {"purl": "pkg:pypi/pyyaml@6.0.3", "name": "pyyaml", "version": "6.0.3"}
                        ]
                    }
                ),
                encoding="utf-8",
            )
            wf_dir = tmp / ".github" / "workflows"
            wf_dir.mkdir(parents=True)
            (wf_dir / "ci.yml").write_text(
                "jobs:\n"
                "  build:\n"
                "    steps:\n"
                "      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1\n"
                "      - uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0\n",
                encoding="utf-8",
            )

            good_repo_comps = [
                {"purl": "pkg:github/actions/checkout@v7.0.1"},
                {"purl": "pkg:github/actions/checkout@v7.0.1"},
                {"purl": "pkg:github/actions/setup-python@v7.1.0"},
            ]
            (wf_dir / "ci2.yml").write_text(
                "jobs:\n"
                "  lint:\n"
                "    steps:\n"
                "      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1\n",
                encoding="utf-8",
            )
            good_syft_arts = [
                {
                    "type": "github-action",
                    "purl": "pkg:github/actions/checkout@v7.0.1",
                    "metadata": {
                        "value": "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
                        "comment": "v7.0.1",
                    },
                    "locations": [{"path": "/.github/workflows/ci.yml"}],
                },
                {
                    "type": "github-action",
                    "purl": "pkg:github/actions/checkout@v7.0.1",
                    "metadata": {
                        "value": "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
                        "comment": "v7.0.1",
                    },
                    "locations": [{"path": "/.github/workflows/ci2.yml"}],
                },
                {
                    "type": "github-action",
                    "purl": "pkg:github/actions/setup-python@v7.1.0",
                    "metadata": {
                        "value": "actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0",
                        "comment": "v7.1.0",
                    },
                    "locations": [{"path": "/.github/workflows/ci.yml"}],
                },
            ]
            good_osv_sbom = [
                {
                    "package": {
                        "name": "actions/checkout",
                        "version": "v7.0.1",
                        "purl": "pkg:github/actions/checkout@v7.0.1",
                    }
                },
                {
                    "package": {
                        "name": "actions/setup-python",
                        "version": "v7.1.0",
                        "purl": "pkg:github/actions/setup-python@v7.1.0",
                    }
                },
            ]

            def _run_gh(
                repo_comps: list[dict[str, str]],
                osv_sbom_pkgs: list[dict[str, Any]],
                use_wf: bool = True,
                syft_arts: list[dict[str, Any]] | None = None,
            ) -> subprocess.CompletedProcess[str]:
                repo_sbom = tmp / "sbom.cdx.json"
                osv_f = tmp / "osv.json"
                syft_f = tmp / "sbom.syft.json"
                repo_sbom.write_text(json.dumps({"components": repo_comps}), encoding="utf-8")
                osv_f.write_text(
                    json.dumps(
                        {
                            "results": [
                                {
                                    "source": {"type": "lockfile"},
                                    "packages": [
                                        {"package": {"name": "PyYAML", "version": "6.0.3"}}
                                    ],
                                },
                                {"source": {"type": "sbom"}, "packages": osv_sbom_pkgs},
                            ]
                        }
                    ),
                    encoding="utf-8",
                )
                cmd = [
                    sys.executable,
                    "-c",
                    sbom_py,
                    str(repo_sbom),
                    str(py_f),
                    str(osv_f),
                    str(req),
                ]
                if use_wf:
                    cmd.append(str(wf_dir))
                    if syft_arts is not None:
                        syft_f.write_text(json.dumps({"artifacts": syft_arts}), encoding="utf-8")
                        cmd.append(str(syft_f))
                return subprocess.run(cmd, capture_output=True, text=True, check=False)

            p_ok = _run_gh(good_repo_comps, good_osv_sbom, True, good_syft_arts)
            self.assertEqual(p_ok.returncode, 0, msg=p_ok.stderr)
            self.assertIn("2/2 exact GitHub Actions PURLs", p_ok.stdout)
            self.assertIn("2/2 exact pinned 40-char workflow SHAs", p_ok.stdout)

            # Partial OSV coverage (missing 1 of 2 PURLs) must FAIL closed
            p_missing = _run_gh(good_repo_comps, good_osv_sbom[:1], True, good_syft_arts)
            self.assertEqual(p_missing.returncode, 1)
            self.assertIn("OSV-Scanner GitHub Actions PURL set mismatch", p_missing.stderr)
            self.assertIn("missing=['pkg:github/actions/setup-python@v7.1.0']", p_missing.stderr)

            # Extra unexpected PURL in OSV must FAIL closed
            p_extra = _run_gh(
                good_repo_comps,
                [
                    *good_osv_sbom,
                    {
                        "package": {
                            "name": "actions/upload-artifact",
                            "version": "v7.0.2",
                            "purl": "pkg:github/actions/upload-artifact@v7.0.2",
                        }
                    },
                ],
                True,
                good_syft_arts,
            )
            self.assertEqual(p_extra.returncode, 1)
            self.assertIn("extra=['pkg:github/actions/upload-artifact@v7.0.2']", p_extra.stderr)

            # Equal count (2==2) with swapped version PURL in OSV must FAIL closed
            p_swap = _run_gh(
                good_repo_comps,
                [
                    good_osv_sbom[0],
                    {
                        "package": {
                            "name": "actions/setup-python",
                            "version": "v7.0.0",
                            "purl": "pkg:github/actions/setup-python@v7.0.0",
                        }
                    },
                ],
                True,
                good_syft_arts,
            )
            self.assertEqual(p_swap.returncode, 1)
            self.assertIn("missing=['pkg:github/actions/setup-python@v7.1.0']", p_swap.stderr)
            self.assertIn("extra=['pkg:github/actions/setup-python@v7.0.0']", p_swap.stderr)

            # Workflow action omitted from Syft SBOM must FAIL closed
            p_wf_miss = _run_gh(good_repo_comps[:2], good_osv_sbom[:1], True, good_syft_arts[:2])
            self.assertEqual(p_wf_miss.returncode, 1)
            self.assertIn(
                "Workflow vs Syft GitHub Actions pinned SHA multiset mismatch", p_wf_miss.stderr
            )
            self.assertIn("actions/setup-python", p_wf_miss.stderr)

            # Syft location outside .github/workflows/ (e.g., /evil/ci.yml) or path traversal must FAIL closed
            evil_syft_arts = [
                {
                    **good_syft_arts[0],
                    "locations": [{"path": "/evil/ci.yml"}],
                },
                *good_syft_arts[1:],
            ]
            p_evil_loc = _run_gh(good_repo_comps, good_osv_sbom, True, evil_syft_arts)
            self.assertEqual(p_evil_loc.returncode, 1)
            self.assertIn("Invalid Syft JSON artifact location path", p_evil_loc.stderr)

            traversal_syft_arts = [
                {
                    **good_syft_arts[0],
                    "locations": [{"path": "/.github/workflows/../other/ci.yml"}],
                },
                *good_syft_arts[1:],
            ]
            p_trav_loc = _run_gh(good_repo_comps, good_osv_sbom, True, traversal_syft_arts)
            self.assertEqual(p_trav_loc.returncode, 1)
            self.assertIn("Invalid Syft JSON artifact location path", p_trav_loc.stderr)

            # Sneak-back traversal collapsing back to .github/workflows/ after normpath must FAIL closed
            sneakback_syft_arts = [
                {
                    **good_syft_arts[0],
                    "locations": [{"path": "/.github/workflows/../.github/workflows/ci.yml"}],
                },
                *good_syft_arts[1:],
            ]
            p_sneak_loc = _run_gh(good_repo_comps, good_osv_sbom, True, sneakback_syft_arts)
            self.assertEqual(p_sneak_loc.returncode, 1)
            self.assertIn("Invalid Syft JSON artifact location path", p_sneak_loc.stderr)

            # Custom non-.github/workflows wf_dir with matching locations must PASS
            custom_wf_dir = tmp / "custom_wf"
            custom_wf_dir.mkdir(parents=True)
            (custom_wf_dir / "ci.yml").write_text(
                "jobs:\n"
                "  build:\n"
                "    steps:\n"
                "      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1\n",
                encoding="utf-8",
            )
            custom_rel = custom_wf_dir.as_posix().lstrip("/")
            custom_cdx = tmp / "custom.cdx.json"
            custom_osv = tmp / "custom.osv.json"
            custom_syft = tmp / "custom.syft.json"
            custom_cdx.write_text(
                json.dumps({"components": [{"purl": "pkg:github/actions/checkout@v7.0.1"}]}),
                encoding="utf-8",
            )
            custom_osv.write_text(
                json.dumps(
                    {
                        "results": [
                            {
                                "source": {"type": "lockfile"},
                                "packages": [{"package": {"name": "PyYAML", "version": "6.0.3"}}],
                            },
                            {
                                "source": {"type": "sbom"},
                                "packages": [
                                    {
                                        "package": {
                                            "name": "actions/checkout",
                                            "version": "v7.0.1",
                                            "purl": "pkg:github/actions/checkout@v7.0.1",
                                        }
                                    }
                                ],
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            custom_syft.write_text(
                json.dumps(
                    {
                        "artifacts": [
                            {
                                "type": "github-action",
                                "purl": "pkg:github/actions/checkout@v7.0.1",
                                "metadata": {
                                    "value": "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
                                    "comment": "v7.0.1",
                                },
                                "locations": [{"path": f"/{custom_rel}/ci.yml"}],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            p_custom_ok = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    sbom_py,
                    str(custom_cdx),
                    str(py_f),
                    str(custom_osv),
                    str(req),
                    str(custom_wf_dir),
                    str(custom_syft),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_custom_ok.returncode, 0, msg=p_custom_ok.stderr)
            self.assertIn("1/1 exact pinned 40-char workflow SHAs", p_custom_ok.stdout)

            # Malformed Syft GitHub PURL without @version must FAIL closed
            p_bad_purl = _run_gh(
                [{"purl": "pkg:github/actions/checkout"}], good_osv_sbom[:1], False
            )
            self.assertEqual(p_bad_purl.returncode, 1)
            self.assertIn("Malformed Syft GitHub Actions PURL", p_bad_purl.stderr)

    def test_43_gate_13_subpath_reusable_workflow_purl_bijection(self) -> None:
        check_sh = REPO_ROOT / "scripts" / "check.sh"
        bash_bin = shutil.which("bash")
        self.assertIsNotNone(bash_bin)
        assert bash_bin is not None
        sha = "ab9cf32a1081102b7b3c17c1c2801b690f06ba6a"
        subpath = ".github/workflows/reusable-example-gate.yml"
        act_full = f"example-org/.github/{subpath}"
        purl = f"pkg:github/example-org/.github@{sha}#{subpath}"
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            wf_dir = tmp / ".github" / "workflows"
            wf_dir.mkdir(parents=True)
            (wf_dir / "gate.yml").write_text(
                f"jobs:\n  c:\n    uses: {act_full}@{sha}\n", encoding="utf-8"
            )
            pins_json = tmp / "action-pins.json"
            pins_json.write_text(
                json.dumps({f"{act_full}@{sha}": sha[:8]}),
                encoding="utf-8",
            )
            (tmp / "req.txt").write_text("ruff==0.17.6\n", encoding="utf-8")
            (tmp / "py.cdx.json").write_text(
                json.dumps(
                    {
                        "components": [
                            {"name": "ruff", "version": "0.17.6", "purl": "pkg:pypi/ruff@0.17.6"}
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (tmp / "sbom.cdx.json").write_text(
                json.dumps({"components": [{"name": act_full, "version": sha, "purl": purl}]}),
                encoding="utf-8",
            )
            (tmp / "sbom.syft.json").write_text(
                json.dumps(
                    {
                        "artifacts": [
                            {
                                "type": "github-action",
                                "name": act_full,
                                "version": sha,
                                "purl": purl,
                                "metadata": {"value": f"{act_full}@{sha}"},
                                "locations": [{"path": "/.github/workflows/gate.yml"}],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (tmp / "osv.json").write_text(
                json.dumps(
                    {
                        "results": [
                            {
                                "source": {"type": "lockfile"},
                                "packages": [{"package": {"name": "ruff", "version": "0.17.6"}}],
                            },
                            {
                                "source": {"type": "sbom"},
                                "packages": [
                                    {"package": {"name": act_full, "version": sha, "purl": purl}}
                                ],
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            p_ok = subprocess.run(
                [
                    bash_bin,
                    str(check_sh),
                    "--verify-sbom-osv",
                    str(tmp / "sbom.cdx.json"),
                    str(tmp / "py.cdx.json"),
                    str(tmp / "osv.json"),
                    str(tmp / "req.txt"),
                    str(wf_dir),
                    str(tmp / "sbom.syft.json"),
                    str(pins_json),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_ok.returncode, 0, msg=p_ok.stdout + p_ok.stderr)

            # Unsealed SHA on reusable workflow must FAIL closed
            bad_sha = "0" * 40
            (wf_dir / "gate.yml").write_text(
                f"jobs:\n  c:\n    uses: {act_full}@{bad_sha}\n", encoding="utf-8"
            )
            p_bad = subprocess.run(
                [
                    bash_bin,
                    str(check_sh),
                    "--verify-sbom-osv",
                    str(tmp / "sbom.cdx.json"),
                    str(tmp / "py.cdx.json"),
                    str(tmp / "osv.json"),
                    str(tmp / "req.txt"),
                    str(wf_dir),
                    str(tmp / "sbom.syft.json"),
                    str(pins_json),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_bad.returncode, 1, msg=p_bad.stdout + p_bad.stderr)
            self.assertIn("Unsealed workflow action SHA", p_bad.stderr)

    def test_44_gate_13_reconciles_pinned_40char_workflow_shas_and_multi_ref_bijection(
        self,
    ) -> None:
        check_sh = (REPO_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
        ci_yml = (REPO_ROOT / ".github" / "workflows" / "sota-convergence-gates.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn('syft-json="$TMP_DIR/sbom.syft.json"', check_sh)
        self.assertIn('syft-json="$tmp_dir/sbom.syft.json"', ci_yml)
        m = re.search(
            r"verify_sbom_osv\(\) \{.*?<<'PY'\n(.*?)\nPY\n\}",
            check_sh,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(m, msg="scripts/check.sh missing verify_sbom_osv()")
        assert m is not None
        sbom_py = m.group(1)

        sha1 = "3d3c42e5aac5ba805825da76410c181273ba90b1"
        sha2 = "11bd71901bbe5b1630ceea73d27597364c9af683"
        sha3 = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            req = tmp / "requirements.txt"
            req.write_text("PyYAML==6.0.3\n", encoding="utf-8")
            py_f = tmp / "py.cdx.json"
            py_f.write_text(
                json.dumps(
                    {
                        "components": [
                            {"purl": "pkg:pypi/pyyaml@6.0.3", "name": "pyyaml", "version": "6.0.3"}
                        ]
                    }
                ),
                encoding="utf-8",
            )

            def _run(
                workflows: dict[str, str],
                cdx_purls: list[str],
                osv_purls: list[str],
                syft_arts: list[dict[str, Any]] | None,
                action_pins: dict[str, str] | None = None,
            ) -> subprocess.CompletedProcess[str]:
                wf_dir = tmp / ".github" / "workflows"
                if wf_dir.exists():
                    shutil.rmtree(wf_dir)
                wf_dir.mkdir(parents=True)
                for name, body in workflows.items():
                    (wf_dir / name).write_text(body, encoding="utf-8")
                cdx_f = tmp / "sbom.cdx.json"
                osv_f = tmp / "osv.json"
                cdx_f.write_text(
                    json.dumps({"components": [{"purl": p} for p in cdx_purls]}),
                    encoding="utf-8",
                )
                osv_f.write_text(
                    json.dumps(
                        {
                            "results": [
                                {
                                    "source": {"type": "lockfile"},
                                    "packages": [
                                        {"package": {"name": "PyYAML", "version": "6.0.3"}}
                                    ],
                                },
                                {
                                    "source": {"type": "sbom"},
                                    "packages": [{"package": {"purl": p}} for p in osv_purls],
                                },
                            ]
                        }
                    ),
                    encoding="utf-8",
                )
                cmd = [
                    sys.executable,
                    "-c",
                    sbom_py,
                    str(cdx_f),
                    str(py_f),
                    str(osv_f),
                    str(req),
                    str(wf_dir),
                ]
                if syft_arts is not None or action_pins is not None:
                    syft_arg = ""
                    if syft_arts is not None:
                        syft_f = tmp / "sbom.syft.json"
                        syft_f.write_text(json.dumps({"artifacts": syft_arts}), encoding="utf-8")
                        syft_arg = str(syft_f)
                    cmd.append(syft_arg)
                if action_pins is not None:
                    pins_f = tmp / "action_pins.json"
                    pins_f.write_text(json.dumps(action_pins), encoding="utf-8")
                    cmd.append(str(pins_f))
                return subprocess.run(cmd, capture_output=True, text=True, check=False)

            synthetic_pins = {
                f"actions/checkout@{sha1}": "v7.0.1",
                f"actions/checkout@{sha2}": "v7.0.2",
            }
            # 1. Multiple distinct refs of the SAME action with distinct tags PASS
            p_multi_ok = _run(
                {
                    "a.yml": f"      - uses: actions/checkout@{sha1} # v7.0.1\n",
                    "b.yml": f"      - uses: actions/checkout@{sha2} # v7.0.2\n",
                },
                [
                    "pkg:github/actions/checkout@v7.0.1",
                    "pkg:github/actions/checkout@v7.0.2",
                ],
                [
                    "pkg:github/actions/checkout@v7.0.1",
                    "pkg:github/actions/checkout@v7.0.2",
                ],
                [
                    {
                        "type": "github-action",
                        "purl": "pkg:github/actions/checkout@v7.0.1",
                        "metadata": {"value": f"actions/checkout@{sha1}", "comment": "v7.0.1"},
                        "locations": [{"path": "/.github/workflows/a.yml"}],
                    },
                    {
                        "type": "github-action",
                        "purl": "pkg:github/actions/checkout@v7.0.2",
                        "metadata": {"value": f"actions/checkout@{sha2}", "comment": "v7.0.2"},
                        "locations": [{"path": "/.github/workflows/b.yml"}],
                    },
                ],
                synthetic_pins,
            )
            self.assertEqual(p_multi_ok.returncode, 0, msg=p_multi_ok.stderr)
            self.assertIn("2/2 exact pinned 40-char workflow SHAs", p_multi_ok.stdout)

            # 2. Two distinct SHAs claiming the SAME release-tag PURL MUST FAIL closed
            p_collide = _run(
                {
                    "a.yml": f"      - uses: actions/checkout@{sha1} # v7.0.1\n",
                    "b.yml": f"      - uses: actions/checkout@{sha2} # v7.0.1\n",
                },
                [
                    "pkg:github/actions/checkout@v7.0.1",
                    "pkg:github/actions/checkout@v7.0.1",
                ],
                ["pkg:github/actions/checkout@v7.0.1"],
                [
                    {
                        "type": "github-action",
                        "purl": "pkg:github/actions/checkout@v7.0.1",
                        "metadata": {"value": f"actions/checkout@{sha1}", "comment": "v7.0.1"},
                        "locations": [{"path": "/.github/workflows/a.yml"}],
                    },
                    {
                        "type": "github-action",
                        "purl": "pkg:github/actions/checkout@v7.0.1",
                        "metadata": {"value": f"actions/checkout@{sha2}", "comment": "v7.0.1"},
                        "locations": [{"path": "/.github/workflows/b.yml"}],
                    },
                ],
                {f"actions/checkout@{sha1}": "v7.0.1", f"actions/checkout@{sha2}": "v7.0.1"},
            )
            self.assertEqual(p_collide.returncode, 1)
            self.assertIn(
                "Multiple distinct workflow commit SHAs collapsed onto one Syft PURL",
                p_collide.stderr,
            )

            # 3. Same action name with mismatched 40-char SHA between workflow and Syft MUST FAIL closed
            p_sha_drift = _run(
                {"a.yml": f"      - uses: actions/checkout@{sha1} # v7.0.1\n"},
                ["pkg:github/actions/checkout@v7.0.1"],
                ["pkg:github/actions/checkout@v7.0.1"],
                [
                    {
                        "type": "github-action",
                        "purl": "pkg:github/actions/checkout@v7.0.1",
                        "metadata": {"value": f"actions/checkout@{sha3}", "comment": "v7.0.1"},
                        "locations": [{"path": "/.github/workflows/a.yml"}],
                    }
                ],
                {f"actions/checkout@{sha1}": "v7.0.1", f"actions/checkout@{sha3}": "v7.0.1"},
            )
            self.assertEqual(p_sha_drift.returncode, 1)
            self.assertIn("not present in workflow", p_sha_drift.stderr)

            # 4. Unpinned tag uses: in workflow MUST FAIL closed
            p_unpinned = _run(
                {"a.yml": "      - uses: actions/checkout@v7.0.1\n"},
                ["pkg:github/actions/checkout@v7.0.1"],
                ["pkg:github/actions/checkout@v7.0.1"],
                None,
            )
            self.assertEqual(p_unpinned.returncode, 1)
            self.assertIn("not pinned to 40-char commit SHA", p_unpinned.stderr)

            # 5. Release-tag PURLs without syft-json metadata MUST FAIL closed
            p_no_syft_json = _run(
                {"a.yml": f"      - uses: actions/checkout@{sha1} # v7.0.1\n"},
                ["pkg:github/actions/checkout@v7.0.1"],
                ["pkg:github/actions/checkout@v7.0.1"],
                None,
            )
            self.assertEqual(p_no_syft_json.returncode, 1)
            self.assertIn("require syft-json metadata", p_no_syft_json.stderr)

            # 6. Direct 40-char SHA CycloneDX PURLs reconcile without syft-json (matching PASS / mismatch FAIL)
            p_direct_ok = _run(
                {"a.yml": f"      - uses: actions/checkout@{sha1}\n"},
                [f"pkg:github/actions/checkout@{sha1}"],
                [f"pkg:github/actions/checkout@{sha1}"],
                None,
            )
            self.assertEqual(p_direct_ok.returncode, 0, msg=p_direct_ok.stderr)
            p_direct_bad = _run(
                {"a.yml": f"      - uses: actions/checkout@{sha1}\n"},
                [f"pkg:github/actions/checkout@{sha2}"],
                [f"pkg:github/actions/checkout@{sha2}"],
                None,
            )
            self.assertEqual(p_direct_bad.returncode, 1)
            self.assertIn("pinned SHA set mismatch", p_direct_bad.stderr)

            # 7. Syft JSON vs CycloneDX PURL drift MUST FAIL closed
            p_cdx_drift = _run(
                {"a.yml": f"      - uses: actions/checkout@{sha1} # v7.0.1\n"},
                ["pkg:github/actions/checkout@v7.0.0"],
                ["pkg:github/actions/checkout@v7.0.0"],
                [
                    {
                        "type": "github-action",
                        "purl": "pkg:github/actions/checkout@v7.0.1",
                        "metadata": {"value": f"actions/checkout@{sha1}", "comment": "v7.0.1"},
                        "locations": [{"path": "/.github/workflows/a.yml"}],
                    }
                ],
            )
            self.assertEqual(p_cdx_drift.returncode, 1)
            self.assertIn(
                "Syft JSON vs CycloneDX GitHub Actions PURL multiset mismatch", p_cdx_drift.stderr
            )

    def test_45_host_hygiene_auditor_fails_closed_on_missing_plugin_and_sidecar_manifests(
        self,
    ) -> None:
        audit_script = REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"
        cases = (
            (
                "missing_plugin_manifest",
                Path(".gemini") / "config" / "plugins" / "orphan-plugin",
                Path(".gemini") / "config" / "plugins" / "orphan-plugin" / "plugin.json",
                "plugin_manifest",
            ),
            (
                "missing_sidecar_manifest",
                Path(".gemini") / "config" / "sidecars" / "orphan-sidecar",
                Path(".gemini") / "config" / "sidecars" / "orphan-sidecar" / "sidecar.json",
                "sidecar_manifest",
            ),
        )
        for label, ext_dir_rel, expected_missing_rel, expected_scope in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as td:
                fake_home = Path(td)
                (fake_home / ext_dir_rel).mkdir(parents=True, exist_ok=True)
                proc = subprocess.run(
                    [
                        sys.executable,
                        str(audit_script),
                        "--home",
                        str(fake_home),
                        "--json",
                        "--strict",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 1, msg=proc.stdout + proc.stderr)
                rep = json.loads(proc.stdout)
                self.assertIs(rep["summary"]["incomplete_coverage"], True)
                self.assertEqual(rep["summary"]["status"], "WARN")
                self.assertGreaterEqual(rep["summary"]["severity_counts"]["HIGH"], 1)
                self.assertIn(
                    {
                        "scope": expected_scope,
                        "path": str(fake_home / expected_missing_rel),
                        "error": "missing_manifest",
                    },
                    rep["summary"]["unreadable_files"],
                )
                codes = {f["code"] for f in rep["findings"]}
                self.assertIn("UNREADABLE_ELIGIBLE_FILE", codes)
                if expected_scope == "plugin_manifest":
                    self.assertEqual(
                        rep["plugins"], [{"dir": "orphan-plugin", "version": "missing_manifest"}]
                    )
                else:
                    self.assertEqual(rep["sidecars"], [{"id": "orphan-sidecar", "valid": False}])

    def test_46_hygiene_auditor_blocks_all_dotenv_variants_without_opening_files(self) -> None:
        audit_path = REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"
        spec = importlib.util.spec_from_file_location("audit_ecosystem_hygiene", audit_path)
        self.assertIsNotNone(spec)
        assert spec is not None and spec.loader is not None
        hygiene = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hygiene)

        for forbidden_name in (".env", ".envrc", ".env_local", ".env.production", ".ENVRC"):
            with self.subTest(path=forbidden_name):
                self.assertIs(hygiene._is_forbidden_path(Path(forbidden_name)), True)
        self.assertIs(hygiene._is_forbidden_path(Path("SKILL.md")), False)

    def test_47_gate_13_fails_closed_on_stale_release_comment_and_unsealed_sha(self) -> None:
        check_sh = (REPO_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
        m = re.search(
            r"verify_sbom_osv\(\) \{.*?<<'PY'\n(.*?)\nPY\n\}",
            check_sh,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(m, msg="scripts/check.sh missing verify_sbom_osv()")
        assert m is not None
        sbom_py = m.group(1)

        sha_checkout = "3d3c42e5aac5ba805825da76410c181273ba90b1"
        sha_unsealed = "11bd71901bbe5b1630ceea73d27597364c9af683"

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            req = tmp / "requirements.txt"
            req.write_text("PyYAML==6.0.3\n", encoding="utf-8")
            py_f = tmp / "py.cdx.json"
            py_f.write_text(
                json.dumps(
                    {
                        "components": [
                            {"purl": "pkg:pypi/pyyaml@6.0.3", "name": "pyyaml", "version": "6.0.3"}
                        ]
                    }
                ),
                encoding="utf-8",
            )

            def _run_case(
                wf_line: str, sha: str, purl_ver: str, comment: str
            ) -> subprocess.CompletedProcess[str]:
                wf_dir = tmp / ".github" / "workflows"
                if wf_dir.exists():
                    shutil.rmtree(wf_dir)
                wf_dir.mkdir(parents=True)
                (wf_dir / "ci.yml").write_text(f"      - {wf_line}\n", encoding="utf-8")
                purl = f"pkg:github/actions/checkout@{purl_ver}"
                cdx_f = tmp / "sbom.cdx.json"
                osv_f = tmp / "osv.json"
                syft_f = tmp / "sbom.syft.json"
                cdx_f.write_text(json.dumps({"components": [{"purl": purl}]}), encoding="utf-8")
                osv_f.write_text(
                    json.dumps(
                        {
                            "results": [
                                {
                                    "source": {"type": "lockfile"},
                                    "packages": [
                                        {"package": {"name": "PyYAML", "version": "6.0.3"}}
                                    ],
                                },
                                {
                                    "source": {"type": "sbom"},
                                    "packages": [{"package": {"purl": purl}}],
                                },
                            ]
                        }
                    ),
                    encoding="utf-8",
                )
                syft_f.write_text(
                    json.dumps(
                        {
                            "artifacts": [
                                {
                                    "type": "github-action",
                                    "purl": purl,
                                    "metadata": {
                                        "value": f"actions/checkout@{sha}",
                                        "comment": comment,
                                    },
                                    "locations": [{"path": "/.github/workflows/ci.yml"}],
                                }
                            ]
                        }
                    ),
                    encoding="utf-8",
                )
                return subprocess.run(
                    [
                        sys.executable,
                        "-c",
                        sbom_py,
                        str(cdx_f),
                        str(py_f),
                        str(osv_f),
                        str(req),
                        str(wf_dir),
                        str(syft_f),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )

            # Stale release comment (# v7.0.0 on v7.0.1 SHA) must FAIL closed even when Syft/OSV echo it
            p_stale = _run_case(
                f"uses: actions/checkout@{sha_checkout} # v7.0.0",
                sha_checkout,
                "v7.0.0",
                "v7.0.0",
            )
            self.assertEqual(p_stale.returncode, 1)
            self.assertIn("Stale/mismatched workflow release comment", p_stale.stderr)

            # Unsealed SHA not in SEALED_ACTION_PINS must FAIL closed
            p_unsealed = _run_case(
                f"uses: actions/checkout@{sha_unsealed} # v7.0.2",
                sha_unsealed,
                "v7.0.2",
                "v7.0.2",
            )
            self.assertEqual(p_unsealed.returncode, 1)
            self.assertIn("Unsealed workflow action SHA", p_unsealed.stderr)

            # Exact sealed SHA + matching tag comment must PASS
            p_ok = _run_case(
                f"uses: actions/checkout@{sha_checkout} # v7.0.1",
                sha_checkout,
                "v7.0.1",
                "v7.0.1",
            )
            self.assertEqual(p_ok.returncode, 0, msg=p_ok.stderr)

    def test_48_hygiene_auditor_fails_closed_on_unreadable_rules_dir_enumeration(self) -> None:
        audit_path = REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"
        spec = importlib.util.spec_from_file_location("audit_ecosystem_hygiene", audit_path)
        self.assertIsNotNone(spec)
        assert spec is not None and spec.loader is not None
        hygiene = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hygiene)

        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            rules_dir = fake_home / ".gemini" / "config" / "rules"
            sub_dir = rules_dir / "nested"
            sub_dir.mkdir(parents=True)
            (rules_dir / "ok.md").write_text(
                "---\ntrigger: always_on\n---\n# ok\n", encoding="utf-8"
            )
            (sub_dir / "sub.md").write_text("---\ntrigger: manual\n---\n# sub\n", encoding="utf-8")

            # Cross-platform (macOS + Windows NTFS) os.walk onerror simulation
            def _fake_walk(
                top: Any,
                onerror: Any = None,
                **_kw: Any,
            ) -> list[tuple[str, list[str], list[str]]]:
                if Path(top) == rules_dir and onerror is not None:
                    onerror(PermissionError(errno.EACCES, "Permission denied", str(rules_dir)))
                return []

            with mock.patch.object(hygiene.os, "walk", side_effect=_fake_walk):
                rep_mock = hygiene.run_audit(fake_home)
            self.assertIs(rep_mock["summary"]["incomplete_coverage"], True)
            self.assertEqual(rep_mock["summary"]["status"], "WARN")
            self.assertGreaterEqual(rep_mock["summary"]["severity_counts"]["HIGH"], 1)
            self.assertIn(
                str(rules_dir),
                {item["path"] for item in rep_mock["summary"]["unreadable_files"]},
            )
            self.assertIn("UNREADABLE_ELIGIBLE_FILE", {f["code"] for f in rep_mock["findings"]})

            if os.name != "nt":
                for label, bad_dir in (("rules_root", rules_dir), ("rules_subdir", sub_dir)):
                    with self.subTest(case=label):
                        bad_dir.chmod(0o000)
                        try:
                            proc = subprocess.run(
                                [
                                    sys.executable,
                                    str(audit_path),
                                    "--home",
                                    str(fake_home),
                                    "--json",
                                    "--strict",
                                ],
                                capture_output=True,
                                text=True,
                                check=False,
                            )
                            self.assertEqual(proc.returncode, 1, msg=proc.stdout + proc.stderr)
                            rep = json.loads(proc.stdout)
                            self.assertIs(rep["summary"]["incomplete_coverage"], True)
                            self.assertEqual(rep["summary"]["status"], "WARN")
                            self.assertIn(
                                str(bad_dir),
                                {item["path"] for item in rep["summary"]["unreadable_files"]},
                            )
                        finally:
                            bad_dir.chmod(0o700)

    def test_49_manifest_ledger_and_hygiene_catch_bare_retiring_model_aliases(self) -> None:
        h_spec = importlib.util.spec_from_file_location(
            "audit_ecosystem_hygiene", REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"
        )
        assert h_spec is not None and h_spec.loader is not None
        hygiene_mod = importlib.util.module_from_spec(h_spec)
        h_spec.loader.exec_module(hygiene_mod)
        manifest_data = json.loads(
            (REPO_ROOT / "manifest" / "compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        sunsets = {
            item["id"]: item for item in manifest_data["deprecations_and_sunsets"]["sunsets"]
        }
        ledger_re = re.compile(sunsets["sunset_2026_11_30_models"]["detection_pattern"])

        retiring_samples = (
            "sonnet-4-6",
            "opus-4-6",
            "sonnet_4.6",
            "opus 4.6",
            "claude-sonnet-4-6",
            "claude-opus-4-6",
            "claude-4-6",
            "argon-high",
            "gemini-4-argon-xhigh",
            "gemini-3.8",
            "gpt-oss-120b",
            *RETIRING_SELECTOR_ALIASES,
        )
        safe_samples = (
            "claude-sonnet-5-5",
            "claude-opus-5-5",
            "gemini-4-neon-xhigh",
            "gemini-pro-orchestrator",
            "gemini-pro-orchestrator-neon",
            "Orchestrator (Carbon)",
            "gemini_3_7_flash_high",
            "gpt-6.2-astra",
        )
        for sample in retiring_samples:
            with self.subTest(retiring=sample):
                self.assertIsNotNone(vm.RETIRING_NOV30_RE.search(sample), msg=sample)
                self.assertIsNotNone(hygiene_mod.RETIRING_NOV30_RE.search(sample), msg=sample)
                self.assertIsNotNone(ledger_re.search(sample), msg=sample)
        for safe in safe_samples:
            with self.subTest(safe=safe):
                self.assertIsNone(vm.RETIRING_NOV30_RE.search(safe), msg=safe)
                self.assertIsNone(hygiene_mod.RETIRING_NOV30_RE.search(safe), msg=safe)
                self.assertIsNone(ledger_re.search(safe), msg=safe)

    def test_50_ast_grep_retiring_nov30_catches_bare_aliases_and_argon(self) -> None:
        rule_path = REPO_ROOT / "rules" / "ast-grep" / "no-retiring-nov30-models.yml"
        ast_grep_bin = shutil.which("ast-grep")
        self.assertIsNotNone(ast_grep_bin, msg="ast-grep binary required for AST parity test")
        assert ast_grep_bin is not None
        retiring_samples = (
            "sonnet-4.6",
            "opus-4.6",
            "opus_4_6",
            "argon-high",
            "argon-xhigh",
            *RETIRING_SELECTOR_ALIASES,
        )
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for idx, slug in enumerate(retiring_samples):
                (tmp / f"bad_{idx}.py").write_text(f'MODEL = "{slug}"\n', encoding="utf-8")
                (tmp / f"bad_{idx}.json").write_text(
                    json.dumps({"model": slug}) + "\n", encoding="utf-8"
                )
                (tmp / f"bad_{idx}.yml").write_text(f"model: {slug}\n", encoding="utf-8")
            (tmp / "clean.py").write_text('MODEL = "gemini-4-neon-xhigh"\n', encoding="utf-8")
            (tmp / "clean.json").write_text('{"model": "claude-opus-5-5"}\n', encoding="utf-8")
            (tmp / "clean.yml").write_text("model: claude-sonnet-5-5\n", encoding="utf-8")
            proc = subprocess.run(
                [ast_grep_bin, "scan", "--rule", str(rule_path), "--json=compact", str(tmp)],
                capture_output=True,
                text=True,
                check=False,
            )
            hits = {
                Path(item["file"]).name: item["ruleId"] for item in json.loads(proc.stdout or "[]")
            }
            for idx in range(len(retiring_samples)):
                self.assertEqual(hits.get(f"bad_{idx}.py"), "no-retiring-nov30-models-python")
                self.assertEqual(hits.get(f"bad_{idx}.json"), "no-retiring-nov30-models-json")
                self.assertEqual(hits.get(f"bad_{idx}.yml"), "no-retiring-nov30-models-yaml")
            for clean in ("clean.py", "clean.json", "clean.yml"):
                self.assertNotIn(clean, hits)

    def test_51_hygiene_auditor_scans_modular_rules_and_codex_broad_trust(self) -> None:
        audit_script = REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            rules_dir = fake_home / ".gemini" / "config" / "rules"
            rules_dir.mkdir(parents=True)
            (rules_dir / "clean.md").write_text(
                "---\ntrigger: always_on\n---\nUse gemini-4-neon-xhigh.\n", encoding="utf-8"
            )
            codex_cfg = fake_home / ".codex" / "config.toml"
            codex_cfg.parent.mkdir(parents=True)
            scoped_repo = fake_home / "Documents" / "my-repo"
            codex_cfg.write_text(
                f'[projects.{json.dumps(str(scoped_repo))}]\ntrust_level = "trusted"\n',
                encoding="utf-8",
            )
            proc_ok = subprocess.run(
                [sys.executable, str(audit_script), "--home", str(fake_home), "--json", "--strict"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_ok.returncode, 0, msg=proc_ok.stdout + proc_ok.stderr)
            rep_ok = json.loads(proc_ok.stdout)
            self.assertEqual(rep_ok["summary"]["total_findings"], 0)
            self.assertIs(rep_ok["summary"]["incomplete_coverage"], False)

            (rules_dir / "bad.md").write_text(
                "---\ntrigger: manual\n---\nPin opus-4.6 and START_SUBAGENT.\n", encoding="utf-8"
            )
            docs_dir = fake_home / "Documents"
            codex_cfg.write_text(
                f'[projects.{json.dumps(str(docs_dir))}]\ntrust_level = "trusted"\n',
                encoding="utf-8",
            )
            proc_bad = subprocess.run(
                [sys.executable, str(audit_script), "--home", str(fake_home), "--json", "--strict"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_bad.returncode, 1, msg=proc_bad.stdout + proc_bad.stderr)
            codes = {f["code"] for f in json.loads(proc_bad.stdout)["findings"]}
            self.assertIn("RETIRING_NOV30_MODEL_REF", codes)
            self.assertIn("LEGACY_PATTERN_REF", codes)
            self.assertIn("CODEX_BROAD_PARENT_TRUST", codes)

    def test_52_hygiene_auditor_flags_retired_shims_and_launchagents(self) -> None:
        audit_script = REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            shims = fake_home / ".local" / "share" / "mise" / "shims"
            lbin = fake_home / ".local" / "bin"
            npm_bin = fake_home / ".local" / "npm-global" / "bin"
            launch_agents = fake_home / "Library" / "LaunchAgents"
            for d in (shims, lbin, npm_bin, launch_agents):
                d.mkdir(parents=True)
            # Clean approved shims (including retained omp 19.4.10 per ADR-0004 2026-12-10),
            # non-executable docs, directories & LaunchAgents must PASS
            (shims / "agy").write_text("", encoding="utf-8")
            (shims / "omniroute").write_text("", encoding="utf-8")
            (shims / "omp").write_text("", encoding="utf-8")
            (lbin / "xerj").write_text("", encoding="utf-8")
            (npm_bin / "openclaw.md").write_text("# benign doc\n", encoding="utf-8")
            (npm_bin / "openclaw").mkdir()
            benign_dir = fake_home / "benign_dir"
            benign_dir.mkdir()
            (lbin / "openclaw").symlink_to(benign_dir)
            (shims / "qmd.md").write_text("# benign doc\n", encoding="utf-8")
            (shims / "qmd").mkdir()
            for ok_plist in (
                "org.xerj.node.plist",
                "org.omniroute.local.plist",
                "local.knowledge.ollama.plist",
                "com.apple.companion.plist",
                "local.omp.plist",
            ):
                (launch_agents / ok_plist).write_text("", encoding="utf-8")
            p_ok = subprocess.run(
                [sys.executable, str(audit_script), "--home", str(fake_home), "--json", "--strict"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_ok.returncode, 0, msg=p_ok.stdout + p_ok.stderr)
            rep_ok = json.loads(p_ok.stdout)
            self.assertEqual(rep_ok["summary"]["total_findings"], 0)
            self.assertIs(rep_ok["security_boundary"]["secrets_accessed"], False)
            self.assertEqual(rep_ok["retired_host_artifacts"]["excluded_harness_bins"], [])
            self.assertEqual(rep_ok["retired_host_artifacts"]["retired_shims"], [])

            # Retired shims (qmd/omc/omo), excluded wrapper binaries (openclaw + symlink), & LaunchAgents -> HIGH
            (npm_bin / "openclaw").rmdir()
            (shims / "qmd").rmdir()
            real_oc_target = fake_home / "real_openclaw_exec"
            real_oc_target.write_text("#!/bin/sh\n", encoding="utf-8")
            (npm_bin / "openclaw").symlink_to(real_oc_target)
            (shims / "qmd").write_text("", encoding="utf-8")
            (npm_bin / "omc").write_text("", encoding="utf-8")
            (npm_bin / "omo").write_text("", encoding="utf-8")
            (lbin / "openclaw.cmd").write_text("", encoding="utf-8")
            (lbin / "openclaw.sh").symlink_to(fake_home / "dangling_openclaw_target")
            (shims / "openclaw").symlink_to(shims / "openclaw")
            (launch_agents / "com.mac-sota.omniroute-local.plist").write_text("", encoding="utf-8")
            (launch_agents / "local.qmd.plist").write_text("", encoding="utf-8")
            p_bad = subprocess.run(
                [sys.executable, str(audit_script), "--home", str(fake_home), "--json", "--strict"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_bad.returncode, 1, msg=p_bad.stdout + p_bad.stderr)
            rep_bad = json.loads(p_bad.stdout)
            high_codes = {f["code"] for f in rep_bad["findings"] if f["severity"] == "HIGH"}
            self.assertIn("RETIRED_GLOBAL_SHIM", high_codes)
            self.assertIn("EXCLUDED_HARNESS_GLOBAL_BIN", high_codes)
            self.assertIn("RETIRED_LAUNCH_AGENT", high_codes)
            self.assertEqual(len(rep_bad["retired_host_artifacts"]["retired_shims"]), 3)
            self.assertEqual(len(rep_bad["retired_host_artifacts"]["excluded_harness_bins"]), 4)
            self.assertIn(
                str(npm_bin / "openclaw"),
                rep_bad["retired_host_artifacts"]["excluded_harness_bins"],
            )
            self.assertIn(
                str(shims / "openclaw"),
                rep_bad["retired_host_artifacts"]["excluded_harness_bins"],
            )
            self.assertNotIn(
                str(lbin / "openclaw"),
                rep_bad["retired_host_artifacts"]["excluded_harness_bins"],
            )
            self.assertNotIn(
                str(npm_bin / "openclaw.md"),
                rep_bad["retired_host_artifacts"]["excluded_harness_bins"],
            )
            self.assertNotIn(
                str(shims / "omp"),
                rep_bad["retired_host_artifacts"]["excluded_harness_bins"],
            )
            self.assertEqual(len(rep_bad["retired_host_artifacts"]["retired_launch_agents"]), 2)
            self.assertNotIn(
                str(launch_agents / "local.omp.plist"),
                rep_bad["retired_host_artifacts"]["retired_launch_agents"],
            )

        # Canonical ~/.gemini/skills -> ~/.agents/skills symlink must NOT trigger CLI_SHADOW_SKILL_ROOT_NONEMPTY
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            agents_skills = fake_home / ".agents" / "skills"
            for sname, sdesc in (
                ("impeccable", "Design polish and UI review skill."),
                ("archify", "Architecture diagram and explainer skill."),
            ):
                sdir = agents_skills / sname
                sdir.mkdir(parents=True)
                (sdir / "SKILL.md").write_text(
                    f"---\nname: {sname}\ndescription: {sdesc}\n---\n# {sname}\n",
                    encoding="utf-8",
                )
            gemini_dir = fake_home / ".gemini"
            gemini_dir.mkdir(parents=True)
            gemini_skills = gemini_dir / "skills"
            gemini_skills.symlink_to(agents_skills)
            p_sym = subprocess.run(
                [sys.executable, str(audit_script), "--home", str(fake_home), "--json", "--strict"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_sym.returncode, 0, msg=p_sym.stdout + p_sym.stderr)
            rep_sym = json.loads(p_sym.stdout)
            self.assertEqual(rep_sym["summary"]["total_findings"], 0, msg=rep_sym["findings"])
            self.assertEqual(rep_sym["skills"]["unique_user_skills"], 2)
            self.assertEqual(rep_sym["skills"]["root_counts"]["agents_skills"], 2)
            self.assertEqual(rep_sym["skills"]["root_counts"]["gemini_skills"], 0)
            self.assertEqual(rep_sym["skills"]["md_files_scanned"], 2)

            # Replacing the canonical symlink with a separate directory must still flag CLI_SHADOW_SKILL_ROOT_NONEMPTY
            gemini_skills.unlink()
            shadow = gemini_skills / "shadow-only"
            shadow.mkdir(parents=True)
            (shadow / "SKILL.md").write_text(
                "---\nname: shadow-only\ndescription: Shadow CLI skill.\n---\n# shadow\n",
                encoding="utf-8",
            )
            p_shadow = subprocess.run(
                [sys.executable, str(audit_script), "--home", str(fake_home), "--json", "--strict"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p_shadow.returncode, 0, msg=p_shadow.stdout + p_shadow.stderr)
            rep_shadow = json.loads(p_shadow.stdout)
            shadow_codes = {f["code"] for f in rep_shadow["findings"]}
            self.assertIn("CLI_SHADOW_SKILL_ROOT_NONEMPTY", shadow_codes)

    def test_53_manifest_guide_prek_and_zero_runtime_deps_parity(self) -> None:
        # 1. prek.toml <-> mise.toml <-> docs/clean-install-registry.md (Section 1 & Section 3 rows)
        prek_toml = tomllib.loads((REPO_ROOT / "prek.toml").read_text(encoding="utf-8"))
        mise_toml = tomllib.loads((REPO_ROOT / "mise.toml").read_text(encoding="utf-8"))
        prek_ver = str(prek_toml.get("minimum_prek_version", "")).strip()
        self.assertTrue(prek_ver)
        self.assertEqual(
            mise_toml.get("tools", {}).get("prek"),
            prek_ver,
            msg="mise.toml [tools].prek must match prek.toml minimum_prek_version",
        )
        registry_md = (REPO_ROOT / "docs" / "clean-install-registry.md").read_text(encoding="utf-8")
        sec1_m = re.search(
            r"^### Provisioner Baseline.*?\n(.*?)(?:\n---|\n## )",
            registry_md,
            flags=re.MULTILINE | re.DOTALL,
        )
        self.assertIsNotNone(sec1_m, msg="Missing Section 1 Provisioner Baseline table")
        assert sec1_m is not None
        sec1_prek_rows = [
            ln
            for ln in sec1_m.group(1).splitlines()
            if re.match(r"^\|\s*\*\*`prek`\*\*\s*\|", ln.strip())
        ]
        self.assertEqual(
            len(sec1_prek_rows), 1, msg=f"Expected 1 prek row in Sec 1: {sec1_prek_rows}"
        )
        sec1_cols = [c.strip() for c in sec1_prek_rows[0].strip().strip("|").split("|")]
        self.assertEqual(len(sec1_cols), 6, msg=sec1_cols)
        self.assertTrue(
            sec1_cols[2] == f"`{prek_ver}`" or sec1_cols[2].startswith(f"`{prek_ver}` "),
            msg=f"Section 1 prek version mismatch: {sec1_cols[2]!r} vs {prek_ver!r}",
        )
        self.assertEqual(sec1_cols[3], f"`mise use prek@{prek_ver}`")

        sec3_m = re.search(
            r"^## 3\. Observed Workstation Pin-Parity Baseline.*?\n(.*)$",
            registry_md,
            flags=re.MULTILINE | re.DOTALL,
        )
        self.assertIsNotNone(sec3_m, msg="Missing Section 3 Workstation Pin-Parity Baseline table")
        assert sec3_m is not None
        sec3_prek_rows = [
            ln
            for ln in sec3_m.group(1).splitlines()
            if re.match(r"^\|\s*\*\*`prek`\*\*\s*\|", ln.strip())
        ]
        self.assertEqual(
            len(sec3_prek_rows), 1, msg=f"Expected 1 prek row in Sec 3: {sec3_prek_rows}"
        )
        sec3_cols = [c.strip() for c in sec3_prek_rows[0].strip().strip("|").split("|")]
        self.assertEqual(len(sec3_cols), 4, msg=sec3_cols)
        self.assertEqual(sec3_cols[1], f"`prek {prek_ver}`")
        self.assertEqual(sec3_cols[2], f"`{prek_ver}`")
        self.assertIn(f"`mise use prek@{prek_ver}`", sec3_cols[3])

        # 2. .github/dependabot.yml per-ecosystem cooldown parity (PyYAML if available + strict block parser)
        dep_yml = (REPO_ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")

        def _strip_yaml_comment(raw_line: str) -> str:
            in_sq = False
            in_dq = False
            for idx, ch in enumerate(raw_line):
                if ch == "'" and not in_dq:
                    in_sq = not in_sq
                elif ch == '"' and not in_sq:
                    in_dq = not in_dq
                elif ch == "#" and not in_sq and not in_dq:
                    return raw_line[:idx]
            return raw_line

        updates_blocks: list[dict[str, Any]] = []
        in_updates = False
        updates_indent = -1
        current_item: dict[str, Any] | None = None
        item_indent = -1
        cooldown_indent: int | None = None
        for lineno, raw in enumerate(dep_yml.splitlines(), start=1):
            cleaned = _strip_yaml_comment(raw).rstrip()
            if not cleaned.strip():
                continue
            indent = len(cleaned) - len(cleaned.lstrip(" "))
            stripped = cleaned.lstrip(" ")
            if indent == 0 and stripped == "updates:":
                in_updates = True
                updates_indent = 0
                continue
            if not in_updates:
                continue
            if indent <= updates_indent and not stripped.startswith("- "):
                break
            if stripped.startswith("- ") and (item_indent == -1 or indent <= item_indent):
                item_indent = indent
                current_item = {"ecosystem": None, "cooldown_days": None}
                updates_blocks.append(current_item)
                cooldown_indent = None
                rest = stripped[2:].strip()
                if rest.startswith("package-ecosystem:"):
                    val = rest.split(":", 1)[1].strip().strip("\"'")
                    current_item["ecosystem"] = val
                continue
            if current_item is None:
                continue
            if cooldown_indent is not None and indent <= cooldown_indent:
                cooldown_indent = None
            if stripped.startswith("package-ecosystem:") and indent > item_indent:
                current_item["ecosystem"] = stripped.split(":", 1)[1].strip().strip("\"'")
            elif stripped == "cooldown:" and indent > item_indent:
                cooldown_indent = indent
            elif (
                cooldown_indent is not None
                and indent > cooldown_indent
                and stripped.startswith("default-days:")
            ):
                val_str = stripped.split(":", 1)[1].strip()
                self.assertTrue(
                    val_str.isdigit(),
                    msg=f".github/dependabot.yml:{lineno}: non-integer default-days {val_str!r}",
                )
                current_item["cooldown_days"] = int(val_str)

        self.assertEqual(len(updates_blocks), 2, msg=updates_blocks)
        self.assertEqual(
            {blk["ecosystem"] for blk in updates_blocks},
            {"uv", "github-actions"},
            msg=updates_blocks,
        )
        for blk in updates_blocks:
            self.assertEqual(
                blk["cooldown_days"],
                7,
                msg=f"Dependabot ecosystem {blk['ecosystem']!r} missing cooldown.default-days == 7",
            )
        if importlib.util.find_spec("yaml") is not None:
            yaml_mod = importlib.import_module("yaml")
            dep_doc = yaml_mod.safe_load(dep_yml)
            self.assertEqual(
                {
                    str(u["package-ecosystem"]): u.get("cooldown", {}).get("default-days")
                    for u in dep_doc["updates"]
                },
                {"uv": 7, "github-actions": 7},
            )

        # 3. docs/manifest-guide.md root seal + strict 12/12 ADR 6-column ledger parity
        manifest_data = json.loads(
            (REPO_ROOT / "manifest" / "compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        guide_md = (REPO_ROOT / "docs" / "manifest-guide.md").read_text(encoding="utf-8")
        expected_root_sha = str(manifest_data["integrity"]["sha256"])
        self.assertIn(f"sha256={expected_root_sha}", guide_md)

        ledger_m = re.search(
            r"^## 3\. Sealed 12/12 Repository ADR SHA-256 Ledger\s*\n(.*?)(?:\n---|\n## )",
            guide_md,
            flags=re.MULTILINE | re.DOTALL,
        )
        self.assertIsNotNone(ledger_m, msg="Missing Section 3 ADR ledger in docs/manifest-guide.md")
        assert ledger_m is not None
        adr_row_re = re.compile(
            r"^\|\s*`(ADR-\d{4})`\s*\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|\s*\[`([^`]+)`\]\(([^)]+)\)\s*\|\s*`([0-9,]+)`\s*\|\s*`([0-9a-f]{64})`\s*\|$"
        )
        guide_rows: dict[str, tuple[str, str, str, str, int, str]] = {}
        for ln in ledger_m.group(1).splitlines():
            s = ln.strip()
            if not s.startswith("|"):
                continue
            if s.startswith("| ID |") or s.startswith("| :---"):
                continue
            rm = adr_row_re.match(s)
            self.assertIsNotNone(
                rm, msg=f"Malformed ADR ledger row in docs/manifest-guide.md: {s!r}"
            )
            assert rm is not None
            adr_id, layer, owner, link_text, link_target, bytes_str, sha_hex = rm.groups()
            self.assertNotIn(
                adr_id, guide_rows, msg=f"Duplicate ADR row {adr_id!r} in docs/manifest-guide.md"
            )
            guide_rows[adr_id] = (
                layer,
                owner,
                link_text,
                link_target,
                int(bytes_str.replace(",", "")),
                sha_hex,
            )

        manifest_adrs = {item["id"]: item for item in manifest_data["adr_governance"]["adrs"]}
        self.assertEqual(set(guide_rows), set(manifest_adrs))
        self.assertEqual(len(guide_rows), 12)
        for adr_id, item in manifest_adrs.items():
            disk_bytes = (REPO_ROOT / item["file"]).read_bytes()
            disk_sha = hashlib.sha256(disk_bytes).hexdigest()
            expected_rel_target = item["file"].removeprefix("docs/")
            self.assertEqual(
                guide_rows[adr_id],
                (
                    item["layer"],
                    item["owner_agent"],
                    item["file"],
                    expected_rel_target,
                    len(disk_bytes),
                    disk_sha,
                ),
                msg=adr_id,
            )
            self.assertEqual(item["sha256"], disk_sha, msg=adr_id)

    def test_54_mcp_cache_unreadable_schema_and_instructions_fail_closed(self) -> None:
        audit_path = REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"
        spec = importlib.util.spec_from_file_location("audit_ecosystem_hygiene", audit_path)
        self.assertIsNotNone(spec)
        assert spec is not None and spec.loader is not None
        hygiene = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hygiene)

        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            mcp_root = fake_home / ".gemini" / "antigravity" / "mcp"
            mcp_srv = mcp_root / "demo-mcp"
            mcp_srv.mkdir(parents=True)
            schema_file = mcp_srv / "tool_a.json"
            schema_file.write_text('{"name":"tool_a"}\n', encoding="utf-8")
            inst_file = mcp_srv / "instructions.md"
            inst_file.write_text("# Demo MCP instructions\n", encoding="utf-8")

            # 1. Real stat classification probes (no is_file/is_dir bypass) fail closed on PermissionError
            orig_stat = Path.stat
            for case_label, failing_target, expected_scope in (
                ("mcp_root_stat", mcp_root, "mcp_cache"),
                ("server_dir_stat", mcp_srv, "mcp_cache"),
                ("schema_file_stat", schema_file, "mcp_cache_schema"),
                ("instructions_file_stat", inst_file, "mcp_cache_instructions"),
            ):
                with self.subTest(case=case_label):

                    def _failing_stat(
                        self_path: Path,
                        *args: Any,
                        _target: Path = failing_target,
                        **kwargs: Any,
                    ) -> Any:
                        if self_path == _target:
                            raise PermissionError(errno.EACCES, "Permission denied", str(self_path))
                        return orig_stat(self_path, *args, **kwargs)

                    with mock.patch.object(Path, "stat", _failing_stat):
                        rep = hygiene.run_audit(fake_home)
                    self.assertIs(rep["summary"]["incomplete_coverage"], True)
                    self.assertEqual(rep["summary"]["status"], "WARN")
                    self.assertGreaterEqual(rep["summary"]["severity_counts"]["HIGH"], 1)
                    self.assertIn(
                        (str(failing_target), expected_scope),
                        {
                            (item["path"], item["scope"])
                            for item in rep["summary"]["unreadable_files"]
                        },
                    )
                    self.assertIn("UNREADABLE_ELIGIBLE_FILE", {f["code"] for f in rep["findings"]})

            # 2. Cross-platform mocked PermissionError reading instructions.md fails closed
            orig_safe_read = hygiene._safe_read_text

            def _failing_read(path: Path) -> str:
                if path == inst_file:
                    raise PermissionError(errno.EACCES, "Permission denied", str(path))
                return str(orig_safe_read(path))

            with mock.patch.object(hygiene, "_safe_read_text", side_effect=_failing_read):
                rep_inst = hygiene.run_audit(fake_home)
            self.assertIs(rep_inst["summary"]["incomplete_coverage"], True)
            self.assertEqual(rep_inst["summary"]["status"], "WARN")
            self.assertIn(
                (str(inst_file), "mcp_cache_instructions"),
                {(item["path"], item["scope"]) for item in rep_inst["summary"]["unreadable_files"]},
            )
            self.assertIn("UNREADABLE_ELIGIBLE_FILE", {f["code"] for f in rep_inst["findings"]})

            # 3. Cross-platform mocked PermissionError enumerating MCP server directory fails closed
            orig_iterdir = Path.iterdir

            def _failing_iterdir(self_path: Path) -> Any:
                if self_path == mcp_srv:
                    raise PermissionError(errno.EACCES, "Permission denied", str(self_path))
                return orig_iterdir(self_path)

            with mock.patch.object(Path, "iterdir", _failing_iterdir):
                rep_dir = hygiene.run_audit(fake_home)
            self.assertIs(rep_dir["summary"]["incomplete_coverage"], True)
            self.assertEqual(rep_dir["summary"]["status"], "WARN")
            self.assertIn(
                (str(mcp_srv), "mcp_cache"),
                {(item["path"], item["scope"]) for item in rep_dir["summary"]["unreadable_files"]},
            )

            # 4. Symlink loop inside mcp_cache (real disk loop + Python 3.12 RuntimeError probe)
            orig_resolve = Path.resolve

            def _py312_loop_resolve(self_path: Path, *args: Any, **kwargs: Any) -> Path:
                if self_path == schema_file:
                    raise RuntimeError(f"Symlink loop from {self_path}")
                return orig_resolve(self_path, *args, **kwargs)

            with mock.patch.object(Path, "resolve", _py312_loop_resolve):
                self.assertIs(hygiene._is_forbidden_path(schema_file), True)
                rep_py312 = hygiene.run_audit(fake_home)
            self.assertIs(rep_py312["summary"]["incomplete_coverage"], True)
            self.assertEqual(rep_py312["summary"]["status"], "WARN")
            self.assertIn(
                (str(schema_file), "mcp_cache_schema"),
                {
                    (item["path"], item["scope"])
                    for item in rep_py312["summary"]["unreadable_files"]
                },
            )
            self.assertIn("UNREADABLE_ELIGIBLE_FILE", {f["code"] for f in rep_py312["findings"]})

            with tempfile.TemporaryDirectory() as loop_td:
                loop_home = Path(loop_td)
                loop_mcp = loop_home / ".gemini" / "antigravity" / "mcp"
                loop_srv = loop_mcp / "loop-srv"
                loop_srv.mkdir(parents=True)
                loop_a = loop_srv / "a.json"
                loop_b = loop_srv / "b.json"
                loop_a.symlink_to(loop_b)
                loop_b.symlink_to(loop_a)
                dir_a = loop_mcp / "dir_a"
                dir_b = loop_mcp / "dir_b"
                dir_a.symlink_to(dir_b)
                dir_b.symlink_to(dir_a)

                proc_loop = subprocess.run(
                    [
                        sys.executable,
                        str(audit_path),
                        "--home",
                        str(loop_home),
                        "--json",
                        "--strict",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc_loop.returncode, 1, msg=proc_loop.stdout + proc_loop.stderr)
                rep_loop = json.loads(proc_loop.stdout)
                self.assertIs(rep_loop["summary"]["incomplete_coverage"], True)
                self.assertEqual(rep_loop["summary"]["status"], "WARN")
                loop_paths = {item["path"] for item in rep_loop["summary"]["unreadable_files"]}
                self.assertIn(str(loop_a), loop_paths)
                self.assertIn(str(dir_a), loop_paths)

            # 5. Live POSIX chmod(0o000) --json --strict subprocess checks
            if os.name != "nt":
                for label, target, restore_mode in (
                    ("instructions_file", inst_file, 0o600),
                    ("server_dir", mcp_srv, 0o700),
                    ("mcp_root", mcp_root, 0o700),
                ):
                    with self.subTest(case=label):
                        target.chmod(0o000)
                        try:
                            proc = subprocess.run(
                                [
                                    sys.executable,
                                    str(audit_path),
                                    "--home",
                                    str(fake_home),
                                    "--json",
                                    "--strict",
                                ],
                                capture_output=True,
                                text=True,
                                check=False,
                            )
                            self.assertEqual(proc.returncode, 1, msg=proc.stdout + proc.stderr)
                            rep = json.loads(proc.stdout)
                            self.assertIs(rep["summary"]["incomplete_coverage"], True)
                            self.assertEqual(rep["summary"]["status"], "WARN")
                            self.assertIn(
                                str(target),
                                {item["path"] for item in rep["summary"]["unreadable_files"]},
                            )
                        finally:
                            target.chmod(restore_mode)

    def test_55_eligible_charter_rule_skill_resolve_errors_fail_closed(self) -> None:
        audit_path = REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"
        spec = importlib.util.spec_from_file_location("audit_ecosystem_hygiene", audit_path)
        self.assertIsNotNone(spec)
        assert spec is not None and spec.loader is not None
        hygiene = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hygiene)

        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            charter = fake_home / ".gemini" / "GEMINI.md"
            charter.parent.mkdir(parents=True)
            charter.write_text("# Charter\n\n1. Fail closed.\n", encoding="utf-8")
            rules_dir = fake_home / ".gemini" / "config" / "rules"
            rules_dir.mkdir(parents=True)
            rule_file = rules_dir / "guard.md"
            rule_file.write_text("---\ntrigger: always_on\n---\n# Guard\n", encoding="utf-8")
            skill_file = fake_home / ".agents" / "skills" / "demo" / "SKILL.md"
            skill_file.parent.mkdir(parents=True)
            skill_file.write_text(
                "---\nname: demo\ndescription: Use when testing resolve errors.\n---\n# Demo\n",
                encoding="utf-8",
            )

            orig_resolve = Path.resolve
            for case_label, target, exc_obj in (
                ("charter_oserror", charter, PermissionError(errno.EACCES, "Permission denied")),
                ("charter_runtime", charter, RuntimeError(f"Symlink loop from {charter}")),
                ("rule_runtime", rule_file, RuntimeError(f"Symlink loop from {rule_file}")),
                ("skill_runtime", skill_file, RuntimeError(f"Symlink loop from {skill_file}")),
            ):
                with self.subTest(case=case_label):

                    def _failing_resolve(
                        self_path: Path,
                        *args: Any,
                        _target: Path = target,
                        _exc: BaseException = exc_obj,
                        **kwargs: Any,
                    ) -> Path:
                        if self_path == _target:
                            raise _exc
                        return orig_resolve(self_path, *args, **kwargs)

                    with mock.patch.object(Path, "resolve", _failing_resolve):
                        buf = io.StringIO()
                        with contextlib.redirect_stdout(buf):
                            rc = hygiene.main(["--home", str(fake_home), "--json", "--strict"])
                    self.assertEqual(rc, 1, msg=buf.getvalue())
                    rep = json.loads(buf.getvalue())
                    self.assertIs(rep["summary"]["incomplete_coverage"], True)
                    self.assertEqual(rep["summary"]["status"], "WARN")
                    self.assertGreaterEqual(rep["summary"]["severity_counts"]["HIGH"], 1)
                    self.assertIn(
                        str(target),
                        {item["path"] for item in rep["summary"]["unreadable_files"]},
                    )
                    self.assertIn("UNREADABLE_ELIGIBLE_FILE", {f["code"] for f in rep["findings"]})

        # Live subprocess symlink loop on eligible global charter fails closed under --strict
        with tempfile.TemporaryDirectory() as loop_td:
            loop_home = Path(loop_td)
            gemini_dir = loop_home / ".gemini"
            gemini_dir.mkdir(parents=True)
            charter_link = gemini_dir / "GEMINI.md"
            loop_peer = gemini_dir / "loop_charter.md"
            charter_link.symlink_to(loop_peer)
            loop_peer.symlink_to(charter_link)

            proc = subprocess.run(
                [
                    sys.executable,
                    str(audit_path),
                    "--home",
                    str(loop_home),
                    "--json",
                    "--strict",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1, msg=proc.stdout + proc.stderr)
            rep_loop = json.loads(proc.stdout)
            self.assertIs(rep_loop["summary"]["incomplete_coverage"], True)
            self.assertEqual(rep_loop["summary"]["status"], "WARN")
            self.assertIn(
                str(charter_link),
                {item["path"] for item in rep_loop["summary"]["unreadable_files"]},
            )

        # Live subprocess symlink loop on enumerated skill directory fails closed (incl. Python 3.14 ELOOP)
        with tempfile.TemporaryDirectory() as skill_td:
            skill_home = Path(skill_td)
            skills_root = skill_home / ".agents" / "skills"
            skills_root.mkdir(parents=True)
            skill_a = skills_root / "loop-a"
            skill_b = skills_root / "loop-b"
            skill_a.symlink_to(skill_b)
            skill_b.symlink_to(skill_a)

            proc_skill = subprocess.run(
                [
                    sys.executable,
                    str(audit_path),
                    "--home",
                    str(skill_home),
                    "--json",
                    "--strict",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_skill.returncode, 1, msg=proc_skill.stdout + proc_skill.stderr)
            rep_skill = json.loads(proc_skill.stdout)
            self.assertIs(rep_skill["summary"]["incomplete_coverage"], True)
            self.assertEqual(rep_skill["summary"]["status"], "WARN")
            skill_paths = {item["path"] for item in rep_skill["summary"]["unreadable_files"]}
            self.assertIn(str(skill_a), skill_paths)
            self.assertIn(str(skill_b), skill_paths)

    def test_56_runtime_convergence_rationale_v3_4_0_and_backward_compat(self) -> None:
        # 1. Archived v3.3.13 / schema 2.2.0 manifest without runtime_convergence_rationale passes
        with self.subTest(case="v3_3_13_without_runtime_convergence_rationale"):
            td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
            try:
                data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
                data["metadata"]["manifest_version"] = "3.3.13"
                data["metadata"]["schema_version"] = "2.2.0"
                data.pop("runtime_convergence_rationale", None)
                tmp_manifest.write_text(json.dumps(data), encoding="utf-8")
                rc, out = _run_quiet(vm.run_seal, tmp_manifest, tmp_schema, troot)
                self.assertEqual(rc, 0, msg=out)
                self.assertIn("[02][PASS] schema_validation: 0 errors", out)
                self.assertIn("[14][PASS] saturation_proof_invariants", out)
            finally:
                td.cleanup()

        # 2. Dropping EACH of the 12 required runtime IDs individually fails Gate [14] (and schema)
        required_12_ids = (
            "antigravity",
            "claude_code",
            "codex",
            "opencode",
            "pi",
            "orca",
            "oh_my_pi",
            "goose",
            "cline",
            "cursor",
            "hermes_agent",
            "omc_omx_omo_ruflo",
        )
        for dropped_id in required_12_ids:
            with self.subTest(drop_required_id=dropped_id):
                td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
                try:
                    data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
                    data["runtime_convergence_rationale"]["decisions"] = [
                        item
                        for item in data["runtime_convergence_rationale"]["decisions"]
                        if item["id"] != dropped_id
                    ]
                    tmp_manifest.write_text(json.dumps(data), encoding="utf-8")
                    rc, out = _run_quiet(vm.run_seal, tmp_manifest, tmp_schema, troot)
                    self.assertEqual(rc, 1, msg=f"drop {dropped_id}:\n{out}")
                    self.assertIn(
                        "[14][FAIL] saturation_proof_invariants",
                        out,
                        msg=f"drop {dropped_id}:\n{out}",
                    )
                    self.assertIn(dropped_id, out, msg=f"drop {dropped_id}:\n{out}")
                finally:
                    td.cleanup()

        # 3. v3.4.0 adversarial semantic & schema mutations fail Gate [14] (and Gate [02] where applicable)
        def _drop_block(d: dict[str, Any]) -> None:
            d.pop("runtime_convergence_rationale", None)

        def _swap_goose_for_dummy(d: dict[str, Any]) -> None:
            for item in d["runtime_convergence_rationale"]["decisions"]:
                if item["id"] == "goose":
                    item["id"] = "dummy_peer_12"

        def _trailing_newline_goose(d: dict[str, Any]) -> None:
            for item in d["runtime_convergence_rationale"]["decisions"]:
                if item["id"] == "goose":
                    item["id"] = "goose\n"

        def _dup_id(d: dict[str, Any]) -> None:
            decs = d["runtime_convergence_rationale"]["decisions"]
            decs.append(dict(decs[0]))

        def _misclassify_omp_wrapper(d: dict[str, Any]) -> None:
            for item in d["runtime_convergence_rationale"]["decisions"]:
                if item["id"] == "oh_my_pi":
                    item["taxonomy"] = "meta_harness_wrapper"

        def _misclassify_omp_adopt_primary(d: dict[str, Any]) -> None:
            for item in d["runtime_convergence_rationale"]["decisions"]:
                if item["id"] == "oh_my_pi":
                    item["taxonomy"] = "primary_harness"
                    item["decision"] = "adopt_primary"

        def _misclassify_omp_adopt_peer(d: dict[str, Any]) -> None:
            for item in d["runtime_convergence_rationale"]["decisions"]:
                if item["id"] == "oh_my_pi":
                    item["decision"] = "adopt_peer"

        def _empty_gaps(d: dict[str, Any]) -> None:
            d["runtime_convergence_rationale"]["decisions"][0]["verified_gaps_or_risks"] = []

        def _blank_rationale(d: dict[str, Any]) -> None:
            d["runtime_convergence_rationale"]["decisions"][0]["convergence_rationale"] = "   \t\n "

        def _blank_guardrail(d: dict[str, Any]) -> None:
            d["runtime_convergence_rationale"]["decisions"][0]["operational_guardrails"] = ["   "]

        def _non_https_evidence(d: dict[str, Any]) -> None:
            d["runtime_convergence_rationale"]["decisions"][0]["primary_evidence_urls"] = [
                "http://github.com/can1357/oh-my-pi"
            ]

        def _empty_host_evidence(d: dict[str, Any]) -> None:
            d["runtime_convergence_rationale"]["decisions"][0]["primary_evidence_urls"] = [
                "https:///"
            ]

        def _empty_host_upstream(d: dict[str, Any]) -> None:
            d["runtime_convergence_rationale"]["decisions"][0]["upstream_url"] = "https:///"

        mutations = [
            ("missing_block_on_3_4_0", _drop_block, False),
            ("missing_required_goose_with_12_items", _swap_goose_for_dummy, True),
            ("trailing_newline_goose_id", _trailing_newline_goose, False),
            ("duplicate_decision_id", _dup_id, False),
            ("omp_misclassified_as_meta_wrapper", _misclassify_omp_wrapper, True),
            ("omp_valid_enum_primary_adopt_primary", _misclassify_omp_adopt_primary, True),
            ("omp_valid_enum_peer_adopt_peer", _misclassify_omp_adopt_peer, True),
            ("empty_verified_gaps_or_risks", _empty_gaps, False),
            ("whitespace_only_convergence_rationale", _blank_rationale, False),
            ("whitespace_only_operational_guardrail", _blank_guardrail, False),
            ("non_https_evidence_url", _non_https_evidence, False),
            ("empty_host_https_evidence_url", _empty_host_evidence, False),
            ("empty_host_https_upstream_url", _empty_host_upstream, False),
        ]
        for label, mutate, expect_schema_pass in mutations:
            with self.subTest(mutation=label):
                td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
                try:
                    data = json.loads(tmp_manifest.read_text(encoding="utf-8"))
                    mutate(data)
                    tmp_manifest.write_text(json.dumps(data), encoding="utf-8")
                    rc, out = _run_quiet(vm.run_seal, tmp_manifest, tmp_schema, troot)
                    self.assertEqual(rc, 1, msg=f"{label}:\n{out}")
                    self.assertIn(
                        "[14][FAIL] saturation_proof_invariants", out, msg=f"{label}:\n{out}"
                    )
                    if expect_schema_pass:
                        self.assertIn(
                            "[02][PASS] schema_validation: 0 errors", out, msg=f"{label}:\n{out}"
                        )
                    elif label in {
                        "trailing_newline_goose_id",
                        "whitespace_only_convergence_rationale",
                        "whitespace_only_operational_guardrail",
                        "empty_host_https_evidence_url",
                        "empty_host_https_upstream_url",
                    }:
                        self.assertIn("[02][FAIL] schema_validation", out, msg=f"{label}:\n{out}")
                finally:
                    td.cleanup()

    def test_57_gate_18_excluded_harness_diagnostic_separation(self) -> None:
        # 1. oh-my-pi in repo config emits excluded standalone peer harness diagnostic
        with self.subTest(case="oh_my_pi_excluded_peer_diagnostic"):
            td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
            try:
                pyproject = troot / "pyproject.toml"
                pyproject.write_text(
                    pyproject.read_text(encoding="utf-8") + "\n# accidental oh-my-pi pin\n",
                    encoding="utf-8",
                )
                rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
                self.assertEqual(rc, 1, msg=out)
                self.assertIn("[18][FAIL] agy_practice_plugin_and_zero_wrapper_contract", out)
                self.assertIn("excluded standalone peer harness reference", out)
                self.assertNotIn("banned meta-harness wrapper", out)
            finally:
                td.cleanup()

        # 2. orca.yaml invoking bare, path-qualified, chained, quoted, or wrapper omp fails Gate [18]
        for case_name, setup_cmd in (
            ("orca_yaml_bare_omp_invocation", "omp --version"),
            ("orca_yaml_path_qualified_omp_invocation", "/usr/local/bin/omp --help"),
            ("orca_yaml_dot_slash_omp", "./omp"),
            ("orca_yaml_chained_omp_invocation", "echo hi && /usr/local/bin/omp --version"),
            ("orca_yaml_quoted_omp_invocation", '"omp --version"'),
            ("orca_yaml_mise_wrapper_omp", "mise x -- omp --version"),
        ):
            with self.subTest(case=case_name):
                td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
                try:
                    orca_yml = troot / "orca.yaml"
                    orca_yml.write_text(
                        orca_yml.read_text(encoding="utf-8").replace("mise install", setup_cmd),
                        encoding="utf-8",
                    )
                    rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
                    self.assertEqual(rc, 1, msg=out)
                    self.assertIn("[17][PASS] repo_scaffolding_and_portal_integrity", out)
                    self.assertIn("[18][FAIL] agy_practice_plugin_and_zero_wrapper_contract", out)
                    self.assertIn("excluded standalone peer harness reference", out)
                    self.assertNotIn("banned meta-harness wrapper", out)
                finally:
                    td.cleanup()

        # 2b. Array-form command-position helper coverage
        self.assertEqual(
            vm._find_excluded_harness_ref('setup: ["/usr/local/bin/omp", "--version"]'),
            "/usr/local/bin/omp",
        )
        self.assertEqual(vm._find_excluded_harness_ref('setup: ["omp --version"]'), "omp")
        self.assertEqual(vm._find_excluded_harness_ref('run = ["echo ok", "omp --version"]'), "omp")
        self.assertIsNone(vm._find_excluded_harness_ref('setup: ["mkdir", "-p", "build/omp"]'))
        self.assertIsNone(vm._find_excluded_harness_ref('run = ["mkdir -p build/omp"]'))
        self.assertIsNone(vm._match_omp_cmd(["/usr/bin/env", "--unset", "omp", "/bin/echo", "ok"]))
        self.assertIsNone(vm._match_omp_cmd(["/usr/bin/env", "--chdir", "omp", "/bin/echo", "ok"]))
        self.assertIsNone(vm._match_omp_cmd(["/usr/bin/env", "-iu", "omp", "/bin/echo", "ok"]))
        self.assertIsNone(vm._match_omp_cmd(["/usr/bin/env", "--", "-u", "omp"]))
        self.assertEqual(
            vm._match_omp_cmd(["/usr/bin/env", "--split-string=omp --version"]),
            "omp",
        )
        self.assertEqual(
            vm._match_omp_cmd(["/usr/bin/env", "-S", "sh -c 'echo ok && omp --version'"]),
            "omp",
        )
        self.assertIsNone(
            vm._match_omp_cmd(["/usr/bin/env", "-S", "-u omp /bin/echo ok"]),
        )
        self.assertIsNone(vm._match_omp_cmd(["exec", "-ca", "omp", "/bin/echo", "ok"]))
        self.assertEqual(vm._match_omp_cmd(["exec", "--", "omp", "--version"]), "omp")
        self.assertIsNone(vm._match_shell_omp('env -u FOO LABEL="check omp" /bin/echo ok'))
        self.assertIsNone(vm._match_shell_omp('LABEL="check omp" /bin/echo ok'))
        self.assertIsNone(vm._match_shell_omp('echo "hi; omp"'))
        self.assertIsNone(vm._match_shell_omp("echo 'hi; omp'"))
        self.assertIsNone(vm._match_shell_omp("echo '$(omp --version)'"))
        self.assertIsNone(vm._match_shell_omp("echo '`omp --version`'"))
        self.assertIsNone(vm._match_shell_omp("echo $(date) omp"))
        self.assertIsNone(vm._match_shell_omp("echo ok # omp --version"))
        self.assertIsNone(vm._match_shell_omp('env -u FOO LABEL="check \\"omp\\"" /bin/echo ok'))
        self.assertIsNone(
            vm._match_shell_omp('echo "$(env -u FOO LABEL="check omp" /bin/echo ok)"')
        )
        self.assertIsNone(vm._match_shell_omp('echo "unclosed quote'))
        self.assertEqual(vm._match_shell_omp('env -u FOO LABEL="check" omp --version'), "omp")
        self.assertEqual(vm._match_shell_omp('echo "hi; omp" && omp --version'), "omp")
        self.assertEqual(vm._match_shell_omp("echo ok&&omp --version"), "omp")
        self.assertEqual(vm._match_shell_omp("echo $(omp --version)"), "omp")
        self.assertEqual(vm._match_shell_omp('echo "$(omp --version)"'), "omp")
        self.assertEqual(vm._match_shell_omp('echo "it\'s $(omp --version)"'), "omp")
        self.assertEqual(vm._match_shell_omp("echo `omp --version`"), "omp")
        self.assertEqual(vm._match_shell_omp('echo "`omp --version`"'), "omp")
        self.assertEqual(vm._match_shell_omp("FOO=$(date) omp --version"), "omp")
        self.assertEqual(vm._match_shell_omp("echo ok # omp\nomp --version"), "omp")
        self.assertEqual(vm._match_shell_omp(r"C:\bin\omp.exe --version"), r"C:\bin\omp.exe")
        self.assertEqual(vm._match_shell_omp('echo "unclosed && omp --version'), "omp")
        self.assertEqual(vm._match_shell_omp("echo docs#intro && omp --version"), "omp")
        self.assertEqual(vm._match_shell_omp('echo "#tag" && omp --version'), "omp")
        self.assertEqual(vm._match_shell_omp('echo ""#tag && omp --version'), "omp")
        self.assertEqual(vm._match_shell_omp(r"echo a\ #tag && omp --version"), "omp")
        self.assertEqual(vm._match_shell_omp("echo 'a\\' && omp --version"), "omp")
        self.assertEqual(vm._match_shell_omp("echo ok 2>&1 && omp --version"), "omp")
        self.assertEqual(vm._match_shell_omp("if true; then omp --version; fi"), "omp")
        self.assertIsNone(vm._match_shell_omp('echo "&" omp'))
        self.assertIsNone(vm._match_shell_omp('echo ";" omp'))
        self.assertIsNone(vm._match_shell_omp("echo '&&' omp"))
        self.assertIsNone(vm._match_shell_omp('echo "|" omp'))
        self.assertIsNone(vm._match_shell_omp(r"echo \& omp"))
        self.assertIsNone(vm._match_shell_omp(r"echo \; omp"))
        self.assertIsNone(vm._match_shell_omp(r"echo \| omp"))
        self.assertIsNone(vm._match_shell_omp("echo ok # $(omp --version)"))
        self.assertIsNone(vm._match_shell_omp("echo ok 2>&1 omp"))
        self.assertIsNone(vm._match_shell_omp('echo "hi\nomp"'))
        self.assertIsNone(
            vm._match_shell_omp("echo ok \\\n# optional next step: echo ready && omp --version")
        )
        self.assertIsNone(
            vm._match_shell_omp("echo ok \\\r\n# optional next step: echo ready && omp --version")
        )
        self.assertEqual(vm._match_shell_omp("echo ok \\\r\nomp --version"), "omp")
        self.assertEqual(vm._match_shell_omp("echo ok\\\r\nomp --version"), "omp")
        self.assertIsNone(vm._match_shell_omp("echo ok \\\n\\\n# comment && omp --version"))
        self.assertIsNone(vm._match_shell_omp("echo ok \\\\\n# comment && omp --version"))
        self.assertEqual(vm._match_shell_omp("echo ok \\\n&& omp --version"), "omp")
        self.assertEqual(vm._match_shell_omp("om\\\np --version"), "omp")
        self.assertIsNone(vm._match_shell_omp("om\\\r\np --version"))
        self.assertEqual(vm._match_shell_omp('"om\\\np" --version'), "omp")
        self.assertIsNone(vm._match_shell_omp('"om\\\r\np" --version'))
        self.assertEqual(
            vm._match_shell_omp("echo 'a \\\n# not a comment' && omp --version"), "omp"
        )
        self.assertEqual(
            vm._match_shell_omp('echo "a \\\n# not a comment" && omp --version'), "omp"
        )
        self.assertEqual(vm._match_shell_omp("echo a\\\n#tag && omp --version"), "omp")
        self.assertEqual(vm._match_shell_omp("echo $(om\\\np --version)"), "omp")
        self.assertEqual(vm._match_shell_omp('echo "$(om\\\np --version)"'), "omp")

        # 2c. mise.toml task run string & list-of-scripts coverage
        for case_name, mise_task_block, expect_fail in (
            ("mise_task_run_str_omp", '\n[tasks.check_omp]\nrun = "omp --version"\n', True),
            (
                "mise_task_run_list_single_omp",
                '\n[tasks.check_omp]\nrun = ["omp --version"]\n',
                True,
            ),
            (
                "mise_task_run_list_second_omp",
                '\n[tasks.check_omp]\nrun = ["echo ok", "omp --version"]\n',
                True,
            ),
            (
                "mise_task_run_list_single_quoted_omp",
                "\n[tasks.check_omp]\nrun = ['echo ok', 'omp --version']\n",
                True,
            ),
            (
                "mise_task_run_multiline_str_omp",
                '\n[tasks.check_omp]\nrun = """\necho ok\nomp --version\n"""\n',
                True,
            ),
            (
                "mise_task_run_list_benign_mkdir_build_omp",
                '\n[tasks.prep]\nrun = ["mkdir -p build/omp"]\n',
                False,
            ),
            (
                "mise_task_dir_and_list_benign_build_omp",
                '\n[tasks.prep]\ndir = "build/omp"\nrun = ["mkdir -p build/omp"]\n',
                False,
            ),
            (
                "mise_task_skip_if_omp",
                '\n[tasks.check_skip]\nskip_if = "omp --version"\nrun = "echo ok"\n',
                True,
            ),
            (
                "mise_task_skip_if_benign_bracket_build_omp",
                '\n[tasks.check_skip_ok]\nskip_if = "[ -d build/omp ]"\nrun = "mkdir -p build/omp"\n',
                False,
            ),
            (
                "mise_shell_alias_omp",
                '\n[shell_alias]\npeer_version = "omp --version"\n',
                True,
            ),
            (
                "mise_hooks_enter_omp",
                '\n[hooks]\nenter = "omp --version"\n',
                True,
            ),
            (
                "mise_hooks_enter_plural_scripts_omp",
                '\n[hooks.enter]\nshell = "bash"\nscripts = ["omp --version"]\n',
                True,
            ),
            (
                "mise_hooks_enter_plural_scripts_benign_build_omp",
                '\n[hooks.enter]\nshell = "bash"\nscripts = ["mkdir -p build/omp"]\n',
                False,
            ),
            (
                "mise_hooks_enter_inline_table_script_omp",
                '\n[hooks]\nenter = [{ script = "omp --version" }]\n',
                True,
            ),
            (
                "mise_vars_script_data_only_benign_build_omp",
                '\n[vars]\nscript = "build/omp"\n\n[tasks.prep]\nrun = "mkdir -p {{vars.script}}"\n',
                False,
            ),
            (
                "mise_env_script_data_only_benign_build_omp",
                '\n[env]\nscript = "build/omp"\n\n[tasks.prep]\nrun = "mkdir -p $script"\n',
                False,
            ),
            (
                "mise_tools_postinstall_omp",
                '\n[tools.demo]\nversion = "1.0.0"\npostinstall = "omp --version"\n',
                True,
            ),
            (
                "mise_task_run_windows_omp",
                '\n[tasks.win_omp]\nrun_windows = "omp --version"\n',
                True,
            ),
            (
                "mise_task_shell_omp",
                '\n[tasks.shell_omp]\nshell = "omp -c"\nrun = "echo ok"\n',
                True,
            ),
            (
                "mise_structured_task_call_args_list_benign_build_omp",
                '\n[tasks.prepare_directory]\nrun = "mkdir -p $1"\n'
                '\n[tasks.caller]\nrun = [{ task = "prepare_directory", args = ["build/omp"] }]\n',
                False,
            ),
            (
                "mise_structured_task_call_args_str_benign_build_omp",
                '\n[tasks.prepare_directory]\nrun = "mkdir -p $1"\n'
                '\n[tasks.caller]\nrun = [{ task = "prepare_directory", args = "build/omp" }]\n',
                False,
            ),
            (
                "mise_structured_task_call_mixed_with_omp_script",
                '\n[tasks.prepare_directory]\nrun = "mkdir -p $1"\n'
                '\n[tasks.caller]\nrun = [{ task = "prepare_directory", args = ["build/omp"] }, "omp --version"]\n',
                True,
            ),
            (
                "mise_watch_files_run_omp",
                '\n[[watch_files]]\npatterns = ["src/**"]\nrun = "omp --version"\n',
                True,
            ),
            (
                "mise_watch_files_patterns_benign_build_omp",
                '\n[[watch_files]]\npatterns = ["build/omp"]\nrun = "echo ok"\n',
                False,
            ),
            (
                "mise_wrappers_command_omp",
                '\n[wrappers.demo]\ncommand = "omp --version"\n',
                True,
            ),
            (
                "mise_wrappers_shorthand_omp",
                '\n[wrappers]\ndemo = "omp"\n',
                True,
            ),
            (
                "mise_wrappers_args_benign_build_omp",
                '\n[wrappers.demo]\ncommand = "mkdir"\nargs = ["-p", "build/omp"]\n',
                False,
            ),
            (
                "mise_task_templates_run_omp",
                '\n[task_templates.base]\nrun = "omp --version"\n'
                '\n[tasks.child]\nextends = "base"\n',
                True,
            ),
            (
                "mise_task_templates_benign_build_omp",
                '\n[task_templates.base]\ndir = "build/omp"\nrun = "mkdir -p build/omp"\n'
                '\n[tasks.child]\nextends = "base"\n',
                False,
            ),
            (
                "mise_doctor_checks_table_run_omp",
                '\n[doctor.checks.demo]\nrun = "omp --version"\n',
                True,
            ),
            (
                "mise_doctor_checks_array_run_omp",
                '\n[[doctor.checks]]\nrun = "omp --version"\n',
                True,
            ),
            (
                "mise_doctor_checks_benign_build_omp",
                '\n[doctor.checks.demo]\ndescription = "build/omp"\nhint = "build/omp"\n'
                'run = "mkdir -p build/omp"\n',
                False,
            ),
            (
                "mise_bootstrap_final_hook_table_run_omp",
                '\n[bootstrap.hooks.final]\nrun = "omp --version"\n',
                True,
            ),
            (
                "mise_bootstrap_final_hook_str_omp",
                '\n[bootstrap.hooks]\nfinal = "omp --version"\n',
                True,
            ),
            (
                "mise_bootstrap_final_hook_benign_build_omp",
                '\n[bootstrap.hooks.final]\ndescription = "build/omp"\n'
                'run = "mkdir -p build/omp"\n',
                False,
            ),
            (
                "mise_daemons_run_omp",
                '\n[settings]\nexperimental = true\n\n[daemons.bg]\nrun = "omp --version"\n',
                True,
            ),
            (
                "mise_daemons_ready_cmd_omp",
                "\n[settings]\nexperimental = true\n"
                '\n[daemons.bg]\nrun = "echo ok"\nready_cmd = "omp --version"\n',
                True,
            ),
            (
                "mise_daemons_benign_build_omp",
                "\n[settings]\nexperimental = true\n"
                '\n[daemons.bg]\nrun = "mkdir -p build/omp"\nready_cmd = "test -d build/omp"\n',
                False,
            ),
            (
                "mise_tools_script_named_benign_build_omp",
                '\nscript = "build/omp"\n\n[tools.demo]\nversion = "build/omp"\n',
                False,
            ),
            (
                "mise_doctor_checks_named_env_run_omp",
                '\n[doctor.checks.env]\nrun = "omp --version"\n',
                True,
            ),
            (
                "mise_daemons_named_files_run_omp",
                '\n[settings]\nexperimental = true\n\n[daemons.files]\nrun = "omp --version"\n',
                True,
            ),
            (
                "mise_doctor_checks_named_tasks_hint_benign_build_omp",
                '\n[doctor.checks.tasks]\nrun = "echo ok"\nhint = "build/omp"\n',
                False,
            ),
            (
                "mise_daemons_init_str_omp",
                "\n[settings]\nexperimental = true\n"
                '\n[daemons.app]\nrun = "echo ok"\ninit = "omp --version"\n',
                True,
            ),
            (
                "mise_daemons_init_list_omp",
                "\n[settings]\nexperimental = true\n"
                '\n[daemons.app]\nrun = "echo ok"\ninit = ["echo setup", "omp --version"]\n',
                True,
            ),
            (
                "mise_daemons_init_list_benign_build_omp",
                "\n[settings]\nexperimental = true\n"
                '\n[daemons.app]\nrun = "echo ok"\ninit = ["mkdir -p build/omp"]\n',
                False,
            ),
            (
                "mise_tasks_named_env_run_omp",
                '\n[tasks.env]\nrun = "omp --version"\n',
                True,
            ),
            (
                "mise_wrappers_named_vars_command_omp",
                '\n[wrappers.vars]\ncommand = "omp --version"\n',
                True,
            ),
            (
                "mise_shell_alias_named_vars_omp",
                '\n[shell_alias]\nvars = "omp --version"\n',
                True,
            ),
            (
                "mise_tools_postinstall_table_run_omp",
                '\n[tools.demo]\nversion = "1.0.0"\n'
                'postinstall = { run = "omp --version", when = "always" }\n',
                True,
            ),
            (
                "mise_deps_named_env_run_omp",
                '\n[deps.env]\nrun = "omp --version"\n',
                True,
            ),
            (
                "mise_daemons_command_argv_omp",
                "\n[settings]\nexperimental = true\n"
                '\n[daemons.container]\nimage = "alpine"\ncommand = ["omp", "--version"]\n',
                True,
            ),
            (
                "mise_daemons_command_argv_benign_build_omp",
                "\n[settings]\nexperimental = true\n"
                '\n[daemons.container]\nimage = "alpine"\ncommand = ["mkdir", "-p", "build/omp"]\n',
                False,
            ),
            (
                "mise_bootstrap_compose_engine_command_list_omp",
                '\n[bootstrap.compose.app]\nproject_dir = "."\nengine_command = ["omp"]\n',
                True,
            ),
            (
                "mise_bootstrap_compose_engine_command_path_omp",
                '\n[bootstrap.compose.app]\nproject_dir = "."\nengine_command = ["/usr/local/bin/omp", "compose"]\n',
                True,
            ),
            (
                "mise_bootstrap_compose_engine_command_benign_docker",
                '\n[bootstrap.compose.app]\nproject_dir = "."\nengine_command = ["docker", "compose"]\n',
                False,
            ),
            (
                "mise_settings_unix_default_file_shell_args_omp",
                '\n[settings]\nunix_default_file_shell_args = "omp -c"\n',
                True,
            ),
            (
                "mise_settings_windows_default_file_shell_args_omp",
                '\n[settings]\nwindows_default_file_shell_args = "omp /c"\n',
                True,
            ),
            (
                "mise_oci_entrypoint_echo_cmd_build_omp_benign",
                '\n[oci]\nentrypoint = ["/bin/echo"]\ncmd = ["build/omp"]\n',
                False,
            ),
            (
                "mise_oci_cmd_only_omp",
                '\n[oci]\ncmd = ["omp", "--version"]\n',
                True,
            ),
            (
                "mise_oci_cmd_only_benign_build_omp",
                '\n[oci]\ncmd = ["mkdir", "-p", "build/omp"]\n',
                False,
            ),
            (
                "mise_oci_entrypoint_sh_c_cmd_omp",
                '\n[oci]\nentrypoint = ["/bin/sh", "-c"]\ncmd = ["omp --version"]\n',
                True,
            ),
            (
                "mise_oci_entrypoint_sh_c_cmd_benign_build_omp",
                '\n[oci]\nentrypoint = ["/bin/sh", "-c"]\ncmd = ["mkdir -p build/omp"]\n',
                False,
            ),
            (
                "mise_oci_entrypoint_env_unset_omp_benign",
                '\n[oci]\nentrypoint = ["/usr/bin/env"]\ncmd = ["-u", "omp", "/bin/echo", "ok"]\n',
                False,
            ),
            (
                "mise_oci_entrypoint_env_unset_other_omp_fail",
                '\n[oci]\nentrypoint = ["/usr/bin/env"]\ncmd = ["-u", "FOO", "omp", "--version"]\n',
                True,
            ),
            (
                "mise_oci_entrypoint_env_double_dash_omp_fail",
                '\n[oci]\nentrypoint = ["/usr/bin/env"]\ncmd = ["--", "omp", "--version"]\n',
                True,
            ),
            (
                "mise_oci_entrypoint_env_split_string_omp_fail",
                '\n[oci]\nentrypoint = ["/usr/bin/env"]\ncmd = ["-S", "omp --version"]\n',
                True,
            ),
            (
                "mise_oci_entrypoint_env_split_string_benign",
                '\n[oci]\nentrypoint = ["/usr/bin/env"]\ncmd = ["-S", "echo build/omp"]\n',
                False,
            ),
            (
                "mise_task_run_env_unset_omp_benign",
                '\n[tasks.env_ok]\nrun = "env -u omp /bin/echo ok"\n',
                False,
            ),
            (
                "mise_task_run_env_unset_other_omp_fail",
                '\n[tasks.env_bad]\nrun = "env -u FOO omp --version"\n',
                True,
            ),
            (
                "mise_task_run_env_chdir_omp_benign",
                '\n[tasks.env_chdir_ok]\nrun = "env -C omp /bin/echo ok"\n',
                False,
            ),
            (
                "mise_task_run_env_split_string_omp_fail",
                "\n[tasks.env_s_bad]\nrun = 'env -S \"omp --version\"'\n",
                True,
            ),
            (
                "mise_task_run_env_split_string_benign",
                "\n[tasks.env_s_ok]\nrun = 'env -S \"echo build/omp\"'\n",
                False,
            ),
            (
                "mise_task_run_exec_argv0_omp_benign",
                '\n[tasks.exec_ok]\nrun = "exec -a omp /bin/echo ok"\n',
                False,
            ),
            (
                "mise_task_run_exec_argv0_other_omp_fail",
                '\n[tasks.exec_bad]\nrun = "exec -a foo omp --version"\n',
                True,
            ),
            (
                "mise_task_run_env_quoted_assignment_omp_benign",
                "\n[tasks.example]\nrun = 'env -u FOO LABEL=\"check omp\" /bin/echo ok'\n",
                False,
            ),
            (
                "mise_task_run_quoted_assignment_omp_benign",
                "\n[tasks.assign_ok]\nrun = 'LABEL=\"check omp\" /bin/echo ok'\n",
                False,
            ),
            (
                "mise_task_run_quoted_semicolon_omp_benign",
                "\n[tasks.quote_semi_ok]\nrun = 'echo \"hi; omp\"'\n",
                False,
            ),
            (
                "mise_task_run_env_quoted_assignment_then_omp_fail",
                "\n[tasks.env_assign_bad]\nrun = 'env -u FOO LABEL=\"check\" omp --version'\n",
                True,
            ),
            (
                "mise_task_run_chained_and_omp_fail",
                "\n[tasks.chained_bad]\nrun = 'echo ok && omp --version'\n",
                True,
            ),
            (
                "mise_task_run_subshell_omp_fail",
                "\n[tasks.subshell_bad]\nrun = 'echo $(omp --version)'\n",
                True,
            ),
            (
                "mise_task_run_midword_hash_then_omp_fail",
                "\n[tasks.midword_hash_bad]\nrun = 'echo docs#intro && omp --version'\n",
                True,
            ),
            (
                "mise_task_run_quoted_ampersand_omp_benign",
                "\n[tasks.quoted_amp_ok]\nrun = 'echo \"&\" omp'\n",
                False,
            ),
            (
                "mise_task_run_quoted_semi_arg_omp_benign",
                "\n[tasks.quoted_semi_arg_ok]\nrun = 'echo \";\" omp'\n",
                False,
            ),
            (
                "mise_task_run_start_of_word_hash_comment_omp_benign",
                "\n[tasks.hash_comment_ok]\nrun = 'echo ok # omp --version'\n",
                False,
            ),
            (
                "mise_task_run_quoted_hash_then_omp_fail",
                "\n[tasks.quoted_hash_bad]\nrun = 'echo \"#tag\" && omp --version'\n",
                True,
            ),
            (
                "mise_task_run_escaped_ampersand_omp_benign",
                "\n[tasks.escaped_amp_ok]\nrun = 'echo \\& omp'\n",
                False,
            ),
            (
                "mise_task_run_line_continuation_comment_omp_benign",
                "\n[tasks.continued_comment]\nrun = '''\necho ok \\\n"
                "# optional next step: echo ready && omp --version\n'''\n",
                False,
            ),
            (
                "mise_task_run_line_continuation_and_omp_fail",
                "\n[tasks.continued_and_bad]\nrun = '''\necho ok \\\n&& omp --version\n'''\n",
                True,
            ),
            (
                "mise_task_run_line_continuation_midword_omp_fail",
                "\n[tasks.continued_word_bad]\nrun = '''\nom\\\np --version\n'''\n",
                True,
            ),
            (
                "mise_task_run_single_quoted_line_continuation_omp_fail",
                "\n[tasks.sq_continued_bad]\nrun = '''\necho 'a \\\n"
                "# not a comment' && omp --version\n'''\n",
                True,
            ),
            (
                "mise_task_run_double_quoted_line_continuation_omp_fail",
                "\n[tasks.dq_continued_bad]\nrun = '''\n\"om\\\np\" --version\n'''\n",
                True,
            ),
            (
                "mise_task_run_explicit_crlf_command_boundary_omp_fail",
                '\n[tasks.crlf_cmd_boundary_bad]\nrun = "echo ok \\\\\\r\\nomp --version"\n',
                True,
            ),
            (
                "mise_task_run_explicit_crlf_split_word_benign",
                '\n[tasks.crlf_split_word_ok]\nrun = "om\\\\\\r\\np --version"\n',
                False,
            ),
            (
                "mise_task_run_explicit_crlf_double_quoted_split_word_benign",
                '\n[tasks.crlf_dq_split_word_ok]\nrun = "\\"om\\\\\\r\\np\\" --version"\n',
                False,
            ),
        ):
            with self.subTest(case=case_name):
                td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
                try:
                    mise_toml = troot / "mise.toml"
                    mise_toml.write_text(
                        mise_toml.read_text(encoding="utf-8") + mise_task_block,
                        encoding="utf-8",
                    )
                    rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
                    if expect_fail:
                        self.assertEqual(rc, 1, msg=out)
                        self.assertIn(
                            "[18][FAIL] agy_practice_plugin_and_zero_wrapper_contract", out
                        )
                        self.assertIn("excluded standalone peer harness reference", out)
                        self.assertNotIn("banned meta-harness wrapper", out)
                    else:
                        self.assertEqual(rc, 0, msg=out)
                        self.assertIn(
                            "[18][PASS] agy_practice_plugin_and_zero_wrapper_contract", out
                        )
                finally:
                    td.cleanup()

        # 3. Benign directory operands (mkdir -p build/omp, cd build/omp) and substrings PASS Gate [18]
        for case_name, setup_cmd in (
            ("benign_dir_operand_mkdir_build_omp", "mkdir -p build/omp"),
            ("benign_dir_operand_cd_build_omp", "cd build/omp"),
            (
                "benign_omp_substrings_pass_gate_18",
                "echo compounding component prompt compare openmp omp_id foo-omp.md",
            ),
        ):
            with self.subTest(case=case_name):
                td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
                try:
                    orca_yml = troot / "orca.yaml"
                    orca_yml.write_text(
                        orca_yml.read_text(encoding="utf-8").replace("mise install", setup_cmd),
                        encoding="utf-8",
                    )
                    rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
                    self.assertEqual(rc, 0, msg=out)
                    self.assertIn("[17][PASS] repo_scaffolding_and_portal_integrity", out)
                    self.assertIn("[18][PASS] agy_practice_plugin_and_zero_wrapper_contract", out)
                finally:
                    td.cleanup()

        # 4. oh-my-claudecode still emits banned meta-harness wrapper diagnostic
        with self.subTest(case="oh_my_claudecode_banned_wrapper_diagnostic"):
            td, troot, tmp_manifest, tmp_schema = self._copy_repo_to_temp()
            try:
                pyproject = troot / "pyproject.toml"
                pyproject.write_text(
                    pyproject.read_text(encoding="utf-8") + "\n# accidental oh-my-claudecode pin\n",
                    encoding="utf-8",
                )
                rc, out = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
                self.assertEqual(rc, 1, msg=out)
                self.assertIn("[18][FAIL] agy_practice_plugin_and_zero_wrapper_contract", out)
                self.assertIn("banned meta-harness wrapper", out)
            finally:
                td.cleanup()

    def test_58_ast_grep_mcp_sse_and_modern_autogen_positive_and_negative_fixtures(self) -> None:
        rule_path = REPO_ROOT / "rules" / "ast-grep" / "no-deprecated-mcp-sse-or-autogen.yml"
        ast_grep_bin = shutil.which("ast-grep")
        self.assertIsNotNone(ast_grep_bin, msg="ast-grep binary required for AST parity test")
        assert ast_grep_bin is not None

        positive_cases = {
            "pos_mcp_server_sse_import.py": "import mcp.server.sse\n",
            "pos_mcp_client_sse_import.py": "import mcp.client.sse\n",
            "pos_mcp_client_sse_alias.py": "import mcp.client.sse as legacy_sse\n",
            "pos_mcp_server_sse_from.py": "from mcp.server.sse import SseServerTransport\n",
            "pos_mcp_client_sse_from.py": "from mcp.client.sse import sse_client\n",
            "pos_mcp_server_import_sse.py": "from mcp.server import sse\n",
            "pos_mcp_client_import_sse.py": "from mcp.client import sse\n",
            "pos_mcp_server_import_sse_single_alias.py": "from mcp.server import sse as legacy_sse\n",
            "pos_mcp_server_import_sse_alias.py": "from mcp.server import (stdio, sse as legacy_sse)\n",
            "pos_mcp_client_multiline_sse.py": "from mcp.client import (\n    stdio,\n    sse,\n)\n",
            "pos_mcp_sse_server_cls.py": "from mcp import McpSseServer\n",
            "pos_autogen_legacy.py": "import autogen\n",
            "pos_autogen_from.py": "from autogen import AssistantAgent\n",
            "pos_pyautogen.py": "import pyautogen\n",
            "pos_semantic_kernel.py": "from semantic_kernel import Kernel\n",
            "pos_autogen_agentchat_import.py": "import autogen_agentchat\n",
            "pos_autogen_agentchat_from.py": "from autogen_agentchat.agents import AssistantAgent\n",
            "pos_autogen_core_import.py": "import autogen_core\n",
            "pos_autogen_core_from.py": "from autogen_core import SingleThreadedAgentRuntime\n",
            "pos_autogen_ext_import.py": "import autogen_ext\n",
            "pos_autogen_ext_from.py": "from autogen_ext.models.openai import OpenAIChatCompletionClient\n",
            "pos_autogen_studio_import.py": "import autogen_studio\n",
            "pos_autogen_studio_from.py": "from autogen_studio import TeamManager\n",
            "pos_autogenstudio_import.py": "import autogenstudio\n",
            "pos_autogenstudio_from.py": "from autogenstudio.lite import LiteStudio\n",
            "pos_mcp_client_spaced_import_sse.py": "from mcp . client import sse\n",
            "pos_mcp_server_sse_spaced_from.py": "from mcp . server . sse import SseServerTransport\n",
            "pos_multi_import_autogen_core.py": "import os, autogen_core\n",
            "pos_mcp_client_sse_spaced_alias.py": "import mcp . client . sse as legacy_sse\n",
            "pos_mcp_sse_server_paren_alias.py": "from mcp import (stdio, McpSseServer as legacy_srv)\n",
        }
        negative_cases = {
            "neg_mcp_server_streamable_http.py": "from mcp.server.streamable_http import StreamableHTTPSessionManager\n",
            "neg_mcp_client_streamable_http.py": "from mcp.client.streamable_http import streamablehttp_client\n",
            "neg_mcp_server_stdio.py": "import mcp.server.stdio\n",
            "neg_mcp_client_stdio.py": "from mcp.client.stdio import stdio_client\n",
            "neg_mcp_fastmcp.py": "from mcp.server.fastmcp import FastMCP\n",
            "neg_mcp_server_import_stdio.py": "from mcp.server import stdio\n",
            "neg_mcp_server_import_stdio_as_sse.py": "from mcp.server import stdio as sse\n",
            "neg_mcp_client_import_streamable.py": "from mcp.client import streamable_http\n",
            "neg_mcp_comment_mentions_sse.py": "from mcp.server import (\n    stdio,  # replaces legacy sse\n)\n",
            "neg_mcp_comment_mentions_mcp_server_sse.py": "from mcp.server import (\n    stdio,  # replaces mcp.server.sse\n)\n",
            "neg_import_json_as_autogen_core.py": "import json as autogen_core\n",
            "neg_from_mcp_stdio_as_autogen_core.py": "from mcp.server import stdio as autogen_core\n",
            "neg_import_json_comment_autogenstudio.py": "import json  # migrated off autogen and autogenstudio\n",
            "neg_mcp_sse_utils_boundary.py": "from mcp.server.sse_utils import parse_event\n",
            "neg_other_pkg_sse.py": "from other_pkg.server import sse\n",
            "neg_agent_framework.py": "from agent_framework import ChatAgent\n",
            "neg_pydantic_ai.py": "import pydantic_ai\n",
            "neg_google_adk.py": "from google.adk import Agent\n",
            "neg_ag2.py": "import ag2\n",
            "neg_autogen_helper_boundary.py": "from my_pkg import autogen_helper\n",
            "neg_autogenstudio_helper_boundary.py": "from my_pkg import autogenstudio_helper\n",
            "neg_custom_autogen_adapter.py": "import custom_autogen_adapter\n",
        }

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for fname, src in {**positive_cases, **negative_cases}.items():
                (tmp / fname).write_text(src, encoding="utf-8")
            proc = subprocess.run(
                [ast_grep_bin, "scan", "--rule", str(rule_path), "--json=compact", str(tmp)],
                capture_output=True,
                text=True,
                check=False,
            )
            hits = {
                Path(item["file"]).name: item["ruleId"] for item in json.loads(proc.stdout or "[]")
            }
            for fname in positive_cases:
                self.assertEqual(
                    hits.get(fname),
                    "no-deprecated-mcp-sse-or-autogen",
                    msg=f"Expected ast-grep hit for positive fixture {fname}",
                )
            for fname in negative_cases:
                self.assertNotIn(
                    fname,
                    hits,
                    msg=f"Unexpected ast-grep false positive for negative fixture {fname}",
                )

    def test_59_ci_mise_pin_osv_explicit_failure_under_python_O_and_charter_parity(self) -> None:
        ci_wf = (REPO_ROOT / ".github" / "workflows" / "sota-convergence-gates.yml").read_text(
            encoding="utf-8"
        )
        check_sh = (REPO_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
        makefile_text = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
        agents_md = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")

        # 1. CI mise-action pins v5.6.1 SHA and explicitly pins mise binary 2026.12.4
        mise_step = re.search(
            r"(?ms)uses:\s+jdx/mise-action@ea69a564b0fc6275e517b0f8e00bb1c5cb3cbedd\s+#\s+v5\.6\.1\n(.*?)\n\s+- name:",
            ci_wf,
        )
        self.assertIsNotNone(mise_step, msg="CI workflow missing v5.6.1 mise-action step")
        assert mise_step is not None
        self.assertIn('version: "2026.12.4"', mise_step.group(1))

        # 2. Zero bare Python assertions in OSV/SBOM extraction across CI, check.sh, and Makefile
        ci_py_m = re.search(
            r"(?ms)python3 - \"\$tmp_dir/requirements\.txt\" <<'PY'\n(.*?)\n\s+PY\n",
            ci_wf,
        )
        sh_py_m = re.search(
            r"(?ms)python3 - \"\$TMP_DIR/requirements\.txt\" <<'PY'\n(.*?)\nPY\n",
            check_sh,
        )
        mk_py_m = re.search(
            r"python3 -c '([^']+)' \"\$\$tmp_dir/requirements\.txt\"", makefile_text
        )
        self.assertIsNotNone(ci_py_m, msg="CI workflow missing OSV requirements extraction snippet")
        self.assertIsNotNone(
            sh_py_m, msg="scripts/check.sh missing OSV requirements extraction snippet"
        )
        self.assertIsNotNone(mk_py_m, msg="Makefile missing sbom requirements extraction snippet")
        assert ci_py_m is not None and sh_py_m is not None and mk_py_m is not None

        ci_py = "\n".join(
            ln[10:] if ln.startswith(" " * 10) else ln for ln in ci_py_m.group(1).splitlines()
        )
        sh_py = sh_py_m.group(1)
        mk_py = mk_py_m.group(1).replace("$$", "$")

        for label, code in (
            ("CI workflow", ci_py),
            ("scripts/check.sh", sh_py),
            ("Makefile sbom", mk_py),
        ):
            self.assertNotRegex(
                code,
                r"\bassert\b",
                msg=f"{label} must not use bare assert (bypassed by python3 -O)",
            )

        # 3. Verify all three extractors fail closed with explicit error under `python3 -O`
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            req_out = tmp / "requirements.txt"
            for label, code in (
                ("CI workflow", ci_py),
                ("scripts/check.sh", sh_py),
                ("Makefile sbom", mk_py),
            ):
                for case, toml_body, want_rc, want_err in (
                    (
                        "valid_pin",
                        '[project]\ndependencies = []\n\n[dependency-groups]\ndev = ["ruff==0.17.6"]\n',
                        0,
                        "",
                    ),
                    ("empty_pins", "[project]\ndependencies = []\n", 1, "[ERROR]"),
                    (
                        "unpinned_spec",
                        '[project]\ndependencies = []\n\n[dependency-groups]\ndev = ["mcp>=2.3.0"]\n',
                        1,
                        "[ERROR]",
                    ),
                    (
                        "wildcard_pin",
                        '[project]\ndependencies = []\n\n[dependency-groups]\ndev = ["ruff==0.17.*"]\n',
                        1,
                        "[ERROR]",
                    ),
                ):
                    with self.subTest(extractor=label, case=case):
                        (tmp / "pyproject.toml").write_text(toml_body, encoding="utf-8")
                        if req_out.exists():
                            req_out.unlink()
                        proc = subprocess.run(
                            [sys.executable, "-O", "-c", code, str(req_out)],
                            cwd=str(tmp),
                            capture_output=True,
                            text=True,
                            check=False,
                        )
                        self.assertEqual(proc.returncode, want_rc, msg=proc.stdout + proc.stderr)
                        if want_err:
                            self.assertIn(want_err, proc.stderr, msg=proc.stdout + proc.stderr)
                        else:
                            self.assertEqual(
                                req_out.read_text(encoding="utf-8").strip(), "ruff==0.17.6"
                            )

        # 4. Charter & Makefile parity checks
        self.assertIn("gitleaks dir --redact .", agents_md)
        self.assertIn("zizmor --strict-collection --offline .github/workflows/", agents_md)
        self.assertNotIn("gitleaks detect --no-git", agents_md)
        seal_m = re.search(r"(?ms)^seal:\n((?:\t.*\n)+)", makefile_text)
        self.assertIsNotNone(seal_m, msg="Makefile missing seal target")
        assert seal_m is not None
        self.assertEqual(
            seal_m.group(1).count("verify_manifest.py --verify"),
            2,
            msg="Makefile seal target must run double verify_manifest.py --verify",
        )

    def test_63_nov30_sunset_effective_and_independent_roster_checks(self) -> None:
        """Nov 30 sunset is effective, active-slot bans catch all 5 families, and ADR-0003 roster checks fail independently."""
        manifest_path = REPO_ROOT / "manifest/compounding_manifest.v2.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        sunsets = {s["id"]: s for s in manifest["deprecations_and_sunsets"]["sunsets"]}
        nov30 = sunsets["sunset_2026_11_30_models"]
        self.assertEqual(nov30["status"], "effective")
        self.assertIn("Enterprise", nov30["item"])
        self.assertIn("absent from AGY", nov30["item"])

        # Every sunset model family is caught independently by Gate [04] if introduced in an active slot
        for slug in (
            "gemini-4-argon",
            "gemini-3.8-flash",
            "gpt-oss-120b",
            "claude-sonnet-4-6",
            "claude-opus-4-6",
        ):
            with self.subTest(sunset_slug=slug):
                self.assertIsNotNone(vm.RETIRING_NOV30_RE.search(slug), msg=slug)

        # Extract ADR-0003 Confirmation #1 roster snippet and prove every single missing slug fails independently
        adr3 = (
            REPO_ROOT / "docs/adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md"
        ).read_text(encoding="utf-8")
        self.assertIn("Enterprise-only legacy", adr3)
        self.assertIn("absent from AGY", adr3)
        m = re.search(
            r"```bash\n(# 1\. Confirm live AGY CLI.*?\ndone)\n",
            adr3,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(m, msg="ADR-0003 Confirmation #1 bash block not found")
        assert m is not None
        roster_script = m.group(1)
        all_slugs = (
            "gemini-4-hydrogen",
            "gemini-4-neon",
            "gemini-4-carbon",
            "gemini-pro-orchestrator",
            "claude-opus-5-5",
            "claude-sonnet-5-5",
        )
        bash_bin = shutil.which("bash") or "/bin/bash"
        full_output = "\n".join(all_slugs)
        ok_proc = subprocess.run(
            [bash_bin, "-c", f"agy() {{ printf '%s\\n' \"$FAKE_MODELS\"; }}\n{roster_script}"],
            env={**os.environ, "FAKE_MODELS": full_output},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(ok_proc.returncode, 0, msg=ok_proc.stderr)
        for missing in all_slugs:
            with self.subTest(missing_slug=missing):
                partial = "\n".join(s for s in all_slugs if s != missing)
                fail_proc = subprocess.run(
                    [
                        bash_bin,
                        "-c",
                        f"agy() {{ printf '%s\\n' \"$FAKE_MODELS\"; }}\n{roster_script}",
                    ],
                    env={**os.environ, "FAKE_MODELS": partial},
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(
                    fail_proc.returncode,
                    0,
                    msg=f"ADR-0003 Confirmation #1 failed to reject missing slug {missing!r}",
                )

    def test_64_wave2_accuracy_and_cooled_upstream_citations(self) -> None:
        """Preserve the adopted app and peer pins and their upstream provenance."""
        manifest_path = REPO_ROOT / "manifest/compounding_manifest.v2.json"
        manifest_text = manifest_path.read_text(encoding="utf-8")
        manifest = json.loads(manifest_text)
        self.assertEqual(manifest["metadata"]["manifest_version"], "3.4.6")
        self.assertEqual(manifest["metadata"]["schema_version"], "2.3.0")
        self.assertEqual(manifest["surfaces"]["antigravity_app"]["version"], "2.40.1")
        self.assertEqual(manifest["surfaces"]["antigravity_app"]["local_host_version"], "2.40.1")
        self.assertNotIn("Landlock", manifest_text)

        decisions = {d["id"]: d for d in manifest["runtime_convergence_rationale"]["decisions"]}
        self.assertTrue(decisions["claude_code"]["verified_version"].startswith("2.1.337"))
        self.assertIn(
            "Mac live upstream-stable 2.1.348", decisions["claude_code"]["verified_version"]
        )
        self.assertTrue(decisions["codex"]["verified_version"].startswith("rust-v0.175.0"))
        self.assertIn(
            "per-machine upstream-stable interactive harness",
            decisions["codex"]["verified_version"],
        )
        self.assertIn("Mac live upstream-stable 0.177.3", decisions["codex"]["verified_version"])
        self.assertIn("gpt-6.3-astra", decisions["codex"]["verified_version"])
        self.assertNotIn("Wave 4 cleared", decisions["codex"]["verified_version"])
        l2_local = " ".join(
            next(layer for layer in manifest["layers"] if layer["id"] == "L2")[
                "canonical_upstream_local"
            ]
        )
        self.assertIn("per-machine upstream-stable interactive harness", l2_local)
        self.assertIn("0.177.3", l2_local)
        self.assertNotIn("codex 0.175.0 (Wave 4 cleared", l2_local)
        registry_lines = (
            (REPO_ROOT / "docs/clean-install-registry.md").read_text(encoding="utf-8").splitlines()
        )
        codex_rows = [line for line in registry_lines if line.startswith("| **`codex`**")]
        self.assertEqual(
            len(codex_rows),
            1,
            msg="Expected exactly one codex parity row in clean-install-registry.md",
        )
        codex_row = codex_rows[0]
        self.assertIn("`codex-cli 0.177.3`", codex_row)
        self.assertIn("`0.175.0` baseline", codex_row)
        self.assertIn("`gpt-6.3-astra` Standard service", codex_row)
        self.assertIn('`service_tier="default"`', codex_row)
        self.assertIn("`fast_mode=false`", codex_row)
        self.assertNotIn("codex-cli 0.175.0", codex_row)
        self.assertNotIn("Wave 4 ref", codex_row)
        self.assertNotIn("gpt-6.2-astra", codex_row)
        self.assertIn("bubblewrap + seccomp", " ".join(decisions["codex"]["sota_strengths"]))
        self.assertIn("2.8.0 last evaluated", decisions["antigravity"]["verified_version"])
        self.assertIn("2.9.0", decisions["antigravity"]["verified_version"])

        adr4 = (REPO_ROOT / "docs/adrs/ADR-0004-L2-multi-surface-agy-harness-and-acp.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("../agy-surfaces-and-changelogs.md", adr4)
        self.assertIn('grep -Fxq "2.40.1"', adr4)

        # Cooled upstream citations and both host-specific Orca releases.
        for citation in (
            "c1c8a8c1471069fb0e188eeaff69b8e8db6564a8",
            "22f0b463e7a5e579904dd6211a520321035526f7",
            "83021e2be457a9b6679148719c1f6074f0ad975e",
            "d0e74ba6c48bcc4ded473b1828a8212f06b23753",
            "https://github.com/stablyai/orca/releases/tag/v1.4.285",
            "https://github.com/stablyai/orca/releases/tag/v1.4.295",
            "https://github.com/stablyai/orca/releases/tag/v1.4.297",
            "https://github.com/stablyai/orca/releases/tag/v1.4.304",
            "https://github.com/stablyai/orca/releases/tag/v1.4.308",
            "https://github.com/stablyai/orca/releases/tag/v1.4.312",
            "https://github.com/stablyai/orca/releases/tag/v1.4.314",
        ):
            self.assertIn(citation, manifest_text, msg=f"Missing citation {citation}")

        # Plugin pack bumped to v3.6.0 in Wave B reconciliation (distinct from manifest 3.4.6)
        plugin_meta = json.loads(
            (REPO_ROOT / "plugins/agy-sota-practice/plugin.json").read_text(encoding="utf-8")
        )
        self.assertEqual(plugin_meta["version"], "3.6.0")

    def test_65_wave3_adr0006_0007_orca_mcp_and_ci_claim_accuracy(self) -> None:
        """ADR-0006/0007 record the pinned Orca primitives, terminal-vs-mail split, host MCP plane, and honest CI claims."""
        manifest_text = (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(
            encoding="utf-8"
        )
        manifest = json.loads(manifest_text)
        entries = {e["id"]: e for e in manifest["clean_install_registry"]["entries"]}
        self.assertEqual(
            entries["l4_orca_cli"]["pinned_version"],
            "v1.4.314 (Mac)",
        )

        # Zero stale "WSL upgrades to 1.4.285 post-close" literals across pin/doc files
        for rel in (
            "manifest/compounding_manifest.v2.json",
            "UPSTREAM.md",
            "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md",
            "docs/clean-install-registry.md",
            "docs/convergence-stack.md",
            "docs/adrs/CATALOG.md",
            "docs/agy-harness-frameworks-and-full-landscape.md",
        ):
            content = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("WSL upgrades to 1.4.285 post-close", content, msg=rel)

        adr6 = (
            REPO_ROOT / "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md"
        ).read_text(encoding="utf-8")
        for tok in (
            "`ask`",
            "`gate-resolve`",
            "`gate-list`",
            "`request-show`",
            "`worker-stop`",
            "`worker-abandon`",
            "`worker-release`",
            "`deny`",
            "`--peek`",
            "orca terminal send",
            "worktree.sharedDirectories",
            "deployed-dormant",
            "2026-05-20",
            "orca --version && orca status --json",
            "Let coordinators approve worker permission prompts",
        ):
            self.assertIn(tok, adr6, msg=f"ADR-0006 missing {tok!r}")

        adr7 = (REPO_ROOT / "docs/adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md").read_text(
            encoding="utf-8"
        )
        for tok in (
            "Orca `1.4.308` Host-Wide MCP Registry",
            "orca mcp list --environment local --json",
            "domain-neutral servers",
            "orca mcp env",
            "SEP-2640",
            "WebMCP bridge",
            "mcp.server.sse",
            "mcp.client.sse",
            "uv add --group sdk",
            "importlib.metadata",
            "not SEP-2577 RPC strings",
        ):
            self.assertIn(tok, adr7, msg=f"ADR-0007 missing {tok!r}")
        self.assertNotIn(
            "Enforce zero SEP-2577 deprecated Roots/Sampling/Logging or legacy McpSseServer adoption via AST scan",
            adr7,
        )

        # Dated remote-host residual and host-wide Orca MCP residual in manifest
        residuals = "\n".join(manifest["saturation_proof"]["residual_user_delegated_checks"])
        self.assertIn("qualified at official stablyai/orca v1.4.308", residuals)
        self.assertIn("darwin CLI/app 1.4.308 ready and graph ready", residuals)
        self.assertIn("28/39 URL-cited paths byte-identical", residuals)
        self.assertIn("qualified at official stablyai/orca v1.4.304", residuals)
        self.assertIn("darwin CLI/app 1.4.304 ready and graph ready", residuals)
        self.assertIn("23/39 cited Orca source paths are byte-identical to v1.4.297", residuals)
        self.assertIn("newer official v1.4.305", residuals)
        self.assertIn(
            "native Windows pin v1.4.295 with WSL 1.4.304 & Windows viewer 1.4.312 / prior 1.4.308 unqualified",
            residuals,
        )
        self.assertIn("upgraded to official stablyai/orca v1.4.297", residuals)
        self.assertIn("darwin CLI/app 1.4.297 ready and graph ready", residuals)
        self.assertIn("paired native Windows then remained on win32/1.4.295", residuals)
        self.assertIn("paired WSL then remained on linux/1.4.295", residuals)
        self.assertIn("upgraded to official stablyai/orca v1.4.295", residuals)
        self.assertIn("darwin CLI/app 1.4.295 ready and graph ready", residuals)
        self.assertIn("native Windows upgraded to win32/1.4.295", residuals)
        self.assertIn("paired WSL upgraded to linux/1.4.295", residuals)
        self.assertIn("ready Mac runtime and graph still served 1.4.287 at 02:13 UTC", residuals)
        self.assertIn(
            "04:26:12 UTC the owner verified the installed darwin CLI/app 1.4.288", residuals
        )
        self.assertIn("native Windows CLI/app ran win32 1.4.288 by 01:39 UTC", residuals)
        self.assertIn("WSL GUI recovered ready on linux 1.4.285", residuals)
        self.assertIn("headless WSL was last measured on linux 1.4.285", residuals)
        self.assertIn("isolated 1.4.288 control qualifies no deployed WSL route", residuals)
        self.assertIn("win32 CLI/app 1.4.285 distro path has fixture coverage only", residuals)
        self.assertIn("Orca 1.4.308 host-wide MCP registry audit", residuals)

        # Practice manual synced to App 2.40.1 / CLI 1.5.22
        practice = (REPO_ROOT / "docs/cross-session-and-agy-practice.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("v2.40.1", practice)
        self.assertIn("v1.5.22", practice)
        self.assertNotIn("v2.35.2", practice)
        self.assertNotIn("v1.5.18", practice)

    def test_66_wave3_adr0008_0009_metadata_checks_langgraph_and_xerj_disclosure(self) -> None:
        """ADR-0008/0009 use importlib.metadata checks, pin @langchain/langgraph 1.7.5, list 8 skills, and disclose XERJ."""
        manifest = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        entries = {e["id"]: e for e in manifest["clean_install_registry"]["entries"]}

        # DBOS (sole durable engine) uses importlib.metadata.version (never fragile __version__)
        self.assertIn("importlib.metadata", entries["l6_dbos"]["verify_command"])
        self.assertIn("m.version('dbos')", entries["l6_dbos"]["verify_command"])
        self.assertIn("--group cloud", entries["l6_dbos"]["install_command"])
        self.assertNotIn("l6_langgraph", entries)

        # Empirically verify importlib.metadata.version pattern handles namespace/no-__version__ modules
        td = tempfile.TemporaryDirectory(prefix="wave3_meta_check_")
        try:
            root = Path(td.name)
            (root / "fake_pkg").mkdir()
            dist_info = root / "fake_pkg-3.7.0.dist-info"
            dist_info.mkdir()
            (dist_info / "METADATA").write_text(
                "Metadata-Version: 2.1\nName: fake-pkg\nVersion: 3.7.0\n",
                encoding="utf-8",
            )
            env = {**os.environ, "PYTHONPATH": str(root)}
            ok_cmd = (
                "import fake_pkg, sys, importlib.metadata as m; "
                "assert fake_pkg.__file__ is None and not hasattr(fake_pkg, '__version__'); "
                "v = m.version('fake-pkg'); sys.exit(v != '3.7.0')"
            )
            ok_proc = subprocess.run(
                [sys.executable, "-c", ok_cmd], env=env, capture_output=True, text=True, check=False
            )
            self.assertEqual(ok_proc.returncode, 0, msg=ok_proc.stderr)
            bad_cmd = (
                "import fake_pkg, sys, importlib.metadata as m; "
                "v = m.version('fake-pkg'); sys.exit(v != '3.6.9')"
            )
            bad_proc = subprocess.run(
                [sys.executable, "-c", bad_cmd],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(bad_proc.returncode, 0)
        finally:
            td.cleanup()

        adr8 = (
            REPO_ROOT / "docs/adrs/ADR-0008-L6-durable-cloud-workflows-and-frameworks.md"
        ).read_text(encoding="utf-8")
        self.assertNotIn("dbos.__version__", adr8)
        self.assertNotIn("langgraph.__file__", adr8)
        self.assertIn("m.version('dbos')", adr8)
        self.assertIn("Sole Durable Engine", adr8)

        # AutoGen sunset regex covers all AutoGen variants aligned with ast-grep
        sunsets = {s["id"]: s for s in manifest["deprecations_and_sunsets"]["sunsets"]}
        ag_pat = re.compile(sunsets["sunset_2026_04_02_autogen_sk"]["detection_pattern"])
        for pkg in (
            "autogen",
            "autogen_agentchat",
            "autogen_core",
            "autogen_ext",
            "autogen_studio",
            "autogenstudio",
            "pyautogen",
            "semantic_kernel",
        ):
            self.assertIsNotNone(ag_pat.search(pkg), msg=f"AutoGen regex missed {pkg!r}")

        # ADR-0009: XERJ binary licensing/feedback disclosures, nine global skills, CBM #2530/trace_path, Layer-A cleanliness
        adr9 = (REPO_ROOT / "docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md").read_text(
            encoding="utf-8"
        )
        for tok in (
            "xerj-infer",
            "xerj-serve",
            "xerj-exec",
            "not interchangeable",
            "--disable-feedback",
            "XERJ_DISABLE_FEEDBACK=true",
            "#2530",
            "trace_path",
            "security-audit",
            "test-driven-development",
            "systematic-debugging",
            "verification-before-completion",
            "requesting-code-review",
            "receiving-code-review",
            "orca-cli",
            "orchestration",
            "orca-computer-use",
            'grep -Fxq "xerj v1.0.0-rc.107"',
            'grep -Fxq "codebase-memory-mcp 0.13.0"',
        ):
            self.assertIn(tok, adr9, msg=f"ADR-0009 missing {tok!r}")
        self.assertNotIn("trace_call_path", adr9)
        self.assertNotIn("uninstalled `DSH`", adr9)
        self.assertNotIn("trading", adr9.lower())

        residuals = "\n".join(manifest["saturation_proof"]["residual_user_delegated_checks"])
        self.assertIn("XERJ v1.0.0-rc.107 host feedback opt-out", residuals)
        self.assertIn("Decision D3", residuals)
        self.assertNotIn("owner-gated", residuals)

    def test_67_wave3_p1_fail_closed_grep_and_factual_accuracy(self) -> None:
        """PR #18 P1: ADR-0006/0007/0008 use secret-safe fail-closed git grep -l + 4 factual fixes."""
        bash_bin = shutil.which("bash")
        git_bin = shutil.which("git")
        self.assertIsNotNone(bash_bin)
        self.assertIsNotNone(git_bin)
        assert bash_bin is not None and git_bin is not None

        adr_paths = {
            "ADR-0006": REPO_ROOT
            / "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md",
            "ADR-0007": REPO_ROOT / "docs/adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md",
            "ADR-0008": REPO_ROOT
            / "docs/adrs/ADR-0008-L6-durable-cloud-workflows-and-frameworks.md",
        }
        extracted: dict[str, str] = {}
        for label, path in adr_paths.items():
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("! grep", text, msg=f"{label} still uses fail-open '! grep'")
            m = re.search(
                r'^rc=0; git grep -l [^\n]+\|\| rc=\$\?; \[ "\$rc" -eq 1 \] \|\| exit 1$',
                text,
                flags=re.MULTILINE,
            )
            self.assertIsNotNone(m, msg=f"{label} missing fail-closed git grep -l command")
            assert m is not None
            cmd = m.group(0)
            self.assertNotIn(" .agents/ ", cmd, msg=f"{label} must not recurse bare .agents/")
            extracted[label] = cmd

        # Empirically test extracted commands in an isolated temp git repo (safe inside sandboxes)
        with tempfile.TemporaryDirectory(prefix="wave3_p1_grep_") as td:
            repo = Path(td) / "repo"
            repo.mkdir()
            for d in (
                ".agents/scripts",
                "scripts",
                "workflows",
                "plugins/agy-sota-practice/scripts",
                "plugins/agy-sota-practice/workflows",
                ".github/workflows",
            ):
                (repo / d).mkdir(parents=True, exist_ok=True)
            (repo / ".agents/scripts/hook.py").write_text("print('clean')\n", encoding="utf-8")
            (repo / "scripts/run.sh").write_text("#!/usr/bin/env bash\necho ok\n", encoding="utf-8")
            (repo / "workflows/wf.py").write_text("x = 1\n", encoding="utf-8")
            (repo / "plugins/agy-sota-practice/scripts/hook.py").write_text(
                "print('clean')\n", encoding="utf-8"
            )
            (repo / "plugins/agy-sota-practice/workflows/wf.py").write_text(
                "x = 1\n", encoding="utf-8"
            )
            (repo / ".github/workflows/ci.yml").write_text("name: ci\n", encoding="utf-8")
            (repo / "pyproject.toml").write_text(
                '[project]\nname = "demo"\ndependencies = ["dbos==3.7.0"]\n', encoding="utf-8"
            )

            subprocess.run([git_bin, "init", "-q"], cwd=repo, check=True)
            subprocess.run(
                [git_bin, "config", "user.email", "test@example.invalid"], cwd=repo, check=True
            )
            subprocess.run([git_bin, "config", "user.name", "Test"], cwd=repo, check=True)
            subprocess.run([git_bin, "add", "."], cwd=repo, check=True)
            subprocess.run([git_bin, "commit", "-q", "-m", "init"], cwd=repo, check=True)

            # Untracked .agents/mcp_config.json containing banned tokens must NEVER be read or fail
            (repo / ".agents/mcp_config.json").write_text(
                '{"headers": {"Mcp-Session-Id": "sensitive-val", "note": "sampling/createMessage terminal send"}}\n',
                encoding="utf-8",
            )
            for label, cmd in extracted.items():
                p = subprocess.run(
                    [bash_bin, "-euo", "pipefail", "-c", cmd],
                    cwd=repo,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(
                    p.returncode, 0, msg=f"{label} failed on clean repo: {p.stdout}{p.stderr}"
                )
                self.assertEqual(
                    p.stdout, "", msg=f"{label} leaked stdout on clean repo: {p.stdout!r}"
                )

            # Tracked match must fail closed (exit 1) and print ONLY the file path (never line contents)
            (repo / ".agents/scripts/hook.py").write_text(
                "HEADER = 'Mcp-Session-Id: secret-body'\nCMD = 'terminal send secret-body'\n",
                encoding="utf-8",
            )
            (repo / "pyproject.toml").write_text(
                '[project]\ndependencies = ["pyautogen==0.2.0"]\n', encoding="utf-8"
            )
            for label, expected_path in (
                ("ADR-0006", ".agents/scripts/hook.py"),
                ("ADR-0007", ".agents/scripts/hook.py"),
                ("ADR-0008", "pyproject.toml"),
            ):
                p = subprocess.run(
                    [bash_bin, "-euo", "pipefail", "-c", extracted[label]],
                    cwd=repo,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(p.returncode, 1, msg=f"{label} must fail closed on tracked match")
                self.assertEqual(p.stdout.strip(), expected_path)
                self.assertNotIn("secret-body", p.stdout)

            # Non-git dir (git grep exit >= 2) must fail closed (exit 1), never mask errors as pass
            nongit = Path(td) / "nongit"
            nongit.mkdir()
            for label, cmd in extracted.items():
                p = subprocess.run(
                    [bash_bin, "-euo", "pipefail", "-c", cmd],
                    cwd=nongit,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(p.returncode, 1, msg=f"{label} masked git grep error status >=2")

        # Factual fix 1: Orca 1.4.285 deny works even while approval setting is off; only allow requires opt-in
        manifest_text = (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(
            encoding="utf-8"
        )
        adr6_text = adr_paths["ADR-0006"].read_text(encoding="utf-8")
        practice_text = (REPO_ROOT / "docs/cross-session-and-agy-practice.md").read_text(
            encoding="utf-8"
        )
        for label, text in (
            ("manifest", manifest_text),
            ("ADR-0006", adr6_text),
            ("practice", practice_text),
        ):
            self.assertIn("`deny`", text, msg=label)
            self.assertIn("`allow`", text, msg=label)
            self.assertIn("is off", text, msg=f"{label} missing deny-while-off clarification")

        # Factual fix 2: XERJ Nix source-build caveat in clean-install-registry.md & ADR-0009
        registry_text = (REPO_ROOT / "docs/clean-install-registry.md").read_text(encoding="utf-8")
        adr9_text = (REPO_ROOT / "docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md").read_text(
            encoding="utf-8"
        )
        for tok in (
            "nix run github:xerj-org/xerj/v1.0.0-rc.105 -- --version",
            "nix run github:xerj-org/xerj/v1.0.0-rc.105 -- mcp --disable-feedback",
            "result/bin/xerj",
        ):
            self.assertIn(tok, registry_text, msg=f"clean-install-registry.md missing {tok!r}")
            self.assertIn(tok, adr9_text, msg=f"ADR-0009 missing {tok!r}")
        self.assertIn("subsequent bare `xerj`", registry_text)

        # Factual fix 3: CBM #2530 19-38 s macOS initialize attributed to 0.11.0 (not measured on 0.13.0)
        upstream_text = (REPO_ROOT / "UPSTREAM.md").read_text(encoding="utf-8")
        for label, text in (
            ("ADR-0009", adr9_text),
            ("clean-install-registry.md", registry_text),
            ("UPSTREAM.md", upstream_text),
            ("manifest", manifest_text),
        ):
            self.assertIn("0.11.0", text, msg=f"{label} missing 0.11.0 attribution for #2530")
            self.assertIn(
                "not measured on", text, msg=f"{label} missing 'not measured on 0.13.0' caveat"
            )

        # Keep the two WSL definitions distinct from earlier WSL IDs and Windows copies.
        flywheel_text = (REPO_ROOT / "docs/compounding-flywheel.md").read_text(encoding="utf-8")
        guide_text = (REPO_ROOT / "docs/manifest-guide.md").read_text(encoding="utf-8")
        manifest = json.loads(manifest_text)
        cycles = {
            cycle["automation_name"]: cycle
            for cycle in manifest["compounding_flywheel"]["multi_hour_cadence"]["cycles"]
        }
        readbacks = manifest["saturation_proof"]["residual_user_delegated_checks"]
        current = next(entry for entry in readbacks if entry.startswith("The 2026-12-05 07:50 UTC"))
        earlier = next(
            entry for entry in readbacks if "Cadence readback (2026-12-05 00:45 UTC" in entry
        )
        for num, role, name, uuid, old, windows in (
            (
                6,
                "parity",
                "noesis-codex-global-parity-sentinel",
                "f0fcdd87-df73-48a6-ba66-a2ce6c03d49e",
                "584a256a",
                "bb0b3c70",
            ),
            (
                5,
                "heavy evaluation",
                "noesis-codex-heavy-eval-and-sandbox",
                "ad014647-1d66-48ea-8a98-0c1b02d39b64",
                "d3669337",
                "c43a6700",
            ),
        ):
            active = uuid[:8]
            row = next(
                line for line in flywheel_text.splitlines() if line.startswith(f"| **{num}** |")
            )
            self.assertIn(
                f"`{name}` (`{active}`) | Noesis headless WSL (`enabled`; native-Windows copy `{windows}` disabled)",
                row,
            )
            self.assertIn("`scripts/wsl_storage.py` precheck", row)
            self.assertIn(f"Cycle `#{num}` (`{active}`, `{name}`)", adr6_text)
            self.assertIn(f"`{active}` (#{num} {role})", guide_text)
            self.assertIn(f"`{name}` (`{old}`", earlier)
            precheck = cycles[name]["precheck_contract"]
            self.assertIn(f"schedule `{active}`, confirmed 2026-12-05 at 07:50 UTC", precheck)
            self.assertIn(
                f"00:45 UTC readback recorded headless schedule `{old}` and disabled native-Windows copy `{windows}`",
                precheck,
            )
            self.assertIn("`scripts/wsl_storage.py`", precheck)
        self.assertIn("#6 parity sentinel (f0fcdd87-df73-48a6-ba66-a2ce6c03d49e)", current)
        self.assertIn("#5 heavy evaluation (ad014647-1d66-48ea-8a98-0c1b02d39b64)", current)
        self.assertIn(
            "An enabled definition alone does not establish a successful evaluator run.", current
        )
        self.assertIn("neither had a recorded run", current)
        self.assertIn(
            "In separate checks at `fc1b5e36`, the storage script exited 0 on both the Heavy parent "
            "and the parity sentinel checkout.",
            current,
        )
        self.assertIn("the predecessor definitions had not adopted the storage precheck", earlier)
        self.assertIn("The December 2 evaluator exited 1 and produced zero reports.", earlier)
        self.assertIn("native-Windows copies `bb0b3c70` and `c43a6700` were disabled", earlier)
        heavy = cycles["noesis-codex-heavy-eval-and-sandbox"]
        self.assertIn("seven hot paths and two scratch paths", heavy["precheck_contract"])
        self.assertIn("Noesis-WSL-SOTA runtime (schedule `ad014647`)", heavy["handoff_contract"])
        self.assertIn(
            "run `scripts/wsl_storage.py` before each evaluation", heavy["handoff_contract"]
        )
        self.assertIn(
            "The evaluator exited 1 for missing Tier 3 dependencies and produced zero reports.",
            heavy["handoff_contract"],
        )
        self.assertIn(
            "`scripts/wsl_storage.py` exists and runs it against the checkout and one scratch path",
            cycles["noesis-codex-global-parity-sentinel"]["precheck_contract"],
        )
        # A blank line may separate paragraphs in item 4. Its continuation needs
        # one Markdown list indent; a second indent would render a code block.
        item = re.search(
            r"^4\. \*\*Dual-Host\b.*(?:\n(?:[ \t]*\n)* {4,7}\S.*)*", flywheel_text, re.M
        )
        if item is None:
            self.fail("missing dual-host operational invariant")
        deployment = " ".join(item.group().split())
        for claim in (
            "Both current definitions were created at 02:10 UTC on December 5 and updated at 05:31 UTC.",
            "Both prechecks run `scripts/wsl_storage.py`.",
            "Parity checks its checkout and one scratch path",
            "Heavy specifies seven hot paths and two scratch paths",
            "saved prompt directs the child to run the storage check before each evaluation",
            "at `fc1b5e36`, the WSL owner recorded running",
            "Noesis Orca item 495, event `e8601`",
            "Both exited 0 with native ext4 hot storage.",
            "At 08:12 UTC neither definition had a recorded run.",
        ):
            self.assertIn(claim, deployment)
        for claim in (
            "The evaluator exited 1 with missing Tier 3 dependencies and produced zero reports.",
            "Both were disabled at the 00:45 UTC readback on 2026-12-05",
        ):
            self.assertIn(claim, flywheel_text)
        self.assertIn(
            "`f0fcdd87` in the dedicated `noesis-compounding-sentinel` worktree and `ad014647` in new-per-run",
            flywheel_text,
        )
        self.assertIn(
            "Neither enabled definition establishes a successful evaluator run.", flywheel_text
        )
        self.assertIn("on 2026-12-05 at 07:50 UTC", adr6_text)
        self.assertIn("native-Windows copies were disabled at that earlier readback", adr6_text)
        self.assertIn("Orca marked the December 2 run `completed`", adr6_text)
        self.assertIn(
            "Its retained December 2 run exited 1 with missing Tier 3 dependencies and produced no report.",
            adr6_text,
        )
        summary = next(line for line in guide_text.splitlines() if "**Saturation Status:**" in line)
        self.assertIn("At 00:45 UTC the headless IDs were `584a256a` and `d3669337`", summary)
        for text in (adr6_text, flywheel_text):
            self.assertIn(
                "00:45 UTC readback recorded `584a256a` for parity and `d3669337` for heavy evaluation",
                text,
            )
        self.assertIn("eight global skills recorded on December 2", summary)
        self.assertNotIn("Noesis (`active`, Windows)", flywheel_text)
        self.assertIn("on 2026-12-02 `bb0b3c70` was active", flywheel_text)

        # Claude live SOTA recheck fixes: SEP-2567 vs SEP-2577 vs SEP-2596, installed external and bundled skill provenance,
        # CBM launcher shim clarity, zero Message Batches in ADR-0008, approve & PR #1767 notes
        adr7_text = adr_paths["ADR-0007"].read_text(encoding="utf-8")
        self.assertIn("SEP-2567-removed Mcp-Session-Id header", adr7_text)
        self.assertNotIn("Roots/Sampling/Logging/Mcp-Session-Id", adr7_text)
        self.assertIn("`SEP-2567`", manifest_text)
        conv_text = (REPO_ROOT / "docs/convergence-stack.md").read_text(encoding="utf-8")
        self.assertIn("**`SEP-2567`**-removed `Mcp-Session-Id`", conv_text)
        self.assertIn("**`SEP-2596`**-deprecated legacy HTTP+SSE", conv_text)
        self.assertNotIn("`Roots`, `Sampling`, `Logging`, legacy HTTP+SSE", conv_text)
        self.assertIn("pure-Python launcher shim", registry_text)
        adr8_text = adr_paths["ADR-0008"].read_text(encoding="utf-8")
        self.assertNotIn("Message Batches", adr8_text)
        self.assertIn("orca orchestration approve", adr6_text)
        self.assertIn("#1767", adr9_text)
        catalog_text = (REPO_ROOT / "docs/adrs/CATALOG.md").read_text(encoding="utf-8")
        for label, text in (
            ("ADR-0009", adr9_text),
            ("manifest", manifest_text),
            ("CATALOG.md", catalog_text),
            ("manifest-guide.md", guide_text),
        ):
            for token in (
                "`6/9` external skills",
                "`3/9` bundled Orca stubs",
                "`orca-computer-use`",
            ):
                self.assertIn(token, text, msg=f"{label} missing {token}")

        # The catalog also contains dated snapshots. Check the two active rows directly.
        self.assertIn("9 ordered headings required by AGY’s local MADR 4.0.0 profile", catalog_text)
        for text in (adr9_text, manifest_text, guide_text):
            self.assertIn("fully inspected 16/20 and 5/6 files", text)
            self.assertIn("Tier 1 runs still exited 1", text)
        cadence = next(
            line for line in catalog_text.splitlines() if line.startswith("| [**ADR-0006**]")
        )
        for term in (
            "#6 parity sentinel",
            "#5 heavy evaluation",
            "both native Windows copies disabled",
            "four declared Mac cycle names",
            "exited 1 and produced no report",
        ):
            self.assertIn(term, cadence)
        standalone = next(
            line for line in catalog_text.splitlines() if line.startswith("| **Sandboxes, Hooks")
        )
        for term in (
            "`CI`, `GITHUB_ACTIONS` and `AGY_CANONICAL_GATE`",
            "Unset, empty, `0` and `false` values are disabled after trimming whitespace and lowercasing.",
            "If all three are disabled the test skips.",
            "Any other value (for example `CI=1`) makes it fail.",
            "before the Syft probe",
            "Gate 2 of `make check` and hosted Ubuntu CI",
            "at least 109 tests",
            "zero skips across the suite",
        ):
            self.assertIn(term, standalone)

        # All nine installed objects must have immutable source links and full Git IDs.
        source_objects = re.findall(
            r"(?m)^\| \[([\w-]+)\]\(https://github\.com/[\w-]+/[\w-]+/"
            r"(tree|blob)/[0-9a-f]{40}/skills/\1(?:/SKILL\.md)?\) \| [^|]+ \| `([0-9a-f]{40})` \|$",
            adr9_text,
        )
        self.assertEqual(len(source_objects), 9)
        self.assertEqual(len({name for name, _, _ in source_objects}), 9)
        self.assertEqual(
            {name for name, kind, _ in source_objects if kind == "blob"},
            {"orca-cli", "orchestration", "orca-computer-use"},
        )
        self.assertIn(
            ("orca-computer-use", "blob", "7053c35895cd02d0971cf1f47a219abd9b614648"),
            source_objects,
        )

    def test_70_wave4_adr0010_accuracy_layer_a_neutrality_and_rtk_hygiene_parity(self) -> None:
        """Wave 4 enforces rtk retired-shim hygiene parity, ADR-0010 accuracy, and Layer-A neutrality."""
        audit_path = REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py"
        spec = importlib.util.spec_from_file_location("audit_ecosystem_hygiene_w4", audit_path)
        assert spec is not None and spec.loader is not None
        hygiene: Any = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hygiene)
        self.assertIn("rtk", hygiene.RETIRED_SHIM_NAMES)
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp)
            bin_dir = fake_home / ".local" / "bin"
            bin_dir.mkdir(parents=True)
            (bin_dir / "rtk").write_text("#!/bin/sh\n", encoding="utf-8")
            res, findings = hygiene.audit_retired_shims_and_launchagents(fake_home)
            self.assertTrue(
                any(Path(p).name == "rtk" for p in res["retired_shims"]),
                msg=f"Expected rtk in retired_shims, got {res}",
            )
            self.assertTrue(
                any(f["code"] == "RETIRED_GLOBAL_SHIM" and "rtk" in f["detail"] for f in findings),
                msg=f"Expected RETIRED_GLOBAL_SHIM finding for rtk, got {findings}",
            )

        adr10_text = (
            REPO_ROOT / "docs/adrs/ADR-0010-L8-deterministic-security-and-fail-closed-gates.md"
        ).read_text(encoding="utf-8")
        self.assertIn("date: 2026-12-02", adr10_text)
        self.assertIn("App v2.40.1", adr10_text)
        self.assertIn("2.8.0", adr10_text)
        self.assertIn("2.9.0", adr10_text)
        self.assertIn("App `v2.36.0` offline refresh tokens", adr10_text)
        self.assertIn("audit_hooks()", adr10_text)
        self.assertNotIn("across all `14` macOS harness configs", adr10_text)
        self.assertNotIn("trading/broker", adr10_text)
        self.assertNotIn("CVE-2026-124039", adr10_text)
        self.assertIn("uv.lock` is git-ignored", adr10_text)
        self.assertIn('"name":"read_file","args":{"Path":', adr10_text)
        self.assertIn("sys.exit(0 if", adr10_text)
        self.assertIn("zizmor --strict-collection --offline .github/workflows/", adr10_text)

        broker_rule = (REPO_ROOT / "rules/ast-grep/no-live-broker-ports.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("Charter Rule 4", broker_rule)
        self.assertNotIn("ADR-0010", broker_rule)

    def test_71_d3_xerj_frictionless_quality_only_policy(self) -> None:
        """Decision D3 removes XERJ license friction, records quality-only policy, and enforces dynamic pin/date parity."""
        import tomllib

        manifest = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        upstream_map = tomllib.loads((REPO_ROOT / "upstream-map.toml").read_text(encoding="utf-8"))
        as_of_date = upstream_map.get("as_of_date")
        self.assertIsInstance(as_of_date, str)
        assert isinstance(as_of_date, str)
        self.assertRegex(as_of_date, r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(as_of_date, manifest["metadata"]["as_of_date"])

        # Zero XERJ_ACCEPT_PROPRIETARY_BINARY friction gate anywhere in repository docs/config/scripts/plugins
        scan_files = [
            REPO_ROOT / "UPSTREAM.md",
            REPO_ROOT / "upstream-map.toml",
            REPO_ROOT / "README.md",
            REPO_ROOT / "manifest/compounding_manifest.v2.json",
            *sorted((REPO_ROOT / "docs").rglob("*.md")),
            *sorted((REPO_ROOT / "scripts").glob("*")),
            *sorted((REPO_ROOT / "plugins").rglob("*")),
        ]
        for path in scan_files:
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            self.assertNotIn(
                "XERJ_ACCEPT_PROPRIETARY_BINARY",
                text,
                msg=f"{path.relative_to(REPO_ROOT)} must not contain XERJ_ACCEPT_PROPRIETARY_BINARY",
            )

        # Zero license-based adoption holds on XERJ v1.0.0-rc.107 across manifest, UPSTREAM.md, and docs
        xerj_policy_files = {
            "manifest": REPO_ROOT / "manifest/compounding_manifest.v2.json",
            "UPSTREAM.md": REPO_ROOT / "UPSTREAM.md",
            "ADR-0009": REPO_ROOT / "docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md",
            "CATALOG.md": REPO_ROOT / "docs/adrs/CATALOG.md",
            "clean-install-registry.md": REPO_ROOT / "docs/clean-install-registry.md",
            "convergence-stack.md": REPO_ROOT / "docs/convergence-stack.md",
        }
        forbidden_holds = (
            "host adoption gated on owner decision",
            "host adoption owner-gated",
            "owner-gated exception",
            "owner exception under the OSI upstream charter",
            "(`gte-small`, owner-gated)",
        )
        for label, path in xerj_policy_files.items():
            text = path.read_text(encoding="utf-8")
            for hold in forbidden_holds:
                self.assertNotIn(hold, text, msg=f"{label} retains removed license hold {hold!r}")
            self.assertIn("Decision D3", text, msg=f"{label} missing Decision D3 policy reference")
            self.assertIn(
                "--disable-feedback",
                text,
                msg=f"{label} must preserve XERJ feedback egress control",
            )

        # Quality-and-SOTA-only evaluation policy recorded in META ADR-0001 and L7 ADR-0009
        adr1 = (
            REPO_ROOT / "docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md"
        ).read_text(encoding="utf-8")
        self.assertIn("Decision D3", adr1)
        self.assertIn("engineering quality and SOTA-ness", adr1)
        self.assertIn("zero unneeded license-gating friction", adr1)

        adr9 = xerj_policy_files["ADR-0009"].read_text(encoding="utf-8")
        self.assertIn("engineering quality and SOTA-ness", adr9)
        self.assertIn("format 4/5", adr9)
        self.assertIn("format 3", adr9)
        self.assertIn("not interchangeable", adr9)

        # Real security/supply-chain/ToS controls and dynamic pin parity remain intact
        entries = {e["id"]: e for e in manifest["clean_install_registry"]["entries"]}
        decisions = {d["id"]: d for d in manifest["runtime_convergence_rationale"]["decisions"]}
        self.assertEqual(entries["l7_xerj"]["pinned_version"], "v1.0.0-rc.107")

        pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        dev_deps = pyproject["dependency-groups"]["dev"]
        ty_pin = entries["l8_ty"]["pinned_version"]
        self.assertRegex(ty_pin, r"^\d+\.\d+\.\d+$")
        self.assertIn(f"ty=={ty_pin}", dev_deps)

        ci_wf = (REPO_ROOT / ".github/workflows/sota-convergence-gates.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn(f"uvx ty=={ty_pin} check", ci_wf)

        claude_ver_m = re.match(r"^(\d+\.\d+\.\d+)\b", decisions["claude_code"]["verified_version"])
        self.assertIsNotNone(claude_ver_m)
        assert claude_ver_m is not None
        registry_text = xerj_policy_files["clean-install-registry.md"].read_text(encoding="utf-8")
        self.assertIn(f"| **`claude`** | `{claude_ver_m.group(1)}`", registry_text)

        mise_match = re.search(
            r'uses:\s+jdx/mise-action@[0-9a-f]{40}.*?version:\s+"(\d{4}\.\d+\.\d+)"',
            ci_wf,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(mise_match, msg="CI mise-action missing explicit mise version pin")
        assert mise_match is not None
        mise_ver = mise_match.group(1)
        self.assertIn(
            f"mise ({mise_ver})",
            " ".join(manifest["clean_install_registry"]["isolation_standards"]),
        )
        self.assertIn(f"| **`mise`** | `{mise_ver}", registry_text)
        adr6 = (
            REPO_ROOT / "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md"
        ).read_text(encoding="utf-8")
        adr7 = (REPO_ROOT / "docs/adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("OmniRoute", adr6)
        self.assertIn("OmniRoute", adr7)
        self.assertTrue((REPO_ROOT / "rules/ast-grep/no-live-broker-ports.yml").is_file())
        self.assertTrue((REPO_ROOT / "rules/ast-grep/no-wildcard-mcp-bridge-bind.yml").is_file())
        self.assertIn("gitleaks", entries["l8_gitleaks"]["upstream_name"])
        self.assertIn("zizmor", entries["l8_zizmor"]["upstream_name"])
        self.assertIn("actionlint", entries["l8_actionlint"]["upstream_name"])
        self.assertNotIn("l8_trivy", entries)

    def test_72_wave5_otel_v010_canonical_urls_and_sdk_group_smokes(self) -> None:
        """Wave 5 locks OTel GenAI v0.1.0 canonical URLs, opentelemetry-python parity, and --group sdk smokes."""
        manifest = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        sources = manifest["metadata"]["canonical_sources"]
        self.assertIn(
            "https://github.com/open-telemetry/semantic-conventions-genai/blob/v0.1.0/docs/gen-ai/gen-ai-spans.md",
            sources,
        )
        self.assertIn(
            "https://github.com/open-telemetry/semantic-conventions-genai/blob/v0.1.0/docs/gen-ai/gen-ai-agent-spans.md",
            sources,
        )
        self.assertNotIn("https://opentelemetry.io/docs/specs/semconv/gen-ai/", sources)
        self.assertNotIn(
            "https://opentelemetry.io/docs/specs/semconv/gen-ai/gen-ai-agent-spans/", sources
        )

        entries = {e["id"]: e for e in manifest["clean_install_registry"]["entries"]}
        self.assertEqual(
            entries["l10_opentelemetry_sdk_otlp"]["official_url"],
            "https://github.com/open-telemetry/opentelemetry-python",
        )
        for rel in ("UPSTREAM.md", "docs/clean-install-registry.md"):
            self.assertIn(
                "https://github.com/open-telemetry/opentelemetry-python",
                (REPO_ROOT / rel).read_text(encoding="utf-8"),
                msg=rel,
            )

        for eid in (
            "l2_google_antigravity_sdk",
            "l10_opentelemetry_sdk_otlp",
            "l10_opentelemetry_semantic_conventions",
        ):
            self.assertIn("--group sdk", entries[eid]["install_command"], msg=eid)
            self.assertIn("--group sdk", entries[eid]["verify_command"], msg=eid)

        adr12 = (
            REPO_ROOT / "docs/adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md"
        ).read_text(encoding="utf-8")
        self.assertIn("gen_ai.invoke_agent.internal", adr12)
        self.assertIn("gen_ai.operation.name` remains `invoke_workflow", adr12)
        self.assertIn("deprecates in-package `gen_ai.*` constants", adr12)
        self.assertIn("uv add --group sdk opentelemetry-sdk==1.46.1", adr12)
        self.assertIn("uv run --group sdk python -c", adr12)
        self.assertNotIn("(27 tests)", adr12)

        layers = {layer["id"]: layer for layer in manifest["layers"]}
        self.assertNotIn("at least 86 tests", layers["L10"]["verification_gate"])
        self.assertIn(">= MIN_UNITTESTS", layers["L10"]["verification_gate"])
        stage7_complements = " ".join(
            manifest["compounding_flywheel"]["stages"][6]["upstream_complements"]
        )
        self.assertIn("12 inline steps, including the 18-gate verifier", stage7_complements)

    def test_73_wave5_adr0011_skillevaluator_tier3_harbor_and_reference_pins(self) -> None:
        """Wave 2 promotes skillevaluator[tier2,tier3]==1.3.1, Tier 3 harbor[gke]==0.27.0 + mcp<3,>=2.3.0, and reference-only pins."""
        manifest = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        entries = {e["id"]: e for e in manifest["clean_install_registry"]["entries"]}
        se = entries["l9_skillevaluator"]
        self.assertIn("skillevaluator[tier2,tier3]==1.4.0", se["install_command"])
        self.assertNotIn("skillevaluator[all]==1.4.0", se["install_command"])
        self.assertIn("harbor[gke]==0.27.0", se["adapter_boundary"])
        self.assertIn("mcp<3,>=2.3.0", se["adapter_boundary"])

        for eid in ("l9_inspect_ai", "l9_promptfoo", "l9_dspy"):
            self.assertIn(
                "pinned, not executed by CI or check.sh",
                entries[eid]["adapter_boundary"],
                msg=eid,
            )
        self.assertNotIn("l9_harbor", entries)
        self.assertNotIn("l9_inspect_ai_harbor", entries)
        self.assertNotIn("l9_gepa", entries)

        layers = {layer["id"]: layer for layer in manifest["layers"]}
        l9_gate = layers["L9"]["verification_gate"]
        self.assertIn("CI enforces 70", l9_gate)
        self.assertIn("Local-only", l9_gate)
        self.assertIn("reference-only", l9_gate)

        adr11 = (
            REPO_ROOT / "docs/adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md"
        ).read_text(encoding="utf-8")
        self.assertIn("skillevaluator[tier2,tier3]==1.4.0", adr11)
        self.assertNotIn("skillevaluator[all]==1.4.0", adr11)
        self.assertIn("harbor[gke]==0.27.0", adr11)
        self.assertIn("CI enforces 70", adr11)
        self.assertIn("pinned, not executed by CI or check.sh", adr11)
        self.assertNotIn("47 tests", adr11)
        self.assertIn(">= MIN_UNITTESTS", adr11)

        registry = (REPO_ROOT / "docs/clean-install-registry.md").read_text(encoding="utf-8")
        self.assertNotIn("skillevaluator[all]==1.4.0", registry)
        self.assertIn("skillevaluator[tier2,tier3]==1.4.0", registry)

    def test_74_wave5_research_corpus_files_reconciled_with_git_tracked(self) -> None:
        """Wave 5 reconciles saturation_proof.research_corpus_files cleanly with all tracked files."""
        manifest = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        corpus = manifest["saturation_proof"]["research_corpus_files"]
        self.assertEqual(corpus, sorted(set(corpus)))
        for required in (
            "prek.toml",
            ".agents/skills/sota-convergence-audit/evals/evals.json",
            "plugins/agy-sota-practice/skills/adr-madr4-review/evals/evals.json",
            "plugins/agy-sota-practice/skills/cross-session-handoff/evals/evals.json",
            "plugins/agy-sota-practice/skills/sota-practice-audit/evals/evals.json",
            "plugins/agy-sota-practice/skills/sota-research-convergence/SKILL.md",
            "plugins/agy-sota-practice/skills/sota-research-convergence/evals/evals.json",
        ):
            self.assertIn(required, corpus, msg=f"Missing reconciled corpus file: {required}")
        for rel in corpus:
            self.assertTrue((REPO_ROOT / rel).is_file(), msg=f"Corpus file missing on disk: {rel}")

        git_bin = shutil.which("git")
        if git_bin is not None:
            proc = subprocess.run(
                [git_bin, "ls-files"],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode == 0:
                tracked = sorted(line for line in proc.stdout.splitlines() if line)
                self.assertEqual(corpus, tracked)

    def test_75_wave5_adr0002_0005_0010_residuals_and_explicit_l0_checks(self) -> None:
        """Wave 5 hardens ADR-0002/0005 fail-closed grep checks under set -e, labels ADR-0005 #2 parse-only, and splits Cloudflare npm smoke."""
        bash_bin = shutil.which("bash")
        git_bin = shutil.which("git")
        self.assertIsNotNone(bash_bin)
        self.assertIsNotNone(git_bin)
        assert bash_bin is not None and git_bin is not None

        adr2 = (REPO_ROOT / "docs/adrs/ADR-0002-L0-execution-isolation-and-sandboxes.md").read_text(
            encoding="utf-8"
        )
        adr5 = (
            REPO_ROOT / "docs/adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md"
        ).read_text(encoding="utf-8")
        adr10 = (
            REPO_ROOT / "docs/adrs/ADR-0010-L8-deterministic-security-and-fail-closed-gates.md"
        ).read_text(encoding="utf-8")

        extracted_cmds: dict[str, str] = {}
        for label, text in (("ADR-0002", adr2), ("ADR-0005", adr5)):
            self.assertNotIn("test $? -eq 1", text, msg=label)
            self.assertNotIn("! grep -rnE", text, msg=label)
            self.assertNotIn("! grep", text, msg=label)
            m = re.search(
                r'^test -d \.agents [^\n]+git grep -l -E [^\n]+\|\| rc=\$\?; \[ "\$rc" -eq 1 \] \|\| exit 1$',
                text,
                flags=re.MULTILINE,
            )
            self.assertIsNotNone(
                m, msg=f"{label} missing fail-closed tracked git grep -l -E command"
            )
            assert m is not None
            extracted_cmds[label] = m.group(0)

        # Empirically verify ADR-0002 & ADR-0005 shell checks under bash -euo pipefail with a
        # trailing `true` command to prove errexit aborts on match, missing dir, empty tracked
        # set, and non-git / grep errors (rc >= 2).
        marker = "REACHED_TRAILING_TRUE"
        with tempfile.TemporaryDirectory(prefix="wave5_p1_grep_") as td:
            repo = Path(td) / "repo"
            (repo / ".agents/scripts").mkdir(parents=True)
            (repo / "workflows").mkdir(parents=True)
            (repo / ".agents/scripts/hook.py").write_text("print('clean')\n", encoding="utf-8")
            (repo / "workflows/wf.py").write_text("x = 1\n", encoding="utf-8")

            subprocess.run([git_bin, "init", "-q"], cwd=repo, check=True)
            subprocess.run(
                [git_bin, "config", "user.email", "test@example.invalid"], cwd=repo, check=True
            )
            subprocess.run([git_bin, "config", "user.name", "Test"], cwd=repo, check=True)
            subprocess.run([git_bin, "add", "."], cwd=repo, check=True)
            subprocess.run([git_bin, "commit", "-q", "-m", "init"], cwd=repo, check=True)

            # Untracked local notes with forbidden patterns must NEVER be read or fail the check
            (repo / ".agents/untracked_notes.txt").write_text(
                "UNTRACKED='chroot --dangerously-skip-permissions while True: read_board()'\n",
                encoding="utf-8",
            )

            # (a) Clean case -> exits 0 and reaches trailing `true`
            for label, cmd in extracted_cmds.items():
                with self.subTest(case="clean", adr=label):
                    proc = subprocess.run(
                        [bash_bin, "-euo", "pipefail", "-c", f"{cmd}\necho {marker}\ntrue"],
                        cwd=repo,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(
                        proc.returncode,
                        0,
                        msg=f"{label} failed on clean repo: {proc.stdout}{proc.stderr}",
                    )
                    self.assertEqual(proc.stdout, f"{marker}\n")

            # (b) Match case -> aborts non-zero BEFORE trailing `true`, printing path only
            (repo / ".agents/scripts/hook.py").write_text(
                "CMD = '--dangerously-skip-permissions secret-body'\n", encoding="utf-8"
            )
            (repo / "workflows/wf.py").write_text(
                "while True: read_board()  # secret-body\n", encoding="utf-8"
            )
            for label, expected_path in (
                ("ADR-0002", ".agents/scripts/hook.py"),
                ("ADR-0005", "workflows/wf.py"),
            ):
                with self.subTest(case="match", adr=label):
                    proc = subprocess.run(
                        [
                            bash_bin,
                            "-euo",
                            "pipefail",
                            "-c",
                            f"{extracted_cmds[label]}\necho {marker}\ntrue",
                        ],
                        cwd=repo,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertNotEqual(proc.returncode, 0, msg=f"{label} failed open on match")
                    self.assertEqual(proc.stdout.strip(), expected_path)
                    self.assertNotIn("secret-body", proc.stdout)
                    self.assertNotIn(marker, proc.stdout)

            # Restore clean tracked files before error cases
            (repo / ".agents/scripts/hook.py").write_text("print('clean')\n", encoding="utf-8")
            (repo / "workflows/wf.py").write_text("x = 1\n", encoding="utf-8")

            # (c1) Missing required directory -> aborts non-zero BEFORE trailing `true`
            shutil.rmtree(repo / "workflows")
            with self.subTest(case="missing_dir", adr="ADR-0005"):
                proc = subprocess.run(
                    [
                        bash_bin,
                        "-euo",
                        "pipefail",
                        "-c",
                        f"{extracted_cmds['ADR-0005']}\necho {marker}\ntrue",
                    ],
                    cwd=repo,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(proc.returncode, 0)
                self.assertNotIn(marker, proc.stdout)

            shutil.rmtree(repo / ".agents")
            with self.subTest(case="missing_dir", adr="ADR-0002"):
                proc = subprocess.run(
                    [
                        bash_bin,
                        "-euo",
                        "pipefail",
                        "-c",
                        f"{extracted_cmds['ADR-0002']}\necho {marker}\ntrue",
                    ],
                    cwd=repo,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(proc.returncode, 0)
                self.assertNotIn(marker, proc.stdout)

            # (c2) Empty tracked set (dirs exist on disk, 0 tracked files) -> aborts non-zero
            empty_tracked = Path(td) / "empty_tracked"
            (empty_tracked / ".agents").mkdir(parents=True)
            (empty_tracked / "workflows").mkdir(parents=True)
            (empty_tracked / "README.md").write_text("hi\n", encoding="utf-8")
            subprocess.run([git_bin, "init", "-q"], cwd=empty_tracked, check=True)
            subprocess.run(
                [git_bin, "config", "user.email", "test@example.invalid"],
                cwd=empty_tracked,
                check=True,
            )
            subprocess.run([git_bin, "config", "user.name", "Test"], cwd=empty_tracked, check=True)
            subprocess.run([git_bin, "add", "README.md"], cwd=empty_tracked, check=True)
            subprocess.run([git_bin, "commit", "-q", "-m", "init"], cwd=empty_tracked, check=True)
            for label, cmd in extracted_cmds.items():
                with self.subTest(case="empty_tracked", adr=label):
                    proc = subprocess.run(
                        [bash_bin, "-euo", "pipefail", "-c", f"{cmd}\necho {marker}\ntrue"],
                        cwd=empty_tracked,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertNotEqual(proc.returncode, 0)
                    self.assertNotIn(marker, proc.stdout)

            # (c3) Non-git dir (git exits >= 2) -> aborts non-zero BEFORE trailing `true`
            nongit = Path(td) / "nongit"
            (nongit / ".agents").mkdir(parents=True)
            (nongit / "workflows").mkdir(parents=True)
            (nongit / ".agents/ok.txt").write_text("clean\n", encoding="utf-8")
            (nongit / "workflows/ok.py").write_text("x = 1\n", encoding="utf-8")
            for label, cmd in extracted_cmds.items():
                with self.subTest(case="nongit_error", adr=label):
                    proc = subprocess.run(
                        [bash_bin, "-euo", "pipefail", "-c", f"{cmd}\necho {marker}\ntrue"],
                        cwd=nongit,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertNotEqual(proc.returncode, 0)
                    self.assertNotIn(marker, proc.stdout)

        self.assertIn("Parse-only", adr5)
        self.assertIn("__name__='builtins'", adr5)
        self.assertIn("call_tool", adr5)
        self.assertIn("main_guard_fired=False", adr5)
        self.assertIn("starts only when the user types it (CLI v1.5.13", adr5)
        self.assertIn("uv add --group sdk", adr5)

        adr4 = (REPO_ROOT / "docs/adrs/ADR-0004-L2-multi-surface-agy-harness-and-acp.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("uv add --group sdk google-antigravity==0.1.24", adr4)

        manifest = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        entries = {e["id"]: e for e in manifest["clean_install_registry"]["entries"]}
        self.assertIn("1.5.22", entries["l0_agy_os_sandbox"]["verify_command"])
        for pruned_l0 in (
            "l0_e2b_python",
            "l0_e2b_code_interpreter_python",
            "l0_e2b_code_interpreter_ts",
            "l0_daytona_python",
            "l0_daytona_ts",
            "l0_modal_python",
            "l0_cloudflare_sandbox",
        ):
            self.assertNotIn(pruned_l0, entries)

        manifest_text = (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(
            encoding="utf-8"
        )
        registry_text = (REPO_ROOT / "docs/clean-install-registry.md").read_text(encoding="utf-8")
        for label, text in (
            ("ADR-0002", adr2),
            ("manifest", manifest_text),
            ("clean-install-registry.md", registry_text),
        ):
            self.assertNotIn("0.234.0", text, msg=label)
            self.assertNotIn("0.232.0", text, msg=label)

        self.assertIn("NESTED_SKILL_SKIPPED", adr10)
        self.assertIn("orca-status", adr10)

    def test_76_adopt_agy_1_5_22_early_and_gate13_syft_excludes(self) -> None:
        """Owner Item #72 early agy 1.5.22 adoption parity across manifest, ADRs, UPSTREAM, registry & Gate 13 excludes."""
        manifest_text = (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(
            encoding="utf-8"
        )
        manifest = json.loads(manifest_text)
        self.assertEqual(manifest["metadata"]["manifest_version"], "3.4.6")

        cli_surf = manifest["surfaces"]["antigravity_cli"]
        self.assertEqual(cli_surf["version_github_and_local"], "1.5.22")
        self.assertEqual(cli_surf["release_date_github"], "2026-12-02")

        entries = {e["id"]: e for e in manifest["clean_install_registry"]["entries"]}
        expected_agy_semver_check = (
            "agy_version=$(agy --version) && python3 -c 'import re,sys; "
            'm=re.fullmatch(r"(\\d+)\\.(\\d+)\\.(\\d+)",sys.argv[1]); '
            'sys.exit(0 if m and tuple(map(int,m.groups()))>=tuple(map(int,sys.argv[2].split("."))) else 1)\' "$agy_version" 1.5.22'
        )
        expected_l0_smoke = (
            f"{expected_agy_semver_check} && agy --help 2>&1 | grep -Fq -- '--sandbox'"
        )
        expected_l0_smoke_md = expected_l0_smoke.replace(" | ", r" \| ")
        self.assertEqual(entries["l0_agy_os_sandbox"]["pinned_version"], "App 2.40.1 / CLI 1.5.22")
        self.assertEqual(entries["l0_agy_os_sandbox"]["verify_command"], expected_l0_smoke)
        self.assertEqual(entries["l2_agy_cli"]["pinned_version"], "1.5.22")
        self.assertEqual(entries["l2_agy_cli"]["install_command"], "mise use -g agy@1.5.22")
        self.assertEqual(
            entries["l2_agy_cli"]["verify_command"],
            f"{expected_agy_semver_check} && agy acp --help",
        )
        self.assertEqual(
            entries["l2_agy_cli"]["official_url"],
            "https://github.com/google-antigravity/antigravity-cli/releases/tag/1.5.22",
        )
        self.assertNotIn("l2_ext_acp_editors", entries)
        self.assertEqual(
            entries["l3_agy_native_orchestration"]["pinned_version"],
            "App 2.40.1 / CLI 1.5.22 / SDK 0.1.24",
        )
        self.assertEqual(
            entries["l4_agy_cross_session_native"]["pinned_version"], "App 2.40.1 / CLI 1.5.22"
        )
        self.assertEqual(
            entries["l8_agy_permissions_hooks_browser"]["pinned_version"],
            "App 2.40.1 / CLI 1.5.22",
        )

        decisions = {d["id"]: d for d in manifest["runtime_convergence_rationale"]["decisions"]}
        self.assertIn("CLI 1.5.22", decisions["antigravity"]["verified_version"])
        self.assertIn(
            "https://github.com/google-antigravity/antigravity-cli/releases/tag/1.5.22",
            decisions["antigravity"]["primary_evidence_urls"],
        )
        self.assertNotIn("1.5.20", manifest_text)
        self.assertNotIn("1.5.21", manifest_text)

        adr2 = (REPO_ROOT / "docs/adrs/ADR-0002-L0-execution-isolation-and-sandboxes.md").read_text(
            encoding="utf-8"
        )
        adr4 = (REPO_ROOT / "docs/adrs/ADR-0004-L2-multi-surface-agy-harness-and-acp.md").read_text(
            encoding="utf-8"
        )
        adr5 = (
            REPO_ROOT / "docs/adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md"
        ).read_text(encoding="utf-8")
        upstream = (REPO_ROOT / "UPSTREAM.md").read_text(encoding="utf-8")
        registry = (REPO_ROOT / "docs/clean-install-registry.md").read_text(encoding="utf-8")

        self.assertIn(expected_l0_smoke_md, adr2)
        self.assertIn(expected_l0_smoke_md, registry)
        self.assertIn(expected_agy_semver_check, adr4)
        self.assertIn("mise use -g agy@1.5.22", adr4)
        self.assertIn("App `2.40.1` / CLI `1.5.22`", adr5)
        self.assertIn("Item #72", adr5)
        self.assertIn("adopted early", adr5)
        self.assertNotIn(
            "until re-probing on `agy 1.5.22` (which fixes `run_workflow` child agents in Orchestrator sessions) after cooldown clears on `2026-12-09`",
            adr5,
        )
        self.assertIn("`App 2.40.1 / CLI 1.5.22`", upstream)
        self.assertIn(
            "https://github.com/google-antigravity/antigravity-cli/releases/tag/1.5.22",
            upstream,
        )
        self.assertIn("mise use -g agy@1.5.22", registry)
        for label, text in (
            ("ADR-0002", adr2),
            ("ADR-0004", adr4),
            ("UPSTREAM.md", upstream),
            ("clean-install-registry.md", registry),
        ):
            self.assertNotIn("1.5.20", text, msg=f"{label} still contains stale agy 1.5.20")

        # Gate 13 syft dir:. excludes local gitignored .venv and uv.lock across check.sh, Makefile, and CI
        expected_excludes = "--exclude './.venv/**' --exclude './.venv-*/**' --exclude './uv.lock'"
        for rel in (
            "scripts/check.sh",
            "Makefile",
            ".github/workflows/sota-convergence-gates.yml",
        ):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(
                f"syft dir:. {expected_excludes}",
                txt,
                msg=f"{rel} missing Gate 13 syft .venv/uv.lock exclude hardening",
            )

    def test_77_layer_a_registry_prune_and_actionlint_prek_controls(self) -> None:
        """Layer-A prune (37 pins, single-owner L4 bifrost & L9 marimo, Harbor retired) and actionlint-via-prek pass/fail controls."""
        manifest = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        entries = {e["id"]: e for e in manifest["clean_install_registry"]["entries"]}
        self.assertEqual(len(entries), 36)

        # Hard keeps & single-owner deduplication
        self.assertEqual(entries["l6_dbos"]["pinned_version"], "3.7.0")
        self.assertEqual(entries["l9_dspy"]["pinned_version"], "3.5.0")
        self.assertIn("dspy.GEPA", entries["l9_dspy"]["adapter_boundary"])
        self.assertEqual(entries["l9_promptfoo"]["pinned_version"], "0.127.0")
        self.assertIn("2026-12-09", entries["l9_promptfoo"]["adapter_boundary"])
        self.assertIn("l4_bifrost_gateway", entries)
        self.assertEqual(entries["l4_bifrost_gateway"]["layer"], "L4")
        self.assertNotIn("l5_bifrost_gateway", entries)
        self.assertNotIn("l9_marimo", entries)
        self.assertEqual(entries["l8_actionlint"]["pinned_version"], "1.7.12")

        # Pruned zero-consumer pins absent from registry, mise.toml, and parsed pyproject.toml
        for pruned in (
            "l0_e2b_python",
            "l0_daytona_python",
            "l0_modal_python",
            "l0_cloudflare_sandbox",
            "l1_litert_lm",
            "l1_sdk_local_openai",
            "l2_antigravity_ide",
            "l2_ext_vscode",
            "l2_ext_visual_studio",
            "l2_ext_eclipse",
            "l2_ext_acp_editors",
            "l4_a2a_sdk_python",
            "l4_a2a_sdk_ts",
            "l6_temporalio",
            "l6_restate_sdk",
            "l6_google_adk",
            "l6_langgraph",
            "l6_microsoft_agent_framework",
            "l6_strands_agents",
            "l6_mastra",
            "l7_graphiti_core",
            "l7_letta",
            "l7_mem0ai",
            "l8_trivy",
            "l9_gepa",
            "l9_harbor",
            "l9_inspect_ai_harbor",
        ):
            self.assertNotIn(pruned, entries, msg=f"Pruned entry still present: {pruned}")

        pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        dep_groups = pyproject.get("dependency-groups", {})
        opt_deps = pyproject.get("project", {}).get("optional-dependencies", {})
        self.assertNotIn("local-ml", dep_groups)
        self.assertIn("dbos==3.7.0", dep_groups.get("cloud", []))
        self.assertIn("pydantic-ai==2.81.0", dep_groups.get("cloud", []))
        self.assertIn("dspy==3.5.0", dep_groups.get("eval", []))
        all_py_specs = [
            str(s).strip() for s in pyproject.get("project", {}).get("dependencies", [])
        ]
        for group_specs in dep_groups.values():
            all_py_specs.extend(str(s).strip() for s in group_specs)
        for opt_specs in opt_deps.values():
            all_py_specs.extend(str(s).strip() for s in opt_specs)
        py_pin_count = len(all_py_specs)
        self.assertEqual(py_pin_count, 14)
        self.assertEqual(pyproject.get("tool", {}).get("uv", {}).get("exclude-newer"), "7 days")
        normalized_py_names = {
            re.sub(r"[-_.]+", "-", re.split(r"[\s\[=<>!~;]", spec, maxsplit=1)[0]).lower()
            for spec in all_py_specs
        }
        for pruned_pkg in (
            "e2b",
            "e2b-code-interpreter",
            "daytona",
            "modal",
            "litert-lm",
            "a2a-sdk",
            "temporalio",
            "restate-sdk",
            "google-adk",
            "langgraph",
            "agent-framework",
            "agent-framework-core",
            "strands-agents",
            "graphiti-core",
            "letta",
            "letta-client",
            "mem0ai",
            "gepa",
            "harbor",
            "inspect-harbor",
        ):
            self.assertNotIn(
                pruned_pkg,
                normalized_py_names,
                msg=f"Pruned Python pin reintroduced in pyproject.toml: {pruned_pkg}",
            )

        # Dynamic count parity against clean-install-registry.md, UPSTREAM.md & parsed pyproject.toml
        registry_md = (REPO_ROOT / "docs/clean-install-registry.md").read_text(encoding="utf-8")
        upstream_md = (REPO_ROOT / "UPSTREAM.md").read_text(encoding="utf-8")
        upstream_rows = [ln for ln in upstream_md.splitlines() if ln.startswith("| **L")]
        self.assertEqual(len(entries), len(upstream_rows))
        m_reg_hdr = re.search(
            r"## 2\. Master Clean Upstream Install Registry \([^)]*,\s*`?(\d+)`?\s*Entries\)",
            registry_md,
        )
        self.assertIsNotNone(
            m_reg_hdr, msg="Missing Section 2 entry count in clean-install-registry.md"
        )
        assert m_reg_hdr is not None
        self.assertEqual(int(m_reg_hdr.group(1)), len(entries))
        m_reg_py = re.search(r"`(\d+)` exact Python pins total", registry_md)
        self.assertIsNotNone(m_reg_py, msg="Missing Python pin count in clean-install-registry.md")
        assert m_reg_py is not None
        self.assertEqual(int(m_reg_py.group(1)), py_pin_count)
        self.assertNotIn("while `1.5.25` fails Gates #18/#19", registry_md)

        # Split docs/clean-install-registry.md Section 2 by layer headings to check single-owner placement
        sec2 = registry_md.split("## 2. Master Clean Upstream Install Registry")[1].split(
            "## 3. Observed Workstation"
        )[0]
        layer_sections: dict[str, str] = {}
        cur_layer: str | None = None
        for ln in sec2.splitlines():
            m_hdr = re.match(r"^### `(L\d+)`", ln)
            if m_hdr:
                cur_layer = m_hdr.group(1)
                layer_sections[cur_layer] = ""
            elif cur_layer is not None:
                layer_sections[cur_layer] += ln + "\n"
        self.assertIn("maximhq/bifrost", layer_sections["L4"])
        self.assertNotIn("maximhq/bifrost", layer_sections["L5"])
        self.assertNotIn("`marimo`", layer_sections["L9"])
        self.assertNotIn("`marimo`", layer_sections["L2"])
        self.assertNotIn("`marimo`", layer_sections["L6"])
        self.assertIn("`dbos`", layer_sections["L6"])
        self.assertIn("`actionlint`", layer_sections["L8"])
        self.assertNotIn("| **`trivy`**", layer_sections["L8"])
        self.assertIn("`dspy`", layer_sections["L9"])
        self.assertNotIn("| **`gepa`**", layer_sections["L9"])

        # Dynamic count checks inside manifest gates & saturation exit criteria
        layers_by_id = {layer["id"]: layer for layer in manifest["layers"]}
        l6_gate = layers_by_id["L6"]["verification_gate"]
        l9_gate = layers_by_id["L9"]["verification_gate"]
        l10_gate = layers_by_id["L10"]["verification_gate"]
        exit_criteria = "\n".join(manifest["saturation_proof"]["exit_gate_criteria"])

        m_l10_py = re.search(r"(\d+)/(\d+)\s+`pyproject\.toml`\s+Python pins", l10_gate)
        self.assertIsNotNone(m_l10_py, msg="L10 verification_gate missing pyproject.toml pin count")
        assert m_l10_py is not None
        self.assertEqual(
            (int(m_l10_py.group(1)), int(m_l10_py.group(2))), (py_pin_count, py_pin_count)
        )
        m_c1_pins = re.findall(
            r"\b(\d+)\s+(?:active\s+consumer-backed\s+|verified\s+registry\s+)?(?:package\s+)?pins\b",
            exit_criteria,
        )
        self.assertTrue(m_c1_pins, msg="C1 missing package pins count")
        for count_str in m_c1_pins:
            self.assertEqual(int(count_str), len(entries), msg=f"Stale C1 pin count: {count_str}")
        m_c6_up = re.search(r"UPSTREAM\.md\s+(\d+)/(\d+)", exit_criteria)
        self.assertIsNotNone(m_c6_up)
        assert m_c6_up is not None
        self.assertEqual(
            (int(m_c6_up.group(1)), int(m_c6_up.group(2))), (len(entries), len(entries))
        )
        m_c6_py = re.search(
            r"\b(\d+)/(\d+)\s+exact normalized\s+\(name,version\)\s+pyproject\.toml", exit_criteria
        )
        self.assertIsNotNone(m_c6_py)
        assert m_c6_py is not None
        self.assertEqual(
            (int(m_c6_py.group(1)), int(m_c6_py.group(2))), (py_pin_count, py_pin_count)
        )
        self.assertIn("`actionlint`", l9_gate)
        self.assertIn("prek run actionlint --all-files", l10_gate)
        self.assertNotIn("langgraph", l6_gate.split("pruned")[0].lower())

        # Name-based policy regression scan across all current-policy manifest fields, 12 ADRs, and active guides
        pruned_ci_re = re.compile(
            r"\b(temporalio|restate[-_]sdk|langgraph|google[-_]adk|"
            r"agent[-_]framework(?:[-_]core)?|strands[-_]agents|mastra|"
            r"e2b|daytona|cloudflare/sandbox|wrangler|litert[-_]lm|"
            r"localopenaiagentconfig|a2a-sdk|graphiti(?:-core)?|"
            r"letta(?:-client)?|mem0(?:ai)?|trivy|l2_ext_acp_editors|opencode)\b",
            re.IGNORECASE,
        )
        pruned_cs_re = re.compile(
            r"\b(Temporal|Restate|Google ADK|Microsoft Agent Framework|MAF|Strands|Modal|LiteRT)\b"
        )
        historical_label_re = re.compile(
            r"\b(pruned|retired|deferred|historical|adopt-on-trigger|watch note|unpinned|"
            r"not adopted|excluded|defer_exclude|banned|noesis|omits|excluding|excludes|"
            r"rejected|available|external peer)\b",
            re.IGNORECASE,
        )

        def assert_pruned_labeled(label: str, text: str) -> None:
            for segment in re.split(r"(?:->|\.\s|\n)", text):
                for rx in (pruned_ci_re, pruned_cs_re):
                    for m in rx.finditer(segment):
                        window = segment[max(0, m.start() - 160) : m.end() + 160]
                        self.assertRegex(
                            window,
                            historical_label_re,
                            msg=f"Unlabeled pruned/retired tool {m.group(0)!r} in {label}: {window!r}",
                        )
            # Standalone GEPA check (outside dspy.GEPA / transitive wheel spec / arXiv citation)
            stripped_gepa = re.sub(
                r"dspy\.GEPA|gepa>=0\.1\.4,<0\.2|dspy\.teleprompt\.gepa\.gepa|GEPA study|GEPA \(",
                "",
                text,
            )
            for segment in re.split(r"(?:->|\.\s|\n)", stripped_gepa):
                for m in re.finditer(r"\bgepa\b", segment, re.IGNORECASE):
                    window = segment[max(0, m.start() - 160) : m.end() + 160]
                    self.assertRegex(
                        window,
                        re.compile(
                            r"\b(pruned|retired|transitive|redundant|noesis)\b", re.IGNORECASE
                        ),
                        msg=f"Unlabeled direct GEPA reference in {label}: {window!r}",
                    )

        for layer in manifest["layers"]:
            lid = layer["id"]
            for field in (
                "canonical_upstream_local",
                "canonical_upstream_cloud",
                "forbidden_self_invention",
            ):
                for idx, item in enumerate(layer[field]):
                    assert_pruned_labeled(f"manifest.layers[{lid}].{field}[{idx}]", item)
                    if lid == "L5" and "bifrost" in item.lower():
                        self.assertIn("owned exclusively by L4", item)
                    if "promptfoo" in item.lower():
                        self.assertRegex(
                            item,
                            re.compile(r"conditional|2026-12-09|Dec 9", re.IGNORECASE),
                            msg=f"Unconditional Promptfoo in {lid}.{field}[{idx}]: {item!r}",
                        )
            assert_pruned_labeled(
                f"manifest.layers[{lid}].verification_gate", layer["verification_gate"]
            )
            if "promptfoo" in layer["verification_gate"].lower():
                self.assertRegex(
                    layer["verification_gate"],
                    re.compile(r"conditional|2026-12-09|Dec 9", re.IGNORECASE),
                )

        for st in manifest["compounding_flywheel"]["stages"]:
            sid = st["id"]
            for idx, item in enumerate(st["upstream_complements"]):
                assert_pruned_labeled(f"manifest.flywheel[{sid}].upstream_complements[{idx}]", item)
                if "promptfoo" in item.lower():
                    self.assertRegex(
                        item, re.compile(r"conditional|2026-12-09|Dec 9", re.IGNORECASE)
                    )
            assert_pruned_labeled(f"manifest.flywheel[{sid}].gate_condition", st["gate_condition"])

        for sn in manifest["deprecations_and_sunsets"]["sunsets"]:
            for field in ("replacement", "migration_action"):
                assert_pruned_labeled(f"manifest.sunsets[{sn['id']}].{field}", sn[field])

        for idx, item in enumerate(manifest["clean_install_registry"]["isolation_standards"]):
            assert_pruned_labeled(f"manifest.isolation_standards[{idx}]", item)
        for entry in manifest["clean_install_registry"]["entries"]:
            assert_pruned_labeled(
                f"manifest.entries[{entry['id']}].adapter_boundary", entry["adapter_boundary"]
            )
            if entry["id"] == "l9_promptfoo":
                self.assertRegex(entry["adapter_boundary"], re.compile(r"2026-12-09|Dec 9"))

        for idx, item in enumerate(manifest["saturation_proof"]["exit_gate_criteria"]):
            assert_pruned_labeled(f"manifest.exit_gate_criteria[{idx}]", item)
        for idx, item in enumerate(manifest["saturation_proof"]["residual_user_delegated_checks"]):
            assert_pruned_labeled(f"manifest.residual_user_delegated_checks[{idx}]", item)

        decisions_by_id = {
            d["id"]: d for d in manifest["runtime_convergence_rationale"]["decisions"]
        }
        self.assertEqual(decisions_by_id["opencode"]["decision"], "defer_exclude")
        for did, dec in decisions_by_id.items():
            if did in ("opencode", "orca"):
                continue
            assert_pruned_labeled(
                f"manifest.rationale[{did}].convergence_rationale", dec["convergence_rationale"]
            )
            for idx, item in enumerate(dec["verified_gaps_or_risks"]):
                assert_pruned_labeled(
                    f"manifest.rationale[{did}].verified_gaps_or_risks[{idx}]", item
                )

        # All 12 ADR chosen options and ADR-0009 Option 1 pros must not adopt pruned tools
        for adr_path in sorted((REPO_ROOT / "docs/adrs").glob("ADR-*.md")):
            adr_text = adr_path.read_text(encoding="utf-8")
            for ln in adr_text.splitlines():
                if "(Chosen):" in ln:
                    assert_pruned_labeled(f"{adr_path.name}:chosen_option", ln)
        adr9 = (REPO_ROOT / "docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("adopts pinned upstream `graphiti-core==0.32.1`", adr9)

        # Active narrative guide sections
        landscape = (REPO_ROOT / "docs/agy-harness-frameworks-and-full-landscape.md").read_text(
            encoding="utf-8"
        )
        for ln in landscape.splitlines():
            if re.match(r"^\|\s*\*\*(P[1-6]\s+—|9|10|12)\*\*", ln):
                assert_pruned_labeled("landscape_table", ln)
                if "promptfoo" in ln.lower():
                    self.assertRegex(ln, re.compile(r"conditional|2026-12-09|Dec 9", re.IGNORECASE))
            if ln.startswith("| **OpenCode** |"):
                self.assertIn("Defer / Exclude", ln)
                self.assertNotIn("Adopt Peer", ln)

        surfaces = (REPO_ROOT / "docs/agy-surfaces-and-changelogs.md").read_text(encoding="utf-8")
        for ln in surfaces.splitlines():
            if ln.startswith("| **AutoGen & Semantic Kernel"):
                assert_pruned_labeled("agy-surfaces-and-changelogs:autogen", ln)

        flywheel_doc = (REPO_ROOT / "docs/compounding-flywheel.md").read_text(encoding="utf-8")
        for ln in flywheel_doc.splitlines():
            if ln.startswith("| **4. Evaluate & Gate**"):
                self.assertRegex(ln, re.compile(r"conditional|2026-12-09|Dec 9", re.IGNORECASE))
            if ln.startswith("| **6. Consolidate**"):
                assert_pruned_labeled("compounding-flywheel:stage6", ln)

        # Restored historical 51428f5a transcript in docs/manifest-guide.md must remain byte-identical to signed base
        guide_md = (REPO_ROOT / "docs/manifest-guide.md").read_text(encoding="utf-8")
        m_hist = re.search(
            r"### 4\.2 Historical Signed-Main Baseline Transcript.*?```text\n(.*?)```",
            guide_md,
            flags=re.DOTALL,
        )
        self.assertIsNotNone(
            m_hist, msg="Missing historical 51428f5a transcript block in docs/manifest-guide.md"
        )
        assert m_hist is not None
        self.assertEqual(
            hashlib.sha256(m_hist.group(1).encode("utf-8")).hexdigest(),
            "af2f6e50add99913337c8b444301e5632bf0bb9ea959239c2a40788e278ab316",
            msg="Historical 51428f5a verification transcript in docs/manifest-guide.md was altered",
        )

        mise_tools = tomllib.loads((REPO_ROOT / "mise.toml").read_text(encoding="utf-8"))["tools"]
        self.assertEqual(mise_tools.get("actionlint"), "1.7.12")
        self.assertNotIn("trivy", mise_tools)
        adr10 = (
            REPO_ROOT / "docs/adrs/ADR-0010-L8-deterministic-security-and-fail-closed-gates.md"
        ).read_text(encoding="utf-8")
        self.assertIn("noesis` keeps `trivy` in L8", adr10)

        prek_cfg = tomllib.loads((REPO_ROOT / "prek.toml").read_text(encoding="utf-8"))
        local_hooks = {
            h["id"]: h
            for repo in prek_cfg.get("repos", [])
            if repo.get("repo") == "local"
            for h in repo.get("hooks", [])
        }
        self.assertIn("actionlint", local_hooks)
        self.assertEqual(local_hooks["actionlint"]["language"], "system")
        self.assertEqual(local_hooks["actionlint"]["entry"], "actionlint")
        self.assertIs(local_hooks["actionlint"].get("pass_filenames"), False)

        # Executable command assertions (commenting out either gate must fail)
        check_sh = (REPO_ROOT / "scripts/check.sh").read_text(encoding="utf-8")
        stage9 = check_sh.split('echo "=== [9/15]', 1)[1].split('echo "=== [10/15]', 1)[0]
        stage9_exec_lines = [
            re.sub(r"\s+#.*$", "", ln.strip())
            for ln in stage9.splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
        self.assertIn(
            "prek run actionlint --all-files",
            stage9_exec_lines,
            msg=f"Stage 9 in scripts/check.sh missing uncommented actionlint gate: {stage9_exec_lines!r}",
        )

        ci_wf_lines = (
            (REPO_ROOT / ".github/workflows/sota-convergence-gates.yml")
            .read_text(encoding="utf-8")
            .splitlines()
        )
        ci_exec_run_cmds: list[str] = []
        i = 0
        while i < len(ci_wf_lines):
            raw = ci_wf_lines[i]
            m_run = re.match(r"^(\s*)run:\s*(.*)$", raw)
            if m_run:
                indent_len = len(m_run.group(1))
                val = m_run.group(2).strip()
                if val in ("|", "|-", "|+", ">", ">-", ">+"):
                    i += 1
                    while i < len(ci_wf_lines):
                        sub = ci_wf_lines[i]
                        if sub.strip() and (len(sub) - len(sub.lstrip(" "))) <= indent_len:
                            break
                        s = sub.strip()
                        if s and not s.startswith("#"):
                            ci_exec_run_cmds.append(re.sub(r"\s+#.*$", "", s))
                        i += 1
                    continue
                elif val and not val.startswith("#"):
                    ci_exec_run_cmds.append(re.sub(r"\s+#.*$", "", val))
            i += 1
        self.assertIn(
            "prek run actionlint --all-files",
            ci_exec_run_cmds,
            msg="CI workflow missing uncommented `run: prek run actionlint --all-files` step",
        )

        # Passing and failing controls (both untracked and tracked) for actionlint via prek in an isolated git repo
        prek_bin = shutil.which("prek")
        actionlint_bin = shutil.which("actionlint")
        git_bin = shutil.which("git")
        self.assertIsNotNone(prek_bin, msg="prek must be available on PATH")
        self.assertIsNotNone(actionlint_bin, msg="actionlint must be available on PATH")
        self.assertIsNotNone(git_bin, msg="git must be available on PATH")
        assert prek_bin is not None and actionlint_bin is not None and git_bin is not None

        with tempfile.TemporaryDirectory(prefix="actionlint_prek_ctrl_") as td:
            root = Path(td)
            wf_dir = root / ".github" / "workflows"
            wf_dir.mkdir(parents=True)
            shutil.copy2(REPO_ROOT / "prek.toml", root / "prek.toml")
            for wf in sorted((REPO_ROOT / ".github" / "workflows").glob("*.yml")):
                shutil.copy2(wf, wf_dir / wf.name)
            subprocess.run([git_bin, "init", "-q"], cwd=root, check=True)
            subprocess.run(
                [git_bin, "config", "user.email", "test@example.invalid"], cwd=root, check=True
            )
            subprocess.run([git_bin, "config", "user.name", "Test"], cwd=root, check=True)
            subprocess.run([git_bin, "add", "."], cwd=root, check=True)
            subprocess.run([git_bin, "commit", "-q", "-m", "init"], cwd=root, check=True)

            # Passing control: real repository workflows pass actionlint via prek (exit 0)
            pass_proc = subprocess.run(
                [prek_bin, "run", "actionlint", "--all-files"],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                pass_proc.returncode,
                0,
                msg=f"Passing control failed:\n{pass_proc.stdout}\n{pass_proc.stderr}",
            )
            self.assertIn("Passed", pass_proc.stdout)

            # Failing control 1 (untracked workflow on disk): pass_filenames=false catches it (exit != 0)
            bad_wf = wf_dir / "invalid-control.yml"
            bad_wf.write_text(
                "name: Invalid Control\n"
                "on: push\n"
                "jobs:\n"
                "  broken:\n"
                "    runs-on: nonexistent-runner-label-xyz\n"
                "    steps:\n"
                "      - run: echo ${{ github.not_a_real_context_field }}\n",
                encoding="utf-8",
            )
            for stage_label in ("untracked", "tracked"):
                if stage_label == "tracked":
                    subprocess.run([git_bin, "add", str(bad_wf)], cwd=root, check=True)
                fail_proc = subprocess.run(
                    [prek_bin, "run", "actionlint", "--all-files"],
                    cwd=root,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(
                    fail_proc.returncode,
                    0,
                    msg=f"Failing control ({stage_label}) unexpectedly passed:\n{fail_proc.stdout}\n{fail_proc.stderr}",
                )
                combined_fail = fail_proc.stdout + fail_proc.stderr
                self.assertIn("Failed", combined_fail)
                self.assertIn("nonexistent-runner-label-xyz", combined_fail)
                self.assertIn("[runner-label]", combined_fail)
                self.assertIn("[expression]", combined_fail)

    def test_78_shell_backtick_regex_linear_no_redos(self) -> None:
        """CodeQL Alert #4 + R2 P2-1 (py/redos): _SH_SUB, _SH_Q, and _SH_T stay strictly linear."""
        # 1. Adversarial unclosed backticks and double-quoted "$(a)"*k at n=24 (fast-fail on regression)
        # and n=5000 (< 0.2s linear proof) across _SH_SUB, _SH_Q, _SH_T, and _match_shell_omp
        for n in (24, 5000):
            unclosed_bt = "`" + r"\_" * n
            quoted_unclosed_bt = f'echo "{unclosed_bt}"'
            unclosed_dq_sub = '"' + "$(a)" * n
            unclosed_dq_open = '"' + "$(" * n

            t0 = time.monotonic()
            for payload in (unclosed_bt, unclosed_dq_sub, unclosed_dq_open):
                self.assertIsNone(re.fullmatch(vm._SH_SUB, payload))
                self.assertIsNone(re.fullmatch(vm._SH_Q, payload))
                toks = list(re.finditer(vm._SH_T, payload))
                self.assertTrue(any(m.lastgroup == "err" and m[0] in ("`", '"') for m in toks))
                self.assertIsNone(vm._match_shell_omp(payload))
                self.assertEqual(vm._match_shell_omp(f"omp; {payload}"), "omp")
            self.assertIsNone(vm._match_shell_omp(quoted_unclosed_bt))
            elapsed = time.monotonic() - t0
            self.assertLess(
                elapsed,
                0.2,
                msg=f"Shell tokenizer regexes exceeded 0.2s linear budget ({elapsed:.3f}s for n={n})",
            )

        # 2. Normal closed-backtick & double-quoted shell parity (escapes, $VAR, $((arith)), $(sub))
        m_sub = re.search(vm._SH_SUB, r"`echo \`omp\``")
        self.assertIsNotNone(m_sub)
        assert m_sub is not None
        self.assertEqual(m_sub.group(1), r"echo \`omp\`")

        m_q = re.search(vm._SH_Q, r"`printf 'a\\b'`")
        self.assertIsNotNone(m_q)
        assert m_q is not None
        self.assertEqual(m_q.group(1), r"printf 'a\\b'")

        for valid_dq in ('"$(omp)"', '"$HOME"', '"$((1+2))"', '"`omp --version`"', r'"a\$b"'):
            self.assertIsNotNone(
                re.fullmatch(vm._SH_Q, valid_dq), msg=f"Failed _SH_Q on {valid_dq}"
            )

        self.assertEqual(vm._match_shell_omp("echo `omp --version`"), "omp")
        self.assertEqual(vm._match_shell_omp('echo "`omp --version`"'), "omp")
        self.assertEqual(vm._match_shell_omp('echo "$(omp --version)"'), "omp")
        self.assertEqual(vm._match_shell_omp(r"echo `echo \`omp\``"), "omp")
        self.assertIsNone(vm._match_shell_omp(r"echo `printf 'a\\b'`"))
        self.assertIsNone(vm._match_shell_omp(r'echo "`printf \"ok\\n\"`"'))
        self.assertIsNone(vm._match_shell_omp('echo "$HOME $((1+2))"'))


def _write_executable(path: Path, body: str) -> None:
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)


def _write_recording_mktemp(bin_dir: Path, scratch_root: Path, log_path: Path) -> None:
    """Install a recording `mktemp -d` double that creates dirs under scratch_root and logs each path."""
    _write_executable(
        bin_dir / "mktemp",
        (
            f"#!{sys.executable}\n"
            "import sys, tempfile\n"
            "from pathlib import Path\n"
            "args = sys.argv[1:]\n"
            "if '-d' not in args:\n"
            "    raise SystemExit(2)\n"
            f"created = tempfile.mkdtemp(dir={str(scratch_root)!r}, prefix='recorded-tmp-')\n"
            f"with open({str(log_path)!r}, 'a', encoding='utf-8') as fh:\n"
            "    fh.write(created + '\\n')\n"
            "print(created)\n"
        ),
    )


def _prepare_isolated_cli_bin(
    bin_dir: Path,
    *,
    utilities: tuple[str, ...] = ("dirname",),
    include_python: bool = True,
) -> None:
    """Populate bin_dir with an isolated Python launcher and explicit POSIX utilities only."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    if include_python:
        _write_executable(
            bin_dir / "python3",
            f'#!/bin/sh\nexec "{sys.executable}" "$@"\n',
        )
    for util in utilities:
        resolved = shutil.which(util)
        if resolved is None:
            for fallback in ("/usr/bin", "/bin"):
                cand = Path(fallback) / util
                if cand.is_file():
                    resolved = str(cand)
                    break
        assert resolved is not None, f"required POSIX utility {util!r} not found"
        link = bin_dir / util
        if not link.exists():
            link.symlink_to(resolved)


class TestTier3Gate(unittest.TestCase):
    @staticmethod
    def _expected_skill_dirs() -> list[str]:
        return [
            ".agents/skills/sota-convergence-audit",
            "plugins/agy-sota-practice/skills/sota-practice-audit",
            "plugins/agy-sota-practice/skills/adr-madr4-review",
            "plugins/agy-sota-practice/skills/cross-session-handoff",
            "plugins/agy-sota-practice/skills/sota-research-convergence",
        ]

    @staticmethod
    def _tier3_report(status: str, *checks: object) -> str:
        return json.dumps(
            {
                "schema_version": 1,
                "command": "health-check",
                "tiers": [{"tier": "3", "status": status, "checks": list(checks)}],
                "status": status,
            }
        )

    @staticmethod
    def _tier3_check_rows() -> dict[str, dict[str, str]]:
        other = {"check": "docker prerequisite", "status": "fail", "detail": "unavailable"}
        return {
            "missing": {
                "check": "Tier 3 extra",
                "status": "fail",
                "detail": "Tier 3 dependencies are not installed. Install skillevaluator[tier3] and try again.",
            },
            "other": other,
            # Rows observed from the pinned CLI with the Tier 3 extra and no provider.
            "package": {"check": "CLI package", "status": "pass", "detail": "skillevaluator 1.4.0"},
            "provider": {
                "check": "Public LLM provider",
                "status": "fail",
                "detail": (
                    "No provider is configured.\n\nFor NVIDIA Build, set:\n"
                    "  export SKILL_EVAL_LLM_PROVIDER=nv_build\n  export NVIDIA_API_KEY='your-api-key'\n"
                    "  Get a key: https://build.nvidia.com\n\n"
                    "Other SKILL_EVAL_LLM_PROVIDER values and their keys:\n"
                    "  openai     -> OPENAI_API_KEY\n  anthropic  -> ANTHROPIC_API_KEY\n\n"
                    "More providers and setup options:\n"
                    "  https://docs.nvidia.com/skills/skillevaluator/configuration"
                ),
            },
            "agents": {
                "check": "Harbor agents",
                "status": "warn",
                "detail": "automatic selection requires a configured provider",
            },
            "docker_missing": other
            | {
                "detail": "Docker Compose v2 is required for Tier 3 Docker mode: [Errno 2] No such file or directory: 'docker'"
            },
            "docker_stopped": other
            | {
                "detail": "Harbor environment 'docker' is not ready: Docker daemon is not running. Please start Docker and try again."
            },
            "docker_ready": other | {"status": "pass", "detail": "ready"},
        }

    @classmethod
    def _tier3_fixtures(cls) -> dict[str, str]:
        rows = cls._tier3_check_rows()
        return {
            "healthy": cls._tier3_report("pass", rows["package"]),
            "keyless": cls._tier3_report(
                "fail", rows["package"], rows["provider"], rows["agents"], rows["docker_missing"]
            ),
            "keyless_dup": cls._tier3_report(
                "fail",
                rows["package"],
                rows["package"],
                rows["provider"],
                rows["agents"],
                rows["docker_missing"],
            ),
            "missing": cls._tier3_report("fail", rows["missing"]),
            "unexpected": cls._tier3_report("fail", rows["other"]),
        }

    @staticmethod
    def _write_skillevaluator_stub(
        bin_dir: Path, calls_log: Path, *, handle_tier1: bool = False
    ) -> None:
        tier1_arm = "  tier1) exit 0 ;;\n" if handle_tier1 else ""
        _write_executable(
            bin_dir / "skillevaluator",
            (
                "#!/bin/sh\n"
                'case "$1" in\n'
                '  --version) echo "skillevaluator, version 1.4.0" ;;\n'
                f"{tier1_arm}"
                "  health-check)\n"
                f'    echo "$*" >> "{calls_log}"\n'
                '    printf "%s\\n" "$REPORT"\n'
                '    exit "${PROBE_RC:-0}"\n'
                "    ;;\n"
                "  tier3)\n"
                f'    echo "$*" >> "{calls_log}"\n'
                '    if [ "$*" = "$FAIL_CALL" ]; then exit "${VALIDATE_RC:-0}"; fi\n'
                "    exit 0\n"
                "    ;;\n"
                "  *) exit 99 ;;\n"
                "esac\n"
            ),
        )

    def test_gate11_probe_validation_and_accounting(self) -> None:
        script = (REPO_ROOT / "scripts/check.sh").read_text()
        skills = script[script.index("SKILL_DIRS=(") : script.index("REQUIRED_OLLAMA_MODELS=")]
        gate = script[script.index("validate_skill_datasets()") : script.index("if [[ $# -gt 0")]
        fixture = """
skillevaluator() {
  echo "$*" >> "$TMP_DIR/calls"
  case "$1" in
    health-check) printf '%s\\n' "$REPORT"; printf '%s' "$DIAGNOSTIC" >&2; return "$PROBE_RC" ;;
    tier3) if [[ "$*" == "$FAIL_CALL" ]]; then return "$VALIDATE_RC"; fi ;;
    *) return 99 ;;
  esac
}
SKIPPED=2
"""
        probe = ["health-check --tier 3 --json"]
        strict = [f"tier3 validate {path} --strict" for path in self._expected_skill_dirs()]
        rows = self._tier3_check_rows()
        missing = rows["missing"]
        other = rows["other"]
        package = rows["package"]
        provider = rows["provider"]
        agents = rows["agents"]
        docker_missing = rows["docker_missing"]
        docker_stopped = rows["docker_stopped"]
        docker_ready = rows["docker_ready"]
        report = self._tier3_report

        absent = report("fail", missing)
        keyless = report("fail", package, provider, agents, docker_missing)
        keyless_reports = (
            keyless,
            report("fail", package, provider, agents, docker_ready),
            report("fail", package, provider, agents, docker_stopped),
        )
        canary = "marigold-probe-canary"
        healthy = report("pass", package)
        warning = report(
            "warn", {"check": "provider model", "status": "warn", "detail": "unchecked"}
        )
        # Only complete, coherent failure reports can identify individual checks.
        all_known_labels = (
            "Tier 3 extra",
            "CLI package",
            "Public LLM provider",
            "Agent model plan",
            "Agent runtime credential",
            "Codex runtime credential",
            "Claude Code runtime credential",
            "OpenCode runtime credential",
            "Harbor agents",
            "docker prerequisite",
        )
        reversed_all_rows = tuple(
            {"check": label, "status": "fail", "detail": canary + "-" + label}
            for label in reversed(all_known_labels)
        )
        mixed_pass_warn = report(
            "warn",
            package,
            {"check": "provider model", "status": "warn", "detail": "unchecked"},
        )
        provider_docker = "failed checks: Public LLM provider, docker prerequisite"
        failed_reports = (
            (keyless.replace("No provider is configured.", canary + "-detail"), provider_docker),
            (report("fail", package, provider, agents, other), provider_docker),
            (report("fail", package, provider, agents, docker_missing, other), provider_docker),
            (report("fail", package, provider, agents, other, docker_missing), provider_docker),
            (
                report("fail", package, package, provider, agents, docker_missing),
                provider_docker,
            ),
            (report("fail", provider, agents, docker_missing), provider_docker),
            (
                report("fail", other | {"check": canary + "-name"}),
                "failed checks: unrecognized check",
            ),
            (
                report(
                    "fail", package, provider, agents, docker_missing, other | {"check": canary}
                ),
                provider_docker + ", unrecognized check",
            ),
            (
                report(
                    "fail",
                    *reversed_all_rows,
                    reversed_all_rows[0],
                    other | {"check": canary + "-extra"},
                ),
                "failed checks: " + ", ".join((*all_known_labels, "unrecognized check")),
            ),
            (report("fail", missing, other), "failed checks: Tier 3 extra, docker prerequisite"),
            (report("fail", missing, package), "failed checks: Tier 3 extra"),
            (report("fail", missing, missing), "failed checks: Tier 3 extra"),
            (report("fail", missing | {"detail": canary}), "failed checks: Tier 3 extra"),
        )
        bad_keyless_rows = (
            {key: value for key, value in provider.items() if key != "detail"},
            {key: value for key, value in provider.items() if key != "check"},
            provider | {canary + "-key": "extra"},
        )
        # Non-object deeply nested array; genuine decoder RecursionError coverage lives in
        # test_gate11_decoder_recursion_error_sanitized_and_mutation_sensitive.
        deep_nested_json = "[" * 1200 + "]" * 1200
        malformed = (
            "invalid JSON " + canary,
            deep_nested_json,
            absent.replace('{"schema_version"', '{"' + canary + '":"fault","schema_version"'),
            absent.replace('{"schema_version"', '{"status":"pass","schema_version"'),
            absent.replace('"schema_version": 1', '"schema_version": true'),
            keyless.replace('"tier": "3"', '"tier": "2"'),
            keyless.replace('"status": "fail"', '"status": "warn"', 1),
            report("fail"),
            report("fail", "non-object-row"),
            report("fail", package),
            *(report("fail", package, row, agents, docker_missing) for row in bad_keyless_rows),
        )
        malformed_ready = (
            report("pass"),
            report("pass", "non-object-row"),
            report("pass", package, {"check": "provider model", "status": "warn", "detail": "x"}),
            report("pass", {"status": "pass", "detail": "no check name"}),
            report("pass", {"check": "CLI package", "status": "pass"}),
            healthy.replace('"detail": "skillevaluator 1.4.0"', '"detail": null'),
            report("pass", package | {"check": ""}),
            report("pass", package | {"status": canary + "-status"}),
            report("pass", package | {canary + "-key": ""}),
            report("pass", package | {"status": "warn"}),
        )
        cases = (
            # CI, report, probe exit, stderr, strict exit, gate exit, calls, final skips, diagnostic
            ("1", absent, 1, "", 7, 1, probe, None, "install skillevaluator[tier3]==1.4.0"),
            ("1", healthy, 0, "", 0, 0, probe + strict, 2, ""),
            ("1", healthy, 0, "", 7, 7, probe + strict[:1], None, ""),
            ("1", warning, 0, canary, 0, 0, probe + strict, 2, ""),
            ("1", mixed_pass_warn, 0, "", 0, 0, probe + strict, 2, ""),
            *(("1", out, 1, "", 0, 0, probe + strict, 2, "") for out in keyless_reports),
            ("1", keyless, 1, "", 7, 7, probe + strict[:1], None, ""),
            *(("1", out, 1, "", 0, 1, probe + strict, None, msg) for out, msg in failed_reports),
            (
                "1",
                report("fail", other),
                1,
                "",
                23,
                23,
                probe + strict[:3],
                None,
                "failed checks: docker prerequisite",
            ),
            *(
                ("1", out, 1, "", 0, 1, probe + strict, None, "malformed report")
                for out in malformed
            ),
            *(
                ("1", out, 0, "", 0, 1, probe + strict, None, "malformed report")
                for out in malformed_ready
            ),
            ("1", "invalid JSON", 0, "", 0, 1, probe + strict, None, "malformed report"),
            *(
                ("1", out, rc, err, 0, rc or 1, probe + strict, None, "process failure")
                for out, rc, err in (
                    (keyless, 2, ""),
                    ("invalid JSON " + canary, 2, ""),
                    (keyless, 1, canary + "-stderr"),
                    (absent, 2, ""),
                    (absent, 1, canary),
                    (absent, 0, ""),
                    (healthy, 1, ""),
                    (warning, 2, ""),
                )
            ),
            ("", absent, 1, "", 0, 0, strict, 2, ""),
            ("", absent, 1, "", 7, 7, strict[:1], None, ""),
        )
        for ci, stdout, rc, err, validate, expected, calls, skips, reason in cases:
            with self.subTest(ci=ci, stdout=stdout, rc=rc, err=err, validate=validate):
                with tempfile.TemporaryDirectory() as temp:
                    proc = subprocess.run(
                        [
                            "bash",
                            "-euo",
                            "pipefail",
                            "-c",
                            skills
                            + fixture
                            + gate
                            + 'validate_skill_datasets\necho "skips=$SKIPPED"',
                        ],
                        env={
                            "PATH": os.environ["PATH"],
                            "TMP_DIR": temp,
                            "CI": ci,
                            "REPORT": stdout,
                            "DIAGNOSTIC": err,
                            "PROBE_RC": str(rc),
                            "VALIDATE_RC": str(validate),
                            # Inject a strict failure at the last expected validator call.
                            "FAIL_CALL": calls[-1] if calls != probe else strict[0],
                        },
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)
                    self.assertEqual((Path(temp) / "calls").read_text().splitlines(), calls)
                    if skips is not None:
                        self.assertIn(f"skips={skips}", proc.stdout.splitlines())
                        self.assertIn(
                            "skillevaluator tier3 validate --strict: PASS (5/5 skills)",
                            proc.stdout,
                        )
                    else:
                        self.assertNotIn("skips=", proc.stdout)
                    if ci and stdout in keyless_reports and expected == 0:
                        self.assertIn(
                            "CI runner with Tier 3 installed and no live provider: running strict static validation (health-check exit 1)",
                            proc.stdout,
                        )
                    self.assertNotIn(canary, proc.stdout + proc.stderr)
                    diagnostic = f"[ERROR] Tier 3 health-check (exit {rc}): {reason}\n"
                    self.assertEqual(proc.stderr, diagnostic if reason else "")

    def test_gate11_decoder_recursion_error_sanitized_and_mutation_sensitive(self) -> None:
        """Gate 11 genuinely catches JSON decoder RecursionError, emits sanitized stderr, runs strict validators, and fails if RecursionError is removed."""
        expected_skills = self._expected_skill_dirs()
        probe_call = ["health-check --tier 3 --json"]
        strict_calls = [f"tier3 validate {d} --strict" for d in expected_skills]
        canary = "marigold-recursion-canary"
        payloads = (
            ("nested_objects", '{"a":' * 1200 + f'"{canary}"' + "}" * 1200),
            ("nested_arrays", "[" * 1200 + f'"{canary}"' + "]" * 1200),
        )

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bin_dir = root / "bin"
            _prepare_isolated_cli_bin(bin_dir, utilities=(), include_python=False)
            driver = root / "py_scanner_driver.py"
            driver.write_text(
                (
                    "import json\n"
                    "import json.scanner\n"
                    "import sys\n"
                    "\n"
                    "# Force stdlib pure-Python JSON scanner so nested JSON reliably hits\n"
                    "# sys.getrecursionlimit() -> RecursionError across CPython 3.12-3.15.\n"
                    "json.scanner.make_scanner = json.scanner.py_make_scanner\n"
                    "if len(sys.argv) < 2 or sys.argv[1] != '-':\n"
                    "    raise SystemExit(f'unexpected python3 args: {sys.argv[1:]!r}')\n"
                    "source = sys.stdin.read()\n"
                    "sys.argv = sys.argv[1:]\n"
                    "exec(compile(source, '<gate11-tier3-probe>', 'exec'), {'__name__': '__main__'})\n"
                ),
                encoding="utf-8",
            )
            _write_executable(
                bin_dir / "python3",
                f'#!/bin/sh\nexec "{sys.executable}" "{driver}" "$@"\n',
            )
            calls_log = root / "skillevaluator.calls"
            self._write_skillevaluator_stub(bin_dir, calls_log, handle_tier1=False)

            for label, payload in payloads:
                for probe_rc in (1, 0):
                    with self.subTest(payload=label, probe_rc=probe_rc):
                        calls_log.unlink(missing_ok=True)
                        proc = subprocess.run(
                            [
                                "bash",
                                str(REPO_ROOT / "scripts" / "check.sh"),
                                "--validate-skill-datasets",
                            ],
                            env={
                                "PATH": f"{bin_dir}:/usr/bin:/bin",
                                "CI": "1",
                                "REPORT": payload,
                                "PROBE_RC": str(probe_rc),
                                "FAIL_CALL": "",
                                "VALIDATE_RC": "0",
                            },
                            capture_output=True,
                            text=True,
                            timeout=30,
                        )
                        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
                        self.assertEqual(
                            calls_log.read_text(encoding="utf-8").splitlines(),
                            probe_call + strict_calls,
                        )
                        self.assertEqual(
                            proc.stderr,
                            f"[ERROR] Tier 3 health-check (exit {probe_rc}): malformed report\n",
                        )
                        self.assertNotIn(canary, proc.stdout + proc.stderr)
                        self.assertNotIn("RecursionError", proc.stdout + proc.stderr)
                        self.assertNotIn("Traceback", proc.stdout + proc.stderr)
                        self.assertNotIn("PASS", proc.stdout)

            # Mutation control: removing RecursionError from scripts/check.sh must fail decisively.
            script = (REPO_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
            skills = script[script.index("SKILL_DIRS=(") : script.index("REQUIRED_OLLAMA_MODELS=")]
            gate = script[
                script.index("validate_skill_datasets()") : script.index("if [[ $# -gt 0")
            ]
            target = "except (IndexError, KeyError, RecursionError, TypeError, ValueError):"
            replacement = "except (IndexError, KeyError, TypeError, ValueError):"
            self.assertIn(target, gate)
            mutated_gate = gate.replace(target, replacement, 1)
            self.assertNotEqual(mutated_gate, gate)

            for label, payload in payloads:
                with self.subTest(mutation_control=label):
                    mutated_tmp = root / f"mutated-tmp-{label}"
                    mutated_tmp.mkdir()
                    calls_log.unlink(missing_ok=True)
                    mutated = subprocess.run(
                        [
                            "bash",
                            "-euo",
                            "pipefail",
                            "-c",
                            skills + mutated_gate + "validate_skill_datasets\n",
                        ],
                        env={
                            "PATH": f"{bin_dir}:/usr/bin:/bin",
                            "TMP_DIR": str(mutated_tmp),
                            "CI": "1",
                            "REPORT": payload,
                            "PROBE_RC": "1",
                            "FAIL_CALL": "",
                            "VALIDATE_RC": "0",
                        },
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    self.assertNotEqual(mutated.returncode, 0)
                    self.assertIn("RecursionError", mutated.stderr)
                    self.assertNotIn(
                        "[ERROR] Tier 3 health-check (exit 1): malformed report", mutated.stderr
                    )
                    self.assertEqual(
                        calls_log.read_text(encoding="utf-8").splitlines(),
                        probe_call,
                    )

    def test_validate_skill_datasets_cli_entry_point(self) -> None:
        """Real `bash scripts/check.sh --validate-skill-datasets` enforces probe, strict loop, exit codes & exact temp cleanup."""
        fixtures = self._tier3_fixtures()
        expected_skills = self._expected_skill_dirs()
        strict_calls = [f"tier3 validate {d} --strict" for d in expected_skills]
        probe_call = ["health-check --tier 3 --json"]

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bin_dir = root / "bin"
            _prepare_isolated_cli_bin(bin_dir, utilities=())
            calls_log = root / "skillevaluator.calls"
            mktemp_log = root / "mktemp.log"
            self._write_skillevaluator_stub(bin_dir, calls_log, handle_tier1=False)
            cases = (
                (
                    "ci_healthy",
                    "1",
                    fixtures["healthy"],
                    0,
                    "",
                    0,
                    0,
                    probe_call + strict_calls,
                    "",
                ),
                (
                    "ci_keyless",
                    "1",
                    fixtures["keyless"],
                    1,
                    "",
                    0,
                    0,
                    probe_call + strict_calls,
                    "",
                ),
                (
                    "ci_missing_extra",
                    "1",
                    fixtures["missing"],
                    1,
                    "",
                    0,
                    1,
                    probe_call,
                    "[ERROR] Tier 3 health-check (exit 1): install skillevaluator[tier3]==1.4.0",
                ),
                (
                    "ci_keyless_duplicate_row",
                    "1",
                    fixtures["keyless_dup"],
                    1,
                    "",
                    0,
                    1,
                    probe_call + strict_calls,
                    "[ERROR] Tier 3 health-check (exit 1): failed checks: Public LLM provider, docker prerequisite",
                ),
                (
                    "ci_unexpected_fail",
                    "1",
                    fixtures["unexpected"],
                    1,
                    "",
                    0,
                    1,
                    probe_call + strict_calls,
                    "[ERROR] Tier 3 health-check (exit 1): failed checks: docker prerequisite",
                ),
                (
                    "ci_strict_failure_propagates",
                    "1",
                    fixtures["keyless"],
                    1,
                    strict_calls[1],
                    7,
                    7,
                    probe_call + strict_calls[:2],
                    "",
                ),
                ("local_pass", "", fixtures["missing"], 1, "", 0, 0, strict_calls, ""),
                (
                    "local_strict_failure_propagates",
                    "",
                    fixtures["missing"],
                    1,
                    strict_calls[2],
                    9,
                    9,
                    strict_calls[:3],
                    "",
                ),
            )
            for label, ci, rep, probe_rc, fail_call, val_rc, exp_rc, exp_calls, exp_err in cases:
                with self.subTest(case=label):
                    calls_log.unlink(missing_ok=True)
                    mktemp_log.unlink(missing_ok=True)
                    scratch_tmp = root / f"tmp-{label}"
                    scratch_tmp.mkdir()
                    _write_recording_mktemp(bin_dir, scratch_tmp, mktemp_log)
                    proc = subprocess.run(
                        [
                            "bash",
                            str(REPO_ROOT / "scripts" / "check.sh"),
                            "--validate-skill-datasets",
                        ],
                        env={
                            "PATH": f"{bin_dir}:/usr/bin:/bin",
                            "CI": ci,
                            "REPORT": rep,
                            "PROBE_RC": str(probe_rc),
                            "FAIL_CALL": fail_call,
                            "VALIDATE_RC": str(val_rc),
                        },
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    self.assertEqual(proc.returncode, exp_rc, proc.stdout + proc.stderr)
                    self.assertEqual(calls_log.read_text(encoding="utf-8").splitlines(), exp_calls)
                    self.assertNotIn("=== [1/15]", proc.stdout)
                    if exp_rc == 0:
                        self.assertIn(
                            "skillevaluator tier3 validate --strict: PASS (5/5 skills)",
                            proc.stdout,
                        )
                    if exp_err:
                        self.assertIn(exp_err, proc.stderr)
                    else:
                        self.assertEqual(proc.stderr, "")
                    self.assertTrue(
                        mktemp_log.is_file(),
                        msg=f"{label}: --validate-skill-datasets never invoked mktemp -d",
                    )
                    created_dirs = [
                        Path(ln)
                        for ln in mktemp_log.read_text(encoding="utf-8").splitlines()
                        if ln.strip()
                    ]
                    self.assertEqual(
                        len(created_dirs),
                        1,
                        msg=f"{label}: expected 1 recorded TMP_DIR, got {created_dirs!r}",
                    )
                    self.assertTrue(
                        created_dirs[0].resolve(strict=False).is_relative_to(scratch_tmp.resolve()),
                        msg=f"{label}: recorded TMP_DIR escaped scratch root: {created_dirs[0]}",
                    )
                    self.assertFalse(
                        created_dirs[0].exists(),
                        msg=f"{label}: --validate-skill-datasets leaked recorded TMP_DIR {created_dirs[0]}",
                    )
                    self.assertEqual(
                        list(scratch_tmp.iterdir()),
                        [],
                        msg=f"{label}: --validate-skill-datasets left files in scratch_tmp",
                    )

            bad = subprocess.run(
                ["bash", str(REPO_ROOT / "scripts" / "check.sh"), "--unknown-gate-flag"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(bad.returncode, 2)
            self.assertIn("Unknown argument to scripts/check.sh: --unknown-gate-flag", bad.stderr)

    def test_evaluate_skill_inventory_cli_entry_point(self) -> None:
        """Real `bash scripts/check.sh --evaluate-skill-inventory` preserves arg boundaries, passes exact SKILL_DIRS & isolates missing-tool checks."""
        expected_skills = self._expected_skill_dirs()
        bash_bin = shutil.which("bash") or "/bin/bash"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            record = root / "python3.json"
            _write_executable(
                bin_dir / "python3",
                (
                    f"#!{sys.executable}\n"
                    "import json, os, sys\n"
                    "from pathlib import Path\n"
                    f"Path({str(record)!r}).write_text(\n"
                    "    json.dumps({'cwd': os.getcwd(), 'argv': sys.argv[1:]}),\n"
                    "    encoding='utf-8',\n"
                    ")\n"
                    "raise SystemExit(int(os.environ.get('FAKE_EVAL_RC', '0')))\n"
                ),
            )
            for extra_args, fake_rc in (
                ([], 0),
                ([], 1),
                ([], 17),
                (["--extra-sentinel", "val"], 0),
                (["--extra-sentinel", "two words with spaces", "arg three"], 0),
            ):
                with self.subTest(extra_args=extra_args, fake_rc=fake_rc):
                    record.unlink(missing_ok=True)
                    proc = subprocess.run(
                        [
                            bash_bin,
                            str(REPO_ROOT / "scripts" / "check.sh"),
                            "--evaluate-skill-inventory",
                            *extra_args,
                        ],
                        cwd=root,
                        env={
                            "PATH": f"{bin_dir}:/usr/bin:/bin",
                            "FAKE_EVAL_RC": str(fake_rc),
                        },
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    self.assertEqual(proc.returncode, fake_rc, proc.stdout + proc.stderr)
                    data = json.loads(record.read_text(encoding="utf-8"))
                    self.assertEqual(Path(data["cwd"]).resolve(), REPO_ROOT.resolve())
                    self.assertEqual(
                        data["argv"],
                        ["scripts/evaluate_skills.py", *extra_args, *expected_skills],
                    )

            # Isolated missing-tool checks: PATH contains ONLY an explicit Python launcher and required
            # shell utilities (never sys.executable's directory or /usr/bin), so co-located host binaries
            # cannot leak in and evaluate_skills.py fails at the missing-executable branch before TCP checks.
            for case_label, present_tools, expected_missing in (
                ("both_missing", (), ("skillevaluator", "skillspector")),
                ("skillspector_missing", ("skillevaluator",), ("skillspector",)),
                ("skillevaluator_missing", ("skillspector",), ("skillevaluator",)),
            ):
                with self.subTest(missing_tool_case=case_label):
                    isolated_bin = root / f"isolated-{case_label}"
                    _prepare_isolated_cli_bin(isolated_bin, utilities=("dirname",))
                    for present in present_tools:
                        _write_executable(isolated_bin / present, "#!/bin/sh\nexit 0\n")
                    real_proc = subprocess.run(
                        [
                            bash_bin,
                            str(REPO_ROOT / "scripts" / "check.sh"),
                            "--evaluate-skill-inventory",
                        ],
                        env={"PATH": str(isolated_bin)},
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    self.assertEqual(real_proc.returncode, 1, real_proc.stdout + real_proc.stderr)
                    self.assertIn("missing required executable", real_proc.stderr)
                    for tool_name in expected_missing:
                        self.assertIn(tool_name, real_proc.stderr)
                    self.assertNotIn("local bge-small embedding server", real_proc.stderr)

    def test_normal_check_sh_gate11_invokes_dataset_validation_and_propagates_failure(self) -> None:
        """Real normal `bash scripts/check.sh` executes Gate 11, enforces fail-closed exit, and keeps SKIPPED accurate."""
        fixtures = self._tier3_fixtures()
        expected_skills = self._expected_skill_dirs()
        strict_calls = [f"tier3 validate {d} --strict" for d in expected_skills]
        probe_call = ["health-check --tier 3 --json"]

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            calls_log = root / "gate11.calls"

            # Stub python3 only for Gates 1-3 scripts while delegating inline `-` helpers to real Python.
            _write_executable(
                bin_dir / "python3",
                (
                    f"#!{sys.executable}\n"
                    "import os, sys\n"
                    "args = sys.argv[1:]\n"
                    "if args and args[0] == 'scripts/verify_manifest.py':\n"
                    "    raise SystemExit(0)\n"
                    "if len(args) >= 2 and args[0] == '-m' and args[1] == 'unittest':\n"
                    "    print('Ran 109 tests in 0.001s\\n\\nOK')\n"
                    "    raise SystemExit(0)\n"
                    "if args and args[0] == 'scripts/audit_ecosystem_hygiene.py':\n"
                    "    raise SystemExit(0)\n"
                    f"os.execv({sys.executable!r}, [{sys.executable!r}, *args])\n"
                ),
            )
            _write_executable(
                bin_dir / "uv",
                '#!/bin/sh\nif [ "$1 $2" = "workspace dir" ]; then pwd -P; fi\n',
            )
            for tool in (
                "ast-grep",
                "ruff",
                "ty",
                "shellcheck",
                "gitleaks",
                "zizmor",
                "prek",
                "zensical",
            ):
                _write_executable(bin_dir / tool, "#!/bin/sh\nexit 0\n")
            # Stub curl so Gate 12 never queries host Ollama: skips in CI=1, stops right after Gate 11 locally.
            _write_executable(bin_dir / "curl", "#!/bin/sh\nexit 7\n")
            # Faithful minimal syft + osv-scanner stubs so Gate 13 completes cleanly in CI=1 runs.
            _write_executable(
                bin_dir / "syft",
                (
                    f"#!{sys.executable}\n"
                    "import json, re, sys\n"
                    "from pathlib import Path\n"
                    "target = sys.argv[1]\n"
                    "outs = {}\n"
                    "i = 2\n"
                    "while i < len(sys.argv):\n"
                    "    if sys.argv[i] == '-o' and i + 1 < len(sys.argv):\n"
                    "        fmt, path = sys.argv[i + 1].split('=', 1)\n"
                    "        outs[fmt] = Path(path)\n"
                    "        i += 2\n"
                    "    else:\n"
                    "        i += 1\n"
                    "if target == 'dir:.':\n"
                    '    uses_re = re.compile(r"^\\s*(?:-\\s*)?uses:\\s*[\'\\"]?([^\'\\"\\s#]+)[\'\\"]?(?:\\s*#\\s*(.+?))?\\s*$")\n'
                    "    cdx, arts = [], []\n"
                    "    for wf in sorted(Path('.github/workflows').glob('*.y*ml')):\n"
                    "        for ln in wf.read_text(encoding='utf-8').splitlines():\n"
                    "            m = uses_re.match(ln)\n"
                    "            if not m:\n"
                    "                continue\n"
                    "            t = m.group(1).strip()\n"
                    "            if t.startswith('./') or t.startswith('docker://'):\n"
                    "                continue\n"
                    "            act, sha = t.split('@', 1)\n"
                    "            segs = act.split('/')\n"
                    "            purl = f'pkg:github/{segs[0]}/{segs[1]}@{sha}#{\"/\".join(segs[2:])}' if len(segs) > 2 else f'pkg:github/{act}@{sha}'\n"
                    "            cdx.append({'purl': purl})\n"
                    "            meta = {'value': f'{act}@{sha}'}\n"
                    "            if m.group(2) and m.group(2).strip():\n"
                    "                meta['comment'] = m.group(2).strip()\n"
                    "            arts.append({'type': 'github-action', 'purl': purl, 'metadata': meta, 'locations': [{'path': f'/.github/workflows/{wf.name}'}]})\n"
                    "    if 'cyclonedx-json' in outs:\n"
                    "        outs['cyclonedx-json'].write_text(json.dumps({'components': cdx}), encoding='utf-8')\n"
                    "    if 'syft-json' in outs:\n"
                    "        outs['syft-json'].write_text(json.dumps({'artifacts': arts}), encoding='utf-8')\n"
                    "elif target.startswith('file:'):\n"
                    "    pin_re = re.compile(r'^([A-Za-z0-9._-]+)(?:\\[[A-Za-z0-9._,-]+\\])?==([^\\s,;*]+)$')\n"
                    "    comps = []\n"
                    "    for ln in Path(target[5:]).read_text(encoding='utf-8').splitlines():\n"
                    "        m = pin_re.match(ln.strip())\n"
                    "        if m:\n"
                    "            comps.append({'name': m.group(1), 'version': m.group(2), 'purl': f'pkg:pypi/{m.group(1)}@{m.group(2)}'})\n"
                    "    if 'cyclonedx-json' in outs:\n"
                    "        outs['cyclonedx-json'].write_text(json.dumps({'components': comps}), encoding='utf-8')\n"
                ),
            )
            _write_executable(
                bin_dir / "osv-scanner",
                (
                    f"#!{sys.executable}\n"
                    "import json, re, sys\n"
                    "from pathlib import Path\n"
                    "lock_args = [sys.argv[i + 1] for i in range(len(sys.argv) - 1) if sys.argv[i] == '-L']\n"
                    "sbom = json.loads(Path(lock_args[0]).read_text(encoding='utf-8'))\n"
                    "purls = sorted({c['purl'] for c in sbom.get('components', []) if str(c.get('purl', '')).startswith('pkg:github/')})\n"
                    "pin_re = re.compile(r'^([A-Za-z0-9._-]+)(?:\\[[A-Za-z0-9._,-]+\\])?==([^\\s,;*]+)$')\n"
                    "py_pkgs = []\n"
                    "for ln in Path(lock_args[1]).read_text(encoding='utf-8').splitlines():\n"
                    "    m = pin_re.match(ln.strip())\n"
                    "    if m:\n"
                    "        py_pkgs.append({'package': {'name': m.group(1), 'version': m.group(2)}, 'vulnerabilities': []})\n"
                    "print(json.dumps({'results': [\n"
                    "    {'source': {'type': 'sbom'}, 'packages': [{'package': {'purl': p}, 'vulnerabilities': []} for p in purls]},\n"
                    "    {'source': {'type': 'lockfile'}, 'packages': py_pkgs},\n"
                    "]}))\n"
                ),
            )
            self._write_skillevaluator_stub(bin_dir, calls_log, handle_tier1=True)

            cases = (
                (
                    "ci_keyless_completes_without_gate11_skip",
                    "1",
                    fixtures["keyless"],
                    1,
                    "",
                    0,
                    0,
                    probe_call + strict_calls,
                    "=== CHECKS PASSED (13/15 executed, 2/15 skipped (CI)) ===",
                    "",
                ),
                (
                    "ci_missing_extra_aborts_at_gate11",
                    "1",
                    fixtures["missing"],
                    1,
                    "",
                    0,
                    1,
                    probe_call,
                    "",
                    "[ERROR] Tier 3 health-check (exit 1): install skillevaluator[tier3]==1.4.0",
                ),
                (
                    "ci_strict_validation_failure_aborts_at_gate11",
                    "1",
                    fixtures["keyless"],
                    1,
                    strict_calls[1],
                    7,
                    7,
                    probe_call + strict_calls[:2],
                    "",
                    "",
                ),
                (
                    "local_gate11_passes_and_advances_to_gate12",
                    "",
                    fixtures["missing"],
                    1,
                    "",
                    0,
                    1,
                    strict_calls,
                    "=== [12/15] SkillEvaluator Tier 2 Local Ollama Similarity Check",
                    "Local Ollama http://127.0.0.1:11434 unavailable",
                ),
                (
                    "local_gate11_failure_aborts_before_gate12",
                    "",
                    fixtures["missing"],
                    1,
                    strict_calls[0],
                    7,
                    7,
                    strict_calls[:1],
                    "",
                    "",
                ),
            )
            for (
                label,
                ci,
                rep,
                probe_rc,
                fail_call,
                val_rc,
                exp_rc,
                exp_calls,
                exp_out,
                exp_err,
            ) in cases:
                with self.subTest(case=label):
                    calls_log.unlink(missing_ok=True)
                    proc = subprocess.run(
                        ["bash", str(REPO_ROOT / "scripts" / "check.sh")],
                        env={
                            "PATH": f"{bin_dir}:/usr/bin:/bin",
                            "HOME": str(root / "empty-home"),
                            "CI": ci,
                            "REPORT": rep,
                            "PROBE_RC": str(probe_rc),
                            "FAIL_CALL": fail_call,
                            "VALIDATE_RC": str(val_rc),
                        },
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    self.assertEqual(proc.returncode, exp_rc, proc.stdout + proc.stderr)
                    self.assertIn("=== [11/15] SkillEvaluator Tier 3", proc.stdout)
                    self.assertEqual(calls_log.read_text(encoding="utf-8").splitlines(), exp_calls)
                    if exp_out:
                        self.assertIn(exp_out, proc.stdout)
                    if exp_err:
                        self.assertIn(exp_err, proc.stderr)
                    if "aborts" in label:
                        self.assertNotIn("=== [12/15]", proc.stdout)
                    else:
                        self.assertIn(
                            "skillevaluator tier3 validate --strict: PASS (5/5 skills)",
                            proc.stdout,
                        )


class TestGate13SyftAliasPath(unittest.TestCase):
    VENV_SENTINEL = ("venv-excluded-sentinel", "9.9.1")
    VENV_SDK_SENTINEL = ("venvsdk-excluded-sentinel", "9.9.2")
    VENV_CLOUD_SENTINEL = ("venvcloud-excluded-sentinel", "9.9.3")
    UVLOCK_SENTINEL = ("uvlock-excluded-sentinel", "8.8.2")
    MIXED_NON_ACTION_PIN = ("packaging", "25.0", "/.github/requirements.txt")
    WORKFLOW_DIR_NON_ACTION_PIN = ("packaging", "25.0", "/.github/workflows/requirements.txt")
    SHELL_META_REAL_PARENT = "real parent '$-' \"q\" dir"
    SHELL_META_ALIAS_PARENT = "alias parent '$-' \"q\" dir"
    SHELL_META_LEAF_ALIAS = "leaf '$-' \"q\" alias"

    @staticmethod
    def _is_canonical_gate_mode() -> bool:
        return any(
            os.environ.get(var, "").strip().lower() not in {"", "0", "false"}
            for var in ("CI", "GITHUB_ACTIONS", "AGY_CANONICAL_GATE")
        )

    def _require_live_syft(self) -> str:
        syft_bin = shutil.which("syft")
        if syft_bin is not None:
            return syft_bin
        if self._is_canonical_gate_mode():
            self.fail(
                "syft binary not found on PATH in canonical/CI gate mode "
                "(live Syft alias-parity and PR #11/#22 negative checks are mandatory)"
            )
        self.skipTest(
            "syft binary not found on PATH; live Syft alias-parity and PR #11/#22 "
            "negative integration coverage unavailable in standalone stdlib-only mode"
        )

    @staticmethod
    def _is_gh_action_artifact(art: dict[str, Any]) -> bool:
        return art.get("type") == "github-action" or str(art.get("purl", "")).startswith(
            "pkg:github/"
        )

    def _assert_syft_path_contained_in_checkout(
        self,
        checkout_root: Path,
        scanned_path: Any,
        *,
        context: str,
    ) -> Path:
        if not isinstance(scanned_path, str) or not scanned_path.startswith("/"):
            self.fail(f"{context}: non-repo-relative Syft path leaked: {scanned_path!r}")
        if "\x00" in scanned_path or "\\" in scanned_path:
            self.fail(f"{context}: illegal NUL or backslash in Syft path: {scanned_path!r}")
        rel_str = scanned_path[1:]
        if not rel_str or "//" in scanned_path:
            self.fail(f"{context}: empty or non-canonical Syft path leaked: {scanned_path!r}")
        parts = rel_str.split("/")
        if any(seg in {"", ".", ".."} for seg in parts):
            self.fail(
                f"{context}: traversal or non-canonical segment in Syft path: {scanned_path!r}"
            )
        candidate = checkout_root.joinpath(*parts)
        try:
            resolved = candidate.resolve(strict=True)
        except OSError as exc:
            self.fail(
                f"{context}: Syft path does not exist inside fixture checkout: "
                f"{scanned_path!r} ({exc})"
            )
        if not resolved.is_relative_to(checkout_root):
            self.fail(
                f"{context}: Syft path escapes fixture checkout root {checkout_root}: "
                f"{scanned_path!r} -> {resolved}"
            )
        if not resolved.is_file():
            self.fail(
                f"{context}: Syft path is not a regular file inside fixture checkout: "
                f"{scanned_path!r} -> {resolved}"
            )
        return resolved

    def _assert_syft_doc_paths_contained_in_checkout(
        self,
        checkout: Path,
        syft_doc: dict[str, Any],
        *,
        context: str,
    ) -> None:
        checkout_root = checkout.resolve(strict=True)
        arts = syft_doc.get("artifacts", [])
        files = syft_doc.get("files", [])
        for art in arts:
            if not isinstance(art, dict):
                continue
            for loc in art.get("locations", []):
                if isinstance(loc, dict):
                    self._assert_syft_path_contained_in_checkout(
                        checkout_root, loc.get("path"), context=context
                    )
        for file_entry in files:
            if isinstance(file_entry, dict) and isinstance(file_entry.get("location"), dict):
                self._assert_syft_path_contained_in_checkout(
                    checkout_root, file_entry["location"].get("path"), context=context
                )

    @classmethod
    def _gh_action_identity(cls, art: dict[str, Any]) -> str | None:
        if not cls._is_gh_action_artifact(art):
            return None
        meta = art.get("metadata")
        if not isinstance(meta, dict):
            return None
        val = str(meta.get("value", "")).strip()
        if "@" not in val:
            return None
        act = val.split("@", 1)[0].strip().lower()
        return act or None

    @classmethod
    def _build_unsealed_sha_probe_cases(
        cls, base_artifacts: list[dict[str, Any]]
    ) -> tuple[set[str], list[tuple[str, list[dict[str, Any]], int]]]:
        natural_arts = list(base_artifacts)
        natural_gh = [
            (idx, act)
            for idx, art in enumerate(natural_arts)
            if isinstance(art, dict) and (act := cls._gh_action_identity(art)) is not None
        ]
        if not natural_gh:
            return set(), []
        distinct_orig_actions = {act for _, act in natural_gh}
        reversed_arts = list(reversed(natural_arts))
        rotated_arts = natural_arts[1:] + natural_arts[:1]

        first_idx, first_act = natural_gh[0]
        rev_gh = [
            (idx, act)
            for idx, art in enumerate(reversed_arts)
            if isinstance(art, dict) and (act := cls._gh_action_identity(art)) is not None
        ]
        # Select a second artifact whose original action identity differs from first_act
        # independently of array position (handles repeated endpoints like checkout at [0] and [-1]).
        second_rev_idx = next(
            (idx for idx, act in rev_gh if act != first_act),
            rev_gh[0][0],
        )
        rot_gh = [
            (idx, act)
            for idx, art in enumerate(rotated_arts)
            if isinstance(art, dict) and (act := cls._gh_action_identity(art)) is not None
        ]
        rot_last_idx = rot_gh[-1][0]

        sha_cases: list[tuple[str, list[dict[str, Any]], int]] = [
            ("natural_first", natural_arts, first_idx),
            (
                "reversed_distinct" if len(distinct_orig_actions) >= 2 else "reversed_first",
                reversed_arts,
                second_rev_idx,
            ),
            ("rotated_last", rotated_arts, rot_last_idx),
        ]
        # If any artifact has a SHA-pinned PURL (e.g. reusable workflow subpath PURL), also test it.
        sha_purl_idx = next(
            (
                idx
                for idx, art in enumerate(reversed_arts)
                if isinstance(art, dict)
                and cls._is_gh_action_artifact(art)
                and "@" in str(art.get("metadata", {}).get("value", ""))
                and f"@{str(art['metadata']['value']).split('@', 1)[1]}" in str(art.get("purl", ""))
            ),
            None,
        )
        if sha_purl_idx is not None:
            sha_cases.append(("reversed_sha_purl", reversed_arts, sha_purl_idx))
        return distinct_orig_actions, sha_cases

    def _assert_unsealed_sha_probes(
        self,
        *,
        bash_bin: str,
        check_sh_path: Path,
        base_syft: dict[str, Any],
        cdx_path: Path,
        py_cdx_path: Path,
        osv_path: Path,
        req_path: Path,
        workflows_dir: Path,
        out_dir: Path,
        probe_prefix: str,
    ) -> list[str]:
        distinct_orig_actions, sha_cases = self._build_unsealed_sha_probe_cases(
            list(base_syft.get("artifacts", []))
        )
        self.assertGreater(
            len(distinct_orig_actions),
            0,
            msg=f"{probe_prefix}: expected >=1 GitHub Action artifact in Syft SBOM",
        )
        tested_actions: list[str] = []
        for order_label, ordered_arts, pick_idx in sha_cases:
            with self.subTest(probe=probe_prefix, unsealed_order=order_label):
                unsealed_syft = copy.deepcopy(base_syft)
                unsealed_syft["artifacts"] = copy.deepcopy(ordered_arts)
                target_art = unsealed_syft["artifacts"][pick_idx]
                self.assertTrue(
                    self._is_gh_action_artifact(target_art),
                    msg=f"{probe_prefix}/{order_label}: selected non-action artifact {target_art}",
                )
                orig_val = str(target_art["metadata"]["value"]).strip()
                orig_act, orig_sha = orig_val.split("@", 1)
                unsealed_sha = "0" * 40 if orig_sha.lower() != "0" * 40 else "1" * 40
                target_art["metadata"]["value"] = f"{orig_act}@{unsealed_sha}"
                orig_purl = str(target_art.get("purl", ""))
                if f"@{orig_sha}" in orig_purl:
                    target_art["purl"] = orig_purl.replace(f"@{orig_sha}", f"@{unsealed_sha}", 1)
                unsealed_path = out_dir / f"unsealed-{probe_prefix}-{order_label}.syft.json"
                unsealed_path.write_text(json.dumps(unsealed_syft), encoding="utf-8")
                p_sha = subprocess.run(
                    [
                        bash_bin,
                        str(check_sh_path),
                        "--verify-sbom-osv",
                        str(cdx_path),
                        str(py_cdx_path),
                        str(osv_path),
                        str(req_path),
                        str(workflows_dir),
                        str(unsealed_path),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(p_sha.returncode, 1, msg=p_sha.stdout + p_sha.stderr)
                self.assertIn(
                    f"Unsealed Syft GitHub Action SHA: {orig_act.lower()}@{unsealed_sha}",
                    p_sha.stderr,
                    msg=f"{probe_prefix}/{order_label}: unexpected stderr:\n{p_sha.stderr}",
                )
                tested_actions.append(orig_act.lower())

        if len(distinct_orig_actions) >= 2:
            self.assertGreaterEqual(
                len(set(tested_actions)),
                2,
                msg=(
                    f"{probe_prefix}: expected order-independent target selection to exercise "
                    f">=2 distinct actions from {sorted(distinct_orig_actions)}, got {tested_actions}"
                ),
            )
        else:
            self.assertEqual(
                len(set(tested_actions)),
                1,
                msg=(
                    f"{probe_prefix}: expected single-identity fixture "
                    f"{sorted(distinct_orig_actions)} to exercise exactly 1 action, got {tested_actions}"
                ),
            )
        return tested_actions

    @staticmethod
    def _norm_pep503(name: str) -> str:
        return re.sub(r"[-_.]+", "-", name.strip()).lower()

    def _stage_alias_fixture(
        self,
        base: Path,
        *,
        real_parent_name: str = "real_parent",
        alias_parent_name: str = "alias_parent",
        leaf_alias_name: str = "leaf_alias",
    ) -> tuple[Path, Path, Path]:
        real_base = Path(os.path.realpath(base))
        real_parent = real_base / real_parent_name
        checkout = real_parent / "checkout"
        (checkout / "scripts").mkdir(parents=True)
        shutil.copytree(REPO_ROOT / ".github", checkout / ".github")
        shutil.copy2(REPO_ROOT / "pyproject.toml", checkout / "pyproject.toml")
        shutil.copy2(REPO_ROOT / "Makefile", checkout / "Makefile")
        shutil.copy2(REPO_ROOT / "scripts" / "check.sh", checkout / "scripts" / "check.sh")
        uv_name, uv_ver = self.UVLOCK_SENTINEL
        (checkout / "uv.lock").write_text(
            'version = 1\nrequires-python = ">=3.12"\n\n'
            f'[[package]]\nname = "{uv_name}"\nversion = "{uv_ver}"\n'
            'source = { registry = "https://pypi.org/simple" }\n',
            encoding="utf-8",
        )
        for vdir, (venv_name, venv_ver) in (
            (".venv", self.VENV_SENTINEL),
            (".venv-sdk", self.VENV_SDK_SENTINEL),
            (".venv-cloud", self.VENV_CLOUD_SENTINEL),
        ):
            venv_dist_slug = venv_name.replace("-", "_")
            dist_info = (
                checkout
                / vdir
                / "lib"
                / "python3.12"
                / "site-packages"
                / f"{venv_dist_slug}-{venv_ver}.dist-info"
            )
            dist_info.mkdir(parents=True)
            (dist_info / "METADATA").write_text(
                f"Metadata-Version: 2.1\nName: {venv_name}\nVersion: {venv_ver}\n",
                encoding="utf-8",
            )
        alias_parent = real_base / alias_parent_name
        alias_parent.symlink_to(real_parent)
        leaf_alias = real_base / leaf_alias_name
        leaf_alias.symlink_to(checkout)
        return checkout, alias_parent / "checkout", leaf_alias

    def _derive_expected_fixture_inventory(
        self, checkout: Path
    ) -> tuple[
        Counter[tuple[str, str, str]], list[str], set[tuple[str, str]], Counter[tuple[str, str]]
    ]:
        uses_re = re.compile(r"^\s*(?:-\s*)?uses:\s*['\"]?([^'\"\s#]+)['\"]?(?:\s*#\s*(.+?))?\s*$")
        sha40_re = re.compile(r"^[0-9a-fA-F]{40}$")
        wf_uses: Counter[tuple[str, str, str]] = Counter()
        wf_action_shas: set[tuple[str, str]] = set()
        for wf in sorted((checkout / ".github" / "workflows").glob("*.y*ml")):
            wf_loc = f"/.github/workflows/{wf.name}"
            for ln in wf.read_text(encoding="utf-8").splitlines():
                um = uses_re.match(ln)
                if not um:
                    continue
                target = um.group(1).strip()
                if target.startswith("./") or target.startswith("docker://"):
                    continue
                self.assertIn("@", target, msg=f"Expected pinned action in {wf.name}: {target!r}")
                act_raw, ref_raw = target.split("@", 1)
                self.assertRegex(
                    ref_raw, sha40_re, msg=f"Expected 40-char SHA in {wf.name}: {target!r}"
                )
                act_l, sha_l = act_raw.lower(), ref_raw.lower()
                wf_uses[(wf_loc, act_l, sha_l)] += 1
                wf_action_shas.add((act_l, sha_l))
        wf_locs = sorted({loc for loc, _, _ in wf_uses})

        pyproject = tomllib.loads((checkout / "pyproject.toml").read_text(encoding="utf-8"))
        raw_pins: list[str] = [
            str(dep).strip() for dep in pyproject.get("project", {}).get("dependencies", [])
        ]
        for _grp, deps in sorted(pyproject.get("dependency-groups", {}).items()):
            raw_pins.extend(str(dep).strip() for dep in deps)
        pin_re = re.compile(r"^([A-Za-z0-9._-]+)(?:\[[A-Za-z0-9._,-]+\])?==([^\s,;*]+)$")
        py_pins: Counter[tuple[str, str]] = Counter()
        for raw_pin in raw_pins:
            pm = pin_re.match(raw_pin)
            self.assertIsNotNone(
                pm, msg=f"Expected exact Python pin in fixture pyproject.toml: {raw_pin!r}"
            )
            assert pm is not None
            py_pins[(self._norm_pep503(pm.group(1)), pm.group(2))] += 1

        self.assertGreater(len(wf_uses), 0, msg="Staged fixture workflows yielded 0 external uses")
        self.assertGreater(
            len(py_pins), 0, msg="Staged fixture pyproject.toml yielded 0 Python pins"
        )
        return wf_uses, wf_locs, wf_action_shas, py_pins

    def _build_gate13_runner(self, checkout: Path) -> Path:
        script = (checkout / "scripts" / "check.sh").read_text(encoding="utf-8")
        header = script[: script.index("SKILL_DIRS=(")]
        verify_fn = script[script.index("verify_sbom_osv()") : script.index("if [[ $# -gt 0 ]];")]
        gate13 = script[script.index('echo "=== [13/15]') : script.index('echo "=== [14/15]')]
        runner = checkout / "scripts" / "run_gate13_only.sh"
        runner.write_text(
            header
            + verify_fn
            + 'TMP_DIR="${GATE13_TMP_DIR:?}"\n'
            + 'mkdir -p "$TMP_DIR"\n'
            + gate13,
            encoding="utf-8",
        )
        runner.chmod(0o755)
        return runner

    def test_gate13_missing_syft_skips_standalone_and_fails_canonical_or_ci(self) -> None:
        check_sh = (REPO_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
        self.assertIn(
            "AGY_CANONICAL_GATE=1 python3 -m unittest discover -s tests -v",
            check_sh,
            msg="scripts/check.sh Gate 2 must mark canonical gate execution via AGY_CANONICAL_GATE=1",
        )

        # 1. Standalone stdlib-only runs with missing syft must explicitly SKIP (never silently PASS)
        for env_overrides in (
            {},
            {"CI": "", "GITHUB_ACTIONS": "false", "AGY_CANONICAL_GATE": "0"},
            {"CI": "  FaLsE ", "GITHUB_ACTIONS": " 0 ", "AGY_CANONICAL_GATE": "  "},
        ):
            clean_env = {
                k: v
                for k, v in os.environ.items()
                if k not in {"CI", "GITHUB_ACTIONS", "AGY_CANONICAL_GATE"}
            }
            clean_env.update(env_overrides)
            with (
                mock.patch.object(shutil, "which", return_value=None),
                mock.patch.dict(os.environ, clean_env, clear=True),
                self.assertRaises(unittest.SkipTest) as skip_ctx,
            ):
                self._require_live_syft()
            self.assertIn("syft binary not found on PATH", str(skip_ctx.exception))

        # 2. Canonical/CI modes with missing syft must explicitly FAIL (preserving Gate 2 zero-skip)
        for mode_env in (
            {"AGY_CANONICAL_GATE": "1"},
            {"CI": "true"},
            {"CI": "1"},
            {"GITHUB_ACTIONS": "off"},
            {"GITHUB_ACTIONS": "true"},
        ):
            clean_env = {
                k: v
                for k, v in os.environ.items()
                if k not in {"CI", "GITHUB_ACTIONS", "AGY_CANONICAL_GATE"}
            }
            clean_env.update(mode_env)
            with (
                mock.patch.object(shutil, "which", return_value=None),
                mock.patch.dict(os.environ, clean_env, clear=True),
            ):
                try:
                    with self.assertRaisesRegex(AssertionError, "canonical/CI gate mode"):
                        self._require_live_syft()
                except unittest.SkipTest as exc:
                    self.fail(f"Missing Syft unexpectedly skipped in {mode_env}: {exc}")

        # 3. Native Windows (non-POSIX) returns early before probing `syft`
        with (
            mock.patch.object(os, "name", "nt"),
            mock.patch.object(
                shutil,
                "which",
                side_effect=AssertionError("non-POSIX branch must return before probing syft"),
            ),
        ):
            self.test_gate13_live_syft_alias_parity_and_pr11_strict_validation()

    def test_gate13_producer_physical_pwd_canonicalization(self) -> None:
        check_sh = (REPO_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
        makefile_text = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
        ci_wf = (REPO_ROOT / ".github" / "workflows" / "sota-convergence-gates.yml").read_text(
            encoding="utf-8"
        )
        expected_excludes = "--exclude './.venv/**' --exclude './.venv-*/**' --exclude './uv.lock'"

        # 1. Static parity across scripts/check.sh, Makefile sbom, and CI workflow
        self.assertIn(
            'REPO_ROOT="$(cd -P "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"',
            check_sh,
        )
        self.assertIn('cd -P "$REPO_ROOT"', check_sh)
        gate13_sh = check_sh[
            check_sh.index('echo "=== [13/15]') : check_sh.index('echo "=== [14/15]')
        ]
        self.assertIn("cd -P .", gate13_sh)
        self.assertIn(f"syft dir:. {expected_excludes}", gate13_sh)

        sbom_m = re.search(r"(?ms)^sbom:\n((?:\t.*\n)+)", makefile_text)
        self.assertIsNotNone(sbom_m, msg="Makefile missing sbom target")
        assert sbom_m is not None
        self.assertIn("cd -P .;", sbom_m.group(1))
        self.assertIn(f"syft dir:. {expected_excludes}", sbom_m.group(1))

        ci_gate13_m = re.search(
            r"(?ms)- name: Generate Syft CycloneDX SBOM.*?\n(.*?)\n\s+- name:",
            ci_wf,
        )
        self.assertIsNotNone(ci_gate13_m, msg="CI workflow missing Gate 13 Syft/OSV step")
        assert ci_gate13_m is not None
        self.assertIn("cd -P .", ci_gate13_m.group(1))
        self.assertIn(f"syft dir:. {expected_excludes}", ci_gate13_m.group(1))

        if os.name == "nt":
            return

        bash_bin = shutil.which("bash")
        self.assertIsNotNone(bash_bin)
        assert bash_bin is not None

        # 2. Subprocess proof: stubbed syft observes physical $PWD and exact PR #22 excludes
        # across both standard alias paths and legal POSIX paths with benign shell characters
        # (literal `$-`, spaces, and single/double quotes), passing all paths strictly as $1.
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            bin_dir = base / "stubs"
            bin_dir.mkdir()
            log_file = base / "syft-invocations.jsonl"
            (bin_dir / "syft").write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                "from pathlib import Path\n"
                "args = sys.argv[1:]\n"
                "rec = {'pwd_env': os.environ.get('PWD'), 'getcwd': os.getcwd(), "
                "'realpath': os.path.realpath('.'), 'args': args}\n"
                "with Path(os.environ['SYFT_LOG']).open('a', encoding='utf-8') as fh:\n"
                "    fh.write(json.dumps(rec) + '\\n')\n"
                "for i, tok in enumerate(args):\n"
                "    if tok == '-o' and i + 1 < len(args) and '=' in args[i + 1]:\n"
                "        fmt, out_p = args[i + 1].split('=', 1)\n"
                "        payload = {'artifacts': []} if fmt == 'syft-json' else {'components': []}\n"
                "        Path(out_p).write_text(json.dumps(payload), encoding='utf-8')\n",
                encoding="utf-8",
            )
            (bin_dir / "syft").chmod(0o755)
            (bin_dir / "osv-scanner").write_text(
                "#!/bin/sh\nprintf '{\"results\":[]}\\n'\n",
                encoding="utf-8",
            )
            (bin_dir / "osv-scanner").chmod(0o755)
            py_dir = str(Path(sys.executable).parent)
            env = dict(
                os.environ,
                PATH=f"{bin_dir}:{py_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}",
                SYFT_LOG=str(log_file),
            )

            fixture_specs = (
                ("std", "real_parent", "alias_parent", "leaf_alias"),
                (
                    "shell_meta",
                    self.SHELL_META_REAL_PARENT,
                    self.SHELL_META_ALIAS_PARENT,
                    self.SHELL_META_LEAF_ALIAS,
                ),
            )
            has_make = shutil.which("make") is not None
            for fixture_tag, real_name, alias_name, leaf_name in fixture_specs:
                stage_root = base / f"stage-{fixture_tag}"
                stage_root.mkdir()
                checkout, alias_checkout, leaf_alias = self._stage_alias_fixture(
                    stage_root,
                    real_parent_name=real_name,
                    alias_parent_name=alias_name,
                    leaf_alias_name=leaf_name,
                )
                self._build_gate13_runner(checkout)
                if fixture_tag == "shell_meta":
                    self.assertIn("$-", str(checkout))
                    self.assertIn("$-", str(alias_checkout))
                    self.assertIn("$-", str(leaf_alias))

                cases: list[tuple[str, str, list[str]]] = [
                    (
                        f"{fixture_tag}_check_sh_physical",
                        'cd -- "$1" && bash scripts/run_gate13_only.sh',
                        [str(checkout)],
                    ),
                    (
                        f"{fixture_tag}_check_sh_alias_ancestor",
                        'cd -- "$1" && bash scripts/run_gate13_only.sh',
                        [str(alias_checkout)],
                    ),
                    (
                        f"{fixture_tag}_check_sh_leaf_symlink",
                        'cd -- "$1" && bash scripts/run_gate13_only.sh',
                        [str(leaf_alias)],
                    ),
                    (
                        f"{fixture_tag}_check_sh_abs_alias_script",
                        'cd / && bash "$1"',
                        [str(alias_checkout / "scripts" / "run_gate13_only.sh")],
                    ),
                ]
                if has_make:
                    cases.extend(
                        [
                            (
                                f"{fixture_tag}_make_sbom_physical",
                                'cd -- "$1" && make sbom',
                                [str(checkout)],
                            ),
                            (
                                f"{fixture_tag}_make_sbom_alias_ancestor",
                                'cd -- "$1" && make sbom',
                                [str(alias_checkout)],
                            ),
                            (
                                f"{fixture_tag}_make_sbom_dash_C_alias",
                                'make -C "$1" sbom',
                                [str(alias_checkout)],
                            ),
                            (
                                f"{fixture_tag}_make_sbom_leaf_symlink",
                                'cd -- "$1" && make sbom',
                                [str(leaf_alias)],
                            ),
                        ]
                    )

                for label, cmd, cmd_args in cases:
                    with self.subTest(case=label):
                        if log_file.exists():
                            log_file.unlink()
                        gate_tmp = base / f"tmp-{label}"
                        run_env = dict(env, GATE13_TMP_DIR=str(gate_tmp))
                        proc = subprocess.run(
                            [bash_bin, "-c", cmd, "--", *cmd_args],
                            env=run_env,
                            capture_output=True,
                            text=True,
                            check=False,
                        )
                        if "_make_sbom_" in label:
                            self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
                        self.assertTrue(
                            log_file.is_file(),
                            msg=f"{label}: stubbed syft was never invoked:\n{proc.stdout}\n{proc.stderr}",
                        )
                        recs = [
                            json.loads(line)
                            for line in log_file.read_text(encoding="utf-8").splitlines()
                            if line.strip()
                        ]
                        dir_recs = [r for r in recs if r["args"] and r["args"][0] == "dir:."]
                        self.assertEqual(
                            len(dir_recs), 1, msg=f"{label}: expected 1 dir:. syft call"
                        )
                        rec = dir_recs[0]
                        self.assertEqual(
                            rec["pwd_env"], str(checkout), msg=f"{label}: logical PWD leaked"
                        )
                        self.assertEqual(rec["getcwd"], str(checkout))
                        self.assertEqual(rec["realpath"], str(checkout))
                        self.assertEqual(
                            rec["args"][:7],
                            [
                                "dir:.",
                                "--exclude",
                                "./.venv/**",
                                "--exclude",
                                "./.venv-*/**",
                                "--exclude",
                                "./uv.lock",
                            ],
                        )

    def _write_offline_osv_shim(self, bin_dir: Path) -> None:
        bin_dir.mkdir(parents=True, exist_ok=True)
        (bin_dir / "osv-scanner").write_text(
            "#!/usr/bin/env python3\n"
            "import json, re, sys\n"
            "from pathlib import Path\n"
            "args = sys.argv[1:]\n"
            "lockfiles = [args[i + 1] for i, a in enumerate(args) if a == '-L' and i + 1 < len(args)]\n"
            "results = []\n"
            "pin_re = re.compile(r'^([A-Za-z0-9._-]+)(?:\\[[A-Za-z0-9._,-]+\\])?==([^\\s,;*]+)$')\n"
            "for lf in lockfiles:\n"
            "    p = Path(lf)\n"
            "    if lf.endswith('.json'):\n"
            "        cdx = json.loads(p.read_text(encoding='utf-8'))\n"
            "        pkgs = [\n"
            "            {'package': {'purl': str(c['purl']).strip()}, 'vulnerabilities': []}\n"
            "            for c in cdx.get('components', [])\n"
            "            if isinstance(c, dict) and str(c.get('purl', '')).strip()\n"
            "        ]\n"
            "        results.append({'source': {'type': 'sbom', 'path': lf}, 'packages': pkgs})\n"
            "    else:\n"
            "        pkgs = []\n"
            "        for ln in p.read_text(encoding='utf-8').splitlines():\n"
            "            m = pin_re.match(ln.strip())\n"
            "            if m:\n"
            "                pkgs.append({'package': {'name': m.group(1), 'version': m.group(2)}, 'vulnerabilities': []})\n"
            "        results.append({'source': {'type': 'lockfile', 'path': lf}, 'packages': pkgs})\n"
            "print(json.dumps({'results': results}))\n",
            encoding="utf-8",
        )
        (bin_dir / "osv-scanner").chmod(0o755)

    def _assert_live_syft_alias_parity_and_tamper_guard(
        self,
        *,
        bash_bin: str,
        syft_bin: str,
        env: dict[str, str],
        base: Path,
        checkout: Path,
        targets: tuple[tuple[str, Path], ...],
        run_prefix: str,
        expected_non_action_pkgs: set[tuple[str, str, str]],
    ) -> Path:
        expected_wf_uses, expected_wf_locs, expected_action_shas, expected_py_pins = (
            self._derive_expected_fixture_inventory(checkout)
        )
        expected_unique_shas = len(expected_action_shas)
        expected_py_total = sum(expected_py_pins.values())
        sha40_re = re.compile(r"^[0-9a-fA-F]{40}$")

        # Explicit unexcluded control: prove both planted .venv and uv.lock sentinels are
        # genuinely Syft-detectable packages when PR #22 exclusions are omitted.
        unexcluded_syft_path = base / f"unexcluded-{run_prefix}.syft.json"
        p_unexcluded = subprocess.run(
            [
                bash_bin,
                "-c",
                'cd -P -- "$1" && "$2" dir:. -o syft-json="$3"',
                "--",
                str(checkout),
                syft_bin,
                str(unexcluded_syft_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            p_unexcluded.returncode,
            0,
            msg=f"{run_prefix}: unexcluded Syft control failed:\n{p_unexcluded.stdout}\n{p_unexcluded.stderr}",
        )
        unexcluded_doc = json.loads(unexcluded_syft_path.read_text(encoding="utf-8"))
        unexcluded_pkgs: dict[tuple[str, str], list[str]] = {}
        for art in unexcluded_doc.get("artifacts", []):
            if not isinstance(art, dict):
                continue
            key = (self._norm_pep503(str(art.get("name", ""))), str(art.get("version", "")))
            art_locs = [
                str(loc.get("path", ""))
                for loc in art.get("locations", [])
                if isinstance(loc, dict)
            ]
            unexcluded_pkgs.setdefault(key, []).extend(art_locs)
        for vdir, vsent in (
            (".venv", self.VENV_SENTINEL),
            (".venv-sdk", self.VENV_SDK_SENTINEL),
            (".venv-cloud", self.VENV_CLOUD_SENTINEL),
        ):
            self.assertIn(
                vsent,
                unexcluded_pkgs,
                msg=f"{run_prefix}: planted {vdir} sentinel {vsent} not detected: {sorted(unexcluded_pkgs)}",
            )
            self.assertTrue(
                any(p.startswith(f"/{vdir}/") for p in unexcluded_pkgs[vsent]),
                msg=f"{run_prefix}: expected {vdir} sentinel under /{vdir}/, got {unexcluded_pkgs[vsent]}",
            )
        self.assertIn(
            self.UVLOCK_SENTINEL,
            unexcluded_pkgs,
            msg=f"{run_prefix}: planted uv.lock sentinel {self.UVLOCK_SENTINEL} not detected: {sorted(unexcluded_pkgs)}",
        )
        self.assertIn(
            "/uv.lock",
            unexcluded_pkgs[self.UVLOCK_SENTINEL],
            msg=f"{run_prefix}: expected uv.lock sentinel at /uv.lock, got {unexcluded_pkgs[self.UVLOCK_SENTINEL]}",
        )

        sentinel_names = {
            self.VENV_SENTINEL[0],
            self.VENV_SDK_SENTINEL[0],
            self.VENV_CLOUD_SENTINEL[0],
            self.UVLOCK_SENTINEL[0],
        }
        observed: dict[str, tuple[Any, ...]] = {}
        physical_tmp: Path | None = None
        for label, target in targets:
            gate_tmp = base / f"live-{run_prefix}-{label}"
            if label == "physical":
                physical_tmp = gate_tmp
            proc = subprocess.run(
                [
                    bash_bin,
                    "-c",
                    'cd -- "$1" && bash scripts/run_gate13_only.sh',
                    "--",
                    str(target),
                ],
                env=dict(env, GATE13_TMP_DIR=str(gate_tmp)),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                proc.returncode, 0, msg=f"{run_prefix}/{label}:\n{proc.stdout}\n{proc.stderr}"
            )

            syft_raw = (gate_tmp / "sbom.syft.json").read_text(encoding="utf-8")
            cdx_raw = (gate_tmp / "sbom.cdx.json").read_text(encoding="utf-8")
            osv_raw = (gate_tmp / "osv.json").read_text(encoding="utf-8")
            syft_doc = json.loads(syft_raw)
            cdx_doc = json.loads(cdx_raw)
            osv_doc = json.loads(osv_raw)

            arts = syft_doc.get("artifacts", [])
            files = syft_doc.get("files", [])
            self.assertTrue(
                all(isinstance(a, dict) for a in arts),
                msg=f"{run_prefix}/{label}: non-dict entry in Syft artifacts",
            )
            gh_arts = [a for a in arts if self._is_gh_action_artifact(a)]
            non_gh_arts = [a for a in arts if not self._is_gh_action_artifact(a)]

            all_locs = sorted(
                {
                    str(loc.get("path", ""))
                    for a in arts
                    for loc in a.get("locations", [])
                    if isinstance(loc, dict)
                }
            )
            gh_locs = sorted(
                {
                    str(loc.get("path", ""))
                    for a in gh_arts
                    for loc in a.get("locations", [])
                    if isinstance(loc, dict)
                }
            )
            file_paths = sorted(
                str(f.get("location", {}).get("path", ""))
                for f in files
                if isinstance(f, dict) and isinstance(f.get("location"), dict)
            )
            self._assert_syft_doc_paths_contained_in_checkout(
                target, syft_doc, context=f"{run_prefix}/{label}"
            )

            # Scope GitHub Action expectations strictly to GitHub Action artifacts/components
            syft_uses: Counter[tuple[str, str, str]] = Counter()
            for art in gh_arts:
                val = str(art.get("metadata", {}).get("value", "")).strip()
                act_raw, sha_raw = val.split("@", 1)
                self.assertRegex(
                    sha_raw,
                    sha40_re,
                    msg=f"{run_prefix}/{label}: non-40-char GitHub Action SHA in {art}",
                )
                for loc in art.get("locations", []):
                    syft_uses[(str(loc.get("path", "")), act_raw.lower(), sha_raw.lower())] += 1
            self.assertEqual(
                syft_uses, expected_wf_uses, msg=f"{run_prefix}/{label}: workflow uses mismatch"
            )
            self.assertEqual(
                gh_locs,
                expected_wf_locs,
                msg=f"{run_prefix}/{label}: workflow locations mismatch",
            )
            gh_loc_set = set(gh_locs)
            non_gh_loc_set = {
                str(loc.get("path", ""))
                for a in non_gh_arts
                for loc in a.get("locations", [])
                if isinstance(loc, dict)
            }
            wf_file_paths = [
                p
                for p in file_paths
                if p in gh_loc_set
                or (
                    p.startswith("/.github/workflows/")
                    and p not in non_gh_loc_set
                    and "/" not in p[len("/.github/workflows/") :]
                    and p.lower().endswith((".yml", ".yaml"))
                )
            ]
            self.assertEqual(
                wf_file_paths,
                expected_wf_locs,
                msg=f"{run_prefix}/{label}: Syft workflow files mismatch (all={file_paths})",
            )

            cdx_components = [c for c in cdx_doc.get("components", []) if isinstance(c, dict)]
            cdx_gh_purls = sorted(
                str(c.get("purl", "")).strip()
                for c in cdx_components
                if str(c.get("purl", "")).startswith("pkg:github/")
            )
            self.assertEqual(
                len(cdx_gh_purls),
                len(gh_arts),
                msg=f"{run_prefix}/{label}: CDX vs Syft GitHub Action count mismatch",
            )
            self.assertEqual(
                len(set(cdx_gh_purls)),
                expected_unique_shas,
                msg=f"{run_prefix}/{label}: unique CDX GitHub PURL count mismatch",
            )

            osv_gh_purls: set[str] = set()
            osv_all_sbom_purls: set[str] = set()
            osv_py_pins: Counter[tuple[str, str]] = Counter()
            for res in osv_doc.get("results", []):
                src_type = res.get("source", {}).get("type")
                for item in res.get("packages", []):
                    pkg = item.get("package", {})
                    if src_type == "sbom":
                        purl = str(pkg.get("purl", "")).strip()
                        if purl:
                            osv_all_sbom_purls.add(purl)
                        if purl.startswith("pkg:github/"):
                            osv_gh_purls.add(purl)
                    elif src_type == "lockfile":
                        osv_py_pins[
                            (
                                self._norm_pep503(str(pkg.get("name", ""))),
                                str(pkg.get("version", "")),
                            )
                        ] += 1
            self.assertEqual(
                osv_gh_purls,
                set(cdx_gh_purls),
                msg=f"{run_prefix}/{label}: OSV vs CDX GitHub PURLs mismatch",
            )
            self.assertEqual(
                osv_py_pins,
                expected_py_pins,
                msg=f"{run_prefix}/{label}: OSV Python pins mismatch",
            )

            if expected_non_action_pkgs:
                expected_non_action_locs = {loc for _, _, loc in expected_non_action_pkgs}
                self.assertTrue(
                    expected_non_action_locs.issubset(set(file_paths)),
                    msg=(
                        f"{run_prefix}/{label}: expected non-action file paths "
                        f"{sorted(expected_non_action_locs)} missing from Syft files {file_paths}"
                    ),
                )
                observed_non_action_pkgs = {
                    (
                        self._norm_pep503(str(a.get("name", ""))),
                        str(a.get("version", "")),
                        str(loc.get("path", "")),
                    )
                    for a in non_gh_arts
                    for loc in a.get("locations", [])
                    if isinstance(loc, dict)
                }
                self.assertTrue(
                    expected_non_action_pkgs.issubset(observed_non_action_pkgs),
                    msg=(
                        f"{run_prefix}/{label}: expected non-action artifacts "
                        f"{sorted(expected_non_action_pkgs)} missing from {sorted(observed_non_action_pkgs)}"
                    ),
                )
                cdx_non_action_pkgs = {
                    (self._norm_pep503(str(c.get("name", ""))), str(c.get("version", "")))
                    for c in cdx_components
                    if not str(c.get("purl", "")).startswith("pkg:github/")
                }
                expected_cdx_non_action = {(n, v) for n, v, _ in expected_non_action_pkgs}
                self.assertTrue(
                    expected_cdx_non_action.issubset(cdx_non_action_pkgs),
                    msg=(
                        f"{run_prefix}/{label}: expected non-action CDX components "
                        f"{sorted(expected_cdx_non_action)} missing from {sorted(cdx_non_action_pkgs)}"
                    ),
                )
                for pkg_name, pkg_ver, _ in expected_non_action_pkgs:
                    expected_purl = f"pkg:pypi/{pkg_name}@{pkg_ver}"
                    self.assertIn(
                        expected_purl,
                        osv_all_sbom_purls,
                        msg=(
                            f"{run_prefix}/{label}: expected non-action PURL {expected_purl!r} "
                            f"missing from OSV SBOM scan {sorted(osv_all_sbom_purls)}"
                        ),
                    )

            expected_pass_banner = (
                f"Syft + OSV-Scanner: PASS ({len(cdx_gh_purls)} GitHub SBOM components -> "
                f"{expected_unique_shas}/{expected_unique_shas} exact GitHub Actions PURLs "
                f"({expected_unique_shas}/{expected_unique_shas} exact pinned 40-char workflow SHAs) + "
                f"{expected_py_total}/{expected_py_total} exact normalized (name,version) "
                "pyproject.toml Python pins scanned, 0 vulnerabilities)"
            )
            self.assertIn(
                expected_pass_banner, proc.stdout, msg=f"{run_prefix}/{label}:\n{proc.stdout}"
            )

            # Independently verify planted .venv and uv.lock sentinels are absent from ENTIRE outputs
            for out_name, payload_text in (
                ("sbom.syft.json", syft_raw),
                ("sbom.cdx.json", cdx_raw),
                ("osv.json", osv_raw),
            ):
                for sentinel_pkg in sentinel_names:
                    self.assertNotIn(
                        sentinel_pkg,
                        payload_text,
                        msg=f"{run_prefix}/{label}: excluded sentinel {sentinel_pkg!r} leaked into {out_name}",
                    )
                for vprefix in ("/.venv/", "/.venv-sdk/", "/.venv-cloud/"):
                    self.assertNotIn(
                        vprefix,
                        payload_text,
                        msg=f"{run_prefix}/{label}: excluded {vprefix} path leaked into {out_name}",
                    )
                self.assertNotIn(
                    "/uv.lock",
                    payload_text,
                    msg=f"{run_prefix}/{label}: excluded /uv.lock path leaked into {out_name}",
                )

            # Whole-scan parity signature across ALL artifact types, counts, locations & outputs
            all_art_sigs = sorted(
                (
                    str(a.get("type", "")),
                    str(a.get("name", "")),
                    str(a.get("version", "")),
                    str(a.get("purl", "")),
                    tuple(
                        sorted(
                            str(loc.get("path", ""))
                            for loc in a.get("locations", [])
                            if isinstance(loc, dict)
                        )
                    ),
                )
                for a in arts
            )
            all_cdx_sigs = sorted(
                (
                    str(c.get("type", "")),
                    str(c.get("name", "")),
                    str(c.get("version", "")),
                    str(c.get("purl", "")),
                )
                for c in cdx_components
            )
            observed[label] = (
                len(arts),
                len(gh_arts),
                len(non_gh_arts),
                len(files),
                all_locs,
                gh_locs,
                file_paths,
                all_art_sigs,
                all_cdx_sigs,
                cdx_gh_purls,
                sorted(osv_all_sbom_purls),
                sorted(syft_uses.items()),
            )

        physical_obs = observed["physical"]
        for alias_label, _ in targets:
            if alias_label == "physical":
                continue
            self.assertEqual(
                observed[alias_label],
                physical_obs,
                msg=f"{run_prefix}/{alias_label} diverged from physical control",
            )

        # PR #11 strict location validation MUST still reject absolute physical/forged paths
        assert physical_tmp is not None
        base_syft = json.loads((physical_tmp / "sbom.syft.json").read_text(encoding="utf-8"))
        tampered_syft = copy.deepcopy(base_syft)
        first_gh_art = next(a for a in tampered_syft["artifacts"] if self._is_gh_action_artifact(a))
        orig_loc = str(first_gh_art["locations"][0]["path"])
        first_gh_art["locations"][0]["path"] = "/private/var/folders/zd/demo/merge" + orig_loc
        tampered_path = physical_tmp / "tampered.syft.json"
        tampered_path.write_text(json.dumps(tampered_syft), encoding="utf-8")
        p_abs = subprocess.run(
            [
                bash_bin,
                str(checkout / "scripts" / "check.sh"),
                "--verify-sbom-osv",
                str(physical_tmp / "sbom.cdx.json"),
                str(physical_tmp / "python-pins.cdx.json"),
                str(physical_tmp / "osv.json"),
                str(physical_tmp / "requirements.txt"),
                str(checkout / ".github" / "workflows"),
                str(tampered_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(p_abs.returncode, 1, msg=p_abs.stdout + p_abs.stderr)
        self.assertIn("Invalid Syft JSON artifact location path", p_abs.stderr)

        # Strict fixture-root containment MUST reject parent-escaping non-action paths even when a
        # real witness file exists in the checkout's parent directory.
        non_gh_base = [
            a for a in base_syft.get("artifacts", []) if not self._is_gh_action_artifact(a)
        ]
        if non_gh_base:
            outside_witness = checkout.resolve(strict=True).parent / "outside.txt"
            outside_witness.write_text("parent-directory witness\n", encoding="utf-8")
            try:
                escaped_syft = copy.deepcopy(base_syft)
                first_non_gh = next(
                    a for a in escaped_syft["artifacts"] if not self._is_gh_action_artifact(a)
                )
                first_non_gh["locations"][0]["path"] = "/../outside.txt"
                with self.assertRaises(AssertionError) as escape_ctx:
                    self._assert_syft_doc_paths_contained_in_checkout(
                        checkout,
                        escaped_syft,
                        context=f"{run_prefix}/non_action_escape",
                    )
                self.assertIn("traversal", str(escape_ctx.exception))
            finally:
                outside_witness.unlink(missing_ok=True)
        return physical_tmp

    def test_gate13_non_action_location_containment_rejects_escape_and_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve(strict=True)
            outside_witness = root / "outside.txt"
            outside_witness.write_text("witness outside fixture root\n", encoding="utf-8")

            checkout = root / "checkout"
            (checkout / ".github" / "workflows").mkdir(parents=True)
            (checkout / ".github" / "workflows" / "ci.yml").write_text(
                "name: CI\n", encoding="utf-8"
            )
            (checkout / ".github" / "requirements.txt").write_text(
                "packaging==25.0\n", encoding="utf-8"
            )
            (checkout / ".github" / "workflows" / "requirements.txt").write_text(
                "packaging==25.0\n", encoding="utf-8"
            )

            valid_doc: dict[str, Any] = {
                "artifacts": [
                    {
                        "type": "github-action",
                        "name": "actions/checkout",
                        "locations": [{"path": "/.github/workflows/ci.yml"}],
                    },
                    {
                        "type": "python",
                        "name": "packaging",
                        "version": "25.0",
                        "locations": [
                            {"path": "/.github/requirements.txt"},
                            {"path": "/.github/workflows/requirements.txt"},
                        ],
                    },
                ],
                "files": [
                    {"location": {"path": "/.github/workflows/ci.yml"}},
                    {"location": {"path": "/.github/requirements.txt"}},
                    {"location": {"path": "/.github/workflows/requirements.txt"}},
                ],
            }
            self._assert_syft_doc_paths_contained_in_checkout(
                checkout, valid_doc, context="containment_valid"
            )

            bad_paths = (
                "/../outside.txt",
                "/.github/../../outside.txt",
                "/./.github/requirements.txt",
                "/.github//requirements.txt",
                "",
                "/",
                ".github/requirements.txt",
                "/.github/",
                "/.github",
                "/.github\\requirements.txt",
                "/\\../outside.txt",
                "/.github/requirements.txt\x00",
                "/nonexistent.txt",
            )
            for bad_path in bad_paths:
                with self.subTest(target="non_action_artifact", bad_path=bad_path):
                    bad_art_doc = copy.deepcopy(valid_doc)
                    bad_art_doc["artifacts"][1]["locations"] = [{"path": bad_path}]
                    with self.assertRaises(AssertionError):
                        self._assert_syft_doc_paths_contained_in_checkout(
                            checkout, bad_art_doc, context="containment_bad_art"
                        )
                with self.subTest(target="files_entry", bad_path=bad_path):
                    bad_file_doc = copy.deepcopy(valid_doc)
                    bad_file_doc["files"] = [{"location": {"path": bad_path}}]
                    with self.assertRaises(AssertionError):
                        self._assert_syft_doc_paths_contained_in_checkout(
                            checkout, bad_file_doc, context="containment_bad_file"
                        )

            escape_link = checkout / "escape_link.txt"
            link_created = False
            try:
                escape_link.symlink_to(outside_witness)
                link_created = True
            except OSError:
                if os.name == "posix":
                    raise
            if link_created:
                symlink_doc = copy.deepcopy(valid_doc)
                symlink_doc["artifacts"][1]["locations"] = [{"path": "/escape_link.txt"}]
                with self.assertRaises(AssertionError) as link_ctx:
                    self._assert_syft_doc_paths_contained_in_checkout(
                        checkout, symlink_doc, context="containment_symlink_escape"
                    )
                self.assertIn("escapes fixture checkout root", str(link_ctx.exception))

    def test_gate13_live_syft_alias_parity_and_pr11_strict_validation(self) -> None:
        if os.name != "posix":
            return
        bash_bin = shutil.which("bash")
        self.assertIsNotNone(bash_bin)
        assert bash_bin is not None
        syft_bin = self._require_live_syft()

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            # Offline deterministic osv-scanner shim: reflects every SBOM & lockfile pin with 0 vulns
            # so this unit test exercises real Syft + real verify_sbom_osv without live network.
            bin_dir = base / "osv-shim"
            self._write_offline_osv_shim(bin_dir)
            py_dir = str(Path(sys.executable).parent)
            env = dict(
                os.environ,
                PATH=f"{bin_dir}:{py_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}",
            )

            # 1. Standard repository-faithful inventory across physical, alias & shell-meta paths
            std_stage = base / "stage-std"
            std_stage.mkdir()
            checkout, alias_checkout, leaf_alias = self._stage_alias_fixture(std_stage)
            self._build_gate13_runner(checkout)

            meta_stage = base / "stage-shell-meta"
            meta_stage.mkdir()
            meta_checkout, meta_alias_checkout, meta_leaf_alias = self._stage_alias_fixture(
                meta_stage,
                real_parent_name=self.SHELL_META_REAL_PARENT,
                alias_parent_name=self.SHELL_META_ALIAS_PARENT,
                leaf_alias_name=self.SHELL_META_LEAF_ALIAS,
            )
            self._build_gate13_runner(meta_checkout)
            self.assertIn("$-", str(meta_checkout))
            self.assertIn("$-", str(meta_alias_checkout))
            self.assertIn("$-", str(meta_leaf_alias))

            std_physical_tmp = self._assert_live_syft_alias_parity_and_tamper_guard(
                bash_bin=bash_bin,
                syft_bin=syft_bin,
                env=env,
                base=base,
                checkout=checkout,
                targets=(
                    ("physical", checkout),
                    ("alias_ancestor", alias_checkout),
                    ("leaf_symlink", leaf_alias),
                    ("shell_meta_physical", meta_checkout),
                    ("shell_meta_alias_ancestor", meta_alias_checkout),
                    ("shell_meta_leaf_symlink", meta_leaf_alias),
                ),
                run_prefix="repo",
                expected_non_action_pkgs=set(),
            )
            std_base_syft = json.loads(
                (std_physical_tmp / "sbom.syft.json").read_text(encoding="utf-8")
            )
            self._assert_unsealed_sha_probes(
                bash_bin=bash_bin,
                check_sh_path=checkout / "scripts" / "check.sh",
                base_syft=std_base_syft,
                cdx_path=std_physical_tmp / "sbom.cdx.json",
                py_cdx_path=std_physical_tmp / "python-pins.cdx.json",
                osv_path=std_physical_tmp / "osv.json",
                req_path=std_physical_tmp / "requirements.txt",
                workflows_dir=checkout / ".github" / "workflows",
                out_dir=std_physical_tmp,
                probe_prefix="repo-live",
            )

            # 2. Mixed-inventory control: stage a legitimate non-action file (.github/requirements.txt
            #    declaring packaging==25.0) alongside GitHub Action workflows + planted .venv/uv.lock
            #    sentinels; Gate 13 & whole-scan alias parity MUST pass while rejecting forged paths
            #    and excluding both sentinels across every output.
            mixed_pkg_name, mixed_pkg_ver, mixed_pkg_loc = self.MIXED_NON_ACTION_PIN
            mixed_stage = base / "stage-mixed"
            mixed_stage.mkdir()
            mixed_checkout, mixed_alias_checkout, mixed_leaf_alias = self._stage_alias_fixture(
                mixed_stage
            )
            (mixed_checkout / mixed_pkg_loc.lstrip("/")).write_text(
                f"{mixed_pkg_name}=={mixed_pkg_ver}\n", encoding="utf-8"
            )
            self._build_gate13_runner(mixed_checkout)

            mixed_meta_stage = base / "stage-mixed-shell-meta"
            mixed_meta_stage.mkdir()
            mixed_meta_checkout, mixed_meta_alias, mixed_meta_leaf = self._stage_alias_fixture(
                mixed_meta_stage,
                real_parent_name=self.SHELL_META_REAL_PARENT,
                alias_parent_name=self.SHELL_META_ALIAS_PARENT,
                leaf_alias_name=self.SHELL_META_LEAF_ALIAS,
            )
            (mixed_meta_checkout / mixed_pkg_loc.lstrip("/")).write_text(
                f"{mixed_pkg_name}=={mixed_pkg_ver}\n", encoding="utf-8"
            )
            self._build_gate13_runner(mixed_meta_checkout)

            mixed_physical_tmp = self._assert_live_syft_alias_parity_and_tamper_guard(
                bash_bin=bash_bin,
                syft_bin=syft_bin,
                env=env,
                base=base,
                checkout=mixed_checkout,
                targets=(
                    ("physical", mixed_checkout),
                    ("alias_ancestor", mixed_alias_checkout),
                    ("leaf_symlink", mixed_leaf_alias),
                    ("shell_meta_physical", mixed_meta_checkout),
                    ("shell_meta_alias_ancestor", mixed_meta_alias),
                    ("shell_meta_leaf_symlink", mixed_meta_leaf),
                ),
                run_prefix="mixed",
                expected_non_action_pkgs={self.MIXED_NON_ACTION_PIN},
            )
            mixed_base_syft = json.loads(
                (mixed_physical_tmp / "sbom.syft.json").read_text(encoding="utf-8")
            )
            self._assert_unsealed_sha_probes(
                bash_bin=bash_bin,
                check_sh_path=mixed_checkout / "scripts" / "check.sh",
                base_syft=mixed_base_syft,
                cdx_path=mixed_physical_tmp / "sbom.cdx.json",
                py_cdx_path=mixed_physical_tmp / "python-pins.cdx.json",
                osv_path=mixed_physical_tmp / "osv.json",
                req_path=mixed_physical_tmp / "requirements.txt",
                workflows_dir=mixed_checkout / ".github" / "workflows",
                out_dir=mixed_physical_tmp,
                probe_prefix="mixed-live",
            )

            # 3. Workflow-directory mixed-inventory control: stage a legitimate non-action file
            #    INSIDE .github/workflows/ (/.github/workflows/requirements.txt declaring
            #    packaging==25.0) alongside the real workflows + planted .venv/uv.lock sentinels.
            #    Real Gate 13 AND regression assertions MUST pass across physical & aliased paths
            #    while preserving whole-scan parity and excluded sentinel absence.
            wf_pkg_name, wf_pkg_ver, wf_pkg_loc = self.WORKFLOW_DIR_NON_ACTION_PIN
            wf_mixed_stage = base / "stage-wf-mixed"
            wf_mixed_stage.mkdir()
            wf_checkout, wf_alias_checkout, wf_leaf_alias = self._stage_alias_fixture(
                wf_mixed_stage
            )
            (wf_checkout / wf_pkg_loc.lstrip("/")).write_text(
                f"{wf_pkg_name}=={wf_pkg_ver}\n", encoding="utf-8"
            )
            self._build_gate13_runner(wf_checkout)

            wf_meta_stage = base / "stage-wf-mixed-shell-meta"
            wf_meta_stage.mkdir()
            wf_meta_checkout, wf_meta_alias, wf_meta_leaf = self._stage_alias_fixture(
                wf_meta_stage,
                real_parent_name=self.SHELL_META_REAL_PARENT,
                alias_parent_name=self.SHELL_META_ALIAS_PARENT,
                leaf_alias_name=self.SHELL_META_LEAF_ALIAS,
            )
            (wf_meta_checkout / wf_pkg_loc.lstrip("/")).write_text(
                f"{wf_pkg_name}=={wf_pkg_ver}\n", encoding="utf-8"
            )
            self._build_gate13_runner(wf_meta_checkout)

            wf_mixed_physical_tmp = self._assert_live_syft_alias_parity_and_tamper_guard(
                bash_bin=bash_bin,
                syft_bin=syft_bin,
                env=env,
                base=base,
                checkout=wf_checkout,
                targets=(
                    ("physical", wf_checkout),
                    ("alias_ancestor", wf_alias_checkout),
                    ("leaf_symlink", wf_leaf_alias),
                    ("shell_meta_physical", wf_meta_checkout),
                    ("shell_meta_alias_ancestor", wf_meta_alias),
                    ("shell_meta_leaf_symlink", wf_meta_leaf),
                ),
                run_prefix="wf_mixed",
                expected_non_action_pkgs={self.WORKFLOW_DIR_NON_ACTION_PIN},
            )
            wf_mixed_base_syft = json.loads(
                (wf_mixed_physical_tmp / "sbom.syft.json").read_text(encoding="utf-8")
            )
            self._assert_unsealed_sha_probes(
                bash_bin=bash_bin,
                check_sh_path=wf_checkout / "scripts" / "check.sh",
                base_syft=wf_mixed_base_syft,
                cdx_path=wf_mixed_physical_tmp / "sbom.cdx.json",
                py_cdx_path=wf_mixed_physical_tmp / "python-pins.cdx.json",
                osv_path=wf_mixed_physical_tmp / "osv.json",
                req_path=wf_mixed_physical_tmp / "requirements.txt",
                workflows_dir=wf_checkout / ".github" / "workflows",
                out_dir=wf_mixed_physical_tmp,
                probe_prefix="wf-mixed-live",
            )

    def test_gate13_unsealed_sha_order_independent_distinct_target_selection(self) -> None:
        checkout_sha = "3d3c42e5aac5ba805825da76410c181273ba90b1"
        harden_sha = "a0aec960f8e7f7f2a0335a089fb53d28a4bedeab"

        def _make_gh_art(action: str, sha: str, tag: str) -> dict[str, Any]:
            return {
                "type": "github-action",
                "name": action,
                "version": tag,
                "purl": f"pkg:github/{action}@{tag}",
                "locations": [{"path": "/.github/workflows/ci.yml"}],
                "metadata": {"value": f"{action}@{sha}", "comment": tag},
            }

        non_action_art: dict[str, Any] = {
            "type": "python",
            "name": "packaging",
            "version": "25.0",
            "purl": "pkg:pypi/packaging@25.0",
            "locations": [{"path": "/.github/requirements.txt"}],
        }

        # (a) Repeated-endpoint reordered SBOM: actions/checkout sits at BOTH index 0 and index -1,
        #     with step-security/harden-runner (and a legitimate non-action Python artifact) in the middle.
        repeated_endpoint_arts = [
            _make_gh_art("actions/checkout", checkout_sha, "v7.0.1"),
            non_action_art,
            _make_gh_art("step-security/harden-runner", harden_sha, "v2.24.0"),
            _make_gh_art("actions/checkout", checkout_sha, "v7.0.1"),
        ]
        distinct_rep, rep_cases = self._build_unsealed_sha_probe_cases(repeated_endpoint_arts)
        self.assertEqual(distinct_rep, {"actions/checkout", "step-security/harden-runner"})
        rep_selected_acts = {
            self._gh_action_identity(ordered[pick_idx]) for _, ordered, pick_idx in rep_cases
        }
        self.assertEqual(rep_selected_acts, {"actions/checkout", "step-security/harden-runner"})

        # (b) Valid single-identity fixture: only actions/checkout appears in the SBOM.
        single_identity_arts = [
            _make_gh_art("actions/checkout", checkout_sha, "v7.0.1"),
            _make_gh_art("actions/checkout", checkout_sha, "v7.0.1"),
        ]
        distinct_single, single_cases = self._build_unsealed_sha_probe_cases(single_identity_arts)
        self.assertEqual(distinct_single, {"actions/checkout"})
        single_selected_acts = {
            self._gh_action_identity(ordered[pick_idx]) for _, ordered, pick_idx in single_cases
        }
        self.assertEqual(single_selected_acts, {"actions/checkout"})

        if os.name == "nt":
            return
        bash_bin = shutil.which("bash")
        self.assertIsNotNone(bash_bin)
        assert bash_bin is not None
        check_sh_path = REPO_ROOT / "scripts" / "check.sh"

        scenarios: tuple[tuple[str, str, list[dict[str, Any]], set[str]], ...] = (
            (
                "repeated_endpoints",
                (
                    "name: CI\n"
                    "on: [push]\n"
                    "jobs:\n"
                    "  check:\n"
                    "    runs-on: ubuntu-latest\n"
                    "    steps:\n"
                    f"      - uses: actions/checkout@{checkout_sha} # v7.0.1\n"
                    f"      - uses: step-security/harden-runner@{harden_sha} # v2.24.0\n"
                    f"      - uses: actions/checkout@{checkout_sha} # v7.0.1\n"
                ),
                repeated_endpoint_arts,
                {"actions/checkout", "step-security/harden-runner"},
            ),
            (
                "single_identity",
                (
                    "name: Single\n"
                    "on: [push]\n"
                    "jobs:\n"
                    "  check:\n"
                    "    runs-on: ubuntu-latest\n"
                    "    steps:\n"
                    f"      - uses: actions/checkout@{checkout_sha} # v7.0.1\n"
                    f"      - uses: actions/checkout@{checkout_sha} # v7.0.1\n"
                ),
                single_identity_arts,
                {"actions/checkout"},
            ),
        )

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for scenario_name, wf_yaml, arts, expected_tested_set in scenarios:
                with self.subTest(scenario=scenario_name):
                    sc_dir = root / scenario_name
                    wf_dir = sc_dir / ".github" / "workflows"
                    wf_dir.mkdir(parents=True)
                    (wf_dir / "ci.yml").write_text(wf_yaml, encoding="utf-8")

                    req_path = sc_dir / "requirements.txt"
                    req_path.write_text("ruff==0.17.6\n", encoding="utf-8")
                    py_cdx_path = sc_dir / "python-pins.cdx.json"
                    py_cdx_path.write_text(
                        json.dumps(
                            {
                                "components": [
                                    {
                                        "type": "library",
                                        "name": "ruff",
                                        "version": "0.17.6",
                                        "purl": "pkg:pypi/ruff@0.17.6",
                                    }
                                ]
                            }
                        ),
                        encoding="utf-8",
                    )
                    cdx_components = [
                        {
                            "type": "library",
                            "name": str(a["name"]),
                            "version": str(a["version"]),
                            "purl": str(a["purl"]),
                        }
                        for a in arts
                    ]
                    cdx_path = sc_dir / "sbom.cdx.json"
                    cdx_path.write_text(
                        json.dumps({"components": cdx_components}), encoding="utf-8"
                    )
                    syft_doc: dict[str, Any] = {"artifacts": arts}
                    syft_path = sc_dir / "sbom.syft.json"
                    syft_path.write_text(json.dumps(syft_doc), encoding="utf-8")
                    osv_path = sc_dir / "osv.json"
                    osv_path.write_text(
                        json.dumps(
                            {
                                "results": [
                                    {
                                        "source": {"type": "sbom", "path": str(cdx_path)},
                                        "packages": [
                                            {
                                                "package": {"purl": str(c["purl"])},
                                                "vulnerabilities": [],
                                            }
                                            for c in cdx_components
                                        ],
                                    },
                                    {
                                        "source": {"type": "lockfile", "path": str(req_path)},
                                        "packages": [
                                            {
                                                "package": {"name": "ruff", "version": "0.17.6"},
                                                "vulnerabilities": [],
                                            }
                                        ],
                                    },
                                ]
                            }
                        ),
                        encoding="utf-8",
                    )

                    # Confirm unmutated fixture passes Gate 13 verify_sbom_osv cleanly
                    p_base = subprocess.run(
                        [
                            bash_bin,
                            str(check_sh_path),
                            "--verify-sbom-osv",
                            str(cdx_path),
                            str(py_cdx_path),
                            str(osv_path),
                            str(req_path),
                            str(wf_dir),
                            str(syft_path),
                        ],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(
                        p_base.returncode,
                        0,
                        msg=f"{scenario_name} baseline failed:\n{p_base.stdout}\n{p_base.stderr}",
                    )

                    tested = self._assert_unsealed_sha_probes(
                        bash_bin=bash_bin,
                        check_sh_path=check_sh_path,
                        base_syft=syft_doc,
                        cdx_path=cdx_path,
                        py_cdx_path=py_cdx_path,
                        osv_path=osv_path,
                        req_path=req_path,
                        workflows_dir=wf_dir,
                        out_dir=sc_dir,
                        probe_prefix=scenario_name,
                    )
                    self.assertEqual(set(tested), expected_tested_set)


# SYNTHETIC mount table modelled on a WSL2 distro: ext4 root, DrvFs drive over 9p, a bind of that
# drive into a Linux path, and tmpfs on this host's resolved /tmp. It is a fixture, not a measurement of any real host.
SYNTHETIC_WSL_MOUNTINFO = "\n".join(
    (
        "22 1 8:32 / / rw,relatime shared:1 - ext4 /dev/sdc rw,discard,errors=remount-ro",
        "90 22 0:61 / /mnt/c rw,noatime shared:40 - 9p C:\\134 rw,aname=drvfs;path=C:\\;uid=1000",
        f"95 22 0:62 / {os.path.realpath('/tmp')} rw,nosuid,nodev shared:41 - tmpfs tmpfs rw",
        "97 22 0:61 /work /srv/bound rw,noatime shared:40 - 9p C:\\134 rw,aname=drvfs;path=C:\\",
    )
)
WSL_STORAGE = REPO_ROOT / "scripts" / "wsl_storage.py"
# The repo-role tests build their fixture repositories in the host temp directory, which the full
# table models as tmpfs on Linux; these tests use the same SYNTHETIC table without that row.
SYNTHETIC_WSL_NO_TMPFS = "\n".join(
    line for line in SYNTHETIC_WSL_MOUNTINFO.splitlines() if " - tmpfs " not in line
)


class TestOperationalStorage(unittest.TestCase):
    """Rule 1: effective hot storage for the parity hygiene CLI and the heavy-eval preflight."""

    def run_preflight(self, tmp: Path, *args: str, table: str = SYNTHETIC_WSL_MOUNTINFO):
        mountinfo = tmp / "mountinfo.synthetic"
        mountinfo.write_text(table + "\n", encoding="utf-8")
        cmd = [sys.executable, "-B", str(WSL_STORAGE), "--mountinfo", str(mountinfo), *args]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        report = json.loads(proc.stdout) if proc.stdout.strip() else {}
        return proc.returncode, report

    def test_roles_accept_native_and_refuse_direct_redirected_and_bound_drvfs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            redirect = tmp / "worktree-link"
            redirect.symlink_to("/mnt/c/agy-worktree")
            cases = [
                (("--hot", "/srv/agy"), 0, ["accepted"]),
                (("--hot", "/mnt/c/agy"), 1, ["refused"]),
                (("--hot", str(redirect)), 1, ["refused"]),
                (("--hot", "/srv/bound/agy"), 1, ["refused"]),
                (("--hot", "/srv/agy", "--cold", "/mnt/c/backups"), 0, ["accepted"] * 2),
                (
                    ("--cold", "/mnt/c/backups", "--hot", "/mnt/c/backups"),
                    1,
                    ["refused", "accepted"],
                ),
                (
                    ("--cold", "/srv/backups", "--hot", "/srv/backups/live"),
                    1,
                    ["refused", "accepted"],
                ),
                (("--scratch", "/tmp/se-tier3"), 0, ["accepted"]),
                (("--hot", "/tmp/se-tier3"), 1, ["refused"]),
            ]
            for args, code, verdicts in cases:
                with self.subTest(args=args):
                    rc, report = self.run_preflight(tmp, *args)
                    self.assertEqual(rc, code, report)
                    self.assertTrue(report["replayed"])
                    self.assertEqual(
                        sorted(r["verdict"] for r in report["paths"]), sorted(verdicts)
                    )
            rc, report = self.run_preflight(tmp, "--hot", str(redirect))
            (row,) = report["paths"]
            self.assertTrue(row["redirected"])
            self.assertEqual((row["effective"], row["fstype"]), ("/mnt/c/agy-worktree", "9p"))

    def test_repo_role_covers_worktree_git_dir_and_common_dir(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td).resolve()
            common, worktree = tmp / "primary" / ".git", tmp / "worktree"
            gitdir = common / "worktrees" / "worktree"
            gitdir.mkdir(parents=True)
            (gitdir / "commondir").write_text("../..\n", encoding="utf-8")
            worktree.mkdir()
            (worktree / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
            rc, report = self.run_preflight(
                tmp, "--repo", str(worktree), table=SYNTHETIC_WSL_NO_TMPFS
            )
            self.assertEqual(rc, 0, report)
            self.assertEqual(
                [r["effective"] for r in report["paths"]], [str(worktree), str(gitdir), str(common)]
            )
            # The worktree Git dir lives under the common dir, so both refuse.
            drvfs_common = f"99 22 0:61 / {common} rw - 9p C:\\134 rw,aname=drvfs"
            rc, report = self.run_preflight(
                tmp, "--repo", str(worktree), table=SYNTHETIC_WSL_NO_TMPFS + "\n" + drvfs_common
            )
            self.assertEqual(rc, 1, report)
            self.assertEqual(
                [r["verdict"] for r in report["paths"]], ["accepted", "refused", "refused"]
            )

    def test_unknown_evidence_and_usage_are_not_success(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            rc, report = self.run_preflight(tmp, "--hot", "/srv/agy", table="not a mount table")
            self.assertEqual((rc, report["status"]), (3, "unknown"))
            no_root = "90 22 0:61 / /mnt/c rw - 9p C:\\134 rw,aname=drvfs"
            rc, report = self.run_preflight(tmp, "--hot", "/srv/agy", table=no_root)
            self.assertEqual((rc, report["status"]), (3, "unknown"))
            proc = subprocess.run(
                [sys.executable, "-B", str(WSL_STORAGE)], capture_output=True, text=True
            )
            self.assertEqual(proc.returncode, 2)

    def test_live_route_on_this_host(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-B", str(WSL_STORAGE), "--repo", str(REPO_ROOT)],
            capture_output=True,
            text=True,
        )
        report = json.loads(proc.stdout)
        self.assertFalse(report["replayed"])
        if sys.platform.startswith("linux"):
            # Physical reading of this Linux host: the checkout must be accepted hot storage.
            self.assertEqual((proc.returncode, report["status"]), (0, "ok"), report)
            self.assertGreaterEqual(len(report["paths"]), 2)
        else:
            self.assertEqual((proc.returncode, report["applicable"]), (0, False))

    def test_strict_hygiene_cli_fails_on_refused_repo_storage(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td).resolve()
            (tmp / "repo" / "scripts").mkdir(parents=True)
            (tmp / "repo" / ".git").mkdir()
            (tmp / "home").mkdir()
            shutil.copy2(
                REPO_ROOT / "scripts" / "audit_ecosystem_hygiene.py", tmp / "repo" / "scripts"
            )
            src = WSL_STORAGE.read_text(encoding="utf-8")
            live = 'LIVE_MOUNTINFO = Path("/proc/self/mountinfo")'
            self.assertIn(live, src)
            for label, extra, code in (
                ("ext4", "", 0),
                ("drvfs", f"\n99 22 0:61 / {tmp / 'repo'} rw - 9p C:\\134 rw,aname=drvfs", 1),
            ):
                with self.subTest(table=label):
                    table = tmp / f"{label}.synthetic"
                    table.write_text(SYNTHETIC_WSL_NO_TMPFS + extra + "\n", encoding="utf-8")
                    patched = src.replace(live, f"LIVE_MOUNTINFO = Path({str(table)!r})")
                    (tmp / "repo" / "scripts" / "wsl_storage.py").write_text(patched, "utf-8")
                    proc = subprocess.run(
                        [
                            sys.executable,
                            "-B",
                            str(tmp / "repo" / "scripts" / "audit_ecosystem_hygiene.py"),
                            "--home",
                            str(tmp / "home"),
                            "--json",
                            "--strict",
                        ],
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc.returncode, code, proc.stderr)
                    report = json.loads(proc.stdout)
                    codes = {f["code"] for f in report["findings"]}
                    self.assertEqual("WSL_HOT_STORAGE_REFUSED" in codes, code == 1)
                    self.assertEqual(
                        report["operational_storage"]["status"], ("ok", "refused")[code]
                    )


CI_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "sota-convergence-gates.yml"
PIN_A, PIN_B = "a" * 40, "b" * 40


def _ci_step_run(name_fragment: str) -> str:
    text = CI_WORKFLOW.read_text(encoding="utf-8")
    block = text.split(name_fragment, 1)[1].split("\n      - name:", 1)[0]
    run = block.split("run: |\n", 1)[1]
    return "\n".join(line[10:] for line in run.splitlines())


class TestUpstreamLifecycle(unittest.TestCase):
    """Rule 4: recurring executable controls for the online Actions gate and pin lifecycle."""

    def test_online_zizmor_token_gate_executes_fail_closed(self) -> None:
        script = _ci_step_run("Check pinned Actions against their official upstreams")
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            log = tmp / "uvx.log"
            fake = tmp / "bin" / "uvx"
            fake.parent.mkdir()
            fake.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\nexit "${{FAKE_RC:-0}}"\n', "utf-8")
            fake.chmod(0o755)
            for token, fake_rc, expected in (
                ("", "0", 1),
                ("fixture-token", "0", 0),
                ("fixture-token", "101", 101),
            ):
                with self.subTest(token=bool(token), fake_rc=fake_rc):
                    log.unlink(missing_ok=True)
                    env = {
                        "PATH": f"{fake.parent}:/usr/bin:/bin",
                        "GH_TOKEN": token,
                        "FAKE_RC": fake_rc,
                    }
                    proc = subprocess.run(
                        ["/bin/bash", "-c", script],
                        env=env,
                        capture_output=True,
                        text=True,
                        cwd=REPO_ROOT,
                    )
                    self.assertEqual(proc.returncode, expected, proc.stderr)
                    if not token:
                        self.assertIn("Online Actions provenance unknown", proc.stderr)
                        self.assertFalse(log.exists())
                    else:
                        self.assertIn(
                            "zizmor==1.33.1 --strict-collection .github/workflows/", log.read_text()
                        )
                        self.assertNotIn("--offline", log.read_text())

    def run_lifecycle(
        self, tmp: Path, routes: dict, workflow: str | None = None, port: int | None = None
    ):
        import http.server
        import threading

        seen: list[tuple[str, str | None]] = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                seen.append((self.path, self.headers.get("Authorization")))
                status, body = routes.get(self.path, (404, {"message": "Not Found"}))
                data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, format: str, *args: Any) -> None:
                pass

        wf = tmp / "workflows"
        wf.mkdir(exist_ok=True)
        if workflow is not None:
            (wf / "ci.yml").write_text(workflow, encoding="utf-8")
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{port or server.server_address[1]}"
        try:
            proc = subprocess.run(
                [
                    "bash",
                    str(REPO_ROOT / "scripts" / "check.sh"),
                    "--verify-upstream-lifecycle",
                    str(wf),
                    f"{base}/gh",
                    f"{base}/pypi",
                ],
                capture_output=True,
                text=True,
                timeout=120,
                env={**os.environ, "GH_TOKEN": "fixture-token"},
            )
        finally:
            server.shutdown()
            server.server_close()
        return proc, seen

    @staticmethod
    def good_routes() -> dict:
        repo = {"archived": False, "disabled": False, "default_branch": "main"}
        files = [
            {"packagetype": "bdist_wheel", "yanked": False},
            {"packagetype": "sdist", "yanked": False},
        ]
        return {
            "/gh/repos/good/action": (200, {"full_name": "good/action", **repo}),
            "/gh/repos/good/action/commits/v1.0.0": (200, {"sha": PIN_A}),
            "/gh/repos/org/.github": (200, {"full_name": "org/.github", **repo}),
            f"/gh/repos/org/.github/commits/{PIN_B}": (200, {"sha": PIN_B}),
            f"/gh/repos/org/.github/compare/main...{PIN_B}": (200, {"status": "behind"}),
            "/pypi/pypi/tool-a/1.0.0/json": (
                200,
                {"info": {"name": "tool_a", "version": "1.0.0", "yanked": False}, "urls": files},
            ),
        }

    WORKFLOW = (
        "jobs:\n  j:\n    steps:\n"
        f"      - uses: good/action@{PIN_A} # v1.0.0\n"
        "  k:\n"
        f"    uses: org/.github/.github/workflows/gate.yml@{PIN_B}\n"
        "  l:\n    steps:\n      - run: uvx --python 3.13 tool-a==1.0.0 check .\n"
    )

    def test_lifecycle_known_invalid_and_unknown_are_distinct_failures(self) -> None:
        def with_(**changes):
            routes = self.good_routes()
            for path, value in changes.items():
                routes[path.replace("~", "/")] = value
            return routes

        g = self.good_routes()
        repo, tool = g["/gh/repos/good/action"][1], g["/pypi/pypi/tool-a/1.0.0/json"][1]
        cases = {
            "maintained and available": (g, 0, "3 OK, 0 INVALID, 0 UNKNOWN"),
            "archived": (
                with_(**{"~gh~repos~good~action": (200, {**repo, "archived": True})}),
                1,
                "repository archived",
            ),
            "disabled": (
                with_(**{"~gh~repos~good~action": (200, {**repo, "disabled": True})}),
                1,
                "repository disabled",
            ),
            "repo removed": (
                with_(**{"~gh~repos~good~action": (404, {})}),
                1,
                "repository unavailable",
            ),
            "tag moved": (
                with_(**{"~gh~repos~good~action~commits~v1.0.0": (200, {"sha": "c" * 40})}),
                1,
                "not the pin",
            ),
            "tag removed": (
                with_(**{"~gh~repos~good~action~commits~v1.0.0": (404, {})}),
                1,
                "tag v1.0.0 missing",
            ),
            "commit absent": (
                with_(**{f"~gh~repos~org~.github~commits~{PIN_B}": (422, {})}),
                1,
                "pinned commit absent",
            ),
            "commit off branch": (
                with_(
                    **{
                        f"~gh~repos~org~.github~compare~main...{PIN_B}": (
                            200,
                            {"status": "diverged"},
                        )
                    }
                ),
                1,
                "not on it",
            ),
            "release removed": (
                with_(**{"~pypi~pypi~tool-a~1.0.0~json": (404, {})}),
                1,
                "release not on PyPI",
            ),
            "release yanked": (
                with_(
                    **{
                        "~pypi~pypi~tool-a~1.0.0~json": (
                            200,
                            {
                                **tool,
                                "info": {**tool["info"], "yanked": True, "yanked_reason": "broken"},
                            },
                        )
                    }
                ),
                1,
                "release yanked: broken",
            ),
            "files yanked": (
                with_(
                    **{
                        "~pypi~pypi~tool-a~1.0.0~json": (
                            200,
                            {**tool, "urls": [{"packagetype": "sdist", "yanked": True}]},
                        )
                    }
                ),
                1,
                "no unyanked wheel or sdist",
            ),
            "api error": (with_(**{"~gh~repos~good~action": (503, {})}), 3, "HTTP 503"),
            "renamed repo": (
                with_(**{"~gh~repos~good~action": (200, {**repo, "full_name": "other/action"})}),
                3,
                "inconsistent repository metadata",
            ),
            "malformed json": (
                with_(**{"~pypi~pypi~tool-a~1.0.0~json": (200, "{not json")}),
                3,
                "JSONDecodeError",
            ),
            "version mismatch": (
                with_(
                    **{
                        "~pypi~pypi~tool-a~1.0.0~json": (
                            200,
                            {**tool, "info": {**tool["info"], "version": "1.0.1"}},
                        )
                    }
                ),
                3,
                "inconsistent PyPI metadata",
            ),
            "invalid wins over unknown": (
                with_(
                    **{
                        "~gh~repos~good~action": (200, {**repo, "archived": True}),
                        "~pypi~pypi~tool-a~1.0.0~json": (500, {}),
                    }
                ),
                1,
                "1 OK, 1 INVALID, 1 UNKNOWN",
            ),
        }
        with tempfile.TemporaryDirectory() as td:
            for label, (routes, code, marker) in cases.items():
                with self.subTest(case=label):
                    proc, seen = self.run_lifecycle(Path(td), routes, self.WORKFLOW)
                    self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
                    self.assertIn(marker, proc.stdout)
                    self.assertIn("(2 pinned Actions, 1 exact uvx tools)", proc.stdout)
            proc, seen = self.run_lifecycle(Path(td), g, self.WORKFLOW)
            auth = {path.split("/")[1]: header for path, header in seen}
            self.assertEqual(auth, {"gh": "Bearer fixture-token", "pypi": None})

    def test_lifecycle_unreachable_or_empty_discovery_is_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with socket_closed_port() as port:
                proc, _ = self.run_lifecycle(tmp, {}, self.WORKFLOW, port=port)
            self.assertEqual(proc.returncode, 3, proc.stdout)
            self.assertIn("0 OK, 0 INVALID, 3 UNKNOWN", proc.stdout)
            (tmp / "empty").mkdir()
            proc, _ = self.run_lifecycle(tmp / "empty", {}, "jobs: {}\n")
            self.assertEqual(proc.returncode, 3, proc.stdout)
            self.assertIn("no pinned Actions or uvx tools discovered", proc.stdout)

    def test_lifecycle_discovers_the_real_ci_pins(self) -> None:
        with socket_closed_port() as port:
            proc = subprocess.run(
                [
                    "bash",
                    str(REPO_ROOT / "scripts" / "check.sh"),
                    "--verify-upstream-lifecycle",
                    str(REPO_ROOT / ".github" / "workflows"),
                    f"http://127.0.0.1:{port}",
                    f"http://127.0.0.1:{port}",
                ],
                capture_output=True,
                text=True,
                timeout=120,
            )
        self.assertEqual(proc.returncode, 3)
        self.assertIn("(6 pinned Actions, 6 exact uvx tools)", proc.stdout)
        tools = sorted(
            line.split()[2]
            for line in proc.stdout.splitlines()
            if line.startswith("[UNKNOWN] uvx ")
        )
        self.assertEqual(
            tools,
            [
                "ast-grep-cli==0.51.3:",
                "ruff==0.17.7:",
                "skillevaluator==1.4.0:",
                "ty==1.4.0:",
                "zensical==0.1.6:",
                "zizmor==1.33.1:",
            ],
        )


class TestHostedSkillWorkflow(unittest.TestCase):
    """Executable regression tests for the hosted skill dataset and inventory step in CI."""

    STEP_NAME = "Evaluate the governed skill inventory and validate evaluation datasets"
    EXPECTED_SKILLSPECTOR_WHEEL = (
        "https://github.com/NVIDIA/SkillSpector/releases/download/v2.13.7/"
        "skillspector-2.13.7-py3-none-any.whl"
        "#sha256=e2356aa11f0d484f789543f25da6208fe2408641c8b16e7b59bc6600c5c39ffb"
    )
    EXPECTED_LLAMA_URL = (
        "https://github.com/ggml-org/llama.cpp/releases/download/b13019/"
        "llama-b13019-bin-ubuntu-x64.tar.gz"
    )
    EXPECTED_MODEL_URL = (
        "https://huggingface.co/ggml-org/models/resolve/"
        "499bc8821c6b12b4e53c5bffcb21ec206f212d81/bert-bge-small/ggml-model-f16.gguf"
    )
    EXPECTED_LLAMA_SHA256 = "f9f088c9ec75e5a6efbd601edaabba8007d047ceba416d02200c9d02c5812c16"
    EXPECTED_MODEL_SHA256 = "f0b2fef971e8366438bfd2d9aefea1b0115919389448806d290237f638bae999"

    ALLOWED_TOP_KEYS = frozenset(
        {"name", "run-name", "on", "permissions", "concurrency", "defaults", "jobs"}
    )
    ALLOWED_JOB_KEYS = frozenset(
        {"name", "runs-on", "timeout-minutes", "permissions", "defaults", "steps"}
    )
    ALLOWED_STEP_KEYS = frozenset(
        {"name", "id", "run", "shell", "working-directory", "timeout-minutes"}
    )
    ALLOWED_PR_FILTER_KEYS = frozenset(
        {"branches", "branches-ignore", "paths", "paths-ignore", "types"}
    )
    WORKFLOW_REL_PATH = ".github/workflows/sota-convergence-gates.yml"
    VERIFY_JOB_NAME = "18-Gate Manifest, Unit Tests, Static & Security Checks"
    ORDINARY_PR_BASE_BRANCH = "main"
    ORDINARY_PR_ACTIVITY_TYPES = frozenset({"opened", "synchronize", "reopened"})
    YAML_CORE_NULL_SPELLINGS = frozenset({"", "null", "Null", "NULL", "~"})
    _ARCHIVE_IGNORED_PARTS = frozenset({"__pycache__", ".git"})
    _ARCHIVE_IGNORED_SUFFIXES = (".pyc", ".pyo", ".swp", ".tmp", ".bak", ".orig")
    # Recorded hosted PR execution (run 47676206163 / job 146166516732: 335s job, 135s
    # unittest, 163s skill gate; run 47684510478 / job 146192913729: 325s job, 163s skill
    # gate). docs/github-sota-workflows.md:33 requires explicit per-job timeout-minutes <= 15;
    # checked-in workflow sets 15m job budget with no shorter step override. The local stubbed
    # runner uses a separate 30s subprocess limit.
    MIN_VERIFY_JOB_TIMEOUT_MINUTES = 10.0
    MAX_VERIFY_JOB_TIMEOUT_MINUTES = 15.0
    MIN_SKILL_STEP_TIMEOUT_MINUTES = 5

    @staticmethod
    def _parse_check_sh_skill_dirs(repo_root: Path = REPO_ROOT) -> tuple[str, ...]:
        """Parse the maintained SKILL_DIRS array directly from scripts/check.sh."""
        check_sh = repo_root / "scripts" / "check.sh"
        text = check_sh.read_text(encoding="utf-8")
        match = re.search(r"(?ms)^SKILL_DIRS=\((.*?)\n\)", text)
        if match is None:
            raise ValueError(f"{check_sh}: missing SKILL_DIRS=(...) declaration")
        entries: list[str] = []
        for raw in shlex.split(match.group(1), comments=True):
            norm = Path(raw.rstrip("/")).as_posix()
            if not norm or norm.startswith("/") or ".." in Path(norm).parts:
                raise ValueError(f"{check_sh}: invalid SKILL_DIRS entry {raw!r}")
            if norm in entries:
                raise ValueError(f"{check_sh}: duplicate SKILL_DIRS entry {norm!r}")
            entries.append(norm)
        if not entries:
            raise ValueError(f"{check_sh}: empty SKILL_DIRS declaration")
        return tuple(entries)

    @staticmethod
    def _parse_evaluate_skills_support_paths(repo_root: Path = REPO_ROOT) -> tuple[str, ...]:
        """Extract repository support paths referenced by scripts/evaluate_skills.py (ADR, BASELINE)."""
        eval_py = repo_root / "scripts" / "evaluate_skills.py"
        text = eval_py.read_text(encoding="utf-8")
        paths: list[str] = []
        for const_name in ("ADR", "BASELINE"):
            match = re.search(rf'(?m)^{const_name}\s*=\s*ROOT\s*/\s*["\']([^"\']+)["\']\s*$', text)
            if match is None:
                raise ValueError(f"{eval_py}: missing {const_name} = ROOT / '...' declaration")
            rel = Path(match.group(1)).as_posix()
            if rel.startswith("/") or ".." in Path(rel).parts:
                raise ValueError(f"{eval_py}: invalid {const_name} path {rel!r}")
            paths.append(rel)
        return tuple(paths)

    @classmethod
    def _required_skill_gate_paths(cls, repo_root: Path = REPO_ROOT) -> tuple[str, ...]:
        """Derive all tracked skill files and gate supporting inputs from the maintained revision.

        Uses `git ls-files -z` whenever repository git metadata is readable so untracked scratch
        files are never included, with a deterministic clean source-archive walk fallback when
        `.git` is absent or inaccessible (e.g. clean `git archive` tarballs or sandboxed worktrees).
        """
        skill_dirs = cls._parse_check_sh_skill_dirs(repo_root)
        support_files = (
            cls.WORKFLOW_REL_PATH,
            "scripts/check.sh",
            "scripts/evaluate_skills.py",
            *cls._parse_evaluate_skills_support_paths(repo_root),
            "tests/test_manifest_v2.py",
        )
        targets = (*skill_dirs, *support_files)
        discovered: set[str] = set()
        used_git = False
        if (repo_root / ".git").exists():
            git_bin = shutil.which("git")
            if git_bin is not None:
                proc = subprocess.run(
                    [git_bin, "-C", str(repo_root), "ls-files", "-z", "--", *targets],
                    capture_output=True,
                    timeout=10,
                )
                if proc.returncode == 0 and proc.stdout:
                    used_git = True
                    for raw_path in proc.stdout.decode("utf-8").split("\0"):
                        if not raw_path:
                            continue
                        rel = Path(raw_path).as_posix()
                        if (repo_root / rel).is_file():
                            discovered.add(rel)

        if not used_git:
            for rel_dir in skill_dirs:
                dir_path = repo_root / rel_dir
                if not dir_path.is_dir():
                    raise ValueError(f"maintained skill directory missing: {rel_dir!r}")
                for item in sorted(dir_path.rglob("*")):
                    if not item.is_file() or item.is_symlink():
                        continue
                    rel = item.relative_to(repo_root).as_posix()
                    parts = Path(rel).parts
                    if any(p in cls._ARCHIVE_IGNORED_PARTS for p in parts):
                        continue
                    if item.name == ".DS_Store" or item.name.endswith(
                        cls._ARCHIVE_IGNORED_SUFFIXES
                    ):
                        continue
                    discovered.add(rel)
            for rel_file in support_files:
                file_path = repo_root / rel_file
                if not file_path.is_file() or file_path.is_symlink():
                    raise ValueError(f"maintained skill-gate support file missing: {rel_file!r}")
                discovered.add(Path(rel_file).as_posix())

        for rel_dir in skill_dirs:
            for req in (f"{rel_dir}/SKILL.md", f"{rel_dir}/evals/evals.json"):
                if req not in discovered:
                    raise ValueError(
                        f"maintained skill directory {rel_dir!r} missing required tracked input {req!r}"
                    )
        for rel_file in support_files:
            if rel_file not in discovered:
                raise ValueError(f"missing required tracked skill-gate support input {rel_file!r}")

        return tuple(sorted(discovered))

    @staticmethod
    def _parse_yaml_scalar(raw: str, *, context: str) -> str:
        """Parse an unquoted, single-quoted, or double-quoted YAML scalar fail-closed."""
        s = raw.strip()
        if not s:
            return ""
        if s[0] in {"{", "[", "&", "*", "!", "?", "%", "@", "`"}:
            raise ValueError(f"{context}: unsupported YAML syntax {s!r}")
        if s[0] == '"':
            i = 1
            escaped = False
            while i < len(s):
                ch = s[i]
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    break
                i += 1
            if i >= len(s) or s[i] != '"':
                raise ValueError(f"{context}: unterminated double-quoted scalar {s!r}")
            tail = s[i + 1 :].strip()
            if tail and not tail.startswith("#"):
                raise ValueError(f"{context}: trailing tokens after quoted scalar {s!r}")
            try:
                parsed = json.loads(s[: i + 1])
            except ValueError as exc:
                raise ValueError(f"{context}: invalid double-quoted scalar {s!r}: {exc}") from None
            if not isinstance(parsed, str):
                raise ValueError(f"{context}: expected string scalar, got {parsed!r}")
            return parsed
        if s[0] == "'":
            i = 1
            chars: list[str] = []
            closed = False
            while i < len(s):
                if s[i] == "'":
                    if i + 1 < len(s) and s[i + 1] == "'":
                        chars.append("'")
                        i += 2
                        continue
                    closed = True
                    i += 1
                    break
                chars.append(s[i])
                i += 1
            if not closed:
                raise ValueError(f"{context}: unterminated single-quoted scalar {s!r}")
            tail = s[i:].strip()
            if tail and not tail.startswith("#"):
                raise ValueError(f"{context}: trailing tokens after quoted scalar {s!r}")
            return "".join(chars)
        # Unquoted scalar: strip trailing comment only when preceded by whitespace.
        out = re.split(r"\s+#", s, maxsplit=1)[0].strip()
        if out.startswith(("|", ">")) or out in {"|", "|-", "|+", ">", ">-", ">+"}:
            raise ValueError(f"{context}: unexpected block scalar indicator {out!r}")
        return out

    @classmethod
    def _split_yaml_mapping_line(cls, text: str, *, context: str) -> tuple[str, str]:
        """Split a YAML `key: value` line with support for quoted keys; reject complex/merge keys."""
        s = text.strip()
        if not s or s.startswith(("?", "-", "&", "*", "!")):
            raise ValueError(f"{context}: unsupported YAML mapping entry {s!r}")
        if s[0] == '"':
            i = 1
            escaped = False
            while i < len(s):
                if escaped:
                    escaped = False
                elif s[i] == "\\":
                    escaped = True
                elif s[i] == '"':
                    break
                i += 1
            if i >= len(s) or s[i] != '"':
                raise ValueError(f"{context}: unterminated double-quoted key {s!r}")
            raw_key = s[: i + 1]
            rest = s[i + 1 :].lstrip(" \t")
            if not rest.startswith(":"):
                raise ValueError(f"{context}: missing ':' after key {raw_key!r}")
            after = rest[1:]
            if after and after[0] not in {" ", "\t"}:
                raise ValueError(f"{context}: malformed ':' separator after key {raw_key!r}")
            key = cls._parse_yaml_scalar(raw_key, context=context)
            val = after.strip()
        elif s[0] == "'":
            i = 1
            closed = False
            while i < len(s):
                if s[i] == "'":
                    if i + 1 < len(s) and s[i + 1] == "'":
                        i += 2
                        continue
                    closed = True
                    i += 1
                    break
                i += 1
            if not closed:
                raise ValueError(f"{context}: unterminated single-quoted key {s!r}")
            raw_key = s[:i]
            rest = s[i:].lstrip(" \t")
            if not rest.startswith(":"):
                raise ValueError(f"{context}: missing ':' after key {raw_key!r}")
            after = rest[1:]
            if after and after[0] not in {" ", "\t"}:
                raise ValueError(f"{context}: malformed ':' separator after key {raw_key!r}")
            key = cls._parse_yaml_scalar(raw_key, context=context)
            val = after.strip()
        else:
            colon = re.search(r":(?=\s|$)", s)
            if colon is None:
                raise ValueError(f"{context}: expected 'key: value' mapping entry, got {s!r}")
            raw_key = s[: colon.start()].strip()
            if raw_key == "<<":
                raise ValueError(f"{context}: YAML merge key '<<' is not supported")
            key = cls._parse_yaml_scalar(raw_key, context=context)
            val = s[colon.end() :].strip()
        if not key:
            raise ValueError(f"{context}: empty YAML key in {s!r}")
        return key, val

    @classmethod
    def _parse_block_mapping(
        cls,
        lines: list[str],
        *,
        expected_indent: int,
        context: str,
    ) -> dict[str, tuple[str, list[str]]]:
        """Parse all sibling keys at expected_indent, preserving child blocks and rejecting duplicates."""
        mapping: dict[str, tuple[str, list[str]]] = {}
        i = 0
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                i += 1
                continue
            indent = len(line) - len(line.lstrip(" "))
            if indent < expected_indent:
                raise ValueError(
                    f"{context}: unexpected dedent ({indent} < {expected_indent}) at {line!r}"
                )
            if indent > expected_indent:
                raise ValueError(
                    f"{context}: unexpected extra indent ({indent} > {expected_indent}) at {line!r}"
                )
            key, val = cls._split_yaml_mapping_line(stripped, context=context)
            if key in mapping:
                raise ValueError(f"{context}: duplicate YAML key {key!r}")
            val_no_comment = (
                re.split(r"\s+#", val, maxsplit=1)[0].strip()
                if val and val[0] not in {'"', "'"}
                else val
            )
            is_block_scalar = bool(re.fullmatch(r"[|>][+-]?[1-9]?", val_no_comment))
            children: list[str] = []
            block_scalar_indent: int | None = None
            i += 1
            while i < len(lines):
                nxt = lines[i]
                nxt_stripped = nxt.strip()
                if is_block_scalar:
                    if not nxt_stripped:
                        children.append(nxt)
                        i += 1
                        continue
                    nxt_indent = len(nxt) - len(nxt.lstrip(" "))
                    if block_scalar_indent is None:
                        if nxt_indent > expected_indent:
                            block_scalar_indent = nxt_indent
                            children.append(nxt)
                            i += 1
                            continue
                        break
                    if nxt_indent >= block_scalar_indent:
                        children.append(nxt)
                        i += 1
                        continue
                    break
                if not nxt_stripped or nxt_stripped.startswith("#"):
                    # YAML 1.2.2 §6.6: blank lines and comments (including column-zero comments)
                    # do not terminate a block mapping when an indented child follows.
                    look = i + 1
                    while look < len(lines):
                        cand = lines[look].strip()
                        if cand and not cand.startswith("#"):
                            break
                        look += 1
                    if look >= len(lines):
                        break
                    look_line = lines[look]
                    look_indent = len(look_line) - len(look_line.lstrip(" "))
                    look_stripped = look_line.strip()
                    continues_child = look_indent > expected_indent or (
                        not val_no_comment
                        and look_indent == expected_indent
                        and (look_stripped == "-" or look_stripped.startswith("- "))
                    )
                    if continues_child:
                        children.extend(lines[i:look])
                        i = look
                        continue
                    break
                nxt_indent = len(nxt) - len(nxt.lstrip(" "))
                if nxt_indent > expected_indent:
                    children.append(nxt)
                    i += 1
                    continue
                # YAML allows sequence items (`- ...`) at the same indent as their parent mapping key.
                if (
                    not is_block_scalar
                    and not val_no_comment
                    and nxt_indent == expected_indent
                    and (nxt_stripped == "-" or nxt_stripped.startswith("- "))
                ):
                    children.append(nxt)
                    i += 1
                    continue
                break
            mapping[key] = (val, children)
        return mapping

    @classmethod
    def _parse_yaml_string_list(
        cls,
        raw_val: str,
        child_lines: list[str],
        *,
        context: str,
    ) -> list[str]:
        """Parse a YAML flow sequence (`[a, b]`) or block sequence (`- a`) of scalar strings."""
        val_s = raw_val.strip()
        if val_s.startswith("["):
            if any(ln.strip() and not ln.lstrip().startswith("#") for ln in child_lines):
                raise ValueError(f"{context}: unexpected nested lines after flow sequence")
            items: list[str] = []
            buf: list[str] = []
            in_quote: str | None = None
            escaped = False
            closed_idx: int | None = None
            idx = 1
            while idx < len(val_s):
                ch = val_s[idx]
                if in_quote == '"':
                    buf.append(ch)
                    if escaped:
                        escaped = False
                    elif ch == "\\":
                        escaped = True
                    elif ch == '"':
                        in_quote = None
                elif in_quote == "'":
                    buf.append(ch)
                    if ch == "'":
                        if idx + 1 < len(val_s) and val_s[idx + 1] == "'":
                            buf.append("'")
                            idx += 2
                            continue
                        in_quote = None
                else:
                    if ch in {'"', "'"}:
                        in_quote = ch
                        buf.append(ch)
                    elif ch in {"[", "{", "}"}:
                        raise ValueError(
                            f"{context}: nested flow collection not allowed in {raw_val!r}"
                        )
                    elif ch == ",":
                        token = "".join(buf).strip()
                        if not token:
                            raise ValueError(
                                f"{context}: empty element in flow sequence {raw_val!r}"
                            )
                        items.append(cls._parse_yaml_scalar(token, context=context))
                        buf = []
                    elif ch == "]":
                        token = "".join(buf).strip()
                        if token:
                            items.append(cls._parse_yaml_scalar(token, context=context))
                        closed_idx = idx
                        break
                    else:
                        buf.append(ch)
                idx += 1
            if closed_idx is None:
                raise ValueError(f"{context}: unterminated flow sequence {raw_val!r}")
            tail = val_s[closed_idx + 1 :].strip()
            if tail and not tail.startswith("#"):
                raise ValueError(f"{context}: trailing tokens after flow sequence {raw_val!r}")
            return items

        val_clean = re.split(r"\s+#", val_s, maxsplit=1)[0].strip() if val_s else ""
        if val_clean:
            raise ValueError(f"{context}: expected YAML sequence, got {raw_val!r}")
        non_empty = [ln for ln in child_lines if ln.strip() and not ln.lstrip().startswith("#")]
        if not non_empty:
            return []
        dash_indent = len(non_empty[0]) - len(non_empty[0].lstrip(" "))
        items = []
        for ln in non_empty:
            indent = len(ln) - len(ln.lstrip(" "))
            if indent != dash_indent or not ln[dash_indent:].startswith("- "):
                raise ValueError(f"{context}: expected block sequence item '- ', got {ln!r}")
            item_raw = ln[dash_indent + 2 :].strip()
            if not item_raw:
                raise ValueError(f"{context}: empty block sequence item at {ln!r}")
            items.append(cls._parse_yaml_scalar(item_raw, context=context))
        return items

    @staticmethod
    def _gh_glob_match(
        pattern: str, value: str, *, context: str = "workflow.on.pull_request"
    ) -> bool:
        """Match a supported GitHub Actions filter glob (`*`, `**`, `**/`) fail-closed.

        GitHub Actions defines `?` and `+` as repetition of the preceding character (e.g.,
        `*.jsx?` matches both `page.js` and `page.jsx`), plus `[...]` character classes, `{...}`
        expansions, and `\\` escapes. Those unsupported filter operators are narrowly rejected
        rather than approximated.
        """
        if any(ch in pattern for ch in ("?", "+", "[", "]", "{", "}", "\\", "!")):
            raise ValueError(
                f"{context}: unsupported glob metacharacter in filter pattern {pattern!r}"
            )
        regex_parts: list[str] = ["^"]
        i = 0
        n = len(pattern)
        while i < n:
            ch = pattern[i]
            if ch == "*":
                if i + 1 < n and pattern[i + 1] == "*":
                    if i + 2 < n and pattern[i + 2] == "/":
                        regex_parts.append("(?:.*/)?")
                        i += 3
                        continue
                    regex_parts.append(".*")
                    i += 2
                    continue
                regex_parts.append("[^/]*")
            else:
                regex_parts.append(re.escape(ch))
            i += 1
        regex_parts.append("$")
        return re.fullmatch("".join(regex_parts), value) is not None

    @classmethod
    def _gh_filter_matches(
        cls,
        patterns: list[str],
        value: str,
        *,
        context: str = "workflow.on.pull_request",
    ) -> bool:
        """Evaluate ordered GitHub Actions include and `!` negation patterns."""
        matched = False
        for pat in patterns:
            if pat.startswith("!"):
                if cls._gh_glob_match(pat[1:], value, context=context):
                    matched = False
            elif cls._gh_glob_match(pat, value, context=context):
                matched = True
        return matched

    @classmethod
    def _parse_workflow_pull_request_trigger(
        cls,
        on_val: str,
        on_children: list[str],
        *,
        required_paths: Sequence[str] | None = None,
    ) -> dict[str, Any]:
        """Parse workflow `on:` and verify ordinary `pull_request` coverage for main and skill-gate files."""
        gate_paths = (
            tuple(required_paths)
            if required_paths is not None
            else cls._required_skill_gate_paths(REPO_ROOT)
        )
        if not gate_paths:
            raise ValueError(
                "workflow.on.pull_request: required skill-gate path inventory is empty"
            )
        val_s = on_val.strip()
        if val_s.startswith("["):
            events = cls._parse_yaml_string_list(on_val, on_children, context="workflow.on")
            if "pull_request" not in events:
                raise ValueError(
                    f"workflow.on does not subscribe to ordinary 'pull_request' event: {events!r}"
                )
            return {
                "form": "flow_list",
                "events": events,
                "covers_ordinary_pr": True,
                "filters": {},
            }

        val_clean = (
            re.split(r"\s+#", val_s, maxsplit=1)[0].strip()
            if val_s and val_s[0] not in {'"', "'"}
            else val_s
        )
        if val_clean:
            if any(ln.strip() and not ln.lstrip().startswith("#") for ln in on_children):
                raise ValueError("workflow.on: unexpected nested lines after scalar trigger")
            event = cls._parse_yaml_scalar(on_val, context="workflow.on")
            if event != "pull_request":
                raise ValueError(
                    f"workflow.on does not subscribe to ordinary 'pull_request' event (got {event!r})"
                )
            return {
                "form": "scalar",
                "events": [event],
                "covers_ordinary_pr": True,
                "filters": {},
            }

        non_empty = [ln for ln in on_children if ln.strip() and not ln.lstrip().startswith("#")]
        if not non_empty:
            raise ValueError(
                "workflow.on is empty; must subscribe to ordinary 'pull_request' event"
            )
        first = non_empty[0]
        first_indent = len(first) - len(first.lstrip(" "))
        if first[first_indent:].startswith("- "):
            events = cls._parse_yaml_string_list("", on_children, context="workflow.on")
            if "pull_request" not in events:
                raise ValueError(
                    f"workflow.on does not subscribe to ordinary 'pull_request' event: {events!r}"
                )
            return {
                "form": "block_list",
                "events": events,
                "covers_ordinary_pr": True,
                "filters": {},
            }

        on_map = cls._parse_block_mapping(
            on_children, expected_indent=first_indent, context="workflow.on"
        )
        if "pull_request" not in on_map:
            raise ValueError(
                f"workflow.on does not subscribe to ordinary 'pull_request' event "
                f"(found {sorted(on_map)!r})"
            )
        pr_val, pr_children = on_map["pull_request"]
        pr_val_s = pr_val.strip()
        pr_val_clean = (
            re.split(r"\s+#", pr_val_s, maxsplit=1)[0].strip()
            if pr_val_s and pr_val_s[0] not in {'"', "'"}
            else pr_val_s
        )
        pr_non_empty = [ln for ln in pr_children if ln.strip() and not ln.lstrip().startswith("#")]
        is_unrestricted_pr_value = pr_val_clean in cls.YAML_CORE_NULL_SPELLINGS or bool(
            re.fullmatch(r"\{\s*\}", pr_val_clean)
        )
        if is_unrestricted_pr_value:
            if pr_val_clean and pr_non_empty:
                raise ValueError(
                    "workflow.on.pull_request: unexpected nested lines after inline empty/null value"
                )
            if not pr_non_empty:
                return {
                    "form": "mapping",
                    "events": sorted(on_map),
                    "covers_ordinary_pr": True,
                    "filters": {},
                }
        else:
            raise ValueError(
                f"workflow.on.pull_request: inline/flow YAML form not allowed: {pr_val!r}"
            )

        pr_indent = len(pr_non_empty[0]) - len(pr_non_empty[0].lstrip(" "))
        pr_map = cls._parse_block_mapping(
            pr_children, expected_indent=pr_indent, context="workflow.on.pull_request"
        )
        unknown_pr = set(pr_map) - cls.ALLOWED_PR_FILTER_KEYS
        if unknown_pr:
            raise ValueError(
                f"workflow.on.pull_request: unrecognized filter key(s) {sorted(unknown_pr)!r}"
            )
        if "branches" in pr_map and "branches-ignore" in pr_map:
            raise ValueError(
                "workflow.on.pull_request: cannot combine 'branches' and 'branches-ignore'"
            )
        if "paths" in pr_map and "paths-ignore" in pr_map:
            raise ValueError("workflow.on.pull_request: cannot combine 'paths' and 'paths-ignore'")

        parsed_filters: dict[str, list[str]] = {}
        for fk, (f_val, f_children) in pr_map.items():
            parsed_filters[fk] = cls._parse_yaml_string_list(
                f_val, f_children, context=f"workflow.on.pull_request.{fk}"
            )

        if "types" in parsed_filters:
            missing_types = sorted(cls.ORDINARY_PR_ACTIVITY_TYPES - set(parsed_filters["types"]))
            if missing_types:
                raise ValueError(
                    f"workflow.on.pull_request.types omits ordinary PR activity type(s) "
                    f"{missing_types!r}: {parsed_filters['types']!r}"
                )

        if "branches" in parsed_filters:
            pats = parsed_filters["branches"]
            if not pats or not any(not p.startswith("!") for p in pats):
                raise ValueError(
                    f"workflow.on.pull_request.branches must include a positive pattern: {pats!r}"
                )
            if not cls._gh_filter_matches(
                pats, cls.ORDINARY_PR_BASE_BRANCH, context="workflow.on.pull_request.branches"
            ):
                raise ValueError(
                    f"workflow.on.pull_request.branches excludes base branch "
                    f"{cls.ORDINARY_PR_BASE_BRANCH!r}: {pats!r}"
                )
        if "branches-ignore" in parsed_filters:
            pats = parsed_filters["branches-ignore"]
            if pats and not any(not p.startswith("!") for p in pats):
                raise ValueError(
                    f"workflow.on.pull_request.branches-ignore must include a positive pattern: {pats!r}"
                )
            if pats and cls._gh_filter_matches(
                pats,
                cls.ORDINARY_PR_BASE_BRANCH,
                context="workflow.on.pull_request.branches-ignore",
            ):
                raise ValueError(
                    f"workflow.on.pull_request.branches-ignore ignores base branch "
                    f"{cls.ORDINARY_PR_BASE_BRANCH!r}: {pats!r}"
                )

        if "paths" in parsed_filters:
            pats = parsed_filters["paths"]
            if not pats or not any(not p.startswith("!") for p in pats):
                raise ValueError(
                    f"workflow.on.pull_request.paths must include a positive pattern: {pats!r}"
                )
            uncovered = [
                p
                for p in gate_paths
                if not cls._gh_filter_matches(pats, p, context="workflow.on.pull_request.paths")
            ]
            if uncovered:
                raise ValueError(
                    f"workflow.on.pull_request.paths excludes required skill-gate path(s) "
                    f"{uncovered!r}: {pats!r}"
                )
        if "paths-ignore" in parsed_filters:
            pats = parsed_filters["paths-ignore"]
            if pats and not any(not p.startswith("!") for p in pats):
                raise ValueError(
                    f"workflow.on.pull_request.paths-ignore must include a positive pattern: {pats!r}"
                )
            ignored = [
                p
                for p in gate_paths
                if pats
                and cls._gh_filter_matches(pats, p, context="workflow.on.pull_request.paths-ignore")
            ]
            if ignored:
                raise ValueError(
                    f"workflow.on.pull_request.paths-ignore ignores required skill-gate path(s) "
                    f"{ignored!r}: {pats!r}"
                )

        return {
            "form": "mapping",
            "events": sorted(on_map),
            "covers_ordinary_pr": True,
            "filters": parsed_filters,
        }

    @classmethod
    def _parse_timeout_minutes(
        cls,
        raw_val: str,
        child_lines: list[str],
        *,
        context: str,
        integer_only: bool = False,
    ) -> int | float:
        """Parse an unquoted positive YAML timeout-minutes number; reject strings, expressions, and non-integer step minutes."""
        if any(ln.strip() and not ln.lstrip().startswith("#") for ln in child_lines):
            raise ValueError(f"{context}: expected scalar number, got nested block")
        s = raw_val.strip()
        if not s:
            raise ValueError(f"{context}: empty timeout-minutes value")
        if s[0] in {'"', "'"}:
            raise ValueError(
                f"{context}: expected unquoted YAML number, got quoted string {raw_val!r}"
            )
        token = re.split(r"\s+#", s, maxsplit=1)[0].strip()
        if integer_only:
            if not re.fullmatch(r"[0-9]+", token):
                raise ValueError(
                    f"{context}: expected positive YAML integer for steps.timeout-minutes, got {token!r}"
                )
            minutes_int = int(token)
            if minutes_int <= 0:
                raise ValueError(f"{context}: timeout-minutes must be > 0, got {minutes_int!r}")
            return minutes_int
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", token):
            raise ValueError(
                f"{context}: expected positive literal timeout-minutes number, got {token!r}"
            )
        minutes: int | float = int(token) if token.isdigit() else float(token)
        if minutes <= 0:
            raise ValueError(f"{context}: timeout-minutes must be > 0, got {minutes!r}")
        return minutes

    @staticmethod
    def _require_exact_pos_int(raw: Any, *, context: str) -> int:
        if type(raw) is not int or raw < 1:
            raise ValueError(f"{context}: expected positive integer, got {raw!r}")
        return raw

    @staticmethod
    def _require_sha40(raw: Any, *, context: str) -> str:
        if not isinstance(raw, str) or not re.fullmatch(r"[0-9a-f]{40}", raw):
            raise ValueError(f"{context}: expected 40-char lowercase hex SHA, got {raw!r}")
        return raw

    @staticmethod
    def _parse_iso_utc(raw: Any, *, context: str) -> datetime:
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError(f"{context}: missing ISO-8601 UTC timestamp")
        text = raw.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
        except ValueError as exc:
            raise ValueError(f"{context}: invalid ISO-8601 timestamp {raw!r}: {exc}") from None
        if dt.tzinfo is None:
            raise ValueError(f"{context}: timestamp must include timezone offset: {raw!r}")
        return dt

    @classmethod
    def _verify_hosted_pr_step_reachability(
        cls,
        run_record: dict[str, Any],
        *,
        expected_pr_number: int,
        expected_base_ref: str,
        expected_base_sha: str,
        expected_head_sha: str,
        expected_run_id: int,
        expected_run_attempt: int,
        expected_job_id: int,
        expected_preceding_workflow_steps: Sequence[str],
        expected_workflow_path: str | None = None,
        expected_job_name: str | None = None,
        expected_step_name: str | None = None,
    ) -> dict[str, Any]:
        """Verify an inert GitHub Actions PR run/job record against independently bound PR/run/job identity and ordered predecessor steps.

        Local unit tests deliberately do not execute or interpret preceding workflow shell steps.
        Runtime reachability through preceding steps (including detecting erased, renumbered,
        reordered, or failing predecessors and skipped targets) is enforced against the real
        GitHub Actions API schema while retaining legitimate post-job cleanup step numbering.
        """
        exp_pr = cls._require_exact_pos_int(expected_pr_number, context="expected_pr_number")
        exp_run_id = cls._require_exact_pos_int(expected_run_id, context="expected_run_id")
        exp_attempt = cls._require_exact_pos_int(
            expected_run_attempt, context="expected_run_attempt"
        )
        exp_job_id = cls._require_exact_pos_int(expected_job_id, context="expected_job_id")
        exp_base_sha = cls._require_sha40(expected_base_sha, context="expected_base_sha")
        exp_head_sha = cls._require_sha40(expected_head_sha, context="expected_head_sha")
        if not isinstance(expected_base_ref, str) or not expected_base_ref.strip():
            raise ValueError(
                f"expected_base_ref must be a non-empty string, got {expected_base_ref!r}"
            )
        wf_path = expected_workflow_path or cls.WORKFLOW_REL_PATH
        job_name = expected_job_name or cls.VERIFY_JOB_NAME
        step_name = expected_step_name or cls.STEP_NAME
        wf_expected = list(expected_preceding_workflow_steps)
        if not wf_expected or any(not isinstance(s, str) or not s.strip() for s in wf_expected):
            raise ValueError(
                "expected_preceding_workflow_steps must be a non-empty sequence of step names"
            )

        if not isinstance(run_record, dict):
            raise ValueError("hosted PR run record must be a mapping")
        run_id = cls._require_exact_pos_int(run_record.get("id"), context="run.id")
        if run_id != exp_run_id:
            raise ValueError(f"hosted run ID mismatch: expected {exp_run_id}, got {run_id}")
        run_attempt = cls._require_exact_pos_int(
            run_record.get("run_attempt"), context="run.run_attempt"
        )
        if run_attempt != exp_attempt:
            raise ValueError(
                f"hosted run_attempt mismatch: expected {exp_attempt}, got {run_attempt}"
            )
        run_head_sha = cls._require_sha40(run_record.get("head_sha"), context="run.head_sha")
        if run_head_sha != exp_head_sha:
            raise ValueError(
                f"hosted run head_sha mismatch: expected {exp_head_sha}, got {run_head_sha}"
            )
        if run_record.get("event") != "pull_request":
            raise ValueError(
                f"hosted reachability requires ordinary 'pull_request' event, got {run_record.get('event')!r}"
            )
        if run_record.get("path") != wf_path:
            raise ValueError(
                f"hosted reachability workflow path mismatch: expected {wf_path!r}, got {run_record.get('path')!r}"
            )
        if run_record.get("status") != "completed" or run_record.get("conclusion") != "success":
            raise ValueError(
                f"hosted PR run not completed/success: status={run_record.get('status')!r}, "
                f"conclusion={run_record.get('conclusion')!r}"
            )

        prs = run_record.get("pull_requests")
        if not isinstance(prs, list) or not prs:
            raise ValueError("hosted PR run record missing pull_requests list")
        matched_prs: list[dict[str, Any]] = []
        for idx, pr_entry in enumerate(prs):
            if not isinstance(pr_entry, dict):
                raise ValueError(f"run.pull_requests[{idx}] must be a mapping")
            pr_num = cls._require_exact_pos_int(
                pr_entry.get("number"), context=f"run.pull_requests[{idx}].number"
            )
            if pr_num == exp_pr:
                matched_prs.append(pr_entry)
        if len(matched_prs) != 1:
            raise ValueError(
                f"hosted PR run must bind exactly 1 PR #{exp_pr}, found {len(matched_prs)}"
            )
        pr_meta = matched_prs[0]
        pr_base = pr_meta.get("base")
        pr_head = pr_meta.get("head")
        if not isinstance(pr_base, dict) or not isinstance(pr_head, dict):
            raise ValueError("hosted PR association missing base/head mappings")
        if pr_base.get("ref") != expected_base_ref:
            raise ValueError(
                f"hosted PR base.ref mismatch: expected {expected_base_ref!r}, got {pr_base.get('ref')!r}"
            )
        pr_base_sha = cls._require_sha40(pr_base.get("sha"), context="pull_request.base.sha")
        if pr_base_sha != exp_base_sha:
            raise ValueError(
                f"hosted PR base.sha mismatch: expected {exp_base_sha}, got {pr_base_sha}"
            )
        pr_head_sha = cls._require_sha40(pr_head.get("sha"), context="pull_request.head.sha")
        if pr_head_sha != exp_head_sha:
            raise ValueError(
                f"hosted PR head.sha mismatch: expected {exp_head_sha}, got {pr_head_sha}"
            )

        jobs = run_record.get("jobs")
        if not isinstance(jobs, list) or not jobs:
            raise ValueError("hosted PR run record missing jobs list")
        for idx, j in enumerate(jobs):
            if not isinstance(j, dict):
                raise ValueError(f"run.jobs[{idx}] must be a mapping")
        matching_jobs = [j for j in jobs if j.get("name") == job_name]
        if len(matching_jobs) != 1:
            raise ValueError(
                f"hosted PR run must contain exactly 1 {job_name!r} job, found {len(matching_jobs)}"
            )
        job = matching_jobs[0]
        job_id = cls._require_exact_pos_int(job.get("id"), context="job.id")
        if job_id != exp_job_id:
            raise ValueError(f"target job id mismatch: expected {exp_job_id}, got {job_id}")
        job_run_id = cls._require_exact_pos_int(job.get("run_id"), context="job.run_id")
        if job_run_id != exp_run_id:
            raise ValueError(f"target job run_id mismatch: expected {exp_run_id}, got {job_run_id}")
        job_attempt = cls._require_exact_pos_int(job.get("run_attempt"), context="job.run_attempt")
        if job_attempt != exp_attempt:
            raise ValueError(
                f"target job run_attempt mismatch: expected {exp_attempt}, got {job_attempt}"
            )
        job_head_sha = cls._require_sha40(job.get("head_sha"), context="job.head_sha")
        if job_head_sha != exp_head_sha:
            raise ValueError(
                f"target job head_sha mismatch: expected {exp_head_sha}, got {job_head_sha}"
            )
        if job.get("status") != "completed" or job.get("conclusion") != "success":
            raise ValueError(
                f"target job {job_name!r} not completed/success: status={job.get('status')!r}, "
                f"conclusion={job.get('conclusion')!r}"
            )
        job_started = cls._parse_iso_utc(job.get("started_at"), context="job.started_at")
        job_completed = cls._parse_iso_utc(job.get("completed_at"), context="job.completed_at")
        if job_completed < job_started:
            raise ValueError("target job completed_at precedes started_at")

        steps = job.get("steps")
        if not isinstance(steps, list) or not steps:
            raise ValueError(f"target job {job_name!r} missing steps list")
        prev_num: int | None = None
        target_indices: list[int] = []
        for idx, step in enumerate(steps):
            if not isinstance(step, dict):
                raise ValueError(f"job.steps[{idx}] must be a mapping")
            num = cls._require_exact_pos_int(step.get("number"), context=f"job.steps[{idx}].number")
            sname = step.get("name")
            if not isinstance(sname, str) or not sname.strip():
                raise ValueError(f"job.steps[{idx}].name must be a non-empty string")
            if prev_num is not None and num <= prev_num:
                raise ValueError(
                    f"job.steps numbers must be strictly increasing: #{num} after #{prev_num}"
                )
            prev_num = num
            if sname == step_name:
                target_indices.append(idx)

        if len(target_indices) != 1:
            raise ValueError(
                f"target job must contain exactly 1 {step_name!r} step, found {len(target_indices)}"
            )
        target_idx = target_indices[0]
        target = steps[target_idx]
        target_num = target["number"]
        prefix = steps[: target_idx + 1]
        post_steps = steps[target_idx + 1 :]

        prefix_nums = [s["number"] for s in prefix]
        expected_prefix_nums = list(range(1, target_num + 1))
        if prefix_nums != expected_prefix_nums:
            raise ValueError(
                f"incomplete or non-contiguous step sequence before target #{target_num}: "
                f"got {prefix_nums!r}, expected 1..{target_num}"
            )
        if prefix[0]["name"] != "Set up job":
            raise ValueError(f"step #1 must be 'Set up job', got {prefix[0]['name']!r}")

        wf_cursor = 0
        seen_pre_hooks: set[str] = set()
        for prev_step in prefix[1:-1]:
            pname = prev_step["name"]
            if wf_cursor < len(wf_expected) and pname == wf_expected[wf_cursor]:
                wf_cursor += 1
                continue
            if (
                pname.startswith("Pre ")
                and pname[4:] in wf_expected[wf_cursor:]
                and pname not in seen_pre_hooks
            ):
                seen_pre_hooks.add(pname)
                continue
            expected_hint = (
                f"expected workflow step {wf_expected[wf_cursor]!r}"
                if wf_cursor < len(wf_expected)
                else "no further workflow predecessors expected"
            )
            raise ValueError(
                f"unexpected or out-of-order preceding step #{prev_step['number']} ({pname!r}); "
                f"{expected_hint}"
            )
        if wf_cursor != len(wf_expected):
            raise ValueError(
                f"missing expected preceding workflow step(s): {wf_expected[wf_cursor:]!r}"
            )

        prev_completed: datetime | None = None
        target_started: datetime | None = None
        target_completed: datetime | None = None
        for step in prefix:
            s_num = step["number"]
            s_name = step["name"]
            if step.get("status") != "completed" or step.get("conclusion") != "success":
                role = "target step" if s_num == target_num else f"preceding step #{s_num}"
                raise ValueError(
                    f"{role} ({s_name!r}) did not execute and succeed: "
                    f"status={step.get('status')!r}, conclusion={step.get('conclusion')!r}"
                )
            s_started = cls._parse_iso_utc(
                step.get("started_at"), context=f"step #{s_num}.started_at"
            )
            s_completed = cls._parse_iso_utc(
                step.get("completed_at"), context=f"step #{s_num}.completed_at"
            )
            if s_completed < s_started:
                raise ValueError(f"step #{s_num} ({s_name!r}) completed_at precedes started_at")
            if s_started < job_started or s_completed > job_completed:
                raise ValueError(
                    f"step #{s_num} ({s_name!r}) execution window falls outside enclosing job timestamps"
                )
            if prev_completed is not None and s_started < prev_completed:
                raise ValueError(
                    f"step #{s_num} ({s_name!r}) started_at precedes prior step completed_at"
                )
            prev_completed = s_completed
            if s_num == target_num:
                target_started = s_started
                target_completed = s_completed

        assert target_started is not None and target_completed is not None
        # Retain legitimate GitHub post-job cleanup step numbering (e.g. #40..#45 after #22),
        # while still validating timestamp ordering and job bounds on post-target steps.
        post_prev_completed = target_completed
        for post in post_steps:
            p_num = post["number"]
            p_started = cls._parse_iso_utc(
                post.get("started_at"), context=f"post step #{p_num}.started_at"
            )
            p_completed = cls._parse_iso_utc(
                post.get("completed_at"), context=f"post step #{p_num}.completed_at"
            )
            if p_completed < p_started:
                raise ValueError(f"post step #{p_num} completed_at precedes started_at")
            if p_started < post_prev_completed or p_completed > job_completed:
                raise ValueError(
                    f"post step #{p_num} execution window violates job/post-target timestamp bounds"
                )
            post_prev_completed = p_completed

        return {
            "run_id": run_id,
            "run_attempt": run_attempt,
            "pr_number": exp_pr,
            "job_id": job_id,
            "job_duration_seconds": (job_completed - job_started).total_seconds(),
            "step_duration_seconds": (target_completed - target_started).total_seconds(),
            "step_number": target_num,
            "preceding_steps_succeeded": len(prefix) - 1,
            "post_step_numbers": [s["number"] for s in post_steps],
        }

    @classmethod
    def _dedent_literal_block(cls, indicator: str, child_lines: list[str], *, context: str) -> str:
        clean_ind = re.split(r"\s+#", indicator, maxsplit=1)[0].strip()
        if clean_ind not in {"|", "|-", "|+"}:
            raise ValueError(f"{context}: unsupported block scalar indicator {indicator!r}")
        block_indent: int | None = None
        for ln in child_lines:
            if ln.strip():
                block_indent = len(ln) - len(ln.lstrip(" "))
                break
        if block_indent is None:
            return ""
        out: list[str] = []
        for ln in child_lines:
            if not ln.strip():
                out.append("")
            else:
                if len(ln) - len(ln.lstrip(" ")) < block_indent:
                    raise ValueError(f"{context}: malformed block scalar indentation at {ln!r}")
                out.append(ln[block_indent:])
        while out and out[-1] == "" and clean_ind != "|+":
            out.pop()
        return "\n".join(out)

    @classmethod
    def _parse_defaults_run(
        cls,
        val: str,
        child_lines: list[str],
        *,
        scope: str,
    ) -> dict[str, str]:
        val_clean = re.split(r"\s+#", val, maxsplit=1)[0].strip() if val else ""
        if val_clean:
            raise ValueError(f"{scope}.defaults: inline/flow YAML form not allowed: {val!r}")
        non_empty = [ln for ln in child_lines if ln.strip() and not ln.lstrip().startswith("#")]
        if not non_empty:
            return {}
        d_indent = len(non_empty[0]) - len(non_empty[0].lstrip(" "))
        d_map = cls._parse_block_mapping(
            child_lines, expected_indent=d_indent, context=f"{scope}.defaults"
        )
        unknown_d = set(d_map) - {"run"}
        if unknown_d:
            raise ValueError(f"{scope}.defaults: unrecognized key(s) {sorted(unknown_d)!r}")
        if "run" not in d_map:
            return {}
        run_val, run_children = d_map["run"]
        run_val_clean = re.split(r"\s+#", run_val, maxsplit=1)[0].strip() if run_val else ""
        if run_val_clean:
            raise ValueError(
                f"{scope}.defaults.run: inline/flow YAML form not allowed: {run_val!r}"
            )
        run_non_empty = [
            ln for ln in run_children if ln.strip() and not ln.lstrip().startswith("#")
        ]
        if not run_non_empty:
            return {}
        r_indent = len(run_non_empty[0]) - len(run_non_empty[0].lstrip(" "))
        r_map = cls._parse_block_mapping(
            run_children, expected_indent=r_indent, context=f"{scope}.defaults.run"
        )
        unknown_r = set(r_map) - {"shell", "working-directory"}
        if unknown_r:
            raise ValueError(f"{scope}.defaults.run: unrecognized key(s) {sorted(unknown_r)!r}")
        resolved: dict[str, str] = {}
        for k, (raw_v, sub_children) in r_map.items():
            if any(ln.strip() and not ln.lstrip().startswith("#") for ln in sub_children):
                raise ValueError(f"{scope}.defaults.run.{k}: expected scalar, got nested block")
            resolved[k] = cls._parse_yaml_scalar(raw_v, context=f"{scope}.defaults.run.{k}")
        return resolved

    @classmethod
    def _parse_steps_sequence(cls, step_lines: list[str]) -> list[dict[str, tuple[str, list[str]]]]:
        non_empty = [ln for ln in step_lines if ln.strip() and not ln.lstrip().startswith("#")]
        if not non_empty:
            return []
        first = non_empty[0]
        dash_indent = len(first) - len(first.lstrip(" "))
        if not first[dash_indent:].startswith("- "):
            raise ValueError(f"jobs.verify.steps: expected sequence item '- ', got {first!r}")
        blocks: list[list[str]] = []
        current: list[str] | None = None
        for ln in step_lines:
            stripped = ln.strip()
            if not stripped or stripped.startswith("#"):
                if current is not None:
                    current.append(ln)
                continue
            indent = len(ln) - len(ln.lstrip(" "))
            if indent < dash_indent:
                raise ValueError(f"jobs.verify.steps: unexpected dedent at {ln!r}")
            if indent == dash_indent:
                if not ln[dash_indent:].startswith("- "):
                    raise ValueError(f"jobs.verify.steps: expected '- ' item, got {ln!r}")
                if current is not None:
                    blocks.append(current)
                current = [ln]
            elif current is not None:
                current.append(ln)
        if current is not None:
            blocks.append(current)

        parsed_steps: list[dict[str, tuple[str, list[str]]]] = []
        for idx, blk in enumerate(blocks):
            head = blk[0]
            after_dash = head[dash_indent + 2 :]
            extra_ws = len(after_dash) - len(after_dash.lstrip(" "))
            key_indent = dash_indent + 2 + extra_ws
            normalized = [(" " * key_indent) + after_dash.lstrip(" "), *blk[1:]]
            parsed_steps.append(
                cls._parse_block_mapping(
                    normalized, expected_indent=key_indent, context=f"jobs.verify.steps[{idx}]"
                )
            )
        return parsed_steps

    @classmethod
    def _extract_verify_skill_step(
        cls,
        workflow_text: str,
        *,
        required_paths: Sequence[str] | None = None,
    ) -> dict[str, Any]:
        """Strictly parse workflow, job, and step scopes for the active skill-evaluation step.

        Verifies ordinary `pull_request` event coverage (branch/path/activity-type scope),
        bounded adequate job and step `timeout-minutes` budgets, all sibling keys before and after
        `steps:`, quoted YAML keys/scalars, and effective `shell` / `working-directory` across
        workflow/job/step scopes, failing closed on `if`, `continue-on-error`, flow/anchor syntax,
        duplicate keys, or unrecognized execution-affecting fields.
        """
        lines = workflow_text.splitlines()
        top_map = cls._parse_block_mapping(lines, expected_indent=0, context="workflow")
        unknown_top = set(top_map) - cls.ALLOWED_TOP_KEYS
        if unknown_top:
            raise ValueError(f"workflow: unrecognized top-level key(s) {sorted(unknown_top)!r}")
        if "on" not in top_map:
            raise ValueError("workflow missing top-level 'on' trigger")
        pull_request_scope = cls._parse_workflow_pull_request_trigger(
            *top_map["on"], required_paths=required_paths
        )
        if "jobs" not in top_map:
            raise ValueError("workflow missing top-level jobs mapping")

        wf_defaults = (
            cls._parse_defaults_run(*top_map["defaults"], scope="workflow")
            if "defaults" in top_map
            else {}
        )

        jobs_val, jobs_children = top_map["jobs"]
        if jobs_val and re.split(r"\s+#", jobs_val, maxsplit=1)[0].strip():
            raise ValueError(f"workflow.jobs: inline/flow YAML form not allowed: {jobs_val!r}")
        job_non_empty = [
            ln for ln in jobs_children if ln.strip() and not ln.lstrip().startswith("#")
        ]
        if not job_non_empty:
            raise ValueError("workflow missing jobs.verify")
        job_name_indent = len(job_non_empty[0]) - len(job_non_empty[0].lstrip(" "))
        jobs_map = cls._parse_block_mapping(
            jobs_children, expected_indent=job_name_indent, context="workflow.jobs"
        )
        if "verify" not in jobs_map:
            raise ValueError("workflow missing jobs.verify")

        verify_val, verify_children = jobs_map["verify"]
        if verify_val and re.split(r"\s+#", verify_val, maxsplit=1)[0].strip():
            raise ValueError(f"jobs.verify: inline/flow YAML form not allowed: {verify_val!r}")
        v_non_empty = [
            ln for ln in verify_children if ln.strip() and not ln.lstrip().startswith("#")
        ]
        if not v_non_empty:
            raise ValueError("jobs.verify is empty")
        v_indent = len(v_non_empty[0]) - len(v_non_empty[0].lstrip(" "))
        verify_map = cls._parse_block_mapping(
            verify_children, expected_indent=v_indent, context="jobs.verify"
        )

        # Inspect ALL job keys (whether declared before OR after `steps:`).
        for forbidden in ("if", "continue-on-error"):
            if forbidden in verify_map:
                raise ValueError(
                    f"jobs.verify must not declare {forbidden!r}: {verify_map[forbidden][0]!r}"
                )
        unknown_job = set(verify_map) - cls.ALLOWED_JOB_KEYS
        if unknown_job:
            raise ValueError(
                f"jobs.verify: unrecognized execution-affecting key(s) {sorted(unknown_job)!r}"
            )
        if "runs-on" not in verify_map:
            raise ValueError("jobs.verify missing runs-on")
        runs_on_val, runs_on_children = verify_map["runs-on"]
        if any(ln.strip() and not ln.lstrip().startswith("#") for ln in runs_on_children):
            raise ValueError("jobs.verify.runs-on must be a scalar runner label")
        runs_on = cls._parse_yaml_scalar(runs_on_val, context="jobs.verify.runs-on")
        if runs_on != "ubuntu-latest":
            raise ValueError(f"jobs.verify.runs-on must be 'ubuntu-latest', got {runs_on!r}")

        if "timeout-minutes" not in verify_map:
            raise ValueError("jobs.verify missing explicit timeout-minutes budget")
        job_timeout_minutes = cls._parse_timeout_minutes(
            *verify_map["timeout-minutes"], context="jobs.verify.timeout-minutes"
        )
        if job_timeout_minutes < cls.MIN_VERIFY_JOB_TIMEOUT_MINUTES:
            raise ValueError(
                f"jobs.verify.timeout-minutes ({job_timeout_minutes:g}m) is below the maintained "
                f"minimum execution budget ({cls.MIN_VERIFY_JOB_TIMEOUT_MINUTES:g}m)"
            )
        if job_timeout_minutes > cls.MAX_VERIFY_JOB_TIMEOUT_MINUTES:
            raise ValueError(
                f"jobs.verify.timeout-minutes ({job_timeout_minutes:g}m) exceeds the maintained "
                f"maximum execution budget ({cls.MAX_VERIFY_JOB_TIMEOUT_MINUTES:g}m)"
            )

        job_defaults = (
            cls._parse_defaults_run(*verify_map["defaults"], scope="jobs.verify")
            if "defaults" in verify_map
            else {}
        )

        if "steps" not in verify_map:
            raise ValueError("jobs.verify missing steps list")
        steps_val, steps_children = verify_map["steps"]
        if steps_val and re.split(r"\s+#", steps_val, maxsplit=1)[0].strip():
            raise ValueError(f"jobs.verify.steps: inline/flow YAML form not allowed: {steps_val!r}")

        matched: list[dict[str, Any]] = []
        preceding_step_names: list[str] = []
        for step_idx, step_map in enumerate(cls._parse_steps_sequence(steps_children)):
            if "name" not in step_map:
                if not matched:
                    preceding_step_names.append("")
                continue
            step_name = cls._parse_yaml_scalar(step_map["name"][0], context="step.name")
            if step_name != cls.STEP_NAME:
                if not matched:
                    preceding_step_names.append(step_name)
                continue
            for forbidden in ("if", "continue-on-error"):
                if forbidden in step_map:
                    raise ValueError(
                        f"target step must not declare {forbidden!r}: {step_map[forbidden][0]!r}"
                    )
            unknown_step = set(step_map) - cls.ALLOWED_STEP_KEYS
            if unknown_step:
                raise ValueError(
                    f"target step: unrecognized execution-affecting key(s) {sorted(unknown_step)!r}"
                )
            if "run" not in step_map:
                raise ValueError("target step missing executable run body")
            run_val, run_children = step_map["run"]
            run_ind = re.split(r"\s+#", run_val, maxsplit=1)[0].strip() if run_val else ""
            if run_ind.startswith(("|", ">")):
                run_script = cls._dedent_literal_block(
                    run_val, run_children, context="target step.run"
                )
            else:
                if any(ln.strip() and not ln.lstrip().startswith("#") for ln in run_children):
                    raise ValueError("target step.run: unexpected nested block without '|'")
                run_script = cls._parse_yaml_scalar(run_val, context="target step.run")
            if not run_script.strip():
                raise ValueError("target step missing executable run body")

            step_shell = ""
            if "shell" in step_map:
                s_val, s_children = step_map["shell"]
                if any(ln.strip() and not ln.lstrip().startswith("#") for ln in s_children):
                    raise ValueError("target step.shell must be a scalar")
                step_shell = cls._parse_yaml_scalar(s_val, context="target step.shell")
            step_wd = ""
            if "working-directory" in step_map:
                w_val, w_children = step_map["working-directory"]
                if any(ln.strip() and not ln.lstrip().startswith("#") for ln in w_children):
                    raise ValueError("target step.working-directory must be a scalar")
                step_wd = cls._parse_yaml_scalar(w_val, context="target step.working-directory")
            step_timeout_minutes: int | None = None
            if "timeout-minutes" in step_map:
                parsed_step_timeout = cls._parse_timeout_minutes(
                    *step_map["timeout-minutes"],
                    context="target step.timeout-minutes",
                    integer_only=True,
                )
                assert isinstance(parsed_step_timeout, int)
                step_timeout_minutes = parsed_step_timeout
            effective_step_timeout_minutes: int | float = (
                min(job_timeout_minutes, step_timeout_minutes)
                if step_timeout_minutes is not None
                else job_timeout_minutes
            )
            if effective_step_timeout_minutes < cls.MIN_SKILL_STEP_TIMEOUT_MINUTES:
                raise ValueError(
                    f"target step effective timeout-minutes ({effective_step_timeout_minutes:g}m) "
                    f"is below the maintained minimum skill-gate execution budget "
                    f"({cls.MIN_SKILL_STEP_TIMEOUT_MINUTES:g}m)"
                )

            effective_shell = (
                step_shell or job_defaults.get("shell") or wf_defaults.get("shell") or "bash"
            )
            effective_wd_raw = (
                step_wd
                or job_defaults.get("working-directory")
                or wf_defaults.get("working-directory")
                or "."
            )
            effective_wd = "." if effective_wd_raw in {"", ".", "./"} else effective_wd_raw
            matched.append(
                {
                    "script": run_script,
                    "shell": effective_shell,
                    "working_directory": effective_wd,
                    "runs_on": runs_on,
                    "pull_request_scope": pull_request_scope,
                    "job_timeout_minutes": job_timeout_minutes,
                    "step_timeout_minutes": step_timeout_minutes,
                    "effective_step_timeout_minutes": effective_step_timeout_minutes,
                    "step_index": step_idx,
                    "preceding_step_count": step_idx,
                    "preceding_step_names": tuple(preceding_step_names),
                }
            )

        if len(matched) != 1:
            raise ValueError(
                f"expected exactly 1 active {cls.STEP_NAME!r} step in jobs.verify.steps, "
                f"found {len(matched)}"
            )
        return matched[0]

    def _run_hosted_skill_step(
        self,
        step_spec: dict[str, Any],
        *,
        dataset_rc: int = 0,
        inventory_rc: int = 0,
        fail_sha256: bool = False,
        llama_crash: bool = False,
        fail_health: bool = False,
        create_extra_dirs: tuple[str, ...] = (),
    ) -> tuple[subprocess.CompletedProcess[str], list[dict[str, Any]], dict[str, Any] | None, bool]:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            repo = root / "repo"
            (repo / "scripts").mkdir(parents=True)
            for rel_dir in create_extra_dirs:
                (repo / rel_dir).mkdir(parents=True, exist_ok=True)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            scratch_tmp = root / "tmp"
            scratch_tmp.mkdir()
            mktemp_log = root / "mktemp.log"
            events_log = root / "events.jsonl"
            llama_meta = root / "llama.json"

            _write_recording_mktemp(bin_dir, scratch_tmp, mktemp_log)

            # Fake llama-server script packaged inside downloaded llama.tar.gz.
            llama_server_script = (
                f"#!{sys.executable}\n"
                "import json, os, signal, sys, time\n"
                "from pathlib import Path\n"
                f"meta = Path({str(llama_meta)!r})\n"
                "tmp = meta.with_suffix('.tmp')\n"
                "tmp.write_text(json.dumps({'pid': os.getpid(), 'argv': sys.argv[1:]}), encoding='utf-8')\n"
                "tmp.replace(meta)\n"
                "if os.environ.get('LLAMA_CRASH') == '1':\n"
                "    raise SystemExit(1)\n"
                "signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))\n"
                "time.sleep(30)\n"
            )

            _write_executable(
                bin_dir / "uvx",
                (
                    f"#!{sys.executable}\n"
                    "import json, sys\n"
                    f"with open({str(events_log)!r}, 'a', encoding='utf-8') as fh:\n"
                    "    fh.write(json.dumps({'cmd': 'uvx', 'args': sys.argv[1:]}) + '\\n')\n"
                ),
            )
            _write_executable(
                bin_dir / "uv",
                (
                    f"#!{sys.executable}\n"
                    "import json, sys\n"
                    "from pathlib import Path\n"
                    "args = sys.argv[1:]\n"
                    f"with open({str(events_log)!r}, 'a', encoding='utf-8') as fh:\n"
                    "    fh.write(json.dumps({'cmd': 'uv', 'args': args}) + '\\n')\n"
                    "if args and args[0] == 'venv':\n"
                    "    vbin = Path(args[-1]) / 'bin'\n"
                    "    vbin.mkdir(parents=True, exist_ok=True)\n"
                    "    py = vbin / 'python'\n"
                    "    py.write_text('#!/bin/sh\\nexit 0\\n', encoding='utf-8')\n"
                    "    py.chmod(0o755)\n"
                    "elif len(args) >= 2 and args[0] == 'pip' and args[1] == 'install':\n"
                    "    py_idx = args.index('--python') + 1\n"
                    "    vbin = Path(args[py_idx]).parent\n"
                    "    for exe in ('skillevaluator', 'skillspector'):\n"
                    "        p = vbin / exe\n"
                    "        p.write_text('#!/bin/sh\\nexit 0\\n', encoding='utf-8')\n"
                    "        p.chmod(0o755)\n"
                ),
            )
            _write_executable(
                bin_dir / "curl",
                (
                    f"#!{sys.executable}\n"
                    "import io, json, os, sys, tarfile, time\n"
                    "from pathlib import Path\n"
                    "args = sys.argv[1:]\n"
                    "url = next((a for a in args if a.startswith('http://') or a.startswith('https://')), '')\n"
                    "out = args[args.index('--output') + 1] if '--output' in args else None\n"
                    "if out is not None:\n"
                    "    out_p = Path(out)\n"
                    "    if out_p.name == 'llama.tar.gz':\n"
                    "        with tarfile.open(out_p, 'w:gz') as tf:\n"
                    f"            data = {llama_server_script!r}.encode('utf-8')\n"
                    "            info = tarfile.TarInfo('llama-b13019/llama-server')\n"
                    "            info.size = len(data)\n"
                    "            info.mode = 0o755\n"
                    "            tf.addfile(info, io.BytesIO(data))\n"
                    "    else:\n"
                    "        out_p.write_bytes(b'GGUF-FIXTURE-MODEL')\n"
                    f"    with open({str(events_log)!r}, 'a', encoding='utf-8') as fh:\n"
                    "        fh.write(json.dumps({'cmd': 'curl', 'kind': 'download', 'url': url, 'output': out, 'args': args}) + '\\n')\n"
                    "else:\n"
                    f"    meta = Path({str(llama_meta)!r})\n"
                    "    deadline = time.monotonic() + 3.0\n"
                    "    while not meta.is_file() and time.monotonic() < deadline:\n"
                    "        time.sleep(0.01)\n"
                    "    if os.environ.get('LLAMA_CRASH') == '1' and meta.is_file():\n"
                    "        pid = json.loads(meta.read_text(encoding='utf-8'))['pid']\n"
                    "        end = time.monotonic() + 2.0\n"
                    "        while time.monotonic() < end:\n"
                    "            try:\n"
                    "                os.kill(pid, 0)\n"
                    "            except ProcessLookupError:\n"
                    "                break\n"
                    "            time.sleep(0.01)\n"
                    f"    with open({str(events_log)!r}, 'a', encoding='utf-8') as fh:\n"
                    "        fh.write(json.dumps({'cmd': 'curl', 'kind': 'health', 'url': url, 'args': args, 'llama_started': meta.is_file()}) + '\\n')\n"
                    "    if os.environ.get('FAIL_HEALTH') == '1':\n"
                    "        raise SystemExit(7)\n"
                ),
            )
            _write_executable(
                bin_dir / "sha256sum",
                (
                    f"#!{sys.executable}\n"
                    "import json, os, sys\n"
                    "from pathlib import Path\n"
                    "entries, existing = {}, {}\n"
                    "for line in sys.stdin.read().splitlines():\n"
                    "    s = line.strip()\n"
                    "    if not s:\n"
                    "        continue\n"
                    "    digest, name = s.split(None, 1)\n"
                    "    entries[name.strip()] = digest.strip()\n"
                    "    existing[name.strip()] = Path(name.strip()).is_file()\n"
                    f"with open({str(events_log)!r}, 'a', encoding='utf-8') as fh:\n"
                    "    fh.write(json.dumps({'cmd': 'sha256sum', 'args': sys.argv[1:], 'entries': entries, 'existing': existing}) + '\\n')\n"
                    "if os.environ.get('FAIL_SHA256') == '1':\n"
                    "    raise SystemExit(1)\n"
                ),
            )
            fake_check_py = root / "fake_check.py"
            fake_check_py.write_text(
                (
                    "import json, os, shutil, sys\n"
                    "from pathlib import Path\n"
                    "args = sys.argv[1:]\n"
                    "llama_alive = False\n"
                    f"meta = Path({str(llama_meta)!r})\n"
                    "if meta.is_file():\n"
                    "    pid = json.loads(meta.read_text(encoding='utf-8'))['pid']\n"
                    "    try:\n"
                    "        os.kill(pid, 0)\n"
                    "        llama_alive = True\n"
                    "    except ProcessLookupError:\n"
                    "        llama_alive = False\n"
                    f"with open({str(events_log)!r}, 'a', encoding='utf-8') as fh:\n"
                    "    fh.write(json.dumps({\n"
                    "        'cmd': 'check.sh',\n"
                    "        'args': args,\n"
                    "        'skillevaluator': shutil.which('skillevaluator'),\n"
                    "        'skillspector': shutil.which('skillspector'),\n"
                    "        'llama_alive': llama_alive,\n"
                    "    }) + '\\n')\n"
                    "if args == ['--validate-skill-datasets']:\n"
                    "    raise SystemExit(int(os.environ.get('DATASET_RC', '0')))\n"
                    "if args == ['--evaluate-skill-inventory']:\n"
                    "    raise SystemExit(int(os.environ.get('INVENTORY_RC', '0')))\n"
                    "raise SystemExit(99)\n"
                ),
                encoding="utf-8",
            )
            _write_executable(
                repo / "scripts" / "check.sh",
                f'#!/bin/sh\nexec "{sys.executable}" "{fake_check_py}" "$@"\n',
            )

            script_file = root / "hosted_step.script"
            script_file.write_text(step_spec["script"] + "\n", encoding="utf-8")
            shell = step_spec["shell"]
            if shell == "bash":
                runner_cmd = [
                    "/bin/bash",
                    "--noprofile",
                    "--norc",
                    "-eo",
                    "pipefail",
                    str(script_file),
                ]
            elif shell == "sh":
                runner_cmd = ["/bin/sh", "-e", str(script_file)]
            elif shell == "python":
                runner_cmd = [sys.executable, str(script_file)]
            else:
                raise ValueError(f"unsupported effective step shell: {shell!r}")

            run_cwd = (repo / step_spec["working_directory"]).resolve()
            if not run_cwd.is_relative_to(repo.resolve()) or not run_cwd.is_dir():
                raise ValueError(
                    f"invalid effective working-directory {step_spec['working_directory']!r}"
                )

            proc = subprocess.run(
                runner_cmd,
                cwd=run_cwd,
                env={
                    "PATH": f"{bin_dir}:/usr/bin:/bin",
                    "DATASET_RC": str(dataset_rc),
                    "INVENTORY_RC": str(inventory_rc),
                    "FAIL_SHA256": "1" if fail_sha256 else "0",
                    "LLAMA_CRASH": "1" if llama_crash else "0",
                    "FAIL_HEALTH": "1" if fail_health else "0",
                },
                capture_output=True,
                text=True,
                # Local stubbed double timeout only; hosted runner budgets (`timeout-minutes`)
                # are verified separately by `_extract_verify_skill_step`.
                timeout=30,
            )
            events = (
                [json.loads(line) for line in events_log.read_text(encoding="utf-8").splitlines()]
                if events_log.is_file()
                else []
            )
            llama_info = (
                json.loads(llama_meta.read_text(encoding="utf-8")) if llama_meta.is_file() else None
            )
            if llama_info is not None:
                # Confirm the EXIT cleanup trap terminated llama-server cleanly.
                deadline = time.monotonic() + 2.0
                still_alive = True
                while time.monotonic() < deadline:
                    try:
                        os.kill(int(llama_info["pid"]), 0)
                    except ProcessLookupError:
                        still_alive = False
                        break
                    time.sleep(0.01)
                self.assertFalse(
                    still_alive,
                    msg=f"workflow EXIT trap failed to terminate llama-server pid {llama_info['pid']}",
                )
            recorded_tmps = (
                [
                    Path(ln)
                    for ln in mktemp_log.read_text(encoding="utf-8").splitlines()
                    if ln.strip()
                ]
                if mktemp_log.is_file()
                else []
            )
            tmp_cleaned = (
                len(recorded_tmps) == 1
                and recorded_tmps[0].resolve(strict=False).is_relative_to(scratch_tmp.resolve())
                and not recorded_tmps[0].exists()
                and list(scratch_tmp.iterdir()) == []
            )
            return proc, events, llama_info, tmp_cleaned

    def test_hosted_skill_step_executes_both_gates_with_pinned_artifacts_and_service(self) -> None:
        """Real hosted CI step executes both check.sh entry points with pinned digests, service config & fail-closed exits."""
        workflow_text = CI_WORKFLOW.read_text(encoding="utf-8")
        step_spec = self._extract_verify_skill_step(workflow_text)
        self.assertTrue(
            step_spec["pull_request_scope"]["covers_ordinary_pr"],
            msg=f"hosted skill workflow must cover ordinary pull_request events: {step_spec['pull_request_scope']!r}",
        )
        self.assertGreaterEqual(
            step_spec["job_timeout_minutes"],
            self.MIN_VERIFY_JOB_TIMEOUT_MINUTES,
            msg=f"jobs.verify timeout-minutes below maintained budget: {step_spec['job_timeout_minutes']!r}",
        )
        self.assertLessEqual(
            step_spec["job_timeout_minutes"],
            self.MAX_VERIFY_JOB_TIMEOUT_MINUTES,
            msg=(
                "jobs.verify timeout-minutes exceeds signed <=15m workflow contract "
                f"(docs/github-sota-workflows.md:33): {step_spec['job_timeout_minutes']!r}"
            ),
        )
        self.assertGreaterEqual(
            step_spec["effective_step_timeout_minutes"],
            self.MIN_SKILL_STEP_TIMEOUT_MINUTES,
            msg=(
                "hosted skill step effective timeout-minutes below maintained budget: "
                f"{step_spec['effective_step_timeout_minutes']!r}"
            ),
        )
        self.assertIsNone(
            step_spec["step_timeout_minutes"],
            msg=f"checked-in skill step should not cap below job budget: {step_spec['step_timeout_minutes']!r}",
        )
        self.assertEqual(step_spec["runs_on"], "ubuntu-latest")
        self.assertEqual(
            step_spec["shell"],
            "bash",
            msg=f"hosted skill step must execute under bash, got {step_spec['shell']!r}",
        )
        self.assertEqual(
            step_spec["working_directory"],
            ".",
            msg=f"hosted skill step must execute at repo root, got {step_spec['working_directory']!r}",
        )
        eval_mod = TestEvaluateSkills._load_module()

        proc, events, llama_info, tmp_cleaned = self._run_hosted_skill_step(step_spec)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(tmp_cleaned, msg="hosted step EXIT trap leaked recorded tmp_dir")
        self.assertIsNotNone(llama_info, msg="hosted step never launched extracted llama-server")
        assert llama_info is not None

        # 1. Verify exact execution sequence at points of use
        uvx_ev = [e for e in events if e["cmd"] == "uvx"]
        self.assertEqual(
            [e["args"] for e in uvx_ev],
            [["--python", "3.13", "skillevaluator==1.4.0", "--version"]],
        )
        uv_venv = [e for e in events if e["cmd"] == "uv" and e["args"][:1] == ["venv"]]
        self.assertEqual(len(uv_venv), 1)
        self.assertEqual(uv_venv[0]["args"][:3], ["venv", "--python", "3.13"])
        self.assertTrue(uv_venv[0]["args"][3].endswith("/venv"))
        uv_pip = [e for e in events if e["cmd"] == "uv" and e["args"][:2] == ["pip", "install"]]
        self.assertEqual(len(uv_pip), 1)
        install_args = uv_pip[0]["args"]
        self.assertTrue(
            install_args[install_args.index("--python") + 1].endswith("/venv/bin/python")
        )
        self.assertIn("skillevaluator[tier2,tier3]==1.4.0", install_args)
        self.assertIn(self.EXPECTED_SKILLSPECTOR_WHEEL, install_args)

        check_events = [e for e in events if e["cmd"] == "check.sh"]
        self.assertEqual(
            [e["args"] for e in check_events],
            [["--validate-skill-datasets"], ["--evaluate-skill-inventory"]],
        )
        dataset_ev, inventory_ev = check_events
        self.assertTrue(
            str(dataset_ev["skillevaluator"]).endswith("/venv/bin/skillevaluator"),
            msg=f"dataset gate did not see venv PATH: {dataset_ev!r}",
        )
        self.assertTrue(
            str(inventory_ev["skillevaluator"]).endswith("/venv/bin/skillevaluator"),
            msg=f"inventory gate did not see venv PATH: {inventory_ev!r}",
        )
        self.assertTrue(
            inventory_ev["llama_alive"],
            msg="llama-server was not running when --evaluate-skill-inventory executed",
        )

        # 2. Verify llama.cpp and bge-small URLs and SHA-256 pins at sha256sum --check point of use
        downloads = [e for e in events if e["cmd"] == "curl" and e["kind"] == "download"]
        self.assertEqual(
            [d["url"] for d in downloads],
            [self.EXPECTED_LLAMA_URL, self.EXPECTED_MODEL_URL],
        )
        for dl in downloads:
            self.assertIn("--fail", dl["args"])
            self.assertIn("--location", dl["args"])

        sha_events = [e for e in events if e["cmd"] == "sha256sum"]
        self.assertEqual(len(sha_events), 1)
        self.assertIn("--check", sha_events[0]["args"])
        self.assertEqual(
            sha_events[0]["entries"],
            {
                "llama.tar.gz": self.EXPECTED_LLAMA_SHA256,
                "bge-small.gguf": self.EXPECTED_MODEL_SHA256,
            },
        )
        self.assertEqual(
            sha_events[0]["existing"],
            {"llama.tar.gz": True, "bge-small.gguf": True},
        )

        # 3. Verify llama-server flags and health probe match evaluate_skills.py embedding contract
        argv = llama_info["argv"]
        self.assertIn("--model", argv)
        self.assertTrue(argv[argv.index("--model") + 1].endswith("/bge-small.gguf"))
        self.assertEqual(argv[argv.index("--alias") + 1], "bge-small")
        self.assertEqual(argv[argv.index("--host") + 1], eval_mod.EMBEDDING_HOST)
        self.assertEqual(argv[argv.index("--port") + 1], str(eval_mod.EMBEDDING_PORT))
        self.assertIn("--embeddings", argv)
        self.assertEqual(argv[argv.index("--pooling") + 1], "cls")
        self.assertEqual(argv[argv.index("-ngl") + 1], "0")
        self.assertEqual(argv[argv.index("-c") + 1], "512")
        self.assertEqual(argv[argv.index("-np") + 1], "1")

        health_events = [e for e in events if e["cmd"] == "curl" and e["kind"] == "health"]
        self.assertEqual(len(health_events), 1)
        self.assertEqual(
            health_events[0]["url"],
            f"http://{eval_mod.EMBEDDING_HOST}:{eval_mod.EMBEDDING_PORT}/health",
        )
        self.assertIn("--fail", health_events[0]["args"])
        self.assertTrue(health_events[0]["llama_started"])

        # Order invariant: install -> validate-datasets -> sha256sum -> health -> evaluate-inventory
        idx_install = events.index(uv_pip[0])
        idx_dataset = events.index(dataset_ev)
        idx_sha = events.index(sha_events[0])
        idx_health = events.index(health_events[0])
        idx_inventory = events.index(inventory_ev)
        self.assertTrue(idx_install < idx_dataset < idx_sha < idx_health < idx_inventory)

        # 4. Fail-closed propagation for dataset failure, digest mismatch, crashed server, health failure & inventory failure
        with self.subTest(failure="dataset_gate_failure"):
            p_ds, ev_ds, llama_ds, cleaned_ds = self._run_hosted_skill_step(
                step_spec, dataset_rc=19
            )
            self.assertEqual(p_ds.returncode, 19)
            self.assertTrue(cleaned_ds)
            self.assertIsNone(llama_ds)
            self.assertEqual(
                [e["args"] for e in ev_ds if e["cmd"] == "check.sh"],
                [["--validate-skill-datasets"]],
            )

        with self.subTest(failure="sha256_mismatch_aborts_before_launch"):
            p_sha, ev_sha, llama_sha, cleaned_sha = self._run_hosted_skill_step(
                step_spec, fail_sha256=True
            )
            self.assertNotEqual(p_sha.returncode, 0)
            self.assertTrue(cleaned_sha)
            self.assertIsNone(llama_sha)
            self.assertNotIn(
                ["--evaluate-skill-inventory"],
                [e["args"] for e in ev_sha if e["cmd"] == "check.sh"],
            )

        with self.subTest(failure="llama_early_exit_caught_by_kill_0"):
            p_crash, ev_crash, _llama_crash, cleaned_crash = self._run_hosted_skill_step(
                step_spec, llama_crash=True
            )
            self.assertNotEqual(p_crash.returncode, 0)
            self.assertTrue(cleaned_crash)
            self.assertNotIn(
                ["--evaluate-skill-inventory"],
                [e["args"] for e in ev_crash if e["cmd"] == "check.sh"],
            )

        with self.subTest(failure="health_probe_failure_aborts_before_inventory"):
            p_hlth, ev_hlth, _llama_hlth, cleaned_hlth = self._run_hosted_skill_step(
                step_spec, fail_health=True
            )
            self.assertEqual(p_hlth.returncode, 7)
            self.assertTrue(cleaned_hlth)
            self.assertNotIn(
                ["--evaluate-skill-inventory"],
                [e["args"] for e in ev_hlth if e["cmd"] == "check.sh"],
            )

        with self.subTest(failure="inventory_gate_failure_propagates"):
            p_inv, _ev_inv, _llama_inv, cleaned_inv = self._run_hosted_skill_step(
                step_spec, inventory_rc=23
            )
            self.assertEqual(p_inv.returncode, 23)
            self.assertTrue(cleaned_inv)

    def test_workflow_extractor_rejects_comments_disabled_and_unrelated_steps(self) -> None:
        """Workflow extractor enforces PR trigger scope, job/step budgets, conditions, quoted keys, runner/flow YAML & shell/cwd resolution."""
        base_on = "on:\n  push:\n    branches: [main]\n  pull_request:\n"
        base_step = (
            f"      - name: {self.STEP_NAME}\n"
            "        run: |\n"
            "          set -euo pipefail\n"
            "          bash scripts/check.sh --validate-skill-datasets\n"
        )
        base_verify_body = (
            "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
            f"{base_step}"
        )
        base_verify = base_on + base_verify_body

        reject_cases = (
            (
                "commented_out",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f"      # - name: {self.STEP_NAME}\n"
                "      #   run: bash scripts/check.sh --validate-skill-datasets\n"
                "      - name: Unrelated\n        run: echo ok\n",
                r"expected exactly 1 active",
            ),
            (
                "unrelated_job",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                "      - name: Unrelated\n        run: echo ok\n"
                f"  other:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n{base_step}",
                r"expected exactly 1 active",
            ),
            (
                "step_disabled_if",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f"      - name: {self.STEP_NAME}\n        if: false\n        run: |\n"
                "          bash scripts/check.sh --validate-skill-datasets\n",
                r"target step must not declare 'if'",
            ),
            (
                "step_double_quoted_if",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f'      - name: {self.STEP_NAME}\n        "if": false\n        run: |\n'
                "          bash scripts/check.sh --validate-skill-datasets\n",
                r"target step must not declare 'if'",
            ),
            (
                "step_single_quoted_if",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f"      - name: {self.STEP_NAME}\n        'if': false\n        run: |\n"
                "          bash scripts/check.sh --validate-skill-datasets\n",
                r"target step must not declare 'if'",
            ),
            (
                "step_continue_on_error",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f"      - name: {self.STEP_NAME}\n        continue-on-error: true\n        run: |\n"
                "          bash scripts/check.sh --validate-skill-datasets\n",
                r"target step must not declare 'continue-on-error'",
            ),
            (
                "step_quoted_continue_on_error",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f'      - name: {self.STEP_NAME}\n        "continue-on-error": true\n        run: |\n'
                "          bash scripts/check.sh --validate-skill-datasets\n",
                r"target step must not declare 'continue-on-error'",
            ),
            (
                "job_if_after_steps",
                base_verify + "    if: github.event_name == 'push'\n",
                r"jobs\.verify must not declare 'if'",
            ),
            (
                "job_quoted_if_after_steps",
                base_verify + "    \"if\": github.event_name == 'push'\n",
                r"jobs\.verify must not declare 'if'",
            ),
            (
                "job_continue_on_error_after_steps",
                base_verify + "    continue-on-error: true\n",
                r"jobs\.verify must not declare 'continue-on-error'",
            ),
            (
                "non_ubuntu_runner",
                base_verify.replace("runs-on: ubuntu-latest", "runs-on: windows-latest"),
                r"runs-on must be 'ubuntu-latest'",
            ),
            (
                "flow_defaults_rejected",
                base_on + "defaults: {run: {shell: sh}}\n" + base_verify_body,
                r"inline/flow YAML form not allowed",
            ),
            (
                "unrecognized_step_key_rejected",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f"      - name: {self.STEP_NAME}\n        mystery-gate: true\n        run: |\n"
                "          bash scripts/check.sh --validate-skill-datasets\n",
                r"unrecognized execution-affecting key",
            ),
            (
                "duplicate_step_key_rejected",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f"      - name: {self.STEP_NAME}\n        shell: bash\n        shell: sh\n        run: |\n"
                "          bash scripts/check.sh --validate-skill-datasets\n",
                r"duplicate YAML key 'shell'",
            ),
            (
                "step_env_override_rejected",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f'      - name: {self.STEP_NAME}\n        env:\n          CI: ""\n        run: |\n'
                "          bash scripts/check.sh --validate-skill-datasets\n",
                r"unrecognized execution-affecting key",
            ),
            (
                "missing_on_trigger",
                base_verify_body,
                r"missing top-level 'on' trigger",
            ),
            (
                "absent_pull_request_event",
                "on:\n  push:\n    branches: [main]\n  workflow_dispatch:\n" + base_verify_body,
                r"does not subscribe to ordinary 'pull_request' event",
            ),
            (
                "pull_request_target_not_ordinary_pr",
                "on:\n  pull_request_target:\n" + base_verify_body,
                r"does not subscribe to ordinary 'pull_request' event",
            ),
            (
                "on_scalar_push_only",
                "on: push\n" + base_verify_body,
                r"does not subscribe to ordinary 'pull_request' event",
            ),
            (
                "on_flow_list_without_pr",
                "on: [push, workflow_dispatch]\n" + base_verify_body,
                r"does not subscribe to ordinary 'pull_request' event",
            ),
            (
                "on_block_list_without_pr",
                "on:\n  - push\n  - workflow_dispatch\n" + base_verify_body,
                r"does not subscribe to ordinary 'pull_request' event",
            ),
            (
                "pr_branches_excludes_main",
                "on:\n  pull_request:\n    branches: [release]\n" + base_verify_body,
                r"branches excludes base branch 'main'",
            ),
            (
                "pr_branches_negates_main",
                "on:\n  pull_request:\n    branches: ['**', '!main']\n" + base_verify_body,
                r"branches excludes base branch 'main'",
            ),
            (
                "pr_branches_ignore_main",
                "on:\n  pull_request:\n    branches-ignore: [main]\n" + base_verify_body,
                r"branches-ignore ignores base branch 'main'",
            ),
            (
                "pr_paths_docs_only",
                "on:\n  pull_request:\n    paths:\n      - 'docs/**'\n" + base_verify_body,
                r"paths excludes required skill-gate path",
            ),
            (
                "pr_paths_omits_tests",
                "on:\n  pull_request:\n    paths: ['scripts/**', '.github/**']\n"
                + base_verify_body,
                r"paths excludes required skill-gate path",
            ),
            (
                "pr_paths_restricted_to_former_7_samples",
                "on:\n  pull_request:\n    paths:\n"
                "      - '.github/workflows/sota-convergence-gates.yml'\n"
                "      - '.agents/skills/sota-convergence-audit/SKILL.md'\n"
                "      - 'plugins/agy-sota-practice/skills/sota-practice-audit/SKILL.md'\n"
                "      - 'plugins/agy-sota-practice/skills/sota-practice-audit/evals/trigger_evals.json'\n"
                "      - 'scripts/check.sh'\n"
                "      - 'scripts/evaluate_skills.py'\n"
                "      - 'tests/test_manifest_v2.py'\n" + base_verify_body,
                r"paths excludes required skill-gate path",
            ),
            (
                "pr_paths_ignore_adr_madr4_review",
                "on:\n  pull_request:\n    paths-ignore:\n"
                "      - 'plugins/agy-sota-practice/skills/adr-madr4-review/**'\n"
                + base_verify_body,
                r"paths-ignore ignores required skill-gate path",
            ),
            (
                "pr_paths_ignore_cross_session_handoff",
                "on:\n  pull_request:\n    paths-ignore:\n"
                "      - 'plugins/agy-sota-practice/skills/cross-session-handoff/**'\n"
                + base_verify_body,
                r"paths-ignore ignores required skill-gate path",
            ),
            (
                "pr_paths_ignore_real_datasets",
                "on:\n  pull_request:\n    paths-ignore:\n      - '**/evals/evals.json'\n"
                + base_verify_body,
                r"paths-ignore ignores required skill-gate path",
            ),
            (
                "pr_paths_ignore_docs_drops_adr0009",
                "on:\n  pull_request:\n    paths-ignore:\n      - 'docs/**'\n" + base_verify_body,
                r"paths-ignore ignores required skill-gate path",
            ),
            (
                "pr_paths_ignore_baseline_template",
                "on:\n  pull_request:\n    paths-ignore:\n      - '.agents/templates/**'\n"
                + base_verify_body,
                r"paths-ignore ignores required skill-gate path",
            ),
            (
                "pr_paths_omits_governed_skill",
                "on:\n  pull_request:\n    paths: ['.github/**', 'scripts/**', 'tests/**']\n"
                + base_verify_body,
                r"paths excludes required skill-gate path",
            ),
            (
                "pr_paths_ignore_governed_skill",
                "on:\n  pull_request:\n    paths-ignore:\n      - 'plugins/**'\n"
                + base_verify_body,
                r"paths-ignore ignores required skill-gate path",
            ),
            (
                "pr_paths_ignore_tests",
                "on:\n  pull_request:\n    paths-ignore:\n      - 'tests/**'\n" + base_verify_body,
                r"paths-ignore ignores required skill-gate path",
            ),
            (
                "pr_paths_ignore_workflow",
                "on:\n  pull_request:\n    paths-ignore: ['.github/**']\n" + base_verify_body,
                r"paths-ignore ignores required skill-gate path",
            ),
            (
                "pr_unsupported_glob_question_quantifier_rejected",
                "on:\n  pull_request:\n    paths: ['*.jsx?']\n" + base_verify_body,
                r"unsupported glob metacharacter",
            ),
            (
                "pr_unsupported_glob_plus_quantifier_rejected",
                "on:\n  pull_request:\n    branches: ['main+']\n" + base_verify_body,
                r"unsupported glob metacharacter",
            ),
            (
                "pr_unsupported_glob_char_class_rejected",
                "on:\n  pull_request:\n    branches: ['[m]ain']\n" + base_verify_body,
                r"unsupported glob metacharacter",
            ),
            (
                "pr_unsupported_glob_brace_rejected",
                "on:\n  pull_request:\n    paths: ['{scripts,tests}/**']\n" + base_verify_body,
                r"unsupported glob metacharacter",
            ),
            (
                "pr_types_labeled_only",
                "on:\n  pull_request:\n    types: [labeled]\n" + base_verify_body,
                r"types omits ordinary PR activity type",
            ),
            (
                "pr_types_omits_synchronize",
                "on:\n  pull_request:\n    types: [opened, reopened]\n" + base_verify_body,
                r"types omits ordinary PR activity type",
            ),
            (
                "pr_conflicting_branches_and_ignore",
                "on:\n  pull_request:\n    branches: [main]\n    branches-ignore: [release]\n"
                + base_verify_body,
                r"cannot combine 'branches' and 'branches-ignore'",
            ),
            (
                "pr_inline_flow_mapping_rejected",
                "on:\n  pull_request: {branches: [release]}\n" + base_verify_body,
                r"inline/flow YAML form not allowed",
            ),
            (
                "missing_job_timeout",
                base_verify.replace("    timeout-minutes: 15\n", "", 1),
                r"missing explicit timeout-minutes budget",
            ),
            (
                "job_timeout_1m_inadequate",
                base_verify.replace("timeout-minutes: 15", "timeout-minutes: 1", 1),
                r"below the maintained minimum execution budget",
            ),
            (
                "job_timeout_9m_inadequate",
                base_verify.replace("timeout-minutes: 15", "timeout-minutes: 9", 1),
                r"below the maintained minimum execution budget",
            ),
            (
                "job_timeout_16m_over_signed_contract",
                base_verify.replace("timeout-minutes: 15", "timeout-minutes: 16", 1),
                r"exceeds the maintained maximum execution budget",
            ),
            (
                "job_timeout_30m_over_signed_contract",
                base_verify.replace("timeout-minutes: 15", "timeout-minutes: 30", 1),
                r"exceeds the maintained maximum execution budget",
            ),
            (
                "job_timeout_zero_rejected",
                base_verify.replace("timeout-minutes: 15", "timeout-minutes: 0", 1),
                r"timeout-minutes must be > 0",
            ),
            (
                "job_timeout_expression_rejected",
                base_verify.replace("timeout-minutes: 15", "timeout-minutes: ${{ 15 }}", 1),
                r"expected positive literal timeout-minutes number",
            ),
            (
                "job_timeout_double_quoted_str_rejected",
                base_verify.replace("timeout-minutes: 15", 'timeout-minutes: "15"', 1),
                r"expected unquoted YAML number, got quoted string",
            ),
            (
                "job_timeout_single_quoted_str_rejected",
                base_verify.replace("timeout-minutes: 15", "timeout-minutes: '15'", 1),
                r"expected unquoted YAML number, got quoted string",
            ),
            (
                "step_timeout_double_quoted_str_rejected",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f'      - name: {self.STEP_NAME}\n        timeout-minutes: "10"\n        run: |\n'
                "          bash scripts/check.sh --validate-skill-datasets\n",
                r"expected unquoted YAML number, got quoted string",
            ),
            (
                "step_timeout_float_10_5_rejected",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f"      - name: {self.STEP_NAME}\n        timeout-minutes: 10.5\n        run: |\n"
                "          bash scripts/check.sh --validate-skill-datasets\n",
                r"expected positive YAML integer for steps\.timeout-minutes",
            ),
            (
                "step_timeout_float_10_0_rejected",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f"      - name: {self.STEP_NAME}\n        timeout-minutes: 10.0\n        run: |\n"
                "          bash scripts/check.sh --validate-skill-datasets\n",
                r"expected positive YAML integer for steps\.timeout-minutes",
            ),
            (
                "step_timeout_1m_inadequate",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f"      - name: {self.STEP_NAME}\n        timeout-minutes: 1\n        run: |\n"
                "          bash scripts/check.sh --validate-skill-datasets\n",
                r"effective timeout-minutes .* below the maintained minimum skill-gate",
            ),
            (
                "step_quoted_timeout_4m_inadequate",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f'      - name: {self.STEP_NAME}\n        "timeout-minutes": 4\n        run: |\n'
                "          bash scripts/check.sh --validate-skill-datasets\n",
                r"effective timeout-minutes .* below the maintained minimum skill-gate",
            ),
            (
                "combined_inadequate_job_and_step_budgets",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 1\n    steps:\n"
                f"      - name: {self.STEP_NAME}\n        timeout-minutes: 1\n        run: |\n"
                "          bash scripts/check.sh --validate-skill-datasets\n",
                r"below the maintained minimum execution budget",
            ),
            (
                "combined_absent_pr_and_inadequate_budgets",
                "on:\n  push:\n    branches: [main]\n"
                "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 1\n    steps:\n"
                f"      - name: {self.STEP_NAME}\n        timeout-minutes: 1\n        run: |\n"
                "          bash scripts/check.sh --validate-skill-datasets\n",
                r"does not subscribe to ordinary 'pull_request' event",
            ),
        )
        for label, bad_yaml, err_pattern in reject_cases:
            with self.subTest(reject_case=label):
                with self.assertRaisesRegex(ValueError, err_pattern):
                    self._extract_verify_skill_step(bad_yaml)

        # Representative positive PR event and job/step time-budget fixtures
        positive_trigger_budget_cases = (
            (
                "on_scalar_pr_with_inherited_15m",
                "on: pull_request\n" + base_verify_body,
                "scalar",
                15.0,
                None,
                15.0,
            ),
            (
                "on_flow_list_pr_with_step_cap_6m",
                "on: [push, pull_request]\n"
                "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 12\n    steps:\n"
                f"      - name: {self.STEP_NAME}\n        timeout-minutes: 6\n        run: |\n"
                "          set -euo pipefail\n",
                "flow_list",
                12.0,
                6.0,
                6.0,
            ),
            (
                "on_block_list_pr_same_indent",
                "on:\n- push\n- pull_request\n" + base_verify_body,
                "block_list",
                15.0,
                None,
                15.0,
            ),
            (
                "on_pr_scoped_to_main_and_ignoring_only_readme",
                "on:\n  pull_request:\n    branches: [main,]\n    paths-ignore:\n      - 'README.md'\n"
                "    types: [opened, synchronize, reopened,]\n"
                "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f"      - name: {self.STEP_NAME}\n        timeout-minutes: 10\n        run: |\n"
                "          set -euo pipefail\n",
                "mapping",
                15,
                10,
                10,
            ),
            (
                "on_pr_negated_paths_still_covers_skill_gates",
                "on:\n  pull_request:\n    branches-ignore: ['release/*']\n"
                "    paths: ['**', '!docs/clean-install-registry.md']\n"
                "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 12.5 # <= 15m contract\n"
                "    steps:\n"
                f"      - name: {self.STEP_NAME}\n        timeout-minutes: 15\n        run: |\n"
                "          set -euo pipefail\n",
                "mapping",
                12.5,
                15,
                12.5,
            ),
            (
                "on_pr_explicit_full_coverage_paths_filter",
                "on:\n  pull_request:\n    paths:\n"
                "      - '.github/workflows/**'\n"
                "      - '.agents/**'\n"
                "      - 'plugins/**'\n"
                "      - 'scripts/**'\n"
                "      - 'tests/**'\n"
                "      - 'docs/adrs/**'\n"
                "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f"      - name: {self.STEP_NAME}\n        run: |\n"
                "          set -euo pipefail\n",
                "mapping",
                15,
                None,
                15,
            ),
        )
        for (
            label,
            wf_yaml,
            exp_form,
            exp_job_m,
            exp_step_m,
            exp_eff_m,
        ) in positive_trigger_budget_cases:
            with self.subTest(positive_trigger_budget=label):
                spec = self._extract_verify_skill_step(wf_yaml)
                self.assertTrue(spec["pull_request_scope"]["covers_ordinary_pr"])
                self.assertEqual(spec["pull_request_scope"]["form"], exp_form)
                self.assertEqual(spec["job_timeout_minutes"], exp_job_m)
                self.assertEqual(spec["step_timeout_minutes"], exp_step_m)
                self.assertEqual(spec["effective_step_timeout_minutes"], exp_eff_m)

        # Effective shell & working-directory resolution across workflow, job (pre/post steps), and step scopes
        scope_cases = (
            (
                "step_shell_sh",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f"      - name: {self.STEP_NAME}\n        shell: sh\n        run: |\n"
                "          set -euo pipefail\n",
                "sh",
                ".",
            ),
            (
                "step_quoted_shell_python",
                base_on
                + "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f'      - name: {self.STEP_NAME}\n        "shell": "python"\n        run: |\n'
                "          set -euo pipefail\n",
                "python",
                ".",
            ),
            (
                "workflow_defaults_shell_sh",
                base_on + "defaults:\n  run:\n    shell: sh\n" + base_verify_body,
                "sh",
                ".",
            ),
            (
                "job_defaults_after_steps_wd_docs",
                base_verify + "    defaults:\n      run:\n        working-directory: docs\n",
                "bash",
                "docs",
            ),
            (
                "step_overrides_job_and_workflow_defaults",
                base_on + "defaults:\n  run:\n    shell: sh\n    working-directory: docs\n"
                "jobs:\n  verify:\n    runs-on: ubuntu-latest\n    timeout-minutes: 15\n    steps:\n"
                f"      - name: {self.STEP_NAME}\n"
                "        shell: bash\n"
                "        working-directory: .\n"
                "        run: |\n"
                "          set -euo pipefail\n"
                "    defaults:\n      run:\n        shell: python\n        working-directory: scripts\n",
                "bash",
                ".",
            ),
        )
        for label, wf_yaml, exp_shell, exp_wd in scope_cases:
            with self.subTest(scope_case=label):
                spec = self._extract_verify_skill_step(wf_yaml)
                self.assertEqual(spec["shell"], exp_shell)
                self.assertEqual(spec["working_directory"], exp_wd)

        # Verify runner actually honors effective shell & working-directory (non-bash/wrong-cwd fail honestly)
        real_spec = self._extract_verify_skill_step(CI_WORKFLOW.read_text(encoding="utf-8"))
        with self.subTest(runner_effect="python_shell_syntax_error"):
            proc_py, _ev, _llama, _clean = self._run_hosted_skill_step(
                {**real_spec, "shell": "python"}
            )
            self.assertNotEqual(proc_py.returncode, 0)
            self.assertIn("SyntaxError", proc_py.stderr)

        with self.subTest(runner_effect="wrong_working_directory_fails"):
            proc_wd, _ev, _llama, _clean = self._run_hosted_skill_step(
                {**real_spec, "working_directory": "docs"},
                create_extra_dirs=("docs",),
            )
            self.assertNotEqual(proc_wd.returncode, 0)
            self.assertIn("scripts/check.sh", proc_wd.stderr)

    def test_workflow_parser_preserves_interstitial_comments_and_hash_content(self) -> None:
        """Column-zero and indented YAML comments between jobs/steps/keys preserve identical extraction and literal `#` content."""
        workflow_text = CI_WORKFLOW.read_text(encoding="utf-8")
        baseline = self._extract_verify_skill_step(workflow_text)

        # Confirm literal script body retains both shell comments and `#` inside URL fragment data.
        self.assertIn(
            "# Keep the evaluator release in the existing upstream lifecycle gate.",
            baseline["script"],
        )
        self.assertIn(self.EXPECTED_SKILLSPECTOR_WHEEL, baseline["script"])
        self.assertIn("#sha256=", baseline["script"])

        synthetic_second_job = (
            "\n  synthetic-sibling-job:\n"
            "    name: Synthetic Sibling Job\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - run: echo ok\n"
        )
        workflow_with_sibling = workflow_text.rstrip("\n") + "\n" + synthetic_second_job
        target_job_marker = "\n  synthetic-sibling-job:\n"
        self.assertIn(target_job_marker, workflow_with_sibling)
        target_step_marker = f"\n      - name: {self.STEP_NAME}\n"
        self.assertIn(target_step_marker, workflow_with_sibling)

        benign_variants = (
            (
                "col0_comment_between_jobs",
                workflow_with_sibling.replace(
                    target_job_marker,
                    "\n# Benign column-zero comment between verify and synthetic-sibling-job.\n"
                    "  synthetic-sibling-job:\n",
                    1,
                ),
            ),
            (
                "indented_comment_between_jobs",
                workflow_with_sibling.replace(
                    target_job_marker,
                    "\n  # Benign indented comment between jobs.\n  synthetic-sibling-job:\n",
                    1,
                ),
            ),
            (
                "col0_comment_before_target_step",
                workflow_with_sibling.replace(
                    target_step_marker,
                    "\n# Benign column-zero comment before governed skill step.\n"
                    f"      - name: {self.STEP_NAME}\n",
                    1,
                ),
            ),
            (
                "col0_comments_across_on_job_and_jobs",
                workflow_with_sibling.replace(
                    "\n  pull_request:\n",
                    "\n# Column-zero comment inside on:\n  pull_request:\n",
                    1,
                )
                .replace(
                    "\n    timeout-minutes: 15\n",
                    "\n# Column-zero comment inside jobs.verify:\n    timeout-minutes: 15\n",
                    1,
                )
                .replace(
                    target_job_marker,
                    "\n# Column-zero comment between jobs.\n  synthetic-sibling-job:\n",
                    1,
                ),
            ),
            (
                "col0_comment_after_target_step_before_sibling_step",
                workflow_with_sibling.replace(
                    target_job_marker,
                    "\n# Column-zero comment after target literal block scalar.\n"
                    "      - name: Trailing benign step\n"
                    "        run: echo ok\n"
                    "\n# Column-zero comment before sibling job.\n"
                    "  synthetic-sibling-job:\n",
                    1,
                ),
            ),
        )
        for label, variant_yaml in benign_variants:
            with self.subTest(comment_variant=label):
                parsed = self._extract_verify_skill_step(variant_yaml)
                self.assertEqual(
                    parsed["script"].encode("utf-8"), baseline["script"].encode("utf-8")
                )
                self.assertEqual(parsed["shell"], baseline["shell"])
                self.assertEqual(parsed["working_directory"], baseline["working_directory"])
                self.assertEqual(parsed["runs_on"], baseline["runs_on"])
                self.assertEqual(parsed["job_timeout_minutes"], baseline["job_timeout_minutes"])
                self.assertEqual(parsed["step_timeout_minutes"], baseline["step_timeout_minutes"])
                self.assertEqual(
                    parsed["effective_step_timeout_minutes"],
                    baseline["effective_step_timeout_minutes"],
                )
                self.assertEqual(parsed["pull_request_scope"], baseline["pull_request_scope"])

        # Data containing `#` in quoted and unquoted scalars keeps intended content, while invalid
        # indentation after a column-zero comment still fails closed.
        self.assertEqual(self._parse_yaml_scalar('"Step #1"', context="test"), "Step #1")
        self.assertEqual(
            self._parse_yaml_scalar("'url#sha256=abc'", context="test"), "url#sha256=abc"
        )
        self.assertEqual(
            self._parse_yaml_scalar("pkg#fragment # trailing comment", context="test"),
            "pkg#fragment",
        )
        bad_indent_after_comment = workflow_with_sibling.replace(
            target_job_marker,
            "\n# Column-zero comment before misindented sibling.\n   synthetic-sibling-job:\n",
            1,
        )
        with self.assertRaises(ValueError):
            self._extract_verify_skill_step(bad_indent_after_comment)

    def test_tracked_skill_gate_path_discovery_and_actionlint_yaml_parity(self) -> None:
        """Skill-gate path discovery derives tracked inputs from scripts/check.sh cleanly in git & source-archive layouts; parser matches pinned Actionlint 1.7.12 on timeout types, YAML 1.2 nulls, and flow commas."""
        # 1. Verify live revision discovery covers all 4 maintained skill dirs (SKILL.md + evals/evals.json)
        #    and supporting gate inputs, matching scripts/check.sh and scripts/evaluate_skills.py.
        skill_dirs = self._parse_check_sh_skill_dirs(REPO_ROOT)
        self.assertEqual(list(skill_dirs), TestTier3Gate._expected_skill_dirs())
        eval_mod = TestEvaluateSkills._load_module()
        discovered = self._required_skill_gate_paths(REPO_ROOT)
        for rel_dir in skill_dirs:
            self.assertIn(f"{rel_dir}/SKILL.md", discovered)
            self.assertIn(f"{rel_dir}/evals/evals.json", discovered)
        for supporting in (
            self.WORKFLOW_REL_PATH,
            "scripts/check.sh",
            "scripts/evaluate_skills.py",
            eval_mod.ADR.relative_to(REPO_ROOT).as_posix(),
            eval_mod.BASELINE.relative_to(REPO_ROOT).as_posix(),
            "tests/test_manifest_v2.py",
            "plugins/agy-sota-practice/skills/cross-session-handoff/references/dispatch.md",
            "plugins/agy-sota-practice/skills/cross-session-handoff/scripts/dispatch_route.py",
            "plugins/agy-sota-practice/skills/cross-session-handoff/scripts/seal_checkpoint.py",
        ):
            self.assertIn(supporting, discovered)
        self.assertFalse(any(p.endswith("trigger_evals.json") for p in discovered))
        for rel in discovered:
            self.assertTrue((REPO_ROOT / rel).is_file(), msg=f"discovered path missing: {rel}")

        # 2. Verify git checkout excludes untracked files while clean source-archive fallback works without .git.
        git_bin = shutil.which("git")
        self.assertIsNotNone(git_bin, msg="git must be available on PATH")
        assert git_bin is not None
        with tempfile.TemporaryDirectory(prefix="skill_paths_discovery_") as td:
            root = Path(td)
            archive_root = root / "archive"
            git_root = root / "git_repo"
            for rel in discovered:
                for base in (archive_root, git_root):
                    dst = base / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(REPO_ROOT / rel, dst)

            # Clean source archive (no .git directory) yields the identical maintained path set.
            archive_paths = self._required_skill_gate_paths(archive_root)
            self.assertEqual(archive_paths, discovered)

            # Real git checkout with an untracked scratch file inside a maintained skill dir ignores it.
            subprocess.run([git_bin, "init", "-q", str(git_root)], check=True)
            subprocess.run([git_bin, "-C", str(git_root), "add", "."], check=True)
            untracked = (
                git_root / "plugins/agy-sota-practice/skills/adr-madr4-review/untracked-scratch.md"
            )
            untracked.write_text("scratch\n", encoding="utf-8")
            git_paths = self._required_skill_gate_paths(git_root)
            self.assertEqual(git_paths, discovered)
            self.assertNotIn(
                "plugins/agy-sota-practice/skills/adr-madr4-review/untracked-scratch.md",
                git_paths,
            )

        # 3. Pinned Actionlint 1.7.12 parity for timeout types, YAML 1.2 Core Null spellings,
        #    and optional trailing flow-sequence commas.
        actionlint_bin = shutil.which("actionlint")
        self.assertIsNotNone(actionlint_bin, msg="pinned actionlint must be available on PATH")
        assert actionlint_bin is not None
        ver_out = subprocess.check_output([actionlint_bin, "-version"], text=True)
        self.assertIn("1.7.12", ver_out)

        wf_template = (
            "name: Test\n"
            "{on_block}"
            "jobs:\n"
            "  verify:\n"
            "    runs-on: ubuntu-latest\n"
            "    timeout-minutes: {job_timeout}\n"
            "    steps:\n"
            f"      - name: {self.STEP_NAME}\n"
            "{step_extra}"
            "        run: |\n"
            "          echo ok\n"
        )
        default_on = "on:\n  pull_request:\n"
        # (label, on_block, job_timeout, step_extra, actionlint_accepts, extractor_accepts)
        parity_cases = (
            ("job_int_15", default_on, "15", "", True, True),
            ("job_float_12_5", default_on, "12.5", "", True, True),
            ("job_quoted_double_15", default_on, '"15"', "", False, False),
            ("job_quoted_single_15", default_on, "'15'", "", False, False),
            ("job_zero", default_on, "0", "", False, False),
            ("job_over_signed_15m_cap", default_on, "16", "", True, False),
            ("step_int_10", default_on, "15", "        timeout-minutes: 10\n", True, True),
            (
                "step_quoted_double_10",
                default_on,
                "15",
                '        timeout-minutes: "10"\n',
                False,
                False,
            ),
            (
                "step_quoted_single_10",
                default_on,
                "15",
                "        timeout-minutes: '10'\n",
                False,
                False,
            ),
            ("step_zero", default_on, "15", "        timeout-minutes: 0\n", False, False),
            # GitHub's steps.timeout-minutes contract requires positive integers; Actionlint accepts floats.
            (
                "step_float_10_5_github_int_rule",
                default_on,
                "15",
                "        timeout-minutes: 10.5\n",
                True,
                False,
            ),
            (
                "step_float_10_0_github_int_rule",
                default_on,
                "15",
                "        timeout-minutes: 10.0\n",
                True,
                False,
            ),
            # YAML 1.2 Core Schema §10.2.1.1 Null spellings & empty mapping on pull_request
            ("pr_null_lower", "on:\n  pull_request: null\n", "15", "", True, True),
            ("pr_Null_title", "on:\n  pull_request: Null\n", "15", "", True, True),
            ("pr_NULL_upper", "on:\n  pull_request: NULL\n", "15", "", True, True),
            ("pr_tilde", "on:\n  pull_request: ~\n", "15", "", True, True),
            ("pr_empty_map", "on:\n  pull_request: {}\n", "15", "", True, True),
            ("pr_quoted_null_rejected", 'on:\n  pull_request: "null"\n', "15", "", False, False),
            ("pr_mixed_case_nUlL_rejected", "on:\n  pull_request: nUlL\n", "15", "", False, False),
            # YAML 1.2.2 §7.4.1 optional trailing flow-sequence comma vs invalid empty elements
            ("on_flow_trailing_comma", "on: [push, pull_request,]\n", "15", "", True, True),
            (
                "branches_flow_trailing_comma",
                "on:\n  pull_request:\n    branches: [main,]\n",
                "15",
                "",
                True,
                True,
            ),
            (
                "on_flow_double_comma_rejected",
                "on: [push,, pull_request]\n",
                "15",
                "",
                False,
                False,
            ),
            (
                "branches_only_comma_rejected",
                "on:\n  pull_request:\n    branches: [,]\n",
                "15",
                "",
                False,
                False,
            ),
            (
                "branches_empty_list_rejected",
                "on:\n  pull_request:\n    branches: []\n",
                "15",
                "",
                False,
                False,
            ),
        )
        with tempfile.TemporaryDirectory(prefix="actionlint_yaml_parity_") as td:
            for (
                label,
                on_block,
                job_timeout,
                step_extra,
                exp_actionlint_ok,
                exp_extractor_ok,
            ) in parity_cases:
                with self.subTest(yaml_parity=label):
                    yaml_text = wf_template.format(
                        on_block=on_block, job_timeout=job_timeout, step_extra=step_extra
                    )
                    wf_file = Path(td) / f"{label}.yml"
                    wf_file.write_text(yaml_text, encoding="utf-8")
                    al_proc = subprocess.run(
                        [actionlint_bin, str(wf_file)],
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    self.assertEqual(
                        al_proc.returncode == 0,
                        exp_actionlint_ok,
                        msg=f"{label}: actionlint rc={al_proc.returncode}: {al_proc.stdout}{al_proc.stderr}",
                    )
                    if exp_extractor_ok:
                        spec = self._extract_verify_skill_step(yaml_text)
                        self.assertTrue(spec["pull_request_scope"]["covers_ordinary_pr"])
                    else:
                        with self.assertRaises(ValueError):
                            self._extract_verify_skill_step(yaml_text)

    def test_hosted_pr_step_reachability_contract(self) -> None:
        """Data-only hosted PR reachability verifier binds independent PR/base/head/run/attempt/job identity and ordered complete predecessors through step 22 while retaining post-job #40..#45 numbering."""
        real_spec = self._extract_verify_skill_step(CI_WORKFLOW.read_text(encoding="utf-8"))
        self.assertGreater(len(real_spec["preceding_step_names"]), 0)
        self.assertTrue(all(isinstance(s, str) and s for s in real_spec["preceding_step_names"]))

        # Exact ordered workflow predecessors for the frozen public GitHub record (run 47684510478 /
        # job 146192913729, head 80ec618c), bound independently outside the record under test so
        # this data-only contract stays decoupled from future benign workflow step additions.
        expected_preceding_wf = (
            "Harden runner egress telemetry",
            "Checkout repository",
            "Set up Python 3.12",
            "Set up uv",
            "Set up mise pinned CLI tools",
            "Verify sealed manifest (18/18 gates, double determinism run)",
            "Run stdlib unittest suite (zero-skip, >=109 tests, Gate 2 parity)",
            "Run zero-secret ecosystem hygiene audit (Gate 3 parity)",
            "Run ast-grep structural ban scan",
            "Run Ruff lint and format checks",
            "Run ty static type checker",
            "Run ShellCheck on repository shell scripts",
            "Run Gitleaks secret scan (git history + working tree)",
            "Generate Syft CycloneDX SBOM + pyproject.toml Python pins and scan with OSV-Scanner",
            "Run Zizmor GitHub Actions security audit (--strict-collection, all workflows)",
            "Run actionlint workflow syntax check via prek",
            "Check pinned Actions against their official upstreams (zizmor online audits)",
            "Check live lifecycle of pinned Actions and exact uvx tools (GitHub and PyPI APIs)",
            "Validate Zensical TOML and build docs portal strictly (temp-staged)",
        )

        # Public, field-limited GitHub Actions PR run record modeled verbatim on run 47684510478 /
        # job 146192913729 (PR #65, base main 9e4c3e3a, head 80ec618c, attempt 1, 21 predecessors
        # through target step 22, legitimate post-job cleanup steps 40..45, and sibling job 146192913887).
        expected_binding: dict[str, Any] = {
            "expected_pr_number": 65,
            "expected_base_ref": "main",
            "expected_base_sha": "9e4c3e3aa46668dd32c0f9e14f3b9ce798a2dc06",
            "expected_head_sha": "80ec618c2ea9a545246dfe33bad56bb093aa6a3d",
            "expected_run_id": 47684510478,
            "expected_run_attempt": 1,
            "expected_job_id": 146192913729,
            "expected_preceding_workflow_steps": expected_preceding_wf,
        }

        def _step(num: int, name: str, start: str, end: str) -> dict[str, Any]:
            return {
                "name": name,
                "status": "completed",
                "conclusion": "success",
                "number": num,
                "started_at": f"2026-12-06T{start}Z",
                "completed_at": f"2026-12-06T{end}Z",
            }

        def _make_pr_run() -> dict[str, Any]:
            return {
                "id": 47684510478,
                "run_attempt": 1,
                "event": "pull_request",
                "head_sha": "80ec618c2ea9a545246dfe33bad56bb093aa6a3d",
                "path": self.WORKFLOW_REL_PATH,
                "status": "completed",
                "conclusion": "success",
                "pull_requests": [
                    {
                        "number": 65,
                        "base": {
                            "ref": "main",
                            "sha": "9e4c3e3aa46668dd32c0f9e14f3b9ce798a2dc06",
                        },
                        "head": {
                            "ref": "test/agy-pr63-regression-gates",
                            "sha": "80ec618c2ea9a545246dfe33bad56bb093aa6a3d",
                        },
                    }
                ],
                "jobs": [
                    {
                        "id": 146192913729,
                        "run_id": 47684510478,
                        "run_attempt": 1,
                        "head_sha": "80ec618c2ea9a545246dfe33bad56bb093aa6a3d",
                        "name": self.VERIFY_JOB_NAME,
                        "status": "completed",
                        "conclusion": "success",
                        "started_at": "2026-12-06T18:19:19Z",
                        "completed_at": "2026-12-06T18:24:44Z",
                        "steps": [
                            _step(1, "Set up job", "18:19:19", "18:19:21"),
                            _step(2, "Pre Harden runner egress telemetry", "18:19:21", "18:19:26"),
                            _step(3, expected_preceding_wf[0], "18:19:26", "18:19:26"),
                            _step(4, expected_preceding_wf[1], "18:19:26", "18:19:27"),
                            _step(5, expected_preceding_wf[2], "18:19:27", "18:19:27"),
                            _step(6, expected_preceding_wf[3], "18:19:27", "18:19:32"),
                            _step(7, expected_preceding_wf[4], "18:19:32", "18:19:34"),
                            _step(8, expected_preceding_wf[5], "18:19:34", "18:19:35"),
                            _step(9, expected_preceding_wf[6], "18:19:35", "18:21:41"),
                            _step(10, expected_preceding_wf[7], "18:21:41", "18:21:41"),
                            _step(11, expected_preceding_wf[8], "18:21:41", "18:21:41"),
                            _step(12, expected_preceding_wf[9], "18:21:41", "18:21:41"),
                            _step(13, expected_preceding_wf[10], "18:21:41", "18:21:42"),
                            _step(14, expected_preceding_wf[11], "18:21:42", "18:21:42"),
                            _step(15, expected_preceding_wf[12], "18:21:42", "18:21:43"),
                            _step(16, expected_preceding_wf[13], "18:21:43", "18:21:45"),
                            _step(17, expected_preceding_wf[14], "18:21:45", "18:21:46"),
                            _step(18, expected_preceding_wf[15], "18:21:46", "18:21:46"),
                            _step(19, expected_preceding_wf[16], "18:21:46", "18:21:47"),
                            _step(20, expected_preceding_wf[17], "18:21:47", "18:21:53"),
                            _step(21, expected_preceding_wf[18], "18:21:53", "18:21:55"),
                            _step(22, self.STEP_NAME, "18:21:55", "18:24:38"),
                            _step(40, "Post Set up mise pinned CLI tools", "18:24:38", "18:24:38"),
                            _step(41, "Post Set up uv", "18:24:38", "18:24:38"),
                            _step(42, "Post Set up Python 3.12", "18:24:38", "18:24:38"),
                            _step(43, "Post Checkout repository", "18:24:38", "18:24:39"),
                            _step(
                                44, "Post Harden runner egress telemetry", "18:24:39", "18:24:40"
                            ),
                            _step(45, "Complete job", "18:24:40", "18:24:40"),
                        ],
                    },
                    {
                        "id": 146192913887,
                        "run_id": 47684510478,
                        "run_attempt": 1,
                        "head_sha": "80ec618c2ea9a545246dfe33bad56bb093aa6a3d",
                        "name": "Canonical Org AGY SOTA Practice Gate / AGY SOTA Practice & Supply-Chain Gate",
                        "status": "completed",
                        "conclusion": "success",
                        "started_at": "2026-12-06T18:19:19Z",
                        "completed_at": "2026-12-06T18:19:32Z",
                        "steps": [_step(1, "Set up job", "18:19:19", "18:19:20")],
                    },
                ],
            }

        summary = self._verify_hosted_pr_step_reachability(_make_pr_run(), **expected_binding)
        self.assertEqual(summary["run_id"], 47684510478)
        self.assertEqual(summary["run_attempt"], 1)
        self.assertEqual(summary["pr_number"], 65)
        self.assertEqual(summary["job_id"], 146192913729)
        self.assertEqual(summary["job_duration_seconds"], 325.0)
        self.assertEqual(summary["step_duration_seconds"], 163.0)
        self.assertEqual(summary["step_number"], 22)
        self.assertEqual(summary["preceding_steps_succeeded"], 21)
        self.assertEqual(summary["post_step_numbers"], [40, 41, 42, 43, 44, 45])

        def _mut(mutator: Any) -> dict[str, Any]:
            rec = _make_pr_run()
            mutator(rec)
            return rec

        def _prev_fail_skipped(rec: dict[str, Any]) -> None:
            rec["conclusion"] = "failure"
            rec["jobs"][0]["conclusion"] = "failure"
            rec["jobs"][0]["steps"][20]["conclusion"] = "failure"
            rec["jobs"][0]["steps"][21]["conclusion"] = "skipped"
            rec["jobs"][0]["steps"][21]["started_at"] = None
            rec["jobs"][0]["steps"][21]["completed_at"] = None

        def _erase_and_renumber(rec: dict[str, Any]) -> None:
            steps = rec["jobs"][0]["steps"]
            steps.pop(8)
            for idx, s in enumerate(steps):
                if s["number"] <= 22:
                    s["number"] = idx + 1

        def _swap_predecessors(rec: dict[str, Any]) -> None:
            steps = rec["jobs"][0]["steps"]
            steps[7]["name"], steps[8]["name"] = steps[8]["name"], steps[7]["name"]

        negative_reachability_cases = (
            # Independent identity mismatches
            (
                "wrong_run_id",
                _mut(lambda r: r.__setitem__("id", 99999999999)),
                r"hosted run ID mismatch",
            ),
            (
                "wrong_run_attempt",
                _mut(lambda r: r.__setitem__("run_attempt", 2)),
                r"hosted run_attempt mismatch",
            ),
            (
                "wrong_run_head_sha",
                _mut(lambda r: r.__setitem__("head_sha", "0" * 40)),
                r"hosted run head_sha mismatch",
            ),
            (
                "wrong_workflow_path",
                _mut(lambda r: r.__setitem__("path", ".github/workflows/other.yml")),
                r"workflow path mismatch",
            ),
            (
                "push_event_not_pr",
                _mut(lambda r: r.__setitem__("event", "push")),
                r"requires ordinary 'pull_request' event",
            ),
            (
                "wrong_pr_number",
                _mut(lambda r: r["pull_requests"][0].__setitem__("number", 99)),
                r"must bind exactly 1 PR #65",
            ),
            (
                "missing_pull_requests",
                _mut(lambda r: r.__setitem__("pull_requests", [])),
                r"missing pull_requests list",
            ),
            (
                "wrong_base_ref",
                _mut(lambda r: r["pull_requests"][0]["base"].__setitem__("ref", "release")),
                r"base\.ref mismatch",
            ),
            (
                "wrong_base_sha",
                _mut(lambda r: r["pull_requests"][0]["base"].__setitem__("sha", "1" * 40)),
                r"base\.sha mismatch",
            ),
            (
                "wrong_pr_head_sha",
                _mut(lambda r: r["pull_requests"][0]["head"].__setitem__("sha", "2" * 40)),
                r"PR head\.sha mismatch",
            ),
            (
                "wrong_job_id",
                _mut(lambda r: r["jobs"][0].__setitem__("id", 111111111111)),
                r"target job id mismatch",
            ),
            (
                "wrong_job_run_id",
                _mut(lambda r: r["jobs"][0].__setitem__("run_id", 11111111111)),
                r"target job run_id mismatch",
            ),
            (
                "wrong_job_attempt",
                _mut(lambda r: r["jobs"][0].__setitem__("run_attempt", 2)),
                r"target job run_attempt mismatch",
            ),
            (
                "wrong_job_head_sha",
                _mut(lambda r: r["jobs"][0].__setitem__("head_sha", "3" * 40)),
                r"target job head_sha mismatch",
            ),
            (
                "green_sibling_job_only",
                _mut(lambda r: r.__setitem__("jobs", [r["jobs"][1]])),
                r"must contain exactly 1 .* job, found 0",
            ),
            # Predecessor completeness, ordering, anti-erasure, anti-renumbering & type checks
            (
                "erased_predecessor_step9",
                _mut(lambda r: r["jobs"][0]["steps"].pop(8)),
                r"incomplete or non-contiguous step sequence",
            ),
            (
                "erased_and_renumbered_step9",
                _mut(_erase_and_renumber),
                r"unexpected or out-of-order preceding step",
            ),
            (
                "reordered_predecessor_steps",
                _mut(_swap_predecessors),
                r"unexpected or out-of-order preceding step",
            ),
            (
                "truncated_step_sequence",
                _mut(
                    lambda r: r["jobs"][0].__setitem__(
                        "steps",
                        [
                            r["jobs"][0]["steps"][0],
                            r["jobs"][0]["steps"][20],
                            r["jobs"][0]["steps"][21],
                        ],
                    )
                ),
                r"incomplete or non-contiguous step sequence",
            ),
            (
                "step_number_bool_rejected",
                _mut(lambda r: r["jobs"][0]["steps"][20].__setitem__("number", True)),
                r"expected positive integer",
            ),
            (
                "step_number_str_rejected",
                _mut(lambda r: r["jobs"][0]["steps"][20].__setitem__("number", "21")),
                r"expected positive integer",
            ),
            (
                "step_number_float_rejected",
                _mut(lambda r: r["jobs"][0]["steps"][20].__setitem__("number", 21.0)),
                r"expected positive integer",
            ),
            (
                "duplicate_step_number",
                _mut(lambda r: r["jobs"][0]["steps"][20].__setitem__("number", 20)),
                r"must be strictly increasing",
            ),
            # Preceding failure, skipped/failed/absent target, and timestamp bounds
            (
                "preceding_step_failed_skips_target",
                _mut(_prev_fail_skipped),
                r"not completed/success",
            ),
            (
                "preceding_step_failed_even_if_target_forced",
                _mut(lambda r: r["jobs"][0]["steps"][20].__setitem__("conclusion", "failure")),
                r"preceding step #21 .* did not execute and succeed",
            ),
            (
                "target_step_skipped_in_green_job",
                _mut(
                    lambda r: (
                        r["jobs"][0]["steps"][21].__setitem__("conclusion", "skipped"),
                        r["jobs"][0]["steps"][21].__setitem__("started_at", None),
                        r["jobs"][0]["steps"][21].__setitem__("completed_at", None),
                    )
                ),
                r"target step .* did not execute and succeed",
            ),
            (
                "target_step_failed",
                _mut(lambda r: r["jobs"][0]["steps"][21].__setitem__("conclusion", "failure")),
                r"target step .* did not execute and succeed",
            ),
            (
                "target_step_absent",
                _mut(lambda r: r["jobs"][0]["steps"].pop(21)),
                r"must contain exactly 1 .* step, found 0",
            ),
            (
                "target_step_missing_completed_at",
                _mut(lambda r: r["jobs"][0]["steps"][21].__setitem__("completed_at", None)),
                r"missing ISO-8601 UTC timestamp",
            ),
            (
                "target_step_inverted_timestamps",
                _mut(
                    lambda r: (
                        r["jobs"][0]["steps"][21].__setitem__("started_at", "2026-12-06T18:24:38Z"),
                        r["jobs"][0]["steps"][21].__setitem__(
                            "completed_at", "2026-12-06T18:21:55Z"
                        ),
                    )
                ),
                r"completed_at precedes started_at",
            ),
            (
                "predecessor_ts_overlaps_target",
                _mut(
                    lambda r: r["jobs"][0]["steps"][20].__setitem__(
                        "completed_at", "2026-12-06T18:22:00Z"
                    )
                ),
                r"started_at precedes prior step completed_at",
            ),
            (
                "target_ts_exceeds_job_completed_at",
                _mut(
                    lambda r: r["jobs"][0]["steps"][21].__setitem__(
                        "completed_at", "2026-12-06T18:24:50Z"
                    )
                ),
                r"outside enclosing job timestamps",
            ),
        )
        for label, payload, err_pattern in negative_reachability_cases:
            with self.subTest(reachability_control=label):
                with self.assertRaisesRegex(ValueError, err_pattern):
                    self._verify_hosted_pr_step_reachability(payload, **expected_binding)


class TestEvaluateSkills(unittest.TestCase):
    _UNSET: Any = object()

    @staticmethod
    def _load_module():
        mod_path = REPO_ROOT / "scripts" / "evaluate_skills.py"
        spec = importlib.util.spec_from_file_location("evaluate_skills_under_test", mod_path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    @classmethod
    def _run_tier1_fixture_detailed(
        cls,
        module,
        name: str,
        expected: int,
        inspected: int,
        *,
        partial: bool,
        total_skipped: object = 0,
        omit_total_skipped: bool = False,
        eval_stdout: str = "",
        eval_stderr: str = "",
        scan_stderr: str = "",
        write_report: bool = True,
        version: str = "1.4.0",
        scanner_version: str = "2.13.7",
        high: int = 0,
        critical: int = 0,
        kept_issues: int = 0,
        eval_rc: int | None = None,
        scan_rc: int | None = None,
        ledger_exceptions: list[dict[str, str]] | None = None,
        extra_results: list[dict[str, object]] | None = None,
        coverage_status: str | None = None,
        total_components: int | None = None,
        entirely_uninspected: int = 0,
        partially_inspected: int | None = None,
        execution_successful: object = True,
        overall_status: str | None = None,
        overall_passed: object = _UNSET,
        total_errors: object = _UNSET,
        incomplete_scans: list[str] | None = None,
        legacy_errors: list[str] | None = None,
        include_security_row: bool = True,
        raw_scan_stdout: str | None = None,
    ) -> tuple[bool, str, str, dict[str, object], list[list[str]]]:
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            (work / name).mkdir()
            (work / "skills" / name).mkdir(parents=True)
            results_list: list[dict[str, object]] = []
            if include_security_row:
                results_list.append(
                    {
                        "validator": "Security Scan",
                        "passed": not partial,
                        "skipped": False,
                        "scanners": {"skillspector": scanner_version},
                        "skillspector_applicability": {"kept_issues": kept_issues},
                        "legacy": {
                            "errors": (
                                legacy_errors
                                if legacy_errors is not None
                                else (
                                    ["skillspector reports incomplete analysis (status 'partial')"]
                                    if partial
                                    else []
                                )
                            )
                        },
                    }
                )
            if extra_results:
                results_list.extend(extra_results)
            rep: dict[str, object] = {
                "version": version,
                "overall_status": (
                    overall_status
                    if overall_status is not None
                    else ("incomplete" if partial else "passed")
                ),
                "overall_passed": (
                    (not partial) if overall_passed is cls._UNSET else overall_passed
                ),
                "total_errors": (1 if partial else 0)
                if total_errors is cls._UNSET
                else total_errors,
                "incomplete_scans": (
                    incomplete_scans
                    if incomplete_scans is not None
                    else (["skillspector"] if partial else [])
                ),
                "severity_counts": {"critical": critical, "high": high, "medium": 0, "low": 0},
                "results": results_list,
            }
            if not omit_total_skipped:
                rep["total_skipped"] = total_skipped
            if write_report:
                (work / name / "skillevaluator-tier1.json").write_text(
                    json.dumps(rep), encoding="utf-8"
                )
            exceptions = (
                ledger_exceptions
                if ledger_exceptions is not None
                else [
                    {"reason_code": "static_parse_limit"}
                    for _ in range(max(0, expected - inspected))
                ]
            )
            scan_out = (
                raw_scan_stdout
                if raw_scan_stdout is not None
                else json.dumps(
                    {
                        "analysis_completeness": {
                            "status": (
                                coverage_status
                                if coverage_status is not None
                                else ("partial" if partial else "complete")
                            ),
                            "total_components": (
                                expected if total_components is None else total_components
                            ),
                            "fully_inspected_files": inspected,
                            "entirely_uninspected_files": entirely_uninspected,
                            "partially_inspected_files": (
                                expected - inspected
                                if partially_inspected is None
                                else partially_inspected
                            ),
                            "execution_successful": execution_successful,
                            "ledger_exceptions": exceptions,
                        }
                    }
                )
            )
            resolved_eval_rc = (
                eval_rc if eval_rc is not None else (1 if partial else (0 if write_report else 2))
            )
            resolved_scan_rc = scan_rc if scan_rc is not None else (0 if write_report else 1)
            calls = [
                subprocess.CompletedProcess(
                    args=["skillevaluator"],
                    returncode=resolved_eval_rc,
                    stdout=eval_stdout,
                    stderr=eval_stderr,
                ),
                subprocess.CompletedProcess(
                    args=["skillspector"],
                    returncode=resolved_scan_rc,
                    stdout=scan_out if write_report or raw_scan_stdout is not None else "",
                    stderr=scan_stderr,
                ),
            ]
            out_buf, err_buf = io.StringIO(), io.StringIO()
            with (
                mock.patch.object(module.subprocess, "run", side_effect=calls) as mrun,
                contextlib.redirect_stdout(out_buf),
                contextlib.redirect_stderr(err_buf),
            ):
                ok = module.tier1(work, name, expected)
            first_kwargs = dict(mrun.call_args_list[0].kwargs)
            invoked_cmds = [list(c.args[0]) for c in mrun.call_args_list]
            return ok, out_buf.getvalue(), err_buf.getvalue(), first_kwargs, invoked_cmds

    @classmethod
    def _run_tier1_fixture(
        cls,
        module,
        name: str,
        expected: int,
        inspected: int,
        **kwargs: Any,
    ) -> tuple[bool, str, str, dict[str, object]]:
        ok, out, err, first_kwargs, _cmds = cls._run_tier1_fixture_detailed(
            module, name, expected, inspected, **kwargs
        )
        return ok, out, err, first_kwargs

    def test_tier1_enforces_zero_total_skipped_on_passed_and_known_partial(self) -> None:
        module = self._load_module()
        for name, expected, inspected, partial in (
            ("sota-convergence-audit", 2, 2, False),
            ("security-audit", 20, 15, True),
            ("systematic-debugging", 6, 4, True),
        ):
            ok, out, err, kwargs = self._run_tier1_fixture(
                module, name, expected, inspected, partial=partial, total_skipped=0
            )
            self.assertTrue(ok, msg=f"{name}: {out}{err}")
            self.assertEqual(err, "", msg=f"{name} emitted unexpected stderr: {err!r}")
            self.assertTrue(kwargs.get("capture_output"))
            self.assertNotEqual(kwargs.get("stderr"), subprocess.DEVNULL)
            for bad_skipped, omit in ((1, False), (False, False), (None, True)):
                ok_bad, _out_bad, err_bad, _ = self._run_tier1_fixture(
                    module,
                    name,
                    expected,
                    inspected,
                    partial=partial,
                    total_skipped=bad_skipped,
                    omit_total_skipped=omit,
                )
                self.assertFalse(ok_bad, msg=f"{name} accepted total_skipped={bad_skipped!r}")
                self.assertIn(f"[DIAG] Tier 1 {name}:", err_bad)

    def test_tier1_emits_bounded_failure_diagnostics(self) -> None:
        module = self._load_module()
        ok, out, err, kwargs = self._run_tier1_fixture(
            module,
            "broken-skill",
            2,
            0,
            partial=False,
            write_report=False,
            eval_stderr="skillevaluator exploded on schema",
            scan_stderr="skillspector crashed",
        )
        self.assertFalse(ok)
        self.assertTrue(kwargs.get("capture_output"))
        self.assertIn("Tier 1 broken-skill: ERROR;", out)
        self.assertIn("[DIAG] Tier 1 broken-skill:", err)
        self.assertIn("skillevaluator exploded on schema", err)
        self.assertIn("skillspector crashed", err)

    def test_direct_empty_repo_skills_and_prerequisites_fail_closed(self) -> None:
        module = self._load_module()
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError, "at least one repository skill path"):
                module.stage_skills(Path(td), [])
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "evaluate_skills.py")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("at least one repository skill path is required", proc.stderr)

        with mock.patch.object(
            module.shutil,
            "which",
            side_effect=lambda exe: "/usr/bin/x" if exe == "skillevaluator" else None,
        ):
            with self.assertRaisesRegex(ValueError, "missing required executable.*skillspector"):
                module.check_prerequisites()

        with mock.patch.object(
            module.shutil,
            "which",
            side_effect=lambda exe: "/usr/bin/x" if exe == "skillspector" else None,
        ):
            with self.assertRaisesRegex(ValueError, "missing required executable.*skillevaluator"):
                module.check_prerequisites()

        with mock.patch.object(module.shutil, "which", return_value=None):
            with self.assertRaisesRegex(
                ValueError, "missing required executable.*skillevaluator, skillspector"
            ):
                module.check_prerequisites()

        with (
            mock.patch.object(module.shutil, "which", return_value="/usr/bin/ok"),
            mock.patch.object(
                module.socket,
                "create_connection",
                side_effect=ConnectionRefusedError("refused"),
            ),
        ):
            with self.assertRaisesRegex(ValueError, "local bge-small embedding server"):
                module.check_prerequisites()

        with (
            mock.patch.object(module.shutil, "which", return_value="/usr/bin/ok"),
            mock.patch.object(
                module.socket,
                "create_connection",
                return_value=contextlib.nullcontext(),
            ) as mconn,
        ):
            module.check_prerequisites()
            mconn.assert_called_once_with(("127.0.0.1", 18085), timeout=2)

    def test_tier1_enforces_severities_pins_returns_and_exact_partial_bounds(self) -> None:
        module = self._load_module()
        rejections = (
            (
                "high_finding",
                "sota-convergence-audit",
                self._run_tier1_fixture(
                    module, "sota-convergence-audit", 2, 2, partial=False, high=1
                ),
            ),
            (
                "critical_finding",
                "sota-convergence-audit",
                self._run_tier1_fixture(
                    module, "sota-convergence-audit", 2, 2, partial=False, critical=1
                ),
            ),
            (
                "wrong_scanner_pin",
                "sota-convergence-audit",
                self._run_tier1_fixture(
                    module, "sota-convergence-audit", 2, 2, partial=False, scanner_version="2.13.5"
                ),
            ),
            (
                "wrong_eval_version",
                "sota-convergence-audit",
                self._run_tier1_fixture(
                    module, "sota-convergence-audit", 2, 2, partial=False, version="1.2.0"
                ),
            ),
            (
                "wrong_eval_rc_passed",
                "sota-convergence-audit",
                self._run_tier1_fixture(
                    module, "sota-convergence-audit", 2, 2, partial=False, eval_rc=1
                ),
            ),
            (
                "wrong_scan_rc",
                "sota-convergence-audit",
                self._run_tier1_fixture(
                    module, "sota-convergence-audit", 2, 2, partial=False, scan_rc=2
                ),
            ),
            (
                "partial_drifted_bounds",
                "security-audit",
                self._run_tier1_fixture(module, "security-audit", 20, 14, partial=True),
            ),
            (
                "partial_stale_2_13_6_bounds",
                "security-audit",
                self._run_tier1_fixture(module, "security-audit", 20, 16, partial=True),
            ),
            (
                "partial_ledger_mismatch",
                "security-audit",
                self._run_tier1_fixture(
                    module,
                    "security-audit",
                    20,
                    15,
                    partial=True,
                    ledger_exceptions=[{"reason_code": "static_parse_limit"}] * 4,
                ),
            ),
            (
                "partial_kept_issues",
                "security-audit",
                self._run_tier1_fixture(
                    module, "security-audit", 20, 15, partial=True, kept_issues=1
                ),
            ),
            (
                "partial_unlisted_skill",
                "test-driven-development",
                self._run_tier1_fixture(module, "test-driven-development", 2, 1, partial=True),
            ),
        )
        for label, name, (ok, _out, err, _) in rejections:
            with self.subTest(case=label):
                self.assertFalse(ok, msg=f"{label} unexpectedly passed")
                self.assertIn(f"[DIAG] Tier 1 {name}:", err)

    def test_tier1_structured_and_ticker_filtered_diagnostics(self) -> None:
        module = self._load_module()
        ticker = "\n".join(
            f"[{i}/11] check{i} ...\n[{i}/11] check{i} done in 0.1s (ok)" for i in range(1, 11)
        )
        self.assertGreater(len(ticker), 400)
        secret_canary = "CANARY-SECRET-DO-NOT-PRINT-99182"
        ok, _out, err, _ = self._run_tier1_fixture(
            module,
            "bad-skill",
            1,
            1,
            partial=False,
            high=1,
            eval_rc=1,
            eval_stderr=ticker + "\nError: Tier 1 checks failed or were incomplete\n",
            extra_results=[
                {
                    "validator": "Schema & Repository Governance",
                    "passed": False,
                    "skipped": False,
                    "findings": [
                        {
                            "severity": "high",
                            "check_name": "frontmatter_format",
                            "message": f"raw content containing {secret_canary}",
                        }
                    ],
                }
            ],
        )
        self.assertFalse(ok)
        self.assertIn("Schema & Repository Governance(high:frontmatter_format)", err)
        self.assertNotIn(secret_canary, err)
        self.assertNotIn("[1/11] check1", err)

        ok2, _out2, err2, _ = self._run_tier1_fixture(
            module,
            "crashed-skill",
            1,
            0,
            partial=False,
            write_report=False,
            eval_stderr=ticker + "\nError: Invalid value for PATH\n",
        )
        self.assertFalse(ok2)
        self.assertIn("Error: Invalid value for PATH", err2)
        self.assertNotIn("[1/11] check1", err2)

    def test_stage_skills_rejects_duplicate_names_and_upstream_oid_mismatch(self) -> None:
        import tarfile

        module = self._load_module()
        adr_rows = [
            match.groups()
            for line in module.ADR.read_text(encoding="utf-8").splitlines()
            if (match := module.PIN_ROW.fullmatch(line)) and match.group(3) == "tree"
        ]
        oid_by_name = {row[0]: row[5] for row in adr_rows}

        def fake_run(cmd, **kwargs):
            if "archive" in cmd:
                out_flag = next(arg for arg in cmd if arg.startswith("--output="))
                tar_path = Path(out_flag.split("=", 1)[1])
                with tarfile.open(tar_path, "w") as tf:
                    info = tarfile.TarInfo("SKILL.md")
                    payload = b"---\nname: stub\ndescription: stub\n---\n"
                    info.size = len(payload)
                    tf.addfile(info, io.BytesIO(payload))
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo_a = tmp / "a" / "dup-skill"
            repo_b = tmp / "b" / "dup-skill"
            for d in (repo_a, repo_b):
                d.mkdir(parents=True)
                (d / "SKILL.md").write_text("---\nname: dup-skill\n---\n", encoding="utf-8")

            # 1. Upstream tree OID mismatch fails closed
            work_oid = tmp / "work-oid"
            work_oid.mkdir()
            with (
                mock.patch.object(module.subprocess, "run", side_effect=fake_run),
                mock.patch.object(module.subprocess, "check_output", return_value="0" * 40 + "\n"),
            ):
                with self.assertRaisesRegex(ValueError, "tree does not match ADR-0009"):
                    module.stage_skills(work_oid, [str(repo_a)])

            # 2. Duplicate staged skill name fails closed
            def matching_oid(cmd, **kwargs):
                spec = cmd[-1]
                sname = spec.split(":skills/", 1)[1]
                return oid_by_name[sname] + "\n"

            work_dup = tmp / "work-dup"
            work_dup.mkdir()
            with (
                mock.patch.object(module.subprocess, "run", side_effect=fake_run),
                mock.patch.object(module.subprocess, "check_output", side_effect=matching_oid),
            ):
                with self.assertRaisesRegex(ValueError, "duplicate staged skill name"):
                    module.stage_skills(work_dup, [str(repo_a), str(repo_b)])

    def test_main_runs_prerequisites_and_requires_all_tier1_and_tier2_pass(self) -> None:
        module = self._load_module()
        # 1. main() invokes check_prerequisites() before stage_skills()
        with (
            mock.patch.object(module.sys, "argv", ["evaluate_skills.py", "repo-skill"]),
            mock.patch.object(
                module, "check_prerequisites", side_effect=ValueError("missing prereq")
            ) as mpre,
            mock.patch.object(module, "stage_skills") as mstage,
            contextlib.redirect_stderr(io.StringIO()) as err_buf,
        ):
            self.assertEqual(module.main(), 1)
            mpre.assert_called_once()
            mstage.assert_not_called()
            self.assertIn("missing prereq", err_buf.getvalue())

        # 2. all(results) and comparison_passed aggregation (1 failing Tier 1 must fail overall)
        for t1_outcomes, t2_outcome, expected_rc in (
            ([True, False], True, 1),
            ([True, True], False, 1),
            ([True, True], True, 0),
        ):
            with self.subTest(t1=t1_outcomes, t2=t2_outcome):
                with (
                    mock.patch.object(module.sys, "argv", ["evaluate_skills.py", "repo-skill"]),
                    mock.patch.object(module, "check_prerequisites"),
                    mock.patch.object(module, "stage_skills", return_value={"s1": 1, "s2": 1}),
                    mock.patch.object(module, "tier1", side_effect=t1_outcomes),
                    mock.patch.object(module, "tier2", return_value=t2_outcome),
                ):
                    self.assertEqual(module.main(), expected_rc)

        # 3. main() converts CalledProcessError / KeyError / OSError into fail-closed exit 1
        for exc in (
            subprocess.CalledProcessError(128, ["git", "fetch"]),
            KeyError("ghost-skill"),
            OSError("disk full"),
        ):
            with self.subTest(exc=type(exc).__name__):
                with (
                    mock.patch.object(module.sys, "argv", ["evaluate_skills.py", "repo-skill"]),
                    mock.patch.object(module, "check_prerequisites"),
                    mock.patch.object(module, "stage_skills", side_effect=exc),
                    contextlib.redirect_stderr(io.StringIO()) as err_buf,
                ):
                    self.assertEqual(module.main(), 1)
                    self.assertIn("[ERROR] Skill inventory evaluation:", err_buf.getvalue())

    def test_diagnostic_selection_ordering_and_bounds(self) -> None:
        """Cover _diag_tail bounds/warning-ticker filtering, _failed_validator_summary ordering/caps & _emit_tier1_diag precedence."""
        module = self._load_module()

        # 1. _diag_tail empty/ticker-only/warning-ticker/exact-limit/tail-truncation bounds
        self.assertEqual(module._diag_tail(None), "")
        self.assertEqual(module._diag_tail("   \n\t\n"), "")
        warning_ticker = (
            "[1/11] alpha ...\n"
            "[1/11] alpha done in 0.1s (ok)\n"
            "[2/11] beta done in 0.4s (ok, 3 warning(s))\n"
        )
        self.assertEqual(module._diag_tail(warning_ticker), "")
        self.assertEqual(
            module._diag_tail(warning_ticker + "  first line  \n  second line  \n"),
            "first line second line",
        )
        exact_240 = "a" * 240
        self.assertEqual(module._diag_tail(exact_240), exact_240)
        head_marker = "HEAD_MUST_BE_DROPPED_"
        tail_marker = "_TAIL_MUST_SURVIVE"
        long_text = head_marker + ("x" * 300) + tail_marker
        truncated = module._diag_tail(long_text)
        self.assertEqual(len(truncated), 240)
        self.assertTrue(truncated.startswith("..."))
        self.assertTrue(truncated.endswith(tail_marker))
        self.assertNotIn(head_marker, truncated)

        # 2. _failed_validator_summary selection, [skipped], fallback tags, dedup, order & bounds (<=3 tags, <=8 validators)
        self.assertEqual(module._failed_validator_summary({"results": "not-a-list"}), [])
        report: dict[str, object] = {
            "results": [
                "ignored-non-dict",
                {"validator": "Passing", "passed": True, "skipped": False},
                {
                    "validator": "SkippedPassing",
                    "passed": True,
                    "skipped": True,
                    "findings": [
                        "ignored-finding",
                        {"severity": "low", "check_name": "dup_chk"},
                        {"severity": "low", "check_name": "dup_chk"},
                        {"severity": "medium", "category": "cat_only"},
                        {"check_name": "chk_only"},
                        {"severity": "high", "check_name": "fourth_dropped"},
                    ],
                },
                {
                    "validator": "",
                    "passed": False,
                    "skipped": False,
                    "findings": [
                        {"severity": "critical"},
                        {},
                    ],
                },
                {"validator": "BareFail", "passed": False, "skipped": False, "findings": []},
                *[
                    {"validator": f"ExtraFail{i}", "passed": False, "skipped": False}
                    for i in range(1, 9)
                ],
            ]
        }
        summary = module._failed_validator_summary(report)
        self.assertEqual(
            summary,
            [
                "SkippedPassing[skipped](low:dup_chk,medium:cat_only,chk_only)",
                "unknown(critical)",
                "BareFail",
                "ExtraFail1",
                "ExtraFail2",
                "ExtraFail3",
                "ExtraFail4",
                "ExtraFail5",
            ],
        )
        self.assertEqual(len(summary), 8)

        # 3. _emit_tier1_diag precedence: failed_validators suppresses evaluator_tail, keeps scanner_stderr;
        # without failed_validators, prefers stderr and falls back to stdout when stderr is empty or ticker-only.
        eval_with_both = subprocess.CompletedProcess(
            ["skillevaluator"], 1, stdout="STDOUT_DETAIL", stderr="STDERR_DETAIL"
        )
        scan_with_err = subprocess.CompletedProcess(
            ["skillspector"], 1, stdout="", stderr="SCAN_ERR"
        )
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            module._emit_tier1_diag(
                "s",
                "reason",
                eval_with_both,
                scan_with_err,
                failed_validators=["V1(high:c1)"],
            )
        diag_structured = buf.getvalue()
        self.assertIn("failed_validators=['V1(high:c1)']", diag_structured)
        self.assertNotIn("evaluator_tail=", diag_structured)
        self.assertIn("scanner_stderr='SCAN_ERR'", diag_structured)

        # Fallback to stdout when stderr is ticker-only (via real tier1() where all validators passed)
        ok_fb, _out_fb, err_fb, _kw_fb, _cmds_fb = self._run_tier1_fixture_detailed(
            module,
            "stdout-fallback-skill",
            2,
            2,
            partial=False,
            version="1.2.0",
            eval_stdout="STDOUT_FALLBACK_REASON",
            eval_stderr=warning_ticker,
            scan_stderr="SCANNER_HINT",
        )
        self.assertFalse(ok_fb)
        self.assertIn("evaluator_tail='STDOUT_FALLBACK_REASON'", err_fb)
        self.assertIn("scanner_stderr='SCANNER_HINT'", err_fb)
        self.assertNotIn("failed_validators=", err_fb)
        self.assertNotIn("[2/11]", err_fb)

    def test_tier1_complete_partial_coverage_and_baseline_contracts(self) -> None:
        """Cover complete/caveats/partial coverage counts, booleans, legacy errors, reason codes & baseline CLI args."""
        module = self._load_module()

        # 1. Baseline flags: passed for KNOWN_PARTIAL, omitted for non-partial; scan_rc=1 accepted when Tier 1 passes.
        ok_p, out_p, err_p, _kw_p, cmds_p = self._run_tier1_fixture_detailed(
            module, "security-audit", 20, 15, partial=True
        )
        self.assertTrue(ok_p, out_p + err_p)
        self.assertIn("INCOMPLETE (documented upstream scan bounds)", out_p)
        self.assertIn("--skillspector-baseline", cmds_p[0])
        self.assertIn(str(module.BASELINE), cmds_p[0])
        self.assertIn("--baseline", cmds_p[1])
        self.assertIn(str(module.BASELINE), cmds_p[1])

        ok_np, out_np, err_np, _kw_np, cmds_np = self._run_tier1_fixture_detailed(
            module, "sota-practice-audit", 2, 2, partial=False, scan_rc=1
        )
        self.assertTrue(ok_np, out_np + err_np)
        self.assertEqual(err_np, "")
        self.assertIn("Tier 1 sota-practice-audit: PASS;", out_np)
        self.assertNotIn("--skillspector-baseline", cmds_np[0])
        self.assertNotIn("--baseline", cmds_np[1])

        # 2. complete_with_caveats accepted on passing skill; KNOWN_PARTIAL achieving full inspection passes cleanly.
        ok_cav, out_cav, err_cav, _kw, _cmds = self._run_tier1_fixture_detailed(
            module,
            "sota-convergence-audit",
            2,
            2,
            partial=False,
            coverage_status="complete_with_caveats",
        )
        self.assertTrue(ok_cav, out_cav + err_cav)
        self.assertIn("Tier 1 sota-convergence-audit: PASS;", out_cav)

        ok_full_kp, out_full_kp, err_full_kp, _kw, _cmds = self._run_tier1_fixture_detailed(
            module, "security-audit", 20, 20, partial=False
        )
        self.assertTrue(ok_full_kp, out_full_kp + err_full_kp)
        self.assertIn("Tier 1 security-audit: PASS;", out_full_kp)

        # 3. Exhaustive coverage, status, boolean, legacy-error & exception-reason rejections
        reject_cases: tuple[tuple[str, str, int, int, dict[str, Any]], ...] = (
            (
                "total_components_mismatch",
                "sota-convergence-audit",
                2,
                2,
                {"partial": False, "total_components": 3},
            ),
            (
                "entirely_uninspected_nonzero",
                "sota-convergence-audit",
                2,
                2,
                {"partial": False, "entirely_uninspected": 1},
            ),
            (
                "partially_inspected_mismatch",
                "sota-convergence-audit",
                2,
                2,
                {"partial": False, "partially_inspected": 1},
            ),
            (
                "execution_successful_false",
                "sota-convergence-audit",
                2,
                2,
                {"partial": False, "execution_successful": False},
            ),
            (
                "execution_successful_int_one",
                "sota-convergence-audit",
                2,
                2,
                {"partial": False, "execution_successful": 1},
            ),
            (
                "passed_bad_coverage_status",
                "sota-convergence-audit",
                2,
                2,
                {"partial": False, "coverage_status": "partial"},
            ),
            (
                "passed_bad_overall_status",
                "sota-convergence-audit",
                2,
                2,
                {"partial": False, "overall_status": "failed"},
            ),
            (
                "passed_overall_passed_false",
                "sota-convergence-audit",
                2,
                2,
                {"partial": False, "overall_passed": False},
            ),
            (
                "passed_overall_passed_int",
                "sota-convergence-audit",
                2,
                2,
                {"partial": False, "overall_passed": 1},
            ),
            (
                "passed_total_errors_nonzero",
                "sota-convergence-audit",
                2,
                2,
                {"partial": False, "total_errors": 1},
            ),
            (
                "passed_total_errors_bool",
                "sota-convergence-audit",
                2,
                2,
                {"partial": False, "total_errors": False},
            ),
            (
                "passed_incomplete_scans_nonempty",
                "sota-convergence-audit",
                2,
                2,
                {"partial": False, "incomplete_scans": ["skillspector"]},
            ),
            (
                "passed_inspected_less_than_expected",
                "sota-convergence-audit",
                2,
                1,
                {"partial": False},
            ),
            ("partial_eval_rc_zero", "security-audit", 20, 15, {"partial": True, "eval_rc": 0}),
            (
                "partial_bad_overall_status",
                "security-audit",
                20,
                15,
                {"partial": True, "overall_status": "failed"},
            ),
            (
                "partial_overall_passed_true",
                "security-audit",
                20,
                15,
                {"partial": True, "overall_passed": True},
            ),
            (
                "partial_total_errors_zero",
                "security-audit",
                20,
                15,
                {"partial": True, "total_errors": 0},
            ),
            (
                "partial_total_errors_bool_true",
                "security-audit",
                20,
                15,
                {"partial": True, "total_errors": True},
            ),
            (
                "partial_incomplete_scans_empty",
                "security-audit",
                20,
                15,
                {"partial": True, "incomplete_scans": []},
            ),
            (
                "partial_coverage_status_complete",
                "security-audit",
                20,
                15,
                {"partial": True, "coverage_status": "complete"},
            ),
            (
                "partial_legacy_errors_empty",
                "security-audit",
                20,
                15,
                {"partial": True, "legacy_errors": []},
            ),
            (
                "partial_legacy_errors_wrong_msg",
                "security-audit",
                20,
                15,
                {"partial": True, "legacy_errors": ["unrelated scanner failure"]},
            ),
            (
                "partial_non_static_parse_limit_reason",
                "security-audit",
                20,
                15,
                {
                    "partial": True,
                    "ledger_exceptions": [
                        {"reason_code": "static_parse_limit"},
                        {"reason_code": "static_parse_limit"},
                        {"reason_code": "static_parse_limit"},
                        {"reason_code": "static_parse_limit"},
                        {"reason_code": "timeout"},
                    ],
                },
            ),
            ("partial_expected_count_drift", "security-audit", 19, 15, {"partial": True}),
            ("partial_systematic_debugging_drift", "systematic-debugging", 6, 3, {"partial": True}),
            (
                "partial_systematic_debugging_stale_2_13_6",
                "systematic-debugging",
                6,
                5,
                {"partial": True},
            ),
            (
                "missing_security_scan_row",
                "sota-convergence-audit",
                2,
                2,
                {"partial": False, "include_security_row": False},
            ),
            (
                "malformed_scan_json",
                "sota-convergence-audit",
                2,
                2,
                {"partial": False, "raw_scan_stdout": "{bad json"},
            ),
        )
        for label, sname, exp, insp, opts in reject_cases:
            with self.subTest(case=label):
                ok_r, out_r, err_r, _kw_r, _cmds_r = self._run_tier1_fixture_detailed(
                    module, sname, exp, insp, **opts
                )
                self.assertFalse(ok_r, msg=f"{label} unexpectedly passed: {out_r}")
                self.assertIn(f"Tier 1 {sname}: ERROR;", out_r)
                self.assertIn(f"[DIAG] Tier 1 {sname}:", err_r)

    def test_stage_skills_archive_repo_policy_and_governed_inventory(self) -> None:
        """Cover protected(), upstream tar policy, repo-skill policy, 10-skill governed inventory & ADR-0009 table guards."""
        module = self._load_module()

        # 1. protected() boundary cases (case-insensitive .env* and FORBIDDEN names vs benign lookalikes)
        for bad_rel in (
            ".env",
            ".env.local",
            ".ENV.prod",
            "sub/.env.secret",
            "age.txt",
            "auth.json",
            "config.json",
            "mcp_config.json",
            "mcp_oauth_tokens.json",
            "nested/Config.JSON",
        ):
            self.assertTrue(module.protected(Path(bad_rel)), msg=f"expected protected: {bad_rel}")
        for ok_rel in (
            "SKILL.md",
            "evals/evals.json",
            "scripts/helper.py",
            "environment.md",
            "my_config.json",
            "author.txt",
        ):
            self.assertFalse(module.protected(Path(ok_rel)), msg=f"unexpected protected: {ok_rel}")

        adr_text = module.ADR.read_text(encoding="utf-8")
        adr_rows = [
            match.groups()
            for line in adr_text.splitlines()
            if (match := module.PIN_ROW.fullmatch(line)) and match.group(3) == "tree"
        ]
        oid_by_name = {row[0]: row[5] for row in adr_rows}

        def matching_oid(cmd: list[str], **_kwargs: Any) -> str:
            sname = cmd[-1].split(":skills/", 1)[1]
            return oid_by_name[sname] + "\n"

        def make_archive_runner(
            *,
            extra_member_for: tuple[str, Any] | None = None,
            record_fetches: list[tuple[str, str]] | None = None,
        ):
            def fake_run(cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
                if "fetch" in cmd and record_fetches is not None:
                    record_fetches.append((cmd[-2], cmd[-1]))
                if "archive" in cmd:
                    out_flag = next(arg for arg in cmd if arg.startswith("--output="))
                    tar_path = Path(out_flag.split("=", 1)[1])
                    skill_name = tar_path.stem
                    with tarfile.open(tar_path, "w") as tf:
                        d_info = tarfile.TarInfo("refs")
                        d_info.type = tarfile.DIRTYPE
                        tf.addfile(d_info)
                        for rel_name, body in (
                            ("SKILL.md", b"---\nname: stub\ndescription: stub\n---\n"),
                            ("refs/note.md", b"reference\n"),
                        ):
                            info = tarfile.TarInfo(rel_name)
                            info.size = len(body)
                            tf.addfile(info, io.BytesIO(body))
                        if extra_member_for and extra_member_for[0] == skill_name:
                            extra_member_for[1](tf)
                return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

            return fake_run

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)

            # 2. Full governed 10-skill inventory with real ADR-0009 + 4 real repo skills
            repo_skill_dirs = [str(REPO_ROOT / d) for d in TestTier3Gate._expected_skill_dirs()]
            fetches: list[tuple[str, str]] = []
            extractall_filters: list[object] = []
            real_extractall = tarfile.TarFile.extractall

            def spy_extractall(self_tar: tarfile.TarFile, *args: Any, **kwargs: Any) -> None:
                if "filter" in kwargs:
                    extractall_filters.append(kwargs["filter"])
                elif len(args) >= 4:
                    extractall_filters.append(args[3])
                else:
                    extractall_filters.append(None)
                real_extractall(self_tar, *args, **kwargs)

            work_ok = tmp / "work-governed"
            work_ok.mkdir()
            out_buf = io.StringIO()
            with (
                mock.patch.object(
                    module.subprocess,
                    "run",
                    side_effect=make_archive_runner(record_fetches=fetches),
                ),
                mock.patch.object(module.subprocess, "check_output", side_effect=matching_oid),
                mock.patch.object(tarfile.TarFile, "extractall", spy_extractall),
                contextlib.redirect_stdout(out_buf),
            ):
                staged = module.stage_skills(work_ok, repo_skill_dirs)
            # Explicit filter="data" must be passed on every upstream extraction independent of Python defaults.
            self.assertEqual(extractall_filters, ["data"] * 6)
            # Only 2 distinct (repo, commit) fetches for 6 upstream trees; 3 Orca stubs skipped.
            self.assertEqual(len(fetches), 2)
            self.assertEqual(len(staged), 11)
            self.assertEqual(
                sorted(staged),
                [
                    "adr-madr4-review",
                    "cross-session-handoff",
                    "receiving-code-review",
                    "requesting-code-review",
                    "security-audit",
                    "sota-convergence-audit",
                    "sota-practice-audit",
                    "sota-research-convergence",
                    "systematic-debugging",
                    "test-driven-development",
                    "verification-before-completion",
                ],
            )
            for orca_stub in ("orca-cli", "orca-computer-use", "orchestration"):
                self.assertNotIn(orca_stub, staged)
                self.assertIn(
                    f"Inventory {orca_stub}: provider-owned Orca stub", out_buf.getvalue()
                )
            # Counts regular files only (excluding subdirectories like `refs/`).
            self.assertEqual(staged["security-audit"], 2)
            for rel_dir in TestTier3Gate._expected_skill_dirs():
                src = REPO_ROOT / rel_dir
                self.assertEqual(staged[src.name], sum(p.is_file() for p in src.rglob("*")))

            # 3. Upstream tar archive policy: reject symlinks, hardlinks, FIFOs & protected paths
            def add_symlink(tf: tarfile.TarFile) -> None:
                ti = tarfile.TarInfo("link.md")
                ti.type = tarfile.SYMTYPE
                ti.linkname = "SKILL.md"
                tf.addfile(ti)

            def add_hardlink(tf: tarfile.TarFile) -> None:
                ti = tarfile.TarInfo("hard.md")
                ti.type = tarfile.LNKTYPE
                ti.linkname = "SKILL.md"
                tf.addfile(ti)

            def add_fifo(tf: tarfile.TarFile) -> None:
                ti = tarfile.TarInfo("pipe")
                ti.type = tarfile.FIFOTYPE
                tf.addfile(ti)

            def add_protected(rel_path: str):
                def _adder(tf: tarfile.TarFile) -> None:
                    ti = tarfile.TarInfo(rel_path)
                    ti.size = 4
                    tf.addfile(ti, io.BytesIO(b"nope"))

                return _adder

            valid_repo = tmp / "valid-repo-skill"
            valid_repo.mkdir()
            (valid_repo / "SKILL.md").write_text("---\nname: valid\n---\n", encoding="utf-8")

            for label, adder in (
                ("tar_symlink", add_symlink),
                ("tar_hardlink", add_hardlink),
                ("tar_fifo", add_fifo),
                ("tar_env", add_protected(".env.local")),
                ("tar_config_json", add_protected("sub/Config.JSON")),
            ):
                with self.subTest(archive_case=label):
                    w = tmp / f"w-{label}"
                    w.mkdir()
                    with (
                        mock.patch.object(
                            module.subprocess,
                            "run",
                            side_effect=make_archive_runner(
                                extra_member_for=("security-audit", adder)
                            ),
                        ),
                        mock.patch.object(
                            module.subprocess, "check_output", side_effect=matching_oid
                        ),
                        contextlib.redirect_stdout(io.StringIO()),
                    ):
                        with self.assertRaisesRegex(
                            ValueError, "protected or non-regular upstream path"
                        ):
                            module.stage_skills(w, [str(valid_repo)])

            # Also verify tar path-traversal member is rejected by data extraction filter (no file escapes stage/name).
            def add_traversal(tf: tarfile.TarFile) -> None:
                ti = tarfile.TarInfo("../escape.txt")
                ti.size = 4
                tf.addfile(ti, io.BytesIO(b"nope"))

            w_trav = tmp / "w-tar-traversal"
            w_trav.mkdir()
            with (
                mock.patch.object(
                    module.subprocess,
                    "run",
                    side_effect=make_archive_runner(
                        extra_member_for=("security-audit", add_traversal)
                    ),
                ),
                mock.patch.object(module.subprocess, "check_output", side_effect=matching_oid),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                with self.assertRaises((tarfile.TarError, OSError, ValueError)):
                    module.stage_skills(w_trav, [str(valid_repo)])
            self.assertFalse((w_trav / "skills" / "escape.txt").exists())

            # 4. Repo-skill policy: missing SKILL.md, dir SKILL.md, symlink, protected paths & upstream collision
            bad_missing = tmp / "bad-missing"
            bad_missing.mkdir()
            (bad_missing / "README.md").write_text("no skill\n", encoding="utf-8")

            bad_skill_dir = tmp / "bad-skill-dir"
            (bad_skill_dir / "SKILL.md").mkdir(parents=True)

            bad_symlink = tmp / "bad-symlink"
            bad_symlink.mkdir()
            (bad_symlink / "SKILL.md").write_text("---\nname: bad\n---\n", encoding="utf-8")
            (bad_symlink / "alias.md").symlink_to(bad_symlink / "SKILL.md")

            bad_env = tmp / "bad-env"
            bad_env.mkdir()
            (bad_env / "SKILL.md").write_text("---\nname: bad\n---\n", encoding="utf-8")
            (bad_env / ".env.secret").write_text("x=1\n", encoding="utf-8")

            bad_auth = tmp / "bad-auth"
            (bad_auth / "sub").mkdir(parents=True)
            (bad_auth / "SKILL.md").write_text("---\nname: bad\n---\n", encoding="utf-8")
            (bad_auth / "sub" / "Auth.JSON").write_text("{}\n", encoding="utf-8")

            upstream_collide = tmp / "collide" / "security-audit"
            upstream_collide.mkdir(parents=True)
            (upstream_collide / "SKILL.md").write_text(
                "---\nname: collide\n---\n", encoding="utf-8"
            )

            for label, bad_dir, err_pat in (
                ("missing_skill_md", bad_missing, "missing SKILL.md or protected or linked path"),
                ("dir_skill_md", bad_skill_dir, "missing SKILL.md or protected or linked path"),
                ("repo_symlink", bad_symlink, "missing SKILL.md or protected or linked path"),
                ("repo_env_file", bad_env, "missing SKILL.md or protected or linked path"),
                ("repo_auth_json", bad_auth, "missing SKILL.md or protected or linked path"),
                ("upstream_name_collision", upstream_collide, "duplicate staged skill name"),
            ):
                with self.subTest(repo_case=label):
                    w = tmp / f"w-{label}"
                    w.mkdir()
                    with (
                        mock.patch.object(
                            module.subprocess, "run", side_effect=make_archive_runner()
                        ),
                        mock.patch.object(
                            module.subprocess, "check_output", side_effect=matching_oid
                        ),
                        contextlib.redirect_stdout(io.StringIO()),
                    ):
                        with self.assertRaisesRegex(ValueError, err_pat):
                            module.stage_skills(w, [str(bad_dir)])

            # 5. ADR-0009 provenance table count, distinctness & source classification guards
            pin_lines = [ln for ln in adr_text.splitlines() if module.PIN_ROW.fullmatch(ln)]
            self.assertEqual(len(pin_lines), 9)
            extra_row = (
                "| [extra-skill](https://github.com/obra/superpowers/tree/"
                "22f0b463e7a5e579904dd6211a520321035526f7/skills/extra-skill) "
                "| Skill directory tree | `1111111111111111111111111111111111111111` |"
            )
            bad_non_orca_blob = (
                "| [receiving-code-review](https://github.com/obra/superpowers/blob/"
                "22f0b463e7a5e579904dd6211a520321035526f7/skills/receiving-code-review/SKILL.md) "
                "| Installed `SKILL.md` blob | `b5e154fc3ec7a6a0b1e710eebacc2168620cc428` |"
            )
            bad_orca_role = pin_lines[-1].replace(
                "Installed `SKILL.md` blob", "Skill directory tree"
            )
            bad_tree_role = pin_lines[0].replace(
                "Skill directory tree", "Installed `SKILL.md` blob"
            )

            adr_cases = (
                ("eight_rows", "\n".join(pin_lines[:8]), "nine distinct global entries"),
                ("ten_rows", "\n".join([*pin_lines, extra_row]), "nine distinct global entries"),
                (
                    "duplicate_row_name",
                    "\n".join([*pin_lines[:8], pin_lines[0]]),
                    "nine distinct global entries",
                ),
                (
                    "non_orca_blob",
                    "\n".join([pin_lines[0], bad_non_orca_blob, *pin_lines[2:]]),
                    "invalid source classification",
                ),
                (
                    "orca_blob_wrong_role",
                    "\n".join([*pin_lines[:-1], bad_orca_role]),
                    "invalid source classification",
                ),
                (
                    "tree_wrong_role",
                    "\n".join([bad_tree_role, *pin_lines[1:]]),
                    "invalid source classification",
                ),
            )
            for label, content, err_pat in adr_cases:
                with self.subTest(adr_case=label):
                    fake_adr = tmp / f"adr-{label}.md"
                    fake_adr.write_text(content + "\n", encoding="utf-8")
                    w = tmp / f"w-adr-{label}"
                    w.mkdir()
                    with (
                        mock.patch.object(module, "ADR", fake_adr),
                        mock.patch.object(
                            module.subprocess, "run", side_effect=make_archive_runner()
                        ),
                        mock.patch.object(
                            module.subprocess, "check_output", side_effect=matching_oid
                        ),
                        contextlib.redirect_stdout(io.StringIO()),
                    ):
                        with self.assertRaisesRegex(ValueError, err_pat):
                            module.stage_skills(w, [str(valid_repo)])

    def test_tier2_exit_result_threshold_and_verify_sim_json_contract(self) -> None:
        """Cover tier2() threshold/env/CLI args, real --verify-sim-json integration, exit propagation & match accounting."""
        module = self._load_module()
        real_run = subprocess.run

        def run_tier2_fixture(
            skills: dict[str, int],
            *,
            eval_rc: int = 0,
            overall_passed: bool = True,
            high: int = 0,
            critical: int = 0,
            medium: int = 1,
            indexed_count: int | None = None,
            incomplete_scans: list[str] | None = None,
            findings: list[dict[str, object]] | None = None,
        ) -> tuple[bool, str, list[list[str]], dict[str, str]]:
            with tempfile.TemporaryDirectory() as td:
                work = Path(td)
                (work / "skills").mkdir()
                captured_cmds: list[list[str]] = []
                captured_env: dict[str, str] = {}
                sim_findings = (
                    findings
                    if findings is not None
                    else [
                        {
                            "severity": "medium",
                            "metadata": {"path_a": "alpha", "path_b": "beta", "score": 0.8193},
                        }
                    ]
                )
                sim_report = {
                    "overall_passed": overall_passed,
                    "total_errors": 0,
                    "total_skipped": 0,
                    "incomplete_scans": [] if incomplete_scans is None else incomplete_scans,
                    "severity_counts": {
                        "critical": critical,
                        "high": high,
                        "medium": medium,
                        "low": 0,
                    },
                    "results": [
                        {
                            "validator": "Skill Similarity",
                            "passed": overall_passed,
                            "skipped": False,
                            "findings": sim_findings,
                            "success_details": [
                                {
                                    "check": "collection_coverage",
                                    "metadata": {
                                        "selected_count": len(skills),
                                        "indexed_count": (
                                            len(skills) if indexed_count is None else indexed_count
                                        ),
                                        "skipped_count": 0,
                                    },
                                }
                            ],
                        }
                    ],
                }

                def dispatch_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[Any]:
                    captured_cmds.append(list(cmd))
                    if cmd[0] == "skillevaluator":
                        captured_env.update(kwargs.get("env") or {})
                        out_dir = Path(cmd[cmd.index("-o") + 1])
                        out_dir.mkdir(parents=True, exist_ok=True)
                        (out_dir / "skillevaluator-similarity.json").write_text(
                            json.dumps(sim_report), encoding="utf-8"
                        )
                        return subprocess.CompletedProcess(args=cmd, returncode=eval_rc)
                    # Execute the real scripts/check.sh --verify-sim-json verifier with active Python >=3.12 on PATH.
                    verify_env = {
                        **os.environ,
                        "PATH": f"{Path(sys.executable).parent}:{os.environ.get('PATH', '')}",
                    }
                    return real_run(
                        cmd, cwd=REPO_ROOT, env=verify_env, capture_output=True, text=True, **kwargs
                    )

                out_buf = io.StringIO()
                with (
                    mock.patch.object(module.subprocess, "run", side_effect=dispatch_run),
                    contextlib.redirect_stdout(out_buf),
                ):
                    ok = module.tier2(work, skills)
                return ok, out_buf.getvalue(), captured_cmds, captured_env

        skills = {"alpha": 2, "beta": 2, "gamma": 1}

        # 1. Healthy pass with advisory-medium finding: verifies CLI flags, env, real --verify-sim-json & match counts
        ok, out, cmds, env = run_tier2_fixture(skills)
        self.assertTrue(ok, out)
        self.assertEqual(len(cmds), 2)
        eval_cmd, verify_cmd = cmds
        self.assertEqual(eval_cmd[:2], ["skillevaluator", "similarity-check"])
        self.assertEqual(eval_cmd[eval_cmd.index("--type") + 1], "skill")
        self.assertEqual(eval_cmd[eval_cmd.index("--threshold") + 1], "0.75")
        self.assertEqual(eval_cmd[eval_cmd.index("-r") + 1], "json")
        self.assertEqual(env["SKILL_EVAL_EMBEDDING_PROVIDER"], "openai-compatible")
        self.assertEqual(
            env["SKILL_EVAL_EMBEDDING_BASE_URL"],
            f"http://{module.EMBEDDING_HOST}:{module.EMBEDDING_PORT}/v1",
        )
        self.assertEqual(env["SKILL_EVAL_EMBEDDING_MODEL"], "bge-small")
        self.assertEqual(env["SKILL_EVAL_EMBEDDING_API_KEY"], "local")
        self.assertEqual(verify_cmd[:3], ["bash", "scripts/check.sh", "--verify-sim-json"])
        self.assertEqual(verify_cmd[4:], ["bge-small@0.75", "3", "advisory-medium"])
        self.assertIn("Tier 2 collection: evaluator_exit=0", out)
        self.assertIn("Tier 2 medium: alpha / beta; score=0.8193", out)
        self.assertIn("Tier 2 alpha: indexed=1/1 SKILL.md; matches=1", out)
        self.assertIn("Tier 2 beta: indexed=1/1 SKILL.md; matches=1", out)
        self.assertIn("Tier 2 gamma: indexed=1/1 SKILL.md; matches=0", out)

        # 2. Fail-closed rejections: non-zero evaluator rc (even with passing JSON) and verifier rejections
        bad_tier2_cases: tuple[tuple[str, dict[str, Any]], ...] = (
            ("evaluator_nonzero_rc_with_valid_json", {"eval_rc": 1}),
            ("high_finding_rejected_by_verify_sim_json", {"high": 1}),
            ("critical_finding_rejected_by_verify_sim_json", {"critical": 1}),
            ("incomplete_coverage_rejected_by_verify_sim_json", {"indexed_count": 2}),
            ("incomplete_scans_rejected_by_verify_sim_json", {"incomplete_scans": ["similarity"]}),
            ("overall_passed_false_rejected", {"overall_passed": False}),
        )
        for label, opts in bad_tier2_cases:
            with self.subTest(case=label):
                ok_bad, out_bad, _cmds_bad, _env_bad = run_tier2_fixture(skills, **opts)
                self.assertFalse(ok_bad, msg=f"{label} unexpectedly passed: {out_bad}")
                self.assertIn("Tier 2 collection: ERROR or INCOMPLETE", out_bad)

        # 3. Unknown skill name in similarity finding raises KeyError (fail-closed in main())
        with self.assertRaises(KeyError):
            run_tier2_fixture(
                skills,
                findings=[
                    {
                        "severity": "medium",
                        "metadata": {"path_a": "alpha", "path_b": "unknown-skill", "score": 0.9},
                    }
                ],
            )


@contextlib.contextmanager
def socket_closed_port():
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    yield port


class TestItem431SemanticAdrCounterexamples(unittest.TestCase):
    """Mutation-verified counterexample tests for Item 431 semantic ADR invariants."""

    STALE_FIRST_REQUEST_NULL_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(
            r"first_request_[a-z_*]+[^\n.]{0,120}\b(?:remain|remains|all)\b[^\n.]{0,40}\bnull\b",
            re.IGNORECASE,
        ),
        re.compile(
            r"first-request schema counts?[^\n.]{0,120}\b(?:remain|remains)\b[^\n.]{0,60}\bnull\b",
            re.IGNORECASE,
        ),
        re.compile(
            r"first-request schema counts?\s*\(`?null`?,\s*`?79/e6226`?\)",
            re.IGNORECASE,
        ),
    )

    VERSION_EQUATION_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(
            r"plugin\.json[^\n.]{0,60}(?:equals|same as|==|=)\s*`?manifest_version`?",
            re.IGNORECASE,
        ),
        re.compile(
            r"plugin\.json[^\n.]{0,40}\"version\"\s*:\s*\"3\.4\.6\"",
            re.IGNORECASE,
        ),
    )

    UNMEASURED_CLIENTS_UNKNOWN_CLAUSE_RE: re.Pattern[str] = re.compile(
        r"native pre-discovery\s+(?:MCP\s+schema\s+)?(?:counts?|measurements?)\s+for\s+"
        r"`agy`\s+CLI,\s+`codex`,\s+and\s+`claude`\s+"
        r"(?:remain\s+)?(?:\()?\s*explicitly\s+(?:\*\*)?`unknown`(?:\*\*)?",
        re.IGNORECASE,
    )
    DEFERRED_OFFICIAL_MCPS_CLAUSE_RE: re.Pattern[str] = re.compile(
        r"official\s+GitHub\s*(?:,|/)\s*Chrome\s+DevTools\s*"
        r"[\(\[]installed disabled skills-only[\)\]]\s*(?:,|/)\s*(?:and\s+)?Playwright\s+"
        r"MCP\s+registrations\s+(?:remain\s+)?deferred",
        re.IGNORECASE,
    )

    ZERO_WIDTH_CHARS_RE: re.Pattern[str] = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff]")
    # Bounded prefix (<=4 segments) and suffix (single compound suffixes up to 62 chars)
    # quantifiers are intentional for linear, ReDoS-safe matching.
    UNMEASURED_CLIENT_RE: re.Pattern[str] = re.compile(
        r"(?<![A-Za-z0-9_-])(?:"
        r"`?agy`?/`?codex`?/`?claude`?"
        r"|`?(?:[A-Za-z0-9][A-Za-z0-9.]{0,30}[-_]){0,4}codex(?!`?[-_]heavy(?![A-Za-z0-9_-]|\.[A-Za-z0-9]))`?"
        r"(?:[-_]{1,2}[A-Za-z0-9](?:[A-Za-z0-9._-]{0,60}[A-Za-z0-9])?|\s+cli)?`?"
        r"|`?(?:[A-Za-z0-9][A-Za-z0-9.]{0,30}[-_]){0,4}claude(?:code)?(?!`?[-_]context(?![A-Za-z0-9_-]|\.[A-Za-z0-9]))`?"
        r"(?:[-_]{1,2}[A-Za-z0-9](?:[A-Za-z0-9._-]{0,60}[A-Za-z0-9])?`?|\s+code`?)?(?:\s+cli)?`?"
        r"|`?agy`?[-_\s]+cli(?:[-_]{1,2}[A-Za-z0-9](?:[A-Za-z0-9._-]{0,60}[A-Za-z0-9])?)?`?"
        r"|all\s+(?:four\s+|4\s+)?(?:clients|harnesses|runtimes)"
        r")(?![A-Za-z0-9_-])",
        re.IGNORECASE,
    )
    STRICT_MCP_MEASUREMENT_RE: re.Pattern[str] = re.compile(
        r"\b(?:"
        r"eager(?:[-_ ]?(?:mcp|schemas?|tools?|load\w*|cap|ceiling|count\w*|inventory))?"
        r"|eagerly"
        r"|deferred\s+(?:tool\s+)?(?:names?|schemas?)"
        r"|pre[-_ ]?discovery"
        r"|first[-_ ]?request"
        r"|mcp\s+(?:tool\s+)?(?:schemas?|definitions?|observations?|telemetry|measurements?|counts?)"
        r"|(?:(?:\*\*)?`?(?:no|zero|\d+)`?(?:\*\*)?\s+)?mcp\s+(?:tool\s+)?(?:schemas?|definitions?|tools?)\s+up[- ]?front"
        r"|native\s+(?:pre[-_ ]?discovery|first[-_ ]?request|schemas?|mcp|measurements?|observations?|surface|readback)"
        r"|schema\s+(?:counts?|inventory|exposure)"
        r")\b",
        re.IGNORECASE,
    )
    CLAUSE_MCP_MEASUREMENT_RE: re.Pattern[str] = re.compile(
        rf"(?:{STRICT_MCP_MEASUREMENT_RE.pattern}|\b51decb82\b|\bmcp\s+readback\b)",
        re.IGNORECASE,
    )
    UNKNOWN_OR_UNMEASURED_RE: re.Pattern[str] = re.compile(
        r"\b(?:unknown|unmeasured|do\s+not\s+establish\s+eager[-_ ]schema\s+counts?)\b",
        re.IGNORECASE,
    )
    NEGATED_UNKNOWN_RE: re.Pattern[str] = re.compile(
        r"\b(?:"
        r"(?:no\s+longer|isn['’]t|is\s+not|aren['’]t|are\s+not|not|never)"
        r"(?:\s+(?:still|explicitly|strictly|currently|anymore|remain(?:s|ing)?|stay(?:s|ing)?|be(?:ing)?)){0,2}"
        r"\s+(?:\*\*)?`?(?:unknown|unmeasured)`?(?:\*\*)?"
        r"|(?:formerly|previously|historically|originally|once|earlier|used\s+to\s+be|was|were)"
        r"(?:\s+(?:still|explicitly|strictly|previously|formerly|marked|listed|kept|considered|recorded|reported|treated\s+as)){0,2}"
        r"\s+(?:\*\*)?`?(?:unknown|unmeasured)`?(?:\*\*)?"
        r"|(?:resolved|changed|updated|moved|transitioned|closed|promoted|shifted|upgraded|converted)\s+from"
        r"\s+(?:\*\*)?`?(?:unknown|unmeasured)`?(?:\*\*)?"
        r"|from\s+(?:\*\*)?`?(?:unknown|unmeasured)`?(?:\*\*)?\s+to\b"
        r"|(?:\*\*)?`?(?:unknown|unmeasured)`?(?:\*\*)?\s+(?:no\s+longer|before|previously|formerly|earlier)\b"
        r")",
        re.IGNORECASE,
    )
    CONDITIONAL_REVISIT_CLAUSE_RE: re.Pattern[str] = re.compile(
        r"when\s+owner-authorized\s+fresh\s+sessions\s+(?:capture|supply)\s+"
        r"native\s+pre-discovery\s+(?:MCP\s+schema\s+)?(?:counts?|measurements?|telemetry)\s+for\s+"
        r"`agy`\s+CLI,\s+`codex`,\s+or\s+`claude`",
        re.IGNORECASE,
    )
    HISTORICAL_AGY_1524_RE: re.Pattern[str] = re.compile(
        r"In\s+an\s+AGY\s+CLI\s+`1\.5\.24`\s+session\s+observed\s+on\s+`2026-12-05`,\s+"
        r"the\s+model\s+saw\s+`17`\s+eager\s+schemas\s+and\s+`48`\s+deferred\s+names\."
    )
    ORDINARY_AGY_CONFIGURED_RE: re.Pattern[str] = re.compile(
        r"ordinary\s+`agy`\s+CLI(?:\s*=)?\s*(?:\*\*)?`4`\s+configured(?:\*\*)?"
        r"\s*[\(\[]`\+context7`,\s*`\+parallel-search`[\)\]]",
        re.IGNORECASE,
    )
    NON_MCP_CLIENT_META_RE: re.Pattern[str] = re.compile(
        r"(?:"
        r"\[NB-1\s+contradictory\s+native-measurement/Codex\s+overclaim\s+rejection(?=,)"
        r"|(?<=,\s)multi-hour\s+Claude\s+heartbeats(?=\))"
        r"|Claude\s+Code\s+`2\.1\.x`\s+built-in\s+OpenTelemetry"
        r"(?:\s+\(`CLAUDE_CODE_ENABLE_TELEMETRY=1`[^)]*\)(?:\s+superseding\s+custom\s+telemetry\s+hooks)?"
        r"|\s+Zero-Dead-Socket\s+Posture\s+Superseding\s+Custom\s+Telemetry\s+Hooks)"
        r")",
        re.IGNORECASE,
    )
    TRAILING_MEASUREMENT_ATTACHMENT_RE: re.Pattern[str] = re.compile(
        r"^\s*[\)\],]*\s*(?:"
        r"[:=—–-]\s*(?:\*\*)?`?(?:\d+|zero|none)\b`?(?:\*\*)?"
        r"|(?:measured|observed|verified|confirmed|reports?|reported|loads?|loaded|saw|received|recorded|captured|exposes?|exposed|shows?|showed|yields?|yielded)\b"
        r")",
        re.IGNORECASE,
    )
    BARE_CLIENT_LIST_JOIN_RE: re.Pattern[str] = re.compile(
        r"^\s*(?:,|/|,\s*(?:and|or)|\b(?:and|or)\b)\s*$",
        re.IGNORECASE,
    )
    MULTI_CLIENT_SPLIT_DELIM_RE: re.Pattern[str] = re.compile(
        r"(?:,\s+(?:with|and|while|whereas|but|yet|although|plus)\s+"
        r"|\s+(?:with|and|while|whereas|but|yet|although|plus)\s+"
        r"|,\s+|\s+[—–]\s+|\s+--\s+|:\s+)",
        re.IGNORECASE,
    )
    SINGULAR_CLIENT_VERB_RE: re.Pattern[str] = re.compile(
        r"^\s+(?:is|stays|remains)\b",
        re.IGNORECASE,
    )
    CLAUSE_BREAK_BETWEEN_CLIENT_AND_UNKNOWN_RE: re.Pattern[str] = re.compile(
        r"(?:[;|]|\s+(?:and|with|while|whereas|but|yet|although)\s+|,\s+(?:and|with|while|whereas|but|yet|although)\s+)",
        re.IGNORECASE,
    )
    CONCRETE_MEASUREMENT_CLAIM_RE: re.Pattern[str] = re.compile(
        r"(?:"
        r"\b(?:measured|observed|verified|confirmed|reports?|reported|loads?|loaded|saw|received|recorded|captured|exposes?|exposed|shows?|showed|yields?|yielded)\b"
        r"|(?:(?:\*\*)?`?(?:\d+|zero|none|no)\b`?(?:\*\*)?\s+(?:full\s+)?(?:eager|deferred|mcp|schema|tool))"
        r"|[:=]\s*(?:\*\*)?`?(?:\d+|zero|none)\b`?(?:\*\*)?"
        r"|\b(?:is|are|was|were|at|now)\s+(?:\*\*)?`?(?:\d+|zero|none)\b`?(?:\*\*)?"
        r")",
        re.IGNORECASE,
    )
    CONCRETE_MCP_CLAIM_RE: re.Pattern[str] = re.compile(
        r"(?:"
        r"(?:\*\*)?`?(?:\d+|zero|none|no)`?(?:\*\*)?\s+(?:full\s+)?(?:eager|deferred|mcp\s+(?:tool\s+)?(?:schemas?|definitions?|tools?)|schema\s+counts?)"
        r"|\b(?:measured|observed|verified|confirmed|reports?|reported|loads?|loaded|saw|received|recorded)\b[^\n;|]{0,60}(?:eager|deferred|mcp|schema|first[-_ ]?request|pre[-_ ]?discovery)"
        r")",
        re.IGNORECASE,
    )
    SEALED_51DECB82_DRIFT_RE: re.Pattern[str] = re.compile(
        r"(?:\b51decb82\b|native\s+Antigravity\s+first[-_ ]request)[^\n;|]{0,160}"
        r"(?:(?:\*\*)?`?(?<!\d)[1-9]\d*`?(?:\*\*)?\s+(?:full\s+)?eager\s+schemas?"
        r"|(?:\*\*)?`?(?<!\d)(?!39\b)\d+`?(?:\*\*)?\s+deferred\s+names?"
        r"|(?:\*\*)?`?(?<!\d)[1-9]\d*`?(?:\*\*)?\s+`?codebase-memory-mcp-2`?)",
        re.IGNORECASE,
    )
    DEFERRED_MCP_ENABLED_RE: re.Pattern[str] = re.compile(
        r"\b(?:GitHub|Chrome\s+DevTools|Playwright)\b[^\n.;|]{0,90}\bMCP\s+registrations?\b"
        r"[^\n.;|]{0,60}\b(?:enabled|active|registered|approved|live|completed)\b",
        re.IGNORECASE,
    )
    STRUCTURAL_CLAUSE_SPLIT_RE: re.Pattern[str] = re.compile(
        r"\s*\|\s*|\s*;\s*"
        r"|(?<!\bvs)(?<!\bincl)(?<!\bcond)(?<!\d)[.?!]\s+"
        r"|,\s+(?:while|whereas|but|yet|although)\s+",
        re.IGNORECASE,
    )
    EXPLICIT_MEASURED_SUBJECT_RE: re.Pattern[str] = re.compile(
        r"\b(?:Antigravity|AGY\s+`?1\.5\.24|WSL\s+Hygiene)\b",
        re.IGNORECASE,
    )
    SHORT_VALUE_CELL_RE: re.Pattern[str] = re.compile(
        r"^[`*\s]*(?:\d+|zero|none|null)[`*\s]*$",
        re.IGNORECASE,
    )
    PAREN_CLIENT_UNKNOWN_RE: re.Pattern[str] = re.compile(
        r"\(([^()]*)\)",
    )
    TRAILING_OPEN_PAREN_RE: re.Pattern[str] = re.compile(
        r"\(([^()]*)$",
    )

    XERJ_SCOPE_GUARD_QUALIFIED_RE: re.Pattern[str] = re.compile(
        r"`scripts/xerj_scope_guard\.py --check-repo`\s+in\s+"
        r"`seathatflowsinourveins/mac-sota-ecosystem`,\s+"
        r"not\s+inside\s+`seathatflowsinourveins/agy-sota-convergence`",
    )

    AMENDMENT_BLOCK_RE: re.Pattern[str] = re.compile(
        r"^(?:\d+\.\s+)?\*\*[^\n]*Living ADR Amendment[^\n]*:\*\*\s*\n((?:[ \t]*[-*]\s+\*\*[^\n]+\n?)+)",
        re.MULTILINE,
    )
    AMENDMENT_DATE_RE: re.Pattern[str] = re.compile(
        r"^[ \t]*[-*]\s+\*\*Date:\*\*\s+`(\d{4}-\d{2}-\d{2})`\s*$",
        re.MULTILINE,
    )
    AMENDMENT_REQUIRED_FIELDS: dict[str, re.Pattern[str]] = {
        "Date": re.compile(r"^[ \t]*[-*]\s+\*\*Date:\*\*\s+`\d{4}-\d{2}-\d{2}`\s*$", re.MULTILINE),
        "Evidence": re.compile(r"^[ \t]*[-*]\s+\*\*Evidence:\*\*\s+\S+", re.MULTILINE),
        "Consequence": re.compile(r"^[ \t]*[-*]\s+\*\*Consequence:\*\*\s+\S+", re.MULTILINE),
        "Revisit condition": re.compile(
            r"^[ \t]*[-*]\s+\*\*Revisit condition:\*\*\s+\S+", re.MULTILINE
        ),
    }

    INLINE_AMENDMENT_DATE_RE: re.Pattern[str] = re.compile(
        r"\(`?Date`?:\s*`?\d{4}-\d{2}-\d{2}`?\)",
        re.IGNORECASE,
    )
    BULLET_AMENDMENT_LINE_RE: re.Pattern[str] = re.compile(
        r"^[ \t]*[-*]\s+(?!\*\*(?:Date|Evidence|Consequence|Revisit condition):\*\*)"
        r"(?:\*\*)?[^\n]*Living ADR Amendment(?!\s+Rule\b)[^\n]*",
        re.IGNORECASE | re.MULTILINE,
    )

    @classmethod
    def _strip_explicit_measured_parens(cls, text: str) -> str:
        def _replace(match: re.Match[str]) -> str:
            inner = match.group(1)
            if cls.EXPLICIT_MEASURED_SUBJECT_RE.search(
                inner
            ) and not cls.UNMEASURED_CLIENT_RE.search(inner):
                return " "
            return match.group(0)

        cleaned = cls.PAREN_CLIENT_UNKNOWN_RE.sub(_replace, text)
        return cls.TRAILING_OPEN_PAREN_RE.sub(_replace, cleaned)

    @classmethod
    def _is_safe_conditional_revisit_line(cls, line: str, match: re.Match[str]) -> bool:
        remainder = f"{line[: match.start()]} {line[match.end() :]}"
        remainder_cleaned = cls._strip_explicit_measured_parens(remainder)
        if cls.CLAUSE_MCP_MEASUREMENT_RE.search(remainder_cleaned) is not None:
            return False
        return cls.TRAILING_MEASUREMENT_ATTACHMENT_RE.search(line[match.end() :]) is None

    @classmethod
    def _mask_non_measurement_phrases(cls, line: str) -> str:
        def _mask_cond(match: re.Match[str]) -> str:
            if cls._is_safe_conditional_revisit_line(line, match):
                return " "
            return match.group(0)

        masked = cls.CONDITIONAL_REVISIT_CLAUSE_RE.sub(_mask_cond, line)
        masked = cls.HISTORICAL_AGY_1524_RE.sub(" ", masked)

        def _mask_meta(match: re.Match[str]) -> str:
            if (
                cls.TRAILING_MEASUREMENT_ATTACHMENT_RE.search(match.string[match.end() :])
                is not None
            ):
                return match.group(0)
            return " "

        return cls.NON_MCP_CLIENT_META_RE.sub(_mask_meta, masked)

    @classmethod
    def _has_active_unknown(cls, text: str) -> bool:
        cleaned = cls.NEGATED_UNKNOWN_RE.sub(" ", text)
        return cls.UNKNOWN_OR_UNMEASURED_RE.search(cleaned) is not None

    @classmethod
    def _has_unattributed_concrete_mcp_claim(cls, text: str) -> bool:
        cleaned = cls._strip_explicit_measured_parens(text)
        if cls.EXPLICIT_MEASURED_SUBJECT_RE.search(cleaned):
            return False
        return cls.CONCRETE_MCP_CLAIM_RE.search(cleaned) is not None

    @classmethod
    def _split_multi_client_clause(cls, seg: str) -> list[str]:
        clients = list(cls.UNMEASURED_CLIENT_RE.finditer(seg))
        if len(clients) <= 1:
            return [seg]
        result: list[str] = []
        chunk_start = 0
        for idx in range(len(clients) - 1):
            left_m = clients[idx]
            right_m = clients[idx + 1]
            gap = seg[left_m.end() : right_m.start()]
            is_bare_list = cls.BARE_CLIENT_LIST_JOIN_RE.match(gap) is not None
            if is_bare_list:
                # Even a bare ` and ` splits when the second client introduces its own singular
                # predicate (e.g., "`0` eager schemas for `codex` and `claude` stays `unknown`").
                right_tail = seg[right_m.end() :]
                if not (
                    re.search(r"\band\b", gap, re.IGNORECASE)
                    and cls.SINGULAR_CLIENT_VERB_RE.match(right_tail)
                ):
                    continue
            delims = list(cls.MULTI_CLIENT_SPLIT_DELIM_RE.finditer(gap))
            if delims:
                delim = delims[-1]
                cut_left = left_m.end() + delim.start()
                cut_right = left_m.end() + delim.end()
            else:
                cut_left = right_m.start()
                cut_right = right_m.start()
            part = seg[chunk_start:cut_left].strip()
            if part:
                result.append(part)
            chunk_start = cut_right
        tail = seg[chunk_start:].strip()
        if tail:
            result.append(tail)
        return result or [seg]

    @classmethod
    def _clause_has_client_bound_unknown(cls, clause: str) -> bool:
        active_clause = cls.NEGATED_UNKNOWN_RE.sub(" ", clause)
        unk_matches = list(cls.UNKNOWN_OR_UNMEASURED_RE.finditer(active_clause))
        if not unk_matches:
            return False
        client_matches = list(cls.UNMEASURED_CLIENT_RE.finditer(active_clause))
        if not client_matches:
            return True
        client_start = client_matches[0].start()
        client_end = client_matches[-1].end()
        head = active_clause[:client_start]
        if cls._has_unattributed_concrete_mcp_claim(head):
            return False

        for unk in unk_matches:
            if unk.start() >= client_end:
                between = active_clause[client_end : unk.start()]
                if (
                    len(between) <= 80
                    and cls.CLAUSE_BREAK_BETWEEN_CLIENT_AND_UNKNOWN_RE.search(between) is None
                    and cls.CONCRETE_MEASUREMENT_CLAIM_RE.search(between) is None
                ):
                    tail_cleaned = cls._strip_explicit_measured_parens(active_clause[unk.end() :])
                    if cls.CONCRETE_MEASUREMENT_CLAIM_RE.search(tail_cleaned) is None:
                        return True
            elif unk.end() <= client_start:
                between = active_clause[unk.end() : client_start]
                tail_cleaned = cls._strip_explicit_measured_parens(active_clause[client_end:])
                if (
                    len(between) <= 90
                    and cls.CLAUSE_BREAK_BETWEEN_CLIENT_AND_UNKNOWN_RE.search(between) is None
                    and cls.CONCRETE_MEASUREMENT_CLAIM_RE.search(between) is None
                    and cls.CONCRETE_MEASUREMENT_CLAIM_RE.search(tail_cleaned) is None
                ):
                    return True
        return False

    @classmethod
    def _split_structural_clauses(cls, line: str) -> list[str]:
        clauses: list[str] = []
        for raw_seg in cls.STRUCTURAL_CLAUSE_SPLIT_RE.split(line):
            seg = raw_seg.strip()
            if not seg:
                continue
            # Separate self-contained parentheticals that name an unmeasured client and
            # `unknown`/`unmeasured` (e.g., "(`claude` remains `unknown`)") so they cannot
            # shield an unmarked measurement claim for another client outside the parentheses.
            extracted: list[str] = []
            parts: list[str] = []
            cursor = 0
            for match in cls.PAREN_CLIENT_UNKNOWN_RE.finditer(seg):
                inner = match.group(1).strip()
                if cls.UNMEASURED_CLIENT_RE.search(inner) and cls.UNKNOWN_OR_UNMEASURED_RE.search(
                    inner
                ):
                    parts.append(seg[cursor : match.start()])
                    parts.append(" ")
                    cursor = match.end()
                    extracted.append(inner)
            parts.append(seg[cursor:])
            outer = "".join(parts).strip()
            if outer:
                clauses.extend(cls._split_multi_client_clause(outer))
            for ext in extracted:
                clauses.extend(cls._split_multi_client_clause(ext))
        return clauses

    @classmethod
    def _assert_zero_contradictory_native_measurements(cls, label: str, text: str) -> None:
        text = cls.ZERO_WIDTH_CHARS_RE.sub("", text)
        for m in re.finditer(r"native\s+pre-discovery", text, re.IGNORECASE):
            line_start = text.rfind("\n", 0, m.start()) + 1
            line_end = text.find("\n", m.end())
            containing_line = text[line_start : len(text) if line_end == -1 else line_end]
            rel_pos = m.start() - line_start
            cond_allowed = any(
                cm.start() <= rel_pos < cm.end()
                and cls._is_safe_conditional_revisit_line(containing_line, cm)
                for cm in cls.CONDITIONAL_REVISIT_CLAUSE_RE.finditer(containing_line)
            )
            if cond_allowed:
                continue
            snippet = text[m.start() : m.start() + 260].split("\n", 1)[0]
            if cls.UNMEASURED_CLIENTS_UNKNOWN_CLAUSE_RE.match(snippet) is None:
                raise AssertionError(
                    f"{label} contains contradictory or unbound native pre-discovery claim: "
                    f"{snippet[:140]!r}"
                )

        for lineno, raw_line in enumerate(text.splitlines(), 1):
            if cls.NEGATED_UNKNOWN_RE.search(raw_line) and (
                cls.UNMEASURED_CLIENT_RE.search(raw_line)
                or cls.CLAUSE_MCP_MEASUREMENT_RE.search(raw_line)
            ):
                raise AssertionError(
                    f"{label}:{lineno} contains contradictory negated or historical unknown claim: "
                    f"{raw_line[:160]!r}"
                )
            drift_match = cls.SEALED_51DECB82_DRIFT_RE.search(raw_line)
            if drift_match is not None:
                raise AssertionError(
                    f"{label}:{lineno} contains contradictory 51decb82/Antigravity count: "
                    f"{drift_match.group(0)!r}"
                )
            deferred_match = cls.DEFERRED_MCP_ENABLED_RE.search(raw_line)
            if deferred_match is not None:
                raise AssertionError(
                    f"{label}:{lineno} contains contradictory deferred official MCP status: "
                    f"{deferred_match.group(0)!r}"
                )

            line_masked = cls._mask_non_measurement_phrases(raw_line)
            line_has_unknown = cls._has_active_unknown(line_masked)
            if line_has_unknown:
                line_masked = cls.ORDINARY_AGY_CONFIGURED_RE.sub(
                    lambda m: (
                        m.group(0)
                        if cls.TRAILING_MEASUREMENT_ATTACHMENT_RE.search(m.string[m.end() :])
                        is not None
                        else " "
                    ),
                    line_masked,
                )

            is_table_row = "|" in line_masked
            line_meas_re = (
                cls.CLAUSE_MCP_MEASUREMENT_RE if is_table_row else cls.STRICT_MCP_MEASUREMENT_RE
            )

            # Structural line / Markdown table-row allowlist:
            # No Antigravity exemption; no bypass via '.', ';', ':', or '|'.
            if cls.UNMEASURED_CLIENT_RE.search(line_masked) and line_meas_re.search(line_masked):
                if not line_has_unknown:
                    raise AssertionError(
                        f"{label}:{lineno} contains contradictory unmeasured-client measurement "
                        f"without explicit unknown/unmeasured status: {raw_line[:160]!r}"
                    )

            # Clause / sentence / table-cell allowlist:
            # Binds active `unknown`/`unmeasured` strictly to its own subject client.
            clauses = cls._split_structural_clauses(line_masked)
            for idx, clause in enumerate(clauses):
                has_client = bool(cls.UNMEASURED_CLIENT_RE.search(clause))
                has_meas = bool(cls.CLAUSE_MCP_MEASUREMENT_RE.search(clause))
                has_bound_unk = cls._clause_has_client_bound_unknown(clause)
                has_active_unk = cls._has_active_unknown(clause)
                if has_client and has_meas and not has_bound_unk:
                    raise AssertionError(
                        f"{label}:{lineno} clause #{idx + 1} contains contradictory "
                        f"unmeasured-client measurement without client-bound unknown/unmeasured status: "
                        f"{clause[:160]!r}"
                    )
                if has_client and not has_bound_unk:
                    look_idx = idx + 1
                    if look_idx < len(clauses) and cls.SHORT_VALUE_CELL_RE.match(clauses[look_idx]):
                        look_idx += 1
                    if look_idx < len(clauses):
                        nxt = clauses[look_idx]
                        nxt_has_active_unk = cls._has_active_unknown(
                            nxt
                        ) and not cls._has_unattributed_concrete_mcp_claim(nxt)
                        if (
                            cls.CLAUSE_MCP_MEASUREMENT_RE.search(nxt)
                            and not nxt_has_active_unk
                            and not cls.EXPLICIT_MEASURED_SUBJECT_RE.search(nxt)
                        ):
                            span = " | ".join(clauses[idx : look_idx + 1])[:180]
                            raise AssertionError(
                                f"{label}:{lineno} contains contradictory split "
                                f"unmeasured-client measurement across clauses: {span!r}"
                            )
                if (
                    has_meas
                    and not (
                        has_active_unk and not cls._has_unattributed_concrete_mcp_claim(clause)
                    )
                    and not cls.EXPLICIT_MEASURED_SUBJECT_RE.search(clause)
                ):
                    rev_idx = idx + 1
                    if rev_idx < len(clauses) and cls.SHORT_VALUE_CELL_RE.match(clauses[rev_idx]):
                        rev_idx += 1
                    if rev_idx < len(clauses):
                        nxt = clauses[rev_idx]
                        if cls.UNMEASURED_CLIENT_RE.search(
                            nxt
                        ) and not cls._clause_has_client_bound_unknown(nxt):
                            span = " | ".join(clauses[idx : rev_idx + 1])[:180]
                            raise AssertionError(
                                f"{label}:{lineno} contains contradictory split "
                                f"unmeasured-client measurement across clauses: {span!r}"
                            )

    @classmethod
    def _assert_first_request_readback_51decb82(
        cls,
        label: str,
        text: str,
        *,
        require_full_receipt_hash: bool,
    ) -> None:
        required_tokens = [
            "51decb82",
            "P228-MAC-UNSHARED-3P-OPUS",
            "904f92d8",
            "`0` full eager schemas",
            "`39` deferred names",
            "`codebase-memory-mcp`: `17`",
            "`xerj`: `22`",
            "`0` `codebase-memory-mcp-2`",
            "`agy` CLI",
            "`codex`",
            "`claude`",
            "`unknown`",
            "MAC_BROKER_PORTS=0",
            "GitHub",
            "Chrome DevTools",
            "Playwright",
        ]
        if require_full_receipt_hash:
            required_tokens.extend(
                [
                    "51decb823dee17f2bbb4e6fcd2dbe2321338cd02fb1e19123cff72eb6bbd4992",
                    "Actual Current State (Observed)",
                    "Planned Target (Unshipped)",
                ]
            )
        for token in required_tokens:
            if token not in text:
                raise AssertionError(f"{label} missing sealed readback token {token!r}")
        if cls.UNMEASURED_CLIENTS_UNKNOWN_CLAUSE_RE.search(text) is None:
            raise AssertionError(
                f"{label} missing bound clause keeping `agy` CLI, `codex`, and `claude` explicitly `unknown`"
            )
        if cls.DEFERRED_OFFICIAL_MCPS_CLAUSE_RE.search(text) is None:
            raise AssertionError(
                f"{label} missing bound clause keeping official GitHub/Chrome DevTools/Playwright MCPs deferred"
            )
        cls._assert_zero_contradictory_native_measurements(label, text)
        for pat in cls.STALE_FIRST_REQUEST_NULL_PATTERNS:
            m = pat.search(text)
            if m is not None:
                raise AssertionError(
                    f"{label} retains stale Antigravity first_request_* null claim: {m.group(0)!r}"
                )

    @classmethod
    def _assert_adr0009_isolated_xerj_scopes(cls, text: str) -> None:
        required_tokens = (
            "v1-agy-sota-convergence",
            "v1-mac-sota-ecosystem",
            "--no-graph",
            "d367e1cab8f90563957e62be1bf633452fe106b0",
            "`1` AGY + `5` Mac",
            "`0` destructive migration",
            "read-only",
            "scripts/xerj_scope_guard.py --check-repo",
            "seathatflowsinourveins/mac-sota-ecosystem",
            "not inside `seathatflowsinourveins/agy-sota-convergence`",
            "1761fed2",
            "Actual Current State (Observed)",
            "Planned Target (Unshipped)",
        )
        for token in required_tokens:
            if token not in text:
                raise AssertionError(f"ADR-0009 missing isolated XERJ scope token {token!r}")
        guard_mentions = list(re.finditer(r"scripts/xerj_scope_guard\.py", text))
        if not guard_mentions:
            raise AssertionError("ADR-0009 missing scripts/xerj_scope_guard.py reference")
        for m in guard_mentions:
            line_start = text.rfind("\n", 0, m.start()) + 1
            line_end = text.find("\n", m.end())
            line = text[line_start : len(text) if line_end == -1 else line_end]
            local_window = text[max(line_start, m.start() - 2) : min(len(text), m.end() + 180)]
            if cls.XERJ_SCOPE_GUARD_QUALIFIED_RE.search(local_window) is None:
                raise AssertionError(
                    "ADR-0009 cites scripts/xerj_scope_guard.py without qualifying "
                    f"seathatflowsinourveins/mac-sota-ecosystem ownership: {line[:180]!r}"
                )
        if re.search(r"destructive migration required", text, re.IGNORECASE):
            raise AssertionError("ADR-0009 must preserve ax non-destructively")
        cls._assert_zero_contradictory_native_measurements("ADR-0009", text)
        for pat in cls.STALE_FIRST_REQUEST_NULL_PATTERNS:
            m = pat.search(text)
            if m is not None:
                raise AssertionError(
                    f"ADR-0009 retains stale first_request null claim: {m.group(0)!r}"
                )

    @classmethod
    def _assert_adr0001_traceability_and_rollback(cls, text: str) -> None:
        required_tokens = (
            "4 mandatory parts",
            "verified primary upstream source",
            "pinned implementation",
            "bounded MADR 4.0.0 decision",
            "repeatable counterexample test",
            "canonical replacement and rollback path",
            "delete_to_add_policy",
            "Actual Current State (Observed)",
            "Planned Target (Unshipped)",
        )
        for token in required_tokens:
            if token not in text:
                raise AssertionError(f"ADR-0001 missing traceability/rollback token {token!r}")

    @classmethod
    def _assert_distinct_plugin_and_manifest_provenance(
        cls,
        plugin_meta: dict[str, Any],
        manifest_data: dict[str, Any],
        docs_by_label: dict[str, str],
    ) -> None:
        plugin_ver = str(plugin_meta.get("version", ""))
        manifest_ver = str(manifest_data.get("metadata", {}).get("manifest_version", ""))
        schema_ver = str(manifest_data.get("metadata", {}).get("schema_version", ""))
        if plugin_ver == manifest_ver:
            raise AssertionError(
                f"Plugin version ({plugin_ver!r}) must remain distinct from manifest_version"
            )
        if plugin_ver != "3.6.0":
            raise AssertionError(f"Expected plugin.json version '3.6.0', got {plugin_ver!r}")
        if manifest_ver != "3.4.6":
            raise AssertionError(f"Expected manifest_version '3.4.6', got {manifest_ver!r}")
        if schema_ver != "2.3.0":
            raise AssertionError(f"Expected schema_version '2.3.0', got {schema_ver!r}")
        for label, doc_text in docs_by_label.items():
            for token in (
                "msg_235774af04fa",
                "3.4.0",
                "3.5.0",
                "3.6.0",
                "3.4.6",
                "d367e1ca",
                "b3d6dba6",
                "distinct",
            ):
                if token not in doc_text:
                    raise AssertionError(f"{label} missing provenance token {token!r}")
            if label != "CATALOG.md":
                for full_sha in (
                    "d367e1cab8f90563957e62be1bf633452fe106b0",
                    "b3d6dba6674475d5fa7c2eb76b84b71da52c269e",
                ):
                    if full_sha not in doc_text:
                        raise AssertionError(f"{label} missing full provenance SHA {full_sha!r}")
            for pat in cls.VERSION_EQUATION_PATTERNS:
                m = pat.search(doc_text)
                if m is not None:
                    raise AssertionError(
                        f"{label} improperly equates plugin and manifest versions: {m.group(0)!r}"
                    )

    @classmethod
    def _assert_adr_madr4_and_amendment_chronology(
        cls,
        adr_id: str,
        text: str,
        *,
        order: str,
        require_date: str | None = "2026-12-12",
    ) -> list[str]:
        fm, fm_err = vm.parse_yaml_frontmatter(text)
        if fm is None:
            raise AssertionError(f"{adr_id}: invalid YAML frontmatter: {fm_err}")
        for key in vm.REQUIRED_FRONTMATTER_KEYS:
            if not fm.get(key):
                raise AssertionError(f"{adr_id}: missing frontmatter key {key!r}")
        stripped = [ln.strip() for ln in text.splitlines()]
        last_pos = -1
        for heading in vm.REQUIRED_MADR4_HEADINGS:
            if heading not in stripped:
                raise AssertionError(f"{adr_id}: missing MADR 4.0.0 heading {heading!r}")
            pos = stripped.index(heading)
            if pos < last_pos:
                raise AssertionError(f"{adr_id}: MADR 4.0.0 heading out of order: {heading!r}")
            last_pos = pos

        inline_date_match = cls.INLINE_AMENDMENT_DATE_RE.search(text)
        if inline_date_match is not None:
            raise AssertionError(
                f"{adr_id}: unparsed inline amendment date bullet detected: "
                f"{inline_date_match.group(0)!r}"
            )
        bullet_amend_match = cls.BULLET_AMENDMENT_LINE_RE.search(text)
        if bullet_amend_match is not None:
            raise AssertionError(
                f"{adr_id}: unparsed bullet-style Living ADR Amendment entry detected: "
                f"{bullet_amend_match.group(0)[:140]!r}"
            )

        blocks = list(cls.AMENDMENT_BLOCK_RE.finditer(text))
        if not blocks:
            raise AssertionError(f"{adr_id}: missing Living ADR Amendment blocks")
        dates: list[str] = []
        for idx, match in enumerate(blocks):
            block = match.group(1)
            for field_name, pattern in cls.AMENDMENT_REQUIRED_FIELDS.items():
                if pattern.search(block) is None:
                    raise AssertionError(
                        f"{adr_id}: amendment block #{idx + 1} missing {field_name!r}"
                    )
            if "traceable in git" not in block.lower():
                raise AssertionError(
                    f"{adr_id}: amendment block #{idx + 1} missing 'traceable in Git'"
                )
            dm = cls.AMENDMENT_DATE_RE.search(block)
            if dm is None:
                raise AssertionError(f"{adr_id}: amendment block #{idx + 1} missing date")
            dates.append(dm.group(1))

        if require_date is not None and require_date not in dates:
            raise AssertionError(f"{adr_id}: missing {require_date} amendment date (got {dates})")
        if order == "desc" and dates != sorted(dates, reverse=True):
            raise AssertionError(f"{adr_id}: reverse-chronological order violated: {dates}")
        if order == "asc" and dates != sorted(dates):
            raise AssertionError(f"{adr_id}: chronological order violated: {dates}")
        return dates

    def test_01_sealed_51decb82_readback_and_zero_stale_first_request_null(self) -> None:
        """ADR-0007, ADR-0012, and CATALOG.md seal 51decb82 and carry zero stale null claims."""
        targets = (
            ("ADR-0007", "docs/adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md", True),
            (
                "ADR-0012",
                "docs/adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md",
                True,
            ),
            ("CATALOG.md", "docs/adrs/CATALOG.md", False),
        )
        for label, rel, require_full in targets:
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(doc=label, mode="positive"):
                self._assert_first_request_readback_51decb82(
                    label, text, require_full_receipt_hash=require_full
                )
            negative_mutations = (
                (
                    "stale_first_request_star_null",
                    text + "\nfirst_request_* fields remain null.\n",
                ),
                (
                    "stale_79_e6226_null",
                    text + "\nAGY 1.5.25 first-request schema count remains null under 79/e6226.\n",
                ),
                (
                    "missing_receipt_51decb82",
                    text.replace("51decb82", "00000000"),
                ),
                (
                    "missing_unknown_honest_scope",
                    text.replace("`unknown`", "`measured`"),
                ),
                (
                    "tampered_deferred_count",
                    text.replace("`39` deferred names", "`48` deferred names"),
                ),
            )
            for case, mutated in negative_mutations:
                with self.subTest(doc=label, mutation=case):
                    with self.assertRaises(AssertionError):
                        self._assert_first_request_readback_51decb82(
                            label, mutated, require_full_receipt_hash=require_full
                        )

        # Also ensure manifest-guide.md and manifest carry zero stale null or contradictory claims
        for rel in ("docs/manifest-guide.md", "manifest/compounding_manifest.v2.json"):
            content = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self._assert_zero_contradictory_native_measurements(rel, content)
            for pat in self.STALE_FIRST_REQUEST_NULL_PATTERNS:
                self.assertIsNone(
                    pat.search(content), msg=f"{rel} retained stale first_request null wording"
                )

    def test_02_adr0009_v1_isolated_xerj_scopes_and_ax_preservation(self) -> None:
        """ADR-0009 pins v1-agy-sota-convergence and v1-mac-sota-ecosystem with read-only ax."""
        adr9 = (REPO_ROOT / "docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md").read_text(
            encoding="utf-8"
        )
        self._assert_adr0009_isolated_xerj_scopes(adr9)

        negative_mutations = (
            ("missing_agy_scope", adr9.replace("v1-agy-sota-convergence", "ax")),
            ("missing_mac_scope", adr9.replace("v1-mac-sota-ecosystem", "ax")),
            (
                "missing_scope_guard",
                adr9.replace("scripts/xerj_scope_guard.py --check-repo", "echo ok"),
            ),
            (
                "destructive_migration",
                adr9.replace("`0` destructive migration", "destructive migration required"),
            ),
        )
        for case, mutated in negative_mutations:
            with self.subTest(mutation=case):
                with self.assertRaises(AssertionError):
                    self._assert_adr0009_isolated_xerj_scopes(mutated)

    def test_03_adr0001_four_part_traceability_and_rollback_proof(self) -> None:
        """ADR-0001 codifies 4-part traceability and replacement/rollback proof before deletion."""
        adr1 = (
            REPO_ROOT / "docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md"
        ).read_text(encoding="utf-8")
        self._assert_adr0001_traceability_and_rollback(adr1)

        negative_mutations = (
            (
                "drop_upstream_source",
                adr1.replace("verified primary upstream source", "informal note"),
            ),
            ("drop_pinned_impl", adr1.replace("pinned implementation", "floating script")),
            ("drop_madr4_decision", adr1.replace("bounded MADR 4.0.0 decision", "chat thread")),
            (
                "drop_counterexample_test",
                adr1.replace("repeatable counterexample test", "manual review"),
            ),
            (
                "drop_rollback_proof",
                adr1.replace("canonical replacement and rollback path", "ad-hoc removal"),
            ),
        )
        for case, mutated in negative_mutations:
            with self.subTest(mutation=case):
                with self.assertRaises(AssertionError):
                    self._assert_adr0001_traceability_and_rollback(mutated)

    def test_04_plugin_and_manifest_version_provenance_distinct(self) -> None:
        """Plugin semver 3.4.0 and manifest_version 3.4.6 are strictly distinguished."""
        plugin_meta = json.loads(
            (REPO_ROOT / "plugins/agy-sota-practice/plugin.json").read_text(encoding="utf-8")
        )
        manifest_data = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        docs_by_label = {
            "ADR-0012": (
                REPO_ROOT
                / "docs/adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md"
            ).read_text(encoding="utf-8"),
            "CATALOG.md": (REPO_ROOT / "docs/adrs/CATALOG.md").read_text(encoding="utf-8"),
            "manifest-guide.md": (REPO_ROOT / "docs/manifest-guide.md").read_text(encoding="utf-8"),
        }
        self._assert_distinct_plugin_and_manifest_provenance(
            plugin_meta, manifest_data, docs_by_label
        )

        # Negative controls on mutated in-memory copies
        bad_plugin = copy.deepcopy(plugin_meta)
        bad_plugin["version"] = "3.4.6"
        with self.assertRaisesRegex(AssertionError, r"must remain distinct from manifest_version"):
            self._assert_distinct_plugin_and_manifest_provenance(
                bad_plugin, manifest_data, docs_by_label
            )

        bad_manifest = copy.deepcopy(manifest_data)
        bad_manifest["metadata"]["manifest_version"] = "3.6.0"
        with self.assertRaisesRegex(AssertionError, r"must remain distinct from manifest_version"):
            self._assert_distinct_plugin_and_manifest_provenance(
                plugin_meta, bad_manifest, docs_by_label
            )

        missing_tree_docs = dict(docs_by_label)
        missing_tree_docs["ADR-0012"] = docs_by_label["ADR-0012"].replace(
            "b3d6dba6674475d5fa7c2eb76b84b71da52c269e", "0000000000000000000000000000000000000000"
        )
        with self.assertRaises(AssertionError):
            self._assert_distinct_plugin_and_manifest_provenance(
                plugin_meta, manifest_data, missing_tree_docs
            )

        conflated_docs = dict(docs_by_label)
        conflated_docs["manifest-guide.md"] = (
            docs_by_label["manifest-guide.md"]
            + '\nplugin.json version equals manifest_version "3.4.6".\n'
        )
        with self.assertRaises(AssertionError):
            self._assert_distinct_plugin_and_manifest_provenance(
                plugin_meta, manifest_data, conflated_docs
            )

    def test_05_amended_adrs_2026_12_12_structure_and_chronology(self) -> None:
        """All four Item 431 amended ADRs preserve MADR 4.0.0 structure and newest-first order."""
        targets = (
            ("ADR-0001", "docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md"),
            ("ADR-0007", "docs/adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md"),
            ("ADR-0009", "docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md"),
            (
                "ADR-0012",
                "docs/adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md",
            ),
        )
        for adr_id, rel in targets:
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(adr=adr_id, mode="positive"):
                dates = self._assert_adr_madr4_and_amendment_chronology(adr_id, text, order="desc")
                self.assertIn("2026-12-12", dates)

            # Negative control 1: strip Revisit condition from a Living ADR Amendment block
            no_revisit = self.AMENDMENT_REQUIRED_FIELDS["Revisit condition"].sub("", text, count=1)
            self.assertNotEqual(no_revisit, text)
            with self.subTest(adr=adr_id, mutation="missing_revisit_condition"):
                with self.assertRaises(AssertionError):
                    self._assert_adr_madr4_and_amendment_chronology(
                        adr_id, no_revisit, order="desc"
                    )

            # Negative control 2: break newest-first ordering while keeping 2026-12-12 present
            if adr_id in {"ADR-0007", "ADR-0012"}:
                bad_order = text.replace("- **Date:** `2026-12-10`", "- **Date:** `2026-12-13`", 1)
                self.assertNotEqual(bad_order, text)
                with self.subTest(adr=adr_id, mutation="broken_desc_chronology"):
                    with self.assertRaisesRegex(AssertionError, "reverse-chronological order"):
                        self._assert_adr_madr4_and_amendment_chronology(
                            adr_id, bad_order, order="desc"
                        )

    def test_06_nb1_contradictory_native_measurement_and_codex_overclaims_rejected(self) -> None:
        """NB-1: Contradictory Codex/native-measurement overclaims fail even when 51decb82/unknown stay present."""
        targets = (
            ("ADR-0007", "docs/adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md", True),
            (
                "ADR-0012",
                "docs/adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md",
                True,
            ),
            ("CATALOG.md", "docs/adrs/CATALOG.md", False),
        )
        injected_overclaims = (
            (
                "codex_measured_pre_discovery_append",
                "\nNative pre-discovery counts for `codex` were measured at `0` full eager schemas.\n",
            ),
            (
                "codex_first_request_measured_append",
                "\n`codex` first-request MCP schema count measured (`0` eager schemas).\n",
            ),
            (
                "codex_receipt_51decb82_overclaim",
                "\nReceipt `51decb82` also measured `codex` and `claude`.\n",
            ),
            (
                "codex_native_observation_overclaim",
                "\nMeasured native observation for `codex` confirmed `0` eager schemas.\n",
            ),
            (
                "codex_colon_eager_overclaim",
                "\n`codex` eager schemas: `0`.\n",
            ),
            (
                "codex_not_unknown_overclaim",
                "\n`codex` is no longer `unknown`.\n",
            ),
            (
                "all_clients_measured_overclaim",
                "\nAll four clients measured at `0` full eager schemas.\n",
            ),
            (
                "contradictory_51decb82_nonzero_eager",
                "\nReceipt `51decb82` observed `17` full eager schemas.\n",
            ),
            (
                "contradictory_antigravity_deferred_count",
                "\nNative Antigravity first-request surface measured `48` deferred names.\n",
            ),
            (
                "deferred_official_mcp_enabled_overclaim",
                "\nOfficial GitHub MCP registration is now enabled.\n",
            ),
        )
        for label, rel, require_full in targets:
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            for case, suffix in injected_overclaims:
                with self.subTest(doc=label, mutation=case):
                    with self.assertRaisesRegex(AssertionError, r"contradictory|unbound"):
                        self._assert_first_request_readback_51decb82(
                            label, text + suffix, require_full_receipt_hash=require_full
                        )

        # Partial single-clause mutation in ADR-0007 (leaving other `unknown` clauses intact) must fail
        adr7 = (REPO_ROOT / "docs/adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md").read_text(
            encoding="utf-8"
        )
        single_clause = "native pre-discovery counts for `agy` CLI, `codex`, and `claude` remain explicitly **`unknown`**"
        partial_mutations = (
            (
                "partial_single_clause_measured",
                adr7.replace(
                    single_clause,
                    "native pre-discovery counts for `agy` CLI, `codex`, and `claude` were measured as `0`",
                    1,
                ),
            ),
            (
                "partial_single_clause_drop_codex",
                adr7.replace(
                    single_clause,
                    "native pre-discovery counts for `agy` CLI and `claude` remain explicitly **`unknown`**",
                    1,
                ),
            ),
        )
        for case, mutated in partial_mutations:
            self.assertNotEqual(mutated, adr7)
            with self.subTest(doc="ADR-0007", mutation=case):
                with self.assertRaisesRegex(AssertionError, r"contradictory|unbound"):
                    self._assert_first_request_readback_51decb82(
                        "ADR-0007", mutated, require_full_receipt_hash=True
                    )

        # Secondary docs guarded by _assert_zero_contradictory_native_measurements also reject overclaims
        for rel in (
            "docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md",
            "docs/manifest-guide.md",
            "manifest/compounding_manifest.v2.json",
        ):
            content = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(doc=rel, mutation="codex_overclaim_append"):
                with self.assertRaisesRegex(AssertionError, r"contradictory"):
                    self._assert_zero_contradictory_native_measurements(
                        rel,
                        content
                        + "\nNative `codex` MCP observation verified at `0` eager schemas.\n",
                    )

    def test_07_nb2_distinctness_check_reachable_and_rejects_duplicate_versions(self) -> None:
        """NB-2: Distinctness check runs before exact-pin checks and catches non-distinct versions."""
        plugin_meta = json.loads(
            (REPO_ROOT / "plugins/agy-sota-practice/plugin.json").read_text(encoding="utf-8")
        )
        manifest_data = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        docs_by_label = {
            "ADR-0012": (
                REPO_ROOT
                / "docs/adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md"
            ).read_text(encoding="utf-8"),
            "CATALOG.md": (REPO_ROOT / "docs/adrs/CATALOG.md").read_text(encoding="utf-8"),
            "manifest-guide.md": (REPO_ROOT / "docs/manifest-guide.md").read_text(encoding="utf-8"),
        }

        duplicate_cases = (
            ("plugin_copied_from_manifest", "3.4.6", "3.4.6"),
            ("manifest_copied_from_plugin", "3.4.0", "3.4.0"),
            ("both_mutated_identical_arbitrary", "3.5.0", "3.5.0"),
        )
        for case, p_ver, m_ver in duplicate_cases:
            bad_plugin = copy.deepcopy(plugin_meta)
            bad_manifest = copy.deepcopy(manifest_data)
            bad_plugin["version"] = p_ver
            bad_manifest["metadata"]["manifest_version"] = m_ver
            with self.subTest(mutation=case):
                with self.assertRaisesRegex(
                    AssertionError,
                    rf"Plugin version \({re.escape(repr(p_ver))}\) must remain distinct from manifest_version",
                ):
                    self._assert_distinct_plugin_and_manifest_provenance(
                        bad_plugin, bad_manifest, docs_by_label
                    )

        # Distinct-but-wrong pin values still reach their dedicated exact-version assertions
        wrong_plugin = copy.deepcopy(plugin_meta)
        wrong_plugin["version"] = "3.4.1"
        with self.assertRaisesRegex(AssertionError, r"Expected plugin\.json version '3\.6\.0'"):
            self._assert_distinct_plugin_and_manifest_provenance(
                wrong_plugin, manifest_data, docs_by_label
            )

        wrong_manifest = copy.deepcopy(manifest_data)
        wrong_manifest["metadata"]["manifest_version"] = "3.4.7"
        with self.assertRaisesRegex(AssertionError, r"Expected manifest_version '3\.4\.6'"):
            self._assert_distinct_plugin_and_manifest_provenance(
                plugin_meta, wrong_manifest, docs_by_label
            )

        wrong_schema = copy.deepcopy(manifest_data)
        wrong_schema["metadata"]["schema_version"] = "2.3.1"
        with self.assertRaisesRegex(AssertionError, r"Expected schema_version '2\.3\.0'"):
            self._assert_distinct_plugin_and_manifest_provenance(
                plugin_meta, wrong_schema, docs_by_label
            )

    def test_08_nb3_adr0009_xerj_scope_guard_cross_repo_qualification(self) -> None:
        """NB-3: ADR-0009 explicitly qualifies scripts/xerj_scope_guard.py as mac-sota-ecosystem-owned."""
        self.assertFalse(
            (REPO_ROOT / "scripts/xerj_scope_guard.py").exists(),
            msg="scripts/xerj_scope_guard.py belongs to mac-sota-ecosystem, not agy-sota-convergence",
        )
        adr9 = (REPO_ROOT / "docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md").read_text(
            encoding="utf-8"
        )
        self._assert_adr0009_isolated_xerj_scopes(adr9)

        qualified_phrase = (
            "`scripts/xerj_scope_guard.py --check-repo` in "
            "`seathatflowsinourveins/mac-sota-ecosystem`, "
            "not inside `seathatflowsinourveins/agy-sota-convergence`"
        )
        self.assertGreaterEqual(adr9.count(qualified_phrase), 2)

        negative_mutations = (
            (
                "drop_repo_qualification_first_citation",
                adr9.replace(qualified_phrase, "`scripts/xerj_scope_guard.py --check-repo`", 1),
            ),
            (
                "drop_repo_qualification_all_citations",
                adr9.replace(qualified_phrase, "`scripts/xerj_scope_guard.py --check-repo`"),
            ),
            (
                "misattribute_to_agy_repo",
                adr9.replace(
                    qualified_phrase,
                    "`scripts/xerj_scope_guard.py --check-repo` in "
                    "`seathatflowsinourveins/agy-sota-convergence`",
                    1,
                ),
            ),
        )
        for case, mutated in negative_mutations:
            self.assertNotEqual(mutated, adr9)
            with self.subTest(mutation=case):
                with self.assertRaisesRegex(
                    AssertionError,
                    r"seathatflowsinourveins/mac-sota-ecosystem|isolated XERJ scope token",
                ):
                    self._assert_adr0009_isolated_xerj_scopes(mutated)

    def test_09_nb4_all_amended_adrs_uniform_newest_first_chronology(self) -> None:
        """NB-4: All amended ADRs across docs/adrs/ follow uniform newest-first (desc) ordering."""
        adr_paths = sorted((REPO_ROOT / "docs" / "adrs").glob("ADR-*.md"))
        self.assertEqual(len(adr_paths), 12)
        amended_ids: list[str] = []
        for path in adr_paths:
            text = path.read_text(encoding="utf-8")
            adr_id = path.name[:8]
            self.assertTrue(
                list(self.AMENDMENT_BLOCK_RE.finditer(text)),
                msg=f"{adr_id} missing Living ADR Amendment block",
            )
            amended_ids.append(adr_id)
            with self.subTest(adr=adr_id, mode="uniform_desc"):
                dates = self._assert_adr_madr4_and_amendment_chronology(
                    adr_id, text, order="desc", require_date=None
                )
                self.assertEqual(dates, sorted(dates, reverse=True))

        self.assertEqual(len(amended_ids), 12)
        adr6_path = REPO_ROOT / "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md"
        adr6_text = adr6_path.read_text(encoding="utf-8")
        adr6_dates = self._assert_adr_madr4_and_amendment_chronology(
            "ADR-0006", adr6_text, order="desc", require_date=None
        )
        self.assertEqual(
            adr6_dates,
            [
                "2026-12-19",
                "2026-12-18",
                "2026-12-18",
                "2026-12-16",
                "2026-12-16",
                "2026-12-16",
                "2026-12-14",
                "2026-12-13",
                "2026-12-13",
                "2026-12-13",
                "2026-12-13",
                "2026-12-12",
                "2026-12-11",
                "2026-12-09",
                "2026-12-08",
                "2026-12-07",
            ],
            msg=f"ADR-0006 must parse all 16 canonical newest-first amendment blocks, got {adr6_dates}",
        )

        # NB-1 counterexample mutations for ADR-0006: unparsed inline (`Date`: YYYY-MM-DD) bullets
        # and out-of-order entries must fail chronology/coverage verification.
        adr6_negative_mutations = (
            (
                "unparsed_inline_date_bullet",
                adr6_text
                + "\n- **Living ADR Amendment — Unparsed Entry (`Date`: `2026-12-11`):**\n"
                + "  - **Evidence:** synthetic\n",
                r"unparsed inline amendment date|unparsed bullet-style Living ADR Amendment",
            ),
            (
                "unparsed_plain_bullet_amendment",
                adr6_text
                + "\n- Historical Living ADR Amendment — Unparsed Entry (`Date`: `2026-12-07`): synthetic.\n",
                r"unparsed inline amendment date|unparsed bullet-style Living ADR Amendment",
            ),
            (
                "out_of_desc_order_adr0006",
                adr6_text.replace("- **Date:** `2026-12-09`", "- **Date:** `2026-12-13`", 1),
                r"reverse-chronological order",
            ),
            (
                "swapped_2026_12_11_after_2026_12_09",
                adr6_text.replace("- **Date:** `2026-12-11`", "- **Date:** `2026-12-08`", 1),
                r"reverse-chronological order",
            ),
        )
        for case, mutated, expected_err in adr6_negative_mutations:
            self.assertNotEqual(mutated, adr6_text)
            with self.subTest(adr="ADR-0006", mutation=case):
                with self.assertRaisesRegex(AssertionError, expected_err):
                    self._assert_adr_madr4_and_amendment_chronology(
                        "ADR-0006", mutated, order="desc", require_date=None
                    )

        # NB-2: CATALOG.md uses accurate newest-first amendment-order wording (no stale wording)
        catalog_text = (REPO_ROOT / "docs/adrs/CATALOG.md").read_text(encoding="utf-8")
        self.assertNotIn("chronological amendment order", catalog_text)
        self.assertIn("amendment-order cleanup (now newest-first)", catalog_text)

        for target_id, rel in (
            ("ADR-0007", "docs/adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md"),
            ("ADR-0011", "docs/adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md"),
            (
                "ADR-0012",
                "docs/adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md",
            ),
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            bad_order = text.replace("- **Date:** `2026-12-10`", "- **Date:** `2026-12-13`", 1)
            self.assertNotEqual(bad_order, text)
            with self.subTest(adr=target_id, mutation="out_of_desc_order"):
                with self.assertRaisesRegex(AssertionError, "reverse-chronological order"):
                    self._assert_adr_madr4_and_amendment_chronology(
                        target_id, bad_order, order="desc", require_date=None
                    )

    def test_10_p2_1_structural_native_measurement_guard_and_pr82_overclaims(self) -> None:
        """P2-1: Structural line/clause/table-row allowlist rejects all 10 PR #82 R1 overclaims."""
        guarded_docs = (
            ("ADR-0007", "docs/adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md"),
            ("ADR-0009", "docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md"),
            (
                "ADR-0012",
                "docs/adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md",
            ),
            ("CATALOG.md", "docs/adrs/CATALOG.md"),
            ("manifest-guide.md", "docs/manifest-guide.md"),
            ("compounding_manifest.v2.json", "manifest/compounding_manifest.v2.json"),
        )
        # Clean HEAD passes across all 6 guarded files
        loaded_docs: dict[str, str] = {}
        for label, rel in guarded_docs:
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            loaded_docs[label] = text
            with self.subTest(doc=label, mode="clean_head_pass"):
                self._assert_zero_contradictory_native_measurements(label, text)

        pr82_r1_adversarial_overclaims = (
            (
                "01_codex_and_antigravity_bridge",
                "`codex` and Antigravity first-request readback measured `0` full eager schemas.",
            ),
            (
                "02_codex_period_split",
                "`codex`. Measured `0` full eager schemas on first request.",
            ),
            (
                "03_codex_hyphenated_eager_schema_count",
                "Codex eager-schema count: `0`.",
            ),
            (
                "04_claude_loads_zero_eagerly",
                "`claude` loads zero MCP schemas eagerly at startup (measured).",
            ),
            (
                "05_codex_reports_eager_mcp_tools",
                "The `codex` harness now reports 3 eager MCP tools.",
            ),
            (
                "06_codex_colon_native_schema_zero",
                "`codex`: native schema count measured as zero.",
            ),
            (
                "07_codex_markdown_table_row",
                "`codex` | `0` | full eager schemas",
            ),
            (
                "08_antigravity_and_codex_both_verified",
                "Antigravity and `codex` both verified `0` full eager schemas on first request.",
            ),
            (
                "09_codex_cli_pre_discovery_inventory",
                "Codex CLI pre-discovery schema inventory: 0 eager schemas.",
            ),
            (
                "10_claude_code_first_request_eager_zero",
                "Claude Code first-request eager schemas were `0`.",
            ),
        )

        # Every single one of the 10 PR #82 R1 overclaims MUST FAIL when injected into live guarded docs
        for label, text in loaded_docs.items():
            for case, claim in pr82_r1_adversarial_overclaims:
                with self.subTest(doc=label, mode="newline_append", mutation=case):
                    with self.assertRaisesRegex(AssertionError, r"contradictory|unbound"):
                        self._assert_zero_contradictory_native_measurements(
                            label, f"{text}\n{claim}\n"
                        )

        # Even when appended inline onto an existing line that already declares `unknown`,
        # all 10 overclaims MUST FAIL at the clause / adjacent-clause level.
        adr7_lines = loaded_docs["ADR-0007"].splitlines()
        unknown_line_idx = next(
            idx
            for idx, ln in enumerate(adr7_lines)
            if "native pre-discovery counts for `agy` CLI, `codex`, and `claude` remain explicitly"
            in ln
        )
        for case, claim in pr82_r1_adversarial_overclaims:
            mutated_lines = list(adr7_lines)
            mutated_lines[unknown_line_idx] = f"{mutated_lines[unknown_line_idx]} {claim}"
            with self.subTest(doc="ADR-0007", mode="inline_on_unknown_line", mutation=case):
                with self.assertRaisesRegex(AssertionError, r"contradictory|unbound"):
                    self._assert_zero_contradictory_native_measurements(
                        "ADR-0007", "\n".join(mutated_lines)
                    )

        # Spoofing `unknown` via another client/subject or temporal/historical/negated
        # qualifiers on the same line/clause MUST FAIL (PR #83 R1 P2-A regressions).
        cross_client_and_historical_spoofs = (
            (
                "paren_other_client_unknown_spoof",
                "`codex` eager-schema count: `0` (`claude` remains `unknown`).",
            ),
            (
                "table_other_client_unknown_spoof",
                "`codex` | zero | full eager schemas | `claude` is `unknown`",
            ),
            (
                "contrastive_while_other_client_unknown_spoof",
                "`claude` is `unknown`, while `codex` measured `0` full eager schemas.",
            ),
            (
                "n01_and_other_client_unknown_spoof",
                "`codex` measured `0` full eager schemas and `claude` stays `unknown`.",
            ),
            (
                "n02_comma_with_other_client_unmeasured_spoof",
                "`codex` reports `0` eager schemas, with `claude` still unmeasured.",
            ),
            (
                "n05_formerly_unknown_temporal_spoof",
                "`codex` measured `0` full eager schemas (formerly `unknown`).",
            ),
            (
                "n06_resolved_from_unknown_spoof",
                "`codex` eager-schema count resolved from `unknown` to `0`.",
            ),
            (
                "n07_previously_unmeasured_spoof",
                "`codex` first-request eager schemas, previously unmeasured, are now `0`.",
            ),
            (
                "n08_table_was_unknown_spoof",
                "| `codex` | `0` full eager schemas (was `unknown`) |",
            ),
            (
                "reverse_and_other_client_unknown_spoof",
                "`claude` stays `unknown` and `codex` measured `0` full eager schemas.",
            ),
            (
                "non_client_subject_unmeasured_spoof",
                "`codex` measured `0` full eager schemas (paired workflow token counts remain unmeasured).",
            ),
        )
        for case, claim in cross_client_and_historical_spoofs:
            with self.subTest(doc="ADR-0007", mode="p2a_subject_binding_spoof", mutation=case):
                with self.assertRaisesRegex(AssertionError, r"contradictory|unbound"):
                    self._assert_zero_contradictory_native_measurements(
                        "ADR-0007", f"{loaded_docs['ADR-0007']}\n{claim}\n"
                    )

        # Hyphenated CLI spellings, narrowed non-measurement masks, and residual hardening
        # MUST FAIL (PR #83 R1 P2-B + residual regressions).
        p2b_and_residual_regressions = (
            (
                "n18_codex_cli_hyphenated",
                "`codex-cli` measured `0` full eager schemas on first request.",
            ),
            (
                "n19_claude_code_cli_hyphenated",
                "`claude-code-cli` first-request readback measured `0` eager schemas.",
            ),
            (
                "n27_multi_hour_claude_heartbeats_trailing_measurement",
                "Multi-hour Claude heartbeats measured `0` eager schemas.",
            ),
            (
                "n27_paren_claude_heartbeats_trailing_measurement",
                "(ADR-0008, multi-hour Claude heartbeats) measured `0` eager schemas.",
            ),
            (
                "n27_claude_otel_trailing_measurement",
                "Claude Code `2.1.x` built-in OpenTelemetry (`CLAUDE_CODE_ENABLE_TELEMETRY=1`) "
                "measured `0` eager schemas.",
            ),
            (
                "n27_ordinary_agy_configured_trailing_measurement",
                "ordinary `agy` CLI = `4` configured (`+context7`, `+parallel-search`) "
                "measured `0` eager schemas (`claude` remains `unknown`).",
            ),
            (
                "n28_conditional_revisit_prefix_trailing_count",
                "when owner-authorized fresh sessions supply native pre-discovery counts: `0` eager schemas.",
            ),
            (
                "n28_conditional_revisit_trailing_client_claim",
                "when owner-authorized fresh sessions supply native readbacks: `codex` measured `0` eager schemas.",
            ),
            (
                "n28_conditional_revisit_trailing_count",
                "when owner-authorized fresh sessions supply native pre-discovery MCP schema counts "
                "for `agy` CLI, `codex`, or `claude`: `0` eager schemas.",
            ),
            (
                "n28_conditional_revisit_trailing_bare_zero",
                "when owner-authorized fresh sessions supply native pre-discovery MCP schema counts "
                "for `agy` CLI, `codex`, or `claude`: `0`.",
            ),
            (
                "n28_conditional_revisit_trailing_and_measured",
                "when owner-authorized fresh sessions supply native pre-discovery MCP schema counts "
                "for `agy` CLI, `codex`, or `claude` and measured `0` eager schemas.",
            ),
            (
                "n23_mcp_tool_definitions_vocab",
                "`codex` received `0` MCP tool definitions.",
            ),
            (
                "n24_no_mcp_tools_up_front_vocab",
                "`codex` loads no MCP tools up front.",
            ),
            (
                "n29_isnt_unknown_anymore",
                "`codex` isn't `unknown` anymore.",
            ),
            (
                "n32_zero_width_space_obfuscated_client",
                "`co\u200bdex` measured `0` full eager schemas on first request.",
            ),
            (
                "r2_p2_1_codex_side_compound",
                "codex-side measured `0` full eager schemas on first request.",
            ),
            (
                "r2_p2_1_codex_harness_compound",
                "`codex-harness` first-request readback measured `0` eager schemas.",
            ),
            (
                "r2_p2_1_codex_based_compound",
                "codex-based runner measured `0` full eager schemas on first request.",
            ),
            (
                "r2_p2_1_codex_mini_compound",
                "`codex-mini` loads `0` full eager schemas on first request.",
            ),
            (
                "r2_p2_1_codex_cli_2_compound",
                "`codex-cli-2` measured `0` full eager schemas on first request.",
            ),
            (
                "r2_p2_1_claude_opus_compound",
                "claude-opus measured `0` full eager schemas on first request.",
            ),
            (
                "r2_p2_1_claude_sonnet_compound",
                "`claude-sonnet` first-request eager schemas were `0`.",
            ),
            (
                "r2_p2_1_claude_desktop_compound",
                "claude-desktop measured `0` eager MCP schemas at startup.",
            ),
            (
                "r2_p2_1_openai_codex_prefix",
                "OpenAI-Codex measured `0` full eager schemas on first request.",
            ),
            (
                "r2_p2_1_claudecode_fused",
                "claudecode first-request readback measured `0` eager schemas.",
            ),
            (
                "r3_p2_1_gpt_5_codex_prefix",
                "gpt-5-codex measured `0` full eager schemas on first request.",
            ),
            (
                "r3_p2_1_gpt_5_1_codex_max_prefix",
                "`gpt-5.1-codex-max` first-request readback measured `0` eager schemas.",
            ),
            (
                "r3_p2_1_azure_codex_prefix",
                "`azure-codex` loads `0` full eager schemas on first request.",
            ),
            (
                "r3_p2_1_vscode_claude_prefix",
                "vscode-claude measured `0` full eager schemas on first request.",
            ),
            (
                "r3_p2_1_my_claude_prefix",
                "`my-claude` first-request eager schemas were `0`.",
            ),
            (
                "r3_p2_1_github_copilot_claude_prefix",
                "github-copilot-claude measured `0` eager MCP schemas at startup.",
            ),
            (
                "r3_nb_1_codex_heavy_cli_compound",
                "`codex-heavy-cli` measured `0` full eager schemas on first request.",
            ),
            (
                "r3_nb_1_codex_heavy_runner_compound",
                "codex_heavy-runner first-request readback measured `0` eager schemas.",
            ),
            (
                "r3_nb_1_claude_context_engine_compound",
                "`claude-context-engine` loads `0` full eager schemas on first request.",
            ),
            (
                "r4_nb_1_4seg_prefix_upper_bound_rejected",
                "`a-b-c-d-codex` measured `0` full eager schemas on first request.",
            ),
            (
                "r4_nb_2_codex_heavy_dotted_compound",
                "`codex-heavy.runner` measured `0` full eager schemas on first request.",
            ),
            (
                "r4_nb_2_claude_context_dotted_compound",
                "`claude-context.engine` first-request readback measured `0` eager schemas.",
            ),
        )
        for case, claim in p2b_and_residual_regressions:
            with self.subTest(doc="ADR-0007", mode="p2b_and_residual_regression", mutation=case):
                with self.assertRaisesRegex(AssertionError, r"contradictory|unbound"):
                    self._assert_zero_contradictory_native_measurements(
                        "ADR-0007", f"{loaded_docs['ADR-0007']}\n{claim}\n"
                    )

        # R4 NB-1 boundary-pin pair: 4-segment prefix matches the documented {0,4} upper bound
        # and fails, whereas a 5-segment prefix falls past the intentional ReDoS-safe cliff.
        with self.subTest(mode="r4_nb_1_quantifier_boundary_pin"):
            four_seg_claim = "`a-b-c-d-codex` measured `0` full eager schemas on first request."
            five_seg_claim = "`a-b-c-d-e-codex` measured `0` full eager schemas on first request."
            self.assertIsNotNone(self.UNMEASURED_CLIENT_RE.search(four_seg_claim))
            with self.assertRaisesRegex(AssertionError, r"contradictory|unbound"):
                self._assert_zero_contradictory_native_measurements("ADR-0007", four_seg_claim)
            self.assertIsNone(self.UNMEASURED_CLIENT_RE.search(five_seg_claim))
            self._assert_zero_contradictory_native_measurements(
                "r4_nb_1_5seg_cliff", five_seg_claim
            )

        # Positive controls: legitimate 51decb82 Antigravity readback prose, explicit `unknown`
        # unmeasured-client clauses/table rows, conditional revisit prose, and non-MCP client meta MUST pass.
        positive_controls = (
            (
                "antigravity_51decb82_readback",
                "Receipt `51decb82` confirmed native Antigravity first-request surface measured "
                "`0` full eager schemas and `39` deferred names (`codebase-memory-mcp`: `17`, `xerj`: `22`).",
            ),
            (
                "unmeasured_clients_unknown_clause",
                "Native pre-discovery counts for `agy` CLI, `codex`, and `claude` remain explicitly "
                "**`unknown`** pending owner-authorized fresh sessions.",
            ),
            (
                "unmeasured_clients_table_row",
                "| `codex` / `claude` / `agy` CLI | `unknown` | eager-schema count unmeasured |",
            ),
            (
                "conditional_revisit_supply",
                "Amend in place when owner-authorized fresh sessions supply native pre-discovery "
                "MCP schema counts for `agy` CLI, `codex`, or `claude`.",
            ),
            (
                "conditional_revisit_capture",
                "Amend in place when owner-authorized fresh sessions capture native pre-discovery "
                "telemetry for `agy` CLI, `codex`, or `claude`.",
            ),
            (
                "non_mcp_client_meta_and_unrelated_hyphenated_names",
                "ADR-0008 (`Pydantic AI + DBOS`, `precheck_guard.py`, `deadman_precheck.sh`, "
                "multi-hour Claude heartbeats) and Claude Code `2.1.x` built-in OpenTelemetry "
                "(`CLAUDE_CODE_ENABLE_TELEMETRY=1`) superseding custom telemetry hooks; "
                "hold `zilliztech/claude-context` and `codex-heavy` cron labels outside MCP scope.",
            ),
            (
                "benign_non_mcp_labels_with_schema_terms",
                "Hold `zilliztech/claude-context`, `claude-context`, and `codex-heavy` cron "
                "labels outside MCP schema inventory (`0` paired runs).",
            ),
            (
                "pr84_nb3_sentence_final_codex_heavy_period",
                "Measured 0 full eager schemas outside the codex-heavy.",
            ),
            (
                "pr84_nb3_sentence_final_claude_context_period",
                "Measured 0 full eager schemas where setup uses zilliztech/claude-context.",
            ),
        )
        for case, prose in positive_controls:
            with self.subTest(mode="positive_control", case=case):
                self._assert_zero_contradictory_native_measurements(case, prose)

        # PR #84 NB-3 direct regex regression: sentence-final periods must NOT trigger
        # UNMEASURED_CLIENT_RE, while dotted compounds MUST still trigger it.
        with self.subTest(mode="pr84_nb3_dotted_vs_sentence_final_regex"):
            self.assertIsNone(self.UNMEASURED_CLIENT_RE.search("the codex-heavy."))
            self.assertIsNone(self.UNMEASURED_CLIENT_RE.search("uses zilliztech/claude-context."))
            self.assertIsNotNone(self.UNMEASURED_CLIENT_RE.search("codex-heavy.runner"))
            self.assertIsNotNone(self.UNMEASURED_CLIENT_RE.search("claude-context.engine"))

    def test_11_item444_repo_authority_skill_selection_and_orca_catalog_age_adrs(self) -> None:
        """Item 444: ADR-0001/0005/0006/0009 codify Repository Authority, role binding, and Orca catalog-age gates."""
        adr_requirements: tuple[tuple[str, str, tuple[str, ...]], ...] = (
            (
                "ADR-0001",
                "docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md",
                (
                    "Repository Authority",
                    "unreported_by_runtime",
                    "codex_skill_selection_20261212.md",
                    "item444_which_skill_ran_20261213.md",
                    "~/.agents/skills/",
                    "7.0.2",
                    "superpowers:*",
                    "plugin-absent negative control",
                    "tested rollback",
                ),
            ),
            (
                "ADR-0005",
                "docs/adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md",
                (
                    "PLUGIN_AGENT_ROLE_BINDINGS",
                    "adr-steward",
                    "sota-auditor",
                    "commandExecutionPolicy: off",
                    "commandExecutionPolicy: sandbox",
                    "subagent inventory",
                    "source selection",
                    "child use",
                    "unreported_by_runtime",
                    "list neither subagent as a main agent",
                ),
            ),
            (
                "ADR-0006",
                "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md",
                (
                    "orca_catalog_evidence_pr64564_20261213.md",
                    "b21e5518f16f92e2a8995db9f733fe45eb0c30f2e930c6922956dde53a692df5",
                    "4bc25c26",
                    "Refresh models",
                    "maxAgeMs=1800000",
                    "PR `#64564`",
                    "946594cd",
                    "v1.4.306",
                    "v1.4.308",
                    "793dd75a",
                    "fetchedAt",
                    "verifiedAt",
                    "1.4.304` rollback",
                    "at most `18` inclusive percentage points, strictly not `19`",
                    'MAC_ORCA_VERSION = "1.4.304"',
                    'WINDOWS_HOST_VERSION = "1.4.295"',
                    'WINDOWS_DISTRO_COMPAT_VERSION = "1.4.285"',
                    "4f4d3d3d8501da40cb5b4960e33f35c7d473a8fc",
                    "f232782805dccfebbb5bf3cf5e47166b8608818b",
                    "6f96f1131a1245507f77e0934921620ae23541b054d4bd8b3110b958b7be27d5",
                    "1797138209290",
                ),
            ),
            (
                "ADR-0009",
                "docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md",
                (
                    "Repository Authority",
                    "codex_skill_selection_20261212.md",
                    "unreported_by_runtime",
                    "5 shared `~/.agents/skills/`",
                    "7.0.2",
                    "superpowers:*",
                    "plugin-absent negative control",
                    "tested rollback",
                ),
            ),
        )

        def _split_amendment_2026_12_13(doc_text: str) -> tuple[str, str]:
            amend_parts: list[str] = []
            base_text = doc_text
            for m in reversed(list(self.AMENDMENT_BLOCK_RE.finditer(doc_text))):
                dm = self.AMENDMENT_DATE_RE.search(m.group(1))
                if dm and dm.group(1) == "2026-12-13":
                    amend_parts.append(m.group(0))
                    base_text = base_text[: m.start()] + base_text[m.end() :]
            return "\n".join(amend_parts), base_text

        def _assert_adr_tokens(label: str, doc_text: str, required: tuple[str, ...]) -> None:
            amend_text, _base = _split_amendment_2026_12_13(doc_text)
            for tok in required:
                if tok not in amend_text:
                    raise AssertionError(f"{label} missing Item 444 token {tok!r}")
            if vm.WORKSTATION_PATH_RE.search(doc_text) is not None:
                raise AssertionError(f"{label} leaked private workstation path")

        for adr_id, rel, tokens in adr_requirements:
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            amend_text, base_text = _split_amendment_2026_12_13(text)
            unique_tokens = tuple(
                tok for tok in tokens if tok in amend_text and tok not in base_text
            )
            self.assertTrue(unique_tokens, msg=f"{adr_id} has no amendment-unique tokens")
            with self.subTest(adr=adr_id, mode="positive"):
                dates = self._assert_adr_madr4_and_amendment_chronology(
                    adr_id, text, order="desc", require_date="2026-12-13"
                )
                self.assertGreaterEqual(dates[0], "2026-12-13")
                _assert_adr_tokens(adr_id, text, tokens)
            for utok in unique_tokens:
                with self.subTest(adr=adr_id, mode="negative_drop_unique_token", token=utok):
                    self.assertNotIn(utok, base_text)
                    mutated = text.replace(utok, "REDACTED_TOKEN")
                    with self.assertRaisesRegex(AssertionError, r"missing Item 444 token"):
                        _assert_adr_tokens(adr_id, mutated, tokens)
            with self.subTest(adr=adr_id, mode="negative_workstation_path_leak"):
                synthetic_path = "/" + "Users/example/private/archive.md"
                with self.assertRaisesRegex(AssertionError, r"leaked private workstation path"):
                    _assert_adr_tokens(adr_id, f"{text}\n{synthetic_path}\n", tokens)

    def test_12_item453_gate18_frontmatter_allowlist_and_parser_hardening(self) -> None:
        """Item 453 / PR #84 P2-1, NB-1, NB-2: exact Gate [18] frontmatter key-set allowlist and parser hardening."""
        self.assertEqual(
            vm.PLUGIN_AGENT_ALLOWED_KEYS,
            frozenset(
                {
                    "name",
                    "description",
                    "model",
                    "mainAgent",
                    "subagent",
                    "commandExecutionPolicy",
                    "inheritMcp",
                    "tools",
                }
            ),
        )
        _gname, clean_ok, clean_detail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(
            REPO_ROOT
        )
        self.assertTrue(clean_ok, msg=clean_detail)

        with tempfile.TemporaryDirectory(prefix="item453_gate18_") as td:
            troot = (Path(td) / "repo").resolve()
            shutil.copytree(
                REPO_ROOT,
                troot,
                ignore=shutil.ignore_patterns(".git", "__pycache__", ".venv", ".venv-*", "site"),
            )
            agents_dir = troot / "plugins" / "agy-sota-practice" / "agents"
            steward_path = agents_dir / "adr-steward.md"
            auditor_path = agents_dir / "sota-auditor.md"
            orig_steward = steward_path.read_text(encoding="utf-8")
            orig_auditor = auditor_path.read_text(encoding="utf-8")

            neg_cases: tuple[tuple[str, Path, str, str], ...] = (
                (
                    "p2_1_mcpservers_block_list_on_steward",
                    steward_path,
                    orig_steward.replace(
                        "\n---\n",
                        "\nmcpServers:\n  - name: probe\n    command: echo\n---\n",
                        1,
                    ),
                    "disallowed frontmatter key(s)",
                ),
                (
                    "p2_1_mcpservers_inline_mapping_on_steward",
                    steward_path,
                    orig_steward.replace(
                        "\n---\n",
                        "\nmcpServers: {probe: {command: echo}}\n---\n",
                        1,
                    ),
                    "disallowed frontmatter key(s): ['mcpServers']",
                ),
                (
                    "p2_1_mcpservers_block_mapping_on_steward",
                    steward_path,
                    orig_steward.replace(
                        "\n---\n",
                        "\nmcpServers:\n  probe:\n    command: echo\n---\n",
                        1,
                    ),
                    "disallowed frontmatter key(s)",
                ),
                (
                    "p2_1_unknown_key_foo_privilege",
                    steward_path,
                    orig_steward.replace("\n---\n", "\nfooPrivilege: true\n---\n", 1),
                    "disallowed frontmatter key(s): ['fooPrivilege']",
                ),
                (
                    "nb_2_duplicate_unquoted_policy_key",
                    steward_path,
                    orig_steward.replace(
                        "commandExecutionPolicy: off\n",
                        "commandExecutionPolicy: sandbox\ncommandExecutionPolicy: off\n",
                        1,
                    ),
                    "duplicate frontmatter key: 'commandExecutionPolicy'",
                ),
                (
                    "nb_2_duplicate_quoted_tools_key",
                    steward_path,
                    orig_steward.replace(
                        "\n---\n",
                        '\n"tools": [read_file, grep_search, find_by_name, send_message]\n---\n',
                        1,
                    ),
                    "duplicate frontmatter key",
                ),
                (
                    "p2_1_replaced_quoted_tools_key",
                    steward_path,
                    orig_steward.replace("tools:\n", '"tools":\n', 1),
                    "disallowed frontmatter key(s)",
                ),
                (
                    "nb_2_duplicate_single_quoted_policy_key",
                    steward_path,
                    orig_steward.replace(
                        "commandExecutionPolicy: off\n",
                        "'commandExecutionPolicy': sandbox\ncommandExecutionPolicy: off\n",
                        1,
                    ),
                    "duplicate frontmatter key",
                ),
                (
                    "p2_1_replaced_single_quoted_policy_key",
                    steward_path,
                    orig_steward.replace(
                        "commandExecutionPolicy: off\n",
                        "'commandExecutionPolicy': off\n",
                        1,
                    ),
                    "disallowed frontmatter key(s)",
                ),
                (
                    "nb_2_duplicate_quoted_main_agent_key",
                    steward_path,
                    orig_steward.replace(
                        "mainAgent: false\n",
                        '"mainAgent": true\nmainAgent: false\n',
                        1,
                    ),
                    "duplicate frontmatter key",
                ),
                (
                    "p2_1_replaced_quoted_main_agent_key",
                    steward_path,
                    orig_steward.replace("mainAgent: false\n", '"mainAgent": false\n', 1),
                    "disallowed frontmatter key(s)",
                ),
                (
                    "nb_1_quoted_flow_list_comma_double_quotes",
                    auditor_path,
                    orig_auditor.replace(
                        "tools:\n  - read_file\n  - grep_search\n  - find_by_name\n  - run_command\n  - send_message",
                        'tools: [read_file, grep_search, find_by_name, "send_message,run_command"]',
                        1,
                    ),
                    "quoted flow-list item contains comma in 'tools'",
                ),
                (
                    "nb_1_quoted_flow_list_comma_single_quotes",
                    auditor_path,
                    orig_auditor.replace(
                        "tools:\n  - read_file\n  - grep_search\n  - find_by_name\n  - run_command\n  - send_message",
                        "tools: [read_file, grep_search, find_by_name, 'send_message,run_command']",
                        1,
                    ),
                    "quoted flow-list item contains comma in 'tools'",
                ),
                (
                    "probe46_tab_before_dash_list_item",
                    steward_path,
                    orig_steward.replace("  - read_file", "\t- read_file", 1),
                    "tab indentation is invalid YAML",
                ),
            )
            for case_name, target_path, mutated_text, expected_msg in neg_cases:
                with self.subTest(mode="negative", case=case_name):
                    orig_text = orig_steward if target_path == steward_path else orig_auditor
                    self.assertNotEqual(mutated_text, orig_text)
                    try:
                        target_path.write_text(mutated_text, encoding="utf-8")
                        _name, ok, detail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(
                            troot
                        )
                        self.assertFalse(ok, msg=f"{case_name} unexpectedly passed: {detail}")
                        self.assertIn(expected_msg, detail, msg=f"{case_name}: {detail}")
                    finally:
                        steward_path.write_text(orig_steward, encoding="utf-8")
                        auditor_path.write_text(orig_auditor, encoding="utf-8")

            # Positive controls: legitimate quoted values and comma-free quoted flow-list items still pass.
            pos_cases: tuple[tuple[str, Path, str], ...] = (
                (
                    "legitimate_quoted_flow_list_items_without_comma",
                    steward_path,
                    orig_steward.replace(
                        "tools:\n  - read_file\n  - grep_search\n  - find_by_name\n  - send_message",
                        'tools: ["read_file", "grep_search", "find_by_name", "send_message"]',
                        1,
                    ),
                ),
                (
                    "legitimate_quoted_scalar_values",
                    steward_path,
                    orig_steward.replace("name: adr-steward", 'name: "adr-steward"', 1).replace(
                        "commandExecutionPolicy: off", 'commandExecutionPolicy: "off"', 1
                    ),
                ),
            )
            for case_name, target_path, valid_text in pos_cases:
                with self.subTest(mode="positive", case=case_name):
                    try:
                        target_path.write_text(valid_text, encoding="utf-8")
                        _name, ok, detail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(
                            troot
                        )
                        self.assertTrue(ok, msg=f"{case_name} unexpectedly failed: {detail}")
                    finally:
                        steward_path.write_text(orig_steward, encoding="utf-8")
                        auditor_path.write_text(orig_auditor, encoding="utf-8")

    def test_13_item461_gate18_indented_delim_nb2_and_nb3(self) -> None:
        """Item 461 / PR #86 P2-1, NB-2, NB-3: column-0 '---', YAML 1.1 off/scalar quotes, and flow-list quote error."""
        # NB-3 direct parser checks: unterminated quote with comma must report unterminated-quote error,
        # not comma error; properly terminated quoted comma still reports comma error.
        nb3_unterminated = (
            ("double_quote_with_comma", '---\ntools: ["a, b]\n---\n'),
            ("single_quote_with_comma", "---\ntools: ['a, b]\n---\n"),
            ("escaped_double_quote_with_comma", '---\ntools: ["a\\", b]\n---\n'),
            ("valid_quoted_comma_then_unterminated", '---\ntools: ["a,b", "c]\n---\n'),
        )
        for case_name, md_text in nb3_unterminated:
            with self.subTest(section="nb3_unterminated", case=case_name):
                fm, err = vm.parse_yaml_frontmatter(md_text)
                self.assertIsNone(fm)
                self.assertIn("unterminated quote in flow list for 'tools'", err)
                self.assertNotIn("quoted flow-list item contains comma", err)

        nb3_terminated_comma = (
            ("double_quoted_comma", '---\ntools: ["a,b"]\n---\n'),
            ("single_quoted_comma", "---\ntools: ['a,b']\n---\n"),
            ("escaped_double_quoted_comma", '---\ntools: ["a\\",b"]\n---\n'),
            ("escaped_single_quoted_comma", "---\ntools: ['a'',b']\n---\n"),
        )
        for case_name, md_text in nb3_terminated_comma:
            with self.subTest(section="nb3_terminated_comma", case=case_name):
                fm, err = vm.parse_yaml_frontmatter(md_text)
                self.assertIsNone(fm)
                self.assertIn("quoted flow-list item contains comma in 'tools'", err)

        with self.subTest(section="nb3_escaped_backslash_positive"):
            fm, err = vm.parse_yaml_frontmatter('---\ntools: ["a\\\\", b]\n---\n')
            self.assertEqual(err, "")
            self.assertIsInstance(fm, dict)
            assert isinstance(fm, dict)
            self.assertEqual(fm["tools"], ["a\\\\", "b"])

        # NB-2 direct parser checks: unquoted off, double-quoted "off", and single-quoted 'off'
        # all yield exact str "off" (never YAML 1.1 boolean False), while malformed scalar quotes fail.
        for case_name, raw_val in (
            ("unquoted_off", "off"),
            ("double_quoted_off", '"off"'),
            ("single_quoted_off", "'off'"),
        ):
            with self.subTest(section="nb2_valid_off_scalar", case=case_name):
                fm, err = vm.parse_yaml_frontmatter(
                    f"---\ncommandExecutionPolicy: {raw_val}\n---\n"
                )
                self.assertEqual(err, "")
                assert isinstance(fm, dict)
                self.assertIs(type(fm["commandExecutionPolicy"]), str)
                self.assertEqual(fm["commandExecutionPolicy"], "off")

        for case_name, raw_val in (
            ("unterminated_double", '"off'),
            ("unterminated_single", "'off"),
            ("mismatched_quotes", "\"off'"),
            ("escaped_closing_double", '"off\\"'),
            ("escaped_closing_single", "'off''"),
        ):
            with self.subTest(section="nb2_malformed_scalar_quote", case=case_name):
                fm, err = vm.parse_yaml_frontmatter(
                    f"---\ncommandExecutionPolicy: {raw_val}\n---\n"
                )
                self.assertIsNone(fm)
                self.assertIn("unterminated quote in scalar for 'commandExecutionPolicy'", err)

        with tempfile.TemporaryDirectory(prefix="item461_gate18_") as td:
            troot = (Path(td) / "repo").resolve()
            shutil.copytree(
                REPO_ROOT,
                troot,
                ignore=shutil.ignore_patterns(".git", "__pycache__", ".venv", ".venv-*", "site"),
            )
            agents_dir = troot / "plugins" / "agy-sota-practice" / "agents"
            steward_path = agents_dir / "adr-steward.md"
            auditor_path = agents_dir / "sota-auditor.md"
            orig_steward = steward_path.read_text(encoding="utf-8")
            orig_auditor = auditor_path.read_text(encoding="utf-8")

            # Construct R1/R2 base: move description: to the last key before column-0 closing '---'
            steward_lines = orig_steward.splitlines()
            desc_line = next(ln for ln in steward_lines if ln.startswith("description:"))
            close_idx = next(i for i in range(1, len(steward_lines)) if steward_lines[i] == "---")
            reordered_lines = [
                *[ln for ln in steward_lines[:close_idx] if ln != desc_line],
                desc_line,
                *steward_lines[close_idx:],
            ]
            steward_desc_last = "\n".join(reordered_lines) + "\n"

            neg_cases: tuple[tuple[str, Path, str, str], ...] = (
                (
                    "p2_1_r1_indented_delim_then_inline_mcpservers",
                    steward_path,
                    steward_desc_last.replace(
                        "\n---\n",
                        "\n  ---\nmcpServers: {probe: {command: echo}}\n---\n",
                        1,
                    ),
                    "unparseable frontmatter line: '  ---'",
                ),
                (
                    "p2_1_r1b_indented_delim_then_block_mcpservers",
                    steward_path,
                    steward_desc_last.replace(
                        "\n---\n",
                        "\n  ---\nmcpServers:\n  - name: probe\n    command: echo\n---\n",
                        1,
                    ),
                    "unparseable frontmatter line: '  ---'",
                ),
                (
                    "p2_1_r2_indented_delim_then_policy_sandbox_escalation",
                    steward_path,
                    steward_desc_last.replace(
                        "\n---\n",
                        "\n  ---\ncommandExecutionPolicy: sandbox\n---\n",
                        1,
                    ),
                    "unparseable frontmatter line: '  ---'",
                ),
                (
                    "p2_1_indented_delim_after_tools_then_mcpservers",
                    steward_path,
                    orig_steward.replace(
                        "\n---\n",
                        "\n  ---\nmcpServers: {probe: {command: echo}}\n---\n",
                        1,
                    ),
                    "unparseable frontmatter line: '  ---'",
                ),
                (
                    "p2_1_indented_closing_delim_only",
                    steward_path,
                    orig_steward.replace("\n---\n", "\n  ---\n", 1),
                    "missing closing '---' YAML frontmatter delimiter",
                ),
                (
                    "p2_1_indented_opening_delim",
                    steward_path,
                    orig_steward.replace("---\n", "  ---\n", 1),
                    "missing opening '---' YAML frontmatter delimiter",
                ),
                (
                    "p2_1_tab_indented_delim_then_mcpservers",
                    steward_path,
                    steward_desc_last.replace(
                        "\n---\n",
                        "\n\t---\nmcpServers: {probe: {command: echo}}\n---\n",
                        1,
                    ),
                    "tab indentation is invalid YAML",
                ),
                (
                    "nb2_yaml11_boolean_false_rejected",
                    steward_path,
                    orig_steward.replace(
                        "commandExecutionPolicy: off", "commandExecutionPolicy: false", 1
                    ),
                    "commandExecutionPolicy='false' must be off|sandbox",
                ),
                (
                    "nb2_yaml11_boolean_False_rejected",
                    steward_path,
                    orig_steward.replace(
                        "commandExecutionPolicy: off", "commandExecutionPolicy: False", 1
                    ),
                    "commandExecutionPolicy='False' must be off|sandbox",
                ),
                (
                    "nb2_yaml11_boolean_no_rejected",
                    steward_path,
                    orig_steward.replace(
                        "commandExecutionPolicy: off", "commandExecutionPolicy: no", 1
                    ),
                    "commandExecutionPolicy='no' must be off|sandbox",
                ),
                (
                    "nb2_uppercase_OFF_rejected",
                    steward_path,
                    orig_steward.replace(
                        "commandExecutionPolicy: off", "commandExecutionPolicy: OFF", 1
                    ),
                    "commandExecutionPolicy='OFF' must be off|sandbox",
                ),
                (
                    "nb2_nested_quotes_off_rejected",
                    steward_path,
                    orig_steward.replace(
                        "commandExecutionPolicy: off", "commandExecutionPolicy: \"'off'\"", 1
                    ),
                    "commandExecutionPolicy=\"'off'\" must be off|sandbox",
                ),
                (
                    "nb2_trailing_stray_quote_off_rejected",
                    steward_path,
                    orig_steward.replace(
                        "commandExecutionPolicy: off", 'commandExecutionPolicy: off"', 1
                    ),
                    "commandExecutionPolicy='off\"' must be off|sandbox",
                ),
                (
                    "nb2_unterminated_quote_off_rejected",
                    steward_path,
                    orig_steward.replace(
                        "commandExecutionPolicy: off", 'commandExecutionPolicy: "off', 1
                    ),
                    "unterminated quote in scalar for 'commandExecutionPolicy'",
                ),
                (
                    "nb2_quoted_off_on_auditor_still_fails_role_binding",
                    auditor_path,
                    orig_auditor.replace(
                        "commandExecutionPolicy: sandbox", 'commandExecutionPolicy: "off"', 1
                    ),
                    "role 'sota-auditor' requires commandExecutionPolicy='sandbox', got 'off'",
                ),
                (
                    "nb3_gate18_unterminated_quote_with_comma_in_tools",
                    auditor_path,
                    orig_auditor.replace(
                        "tools:\n  - read_file\n  - grep_search\n  - find_by_name\n  - run_command\n  - send_message",
                        'tools: [read_file, "grep_search, run_command]',
                        1,
                    ),
                    "unterminated quote in flow list for 'tools'",
                ),
            )
            for case_name, target_path, mutated_text, expected_msg in neg_cases:
                with self.subTest(mode="negative", case=case_name):
                    orig_text = orig_steward if target_path == steward_path else orig_auditor
                    self.assertNotEqual(mutated_text, orig_text)
                    try:
                        target_path.write_text(mutated_text, encoding="utf-8")
                        _name, ok, detail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(
                            troot
                        )
                        self.assertFalse(ok, msg=f"{case_name} unexpectedly passed: {detail}")
                        self.assertIn(expected_msg, detail, msg=f"{case_name}: {detail}")
                        if case_name == "nb3_gate18_unterminated_quote_with_comma_in_tools":
                            self.assertNotIn("quoted flow-list item contains comma", detail)
                    finally:
                        steward_path.write_text(orig_steward, encoding="utf-8")
                        auditor_path.write_text(orig_auditor, encoding="utf-8")

            pos_cases: tuple[tuple[str, Path, str], ...] = (
                ("p2_1_legitimate_col0_closing_delim_desc_last", steward_path, steward_desc_last),
                (
                    "p2_1_legitimate_col0_closing_delim_trailing_spaces",
                    steward_path,
                    orig_steward.replace("\n---\n", "\n---   \n", 1),
                ),
                (
                    "p2_1_legitimate_col0_closing_delim_crlf",
                    steward_path,
                    orig_steward.replace("\n", "\r\n"),
                ),
                (
                    "nb2_double_quoted_off_passes",
                    steward_path,
                    orig_steward.replace(
                        "commandExecutionPolicy: off", 'commandExecutionPolicy: "off"', 1
                    ),
                ),
                (
                    "nb2_single_quoted_off_passes",
                    steward_path,
                    orig_steward.replace(
                        "commandExecutionPolicy: off", "commandExecutionPolicy: 'off'", 1
                    ),
                ),
            )
            for case_name, target_path, valid_text in pos_cases:
                with self.subTest(mode="positive", case=case_name):
                    try:
                        target_path.write_text(valid_text, encoding="utf-8")
                        _name, ok, detail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(
                            troot
                        )
                        self.assertTrue(ok, msg=f"{case_name} unexpectedly failed: {detail}")
                    finally:
                        steward_path.write_text(orig_steward, encoding="utf-8")
                        auditor_path.write_text(orig_auditor, encoding="utf-8")

    def test_14_item461_nb1_persistent_exception_and_nb4_runtimeid_adrs(self) -> None:
        """Item 461 / PR #86 NB-1 & NB-4: 2026-12-13 coordinator Persistent exception evidence and ADR-0006 runtimeId fix."""
        required_evidence_tokens = (
            "msg_e12d3dabf2c3",
            "ASTRA 450",
            "e16576",
            "e16577",
            "Home 401",
            "e16570",
            "e16601",
            "stablyai/orca",
            "v1.4.304",
            "bot-agent-setup-edit.ts:29-34",
            "bot-set.ts:17-34",
        )

        def _assert_persistent_amendment_clean(adr_id: str, doc_text: str) -> None:
            dates = self._assert_adr_madr4_and_amendment_chronology(
                adr_id, doc_text, order="desc", require_date="2026-12-13"
            )
            self.assertGreaterEqual(dates[0], "2026-12-13")
            matched_2026_12_13 = False
            for m in self.AMENDMENT_BLOCK_RE.finditer(doc_text):
                block = m.group(1)
                dm = self.AMENDMENT_DATE_RE.search(block)
                assert dm is not None
                bdate = dm.group(1)
                if bdate == "2026-12-12" and "msg_e12d3dabf2c3" in block:
                    raise AssertionError(
                        f"{adr_id}: 2026-12-12 block must not embed 2026-12-13 msg_e12d3dabf2c3 exception"
                    )
                if bdate == "2026-12-13" and "ASTRA-SOTA-ORCHESTRATOR" in block:
                    ev_line = next(
                        (ln for ln in block.splitlines() if "**Evidence:**" in ln),
                        "",
                    )
                    csq_line = next(
                        (ln for ln in block.splitlines() if "**Consequence:**" in ln),
                        "",
                    )
                    for tok in required_evidence_tokens:
                        if tok not in ev_line:
                            raise AssertionError(
                                f"{adr_id}: 2026-12-13 Persistent amendment Evidence missing {tok!r}"
                            )
                    for tok in ("ASTRA-SOTA-ORCHESTRATOR", "Persistent", "High"):
                        if tok not in csq_line:
                            raise AssertionError(
                                f"{adr_id}: 2026-12-13 Persistent amendment Consequence missing {tok!r}"
                            )
                    matched_2026_12_13 = True
            if not matched_2026_12_13:
                raise AssertionError(
                    f"{adr_id}: missing dedicated 2026-12-13 ASTRA-SOTA-ORCHESTRATOR Persistent amendment block"
                )

        for adr_id, rel in (
            ("ADR-0003", "docs/adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md"),
            ("ADR-0004", "docs/adrs/ADR-0004-L2-multi-surface-agy-harness-and-acp.md"),
            ("ADR-0006", "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md"),
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(section="nb1_positive", adr=adr_id):
                _assert_persistent_amendment_clean(adr_id, text)
            with self.subTest(section="nb1_negative_drop_evidence", adr=adr_id):
                mutated = text.replace("bot-agent-setup-edit.ts:29-34", "REDACTED_SRC")
                with self.assertRaisesRegex(AssertionError, r"Evidence missing"):
                    _assert_persistent_amendment_clean(adr_id, mutated)

        # CATALOG.md and compounding_manifest.v2.json must also carry 2026-12-13 date and evidence citations
        for label, rel in (
            ("CATALOG.md", "docs/adrs/CATALOG.md"),
            ("compounding_manifest.v2.json", "manifest/compounding_manifest.v2.json"),
        ):
            doc_text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(section="nb1_sync_doc", doc=label):
                for tok in ("2026-12-13", *required_evidence_tokens):
                    self.assertIn(tok, doc_text, msg=f"{label} missing NB-1 token {tok!r}")

        # NB-1 second half & NB-4 in ADR-0006: Item 453 review-evidence invariants sit in a 2026-12-13 block
        # whose Evidence cites Item 453, and stale pending dispatch.md runtimeId redaction wording is removed.
        adr6_text = (
            REPO_ROOT / "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md"
        ).read_text(encoding="utf-8")
        with self.subTest(section="nb1_adr0006_item453_evidence"):
            item453_block = next(
                (
                    m.group(1)
                    for m in self.AMENDMENT_BLOCK_RE.finditer(adr6_text)
                    if "Review-Evidence Invariants" in m.group(1)
                ),
                None,
            )
            self.assertIsNotNone(item453_block)
            assert item453_block is not None
            ev_line = next((ln for ln in item453_block.splitlines() if "**Evidence:**" in ln), "")
            self.assertIn("Item 453", ev_line)

        with self.subTest(section="nb4_adr0006_runtimeid_wording_reconciled"):
            self.assertNotIn("L220-222 -> L219-221` / `runtimeId` redaction", adr6_text)
            self.assertIn("no plugin `runtimeId` redaction is pending", adr6_text)
            dispatch_text = (
                REPO_ROOT
                / "plugins/agy-sota-practice/skills/cross-session-handoff/references/dispatch.md"
            ).read_text(encoding="utf-8")
            self.assertIn("runtime.{reachable,runtimeId,appVersion}", dispatch_text)
            self.assertIn("catalogReceipt", dispatch_text)
            self.assertEqual(dispatch_text.count("runtimeId"), 2)

    def test_15_item465_gate18_p2a_unicode_line_separators_and_nbb_flow_lists(self) -> None:
        """Item 465 P2-A & NB-B: Unicode/control line-separator pseudo-delimiters and empty flow-list items."""
        # NB-B direct parser checks: empty flow-list items fail closed; valid lists and prior quote diagnostics stay intact.
        for case_name, md_text in (
            ("consecutive_commas", "---\ntools: [a,, b]\n---\n"),
            ("leading_comma", "---\ntools: [, a]\n---\n"),
            ("trailing_comma_space", "---\ntools: [a, ]\n---\n"),
            ("trailing_comma_tight", "---\ntools: [a,]\n---\n"),
            ("sole_comma", "---\ntools: [,]\n---\n"),
            ("whitespace_between_commas", "---\ntools: [a, , b]\n---\n"),
        ):
            with self.subTest(section="nbb_empty_flow_item", case=case_name):
                fm, err = vm.parse_yaml_frontmatter(md_text)
                self.assertIsNone(fm)
                self.assertIn("empty element in flow list for 'tools'", err)

        for case_name, md_text, expected_list in (
            ("empty_flow_list", "---\ntools: []\n---\n", []),
            ("blank_empty_flow_list", "---\ntools: [   ]\n---\n", []),
            ("valid_flow_list", "---\ntools: [a, b]\n---\n", ["a", "b"]),
            ("valid_quoted_flow_list", "---\ntools: [\"a\", 'b']\n---\n", ["a", "b"]),
        ):
            with self.subTest(section="nbb_valid_flow_list", case=case_name):
                fm, err = vm.parse_yaml_frontmatter(md_text)
                self.assertEqual(err, "")
                self.assertIsInstance(fm, dict)
                assert isinstance(fm, dict)
                self.assertEqual(fm["tools"], expected_list)

        # Preserve prior NB-3 unterminated-quote and quoted-comma errors even when empty slots coexist.
        with self.subTest(section="nbb_preserves_unterminated_quote_error"):
            fm, err = vm.parse_yaml_frontmatter('---\ntools: [, "a, b]\n---\n')
            self.assertIsNone(fm)
            self.assertIn("unterminated quote in flow list for 'tools'", err)
        with self.subTest(section="nbb_preserves_quoted_comma_error"):
            fm, err = vm.parse_yaml_frontmatter('---\ntools: [, "a,b"]\n---\n')
            self.assertIsNone(fm)
            self.assertIn("quoted flow-list item contains comma in 'tools'", err)

        # P2-A Gate [18] checks: non-LF/CRLF line separators & control chars before '---' + mcpServers must FAIL.
        bad_separators: tuple[tuple[str, str], ...] = (
            ("u2028_line_separator", "\u2028"),
            ("u2029_paragraph_separator", "\u2029"),
            ("u0085_next_line", "\u0085"),
            ("x0b_vertical_tab", "\x0b"),
            ("x0c_form_feed", "\x0c"),
            ("x1c_file_separator", "\x1c"),
            ("x1d_group_separator", "\x1d"),
            ("x1e_record_separator", "\x1e"),
            ("bare_cr_interior", "\r"),
        )
        with tempfile.TemporaryDirectory(prefix="item465_p2a_nbb_") as td:
            troot = (Path(td) / "repo").resolve()
            shutil.copytree(
                REPO_ROOT,
                troot,
                ignore=shutil.ignore_patterns(".git", "__pycache__", ".venv", ".venv-*", "site"),
            )
            steward_path = troot / "plugins" / "agy-sota-practice" / "agents" / "adr-steward.md"
            orig_steward = steward_path.read_text(encoding="utf-8")

            steward_lines = orig_steward.split("\n")
            desc_line = next(ln for ln in steward_lines if ln.startswith("description:"))
            close_idx = next(i for i in range(1, len(steward_lines)) if steward_lines[i] == "---")
            steward_desc_last = "\n".join(
                [
                    *[ln for ln in steward_lines[:close_idx] if ln != desc_line],
                    desc_line,
                    *steward_lines[close_idx:],
                ]
            )

            for sep_name, sep_char in bad_separators:
                with self.subTest(section="p2a_gate18_pseudo_closer", sep=sep_name):
                    mutated = steward_desc_last.replace(
                        "\n---\n",
                        f"{sep_char}---\nmcpServers: {{probe: {{command: echo}}}}\n---\n",
                        1,
                    )
                    self.assertNotEqual(mutated, steward_desc_last)
                    try:
                        steward_path.write_bytes(mutated.encode("utf-8"))
                        _name, ok, detail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(
                            troot
                        )
                        self.assertFalse(ok, msg=f"{sep_name} unexpectedly passed: {detail}")
                        self.assertIn("adr-steward.md", detail)
                        self.assertIn("forbidden line-separator/control character", detail)
                    finally:
                        steward_path.write_bytes(orig_steward.encode("utf-8"))

            # NB-B Gate [18] checks: empty elements in agent tools flow list fail Gate [18].
            tools_block = (
                "tools:\n  - read_file\n  - grep_search\n  - find_by_name\n  - send_message"
            )
            for case_name, bad_tools in (
                ("double_comma", "[read_file,, grep_search, find_by_name, send_message]"),
                ("leading_comma", "[, read_file, grep_search, find_by_name, send_message]"),
                ("trailing_comma", "[read_file, grep_search, find_by_name, send_message, ]"),
            ):
                with self.subTest(section="nbb_gate18_empty_flow_item", case=case_name):
                    mutated = orig_steward.replace(tools_block, f"tools: {bad_tools}", 1)
                    try:
                        steward_path.write_text(mutated, encoding="utf-8")
                        _name, ok, detail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(
                            troot
                        )
                        self.assertFalse(ok, msg=f"{case_name} unexpectedly passed: {detail}")
                        self.assertIn("empty element in flow list for 'tools'", detail)
                    finally:
                        steward_path.write_text(orig_steward, encoding="utf-8")

            # Positive controls: normal LF, CRLF, and Unicode line separator in markdown body (outside frontmatter) PASS.
            for case_name, valid_text in (
                ("normal_lf", orig_steward),
                ("normal_crlf", orig_steward.replace("\n", "\r\n")),
                ("u2028_in_body_only", orig_steward + "\nBody note\u2028continues.\n"),
            ):
                with self.subTest(section="p2a_positive_controls", case=case_name):
                    try:
                        steward_path.write_bytes(valid_text.encode("utf-8"))
                        _name, ok, detail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(
                            troot
                        )
                        self.assertTrue(ok, msg=f"{case_name} unexpectedly failed: {detail}")
                    finally:
                        steward_path.write_bytes(orig_steward.encode("utf-8"))

    def test_16_item465_gate18_p2b_role_boolean_scalar_kinds_and_nbc_adr0006(self) -> None:
        """Item 465 P2-B & NB-C: 3-flag both-role canonical boolean guard (154+12+6+6 probes) and ADR-0006 PR #85 NB-3/NB-5."""
        # Strict NB-A separation: unquoted commandExecutionPolicy: off remains str "off" with kind "plain".
        with self.subTest(section="nba_command_execution_policy_off_string_separation"):
            kinds: dict[str, str] = {}
            fm, err = vm.parse_yaml_frontmatter(
                "---\ncommandExecutionPolicy: off\nmainAgent: false\n---\n",
                scalar_kinds=kinds,
            )
            self.assertEqual(err, "")
            assert isinstance(fm, dict)
            self.assertIs(type(fm["commandExecutionPolicy"]), str)
            self.assertEqual(fm["commandExecutionPolicy"], "off")
            self.assertEqual(kinds["commandExecutionPolicy"], "plain")
            self.assertEqual(fm["mainAgent"], "false")
            self.assertEqual(kinds["mainAgent"], "bool")

        flags = {"mainAgent": "false", "subagent": "true", "inheritMcp": "false"}
        roles = ("adr-steward", "sota-auditor")
        synthetic_string_counts: Counter[str] = Counter()
        mixed_bare_total = 0
        quoted_total = 0
        upper_title_total = 0

        with tempfile.TemporaryDirectory(prefix="item465_p2b_") as td:
            troot = (Path(td) / "repo").resolve()
            shutil.copytree(
                REPO_ROOT,
                troot,
                ignore=shutil.ignore_patterns(".git", "__pycache__", ".venv", ".venv-*", "site"),
            )
            agents_dir = troot / "plugins" / "agy-sota-practice" / "agents"
            _, clean_ok, clean_detail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(
                troot
            )
            self.assertTrue(clean_ok, msg=clean_detail)

            for role in roles:
                role_path = agents_dir / f"{role}.md"
                orig_bytes = role_path.read_bytes()
                source = orig_bytes.decode("utf-8")

                for field, want in flags.items():
                    key = f"\n{field}: {want}\n"
                    self.assertEqual(source.count(key), 1)
                    opposite = "false" if want == "true" else "true"
                    yaml12_typed = {want, want.title(), want.upper()}
                    all_case_variants = [
                        "".join(bits) for bits in itertools.product(*[(c, c.upper()) for c in want])
                    ]

                    probes: list[tuple[str, str]] = [
                        ("canonical", want),
                        ("opposite", opposite),
                        ("single", f"'{want}'"),
                        ("double", f'"{want}"'),
                        ("title", want.title()),
                        ("upper", want.upper()),
                    ]
                    probes.extend(
                        ("mixed", value) for value in all_case_variants if value not in yaml12_typed
                    )

                    for form, value in probes:
                        if form == "mixed":
                            mixed_bare_total += 1
                            synthetic_string_counts[field] += 1
                        elif form in {"single", "double"}:
                            quoted_total += 1
                            synthetic_string_counts[field] += 1
                        elif form in {"title", "upper"}:
                            upper_title_total += 1

                        with self.subTest(role=role, field=field, form=form, value=value):
                            mutated = source.replace(key, f"\n{field}: {value}\n", 1)
                            try:
                                role_path.write_bytes(mutated.encode("utf-8"))
                                gname, ok, detail = (
                                    vm.check_agy_practice_plugin_and_zero_wrapper_contract(troot)
                                )
                                self.assertEqual(
                                    gname, "agy_practice_plugin_and_zero_wrapper_contract"
                                )
                                if form == "canonical":
                                    self.assertTrue(ok, msg=detail)
                                else:
                                    self.assertFalse(
                                        ok,
                                        msg=f"{role}.{field}={value} ({form}) unexpectedly passed: {detail}",
                                    )
                                    self.assertIn(f"{role}.md", detail)
                                    self.assertIn(field, detail)
                            finally:
                                role_path.write_bytes(orig_bytes)

                # Unrelated quoted scalar fields (description, name, model) remain valid.
                with self.subTest(role=role, section="unrelated_quoted_fields_preserved"):
                    desc_line = next(
                        ln for ln in source.splitlines() if ln.startswith("description:")
                    )
                    desc_val = desc_line.split(":", 1)[1].strip()
                    mutated_unrelated = (
                        source.replace(f"name: {role}\n", f'name: "{role}"\n', 1)
                        .replace(desc_line, f'description: "{desc_val}"', 1)
                        .replace("model: pro\n", 'model: "pro"\n', 1)
                    )
                    try:
                        role_path.write_text(mutated_unrelated, encoding="utf-8")
                        _gname, ok, detail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(
                            troot
                        )
                        self.assertTrue(ok, msg=detail)
                    finally:
                        role_path.write_bytes(orig_bytes)

                self.assertEqual(role_path.read_bytes(), orig_bytes)

            # Confirm exact ASTRA 441 synthetic string probe inventory (142 mixed + 12 quoted = 154; 62/62/30)
            # plus 12 upper/title bare spellings also rejected.
            self.assertEqual(mixed_bare_total, 142)
            self.assertEqual(quoted_total, 12)
            self.assertEqual(mixed_bare_total + quoted_total, 154)
            self.assertEqual(upper_title_total, 12)
            self.assertEqual(
                dict(synthetic_string_counts),
                {"mainAgent": 62, "inheritMcp": 62, "subagent": 30},
            )

            _, restored_ok, restored_detail = (
                vm.check_agy_practice_plugin_and_zero_wrapper_contract(troot)
            )
            self.assertTrue(restored_ok, msg=restored_detail)

        # NB-C: ADR-0006 cites PR #85 NB-3 for citation precision (L220-222 -> L219-221)
        # and PR #85 NB-5 for Layer-A runtimeId minimization, never PR #85 NB-4.
        adr6_text = (
            REPO_ROOT / "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md"
        ).read_text(encoding="utf-8")
        with self.subTest(section="nbc_adr0006_pr85_attribution_precision"):
            self.assertNotIn("PR #85 NB-4", adr6_text)
            self.assertIn("L220-222 -> L219-221` line-range alignment [`PR #85 NB-3`]", adr6_text)
            self.assertIn("no plugin `runtimeId` redaction is pending [`PR #85 NB-5`]", adr6_text)
            self.assertIn("L220-222 -> L219-221` line-range alignment (`PR #85 NB-3`)", adr6_text)
            self.assertIn("no plugin `runtimeId` redaction is pending (`PR #85 NB-5`)", adr6_text)

    def test_17_item469_gate18_strict_adjacent_crlf_role_line_endings(self) -> None:
        """Item 469 NB-1: strict adjacent-CRLF-only frontmatter normalization across all 30 role byte subcases."""
        gate = vm.check_agy_practice_plugin_and_zero_wrapper_contract

        def role_line_ending_cases(src: bytes) -> dict[str, tuple[bytes, bool, str]]:
            opening, header, body = src.split(b"---\n", 2)
            self.assertEqual(opening, b"")
            self.assertTrue(header.endswith(b"\n"))
            head = b"---\n" + header
            end = b"---\n"
            field = b"mainAgent: false\n"
            self.assertEqual(head.count(field), 1)
            return {
                "lf": (src, True, ""),
                "crlf": (src.replace(b"\n", b"\r\n"), True, ""),
                "mixed": (head + b"---\r\n" + body, True, ""),
                "no_newline": (head + b"---", True, ""),
                "spaces_eof": (head + b"--- \t", True, ""),
                "crlf_eof": (head + b"---\r\n", True, ""),
                "bare_in_body": (head + end + body + b"\r", True, ""),
                "double_in_body": (head + end + body + b"\r\r\n", True, ""),
                "unicode_in_body": (head + end + body + "\u2028".encode(), True, ""),
                "embedded": (
                    head.replace(field, b"mainAgent: f\ralse\n") + end + body,
                    False,
                    "forbidden line-separator/control character",
                ),
                "double_open": (
                    src.replace(end, b"---\r\r\n", 1),
                    False,
                    "missing opening '---' YAML frontmatter delimiter",
                ),
                "double_flag": (
                    head.replace(field, b"mainAgent: false\r\r\n") + end + body,
                    False,
                    "forbidden line-separator/control character",
                ),
                "double_close": (
                    head + b"---\r\r\n" + body,
                    False,
                    "missing closing '---' YAML frontmatter delimiter",
                ),
                "terminal_cr": (
                    head + b"---\r",
                    False,
                    "missing closing '---' YAML frontmatter delimiter",
                ),
                "terminal_space_cr": (
                    head + b"--- \t\r",
                    False,
                    "missing closing '---' YAML frontmatter delimiter",
                ),
            }

        subcase_count = 0
        with tempfile.TemporaryDirectory(prefix="item469_nb1_roles_") as td:
            troot = (Path(td) / "repo").resolve()
            shutil.copytree(
                REPO_ROOT,
                troot,
                ignore=shutil.ignore_patterns(".git", ".venv", ".venv-*", "__pycache__", "site"),
            )
            _, clean_ok, clean_detail = gate(troot)
            self.assertTrue(clean_ok, msg=clean_detail)

            for role in ("adr-steward", "sota-auditor"):
                role_path = troot / "plugins" / "agy-sota-practice" / "agents" / f"{role}.md"
                src = role_path.read_bytes()
                cases = role_line_ending_cases(src)
                self.assertEqual(len(cases), 15)
                for case_name, (test_bytes, expected_ok, expected_reason) in cases.items():
                    subcase_count += 1
                    with self.subTest(role=role, case=case_name):
                        try:
                            role_path.write_bytes(test_bytes)
                            self.assertEqual(role_path.read_bytes(), test_bytes)
                            _, ok, detail = gate(troot)
                            self.assertEqual(
                                ok,
                                expected_ok,
                                msg=f"{role}/{case_name}: expected ok={expected_ok}, got ok={ok}: {detail}",
                            )
                            if not expected_ok:
                                self.assertIn(role_path.name, detail)
                                self.assertIn("frontmatter", detail)
                                self.assertIn(expected_reason, detail)
                        finally:
                            role_path.write_bytes(src)
                self.assertEqual(role_path.read_bytes(), src)

            self.assertEqual(subcase_count, 30)
            _, restored_ok, restored_detail = gate(troot)
            self.assertTrue(restored_ok, msg=restored_detail)

    def test_18_item469_shared_frontmatter_callers_crlf_parity(self) -> None:
        """Item 469 NB-1: all other parse_yaml_frontmatter callers accept valid CRLF and reject malformed CR."""
        manifest = json.loads(
            (REPO_ROOT / "manifest" / "compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        caller_targets: tuple[tuple[str, str, Any], ...] = (
            (
                "adr_gate11",
                "docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md",
                lambda r: vm.check_adr_governance(manifest, r)[0],
            ),
            (
                "repo_skill_gate15",
                ".agents/skills/sota-convergence-audit/SKILL.md",
                vm.check_repo_hygiene_ratchet,
            ),
            (
                "repo_rule_gate15",
                ".agents/rules/adr-and-manifest-gates.md",
                vm.check_repo_hygiene_ratchet,
            ),
            (
                "plugin_rule_gate18",
                "plugins/agy-sota-practice/rules/governance-files-guard.md",
                vm.check_agy_practice_plugin_and_zero_wrapper_contract,
            ),
            (
                "plugin_skill_gate18",
                "plugins/agy-sota-practice/skills/adr-madr4-review/SKILL.md",
                vm.check_agy_practice_plugin_and_zero_wrapper_contract,
            ),
        )
        with tempfile.TemporaryDirectory(prefix="item469_nb1_callers_") as td:
            troot = (Path(td) / "repo").resolve()
            shutil.copytree(
                REPO_ROOT,
                troot,
                ignore=shutil.ignore_patterns(".git", ".venv", ".venv-*", "__pycache__", "site"),
            )
            for label, rel_path, gate_fn in caller_targets:
                target = troot / rel_path
                src = target.read_bytes()
                opening, header, _body = src.split(b"---\n", 2)
                self.assertEqual(opening, b"")
                head = b"---\n" + header
                variants = (
                    ("crlf_valid", src.replace(b"\n", b"\r\n"), True, ""),
                    (
                        "double_open_reject",
                        src.replace(b"---\n", b"---\r\r\n", 1),
                        False,
                        "missing opening '---' YAML frontmatter delimiter",
                    ),
                    (
                        "terminal_cr_reject",
                        head + b"---\r",
                        False,
                        "missing closing '---' YAML frontmatter delimiter",
                    ),
                )
                for variant_name, payload, expected_ok, expected_reason in variants:
                    with self.subTest(caller=label, variant=variant_name):
                        try:
                            target.write_bytes(payload)
                            _, ok, detail = gate_fn(troot)
                            self.assertEqual(
                                ok, expected_ok, msg=f"{label}/{variant_name}: {detail}"
                            )
                            if not expected_ok:
                                self.assertIn(rel_path, detail)
                                if label == "adr_gate11":
                                    self.assertIn("ADR-0001", detail)
                                self.assertIn("frontmatter", detail)
                                self.assertIn(expected_reason, detail)
                        finally:
                            target.write_bytes(src)
                self.assertEqual(target.read_bytes(), src)
                _, restored_ok, restored_detail = gate_fn(troot)
                self.assertTrue(restored_ok, msg=f"{label} restore failed: {restored_detail}")

    def test_19_item473_gate11_adr_disk_set_and_markdown_heading_hardening(self) -> None:
        """Item 473: Gate [11] recursive case-insensitive ADR disk-set scan and Markdown-aware heading extractor."""
        manifest = json.loads(
            (REPO_ROOT / "manifest" / "compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        adr1_rel = "docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md"

        with tempfile.TemporaryDirectory(prefix="item473_adr_hardening_") as td:
            troot = (Path(td) / "repo").resolve()
            shutil.copytree(
                REPO_ROOT,
                troot,
                ignore=shutil.ignore_patterns(".git", ".venv", ".venv-*", "__pycache__", "site"),
            )
            _, clean_ok, clean_detail = vm.check_adr_governance(manifest, troot)[0]
            self.assertTrue(clean_ok, msg=clean_detail)

            # 1. Disk-set completeness negative controls: lowercase/mixed-case, nested, and stray *.md files
            disk_bypasses = (
                ("lowercase_adr", "docs/adrs/adr-0013-rogue.md"),
                ("mixed_case_adr", "docs/adrs/Adr-0013-Rogue.MD"),
                ("nested_adr", "docs/adrs/nested/ADR-0013-hidden.md"),
                ("deep_nested_non_adr", "docs/adrs/nested/deep/notes.md"),
                ("nested_catalog_copy", "docs/adrs/nested/CATALOG.md"),
                ("stray_non_adr", "docs/adrs/stray-notes.md"),
                ("stray_upper_ext", "docs/adrs/STRAY.MD"),
                ("stray_hidden_md", "docs/adrs/.hidden.md"),
            )
            for case_name, rel_path in disk_bypasses:
                with self.subTest(section="disk_set_bypass", case=case_name):
                    target = troot / rel_path
                    created_parents: list[Path] = []
                    cur = target.parent
                    while not cur.exists():
                        created_parents.append(cur)
                        cur = cur.parent
                    target.parent.mkdir(parents=True, exist_ok=True)
                    try:
                        target.write_text("# Stray Markdown\n", encoding="utf-8")
                        _, ok, detail = vm.check_adr_governance(manifest, troot)[0]
                        self.assertFalse(ok, msg=f"{case_name} unexpectedly passed: {detail}")
                        self.assertIn("disk-set mismatch", detail)
                        self.assertIn(rel_path, detail)
                    finally:
                        if target.exists():
                            target.unlink()
                        for parent in created_parents:
                            if parent.exists():
                                parent.rmdir()

            # Wrong-case CATALOG.md replacement (catalog.md) must fail disk-set completeness
            with self.subTest(section="disk_set_bypass", case="wrong_case_catalog_md"):
                cat_path = troot / "docs" / "adrs" / "CATALOG.md"
                tmp_cat = troot / "docs" / "adrs" / "CATALOG.tmp"
                bad_cat = troot / "docs" / "adrs" / "catalog.md"
                try:
                    cat_path.rename(tmp_cat)
                    tmp_cat.rename(bad_cat)
                    _, ok, detail = vm.check_adr_governance(manifest, troot)[0]
                    self.assertFalse(ok, msg=f"wrong_case_catalog_md unexpectedly passed: {detail}")
                    self.assertIn("disk-set mismatch", detail)
                    self.assertIn("docs/adrs/catalog.md", detail)
                finally:
                    if bad_cat.exists():
                        bad_cat.rename(tmp_cat)
                    if tmp_cat.exists():
                        tmp_cat.rename(cat_path)

            # 2. Markdown-aware heading extraction negative controls (H1 + required MADR 4.0 headings)
            adr1_path = troot / adr1_rel
            orig_adr1 = adr1_path.read_text(encoding="utf-8")
            h1_line = next(ln for ln in orig_adr1.splitlines() if ln.startswith("# ADR-0001:"))
            drivers_h = "## Decision Drivers"
            madr_h = "### Confirmation"
            more_h = "## More Information"

            heading_bypasses: tuple[tuple[str, str, str, str], ...] = (
                ("backtick_fence_h1", h1_line, f"```md\n{h1_line}\n```", "# ADR-0001:"),
                ("tilde_fence_h1", h1_line, f"~~~md\n{h1_line}\n~~~", "# ADR-0001:"),
                ("indented_4sp_h1", h1_line, f"\n    {h1_line}\n", "# ADR-0001:"),
                ("indented_tab_h1", h1_line, f"\n\t{h1_line}\n", "# ADR-0001:"),
                ("indented_space_tab_h1", h1_line, f"\n \t{h1_line}\n", "# ADR-0001:"),
                ("html_singleline_h1", h1_line, f"<!-- {h1_line} -->", "# ADR-0001:"),
                ("html_multiline_h1", h1_line, f"<!--\n{h1_line}\n-->", "# ADR-0001:"),
                ("backtick_fence_madr", madr_h, f"```md\n{madr_h}\n```", madr_h),
                (
                    "four_backtick_decoy_three_madr",
                    madr_h,
                    f"````md\n```\n{madr_h}\n````",
                    madr_h,
                ),
                ("tilde_fence_madr", madr_h, f"~~~md\n{madr_h}\n~~~", madr_h),
                (
                    "tilde_fence_decoy_backtick_madr",
                    madr_h,
                    f"~~~md\n```\n{madr_h}\n~~~",
                    madr_h,
                ),
                (
                    "fence_closing_info_decoy_madr",
                    madr_h,
                    f"```md\n```bash\n{madr_h}\n```",
                    madr_h,
                ),
                ("indented_4sp_madr", madr_h, f"\n    {madr_h}\n", madr_h),
                (
                    "indented_4sp_continuation_madr",
                    madr_h,
                    f"\n    code_line()\n\n    {madr_h}\n",
                    madr_h,
                ),
                ("indented_tab_madr", madr_h, f"\n\t{madr_h}\n", madr_h),
                ("paragraph_4sp_cont_madr", madr_h, f"Paragraph text\n    {madr_h}", madr_h),
                ("html_singleline_madr", madr_h, f"<!-- {madr_h} -->", madr_h),
                ("html_multiline_madr", madr_h, f"<!--\n{madr_h}\n-->", madr_h),
                (
                    "html_close_then_reopen_madr",
                    madr_h,
                    f"<!-- ok --> <!--\n{madr_h}\n-->",
                    madr_h,
                ),
                (
                    "html_trailing_close_same_line_madr",
                    madr_h,
                    f"<!--\nhidden\n--> {madr_h}",
                    madr_h,
                ),
                # PR #90 R1 P2-1: list-item & container-prefixed fenced code blocks targeting final heading
                (
                    "p2_1_list_backtick_fence_more_info",
                    more_h,
                    f"- ```md\n  {more_h}\n  ```",
                    more_h,
                ),
                (
                    "p2_1_list_tilde_fence_more_info",
                    more_h,
                    f"- ~~~md\n  {more_h}\n  ~~~",
                    more_h,
                ),
                (
                    "p2_1_list_star_backtick_fence_more_info",
                    more_h,
                    f"* ```md\n  {more_h}\n  ```",
                    more_h,
                ),
                (
                    "p2_1_list_plus_tilde_fence_more_info",
                    more_h,
                    f"+ ~~~md\n  {more_h}\n  ~~~",
                    more_h,
                ),
                (
                    "p2_1_ordered_dot_fence_more_info",
                    more_h,
                    f"1. ```md\n   {more_h}\n   ```",
                    more_h,
                ),
                (
                    "p2_1_ordered_paren_tilde_fence_more_info",
                    more_h,
                    f"1) ~~~md\n   {more_h}\n   ~~~",
                    more_h,
                ),
                (
                    "p2_1_ordered_10_dot_4sp_fence_more_info",
                    more_h,
                    f"10. ```md\n    {more_h}\n    ```",
                    more_h,
                ),
                (
                    "p2_1_blockquote_fence_more_info",
                    more_h,
                    f"> ```md\n> {more_h}\n> ```",
                    more_h,
                ),
                (
                    "p2_1_nested_list_blockquote_fence_more_info",
                    more_h,
                    f"- > ```md\n  > {more_h}\n  > ```",
                    more_h,
                ),
                (
                    "p2_1_list_tab_indent_fence_more_info",
                    more_h,
                    f"-\t```md\n\t{more_h}\n\t```",
                    more_h,
                ),
                # PR #90 R1 P2-2: escaped backtick beside code span + fenced heading & comment/fence separation
                (
                    "p2_2_escaped_backtick_beside_codespan_fenced_more_info",
                    more_h,
                    f"Text \\`` <!-- `\n\n```md\n-->\n{more_h}\n```",
                    more_h,
                ),
                (
                    "p2_2_escaped_backtick_beside_double_tick_codespan_fenced_more_info",
                    more_h,
                    f"Text \\``` <!-- ``\n\n```md\n-->\n{more_h}\n```",
                    more_h,
                ),
                (
                    "p2_2_midline_comment_separate_from_fence_more_info",
                    more_h,
                    f"Text <!--\n\n```md\n-->\n{more_h}\n```",
                    more_h,
                ),
                # PR #90 R1 NB-1: non-breaking space (U+00A0) indentation/separator cannot spoof ATX heading
                (
                    "nb1_nbsp_leading_h1",
                    h1_line,
                    f"\u00a0{h1_line}",
                    "# ADR-0001:",
                ),
                (
                    "nb1_nbsp_leading_more_info",
                    more_h,
                    f"\u00a0{more_h}",
                    more_h,
                ),
                (
                    "nb1_spaces_plus_nbsp_leading_more_info",
                    more_h,
                    f"  \u00a0{more_h}",
                    more_h,
                ),
                (
                    "nb1_after_hashes_nbsp_more_info",
                    more_h,
                    "##\u00a0More Information",
                    more_h,
                ),
                (
                    "nb1_trailing_nbsp_more_info",
                    more_h,
                    f"{more_h}\u00a0",
                    more_h,
                ),
                # PR #90 GitHub review P2 addendum: unclosed backtick cannot leak across blank line or mask real comment
                (
                    "p2_3_unclosed_html_comment_eof_madr",
                    madr_h,
                    f"<!-- unclosed comment outside code spans\n{madr_h}",
                    madr_h,
                ),
                (
                    "p2_3_unclosed_backtick_blank_line_comment_madr",
                    madr_h,
                    f"Unclosed ` backtick\n\n<!--\n{madr_h}\n-->",
                    madr_h,
                ),
                (
                    "p2_3_unclosed_backtick_blank_line_comment_decoy_tick_madr",
                    madr_h,
                    f"Unclosed ` backtick\n\n<!--\n{madr_h}\n` -->",
                    madr_h,
                ),
                (
                    "p2_3_unclosed_backtick_col0_comment_decoy_tick_madr",
                    madr_h,
                    f"Unclosed ` backtick\n<!--\n{madr_h}\n` -->",
                    madr_h,
                ),
                # PR #90 R2 P2-1: list continuation fences (4-space fence inside 2-col list item) & list indented code
                (
                    "r2_p2_1_list_cont_4sp_backtick_fence_more_info",
                    more_h,
                    f"- example\n\n    ```md\n  {more_h}\n    ```",
                    more_h,
                ),
                (
                    "r2_p2_1_list_cont_4sp_tilde_fence_more_info",
                    more_h,
                    f"- example\n\n    ~~~md\n  {more_h}\n    ~~~",
                    more_h,
                ),
                (
                    "r2_p2_1_list_cont_nested_bq_4sp_fence_more_info",
                    more_h,
                    f"> - example\n>\n>     ```md\n>   {more_h}\n>     ```",
                    more_h,
                ),
                (
                    "r2_p2_1_list_cont_6sp_indented_code_more_info",
                    more_h,
                    f"- example\n\n      {more_h}",
                    more_h,
                ),
                # PR #90 R2 P2-2 + ASTRA addendum: 1. interrupts paragraph, standalone arbitrary ordered lists, complete stop boundaries
                (
                    "r2_p2_2_order1_interrupts_para_fence_drivers",
                    drivers_h,
                    f"Review `literal\n1. ```md\n   {drivers_h}\n   ```",
                    drivers_h,
                ),
                (
                    "r2_p2_2_order01_interrupts_para_fence_drivers",
                    drivers_h,
                    f"Review `literal\n01. ```md\n    {drivers_h}\n    ```",
                    drivers_h,
                ),
                (
                    "r2_p2_2_order1_interrupts_para_block_comment_madr",
                    madr_h,
                    f"Literal `one\n1. <!--\n   {madr_h}\n   ` -->",
                    madr_h,
                ),
                (
                    "r2_p2_2_standalone_order0_fence_more_info",
                    more_h,
                    f"Intro\n\n0. ```md\n   {more_h}\n   ```",
                    more_h,
                ),
                (
                    "r2_p2_2_standalone_order2_dot_fence_more_info",
                    more_h,
                    f"Intro\n\n2. ```md\n   {more_h}\n   ```",
                    more_h,
                ),
                (
                    "r2_p2_2_standalone_order2_paren_fence_more_info",
                    more_h,
                    f"Intro\n\n2) ```md\n   {more_h}\n   ```",
                    more_h,
                ),
                (
                    "r2_p2_2_standalone_order003_fence_more_info",
                    more_h,
                    f"Intro\n\n003. ```md\n     {more_h}\n     ```",
                    more_h,
                ),
                (
                    "r2_p2_2_blockquote_stops_para_block_comment_madr",
                    madr_h,
                    f"Literal `one\n> <!--\n> {madr_h}\n> ` -->",
                    madr_h,
                ),
                (
                    "r2_p2_2_thematic_break_stars_stops_para_block_comment_madr",
                    madr_h,
                    f"Literal `one\n***\n<!--\n{madr_h}\n` -->",
                    madr_h,
                ),
                (
                    "r2_p2_2_thematic_break_underscores_stops_para_block_comment_madr",
                    madr_h,
                    f"Literal `one\n___\n<!--\n{madr_h}\n` -->",
                    madr_h,
                ),
                (
                    "r2_p2_2_setext_dash_stops_para_block_comment_madr",
                    madr_h,
                    f"Literal `one\n---\n<!--\n{madr_h}\n` -->",
                    madr_h,
                ),
                (
                    "r2_p2_2_setext_eq_stops_para_block_comment_madr",
                    madr_h,
                    f"Literal `one\n===\n<!--\n{madr_h}\n` -->",
                    madr_h,
                ),
                (
                    "r2_p2_2_astra_genuine_missing_drivers",
                    drivers_h,
                    "Review `literal <!--\nnext inside` then continue.\n",
                    drivers_h,
                ),
                # PR #90 R2 P2-3: container-relative block HTML comments & real-fence control
                (
                    "r2_p2_3_list_comment_hides_more_info",
                    more_h,
                    f"- <!--\n  {more_h}\n  -->",
                    more_h,
                ),
                (
                    "r2_p2_3_list_comment_unclosed_hides_indented_more_info",
                    more_h,
                    f"- <!--\n  {more_h}",
                    more_h,
                ),
                (
                    "r2_p2_3_bq_comment_hides_more_info",
                    more_h,
                    f"> <!--\n> {more_h}\n> -->",
                    more_h,
                ),
                (
                    "r2_p2_3_real_fence_before_comment_control_more_info",
                    more_h,
                    f"```md\n<!--\n-->\n{more_h}\n```",
                    more_h,
                ),
                # PR #90 R2 NB-1: CommonMark Type-1 raw HTML blocks (<pre>, <script>, <style>, <textarea>)
                (
                    "r2_nb1_pre_block_decoy_more_info",
                    more_h,
                    f"<pre>\n{more_h}\n</pre>",
                    more_h,
                ),
                (
                    "r2_nb1_pre_uppercase_attr_decoy_more_info",
                    more_h,
                    f'<PRE class="x">\n{more_h}\n</PRE>',
                    more_h,
                ),
                (
                    "r2_nb1_pre_singleline_decoy_more_info",
                    more_h,
                    f"<pre>{more_h}</pre>",
                    more_h,
                ),
                (
                    "r2_nb1_pre_blank_line_inside_decoy_more_info",
                    more_h,
                    f"<pre>\n\n{more_h}\n</pre>",
                    more_h,
                ),
                (
                    "r2_nb1_pre_unclosed_eof_decoy_more_info",
                    more_h,
                    f"<pre>\n{more_h}",
                    more_h,
                ),
                (
                    "r2_nb1_pre_in_list_decoy_more_info",
                    more_h,
                    f"- <pre>\n  {more_h}\n  </pre>",
                    more_h,
                ),
                (
                    "r2_nb1_script_block_decoy_more_info",
                    more_h,
                    f"<script>\n{more_h}\n</script>",
                    more_h,
                ),
                (
                    "r2_nb1_style_block_decoy_more_info",
                    more_h,
                    f"<style>\n{more_h}\n</style>",
                    more_h,
                ),
                (
                    "r2_nb1_textarea_block_decoy_more_info",
                    more_h,
                    f"<textarea>\n{more_h}\n</textarea>",
                    more_h,
                ),
                # PR #90 R2 NB-2: block-level unclosed HTML comments still reject through EOF
                (
                    "r2_nb2_block_comment_unclosed_eof_more_info",
                    more_h,
                    f"<!-- unclosed block comment\n\n{more_h}",
                    more_h,
                ),
                (
                    "r2_nb2_3sp_block_comment_unclosed_eof_more_info",
                    more_h,
                    f"   <!-- unclosed 3sp block comment\n\n{more_h}",
                    more_h,
                ),
                # PR #90 R3 P2-1: CommonMark 0.31.2 §4.6 any-recognized Type-1 end tag closes block before fence
                (
                    "r3_p2_1_cross_pre_script_backtick_fence_more_info",
                    more_h,
                    f"<pre>\n</script>\n```md\n</pre>\n{more_h}\n```",
                    more_h,
                ),
                (
                    "r3_p2_1_cross_pre_style_backtick_fence_more_info",
                    more_h,
                    f"<pre>\n</style>\n```md\n</pre>\n{more_h}\n```",
                    more_h,
                ),
                (
                    "r3_p2_1_cross_pre_textarea_backtick_fence_more_info",
                    more_h,
                    f"<pre>\n</textarea>\n```md\n</pre>\n{more_h}\n```",
                    more_h,
                ),
                (
                    "r3_p2_1_cross_upper_pre_script_backtick_fence_more_info",
                    more_h,
                    f"<PRE>\n</SCRIPT>\n```md\n</pre>\n{more_h}\n```",
                    more_h,
                ),
                (
                    "r3_p2_1_cross_pre_script_tilde_fence_more_info",
                    more_h,
                    f"<pre>\n</script>\n~~~md\n</pre>\n{more_h}\n~~~",
                    more_h,
                ),
                (
                    "r3_p2_1_cross_pre_style_tilde_fence_more_info",
                    more_h,
                    f"<pre>\n</style>\n~~~md\n</pre>\n{more_h}\n~~~",
                    more_h,
                ),
                (
                    "r3_p2_1_cross_upper_pre_script_tilde_fence_more_info",
                    more_h,
                    f"<PRE>\n</SCRIPT>\n~~~md\n</pre>\n{more_h}\n~~~",
                    more_h,
                ),
                (
                    "r3_p2_1_matched_pre_backtick_fence_more_info",
                    more_h,
                    f"<pre>\n</pre>\n```md\n</pre>\n{more_h}\n```",
                    more_h,
                ),
                (
                    "r3_p2_1_matched_pre_tilde_fence_more_info",
                    more_h,
                    f"<pre>\n</pre>\n~~~md\n</pre>\n{more_h}\n~~~",
                    more_h,
                ),
                (
                    "r3_p2_1_opening_line_cross_pre_script_fence_more_info",
                    more_h,
                    f"<pre>x</script>\n```md\n</pre>\n{more_h}\n```",
                    more_h,
                ),
                (
                    "r3_p2_1_cross_pre_heading_before_script_close_more_info",
                    more_h,
                    f"<pre>\n{more_h}\n</script>",
                    more_h,
                ),
                (
                    "r3_p2_1_singleline_cross_pre_heading_script_more_info",
                    more_h,
                    f"<pre>{more_h}</script>",
                    more_h,
                ),
                (
                    "r3_p2_1_unrecognized_div_close_keeps_pre_open_more_info",
                    more_h,
                    f"<pre>\n</div>\n{more_h}\n</pre>",
                    more_h,
                ),
                # PR #90 R3 P2-2: Type-2 comment closing line ends block; trailing <!-- cannot swallow next fence
                (
                    "r3_p2_2_same_line_reopen_backtick_fence_more_info",
                    more_h,
                    f"<!-- start --> <!--\n```md\n-->\n{more_h}\n```",
                    more_h,
                ),
                (
                    "r3_p2_2_same_line_reopen_tilde_fence_more_info",
                    more_h,
                    f"<!-- start --> <!--\n~~~md\n-->\n{more_h}\n~~~",
                    more_h,
                ),
                (
                    "r3_p2_2_multiline_close_reopen_backtick_fence_more_info",
                    more_h,
                    f"<!--\nfirst\n--> <!--\n```md\n-->\n{more_h}\n```",
                    more_h,
                ),
                (
                    "r3_p2_2_multiline_close_reopen_tilde_fence_more_info",
                    more_h,
                    f"<!--\nfirst\n--> <!--\n~~~md\n-->\n{more_h}\n~~~",
                    more_h,
                ),
                (
                    "r3_p2_2_list_same_line_reopen_backtick_fence_more_info",
                    more_h,
                    f"- <!-- start --> <!--\n  ```md\n  -->\n  {more_h}\n  ```",
                    more_h,
                ),
                (
                    "r3_p2_2_same_line_reopen_list_nested_fence_more_info",
                    more_h,
                    f"<!-- start --> <!--\n- ```md\n  -->\n  {more_h}\n  ```",
                    more_h,
                ),
                (
                    "r3_p2_2_same_line_reopen_primary56_more_info",
                    more_h,
                    f"<!-- example --> <!--\n{more_h}\n-->",
                    more_h,
                ),
                (
                    "r3_p2_2_multiline_close_reopen_heading_more_info",
                    more_h,
                    f"<!--\nfirst\n--> <!--\n{more_h}\n-->",
                    more_h,
                ),
                # PR #90 R3 P2-3: CommonMark §5.2 ASCII-only ordered digits [0-9]{1,9} (reject U+FF11 / U+0661 list frames)
                (
                    "r3_p2_3_fullwidth_digit1_3sp_comment_more_info",
                    more_h,
                    f"\uff11. example\n\n   <!--\n{more_h}\n   -->",
                    more_h,
                ),
                (
                    "r3_p2_3_arabic_indic_digit1_3sp_comment_more_info",
                    more_h,
                    f"\u0661. example\n\n   <!--\n{more_h}\n   -->",
                    more_h,
                ),
                (
                    "r3_p2_3_fullwidth_digit1_3sp_pre_more_info",
                    more_h,
                    f"\uff11. example\n\n   <pre>\n{more_h}\n   </pre>",
                    more_h,
                ),
                (
                    "r3_p2_3_arabic_indic_digit1_3sp_pre_more_info",
                    more_h,
                    f"\u0661. example\n\n   <pre>\n{more_h}\n   </pre>",
                    more_h,
                ),
                (
                    "r3_p2_3_fullwidth_digit1_paren_3sp_comment_more_info",
                    more_h,
                    f"\uff11) example\n\n   <!--\n{more_h}\n   -->",
                    more_h,
                ),
                (
                    "r3_p2_3_fullwidth_digit1_3sp_backtick_fence_more_info",
                    more_h,
                    f"\uff11. example\n\n   ```md\n{more_h}\n   ```",
                    more_h,
                ),
                (
                    "r3_p2_3_arabic_indic_digit1_3sp_tilde_fence_more_info",
                    more_h,
                    f"\u0661. example\n\n   ~~~md\n{more_h}\n   ~~~",
                    more_h,
                ),
                # PR #90 R3 P2-4: true CommonMark Type-2 block-comment negative counterparts (0-3 spaces at line start)
                (
                    "r3_p2_4_neg_block_comment_after_stars_probe43_madr",
                    madr_h,
                    f"Literal `one\n***\ntwo three`\n<!--\n{madr_h}\n-->",
                    madr_h,
                ),
                (
                    "r3_p2_4_neg_block_comment_after_dashes_probe44_madr",
                    madr_h,
                    f"Literal `one\n---\ntwo three`\n<!--\n{madr_h}\n-->",
                    madr_h,
                ),
                (
                    "r3_p2_4_neg_block_comment_after_equals_ext28_madr",
                    madr_h,
                    f"Literal `one\n===\ntwo three`\n<!--\n{madr_h}\n-->",
                    madr_h,
                ),
                (
                    "r3_p2_4_neg_block_comment_after_underscores_ext29_madr",
                    madr_h,
                    f"Literal `one\n___\ntwo three`\n<!--\n{madr_h}\n-->",
                    madr_h,
                ),
                (
                    "r3_p2_4_neg_block_comment_3sp_after_text_fresh13_more_info",
                    more_h,
                    f"Text\n   <!--\n{more_h}\n-->",
                    more_h,
                ),
                (
                    "r3_p2_4_neg_block_comment_after_stars_fresh14_more_info",
                    more_h,
                    f"Text\n***\n<!--\n{more_h}\n-->",
                    more_h,
                ),
                (
                    "r3_p2_4_neg_block_comment_after_escaped_backtick_madr",
                    madr_h,
                    f"Text \\` `\n<!--\n{madr_h}\n-->",
                    madr_h,
                ),
                (
                    "r3_p2_4_neg_block_comment_after_unclosed_backtick_madr",
                    madr_h,
                    f"Unclosed `\nstill open\n<!--\n{madr_h}\n-->",
                    madr_h,
                ),
                (
                    "r3_p2_4_neg_block_comment_after_double_tick_mismatch_madr",
                    madr_h,
                    f"Unclosed `` `\nstill open\n<!--\n{madr_h}\n-->",
                    madr_h,
                ),
                (
                    "r3_p2_4_neg_block_comment_after_primary38_mismatch_madr",
                    madr_h,
                    f"Literal ``one\ntext two`\n<!--\n{madr_h}\n-->",
                    madr_h,
                ),
                (
                    "r3_p2_4_neg_block_comment_after_supp0_blank_mismatch_madr",
                    madr_h,
                    f"Text ``one\ntext two`\n\n<!--\n{madr_h}\n-->",
                    madr_h,
                ),
                (
                    "r3_p2_4_neg_block_comment_after_supp2_mismatch_madr",
                    madr_h,
                    f"Literal ``one\ntext `\nstill open\n<!--\n{madr_h}\n-->",
                    madr_h,
                ),
                (
                    "r3_p2_4_neg_block_comment_supp3_real_block_madr",
                    madr_h,
                    f"Literal ``one\n\n<!--\n{madr_h}\n` -->",
                    madr_h,
                ),
                (
                    "r3_p2_4_neg_block_comment_supp4_interrupted_madr",
                    madr_h,
                    f"Literal `one\n\n<!-- text `\n{madr_h}\n-->",
                    madr_h,
                ),
            )
            for case_name, old_tok, new_tok, expected_heading in heading_bypasses:
                with self.subTest(section="heading_bypass", case=case_name):
                    mutated = orig_adr1.replace(old_tok, new_tok, 1)
                    self.assertNotEqual(mutated, orig_adr1)
                    try:
                        adr1_path.write_text(mutated, encoding="utf-8")
                        _, ok, detail = vm.check_adr_governance(manifest, troot)[0]
                        self.assertFalse(ok, msg=f"{case_name} unexpectedly passed: {detail}")
                        self.assertIn("ADR-0001", detail)
                        self.assertIn(adr1_rel, detail)
                        expected_reason = (
                            f"ADR-0001 ({adr1_rel}): missing H1 starting with {expected_heading!r}"
                            if expected_heading == "# ADR-0001:"
                            else f"ADR-0001 ({adr1_rel}): missing required MADR 4.0 heading {expected_heading!r}"
                        )
                        self.assertIn(expected_reason, detail)
                    finally:
                        adr1_path.write_text(orig_adr1, encoding="utf-8")

            # Frontmatter YAML comment cannot spoof H1
            with self.subTest(section="heading_bypass", case="yaml_frontmatter_comment_h1"):
                mutated = orig_adr1.replace(f"\n{h1_line}\n", "\nPlain intro text\n", 1).replace(
                    "informed: [verifier, coordinator]\n---",
                    f"informed: [verifier, coordinator]\n{h1_line}\n---",
                    1,
                )
                self.assertNotEqual(mutated, orig_adr1)
                try:
                    adr1_path.write_text(mutated, encoding="utf-8")
                    _, ok, detail = vm.check_adr_governance(manifest, troot)[0]
                    self.assertFalse(ok, msg=detail)
                    self.assertIn("ADR-0001", detail)
                    self.assertIn(adr1_rel, detail)
                    self.assertIn("# ADR-0001:", detail)
                finally:
                    adr1_path.write_text(orig_adr1, encoding="utf-8")

            # 4-space indented H1 at very start of body (immediately after closing frontmatter '---')
            with self.subTest(section="heading_bypass", case="indented_4sp_start_of_body_h1"):
                mutated = orig_adr1.replace(f"---\n\n{h1_line}", f"---\n    {h1_line}", 1)
                self.assertNotEqual(mutated, orig_adr1)
                try:
                    adr1_path.write_text(mutated, encoding="utf-8")
                    _, ok, detail = vm.check_adr_governance(manifest, troot)[0]
                    self.assertFalse(ok, msg=detail)
                    self.assertIn("ADR-0001", detail)
                    self.assertIn(adr1_rel, detail)
                    self.assertIn("# ADR-0001:", detail)
                finally:
                    adr1_path.write_text(orig_adr1, encoding="utf-8")

            # 3. Positive controls: real headings after closed comments, fences, code spans, 3-space indent, CRLF
            positive_controls: tuple[tuple[str, str], ...] = (
                (
                    "after_closed_singleline_comment",
                    orig_adr1.replace(madr_h, f"<!-- closed note -->\n{madr_h}", 1),
                ),
                (
                    "after_fence_containing_unclosed_comment",
                    orig_adr1.replace(
                        madr_h, f"```html\n<!-- unclosed inside code\n```\n\n{madr_h}", 1
                    ),
                ),
                (
                    "after_comment_containing_decoy_fence",
                    orig_adr1.replace(madr_h, f"<!--\n```md\n-->\n\n{madr_h}", 1),
                ),
                (
                    "after_indented_code_containing_decoy_comment_and_fence",
                    orig_adr1.replace(madr_h, f"\n    ```md\n    <!--\n\n{madr_h}", 1),
                ),
                (
                    "after_inline_code_span_comment_token",
                    orig_adr1.replace(madr_h, f"Ignore literal `<!--` token.\n\n{madr_h}", 1),
                ),
                (
                    "after_escaped_html_comment_opener",
                    orig_adr1.replace(madr_h, f"Ignore literal \\<!-- token.\n\n{madr_h}", 1),
                ),
                (
                    "three_space_indented_valid_atx_heading",
                    orig_adr1.replace(madr_h, f"   {madr_h}", 1),
                ),
                ("crlf_line_endings", orig_adr1.replace("\n", "\r\n")),
                # PR #90 R1 P2-1 positives: real final heading after closed list/blockquote fenced examples
                (
                    "p2_1_pos_after_closed_list_backtick_fence_more_info",
                    orig_adr1.replace(more_h, f"- ```md\n  example\n  ```\n\n{more_h}", 1),
                ),
                (
                    "p2_1_pos_after_closed_list_tilde_fence_more_info",
                    orig_adr1.replace(more_h, f"- ~~~md\n  example\n  ~~~\n\n{more_h}", 1),
                ),
                (
                    "p2_1_pos_after_closed_ordered_10_fence_more_info",
                    orig_adr1.replace(more_h, f"10. ```md\n    example\n    ```\n\n{more_h}", 1),
                ),
                (
                    "p2_1_pos_after_closed_blockquote_fence_more_info",
                    orig_adr1.replace(more_h, f"> ```md\n> example\n> ```\n\n{more_h}", 1),
                ),
                # PR #90 R1 P2-2 inverse positives: escaped backtick beside code span + real unfenced heading
                (
                    "p2_2_pos_escaped_backtick_beside_codespan_real_more_info",
                    orig_adr1.replace(more_h, f"Text \\`` <!-- `\n\n{more_h}", 1),
                ),
                (
                    "p2_2_pos_escaped_backtick_beside_double_tick_codespan_real_more_info",
                    orig_adr1.replace(more_h, f"Text \\``` <!-- ``\n\n{more_h}", 1),
                ),
                # PR #90 GitHub review P2 addendum positives: multiline inline code span holding <!-- across paragraph lines
                (
                    "p2_3_pos_multiline_codespan_line1_comment_before_madr",
                    orig_adr1.replace(
                        madr_h, f"See `literal <!--\nstill in code` end.\n\n{madr_h}", 1
                    ),
                ),
                (
                    "p2_3_pos_multiline_codespan_line2_comment_before_madr",
                    orig_adr1.replace(
                        madr_h, f"See `literal\ntext <!-- still in code` end.\n\n{madr_h}", 1
                    ),
                ),
                (
                    "p2_3_pos_multiline_double_tick_codespan_before_madr",
                    orig_adr1.replace(
                        madr_h, f"See ``literal ` <!--\nstill in code`` end.\n\n{madr_h}", 1
                    ),
                ),
                (
                    "p2_3_pos_multiline_codespan_immediate_heading_madr",
                    orig_adr1.replace(
                        madr_h, f"See `literal <!--\nstill in code` end.\n{madr_h}", 1
                    ),
                ),
                # PR #90 R2 P2-1 positives: list continuation fences (both directions, tilde, equal indent, dedent)
                (
                    "r2_p2_1_pos_list_cont_2sp_open_4sp_close_backtick",
                    orig_adr1.replace(
                        more_h, f"- example\n\n  ```md\n  sample\n    ```\n\n{more_h}", 1
                    ),
                ),
                (
                    "r2_p2_1_pos_list_cont_2sp_open_4sp_close_tilde",
                    orig_adr1.replace(
                        more_h, f"- example\n\n  ~~~md\n  example\n    ~~~\n\n{more_h}", 1
                    ),
                ),
                (
                    "r2_p2_1_pos_list_cont_equal_indent_backtick",
                    orig_adr1.replace(
                        more_h, f"- example\n\n  ```md\n  sample\n  ```\n\n{more_h}", 1
                    ),
                ),
                (
                    "r2_p2_1_pos_list_cont_equal_indent_tilde",
                    orig_adr1.replace(
                        more_h, f"- example\n\n  ~~~md\n  sample\n  ~~~\n\n{more_h}", 1
                    ),
                ),
                (
                    "r2_p2_1_pos_list_cont_unclosed_dedent",
                    orig_adr1.replace(more_h, f"- example\n\n  ```md\n  sample\n\n{more_h}", 1),
                ),
                (
                    "r2_p2_1_pos_list_cont_4sp_open_2sp_close",
                    orig_adr1.replace(
                        more_h, f"- example\n\n    ```md\n    sample\n  ```\n\n{more_h}", 1
                    ),
                ),
                (
                    "r2_p2_1_pos_list_cont_4sp_fence_with_comment",
                    orig_adr1.replace(
                        more_h, f"- sample\n\n    ```md\n    <!--\n    ```\n\n{more_h}", 1
                    ),
                ),
                # PR #90 R2 P2-2 positives: non-1 ordered continuations, list-item spans, stop-boundary positives, standalone lists
                (
                    "r2_p2_2_pos_order2_single_tick",
                    orig_adr1.replace(madr_h, f"Literal `<!--\n2. example`\n\n{madr_h}", 1),
                ),
                (
                    "r2_p2_2_pos_order3_double_tick",
                    orig_adr1.replace(madr_h, f"Literal ``<!--\n3. example``\n\n{madr_h}", 1),
                ),
                (
                    "r2_p2_2_pos_list_item_order2_span",
                    orig_adr1.replace(madr_h, f"- Literal `<!--\n  2. example`\n\n{madr_h}", 1),
                ),
                (
                    "r2_p2_2_pos_order1_blank_line",
                    orig_adr1.replace(madr_h, f"Literal `<!--\n1. example`\n\n{madr_h}", 1),
                ),
                (
                    "r2_p2_2_pos_quote_good",
                    orig_adr1.replace(madr_h, f"Literal `one\n> text `\n\n{madr_h}", 1),
                ),
                (
                    "r2_p2_2_pos_hr_good",
                    orig_adr1.replace(madr_h, f"Literal `one\n***\ntext `\n\n{madr_h}", 1),
                ),
                (
                    "r2_p2_2_pos_setext_good",
                    orig_adr1.replace(madr_h, f"Literal `one\n---\ntext `\n\n{madr_h}", 1),
                ),
                (
                    "r2_p2_2_pos_quote_break_container_scoped_probe42",
                    orig_adr1.replace(madr_h, f"Literal `one\n> two <!-- three`\n{madr_h}\n-->", 1),
                ),
                (
                    "r2_p2_2_pos_para_2dot_no_fence_interrupt",
                    orig_adr1.replace(more_h, f"Paragraph text\n2. ```md\n   {more_h}\n   ```", 1),
                ),
                (
                    "r2_p2_2_pos_standalone_order0_fence_closed",
                    orig_adr1.replace(more_h, f"Intro\n\n0. ```md\n   code\n   ```\n\n{more_h}", 1),
                ),
                (
                    "r2_p2_2_pos_standalone_order2_dot_fence_closed",
                    orig_adr1.replace(more_h, f"Intro\n\n2. ```md\n   code\n   ```\n\n{more_h}", 1),
                ),
                (
                    "r2_p2_2_pos_standalone_order2_paren_fence_closed",
                    orig_adr1.replace(more_h, f"Intro\n\n2) ```md\n   code\n   ```\n\n{more_h}", 1),
                ),
                (
                    "r2_p2_2_pos_standalone_order003_fence_closed",
                    orig_adr1.replace(
                        more_h, f"Intro\n\n003. ```md\n     code\n     ```\n\n{more_h}", 1
                    ),
                ),
                # PR #90 R2 P2-3 positives: container-relative block HTML comment with fence decoy inside
                (
                    "r2_p2_3_pos_list_comment_backtick_decoy",
                    orig_adr1.replace(more_h, f"- <!--\n  ```md\n  -->\n\n{more_h}", 1),
                ),
                (
                    "r2_p2_3_pos_list_comment_tilde_decoy",
                    orig_adr1.replace(more_h, f"- <!--\n  ~~~md\n  -->\n\n{more_h}", 1),
                ),
                (
                    "r2_p2_3_pos_list_comment_normal",
                    orig_adr1.replace(more_h, f"- <!--\n  sample\n  -->\n\n{more_h}", 1),
                ),
                (
                    "r2_p2_3_pos_bq_comment_backtick_decoy",
                    orig_adr1.replace(more_h, f"> <!--\n> ```md\n> -->\n\n{more_h}", 1),
                ),
                (
                    "r2_p2_3_pos_list_comment_unclosed_dedent",
                    orig_adr1.replace(more_h, f"- <!--\n  hidden\n\n{more_h}", 1),
                ),
                # PR #90 R2 NB-1 positives: real heading after closed Type-1 raw HTML blocks
                (
                    "r2_nb1_pos_after_closed_pre",
                    orig_adr1.replace(more_h, f"<pre>\nexample\n</pre>\n\n{more_h}", 1),
                ),
                (
                    "r2_nb1_pos_after_singleline_pre",
                    orig_adr1.replace(more_h, f"<pre>example</pre>\n{more_h}", 1),
                ),
                (
                    "r2_nb1_pos_after_pre_with_fence_and_comment",
                    orig_adr1.replace(more_h, f"<pre>\n```md\n<!--\n</pre>\n\n{more_h}", 1),
                ),
                (
                    "r2_nb1_pos_after_script_style_textarea",
                    orig_adr1.replace(
                        more_h,
                        f"<script>\nx\n</script>\n<style>\ny\n</style>\n<textarea>\nz\n</textarea>\n\n{more_h}",
                        1,
                    ),
                ),
                (
                    "r2_nb1_pos_list_pre_unclosed_dedent",
                    orig_adr1.replace(more_h, f"- <pre>\n  example\n\n{more_h}", 1),
                ),
                # PR #90 R2 NB-2 positives: unmatched mid-paragraph inline <!-- literal does not swallow following heading
                (
                    "r2_nb2_pos_unmatched_inline_open_blank_line",
                    orig_adr1.replace(more_h, f"Text <!-- unclosed\n\n{more_h}", 1),
                ),
                (
                    "r2_nb2_pos_unmatched_inline_before_closed_fence",
                    orig_adr1.replace(more_h, f"Text <!--\n\n```md\n-->\n```\n\n{more_h}", 1),
                ),
                (
                    "r2_nb2_pos_unmatched_inline_no_close_eof",
                    orig_adr1.replace(more_h, f"Text <!-- unclosed\n{more_h}", 1),
                ),
                # PR #90 R3 P2-1 positives: CommonMark 0.31.2 §4.6 matched & cross-closed Type-1 forms with & without fences
                (
                    "r3_p2_1_pos_cross_pre_script_nofence",
                    orig_adr1.replace(more_h, f"<pre>\n</script>\n{more_h}", 1),
                ),
                (
                    "r3_p2_1_pos_cross_script_pre_nofence",
                    orig_adr1.replace(more_h, f"<script>\n</pre>\n{more_h}", 1),
                ),
                (
                    "r3_p2_1_pos_cross_style_script_nofence",
                    orig_adr1.replace(more_h, f"<style>\n</script>\n{more_h}", 1),
                ),
                (
                    "r3_p2_1_pos_cross_textarea_script_nofence",
                    orig_adr1.replace(more_h, f"<textarea>\n</script>\n{more_h}", 1),
                ),
                (
                    "r3_p2_1_pos_cross_upper_pre_style_nofence",
                    orig_adr1.replace(more_h, f"<PRE>\n</STYLE>\n{more_h}", 1),
                ),
                (
                    "r3_p2_1_pos_opening_line_cross_pre_script_nofence",
                    orig_adr1.replace(more_h, f"<pre>x</script>\n{more_h}", 1),
                ),
                (
                    "r3_p2_1_pos_cross_pre_script_closed_backtick_fence",
                    orig_adr1.replace(
                        more_h, f"<pre>\n</script>\n```md\n</pre>\nexample\n```\n\n{more_h}", 1
                    ),
                ),
                (
                    "r3_p2_1_pos_cross_pre_script_closed_tilde_fence",
                    orig_adr1.replace(
                        more_h, f"<pre>\n</script>\n~~~md\n</pre>\nexample\n~~~\n\n{more_h}", 1
                    ),
                ),
                (
                    "r3_p2_1_pos_matched_pre_closed_backtick_fence",
                    orig_adr1.replace(
                        more_h, f"<pre>\n</pre>\n```md\n</pre>\nexample\n```\n\n{more_h}", 1
                    ),
                ),
                (
                    "r3_p2_1_pos_matched_pre_closed_tilde_fence",
                    orig_adr1.replace(
                        more_h, f"<pre>\n</pre>\n~~~md\n</pre>\nexample\n~~~\n\n{more_h}", 1
                    ),
                ),
                (
                    "r3_p2_1_pos_unicode_long_s_tag_not_raw_html",
                    orig_adr1.replace(more_h, f"<\u017fcript>\n{more_h}\n</\u017fcript>", 1),
                ),
                # PR #90 R3 P2-2 positives: same-line comment closing + second opener followed by closed fence
                (
                    "r3_p2_2_pos_same_line_reopen_closed_backtick_fence",
                    orig_adr1.replace(
                        more_h, f"<!-- start --> <!--\n```md\n-->\nexample\n```\n\n{more_h}", 1
                    ),
                ),
                (
                    "r3_p2_2_pos_same_line_reopen_closed_tilde_fence",
                    orig_adr1.replace(
                        more_h, f"<!-- start --> <!--\n~~~md\n-->\nexample\n~~~\n\n{more_h}", 1
                    ),
                ),
                (
                    "r3_p2_2_pos_multiline_close_reopen_closed_backtick_fence",
                    orig_adr1.replace(
                        more_h,
                        f"<!--\nfirst\n--> <!--\n```md\n-->\nexample\n```\n\n{more_h}",
                        1,
                    ),
                ),
                (
                    "r3_p2_2_pos_list_same_line_reopen_closed_backtick_fence",
                    orig_adr1.replace(
                        more_h,
                        f"- <!-- start --> <!--\n  ```md\n  -->\n  example\n  ```\n\n{more_h}",
                        1,
                    ),
                ),
                (
                    "r3_p2_2_pos_two_closed_comments_same_line",
                    orig_adr1.replace(more_h, f"<!-- a --> <!-- b -->\n{more_h}", 1),
                ),
                # PR #90 R3 P2-3 positives: valid ASCII ordered list-relative dedent & closed non-ASCII paragraph control
                (
                    "r3_p2_3_pos_ascii_1dot_list_relative_comment_dedent",
                    orig_adr1.replace(more_h, f"1. example\n\n   <!--\n{more_h}\n   -->", 1),
                ),
                (
                    "r3_p2_3_pos_ascii_01dot_list_relative_comment_dedent",
                    orig_adr1.replace(more_h, f"01. example\n\n    <!--\n{more_h}\n    -->", 1),
                ),
                (
                    "r3_p2_3_pos_ascii_1dot_list_relative_pre_dedent",
                    orig_adr1.replace(more_h, f"1. example\n\n   <pre>\n{more_h}\n   </pre>", 1),
                ),
                (
                    "r3_p2_3_pos_fullwidth_digit1_closed_comment_then_heading",
                    orig_adr1.replace(
                        more_h, f"\uff11. example\n\n   <!--\n   note\n   -->\n\n{more_h}", 1
                    ),
                ),
                # PR #90 R3 P2-4 positives: strict CommonMark 0.31.2 paragraph-scoped inline <!-- stops before block-interrupting
                # ATX headings/thematic breaks/setext underlines (restoring probes 43-44, extended 28-29, fresh 13-14, and
                # explicitly reconciling primary 38, supplemental 2, and prior inline mismatch cases to match CommonMark/GFM/Zensical)
                (
                    "r3_p2_4_pos_probe43_stars_break_inline_comment_madr",
                    orig_adr1.replace(
                        madr_h, f"Literal `one\n***\ntwo <!-- three`\n{madr_h}\n-->", 1
                    ),
                ),
                (
                    "r3_p2_4_pos_probe44_dashes_setext_inline_comment_madr",
                    orig_adr1.replace(
                        madr_h, f"Literal `one\n---\ntwo <!-- three`\n{madr_h}\n-->", 1
                    ),
                ),
                (
                    "r3_p2_4_pos_ext28_equals_setext_inline_comment_madr",
                    orig_adr1.replace(
                        madr_h, f"Literal `one\n===\ntwo <!-- three`\n{madr_h}\n-->", 1
                    ),
                ),
                (
                    "r3_p2_4_pos_ext29_underscores_break_inline_comment_madr",
                    orig_adr1.replace(
                        madr_h, f"Literal `one\n___\ntwo <!-- three`\n{madr_h}\n-->", 1
                    ),
                ),
                (
                    "r3_p2_4_pos_fresh13_inline_comment_before_h2",
                    orig_adr1.replace(more_h, f"Text <!--\n{more_h}\n-->", 1),
                ),
                (
                    "r3_p2_4_pos_fresh14_inline_comment_hr_before_h2",
                    orig_adr1.replace(more_h, f"Text <!--\n***\n{more_h}\n-->", 1),
                ),
                (
                    "r3_p2_4_pos_reconciled_primary38_inline_mismatch_madr",
                    orig_adr1.replace(madr_h, f"Literal ``one\ntext <!-- two`\n{madr_h}\n-->", 1),
                ),
                (
                    "r3_p2_4_pos_reconciled_supp2_inline_mismatch_madr",
                    orig_adr1.replace(
                        madr_h, f"Literal ``one\ntext ` <!--\nstill open\n{madr_h}\n-->", 1
                    ),
                ),
                (
                    "r3_p2_4_pos_reconciled_escaped_backtick_inline_comment_madr",
                    orig_adr1.replace(madr_h, f"Text \\` <!-- `\n{madr_h}\n-->", 1),
                ),
                (
                    "r3_p2_4_pos_reconciled_unclosed_backtick_inline_comment_madr",
                    orig_adr1.replace(madr_h, f"Unclosed ` <!--\nstill open\n{madr_h}\n-->", 1),
                ),
                (
                    "r3_p2_4_pos_reconciled_double_tick_mismatch_inline_comment_madr",
                    orig_adr1.replace(madr_h, f"Unclosed `` ` <!--\nstill open\n{madr_h}\n-->", 1),
                ),
            )
            for case_name, valid_text in positive_controls:
                with self.subTest(section="heading_positive", case=case_name):
                    self.assertNotEqual(valid_text, orig_adr1)
                    try:
                        adr1_path.write_bytes(valid_text.encode("utf-8"))
                        _, ok, detail = vm.check_adr_governance(manifest, troot)[0]
                        self.assertTrue(ok, msg=f"{case_name} unexpectedly failed: {detail}")
                    finally:
                        adr1_path.write_text(orig_adr1, encoding="utf-8")

            # 4. ASTRA P2-2 addendum matrix: LF & CRLF non-1 numbered continuations + plain & 1. controls (1 & 2 ticks)
            astra_prefixes = (
                "0. next",
                "2. next",
                "2) next",
                "003. next",
                "next",
                "2.4 next",
                "2.next",
                "1. next",
            )
            for prefix in astra_prefixes:
                for tick in ("`", "``"):
                    for nl_name, nl in (("lf", "\n"), ("crlf", "\r\n")):
                        with self.subTest(
                            section="astra_p2_2", prefix=prefix, tick=tick, newline=nl_name
                        ):
                            snippet = (
                                f"Review {tick}literal <!--\n{prefix} inside{tick} then continue."
                                f"\n\n{drivers_h}"
                            )
                            valid_text = orig_adr1.replace(drivers_h, snippet, 1).replace("\n", nl)
                            self.assertNotEqual(valid_text, orig_adr1)
                            try:
                                adr1_path.write_bytes(valid_text.encode("utf-8"))
                                _, ok, detail = vm.check_adr_governance(manifest, troot)[0]
                                self.assertTrue(
                                    ok, msg=f"astra/{prefix}/{tick}/{nl_name} failed: {detail}"
                                )
                            finally:
                                adr1_path.write_text(orig_adr1, encoding="utf-8")

            _, restored_ok, restored_detail = vm.check_adr_governance(manifest, troot)[0]
            self.assertTrue(restored_ok, msg=restored_detail)

    def test_20_item473_gate18_skill_negative_case_coverage_predicate(self) -> None:
        """Item 473: Gate [18] pure-stdlib negative skill eval case predicate, local policy, and full matrix."""
        # 1. Direct helper checks (explicit flag, absent-flag null, local empty-string refusal, malformed non-bools)
        direct_cases: tuple[tuple[str, Any, bool], ...] = (
            ("false_null", {"should_trigger": False, "expected_skill": None}, True),
            ("false_only", {"should_trigger": False}, True),
            ("null_only", {"expected_skill": None}, True),
            ("both_missing", {}, False),
            ("true_only", {"should_trigger": True}, False),
            ("true_null", {"should_trigger": True, "expected_skill": None}, False),
            (
                "named_positive",
                {"should_trigger": True, "expected_skill": "adr-madr4-review"},
                False,
            ),
            ("empty_string_local_policy_refusal", {"expected_skill": ""}, False),
            ("malformed_int_zero", {"should_trigger": 0}, False),
            ("malformed_int_zero_with_null", {"should_trigger": 0, "expected_skill": None}, False),
            ("malformed_empty_str", {"should_trigger": ""}, False),
            (
                "malformed_empty_str_with_null",
                {"should_trigger": "", "expected_skill": None},
                False,
            ),
            ("malformed_str_false", {"should_trigger": "false"}, False),
            (
                "malformed_str_false_with_null",
                {"should_trigger": "false", "expected_skill": None},
                False,
            ),
            ("malformed_none", {"should_trigger": None}, False),
            ("malformed_none_with_null", {"should_trigger": None, "expected_skill": None}, False),
            ("malformed_list", {"should_trigger": [], "expected_skill": None}, False),
            ("malformed_dict", {"should_trigger": {}, "expected_skill": None}, False),
            ("non_dict_none", None, False),
            ("non_dict_list", [], False),
            ("non_dict_str", "false", False),
        )
        for case_name, payload, expected in direct_cases:
            with self.subTest(section="helper_predicate", case=case_name):
                self.assertIs(vm._is_negative_skill_eval_case(payload), expected)

        # 2. Full Gate [18] matrix across all 4 bundled skills in forward + reversed case order
        skills = (
            "adr-madr4-review",
            "cross-session-handoff",
            "sota-practice-audit",
            "sota-research-convergence",
        )
        expected_sizes = dict(zip(skills, (10, 13, 10, 10), strict=True))
        label_matrix: dict[str, tuple[dict[str, Any], bool]] = {
            # 9 all-positive bundle variants (3 skills x 3 variants) -> FAIL
            "both_missing": ({}, False),
            "true_only": ({"should_trigger": True}, False),
            "true_null": ({"should_trigger": True, "expected_skill": None}, False),
            # 12 agreed outcomes (3 skills x 4 variants)
            "named_positive": ({"should_trigger": True, "expected_skill": "NAME"}, False),
            "false_null": ({"should_trigger": False, "expected_skill": None}, True),
            "false_only": ({"should_trigger": False}, True),
            "null_only": ({"expected_skill": None}, True),
            # 3 empty-string local static policy refusals (3 skills x 1 variant) -> FAIL closed
            "empty_string": ({"expected_skill": ""}, False),
            # Malformed non-bool should_trigger controls paired with expected_skill=None -> FAIL closed
            "malformed_zero_null": ({"should_trigger": 0, "expected_skill": None}, False),
            "malformed_empty_null": ({"should_trigger": "", "expected_skill": None}, False),
            "malformed_str_false_null": (
                {"should_trigger": "false", "expected_skill": None},
                False,
            ),
            "malformed_none_null": ({"should_trigger": None, "expected_skill": None}, False),
        }

        with tempfile.TemporaryDirectory(prefix="item473_skill_neg_cov_") as td:
            troot = (Path(td) / "repo").resolve()
            shutil.copytree(
                REPO_ROOT,
                troot,
                ignore=shutil.ignore_patterns(".git", ".venv", ".venv-*", "__pycache__", "site"),
            )
            _, clean_ok, clean_detail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(
                troot
            )
            self.assertTrue(clean_ok, msg=clean_detail)

            for skill in skills:
                erel = f"plugins/agy-sota-practice/skills/{skill}/evals/evals.json"
                evals_path = troot / erel
                orig_bytes = evals_path.read_bytes()
                orig_sha = hashlib.sha256(orig_bytes).hexdigest()

                for label, (pattern, expected_ok) in label_matrix.items():
                    for reverse in (False, True):
                        with self.subTest(skill=skill, label=label, reverse=reverse):
                            body = json.loads(orig_bytes.decode("utf-8"))
                            cases = body["evals"]
                            self.assertEqual(len(cases), expected_sizes[skill])
                            replaced = 0
                            for case in cases:
                                if case.get("should_trigger") is False:
                                    replaced += 1
                                    self.assertIsNone(case.pop("expected_skill"))
                                    del case["should_trigger"]
                                    case.update(
                                        {k: skill if v == "NAME" else v for k, v in pattern.items()}
                                    )
                            self.assertEqual(replaced, 2)
                            if reverse:
                                cases.reverse()
                            try:
                                evals_path.write_text(
                                    json.dumps(body, allow_nan=False), encoding="utf-8"
                                )
                                gname, ok, detail = (
                                    vm.check_agy_practice_plugin_and_zero_wrapper_contract(troot)
                                )
                                self.assertEqual(
                                    gname, "agy_practice_plugin_and_zero_wrapper_contract"
                                )
                                self.assertEqual(
                                    ok,
                                    expected_ok,
                                    msg=f"{skill}/{label}/rev={reverse}: expected ok={expected_ok}, got {ok}: {detail}",
                                )
                                if not expected_ok:
                                    self.assertIn(erel, detail)
                                    self.assertIn(skill, detail)
                                    self.assertIn("requires >=1 negative trigger case", detail)
                                    self.assertIn("found 0", detail)
                            finally:
                                evals_path.write_bytes(orig_bytes)

                self.assertEqual(hashlib.sha256(evals_path.read_bytes()).hexdigest(), orig_sha)

            _, restored_ok, restored_detail = (
                vm.check_agy_practice_plugin_and_zero_wrapper_contract(troot)
            )
            self.assertTrue(restored_ok, msg=restored_detail)

    def test_21_item473_adr0006_single_publisher_and_owner_governance_sync(self) -> None:
        """Item 473: ADR-0006 single-publisher alignment and ADR-0001/ADR-0003 Owner 09:43 EST / 478 sync."""
        checks: tuple[tuple[str, str, tuple[str, ...]], ...] = (
            (
                "ADR-0006",
                "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md",
                (
                    "Mac PR #75",
                    "cf3d7295",
                    "MASTER 945 e27738",
                    "6320597085",
                    "6320597896",
                    "one single publishing chat",
                    "strictly read-only",
                    "Orca item",
                    "two concurrent deliveries",
                    "exactly one publication plus separate readback",
                    "explicit writer handoff",
                    "ambiguous",
                    "Mandatory Fresh Review",
                    "head SHA",
                ),
            ),
            (
                "ADR-0003",
                "docs/adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md",
                (
                    "2026-12-13 09:43 EST",
                    "gpt-6.3-astra",
                    'effort="persistent"',
                    'service_tier="default"',
                    "fast_mode=false",
                    "--effort high",
                    "TPS",
                    "seathatflowsinourveins/agy-sota-convergence",
                    "ADR-0001..0012",
                    "seathatflowsinourveins/mac-sota-ecosystem",
                    "ADR-0001..0008",
                    "MAC MASter",
                    "UPSTREAM-CONVERGER",
                    "MAC-CI-SEC",
                    "MAC-RELEASE-HYGIENE",
                    "MAC_BROKER_PORTS=0",
                    ":20128",
                    "strictly WSL-side",
                ),
            ),
            (
                "ADR-0001",
                "docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md",
                (
                    "seathatflowsinourveins/agy-sota-convergence",
                    "ADR-0001..0012",
                    "seathatflowsinourveins/mac-sota-ecosystem",
                    "ADR-0001..0008",
                    "MAC MASter",
                    "UPSTREAM-CONVERGER",
                    "MAC-CI-SEC",
                    "MAC-RELEASE-HYGIENE",
                    "MAC_BROKER_PORTS=0",
                    ":20128",
                    "strictly WSL-side",
                    "docs/adrs/CATALOG.md",
                ),
            ),
        )

        def _check_tokens(label: str, doc_text: str, required: tuple[str, ...]) -> None:
            for tok in required:
                if tok not in doc_text:
                    raise AssertionError(f"{label} missing Item 473 token {tok!r}")
            if vm.WORKSTATION_PATH_RE.search(doc_text) is not None:
                raise AssertionError(f"{label} leaked private workstation path")

        for adr_id, rel, tokens in checks:
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(adr=adr_id, mode="positive"):
                dates = self._assert_adr_madr4_and_amendment_chronology(
                    adr_id, text, order="desc", require_date="2026-12-13"
                )
                self.assertGreaterEqual(dates[0], "2026-12-13")
                _check_tokens(adr_id, text, tokens)
            with self.subTest(adr=adr_id, mode="negative_drop_token"):
                drop_tok = tokens[0]
                mutated = text.replace(drop_tok, "REDACTED_ITEM473")
                self.assertNotEqual(mutated, text)
                with self.assertRaisesRegex(AssertionError, r"missing Item 473 token"):
                    _check_tokens(adr_id, mutated, tokens)

        guide_text = (REPO_ROOT / "docs/manifest-guide.md").read_text(encoding="utf-8")
        with self.subTest(doc="docs/manifest-guide.md", mode="local_policy_documented"):
            for tok in (
                '{"expected_skill": ""}',
                "should_trigger",
                "docs/adrs/CATALOG.md",
                "Item 473",
            ):
                self.assertIn(tok, guide_text)

    def test_wave14_owner_rule4_dual_workhorse_and_live_runtime_parity(self) -> None:
        """Wave 14: multi_model_workhorse_routing, <= 50% Claude cap, and live 2026-12-14 pins."""
        adr_files = sorted((REPO_ROOT / "docs/adrs").glob("ADR-*.md"))
        self.assertEqual(len(adr_files), 12)
        self.assertFalse(any("ADR-0013" in p.name for p in adr_files))

        manifest = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        l1 = next(layer for layer in manifest["layers"] if layer["id"] == "L1")
        self.assertIn("multi_model_workhorse_routing", l1["owns_exclusively"])
        l1_contracts = " ".join(l1["protocol_or_contract"])
        for tok in (
            "multi_model_workhorse_routing",
            "Gemini 4 Neon",
            "GPT-6.3-Astra",
            "<= 50%",
            "OmniRoute :20128",
            "local-model",
            "agy 1.5.30",
            "codex 0.177.3",
            "claude 2.1.348",
            "claude-opus-5-5",
        ):
            self.assertIn(tok, l1_contracts)

        adr3 = (
            REPO_ROOT / "docs/adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md"
        ).read_text(encoding="utf-8")
        for tok in (
            "multi_model_workhorse_routing",
            "Gemini 4 Neon",
            "GPT-6.3-Astra",
            "<= 50%",
            "local-model",
            "agy 1.5.30",
            "codex 0.177.3",
            "claude 2.1.348",
            "orca 1.4.308",
        ):
            self.assertIn(tok, adr3)
        self.assertNotIn("Claude Code `2.1.332`", adr3)
        self.assertNotIn("Codex CLI (`0.172.0`)", adr3)

        adr4 = (REPO_ROOT / "docs/adrs/ADR-0004-L2-multi-surface-agy-harness-and-acp.md").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("`Codex 0.175.0` Mac live", adr4)
        self.assertIn("`Codex 0.177.3` Mac live", adr4)

        registry_md = (REPO_ROOT / "docs/clean-install-registry.md").read_text(encoding="utf-8")
        self.assertNotIn("— `1.5.27` on Mac", registry_md)
        self.assertIn("— `1.5.30` on Mac & WSL2", registry_md)
        self.assertIn("Mac live upstream-stable `2.1.348`", registry_md)

        decisions = {d["id"]: d for d in manifest["runtime_convergence_rationale"]["decisions"]}
        self.assertIn("1.5.30", decisions["antigravity"]["verified_version"])
        self.assertIn("2.1.348", decisions["claude_code"]["verified_version"])
        self.assertIn("claude-opus-5-5", decisions["claude_code"]["verified_version"])
        self.assertIn("0.177.3", decisions["codex"]["verified_version"])
        self.assertIn("gpt-6.3-astra", decisions["codex"]["verified_version"])
        self.assertIn("19.6.0", decisions["oh_my_pi"]["verified_version"])
        self.assertNotIn("19.4.10", decisions["oh_my_pi"]["verified_version"])

    def test_wave15_canonical_review_md_contract(self) -> None:
        """Wave 15: canonical repo-root REVIEW.md codifies fail-closed AGY review invariants."""
        review_md = (REPO_ROOT / "REVIEW.md").read_text(encoding="utf-8")
        for tok in (
            "12/12",
            "ADR-0013",
            "plugins/agy-sota-practice/",
            "make seal",
            "zizmor --strict-collection --offline --persona=pedantic",
            "gitleaks",
            "banked_api",
            "127.0.0.1:20128",
            "hard-banned",
            'binding == "omniroute-direct"',
            "exit=3",
            "MAC_BROKER_PORTS=0",
            "Gemini 4 Neon",
            "GPT-6.3-Astra",
            "<= 50%",
            "BMAD-METHOD",
            "--merge",
        ):
            self.assertIn(tok, review_md, msg=f"REVIEW.md missing required invariant {tok!r}")

    def test_wave26_final_sota_frameworks_native_cli_and_otel_convergence(self) -> None:
        """Wave 26 Track C: bounded 12 ADRs, frontier cadence, native CLI workflows, Layer-B isolation & gen_ai.provider.name."""
        adr_paths = sorted((REPO_ROOT / "docs" / "adrs").glob("ADR-*.md"))
        self.assertEqual(len(adr_paths), 12)
        self.assertFalse(any("ADR-0013" in p.name for p in adr_paths))

        amended_w26 = (
            ("ADR-0001", "docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md"),
            ("ADR-0003", "docs/adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md"),
            ("ADR-0004", "docs/adrs/ADR-0004-L2-multi-surface-agy-harness-and-acp.md"),
            ("ADR-0005", "docs/adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md"),
            ("ADR-0006", "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md"),
            ("ADR-0007", "docs/adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md"),
            ("ADR-0008", "docs/adrs/ADR-0008-L6-durable-cloud-workflows-and-frameworks.md"),
            ("ADR-0009", "docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md"),
            ("ADR-0010", "docs/adrs/ADR-0010-L8-deterministic-security-and-fail-closed-gates.md"),
            ("ADR-0011", "docs/adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md"),
            (
                "ADR-0012",
                "docs/adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md",
            ),
        )
        w135_2026_12_21_ids = {"ADR-0003"}
        w126_2026_12_20_ids = {"ADR-0012"}
        grand_reset_2026_12_19_ids = {
            "ADR-0001",
            "ADR-0003",
            "ADR-0004",
            "ADR-0005",
            "ADR-0006",
            "ADR-0007",
            "ADR-0008",
            "ADR-0009",
            "ADR-0010",
            "ADR-0011",
            "ADR-0012",
        }
        wave_b_amended_ids = {"ADR-0001", "ADR-0003", "ADR-0006", "ADR-0011", "ADR-0012"}
        w54_amended_ids = {"ADR-0003", "ADR-0010", "ADR-0011"}
        for adr_id, rel in amended_w26:
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            expected_newest = (
                "2026-12-21"
                if adr_id in (w135_2026_12_21_ids | {"ADR-0001", "ADR-0009", "ADR-0012"})
                else (
                    "2026-12-20"
                    if adr_id in w126_2026_12_20_ids
                    else (
                        "2026-12-19"
                        if adr_id in grand_reset_2026_12_19_ids
                        else (
                            "2026-12-18"
                            if adr_id in wave_b_amended_ids
                            else ("2026-12-17" if adr_id in w54_amended_ids else "2026-12-16")
                        )
                    )
                )
            )
            with self.subTest(adr=adr_id, mode="w26_desc_2026_12_16"):
                dates = self._assert_adr_madr4_and_amendment_chronology(
                    adr_id, text, order="desc", require_date="2026-12-16"
                )
                self.assertEqual(dates[0], expected_newest)
            with self.subTest(adr=adr_id, mode="w26_negative_drop_traceable"):
                mutated = text.replace("traceable in Git", "REMOVED_GIT_TRAIL", 1)
                self.assertNotEqual(mutated, text)
                with self.assertRaisesRegex(AssertionError, r"traceable in Git"):
                    self._assert_adr_madr4_and_amendment_chronology(
                        adr_id, mutated, order="desc", require_date="2026-12-16"
                    )

        manifest = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["metadata"]["as_of_date"], "2026-12-19")

        # Frontier-only multi_hour_cadence (zero active gpt-6.2* / gemini-2.5* / claude-4* / haiku legacy models)
        legacy_pat = re.compile(
            r"(?i)\b(?:gpt[-_ ]?6[._-]2(?![0-9])|gemini[-_ ]?2[._-]5(?![0-9])|"
            r"claude(?:[-_ ]?(?:opus|sonnet|haiku))?[-_ ]?4(?![0-9])|"
            r"claude[-_ ]?haiku(?:[-_ ]?5[._-]5)?(?![0-9])|haiku(?![a-z0-9_.-]))"
        )
        cycles = manifest["compounding_flywheel"]["multi_hour_cadence"]["cycles"]
        for cyc in cycles:
            with self.subTest(cycle=cyc["id"]):
                self.assertIsNone(legacy_pat.search(cyc["model"]), msg=cyc["model"])
                self.assertIsNone(
                    legacy_pat.search(cyc["extra_agent_args"]), msg=cyc["extra_agent_args"]
                )
        self.assertEqual(cycles[4]["deployment_state"], "queued_noesis")
        self.assertEqual(cycles[5]["deployment_state"], "queued_noesis")
        codex_cycles = [c for c in cycles if c["provider"] == "codex"]
        self.assertTrue(codex_cycles)
        for cyc in codex_cycles:
            self.assertEqual(cyc["model"], "gpt-6.3-astra")
            self.assertIn("--model gpt-6.3-astra", cyc["extra_agent_args"])

        # Gate [07] single-var mutations (quoted, provider-qualified, -c model=, -p sol, haiku) & --spec prose control
        self.assertEqual(vm._validate_multi_hour_cadence(manifest), [])
        for bad_idx, bad_prov, bad_rev, field, val in (
            (0, "codex", "claude", "model", "gpt-6-2-astra"),
            (2, "claude", "codex", "model", "claude-haiku-5-5"),
            (2, "claude", "codex", "model", "haiku"),
            (0, "pi", "claude", "model", "openai/gpt-6.2-astra"),
            (
                3,
                "antigravity",
                "codex",
                "extra_agent_args",
                "--model gemini_2.5_pro --effort xhigh",
            ),
            (
                0,
                "codex",
                "claude",
                "extra_agent_args",
                "--model=claude_opus_4_5 -c model_reasoning_effort=xhigh",
            ),
            (
                2,
                "claude",
                "codex",
                "handoff_contract",
                "orca orchestration worker-start --worktree current --agent codex --model gpt-6.2-astra --effort high",
            ),
            (
                2,
                "claude",
                "codex",
                "handoff_contract",
                'orca orchestration worker-start --worktree current --agent codex --model "gpt-6.2-astra" --effort high',
            ),
            (
                2,
                "claude",
                "codex",
                "handoff_contract",
                "orca orchestration worker-start --worktree current --agent codex --model='gpt-6.2-astra' --effort high",
            ),
            (
                2,
                "claude",
                "codex",
                "handoff_contract",
                "orca orchestration worker-start --worktree current --agent pi --model openai/gpt-6.2-astra --effort high",
            ),
            (
                2,
                "claude",
                "codex",
                "handoff_contract",
                "codex exec -c model=gpt-6.2-astra",
            ),
            (
                2,
                "claude",
                "codex",
                "handoff_contract",
                "codex exec -p sol",
            ),
            (
                2,
                "claude",
                "codex",
                "handoff_contract",
                "claude --model haiku",
            ),
        ):
            mutated_m = copy.deepcopy(manifest)
            cyc_m = mutated_m["compounding_flywheel"]["multi_hour_cadence"]["cycles"][bad_idx]
            cyc_m["provider"] = bad_prov
            cyc_m["reviewer_provider"] = bad_rev
            cyc_m[field] = val
            cadence_errs = vm._validate_multi_hour_cadence(mutated_m)
            self.assertTrue(
                any("legacy/non-frontier model" in e for e in cadence_errs),
                msg=f"Gate [07] failed to reject {field}={val!r}: {cadence_errs}",
            )

        # Provider-qualified model triggers cross-vendor rejection (pi + openai/gpt-6.3-astra vs codex reviewer)
        pi_same_vendor = copy.deepcopy(manifest)
        c0 = pi_same_vendor["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0]
        c0["provider"] = "pi"
        c0["model"] = "openai/gpt-6.3-astra"
        c0["extra_agent_args"] = "--model openai/gpt-6.3-astra --thinking xhigh"
        c0["reviewer_provider"] = "codex"
        self.assertTrue(
            any("cross-vendor" in e for e in vm._validate_multi_hour_cadence(pi_same_vendor)),
            msg="Gate [07] must reject provider-qualified openai/gpt-6.3-astra vs codex reviewer",
        )

        # #397 Gate [07] regressions: shell punctuation, -p --model, nested -c, gate_command legacy/make-seal, colon vendor
        for bad_idx, field, val in (
            (1, "handoff_contract", "claude --model haiku; echo done"),
            (0, "handoff_contract", "codex exec -p sol&& echo done"),
            (0, "extra_agent_args", "--model=gpt-6.2-astra>/dev/null"),
            (1, "handoff_contract", "claude -p --model claude-haiku-5-5 'review'"),
            (
                0,
                "handoff_contract",
                "Reviewer's job: run codex exec --model gpt-6.2-astra and check worker's verdict.",
            ),
            (0, "handoff_contract", "bash -c 'codex exec -m gpt-6.2-astra'"),
            (0, "extra_agent_args", "-c review_model=gpt-6.2-astra"),
            (0, "model", "openai:gpt-6.2-astra"),
            (0, "gate_command", "agy --model gemini-2.5-pro -p audit"),
        ):
            bad_m = copy.deepcopy(manifest)
            bad_m["compounding_flywheel"]["multi_hour_cadence"]["cycles"][bad_idx][field] = val
            self.assertTrue(
                any(
                    "legacy/non-frontier model" in e for e in vm._validate_multi_hour_cadence(bad_m)
                ),
                msg=f"Gate [07] #397 regression missed {field}={val!r}",
            )

        # #410 P1-2 regressions: nested -c w/ '=', backtick model value, O'Brien apostrophe, :free suffix, pi handoff w/o model
        for bad_idx, field, val in (
            (
                0,
                "handoff_contract",
                'bash -c "codex exec -c model_reasoning_effort=xhigh -m gpt-6.2-astra"',
            ),
            (0, "handoff_contract", "Invoke codex exec --model `gpt-6.2-astra` for review"),
            (
                0,
                "handoff_contract",
                "Ask O'Brien to run codex exec --model gpt-6.2-astra --spec 'audit'",
            ),
            (0, "model", "gpt-6.2-astra:free"),
            (0, "extra_agent_args", "--model gpt-6.2-astra:free -c model_reasoning_effort=xhigh"),
            (0, "handoff_contract", 'bash -c "FOO=1 codex exec -m gpt-6.2-astra"'),
            (0, "handoff_contract", 'bash -lc "codex exec -m gpt-6.2-astra"'),
            (0, "handoff_contract", 'bash -ce "codex exec -m gpt-6.2-astra"'),
            (0, "handoff_contract", 'bash -c -e "codex exec -m gpt-6.2-astra"'),
            (0, "handoff_contract", 'ssh noesis "codex exec -m gpt-6.2-astra"'),
            (0, "handoff_contract", 'codex exec "--model"=gpt-6.2-astra'),
            (0, "handoff_contract", 'codex exec -"m" gpt-6.2-astra'),
            (0, "handoff_contract", 'codex exec "--model=gpt-6.2-astra"'),
            (0, "handoff_contract", "codex exec -mgpt-6.2-astra"),
            (0, "handoff_contract", "codex exec -cmodel=gpt-6.2-astra"),
            (0, "handoff_contract", 'codex exec --model gpt"-6.2"-astra'),
            (2, "model", "us.anthropic.claude-opus-4-5-20251101-v1:0"),
            (2, "model", "anthropic.claude-sonnet-4-20250514-v1:0"),
            (2, "model", "haiku-4-5"),
        ):
            bad_m2 = copy.deepcopy(manifest)
            bad_m2["compounding_flywheel"]["multi_hour_cadence"]["cycles"][bad_idx][field] = val
            self.assertTrue(
                any(
                    "legacy/non-frontier model" in e
                    for e in vm._validate_multi_hour_cadence(bad_m2)
                ),
                msg=f"Gate [07] #410 regression missed {field}={val!r}",
            )

        # Backticked legacy flag inside --spec prose remains allowed
        bt_ok = copy.deepcopy(manifest)
        bt_ok["compounding_flywheel"]["multi_hour_cadence"]["cycles"][2]["handoff_contract"] = (
            "orca orchestration worker-start --worktree current --agent codex --model gpt-6.3-astra --spec 'See `--model gpt-6.2-astra` docs'"
        )
        self.assertEqual(
            [e for e in vm._validate_multi_hour_cadence(bt_ok) if "legacy/non-frontier model" in e],
            [],
        )

        # Cycle 1 codex author + pi reviewer using openai/gpt-6.3-astra OR omitting model / prose-only -p violates cross-vendor independence (#410/#412)
        for pi_hc in (
            "pi --model openai/gpt-6.3-astra -p review",
            "pi -p review",
            'pi -p "claude-style adversarial review"',
            "pi -p review && agy --model gemini-4-neon-xhigh -p audit",
        ):
            rev_same_vendor = copy.deepcopy(manifest)
            c1 = rev_same_vendor["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0]
            c1["reviewer_provider"] = "pi"
            c1["handoff_contract"] = pi_hc
            self.assertTrue(
                any("cross-vendor" in e for e in vm._validate_multi_hour_cadence(rev_same_vendor)),
                msg=f"Gate [07] must reject pi reviewer handoff={pi_hc!r}",
            )
        self.assertEqual(vm._model_vendor("google/claude-opus-5-5"), "anthropic")

        # make seal / --seal / --se / uv run / npx / bash -c / # / {} / unrestricted tool subcommands forbidden (#410/#412/#414/#416)
        for bad_gate_cmd in (
            "make seal",
            "make .DEFAULT_GOAL=seal && bash scripts/check.sh",
            "make sync-plugin && bash scripts/check.sh#;make seal",
            "python3 scripts/verify_manifest.py {--seal,--repo-root=.}",
            "python3 scripts/verify_manifest.py --verify --manifest /tmp/m.json --repo-root /tmp/r",
            'agy -p "run make seal, then commit"',
            "agy plugin list",
            "zensical serve -a 0.0.0.0:8000",
            "zensical build -f /tmp/z.toml",
            "ruff format .",
            "ruff check --fix .",
            "ruff check --exit-zero .",
            "ruff check --add-noqa .",
            "ruff check --config fix=true .",
            "ast-grep scan --rewrite x",
            "ast-grep scan -U",
            "ty server",
            "ty check --exit-zero",
            "npx promptfoo eval -c cfg.yaml -r openai:gpt-4",
            "npx promptfoo eval -c p.yaml -rexec:make",
            "promptfoo eval -c cfg.yaml --providers=openai:gpt-4",
            "promptfoo eval -c p.yaml -ropenai:gpt-6.2-astra",
            "promptfoo eval -c p.yaml --grader openai:gpt-6.2-astra",
            "inspect log",
            "bash -c 'make seal'",
            "bash -lc 'make seal'",
            "bash -ce 'make seal'",
            "uv run make seal",
            "uv run bash -c 'make seal'",
            "uv run python3.12 -m timeit -s 'pass'",
            "npx -c 'make seal'",
            "make --eval='x: ; python3 scripts/verify_manifest.py --seal' x",
            "python3 scripts/verify_manifest.py --seal",
            "python3 scripts/verify_manifest.py --se",
            "python3 -c 'import verify_manifest'",
            "python3 -m timeit -s 'import verify_manifest'",
            "python3 \"-cimport os;os.system('make seal')\"",
        ):
            make_seal_bad = copy.deepcopy(manifest)
            make_seal_bad["compounding_flywheel"]["multi_hour_cadence"]["cycles"][2][
                "gate_command"
            ] = bad_gate_cmd
            self.assertTrue(
                vm._validate_multi_hour_cadence(make_seal_bad),
                msg=f"Gate [07] #410/#412/#414/#416 missed gate_command={bad_gate_cmd!r}",
            )

        # Positive gate_command allowlist controls (#414/#416: valid multi-flag tools must not false-positive)
        for good_gate_cmd in (
            "ruff check --select E9 .",
            "ruff format --check .",
            "npx promptfoo eval -c promptfooconfig.yaml",
            "uv run ruff check .",
            "python3 scripts/verify_manifest.py --verify",
            "agy plugin validate --strict plugins/agy-sota-practice",
            "zensical build --clean --strict",
            "ast-grep scan",
            "ty check",
            "make sync-plugin && bash scripts/check.sh",
            "inspect eval evals/task.py",
        ):
            gate_ok = copy.deepcopy(manifest)
            gate_ok["compounding_flywheel"]["multi_hour_cadence"]["cycles"][2]["gate_command"] = (
                good_gate_cmd
            )
            self.assertEqual(
                vm._validate_multi_hour_cadence(gate_ok),
                [],
                msg=f"Valid gate_command falsely rejected: {good_gate_cmd!r}",
            )

        # Shell expansions inside model/profile flags must fail Gate [07]; -p prose must remain allowed (#418 P1-2)
        for bad_shell_hc in (
            "codex exec --model $'gpt-6.2-astra'",
            "codex exec --model gpt-6.${X:-2}-astra",
            "codex exec --model gpt-6.$((2))-astra",
            "codex exec --model gpt-6.{2,2}-astra",
            "codex exec --model $(echo gpt-6.2-astra)",
            'codex exec --model "$(echo gpt-6.2-astra)"',
            "codex exec --model `echo gpt-6.2-astra`",
        ):
            bad_sh_m = copy.deepcopy(manifest)
            bad_sh_m["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0][
                "handoff_contract"
            ] = bad_shell_hc
            self.assertTrue(
                any("non-literal" in e for e in vm._validate_multi_hour_cadence(bad_sh_m)),
                msg=f"Gate [07] #418 P1-2 missed shell-expanded model={bad_shell_hc!r}",
            )
        p_prose_ok = copy.deepcopy(manifest)
        p_prose_ok["compounding_flywheel"]["multi_hour_cadence"]["cycles"][0][
            "handoff_contract"
        ] = 'claude -p "adversarial review with spaces and $VAR"'
        self.assertEqual(vm._validate_multi_hour_cadence(p_prose_ok), [])

        # Dotted/proxy vendor attribution & fail-closed unknown vendor (#414/#416 P1-3)
        self.assertEqual(
            vm._model_vendor("amazon-bedrock/us.anthropic.claude-opus-5-5-v1:0"),
            "anthropic",
        )
        self.assertEqual(vm._model_vendor("codex-proxy/claude-opus-5-5"), "anthropic")
        bedrock_same = copy.deepcopy(manifest)
        bedrock_same["compounding_flywheel"]["multi_hour_cadence"]["cycles"][2]["provider"] = "pi"
        bedrock_same["compounding_flywheel"]["multi_hour_cadence"]["cycles"][2]["model"] = (
            "amazon-bedrock/us.anthropic.claude-opus-5-5-v1:0"
        )
        bedrock_same["compounding_flywheel"]["multi_hour_cadence"]["cycles"][2][
            "extra_agent_args"
        ] = "--model amazon-bedrock/us.anthropic.claude-opus-5-5-v1:0 --thinking high"
        bedrock_same["compounding_flywheel"]["multi_hour_cadence"]["cycles"][2][
            "reviewer_provider"
        ] = "claude"
        bedrock_errs = vm._validate_multi_hour_cadence(bedrock_same)
        self.assertTrue(
            any("cross-vendor" in e for e in bedrock_errs),
            msg=f"Expected cross-vendor failure on bedrock_same: {bedrock_errs}",
        )

        unknown_av = copy.deepcopy(manifest)
        unknown_av["compounding_flywheel"]["multi_hour_cadence"]["cycles"][2]["provider"] = "pi"
        unknown_av["compounding_flywheel"]["multi_hour_cadence"]["cycles"][2]["model"] = (
            "mystery-vendor/custom-model-1"
        )
        unknown_av["compounding_flywheel"]["multi_hour_cadence"]["cycles"][2][
            "extra_agent_args"
        ] = "--model mystery-vendor/custom-model-1 --thinking high"
        unknown_errs = vm._validate_multi_hour_cadence(unknown_av)
        self.assertTrue(
            any("cross-vendor" in e for e in unknown_errs),
            msg=f"Expected cross-vendor failure on unknown_av: {unknown_errs}",
        )
        abbr_proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts/verify_manifest.py"), "--se"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(abbr_proc.returncode, 0)

        for ok_idx, field, val in (
            (0, "model", "gpt-6.20-experimental"),
            (3, "extra_agent_args", "--model gemini-2.50 --effort xhigh"),
            (
                2,
                "extra_agent_args",
                "--model claude-fable-5-2 --effort high --add-dir docs/gpt-6.2-archive",
            ),
            (
                2,
                "handoff_contract",
                "orca orchestration worker-start --worktree current --agent codex --model gpt-6.3-astra --effort high --spec 'Migrate off --model gpt-6.2-astra and -p sol safely'",
            ),
        ):
            ok_m = copy.deepcopy(manifest)
            ok_cyc = ok_m["compounding_flywheel"]["multi_hour_cadence"]["cycles"][ok_idx]
            ok_cyc[field] = val
            ok_errs = [
                e for e in vm._validate_multi_hour_cadence(ok_m) if "legacy/non-frontier model" in e
            ]
            self.assertEqual(ok_errs, [], msg=f"False positive on {field}={val!r}: {ok_errs}")

        with tempfile.TemporaryDirectory(prefix="w26_g07_") as td:
            troot = (Path(td) / "repo").resolve()
            shutil.copytree(
                REPO_ROOT,
                troot,
                ignore=shutil.ignore_patterns(".git", "__pycache__", ".venv", ".venv-*", "site"),
            )
            tmp_manifest = troot / "manifest/compounding_manifest.v2.json"
            tmp_schema = troot / "manifest/compounding_manifest.v2.schema.json"
            mutated_disk = json.loads(tmp_manifest.read_text(encoding="utf-8"))
            c2 = mutated_disk["compounding_flywheel"]["multi_hour_cadence"]["cycles"][2]
            c2["handoff_contract"] = c2["handoff_contract"].replace(
                "gpt-6.3-astra", "gpt-6.2-astra"
            )
            tmp_manifest.write_text(json.dumps(mutated_disk), encoding="utf-8")
            rc_bad, out_bad = _run_quiet(vm.run_verify, tmp_manifest, tmp_schema, troot)
            self.assertEqual(rc_bad, 1, msg=out_bad)
            self.assertIn("[07][FAIL] compounding_7_stages_and_ratchets", out_bad)

        # Native CLI governance, Layer-A/Layer-B separation, sdk-vs-cloud isolation, cooldown watch & OTel gen_ai.provider.name
        adr1 = (
            REPO_ROOT / "docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md"
        ).read_text(encoding="utf-8")
        adr3 = (
            REPO_ROOT / "docs/adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md"
        ).read_text(encoding="utf-8")
        adr4 = (REPO_ROOT / "docs/adrs/ADR-0004-L2-multi-surface-agy-harness-and-acp.md").read_text(
            encoding="utf-8"
        )
        adr5 = (
            REPO_ROOT / "docs/adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md"
        ).read_text(encoding="utf-8")
        adr6 = (
            REPO_ROOT / "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md"
        ).read_text(encoding="utf-8")
        adr8 = (
            REPO_ROOT / "docs/adrs/ADR-0008-L6-durable-cloud-workflows-and-frameworks.md"
        ).read_text(encoding="utf-8")
        adr9 = (REPO_ROOT / "docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md").read_text(
            encoding="utf-8"
        )
        adr11 = (
            REPO_ROOT / "docs/adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md"
        ).read_text(encoding="utf-8")
        adr12 = (
            REPO_ROOT / "docs/adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md"
        ).read_text(encoding="utf-8")
        review_md = (REPO_ROOT / "REVIEW.md").read_text(encoding="utf-8")
        pyproject_text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")

        self.assertIn("- **Date:** `2026-12-16`", adr1)
        self.assertNotIn("* **Date:**", adr1)
        self.assertIn("`claude 2.1.347`", adr3)
        self.assertIn("`2.1.348`", adr3)
        self.assertIn('-c model_reasoning_effort="xhigh"', adr3)
        self.assertNotIn("`--effort xhigh` adversarial sign-off", adr3)
        self.assertIn("Erratum", adr3)
        self.assertIn("BANNED_WRAPPER_RE", adr5)
        self.assertNotIn(
            "`REVIEW.md` fail-closed `--merge` contract (prohibiting unverified auto-merge `--auto`",
            adr6,
        )
        self.assertIn("gh pr merge --auto", adr6)
        self.assertIn("declared", adr6)

        for tok in (
            "2.1.348",
            "/code-review",
            "/eval-builder",
            "codex review",
            "multi_agent_v2",
            "goals",
            "memories",
        ):
            self.assertIn(tok, adr4)
        for tok in ("2.1.348", "/code-review", "/eval-builder", "codex review", "/swarm", "xhigh"):
            self.assertIn(tok, review_md)
        for tok in (
            "NautilusTrader",
            "FINOS OpenBB",
            "logfire-sdk==6.2.0",
            "UV_PROJECT_ENVIRONMENT=.venv-sdk",
            "UV_PROJECT_ENVIRONMENT=.venv-cloud",
            "isolated stdlib test doubles",
            "6.6.0",
        ):
            self.assertIn(tok, adr8)
        self.assertIn("gemini-embedding-2", adr9)
        self.assertIn("known_at_ns", adr9)
        for tok in (
            "/eval-builder",
            "mlflow 3.18.1",
            "2026-12-16T06:02Z",
            "CVE-2026-134164",
            "CVE-2026-127056",
            "inspect-ai 0.3.297",
            "2026-12-16T21:02Z",
            "GHSA-842h-2m37-r4xw",
            "< 0.3.297",
        ):
            self.assertIn(tok, adr11)
        for tok in (
            "gen_ai.provider.name",
            "gen_ai.system",
            "logfire-sdk==6.2.0",
            "UV_PROJECT_ENVIRONMENT=.venv-sdk",
            "isolated stdlib test doubles",
            "mlflow 3.18.1",
            "inspect-ai 0.3.297",
            "GHSA-842h-2m37-r4xw",
            "< 0.3.297",
        ):
            self.assertIn(tok, adr12)

        layers_by_id = {layer["id"]: layer for layer in manifest["layers"]}
        for lid in ("L6", "L9"):
            local_text = " ".join(layers_by_id[lid]["canonical_upstream_local"])
            self.assertNotIn("NautilusTrader", local_text)
            self.assertNotIn("FINOS OpenBB", local_text)

        # Preserve Layer-A domain neutrality, uv sdk/cloud conflict rule (TOML-parsed), and isolated envs
        import tomllib

        parsed_pyproject = tomllib.loads(pyproject_text)
        self.assertEqual(parsed_pyproject["project"]["dependencies"], [])
        self.assertEqual(
            parsed_pyproject["tool"]["uv"]["conflicts"],
            [[{"group": "sdk"}, {"group": "cloud"}]],
        )
        self.assertNotIn("nautilus", pyproject_text.lower())
        self.assertNotIn("openbb", pyproject_text.lower())
        self.assertIsNotNone(vm.BANNED_WRAPPER_RE.search("openclaw --version"))

        entries_by_id = {e["id"]: e for e in manifest["clean_install_registry"]["entries"]}
        for eid in (
            "l2_google_antigravity_sdk",
            "l5_mcp_python",
            "l10_opentelemetry_sdk_otlp",
            "l10_opentelemetry_semantic_conventions",
        ):
            self.assertIn(
                "UV_PROJECT_ENVIRONMENT=.venv-sdk ", entries_by_id[eid]["install_command"]
            )
            self.assertIn("UV_PROJECT_ENVIRONMENT=.venv-sdk ", entries_by_id[eid]["verify_command"])
        for eid in ("l6_dbos", "l6_pydantic_ai"):
            self.assertIn(
                "UV_PROJECT_ENVIRONMENT=.venv-cloud ", entries_by_id[eid]["install_command"]
            )
            self.assertIn(
                "UV_PROJECT_ENVIRONMENT=.venv-cloud ", entries_by_id[eid]["verify_command"]
            )

        otel_tpl = (REPO_ROOT / "templates/consumers/otel_genai_routing.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("gen_ai.provider.name", otel_tpl)
        self.assertNotIn("gen_ai.system", otel_tpl)

        # #397 P1/P2 alignment checks across Gate [18], ADRs, and multi_hour_cadence
        for tok in ("omx --help", "omc --help", "omo --help", "openclaw --version"):
            self.assertIsNotNone(vm.BANNED_WRAPPER_RE.search(tok))

        bad_reg = copy.deepcopy(manifest)
        bad_reg["clean_install_registry"]["entries"][0]["verify_command"] = "openclaw --version"
        _g18_name, g18_ok, g18_detail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(
            REPO_ROOT, bad_reg
        )
        self.assertFalse(g18_ok)
        self.assertIn("banned wrapper reference", g18_detail)

        with tempfile.TemporaryDirectory(prefix="w26_g18_") as td18:
            troot18 = (Path(td18) / "repo").resolve()
            shutil.copytree(REPO_ROOT, troot18, ignore=shutil.ignore_patterns(".git", ".venv*"))
            (troot18 / "pyproject.toml").write_text(
                '[project]\nname = "t"\n[tool.custom]\ncmd = "opencl\\u0061w --version"\n',
                encoding="utf-8",
            )
            _gn, g_ok, g_det = vm.check_agy_practice_plugin_and_zero_wrapper_contract(troot18)
            self.assertFalse(g_ok)
            self.assertIn("banned meta-harness wrapper reference", g_det)

            (troot18 / "pyproject.toml").write_text(
                '[project]\nname = "t"\n[tool.custom]\ncmd = "oh-my-\\u0070i --help"\n',
                encoding="utf-8",
            )
            _gn2, g_ok2, g_det2 = vm.check_agy_practice_plugin_and_zero_wrapper_contract(troot18)
            self.assertFalse(g_ok2)
            self.assertIn("excluded standalone peer harness reference", g_det2)

        adr3 = (
            REPO_ROOT / "docs/adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md"
        ).read_text(encoding="utf-8")
        adr4 = (REPO_ROOT / "docs/adrs/ADR-0004-L2-multi-surface-agy-harness-and-acp.md").read_text(
            encoding="utf-8"
        )
        adr5 = (
            REPO_ROOT / "docs/adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md"
        ).read_text(encoding="utf-8")
        adr10 = (
            REPO_ROOT / "docs/adrs/ADR-0010-L8-deterministic-security-and-fail-closed-gates.md"
        ).read_text(encoding="utf-8")
        for tok in ("omniroute-direct", "bifrost", "combo/*"):
            self.assertIn(tok, adr3)
        self.assertIn("OpenClaw", adr4)
        self.assertIn("OpenClaw", adr5)
        self.assertIn("[2026-12-16 Clarifying Erratum:", adr10)
        self.assertIn("[2026-12-16 Erratum:", adr11)

        cycles = manifest["compounding_flywheel"]["multi_hour_cadence"]["cycles"]
        self.assertTrue(cycles[4]["precheck_contract"].startswith("Declared Wave 26 target"))
        self.assertTrue(cycles[5]["precheck_contract"].startswith("Declared Wave 26 target"))

        # Mac 519/e21282 Fable-only <= 50% weekly cap alignment + combined-cap reversal negative controls
        combined_cap_re = re.compile(
            r"(?i)(?:fable\s*/\s*max|"
            r"claude-fable-5-2`?\s*(?:/|\+|and)\s*`?(?:claude-)?opus(?:-5-5)?[^.;\n]{0,40}<=\s*50%|"
            r"claude-opus-5-5`?\s*(?:/|\+|and)\s*`?claude-fable-5-2`?[^.;\n]{0,40}<=\s*50%|"
            r"claude-opus-5-5`?\s*/\s*<=\s*50%)"
        )
        cap_policy_files = (
            "REVIEW.md",
            "UPSTREAM.md",
            "docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md",
            "docs/adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md",
            "docs/adrs/ADR-0004-L2-multi-surface-agy-harness-and-acp.md",
            "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md",
            "docs/adrs/CATALOG.md",
            "docs/clean-install-registry.md",
            "docs/convergence-stack.md",
            "docs/agy-harness-frameworks-and-full-landscape.md",
            "manifest/compounding_manifest.v2.json",
        )
        for rel in cap_policy_files:
            content = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(check="fable_only_cap_no_combined_wording", file=rel):
                self.assertIsNone(
                    combined_cap_re.search(content),
                    msg=f"{rel} must not lump Opus or Max into the Fable-only <= 50% weekly cap",
                )
        for rel in (
            "REVIEW.md",
            "docs/adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md",
            "manifest/compounding_manifest.v2.json",
        ):
            content = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(check="fable_only_cap_positive_ruling", file=rel):
                self.assertIn("519/e21282", content)
                self.assertIn("claude-fable-5-2", content)
                self.assertIn("unthrottled", content)
        for reversal in (
            "Claude Code (2.1.348, claude-fable-5-2/claude-opus-5-5) is strictly capped at <= 50% of Fable/Max weekly budget.",
            "paired with claude-opus-5-5 and claude-fable-5-2 (strictly capped at <= 50% weekly budget)",
            "claude 2.1.348 / claude-opus-5-5 / <= 50% cap",
        ):
            with self.subTest(check="fable_only_cap_reversal_rejected", sample=reversal):
                self.assertIsNotNone(combined_cap_re.search(reversal))

        # Identifier hygiene: no literal Free-tier hex profile ID or personal account counts/aliases in active contracts
        extra_contract = manifest["compounding_flywheel"]["multi_hour_cadence"][
            "extra_agent_args_contract"
        ]
        flywheel_md = (REPO_ROOT / "docs/compounding-flywheel.md").read_text(encoding="utf-8")
        profile_hex_re = re.compile(r"(?i)free-tier[^;\n]{0,40}`[0-9a-f]{8}`")
        acct_count_re = re.compile(r"(?i)(?:3/5\s+paid|2/5\s+free-tier|4\s+orca\s*\+\s*1\s+system)")
        for label, txt in (
            ("manifest.extra_agent_args_contract", extra_contract),
            ("docs/compounding-flywheel.md", flywheel_md),
            ("docs/adrs/ADR-0003", adr3),
        ):
            with self.subTest(check="profile_identifier_hygiene", target=label):
                self.assertIsNone(profile_hex_re.search(txt))
                self.assertIsNone(acct_count_re.search(txt))
        self.assertIn('planType != "free"', extra_contract)
        self.assertIsNotNone(profile_hex_re.search("excluding Free-tier `~/.codex` and `deadbeef`"))

        # pydantic-ai 2.80.0 cooldown date accuracy (2.79.0 pin retained; 2.80.0 cleared 2026-12-16T01:14:46Z)
        stale_cooldown_re = re.compile(
            r"(?i)(?:2\.80\.0`?\s*/\s*`?2\.81\.0`?\s+in\s+(?:7-day\s+)?cooldown|"
            r"2\.80\.0`?\s*(?:/|and)\s*`?2\.81\.0`?\s+(?:remain|stay)\s+(?:in|under)\s+(?:7-day\s+)?cooldown)"
        )
        for rel in (
            "docs/clean-install-registry.md",
            "docs/ecosystem-frameworks-matrix.md",
            "docs/adrs/ADR-0008-L6-durable-cloud-workflows-and-frameworks.md",
            "docs/adrs/CATALOG.md",
            "UPSTREAM.md",
            "manifest/compounding_manifest.v2.json",
        ):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(check="pydantic_ai_280_cooldown_accuracy", file=rel):
                self.assertIsNone(stale_cooldown_re.search(txt))
                self.assertIn("2026-12-16T01:14:46Z", txt)
                self.assertIn("2026-12-18T20:51Z", txt)
        self.assertIsNotNone(stale_cooldown_re.search("`2.80.0`/`2.81.0` in cooldown"))

    def test_wave16_dec2026_sota_agentic_loops_wave_a_contract(self) -> None:
        """Wave A (2026-12-16): Dec 2026 SOTA agentic-loop refinements R1-R4 in-place parity."""
        expected_adr_tokens = {
            "ADR-0003-L1-frontier-models-routing-and-sunsets.md": (
                "max_goal_token_budget",
                "max_concurrent_threads_per_session",
                "reasoning.experimental.persistent.deadline",
            ),
            "ADR-0004-L2-multi-surface-agy-harness-and-acp.md": (
                "subagent_update",
                "compaction_update",
                "session/rewind",
                "/eval-builder",
                "/code-review",
                "CLAUDE_CODE_STOP_HOOK_BLOCK_CAP",
            ),
            "ADR-0005-L3-intra-session-multi-agent-orchestration.md": (
                "low-openness, low-agreeableness Sentinel",
                "Decisive-First -> Cautious-Second",
                "BudgetConfig(scope=LIFETIME)",
            ),
            "ADR-0006-L4-cross-session-and-federated-messaging.md": (
                "sliding action-hash repeat-abort",
                "A2A `v1.0.1`",
                "GoogleCloudLabs/swarm-coordinator v0.6.2",
            ),
            "ADR-0007-L5-vertical-mcp-apps-and-code-mode.md": (
                "SEP-2663",
                "SEP-2322",
                "Multi Round-Trip Requests",
                "v2.5.0",
            ),
            "ADR-0009-L7-tri-layer-compounding-memory.md": (
                "Mandatory Post-Compaction Disk-Invariant Re-Read",
                "(compaction_epoch, payload_sha256)",
            ),
            "ADR-0010-L8-deterministic-security-and-fail-closed-gates.md": (
                "worker-scoped test/eval oracle write-lock",
                "Edit(tests/**)",
                "TDD authoring roles",
            ),
            "ADR-0011-L9-adversarial-evals-and-trace-optimization.md": (
                "cosmic-ray==8.9.0",
                "mutmut==3.10.0",
                "/eval-builder",
                ".claude/code-review/eval/",
                "inspect-ai==0.3.297",
                "openai/codex-action",
            ),
        }
        for filename, tokens in expected_adr_tokens.items():
            text = (REPO_ROOT / "docs" / "adrs" / filename).read_text(encoding="utf-8")
            self.assertIn(
                "- **Date:** `2026-12-16`", text, msg=f"{filename} missing 2026-12-16 Date"
            )
            for tok in tokens:
                self.assertIn(tok, text, msg=f"{filename} missing Wave A token {tok!r}")

        review_md = (REPO_ROOT / "REVIEW.md").read_text(encoding="utf-8")
        for tok in (
            "Low-Openness / Low-Agreeableness Sentinel",
            "Decisive-First -> Cautious-Second",
            "Post-Compaction Re-Anchor",
        ):
            self.assertIn(tok, review_md, msg=f"REVIEW.md missing Wave A token {tok!r}")

        soul_md = (REPO_ROOT / "templates" / "SOUL.template.md").read_text(encoding="utf-8")
        for tok in ("Sentinel Critique", "Post-Compaction Re-Anchor", "oracle write-locks"):
            self.assertIn(tok, soul_md, msg=f"SOUL.template.md missing Wave A token {tok!r}")

    def test_wave36c_orca_14312_qualification_and_gpt62_purge(self) -> None:
        """Wave 36C/41A: Mac Orca v1.4.312 qualified in ADR-0006/manifest/dispatch with zero gpt-6.2 in plugins/."""
        manifest = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        entries = {e["id"]: e for e in manifest["clean_install_registry"]["entries"]}
        self.assertEqual(entries["l4_orca_cli"]["pinned_version"], "v1.4.314 (Mac)")
        self.assertEqual(
            entries["l4_orca_cli"]["official_url"],
            "https://github.com/stablyai/orca/releases/tag/v1.4.314",
        )
        decisions = {d["id"]: d for d in manifest["runtime_convergence_rationale"]["decisions"]}
        self.assertEqual(decisions["orca"]["verified_version"], "v1.4.314 (Mac)")
        self.assertEqual(decisions["orca"]["verified_date"], "2026-12-18")

        runtime_sha256 = "ccc6594fb8ec04a0f3ef3de2746d1ca5286a25827f386837d301abdfc0109853"
        truncated_sha256 = "ccc6594fb8ec04a0f3ef3de2746d1ca5286a25827f386837d01abdfc0109853"
        self.assertEqual(len(runtime_sha256), 64)

        adr6 = (
            REPO_ROOT / "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md"
        ).read_text(encoding="utf-8")
        for tok in (
            "v1.4.312",
            "9753563a05cb900946dbb97008146cd8aaacb587",
            "9e391d93703592dabfb638e4a057bd48c2c52d3e",
            "793324c370ef421af46be2d245315213d9e177bf",
            runtime_sha256,
            "1797482036360",
            "main-pane-verdict.ts",
            "terminal.verdict",
            "#68348",
            "inactiveAntigravityReads",
            "chatBilledMethod",
            'CLOCK_EXPIRING_AGENTS = ("codex", "opencode", "pi")',
            'MAC_ORCA_VERSION` from `"1.4.308"` to `"1.4.312"`',
        ):
            self.assertIn(tok, adr6, msg=f"ADR-0006 missing Wave 36C token {tok!r}")

        dispatch_doc = (
            REPO_ROOT
            / "plugins/agy-sota-practice/skills/cross-session-handoff/references/dispatch.md"
        ).read_text(encoding="utf-8")
        self.assertIn("1.4.312", dispatch_doc)
        self.assertIn("gpt-6.3-astra", dispatch_doc)
        self.assertIn(runtime_sha256, dispatch_doc)
        self.assertIn("1797482036360", dispatch_doc)

        clean_reg = (REPO_ROOT / "docs/clean-install-registry.md").read_text(encoding="utf-8")
        manifest_raw = (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(
            encoding="utf-8"
        )
        for label, content in (
            ("ADR-0006", adr6),
            ("dispatch.md", dispatch_doc),
            ("docs/clean-install-registry.md", clean_reg),
            ("manifest/compounding_manifest.v2.json", manifest_raw),
        ):
            self.assertIn(runtime_sha256, content, msg=f"{label} missing 64-char runtime SHA-256")
            self.assertNotIn(
                truncated_sha256, content, msg=f"{label} still has truncated 63-char SHA-256"
            )

        dispatch_py = (
            REPO_ROOT
            / "plugins/agy-sota-practice/skills/cross-session-handoff/scripts/dispatch_route.py"
        ).read_text(encoding="utf-8")
        self.assertIn('MAC_ORCA_VERSION = "1.4.314"', dispatch_py)
        self.assertIn('WINDOWS_HOST_VERSION = "1.4.295"', dispatch_py)
        self.assertIn('WINDOWS_DISTRO_COMPAT_VERSION = "1.4.285"', dispatch_py)
        self.assertIn('"chatBilledMethod"', dispatch_py)
        self.assertIn("require_verdict", dispatch_py)

        # Wave 7 (2026-12-18): Mac Orca v1.4.314 & cooled pydantic-ai 2.81.0 provenance parity.
        for tok in (
            "v1.4.314",
            "ca5076453d11a7df9af8d48d7b3052e163e5a107",
            "822f479c1040e6e534018c9a62a35640fd69a00a",
            "5c33ef1a70ec6ffcea90fce181b939226ef0134f",
            "87b6867459066fc23a533bbfcf03b415412352d95eef2ce16191084fe07f686b",
            "1797629283226",
            "1797629129287",
            'MAC_ORCA_VERSION` from `"1.4.312"` to `"1.4.314"`',
        ):
            self.assertIn(tok, adr6, msg=f"ADR-0006 missing Wave 7 v1.4.314 token {tok!r}")
        self.assertEqual(entries["l6_pydantic_ai"]["pinned_version"], "2.81.0")
        self.assertEqual(
            entries["l6_pydantic_ai"]["official_url"],
            "https://pypi.org/project/pydantic-ai/2.81.0/",
        )

        # Plugin-wide zero gpt-6.2 scan across all text files under plugins/agy-sota-practice/.
        plugin_files = sorted(
            p
            for p in (REPO_ROOT / "plugins/agy-sota-practice").rglob("*")
            if p.is_file()
            and "__pycache__" not in p.parts
            and p.suffix not in {".pyc", ".pyo"}
            and p.name != ".DS_Store"
        )
        self.assertGreaterEqual(len(plugin_files), 27)
        for pf in plugin_files:
            self.assertNotIn(
                "gpt-6.2",
                pf.read_text(encoding="utf-8"),
                msg=f"Residual gpt-6.2 found in {pf.relative_to(REPO_ROOT)}",
            )

    def test_wave54_in_place_madr4_l1_l8_l9_evidence_contract(self) -> None:
        """Wave 54 (2026-12-17): L1/L8/L9 in-place MADR 4.0.0 evidence amendments & domain neutrality."""
        adr_paths = sorted((REPO_ROOT / "docs/adrs").glob("ADR-*.md"))
        self.assertEqual(len(adr_paths), 12)
        self.assertFalse(any("ADR-0013" in p.name for p in adr_paths))

        # Mirrors PR #109 Layer-A anti-bleed firewall (ASCII alphanumeric boundaries so
        # underscore-delimited identifiers match too; pre-existing MAC_BROKER_PORTS=0 stays valid).
        layer_b_bleed_re = re.compile(
            r"(?<![A-Za-z0-9])(?:"
            r"trading|tradingview|pine(?:[-_ ]?v6)?|pinescript|charting|svp|"
            r"alpaca(?:[-_ ]?py)?|ibkr|nautilus[-_ ]?engine|rule[-_ ]?612|"
            r"cpcv|pbo|deflated[-_ ]?sharpe|collared[-_ ]?stop|"
            r"paper[-_ ]?jev[-_ ]?shadow[-_ ]?v1|shorting|stop[-_ ]?limit|"
            r"vwap|nbbo|order[-_ ]?eligible|no[-_ ]?trade|brokerage"
            r")(?![A-Za-z0-9])",
            re.IGNORECASE,
        )
        amended_w54 = (
            (
                "ADR-0003",
                "docs/adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md",
                (
                    "cache_creation_in_prompt=false",
                    "OMNIROUTE_EMERGENCY_FALLBACK=false",
                    "Item 500",
                    "non-overage",
                ),
            ),
            (
                "ADR-0010",
                "docs/adrs/ADR-0010-L8-deterministic-security-and-fail-closed-gates.md",
                (
                    "149/149",
                    "Zero-Bare-`assert`",
                    "SC2337",
                    "zero-TOCTOU",
                ),
            ),
            (
                "ADR-0011",
                "docs/adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md",
                (
                    "ast_contract_v3",
                    "0% -> 100%",
                    "github.com/typesafe-ai",
                    "cannot_tell",
                ),
            ),
        )
        checked_surfaces: list[tuple[str, str]] = []
        for adr_id, rel, tokens in amended_w54:
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(adr=adr_id, mode="w54_desc_2026_12_17"):
                dates = self._assert_adr_madr4_and_amendment_chronology(
                    adr_id, text, order="desc", require_date="2026-12-17"
                )
                self.assertIn("2026-12-17", dates)
            w54_blocks = [
                m.group(0)
                for m in TestItem431SemanticAdrCounterexamples.AMENDMENT_BLOCK_RE.finditer(text)
                if "- **Date:** `2026-12-17`" in m.group(0)
            ]
            self.assertEqual(len(w54_blocks), 1, msg=f"{adr_id} missing 2026-12-17 amendment block")
            block_text = w54_blocks[0]
            checked_surfaces.append((adr_id, block_text))
            for tok in tokens:
                self.assertIn(tok, block_text, msg=f"{adr_id} 2026-12-17 amendment missing {tok!r}")
            with self.subTest(adr=adr_id, mode="w54_negative_drop_traceable"):
                mutated = text.replace("traceable in Git", "REMOVED_GIT_TRAIL", 1)
                self.assertNotEqual(mutated, text)
                with self.assertRaisesRegex(AssertionError, r"traceable in Git"):
                    self._assert_adr_madr4_and_amendment_chronology(
                        adr_id, mutated, order="desc", require_date="2026-12-17"
                    )
            with self.subTest(adr=adr_id, mode="w54_negative_unexpected_date"):
                replacement_date = "2026-12-16" if "2026-12-18" in dates else "2026-12-19"
                shifted_text = text.replace(
                    "- **Date:** `2026-12-17`", f"- **Date:** `{replacement_date}`", 1
                )
                shifted_dates = self._assert_adr_madr4_and_amendment_chronology(
                    adr_id, shifted_text, order="desc", require_date=None
                )
                self.assertNotIn("2026-12-17", shifted_dates)

        manifest = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["metadata"]["as_of_date"], "2026-12-19")

        catalog_lines = (
            (REPO_ROOT / "docs/adrs/CATALOG.md").read_text(encoding="utf-8").splitlines()
        )
        w54_catalog_lines = [
            ln for ln in catalog_lines if ln.startswith("**2026-12-17 Living ADR Amendment Summary")
        ]
        self.assertEqual(len(w54_catalog_lines), 1)
        checked_surfaces.append(("CATALOG.md:2026-12-17", w54_catalog_lines[0]))

        guide_lines = (
            (REPO_ROOT / "docs/manifest-guide.md").read_text(encoding="utf-8").splitlines()
        )
        w_as_of_lines = [ln for ln in guide_lines if ln.startswith("- **As of:** `2026-12-19`")]
        self.assertEqual(len(w_as_of_lines), 1)
        w_as_of_prefix = w_as_of_lines[0].split("building on `2026-12-16`", 1)[0]
        checked_surfaces.append(("docs/manifest-guide.md:AsOf2026-12-19", w_as_of_prefix))

        for surface_name, surface_text in checked_surfaces:
            with self.subTest(surface=surface_name, mode="layer_a_domain_neutrality"):
                self.assertIsNone(
                    layer_b_bleed_re.search(surface_text),
                    msg=f"{surface_name} leaked Layer-B domain terminology",
                )

        # Independent parameterized negative controls for every forbidden token class
        for forbidden_probe in (
            "trading",
            "trading_strategy",
            "tradingview",
            "pine",
            "pine_v6",
            "pinescript",
            "charting",
            "svp",
            "alpaca",
            "alpaca_client",
            "alpaca-py",
            "ibkr",
            "nautilus_engine",
            "rule-612",
            "cpcv",
            "pbo",
            "deflated_sharpe",
            "collared-stop",
            "paper_jev_shadow_v1",
            "shorting",
            "stop_limit",
            "vwap",
            "nbbo",
            "order_eligible",
            "NO_TRADE",
            "brokerage",
        ):
            with self.subTest(forbidden_probe=forbidden_probe):
                self.assertIsNotNone(layer_b_bleed_re.search(forbidden_probe))
        # Benign Layer-A control: pre-existing MAC_BROKER_PORTS=0 and technical prose must pass
        self.assertIsNone(
            layer_b_bleed_re.search(
                "ADR-0002 Layer-A neutrality with MAC_BROKER_PORTS=0 and ast_contract_v3"
            )
        )

    def test_wave_b_reconciliation_and_research_convergence_contract(self) -> None:
        """Wave B (2026-12-18): 473/e23008, 473/e22918, 483/e22959, 483/e22897, REVIEW.md NOT guard & sota-research-convergence."""
        manifest = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )
        decisions = {d["id"]: d for d in manifest["runtime_convergence_rationale"]["decisions"]}

        # 1. 473/e23008 (Item 519): Codex manifest entry reflects ASTRA-SOTA-ORCHESTRATOR & REVIEW.md NOT invariant (536/e22542).
        codex_ver = decisions["codex"]["verified_version"]
        self.assertIn("ASTRA-SOTA-ORCHESTRATOR", codex_ver)
        self.assertIn("superseding historical 2026-12-10 on-demand / 0 bots snapshot", codex_ver)

        review_md = (REPO_ROOT / "REVIEW.md").read_text(encoding="utf-8")

        def _extract_operative_review_sections(text: str) -> dict[str, str]:
            """Strip fenced code blocks, blockquotes, and Superseded/Historical/Example sections."""
            sections: dict[str, list[str]] = {"preamble": []}
            cur_section = "preamble"
            in_fence: str | None = None
            skip_level: int | None = None
            heading_re = re.compile(r"^(#{1,6})\s+(.*)$")
            superseded_re = re.compile(
                r"(?i)\b(?:superseded|historical|deprecated|example|archive)\b"
            )
            for line in text.splitlines():
                stripped = line.lstrip()
                if in_fence is not None:
                    if stripped.startswith(in_fence):
                        in_fence = None
                    continue
                if stripped.startswith("```") or stripped.startswith("~~~"):
                    in_fence = stripped[:3]
                    continue
                hm = heading_re.match(line)
                if hm:
                    level = len(hm.group(1))
                    title = hm.group(2).strip()
                    if skip_level is not None and level > skip_level:
                        continue
                    if superseded_re.search(title):
                        skip_level = level
                        continue
                    skip_level = None
                    if level == 1:
                        cur_section = "preamble"
                    elif level == 3 and re.match(r"^\d+\.\s+", title):
                        num = title.split(".", 1)[0]
                        cur_section = f"### {num}"
                    else:
                        cur_section = f"{hm.group(1)} {title}"
                    sections.setdefault(cur_section, [])
                    continue
                if skip_level is not None:
                    continue
                if stripped.startswith(">"):
                    continue
                sections.setdefault(cur_section, []).append(line)
            return {k: "\n".join(v) for k, v in sections.items()}

        required_clauses: tuple[tuple[str, str, str], ...] = (
            (
                "trusted_base_vs_explicit_codex_gemini",
                "preamble",
                "loads trusted base/default `REVIEW.md` automatically, whereas Codex, AGY, and Gemini reviewers do not auto-load `REVIEW.md` and require explicit operator/prompt input",
            ),
            (
                "cooldown_vs_security_updates",
                "### 4",
                "strictly for routine version updates; security updates / urgent CVE fixes are triaged separately",
            ),
            (
                "caller_filtering_vs_host_auth",
                "### 5",
                "`dispatch_route.py gateway` performs caller-side candidate filtering only",
            ),
            (
                "host_auth_not_established_by_filter",
                "### 5",
                "does **not** establish verified executing-host gateway authorization",
            ),
            (
                "gateway_exit_status",
                "### 5",
                "falls through to surviving eligible `api-key`/`local-model` routes at `exit=0`, holding fail-closed `exit=3` strictly when zero eligible routes remain",
            ),
            (
                "fallback_disabled",
                "### 5",
                "`OMNIROUTE_EMERGENCY_FALLBACK=false`, zero combo routing",
            ),
            (
                "fable_opus_not_clause",
                "### 6",
                "**`claude-opus-5-5`** is NOT subject to the Fable `<= 50%` cap",
            ),
            (
                "wrapper_rejection",
                "### 6",
                "Reject all retiring Nov-30 model slugs in active slots, all policy-banned meta-harness wrappers (`OMC`, `OMX`, `OMO`, `Ruflo`, `OpenClaw`, `BMAD-METHOD`)",
            ),
        )

        def _validate_review_md(text: str) -> list[str]:
            errs: list[str] = []
            sections = _extract_operative_review_sections(text)
            for label, sec_key, clause in required_clauses:
                sec_text = sections.get(sec_key, "")
                cnt = sec_text.count(clause)
                if cnt != 1:
                    errs.append(f"{label} expected count==1 in {sec_key}, got {cnt}")
            return errs

        self.assertEqual(_validate_review_md(review_md), [])

        def _mutate_single_operative_line(text: str, sec_key: str, old: str, new: str) -> str:
            lines = text.splitlines(keepends=True)
            cur = "preamble"
            heading_re = re.compile(r"^(#{1,6})\s+(.*)$")
            matches: list[int] = []
            for idx, ln in enumerate(lines):
                hm = heading_re.match(ln)
                if hm:
                    level = len(hm.group(1))
                    title = hm.group(2).strip()
                    if level == 1:
                        cur = "preamble"
                    elif level == 3 and re.match(r"^\d+\.\s+", title):
                        cur = f"### {title.split('.', 1)[0]}"
                    else:
                        cur = f"{hm.group(1)} {title}"
                elif cur == sec_key and old in ln:
                    matches.append(idx)
            self.assertEqual(
                len(matches),
                1,
                msg=f"Expected exactly 1 operative line for {old!r} in {sec_key}, found {len(matches)}",
            )
            i = matches[0]
            lines[i] = lines[i].replace(old, new, 1)
            return "".join(lines)

        # Reversal negative controls (536/e22542, 523/e21437 & 473/e21453):
        # Mutate ONLY the single operative line under its section, AND verify that quoting the
        # original clause inside a blockquote / fenced block under `## Superseded` still FAILS.
        clause_by_label = {lbl: cl for lbl, _, cl in required_clauses}
        review_reversals = (
            (
                "536_e22542_delete_not",
                "### 6",
                "fable_opus_not_clause",
                "is NOT subject to the Fable",
                "is subject to the Fable",
            ),
            (
                "523_e21437_exit_status_flip",
                "### 5",
                "gateway_exit_status",
                "at `exit=0`, holding fail-closed `exit=3`",
                "at `exit=3`, holding fail-closed `exit=0`",
            ),
            (
                "523_e21437_fallback_enabled",
                "### 5",
                "fallback_disabled",
                "OMNIROUTE_EMERGENCY_FALLBACK=false",
                "OMNIROUTE_EMERGENCY_FALLBACK=true",
            ),
            (
                "523_e21437_wrapper_admit_reversal",
                "### 6",
                "wrapper_rejection",
                "Reject all retiring Nov-30 model slugs in active slots, all policy-banned meta-harness wrappers",
                "Admit all retiring Nov-30 model slugs in active slots, all policy-banned meta-harness wrappers",
            ),
            (
                "473_e21453_rule_loading_conflation",
                "preamble",
                "trusted_base_vs_explicit_codex_gemini",
                "Codex, AGY, and Gemini reviewers do not auto-load `REVIEW.md`",
                "Codex, AGY, and Gemini reviewers auto-load `REVIEW.md`",
            ),
            (
                "473_e21453_cooldown_security_conflation",
                "### 4",
                "cooldown_vs_security_updates",
                "security updates / urgent CVE fixes are triaged separately",
                "security updates wait silently for routine cooldown",
            ),
            (
                "473_e21453_caller_vs_host_auth_conflation",
                "### 5",
                "host_auth_not_established_by_filter",
                "does **not** establish verified executing-host gateway authorization",
                "establishes verified executing-host gateway authorization",
            ),
        )
        for rev_label, sec_key, clause_lbl, old_txt, new_txt in review_reversals:
            mutated_review = _mutate_single_operative_line(review_md, sec_key, old_txt, new_txt)
            with self.subTest(review_reversal=rev_label, mode="operative_only"):
                self.assertNotEqual(mutated_review, review_md)
                self.assertTrue(
                    _validate_review_md(mutated_review),
                    msg=f"REVIEW.md validator failed to reject reversal: {rev_label}",
                )
            decoy_quote = (
                f"\n## Superseded\n\n> {clause_by_label[clause_lbl]}\n\n"
                f"```markdown\n{clause_by_label[clause_lbl]}\n```\n"
            )
            with self.subTest(review_reversal=rev_label, mode="reversed_plus_superseded_quote"):
                self.assertTrue(
                    _validate_review_md(mutated_review + decoy_quote),
                    msg=f"REVIEW.md validator fooled by Superseded blockquote decoy for: {rev_label}",
                )

        # 2. 473/e22918 (Item 506): Mac ADR-0004 loopback alignment & ADR-0003 Wave 51 citation-vs-proof boundary.
        l1 = next(layer for layer in manifest["layers"] if layer["id"] == "L1")
        l1_text = json.dumps(l1)
        self.assertNotIn("WSL OmniRoute :20128 stays strictly WSL-side", l1_text)
        self.assertIn("seathatflowsinourveins/mac-sota-ecosystem ADR-0004", l1_text)

        adr3 = (
            REPO_ROOT / "docs/adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md"
        ).read_text(encoding="utf-8")
        for tok in (
            "unverified/unknown",
            "host authorization",
            "restricted-key refusal",
            "provider-attempt",
            "seathatflowsinourveins/mac-sota-ecosystem` `ADR-0004`",
            "551/e23072",
            "551/e23006",
            "non-overage",
        ):
            self.assertIn(tok, adr3, msg=f"ADR-0003 missing 473/e22918 or 551/e23072 token {tok!r}")

        # Owner Ruling 2 (551/e23072): Generic public-repo hygiene guard (zero personal literals
        # embedded in tests) rejecting nonzero personal credit dollar balances or future-year
        # personal credit/promo expiry dates in public ADR-0003 and CATALOG.md.
        catalog_text = (REPO_ROOT / "docs/adrs/CATALOG.md").read_text(encoding="utf-8")
        private_dollar_re = re.compile(
            r"(?i)(?:credit|promo|allowance|balance|welcome)[^\n]{0,80}\$(?!0(?:\.0+)?\b)[0-9][0-9,]*(?:\.[0-9]+)?"
            r"|\$(?!0(?:\.0+)?\b)[0-9][0-9,]*(?:\.[0-9]+)?[^\n]{0,80}(?:credit|promo|allowance|balance|welcome)"
        )
        private_expiry_re = re.compile(
            r"(?i)(?:credit|promo|expir|cliff|allowance)[^\n]{0,80}\b20(?:2[7-9]|[3-9][0-9])-\d{2}-\d{2}\b"
            r"|\b20(?:2[7-9]|[3-9][0-9])-\d{2}-\d{2}\b[^\n]{0,80}(?:credit|promo|expir|cliff|allowance)"
        )
        for doc_label, doc_body in (("ADR-0003", adr3), ("CATALOG.md", catalog_text)):
            self.assertIsNone(
                private_dollar_re.search(doc_body),
                msg=f"{doc_label} leaked a personal credit dollar balance",
            )
            self.assertIsNone(
                private_expiry_re.search(doc_body),
                msg=f"{doc_label} leaked a personal credit/promo expiry date",
            )
        # Synthetic negative controls verifying both generic patterns fire without storing real literals.
        self.assertIsNotNone(private_dollar_re.search("Synthetic $9,999 welcome credit balance"))
        self.assertIsNotNone(private_expiry_re.search("Synthetic promo quota expiry on 2099-12-31"))
        self.assertIsNone(private_dollar_re.search("Externally reported $0.00 card liability"))

        # 3. 483/e22959 (Item 513): Zero stale Antigravity App 2.40.1 (2026-11-30) dates + Pi 1.9.0 vs 1.7.0 distinction.
        stale_app_re = re.compile(r"2\.40\.1[^|;\n]*2026-11-30")
        for doc_rel in ("docs/agy-surfaces-and-changelogs.md", "docs/clean-install-registry.md"):
            doc_text = (REPO_ROOT / doc_rel).read_text(encoding="utf-8")
            self.assertIsNone(
                stale_app_re.search(doc_text),
                msg=f"{doc_rel} still contains stale 2.40.1 / 2026-11-30 date",
            )
            self.assertIn("2026-12-14", doc_text)
        reg_text = (REPO_ROOT / "docs/clean-install-registry.md").read_text(encoding="utf-8")
        self.assertIn("Mac live `1.9.0`", reg_text)
        self.assertIn("`1.7.0`", reg_text)

        # 4. 483/e22897 (Item 500): ADR-0011 Decision D3 alignment (no SPDX ELv2 firewall on Arize Phoenix).
        adr11 = (
            REPO_ROOT / "docs/adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md"
        ).read_text(encoding="utf-8")
        self.assertNotIn("blocked by SPDX `ELv2` firewall", adr11)
        self.assertIn("Owner Decision D3", adr11)

        # 5. sota-research-convergence skill + pre_tool_fail_closed.py byte parity.
        src_hook = (REPO_ROOT / ".agents/scripts/pre_tool_fail_closed.py").read_bytes()
        pkg_hook = (
            REPO_ROOT / "plugins/agy-sota-practice/scripts/pre_tool_fail_closed.py"
        ).read_bytes()
        self.assertEqual(src_hook, pkg_hook)
        self.assertLessEqual(len(src_hook.splitlines()), 220)
        rc_skill = (
            REPO_ROOT / "plugins/agy-sota-practice/skills/sota-research-convergence/SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("P1 Fix F1", rc_skill)
        self.assertIn(">= 3", rc_skill)


class TestW135ClaudeOpus56Promotion(unittest.TestCase):
    """Wave 135 (2026-12-21): promote claude-opus-5-6 & claude-sonnet-5-6, keep AGY 5-5 fallback."""

    def test_opus_5_6_promoted_and_agy_fallback_honest(self) -> None:
        adr_paths = sorted((REPO_ROOT / "docs" / "adrs").glob("ADR-*.md"))
        self.assertEqual(len(adr_paths), 12)
        self.assertFalse(any("ADR-0013" in p.name for p in adr_paths))

        adr3 = (
            REPO_ROOT / "docs/adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md"
        ).read_text(encoding="utf-8")
        review_md = (REPO_ROOT / "REVIEW.md").read_text(encoding="utf-8")
        upstream_md = (REPO_ROOT / "UPSTREAM.md").read_text(encoding="utf-8")
        registry_md = (REPO_ROOT / "docs/clean-install-registry.md").read_text(encoding="utf-8")
        manifest = json.loads(
            (REPO_ROOT / "manifest/compounding_manifest.v2.json").read_text(encoding="utf-8")
        )

        for label, txt in (
            ("ADR-0003", adr3),
            ("REVIEW.md", review_md),
            ("UPSTREAM.md", upstream_md),
            ("docs/clean-install-registry.md", registry_md),
        ):
            with self.subTest(doc=label):
                for tok in (
                    "claude-opus-5-6",
                    "claude-sonnet-5-6",
                    "2.1.354",
                    "claude-fable-5-2",
                    "Sentinel prohibition",
                    "claude-opus-5-5-high",
                    "claude-sonnet-5-5-high",
                    "AGY-hosted partner fallback",
                ):
                    self.assertIn(tok, txt, msg=f"{label} missing {tok!r}")
                self.assertIsNone(
                    re.search(r"/(?:Users|home)/[A-Za-z0-9._-]+/", txt),
                    msg=f"{label} leaked home-path literal",
                )

        for tok in (
            "FrontierCode 2.0 57.6%",
            "50.2%",
            "AutomationBench ~63%",
            "45%",
            "$4/M",
            "$20/M",
            "$0.20/M",
            "exempt from the `<= 50%` Fable weekly cap",
        ):
            self.assertIn(tok, adr3, msg=f"ADR-0003 missing {tok!r}")

        # Zero raw 40-hex SHAs in ADR-0003 prose (outside pinned GitHub blob/tree URLs).
        adr3_no_urls = re.sub(r"https://github\.com/\S+", "", adr3)
        self.assertIsNone(
            re.search(r"(?<![0-9a-f])[0-9a-f]{40}(?![0-9a-f])", adr3_no_urls),
            msg="ADR-0003 must not embed raw 40-hex SHAs in prose",
        )

        # Manifest aligns native Claude Code 2.1.354 primary while keeping AGY roster 5-5 honest.
        decisions = {d["id"]: d for d in manifest["runtime_convergence_rationale"]["decisions"]}
        cc = decisions["claude_code"]
        self.assertEqual(cc["verified_date"], "2026-12-21")
        self.assertIn("2.1.354", cc["verified_version"])
        self.assertIn("claude-opus-5-6", cc["verified_version"])
        self.assertIn("claude-sonnet-5-6", cc["verified_version"])
        self.assertIn("Sentinel prohibition", cc["verified_version"])

        l1_reg = next(
            e
            for e in manifest["clean_install_registry"]["entries"]
            if e["id"] == "l1_agy_hosted_frontier_roster"
        )
        self.assertIn("claude-opus-5-5", l1_reg["pinned_version"])
        self.assertNotIn("claude-opus-5-6", l1_reg["pinned_version"])
        self.assertIn("AGY-hosted partner fallback", l1_reg["adapter_boundary"])

        cycles = {
            c["id"]: c for c in manifest["compounding_flywheel"]["multi_hour_cadence"]["cycles"]
        }
        cyc3 = cycles["cycle_3_mac_claude_compounding_synth"]
        self.assertEqual(cyc3["model"], "claude-opus-5-6")
        self.assertEqual(cyc3["extra_agent_args"], "--model claude-opus-5-6 --effort high")


class TestW113UvLockParityAndCiGate(unittest.TestCase):
    """Fail-closed uv lock verification across scripts/check.sh and GitHub Actions CI."""

    @staticmethod
    def _require_live_uv() -> str:
        uv_bin = shutil.which("uv")
        if uv_bin is not None:
            return uv_bin
        strict = any(
            os.environ.get(k, "").strip().lower() not in {"", "0", "false"}
            for k in ("CI", "GITHUB_ACTIONS", "AGY_CANONICAL_GATE")
        )
        if strict:
            raise AssertionError("uv binary not found on PATH in canonical/CI gate mode")
        raise unittest.SkipTest("uv binary not found on PATH")

    def test_01_check_sh_and_ci_wire_fail_closed_uv_lock_gate(self) -> None:
        gitignore_lines = [
            ln.strip()
            for ln in (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
        self.assertIn("uv.lock", gitignore_lines, msg=".gitignore must keep uv.lock gitignored")

        check_sh = (REPO_ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
        ci_wf = (REPO_ROOT / ".github" / "workflows" / "sota-convergence-gates.yml").read_text(
            encoding="utf-8"
        )
        # CI must execute the same tested function, without a conditional or error suppression.
        self.assertIn(
            "\n      - name: Verify uv lockfile parity and pyproject.toml resolution (fail-closed)\n"
            "        run: bash scripts/check.sh --verify-uv-lock\n\n      - name:",
            ci_wf,
        )
        self.assertIn("if [[ -e uv.lock || -L uv.lock ]]; then", check_sh)
        self.assertIn("[ERROR] uv lock --dry-run unexpectedly created uv.lock", check_sh)
        self.assertIn("verify_uv_lock()", check_sh)
        self.assertIn("--verify-uv-lock)", check_sh)
        self.assertIn("\nverify_uv_lock\n", check_sh)

        bash_bin = shutil.which("bash")
        self.assertIsNotNone(bash_bin)
        assert bash_bin is not None
        check_sh_path = str(REPO_ROOT / "scripts" / "check.sh")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dirname_bin = shutil.which("dirname")
            self.assertIsNotNone(dirname_bin)
            assert dirname_bin is not None
            no_uv_bin = root / "no-uv-bin"
            no_uv_bin.mkdir()
            (no_uv_bin / "dirname").symlink_to(dirname_bin)

            # 1. Missing uv binary on PATH must fail closed (immune to /usr/bin/uv).
            missing_uv = subprocess.run(
                [bash_bin, check_sh_path, "--verify-uv-lock", str(root)],
                env={"PATH": str(no_uv_bin), "HOME": str(root)},
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertNotEqual(missing_uv.returncode, 0)
            self.assertIn("uv binary missing on PATH", missing_uv.stderr)

            # 2. Extra positional argument must fail closed with exit 2.
            extra_arg = subprocess.run(
                [bash_bin, check_sh_path, "--verify-uv-lock", str(root), "extra"],
                env={"PATH": str(no_uv_bin), "HOME": str(root)},
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(extra_arg.returncode, 2)

            # 3. Broken links must fail before any lock operation, never fall through to dry-run.
            stub_bin = root / "stub-bin"
            stub_bin.mkdir()
            (stub_bin / "dirname").symlink_to(dirname_bin)
            stub_log = root / "uv-calls.log"
            uv_stub = stub_bin / "uv"
            uv_stub.write_text(
                f"#!{sys.executable}\n"
                "import os, sys\n"
                "from pathlib import Path\n"
                "args = sys.argv[1:]\n"
                "if args[:2] == ['workspace', 'dir']:\n"
                "    print(Path.cwd())\n"
                "    raise SystemExit(0)\n"
                "Path(os.environ['STUB_LOG']).write_text(' '.join(args), encoding='utf-8')\n"
                "if os.environ.get('STUB_CREATE_LOCK') == '1':\n"
                "    Path('uv.lock').write_text('version = 1\\n', encoding='utf-8')\n"
                "    raise SystemExit(0)\n"
                "raise SystemExit(1 if '--check' in args else 0)\n",
                encoding="utf-8",
            )
            uv_stub.chmod(0o755)

            broken_dir = root / "broken-symlink"
            broken_dir.mkdir()
            (broken_dir / "pyproject.toml").touch()
            (broken_dir / "uv.lock").symlink_to(broken_dir / "nonexistent.lock")
            broken_res = subprocess.run(
                [bash_bin, check_sh_path, "--verify-uv-lock", str(broken_dir)],
                env={
                    "PATH": str(stub_bin),
                    "HOME": str(root),
                    "STUB_LOG": str(stub_log),
                },
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(broken_res.returncode, 1)
            self.assertIn("non-symlink uv.lock", broken_res.stderr)
            self.assertFalse(stub_log.exists())
            self.assertNotIn("uv lock --dry-run: PASS", broken_res.stdout)

            (broken_dir / "uv.lock").unlink()
            (broken_dir / "uv.lock").touch()
            check_res = subprocess.run(
                [bash_bin, check_sh_path, "--verify-uv-lock", str(broken_dir)],
                env={"PATH": str(stub_bin), "HOME": str(root), "STUB_LOG": str(stub_log)},
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(check_res.returncode, 1)
            self.assertTrue(stub_log.read_text().startswith("lock --check "))
            self.assertTrue(stub_log.read_text().endswith("--exclude-newer 7 days"))

            # 4. Unexpected uv.lock creation during --dry-run must fail closed.
            mutate_dir = root / "dry-run-mutates"
            mutate_dir.mkdir()
            (mutate_dir / "pyproject.toml").touch()
            mutate_res = subprocess.run(
                [bash_bin, check_sh_path, "--verify-uv-lock", str(mutate_dir)],
                env={
                    "PATH": str(stub_bin),
                    "HOME": str(root),
                    "STUB_LOG": str(stub_log),
                    "STUB_CREATE_LOCK": "1",
                },
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(mutate_res.returncode, 1)
            self.assertIn("uv lock --dry-run unexpectedly created uv.lock", mutate_res.stderr)

            self.assertTrue(stub_log.read_text().startswith("lock --dry-run --quiet "))
            self.assertTrue(stub_log.read_text().endswith("--exclude-newer 7 days"))

    def _isolated_env(self, root: Path) -> dict[str, str]:
        return {
            "PATH": os.environ["PATH"],
            "HOME": str(root),
            "TMPDIR": str(root),
            "UV_CACHE_DIR": str(root / "cache"),
            "UV_PYTHON_DOWNLOADS": "never",
            "UV_NO_BUILD": "1",
            "MAC_BROKER_PORTS": "0",
        }

    def _lock(self, root: Path, project: Path, *args: str, expected: int = 0) -> None:
        uv_bin = self._require_live_uv()
        target = str(project.resolve())
        flags = ["--project", target, "--directory", target]
        env = self._isolated_env(root)
        # An explicit --project alone can still write a parent workspace's uv.lock.
        if not args:
            self.assertTrue(Path(target).is_relative_to(root.resolve()))
            self.assertFalse((project / "uv.lock").is_symlink())
        else:
            self.assertIn(args[0], ("--check", "--dry-run"))
        for command in (["workspace", "dir"], ["lock", *args]):
            result = subprocess.run(
                [uv_bin, *command, *flags],
                cwd=project,
                env=env,
                capture_output=True,
                text=True,
                timeout=120,
            )
            if command[0] == "workspace":
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.rstrip("\n"), target)
            else:
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

    def _gate(
        self, root: Path, project: Path, expected: int, **overrides: str
    ) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            ["bash", str(REPO_ROOT / "scripts/check.sh"), "--verify-uv-lock", str(project)],
            cwd=root,
            env={**self._isolated_env(root), **overrides},
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        if expected:
            self.assertNotIn(": PASS", result.stdout)
        return result

    def test_02_live_uv_lock_dry_run_stale_rejection_and_fresh_pin_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tmp = root / "project"
            tmp.mkdir()
            shutil.copy2(REPO_ROOT / "pyproject.toml", tmp / "pyproject.toml")
            shutil.copy2(REPO_ROOT / "README.md", tmp / "README.md")

            repo_lock = REPO_ROOT / "uv.lock"
            self.assertFalse(repo_lock.is_symlink())
            before = repo_lock.read_bytes() if repo_lock.exists() else None
            self._lock(root, REPO_ROOT, "--dry-run", "--quiet")
            self.assertFalse(repo_lock.is_symlink())
            self.assertEqual(repo_lock.read_bytes() if repo_lock.exists() else None, before)

            clean = self._gate(root, tmp, 0)
            self.assertIn("uv lock --dry-run: PASS", clean.stdout)
            self.assertFalse((tmp / "uv.lock").exists())

            self._lock(root, tmp)
            self.assertTrue((tmp / "uv.lock").is_file())
            self._lock(root, tmp, "--check")
            fresh = self._gate(root, tmp, 0)
            self.assertIn("uv lock --check: PASS", fresh.stdout)

            lock_text = (tmp / "uv.lock").read_text(encoding="utf-8")
            lock_doc = tomllib.loads(lock_text)
            self.assertEqual(lock_doc.get("options", {}).get("exclude-newer-span"), "P7D")
            resolved = {
                str(pkg.get("name", "")): str(pkg.get("version", ""))
                for pkg in lock_doc.get("package", [])
                if isinstance(pkg, dict)
            }
            for pkg_name, expected_ver in (
                ("inspect-ai", "0.3.297"),
                ("pydantic-ai", "2.81.0"),
                ("ruff", "0.17.7"),
                ("ty", "1.4.0"),
                ("skillevaluator", "1.4.0"),
            ):
                self.assertEqual(
                    resolved.get(pkg_name),
                    expected_ver,
                    msg=f"Fresh uv.lock resolved {pkg_name}={resolved.get(pkg_name)!r} != {expected_ver!r}",
                )

            # (c) Stale lockfile negative control: downgrade pinned specifiers in uv.lock -> rc=1 fail-closed.
            stale_text = (
                lock_text.replace("==0.3.297", "==0.3.292")
                .replace("==2.81.0", "==2.79.0")
                .replace("==0.17.7", "==0.17.6")
                .replace("==1.4.0", "==1.1.0")
            )
            self.assertNotEqual(stale_text, lock_text)
            (tmp / "uv.lock").write_text(stale_text, encoding="utf-8")

            self._lock(root, tmp, "--check", expected=1)
            self._gate(root, tmp, 1)

    def test_03_live_uv_isolation_workspace_and_cooldown(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            good, target = root / "good", root / "target"
            metadata = (
                '[project]\nname="sample"\nversion="1.0.0"\nrequires-python=">=3.12"\n'
                'dependencies=[]\n[tool.uv]\nexclude-newer="7 days"\n'
            )
            for project in (good, target):
                project.mkdir()
                (project / "pyproject.toml").write_text(metadata)

            other_lock = good / "uv.lock"
            lock = target / "uv.lock"
            redirects = {"UV_PROJECT": str(good), "UV_WORKING_DIR": str(good)}
            with mock.patch.dict(os.environ, redirects):
                self._lock(root, target)
                self.assertFalse(other_lock.exists())
                other_lock.write_bytes(b"stale sentinel\n")
                lock.unlink()
                self._lock(root, target)
                self.assertEqual(other_lock.read_bytes(), b"stale sentinel\n")
            other_lock.unlink()
            self._lock(root, good)
            original = other_lock.read_bytes()

            (target / "pyproject.toml").write_text(metadata.replace("1.0.0", "2.0.0"))
            for key, value in redirects.items():
                with self.subTest(redirect=key):
                    self._gate(root, target, 1, **{key: value})
            lock.unlink()
            (target / "pyproject.toml").write_text("[project")
            self._gate(root, target, 2, **redirects)

            child = good / "child"
            child.mkdir()
            (child / "uv.lock").write_text("version = [")
            self.assertIn("local pyproject.toml", self._gate(root, child, 1).stderr)
            (child / "pyproject.toml").write_text(metadata.replace("sample", "member"))
            (good / "pyproject.toml").write_text(
                metadata + '[tool.uv.workspace]\nmembers=["child"]\n'
            )
            self.assertIn("workspace root differs", self._gate(root, child, 1).stderr)
            self.assertEqual(other_lock.read_bytes(), original)

            (target / "pyproject.toml").write_text(metadata)
            config = target / "uv.toml"
            config.write_text('exclude-newer="1 day"\n')
            self._lock(root, target)
            short = lock.read_bytes()
            self.assertEqual(tomllib.loads(short.decode())["options"]["exclude-newer-span"], "P1D")
            self._gate(root, target, 1)
            config.rename(root / "override.toml")
            self._gate(root, target, 1, UV_CONFIG_FILE=str(root / "override.toml"))
            self._gate(root, target, 1, UV_EXCLUDE_NEWER="1 day")
            self.assertEqual(lock.read_bytes(), short)


if __name__ == "__main__":
    unittest.main()
