"""Strictly offline V1.1 tests for Living ADR rule, SOUL/AGENTS templates & drop-in consumers.

Verifies Campaign C5 base spec (ad3c1c6f) and Living ADR supplement (5aac324e) with zero
network access, zero paid calls, and zero new main-install packages.
"""

from __future__ import annotations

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


BYTECODE_SUFFIXES: frozenset[str] = frozenset({".pyc", ".pyo", ".pyd"})


def _iter_template_text_files(root: Path = TEMPLATES_DIR) -> list[Path]:
    return sorted(
        p
        for p in root.rglob("*")
        if p.is_file()
        and "__pycache__" not in p.relative_to(root).parts
        and p.suffix.lower() not in BYTECODE_SUFFIXES
    )


def _load_consumer_module(filename: str) -> Any:
    path = CONSUMERS_DIR / filename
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
        ):
            self.assertIn(tok, text, msg=f"AGENTS.md missing required V1.1 pointer token {tok!r}")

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
                "pydantic-ai==2.77.0",
                "dbos==3.7.0",
                "promptfoo@0.126.0",
                "inspect-ai==0.3.292",
                "dspy==3.5.0",
                "dspy.GEPA",
                "skillevaluator==1.2.1",
                "harbor==0.27.0",
                "marimo==0.26.0",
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

    def test_living_adr_amendment_rule_in_adrs_and_catalog(self) -> None:
        adr_paths = sorted((REPO_ROOT / "docs" / "adrs").glob("ADR-*.md"))
        self.assertEqual(len(adr_paths), 12, msg="Bounded 12-ADR invariant violated (no ADR-0013)")

        for rel in (
            "docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md",
            "docs/adrs/ADR-0008-L6-durable-cloud-workflows-and-frameworks.md",
            "docs/adrs/ADR-0010-L8-deterministic-security-and-fail-closed-gates.md",
            "docs/adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md",
            "docs/adrs/CATALOG.md",
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            low = text.lower()
            for field in ("date", "evidence", "consequence", "revisit condition"):
                self.assertIn(field, low, msg=f"{rel} missing Living ADR field {field!r}")
            self.assertIn("traceable in git", low, msg=f"{rel} missing Git traceability clause")

        # Verify PR #66 P2-1 / P2-2 / N1 / N2 / N3 carry-forwards are cleanly closed
        upstream = (REPO_ROOT / "UPSTREAM.md").read_text(encoding="utf-8")
        registry = (REPO_ROOT / "docs" / "clean-install-registry.md").read_text(encoding="utf-8")
        self.assertNotIn("CONDITIONAL KEEP through 2026-12-09", upstream)
        self.assertNotIn("CONDITIONAL KEEP through 2026-12-09", registry)
        adr11 = (
            REPO_ROOT / "docs/adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md"
        ).read_text(encoding="utf-8")
        self.assertIn("offline echo-replay", adr11.lower())
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("as-of 2026-12-06", readme)
        adr12 = (
            REPO_ROOT / "docs/adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md"
        ).read_text(encoding="utf-8")
        self.assertIn("not declared in `compose.sota.yml`", adr12)
        self.assertIn("retention-days: 14", adr12)

    def test_optional_dependency_isolation_and_cooldown_pins(self) -> None:
        pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(
            pyproject["project"]["dependencies"],
            [],
            msg="Main install must keep optional packages out (dependencies = [])",
        )
        groups = pyproject["dependency-groups"]
        self.assertIn("pydantic-ai==2.77.0", groups["cloud"])
        self.assertIn("dbos==3.7.0", groups["cloud"])
        self.assertIn("inspect-ai==0.3.292", groups["eval"])
        self.assertIn("inspect-harbor==1.0.0", groups["eval"])
        self.assertIn("harbor==0.27.0", groups["eval"])
        self.assertIn("dspy==3.5.0", groups["eval"])
        self.assertIn("skillevaluator==1.2.1", groups["eval"])
        self.assertIn("mcp==2.3.0", groups["sdk"])

    def test_dropin_durable_pydantic_dbos_consumer_offline(self) -> None:
        mod = _load_consumer_module("durable_pydantic_dbos.py")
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

        # edgartools==6.5.0[ai] (mcp<2.0.0) must fail closed alongside mcp==2.3.0
        conflicts = mod.check_optional_package_isolation(["mcp==2.3.0", "edgartools==6.5.0[ai]"])
        self.assertEqual(len(conflicts), 1)
        self.assertIn("mcp<2.0.0,>=1.28.1", conflicts[0])
        self.assertEqual(
            mod.check_optional_package_isolation(["mcp==2.3.0", "pydantic-ai==2.77.0"]), []
        )

        # Exercise lazy DBOSDurability binding with strictly offline in-memory stubs
        fake_pai = types.SimpleNamespace(
            Agent=lambda model_id, **kwargs: {"model_id": model_id, **kwargs}
        )
        fake_dbos = types.SimpleNamespace(
            DBOSDurability=lambda *, name: {"kind": "DBOSDurability", "name": name}
        )
        cfg = mod.DurableWorkflowConfig(workflow_name="c5-durable-demo", model_id="test")
        bound = mod.bind_pydantic_dbos_agent(
            cfg,
            instructions="Offline deterministic test instructions",
            pydantic_ai_mod=fake_pai,
            dbos_durable_mod=fake_dbos,
        )
        self.assertEqual(bound["lane"], "typed_durable")
        self.assertEqual(bound["pins"]["pydantic-ai"], "2.77.0")
        self.assertEqual(bound["pins"]["dbos"], "3.7.0")
        self.assertEqual(bound["durability"]["kind"], "DBOSDurability")

    def test_dropin_otel_inspect_dspy_marimo_and_yaml_consumers_offline(self) -> None:
        # 1. OTel gen_ai.* routing & allowlist redaction
        otel = _load_consumer_module("otel_genai_routing.py")
        cfg = otel.OTelRoutingConfig(service_name="agy-v11-consumer")
        plan = otel.build_otel_routing_plan(
            cfg,
            otel_sdk_trace_mod=types.SimpleNamespace(TracerProvider=lambda: "trace-stub"),
            otel_sdk_metrics_mod=types.SimpleNamespace(MeterProvider=lambda: "meter-stub"),
        )
        self.assertEqual(plan["routes"]["gen_ai_metrics"]["sink"], "prometheus_grafana")
        self.assertEqual(plan["routes"]["gen_ai_traces"]["sink"], "mlflow_3_18_0_otlp")
        self.assertEqual(plan["routes"]["eval_logs"]["sink"], "inspect_view")
        self.assertTrue(plan["mac_outbound_only"])
        redacted = otel.redact_genai_attributes(
            {
                "gen_ai.operation.name": "invoke_workflow",
                "gen_ai.usage.input_tokens": 90,
                "prompt.raw": "SECRET_SHOULD_DROP",
                "authorization": "Bearer leaked",
            }
        )
        self.assertEqual(
            redacted,
            {"gen_ai.operation.name": "invoke_workflow", "gen_ai.usage.input_tokens": 90},
        )
        with self.assertRaises(ValueError):
            otel.OTelRoutingConfig(service_name="bad", mac_local_listener_enabled=True).validate()

        # 2. Inspect AI multi-turn + Inspect View
        insp = _load_consumer_module("inspect_multiturn_eval.py")
        spec = insp.MultiTurnEvalSpec(task_name="v11-multiturn-smoke")
        fake_inspect = types.SimpleNamespace(Task=lambda **kwargs: kwargs)
        built = insp.build_multiturn_task(
            spec, [{"input": "check", "target": "ok"}], inspect_mod=fake_inspect
        )
        self.assertEqual(built["pins"]["inspect-ai"], "0.3.292")
        self.assertIn("127.0.0.1", built["view_command"])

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

        # 4. Marimo 0.26.0 + DuckDB 2.0.1 research base + inspect-scout conflict guard
        marimo = _load_consumer_module("marimo_duckdb_research.py")
        self.assertEqual(
            len(marimo.check_research_env_isolation(["duckdb==2.0.1", "inspect-scout==0.7.0"])), 1
        )
        session = marimo.build_research_session(
            marimo.ResearchBaseConfig(notebook_path="notebooks/eval_audit.py"),
            marimo_mod=types.SimpleNamespace(App=lambda: "app"),
            duckdb_mod=types.SimpleNamespace(connect=lambda p, read_only: (p, read_only)),
        )
        self.assertEqual(session["pins"], {"marimo": "0.26.0", "duckdb": "2.0.1"})

        # 5. YAML consumer templates (Promptfoo CI, SkillEvaluator gate, Harbor on-demand)
        pf = (CONSUMERS_DIR / "promptfoo.ci.yaml").read_text(encoding="utf-8")
        self.assertIn('PROMPTFOO_DISABLE_TELEMETRY: "1"', pf)
        self.assertIn("offline-echo-replay", pf)
        se = (CONSUMERS_DIR / "skillevaluator.gate.yaml").read_text(encoding="utf-8")
        self.assertIn('pinned_version: "1.2.1"', se)
        self.assertIn("harbor[gke]==0.25.0", se)
        hb = (CONSUMERS_DIR / "harbor_ondemand.yaml").read_text(encoding="utf-8")
        self.assertIn('pinned_version: "0.27.0"', hb)
        self.assertIn("invocation_policy: on_demand_only", hb)
        self.assertIn("include_in_main_install: false", hb)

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
            "consumers/harbor_ondemand.yaml",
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

        # Verify dynamic consumer loading neither leaks sys.modules nor writes __pycache__/*.pyc
        pycache_dir = CONSUMERS_DIR / "__pycache__"
        before_exists = pycache_dir.exists()
        before_entries = set(pycache_dir.iterdir()) if before_exists else set()
        prev_dont_write_bytecode = sys.dont_write_bytecode
        sys.dont_write_bytecode = False
        try:
            _load_consumer_module("durable_pydantic_dbos.py")
            self.assertFalse(sys.dont_write_bytecode)
        finally:
            sys.dont_write_bytecode = prev_dont_write_bytecode
        self.assertNotIn("v11_consumer_durable_pydantic_dbos", sys.modules)
        self.assertEqual(pycache_dir.exists(), before_exists)
        if before_exists:
            self.assertEqual(set(pycache_dir.iterdir()), before_entries)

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
