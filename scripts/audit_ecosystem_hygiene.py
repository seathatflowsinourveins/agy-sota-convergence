#!/usr/bin/env python3
"""Read-only, zero-secret local Google Antigravity (AGY) ecosystem hygiene auditor.

Audits non-secret customization files, Codex trust, retired global shims & LaunchAgents.
Never opens .env*, config.json, mcp_config.json, settings.json, auth.json, or upstream/.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import runpy
import stat
import sys
import tomllib
from pathlib import Path
from typing import Any

FORBIDDEN_FILENAMES: frozenset[str] = frozenset(
    "config.json mcp_config.json settings.json mcp_oauth_tokens.json auth.json "
    ".git-credentials .netrc _netrc".split()
)
FORBIDDEN_PATH_PARTS: frozenset[str] = frozenset("upstream .ssh .aws .docker .kube .gnupg".split())
VALID_RULE_TRIGGERS: frozenset[str] = frozenset("always_on model_decision glob manual".split())
RETIRED_SHIM_NAMES: frozenset[str] = frozenset("qmd omc omx omo muse dsh rtk".split())
EXCLUDED_HARNESS_BINS: frozenset[str] = frozenset(("openclaw",))
SHIM_EXEC_SUFFIXES: frozenset[str] = frozenset(("", ".cmd", ".ps1", ".exe", ".bat", ".sh"))
RETIRED_PLIST_RE = re.compile(r"(?:^com\.mac-sota\.|qmd)", re.IGNORECASE)

RETIRING_NOV30_RE = re.compile(
    r"\b(gemini[-_ ]?4[-_ ]?argon(?:[-_ ]?(?:low|medium|high|xhigh))?|"
    r"argon[-_ ]?(?:low|medium|high|xhigh)|(?:gemini[-_ ]pro[-_ ]orchestrator[-_ ]|orchestrator *[(])argon|"
    r"gemini[-_ ]?3[._-]8(?:[-_ ]?flash)?|gpt[-_ ]?oss[-_ ]?120b|"
    r"(?:claude[-_ ]?)?(?:sonnet|opus)[-_ ]?4[._-]6|claude[-_ ]?4[._-]6)(?:\b|_)",
    re.IGNORECASE,
)
LEGACY_PATTERN_RE = re.compile(
    r"(jetski|\.agents/workflows|global_workflows|\.agents/settings\.json|"
    r"\bunsandboxed\b|McpSseServer|START_SUBAGENT)",
    re.IGNORECASE,
)
FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n---(?:\r?\n|$)", re.DOTALL)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)

RULE_FILE_MAX_BYTES = 24_000
RULES_AGGREGATE_MAX_TOKENS = 20_000
GLOBAL_CHARTER_MAX_LINES = 45
GLOBAL_CHARTER_MAX_CHARS = 1_600
SKILL_NAME_MAX_CHARS = 64
SKILL_DESC_MAX_CHARS = 1_024
SKILL_DESC_NEAR_CAP_CHARS = 950
GLOBAL_CHARTER_RELS = tuple("GEMINI.md AGENTS.md config/GEMINI.md config/AGENTS.md".split())


def _add(findings: list[dict[str, str]], sev: str, code: str, detail: str) -> None:
    findings.append({"severity": sev, "code": code, "detail": detail})


def _matches_forbidden(cand: Path) -> bool:
    ncf = cand.name.casefold()
    return (
        ncf.startswith(".env")
        or ncf in FORBIDDEN_FILENAMES
        or any(part.casefold() in FORBIDDEN_PATH_PARTS for part in cand.parts)
    )


def _is_forbidden_path(path: Path) -> bool:
    """Return True if path OR its resolved symlink target enters a forbidden boundary."""
    if _matches_forbidden(path):
        return True
    try:
        return _matches_forbidden(path.resolve(strict=False))
    except (OSError, RuntimeError):
        return True


def _is_eligible_path(
    path: Path,
    scope: str,
    unreadable: list[dict[str, str]],
    findings: list[dict[str, str]],
    seen: set[str] | None = None,
) -> bool:
    """Return True if non-forbidden; record resolve errors on eligible paths as unreadable."""
    if _matches_forbidden(path):
        return False
    try:
        return not _matches_forbidden(path.resolve(strict=False))
    except (OSError, RuntimeError) as exc:
        _record_unreadable(unreadable, findings, path, scope, exc, seen)
        return False


def _safe_read_text(path: Path) -> str:
    if _is_forbidden_path(path):
        raise PermissionError(f"Refused to read forbidden path: {path.name}")
    return path.read_text(encoding="utf-8", errors="replace")


def _safe_sha256_prefix(path: Path) -> str:
    if _is_forbidden_path(path):
        raise PermissionError(f"Refused to hash forbidden path: {path.name}")
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def _record_unreadable(
    unreadable: list[dict[str, str]],
    findings: list[dict[str, str]],
    path: Path,
    scope: str,
    exc: BaseException,
    seen: set[str] | None = None,
) -> None:
    pstr = str(path)
    if seen is not None:
        if pstr in seen:
            return
        seen.add(pstr)
    err = getattr(exc, "strerror", None) or type(exc).__name__
    unreadable.append({"scope": scope, "path": pstr, "error": str(err)})
    d = f"Unreadable eligible {scope} file {path}: {err}."
    findings.append({"severity": "HIGH", "code": "UNREADABLE_ELIGIBLE_FILE", "detail": d})


def _walk_md(
    root: Path,
    scope: str,
    unreadable: list[dict[str, str]],
    findings: list[dict[str, str]],
    seen: set[str] | None = None,
    filename: str | None = None,
) -> list[Path]:
    """Enumerate .md (or exact filename) under root fail-closed via os.walk."""

    def _on_err(exc: OSError) -> None:
        bad = Path(exc.filename) if exc.filename else root
        if not _matches_forbidden(bad):
            _record_unreadable(unreadable, findings, bad, scope, exc, seen)

    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root, onerror=_on_err):
        dp = Path(dirpath)
        dirnames[:] = sorted(
            d for d in dirnames if _is_eligible_path(dp / d, scope, unreadable, findings, seen)
        )
        for name in dirnames + filenames:
            if (name == filename) if filename is not None else name.endswith(".md"):
                cand = dp / name
                if _is_eligible_path(cand, scope, unreadable, findings, seen):
                    found.append(cand)
    return sorted(found)


def _scan_md_patterns(
    text: str, rel: str, retiring: list[dict[str, Any]], legacy: list[dict[str, Any]]
) -> None:
    for lineno, line in enumerate(text.splitlines(), 1):
        if m := RETIRING_NOV30_RE.search(line):
            retiring.append({"file": rel, "line": lineno, "match": m.group(0)})
        if m := LEGACY_PATTERN_RE.search(line):
            legacy.append({"file": rel, "line": lineno, "match": m.group(0)})


def _parse_frontmatter(text: str) -> tuple[dict[str, str] | None, str]:
    if not text.startswith("---"):
        return None, "missing_frontmatter"
    match = FRONTMATTER_RE.match(text)
    if not match:
        return None, "unclosed_frontmatter"
    raw = match.group(1)
    fields: dict[str, str] = {}
    name_match = re.search(r"^name:\s*(.+)$", raw, re.MULTILINE)
    if name_match:
        fields["name"] = name_match.group(1).strip().strip("'\"")
    trigger_match = re.search(
        r"^([A-Za-z0-9_-]*trigger[A-Za-z0-9_-]*):\s*(.+)$", raw, re.MULTILINE | re.IGNORECASE
    )
    if trigger_match:
        fields[trigger_match.group(1).strip()] = trigger_match.group(2).strip().strip("'\"")
    desc_match = re.search(
        r"^description:\s*(.*?)(?=\n[A-Za-z0-9_-]+:|\Z)", raw, re.MULTILINE | re.DOTALL
    )
    if desc_match:
        fields["description"] = desc_match.group(1).strip().strip("'\"")
    return fields, "ok"


def audit_global_rules(home: Path) -> tuple[dict[str, Any], list[dict[str, str]]]:
    findings: list[dict[str, str]] = []
    present: list[dict[str, Any]] = []
    unreadable: list[dict[str, str]] = []
    total_chars = 0
    for rel_c in GLOBAL_CHARTER_RELS:
        path = home / ".gemini" / rel_c
        if not (path.exists() or path.is_symlink()) or not _is_eligible_path(
            path, "global_charter", unreadable, findings
        ):
            continue
        try:
            text, size_bytes = _safe_read_text(path), path.stat().st_size
            resolved_str, sha_prefix = str(path.resolve()), _safe_sha256_prefix(path)
        except (OSError, PermissionError, RuntimeError) as exc:
            _record_unreadable(unreadable, findings, path, "global_charter", exc)
            continue
        line_count, char_count = len(text.splitlines()), len(text)
        comment_chars = sum(len(m.group(0)) for m in HTML_COMMENT_RE.finditer(text))
        total_chars += char_count
        present.append(
            {
                "path": str(path),
                "is_symlink": path.is_symlink(),
                "resolved": resolved_str,
                "bytes": size_bytes,
                "lines": line_count,
                "chars": char_count,
                "est_tokens": char_count // 4,
                "html_comment_chars": comment_chars,
                "sha256_prefix": sha_prefix,
            }
        )
        if size_bytes > RULE_FILE_MAX_BYTES:
            _add(findings, "HIGH", "RULE_OVER_24KB", f"{path.name} is {size_bytes}B (cap 24000).")
        if line_count > GLOBAL_CHARTER_MAX_LINES or char_count > GLOBAL_CHARTER_MAX_CHARS:
            _add(
                findings, "MEDIUM", "GLOBAL_CHARTER_BLOAT", f"{path}: {line_count}L/{char_count}c."
            )
    resolved_set = {item["resolved"] for item in present}
    if len(resolved_set) > 1:
        _add(findings, "HIGH", "DUPLICATE_GLOBAL_CHARTERS", f"{len(resolved_set)} global charters.")

    modular_rules: list[dict[str, Any]] = []
    seen_rules: set[str] = set()
    rule_retiring: list[dict[str, Any]] = []
    rule_legacy: list[dict[str, Any]] = []
    rules_dir = home / ".gemini" / "config" / "rules"
    if _safe_isdir(rules_dir, "modular_rule", unreadable, findings, True, seen_rules):
        for md_file in _walk_md(rules_dir, "modular_rule", unreadable, findings, seen_rules):
            rel = md_file.relative_to(rules_dir)
            depth = len(rel.parts) - 1
            try:
                text, size_bytes = _safe_read_text(md_file), md_file.stat().st_size
            except (OSError, PermissionError) as exc:
                _record_unreadable(unreadable, findings, md_file, "modular_rule", exc, seen_rules)
                continue
            total_chars += len(text)
            _scan_md_patterns(text, f"config/rules/{rel}", rule_retiring, rule_legacy)
            fields, status = _parse_frontmatter(text)
            modular_rules.append(
                {"file": str(rel), "bytes": size_bytes, "depth": depth, "status": status}
            )
            if depth >= 1:
                _add(findings, "MEDIUM", "NESTED_RULE_SKIPPED", f"rules/{rel} nested >1 level.")
            if size_bytes > RULE_FILE_MAX_BYTES:
                _add(findings, "HIGH", "RULE_OVER_24KB", f"rules/{rel} is {size_bytes}B.")
            if status != "ok" or fields is None:
                _add(findings, "HIGH", "RULE_BAD_FRONTMATTER", f"rules/{rel} frontmatter {status}.")
            elif (tr := fields.get("trigger")) not in VALID_RULE_TRIGGERS:
                _add(findings, "HIGH", "RULE_INVALID_TRIGGER", f"rules/{rel} trigger {tr!r}.")

    if rule_retiring:
        n_ret = len(rule_retiring)
        _add(findings, "HIGH", "RETIRING_NOV30_MODEL_REF", f"{n_ret} retiring hits in rules.")
    if rule_legacy:
        _add(findings, "MEDIUM", "LEGACY_PATTERN_REF", f"{len(rule_legacy)} legacy hits in rules.")
    est_tokens = total_chars // 4
    if est_tokens > RULES_AGGREGATE_MAX_TOKENS:
        _add(findings, "HIGH", "RULES_BUDGET_EXCEEDED", f"Rules ~{est_tokens} > 20000 tokens.")

    return {
        "global_files": present,
        "modular_rules": modular_rules,
        "retiring_nov30_model_hits": rule_retiring,
        "legacy_pattern_hits": rule_legacy,
        "unreadable_files": unreadable,
        "aggregate_est_tokens": est_tokens,
        "budget_tokens": RULES_AGGREGATE_MAX_TOKENS,
    }, findings


def audit_hooks(home: Path) -> tuple[dict[str, Any], list[dict[str, str]]]:
    findings: list[dict[str, str]] = []
    cfg = home / ".gemini" / "config"
    hooks_path = cfg / "hooks.json"
    bak_path = cfg / "hooks.json.bak"

    result: dict[str, Any] = {
        "exists": hooks_path.exists(),
        "stale_backup_exists": bak_path.exists(),
        "groups": {},
        "has_security_pretool_gate": False,
        "native_sandbox_assumed": False,
    }
    if bak_path.exists():
        _add(findings, "LOW", "STALE_HOOKS_BACKUP", "Stale ~/.gemini/config/hooks.json.bak.")
    if not (hooks_path.exists() or hooks_path.is_symlink()) or _matches_forbidden(hooks_path):
        result["native_sandbox_assumed"] = True
        return result, findings

    try:
        if _matches_forbidden(hooks_path.resolve(strict=False)):
            result["native_sandbox_assumed"] = True
            return result, findings
        raw = json.loads(_safe_read_text(hooks_path))
    except (OSError, PermissionError, RuntimeError) as exc:
        msg = f"Unreadable hooks.json: {getattr(exc, 'strerror', None) or type(exc).__name__}."
        _add(findings, "HIGH", "HOOKS_JSON_UNREADABLE", msg)
        return result, findings
    except json.JSONDecodeError as exc:
        _add(findings, "HIGH", "HOOKS_JSON_INVALID", f"Invalid hooks.json: {exc.msg}.")
        return result, findings

    if isinstance(raw, dict):
        for group_name, group_val in raw.items():
            if not isinstance(group_val, dict):
                continue
            events = sorted(k for k in group_val if k != "enabled")
            result["groups"][group_name] = {
                "enabled": group_val.get("enabled", True),
                "events": events,
            }
            if (
                group_val.get("enabled", True) is not False
                and "PreToolUse" in group_val
                and group_name != "orca-status"
            ):
                result["has_security_pretool_gate"] = True

    if not result["has_security_pretool_gate"]:
        # Zero-self-invention posture: native AGY OS sandbox + permissions.deny
        # (in excluded settings.json) replace custom global PreToolUse scripts.
        result["native_sandbox_assumed"] = True
    return result, findings


def audit_skills_and_scans(home: Path) -> tuple[dict[str, Any], list[dict[str, str]]]:
    findings: list[dict[str, str]] = []
    roots: dict[str, Path] = {
        "config_skills": home / ".gemini" / "config" / "skills",
        "gemini_skills": home / ".gemini" / "skills",
        "cli_skills": home / ".gemini" / "antigravity-cli" / "skills",
        "agents_skills": home / ".agents" / "skills",
    }

    root_counts: dict[str, int] = {}
    by_skill: dict[str, dict[str, tuple[bool, str, str]]] = {}
    nested_skips: list[str] = []
    frontmatter_errors: list[str] = []
    over_1024_desc: list[dict[str, Any]] = []
    near_cap_over_950c: list[dict[str, Any]] = []
    retiring_model_hits: list[dict[str, Any]] = []
    legacy_hits: list[dict[str, Any]] = []
    unreadable: list[dict[str, str]] = []
    seen_unreadable: set[str] = set()
    md_files_scanned = 0

    g_root, a_root = roots["gemini_skills"], roots["agents_skills"]
    try:
        g_alias = g_root.is_symlink() and a_root.exists() and g_root.resolve() == a_root.resolve()
    except (OSError, RuntimeError):
        g_alias = False

    for label, root in roots.items():
        if (label == "gemini_skills" and g_alias) or not _safe_isdir(
            root, "skill", unreadable, findings, True, seen_unreadable
        ):
            root_counts[label] = 0
            continue
        direct_count = 0
        for child in _safe_iterdir(root, "skill", unreadable, findings, seen_unreadable) or ():
            if not _safe_isdir(child, "skill", unreadable, findings, False, seen_unreadable):
                continue
            skill_md = child / "SKILL.md"
            if skill_md.exists() or skill_md.is_symlink():
                if not _is_eligible_path(skill_md, "skill", unreadable, findings, seen_unreadable):
                    continue
                try:
                    resolved_child = str(child.resolve())
                    skill_sha = _safe_sha256_prefix(skill_md)
                except (OSError, PermissionError, RuntimeError) as exc:
                    _record_unreadable(
                        unreadable, findings, skill_md, "skill", exc, seen_unreadable
                    )
                    continue
                direct_count += 1
                by_skill.setdefault(child.name, {})[label] = (
                    child.is_symlink(),
                    resolved_child,
                    skill_sha,
                )
            else:
                for nested in _walk_md(
                    child, "skill", unreadable, findings, seen_unreadable, "SKILL.md"
                ):
                    nested_skips.append(f"{label}/{nested.relative_to(root)}")
        root_counts[label] = direct_count

        for md_file in _walk_md(root, "skill_markdown", unreadable, findings, seen_unreadable):
            try:
                text = _safe_read_text(md_file)
            except (OSError, PermissionError) as exc:
                _record_unreadable(
                    unreadable, findings, md_file, "skill_markdown", exc, seen_unreadable
                )
                continue
            md_files_scanned += 1
            _scan_md_patterns(
                text, f"{label}/{md_file.relative_to(root)}", retiring_model_hits, legacy_hits
            )

    # Inspect canonical skill frontmatter once per unique resolved SKILL.md
    seen_real: set[str] = set()
    total_desc_chars = 0
    for skill_name, locs in sorted(by_skill.items()):
        first_label = next(iter(locs))
        skill_md = roots[first_label] / skill_name / "SKILL.md"
        if not _is_eligible_path(
            skill_md, "skill_frontmatter", unreadable, findings, seen_unreadable
        ):
            continue
        try:
            real_key = str(skill_md.resolve())
            if real_key in seen_real:
                continue
            seen_real.add(real_key)
            text = _safe_read_text(skill_md)
        except (OSError, PermissionError, RuntimeError) as exc:
            _record_unreadable(
                unreadable, findings, skill_md, "skill_frontmatter", exc, seen_unreadable
            )
            continue
        fields, status = _parse_frontmatter(text)
        if status != "ok" or fields is None:
            frontmatter_errors.append(f"{skill_name}: {status}")
            continue
        fm_name = fields.get("name", "")
        fm_desc = fields.get("description", "")
        total_desc_chars += len(fm_desc)
        if not fm_name or len(fm_name) > SKILL_NAME_MAX_CHARS:
            frontmatter_errors.append(f"{skill_name}: invalid name length ({len(fm_name)})")
        if fm_name and fm_name != skill_name:
            frontmatter_errors.append(f"{skill_name}: folder != frontmatter name ({fm_name})")
        if len(fm_desc) > SKILL_DESC_MAX_CHARS:
            over_1024_desc.append({"skill": skill_name, "desc_chars": len(fm_desc)})
        if len(fm_desc) > SKILL_DESC_NEAR_CAP_CHARS:
            near_cap_over_950c.append(
                {
                    "skill": skill_name,
                    "desc_chars": len(fm_desc),
                    "headroom_1024": SKILL_DESC_MAX_CHARS - len(fm_desc),
                }
            )

    # Also scan global GEMINI.md / AGENTS.md for retiring models and legacy patterns
    for rel_g in GLOBAL_CHARTER_RELS:
        gfile = home / ".gemini" / rel_g
        if (gfile.exists() or gfile.is_symlink()) and _is_eligible_path(
            gfile, "global_charter", unreadable, findings, seen_unreadable
        ):
            try:
                text = _safe_read_text(gfile)
            except (OSError, PermissionError) as exc:
                _record_unreadable(
                    unreadable, findings, gfile, "global_charter", exc, seen_unreadable
                )
                continue
            md_files_scanned += 1
            _scan_md_patterns(text, gfile.name, retiring_model_hits, legacy_hits)

    s_items = [(n, locs) for n, locs in sorted(by_skill.items()) if len(locs) > 1]
    hard_copied_dups = [n for n, locs in s_items if len({v[1] for v in locs.values()}) > 1]
    divergent_hashes = [n for n, locs in s_items if len({v[2] for v in locs.values()}) > 1]

    g_cnt, c_cnt = root_counts.get("gemini_skills", 0), root_counts.get("cli_skills", 0)
    if g_cnt > 0 or c_cnt > 0:
        msg = f"CLI-only override roots non-empty: gemini={g_cnt}, cli={c_cnt}."
        _add(findings, "MEDIUM", "CLI_SHADOW_SKILL_ROOT_NONEMPTY", msg)
    if hard_copied_dups:
        msg = f"{len(hard_copied_dups)} unlinked hard-copied skills across roots."
        _add(findings, "MEDIUM", "HARD_COPIED_SKILL_DUPLICATES", msg)
    if divergent_hashes:
        msg = f"{len(divergent_hashes)} duplicate skills have divergent SHA-256: {divergent_hashes}"
        _add(findings, "HIGH", "DIVERGENT_SKILL_CONTENT", msg)
    if over_1024_desc:
        msg = f"Skills exceeding 1,024-char description cap: {over_1024_desc}"
        _add(findings, "MEDIUM", "SKILL_DESC_OVER_1024", msg)
    if nested_skips:
        _add(findings, "MEDIUM", "NESTED_SKILL_SKIPPED", f"Nested skills skipped: {nested_skips}")
    if frontmatter_errors:
        _add(
            findings, "MEDIUM", "SKILL_FRONTMATTER_ERROR", f"Bad frontmatter: {frontmatter_errors}"
        )
    if retiring_model_hits:
        msg = f"{len(retiring_model_hits)} retiring 2026-11-30 model references found."
        _add(findings, "HIGH", "RETIRING_NOV30_MODEL_REF", msg)
    if legacy_hits:
        msg = f"{len(legacy_hits)} deprecated legacy pattern references found."
        _add(findings, "MEDIUM", "LEGACY_PATTERN_REF", msg)

    return {
        "root_counts": root_counts,
        "unique_user_skills": len(by_skill),
        "hard_copied_duplicate_count": len(hard_copied_dups),
        "divergent_hash_count": len(divergent_hashes),
        "nested_skipped_skills": nested_skips,
        "over_1024_descriptions": over_1024_desc,
        "near_cap_over_950c": near_cap_over_950c,
        "upfront_description_chars": total_desc_chars,
        "upfront_description_est_tokens": total_desc_chars // 4,
        "md_files_scanned": md_files_scanned,
        "unreadable_files": unreadable,
        "retiring_nov30_model_hits": retiring_model_hits,
        "legacy_pattern_hits": legacy_hits,
    }, findings


def audit_plugins_and_sidecars(home: Path) -> tuple[dict[str, Any], list[dict[str, str]]]:
    findings: list[dict[str, str]] = []
    unreadable: list[dict[str, str]] = []
    cfg = home / ".gemini" / "config"

    plugins: list[dict[str, Any]] = []
    pdir = cfg / "plugins"
    if _safe_isdir(pdir, "plugin_manifest", unreadable, findings, True):
        for d in _safe_iterdir(pdir, "plugin_manifest", unreadable, findings) or ():
            if not _safe_isdir(d, "plugin_manifest", unreadable, findings):
                continue
            manifest = d / "plugin.json"
            if not (manifest.exists() or manifest.is_symlink()):
                manifest = d / ".antigravity-plugin" / "plugin.json"
            version = "missing_manifest"
            if not (manifest.exists() or manifest.is_symlink()):
                err_p: Exception = FileNotFoundError(2, "missing_manifest")
                _record_unreadable(
                    unreadable, findings, d / "plugin.json", "plugin_manifest", err_p
                )
            elif _is_forbidden_path(manifest):
                version = "forbidden_path"
                err_p = PermissionError(13, "forbidden_path")
                _record_unreadable(unreadable, findings, manifest, "plugin_manifest", err_p)
            else:
                try:
                    data = json.loads(_safe_read_text(manifest))
                    if not isinstance(data, dict):
                        raise ValueError("plugin manifest root must be a JSON object")
                    version = str(data.get("version", "unversioned"))
                except (OSError, PermissionError, json.JSONDecodeError, ValueError) as exc:
                    version = "unreadable" if isinstance(exc, OSError) else "invalid_json"
                    _record_unreadable(unreadable, findings, manifest, "plugin_manifest", exc)
            plugins.append({"dir": d.name, "version": version})

    sidecars: list[dict[str, Any]] = []
    sdir = cfg / "sidecars"
    if _safe_isdir(sdir, "sidecar_manifest", unreadable, findings, True):
        for d in _safe_iterdir(sdir, "sidecar_manifest", unreadable, findings) or ():
            if not _safe_isdir(d, "sidecar_manifest", unreadable, findings):
                continue
            sjson = d / "sidecar.json"
            if not (sjson.exists() or sjson.is_symlink()) or _is_forbidden_path(sjson):
                err: Exception = (
                    PermissionError(13, "forbidden_path")
                    if _is_forbidden_path(sjson)
                    else FileNotFoundError(2, "missing_manifest")
                )
                _record_unreadable(unreadable, findings, sjson, "sidecar_manifest", err)
                sidecars.append({"id": d.name, "valid": False})
                continue
            try:
                data = json.loads(_safe_read_text(sjson))
                if not isinstance(data, dict):
                    raise ValueError("sidecar manifest root must be a JSON object")
                args = data.get("args") if isinstance(data.get("args"), list) else []
                has_cron_tz = bool(
                    args and isinstance(args[0], str) and args[0].startswith("CRON_TZ=")
                )
                perms = data.get("agent_permissions") or {}
                grants = perms.get("access_grants") if isinstance(perms, dict) else []
                if any("mcp_config.json" in str(g) for g in (grants or [])):
                    msg = f"Sidecar '{d.name}' grants mcp_config.json."
                    _add(findings, "LOW", "SIDECAR_GRANTS_MCP_CONFIG", msg)
                sidecars.append(
                    {
                        "id": d.name,
                        "builtin": data.get("builtin"),
                        "restart_policy": data.get("restart_policy"),
                        "has_cron_tz": has_cron_tz,
                    }
                )
            except (OSError, PermissionError, json.JSONDecodeError, ValueError) as exc:
                _record_unreadable(unreadable, findings, sjson, "sidecar_manifest", exc)
                sidecars.append({"id": d.name, "valid": False})

    return {"plugins": plugins, "sidecars": sidecars, "unreadable_files": unreadable}, findings


def _safe_stat(
    path: Path,
    scope: str,
    unreadable: list[dict[str, str]],
    findings: list[dict[str, str]],
    missing_ok: bool = False,
    seen: set[str] | None = None,
) -> os.stat_result | None:
    if not _is_eligible_path(path, scope, unreadable, findings, seen):
        return None
    try:
        return path.stat()
    except OSError as exc:
        if not (missing_ok and isinstance(exc, FileNotFoundError)):
            _record_unreadable(unreadable, findings, path, scope, exc, seen)
        return None


def _safe_isdir(
    path: Path,
    scope: str,
    unreadable: list[dict[str, str]],
    findings: list[dict[str, str]],
    missing_ok: bool = False,
    seen: set[str] | None = None,
) -> bool:
    st = _safe_stat(path, scope, unreadable, findings, missing_ok, seen)
    return st is not None and stat.S_ISDIR(st.st_mode)


def _safe_iterdir(
    path: Path,
    scope: str,
    unreadable: list[dict[str, str]],
    findings: list[dict[str, str]],
    seen: set[str] | None = None,
) -> list[Path] | None:
    try:
        return sorted(path.iterdir())
    except (OSError, PermissionError) as exc:
        _record_unreadable(unreadable, findings, path, scope, exc, seen)
        return None


def audit_mcp_cache(home: Path) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Count lazy-cached MCP tool schema files under ~/.gemini/antigravity/mcp/ without reading secrets."""
    mcp_dir = home / ".gemini" / "antigravity" / "mcp"
    servers: dict[str, int] = {}
    findings: list[dict[str, str]] = []
    unreadable: list[dict[str, str]] = []
    total_tools = total_tool_name_chars = total_instructions_chars = total_deferred_schema_bytes = 0

    if _safe_isdir(mcp_dir, "mcp_cache", unreadable, findings, True):
        for d in _safe_iterdir(mcp_dir, "mcp_cache", unreadable, findings) or ():
            if not _safe_isdir(d, "mcp_cache", unreadable, findings):
                continue
            entries = _safe_iterdir(d, "mcp_cache", unreadable, findings)
            if entries is None:
                continue
            srv_tools = 0
            for jf in entries:
                if jf.suffix != ".json":
                    continue
                fst = _safe_stat(jf, "mcp_cache_schema", unreadable, findings)
                if fst is None or not stat.S_ISREG(fst.st_mode):
                    continue
                srv_tools += 1
                total_deferred_schema_bytes += fst.st_size
                total_tool_name_chars += len(jf.stem)
            servers[d.name] = srv_tools
            total_tools += srv_tools
            inst = d / "instructions.md"
            ist = _safe_stat(inst, "mcp_cache_instructions", unreadable, findings, True)
            if ist is not None and stat.S_ISREG(ist.st_mode):
                try:
                    total_instructions_chars += len(_safe_read_text(inst))
                except (OSError, PermissionError, RuntimeError) as exc:
                    _record_unreadable(unreadable, findings, inst, "mcp_cache_instructions", exc)

    return {
        "servers": servers,
        "total_cached_tools": total_tools,
        "lazy_index_est_tokens": (total_tool_name_chars + total_instructions_chars) // 4,
        "deferred_schema_est_tokens": total_deferred_schema_bytes // 4,
        "unreadable_files": unreadable,
    }, findings


