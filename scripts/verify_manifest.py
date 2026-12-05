#!/usr/bin/env python3
"""Stdlib-only 18-gate sealer and verifier for the SOTA Convergence & Compounding Manifest.

Usage:
    python3 scripts/verify_manifest.py --seal
    python3 scripts/verify_manifest.py --verify
    python3 scripts/verify_manifest.py --verify --manifest <path> --schema <path> [--repo-root <dir>]

Zero third-party dependencies (Python 3 stdlib only). Exits 0 on full 18/18 pass,
and 1 on any schema, semantic, ADR MADR-4, ADR SHA-256 parity, clean-install coverage,
saturation proof, repo hygiene/anti-bloat ratchet, upstream registry/map parity,
repo scaffolding/portal integrity, native plugin pack/zero-wrapper contract,
security, sunset, placeholder, or root SHA-256 failure.
"""

from __future__ import annotations

import argparse
import copy
import functools
import hashlib
import importlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST = REPO_ROOT / "manifest" / "compounding_manifest.v2.json"
DEFAULT_SCHEMA = REPO_ROOT / "manifest" / "compounding_manifest.v2.schema.json"

EXPECTED_LAYERS = [f"L{i}" for i in range(11)]
EXPECTED_FLYWHEEL_STAGES = (
    "capture distill deduplicate evaluate_gate promote_escalate consolidate_memory "
    "prune_gc_ratchet".split()
)
EXPECTED_ROUTE_IDS = (
    "conversation_service sidecars_agentapi swarm_board dynamic_workflows subagents "
    "lifecycle_hooks remote_ssh_acp orca_heterogeneous a2a_v1".split()
)
EXPECTED_ADR_BIJECTION: list[tuple[str, str]] = [
    ("ADR-0001", "META"),
    *((f"ADR-{i + 2:04d}", f"L{i}") for i in range(11)),
]
REQUIRED_FRONTMATTER_KEYS = "id layer status date decision-makers consulted informed".split()
REQUIRED_MADR4_HEADINGS = [
    "## Context and Problem Statement",
    "## Decision Drivers",
    "## Considered Options",
    "## Decision Outcome",
    "### Consequences",
    "### Confirmation",
    "## Pros and Cons of the Options",
    "## Clean Upstream Installation & Adapter Boundary",
    "## More Information",
]
VALID_RULE_TRIGGERS = {"always_on", "glob", "model_decision", "manual"}

AGENTS_MD_MAX_LINES = 45
AGENTS_MD_MAX_CHARS = 1600
SKILL_DESC_MAX_CHARS = 1024
RULE_FILE_MAX_BYTES = 24000

RETIRING_NOV30_RE = re.compile(
    r"(?i)\b(gemini[-_ ]?4[-_ ]?argon(?:[-_ ]?(?:low|medium|high|xhigh))?|"
    r"argon[-_ ]?(?:low|medium|high|xhigh)|(?:gemini[-_ ]pro[-_ ]orchestrator[-_ ]|orchestrator *[(])argon|"
    r"gemini[-_ ]?3[._-]8(?:[-_ ]?flash)?|gpt[-_ ]?oss[-_ ]?120b|"
    r"(?:claude[-_ ]?)?(?:sonnet|opus)[-_ ]?4[._-]6|claude[-_ ]?4[._-]6)(?:\b|_)"
)
PLACEHOLDER_RE = re.compile(r"(?i)\b(TBD|TODO|FIXME|XXX|PLACEHOLDER|latest)\b")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
HTTPS_RE = re.compile(
    r"^https://[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*(?::[0-9]{1,5})?(?:[/?#][^\s]*)?$"
)
UPSTREAM_ROW_RE = re.compile(
    r"^\|\s*\*\*(L(?:10|[0-9]))\*\*\s*\|\s*`([a-z0-9_]+)`\s*\|\s*"
    r"\[[^\]]+\]\((https://[^)\s]+)\)\s*\|\s*([^|]+?)\s*\|\s*`([^`]+)`\s*\|\s*([^|]+?)\s*\|$"
)
VALID_SPDX_LICENSES: frozenset[str] = frozenset(
    "MIT Apache-2.0 PSF-2.0 GPL-3.0-or-later BSD-2-Clause BSD-3-Clause ISC MPL-2.0 Proprietary".split()
)
VALID_ADR_IDS = {aid for aid, _ in EXPECTED_ADR_BIJECTION}
RUNTIME_PY_DIRS = ("scripts", "workflows", ".agents/scripts", "plugins/agy-sota-practice/skills")
OWNED_AGENTS_JSON_FILES: tuple[str, ...] = (
    ".agents/hooks.json",
    ".agents/schemas/handoff_packet.schema.json",
    ".agents/templates/permissions.baseline.json",
    ".agents/templates/sidecar.scheduled.json",
    ".agents/templates/sidecar.relay.json",
)
RUNTIME_SLOC_CAPS: tuple[tuple[str, int, str], ...] = (
    (".agents/scripts/pre_tool_fail_closed.py", 220, "thin-adapter hook"),
    (".agents/scripts/cross_session_hooks.py", 220, "thin-adapter hook"),
    ("workflows/sota_convergence_audit.py", 300, "workflow adapter"),
    ("scripts/audit_ecosystem_hygiene.py", 800, "stdlib governance auditor"),
    ("scripts/verify_manifest.py", 2500, "stdlib governance verifier"),
)
ORCA_ALLOWED_TOP_KEYS = frozenset({"setupAgentStartupPolicy", "scripts", "worktree"})
ORCA_ALLOWED_SCRIPT_KEYS: frozenset[str] = frozenset({"setup", "archive"})
ORCA_ALLOWED_WORKTREE_KEYS: frozenset[str] = frozenset({"sharedDirectories"})
ORCA_ALLOWED_STARTUP_POLICIES: frozenset[str] = frozenset({"wait-for-setup", "start-immediately"})
YAML_NON_STRING_LITERALS: frozenset[str] = frozenset("null ~ true false yes no on off".split())
YAML_NUMBER_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d+)?|0x[0-9a-fA-F]+|0o[0-7]+)$")
YAML_BLOCK_SCALAR_RE = re.compile(r"^[|>][+-]?\d*$")
SECRET_BASENAMES: frozenset[str] = frozenset(
    ".env auth.json config.json mcp_config.json mcp_oauth_tokens.json .git-credentials .netrc _netrc".split()
)
REQUIRED_REPO_SCAFFOLDING_FILES = tuple(
    "LICENSE SECURITY.md .gitleaks.toml .gitignore orca.yaml Makefile scripts/check.sh UPSTREAM.md "
    "upstream-map.toml zensical.toml docs/adrs/CATALOG.md .github/CODEOWNERS .github/dependabot.yml "
    ".github/pull_request_template.md .github/workflows/sota-convergence-gates.yml "
    ".github/workflows/sota-docs-pages.yml".split()
)
WORKFLOW_USES_RE = re.compile(
    r"""^\s*(?:-\s*|\{\s*)?['"]?uses['"]?\s*:\s*['"]?([^\s#,'"}]+)['"]?"""
)
WORKFLOW_SHA_PIN_RE = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")
DOCKER_SHA_PIN_RE = re.compile(r"^docker://[^@\s]+@sha256:[0-9a-f]{64}$")
HARDEN_RUNNER_RE = re.compile(r"step-security/harden-runner@[0-9a-f]{40}\b")
PLUGIN_ROOT_REL = "plugins/agy-sota-practice"
PLUGIN_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
PLUGIN_ALLOWED_KEYS = set(
    (
        "$schema name displayName version description logo suggestedPrompts skills "
        "disabled author homepage repository license keywords extensions"
    ).split()
)
PLUGIN_FORBIDDEN_BRAND_PREFIXES = ("antigravity", "gemini", "claude", "cursor")
PLUGIN_FORBIDDEN_SHADOW_PATHS = tuple(
    (
        "hooks/hooks.json commands AGENTS.md GEMINI.md .mcp.json mcp.json "
        "mcp_config.json sidecars rules/AGENTS.md rules/GEMINI.md"
    ).split()
)
PLUGIN_ALLOWED_RULE_TRIGGERS = {"model_decision", "glob", "manual"}
PLUGIN_ALLOWED_AGENT_TOOLS = set(
    "read_file grep_search find_by_name list_dir run_command send_message".split()
)
PLUGIN_SYNC_PAIRS: tuple[tuple[str, str], ...] = tuple(
    (s, f"{PLUGIN_ROOT_REL}/{d}")
    for s, d in (
        (".agents/scripts/pre_tool_fail_closed.py", "scripts/pre_tool_fail_closed.py"),
        (".agents/scripts/cross_session_hooks.py", "scripts/cross_session_hooks.py"),
        (".agents/schemas/handoff_packet.schema.json", "templates/handoff_packet.schema.json"),
        (".agents/templates/permissions.baseline.json", "templates/permissions.baseline.json"),
        (".agents/templates/sidecar.scheduled.json", "templates/sidecar.scheduled.json"),
        (".agents/templates/sidecar.relay.json", "templates/sidecar.relay.json"),
        ("workflows/workflow.json", "workflows/workflow.json"),
        ("workflows/sota_convergence_audit.py", "workflows/sota_convergence_audit.py"),
    )
)
BANNED_WRAPPER_RE = re.compile(
    r"(?i)\b(oh-my-claudecode|oh-my-codex|oh-my-opencode|oh-my-openagent|"
    r"oh-my-antigravity|claude-flow|ruflo|bmad-method)\b"
)
EXCLUDED_HARNESS_RE = re.compile(r"(?i)\boh-my-pi\b")
OMP_CMD_RE = re.compile(r"(?i)^(?:.*[/\\])?omp(?:\.(?:cmd|exe|ps1|bat|sh))?\Z")
SHELL_SEG_RE = re.compile(r"\$\(|&&|\|\||[;|`\r\n]")
_SH_SUB = r"""\\[\s\S]|`((?:\\[\s\S]|[^`])*)`|\$\((?!\()((?:[^()"'\\]|\\[\s\S]|'[^']*'|"(?:\\[\s\S]|[^"\\])*")*)\)"""
_SH_Q = r"""'[^']*'|"(?:\\[\s\S]|\$\((?!\()(?:[^()"'\\]|\\[\s\S]|'[^']*'|"(?:\\[\s\S]|[^"\\])*")*\)|[^"\\])*"|\$'(?:\\[\s\S]|[^'\\])*'|\$\(\((?:[^()$`]|\([^()$`]*\))*\)\)|`((?:\\[\s\S]|[^`])*)`|\$\((?!\()((?:[^()"'\\]|\\[\s\S]|'[^']*'|"(?:\\[\s\S]|[^"\\])*")*)\)"""
_SH_T = rf"\\\n|(?P<op>[;&|()\n]+)|(?P<w>(?:{_SH_Q}|[<>]&|\\[\s\S]?|[^ \t\r\n;&|()'\"`\\#])(?:{_SH_Q}|[<>]&|\\[\s\S]?|[^ \t\r\n;&|()'\"`\\])*)|(?P<err>['\"`])|#[^\n]*"
CFG_PREFIX_RE = re.compile(r"""^\s*(?:-\s*)?(?:["']?(?P<k>[A-Za-z0-9_.-]+)["']?\s*[:=]\s*)?""")
REQUIRED_CONVERGENCE_IDS: frozenset[str] = frozenset(
    "antigravity claude_code codex opencode pi orca oh_my_pi "
    "goose cline cursor hermes_agent omc_omx_omo_ruflo".split()
)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
WORKSTATION_PATH_RE = re.compile(
    r"(?:/Users/|/home/|C:\\Users\\)[A-Za-z0-9._-]+/|antigravity/brain/[0-9a-f-]{36}"
)
FULL_LANDSCAPE_DOC_TARGET = "agy-harness-frameworks-and-full-landscape.md"
SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
CRON_BOUNDS: tuple[tuple[int, int], ...] = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))
CRON_MONTH_NAMES: dict[str, int] = {
    m: i for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(), 1)
}
CRON_DOW_NAMES: dict[str, int] = {d: i for i, d in enumerate("SUN MON TUE WED THU FRI SAT".split())}
CRON_MONTH_MAX_DAYS: dict[int, int] = {
    i: d for i, d in enumerate((31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31), 1)
}
ORCA_EXTRA_ARGS_ALLOWED_FLAGS: dict[str, frozenset[str]] = {
    "codex": frozenset({"--model", "-m", "-c", "--config"}),
    "claude": frozenset({"--model", "--effort", "--add-dir"}),
    "antigravity": frozenset({"--model", "--effort"}),
    "pi": frozenset({"--model", "--thinking"}),
    "opencode": frozenset(),
}
CODEX_ALLOWED_EFFORTS: frozenset[str] = frozenset({"minimal", "low", "medium", "high", "xhigh"})
ALLOWED_EFFORT_LEVELS = frozenset({"minimal", "low", "medium", "high", "xhigh", "max"})
ALLOWED_GATE_EXECUTABLES: frozenset[str] = frozenset(
    "python3 python bash make skillevaluator inspect promptfoo uv npx ast-grep ruff ty zensical agy".split()
)
GATE_SHELL_PUNCT_CHARS: frozenset[str] = frozenset(";|&<>")
EVAL_BOOL_FLAGS: frozenset[str] = frozenset(
    (
        "-h --help -v --verbose -q --quiet --json --dry-run --no-llm --strict "
        "--block-on-agent-eval --skip-baseline --skip-with-skill --stop-on-pass "
        "--no-stop-on-pass --fail-on-error --no-fail-on-error --sandbox-cleanup "
        "--no-sandbox-cleanup --no-cache --no-write --no-progress-bar"
    ).split()
)


def _is_secret_path(path: Path) -> bool:
    name_cf = path.name.casefold()
    return (
        name_cf in SECRET_BASENAMES
        or name_cf.startswith(".env.")
        or name_cf.endswith(("-auth.json", "_auth.json"))
    )


def _count_python_sloc(path: Path) -> int:
    """Count non-blank, non-comment lines in a Python source file."""
    return sum(
        1
        for ln in path.read_text(encoding="utf-8").splitlines()
        if (stripped := ln.strip()) and not stripped.startswith("#")
    )


def _provider_vendor(provider: str) -> str | None:
    p = provider.strip().lower()
    return {"codex": "openai", "claude": "anthropic", "antigravity": "google"}.get(p)


def _model_vendor(model: str) -> str | None:
    low = model.strip().lower()
    if low.startswith(("gpt-", "o1", "o3", "o4", "codex-")):
        return "openai"
    if low.startswith("claude-"):
        return "anthropic"
    if low.startswith("gemini-"):
        return "google"
    return None


