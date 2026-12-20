"""Contract and ast-grep fixture tests for CLI-native Claude guards and CODEOWNERS."""

from __future__ import annotations

import json
import posixpath
import re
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
_GLOB_META_CHARS = frozenset("*?[]")
_REQUIRED_CODEOWNER = "@seathatflowsinourveins"
_PROTECTED_CODEOWNER_PATHS = (
    "/.claude/settings.json",
    "/.claude/hooks/x",
    "/.github/CODEOWNERS",
    "/plugins/agy-sota-practice/plugin.json",
    "README.md",
)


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


def _glob_to_regex(pattern: str) -> str:
    """Translate a POSIX path glob (*, **, ?) into an anchored regex body."""
    out: list[str] = []
    idx, n = 0, len(pattern)
    while idx < n:
        ch = pattern[idx]
        if ch == "*":
            if idx + 1 < n and pattern[idx + 1] == "*":
                if idx + 2 < n and pattern[idx + 2] == "/":
                    out.append("(?:.*/)?")
                    idx += 3
                else:
                    out.append(".*")
                    idx += 2
            else:
                out.append("[^/]*")
                idx += 1
        elif ch == "?":
            out.append("[^/]")
            idx += 1
        else:
            out.append(re.escape(ch))
            idx += 1
    return "".join(out)


def _resolve_sandbox_path(entry: str, project_root: str) -> str:
    """Resolve a Claude Code sandbox.filesystem path against project_root."""
    if entry.startswith("//"):
        return "/" + entry.lstrip("/")
    if entry.startswith("/"):
        return entry
    rel = entry[2:] if entry.startswith("./") else entry
    return posixpath.normpath(f"{project_root.rstrip('/')}/{rel}")


def _validate_linux_wsl2_sandbox_path(entry: str, *, mode: str, project_root: str) -> str | None:
    """Return error reason if entry violates Linux/WSL2 sandbox.filesystem or repo rules."""
    if not entry or entry.strip() != entry:
        return f"blank or padded sandbox path: {entry!r}"
    if "~/" in entry or entry == "~":
        return f"tilde (~/) deny path forbidden by AGENTS.md:5 / REVIEW.md:29: {entry!r}"
    if entry.startswith("//**/"):
        return f"first-component absolute wildcard unsupported on Linux/WSL2: {entry!r}"

    resolved = _resolve_sandbox_path(entry, project_root)
    if not resolved.startswith("/"):
        return f"failed to resolve to absolute POSIX path: {entry!r} -> {resolved!r}"

    stripped = resolved[:-3] if resolved.endswith("/**") else resolved
    if mode == "denyWrite":
        if any(ch in _GLOB_META_CHARS for ch in stripped):
            return (
                f"denyWrite wildcard other than trailing /** unsupported on Linux/WSL2: {entry!r}"
            )
        return None

    if mode == "denyRead":
        parts = [seg for seg in stripped.split("/") if seg]
        if not parts:
            return f"denyRead resolves to filesystem root: {entry!r}"
        if any(ch in _GLOB_META_CHARS for ch in parts[0]):
            return (
                f"denyRead first directory component {parts[0]!r} contains wildcard "
                f"(unsupported on Linux/WSL2): {entry!r}"
            )
        return None

    raise ValueError(f"Unsupported sandbox mode: {mode!r}")


def _sandbox_entry_matches(entry: str, target_path: str, *, mode: str, project_root: str) -> bool:
    """Evaluate whether a validated Linux/WSL2 sandbox.filesystem entry covers target_path."""
    if _validate_linux_wsl2_sandbox_path(entry, mode=mode, project_root=project_root) is not None:
        return False
    resolved = _resolve_sandbox_path(entry, project_root)
    target = posixpath.normpath(target_path)
    base = resolved[:-3] if resolved.endswith("/**") else resolved
    if any(ch in _GLOB_META_CHARS for ch in base):
        pat = f"^{_glob_to_regex(base)}(?:/.*)?$"
        return re.match(pat, target) is not None
    return target == base or target.startswith(base.rstrip("/") + "/")


