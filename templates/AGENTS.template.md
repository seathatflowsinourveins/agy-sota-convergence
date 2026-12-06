# Project AGENTS Pointer Template (AGY V1.1)

Copy to `<repo-root>/AGENTS.md` (`<=45L`, `<=1,600c`, `0` HTML comments). Replace `<placeholders>`.

1. **Upstream-Only & Isolation:** Pin via `uv`/`mise`/`npm --save-exact` (zero forks, floating pins, or global `pip`). Keep optional stacks out of main installs; isolate `edgartools==6.5.0[ai]` (`mcp<2.0.0`) from `mcp==2.3.0` and `inspect-scout` (`duckdb<2`) from `duckdb==2.0.1`.
2. **One-Tool-Per-Job V1.1:** Interactive -> native tools; batch -> raw official SDKs; durable -> `pydantic-ai==2.77.0` + `dbos==3.7.0` (`DBOSDurability`); CI -> `promptfoo@0.126.0`; multi-turn -> `inspect-ai==0.3.292` (Inspect View); optimize -> `dspy==3.5.0` (`dspy.GEPA`); skills -> `skillevaluator==1.2.1`; containers -> `harbor==0.27.0` on-demand; research -> `marimo==0.26.0` + `duckdb==2.0.1`; OTel `gen_ai.*` metrics -> Prometheus/Grafana & traces -> MLflow `3.18.0` OTLP.
3. **Living ADR Rule:** Keep ADRs bounded; when verified upstream evidence or measured usage changes a decision, amend the owning ADR in place with `date`, `evidence`, `consequence`, and `revisit condition` (prior states traceable in Git).
4. **Fail-Closed & Budgets:** Never touch `.env*`, `config.json`, `mcp_config.json`, `mcp_oauth_tokens.json`, `auth.json`. Rules `<=24,000 B` (`trigger:` snake_case), skills `<=1,024c`, eager MCP `<=3`; hooks exit `0` + `{"decision":"deny"}`; no `~/` deny rules; retire duplicate templates.
5. **Gates:** `<repo-check-cmd>` (`gitleaks dir --redact .`, `zizmor --strict-collection --offline .github/workflows/`, `prek run actionlint --all-files`).