@functools.lru_cache(maxsize=512)
def _check_install_command_shell_hygiene(icmd: str) -> str | None:
    """Verify install_command passes POSIX/bash syntax parsing with zero unquoted prose parens."""
    shell_bin = shutil.which("bash") or shutil.which("sh")
    if shell_bin:
        proc = subprocess.run(
            [shell_bin, "-n", "-c", icmd],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            err = (proc.stderr or "shell syntax error").strip().splitlines()[0]
            return f"failed {Path(shell_bin).name} -n syntax check ({err})"
        return None
    if "(" in icmd or ")" in icmd:
        return "contains parentheses prohibited in shell install_command"
    try:
        shlex.split(icmd)
    except ValueError as exc:
        return f"failed shell token check ({exc})"
    return None


def _parse_semver_tuple(version: str) -> tuple[int, int, int] | None:
    match = SEMVER_RE.match(version.strip())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def _parse_ascii_cron_int(token: str) -> int | None:
    """Parse strictly 1-2 ASCII decimal digits (rejects non-ASCII digits and oversized ints)."""
    if not token or len(token) > 2 or not (token.isascii() and token.isdigit()):
        return None
    return int(token)


def _parse_cron_atom(
    atom: str, low: int, high: int, names: dict[str, int] | None = None
) -> int | None:
    val = _parse_ascii_cron_int(atom)
    if val is not None:
        return val if low <= val <= high else None
    if names is not None and atom.isascii():
        return names.get(atom.upper())
    return None


def _parse_cron_field(
    field: str, low: int, high: int, names: dict[str, int] | None = None
) -> set[int] | None:
    if not field or not field.isascii():
        return None
    values: set[int] = set()
    for segment in field.split(","):
        if not segment:
            return None
        if "/" in segment:
            parts = segment.split("/")
            if len(parts) != 2:
                return None
            base, step_str = parts
            step = _parse_ascii_cron_int(step_str)
            if step is None or step < 1:
                return None
            if base == "*":
                if step > (high - low):
                    return None
                values.update(range(low, high + 1, step))
            elif "-" in base:
                bounds = base.split("-")
                if len(bounds) != 2:
                    return None
                start = _parse_cron_atom(bounds[0], low, high, names)
                end = _parse_cron_atom(bounds[1], low, high, names)
                if start is None or end is None or start > end:
                    return None
                if step > max(1, end - start):
                    return None
                values.update(range(start, end + 1, step))
            else:
                start = _parse_cron_atom(base, low, high, names)
                if start is None:
                    return None
                if step > max(1, high - start):
                    return None
                values.update(range(start, high + 1, step))
        elif segment == "*":
            values.update(range(low, high + 1))
        elif "-" in segment:
            bounds = segment.split("-")
            if len(bounds) != 2:
                return None
            start = _parse_cron_atom(bounds[0], low, high, names)
            end = _parse_cron_atom(bounds[1], low, high, names)
            if start is None or end is None or start > end:
                return None
            values.update(range(start, end + 1))
        else:
            val = _parse_cron_atom(segment, low, high, names)
            if val is None:
                return None
            values.add(val)
    return values or None


def _is_valid_5field_cron(expr: str) -> bool:
    if not expr or not expr.isascii():
        return False
    parts = expr.strip().split()
    if len(parts) != 5:
        return False
    field_names: tuple[dict[str, int] | None, ...] = (
        None,
        None,
        None,
        CRON_MONTH_NAMES,
        CRON_DOW_NAMES,
    )
    parsed: list[set[int]] = []
    for part, (low, high), names in zip(parts, CRON_BOUNDS, field_names, strict=True):
        vals = _parse_cron_field(part, low, high, names)
        if vals is None:
            return False
        parsed.append(vals)
    dom_vals, month_vals = parsed[2], parsed[3]
    return any(day <= CRON_MONTH_MAX_DAYS[month] for month in month_vals for day in dom_vals)


def _is_safe_repo_relative_dir(raw_dir: str) -> bool:
    if not raw_dir or raw_dir.startswith(("/", "~", "\\")) or ":" in raw_dir:
        return False
    parts = Path(raw_dir).parts
    return bool(parts) and ".." not in parts


def _validate_extra_agent_args(
    provider: str,
    extra_args: str,
    cid: str,
    expected_model: str = "",
    expected_effort: str = "",
    reviewer_provider: str = "",
) -> list[str]:
    errors: list[str] = []
    stripped = extra_args.strip()
    if provider == "opencode":
        if stripped:
            return [
                f"{cid}: provider 'opencode' does not support --extra-agent-args= in Orca automations"
            ]
        return errors
    if not stripped:
        return [f"{cid}: provider {provider!r} requires non-empty extra_agent_args"]
    try:
        tokens = shlex.split(stripped)
    except ValueError as exc:
        return [f"{cid}: malformed extra_agent_args ({exc})"]

    allowed = ORCA_EXTRA_ARGS_ALLOWED_FLAGS.get(provider, frozenset())
    parsed_model: str | None = None
    parsed_effort: str | None = None
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok in {"-p", "--profile", "--reuse-session"} or tok.startswith(
            ("-p=", "--profile=", "--reuse-session=")
        ):
            errors.append(f"{cid}: forbidden option {tok!r} in extra_agent_args")
            idx += 1
            continue
        if not tok.startswith("-"):
            errors.append(f"{cid}: unexpected positional token {tok!r} in extra_agent_args")
            idx += 1
            continue

        if "=" in tok:
            flag_name, raw_val = tok.split("=", 1)
            next_idx = idx + 1
        else:
            flag_name = tok
            raw_val = None
            next_idx = idx + 1

        if flag_name not in allowed:
            errors.append(
                f"{cid}: disallowed flag {flag_name!r} for provider {provider!r} "
                f"(allowed: {sorted(allowed)})"
            )
            idx = next_idx
            continue

        if raw_val is None:
            if idx + 1 >= len(tokens) or tokens[idx + 1].startswith("-"):
                errors.append(f"{cid}: flag {flag_name!r} missing value in extra_agent_args")
                idx += 1
                continue
            flag_val = tokens[idx + 1].strip()
            next_idx = idx + 2
        else:
            flag_val = raw_val.strip()

        if not flag_val or flag_val.startswith("-"):
            errors.append(
                f"{cid}: flag {flag_name!r} has empty or flag-prefixed value {flag_val!r} "
                "in extra_agent_args"
            )
            idx = next_idx
            continue

        if flag_name in {"--model", "-m"}:
            if parsed_model is not None:
                errors.append(f"{cid}: duplicate model flag {flag_name!r} in extra_agent_args")
            parsed_model = flag_val
        elif flag_name in {"--effort", "--thinking"}:
            if parsed_effort is not None:
                errors.append(f"{cid}: duplicate effort flag {flag_name!r} in extra_agent_args")
            if flag_val not in ALLOWED_EFFORT_LEVELS:
                errors.append(
                    f"{cid}: invalid effort {flag_val!r} in extra_agent_args "
                    f"(allowed: {sorted(ALLOWED_EFFORT_LEVELS)})"
                )
            parsed_effort = flag_val
        elif flag_name == "--add-dir":
            if not _is_safe_repo_relative_dir(flag_val):
                errors.append(
                    f"{cid}: --add-dir {flag_val!r} must be a safe repo-relative path "
                    "(no leading '/', '~', or '..')"
                )
        elif provider == "codex" and flag_name in {"-c", "--config"}:
            if "=" not in flag_val:
                errors.append(
                    f"{cid}: codex {flag_name!r} value {flag_val!r} must be "
                    "'model_reasoning_effort=<level>'"
                )
            else:
                cfg_key, cfg_val = flag_val.split("=", 1)
                cfg_key = cfg_key.strip()
                cfg_val_clean = cfg_val.strip().strip('"').strip("'")
                if cfg_key != "model_reasoning_effort":
                    errors.append(
                        f"{cid}: disallowed codex config key {cfg_key!r} in extra_agent_args "
                        "(only 'model_reasoning_effort' is allowed by Orca)"
                    )
                elif cfg_val_clean not in CODEX_ALLOWED_EFFORTS:
                    errors.append(
                        f"{cid}: invalid codex model_reasoning_effort={cfg_val_clean!r} "
                        f"(allowed: {sorted(CODEX_ALLOWED_EFFORTS)})"
                    )
                elif parsed_effort is not None:
                    errors.append(
                        f"{cid}: duplicate model_reasoning_effort override in extra_agent_args"
                    )
                else:
                    parsed_effort = cfg_val_clean

        idx = next_idx

    if expected_model and parsed_model != expected_model:
        errors.append(
            f"{cid}: extra_agent_args model={parsed_model!r} does not match "
            f"cycle.model={expected_model!r}"
        )
    if expected_effort and parsed_effort != expected_effort:
        errors.append(
            f"{cid}: extra_agent_args effort={parsed_effort!r} does not match "
            f"cycle.effort={expected_effort!r}"
        )

    effective_model = parsed_model or expected_model
    mv = _model_vendor(effective_model) if effective_model else None
    if provider == "codex" and mv not in {None, "openai"}:
        errors.append(f"{cid}: codex provider incompatible with model {effective_model!r} ({mv})")
    elif provider == "claude" and mv not in {None, "anthropic"}:
        errors.append(f"{cid}: claude provider incompatible with model {effective_model!r} ({mv})")
    elif provider == "antigravity" and mv not in {None, "google", "anthropic"}:
        errors.append(
            f"{cid}: antigravity provider incompatible with model {effective_model!r} ({mv})"
        )

    rev_vendor = _provider_vendor(reviewer_provider) if reviewer_provider else None
    author_vendor = mv or _provider_vendor(provider)
    if author_vendor is not None and rev_vendor is not None and author_vendor == rev_vendor:
        errors.append(
            f"{cid}: cross-vendor separation violated (model/provider vendor={author_vendor!r} "
            f"matches reviewer_provider={reviewer_provider!r})"
        )

    return errors


def _validate_gate_command(gate_cmd: str, cid: str) -> list[str]:
    stripped = gate_cmd.strip()
    if not stripped:
        return [f"{cid}: gate_command must be a non-empty executable command"]
    if any(ch in stripped for ch in ("\n", "\r", "`", "$")):
        return [f"{cid}: gate_command contains forbidden shell metacharacter (` / $ / newline)"]

    errors: list[str] = []
    try:
        lex = shlex.shlex(stripped, posix=True, punctuation_chars=";&|<>")
        lex.whitespace_split = True
        raw_tokens = list(lex)
    except ValueError as exc:
        return [f"{cid}: malformed gate_command ({exc})"]

    subcommands: list[list[str]] = []
    current: list[str] = []
    for tok in raw_tokens:
        if tok == "&&":
            if not current:
                errors.append(f"{cid}: empty subcommand in gate_command={gate_cmd!r}")
            else:
                subcommands.append(current)
                current = []
        elif tok and all(ch in GATE_SHELL_PUNCT_CHARS for ch in tok):
            errors.append(
                f"{cid}: forbidden shell operator {tok!r} in gate_command={gate_cmd!r} "
                "(only '&&' chaining is permitted)"
            )
            return errors
        else:
            current.append(tok)
    if not current:
        errors.append(f"{cid}: empty trailing subcommand in gate_command={gate_cmd!r}")
    else:
        subcommands.append(current)

    for tokens in subcommands:
        exe = tokens[0]
        if "=" in exe or exe not in ALLOWED_GATE_EXECUTABLES:
            errors.append(
                f"{cid}: disallowed gate executable/prefix {exe!r} in gate_command={gate_cmd!r}"
            )
            continue
        if len(tokens) < 2:
            errors.append(f"{cid}: gate subcommand {exe!r} missing required target/arguments")
            continue

        head = (tokens[0], tokens[1])
        if head in {("skillevaluator", "tier3"), ("skillevaluator", "validate")}:
            rest = tokens[2:]
            if head[1] == "tier3" and rest and rest[0] == "evaluate":
                rest = rest[1:]
            positionals: list[str] = []
            i = 0
            while i < len(rest):
                tok = rest[i]
                if head[1] == "tier3" and (
                    tok == "--output-dir" or tok.startswith("--output-dir=")
                ):
                    errors.append(
                        f"{cid}: skillevaluator tier3 uses '--results-dir', not '--output-dir'"
                    )
                if tok.startswith("-"):
                    if "=" not in tok and tok not in EVAL_BOOL_FLAGS:
                        if i + 1 < len(rest) and not rest[i + 1].startswith("-"):
                            i += 2
                        else:
                            i += 1
                    else:
                        i += 1
                else:
                    if tok.strip():
                        positionals.append(tok.strip())
                    i += 1
            if not positionals:
                errors.append(
                    f"{cid}: skillevaluator {head[1]} requires a non-flag SKILL_PATH target in "
                    f"gate_command={gate_cmd!r}"
                )
        elif head == ("inspect", "eval"):
            rest = tokens[2:]
            positionals = []
            i = 0
            while i < len(rest):
                tok = rest[i]
                if tok.startswith("-"):
                    if "=" not in tok and tok not in EVAL_BOOL_FLAGS:
                        if i + 1 < len(rest) and not rest[i + 1].startswith("-"):
                            i += 2
                        else:
                            i += 1
                    else:
                        i += 1
                else:
                    if tok.strip():
                        positionals.append(tok.strip())
                    i += 1
            if not positionals:
                errors.append(
                    f"{cid}: inspect eval requires a task target path/name in "
                    f"gate_command={gate_cmd!r}"
                )
        elif head == ("promptfoo", "eval"):
            rest = tokens[2:]
            has_config = False
            positionals = []
            i = 0
            while i < len(rest):
                tok = rest[i]
                if (
                    tok in {"-c", "--config"}
                    and i + 1 < len(rest)
                    and not rest[i + 1].startswith("-")
                    and rest[i + 1].strip()
                ):
                    has_config = True
                    i += 2
                elif tok.startswith(("-c=", "--config=")) and tok.split("=", 1)[1].strip():
                    has_config = True
                    i += 1
                elif tok.startswith("-"):
                    if "=" not in tok and tok not in EVAL_BOOL_FLAGS:
                        if i + 1 < len(rest) and not rest[i + 1].startswith("-"):
                            i += 2
                        else:
                            i += 1
                    else:
                        i += 1
                else:
                    if tok.strip():
                        positionals.append(tok.strip())
                    i += 1
            if not has_config and not positionals:
                errors.append(
                    f"{cid}: promptfoo eval requires --config/-c or target path in "
                    f"gate_command={gate_cmd!r}"
                )
    return errors


def _validate_multi_hour_cadence(manifest: dict[str, Any]) -> list[str]:
    """Validate compounding_flywheel.multi_hour_cadence semantically (required for v3.3.0+)."""
    errors: list[str] = []
    ver_str = str(manifest.get("metadata", {}).get("manifest_version", ""))
    ver_tuple = _parse_semver_tuple(ver_str)
    cadence = manifest.get("compounding_flywheel", {}).get("multi_hour_cadence")

    if cadence is None:
        if ver_tuple is not None and ver_tuple >= (3, 3, 0):
            errors.append(
                f"manifest_version {ver_str!r} >= 3.3.0 requires compounding_flywheel.multi_hour_cadence"
            )
        return errors

    if not isinstance(cadence, dict):
        return ["compounding_flywheel.multi_hour_cadence must be an object"]

    for bool_key in (
        "cross_vendor_author_reviewer_required",
        "precheck_watermark_gating_required",
        "human_merge_required",
        "zero_global_hook_bloat",
    ):
        if cadence.get(bool_key) is not True:
            errors.append(f"multi_hour_cadence.{bool_key} must be true")

    cycles = cadence.get("cycles")
    if not isinstance(cycles, list) or len(cycles) < 4:
        return errors + ["multi_hour_cadence.cycles must contain at least 4 cycle entries"]

    seen_ids: set[str] = set()
    seen_names: set[str] = set()
    covered_stages: set[str] = set()
    for idx, cycle in enumerate(cycles):
        if not isinstance(cycle, dict):
            errors.append(f"multi_hour_cadence.cycles[{idx}] must be an object")
            continue
        cid = str(cycle.get("id", "")).strip()
        aname = str(cycle.get("automation_name", "")).strip()
        provider = str(cycle.get("provider", "")).strip()
        cycle_model = str(cycle.get("model", "")).strip()
        cycle_effort = str(cycle.get("effort", "")).strip()
        reviewer = str(cycle.get("reviewer_provider", "")).strip()
        host_scope = str(cycle.get("host_scope", "")).strip()
        dep_state = str(cycle.get("deployment_state", "")).strip()
        cron_expr = str(cycle.get("trigger_cron", "")).strip()
        extra_args = str(cycle.get("extra_agent_args", ""))
        gate_cmd = str(cycle.get("gate_command", "")).strip()

        if not cid or cid in seen_ids:
            errors.append(f"multi_hour_cadence.cycles[{idx}]: missing or duplicate id {cid!r}")
        else:
            seen_ids.add(cid)

        if not aname or aname in seen_names:
            errors.append(
                f"multi_hour_cadence.cycles[{idx}]: missing or duplicate automation_name {aname!r}"
            )
        else:
            seen_names.add(aname)

        if not provider or not reviewer or provider == reviewer:
            errors.append(
                f"{cid}: cross-vendor review violated (provider={provider!r} == reviewer_provider={reviewer!r})"
            )

        if not _is_valid_5field_cron(cron_expr):
            errors.append(f"{cid}: invalid 5-field cron trigger_cron={cron_expr!r}")

        errors.extend(
            _validate_extra_agent_args(
                provider,
                extra_args,
                cid,
                expected_model=cycle_model,
                expected_effort=cycle_effort,
                reviewer_provider=reviewer,
            )
        )

        if host_scope == "mac_local" and dep_state != "active_mac":
            errors.append(
                f"{cid}: host_scope='mac_local' incompatible with deployment_state={dep_state!r}"
            )
        elif host_scope == "noesis_remote" and dep_state not in {"active_noesis", "queued_noesis"}:
            errors.append(
                f"{cid}: host_scope='noesis_remote' incompatible with deployment_state={dep_state!r}"
            )

        errors.extend(_validate_gate_command(gate_cmd, cid))

        stages_val = cycle.get("flywheel_stages", [])
        if isinstance(stages_val, list):
            for st in stages_val:
                if isinstance(st, str):
                    covered_stages.add(st)

    missing_stages = [s for s in EXPECTED_FLYWHEEL_STAGES if s not in covered_stages]
    if missing_stages:
        errors.append(
            f"multi_hour_cadence.cycles must cover all 7 flywheel stages; missing={missing_stages}"
        )

    return errors


def compute_canonical_digest(manifest: dict[str, Any]) -> tuple[str, int]:
    """Compute SHA-256 over canonical UTF-8 JSON excluding `integrity.sha256`."""
    payload = copy.deepcopy(manifest)
    integrity = payload.get("integrity")
    if not isinstance(integrity, dict):
        raise ValueError("Manifest missing object at root key 'integrity'")
    integrity.pop("sha256", None)
    canonical_bytes = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical_bytes).hexdigest(), len(canonical_bytes)