def _build_context_manifest_scorecard(
    rules_data: dict[str, Any],
    skills_data: dict[str, Any],
    ext_data: dict[str, Any],
    mcp_cache: dict[str, Any],
) -> dict[str, Any]:
    global_files: list[dict[str, Any]] = rules_data["global_files"]
    charter_lines = sum(int(item["lines"]) for item in global_files)
    charter_chars = sum(int(item["chars"]) for item in global_files)
    charter_est_tokens = charter_chars // 4
    charter_comment_chars = sum(int(item.get("html_comment_chars", 0)) for item in global_files)
    within_cap = (
        len(global_files) <= 1
        and charter_lines <= GLOBAL_CHARTER_MAX_LINES
        and charter_chars <= GLOBAL_CHARTER_MAX_CHARS
    )
    est_desc_tokens = int(skills_data["upfront_description_est_tokens"])
    mcp_lazy_tokens = int(mcp_cache["lazy_index_est_tokens"])
    return {
        "global_charter": {
            "lines": charter_lines,
            "chars": charter_chars,
            "est_tokens": charter_est_tokens,
            "html_comment_chars": charter_comment_chars,
            "within_45L_1600c": within_cap,
        },
        "global_skills": {
            "count": int(skills_data["unique_user_skills"]),
            "total_desc_chars": int(skills_data["upfront_description_chars"]),
            "est_desc_tokens": est_desc_tokens,
            "near_cap_over_950c": skills_data["near_cap_over_950c"],
        },
        "plugins_count": len(ext_data["plugins"]),
        "sidecars_count": len(ext_data["sidecars"]),
        "mcp_cached_servers": mcp_cache["servers"],
        "mcp_total_cached_tools": int(mcp_cache["total_cached_tools"]),
        "mcp_lazy_index_est_tokens": mcp_lazy_tokens,
        "mcp_deferred_schema_est_tokens": int(mcp_cache["deferred_schema_est_tokens"]),
        "total_startup_context_est_tokens": charter_est_tokens + est_desc_tokens + mcp_lazy_tokens,
    }