def _parse_codeowners_rules(text: str) -> list[tuple[str, list[str]]]:
    """Parse non-comment CODEOWNERS rules in exact file order (preserving ownerless rules)."""
    rules: list[tuple[str, list[str]]] = []
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        line_buf: list[str] = []
        idx = 0
        while idx < len(stripped):
            if stripped[idx] == "\\" and idx + 1 < len(stripped):
                line_buf.append(stripped[idx : idx + 2])
                idx += 2
                continue
            if stripped[idx] == "#":
                break
            line_buf.append(stripped[idx])
            idx += 1
        tokens = "".join(line_buf).split()
        if tokens:
            rules.append((tokens[0], tokens[1:]))
    return rules


def _codeowners_pattern_matches(pattern: str, rel_path: str) -> bool:
    """Match a GitHub CODEOWNERS pattern against a repo-relative path."""
    norm_path = rel_path.lstrip("/")
    if pattern == "*":
        return True
    dir_only = pattern.endswith("/")
    core = pattern.rstrip("/")
    anchored = core.startswith("/") or "/" in core
    core = core.lstrip("/")
    body = _glob_to_regex(core)
    if dir_only:
        regex = f"^{body}/.*$" if anchored else f"^(?:.*/)?{body}/.*$"
    elif anchored:
        regex = f"^{body}(?:/.*)?$"
    else:
        regex = f"^(?:.*/)?{body}(?:/.*)?$"
    return re.match(regex, norm_path) is not None


def _effective_codeowners(codeowners_text: str, rel_path: str) -> list[str]:
    """Return effective CODEOWNERS list using GitHub's last-matching-rule-wins order."""
    owners: list[str] = []
    for pattern, rule_owners in _parse_codeowners_rules(codeowners_text):
        if _codeowners_pattern_matches(pattern, rel_path):
            owners = list(rule_owners)
    return owners


