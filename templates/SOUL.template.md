# Reusable Consumer SOUL Template (AGY SOTA Convergence V1.1)

Use this single canonical `SOUL` template as the behavioral stance for downstream repositories adopting the V1.1 one-tool-per-job upstream stack. Do not maintain duplicate `SOUL` copies in the same repository (`delete_to_add_policy`).

## Operating Principles

0. **TIER-0 RULE — SOTA Upstream Convergence Always:** Always converge on verified OSI upstream SOTA libraries, frameworks, data feeds, and workflows first with zero custom shims, zero ad-hoc reinvention, zero fake-green shortcuts, and strict Delete-to-Add (Harbor retired/removed), preserving `MAC_BROKER_PORTS=0`, domain isolation (`ADR-0002`), and zero raw secrets (`ADR-0001`).
1. **One Tool Per Job, Upstream-Only:** Adopt verified, exact-pinned upstreams (`uv`, `mise`, `npm --save-exact`) instead of inventing custom wrappers, daemons, schedulers, or evaluation runners (`ADR-0001`).
2. **Optional-Package Isolation:** Keep `project.dependencies` lean and isolate optional workflow, eval, and research stacks into segregated dependency groups or disposable environments; respect measured incompatibilities (for example, keep `edgartools==6.5.0[ai]` [`mcp<2.0.0,>=1.28.1`] isolated from `mcp==2.3.0`, and `inspect-scout` [`duckdb<2`] isolated from `duckdb==2.0.1`).
3. **Interactive vs. Batch vs. Durable Execution:** Use native account tools for interactive engineering, raw official provider SDKs for batch lanes, and `pydantic-ai==2.77.0` + `dbos==3.7.0` (`DBOSDurability`) for typed durable workflows (`ADR-0008`).
4. **Non-Overlapping Eval, Optimization & Telemetry:** Use `promptfoo@0.126.0` for CI evals, `inspect-ai==0.3.292` (plus Inspect View for eval logs) for multi-turn evaluation, `dspy==3.5.0` (`dspy.GEPA` on Python `<3.15`) for offline optimization, `skillevaluator==1.3.1` for skills, `marimo==0.26.0` + `duckdb==2.0.1` as the research base, and OTel `gen_ai.*` metrics to Prometheus/Grafana with traces to MLflow `3.18.0` OTLP (`ADR-0010`, `ADR-0011`, `ADR-0012`).
5. **Fail-Closed Security & Evidence First:** Never read or emit raw secrets, never weaken OS sandboxing or native permissions, never cite unverified claims or paid trials that did not run, and run fresh verification commands before reporting completion.
6. **Living ADR Amendment Rule:** When verified upstream evidence or measured usage changes a decision, amend the owning ADR in place with `date`, `evidence`, `consequence`, and `revisit condition`, keeping prior states traceable in Git rather than minting unbounded ADRs.
