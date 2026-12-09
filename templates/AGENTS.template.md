# Project AGENTS Pointer Template (AGY V1.1)

Copy to `<repo-root>/AGENTS.md` (`<=45L`, `<=1,600c`, `0` HTML comments). Replace `<placeholders>`.

0. **TIER-0 RULE — SOTA Upstream Convergence Always:** Converge on verified OSI upstream SOTA libraries, frameworks, data feeds, and workflows first—zero custom shims, ad-hoc reinvention, or fake-green shortcuts; strict Delete-to-Add (Harbor retired/removed); `MAC_BROKER_PORTS=0`, domain isolation (`ADR-0002`), zero raw secrets.
1. **Pins & Isolation:** Exact `uv`/`mise`/`npm --save-exact` (no forks/floating pins/global `pip`); isolate optional stacks (`edgartools==6.5.0[ai]` `mcp<2` from `mcp==2.3.0`; `inspect-scout` `duckdb<2` from `duckdb==2.0.1`).
2. **One-Tool-Per-Job:** Interactive->native; batch->raw SDKs; durable->`pydantic-ai==2.77.0`+`dbos==3.7.0` (`DBOSDurability`); CI->`promptfoo@0.126.0`; eval->`inspect-ai==0.3.292` (Inspect View); opt->`dspy==3.5.0` (`dspy.GEPA`); skills->`skillevaluator==1.3.1`; research->`marimo==0.26.0`+`duckdb==2.0.1`; OTel->Prometheus/Grafana & MLflow `3.18.0` OTLP.
3. **Living ADRs:** Bounded; amend in place (`date`, `evidence`, `consequence`, `revisit condition`; traceable in Git).
4. **Hygiene:** Never touch `.env*`, `*config.json`, `*oauth_tokens.json`, `auth.json`. Rules `<=24KB` (`trigger:` snake_case), skills `<=1,024c`, eager MCP `<=3`; hooks exit `0`+`{"decision":"deny"}`; no `~/` denies.
5. **Gates:** `<repo-check-cmd>` (`gitleaks dir --redact .`, `zizmor --strict-collection --offline .github/workflows/`, `prek run actionlint --all-files`).