def _verify_effective_codeowners(
    codeowners_text: str,
    protected_paths: tuple[str, ...] = _PROTECTED_CODEOWNER_PATHS,
    required_owner: str = _REQUIRED_CODEOWNER,
) -> dict[str, list[str]]:
    """Verify every protected path resolves to exact [required_owner] under ordered rules."""
    resolved: dict[str, list[str]] = {}
    for rel_path in protected_paths:
        owners = _effective_codeowners(codeowners_text, rel_path)
        if owners != [required_owner]:
            raise AssertionError(
                f"CODEOWNERS effective owner mismatch for {rel_path!r}: "
                f"got {owners!r}, expected {[required_owner]!r}"
            )
        resolved[rel_path] = owners
    return resolved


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
        self.assertNotIn(
            "defaultMode",
            perms,
            msg=(
                "Project .claude/settings.json must not depend on project-ignored "
                "defaultMode (bypassPermissions/auto ignored since Claude Code 2.1.257)"
            ),
        )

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
            msg="sandbox.filesystem must not contain tilde (~/) deny paths (AGENTS.md:5 / REVIEW.md:29)",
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
            "/Users/*/.config/fnox/age.txt",
            "/home/*/.config/fnox/age.txt",
            "/root/.config/fnox/age.txt",
            "/mnt/c/Users/*/.config/fnox/age.txt",
            "/Users/*/.ssh/**",
            "/home/*/.ssh/**",
            "/root/.ssh/**",
            "/mnt/c/Users/*/.ssh/**",
            "/Users/*/.gemini/config/config.json",
            "/home/*/.gemini/config/config.json",
            "/root/.gemini/config/config.json",
            "/mnt/c/Users/*/.gemini/config/config.json",
            "/Users/*/.codex/auth.json",
            "/home/*/.codex/auth.json",
            "/root/.codex/auth.json",
            "/mnt/c/Users/*/.codex/auth.json",
            "/Users/*/Documents/upstream/**",
            "/home/*/Documents/upstream/**",
            "/root/Documents/upstream/**",
            "/mnt/c/Users/*/Documents/upstream/**",
        }
        expected_deny_write = {
            ".claude/settings.json",
            ".claude/settings.local.json",
            ".claude/hooks/**",
            ".agents/scripts/**",
        }
        self.assertEqual(set(deny_read_list), expected_deny_read)
        self.assertEqual(set(deny_write_list), expected_deny_write)

        # Enforce Linux/WSL2 + macOS sandbox.filesystem path syntax on every entry
        for project_root in ("/home/alice/repo", "/Users/alice/repo"):
            for entry in deny_read_list:
                self.assertIsNone(
                    _validate_linux_wsl2_sandbox_path(
                        entry, mode="denyRead", project_root=project_root
                    ),
                    msg=f"Invalid Linux/WSL2 denyRead entry {entry!r}",
                )
            for entry in deny_write_list:
                self.assertIsNone(
                    _validate_linux_wsl2_sandbox_path(
                        entry, mode="denyWrite", project_root=project_root
                    ),
                    msg=f"Invalid Linux/WSL2 denyWrite entry {entry!r}",
                )

        # Negative controls: unsupported Linux/WSL2 wildcards and tilde paths MUST be rejected
        for bad_read in ("//**/.ssh/**", "/**/*.pem", "/*/.ssh/**", "/opt*/keys/**", "~/.ssh/**"):
            self.assertIsNotNone(
                _validate_linux_wsl2_sandbox_path(
                    bad_read, mode="denyRead", project_root="/home/alice/repo"
                ),
                msg=f"Expected denyRead syntax validator to reject {bad_read!r}",
            )
        for bad_write in (
            ".claude/settings*.json",
            "./src/*",
            ".claude/hooks/*.py",
            "~/.claude/settings.json",
        ):
            self.assertIsNotNone(
                _validate_linux_wsl2_sandbox_path(
                    bad_write, mode="denyWrite", project_root="/home/alice/repo"
                ),
                msg=f"Expected denyWrite syntax validator to reject {bad_write!r}",
            )

        # Harmless OS-specific fixtures verifying Bash sandbox read/write coverage
        os_fixtures = (
            (
                "/home/alice/repo",
                (
                    "/home/alice/.config/fnox/age.txt",
                    "/home/alice/.ssh/id_test",
                    "/home/alice/.gemini/config/config.json",
                    "/home/alice/.codex/auth.json",
                    "/home/alice/Documents/upstream/ref.md",
                    "/root/.config/fnox/age.txt",
                    "/root/.ssh/id_test",
                    "/root/.gemini/config/config.json",
                    "/root/.codex/auth.json",
                    "/root/Documents/upstream/ref.md",
                    "/mnt/c/Users/alice/.config/fnox/age.txt",
                    "/mnt/c/Users/alice/.ssh/id_test",
                    "/mnt/c/Users/alice/.gemini/config/config.json",
                    "/mnt/c/Users/alice/.codex/auth.json",
                    "/mnt/c/Users/alice/Documents/upstream/ref.md",
                    "/home/alice/repo/.env",
                    "/home/alice/repo/.env.local",
                    "/home/alice/repo/sub/.env",
                    "/home/alice/repo/sub/.env.production",
                    "/home/alice/repo/age.txt",
                    "/home/alice/repo/sub/age.txt",
                    "/home/alice/repo/live-age.txt",
                    "/home/alice/repo/sub/live-age.txt",
                ),
                (
                    "/home/alice/repo/.claude/settings.json",
                    "/home/alice/repo/.claude/settings.local.json",
                    "/home/alice/repo/.claude/hooks/pre.py",
                    "/home/alice/repo/.agents/scripts/pre_tool_fail_closed.py",
                ),
                (
                    "/home/alice/repo/README.md",
                    "/home/alice/repo/src/app.py",
                    "/home/alice/work/notes.txt",
                ),
            ),
            (
                "/Users/alice/repo",
                (
                    "/Users/alice/.config/fnox/age.txt",
                    "/Users/alice/.ssh/id_test",
                    "/Users/alice/.gemini/config/config.json",
                    "/Users/alice/.codex/auth.json",
                    "/Users/alice/Documents/upstream/ref.md",
                    "/Users/alice/repo/.env",
                    "/Users/alice/repo/.env.local",
                    "/Users/alice/repo/sub/.env.production",
                    "/Users/alice/repo/age.txt",
                    "/Users/alice/repo/live-age.txt",
                ),
                (
                    "/Users/alice/repo/.claude/settings.json",
                    "/Users/alice/repo/.claude/settings.local.json",
                    "/Users/alice/repo/.claude/hooks/pre.py",
                    "/Users/alice/repo/.agents/scripts/pre_tool_fail_closed.py",
                ),
                (
                    "/Users/alice/repo/README.md",
                    "/Users/alice/repo/src/app.py",
                    "/Users/alice/work/notes.txt",
                ),
            ),
        )
        for project_root, blocked_reads, blocked_writes, allowed_paths in os_fixtures:
            for target in blocked_reads:
                self.assertTrue(
                    any(
                        _sandbox_entry_matches(
                            e, target, mode="denyRead", project_root=project_root
                        )
                        for e in deny_read_list
                    ),
                    msg=f"Expected denyRead to cover {target!r} (root={project_root!r})",
                )
            for target in blocked_writes:
                self.assertTrue(
                    any(
                        _sandbox_entry_matches(
                            e, target, mode="denyWrite", project_root=project_root
                        )
                        for e in deny_write_list
                    ),
                    msg=f"Expected denyWrite to cover {target!r} (root={project_root!r})",
                )
            for harmless in allowed_paths:
                self.assertFalse(
                    any(
                        _sandbox_entry_matches(
                            e, harmless, mode="denyRead", project_root=project_root
                        )
                        for e in deny_read_list
                    ),
                    msg=f"Unexpected denyRead match on harmless path {harmless!r}",
                )
                self.assertFalse(
                    any(
                        _sandbox_entry_matches(
                            e, harmless, mode="denyWrite", project_root=project_root
                        )
                        for e in deny_write_list
                    ),
                    msg=f"Unexpected denyWrite match on harmless path {harmless!r}",
                )

        deny = perms.get("deny")
        self.assertIsInstance(deny, list)
        assert isinstance(deny, list)
        self.assertEqual(len(deny), len(set(deny)))
        self.assertEqual(len(deny), 43)
        self.assertEqual(sum(1 for rule in deny if "(//**/" in rule), 10)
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
            "Read(age.txt)",
            "Read(**/age.txt)",
            "Read(live-age.txt)",
            "Read(**/live-age.txt)",
            "Read(//**/.config/fnox/age.txt)",
            "Edit(age.txt)",
            "Edit(**/age.txt)",
            "Edit(//**/.config/fnox/age.txt)",
            "Read(//**/.ssh/**)",
            "Edit(//**/.ssh/**)",
            "Read(//**/.gemini/config/config.json)",
            "Edit(//**/.gemini/config/config.json)",
            "Read(//**/.codex/auth.json)",
            "Edit(//**/.codex/auth.json)",
            "Read(//**/Documents/upstream/**)",
            "Edit(//**/Documents/upstream/**)",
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
            "Edit(.claude/hooks/**)",
            "Edit(/.claude/hooks/**)",
            "Edit(.agents/scripts/**)",
            "Edit(/.agents/scripts/**)",
        }
        self.assertEqual(set(deny), expected_denies)
        self.assertFalse(any(rule.startswith("Write(") for rule in deny))
        reads = {r[5:-1] for r in deny if r.startswith("Read(")}
        edits = {r[5:-1] for r in deny if r.startswith("Edit(")}
        self.assertEqual(reads - edits, {"live-age.txt", "**/live-age.txt"})
        self.assertEqual(len(reads & edits), 11)
        self.assertEqual(
            edits - reads,
            {
                prefix + path
                for prefix in ("", "/")
                for path in (".claude/settings*.json", ".claude/hooks/**", ".agents/scripts/**")
            },
        )

    def test_codeowners_and_plugin_hooks_disabled_invariant(self) -> None:
        self.assertTrue(CODEOWNERS_PATH.is_file(), msg="Missing .github/CODEOWNERS")
        codeowners_text = CODEOWNERS_PATH.read_text(encoding="utf-8")
        parsed_rules = _parse_codeowners_rules(codeowners_text)
        expected_ordered_rules = [
            ("*", [_REQUIRED_CODEOWNER]),
            ("/.claude/", [_REQUIRED_CODEOWNER]),
            ("/.github/", [_REQUIRED_CODEOWNER]),
            ("/plugins/agy-sota-practice/", [_REQUIRED_CODEOWNER]),
        ]
        self.assertEqual(parsed_rules, expected_ordered_rules)

        # Ordered effective-ownership verification (last-matching rule wins)
        _verify_effective_codeowners(codeowners_text)

        # Negative control 1: trailing ownerless override clears ownership and MUST FAIL
        ownerless_override = codeowners_text.rstrip() + "\n/.claude/settings.json\n"
        self.assertEqual(_effective_codeowners(ownerless_override, "/.claude/settings.json"), [])
        self.assertEqual(
            _effective_codeowners(ownerless_override, "/.claude/hooks/x"),
            [_REQUIRED_CODEOWNER],
        )
        with self.assertRaisesRegex(AssertionError, r"/.claude/settings\.json"):
            _verify_effective_codeowners(ownerless_override)

        # Negative control 2: trailing foreign owner override MUST FAIL
        reassigned_override = codeowners_text.rstrip() + "\n/.claude/settings.json @other-owner\n"
        self.assertEqual(
            _effective_codeowners(reassigned_override, "/.claude/settings.json"),
            ["@other-owner"],
        )
        with self.assertRaisesRegex(AssertionError, r"/.claude/settings\.json"):
            _verify_effective_codeowners(reassigned_override)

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
            "escaped_ufeff_deny/.claude/settings.json": (
                '{"permissions":{"defaultMode":"bypassPermissions","deny":["\\uFEFF"],"ask":[]},'
                '"sandbox":{"enabled":true,"failIfUnavailable":true,'
                '"allowUnsandboxedCommands":false,"autoAllowBashIfSandboxed":true}}',
                "no-unharnessed-bypass-permissions-json",
            ),
            "literal_ufeff_deny/.claude/settings.json": (
                '{"permissions":{"defaultMode":"bypassPermissions","deny":["\ufeff"],"ask":[]},'
                '"sandbox":{"enabled":true,"failIfUnavailable":true,'
                '"allowUnsandboxedCommands":false,"autoAllowBashIfSandboxed":true}}',
                "no-unharnessed-bypass-permissions-json",
            ),
            "escaped_u200b_deny/.claude/settings.json": (
                '{"permissions":{"defaultMode":"bypassPermissions","deny":["\\u200b"],"ask":[]},'
                '"sandbox":{"enabled":true,"failIfUnavailable":true,'
                '"allowUnsandboxedCommands":false,"autoAllowBashIfSandboxed":true}}',
                "no-unharnessed-bypass-permissions-json",
            ),
            "literal_u200b_deny/.claude/settings.json": (
                '{"permissions":{"defaultMode":"bypassPermissions","deny":["\u200b"],"ask":[]},'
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
                            "denyWrite": [
                                ".claude/settings.json",
                                ".claude/settings.local.json",
                            ],
                            "denyRead": [
                                "/Users/*/.ssh/**",
                                "/home/*/.ssh/**",
                            ],
                        },
                    },
                }
            ),
            "clean_project_settings/.claude/settings.json": json.dumps(
                {
                    "permissions": {
                        "ask": [],
                        "deny": ["Read(.env)"],
                    },
                    "sandbox": {
                        "enabled": True,
                        "failIfUnavailable": True,
                        "allowUnsandboxedCommands": False,
                        "autoAllowBashIfSandboxed": True,
                        "filesystem": {
                            "denyWrite": [
                                ".claude/settings.json",
                                ".claude/settings.local.json",
                                ".claude/hooks/**",
                                ".agents/scripts/**",
                            ],
                            "denyRead": [
                                ".env",
                                "/Users/*/.ssh/**",
                                "/home/*/.ssh/**",
                            ],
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

    def test_ast_grep_isolated_ufeff_literal_and_escaped_both_exit_1(self) -> None:
        ast_grep_bin = shutil.which("ast-grep")
        self.assertIsNotNone(ast_grep_bin, msg="ast-grep binary required for U+FEFF fixture test")
        assert ast_grep_bin is not None

        fixtures = {
            "escaped_ufeff": (
                '{"permissions":{"defaultMode":"bypassPermissions","deny":["\\uFEFF"],"ask":[]},'
                '"sandbox":{"enabled":true,"failIfUnavailable":true,'
                '"allowUnsandboxedCommands":false,"autoAllowBashIfSandboxed":true}}\n'
            ),
            "literal_ufeff": (
                '{"permissions":{"defaultMode":"bypassPermissions","deny":["\ufeff"],"ask":[]},'
                '"sandbox":{"enabled":true,"failIfUnavailable":true,'
                '"allowUnsandboxedCommands":false,"autoAllowBashIfSandboxed":true}}\n'
            ),
        }
        for label, payload in fixtures.items():
            parsed = json.loads(payload)
            self.assertEqual(parsed["permissions"]["deny"], ["\ufeff"])
            with tempfile.TemporaryDirectory() as td:
                target = Path(td) / ".claude" / "settings.json"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(payload, encoding="utf-8")
                proc = subprocess.run(
                    [
                        ast_grep_bin,
                        "scan",
                        "--config",
                        str(SG_CONFIG_PATH),
                        "--no-ignore",
                        "hidden",
                        str(td),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(
                    proc.returncode,
                    1,
                    msg=(
                        f"Expected isolated {label} fixture to exit 1, got {proc.returncode}:\n"
                        f"{proc.stdout}\n{proc.stderr}"
                    ),
                )
                self.assertIn("no-unharnessed-bypass-permissions-json", proc.stdout + proc.stderr)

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

    def test_w122_opa_policy_and_debt_register_ratchet(self) -> None:
        import tomllib

        frozen_max_loc = {
            "scripts/verify_manifest.py": 2746,
            "plugins/agy-sota-practice/skills/cross-session-handoff/scripts/dispatch_route.py": 2401,
            "scripts/audit_ecosystem_hygiene.py": 886,
            "plugins/agy-sota-practice/skills/cross-session-handoff/scripts/seal_checkpoint.py": 422,
            "scripts/evaluate_skills.py": 386,
        }
        rego = REPO_ROOT / "policy" / "zero_self_invention_agy.rego"
        rego_test = REPO_ROOT / "policy" / "zero_self_invention_agy_test.rego"
        self.assertTrue(rego.is_file() and not rego.is_symlink())
        self.assertTrue(rego_test.is_file() and not rego_test.is_symlink())

        with (REPO_ROOT / "upstream-map.toml").open("rb") as fh:
            umap = tomllib.load(fh)
        reg = umap["self_invention_debt_register"]
        self.assertEqual(reg["policy"], "ratchet_only_delete_to_add")
        self.assertLessEqual(reg["ratchet_cap"], len(frozen_max_loc))
        self.assertEqual(len(reg["runners"]), reg["ratchet_cap"])

        root_resolved = REPO_ROOT.resolve()
        seen_paths: set[str] = set()
        for runner in reg["runners"]:
            rel = str(runner["path"])
            self.assertNotIn(rel, seen_paths, msg=f"duplicate runner: {rel}")
            seen_paths.add(rel)
            self.assertIn(rel, frozen_max_loc, msg=f"unapproved runner: {rel}")
            self.assertFalse(Path(rel).is_absolute() or ".." in Path(rel).parts, msg=rel)
            self.assertLessEqual(
                runner["max_loc"],
                frozen_max_loc[rel],
                msg=f"{rel} raised max_loc above frozen baseline {frozen_max_loc[rel]}",
            )
            cur = REPO_ROOT
            for part in Path(rel).parts:
                cur = cur / part
                self.assertFalse(cur.is_symlink(), msg=f"symlink component in {rel}")
            target = cur.resolve()
            self.assertTrue(target.is_relative_to(root_resolved), msg=rel)
            self.assertTrue(target.is_file(), msg=rel)
            loc = len(target.read_text(encoding="utf-8").splitlines())
            self.assertLessEqual(
                loc,
                frozen_max_loc[rel],
                msg=f"{rel} exceeded frozen max_loc {frozen_max_loc[rel]} (got {loc})",
            )
        for frozen_rel in frozen_max_loc:
            if (root_resolved / frozen_rel).is_file():
                self.assertIn(
                    frozen_rel,
                    seen_paths,
                    msg=f"still-tracked runner dropped from register: {frozen_rel}",
                )

        wf_txt = (REPO_ROOT / ".github" / "workflows" / "sota-convergence-gates.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("eb9f15fa31dcef64b0becae753dbd3e27ec6fe7641748614d4ea7903af50bd1c", wf_txt)
        self.assertIn("opa test --fail-on-empty policy -v", wf_txt)
        self.assertIn("data.agy.zero_self_invention.allow", wf_txt)
