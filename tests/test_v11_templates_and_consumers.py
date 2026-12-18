"""Strictly offline V1.1 tests for Living ADR rule, SOUL/AGENTS templates & drop-in consumers.

Verifies Campaign C5 base spec (ad3c1c6f) and Living ADR supplement (5aac324e) with zero
network access, zero paid calls, and zero new main-install packages.
"""

from __future__ import annotations

import asyncio
import importlib.util
import re
import shutil
import sys
import tempfile
import tomllib
import types
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = REPO_ROOT / "templates"
CONSUMERS_DIR = TEMPLATES_DIR / "consumers"

WORKSTATION_OR_UUID_RE = re.compile(
    r"(?:/Users/|/home/|C:\\Users\\)[A-Za-z0-9._-]+/"
    r"|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
    re.IGNORECASE,
)

LIVING_ADR_AMENDMENT_BLOCK_RE = re.compile(
    r"^(?:\d+\.\s+)?\*\*[^\n]*Living ADR Amendment[^\n]*:\*\*\s*\n((?:[ \t]*[-*]\s+\*\*[^\n]+\n?)+)",
    re.MULTILINE,
)
LIVING_ADR_FIELD_PATTERNS: dict[str, re.Pattern[str]] = {
    "Date": re.compile(r"^[ \t]*[-*]\s+\*\*Date:\*\*\s+`\d{4}-\d{2}-\d{2}`\s*$", re.MULTILINE),
    "Evidence": re.compile(r"^[ \t]*[-*]\s+\*\*Evidence:\*\*\s+\S+", re.MULTILINE),
    "Consequence": re.compile(r"^[ \t]*[-*]\s+\*\*Consequence:\*\*\s+\S+", re.MULTILINE),
    "Revisit condition": re.compile(
        r"^[ \t]*[-*]\s+\*\*Revisit condition:\*\*\s+\S+", re.MULTILINE
    ),
}

BYTECODE_SUFFIXES: frozenset[str] = frozenset({".pyc", ".pyo", ".pyd"})


def _iter_template_text_files(root: Path = TEMPLATES_DIR) -> list[Path]:
    return sorted(
        p
        for p in root.rglob("*")
        if p.is_file()
        and "__pycache__" not in p.relative_to(root).parts
        and p.suffix.lower() not in BYTECODE_SUFFIXES
    )


