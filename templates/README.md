# Canonical V1.1 Consumer Templates & Drop-In Examples

This directory is the **single canonical location** in `agy-sota-convergence` for reusable `SOUL`/`AGENTS` consumer starters and concrete V1.1 drop-in consumer examples. Do not duplicate these templates inside `.agents/templates/` or `plugins/agy-sota-practice/templates/` (those directories hold orthogonal, byte-parity-synced operational harness templates: `permissions.baseline.json`, `sidecar.scheduled.json`, `sidecar.relay.json`, `handoff_packet.schema.json`, and `skillspector.global-baseline.yaml`).

All Python drop-ins run strictly offline using Python stdlib + lazy `importlib.import_module` bindings so optional packages stay outside the main install (`pyproject.toml` keeps `dependencies = []`). Exact V1 pins are preserved across the active 7-day cooldown schedule (`UPSTREAM.md`).

| Artifact | Role (One-Tool-Per-Job V1.1) | Owning ADR | Pinned Upstream(s) | Isolation Boundary |
| :--- | :--- | :---: | :--- | :--- |
| `templates/SOUL.template.md` | Reusable consumer behavioral stance & Living ADR Amendment Rule | `ADR-0001`, `ADR-0010` | MADR `4.0.0` | Single canonical template (zero duplicates) |
| `templates/AGENTS.template.md` | Reusable `<=45L / <=1,600c` consumer `AGENTS.md` pointer | `ADR-0001`, `ADR-0010` | MADR `4.0.0` | Single canonical template (zero duplicates) |
| `templates/consumers/durable_pydantic_dbos.py` | Typed durable workflow + interactive/batch split + `edgartools` guard | `ADR-0008` | `pydantic-ai==2.77.0`, `dbos==3.7.0`, `mcp==2.3.0` | `[dependency-groups].cloud`; isolate `edgartools==6.5.0[ai]` (`mcp<2.0.0`) |
| `templates/consumers/promptfoo.ci.yaml` | Deterministic offline CI eval fixture (`PROMPTFOO_DISABLE_TELEMETRY=1`) | `ADR-0011` | `promptfoo@0.126.0` | `npm --save-dev --save-exact` (offline echo-replay CI) |
| `templates/consumers/inspect_multiturn_eval.py` | Multi-turn evaluation + Inspect View log viewer contract | `ADR-0011` | `inspect-ai==0.3.292`, `inspect-harbor==1.0.0` | `[dependency-groups].eval` |
| `templates/consumers/dspy_gepa_optimize.py` | Offline trace-to-prompt reflection optimizer (`dspy.GEPA`) | `ADR-0011` | `dspy==3.5.0` (`gepa>=0.1.4,<0.2`) | `[dependency-groups].eval` (Python `<3.15` venv) |
| `templates/consumers/skillevaluator.gate.yaml` | Multi-tier skill quality & similarity CI/local gate config | `ADR-0011` | `skillevaluator==1.3.1` | `uv tool install --python 3.13 "skillevaluator[tier2,tier3]==1.3.1"` |
| `templates/consumers/otel_genai_routing.py` | OTel `gen_ai.*` metrics -> Prometheus/Grafana & traces -> MLflow OTLP | `ADR-0010`, `ADR-0012` | `opentelemetry-sdk==1.45.2`, `opentelemetry-exporter-otlp==1.45.2`, `opentelemetry-semantic-conventions==0.66b2`, `mlflow==3.18.0` | `[dependency-groups].sdk`; outbound-only Mac (`MAC_BROKER_PORTS=0`), WSL MLflow `127.0.0.1:5000` |
| `templates/consumers/marimo_duckdb_research.py` | Reactive research notebook base + DuckDB SQL analytics | `ADR-0011` | `marimo==0.26.0`, `duckdb==2.0.1` | Isolated research env; exclude `inspect-scout` (`duckdb<2`) |
| `templates/consumers/harbor_ondemand.yaml` | On-demand isolated container benchmark runner config | `ADR-0011` | `harbor==0.27.0` | On-demand only (not in default CI or main install) |
