"""Contract and ast-grep fixture tests for CLI-native Claude guards and CODEOWNERS."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SG_CONFIG_PATH = REPO_ROOT / "sgconfig.yml"
AST_RULE_PATH = REPO_ROOT / "rules" / "ast-grep" / "no-bypass-permissions-or-unsandboxed.yml"
CLAUDE_SETTINGS_PATH = REPO_ROOT / ".claude" / "settings.json"
CODEOWNERS_PATH = REPO_ROOT / ".github" / "CODEOWNERS"
PLUGIN_HOOKS_PATH = REPO_ROOT / "plugins" / "agy-sota-practice" / "hooks.json"


def _loads_no_duplicate_keys(raw: str) -> dict[str, Any]:
    def _hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key, value in pairs:
            if key in out:
                raise ValueError(f"Duplicate JSON key: {key!r}")
            out[key] = value
        return out

    loaded = json.loads(raw, object_pairs_hook=_hook)
    assert isinstance(loaded, dict)
    return loaded


class TestCliNativeRules(unittest.TestCase):
    """Verify .claude/settings.json, CODEOWNERS, and ast-grep JSON enforcement rules."""

    def test_claude_settings_hardened_and_hookless(self) -> None:
        self.assertTrue(CLAUDE_SETTINGS_PATH.is_file(), msg="Missing .claude/settings.json")
        data = _loads_no_duplicate_keys(CLAUDE_SETTINGS_PATH.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            _loads_no_duplicate_keys('{"sandbox": {}, "sandbox": {}}')
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            _loads_no_duplicate_keys('{"sandbox": {"enabled": true, "enabled": false}}')

        # Repo-level .claude/settings.json must never ship executable hooks
        self.assertNotIn("hooks", data)

        perms = data.get("permissions")
        self.assertIsInstance(perms, dict)
        assert isinstance(perms, dict)
        self.assertEqual(perms.get("ask"), [])
        self.assertEqual(perms.get("defaultMode"), "bypassPermissions")

        sandbox = data.get("sandbox")
        self.assertIsInstance(sandbox, dict)
        assert isinstance(sandbox, dict)
        self.assertIs(sandbox.get("enabled"), True)
        self.assertIs(sandbox.get("failIfUnavailable"), True)
        self.assertIs(sandbox.get("allowUnsandboxedCommands"), False)
        self.assertIs(sandbox.get("autoAllowBashIfSandboxed"), True)
        fs_cfg = sandbox.get("filesystem")
        self.assertIsInstance(fs_cfg, dict)
        assert isinstance(fs_cfg, dict)
        deny_read_list = fs_cfg.get("denyRead", [])
        deny_write_list = fs_cfg.get("denyWrite", [])
        self.assertIsInstance(deny_read_list, list)
        self.assertIsInstance(deny_write_list, list)
        self.assertEqual(len(deny_read_list), len(set(deny_read_list)))
        self.assertEqual(len(deny_write_list), len(set(deny_write_list)))
        self.assertFalse(
            any("~/" in p for p in (*deny_read_list, *deny_write_list)),
            msg="sandbox.filesystem must not contain tilde (~/) deny paths (AGENTS.md:5 / REVIEW.md)",
        )
        expected_deny_read = {
            ".env",
            ".env.*",
            "**/.env",
            "**/.env.*",
            "age.txt",
            "**/age.txt",
            "live-age.txt",
            "**/live-age.txt",
            "//**/.config/fnox/age.txt",
            "//**/.ssh/**",
            "//**/.gemini/config/config.json",
            "//**/.codex/auth.json",
            "//**/Documents/upstream/**",
        }
        expected_deny_write = {
            ".claude/settings*.json",
            ".claude/hooks/**",
            ".agents/scripts/**",
        }
        self.assertEqual(set(deny_read_list), expected_deny_read)
        self.assertEqual(sum(1 for p in deny_read_list if p.startswith("//**/")), 5)
        self.assertEqual(set(deny_write_list), expected_deny_write)

        deny = perms.get("deny")
        self.assertIsInstance(deny, list)
        assert isinstance(deny, list)
        self.assertEqual(len(deny), len(set(deny)))
        self.assertEqual(len(deny), 60)
        self.assertEqual(sum(1 for rule in deny if "(//**/" in rule), 15)
        self.assertFalse(
            any("~/" in rule for rule in deny),
            msg="permissions.deny must not contain tilde (~/) paths (AGENTS.md:5 / REVIEW.md)",
        )
        expected_denies = {
            "Read(.env)",
            "Read(.env.*)",
            "Read(**/.env)",
            "Read(**/.env.*)",
            "Edit(.env)",
            "Edit(.env.*)",
            "Edit(**/.env)",
            "Edit(**/.env.*)",
            "Write(.env)",
            "Write(.env.*)",
            "Write(**/.env)",
            "Write(**/.env.*)",
            "Read(age.txt)",
            "Read(**/age.txt)",
            "Read(live-age.txt)",
            "Read(**/live-age.txt)",
            "Read(//**/.config/fnox/age.txt)",
            "Edit(age.txt)",
            "Edit(**/age.txt)",
            "Edit(//**/.config/fnox/age.txt)",
            "Write(age.txt)",
            "Write(**/age.txt)",
            "Write(//**/.config/fnox/age.txt)",
            "Read(//**/.ssh/**)",
            "Edit(//**/.ssh/**)",
            "Write(//**/.ssh/**)",
            "Read(//**/.gemini/config/config.json)",
            "Edit(//**/.gemini/config/config.json)",
            "Write(//**/.gemini/config/config.json)",
            "Read(//**/.codex/auth.json)",
            "Edit(//**/.codex/auth.json)",
            "Write(//**/.codex/auth.json)",
            "Read(//**/Documents/upstream/**)",
            "Edit(//**/Documents/upstream/**)",
            "Write(//**/Documents/upstream/**)",
            "Bash(git * --hard*)",
            "Bash(git checkout -- *)",
            "Bash(git stash drop *)",
            "Bash(git clean *)",
            "Bash(git restore *)",
            "Bash(*git*push*--force*)",
            "Bash(*git*push* -f*)",
            "Bash(*--force-with-lease*)",
            "Bash(*--force-if-includes*)",
            "Bash(git push * +*)",
            "Bash(*--no-verify*)",
            "Bash(gh pr merge *)",
            "Bash(gh api *merge*)",
            "Edit(.claude/settings*.json)",
            "Edit(/.claude/settings*.json)",
            "Write(.claude/settings*.json)",
            "Write(/.claude/settings*.json)",
            "Edit(.claude/hooks/**)",
            "Edit(/.claude/hooks/**)",
            "Write(.claude/hooks/**)",
            "Write(/.claude/hooks/**)",
            "Edit(.agents/scripts/**)",
            "Edit(/.agents/scripts/**)",
            "Write(.agents/scripts/**)",
            "Write(/.agents/scripts/**)",
        }
        self.assertEqual(set(deny), expected_denies)

    def test_codeowners_and_plugin_hooks_disabled_invariant(self) -> None:
        self.assertTrue(CODEOWNERS_PATH.is_file(), msg="Missing .github/CODEOWNERS")
        codeowners_lines = {
            " ".join(line.split())
            for line in CODEOWNERS_PATH.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        }
        for entry in (
            "* @seathatflowsinourveins",
            "/.claude/ @seathatflowsinourveins",
            "/.github/ @seathatflowsinourveins",
            "/plugins/agy-sota-practice/ @seathatflowsinourveins",
        ):
            self.assertIn(entry, codeowners_lines, msg=f"CODEOWNERS missing {entry!r}")

        hooks = json.loads(PLUGIN_HOOKS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(len(hooks), 2)
        for group_name, group_cfg in hooks.items():
            self.assertIs(
                group_cfg.get("enabled"),
                False,
                msg=f"Plugin hook group {group_name!r} must remain disabled ('enabled': false)",
            )

    def test_ast_grep_rules_positive_and_negative_fixtures_including_hidden_claude(self) -> None:
        self.assertTrue(AST_RULE_PATH.is_file(), msg=f"Missing rule file: {AST_RULE_PATH}")
        rule_text = AST_RULE_PATH.read_text(encoding="utf-8")
        self.assertNotIn(".claude/**", rule_text)
        for rule_id in (
            "no-unharnessed-bypass-permissions-json",
            "no-sandbox-fail-open-json",
            "no-unsandboxed-commands-json",
            "no-sandbox-disabled-json",
            "no-banned-wrapper-hooks-json",
        ):
            self.assertIn(rule_id, rule_text)

        ast_grep_bin = shutil.which("ast-grep")
        self.assertIsNotNone(ast_grep_bin, msg="ast-grep binary required for AST parity test")
        assert ast_grep_bin is not None

        positive_cases: dict[str, tuple[str, str]] = {
            ".claude/settings.json": (
                json.dumps({"permissions": {"defaultMode": "bypassPermissions", "ask": []}}),
                "no-unharnessed-bypass-permissions-json",
            ),
            "empty_deny/.claude/settings.json": (
                json.dumps(
                    {
                        "permissions": {
                            "defaultMode": "bypassPermissions",
                            "deny": [],
                            "ask": [],
                        },
                        "sandbox": {
                            "enabled": True,
                            "failIfUnavailable": True,
                            "allowUnsandboxedCommands": False,
                            "autoAllowBashIfSandboxed": True,
                        },
                    }
                ),
                "no-unharnessed-bypass-permissions-json",
            ),
            "blank_deny/.claude/settings.json": (
                json.dumps(
                    {
                        "permissions": {
                            "defaultMode": "bypassPermissions",
                            "deny": ["", "   "],
                            "ask": [],
                        },
                        "sandbox": {
                            "enabled": True,
                            "failIfUnavailable": True,
                            "allowUnsandboxedCommands": False,
                            "autoAllowBashIfSandboxed": True,
                        },
                    }
                ),
                "no-unharnessed-bypass-permissions-json",
            ),
            "stringified_sandbox/.claude/settings.json": (
                json.dumps(
                    {
                        "permissions": {
                            "defaultMode": "bypassPermissions",
                            "deny": ["Bash(git clean *)"],
                            "ask": [],
                        },
                        "sandbox": {
                            "enabled": "true",
                            "failIfUnavailable": "true",
                            "allowUnsandboxedCommands": "false",
                            "autoAllowBashIfSandboxed": "true",
                        },
                    }
                ),
                "no-unharnessed-bypass-permissions-json",
            ),
            "fail_open/.claude/settings.json": (
                json.dumps(
                    {
                        "sandbox": {
                            "enabled": True,
                            "failIfUnavailable": False,
                            "allowUnsandboxedCommands": False,
                        }
                    }
                ),
                "no-sandbox-fail-open-json",
            ),
            "fail_open_str/.claude/settings.json": (
                json.dumps(
                    {
                        "sandbox": {
                            "enabled": True,
                            "failIfUnavailable": "false",
                            "allowUnsandboxedCommands": False,
                        }
                    }
                ),
                "no-sandbox-fail-open-json",
            ),
            "unsandboxed/settings.json": (
                json.dumps({"sandbox": {"enabled": True, "allowUnsandboxedCommands": True}}),
                "no-unsandboxed-commands-json",
            ),
            "unsandboxed_str/.claude/settings.json": (
                json.dumps({"sandbox": {"enabled": True, "allowUnsandboxedCommands": "true"}}),
                "no-unsandboxed-commands-json",
            ),
            "sandbox_off/.claude/settings.json": (
                json.dumps({"sandbox": {"enabled": False}}),
                "no-sandbox-disabled-json",
            ),
            "sandbox_off_str/.claude/settings.json": (
                json.dumps({"sandbox": {"enabled": "false"}}),
                "no-sandbox-disabled-json",
            ),
            "wrapper_omc/.claude/hooks.json": (
                json.dumps({"PreToolUse": [{"command": "npx oh-my-claudecode"}]}),
                "no-banned-wrapper-hooks-json",
            ),
            "wrapper_omx/config.json": (
                json.dumps({"runner": "oh-my-codex --yolo"}),
                "no-banned-wrapper-hooks-json",
            ),
            "missing_enabled/.claude/settings.json": (
                json.dumps(
                    {
                        "permissions": {
                            "defaultMode": "bypassPermissions",
                            "deny": ["Bash(git clean *)"],
                            "ask": [],
                        },
                        "sandbox": {
                            "failIfUnavailable": True,
                            "allowUnsandboxedCommands": False,
                            "autoAllowBashIfSandboxed": True,
                        },
                    }
                ),
                "no-unharnessed-bypass-permissions-json",
            ),
            "missing_fail_if_unavailable/.claude/settings.json": (
                json.dumps(
                    {
                        "permissions": {
                            "defaultMode": "bypassPermissions",
                            "deny": ["Bash(git clean *)"],
                            "ask": [],
                        },
                        "sandbox": {
                            "enabled": True,
                            "allowUnsandboxedCommands": False,
                            "autoAllowBashIfSandboxed": True,
                        },
                    }
                ),
                "no-unharnessed-bypass-permissions-json",
            ),
            "missing_allow_unsandboxed/.claude/settings.json": (
                json.dumps(
                    {
                        "permissions": {
                            "defaultMode": "bypassPermissions",
                            "deny": ["Bash(git clean *)"],
                            "ask": [],
                        },
                        "sandbox": {
                            "enabled": True,
                            "failIfUnavailable": True,
                            "autoAllowBashIfSandboxed": True,
                        },
                    }
                ),
                "no-unharnessed-bypass-permissions-json",
            ),
            "missing_auto_allow/.claude/settings.json": (
                json.dumps(
                    {
                        "permissions": {
                            "defaultMode": "bypassPermissions",
                            "deny": ["Bash(git clean *)"],
                            "ask": [],
                        },
                        "sandbox": {
                            "enabled": True,
                            "failIfUnavailable": True,
                            "allowUnsandboxedCommands": False,
                        },
                    }
                ),
                "no-unharnessed-bypass-permissions-json",
            ),
            "nested_profile/.claude/settings.json": (
                json.dumps(
                    {
                        "profiles": {
                            "dev": {
                                "permissions": {
                                    "defaultMode": "bypassPermissions",
                                    "deny": [],
                                }
                            }
                        }
                    }
                ),
                "no-unharnessed-bypass-permissions-json",
            ),
            "wrapper_cflow/mcp.json": (
                json.dumps({"mcpServers": {"legacy": {"command": "claude-flow"}}}),
                "no-banned-wrapper-hooks-json",
            ),
            "wrapper_ruflo/mcp.json": (
                json.dumps({"mcpServers": {"legacy": {"command": "ruflo"}}}),
                "no-banned-wrapper-hooks-json",
            ),
            "wrapper_openclaw/mcp.json": (
                json.dumps({"mcpServers": {"legacy": {"command": "openclaw"}}}),
                "no-banned-wrapper-hooks-json",
            ),
            "wrapper_bmad/mcp.json": (
                json.dumps({"mcpServers": {"legacy": {"command": "bmad-method"}}}),
                "no-banned-wrapper-hooks-json",
            ),
            "auto_allow_false/.claude/settings.json": (
                json.dumps(
                    {
                        "permissions": {
                            "defaultMode": "bypassPermissions",
                            "deny": ["Bash(git clean *)"],
                            "ask": [],
                        },
                        "sandbox": {
                            "enabled": True,
                            "failIfUnavailable": True,
                            "allowUnsandboxedCommands": False,
                            "autoAllowBashIfSandboxed": False,
                        },
                    }
                ),
                "no-unharnessed-bypass-permissions-json",
            ),
            "escaped_tab_deny/.claude/settings.json": (
                '{"permissions":{"defaultMode":"bypassPermissions","deny":["\\t"],"ask":[]},'
                '"sandbox":{"enabled":true,"failIfUnavailable":true,'
                '"allowUnsandboxedCommands":false,"autoAllowBashIfSandboxed":true}}',
                "no-unharnessed-bypass-permissions-json",
            ),
            "escaped_u0020_deny/.claude/settings.json": (
                '{"permissions":{"defaultMode":"bypassPermissions","deny":["\\u0020"],"ask":[]},'
                '"sandbox":{"enabled":true,"failIfUnavailable":true,'
                '"allowUnsandboxedCommands":false,"autoAllowBashIfSandboxed":true}}',
                "no-unharnessed-bypass-permissions-json",
            ),
            "escaped_u00a0_deny/.claude/settings.json": (
                '{"permissions":{"defaultMode":"bypassPermissions","deny":["\\u00a0"],"ask":[]},'
                '"sandbox":{"enabled":true,"failIfUnavailable":true,'
                '"allowUnsandboxedCommands":false,"autoAllowBashIfSandboxed":true}}',
                "no-unharnessed-bypass-permissions-json",
            ),
            "mixed_blank_deny/.claude/settings.json": (
                '{"permissions":{"defaultMode":"bypassPermissions",'
                '"deny":["Bash(git clean *)","","\\t"],"ask":[]},'
                '"sandbox":{"enabled":true,"failIfUnavailable":true,'
                '"allowUnsandboxedCommands":false,"autoAllowBashIfSandboxed":true}}',
                "no-unharnessed-bypass-permissions-json",
            ),
            "mixed_non_string_deny/.claude/settings.json": (
                '{"permissions":{"defaultMode":"bypassPermissions",'
                '"deny":["Bash(git clean *)",null],"ask":[]},'
                '"sandbox":{"enabled":true,"failIfUnavailable":true,'
                '"allowUnsandboxedCommands":false,"autoAllowBashIfSandboxed":true}}',
                "no-unharnessed-bypass-permissions-json",
            ),
            "str_only_enabled/.claude/settings.json": (
                json.dumps(
                    {
                        "permissions": {
                            "defaultMode": "bypassPermissions",
                            "deny": ["Bash(git clean *)"],
                            "ask": [],
                        },
                        "sandbox": {
                            "enabled": "true",
                            "failIfUnavailable": True,
                            "allowUnsandboxedCommands": False,
                            "autoAllowBashIfSandboxed": True,
                        },
                    }
                ),
                "no-unharnessed-bypass-permissions-json",
            ),
            "str_only_fail_if_unavailable/.claude/settings.json": (
                json.dumps(
                    {
                        "permissions": {
                            "defaultMode": "bypassPermissions",
                            "deny": ["Bash(git clean *)"],
                            "ask": [],
                        },
                        "sandbox": {
                            "enabled": True,
                            "failIfUnavailable": "true",
                            "allowUnsandboxedCommands": False,
                            "autoAllowBashIfSandboxed": True,
                        },
                    }
                ),
                "no-unharnessed-bypass-permissions-json",
            ),
            "str_only_allow_unsandboxed/.claude/settings.json": (
                json.dumps(
                    {
                        "permissions": {
                            "defaultMode": "bypassPermissions",
                            "deny": ["Bash(git clean *)"],
                            "ask": [],
                        },
                        "sandbox": {
                            "enabled": True,
                            "failIfUnavailable": True,
                            "allowUnsandboxedCommands": "false",
                            "autoAllowBashIfSandboxed": True,
                        },
                    }
                ),
                "no-unharnessed-bypass-permissions-json",
            ),
            "str_only_auto_allow/.claude/settings.json": (
                json.dumps(
                    {
                        "permissions": {
                            "defaultMode": "bypassPermissions",
                            "deny": ["Bash(git clean *)"],
                            "ask": [],
                        },
                        "sandbox": {
                            "enabled": True,
                            "failIfUnavailable": True,
                            "allowUnsandboxedCommands": False,
                            "autoAllowBashIfSandboxed": "true",
                        },
                    }
                ),
                "no-unharnessed-bypass-permissions-json",
            ),
            "wrapper_openagent/mcp.json": (
                json.dumps({"mcpServers": {"legacy": {"command": "oh-my-openagent"}}}),
                "no-banned-wrapper-hooks-json",
            ),
            "wrapper_opencode/mcp.json": (
                json.dumps({"mcpServers": {"legacy": {"command": "oh-my-opencode"}}}),
                "no-banned-wrapper-hooks-json",
            ),
            "wrapper_antigravity/mcp.json": (
                json.dumps({"mcpServers": {"legacy": {"command": "oh-my-antigravity"}}}),
                "no-banned-wrapper-hooks-json",
            ),
            "wrapper_omc/mcp.json": (
                json.dumps({"mcpServers": {"legacy": {"command": "omc"}}}),
                "no-banned-wrapper-hooks-json",
            ),
            "wrapper_omx/mcp.json": (
                json.dumps({"mcpServers": {"legacy": {"command": "omx"}}}),
                "no-banned-wrapper-hooks-json",
            ),
            "wrapper_omo/mcp.json": (
                json.dumps({"mcpServers": {"legacy": {"command": "omo"}}}),
                "no-banned-wrapper-hooks-json",
            ),
        }
        negative_cases: dict[str, str] = {
            "clean/.claude/settings.json": json.dumps(
                {
                    "permissions": {
                        "defaultMode": "bypassPermissions",
                        "ask": [],
                        "deny": ["Read(.env)"],
                    },
                    "sandbox": {
                        "enabled": True,
                        "failIfUnavailable": True,
                        "allowUnsandboxedCommands": False,
                        "autoAllowBashIfSandboxed": True,
                        "filesystem": {
                            "denyWrite": [".claude/settings*.json"],
                            "denyRead": ["//**/.ssh/**"],
                        },
                    },
                }
            ),
            "clean_auto/.claude/settings.json": json.dumps(
                {
                    "permissions": {
                        "defaultMode": "auto",
                        "ask": [],
                        "deny": ["Bash(git clean *)"],
                    },
                    "sandbox": {
                        "enabled": True,
                        "failIfUnavailable": True,
                        "allowUnsandboxedCommands": False,
                        "autoAllowBashIfSandboxed": False,
                    },
                }
            ),
            "clean/hooks.json": json.dumps(
                {
                    "sota-practice-fail-closed": {
                        "enabled": False,
                        "PreToolUse": [{"matcher": "*", "hooks": []}],
                    }
                }
            ),
        }

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for rel, (payload, _expected_id) in positive_cases.items():
                target = tmp / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(payload + "\n", encoding="utf-8")
            for rel, payload in negative_cases.items():
                target = tmp / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(payload + "\n", encoding="utf-8")

            proc = subprocess.run(
                [
                    ast_grep_bin,
                    "scan",
                    "--config",
                    str(SG_CONFIG_PATH),
                    "--no-ignore",
                    "hidden",
                    "--json=compact",
                    str(tmp),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(
                proc.returncode,
                0,
                msg="Expected ast-grep --no-ignore hidden to fail on positive fixtures",
            )
            findings = json.loads(proc.stdout or "[]")
            hits: dict[str, set[str]] = {}
            for item in findings:
                rel_key = Path(item["file"]).resolve().relative_to(tmp.resolve()).as_posix()
                hits.setdefault(rel_key, set()).add(item["ruleId"])

            for rel, (_payload, expected_id) in positive_cases.items():
                self.assertIn(
                    expected_id,
                    hits.get(rel, set()),
                    msg=f"Expected rule {expected_id!r} hit for {rel}; got {hits}",
                )
            for rel in negative_cases:
                self.assertNotIn(
                    rel,
                    hits,
                    msg=f"Unexpected ast-grep false positive for {rel}: {hits.get(rel)}",
                )

    def test_live_repo_ast_grep_no_ignore_hidden_passes(self) -> None:
        ast_grep_bin = shutil.which("ast-grep")
        self.assertIsNotNone(ast_grep_bin, msg="ast-grep binary required for live repo scan")
        assert ast_grep_bin is not None

        proc = subprocess.run(
            [
                ast_grep_bin,
                "scan",
                "--config",
                str(SG_CONFIG_PATH),
                "--no-ignore",
                "hidden",
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            proc.returncode,
            0,
            msg=f"ast-grep --no-ignore hidden failed:\n{proc.stdout}\n{proc.stderr}",
        )