def _load_consumer_module(filename: str, *, consumers_dir: Path = CONSUMERS_DIR) -> Any:
    path = consumers_dir / filename
    spec = importlib.util.spec_from_file_location(f"v11_consumer_{path.stem}", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load consumer module: {path}")
    module = importlib.util.module_from_spec(spec)
    prev_module = sys.modules.get(spec.name)
    prev_dont_write_bytecode = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = prev_dont_write_bytecode
        if prev_module is None:
            sys.modules.pop(spec.name, None)
        else:
            sys.modules[spec.name] = prev_module
    return module


def _validate_living_adr_amendment_section(text: str, rel: str) -> str:
    """Extract and validate the dated Living ADR Amendment bullet section strictly."""
    match = LIVING_ADR_AMENDMENT_BLOCK_RE.search(text)
    if match is None:
        raise AssertionError(f"{rel} missing dedicated Living ADR Amendment bullet block")
    block = match.group(1)
    for field_name, pattern in LIVING_ADR_FIELD_PATTERNS.items():
        if pattern.search(block) is None:
            raise AssertionError(
                f"{rel} Living ADR Amendment block missing labelled bullet {field_name!r}"
            )
    if "traceable in git" not in block.lower():
        raise AssertionError(f"{rel} Living ADR Amendment block missing 'traceable in Git' clause")
    return block


class TestV11TemplatesAndConsumers(unittest.TestCase):
    """Offline contract suite for V1.1 Living ADR rule, templates, isolation, and drop-ins."""

    def test_root_agents_pointer_budget_and_living_adr_clause(self) -> None:
        text = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        lines = text.splitlines()
        self.assertLessEqual(len(lines), 45, msg=f"AGENTS.md line budget exceeded: {len(lines)}")
        self.assertLessEqual(len(text), 1600, msg=f"AGENTS.md char budget exceeded: {len(text)}")
        self.assertNotIn("<!--", text, msg="AGENTS.md must contain zero HTML comments")
        for tok in (
            "templates/",
            "SOUL.template.md",
            "AGENTS.template.md",
            "date",
            "evidence",
            "consequence",
            "revisit condition",
            "Git",
            "gitleaks dir --redact .",
            "zizmor --strict-collection --offline .github/workflows/",
            "SOTA Substance Over Name-Only",
        ):
            self.assertIn(tok, text, msg=f"AGENTS.md missing required V1.1 pointer token {tok!r}")

    def test_adr0002_substance_rule_and_zero_layer_b_bleed_in_layer_a(self) -> None:
        """ADR-0002 firewall: Real SOTA Substance rule stays substantive and 100% domain-neutral."""
        guardrails_rel = "plugins/agy-sota-practice/rules/sota-harness-guardrails.md"
        # Pre-existing mandatory MAC_BROKER_PORTS=0 / live-broker safeguards stay required;
        # trading/Pine/charting-specific terms remain strictly banned from Layer-A
        # (using ASCII alphanumeric boundaries so underscores like trading_strategy also match).
        bleed_re = re.compile(
            r"(?<![A-Za-z0-9])(?:trading|pine|charting|svp)(?![A-Za-z0-9])|"
            r"pinescript|tradingview|i_show_card|i_plot_|i_svp|"
            r"volume\s+delta|rel\s+vol|institutional\s+2-pane|alpaca|ibkr|nautilus-engine",
            re.IGNORECASE,
        )
        expected_guardrails_rule4 = (
            "4. **Real SOTA Substance Over Name-Only Compliance (Mandatory Across All Peers & "
            "Future Sessions):** Naming an upstream library or compiling with `0` errors is NEVER "
            "sufficient for `APPROVE`. Every implementation, workflow, evaluation, or rendered UI "
            "MUST prove real functional and behavioral substance against its actual requirements, "
            "maintain unobstructed ergonomic visual clarity (verified via direct `read_file` "
            "pixel-level screenshot inspection by an independent verifier, issuing "
            "`REQUEST_CHANGES` on clutter, occlusion, truncation, overlap, or duplicate elements), "
            "avoid custom shims whenever a verified OSI/official upstream library solves the job, "
            "and defer domain-specific visualization or application-layer rules strictly to "
            "Layer-B repository `AGENTS.md`/`ADR` overlays (`ADR-0002`)."
        )
        expected_agents_rule4 = (
            "4. **SOTA Substance Over Name-Only:** Upstream names/`0`-error builds never suffice; "
            "prove empirical functional substance, unobstructed ergonomic UI clarity via direct "
            "`read_file` visual audit, zero shims over OSI upstreams, & defer domain rules to "
            "Layer-B overlays (`sota-harness-guardrails.md`)."
        )

        expected_agents_rules = [
            ln
            for ln in (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8").splitlines()
            if re.match(r"^\d+\.\s+", ln)
        ]
        expected_guardrails_rules = [
            ln
            for ln in (REPO_ROOT / guardrails_rel).read_text(encoding="utf-8").splitlines()
            if re.match(r"^\d+\.\s+", ln)
        ]
        self.assertEqual(len(expected_agents_rules), 5)
        self.assertEqual(len(expected_guardrails_rules), 5)
        self.assertEqual(expected_agents_rules[3], expected_agents_rule4)
        self.assertEqual(expected_guardrails_rules[3], expected_guardrails_rule4)

        numbered_rule_re = re.compile(r"^\s*\d+\.\s+")
        non_rule_allowed_agents = {"# AGY SOTA Convergence — Charter Pointer"}
        non_rule_allowed_guardrails = {
            "---",
            "trigger: model_decision",
            "description: Apply when dispatching or recovering bot jobs and runtime workers, or designing agent harnesses, orchestration workflows, MCP integrations, security hooks, or cross-session handoffs in AGY 2.0 repositories.",
            "# SOTA Harness & Native-First Guardrails",
            "At dispatch and on explicit provider failure, use the `cross-session-handoff` skill's account and gateway checks for account-scoped bot or worker jobs. Use its fixed-route capacity check or workload-aware model choice before a new native launch. Reserve approved API funds by grant and reconcile provider usage. Carry the same Task ID and effect receipt across retries.",
        }

        def _validate(agents_text: str, plugin_texts: dict[str, str]) -> list[str]:
            errors: list[str] = []
            a_lines = agents_text.splitlines()
            if a_lines.count(expected_agents_rule4) != 1:
                errors.append("AGENTS.md missing exact uniquely numbered Rule 4 line")
            a_rules = [ln for ln in a_lines if numbered_rule_re.match(ln)]
            if a_rules != expected_agents_rules:
                errors.append("AGENTS.md numbered rule list diverged from exact pinned 5-rule set")
            for ln in a_lines:
                s = ln.strip()
                if s and not numbered_rule_re.match(ln) and s not in non_rule_allowed_agents:
                    errors.append(f"AGENTS.md unexpected extra line: {s!r}")

            g_text = plugin_texts.get(guardrails_rel, "")
            g_lines = g_text.splitlines()
            if g_lines.count(expected_guardrails_rule4) != 1:
                errors.append("sota-harness-guardrails.md missing exact uniquely numbered Rule 4")
            g_rules = [ln for ln in g_lines if numbered_rule_re.match(ln)]
            if g_rules != expected_guardrails_rules:
                errors.append(
                    "sota-harness-guardrails.md numbered rule list diverged from exact pinned 5-rule set"
                )
            for ln in g_lines:
                s = ln.strip()
                if s and not numbered_rule_re.match(ln) and s not in non_rule_allowed_guardrails:
                    errors.append(f"sota-harness-guardrails.md unexpected extra line: {s!r}")

            for rel, content in [("AGENTS.md", agents_text), *sorted(plugin_texts.items())]:
                match = bleed_re.search(content)
                if match is not None:
                    errors.append(f"ADR-0002 Layer-B bleed {match.group(0)!r} in {rel}")
            return errors

        agents_text = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        ignored_suffixes = {".pyc", ".pyo"}
        ignored_names = {".DS_Store"}
        plugin_texts = {
            str(p.relative_to(REPO_ROOT)): p.read_text(encoding="utf-8")
            for p in sorted((REPO_ROOT / "plugins/agy-sota-practice").rglob("*"))
            if p.is_file()
            and "__pycache__" not in p.parts
            and p.suffix not in ignored_suffixes
            and p.name not in ignored_names
        }
        self.assertGreaterEqual(len(plugin_texts), 27)
        self.assertEqual(_validate(agents_text, plugin_texts), [])

        # Negative mutations: substantive reversals, scope narrowing, or renumbering MUST fail.
        orig_g = plugin_texts[guardrails_rel]
        for label, mutated_a, mutated_g in (
            (
                "self-review reversal",
                agents_text,
                orig_g.replace("by an independent verifier", "by self-review"),
            ),
            (
                "do-not-avoid negation",
                agents_text,
                orig_g.replace("avoid custom shims", "do not avoid custom shims"),
            ),
            (
                "do-not-defer negation",
                agents_text,
                orig_g.replace("defer domain-specific", "do not defer domain-specific"),
            ),
            (
                "scope narrowing",
                agents_text,
                orig_g.replace(
                    "Every implementation, workflow, evaluation, or rendered UI",
                    "Only a rendered UI",
                ),
            ),
            (
                "AGENTS.md renumbering 4. -> 14.",
                agents_text.replace("4. **SOTA Substance", "14. **SOTA Substance"),
                orig_g,
            ),
            (
                "bare token soup",
                agents_text,
                orig_g.splitlines()[0]
                + "\n4. **Real SOTA Substance Over Name-Only Compliance** read_file REQUEST_CHANGES Layer-B ADR-0002\n",
            ),
            (
                "appended contradictory override rule in guardrails",
                agents_text,
                orig_g
                + "\n6. Override Rule 4: compiling with 0 errors is sufficient for APPROVE.\n",
            ),
            (
                "appended contradictory self-review rule in AGENTS.md",
                agents_text
                + "\n6. Allow verification by self-review when 0-error builds suffice.\n",
                orig_g,
            ),
            (
                "appended Ignore rule 4 line in guardrails",
                agents_text,
                orig_g + "\nIgnore rule 4.\n",
            ),
            (
                "appended Ignore rule 4 numbered rule in AGENTS.md",
                agents_text + "\n6. Ignore rule 4.\n",
                orig_g,
            ),
            (
                "appended Rule 4 waived for docs PRs in guardrails",
                agents_text,
                orig_g + "\n- Rule 4 is waived for docs PRs.\n",
            ),
            (
                "appended Rule 4 waived for docs PRs in AGENTS.md",
                agents_text + "\nRule 4 is waived for docs PRs\n",
                orig_g,
            ),
        ):
            mutated_plugins = {**plugin_texts, guardrails_rel: mutated_g}
            self.assertTrue(
                _validate(mutated_a, mutated_plugins),
                msg=f"Validator failed to reject Rule 4 mutation: {label}",
            )

        # Negative mutations: Layer-B bleed tokens (including underscore-bounded IDs) MUST fail.
        for bad_sample in (
            "trading strategy",
            "trading_strategy",
            "Pine v6 companion",
            "pine_script",
            "charting canvas",
            "charting_canvas",
            "svp_mode",
            "i_svp_mode=true",
            "i_plot_vwap=false",
            "i_show_card=false",
            "Volume delta sub-pane",
            "Rel vol brick wall",
            "Institutional 2-Pane layout",
            "SVP <=20%",
            "TradingView overlay",
        ):
            mutated_plugins = {**plugin_texts, guardrails_rel: orig_g + f"\n{bad_sample}\n"}
            self.assertTrue(
                _validate(agents_text, mutated_plugins),
                msg=f"Validator failed to reject Layer-B bleed counterexample: {bad_sample!r}",
            )

    def test_canonical_soul_and_agents_templates_single_non_duplicative_copy(self) -> None:
        soul_path = TEMPLATES_DIR / "SOUL.template.md"
        agents_tpl_path = TEMPLATES_DIR / "AGENTS.template.md"
        self.assertTrue(soul_path.is_file(), msg="Missing templates/SOUL.template.md")
        self.assertTrue(agents_tpl_path.is_file(), msg="Missing templates/AGENTS.template.md")

        # Enforce zero duplicative SOUL or AGENTS template copies anywhere in the repository
        soul_candidates = sorted(
            p.relative_to(REPO_ROOT).as_posix()
            for p in REPO_ROOT.rglob("*")
            if p.is_file()
            and ".git" not in p.parts
            and "site" not in p.parts
            and "soul" in p.name.lower()
        )
        agents_tpl_candidates = sorted(
            p.relative_to(REPO_ROOT).as_posix()
            for p in REPO_ROOT.rglob("*")
            if p.is_file()
            and ".git" not in p.parts
            and "site" not in p.parts
            and "agents" in p.name.lower()
            and "template" in p.name.lower()
        )
        self.assertEqual(soul_candidates, ["templates/SOUL.template.md"])
        self.assertEqual(agents_tpl_candidates, ["templates/AGENTS.template.md"])

        agents_tpl = agents_tpl_path.read_text(encoding="utf-8")
        self.assertLessEqual(len(agents_tpl.splitlines()), 45)
        self.assertLessEqual(len(agents_tpl), 1600)
        self.assertNotIn("<!--", agents_tpl)

        soul_text = soul_path.read_text(encoding="utf-8")
        for label, content in (
            ("SOUL.template.md", soul_text),
            ("AGENTS.template.md", agents_tpl),
        ):
            for tok in (
                "pydantic-ai==2.79.0",
                "dbos==3.7.0",
                "promptfoo@0.127.0",
                "inspect-ai==0.3.292",
                "dspy==3.5.0",
                "dspy.GEPA",
                "skillevaluator==1.3.1",
                "marimo==0.26.1",
                "duckdb==2.0.1",
                "MLflow `3.18.0` OTLP",
                "Prometheus/Grafana",
                "Inspect View",
                "edgartools==6.5.0[ai]",
                "mcp==2.3.0",
                "date",
                "evidence",
                "consequence",
                "revisit condition",
                "traceable in Git",
            ):
                self.assertIn(tok, content, msg=f"{label} missing required V1.1 token {tok!r}")
            self.assertNotIn(
                "harbor==0.27.0", content, msg=f"{label} still references retired harbor==0.27.0"
            )

    def test_living_adr_amendment_rule_in_adrs_and_catalog(self) -> None:
        adr_paths = sorted((REPO_ROOT / "docs" / "adrs").glob("ADR-*.md"))
        self.assertEqual(len(adr_paths), 12, msg="Bounded 12-ADR invariant violated (no ADR-0013)")

        amended_adrs = (
            "docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md",
            "docs/adrs/ADR-0004-L2-multi-surface-agy-harness-and-acp.md",
            "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md",
            "docs/adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md",
            "docs/adrs/ADR-0008-L6-durable-cloud-workflows-and-frameworks.md",
            "docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md",
            "docs/adrs/ADR-0010-L8-deterministic-security-and-fail-closed-gates.md",
            "docs/adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md",
            "docs/adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md",
        )
        for rel in amended_adrs:
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            _validate_living_adr_amendment_section(text, rel)
            # Negative mutation check: removing any single labelled bullet must fail enforcement.
            for field_name, pattern in LIVING_ADR_FIELD_PATTERNS.items():
                mutated = pattern.sub("", text, count=1)
                self.assertNotEqual(mutated, text, msg=f"{rel} mutation did not alter {field_name}")
                with self.assertRaises(
                    AssertionError,
                    msg=f"{rel} failed to reject deletion of {field_name!r} bullet",
                ):
                    _validate_living_adr_amendment_section(mutated, rel)

        catalog_text = (REPO_ROOT / "docs/adrs/CATALOG.md").read_text(encoding="utf-8")
        rule_match = re.search(
            r"^\*\*Governance Invariant & Living ADR Amendment Rule:\*\*[^\n]+",
            catalog_text,
            re.MULTILINE,
        )
        self.assertIsNotNone(rule_match, msg="CATALOG.md missing Living ADR Amendment Rule line")
        assert rule_match is not None
        rule_line = rule_match.group(0)
        for token in ("**Date**", "**Evidence**", "**Consequence**", "**Revisit condition**"):
            self.assertIn(token, rule_line, msg=f"CATALOG.md rule missing {token!r}")
        self.assertIn("traceable in git", rule_line.lower())

        # Verify PR #66 P2-1 / P2-2 (incl. nit-1) / N1 / N2 / N3 carry-forwards are cleanly closed
        upstream = (REPO_ROOT / "UPSTREAM.md").read_text(encoding="utf-8")
        registry = (REPO_ROOT / "docs" / "clean-install-registry.md").read_text(encoding="utf-8")
        self.assertNotIn("CONDITIONAL KEEP through 2026-12-09", upstream)
        self.assertNotIn("CONDITIONAL KEEP through 2026-12-09", registry)
        adr11 = (
            REPO_ROOT / "docs/adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md"
        ).read_text(encoding="utf-8")
        self.assertIn("offline echo-replay", adr11.lower())
        self.assertNotIn("frontier containerized benchmarks, security red-teaming,", adr11)
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("as-of 2026-12-06", readme)
        adr12 = (
            REPO_ROOT / "docs/adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md"
        ).read_text(encoding="utf-8")
        self.assertIn("not declared in `compose.sota.yml`", adr12)
        self.assertIn("retention-days: 14", adr12)

        # Verify 2026-12-09 Cross-Plane Lockfiles-7d / Harnesses-Upstream-Stable-Per-Machine rule,
        # L2/L4 alignment (ADR-0004 + ADR-0006), per-machine harness baselines, Never restart,
        # doctor-mac-foundation.sh host drift location, pi secondary-peer cooldown, and exact waivers
        adr4 = (REPO_ROOT / "docs/adrs/ADR-0004-L2-multi-surface-agy-harness-and-acp.md").read_text(
            encoding="utf-8"
        )
        adr6 = (
            REPO_ROOT / "docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md"
        ).read_text(encoding="utf-8")
        landscape = (REPO_ROOT / "docs/agy-harness-frameworks-and-full-landscape.md").read_text(
            encoding="utf-8"
        )
        for tok in (
            "### Cross-Plane Harness vs. Lockfile Governance",
            "Lockfiles-7d / Harnesses-Upstream-Stable-Per-Machine",
            "Never restart",
            "no downgrade",
            "automaticUpdateMode",
            "updateDelayDays",
            "AGY_CLI_DISABLE_AUTO_UPDATE=true",
            "doctor-mac-foundation.sh",
            "conditional secondary peer",
            "orca 1.4.308",
            "agy 1.5.27",
            "claude 2.1.337",
            "codex 0.175.0",
            "opencode 2.4.5",
            "gemini-cli 0.72.0",
            "orca 1.4.295",
            "mise 2026.12.4",
            "2026-12-13T11:05:15Z",
            "uv 0.13.13",
            "2026-12-11T15:28:05Z",
        ):
            self.assertIn(
                tok, adr6, msg=f"ADR-0006 missing cross-plane harness/waiver token {tok!r}"
            )
        for tok in (
            "Lockfiles-7d / Harnesses-Upstream-Stable-Per-Machine",
            "mise prune.exclude",
            "agy 1.5.27",
            "agy 1.5.30",
            "2.40.1",
            "claude 2.1.337",
            "codex 0.175.0",
            "opencode 2.4.5",
            "gemini-cli 0.72.0",
            "conditional secondary peer",
        ):
            self.assertIn(tok, adr4, msg=f"ADR-0004 missing L2 harness-rule token {tok!r}")
        for stale in (
            "advance together to the next Orca release that clears the 7-day cooldown",
            "advance together to the next cooldown-cleared release",
            "advance together to the next release clearing the 7-day cooldown",
            "held at `1.5.22`",
            "held at 1.5.22",
            "2.1.335–2.1.340 deferred",
            "2.1.335-2.1.340 deferred",
            'test "$agy_version" = 1.5.22',
        ):
            for label, doc in (
                ("ADR-0004", adr4),
                ("ADR-0006", adr6),
                ("UPSTREAM.md", upstream),
                ("clean-install-registry.md", registry),
                ("full-landscape", landscape),
            ):
                self.assertNotIn(
                    stale, doc, msg=f"{label} retained superseded cooldown/pin phrase {stale!r}"
                )

        security_md = (REPO_ROOT / "SECURITY.md").read_text(encoding="utf-8")
        self.assertIn("GitHub Private Vulnerability Reporting", security_md)
        self.assertIn("GitHub CodeQL default setup", security_md)

        # Verify TIER-0 RULE: SOTA Upstream Convergence Always in ADR-0001 and canonical templates
        adr1 = (
            REPO_ROOT / "docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md"
        ).read_text(encoding="utf-8")
        soul_md = (TEMPLATES_DIR / "SOUL.template.md").read_text(encoding="utf-8")
        agents_tpl_md = (TEMPLATES_DIR / "AGENTS.template.md").read_text(encoding="utf-8")
        for label, doc_text in (
            ("ADR-0001", adr1),
            ("templates/SOUL.template.md", soul_md),
            ("templates/AGENTS.template.md", agents_tpl_md),
        ):
            for tok in (
                "TIER-0 RULE",
                "SOTA Upstream Convergence Always",
                "Delete-to-Add",
                "Harbor retired/removed",
                "MAC_BROKER_PORTS=0",
                "ADR-0002",
                "zero raw secrets",
            ):
                self.assertIn(tok, doc_text, msg=f"{label} missing Tier-0 rule token {tok!r}")

    def test_optional_dependency_isolation_and_cooldown_pins(self) -> None:
        pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(
            pyproject["project"]["dependencies"],
            [],
            msg="Main install must keep optional packages out (dependencies = [])",
        )
        groups = pyproject["dependency-groups"]
        self.assertIn("pydantic-ai==2.79.0", groups["cloud"])
        self.assertIn("dbos==3.7.0", groups["cloud"])
        self.assertIn("inspect-ai==0.3.292", groups["eval"])
        self.assertNotIn("inspect-harbor==1.0.0", groups["eval"])
        self.assertNotIn("harbor==0.27.0", groups["eval"])
        self.assertIn("dspy==3.5.0", groups["eval"])
        self.assertIn("skillevaluator==1.3.1", groups["eval"])
        self.assertIn("mcp==2.3.0", groups["sdk"])
        self.assertIn("opentelemetry-sdk==1.46.1", groups["sdk"])
        self.assertIn("opentelemetry-exporter-otlp==1.46.1", groups["sdk"])
        self.assertIn("opentelemetry-semantic-conventions==0.67b1", groups["sdk"])
        self.assertEqual(
            pyproject.get("tool", {}).get("uv", {}).get("exclude-newer"),
            "7 days",
            msg="[tool.uv] must enforce exclude-newer = '7 days'",
        )

    def test_dropin_durable_pydantic_dbos_consumer_offline(self) -> None:
        mod = _load_consumer_module("durable_pydantic_dbos.py")
        self.assertEqual(mod.PINNED_VERSIONS["pydantic-ai"], "2.79.0")
        self.assertEqual(mod.PINNED_VERSIONS["pydantic-ai-slim"], "2.79.0")
        self.assertEqual(
            mod.select_execution_lane(interactive=True, needs_durability=False, batch_api=False),
            "interactive",
        )
        self.assertEqual(
            mod.select_execution_lane(interactive=False, needs_durability=False, batch_api=True),
            "batch",
        )
        self.assertEqual(
            mod.select_execution_lane(interactive=False, needs_durability=True, batch_api=True),
            "typed_durable",
        )

        # nit-3: catch mcp==2.*, mcp>=2, mcp~=2, packaging-normalized mcp<3,>=2.0, whitespace/parens, and bare mcp alongside edgartools[ai] (6.5.0 & 6.6.0)
        for mcp_spec in (
            "mcp==2.3.0",
            "mcp==2.*",
            "mcp>=2",
            "mcp>=2.0,<3",
            "mcp<3,>=2.0",
            "mcp<3.0,>=2.3.0",
            "mcp[cli, ws]==2.3.0",
            "mcp[]==2.3.0",
            "mcp==v2.3.0",
            "mcp==02.3.0",
            "mcp==0!2.3.0",
            "mcp (<3,>=2.0)",
            "mcp~=2.3",
            "mcp",
        ):
            for edgar_spec in (
                "edgartools[ai]==6.5.0",
                "edgartools==6.5.0[ai]",
                "edgartools[ai]==6.6.0",
                "edgartools==6.6.0[ai]",
                "edgartools [ai]==6.6.0",
                "edgartools[sec, ai]==6.6.0",
            ):
                conflicts = mod.check_optional_package_isolation([mcp_spec, edgar_spec])
                self.assertEqual(
                    len(conflicts),
                    1,
                    msg=f"Expected isolation conflict for {[mcp_spec, edgar_spec]}",
                )
                self.assertIn("mcp<2.0.0,>=1.28.1", conflicts[0])
                if "6.5.0" in edgar_spec:
                    self.assertIn("6.5.0", conflicts[0])
                    self.assertNotIn("6.6.0 requires", conflicts[0])
        # Direct-URL/comment userinfo sanitization + linear-time ReDoS guard on repeated ,ai
        for url_spec in (
            "edgartools[ai] @ https://user:secret@example.com/e.whl",
            "edgartools[ai,https://user:secret@example.com/e.whl]==6.6.0",
            "edgartools[ai]==6.6.0 # https://demo:SYNTHETIC@example.invalid/a",
        ):
            url_conflicts = mod.check_optional_package_isolation(["mcp==2.3.0", url_spec])
            self.assertEqual(len(url_conflicts), 1)
            self.assertNotIn("secret", url_conflicts[0])
            self.assertNotIn("SYNTHETIC", url_conflicts[0])
            self.assertNotIn("https://", url_conflicts[0])
            self.assertNotIn("demo:", url_conflicts[0])
        import time

        for evil in (
            "edgartools[ai" + "," * 100,
            "edgartools[ai" + ",ai" * 2000,
            "edgartools[ai" + ", " * 2000,
            "edgartools==6.6.0" + " " * 50000,
        ):
            t0 = time.monotonic()
            self.assertEqual(mod.check_optional_package_isolation(["mcp" + " " * 50000, evil]), [])
            self.assertLess(time.monotonic() - t0, 0.25)
        self.assertEqual(mod.ISOLATED_CONFLICTS["edgartools[ai]"]["measured_version"], "6.6.0")
        self.assertEqual(
            mod.ISOLATED_CONFLICTS["edgartools[ai]"]["published_utc"], "2026-12-10T13:46:22Z"
        )
        for safe_pair in (
            ["mcp==2.3.0", "pydantic-ai==2.79.0"],
            ["mcp==1.28.1", "edgartools[ai]==6.5.0"],
            ["mcp<2.0.0,>=1.28.1", "edgartools[ai]==6.6.0"],
            ["mcp==2.3.0", "edgartools==6.5.0"],
            ["mcp==2.3.0", "edgartools[non-ai]==6.6.0"],
            ["mcp-server==2.0.0", "edgartools[ai]==6.5.0"],
            ["mcp-server<3,>=2.0", "edgartools[ai]==6.6.0"],
        ):
            self.assertEqual(
                mod.check_optional_package_isolation(safe_pair),
                [],
                msg=f"Unexpected false positive for {safe_pair}",
            )

        # P1-1: signature-faithful pydantic-ai==2.79.0 + dbos==3.7.0 stubs (reject unknown kwargs)
        class _StrictAgent:
            def __init__(
                self,
                model: Any,
                *,
                instructions: str | None = None,
                name: str | None = None,
                capabilities: list[Any] | None = None,
            ) -> None:
                self.model = model
                self.instructions = instructions
                self.name = name
                self.capabilities = list(capabilities or [])
                self.runs: list[tuple[str, dict[str, Any]]] = []

            async def run(self, prompt: str, **run_kwargs: Any) -> dict[str, Any]:
                self.runs.append((prompt, run_kwargs))
                return {"output": f"durable:{prompt}", "name": self.name}

        strict_agent_ctor: Any = _StrictAgent
        with self.assertRaises(TypeError):
            strict_agent_ctor("test", durability="invalid-kwarg")

        class _StrictDBOS:
            configs: list[dict[str, Any]] = []
            launched: int = 0
            registered_workflows: dict[str, Any] = {}
            workflow_invocations: list[tuple[str, str]] = []

            def __init__(self, *, config: dict[str, Any]) -> None:
                if "name" not in config or "system_database_url" not in config:
                    raise ValueError("DBOS config must declare name and system_database_url")
                self.config = dict(config)
                type(self).configs.append(self.config)

            @classmethod
            def launch(cls) -> None:
                cls.launched += 1

            @classmethod
            def workflow(cls, *, name: str | None = None) -> Any:
                def _decorator(fn: Any) -> Any:
                    wf_name = name or fn.__name__
                    cls.registered_workflows[wf_name] = fn

                    async def _wrapped(prompt: str, **kwargs: Any) -> Any:
                        cls.workflow_invocations.append((wf_name, prompt))
                        return await fn(prompt, **kwargs)

                    return _wrapped

                return _decorator

        fake_pai = types.SimpleNamespace(Agent=_StrictAgent)
        fake_dbos_durable = types.SimpleNamespace(
            DBOSDurability=lambda *, name: {"kind": "DBOSDurability", "name": name}
        )
        fake_dbos_runtime = types.SimpleNamespace(DBOS=_StrictDBOS)
        cfg = mod.DurableWorkflowConfig(workflow_name="c5-durable-demo", model_id="test")
        bound = mod.bind_pydantic_dbos_agent(
            cfg,
            instructions="Offline deterministic test instructions",
            pydantic_ai_mod=fake_pai,
            dbos_durable_mod=fake_dbos_durable,
            dbos_mod=fake_dbos_runtime,
        )
        self.assertEqual(bound["lane"], "typed_durable")
        self.assertEqual(bound["pins"]["pydantic-ai"], "2.79.0")
        self.assertEqual(bound["pins"]["dbos"], "3.7.0")
        self.assertEqual(bound["durability"], {"kind": "DBOSDurability", "name": "c5-durable-demo"})
        self.assertEqual(bound["agent"].capabilities, [bound["durability"]])
        self.assertEqual(bound["agent"].name, "c5-durable-demo")
        self.assertEqual(bound["dbos_config"]["system_database_url"], cfg.sqlite_url)
        self.assertEqual(_StrictDBOS.configs[-1]["system_database_url"], cfg.sqlite_url)
        self.assertTrue(bound["dbos_launched"])
        self.assertEqual(_StrictDBOS.launched, 1)
        self.assertIn("c5-durable-demo.run", _StrictDBOS.registered_workflows)

        result = asyncio.run(bound["workflow"]("offline-ping"))
        self.assertEqual(result, {"output": "durable:offline-ping", "name": "c5-durable-demo"})
        self.assertEqual(
            _StrictDBOS.workflow_invocations, [("c5-durable-demo.run", "offline-ping")]
        )
        self.assertEqual(bound["agent"].runs, [("offline-ping", {})])

        # Verify launch_dbos=False exposes DBOS.launch() without invoking it eagerly
        bound_deferred = mod.bind_pydantic_dbos_agent(
            cfg,
            instructions="Deferred launch test",
            pydantic_ai_mod=fake_pai,
            dbos_durable_mod=fake_dbos_durable,
            dbos_mod=fake_dbos_runtime,
            launch_dbos=False,
        )
        self.assertFalse(bound_deferred["dbos_launched"])
        self.assertEqual(_StrictDBOS.launched, 1)
        bound_deferred["launch"]()
        self.assertEqual(_StrictDBOS.launched, 2)

    def test_dropin_otel_inspect_dspy_marimo_and_yaml_consumers_offline(self) -> None:
        # 1. OTel gen_ai.* routing, MLflow experiment header & wired allowlist SpanProcessor (P3-2)
        otel = _load_consumer_module("otel_genai_routing.py")
        self.assertEqual(otel.PINNED_VERSIONS["opentelemetry-api"], "1.46.1")
        self.assertEqual(otel.PINNED_VERSIONS["opentelemetry-sdk"], "1.46.1")
        self.assertEqual(otel.PINNED_VERSIONS["opentelemetry-exporter-otlp"], "1.46.1")
        self.assertEqual(otel.PINNED_VERSIONS["opentelemetry-semantic-conventions"], "0.67b1")
        cfg = otel.OTelRoutingConfig(service_name="agy-v11-consumer", mlflow_experiment_id="42")

        dry_plan = otel.build_otel_routing_plan(cfg)
        self.assertFalse(dry_plan["allowlist_redaction_enforced"])
        self.assertEqual(
            dry_plan["routes"]["gen_ai_traces"]["headers"],
            {"x-mlflow-experiment-id": "42"},
        )

        class _StrictTracerProvider:
            def __init__(self) -> None:
                self.processors: list[Any] = []

            def add_span_processor(self, processor: Any) -> None:
                self.processors.append(processor)

        exported_spans: list[dict[str, Any]] = []

        class _CaptureProcessor:
            def on_start(self, span: Any, parent_context: Any | None = None) -> None:
                pass

            def on_end(self, span: Any) -> None:
                exported_spans.append(dict(span.attributes))

            def shutdown(self) -> None:
                pass

            def force_flush(self, timeout_millis: int = 30000) -> bool:
                return True

        plan = otel.build_otel_routing_plan(
            cfg,
            otel_sdk_trace_mod=types.SimpleNamespace(TracerProvider=_StrictTracerProvider),
            otel_sdk_metrics_mod=types.SimpleNamespace(MeterProvider=lambda: "meter-stub"),
            downstream_span_processor=_CaptureProcessor(),
        )
        self.assertEqual(plan["routes"]["gen_ai_metrics"]["sink"], "prometheus_grafana")
        self.assertEqual(plan["routes"]["gen_ai_traces"]["sink"], "mlflow_3_18_0_otlp")
        self.assertEqual(
            plan["routes"]["gen_ai_traces"]["headers"],
            {"x-mlflow-experiment-id": "42"},
        )
        self.assertEqual(plan["routes"]["eval_logs"]["sink"], "inspect_view")
        self.assertTrue(plan["mac_outbound_only"])
        self.assertTrue(plan["allowlist_redaction_enforced"])
        self.assertEqual(plan["tracer_provider"].processors, [plan["span_processor"]])

        class _FakeSpan:
            def __init__(self, attrs: dict[str, Any]) -> None:
                self._attributes = dict(attrs)

            @property
            def attributes(self) -> dict[str, Any]:
                return dict(self._attributes)

        raw_span = _FakeSpan(
            {
                "gen_ai.provider.name": "openai",
                "gen_ai.operation.name": "invoke_workflow",
                "gen_ai.usage.input_tokens": 90,
                "prompt.raw": "SECRET_SHOULD_DROP",
                "authorization": "Bearer leaked",
            }
        )
        plan["span_processor"].on_end(raw_span)
        expected_ok = {
            "gen_ai.provider.name": "openai",
            "gen_ai.operation.name": "invoke_workflow",
            "gen_ai.usage.input_tokens": 90,
        }
        self.assertEqual(raw_span.attributes, expected_ok)
        self.assertEqual(exported_spans, [expected_ok])
        # Non-GenAI spans pass cleanly under build_otel_routing_plan(require_provider_name=True)
        http_span = _FakeSpan({"http.request.method": "GET", "authorization": "Bearer secret"})
        plan["span_processor"].on_end(http_span)
        self.assertEqual(http_span.attributes, {})
        self.assertEqual(plan["span_processor"].unattributed_spans, 0)
        # strict_provider rejects falsy/non-string provider values; processor deduplicates span_id across _on_ending+on_end
        for bad_prov in (None, False, 0, [], {}, "", "   "):
            with self.assertRaises(ValueError):
                otel.redact_genai_attributes(
                    {"gen_ai.provider.name": bad_prov}, strict_provider=True
                )
        from collections.abc import MutableMapping

        class _BoundedAttrsStub(MutableMapping):
            def __init__(
                self,
                initial: dict[str, Any] | None = None,
                immutable: bool = False,
                *,
                maxlen: int | None = None,
                attributes: dict[str, Any] | None = None,
                max_value_len: int | None = None,
            ) -> None:
                self._d = dict(attributes if attributes is not None else (initial or {}))
                self._immutable = immutable
                self.maxlen = maxlen
                self.max_value_len = max_value_len

            def __getitem__(self, k: str) -> Any:
                return self._d[k]

            def __setitem__(self, k: str, v: Any) -> None:
                self._d[k] = v

            def __delitem__(self, k: str) -> None:
                if self._immutable:
                    raise TypeError("immutable")
                del self._d[k]

            def __iter__(self):
                return iter(self._d)

            def __len__(self) -> int:
                return len(self._d)

        class _EndedSpan:
            def __init__(self, sid: int, attrs: _BoundedAttrsStub) -> None:
                self.context = types.SimpleNamespace(span_id=sid)
                self._attributes = attrs

            @property
            def attributes(self) -> dict[str, Any]:
                return dict(self._attributes)

        permissive = otel.AllowlistRedactingSpanProcessor(require_provider_name=False)
        b_attrs = _BoundedAttrsStub(
            {"gen_ai.operation.name": "invoke_workflow", "prompt.raw": "drop"}
        )
        live_span = _EndedSpan(777, b_attrs)
        permissive._on_ending(live_span)
        b_attrs._immutable = True  # Mimics real OTel Span.end() finally block
        permissive.on_end(live_span)
        self.assertIsInstance(live_span._attributes, _BoundedAttrsStub)
        self.assertEqual(live_span.attributes, {"gen_ai.operation.name": "invoke_workflow"})
        self.assertEqual(permissive.unattributed_spans, 1)

        # Immutable BoundedAttributes passed straight to on_end (without prior _on_ending)
        frozen_only = _BoundedAttrsStub(
            {
                "gen_ai.provider.name": "openai",
                "gen_ai.request.model": "gpt-6.3-astra",
                "gen_ai.prompt": "DROP",
            },
            immutable=True,
        )
        frozen_span = _EndedSpan(888, frozen_only)
        permissive.on_end(frozen_span)
        self.assertIsInstance(frozen_span._attributes, _BoundedAttrsStub)
        self.assertTrue(frozen_span._attributes._immutable)
        self.assertEqual(
            frozen_span.attributes,
            {"gen_ai.provider.name": "openai", "gen_ai.request.model": "gpt-6.3-astra"},
        )

        # Bounded tracking prevents unbounded growth across thousands of unattributed span IDs
        bounded_proc = otel.AllowlistRedactingSpanProcessor(require_provider_name=False)
        for sid in range(1, 4120):
            bounded_proc.on_end(_EndedSpan(sid, _BoundedAttrsStub({"gen_ai.operation.name": "x"})))
        self.assertLessEqual(len(bounded_proc._seen_unattributed_ids), 4096)

        with self.assertRaises(ValueError):
            plan["span_processor"].on_end(
                types.SimpleNamespace(attributes={"gen_ai.operation.name": "invoke_workflow"})
            )
        self.assertEqual(plan["span_processor"].unattributed_spans, 1)
        strict_proc = otel.AllowlistRedactingSpanProcessor(require_provider_name=True)
        with self.assertRaises(ValueError):
            strict_proc.on_end(
                types.SimpleNamespace(attributes={"gen_ai.operation.name": "invoke_workflow"})
            )
        strict_proc.on_end(
            types.SimpleNamespace(
                attributes={
                    "gen_ai.provider.name": "openai",
                    "gen_ai.operation.name": "invoke_workflow",
                }
            )
        )
        self.assertEqual(strict_proc.unattributed_spans, 1)
        with self.assertRaises(ValueError):
            otel.OTelRoutingConfig(service_name="bad", mac_local_listener_enabled=True).validate()
        with self.assertRaises(ValueError):
            otel.OTelRoutingConfig(service_name="bad", mlflow_experiment_id="  ").validate()

        # 2. Inspect AI multi-turn + Inspect View (P3-1: real Sample objects + model wiring)
        insp = _load_consumer_module("inspect_multiturn_eval.py")
        spec = insp.MultiTurnEvalSpec(task_name="v11-multiturn-smoke", model="mockllm/model")

        class _StrictSample:
            def __init__(self, *, input: str, target: str = "") -> None:
                self.input = input
                self.target = target

        def _strict_task(
            *,
            dataset: list[Any],
            model: str | None = None,
            name: str | None = None,
            message_limit: int | None = None,
        ) -> dict[str, Any]:
            for item in dataset:
                if isinstance(item, dict) or not (
                    hasattr(item, "input") and hasattr(item, "target")
                ):
                    raise TypeError("Inspect AI Task requires Sample objects with .input/.target")
            return {
                "dataset": dataset,
                "model": model,
                "name": name,
                "message_limit": message_limit,
            }

        fake_inspect = types.SimpleNamespace(Task=_strict_task)
        fake_inspect_dataset = types.SimpleNamespace(Sample=_StrictSample)
        built = insp.build_multiturn_task(
            spec,
            [{"input": "check", "target": "ok"}],
            inspect_mod=fake_inspect,
            inspect_dataset_mod=fake_inspect_dataset,
        )
        self.assertEqual(built["pins"], {"inspect-ai": "0.3.292"})
        self.assertNotIn("inspect-harbor", built["pins"])
        self.assertIn("127.0.0.1", built["view_command"])
        self.assertEqual(built["task"]["model"], "mockllm/model")
        self.assertEqual(len(built["task"]["dataset"]), 1)
        self.assertIsInstance(built["task"]["dataset"][0], _StrictSample)
        self.assertEqual(built["task"]["dataset"][0].input, "check")
        self.assertEqual(built["task"]["dataset"][0].target, "ok")

        # 3. DSPy 3.5.0 / dspy.GEPA real implementation guard & Python <3.15 check
        dspy_mod = _load_consumer_module("dspy_gepa_optimize.py")
        real_gepa = type("GEPA", (), {})
        gepa_cfg = dspy_mod.GepaReflectionConfig(
            backend="ollama/local", trace_bundle_path="traces/redacted.jsonl"
        )
        res = dspy_mod.resolve_verified_gepa(
            gepa_cfg,
            dspy_mod=types.SimpleNamespace(GEPA=real_gepa),
            gepa_mod=types.SimpleNamespace(GEPA=real_gepa),
            python_version=(3, 13),
        )
        self.assertIs(res["gepa_class"], real_gepa)
        with self.assertRaises(RuntimeError):
            dspy_mod.resolve_verified_gepa(
                gepa_cfg,
                dspy_mod=types.SimpleNamespace(GEPA=object()),
                gepa_mod=types.SimpleNamespace(GEPA=real_gepa),
                python_version=(3, 13),
            )
        with self.assertRaises(RuntimeError):
            gepa_cfg.validate(python_version=(3, 15))

        # 4. Marimo 0.26.1 + DuckDB 2.0.1 research base (P2-1: mirror real DuckDB CatalogException)
        marimo = _load_consumer_module("marimo_duckdb_research.py")
        self.assertEqual(
            len(marimo.check_research_env_isolation(["duckdb==2.0.1", "inspect-scout==0.7.0"])), 1
        )

        class _FakeCatalogException(Exception):
            pass

        def _strict_duckdb_connect(path: str, read_only: bool = False) -> tuple[str, bool]:
            if path.strip() in {"", ":memory:"} and read_only:
                raise _FakeCatalogException(
                    "Catalog Error: Cannot launch in-memory database in read-only mode!"
                )
            return (path, read_only)

        fake_marimo = types.SimpleNamespace(App=lambda: "app")
        fake_duckdb = types.SimpleNamespace(connect=_strict_duckdb_connect)

        default_cfg = marimo.ResearchBaseConfig(notebook_path="notebooks/eval_audit.py")
        self.assertEqual(default_cfg.duckdb_path, ":memory:")
        self.assertFalse(default_cfg.read_only)
        session = marimo.build_research_session(
            default_cfg,
            marimo_mod=fake_marimo,
            duckdb_mod=fake_duckdb,
        )
        self.assertEqual(session["pins"], {"marimo": "0.26.1", "duckdb": "2.0.1"})
        self.assertEqual(session["duckdb_connection"], (":memory:", False))

        file_ro_session = marimo.build_research_session(
            marimo.ResearchBaseConfig(
                notebook_path="notebooks/eval_audit.py",
                duckdb_path="data/eval.duckdb",
                read_only=True,
            ),
            marimo_mod=fake_marimo,
            duckdb_mod=fake_duckdb,
        )
        self.assertEqual(file_ro_session["duckdb_connection"], ("data/eval.duckdb", True))

        with self.assertRaises(ValueError):
            marimo.ResearchBaseConfig(
                notebook_path="notebooks/eval_audit.py",
                duckdb_path=":memory:",
                read_only=True,
            ).validate()
        with self.assertRaises(ValueError):
            marimo.build_research_session(
                marimo.ResearchBaseConfig(
                    notebook_path="notebooks/eval_audit.py",
                    duckdb_path=":memory:",
                    read_only=True,
                ),
                marimo_mod=fake_marimo,
                duckdb_mod=fake_duckdb,
            )

        # 5. YAML consumer templates (Promptfoo CI, SkillEvaluator gate; Harbor on-demand retired 2026-12-08)
        pf = (CONSUMERS_DIR / "promptfoo.ci.yaml").read_text(encoding="utf-8")
        self.assertIn('PROMPTFOO_DISABLE_TELEMETRY: "1"', pf)
        self.assertIn("offline-echo-replay", pf)
        se = (CONSUMERS_DIR / "skillevaluator.gate.yaml").read_text(encoding="utf-8")
        self.assertIn('pinned_version: "1.3.1"', se)
        self.assertIn("harbor[gke]==0.27.0", se)
        self.assertFalse(
            (CONSUMERS_DIR / "harbor_ondemand.yaml").exists(),
            msg="Retired harbor_ondemand.yaml template must remain deleted",
        )

    def test_zero_machine_paths_or_uuids_in_templates_and_consumers(self) -> None:
        files = _iter_template_text_files(TEMPLATES_DIR)
        self.assertGreaterEqual(len(files), 10)
        for path in files:
            content = path.read_text(encoding="utf-8")
            self.assertIsNone(
                WORKSTATION_OR_UUID_RE.search(content),
                msg=f"{path.relative_to(REPO_ROOT)} contains workstation path or UUID",
            )

    def test_template_scan_skips_pycache_bytecode_and_covers_all_templates(self) -> None:
        expected_rel_paths = {
            "AGENTS.template.md",
            "README.md",
            "SOUL.template.md",
            "consumers/dspy_gepa_optimize.py",
            "consumers/durable_pydantic_dbos.py",
            "consumers/inspect_multiturn_eval.py",
            "consumers/marimo_duckdb_research.py",
            "consumers/otel_genai_routing.py",
            "consumers/promptfoo.ci.yaml",
            "consumers/skillevaluator.gate.yaml",
        }
        live_rel_paths = {
            p.relative_to(TEMPLATES_DIR).as_posix() for p in _iter_template_text_files()
        }
        self.assertTrue(
            expected_rel_paths.issubset(live_rel_paths),
            msg=f"Missing tracked template text files: {sorted(expected_rel_paths - live_rel_paths)}",
        )

        # P3-3: order-independent bytecode suppression test on a fresh temp copy (zero prior cache)
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_consumers = Path(tmp_dir) / "consumers"
            shutil.copytree(
                CONSUMERS_DIR,
                tmp_consumers,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "*.pyd"),
            )
            self.assertFalse((tmp_consumers / "__pycache__").exists())
            self.assertEqual(list(tmp_consumers.rglob("*.pyc")), [])

            prev_dont_write_bytecode = sys.dont_write_bytecode
            sys.dont_write_bytecode = False
            try:
                _load_consumer_module("durable_pydantic_dbos.py", consumers_dir=tmp_consumers)
                self.assertFalse(sys.dont_write_bytecode)
            finally:
                sys.dont_write_bytecode = prev_dont_write_bytecode
            self.assertNotIn("v11_consumer_durable_pydantic_dbos", sys.modules)
            self.assertFalse((tmp_consumers / "__pycache__").exists())
            self.assertEqual(list(tmp_consumers.rglob("*.pyc")), [])

        # Verify scan ignores __pycache__/*.pyc (Python 3.12 magic byte 0xcb) and stray .pyc files
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_templates = Path(tmp_dir) / "templates"
            shutil.copytree(
                TEMPLATES_DIR,
                tmp_templates,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "*.pyd"),
            )
            fake_pycache = tmp_templates / "consumers" / "__pycache__"
            fake_pycache.mkdir(parents=True, exist_ok=True)
            (fake_pycache / "durable_pydantic_dbos.cpython-312.pyc").write_bytes(
                b"\xcb\r\r\n\x00\x00\x00\x00"
            )
            (tmp_templates / "stray.pyc").write_bytes(b"\xcb\xff\xfe")

            scanned = _iter_template_text_files(tmp_templates)
            scanned_rel_paths = {p.relative_to(tmp_templates).as_posix() for p in scanned}
            self.assertEqual(scanned_rel_paths, live_rel_paths)
            for path in scanned:
                content = path.read_text(encoding="utf-8")
                self.assertIsNone(WORKSTATION_OR_UUID_RE.search(content))


if __name__ == "__main__":
    unittest.main()