def audit_codex_trust(home: Path) -> tuple[dict[str, Any], list[dict[str, str]]]:
    findings: list[dict[str, str]] = []
    unreadable: list[dict[str, str]] = []
    broad: list[str] = []

    def _res(ex: bool) -> tuple[dict[str, Any], list[dict[str, str]]]:
        res = {"exists": ex, "broad_trusted_projects": broad, "unreadable_files": unreadable}
        return res, findings

    cfg = home / ".codex" / "config.toml"
    if not (cfg.exists() or cfg.is_symlink()):
        return _res(False)
    if not _is_eligible_path(cfg, "codex_config", unreadable, findings):
        return _res(bool(unreadable))
    try:
        data = tomllib.loads(_safe_read_text(cfg))
    except (OSError, PermissionError, tomllib.TOMLDecodeError) as exc:
        _record_unreadable(unreadable, findings, cfg, "codex_config", exc)
        return _res(True)
    hres = home.resolve(strict=False)
    roots = {Path(hres.anchor), hres, hres / "Documents"}
    projs = data.get("projects")
    for raw_p, ent in sorted(projs.items()) if isinstance(projs, dict) else ():
        if isinstance(ent, dict) and ent.get("trust_level") == "trusted":
            cand = Path(str(raw_p)).expanduser().resolve(strict=False)
            if cand in roots or any(part.casefold() == "upstream" for part in cand.parts):
                broad.append(str(raw_p))
                _add(findings, "HIGH", "CODEX_BROAD_PARENT_TRUST", f"Broad Codex trust: {raw_p}.")
    return _res(True)


