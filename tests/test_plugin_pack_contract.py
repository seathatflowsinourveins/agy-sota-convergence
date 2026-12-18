"""Portable contract tests for the zero-wrapper AGY Practice Plugin Pack."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = REPO_ROOT / "plugins" / "agy-sota-practice"

EXPECTED_COMPONENTS = {
    "agents": 2,
    "hooks": 2,
    "mcpServers": 0,
    "rules": 2,
    "sidecars": 0,
    "skills": 4,
}

SYNC_PAIRS = (
    (
        ".agents/scripts/pre_tool_fail_closed.py",
        "plugins/agy-sota-practice/scripts/pre_tool_fail_closed.py",
    ),
    (
        ".agents/scripts/cross_session_hooks.py",
        "plugins/agy-sota-practice/scripts/cross_session_hooks.py",
    ),
    (
        ".agents/schemas/handoff_packet.schema.json",
        "plugins/agy-sota-practice/templates/handoff_packet.schema.json",
    ),
    (
        ".agents/templates/permissions.baseline.json",
        "plugins/agy-sota-practice/templates/permissions.baseline.json",
    ),
    (
        ".agents/templates/sidecar.scheduled.json",
        "plugins/agy-sota-practice/templates/sidecar.scheduled.json",
    ),
    (
        ".agents/templates/sidecar.relay.json",
        "plugins/agy-sota-practice/templates/sidecar.relay.json",
    ),
    (
        "workflows/workflow.json",
        "plugins/agy-sota-practice/workflows/workflow.json",
    ),
    (
        "workflows/sota_convergence_audit.py",
        "plugins/agy-sota-practice/workflows/sota_convergence_audit.py",
    ),
)


def _load_verifier() -> Any:
    script_path = REPO_ROOT / "scripts" / "verify_manifest.py"
    spec = importlib.util.spec_from_file_location("verify_manifest_plugin_contract", script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load spec for {script_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _disk_plugin_components() -> dict[str, int]:
    hooks_data = json.loads((PLUGIN_ROOT / "hooks.json").read_text(encoding="utf-8"))
    mcp_files = [
        p
        for p in (
            PLUGIN_ROOT / ".mcp.json",
            PLUGIN_ROOT / "mcp.json",
            PLUGIN_ROOT / "mcp_config.json",
        )
        if p.is_file()
    ]
    sidecars_dir = PLUGIN_ROOT / "sidecars"
    return {
        "agents": len(list((PLUGIN_ROOT / "agents").glob("*.md"))),
        "hooks": len(hooks_data) if isinstance(hooks_data, dict) else 0,
        "mcpServers": len(mcp_files),
        "rules": len(list((PLUGIN_ROOT / "rules").glob("*.md"))),
        "sidecars": len(list(sidecars_dir.glob("*.json"))) if sidecars_dir.is_dir() else 0,
        "skills": len(list((PLUGIN_ROOT / "skills").glob("*/SKILL.md"))),
    }


class TestAgyPracticePluginPack(unittest.TestCase):
    """Verify plugin manifest, 8-file byte parity, fail-closed hook, and zero-skip AGY validation."""

    def test_plugin_manifest_opt_in_hooks_and_byte_parity(self) -> None:
        meta = json.loads((PLUGIN_ROOT / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["$schema"], "https://antigravity.google/schemas/v1/plugin.json")
        self.assertEqual(meta["name"], "agy-sota-practice")
        self.assertEqual(meta["version"], "3.6.0")
        self.assertTrue((PLUGIN_ROOT / meta["logo"]).is_file())

        steward_text = (PLUGIN_ROOT / "agents" / "adr-steward.md").read_text(encoding="utf-8")
        self.assertIn("Sentinel", steward_text)
        self.assertIn("decisive-builder -> cautious-reviewer", steward_text)

        auditor_text = (PLUGIN_ROOT / "agents" / "sota-auditor.md").read_text(encoding="utf-8")
        self.assertIn("inheritMcp: false", auditor_text)
        self.assertIn("Sentinel", auditor_text)
        self.assertIn("decisive-builder -> cautious-reviewer", auditor_text)
        self.assertNotIn("strictly read-only", auditor_text.lower())

        hooks = json.loads((PLUGIN_ROOT / "hooks.json").read_text(encoding="utf-8"))
        self.assertEqual(len(hooks), 2)
        for group_name, group_cfg in hooks.items():
            self.assertIs(
                group_cfg.get("enabled"),
                False,
                msg=f"Hook group {group_name} must ship explicitly disabled ('enabled': false)",
            )

        for src_rel, dst_rel in SYNC_PAIRS:
            src_sha = hashlib.sha256((REPO_ROOT / src_rel).read_bytes()).hexdigest()
            dst_sha = hashlib.sha256((REPO_ROOT / dst_rel).read_bytes()).hexdigest()
            self.assertEqual(src_sha, dst_sha, msg=f"Parity drift: {src_rel} != {dst_rel}")

        for script_name in ("pre_tool_fail_closed.py", "cross_session_hooks.py"):
            sp = PLUGIN_ROOT / "scripts" / script_name
            self.assertTrue(os.access(sp, os.X_OK), msg=f"{sp} must be executable (0755)")

    def test_packaged_pre_tool_fail_closed_behavior(self) -> None:
        hook_script = PLUGIN_ROOT / "scripts" / "pre_tool_fail_closed.py"

        # Malformed JSON -> exit 0 + deny
        r_bad = subprocess.run(
            [sys.executable, str(hook_script)],
            input="{malformed-json",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(r_bad.returncode, 0)
        self.assertEqual(json.loads(r_bad.stdout)["decision"], "deny")

        # Benign workspace git status -> exit 0 + allow
        r_ok = subprocess.run(
            [sys.executable, str(hook_script)],
            input=json.dumps(
                {
                    "toolCall": {"name": "run_command", "args": {"CommandLine": "git status"}},
                    "workspacePaths": ["/tmp/ws"],
                }
            ),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(r_ok.returncode, 0)
        self.assertEqual(json.loads(r_ok.stdout)["decision"], "allow")

        # Protected .env read -> exit 0 + deny
        r_env = subprocess.run(
            [sys.executable, str(hook_script)],
            input=json.dumps(
                {
                    "toolCall": {"name": "read_file", "args": {"Path": "/tmp/ws/.env"}},
                    "workspacePaths": ["/tmp/ws"],
                }
            ),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(r_env.returncode, 0)
        self.assertEqual(json.loads(r_env.stdout)["decision"], "deny")

    def _assert_components_match(self, observed: dict[str, Any]) -> None:
        for key, expected_count in EXPECTED_COMPONENTS.items():
            self.assertEqual(
                observed.get(key),
                expected_count,
                msg=f"Component {key!r}: expected {expected_count}, got {observed.get(key)!r}",
            )
        extra_nonzero = {
            k: v for k, v in observed.items() if k not in EXPECTED_COMPONENTS and v != 0
        }
        self.assertEqual(
            extra_nonzero,
            {},
            msg=f"Unexpected non-zero plugin components: {extra_nonzero}",
        )

    def test_components_matcher_allows_zero_extra_schema_fields_and_rejects_nonzero(self) -> None:
        # agy 1.6.0+ may emit benign zero-count schema keys such as "themes": 0.
        self._assert_components_match({**EXPECTED_COMPONENTS, "themes": 0})
        with self.assertRaises(AssertionError):
            self._assert_components_match({**EXPECTED_COMPONENTS, "themes": 1})
        with self.assertRaises(AssertionError):
            self._assert_components_match({**EXPECTED_COMPONENTS, "skills": 3})

    def test_live_agy_plugin_validate_strict_zero_findings(self) -> None:
        agy_bin = shutil.which("agy")
        if agy_bin is not None:
            proc = subprocess.run(
                [agy_bin, "plugin", "validate", "--strict", "--json", str(PLUGIN_ROOT)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stdout + "\n" + proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["name"], "agy-sota-practice")
            self.assertEqual(payload["findings"], [])
            self._assert_components_match(payload["components"])
            return

        if not os.environ.get("CI"):
            self.fail(
                "agy CLI not installed on local workstation "
                "(zero-skip policy forbids skipping live AGY validation outside CI)"
            )

        # Headless CI runner without agy CLI: run fail-closed stdlib Gate [18] + component parity (0 skips)
        vm = _load_verifier()
        _name, ok, detail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(REPO_ROOT)
        self.assertTrue(ok, msg=detail)
        self._assert_components_match(_disk_plugin_components())

    def test_agy_validation_fails_closed_locally_and_zero_skips_in_ci(self) -> None:
        # 1. Local workstation (CI unset) with missing agy binary must fail closed (not skip)
        with (
            mock.patch.object(shutil, "which", return_value=None),
            mock.patch.dict(os.environ, {}, clear=False),
        ):
            os.environ.pop("CI", None)
            with self.assertRaises(AssertionError):
                self.test_live_agy_plugin_validate_strict_zero_findings()

        # 2. Headless CI (CI=true) with missing agy binary executes Gate [18] parity with 0 skips
        with (
            mock.patch.object(shutil, "which", return_value=None),
            mock.patch.dict(os.environ, {"CI": "true"}, clear=False),
        ):
            self.test_live_agy_plugin_validate_strict_zero_findings()

    def test_canonical_agentskills_evals_json_for_all_five_skills(self) -> None:
        skill_dirs = (
            REPO_ROOT / ".agents" / "skills" / "sota-convergence-audit",
            PLUGIN_ROOT / "skills" / "adr-madr4-review",
            PLUGIN_ROOT / "skills" / "cross-session-handoff",
            PLUGIN_ROOT / "skills" / "sota-practice-audit",
            PLUGIN_ROOT / "skills" / "sota-research-convergence",
        )
        for skill_dir in skill_dirs:
            evals_path = skill_dir / "evals" / "evals.json"
            self.assertTrue(evals_path.is_file(), msg=f"Missing {evals_path}")
            payload = json.loads(evals_path.read_text(encoding="utf-8"))
            self.assertEqual(payload.get("skill_name"), skill_dir.name)
            cases = payload.get("evals")
            self.assertIsInstance(cases, list)
            assert isinstance(cases, list)
            self.assertGreaterEqual(len(cases), 10, msg=f"{evals_path} needs >= 10 cases")
            negatives = [
                c
                for c in cases
                if isinstance(c, dict)
                and c.get("should_trigger") is False
                and c.get("expected_skill") is None
            ]
            self.assertGreaterEqual(len(negatives), 2, msg=f"{evals_path} needs >= 2 negatives")
            ids = [c["id"] for c in cases]
            self.assertEqual(len(ids), len(set(ids)), msg=f"Duplicate case IDs in {evals_path}")
            for case in cases:
                for req in ("id", "prompt", "expected_output", "assertions"):
                    self.assertIn(req, case, msg=f"Missing {req} in {evals_path}:{case.get('id')}")

    def test_plugin_agent_tools_subset_of_allowlist_and_no_view_file(self) -> None:
        vm = _load_verifier()
        agent_files = sorted((PLUGIN_ROOT / "agents").glob("*.md"))
        self.assertGreaterEqual(len(agent_files), 2)
        for agent_file in agent_files:
            fm, err = vm.parse_yaml_frontmatter(agent_file.read_text(encoding="utf-8"))
            self.assertEqual(err, "", msg=f"{agent_file}: {err}")
            assert isinstance(fm, dict)
            tools = fm.get("tools")
            self.assertIsInstance(tools, list, msg=f"{agent_file}: tools must be a list")
            assert isinstance(tools, list)
            tool_set = set(tools)
            self.assertNotIn("view_file", tool_set, msg=f"{agent_file}: retired view_file found")
            self.assertIn("read_file", tool_set, msg=f"{agent_file}: read_file expected")
            self.assertTrue(
                tool_set.issubset(vm.PLUGIN_ALLOWED_AGENT_TOOLS),
                msg=f"{agent_file}: {tool_set} not subset of {vm.PLUGIN_ALLOWED_AGENT_TOOLS}",
            )

    def test_plugin_agent_per_role_policy_and_toolset_binding_counterexamples(self) -> None:
        vm = _load_verifier()
        expected_bindings = {
            "adr-steward": (
                "off",
                frozenset({"read_file", "grep_search", "find_by_name", "send_message"}),
            ),
            "sota-auditor": (
                "sandbox",
                frozenset(
                    {"read_file", "grep_search", "find_by_name", "run_command", "send_message"}
                ),
            ),
        }
        self.assertEqual(vm.PLUGIN_AGENT_ROLE_BINDINGS, expected_bindings)

        # Clean installed roles pass Gate [18]
        _name, ok, detail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(REPO_ROOT)
        self.assertTrue(ok, msg=detail)

        with tempfile.TemporaryDirectory(prefix="plugin_role_binding_") as td:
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

            # 4 core role mismatches accepted under shared policy-pair / tool-union check,
            # plus name-spoof, extra union tool, swapped toolsets, and preserved common guard
            cases: tuple[tuple[str, dict[Path, str], tuple[str, ...]], ...] = (
                (
                    "1_adr_steward_sandbox_policy",
                    {
                        steward_path: orig_steward.replace(
                            "commandExecutionPolicy: off", "commandExecutionPolicy: sandbox", 1
                        )
                    },
                    ("role 'adr-steward' requires commandExecutionPolicy='off', got 'sandbox'",),
                ),
                (
                    "2_sota_auditor_off_policy",
                    {
                        auditor_path: orig_auditor.replace(
                            "commandExecutionPolicy: sandbox", "commandExecutionPolicy: off", 1
                        )
                    },
                    ("role 'sota-auditor' requires commandExecutionPolicy='sandbox', got 'off'",),
                ),
                (
                    "3_adr_steward_granted_run_command",
                    {
                        steward_path: orig_steward.replace(
                            "  - send_message", "  - run_command\n  - send_message", 1
                        )
                    },
                    ("role 'adr-steward' tools=",),
                ),
                (
                    "4_sota_auditor_stripped_run_command",
                    {auditor_path: orig_auditor.replace("  - run_command\n", "", 1)},
                    ("role 'sota-auditor' tools=",),
                ),
                (
                    "5_swapped_toolsets_both_rejected",
                    {
                        steward_path: orig_steward.replace(
                            "  - send_message", "  - run_command\n  - send_message", 1
                        ),
                        auditor_path: orig_auditor.replace("  - run_command\n", "", 1),
                    },
                    ("role 'adr-steward' tools=", "role 'sota-auditor' tools="),
                ),
                (
                    "6_adr_steward_spoofed_frontmatter_name",
                    {
                        steward_path: orig_steward.replace(
                            "name: adr-steward", "name: sota-auditor", 1
                        )
                    },
                    ("name='sota-auditor' != role 'adr-steward'",),
                ),
                (
                    "7_adr_steward_extra_list_dir_from_union",
                    {
                        steward_path: orig_steward.replace(
                            "  - send_message", "  - list_dir\n  - send_message", 1
                        )
                    },
                    ("role 'adr-steward' tools=",),
                ),
                (
                    "8_common_guard_write_tool_preserved",
                    {
                        steward_path: orig_steward.replace(
                            "  - send_message", "  - write_file\n  - send_message", 1
                        )
                    },
                    (
                        "disallowed/write tools in verification subagent: ['write_file']",
                        "role 'adr-steward' tools=",
                    ),
                ),
            )

            for case_name, edits, expected_substrings in cases:
                with self.subTest(case=case_name):
                    try:
                        for target_path, mutated_text in edits.items():
                            self.assertNotEqual(
                                mutated_text,
                                orig_steward if target_path == steward_path else orig_auditor,
                            )
                            target_path.write_text(mutated_text, encoding="utf-8")
                        _gname, gok, gdetail = (
                            vm.check_agy_practice_plugin_and_zero_wrapper_contract(troot)
                        )
                        self.assertFalse(
                            gok, msg=f"{case_name} unexpectedly passed Gate [18]: {gdetail}"
                        )
                        for sub in expected_substrings:
                            self.assertIn(sub, gdetail, msg=f"{case_name}: {gdetail}")
                    finally:
                        steward_path.write_text(orig_steward, encoding="utf-8")
                        auditor_path.write_text(orig_auditor, encoding="utf-8")

            # Unbound extra subagent file and missing bound subagent file must both fail
            rogue_path = agents_dir / "rogue-reviewer.md"
            try:
                rogue_path.write_text(
                    orig_steward.replace("name: adr-steward", "name: rogue-reviewer", 1),
                    encoding="utf-8",
                )
                _gname, gok, gdetail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(troot)
                self.assertFalse(gok, msg=gdetail)
                self.assertIn("unexpected unbound subagent role 'rogue-reviewer'", gdetail)
            finally:
                rogue_path.unlink(missing_ok=True)

            try:
                auditor_path.unlink()
                _gname, gok, gdetail = vm.check_agy_practice_plugin_and_zero_wrapper_contract(troot)
                self.assertFalse(gok, msg=gdetail)
                self.assertIn("missing bound subagent role(s): ['sota-auditor']", gdetail)
            finally:
                auditor_path.write_text(orig_auditor, encoding="utf-8")

            # Restored copy passes cleanly again
            _gname, restored_ok, restored_detail = (
                vm.check_agy_practice_plugin_and_zero_wrapper_contract(troot)
            )
            self.assertTrue(restored_ok, msg=restored_detail)

    def test_skill_md_metadata_values_are_scalars_not_lists(self) -> None:
        skill_mds = (
            REPO_ROOT / ".agents" / "skills" / "sota-convergence-audit" / "SKILL.md",
            PLUGIN_ROOT / "skills" / "adr-madr4-review" / "SKILL.md",
            PLUGIN_ROOT / "skills" / "cross-session-handoff" / "SKILL.md",
            PLUGIN_ROOT / "skills" / "sota-practice-audit" / "SKILL.md",
            PLUGIN_ROOT / "skills" / "sota-research-convergence" / "SKILL.md",
        )
        for skill_md in skill_mds:
            lines = skill_md.read_text(encoding="utf-8").splitlines()
            self.assertEqual(lines[0].strip(), "---", msg=str(skill_md))
            end_idx = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
            in_meta = False
            meta_indent = 0
            meta_keys = 0
            for raw in lines[1:end_idx]:
                if not raw.strip() or raw.lstrip().startswith("#"):
                    continue
                indent = len(raw) - len(raw.lstrip(" "))
                stripped = raw.strip()
                if indent == 0:
                    in_meta = stripped == "metadata:"
                    meta_indent = 0
                    continue
                if not in_meta:
                    continue
                if meta_indent == 0:
                    meta_indent = indent
                self.assertFalse(
                    stripped.startswith("- "),
                    msg=f"{skill_md}: block-list item forbidden inside metadata: {raw!r}",
                )
                self.assertIn(":", stripped, msg=f"{skill_md}: invalid metadata line {raw!r}")
                _k, v = stripped.split(":", 1)
                val = v.strip()
                self.assertTrue(val, msg=f"{skill_md}: empty/nested metadata value {raw!r}")
                self.assertFalse(
                    val.startswith("[") and val.endswith("]"),
                    msg=f"{skill_md}: inline YAML list forbidden in metadata: {raw!r}",
                )
                meta_keys += 1
            self.assertGreaterEqual(meta_keys, 2, msg=f"{skill_md}: expected metadata scalar keys")

    def test_skills_and_evals_use_strict_zizmor_and_gitleaks_dir(self) -> None:
        skill_dirs = (
            REPO_ROOT / ".agents" / "skills" / "sota-convergence-audit",
            PLUGIN_ROOT / "skills" / "adr-madr4-review",
            PLUGIN_ROOT / "skills" / "cross-session-handoff",
            PLUGIN_ROOT / "skills" / "sota-practice-audit",
            PLUGIN_ROOT / "skills" / "sota-research-convergence",
        )
        bare_zizmor_re = re.compile(r"\bzizmor\s+--offline\b")
        for skill_dir in skill_dirs:
            for rel in ("SKILL.md", "evals/evals.json"):
                target = skill_dir / rel
                text = target.read_text(encoding="utf-8")
                self.assertNotIn(
                    "gitleaks detect --no-git",
                    text,
                    msg=f"{target}: must use 'gitleaks dir --redact .'",
                )
                self.assertIsNone(
                    bare_zizmor_re.search(text),
                    msg=f"{target}: must use 'zizmor --strict-collection --offline .github/workflows/'",
                )

    def test_sota_research_convergence_skill_fix_f1_and_guardrails_parity(self) -> None:
        skill_md = PLUGIN_ROOT / "skills" / "sota-research-convergence" / "SKILL.md"
        raw = skill_md.read_bytes()
        self.assertNotIn(b"\r", raw, msg="sota-research-convergence/SKILL.md must be LF-only")
        self.assertLessEqual(len(raw), 24_000, msg="SKILL.md must stay <= 24,000 bytes")
        text = raw.decode("utf-8")
        for tok in (
            "P1 Fix F1",
            ">= 3",
            "OSI",
            "UPSTREAM.md",
            "upstream-map.toml",
            "ADR-0013",
            "locally_verified",
            "upstream_reported",
            "unverified/unknown",
            "Delete-to-Add",
        ):
            self.assertIn(tok, text, msg=f"sota-research-convergence/SKILL.md missing {tok!r}")

        readme = (PLUGIN_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("/sota-research-convergence", readme)
        self.assertIn("4 Orthogonal Grade-A Skills", readme)

        guardrails = (PLUGIN_ROOT / "rules" / "sota-harness-guardrails.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("sota-research-convergence", guardrails)
        self.assertIn("P1 Fix F1", guardrails)

        # P1-1: Extract the fenced bash snippet verbatim from SKILL.md and execute it via bash.
        bash_blocks = re.findall(r"```bash\n(.*?)\n\s*```", text, flags=re.DOTALL)
        self.assertGreaterEqual(len(bash_blocks), 1, msg="SKILL.md missing executable bash block")
        snippet = textwrap.dedent(bash_blocks[0])
        self.assertIn("upstream-map.toml", snippet)
        env = dict(os.environ)
        env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
        proc = subprocess.run(
            ["bash", "-c", snippet],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
        self.assertEqual(
            proc.returncode,
            0,
            msg=f"sota-research-convergence/SKILL.md bash block failed:\n{proc.stdout}\n{proc.stderr}",
        )
        self.assertIn("GOVERNED_ADAPTERS: 9", proc.stdout)
        self.assertIn("scripts/verify_manifest.py", proc.stdout)


if __name__ == "__main__":
    unittest.main()
