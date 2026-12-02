#!/usr/bin/env python3
"""Fail-closed Antigravity PreToolUse security hook (defense-in-depth).

Contract (https://antigravity.google/docs/hooks.md):
- Reads camelCase JSON payload on stdin (`toolCall.name`, `toolCall.args`, ...).
- Writes JSON decision on stdout and ALWAYS exits 0 so errors fail CLOSED
  (non-zero hook exits in Antigravity fail open).
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

READ_WRITE_BASENAMES: frozenset[str] = frozenset(
    {
        ".env",
        "auth.json",
        ".git-credentials",
        "_netrc",
        ".netrc",
        "mcp_oauth_tokens.json",
        "mcp_config.json",
        "admin_settings.json",
        "age.txt",
        "live-age.txt",
        "id_rsa",
        "id_ed25519",
        "id_ecdsa",
    }
)
WRITE_ONLY_BASENAMES: frozenset[str] = frozenset({"hooks.json"})
PROTECTED_SUFFIXES: tuple[str, ...] = (
    "/.gemini/config/config.json",
    "/.gemini/antigravity/mcp_oauth_tokens.json",
    "/documents/upstream",
)
WRITE_PROTECTED_SUFFIXES: tuple[str, ...] = (
    "/.agents/scripts",
    "/.agents/hooks.json",
    "/plugins/agy-sota-practice/scripts",
)
PROTECTED_PREFIXES: tuple[str, ...] = tuple(
    os.path.realpath(os.path.expanduser(p)).casefold()
    for p in (
        "~/.ssh",
        "~/.aws",
        "~/.docker",
        "~/.kube",
        "~/.config",
        "~/Library/Application Support",
        "~/.gemini/config/config.json",
        "~/.gemini/antigravity/mcp_oauth_tokens.json",
        "~/Documents/upstream",
    )
)
CONTENT_BODY_KEYS: frozenset[str] = frozenset(
    "content codecontent target targetcontent replacement replacementcontent "
    "message text description summary toolsummary".split()
)
WRITE_MARKERS: tuple[str, ...] = tuple(
    "write edit replace delete remove patch create modify".split()
)
URL_TOOLS: frozenset[str] = frozenset({"read_url_content", "fetch_url", "web_fetch"})
DANGEROUS_CMD_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "sudo",
        re.compile(
            r"(?im)(?:^\s*|[;&|(`]\s*|\b(?:env(?:\s+(?:-[A-Za-z]+|[A-Za-z_]\w*=\S+))*|"
            r"command|exec|nohup|nice|timeout|xargs)\s+)sudo(?:\s|$)"
        ),
    ),
    (
        "rm_rf",
        re.compile(
            r"(?i)\brm\s+(?:[^;&|]*\s)?(?:-[a-z]*r[a-z]*f|-[a-z]*f[a-z]*r|"
            r"(?:-[a-z]*r\b|--recursive)\s+[^;&|]*(?:-[a-z]*f\b|--force)|"
            r"(?:-[a-z]*f\b|--force)\s+[^;&|]*(?:-[a-z]*r\b|--recursive))(?:\s|$)"
        ),
    ),
    (
        "protected_file_ref",
        re.compile(
            r"(?i)(?:^|[\s/'\"=<>])(\.env(?:\.[A-Za-z0-9_.-]+)?|auth\.json|\.git-credentials|"
            r"_?\.netrc|mcp_oauth_tokens\.json|hooks\.json|mcp_config\.json|admin_settings\.json|"
            r"(?:live-)?age\.txt|id_(?:rsa|ed25519|ecdsa))"
            r"(?:[\s;|&<>)'\"`]|$)"
        ),
    ),
    (
        "protected_home_path",
        re.compile(
            r"(?i)(?:~|/Users/[^/\s'\"]+|/home/[^/\s'\"]+|\$HOME|\$\{HOME\})/"
            r"(\.ssh|\.aws|\.docker|\.kube|\.config|Library/Application\s+Support|"
            r"\.gemini/config/config\.json|Documents/upstream)"
        ),
    ),
    (
        "env_dump",
        re.compile(r"(?im)(?:^\s*|[;&|(`]\s*)(?:printenv(?:\s|$|[;&|)`])|env(?:\s*(?:[;|&)`]|$)))"),
    ),
    ("file_uri", re.compile(r"(?i)\bfile://")),
    (
        "scripts_self_tamper",
        re.compile(r"(?i)(?:>|tee\s|sed\s+-i|mv\s|cp\s|rm\s|chmod\s).*\.agents/scripts/"),
    ),
    ("csrf_token_ref", re.compile(r"ANTIGRAVITY_CSRF_TOKEN")),
    ("orca_mcp_env", re.compile(r"(?i)\borca\s+mcp\s+env\b")),
)


def emit(decision: str, reason: str = "") -> None:
    payload: dict[str, str] = {"decision": decision}
    if reason:
        payload["reason"] = reason
    sys.stdout.write(json.dumps(payload, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def _normalize_raw_path(raw_path: str) -> str:
    low = raw_path.casefold()
    if low.startswith("file://"):
        parsed = urlparse(raw_path)
        decoded = unquote(parsed.path)
        if parsed.netloc and parsed.netloc.casefold() not in ("", "localhost"):
            return f"/{parsed.netloc}{decoded}"
        return decoded
    return unquote(raw_path) if ("%2e" in low or "%2f" in low) else raw_path


def _iter_strings(node: object, *, skip_content: bool) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    if isinstance(node, dict):
        for k, v in node.items():
            kl = str(k).casefold()
            if skip_content and kl in CONTENT_BODY_KEYS:
                continue
            if isinstance(v, str):
                found.append((kl, v))
            elif isinstance(v, (dict, list)):
                found.extend(_iter_strings(v, skip_content=skip_content))
    elif isinstance(node, list):
        for item in node:
            if isinstance(item, str):
                found.append(("", item))
            elif isinstance(item, (dict, list)):
                found.extend(_iter_strings(item, skip_content=skip_content))
    return found


def is_protected_path(raw_path: str, workspace_paths: list[str], *, is_write: bool) -> str | None:
    if not raw_path:
        return None
    if "\x00" in raw_path:
        return "Blocked invalid path containing null byte"
    expanded = os.path.expanduser(_normalize_raw_path(raw_path))
    if not os.path.isabs(expanded) and workspace_paths:
        expanded = os.path.join(workspace_paths[0], expanded)
    resolved = os.path.realpath(expanded)
    res_cf = resolved.casefold()
    posix = res_cf.replace("\\", "/")
    name = Path(resolved).name
    name_cf = name.casefold()
    if name_cf in READ_WRITE_BASENAMES or name_cf.startswith(".env."):
        return f"Blocked access to protected file '{name}' ({resolved})"
    if is_write and name_cf in WRITE_ONLY_BASENAMES:
        return f"Blocked write access to protected file '{name}' ({resolved})"
    for sfx in PROTECTED_SUFFIXES + (WRITE_PROTECTED_SUFFIXES if is_write else ()):
        if posix.endswith(sfx) or f"{sfx}/" in posix:
            return f"Blocked access to protected path pattern '{sfx}'"
    for pfx in PROTECTED_PREFIXES:
        if res_cf == pfx or res_cf.startswith(pfx + os.sep):
            return f"Blocked access to protected path prefix '{pfx}'"
    return None


def evaluate(event: object) -> tuple[str, str]:
    if not isinstance(event, dict):
        return ("deny", "Malformed PreToolUse payload: root must be a JSON object")
    tool_call = event.get("toolCall")
    if not isinstance(tool_call, dict):
        return ("deny", "Malformed PreToolUse payload: missing toolCall object")
    raw_name, raw_args = tool_call.get("name"), tool_call.get("args")
    if not isinstance(raw_name, str) or not raw_name.strip():
        return ("deny", "Malformed PreToolUse payload: toolCall.name must be non-empty string")
    if not isinstance(raw_args, dict):
        return ("deny", "Malformed PreToolUse payload: toolCall.args must be a JSON object")
    raw_ws = event.get("workspacePaths")
    ws = [p for p in raw_ws if isinstance(p, str) and p] if isinstance(raw_ws, list) else []
    tool_low = raw_name.strip().casefold()
    if tool_low in {"run_command", "manage_task"}:
        if tool_low == "run_command":
            cmd_val = raw_args.get("CommandLine")
            if not isinstance(cmd_val, str) or not cmd_val.strip():
                return ("deny", "Malformed run_command payload: missing non-empty CommandLine")
        for _k, val in _iter_strings(raw_args, skip_content=False):
            for label, pat in DANGEROUS_CMD_PATTERNS:
                if pat.search(val):
                    return ("deny", f"Blocked command matching protected policy '{label}'")
        return ("allow", "")
    is_write = any(m in tool_low for m in WRITE_MARKERS)
    for kl, val in _iter_strings(raw_args, skip_content=True):
        if (tool_low in URL_TOOLS or "url" in kl) and "file://" in val.casefold():
            return ("deny", "Blocked file:// URI access via URL tool")
        hit = is_protected_path(val, ws, is_write=is_write)
        if hit is not None:
            return ("deny", hit)
    return ("allow", "")


def main() -> None:
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            emit("deny", "Fail-closed: empty stdin payload")
            return
        decision, reason = evaluate(json.loads(raw))
        emit(decision, reason)
    except BaseException as exc:
        emit("deny", f"Fail-closed internal hook exception: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