def audit_retired_shims_and_launchagents(home: Path) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Filename-only zero-secret check for retired shims, excluded harnesses & LaunchAgents."""
    findings: list[dict[str, str]] = []
    unreadable: list[dict[str, str]] = []
    retired_shims: list[str] = []
    excluded_bins: list[str] = []
    retired_plists: list[str] = []
    for rel_dir in (".local/share/mise/shims", ".local/bin", ".local/npm-global/bin"):
        sdir = home / rel_dir
        if not _safe_isdir(sdir, "retired_shim_dir", unreadable, findings, True):
            continue
        for ent in _safe_iterdir(sdir, "retired_shim_dir", unreadable, findings) or ():
            try:
                if ent.is_dir():
                    continue
            except OSError:
                pass
            cand = ent.stem.casefold() if ent.suffix.casefold() in SHIM_EXEC_SUFFIXES else ""
            if cand in RETIRED_SHIM_NAMES:
                retired_shims.append(str(ent))
                _add(findings, "HIGH", "RETIRED_GLOBAL_SHIM", f"Retired global shim: {ent}.")
            elif cand in EXCLUDED_HARNESS_BINS:
                excluded_bins.append(str(ent))
                msg = f"Excluded standalone harness binary (ADR-0004): {ent}."
                _add(findings, "HIGH", "EXCLUDED_HARNESS_GLOBAL_BIN", msg)
    la_dir = home / "Library" / "LaunchAgents"
    if _safe_isdir(la_dir, "launch_agents_dir", unreadable, findings, True):
        for ent in _safe_iterdir(la_dir, "launch_agents_dir", unreadable, findings) or ():
            if ent.suffix.casefold() == ".plist" and RETIRED_PLIST_RE.search(ent.stem):
                retired_plists.append(str(ent))
                _add(findings, "HIGH", "RETIRED_LAUNCH_AGENT", f"Retired LaunchAgent: {ent.name}.")
    return {
        "retired_shims": retired_shims,
        "excluded_harness_bins": excluded_bins,
        "retired_launch_agents": retired_plists,
        "unreadable_files": unreadable,
    }, findings


def run_audit(home: Path) -> dict[str, Any]:
    rules_data, f_rules = audit_global_rules(home)
    hooks_data, f_hooks = audit_hooks(home)
    skills_data, f_skills = audit_skills_and_scans(home)
    ext_data, f_ext = audit_plugins_and_sidecars(home)
    codex_data, f_codex = audit_codex_trust(home)
    retired_data, f_retired = audit_retired_shims_and_launchagents(home)
    mcp_cache, f_mcp = audit_mcp_cache(home)
    scorecard = _build_context_manifest_scorecard(rules_data, skills_data, ext_data, mcp_cache)
    store, f_st = runpy.run_path(str(Path(__file__).parent / "wsl_storage.py"))["repo_storage"]()

    all_findings = f_rules + f_hooks + f_skills + f_ext + f_codex + f_retired + f_mcp + f_st
    dedup_findings: list[dict[str, str]] = []
    seen_f: set[tuple[str, str, str]] = set()
    for f in all_findings:
        fk = (f["severity"], f["code"], f["detail"])
        if fk not in seen_f:
            seen_f.add(fk)
            dedup_findings.append(f)
    unreadable_by_path: dict[str, dict[str, str]] = {}
    for sec in (rules_data, skills_data, ext_data, codex_data, retired_data, mcp_cache):
        for item in sec.get("unreadable_files", []):
            unreadable_by_path.setdefault(item["path"], item)
    if any(f["code"] == "HOOKS_JSON_UNREADABLE" for f in f_hooks):
        hp = str(home / ".gemini" / "config" / "hooks.json")
        unreadable_by_path.setdefault(hp, {"scope": "hooks", "path": hp, "error": "unreadable"})
    unreadable_files = [unreadable_by_path[k] for k in sorted(unreadable_by_path)]
    counts = {k: sum(f["severity"] == k for f in dedup_findings) for k in ("HIGH", "MEDIUM", "LOW")}
    incomplete_coverage = bool(unreadable_files)
    return {
        "schema_version": "1.1.0",
        "audited_at_utc": datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "security_boundary": {
            "read_only": True,
            "secrets_accessed": False,
            "excluded_files": sorted(FORBIDDEN_FILENAMES) + [".env*", "~/Documents/upstream/"],
        },
        "summary": {
            "total_findings": len(dedup_findings),
            "severity_counts": counts,
            "incomplete_coverage": incomplete_coverage,
            "unreadable_files": unreadable_files,
            "status": "PASS" if counts["HIGH"] == 0 and not incomplete_coverage else "WARN",
        },
        "context_manifest_scorecard": scorecard,
        "rules": rules_data,
        "hooks": hooks_data,
        "skills": skills_data,
        "plugins": ext_data["plugins"],
        "sidecars": ext_data["sidecars"],
        "retired_host_artifacts": retired_data,
        "operational_storage": store,
        "findings": dedup_findings,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Read-only zero-secret AGY ecosystem hygiene auditor.")
    p.add_argument("--json", action="store_true", help="Emit structured JSON output.")
    p.add_argument("--home", type=Path, default=Path.home(), help="Override home directory.")
    p.add_argument("--strict", action="store_true", help="Exit 1 on HIGH finding or partial scan.")
    args = p.parse_args(argv)
    report = run_audit(args.home)

    if args.json:
        sys.stdout.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    else:
        s, sc = report["summary"], report["context_manifest_scorecard"]
        gc, gs = sc["global_charter"], sc["global_skills"]
        r, sk, hk = report["rules"], report["skills"], report["hooks"]
        print(f"AGY Ecosystem Hygiene Audit ({report['audited_at_utc']}): {s['status']}")
        print(f"  Rules: {len(r['global_files'])} global, ~{r['aggregate_est_tokens']} tok")
        print(
            f"  Skills: {sk['unique_user_skills']} unique, dups={sk['hard_copied_duplicate_count']}"
        )
        print(f"  Hooks: groups={sorted(hk['groups'])}, pretool={hk['has_security_pretool_gate']}")
        print(f"  Scorecard: charter={gc['lines']}L/{gc['chars']}c, skills={gs['count']}")
        print(f"  Findings ({s['total_findings']}): {s['severity_counts']}")
        for f in report["findings"]:
            print(f"    [{f['severity']}] {f['code']}: {f['detail']}")
    summ = report["summary"]
    bad = summ["severity_counts"]["HIGH"] > 0 or summ.get("incomplete_coverage")
    return 1 if args.strict and bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
