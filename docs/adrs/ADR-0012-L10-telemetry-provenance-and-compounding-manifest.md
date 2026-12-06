---
id: ADR-0012
layer: L10
status: accepted
date: 2026-12-02
decision-makers: SOTA Convergence Swarm (Verified 2026-12-06)
consulted: [sota-ecosystem, cross-session, changelogs, best-practices]
informed: [verifier, coordinator]
---

# ADR-0012: Telemetry, Provenance, ADR Governance, and Cryptographic Compounding Manifest (Layer L10)

## Context and Problem Statement

Multi-agent engineering systems silently degrade over weeks unless architectural provenance, token/cost telemetry, deprecation cutoffs, and customization growth are governed mechanically. Empirical 2026 benchmarks show that unpruned context files inflate cost by `>20%` (`arXiv:2602.11988`), naive append-only updates cause context collapse (`arXiv:2510.04618`), unverified self-generated skills regress task success by `-1.3 pp` (`arXiv:2602.12670`), and local documentation silently drifts from live upstream releases (as demonstrated by 4 verified builtin doc drifts and effective `2026-11-30` model retirements).

How must Layer `L10` standardize distributed agent telemetry, bounded MADR 4.0.0 architectural provenance, sunset/drift auditing, and tamper-evident compounding manifest sealing without duplicating `L8` security scanners or `L9` evaluation suites?

## Decision Drivers

- **Standards-Based Distributed Telemetry:** Emit vendor-neutral OpenTelemetry GenAI semantic spans (`gen_ai.invoke_agent.internal`, `execute_tool`; note `open-telemetry/semantic-conventions-genai` `v0.1.0` merged the `invoke_workflow` span into `gen_ai.invoke_agent.internal` while `gen_ai.operation.name` remains `invoke_workflow`) with W3C `traceparent` propagation across AGY SDK, MCP `params._meta`, and cloud backends rather than proprietary logging schemas.
- **Two-Level Tamper-Evident Drift Seal:** Bind every architectural decision (`docs/adrs/ADR-0001`..`ADR-0012`) and pinned upstream version into a Draft 2020-12 JSON manifest (`manifest/compounding_manifest.v2.json`) sealed with deterministic SHA-256 (`json-utf8-sort-keys-compact`) plus byte-for-byte SHA-256 parity across all 12 ADR markdown files. Because an unkeyed SHA-256 hash provides **deterministic drift-evidence rather than cryptographic authenticity**, manifest re-sealing is excluded from autonomous author gates (Cycle `#3`) and performed only during human review/merge (paired with signed Git commits/tags for authenticity).
- **Bounded Evolvable Governance & Anti-Bloat Ratchets:** Keep the ADR registry strictly bounded (`1 <= N <= 12`, `1` Meta-ADR + `11` layer ADRs bijected 1:1 to `L0`–`L10`), enforce hard customization budgets (`AGENTS.md <= 45` lines and `<= 1,600` chars, `24,000` B per rule file, `20,000` aggregate rule tokens, `<=1,024` char skill descriptions, `<=3` eager MCP tools), and apply a strict **delete-to-add** GC ratchet.
- **Zero-Dependency CI Verifiability:** The manifest sealer/verifier (`scripts/verify_manifest.py`) MUST run using Python 3 stdlib only so any developer laptop, container, or CI runner verifies all 18 gates deterministically without third-party package drift.
- **Disjoint Layer Separation (`L10` vs. `L7` / `L8` / `L9`):** `L10` exclusively owns `otel_genai_distributed_tracing`, `deprecation_and_doc_drift_governance`, and `cryptographic_manifest_sealing_and_gc_ratchets`. Memory storage belongs to `L7`, security/vulnerability enforcement belongs to `L8`, and behavioral evals/optimization belong to `L9`.

## Considered Options

1. **Option 1 (Adopted): OpenTelemetry GenAI Semantic Conventions + AGY Native SDK/CLI Observability + Bounded MADR 4.0.0 (`zensical` Portal) + Stdlib SHA-256 Compounding Manifest (`18` CI Gates)**
2. **Option 2 (Rejected): Unsealed Wiki / Freeform Markdown Architecture Docs + Ad-Hoc JSON Log Files**
3. **Option 3 (Rejected): Proprietary Custom Telemetry SDK & Custom YAML Governance Framework**
4. **Option 4 (Rejected): Unbounded Append-Only ADR Directory Without Manifest Hashing or Delete-to-Add GC Ratchets**