def compute_file_sha256(path: Path) -> str:
    """Compute hex SHA-256 digest of exact file bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def infer_repo_root(manifest_path: Path, explicit_root: Path | None) -> Path:
    """Resolve repository root cleanly for both real repo and isolated temp copies."""
    if explicit_root is not None:
        return explicit_root.resolve()
    resolved_manifest = manifest_path.resolve()
    if resolved_manifest.parent.name == "manifest":
        return resolved_manifest.parent.parent
    return resolved_manifest.parent


def resolve_safe_repo_path(repo_root: Path, rel_file: str) -> Path | None:
    """Resolve a repo-relative path inside `repo_root`, blocking traversal outside root."""
    if not rel_file or rel_file.startswith("/") or ".." in Path(rel_file).parts:
        return None
    root_resolved = repo_root.resolve()
    candidate = (root_resolved / rel_file).resolve()
    return candidate if candidate.is_relative_to(root_resolved) else None


def parse_yaml_frontmatter(markdown_text: str) -> tuple[dict[str, Any] | None, str]:
    """Parse standard YAML frontmatter (scalars, inline lists, block lists) using stdlib."""
    lines = markdown_text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, "missing opening '---' YAML frontmatter delimiter"
    end_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return None, "missing closing '---' YAML frontmatter delimiter"

    fm: dict[str, Any] = {}
    current_list_key: str | None = None
    for raw_line in lines[1:end_idx]:
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and current_list_key is not None:
            item = stripped[2:].strip().strip('"').strip("'")
            if item:
                fm[current_list_key].append(item)
            continue
        if ":" not in raw_line:
            return None, f"unparseable frontmatter line: {raw_line!r}"
        key, val = raw_line.split(":", 1)
        key = key.strip()
        val = val.strip()
        if not val:
            fm[key] = []
            current_list_key = key
        elif val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            items = [x.strip().strip('"').strip("'") for x in inner.split(",") if x.strip()]
            fm[key] = items
            current_list_key = None
        else:
            fm[key] = val.strip('"').strip("'")
            current_list_key = None
    return fm, ""


def _resolve_ref(ref: str, root_schema: dict[str, Any]) -> dict[str, Any]:
    if not ref.startswith("#/"):
        raise ValueError(f"Unsupported external $ref: {ref}")
    node: Any = root_schema
    for part in ref[2:].split("/"):
        node = node[part]
    if not isinstance(node, dict):
        raise ValueError(f"$ref did not resolve to object: {ref}")
    return node


def _check_type(value: Any, expected_type: str) -> bool:
    if expected_type == "object":
        return isinstance(value, dict)
    if expected_type == "array":
        return isinstance(value, list)
    if expected_type == "string":
        return isinstance(value, str)
    if expected_type == "boolean":
        return isinstance(value, bool)
    if expected_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected_type == "null":
        return value is None
    return False


def validate_against_schema(
    instance: Any,
    schema: dict[str, Any],
    root_schema: dict[str, Any],
    path: str = "$",
) -> list[str]:
    """Recursive Draft 2020-12 JSON Schema subset validator (stdlib-only)."""
    errors: list[str] = []
    if "$ref" in schema:
        resolved = _resolve_ref(schema["$ref"], root_schema)
        errors.extend(validate_against_schema(instance, resolved, root_schema, path))
        return errors

    expected_type = schema.get("type")
    if isinstance(expected_type, str) and not _check_type(instance, expected_type):
        errors.append(f"{path}: expected type '{expected_type}', got {type(instance).__name__}")
        return errors

    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {instance!r}")

    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: value {instance!r} not in enum {schema['enum']!r}")

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(
                f"{path}: string length {len(instance)} < minLength {schema['minLength']}"
            )
        if "pattern" in schema:
            pat = schema["pattern"]
            py_pat = f"{pat[:-1]}\\Z" if pat.endswith("$") and not pat.endswith("\\$") else pat
            if not re.search(py_pat, instance):
                errors.append(f"{path}: string {instance!r} does not match pattern {pat!r}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: value {instance} < minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: value {instance} > maximum {schema['maximum']}")

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: array length {len(instance)} < minItems {schema['minItems']}")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: array length {len(instance)} > maxItems {schema['maxItems']}")
        if schema.get("uniqueItems"):
            seen: list[str] = []
            for idx, item in enumerate(instance):
                key = json.dumps(item, sort_keys=True, ensure_ascii=False)
                if key in seen:
                    errors.append(f"{path}[{idx}]: duplicate item violates uniqueItems")
                seen.append(key)
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(instance):
                errors.extend(
                    validate_against_schema(item, item_schema, root_schema, f"{path}[{idx}]")
                )

    if isinstance(instance, dict):
        props = schema.get("properties", {})
        for req_key in schema.get("required", []):
            if req_key not in instance:
                errors.append(f"{path}: missing required property '{req_key}'")
        if schema.get("additionalProperties") is False:
            for key in instance:
                if key not in props:
                    errors.append(f"{path}: unexpected additional property '{key}'")
        for key, val in instance.items():
            if key in props:
                errors.extend(
                    validate_against_schema(val, props[key], root_schema, f"{path}.{key}")
                )

    return errors


def _walk_strings(node: Any, path: str = "$") -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    if isinstance(node, str):
        out.append((path, node))
    elif isinstance(node, list):
        for idx, item in enumerate(node):
            out.extend(_walk_strings(item, f"{path}[{idx}]"))
    elif isinstance(node, dict):
        for k, v in node.items():
            out.extend(_walk_strings(v, f"{path}.{k}"))
    return out


def check_adr_governance(
    manifest: dict[str, Any],
    repo_root: Path,
) -> tuple[tuple[str, bool, str], tuple[str, bool, str]]:
    """Gates [11] adr_12_bounded_bijection_and_madr4 and [12] adr_files_sha256_parity."""
    adr_gov = manifest.get("adr_governance", {})
    adrs = adr_gov.get("adrs", [])

    madr_errors: list[str] = []
    hash_errors: list[str] = []
    verified_hashes = 0

    if not isinstance(adrs, list) or len(adrs) != 12:
        count_str = str(len(adrs)) if isinstance(adrs, list) else type(adrs).__name__
        madr_errors.append(f"expected exactly 12 ADRs, got {count_str}")
        hash_errors.append("cannot verify 12/12 ADR SHA-256 parity without 12 ADR entries")
        return (
            ("adr_12_bounded_bijection_and_madr4", False, "; ".join(madr_errors)),
            ("adr_files_sha256_parity", False, "; ".join(hash_errors)),
        )

    observed_pairs = [(str(a.get("id")), str(a.get("layer"))) for a in adrs if isinstance(a, dict)]
    if observed_pairs != EXPECTED_ADR_BIJECTION:
        madr_errors.append(
            f"bijection mismatch: observed={observed_pairs} expected={EXPECTED_ADR_BIJECTION}"
        )

    if adr_gov.get("standard") != "MADR 4.0.0":
        madr_errors.append(f"adr_governance.standard={adr_gov.get('standard')!r} != 'MADR 4.0.0'")
    if adr_gov.get("adr_directory") != "docs/adrs":
        madr_errors.append(
            f"adr_governance.adr_directory={adr_gov.get('adr_directory')!r} != 'docs/adrs'"
        )
    if adr_gov.get("bounded_max_count") != 12:
        madr_errors.append(
            f"adr_governance.bounded_max_count={adr_gov.get('bounded_max_count')!r} != 12"
        )
    if adr_gov.get("required_frontmatter_keys") != REQUIRED_FRONTMATTER_KEYS:
        madr_errors.append(
            "adr_governance.required_frontmatter_keys does not match canonical 7 MADR keys"
        )
    if adr_gov.get("required_madr4_headings") != REQUIRED_MADR4_HEADINGS:
        madr_errors.append(
            "adr_governance.required_madr4_headings does not match canonical 9 MADR 4.0 headings"
        )

    adr_dir = repo_root / "docs" / "adrs"
    disk_adr_files = (
        sorted(p.relative_to(repo_root).as_posix() for p in adr_dir.glob("ADR-*.md"))
        if adr_dir.is_dir()
        else []
    )
    manifest_adr_files = sorted(str(a.get("file", "")) for a in adrs if isinstance(a, dict))
    if disk_adr_files != manifest_adr_files:
        extra_disk = sorted(set(disk_adr_files) - set(manifest_adr_files))
        missing_disk = sorted(set(manifest_adr_files) - set(disk_adr_files))
        madr_errors.append(
            f"docs/adrs disk-set mismatch (bounded 12-ADR invariant): "
            f"extra_on_disk={extra_disk}, missing_on_disk={missing_disk}"
        )

    for entry in adrs:
        if not isinstance(entry, dict):
            madr_errors.append("non-object ADR entry")
            hash_errors.append("non-object ADR entry")
            continue
        aid = str(entry.get("id", ""))
        layer = str(entry.get("layer", ""))
        rel_file = str(entry.get("file", ""))
        expected_date = str(entry.get("date", ""))
        recorded_sha = str(entry.get("sha256", ""))

        adr_path = resolve_safe_repo_path(repo_root, rel_file)
        if adr_path is None or not adr_path.is_file():
            madr_errors.append(f"{aid}: missing or unsafe file path {rel_file!r} under {repo_root}")
            hash_errors.append(f"{aid}: file missing ({rel_file!r})")
            continue

        live_sha = compute_file_sha256(adr_path)
        if not SHA256_RE.match(recorded_sha) or live_sha != recorded_sha:
            hash_errors.append(
                f"{aid} ({rel_file}): recorded={recorded_sha!r} != live={live_sha!r}"
            )
        else:
            verified_hashes += 1

        text = adr_path.read_text(encoding="utf-8")
        fm, fm_err = parse_yaml_frontmatter(text)
        if fm is None:
            madr_errors.append(f"{aid}: {fm_err}")
            continue

        for req_k in REQUIRED_FRONTMATTER_KEYS:
            val = fm.get(req_k)
            if val is None or (isinstance(val, (str, list)) and len(val) == 0):
                madr_errors.append(f"{aid}: missing/empty frontmatter key '{req_k}'")

        if fm.get("id") != aid:
            madr_errors.append(f"{aid}: frontmatter id={fm.get('id')!r} != {aid!r}")
        if fm.get("layer") != layer:
            madr_errors.append(f"{aid}: frontmatter layer={fm.get('layer')!r} != {layer!r}")
        if fm.get("status") != "accepted":
            madr_errors.append(f"{aid}: frontmatter status={fm.get('status')!r} != 'accepted'")
        if fm.get("date") != expected_date:
            madr_errors.append(f"{aid}: frontmatter date={fm.get('date')!r} != {expected_date!r}")

        stripped_lines = [ln.strip() for ln in text.splitlines()]
        h1_prefix = f"# {aid}:"
        if not any(ln.startswith(h1_prefix) for ln in stripped_lines):
            madr_errors.append(f"{aid}: missing H1 starting with {h1_prefix!r}")

        last_pos = -1
        for heading in REQUIRED_MADR4_HEADINGS:
            try:
                pos = stripped_lines.index(heading)
            except ValueError:
                madr_errors.append(f"{aid}: missing required MADR 4.0 heading {heading!r}")
                continue
            if pos < last_pos:
                madr_errors.append(f"{aid}: MADR 4.0 heading out of order: {heading!r}")
            last_pos = pos

    madr_ok = len(madr_errors) == 0
    hash_ok = len(hash_errors) == 0 and verified_hashes == 12
    return (
        (
            "adr_12_bounded_bijection_and_madr4",
            madr_ok,
            "12/12 bounded MADR 4.0.0 ADRs (ADR-0001 META + ADR-0002..0012 <-> L0..L10), "
            "frontmatter & 9 headings verified"
            if madr_ok
            else "; ".join(madr_errors),
        ),
        (
            "adr_files_sha256_parity",
            hash_ok,
            "12/12 ADR markdown files verified byte-for-byte SHA-256 parity"
            if hash_ok
            else "; ".join(hash_errors),
        ),
    )


def check_repo_hygiene_ratchet(repo_root: Path) -> tuple[str, bool, str]:
    """Gate [15] repo_hygiene_and_anti_bloat_ratchet."""
    errors: list[str] = []

    # 1. AGENTS.md <= 45 lines and <= 1,600 chars
    agents_md = repo_root / "AGENTS.md"
    agents_lines = 0
    agents_chars = 0
    if not agents_md.is_file():
        errors.append("AGENTS.md missing at repo root")
    else:
        agents_text = agents_md.read_text(encoding="utf-8")
        agents_lines = len(agents_text.splitlines())
        agents_chars = len(agents_text)
        if agents_lines > AGENTS_MD_MAX_LINES:
            errors.append(f"AGENTS.md has {agents_lines} lines > {AGENTS_MD_MAX_LINES}")
        if agents_chars > AGENTS_MD_MAX_CHARS:
            errors.append(f"AGENTS.md has {agents_chars} chars > {AGENTS_MD_MAX_CHARS}")

    # 2. Every .agents/skills/*/SKILL.md has valid frontmatter, name==folder, description <= 1,024 chars
    skills_dir = repo_root / ".agents" / "skills"
    skill_files = sorted(skills_dir.glob("*/SKILL.md")) if skills_dir.is_dir() else []
    if not skill_files:
        errors.append("no .agents/skills/*/SKILL.md found")
    for sf in skill_files:
        fm, fm_err = parse_yaml_frontmatter(sf.read_text(encoding="utf-8"))
        if fm is None:
            errors.append(f"{sf.relative_to(repo_root)}: {fm_err}")
            continue
        name = fm.get("name")
        desc = fm.get("description")
        if name != sf.parent.name:
            errors.append(
                f"{sf.relative_to(repo_root)}: frontmatter name={name!r} != dir {sf.parent.name!r}"
            )
        if not isinstance(desc, str) or not desc.strip():
            errors.append(f"{sf.relative_to(repo_root)}: missing/empty description")
        elif len(desc) > SKILL_DESC_MAX_CHARS:
            errors.append(
                f"{sf.relative_to(repo_root)}: description length {len(desc)} > {SKILL_DESC_MAX_CHARS}"
            )

    # 3. Every .agents/rules/*.md has snake_case trigger: and size <= 24,000 bytes
    rules_dir = repo_root / ".agents" / "rules"
    rule_files = sorted(rules_dir.glob("*.md")) if rules_dir.is_dir() else []
    if not rule_files:
        errors.append("no .agents/rules/*.md found")
    for rf in rule_files:
        size_bytes = rf.stat().st_size
        if size_bytes > RULE_FILE_MAX_BYTES:
            errors.append(
                f"{rf.relative_to(repo_root)}: size {size_bytes}B > {RULE_FILE_MAX_BYTES}B"
            )
        fm, fm_err = parse_yaml_frontmatter(rf.read_text(encoding="utf-8"))
        if fm is None:
            errors.append(f"{rf.relative_to(repo_root)}: {fm_err}")
            continue
        trigger = fm.get("trigger")
        if not isinstance(trigger, str) or trigger not in VALID_RULE_TRIGGERS:
            errors.append(
                f"{rf.relative_to(repo_root)}: invalid/non-snake_case trigger={trigger!r} "
                f"(expected one of {sorted(VALID_RULE_TRIGGERS)})"
            )

    # 4. .agents/hooks.json parses cleanly as JSON object
    hooks_json = repo_root / ".agents" / "hooks.json"
    if not hooks_json.is_file():
        errors.append(".agents/hooks.json missing")
    else:
        try:
            hooks_obj = json.loads(hooks_json.read_text(encoding="utf-8"))
            if not isinstance(hooks_obj, dict) or not hooks_obj:
                errors.append(".agents/hooks.json must be a non-empty JSON object")
        except json.JSONDecodeError as exc:
            errors.append(f".agents/hooks.json invalid JSON: {exc}")

    # 5. Zero unexpanded tilde deny rules across explicit non-secret owned .agents JSON allowlist
    for rel_json in OWNED_AGENTS_JSON_FILES:
        jf = resolve_safe_repo_path(repo_root, rel_json)
        if jf is None or not jf.is_file() or _is_secret_path(jf):
            errors.append(f"missing or forbidden owned config {rel_json!r}")
            continue
        raw_text = jf.read_text(encoding="utf-8")
        if "(~/" in raw_text:
            errors.append(f"{rel_json}: contains unexpanded tilde rule '(~/'")

    # 6. Programmatic SLOC caps (thin-adapter hooks <= 220 SLOC; workflow <= 300; governance verifiers scoped explicitly)
    sloc_summary: list[str] = []
    for rel_py, max_sloc, role in RUNTIME_SLOC_CAPS:
        pf = resolve_safe_repo_path(repo_root, rel_py)
        if pf is None or not pf.is_file():
            errors.append(f"missing runtime Python file for SLOC check: {rel_py!r}")
            continue
        sloc = _count_python_sloc(pf)
        sloc_summary.append(f"{pf.name}={sloc}/{max_sloc}")
        if sloc > max_sloc:
            errors.append(f"{rel_py} ({role}): {sloc} SLOC exceeds cap {max_sloc}")

    ok = len(errors) == 0
    return (
        "repo_hygiene_and_anti_bloat_ratchet",
        ok,
        f"AGENTS.md ({agents_lines}L/{agents_chars}c), {len(skill_files)} skill(s) <=1024c, "
        f"{len(rule_files)} rule(s) snake_case <=24KB, .agents/hooks.json valid, "
        f"0 tilde deny rules ({len(OWNED_AGENTS_JSON_FILES)} owned JSONs), "
        f"SLOC ok ({', '.join(sloc_summary)})"
        if ok
        else "; ".join(errors),
    )


def _collect_nav_targets(node: Any) -> list[str]:
    targets: list[str] = []
    if isinstance(node, str):
        targets.append(node)
    elif isinstance(node, list):
        for item in node:
            targets.extend(_collect_nav_targets(item))
    elif isinstance(node, dict):
        for val in node.values():
            targets.extend(_collect_nav_targets(val))
    return targets


def check_upstream_registry_and_map_parity(
    manifest: dict[str, Any],
    repo_root: Path,
) -> tuple[str, bool, str]:
    """Gate [16] upstream_registry_and_map_parity."""
    errors: list[str] = []

    reg_entries = manifest.get("clean_install_registry", {}).get("entries", [])
    manifest_layers_by_id: dict[str, str] = {}
    manifest_entries_by_id: dict[str, dict[str, Any]] = {}
    if isinstance(reg_entries, list):
        for entry in reg_entries:
            if isinstance(entry, dict) and entry.get("id"):
                wid = str(entry["id"])
                manifest_layers_by_id[wid] = str(entry.get("layer", ""))
                manifest_entries_by_id[wid] = entry
                icmd = str(entry.get("install_command", "")).strip()
                if icmd:
                    sh_err = _check_install_command_shell_hygiene(icmd)
                    if sh_err is not None:
                        errors.append(f"clean_install_registry ({wid}) install_command: {sh_err}")

    # 1. UPSTREAM.md 1:1 parity with manifest clean_install_registry (layer, pinned_version, URL, SPDX)
    upstream_md = repo_root / "UPSTREAM.md"
    upstream_layers_by_id: dict[str, str] = {}
    if not upstream_md.is_file():
        errors.append("UPSTREAM.md missing at repo root")
    else:
        for lineno, raw_line in enumerate(
            upstream_md.read_text(encoding="utf-8").splitlines(), start=1
        ):
            stripped = raw_line.strip()
            if not stripped.startswith("| **L"):
                continue
            match = UPSTREAM_ROW_RE.match(stripped)
            if not match:
                errors.append(f"UPSTREAM.md:{lineno}: malformed layer table row")
                continue
            layer, winner_id, url, spdx, pinned_version, role = match.groups()
            spdx_clean = spdx.strip()
            pver_clean = pinned_version.strip()
            if winner_id in upstream_layers_by_id:
                errors.append(f"UPSTREAM.md:{lineno}: duplicate winner id {winner_id!r}")
                continue
            if not HTTPS_RE.match(url):
                errors.append(f"UPSTREAM.md:{lineno}: invalid HTTPS URL {url!r}")
            if spdx_clean not in VALID_SPDX_LICENSES:
                errors.append(
                    f"UPSTREAM.md:{lineno}: unrecognized SPDX license {spdx_clean!r} for {winner_id!r}"
                )
            if winner_id == "l4_orca_cli" and spdx_clean != "MIT":
                errors.append(
                    f"UPSTREAM.md:{lineno}: l4_orca_cli SPDX must be 'MIT', got {spdx_clean!r}"
                )
            if not pver_clean or PLACEHOLDER_RE.search(pver_clean):
                errors.append(f"UPSTREAM.md:{lineno}: unpinned/placeholder version {pver_clean!r}")
            if not role.strip():
                errors.append(f"UPSTREAM.md:{lineno}: empty role for {winner_id!r}")
            upstream_layers_by_id[winner_id] = layer
            if winner_id in manifest_entries_by_id:
                m_entry = manifest_entries_by_id[winner_id]
                m_ver = str(m_entry.get("pinned_version", "")).strip()
                m_url = str(m_entry.get("official_url", "")).strip()
                if pver_clean != m_ver:
                    errors.append(
                        f"UPSTREAM.md:{lineno} version drift for {winner_id!r}: "
                        f"UPSTREAM.md={pver_clean!r} != manifest={m_ver!r}"
                    )
                if url != m_url:
                    errors.append(
                        f"UPSTREAM.md:{lineno} URL drift for {winner_id!r}: "
                        f"UPSTREAM.md={url!r} != manifest={m_url!r}"
                    )

        missing_in_upstream = sorted(set(manifest_layers_by_id) - set(upstream_layers_by_id))
        extra_in_upstream = sorted(set(upstream_layers_by_id) - set(manifest_layers_by_id))
        if missing_in_upstream:
            errors.append(f"UPSTREAM.md missing manifest winner IDs: {missing_in_upstream}")
        if extra_in_upstream:
            errors.append(f"UPSTREAM.md contains undocumented winner IDs: {extra_in_upstream}")
        for wid, expected_layer in manifest_layers_by_id.items():
            obs_layer = upstream_layers_by_id.get(wid)
            if obs_layer is not None and obs_layer != expected_layer:
                errors.append(
                    f"UPSTREAM.md layer mismatch for {wid!r}: {obs_layer!r} != {expected_layer!r}"
                )

    # 2. upstream-map.toml 1:1 bijection with all runtime .py files under scripts/, workflows/, .agents/scripts/
    discovered_py: set[str] = set()
    for rel_dir in RUNTIME_PY_DIRS:
        target_dir = repo_root / rel_dir
        if target_dir.is_dir():
            for py_file in sorted(target_dir.rglob("*.py")):
                if py_file.name == "__init__.py":
                    continue
                discovered_py.add(py_file.relative_to(repo_root).as_posix())

    upstream_map_path = repo_root / "upstream-map.toml"
    mapped_py: list[str] = []
    if not upstream_map_path.is_file():
        errors.append("upstream-map.toml missing at repo root")
    else:
        try:
            map_data = tomllib.loads(upstream_map_path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            errors.append(f"upstream-map.toml invalid TOML: {exc}")
            map_data = {}
        adapters = map_data.get("adapters")
        if not isinstance(adapters, list) or not adapters:
            errors.append("upstream-map.toml missing non-empty [[adapters]] table array")
        else:
            seen_paths: set[str] = set()
            for idx, entry in enumerate(adapters):
                if not isinstance(entry, dict):
                    errors.append(f"upstream-map.toml adapters[{idx}]: not a table")
                    continue
                rel_path = str(entry.get("path", "")).strip()
                layer = str(entry.get("layer", "")).strip()
                adr = str(entry.get("adr", "")).strip()
                winners = entry.get("upstream_winners")
                contract = str(entry.get("upstream_contract", "")).strip()
                boundary = str(entry.get("adapter_boundary", "")).strip()
                non_dup = str(entry.get("non_duplication_proof", "")).strip()
                verify_cmd = str(entry.get("verification_command", "")).strip()

                resolved = resolve_safe_repo_path(repo_root, rel_path)
                if resolved is None or not resolved.is_file():
                    errors.append(
                        f"upstream-map.toml adapters[{idx}]: missing/unsafe path {rel_path!r}"
                    )
                elif rel_path in seen_paths:
                    errors.append(f"upstream-map.toml adapters[{idx}]: duplicate path {rel_path!r}")
                else:
                    seen_paths.add(rel_path)
                    mapped_py.append(rel_path)

                if layer not in EXPECTED_LAYERS:
                    errors.append(f"upstream-map.toml ({rel_path}): invalid layer {layer!r}")
                if adr not in VALID_ADR_IDS:
                    errors.append(f"upstream-map.toml ({rel_path}): invalid adr {adr!r}")
                if not isinstance(winners, list) or not winners:
                    errors.append(f"upstream-map.toml ({rel_path}): missing/empty upstream_winners")
                else:
                    for wid in winners:
                        if not isinstance(wid, str) or wid not in manifest_layers_by_id:
                            errors.append(
                                f"upstream-map.toml ({rel_path}): unknown upstream winner {wid!r}"
                            )
                if not HTTPS_RE.match(contract):
                    errors.append(
                        f"upstream-map.toml ({rel_path}): invalid upstream_contract {contract!r}"
                    )
                if not boundary or not non_dup or not verify_cmd:
                    errors.append(
                        f"upstream-map.toml ({rel_path}): missing adapter_boundary, "
                        "non_duplication_proof, or verification_command"
                    )

            unmapped_py = sorted(discovered_py - seen_paths)
            extra_mapped = sorted(seen_paths - discovered_py)
            if unmapped_py:
                errors.append(f"runtime .py files missing from upstream-map.toml: {unmapped_py}")
            if extra_mapped:
                errors.append(f"upstream-map.toml paths outside runtime .py set: {extra_mapped}")

    ok = len(errors) == 0
    return (
        "upstream_registry_and_map_parity",
        ok,
        f"UPSTREAM.md {len(upstream_layers_by_id)}/{len(manifest_layers_by_id)} manifest winners "
        f"(SPDX + HTTPS verified); upstream-map.toml {len(mapped_py)}/{len(discovered_py)} "
        "runtime .py adapters exact 1:1 bijection"
        if ok
        else "; ".join(errors),
    )


def _parse_orca_inline_string(raw_val: str) -> tuple[str | None, str | None]:
    """Parse an inline YAML scalar and require a valid non-empty string."""
    s = raw_val.strip()
    if not s or s.startswith("#"):
        return (None, "empty value")
    if s[0] in {'"', "'"}:
        quote = s[0]
        chars: list[str] = []
        idx = 1
        closed = False
        while idx < len(s):
            ch = s[idx]
            if quote == '"' and ch == "\\" and idx + 1 < len(s):
                chars.append(s[idx + 1])
                idx += 2
                continue
            if quote == "'" and ch == "'" and idx + 1 < len(s) and s[idx + 1] == "'":
                chars.append("'")
                idx += 2
                continue
            if ch == quote:
                closed = True
                idx += 1
                break
            chars.append(ch)
            idx += 1
        if not closed:
            return (None, "unterminated quoted string")
        trailing = s[idx:].strip()
        if trailing and not trailing.startswith("#"):
            return (None, f"unexpected trailing content {trailing!r}")
        inner = "".join(chars).strip()
        if not inner:
            return (None, "empty string")
        return (inner, None)
    val = re.split(r"\s+#", s, maxsplit=1)[0].strip()
    if not val:
        return (None, "empty value")
    if val.startswith(("[", "{", "-", "!", "&", "*")):
        return (None, f"non-string YAML value {val!r}")
    if val.lower() in YAML_NON_STRING_LITERALS or YAML_NUMBER_RE.match(val):
        return (None, f"non-string YAML scalar {val!r}")
    return (val, None)


def _parse_orca_inline_list(raw_val: str) -> tuple[list[str] | None, str | None]:
    """Parse an inline YAML flow sequence `[a, b]` of non-empty strings."""
    s = raw_val.strip()
    if not s.startswith("["):
        return (None, "expected '['")
    parts: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    idx, closed = 1, False
    while idx < len(s):
        ch = s[idx]
        if quote:
            buf.append(ch)
            is_esc = (quote == '"' and ch == "\\") or (
                quote == "'" and ch == "'" and idx + 1 < len(s) and s[idx + 1] == "'"
            )
            if is_esc and idx + 1 < len(s):
                buf.append(s[idx + 1])
                idx += 2
                continue
            if ch == quote:
                quote = None
        elif ch in {'"', "'"}:
            quote = ch
            buf.append(ch)
        elif ch == ",":
            parts.append("".join(buf))
            buf = []
        elif ch == "]":
            closed, idx = True, idx + 1
            break
        else:
            buf.append(ch)
        idx += 1
    if not closed or quote is not None:
        return (None, "unterminated inline list")
    trailing = s[idx:].strip()
    if trailing and not trailing.startswith("#"):
        return (None, f"unexpected trailing content {trailing!r}")
    tail = "".join(buf)
    if not parts and not tail.strip():
        return ([], None)
    if tail.strip() or not parts:
        parts.append(tail)
    out: list[str] = []
    for raw_item in parts:
        ival, ierr = _parse_orca_inline_string(raw_item)
        if ierr is not None or ival is None:
            return (None, f"invalid list item ({ierr})")
        out.append(ival)
    return (out, None)


ORCA_KEY_LINE_RE = re.compile(r"""^(['"]?)([A-Za-z0-9_-]+)\1\s*:(?:\s+(.*)|\s*)$""")


def _load_orca_yaml_pyyaml(orca_text: str) -> tuple[bool, Any, list[str]]:
    """Parse orca.yaml via PyYAML SafeLoader + duplicate-key detection when available."""
    try:
        yaml_mod = importlib.import_module("yaml")
        yaml_resolver = importlib.import_module("yaml.resolver")
    except ModuleNotFoundError:
        return (False, None, [])
    dup_errors: list[str] = []
    strict_loader = type("_StrictOrcaYamlLoader", (yaml_mod.SafeLoader,), {})

    def _construct_unique(loader: Any, node: Any, deep: bool = False) -> dict[Any, Any]:
        mapping: dict[Any, Any] = {}
        for key_node, val_node in node.value:
            key = loader.construct_object(key_node, deep=deep)
            if key in mapping:
                scope = "top-level key" if key_node.start_mark.column == 0 else "scripts subkey"
                dup_errors.append(
                    f"orca.yaml:{key_node.start_mark.line + 1}: duplicate {scope} {key!r}"
                )
            mapping[key] = loader.construct_object(val_node, deep=deep)
        return mapping

    strict_loader.add_constructor(yaml_resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique)
    try:
        return (True, yaml_mod.load(orca_text, Loader=strict_loader), dup_errors)
    except Exception as exc:
        return (True, None, [f"orca.yaml: invalid YAML syntax ({exc})"])


def _load_orca_yaml_stdlib(orca_text: str) -> tuple[dict[str, Any], list[str]]:
    """Strict stdlib YAML block-mapping parser enforcing sibling indentation and duplicate bans."""
    doc: dict[str, Any] = {}
    errors: list[str] = []
    current_top: str | None = None
    nested_indent: dict[str, int] = {}
    active_block: tuple[str, str, int, int | None] | None = None
    active_list: tuple[str, str, int] | None = None
    block_lines: dict[tuple[str, str], list[str]] = {}

    for lineno, raw_line in enumerate(orca_text.splitlines(), start=1):
        if "\t" in raw_line:
            errors.append(f"orca.yaml:{lineno}: tab indentation is invalid YAML")
            continue
        stripped, indent = raw_line.strip(), len(raw_line) - len(raw_line.lstrip(" "))
        if active_block is not None:
            bparent, bkey, bindent, bmin = active_block
            if not stripped:
                continue
            if indent > bindent:
                if bmin is not None and indent < bmin:
                    errors.append(
                        f"orca.yaml:{lineno}: {bparent}.{bkey} block indent {indent} < {bmin}"
                    )
                block_lines[(bparent, bkey)].append(raw_line[bindent + 1 :])
                continue
            active_block = None
        if not stripped or stripped.startswith("#"):
            continue
        if active_list is not None:
            lparent, lkey, lindent = active_list
            if (
                indent > lindent
                and stripped.startswith("-")
                and (len(stripped) == 1 or stripped[1] == " ")
            ):
                ival, ierr = _parse_orca_inline_string(stripped[1:])
                if ierr is not None or ival is None:
                    errors.append(
                        f"orca.yaml:{lineno}: {lparent}.{lkey} item requires string ({ierr})"
                    )
                else:
                    doc[lparent][lkey].append(ival)
                continue
            active_list = None
        if indent == 0:
            m_top = ORCA_KEY_LINE_RE.match(raw_line)
            if not m_top:
                errors.append(f"orca.yaml:{lineno}: unparseable top-level key")
                current_top = None
                continue
            key, rest = m_top.group(2), m_top.group(3) or ""
            if key in doc:
                errors.append(f"orca.yaml:{lineno}: duplicate top-level key {key!r}")
            current_top = key
            if key in {"scripts", "worktree"}:
                rest_clean = re.split(r"(?:^|\s+)#", rest.strip(), maxsplit=1)[0].strip()
                if rest_clean == "{}":
                    doc.setdefault(key, {})
                elif rest_clean:
                    errors.append(
                        f"orca.yaml:{lineno}: {key} must be a YAML mapping, not {rest_clean!r}"
                    )
                    doc.setdefault(key, rest_clean)
                else:
                    doc.setdefault(key, {})
            else:
                val, verr = _parse_orca_inline_string(rest)
                if verr is not None or val is None:
                    if key == "setupAgentStartupPolicy":
                        errors.append(
                            f"orca.yaml:{lineno}: setupAgentStartupPolicy requires string ({verr})"
                        )
                    doc.setdefault(key, None)
                else:
                    doc.setdefault(key, val)
        elif current_top not in {"scripts", "worktree"}:
            errors.append(
                f"orca.yaml:{lineno}: unexpected indented content under {current_top or 'root'}"
            )
        elif not isinstance(doc.get(current_top), dict):
            errors.append(f"orca.yaml:{lineno}: {current_top} is not a YAML mapping")
        else:
            expected_indent = nested_indent.setdefault(current_top, indent)
            if indent != expected_indent:
                errors.append(
                    f"orca.yaml:{lineno}: inconsistent sibling indentation under {current_top} "
                    f"(got {indent}, expected {expected_indent})"
                )
                continue
            m_sub = ORCA_KEY_LINE_RE.match(raw_line[indent:])
            if not m_sub:
                errors.append(f"orca.yaml:{lineno}: invalid entry under {current_top} mapping")
                continue
            skey, srest = m_sub.group(2), m_sub.group(3) or ""
            target_map = doc[current_top]
            if skey in target_map:
                errors.append(f"orca.yaml:{lineno}: duplicate {current_top} subkey {skey!r}")
            srest_nc = re.split(r"(?:^|\s+)#", srest.strip(), maxsplit=1)[0].strip()
            if (
                current_top == "worktree"
                and skey == "sharedDirectories"
                and (srest_nc == "" or srest.lstrip().startswith("["))
            ):
                if srest_nc == "":
                    target_map.setdefault(skey, [])
                    active_list = (current_top, skey, indent)
                else:
                    lval, lerr = _parse_orca_inline_list(srest)
                    if lerr is not None or lval is None:
                        errors.append(f"orca.yaml:{lineno}: worktree.sharedDirectories ({lerr})")
                        target_map.setdefault(skey, None)
                    else:
                        target_map.setdefault(skey, lval)
            elif YAML_BLOCK_SCALAR_RE.match(srest_nc):
                digits = "".join(ch for ch in srest_nc if ch.isdigit())
                active_block = (current_top, skey, indent, indent + int(digits) if digits else None)
                block_lines[(current_top, skey)] = []
                target_map.setdefault(skey, "")
            else:
                sval, serr = _parse_orca_inline_string(srest)
                if serr is not None or sval is None:
                    errors.append(
                        f"orca.yaml:{lineno}: {current_top}.{skey} requires string ({serr})"
                    )
                    target_map.setdefault(skey, None)
                else:
                    target_map.setdefault(skey, sval)

    for (bparent, bkey), lines in block_lines.items():
        joined = "\n".join(lines).strip()
        if joined:
            doc[bparent][bkey] = joined
        else:
            errors.append(f"orca.yaml: {bparent}.{bkey} block scalar is empty")
    return (doc, errors)


def _is_valid_orca_shared_dir(raw: object) -> bool:
    """Match Orca 1.4.285 worktree.sharedDirectories safe relative path contract."""
    if not isinstance(raw, str) or not raw.strip():
        return False
    norm = raw.strip().replace("\\", "/").removeprefix("./").rstrip("/")
    if not norm or norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
        return False
    return not any(seg in {"", ".", "..", ".git"} for seg in norm.split("/"))


def _validate_orca_yaml_doc(doc: Any, errors: list[str]) -> list[str]:
    """Validate parsed orca.yaml mapping against strict 3-key + type + duplicate invariants."""
    if not isinstance(doc, dict) or not doc:
        return errors or ["orca.yaml declares no valid top-level mapping"]
    for key in doc:
        if key == "defaultTabs":
            errors.append("orca.yaml must not declare forbidden 'defaultTabs:' key")
        elif key not in ORCA_ALLOWED_TOP_KEYS:
            errors.append(
                f"orca.yaml: unknown top-level key {key!r} (allowed: {sorted(ORCA_ALLOWED_TOP_KEYS)})"
            )
    if "setupAgentStartupPolicy" not in doc:
        errors.append("orca.yaml: missing required lifecycle key 'setupAgentStartupPolicy'")
    else:
        pval = doc["setupAgentStartupPolicy"]
        if not isinstance(pval, str) or not pval.strip():
            if not any("setupAgentStartupPolicy" in e for e in errors):
                errors.append("orca.yaml: setupAgentStartupPolicy requires a non-empty string")
        elif pval not in ORCA_ALLOWED_STARTUP_POLICIES:
            errors.append(
                f"orca.yaml: invalid setupAgentStartupPolicy {pval!r} "
                f"(allowed: {sorted(ORCA_ALLOWED_STARTUP_POLICIES)})"
            )
    scripts_val = doc.get("scripts")
    if "scripts" not in doc:
        errors.append("orca.yaml: missing required top-level key 'scripts'")
    elif not isinstance(scripts_val, dict):
        if not any("scripts must be a YAML mapping" in e for e in errors):
            errors.append("orca.yaml: scripts must be a YAML mapping")
    else:
        for skey in scripts_val:
            if skey not in ORCA_ALLOWED_SCRIPT_KEYS:
                errors.append(
                    f"orca.yaml: unknown scripts subkey {skey!r} (allowed: {sorted(ORCA_ALLOWED_SCRIPT_KEYS)})"
                )
        for req_skey in sorted(ORCA_ALLOWED_SCRIPT_KEYS):
            if req_skey not in scripts_val:
                errors.append(f"orca.yaml: missing required lifecycle key 'scripts.{req_skey}'")
            elif not isinstance(scripts_val[req_skey], str) or not scripts_val[req_skey].strip():
                if not any(f"scripts.{req_skey}" in e for e in errors):
                    errors.append(f"orca.yaml: scripts.{req_skey} requires a non-empty string")
    if "worktree" in doc:
        wt_val = doc["worktree"]
        if not isinstance(wt_val, dict):
            if not any("worktree must be a YAML mapping" in e for e in errors):
                errors.append("orca.yaml: worktree must be a YAML mapping")
        else:
            for wkey, wval in wt_val.items():
                if wkey not in ORCA_ALLOWED_WORKTREE_KEYS:
                    errors.append(
                        f"orca.yaml: unknown worktree subkey {wkey!r} "
                        f"(allowed: {sorted(ORCA_ALLOWED_WORKTREE_KEYS)})"
                    )
                elif (
                    not isinstance(wval, list)
                    or len(wval) > 100
                    or not all(_is_valid_orca_shared_dir(item) for item in wval)
                ):
                    errors.append(
                        "orca.yaml: worktree.sharedDirectories must be a list of <=100 safe relative paths"
                    )
    return errors


def _validate_orca_yaml(orca_text: str) -> list[str]:
    """Validate minimal upstream-parsed orca.yaml lifecycle keys, structure, types, and duplicates."""
    if not orca_text.strip():
        return ["orca.yaml is empty"]
    used_pyyaml, doc, parse_errors = _load_orca_yaml_pyyaml(orca_text)
    if not used_pyyaml:
        doc, parse_errors = _load_orca_yaml_stdlib(orca_text)
    return _validate_orca_yaml_doc(doc, parse_errors)


def check_repo_scaffolding_and_portal_integrity(repo_root: Path) -> tuple[str, bool, str]:
    """Gate [17] repo_scaffolding_and_portal_integrity."""
    errors: list[str] = []

    for rel_file in REQUIRED_REPO_SCAFFOLDING_FILES:
        resolved = resolve_safe_repo_path(repo_root, rel_file)
        if resolved is None or not resolved.is_file():
            errors.append(f"missing required repo scaffolding file {rel_file!r}")

    check_sh = repo_root / "scripts" / "check.sh"
    if check_sh.is_file() and not os.access(check_sh, os.X_OK):
        errors.append("scripts/check.sh is not executable (+x required)")

    gitleaks_toml = repo_root / ".gitleaks.toml"
    if gitleaks_toml.is_file():
        try:
            tomllib.loads(gitleaks_toml.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            errors.append(f".gitleaks.toml invalid TOML: {exc}")

    orca_yaml = repo_root / "orca.yaml"
    if orca_yaml.is_file():
        errors.extend(_validate_orca_yaml(orca_yaml.read_text(encoding="utf-8")))

    nav_targets: list[str] = []
    zensical_toml = repo_root / "zensical.toml"
    if zensical_toml.is_file():
        try:
            zdata = tomllib.loads(zensical_toml.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            errors.append(f"zensical.toml invalid TOML: {exc}")
            zdata = {}
        project = zdata.get("project", {})
        if not isinstance(project, dict):
            errors.append("zensical.toml missing [project] table")
        else:
            docs_dir = str(project.get("docs_dir", "docs")).strip()
            nav = project.get("nav")
            if not isinstance(nav, list) or not nav:
                errors.append("zensical.toml missing non-empty project.nav list")
            else:
                nav_targets = _collect_nav_targets(nav)
                if not nav_targets:
                    errors.append("zensical.toml project.nav resolved 0 document paths")
                for target in nav_targets:
                    doc_rel = f"{docs_dir}/{target}"
                    doc_path = resolve_safe_repo_path(repo_root, doc_rel)
                    if doc_path is None or not doc_path.is_file():
                        errors.append(f"zensical.toml nav target missing on disk: {doc_rel!r}")

    workflow_files: list[Path] = []
    workflows_dir = repo_root / ".github" / "workflows"
    if workflows_dir.is_dir():
        workflow_files = sorted(
            p for p in workflows_dir.iterdir() if p.is_file() and p.suffix in {".yml", ".yaml"}
        )
    if not workflow_files:
        errors.append("no .github/workflows/*.yml files found")
    else:
        for wf_path in workflow_files:
            wf_rel = wf_path.relative_to(repo_root).as_posix()
            wf_lines = wf_path.read_text(encoding="utf-8").splitlines()
            has_harden_runner = False
            for lineno, raw_line in enumerate(wf_lines, start=1):
                stripped = raw_line.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                code_part = raw_line.split("#", 1)[0]
                match = WORKFLOW_USES_RE.match(code_part)
                if not match:
                    continue
                target = match.group(1).strip().strip('"').strip("'")
                if HARDEN_RUNNER_RE.match(target):
                    has_harden_runner = True
                if target.startswith("./"):
                    continue
                if target.startswith("docker://"):
                    if not DOCKER_SHA_PIN_RE.match(target):
                        errors.append(
                            f"{wf_rel}:{lineno}: docker uses target {target!r} must pin @sha256:"
                        )
                    continue
                if not WORKFLOW_SHA_PIN_RE.match(target):
                    errors.append(
                        f"{wf_rel}:{lineno}: unpinned uses target {target!r} (40-char SHA required)"
                    )
            if not has_harden_runner:
                errors.append(
                    f"{wf_rel}: missing active 40-char SHA-pinned step-security/harden-runner"
                )

    ok = len(errors) == 0
    return (
        "repo_scaffolding_and_portal_integrity",
        ok,
        f"{len(REQUIRED_REPO_SCAFFOLDING_FILES)}/{len(REQUIRED_REPO_SCAFFOLDING_FILES)} "
        "repo scaffolding & GitHub governance files present, scripts/check.sh executable, "
        ".gitleaks.toml valid, orca.yaml clean (no defaultTabs), "
        f"{len(workflow_files)}/{len(workflow_files)} workflows 40-char SHA-pinned + harden-runner, "
        f"zensical.toml {len(nav_targets)}/{len(nav_targets)} nav docs verified"
        if ok
        else "; ".join(errors),
    )


def check_agy_practice_plugin_and_zero_wrapper_contract(
    repo_root: Path,
) -> tuple[str, bool, str]:
    """Gate [18] agy_practice_plugin_and_zero_wrapper_contract."""
    errors: list[str] = []
    plugin_root = repo_root / PLUGIN_ROOT_REL

    # 18.1 Plugin manifest schema & metadata contract
    plugin_json_path = plugin_root / "plugin.json"
    if not plugin_json_path.is_file():
        errors.append(f"missing {PLUGIN_ROOT_REL}/plugin.json")
        plugin_meta: dict[str, Any] = {}
    else:
        try:
            raw_meta = json.loads(plugin_json_path.read_text(encoding="utf-8"))
            if not isinstance(raw_meta, dict):
                errors.append(f"{PLUGIN_ROOT_REL}/plugin.json must be a JSON object")
                plugin_meta = {}
            else:
                plugin_meta = raw_meta
        except json.JSONDecodeError as exc:
            errors.append(f"{PLUGIN_ROOT_REL}/plugin.json invalid JSON: {exc}")
            plugin_meta = {}

    if plugin_meta:
        unknown_keys = sorted(set(plugin_meta) - PLUGIN_ALLOWED_KEYS)
        if unknown_keys:
            errors.append(f"{PLUGIN_ROOT_REL}/plugin.json has unknown keys: {unknown_keys}")
        if plugin_meta.get("$schema") != "https://antigravity.google/schemas/v1/plugin.json":
            errors.append(
                f"{PLUGIN_ROOT_REL}/plugin.json $schema must be "
                "'https://antigravity.google/schemas/v1/plugin.json'"
            )
        pname = str(plugin_meta.get("name", ""))
        if not PLUGIN_NAME_RE.match(pname):
            errors.append(f"{PLUGIN_ROOT_REL}/plugin.json invalid kebab-case name {pname!r}")
        if any(pname.startswith(prefix) for prefix in PLUGIN_FORBIDDEN_BRAND_PREFIXES):
            errors.append(f"{PLUGIN_ROOT_REL}/plugin.json name {pname!r} uses forbidden prefix")
        dname = str(plugin_meta.get("displayName", ""))
        if not dname:
            errors.append(f"{PLUGIN_ROOT_REL}/plugin.json missing displayName")
        else:
            dlow = dname.lower()
            if any(dlow.startswith(prefix) for prefix in PLUGIN_FORBIDDEN_BRAND_PREFIXES):
                errors.append(
                    f"{PLUGIN_ROOT_REL}/plugin.json displayName {dname!r} uses forbidden prefix"
                )
            if dlow.endswith("plugin") or dlow.endswith("mcp"):
                errors.append(
                    f"{PLUGIN_ROOT_REL}/plugin.json displayName {dname!r} uses forbidden suffix"
                )
        repo_url = plugin_meta.get("repository")
        if not isinstance(repo_url, str) or not HTTPS_RE.match(repo_url):
            errors.append(f"{PLUGIN_ROOT_REL}/plugin.json repository must be a plain HTTPS string")
        logo_rel = str(plugin_meta.get("logo", ""))
        logo_path = resolve_safe_repo_path(plugin_root, logo_rel)
        if not logo_rel or logo_path is None or not logo_path.is_file():
            errors.append(f"{PLUGIN_ROOT_REL}/plugin.json missing bundled logo {logo_rel!r}")
        prompts = plugin_meta.get("suggestedPrompts")
        if (
            not isinstance(prompts, list)
            or not (1 <= len(prompts) <= 3)
            or not all(isinstance(p, str) and p.strip() for p in prompts)
        ):
            errors.append(
                f"{PLUGIN_ROOT_REL}/plugin.json suggestedPrompts must have 1..3 non-empty strings"
            )

    if not (plugin_root / "README.md").is_file():
        errors.append(f"missing {PLUGIN_ROOT_REL}/README.md")

    # 18.2 Strict native layout & zero shadow / always-on files
    for forbidden_rel in PLUGIN_FORBIDDEN_SHADOW_PATHS:
        if (plugin_root / forbidden_rel).exists():
            errors.append(f"{PLUGIN_ROOT_REL}/{forbidden_rel} is forbidden in native AGY plugin")

    # 18.3 Opt-in root hooks.json contract & executable ./scripts/*.py
    hooks_path = plugin_root / "hooks.json"
    hook_group_count = 0
    if not hooks_path.is_file():
        errors.append(f"missing root {PLUGIN_ROOT_REL}/hooks.json")
    else:
        try:
            hooks_data = json.loads(hooks_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"{PLUGIN_ROOT_REL}/hooks.json invalid JSON: {exc}")
            hooks_data = {}
        if not isinstance(hooks_data, dict) or not hooks_data:
            errors.append(f"{PLUGIN_ROOT_REL}/hooks.json must be a non-empty JSON object")
        else:
            hook_group_count = len(hooks_data)
            for gname, gbody in hooks_data.items():
                if not isinstance(gbody, dict):
                    errors.append(f"{PLUGIN_ROOT_REL}/hooks.json group {gname!r} must be an object")
                    continue
                if gbody.get("enabled") is not False:
                    errors.append(
                        f"{PLUGIN_ROOT_REL}/hooks.json group {gname!r} must ship opt-in "
                        '("enabled": false) to avoid global hook collisions'
                    )
            for _path, text in _walk_strings(hooks_data, "hooks"):
                for sm in re.finditer(r"\./(scripts/[A-Za-z0-9_.-]+\.py)\b", text):
                    script_rel = sm.group(1)
                    sp = resolve_safe_repo_path(plugin_root, script_rel)
                    if sp is None or not sp.is_file():
                        errors.append(
                            f"{PLUGIN_ROOT_REL}/hooks.json references missing {script_rel!r}"
                        )
                    elif not os.access(sp, os.X_OK):
                        errors.append(
                            f"{PLUGIN_ROOT_REL}/{script_rel} must be executable (chmod 0755)"
                        )

    # 18.4 Progressive rules, Grade-A skills & least-privilege read-only subagents
    rdir, sdir, adir = plugin_root / "rules", plugin_root / "skills", plugin_root / "agents"
    plugin_rules = sorted(rdir.glob("*.md")) if rdir.is_dir() else []
    if not plugin_rules:
        errors.append(f"no progressive rules found under {PLUGIN_ROOT_REL}/rules/*.md")
    for rf in plugin_rules:
        rel, rtext = rf.relative_to(repo_root), rf.read_text(encoding="utf-8")
        if rf.stat().st_size > RULE_FILE_MAX_BYTES:
            errors.append(f"{rel}: exceeds {RULE_FILE_MAX_BYTES}B")
        if HTML_COMMENT_RE.search(rtext):
            errors.append(f"{rel}: contains HTML comment")
        fm, fm_err = parse_yaml_frontmatter(rtext)
        if fm is None:
            errors.append(f"{rel}: {fm_err}")
            continue
        trig = fm.get("trigger")
        if not isinstance(trig, str) or trig not in PLUGIN_ALLOWED_RULE_TRIGGERS:
            errors.append(f"{rel}: invalid progressive trigger={trig!r}")
        if trig == "glob" and not (isinstance(g := fm.get("globs"), str) and g.strip()):
            errors.append(f"{rel}: trigger=glob requires comma-separated string 'globs:'")

    plugin_skills = sorted(sdir.glob("*/SKILL.md")) if sdir.is_dir() else []
    if not plugin_skills:
        errors.append(f"no skills found under {PLUGIN_ROOT_REL}/skills/*/SKILL.md")
    plugin_skill_evals: list[Path] = []
    for sf in plugin_skills:
        rel, stext = sf.relative_to(repo_root), sf.read_text(encoding="utf-8")
        if sf.stat().st_size >= RULE_FILE_MAX_BYTES:
            errors.append(f"{rel}: exceeds 24,000B body cap")
        if HTML_COMMENT_RE.search(stext):
            errors.append(f"{rel}: contains HTML comment")
        fm, fm_err = parse_yaml_frontmatter(stext)
        if fm is None:
            errors.append(f"{rel}: {fm_err}")
            continue
        if fm.get("name") != sf.parent.name:
            errors.append(f"{rel}: name != folder {sf.parent.name!r}")
        desc = fm.get("description")
        if not isinstance(desc, str) or not desc.strip() or len(desc) > SKILL_DESC_MAX_CHARS:
            errors.append(f"{rel}: description invalid or >1024c")
        evals_json = sf.parent / "evals" / "evals.json"
        if evals_json.is_file():
            plugin_skill_evals.append(evals_json)
            erel = evals_json.relative_to(repo_root)
            try:
                edata = json.loads(evals_json.read_text(encoding="utf-8"))
                cases = edata.get("evals") if isinstance(edata, dict) else None
                if not isinstance(edata, dict) or edata.get("skill_name") != sf.parent.name:
                    errors.append(f"{erel}: skill_name != {sf.parent.name!r}")
                elif not isinstance(cases, list) or len(cases) < 10:
                    errors.append(f"{erel}: requires >=10 canonical eval cases")
                elif not any(
                    isinstance(c, dict)
                    and (c.get("should_trigger") is False or c.get("expected_skill") is None)
                    for c in cases
                ):
                    errors.append(f"{erel}: requires >=1 negative trigger case")
            except json.JSONDecodeError as exc:
                errors.append(f"{erel}: invalid JSON ({exc})")

    plugin_agents = sorted(adir.glob("*.md")) if adir.is_dir() else []
    if not plugin_agents:
        errors.append(f"no subagents found under {PLUGIN_ROOT_REL}/agents/*.md")
    for af in plugin_agents:
        rel = af.relative_to(repo_root)
        fm, fm_err = parse_yaml_frontmatter(af.read_text(encoding="utf-8"))
        if fm is None:
            errors.append(f"{rel}: {fm_err}")
            continue
        if RETIRING_NOV30_RE.search(str(fm.get("model", ""))):
            errors.append(f"{rel}: retiring model {fm['model']!r}")
        if str(fm.get("subagent", "")).lower() != "true":
            errors.append(f"{rel}: must set subagent: true")
        if str(fm.get("mainAgent", "")).lower() != "false":
            errors.append(f"{rel}: must set mainAgent: false")
        cep = str(fm.get("commandExecutionPolicy", ""))
        if cep not in {"off", "sandbox"}:
            errors.append(f"{rel}: commandExecutionPolicy={cep!r} must be off|sandbox")
        if str(fm.get("inheritMcp", "")).lower() != "false":
            errors.append(f"{rel}: least-privilege subagent must set inheritMcp: false")
        tools = fm.get("tools")
        if not isinstance(tools, list) or not tools:
            errors.append(f"{rel}: missing tools allowlist")
        elif bad_tools := sorted({str(t) for t in tools} - PLUGIN_ALLOWED_AGENT_TOOLS):
            errors.append(f"{rel}: disallowed/write tools in verification subagent: {bad_tools}")

    # 18.5 Zero-duplication byte-for-byte SHA-256 parity across all 8 synced pairs
    parity_ok_count = 0
    for src_rel, dst_rel in PLUGIN_SYNC_PAIRS:
        src_p = resolve_safe_repo_path(repo_root, src_rel)
        dst_p = resolve_safe_repo_path(repo_root, dst_rel)
        if src_p is None or not src_p.is_file():
            errors.append(f"missing canonical source for plugin sync: {src_rel!r}")
        elif dst_p is None or not dst_p.is_file():
            errors.append(f"missing synced plugin copy: {dst_rel!r}")
        elif compute_file_sha256(src_p) != compute_file_sha256(dst_p):
            errors.append(f"byte-parity drift: {src_rel!r} != {dst_rel!r} (run 'make sync-plugin')")
        else:
            parity_ok_count += 1

    # 18.6 Zero-wrapper daemon invariant & explicit non-secret owned plugin file scan
    plugin_cfg_rels = "plugin.json hooks.json templates/handoff_packet.schema.json templates/permissions.baseline.json templates/sidecar.scheduled.json templates/sidecar.relay.json workflows/workflow.json".split()
    for rel_cfg in (
        *"pyproject.toml mise.toml orca.yaml".split(),
        *OWNED_AGENTS_JSON_FILES,
        *(f"{PLUGIN_ROOT_REL}/{r}" for r in plugin_cfg_rels),
    ):
        wp = resolve_safe_repo_path(repo_root, rel_cfg)
        if wp is None or not wp.is_file() or _is_secret_path(wp):
            continue
        wtext = wp.read_text(encoding="utf-8", errors="ignore")
        rel_w = wp.relative_to(repo_root)
        if wmatch := BANNED_WRAPPER_RE.search(wtext):
            errors.append(f"{rel_w}: banned meta-harness wrapper reference {wmatch.group(0)!r}")
        if eref := _find_excluded_harness_ref(wtext, is_mise=wp.name == "mise.toml"):
            errors.append(
                f"{rel_w}: excluded standalone peer harness reference {eref!r} "
                "(see runtime_convergence_rationale)"
            )

    extra_plugin_rels = "README.md assets/logo.svg scripts/pre_tool_fail_closed.py scripts/cross_session_hooks.py workflows/sota_convergence_audit.py skills/tracker-design/assets/tracker.html".split()
    resources = "references/dispatch.md scripts/dispatch_route.py scripts/seal_checkpoint.py"
    extra_plugin_rels.extend(f"skills/cross-session-handoff/{rel}" for rel in resources.split())
    owned_plugin_files = [*plugin_rules, *plugin_skills, *plugin_skill_evals, *plugin_agents]
    for rel in (*plugin_cfg_rels, *extra_plugin_rels):
        path = resolve_safe_repo_path(plugin_root, rel)
        if path is None or path != plugin_root / rel or not path.is_file() or _is_secret_path(path):
            errors.append(f"{PLUGIN_ROOT_REL}/{rel}: missing or unsafe bundled file")
        else:
            owned_plugin_files.append(path)
    for pf in owned_plugin_files:
        if not _is_secret_path(pf) and WORKSTATION_PATH_RE.search(pf.read_text("utf-8", "ignore")):
            errors.append(f"{pf.relative_to(repo_root)}: contains workstation/brain path leak")

    if not (repo_root / "docs" / FULL_LANDSCAPE_DOC_TARGET).is_file():
        errors.append(f"missing docs/{FULL_LANDSCAPE_DOC_TARGET}")
    if (zensical_toml := repo_root / "zensical.toml").is_file():
        try:
            zdata = tomllib.loads(zensical_toml.read_text(encoding="utf-8"))
            nav = _collect_nav_targets(zdata.get("project", {}).get("nav", []))
            if FULL_LANDSCAPE_DOC_TARGET not in nav:
                errors.append(f"zensical.toml nav missing {FULL_LANDSCAPE_DOC_TARGET!r}")
        except tomllib.TOMLDecodeError:
            pass  # Reported by Gate [17]

    ok = len(errors) == 0
    return (
        "agy_practice_plugin_and_zero_wrapper_contract",
        ok,
        f"plugins/agy-sota-practice valid ({len(plugin_rules)} rules, {len(plugin_skills)} skills, "
        f"{len(plugin_agents)} least-privilege agents, {hook_group_count} opt-in disabled hook groups, "
        f"{parity_ok_count}/{len(PLUGIN_SYNC_PAIRS)} byte-parity synced files, 0 shadow files, "
        "0 banned wrappers, full-landscape guide wired in zensical.toml)"
        if ok
        else "; ".join(errors),
    )


MISE_SPECS = "tasks:bkt:run,run_windows,skip_if,shell,file task_templates:bkt:run,run_windows,skip_if,shell,file hooks:b:run,run_windows,shell,script,scripts shell_alias:bk: wrappers:bk:command tools:k:postinstall,preinstall watch_files::run,shell doctor.checks::run,run_windows,shell daemons::run,init,ready_cmd:command bootstrap.hooks:b:run,run_windows bootstrap.services::command bootstrap.remote.hosts::bootstrap_command bootstrap.compose:::command,engine_command bootstrap.users::shell bootstrap.macos.launchd.agents::program deps::run prepare::run history.reload:b: task_config:s:shell settings:s::unix_default_inline_shell_args,windows_default_inline_shell_args,unix_default_file_shell_args,windows_default_file_shell_args settings.node:s:make".split()


def _split_s(s: str) -> list[str]:
    try:
        return shlex.split(re.sub(r"\\(?![\"'\\$`\s;|&()])", r"\\\\", s))
    except ValueError:
        return s.strip("\"'").split()


def _match_omp_cmd(toks: list[str]) -> str | None:
    i = 0
    while i < len(toks):
        if toks[i] in {"[", "[["}:
            return None
        t = toks[i].strip("\"'()[]{},")
        b = re.split(r"[/\\]", t)[-1].lower()
        if not t or re.match(r"[A-Za-z_]\w*=", t) or (i > 0 and t.startswith("-")):
            i += 1
        elif b in {"env", "exec"}:
            vf = {"-u", "--unset", "-C", "--chdir", "-P", "-a", "--argv0"} if b == "env" else {"-a"}
            j = i + 1
            while j < len(toks) and (o := toks[j].strip("\"'")):
                if o == "--":
                    return _match_omp_cmd(toks[j + 1 :])
                if b == "env" and (o == "--split-string" or re.fullmatch(r"-[iv0]*S", o)):
                    toks, j = [*_split_s(toks[j + 1]), *toks[j + 2 :]] if toks[j + 1 :] else [], 0
                elif b == "env" and o.startswith(("--split-string=", "-S")) and len(o) > 2:
                    toks, j = [*_split_s(o[15 if o.startswith("--") else 2 :]), *toks[j + 1 :]], 0
                elif o.startswith("-"):
                    pat = r"-[iv0]+[uC]" if b == "env" else r"-[cl]+a"
                    j += 2 if o in vf or re.fullmatch(pat, o) else 1
                else:
                    return _match_omp_cmd(toks[j:])
            return None
        elif b in "! command nohup nice sudo xargs if then elif else do while until time".split():
            i += 1
        elif b == "mise" and toks[i + 1 : i + 2] in (["x"], ["exec"]) and "--" in toks[i + 2 :]:
            i = toks.index("--", i + 2) + 1
        elif b in {"cmd", "cmd.exe", "pwsh", "pwsh.exe", "powershell", "powershell.exe"}:
            fl = {"/c", "/k"} if b.startswith("cmd") else {"-c", "-command"}
            j = next((k for k, a in enumerate(toks[i + 1 :], i + 1) if a.lower() in fl), -1)
            return _scan_cmd_val(toks[j + 1 :], True) if j >= 0 else None
        elif b in {"sh", "bash", "zsh", "dash", "ash", "ksh", "fish"}:
            seen_c, j = False, i + 1
            while j < len(toks) and len(toks[j]) > 1 and toks[j][0] in "-+" and toks[j] != "--":
                seen_c |= bool(re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", toks[j]))
                j += 2 if toks[j] in {"-o", "+o"} else 1
            j += toks[j : j + 1] == ["--"]
            return _match_shell_omp(toks[j]) if seen_c and j < len(toks) else None
        else:
            return t if OMP_CMD_RE.match(t) else None
    return None


def _match_shell_omp(cmd: str) -> str | None:
    subs: list[str] = []

    def _unq(m: re.Match[str], dq: bool = False) -> str:
        s, i = m[0], m.lastindex
        if i:
            pat = r'\\([`$"\\])' if dq else r"\\([`$\\])"
            subs.append(re.sub(pat, r"\1", m[i]) if s[0] == "`" else m[i])
            return "x"
        if s[0] == "\\":
            esc = '"\\$`' if dq else "\"'\\$` \t\r;|&()#"
            return "" if s == "\\\n" else s[1] if s[1] in esc else s
        if s[0] == '"':
            return re.sub(_SH_SUB, lambda x: _unq(x, True), s[1:-1])
        if s[:3] == "$((":
            return "x"
        return s[1:-1] if s[0] == "'" else re.sub(r"\\([\s\S])", r"\1", s[2:-1])

    segs: list[list[str]] = [[]]
    for m in re.finditer(_SH_T, cmd):
        if m.lastgroup == "err":
            segs = [seg.split() for seg in SHELL_SEG_RE.split(cmd)]
            break
        if m.lastgroup == "op":
            segs.append([])
        elif m.lastgroup == "w":
            segs[-1].append(re.sub(rf"{_SH_Q}|\\[\s\S]", _unq, m[0]))
    return next((h for sub in subs if (h := _match_shell_omp(sub))), None) or next(
        (h for seg in segs if seg and (h := _match_omp_cmd(seg))), None
    )


def _scan_cmd_val(val: Any, argv: bool = False) -> str | None:
    if isinstance(val, str):
        return _match_shell_omp(val)
    if isinstance(val, dict):
        return _match_shell_omp(r) if isinstance(r := val.get("run"), str) else None
    if isinstance(val, list) and val:
        if argv:
            toks = [str(x) for x in val]
            return _match_shell_omp(toks[0]) if len(toks) == 1 else _match_omp_cmd(toks)
        return next((h for x in val if isinstance(x, str) and (h := _match_shell_omp(x))), None)
    return None


def _walk_mise_toml(data: dict[str, Any]) -> str | None:
    if isinstance(oci := data.get("oci"), dict):
        vec = [
            x
            for v in (oci.get("entrypoint"), oci.get("cmd"))
            for x in (v if isinstance(v, list) else [v] if isinstance(v, str) and v.strip() else ())
        ]
        if h := _scan_cmd_val(vec, True):
            return h
    for spec in MISE_SPECS:
        path, flags, fstr, *av = spec.split(":")
        cur: Any = data
        for seg in path.split("."):
            cur = cur.get(seg) if isinstance(cur, dict) else None
        if not isinstance(cur, (dict, list)):
            continue
        d = isinstance(cur, dict)
        ps = ((None, cur),) if "s" in flags else cur.items() if d else ((None, x) for x in cur)
        flds, aflds = fstr.split(",") if fstr else (), av[0].split(",") if av and av[0] else ()
        for k, val in ps:
            if "k" in flags and isinstance(k, str) and k.casefold() == "omp":
                return k
            for it in val if isinstance(val, list) else (val,):
                if isinstance(it, dict):
                    t = it.get("tools") if "t" in flags else None
                    if h := (
                        next((m for f in flds if (m := _scan_cmd_val(it.get(f)))), None)
                        or next((m for f in aflds if (m := _scan_cmd_val(it.get(f), True))), None)
                        or (_walk_mise_toml({"tools": t}) if isinstance(t, dict) else None)
                    ):
                        return h
                elif "b" in flags and (h := _scan_cmd_val(it)):
                    return h
    return None


def _find_excluded_harness_ref(text: str, *, is_mise: bool = False) -> str | None:
    if m := EXCLUDED_HARNESS_RE.search(text):
        return m.group(0)
    if is_mise:
        try:
            return _walk_mise_toml(tomllib.loads(text))
        except tomllib.TOMLDecodeError:
            pass
    for raw in text.splitlines():
        if not (s := raw.strip()) or s.startswith("#"):
            continue
        if (k := km.group("k") if (km := CFG_PREFIX_RE.match(s)) else None) and k.lower() == "omp":
            return k
        val = (s[km.end() :] if km else s).rstrip(",").strip()
        try:
            obj: Any = json.loads(val) if val[:1] in {'"', "["} else val
        except json.JSONDecodeError:
            obj = val
        if isinstance(obj, str) and obj[:1] == "'" == obj[-1:] and "'" not in obj[1:-1]:
            obj = obj[1:-1]
        if h := _scan_cmd_val(obj, not (is_mise or (k or "").lower() in {"run", "run_windows"})):
            return h
    return None


def _is_valid_https_url(val: Any) -> bool:
    if not isinstance(val, str) or not HTTPS_RE.fullmatch(val):
        return False
    try:
        p = urlparse(val)
        return p.scheme == "https" and bool(p.hostname) and (p.port is None or 1 <= p.port <= 65535)
    except ValueError:
        return False


def _validate_runtime_convergence_rationale(manifest: dict[str, Any]) -> list[str]:
    """Validate symmetric upstream runtime_convergence_rationale (required for v3.4.0+)."""
    ver = _parse_semver_tuple(str(manifest.get("metadata", {}).get("manifest_version", "")))
    if (block := manifest.get("runtime_convergence_rationale")) is None:
        need = ver is not None and ver >= (3, 4, 0)
        return ["manifest_version >= 3.4.0 requires runtime_convergence_rationale"] if need else []
    if not isinstance(block, dict):
        return ["runtime_convergence_rationale must be an object"]
    if not isinstance(decisions := block.get("decisions"), list) or not decisions:
        return ["runtime_convergence_rationale.decisions must be a non-empty list"]
    errors, seen_ids = [], set()
    skeys = "name verified_version verified_date license convergence_rationale".split()
    lkeys = (
        "sota_strengths verified_gaps_or_risks operational_guardrails primary_evidence_urls".split()
    )
    for idx, item in enumerate(decisions):
        if not isinstance(item, dict):
            errors.append(f"runtime_convergence_rationale.decisions[{idx}] must be an object")
            continue
        raw_id = item.get("id")
        rid = raw_id if isinstance(raw_id, str) and re.fullmatch(r"[a-z][a-z0-9_]*", raw_id) else ""
        if not rid or rid in seen_ids:
            errors.append(f"decisions[{idx}]: invalid or duplicate id {raw_id!r}")
        else:
            seen_ids.add(rid)
        if rid == "oh_my_pi" and (
            item.get("taxonomy") != "peer_standalone_harness"
            or item.get("decision") != "defer_exclude"
        ):
            errors.append(
                "oh_my_pi must use taxonomy='peer_standalone_harness' and decision='defer_exclude'"
            )
        for sk in skeys:
            if not (isinstance(item.get(sk), str) and item[sk].strip()):
                errors.append(f"{rid or idx}: {sk} must be a non-whitespace string")
        if not _is_valid_https_url(item.get("upstream_url")):
            errors.append(f"{rid or idx}: upstream_url must be a valid HTTPS URL with hostname")
        for ak in lkeys:
            arr = item.get(ak)
            if not (
                isinstance(arr, list) and arr and all(isinstance(x, str) and x.strip() for x in arr)
            ):
                errors.append(f"{rid or idx}: {ak} must be a non-empty list of non-blank strings")
            elif ak == "primary_evidence_urls" and not all(_is_valid_https_url(x) for x in arr):
                errors.append(f"{rid or idx}: primary_evidence_urls require valid HTTPS hostnames")
    if missing := sorted(REQUIRED_CONVERGENCE_IDS - seen_ids):
        errors.append(f"runtime_convergence_rationale missing required runtime IDs: {missing}")
    return errors


def check_semantic_and_saturation_invariants(
    manifest: dict[str, Any], repo_root: Path
) -> list[tuple[str, bool, str]]:
    """Run all semantic, cryptographic ADR, clean-install, saturation, and repo hygiene checks."""
    checks: list[tuple[str, bool, str]] = []

    # [3] Disjoint L0-L10 layer ownership (0 overlaps)
    layers = manifest.get("layers", [])
    layer_ids = [layer.get("id") for layer in layers if isinstance(layer, dict)]
    layer_names = [layer.get("name") for layer in layers if isinstance(layer, dict)]
    ownership_map: dict[str, str] = {}
    overlaps: list[str] = []
    for layer in layers:
        if not isinstance(layer, dict):
            continue
        lid = str(layer.get("id"))
        for cap in layer.get("owns_exclusively", []):
            if cap in ownership_map:
                overlaps.append(f"'{cap}' claimed by {ownership_map[cap]} and {lid}")
            else:
                ownership_map[cap] = lid
    layers_ok = (
        layer_ids == EXPECTED_LAYERS
        and len(set(layer_names)) == len(EXPECTED_LAYERS)
        and not overlaps
    )
    ok_l = f"11 unique layers L0-L10, {len(ownership_map)} exclusive domains, 0 overlaps"
    lmsg = ok_l if layers_ok else f"ids={layer_ids}, overlaps={overlaps}"
    checks.append(("disjoint_L0_L10_layers", layers_ok, lmsg))

    # [4] Zero retiring Nov 30, 2026 models in active slots (all roots except deprecations_and_sunsets)
    retiring_hits = [
        f"{p} matched {m.group(0)!r}"
        for rk, sec in manifest.items()
        if rk != "deprecations_and_sunsets"
        for p, txt in _walk_strings(sec, f"$.{rk}")
        if (m := RETIRING_NOV30_RE.search(txt))
    ]
    ok_r = "0 retiring Nov 30, 2026 models in active slots (dot/hyphen/underscore normalized)"
    rmsg = "; ".join(retiring_hits) if retiring_hits else ok_r
    checks.append(("zero_retiring_nov30_models_active", not retiring_hits, rmsg))

    # [5] Zero unpinned placeholders (TBD/TODO/FIXME/XXX/PLACEHOLDER/latest) anywhere
    placeholder_hits = [
        f"{p} matched {m.group(0)!r}"
        for p, txt in _walk_strings(manifest, "$")
        if (m := PLACEHOLDER_RE.search(txt))
    ]
    ok_p = "0 TBD/TODO/FIXME/XXX/PLACEHOLDER/latest tokens across entire manifest"
    pmsg = "; ".join(placeholder_hits) if placeholder_hits else ok_p
    checks.append(("zero_unpinned_placeholders", not placeholder_hits, pmsg))

    # [6] All 9 cross-session routing mechanisms present uniquely
    routes = manifest.get("cross_session_routing", {}).get("routes", [])
    route_ids = [r.get("id") for r in routes if isinstance(r, dict)]
    routes_ok = sorted(route_ids) == sorted(EXPECTED_ROUTE_IDS)
    ok_rt = f"All {len(EXPECTED_ROUTE_IDS)} canonical cross-session routes present uniquely"
    rtmsg = ok_rt if routes_ok else f"Found route_ids={route_ids}"
    checks.append(("cross_session_9_routes_complete", routes_ok, rtmsg))

    # [7] Exact 7 compounding flywheel stages in order 1..7 + hard anti-bloat ratchets
    flywheel = manifest.get("compounding_flywheel", {})
    stages = flywheel.get("stages", [])
    stage_ids = [s.get("id") for s in stages if isinstance(s, dict)]
    stage_orders = [s.get("stage_order") for s in stages if isinstance(s, dict)]
    ratchets = flywheel.get("anti_bloat_ratchets", {})
    promo = flywheel.get("promotion_criteria", {})
    mcp_eager = ratchets.get("mcp_eager_max_tools")
    cadence_errors = _validate_multi_hour_cadence(manifest)
    flywheel_ok = (
        stage_ids == EXPECTED_FLYWHEEL_STAGES
        and stage_orders == [1, 2, 3, 4, 5, 6, 7]
        and ratchets.get("rule_file_max_bytes") == 24000
        and ratchets.get("rules_aggregate_budget_tokens") == 20000
        and isinstance(mcp_eager, int)
        and mcp_eager <= 3
        and ratchets.get("delete_to_add_policy") is True
        and ratchets.get("temporal_invalidation_required") is True
        and promo.get("skillevaluator_tier1_min_score", 0) >= 70
        and promo.get("skillevaluator_tier1_max_high_or_critical") == 0
        and promo.get("skillevaluator_tier3_min_per_dimension", 0) >= 0.50
        and promo.get("skillevaluator_tier3_min_skill_lift", 0) >= 0.05
        and len(cadence_errors) == 0
    )
    cadence_obj = flywheel.get("multi_hour_cadence")
    cadence_cycles = cadence_obj.get("cycles") if isinstance(cadence_obj, dict) else None
    cadence_note = (
        f", multi_hour_cadence ({len(cadence_cycles)} cycles, "
        "cross-vendor/cron/allowlist/host-scope verified)"
        if isinstance(cadence_cycles, list)
        else ""
    )
    checks.append(
        (
            "compounding_7_stages_and_ratchets",
            flywheel_ok,
            "7 stages (1..7), promotion gates (T1>=70/0 HIGH+CRIT, T3>=0.50/lift>=0.05), "
            f"ratchets (24KB/20k/<=3 eager/delete-to-add){cadence_note}"
            if flywheel_ok
            else f"stage_ids={stage_ids}, orders={stage_orders}, cadence_errors={cadence_errors}",
        )
    )

    # [8] Security invariants (zero AGY Linux bubblewrap, resolved absolute deny paths, fail-closed)
    sec = manifest.get("security_invariants", {})
    linux_prim = str(sec.get("os_sandbox_primitives", {}).get("linux", ""))
    l0_local = " ".join(layers[0].get("canonical_upstream_local", [])) if layers else ""
    deny_rules = sec.get("standing_deny_rules_baseline", [])
    deny_paths_resolved = bool(deny_rules) and all("(~/" not in str(rule) for rule in deny_rules)
    sec_ok = (
        sec.get("os_sandbox_required") is True
        and sec.get("permission_precedence") == "Deny > Ask > Allow"
        and sec.get("hooks_fail_closed_wrapper_mandatory") is True
        and sec.get("host_verified_facts_mandatory") is True
        and sec.get("zero_committed_secrets") is True
        and deny_paths_resolved
        and manifest.get("cross_session_routing", {})
        .get("security_and_idempotency_invariants", {})
        .get("messages_are_input_never_authority")
        is True
        and "bubblewrap" not in linux_prim.lower()
        and "bubblewrap" not in l0_local.lower()
    )
    checks.append(
        (
            "security_and_sandbox_invariants",
            sec_ok,
            "OS sandbox required (Linux namespaces/macOS Seatbelt/Win AppContainer), "
            "Deny>Ask>Allow, resolved deny paths, fail-closed hooks, host-verified facts, zero secrets"
            if sec_ok
            else "One or more mandatory security invariants failed",
        )
    )

    # [9] AGY surface alignment (5 products, 7 extensions, `agy acp`, non-enterprise standalone IDE)
    surf = manifest.get("surfaces", {})
    exts = surf.get("antigravity_extensions", {}).get("integrations", [])
    ext_ids = {e.get("id") for e in exts if isinstance(e, dict)}
    exp_exts = set("vscode visual_studio jetbrains zed xcode eclipse android_studio".split())
    surf_ok = (
        surf.get("official_product_count") == 5
        and surf.get("antigravity_cli", {}).get("acp_subcommand") == "agy acp"
        and surf.get("antigravity_ide", {}).get("enterprise_supported") is False
        and ext_ids == exp_exts
    )
    checks.append(
        (
            "agy_5_surfaces_7_extensions",
            surf_ok,
            "5 AGY products, 7 IDE extensions, `agy acp`, standalone IDE enterprise_supported=false"
            if surf_ok
            else f"ext_ids={sorted(str(x) for x in ext_ids)}",
        )
    )

    # [11] & [12] ADR 12-file bounded bijection, MADR 4.0.0 structure, and byte-for-byte SHA-256 parity
    checks.extend(check_adr_governance(manifest, repo_root))

    # [13] Clean-install registry coverage across ALL 11 layers L0-L10 with pinned versions & URLs
    reg_entries = manifest.get("clean_install_registry", {}).get("entries", [])
    reg_errors, covered_layers, seen_reg_ids = [], set(), set()
    if not isinstance(reg_entries, list) or not reg_entries:
        reg_errors.append("clean_install_registry.entries is empty")
    else:
        for idx, entry in enumerate(reg_entries):
            if not isinstance(entry, dict):
                reg_errors.append(f"entries[{idx}]: not an object")
                continue
            ks = "id layer pinned_version install_command verify_command official_url".split()
            eid, elayer, pver, icmd, vcmd, url = (str(entry.get(k, "")) for k in ks)
            if not eid or eid in seen_reg_ids:
                reg_errors.append(f"entries[{idx}]: missing or duplicate id {eid!r}")
            else:
                seen_reg_ids.add(eid)
            if elayer in EXPECTED_LAYERS:
                covered_layers.add(elayer)
            else:
                reg_errors.append(f"entries[{idx}] ({eid}): invalid layer {elayer!r}")
            if not pver or PLACEHOLDER_RE.search(pver):
                reg_errors.append(f"entries[{idx}] ({eid}): unpinned/placeholder version {pver!r}")
            if not icmd or PLACEHOLDER_RE.search(icmd):
                reg_errors.append(
                    f"entries[{idx}] ({eid}): missing/unpinned install_command {icmd!r}"
                )
            if not vcmd:
                reg_errors.append(f"entries[{idx}] ({eid}): missing verify_command")
            if not HTTPS_RE.match(url):
                reg_errors.append(f"entries[{idx}] ({eid}): invalid official_url {url!r}")

    if missing_layers := [lid for lid in EXPECTED_LAYERS if lid not in covered_layers]:
        reg_errors.append(f"missing clean-install coverage for layers: {missing_layers}")
    reg_ok = not reg_errors
    checks.append(
        (
            "clean_install_registry_coverage",
            reg_ok,
            f"11/11 layers (L0-L10) covered across {len(seen_reg_ids)} pinned clean-install "
            "upstream entries (0 unpinned/latest)"
            if reg_ok
            else "; ".join(reg_errors),
        )
    )

    # [14] Saturation proof invariants & symmetric runtime convergence rationale (v3.4.0+)
    sat = manifest.get("saturation_proof", {})
    adr_count_actual = len(manifest.get("adr_governance", {}).get("adrs", []))
    rcr_errors = _validate_runtime_convergence_rationale(manifest)
    rcr_block = manifest.get("runtime_convergence_rationale")
    rcr_decs = rcr_block.get("decisions") if isinstance(rcr_block, dict) else None
    rcr_note = (
        f", runtime_convergence_rationale ({len(rcr_decs)} symmetric upstream decisions)"
        if isinstance(rcr_decs, list)
        else ""
    )
    sat_ok = (
        sat.get("saturation_status") == "saturated"
        and sat.get("zero_self_invention_verified") is True
        and sat.get("unresolved_contradictions") == 0 == sat.get("unverified_claims")
        and sat.get("adr_count") == 12 == adr_count_actual
        and sat.get("layer_count") == 11 == len(layers)
        and sat.get("disjoint_overlap_count") == 0 == len(overlaps)
        and sat.get("clean_install_layers_covered") == 11 == len(covered_layers)
        and not rcr_errors
    )
    checks.append(
        (
            "saturation_proof_invariants",
            sat_ok,
            "saturation_status='saturated', zero_self_invention_verified=true, 0 contradictions, "
            f"0 unverified claims, 12/12 ADRs, 11/11 layers, 0 overlaps{rcr_note}"
            if sat_ok
            else f"saturation_proof invariant failed: rcr_errors={rcr_errors}, sat={sat!r}",
        )
    )

    # [15]–[18] Hygiene, upstream provenance, portal integrity & zero-wrapper plugin contract
    checks.extend(
        [
            check_repo_hygiene_ratchet(repo_root),
            check_upstream_registry_and_map_parity(manifest, repo_root),
            check_repo_scaffolding_and_portal_integrity(repo_root),
            check_agy_practice_plugin_and_zero_wrapper_contract(repo_root),
        ]
    )
    return checks


def _verify_manifest_data(
    manifest: dict[str, Any],
    schema: dict[str, Any],
    effective_root: Path,
    manifest_path: Path,
    schema_path: Path,
) -> int:
    schema_draft = schema.get("$schema")
    schema_draft_ok = schema_draft == "https://json-schema.org/draft/2020-12/schema"
    schema_errors = validate_against_schema(manifest, schema, schema)
    semantic_checks = check_semantic_and_saturation_invariants(manifest, effective_root)

    expected_digest, payload_bytes = compute_canonical_digest(manifest)
    integrity = manifest.get("integrity", {})
    recorded_digest = integrity.get("sha256", "")
    seal_ok = (
        integrity.get("algorithm") == "sha256"
        and integrity.get("canonicalization") == "json-utf8-sort-keys-compact"
        and integrity.get("payload_scope") == "root_excluding_integrity_sha256"
        and bool(SHA256_RE.match(str(recorded_digest)))
        and recorded_digest == expected_digest
    )

    # Order 18 gates: [01..02] schema, [03..09] v1 semantic, [10] root SHA-256, [11..18] ADR/registry/hygiene/provenance/portal/plugin gates
    ordered_results: list[tuple[str, bool, str]] = [
        ("schema_draft_2020_12", schema_draft_ok, str(schema_draft)),
        (
            "schema_validation",
            not schema_errors,
            "0 errors" if not schema_errors else f"{len(schema_errors)} errors",
        ),
    ]
    ordered_results.extend(semantic_checks[:7])
    ordered_results.append(
        (
            "sha256_integrity_seal",
            seal_ok,
            f"verified ({payload_bytes} canonical bytes) sha256={expected_digest}"
            if seal_ok
            else f"mismatch recorded={recorded_digest!r} computed={expected_digest!r}",
        )
    )
    ordered_results.extend(semantic_checks[7:])

    print(f"Manifest  : {manifest_path}")
    print(f"Schema    : {schema_path}")
    print(f"Repo Root : {effective_root}")
    passed_count = 0
    for idx, (name, ok, detail) in enumerate(ordered_results, start=1):
        if ok:
            passed_count += 1
        print(f"[{idx:02d}][{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        if name == "schema_validation" and schema_errors:
            for err in schema_errors:
                print(f"  - SCHEMA ERROR: {err}")

    total_checks = len(ordered_results)
    passed = passed_count == total_checks
    print(f"CHECKS    : {passed_count}/{total_checks} passed")
    print(f"RESULT    : {'VERIFIED PASS' if passed else 'VERIFICATION FAILED'}")
    return 0 if passed else 1


def run_verify(manifest_path: Path, schema_path: Path, repo_root: Path | None = None) -> int:
    effective_root = infer_repo_root(manifest_path, repo_root)
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return _verify_manifest_data(manifest, schema, effective_root, manifest_path, schema_path)


def run_seal(manifest_path: Path, schema_path: Path, repo_root: Path | None = None) -> int:
    effective_root = infer_repo_root(manifest_path, repo_root)
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    adr_gov = manifest.get("adr_governance")
    if not isinstance(adr_gov, dict) or not isinstance(adr_gov.get("adrs"), list):
        print("SEAL ERROR: manifest missing 'adr_governance.adrs' list", file=sys.stderr)
        return 1
    for entry in adr_gov["adrs"]:
        if not isinstance(entry, dict):
            print("SEAL ERROR: non-object entry in 'adr_governance.adrs'", file=sys.stderr)
            return 1
        rel_file = str(entry.get("file", ""))
        adr_path = resolve_safe_repo_path(effective_root, rel_file)
        if adr_path is None or not adr_path.is_file():
            print(f"SEAL ERROR: cannot hash {rel_file!r} under {effective_root}", file=sys.stderr)
            return 1
        entry["sha256"] = compute_file_sha256(adr_path)

    if not isinstance(manifest.get("integrity"), dict):
        manifest["integrity"] = {}
    manifest["integrity"].update(
        algorithm="sha256",
        canonicalization="json-utf8-sort-keys-compact",
        payload_scope="root_excluding_integrity_sha256",
    )
    digest, payload_bytes = compute_canonical_digest(manifest)
    manifest["integrity"]["sha256"] = digest

    # Fail-closed: verify full 18/18 candidate in memory BEFORE writing to disk
    if _verify_manifest_data(manifest, schema, effective_root, manifest_path, schema_path) != 0:
        print("SEAL ABORTED: candidate failed verification; disk file untouched.", file=sys.stderr)
        return 1

    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", "utf-8")
    print(
        f"SEALED: {manifest_path} ({payload_bytes} canonical bytes, 12 ADR SHA-256) sha256={digest}"
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Seal and verify SOTA Manifest (18 gates).")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--seal", action="store_true", help="Embed 12 ADR SHA-256s, seal & verify.")
    mode.add_argument("--verify", action="store_true", help="Verify all 18 governance gates.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST, help="Manifest path.")
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA, help="Schema path.")
    parser.add_argument("--repo-root", type=Path, default=None, help="Repository root directory.")
    args = parser.parse_args()
    fn = run_seal if args.seal else run_verify
    return fn(args.manifest, args.schema, args.repo_root)


if __name__ == "__main__":
    sys.exit(main())