## Decision Outcome

Chosen option: **Option 1 — OpenTelemetry GenAI Semantic Conventions + AGY Native SDK/CLI Observability + Bounded MADR 4.0.0 (`zensical` Portal) + Stdlib SHA-256 Compounding Manifest (`18` CI Gates)**, because it unifies industry-standard tracing, live AGY cost/context telemetry, machine-checked ADR provenance, and tamper-evident anti-bloat governance with zero custom telemetry or portal reinvention.

Specifically, Layer `L10` mandates:
1. **OpenTelemetry GenAI Distributed Tracing:** Enable `google-antigravity` SDK (`0.1.24`, native OTel since `0.1.5`) tracing alongside `opentelemetry-sdk==1.45.2`, `opentelemetry-exporter-otlp==1.45.2`, and `opentelemetry-semantic-conventions==0.66b2`, adhering to **`open-telemetry/semantic-conventions-genai` `v0.1.0`** (`d0e74ba6c48bcc4ded473b1828a8212f06b23753`, `2026-11-21`, Apache-2.0 — canonical GenAI convention source; `v0.1.0` merged the `invoke_workflow` span into `gen_ai.invoke_agent.internal` while `gen_ai.operation.name` remains `invoke_workflow`, and `0.66b2` deprecates in-package `gen_ai.*` constants as conventions moved to `open-telemetry/semantic-conventions-genai@v0.1.0` while tracking `invoke_agent`, `execute_tool`, and W3C `traceparent` in MCP `params._meta`). Pair with AGY CLI `/context` token-category grid, `/usage` quota monitor, App Project Customizations token breakdown, and Gemini Enterprise Google Cloud Audit logging.
2. **Bounded MADR 4.0.0 Architectural Provenance (`zensical` Portal):** Maintain exactly 12 accepted MADR 4.0.0 ADRs (`docs/adrs/ADR-0001` `META` + `docs/adrs/ADR-0002`..`ADR-0012` bijected 1:1 to `L0`–`L10`), rendered cleanly via upstream `zensical==0.1.4` (`zensical.toml`) when publishing a static documentation portal. When an architectural choice evolves, supersede or revise the owning layer ADR in-place rather than spawning unbounded duplicate ADRs.
3. **Tamper-Evident Multi-Hours Compounding Convergence Manifest (`v3.4.6`, Schema `2.3.0`):** Govern all pinned surfaces, disjoint `L0`–`L10` layers, 9 cross-session routes, 7 flywheel stages plus semantically enforced `compounding_flywheel.multi_hour_cadence` (optional in schema for `v2.x`–`v3.2.x` backward compatibility; required and semantically validated in `scripts/verify_manifest.py` Gate `[07]` for `v3.3.0+` across **`6` declared** native Orca automation cycles [2026-12-05 readback: `#5`/`#6` enabled on the headless Noesis-WSL-SOTA runtime, native-Windows copies `bb0b3c70`/`c43a6700` disabled, no Mac automation with the `4` declared Mac cycle names]: unique IDs, ASCII-only 1–2 digit 5-field cron, vendor-mapped `provider != reviewer_provider`, cross-checked `--extra-agent-args=` allowlist excluding `-p` and `opencode`, `host_scope` <-> `deployment_state` bijection accepting `active_noesis` or `queued_noesis` for `noesis_remote`, non-bypassable `gate_command` allowlist excluding `make seal` from Cycle `#3`'s author gate, and zero custom scheduler wrappers; `orca.yaml` restricted strictly to 3 required upstream-parsed lifecycle keys `setupAgentStartupPolicy`, `scripts.setup`, `scripts.archive` + optional Orca `1.4.285` `worktree.sharedDirectories`), sunset calendars, security invariants, 12/12 ADR file SHA-256 digests + disk-set equality in Gate `[11]`, `38` consumer-backed clean-install registry pins (`UPSTREAM.md` + `upstream-map.toml` with version/SPDX parity and shell-safe `install_command` hygiene in Gate `[16]`), zero-wrapper native plugin pack (`plugins/agy-sota-practice/` with `4/4` canonical `evals/evals.json` datasets + `15/15` unified `scripts/check.sh` incl. `prek run actionlint --all-files`, keyless `tier3 validate --strict`, & local Ollama Tier-2 `similarity-check`), symmetric upstream `runtime_convergence_rationale` (`v3.4.0+`, Gate `[14]`), and saturation proof inside `manifest/compounding_manifest.v2.json`, validated against Draft 2020-12 `manifest/compounding_manifest.v2.schema.json` by stdlib-only `scripts/verify_manifest.py` across 18 deterministic gates (`--verify` exit `0` required in CI, including Gate `[15]` programmatic thin-adapter hook SLOC enforcement vs. scoped governance verifiers, Gate `[16]`, Gate `[17]`, and Gate `[18]`). Unkeyed SHA-256 sealing detects silent drift and tampering; cryptographic authenticity derives from signed Git commits/tags at human merge.
4. **Sunset Watchlist & Anti-Bloat GC Ratchet:** Run scheduled audits against every `deprecations_and_sunsets.sunsets[].detection_pattern` (including the effective `2026-11-30` model sunset cohort, `SEP-2596` legacy HTTP+SSE `2026-09-03` removal eligibility, and the `2027-07-28` MCP `SEP-2577` / `PR #2858` window), run `scripts/audit_ecosystem_hygiene.py --json --strict` for read-only non-secret host hygiene checks (supporting zero custom global hooks under native OS sandboxing via `native_sandbox_assumed: true`), reconcile local builtin doc drifts against live `https://antigravity.google/llms.txt` `.md` endpoints, and never raise token/byte/rule caps to accommodate bloat.
5. **LLM Surfaces vs. CNCF Infrastructure Measurement Boundary, Outbound-Only Mac Telemetry & Official UI Coverage Audit (`2026-12-06`):**
   - **Strict Plane Separation (Zero Overlap, Zero Custom HTML Renderers):**
     - **LLM Spend & Eval Surfaces:** **MLflow 3 GenAI** (`mlflow 3.18.0`, `ba41106d`, WSL loopback) + **Inspect View** (`inspect-ai 0.3.292`, `8e84f763`, wheel SHA-256 `65f33bf7...`; [Inspect View](https://inspect.aisi.org.uk/log-viewer)) + native AGY `/context` and `/usage`. MLflow `3.18.0` ([`genai_semconv.py#L42-L64`](https://github.com/mlflow/mlflow/blob/ba41106d110b67096384da12b6b85473457598db/mlflow/tracing/otel/translation/genai_semconv.py#L42-L64)) persists OTel GenAI traces with inclusive `input_tokens`, `output_tokens`, `total_tokens`, and `cache_read_input_tokens`; Inspect View ([`_model_output.py#L17-L52`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/8e84f7631fced9ee905474a042917b486b786473/src/inspect_ai/model/_model_output.py#L17-L52), [`_hooks.py#L557-L600`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/8e84f7631fced9ee905474a042917b486b786473/src/inspect_ai/hooks/_hooks.py#L557-L600)) records eval task logs, sample scores, retry/usage hooks, and native `input_tokens` (excluding reported cache reads/writes).
     - **Infrastructure Measurements via Grafana & the CNCF Stack (Strict Boundary):** Route **infrastructure-only** signals through the CNCF stack—never LLM prompt/transcript storage or custom LLM cost/eval UI panels:
       - **`open-telemetry/opentelemetry-collector`** (`Apache-2.0`, 7,833 stars): WSL/remote OTLP telemetry ingestion and routing pipeline (`0` live GenAI series at `05:52 UTC`; `0` local Mac OTLP listeners).
       - **`prometheus/prometheus`** (`Apache-2.0`, 68,202 stars) + **`prometheus/client_python`** (`Apache-2.0`, 4,384 stars) + **`prometheus/alertmanager`** (`Apache-2.0`, 8,723 stars): host/container CPU, RAM, GPU, disk, network, process uptime/restarts, collector queue/drop health, HTTP scrape latency, error-rate SLOs, and alerting.
       - **`grafana/loki`** (`AGPL-3.0`, 29,362 stars): redacted system, daemon, container, and collector operational logs (never raw secret files or unredacted LLM transcripts).
       - **`grafana/grafana`** (`AGPL-3.0`, 78,470 stars): infrastructure dashboards over Prometheus, Loki, and collector operational metrics (host saturation, storage/mount health, collector lag, alert state).
     - **ADRs & Campaign Checkpoints (`Zensical 0.1.4` + Sealed JSON Checkpoints):** Publish bounded 12-ADR documentation via `zensical==0.1.4` (`MIT`) and store campaign/handoff checkpoints as schema-validated SHA-256 JSON (`manifest/compounding_manifest.v2.json`, `.agents/schemas/handoff_packet.schema.json`, `measurement.json`). Mac `219/e7397` closed the `PR #60` bundled HTML renderer promotion at `0/60` and zero funding (`ADR-0011`).
   - **Audit of Official UI Feature Coverage vs. Measured Totals (`2026-12-06`):** Official UI capabilities MUST never be conflated with live observed production totals:
     - **WSL `588` live baseline (`2026-12-06T05:52:00Z`, `245/e7490`):** `0` live production MLflow traces, `1,209` `mockllm` Inspect logs with empty model usage, and `0` OTel Collector GenAI series.
     - **WSL-local synthetic dummy fixture (`245/e7490`, `WSL 588` receipt `2c7a3e77...` & `WSL 424/e11962` receipt `02e6da86...`):** exact agreement across Darwin `Harbor 0.27.0`, WSL `Scout 0.7.0`/`Inspect AI 0.3.292`/`Harbor 0.25.0`, and MLflow `3.18.0` on redacted `ATIF-v1.5` (`288` B, `7389c968...`): `60` ordinary input + `30` cache-read (`90` inclusive input in MLflow), `8` output, `98` total, absent cache creation and absent cost.
     - **Matched one-shot cross-host synthetic MLflow transport (`Home 242/e7514`, `Mac 181 -> Windows 51 permitted private SSH route -> WSL 588/e12037`, after WSL `484` zero baseline):** sent `2026-12-06T06:03:43.475225Z` (`HTTP 200`, `0` rejected spans), matched `2026-12-06T06:04:30.466Z` (`1` trace: `90` total input incl. `8` cache reads, `30` output, `120` total, absent cache creation and absent cost), `0` Mac sockets added and all `7` governed Mac ports clear (`MAC_BROKER_PORTS=0`). Kept strictly distinct from the WSL-local dummy fixture (`90/8/98`); proves ONE synthetic outbound transport path only and does NOT extrapolate to production volume or native exporters.
     - **Explicitly Unmeasured / Open (`Home 242/e7425`, `CI 245/e7508`, `Home 242/e7532`, `Mac 179/e7449`):** native Mac exporters (`7` Claude homes explicitly disable OTLP metrics/logs; `7` Codex homes contain `0` OTel tables; `0` local listeners on all `4` broker ports and both OTLP ports, `MAC_BROKER_PORTS=0`), production telemetry volume, live billing/cost outcomes, unexported cache-creation fields, and paid matched workflow pairs (`0`). Retained schema observations stay strictly versioned: two earlier AGY `1.5.24` startups reported `17` eager schemas and `48` deferred names without proving the current split, one `6th` request measured `0` full MCP schemas / `17` built-ins / `39` name-only MCP tools, and the current AGY `1.5.25` first request (`first_request_builtin_schemas`, `first_request_full_mcp_schemas`, `first_request_name_only_mcp_tools` all `null`) remains unmeasured (`79/e6226` and `245/e7508`). WSL Track 4A plugin parity (`0/7` at `05:41:51Z` `Hygiene 370` -> `7/7` at `05:54:36Z` `02bc2a09`: `3` enabled, `4` disabled, `5` strict pass, `2` strict fail on disabled plugins) proves configuration and strict-validation parity only.
   - **Delete-to-Add Telemetry & Token UI Decisions (Each Requiring Upstream Source, Measured Benchmark & Redaction Result):**

| Surface / Candidate & Upstream Source | L10 Decision | Upstream Claims vs. Our Measured Benchmark | Redaction, Privacy & Egress Result |
| :--- | :--- | :--- | :--- |
| **Live LLM Surfaces: MLflow 3 GenAI `3.18.0`** (`ba41106d`, `Apache-2.0`, 29,099 stars) + **Inspect View `0.3.292`** (`8e84f763`, `MIT`, 3,434 stars) + **OTel GenAI `v0.1.0`** (`d0e74ba6`, `Apache-2.0`) | **Adopt (Canonical LLM Spend & Eval Surfaces)** | Verified exact synthetic field mapping (`90/8/98` WSL-local fixture `2c7a3e77...`; `90/30/120` one-shot cross-host synthetic transport `Home 242/e7514`) and `1,209` `mockllm` Inspect logs (`0` live MLflow traces, `0` Collector GenAI series at `05:52 UTC`). | Outbound-only Mac transport (`MAC_BROKER_PORTS=0`, `0` local broker/OTLP listeners); pre-ingestion redaction control retained `0/13` injected markers and refused `7/7` malformed inputs (`245/e7490`). |
| **CNCF Infrastructure Stack: `Grafana` (`AGPL-3.0`) + `Prometheus` / `Alertmanager` (`Apache-2.0`) + `Loki` (`AGPL-3.0`) + `OTel Collector` (`Apache-2.0`)** | **Adopt (Infrastructure Measurements Only)** | Owns host/container/collector infrastructure telemetry exclusively; `0` live Collector GenAI series (`05:52 UTC`); `0` custom LLM panels built in Grafana. | Redacted operational metrics/logs only; zero raw secrets or unredacted LLM prompt transcripts routed to Loki/Prometheus; `0` local Mac OTLP listeners (`MAC_BROKER_PORTS=0`). |
| **Zensical `0.1.4`** (`MIT`, 6,341 stars) + **Sealed JSON Checkpoints** (`scripts/verify_manifest.py`) | **Adopt (ADRs & Campaign Checkpoints)** | Verified `zensical build --clean --strict` (`0` issues) and `18/18` deterministic SHA-256 manifest gates; supersedes retired PR #60 HTML renderer (`Mac 219/e7397`, `0/60`). | Pure static Markdown + non-secret JSON checkpoints; `gitleaks` + Gate `[15]` + Gate `[18]` enforce zero secret/path leaks. |
| **`langfuse/langfuse`** ([GitHub](https://github.com/langfuse/langfuse), `MIT` core + `ee/` EE license verified in `LICENSE`; absent from 648-star snapshot `9d40b94e`) & **`comet-ml/opik`** ([GitHub](https://github.com/comet-ml/opik), `Apache-2.0`, 23,572 stars in `9d40b94e`) | **Hold — Require Demonstrated Gap (Delete-to-Add)** | Upstreams claim LLM tracing, prompt management, and eval dashboards. **Measured:** `0` deployments and `0` demonstrated capability gaps beyond live MLflow 3 GenAI + Inspect View + SkillEvaluator + OTel GenAI `v0.1.0`. | Neither installed (`0` host mutations); OTLP ingestion redaction unverified. Re-open only with a documented capability gap over MLflow 3 GenAI + Inspect View and verified pre-export redaction. |
| **`SigNoz/signoz`** ([GitHub](https://github.com/SigNoz/signoz), `MIT` core + `ee/`/`cmd/enterprise/` EE license, 32,791 stars) & **`PostHog/posthog`** ([GitHub](https://github.com/PostHog/posthog), `MIT` FOSS + `ee/` EE license, 41,389 stars) | **Hold / Do Not Adopt (Delete-to-Add)** | Upstreams claim unified OTel APM/observability (`SigNoz`) and product analytics/session replay/AI observability (`PostHog`). **Measured:** `0` local deployments; duplicate CNCF Grafana/Prometheus/Loki + MLflow 3 GenAI without closing any measured gap. | Neither installed (`0` host mutations); broad event/session-replay capture expands PII redaction surface without verified controls. |
| **`getagentseal/codeburn`** ([GitHub](https://github.com/getagentseal/codeburn), `MIT`, 12,014 stars) & **`graykode/abtop`** ([GitHub](https://github.com/graykode/abtop), `MIT`, 3,902 stars) | **Hold / Do Not Adopt (Delete-to-Add)** | Upstreams claim local CLI token/cost tracking across 37 tools (`codeburn`) and htop-style Claude/Codex session/port monitoring (`abtop`). **Measured:** `0` local benchmark runs; duplicate native AGY `/context` & `/usage`, MLflow 3 GenAI, and Inspect View. | Neither installed (`0` host mutations); scraping local coding-agent session logs/ports lacks an audited allowlist redaction boundary and risks touching sensitive session artifacts. |

   - **Dated Provenance Ledger (`2026-12-06`):**
     - **Owner Public GitHub Stars Inventory:** `648` repositories captured `2026-12-06T05:37:00Z` (trigger `2026-12-06T05:36:30Z`), `418,217` bytes, SHA-256 `9d40b94eb1817c234fe7c99f326573a76ae4f7c1f062eeb4cdf426e0b9feca5e`.
     - **Signed 12-ADR Baseline Map (`39ccd8b1`):** `12,876` bytes, SHA-256 `d2a3352b787c29eae01b100a7707cf26df4de6b9e303136fddb4cd406e2f8a74`, refreshed against signed PR #63 `main` `dd89ca6f1bd6aa78cd70b0a56504f0435d534e4f` (tree `58f69eaeb636d80edd1083089a19058fc89aa644`).
     - **Live Host, Redaction & Transport Receipts:** `Home 242/e7425` (`mac-242-native-coverage-20261206.json`, SHA-256 `101e62a77ef6d330664fd04bc0dabe1b7b854ce5792d6efcbcf98407418ec433`), `Home 242/e7532` (original Mac `181` native exporter matrix SHA-256 `7c840eafbce3c1bb1909c971ce21a441c97c7d49f6d86f174a6b18962408a6d7`; permitted-transport receipt SHA-256 `d5c69f8c79a23b652c4e956a56fa5556b66cadbb8c68c49287c2e795048e1997`), `CI 245/e7490` (`home242-measurement.md`, `11,834` B, SHA-256 `1d123612b676042258cc77cabe2e64ee79897c61db614f3f706088988ff0639e`; `home242-redacted-evidence.zip`, `17,651` B, SHA-256 `70ad9a6fd43b38cdd8b3ec45765eeedba4f5c7036163fe2819b9ce0360b8f751`), `CI 245/e7508` (`qualification-update.json`, `1,466` B, SHA-256 `5f6da42e6a2e53be887779720aa2fdc6ed68364041e5660ff8c2ba0435551da1`, WSL Track 4A `02bc2a09`), `CI 245/e7579` + `WSL 424/e12120` (`harbor-027-qualification.json`, `8,781` B, SHA-256 `4e914a6dd56ed814209552b800c190d7864734d7a05512adb60f83f16a1a8c99`; `harbor-027-evidence.zip`, `129,953` B, SHA-256 `8f8a17c50ed1ee1e380c649318ba4afcade503a5654e0bedc076d4534b491acc`), `WSL 587/e12097` (`wsl587-e12097-four-venv-verification.json`, `3,623` B, SHA-256 `3c5f36904b5680c99097b6e8c073eb100a42b3e09c490b836cd2492dd9417cf2`), WSL receipts `02e6da86...` (`WSL 424/e11962`) and `2c7a3e77...` (`WSL 588`), and `Home 242/e7514` (`Mac 181 -> Windows 51 -> WSL 588/e12037`).

### Consequences

- **Good:** Single deterministic command (`python3 scripts/verify_manifest.py --verify`) proves schema validity, zero layer overlap, zero unpinned stub tokens, zero retiring model pins in active slots, 12/12 MADR 4.0 structural & SHA-256 integrity, 11/11 clean-install layer coverage, repo hygiene ratchets (`AGENTS.md`, skills, rules, hooks), `UPSTREAM.md`/`upstream-map.toml` parity, repo scaffolding/portal nav integrity, native AGY plugin pack/zero-wrapper compliance, and tamper-evident manifest root hash.
- **Good:** OpenTelemetry GenAI spans flow cleanly into any OTLP-compatible backend (Cloud Trace, Jaeger, Grafana Tempo, Phoenix, Langfuse OTLP) without vendor lock-in.
- **Bad:** Any authorized edit to an ADR file or upstream pin requires re-running `python3 scripts/verify_manifest.py --seal` and `--verify` before commit/merge; unsealed edits fail CI immediately by design.
- **Neutral:** `opentelemetry-semantic-conventions` remains in beta versioning (`0.66b2` on PyPI) and deprecates in-package `gen_ai.*` constants as GenAI semantic conventions moved to `open-telemetry/semantic-conventions-genai@v0.1.0`, requiring explicit version pinning rather than unpinned ranges.

### Confirmation

Execute the following deterministic fitness functions from the repository root (all commands MUST exit `0`):

```bash
# 1. Verify all 18 cryptographic, schema, ADR MADR-4, clean-install, saturation, hygiene, upstream parity, portal, and native plugin gates (twice for determinism)
python3 scripts/verify_manifest.py --verify
python3 scripts/verify_manifest.py --verify

# 2. Execute full manifest + 40+ adversarial mutation + scorecard unit test suite (part of >= MIN_UNITTESTS zero-skip suite)
python3 -m unittest tests/test_manifest_v2.py -v

# 3. Run read-only zero-secret host ecosystem hygiene audit (strict)
python3 scripts/audit_ecosystem_hygiene.py --json --strict

# 4. Validate Zensical portal TOML syntax (and build strictly when zensical CLI is installed)
python3 -c "import tomllib, pathlib; tomllib.loads(pathlib.Path('zensical.toml').read_text(encoding='utf-8')); print('ZENSICAL_TOML_OK')"
```

## Pros and Cons of the Options

### Option 1: OpenTelemetry GenAI + AGY Native Observability + Bounded MADR 4.0.0 (`zensical`) + Stdlib SHA-256 Manifest v2

- **Good:** Vendor-neutral tracing (`OTLP` + GenAI semconv), zero-dependency cryptographic verification (`Python 3` stdlib), strict MADR 4.0.0 compliance, and mechanical prevention of ADR sprawl, doc drift, and silent bloat.
- **Good:** Passes all 5 Zero-Self-Invention falsification checks: builds strictly on upstream OTel, MADR 4.0.0, Zensical, JSON Schema Draft 2020-12, and AGY SDK/CLI telemetry; `scripts/verify_manifest.py` is a pure declarative governance gate with zero duplicated runtime engine.
- **Bad:** Requires disciplined `--seal` execution whenever an ADR or upstream pin changes.

### Option 2: Unsealed Wiki / Freeform Markdown Architecture Docs + Ad-Hoc JSON Logs

- **Good:** Low upfront authoring effort.
- **Bad:** Architecture docs silently drift from installed versions within days; ad-hoc JSON logs lose trace correlation across subagents and MCP tool boundaries; zero CI enforcement against retiring models or unpinned stub tokens. **Rejected.**

### Option 3: Proprietary Custom Telemetry SDK & Custom YAML Governance Framework

- **Good:** Tailored field names for a single team.
- **Bad:** Fails the **Zero-Self-Invention falsification gate**: duplicates OpenTelemetry GenAI semantic conventions, duplicates JSON Schema Draft 2020-12, and duplicates Zensical/MADR 4.0.0 without improving capability. **Rejected.**

### Option 4: Unbounded Append-Only ADR Directory Without Manifest Hashing or GC Ratchets

- **Good:** Preserves every historical brainstorm file indefinitely.
- **Bad:** Causes ADR sprawl (`N >> 12`), contradicting active guidance, bloated retrieval indexes, and unverified drift between ADR prose and actual pinned dependencies. **Rejected.**

## Clean Upstream Installation & Adapter Boundary

All versions below are verified live against PyPI JSON API and GitHub Releases API as of `2026-11-28` (isolated via `uv`; zero global `pip` pollution):

| Component | Channel | Verified Pin (`2026-11-28`) | Clean Pinned Install Command | Post-Install Verify Command |
| :--- | :--- | :--- | :--- | :--- |
| `google-antigravity` (native OTel since `0.1.5`) | PyPI (`uv`) | `0.1.24` | `uv add --group sdk google-antigravity==0.1.24` | `uv run --group sdk python -c "import google.antigravity as ag, sys, importlib.metadata as m; v = m.version('google-antigravity'); print(ag.__name__, v); sys.exit(v != '0.1.24')"` |
| `opentelemetry-sdk` | PyPI (`uv`) | `1.45.2` | `uv add --group sdk opentelemetry-sdk==1.45.2` | `uv run --group sdk python -c "import opentelemetry.sdk, sys, importlib.metadata as m; v = m.version('opentelemetry-sdk'); print(v); sys.exit(v != '1.45.2')"` |
| `opentelemetry-exporter-otlp` | PyPI (`uv`) | `1.45.2` | `uv add --group sdk opentelemetry-exporter-otlp==1.45.2` | `uv run --group sdk python -c "import opentelemetry.exporter.otlp, sys, importlib.metadata as m; v = m.version('opentelemetry-exporter-otlp'); print(v); sys.exit(v != '1.45.2')"` |
| `opentelemetry-semantic-conventions` | PyPI (`uv`) | `0.66b2` | `uv add --group sdk opentelemetry-semantic-conventions==0.66b2` | `uv run --group sdk python -c "import opentelemetry.semconv, sys, importlib.metadata as m; v = m.version('opentelemetry-semantic-conventions'); print(v); sys.exit(v != '0.66b2')"` |
| `zensical` (MADR 4.0 ADR docs portal) | PyPI (`uv tool`) | `0.1.4` | `uv tool install zensical==0.1.4` | `zensical --version` |
| `MADR` Specification | GitHub Release (Spec) | `4.0.0` | Spec template (`https://adr.github.io/madr/`) | Enforced by `python3 scripts/verify_manifest.py --verify` |
| `JSON Schema Draft 2020-12 & Python 3.12+ Stdlib` | Spec / Python Stdlib | Draft `2020-12` / Python `3.12+` stdlib | Zero external install required (implemented in-repo by governance verifier `scripts/verify_manifest.py`) | `python3 scripts/verify_manifest.py --verify` |

**Thin-Adapter Boundary:** Custom code in `L10` is strictly limited to declarative JSON Schema (`manifest/compounding_manifest.v2.schema.json`), declarative OTLP exporter configuration (`OTEL_EXPORTER_OTLP_ENDPOINT`), Zensical site config (`zensical.toml`), and the stdlib-only SHA-256 manifest/ADR seal verifier (`scripts/verify_manifest.py`). Never build custom trace collectors, custom span wire formats, or custom static-site generators.

## More Information

- OpenTelemetry GenAI Semantic Conventions (`v0.1.0`, commit `d0e74ba6c48bcc4ded473b1828a8212f06b23753`, `2026-11-21`, Apache-2.0; replaces moved `opentelemetry.io/docs/specs/semconv/gen-ai/` stubs): https://github.com/open-telemetry/semantic-conventions-genai/releases/tag/v0.1.0
- OpenTelemetry Python SDK & Packages: https://github.com/open-telemetry/opentelemetry-python, https://pypi.org/project/opentelemetry-sdk/, https://pypi.org/project/opentelemetry-exporter-otlp/, https://pypi.org/project/opentelemetry-semantic-conventions/
- Google Antigravity Python SDK (`0.1.24`, native OTel): https://antigravity.google/docs/sdk/overview.md and https://pypi.org/project/google-antigravity/
- Antigravity Changelog & Live Docs Index: https://antigravity.google/docs/changelog.md and https://antigravity.google/llms.txt
- MADR 4.0.0 Specification: https://adr.github.io/madr/ and https://github.com/adr/madr/releases/tag/4.0.0
- Zensical Docs Portal: https://zensical.org/ and https://pypi.org/project/zensical/
- JSON Schema Draft 2020-12: https://json-schema.org/draft/2020-12/schema
- Empirical Anti-Bloat & Compounding Citations: https://arxiv.org/abs/2602.11988, https://arxiv.org/abs/2510.04618, https://arxiv.org/abs/2602.12670, https://every.to/guides/compound-engineering
- LLM Spend/Eval & CNCF Infrastructure Upstreams (`2026-12-06`): [MLflow 3.18.0 OTel GenAI (`ba41106d`)](https://github.com/mlflow/mlflow/blob/ba41106d110b67096384da12b6b85473457598db/mlflow/tracing/otel/translation/genai_semconv.py#L42-L64), [Inspect View (`inspect-ai 0.3.292` @ `8e84f763`)](https://inspect.aisi.org.uk/log-viewer), [OTel Collector](https://github.com/open-telemetry/opentelemetry-collector), [Prometheus](https://github.com/prometheus/prometheus), [Alertmanager](https://github.com/prometheus/alertmanager), [Grafana](https://github.com/grafana/grafana), [Grafana Loki](https://github.com/grafana/loki)
- Repository Cross-References: [ADR & Convergence Practice](../adr-and-convergence-practice.md), [Compounding Flywheel](../compounding-flywheel.md), [Clean Install Registry](../clean-install-registry.md), [Manifest Guide](../manifest-guide.md)
