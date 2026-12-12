---
id: ADR-0003
layer: L1
status: accepted
date: 2026-12-02
decision-makers: SOTA Convergence Swarm (Verified 2026-12-12)
consulted: [sota-ecosystem, cross-session, changelogs, best-practices]
informed: [verifier, coordinator]
---

# ADR-0003: Frontier Models, Thinking Effort Routing, Local Runtimes & Sunset Enforcement (`L1`)

## Context and Problem Statement

Layer `L1` governs foundation model selection, reasoning-effort budgeting, dual-model planning/execution routing, on-device/local inference fallback, and active sunset enforcement across all Google Antigravity (AGY) surfaces and programmatic pipelines.

As of December 2, 2026, three operational imperatives govern `L1`:

1. **Effective Model Sunset (`2026-11-30` — Live as of `2026-12-01`/`02`):** Per live `https://antigravity.google/docs/models.md` and `https://antigravity.google/docs/enterprise.md` (verified `2026-12-02`), the November 30, 2026 hosted-model cutoff is now **effective**: `GPT-OSS-120b` and `Claude Sonnet/Opus 4.6` are absent from AGY's hosted roster, while `Gemini 4 Argon` and `Gemini 3.8 Flash` remain accessible strictly as **Gemini Enterprise-only legacy** compatibility models and remain banned from all active greenfield slots (alongside Anthropic `claude-sonnet-4-5-20250929` and OpenAI Agent Builder / `/v1/prompts`). Any unpinned default or hardcoded legacy slug in CLI scripts, `settings.json` `"orchestrator"` configs, CI workflows, or SDK pipelines fails CI/manifest gates or suffers outages.
2. **Quality-Priority Frontier Utilization Across All Harnesses (Zero Sub-Frontier Coding Spillover):** Live `2026-11-28` Artificial Analysis Intelligence Index (`II v5.0.2`) and Coding Agent Index (`CAI`) telemetry shows a steep `22.6`–`44.7`-point capability cliff between Tier-1 frontier models (`Claude Fable 5.2` II `64.8` / CAI `58.2`, `GPT-6.2 Astra` II `62.2` / CAI `53.1`, `Gemini 4 Neon XHigh` II `61.5`, `Gemini 4 Carbon High` II `60.1`, `Claude Opus 5.5` II `59.1` / CAI `58.2`) and sub-frontier / local coding models (`Claude Haiku 5.5` II `36.5` — `22.6`–`28.3` pts behind; `DeepSeek V4.1 Flash` II `32.4`; widening to a `>40`-point cliff of `44.7` pts vs. local `Qwen3.8 27B` II `20.1` / TB 4.1 `5.6%`). Routing coding or architectural reasoning to sub-frontier or local 27B models degrades reliability without justification when multi-account frontier capacity is available.
3. **Apple Silicon GPU Specialization & Native Routing Hygiene:** Local Apple Silicon unified memory delivers orders-of-magnitude higher leverage when dedicated strictly to **SOTA local embeddings** (`thenlper/gte-small` in XERJ Candle + live Ollama `v0.40.19` `nemotron-3.5-embed:8b-q8_0` [`8.5 GB`, `4096`-dim] & Apple Silicon MLX `embeddinggemma-2:740m-mxfp8` [`1.4 GB`, Apache-2.0, `768`-dim multimodal]; Ollama `v0.40.19` has no native `/api/rerank` or official `/library/` reranker so community rerankers are excluded under zero-wrappers) rather than sub-frontier local code generation, while hosted inference stays strictly on native AGY/Claude/Codex routing without consumer-OAuth proxy middleware.

How should `L1` standardize quality-priority frontier model utilization across all active runtimes, effort tiers, local embedding specialization, and deterministic sunset hygiene with zero custom router self-invention?

## Decision Drivers

- **Zero Regression Past the Effective `2026-11-30` Model Sunset:** Keep all active-slot bans enforced on sunset slugs (`Gemini 4 Argon`, `Gemini 3.8 Flash` [Gemini Enterprise-only legacy], `GPT-OSS-120b`, `Claude 4.6` [absent from AGY]) and block re-introduction via CI/manifest regex gates.
- **Cost, Latency & Context-Window Optimization:** Pair frontier planning depth (up to 512K context on Gemini 4 Neon, deep long-horizon reasoning on Gemini 4 Carbon) with fast execution (`Gemini 4 Hydrogen`) and explicit thinking effort budgets (`low`, `medium`, `high`, `xhigh`, `max`).
- **Native-First Routing & Zero Custom Proxy Glue:** Adopt AGY's built-in `Orchestrator` and direct official provider SDKs rather than writing bespoke prompt-routing middleware or pinning unconsumed on-device runtimes (`litert-lm` and `LocalOpenAIAgentConfig` pruned on `2026-12-05` after confirming zero consumers on any plane).
- **Compliance & Billing Boundary Integrity:** Respect plan entitlements (Free/Plus vs. Paid Pro/Ultra vs. Gemini Enterprise / GCP Pay As You Go) and never wrap consumer OAuth sessions inside unauthorized third-party routers.
- **Local GPU Specialization & Optional Unpinned Offline Escape Hatch:** Dedicate Apple Silicon unified memory to local embeddings (Ollama/MLX/XERJ); SDK `LiteRTAgentConfig` and `LocalOpenAIAgentConfig` remain available in `google-antigravity==0.1.24` (not adopted; `litert-lm` and `LocalOpenAIAgentConfig` pins pruned `2026-12-05`).

## Considered Options

1. **Option 1 (Chosen): Native AGY Post-Nov-30 Frontier Lineup + Native `Orchestrator` + Explicit Effort Tiers + Local Embedding Plane (with Automated Sunset Gate; SDK `LiteRTAgentConfig` / `LocalOpenAIAgentConfig` available in `google-antigravity==0.1.24` but not adopted — pins pruned `2026-12-05`).**
2. **Option 2 (Rejected): Custom Multi-Provider Proxy / Self-Invented Routing Middleware (e.g., bespoke LiteLLM-style wrapper or custom classifier routing across arbitrary hosted APIs).**
3. **Option 3 (Rejected): Static Single-Model Pinning or Retaining Legacy Pre-Nov-30 Defaults (e.g., pinning unverified defaults or leaving retiring Gemini 3.8 / Argon / Claude 4.6 / GPT-OSS-120b slugs in scripts).**
4. **Option 4 (Rejected): Local-Only Execution Everywhere (dropping hosted frontier models in favor of on-device LiteRT/Ollama exclusively).**

## Decision Outcome

Chosen option: **Option 1 — Native AGY Post-Nov-30 Frontier Lineup + Native `Orchestrator` + Explicit Effort Tiers + Local Embedding Plane** *(with SDK `LiteRTAgentConfig` / `LocalOpenAIAgentConfig` available in `google-antigravity==0.1.24`, not adopted)*, because it maximizes reasoning quality per quota unit using zero-glue native AGY primitives while deterministically guaranteeing zero `2026-11-30` sunset breakage and dedicating local Apple Silicon GPU strictly to embeddings.

**2026-12-12 L1 Living ADR Amendment (Balanced Tri-Runtime Frontier Roster & Codex `0.177.3` / `GPT-6.3 Astra` Standard-Service Effort Governance):**
- **Date:** `2026-12-12`
- **Evidence:** Owner `2026-12-12 02:21 EST` constitutional directive (`adr-madr4-review`, `0` `ADR-0013`) and December 2026 live workstation harness verification (`Antigravity App 2.37.0` / `agy 1.5.27`, `Claude Code 2.1.x` [`2.1.337` cleared; `2.1.341` Mac live], and `Codex 0.177.3` running `gpt-6.3-astra` on Standard service).
- **Consequence:** Codifies balanced tri-runtime frontier orchestration across **Antigravity**, **Claude Code `2.1.x`**, and **Codex `0.177.3` / `GPT-6.3 Astra`** under explicit Standard-service effort controls: Codex enforces `service_tier="default"` and `features.fast_mode=false` with a standing `high` default reasoning effort, permitting opt-in bounded persistent execution strictly with mandatory immediate Stop/Yield and automatic revert-to-`high` once the bounded task completes. Retains zero sub-frontier coding spillover and strict `2026-11-30` sunset enforcement across all three vendor families (`Gemini <-> Claude <-> GPT`). Prior states remain traceable in Git.
- **Revisit condition:** Amend in place when frontier model rosters, `GPT-6.3 Astra` / `Claude 5.x` / `Gemini 4` effort calibrations, or provider Standard-service tier semantics change.

Canonical active `L1` quality-priority frontier roster (live-verified `2026-11-28`, Artificial Analysis `II v5.0.2` / `CAI`, strictly post-Nov-30 compliant):

| Slot / Role | Canonical Active Selection | Live Benchmark (`2026-11-28`) & Effort Calibration | Plan / Surface Scope |
| :--- | :--- | :--- | :--- |
| **#1 Frontier Architect & Claude Code Primary** | **`claude-fable-5-2`** (1M ctx) | **II `64.8`** (Max) · **CAI `58.2`** (`high`; `high`/`xhigh` outperforms `max` `55.7` on multi-step agent loops; `xhigh`/`max` for single-turn proofs) | Claude Code `2.1.332` (`5` accounts = `4` Orca + `1` system; `advisorModel: claude-fable-5-2`), conditional Pi `1.7.0` |
| **#2 Frontier Deep Coder & Adversarial Reviewer** | **`gpt-6.3-astra`** (Standard service) + **`gpt-6.2-astra`** (1M ctx) / **`codex -p sol`** (`gpt-6.2-sol`) | **Codex `0.177.3` / `GPT-6.3 Astra`:** `service_tier="default"`, `features.fast_mode=false`, standing `high` default (opt-in bounded persistent mode strictly with immediate Stop/Yield and revert-to-`high`); prior `2026-11-28` baselines: **Astra II `62.2`** · **CAI `53.1`** (`xhigh`, TB-Sci `78.1%`); **Sol II `57.3`** (`xhigh` for rapid Tier-1 sweeps) | Codex CLI `0.177.3` Mac live upstream-stable (`0.175.0` Wave 4 baseline; `3/5` paid frontier-capable Orca accounts out of `5` total; `2/5` Free-tier excluded from frontier turns), `codex@openai-codex v1.0.6`, conditional Pi harness |
| **#3 AGY Primary Interactive Default** | **`gemini-4-neon`** (`gemini-4-neon-xhigh`, 512K ctx in AGY) | **II `61.5`** (`XHigh`), FC 2.0 `44.4%` (`low`/`medium`/`high`/`xhigh`/`max`) | Paid Google AI Pro, Ultra, Gemini Enterprise (`App 2.37.0`, `agy 1.5.22`, IDE Extensions) |
| **#4 Long-Horizon SWE / Science / >512K Ctx** | **`gemini-4-carbon`** (`gemini-4-carbon-high`) | **II `60.1`** (`High`), TB 4.1 `66.2%`, **CAI `55.5`** | Paid Pro, Ultra, Gemini Enterprise (AGY) |
| **#5 Hosted Cross-Vendor Reviewer & Subagent Lead** | **`claude-opus-5-5`** / **`claude-sonnet-5-5`** (thinking) | **Opus II `59.1`** / **CAI `58.2`** (Max) / GDPval `1866`; **Sonnet II `54.7`** / **CAI `56.3`** | AGY hosted partner roster (`claude-opus-5-5-high`), Claude Code `teammateDefaultModel: opus` & `CLAUDE_CODE_WORKFLOW_SUBAGENT_MODEL: claude-opus-5-5` |
| **Fast Frontier Executor / Free & SDK Default** | **`gemini-4-hydrogen`** (`gemini-4-hydrogen-xhigh`) | **II `54.1`** (`XHigh`), **CAI `52.3`** (4 thinking levels) | **All AGY plans** (Free, Plus, Pro, Ultra, Enterprise) & Python SDK `0.1.24` default |
| **Dual-Model Planner/Executor Router** | AGY **`Orchestrator`** (CLI: `gemini-pro-orchestrator-neon` or `gemini-pro-orchestrator`) | Native dual-model router (`Neon`/`Carbon`/`Claude Opus 5.5` Planner + `Hydrogen` Executor; Enterprise locked to Carbon High + Hydrogen High) | **Paid AGY plans only** (Pro, Ultra, Enterprise — unavailable on Free/Plus; bypass CLI `Orchestrator` on pure quality-priority turns where `Neon XHigh` / `Carbon High` dominates) |
| **Apple Silicon Local GPU Plane (Embeddings ONLY)** | **XERJ Candle `thenlper/gte-small`** (`384`-dim) + **Live Ollama `v0.40.19` installed:** `nemotron-3.5-embed:8b-q8_0` (`8.5 GB`, `4096`-dim) & MLX **`embeddinggemma-2:740m-mxfp8`** (`1.4 GB`, Apache-2.0, `768`-dim multimodal) *(zero Ollama reranker wrappers since Ollama `0.40.19` returns `404` on `/api/rerank` and ships `0` official `/library/` rerankers; `litert-lm` and `LocalOpenAIAgentConfig` pruned from active pins `2026-12-05` due to zero consumers)* | `gte-small` (+7.5 nDCG@10 over MiniLM, 384d `/_memory` exact match); `nemotron-3.5-embed:8b-q8_0` `#1 RTEB-16 = 78.46` (live Tier-2 `similarity-check` backend); `embeddinggemma-2:740m-mxfp8` Apache-2.0 MLX MTEB Code `78.68` + multimodal VisDoc | Local `org.xerj.node` (`:9200`), Ollama `v0.40.19` (`:11434`, both models live-probed `200 OK` on `/v1/embeddings`); **zero sub-frontier coding spillover** (local `qwen3.8:27b` `18 GB` II `20.1` / TB4.1 `5.6%`, `Haiku 5.5` II `36.5`, `DeepSeek V4.1 Flash` II `32.4` excluded from coding paths) |
| **Explicitly Banned Active Slots (`2026-11-30` Effective Sunset)** | **None allowed:** `gemini-4-argon`, `gemini-3.8-flash` *(Gemini Enterprise-only legacy)*, `gpt-oss-120b`, `claude-sonnet-4-6`, `claude-opus-4-6` *(absent from AGY)* | Hard CI & manifest verification fail (`exit 1`) | All active surfaces, scripts, manifests, and CI workflows |

**Routing decision (2026-12-03).** Choose the route by the credential and workload.

| Workload | Current route | Admission boundary |
| --- | --- | --- |
| Interactive consumer subscription | Sign in through the provider’s supported native client. | Keep the session with that client. A framework or gateway must never forward consumer-login credentials. |
| Local embeddings or an approved offline workload | Call the selected loopback runtime directly. Mac policy identifies Ollama and optional MLX. Direct loopback vLLM is also an option when the executing host provides a compatible server and the requested model. [Mac runtime policy](https://github.com/seathatflowsinourveins/mac-sota-ecosystem/blob/233fa266aef9946e7575d87f32e05f76239ef0f9/core/runtime-configs/local-models.example.toml#L11-L15) | Keep the existing model and task restrictions above. Local typed-decision accuracy and latency still need measurement before use as a judge. |
| Programmatic inference | Use the official provider SDK with an independently scoped API credential and an explicit model, or call an approved local backend. | Admission belongs to the executing host and workload. Verify the provider, model and permitted connections, including retries and fallbacks. Unresolved identity or missing evidence holds the request. |

**Workload routing (2026-12-04).** Prefer eligible native Codex or Antigravity Gemini for heavy general work. Select an entitled Claude model for a suitable workload or opposite-family review. Fable on qualifying plans draws from both overall weekly usage and a Fable pool of up to half the shared weekly allowance. Orca reports each pool against its own limit. Check both without halving the reported Fable headroom. Keep a healthy selected profile at or above 15% when its authorized allocation covers the workload. Retain Opus 5.5 where its own windows and entitlement permit. For useful API work, reserve against one identified grant on an approved product route and reconcile the actual provider, model, usage and charge. Distinct credential aliases can share that grant. The native subscription, native extra usage and Console balance have separate billing evidence. [Fable plan terms](https://support.claude.com/en/articles/15424964-claude-fable-models-on-your-plan) · [Monthly Console credits](https://support.claude.com/en/articles/17154008-monthly-api-credits-for-max-ultra-and-team-plans)

**Mac gateway hold.** Bifrost `transports/v2.7.0` is staged disabled with zero admitted gateway inference. Reopening requires release-supported relay disablement or effective provider denial before connection, while permitted local inference continues to work. Mac policy also rejects the retired OmniRoute binding. Its protected health and catalog responses establish reachability and discovery only. The optional `v3.8.54` System One endpoint and default-off Jev combo strategy confer no host admission. A future API-key-only pilot requires an explicit host policy change, artifact provenance, authentication, a restricted non-management key, exact model and connection scope, successful permitted inference and refusal outside scope. Leave the paid external combo decision disabled. A different host must satisfy its own policy and verify every reachable fallback. Keep consumer OAuth in native clients and `MAC_BROKER_PORTS=0`. [Landed Mac routing policy](https://github.com/seathatflowsinourveins/mac-sota-ecosystem/blob/c2c5ec699a0554dc71e9a0e1f38767ee1c70e559/docs/adr/ADR-0004.md) · [Mac service policy](https://github.com/seathatflowsinourveins/mac-sota-ecosystem/blob/c2c5ec699a0554dc71e9a0e1f38767ee1c70e559/docs/adr/ADR-0008.md) · [OmniRoute System One handler](https://github.com/cheaper-inference/OmniRoute/blob/1c880c5c95b3f0240d5e4c6c8f0947ec46b5d25e/src/app/api/v1/_shared/systemOneRoute.ts) · [Combo decision flag](https://github.com/cheaper-inference/OmniRoute/blob/1c880c5c95b3f0240d5e4c6c8f0947ec46b5d25e/src/shared/constants/featureFlagDefinitionsSystemOne.ts)

**Token efficiency, prompt-cache prefix discipline & L1 routing/compression decisions (2026-12-06).** Keep prompt-cache prefixes byte-immutable across turns: Gemini 4 implicit caching (`>= 4,096` stable prefix tokens, `2,050+` incremental latch) and Anthropic prompt caching (strict `Tools -> System -> Messages` order, `5m`/`1h` TTL) both invalidate cached KV prefixes whenever middleware rewrites earlier turns, mutates tool schemas, or injects dynamic headers. Terse-output rules only help when kept compact inside `AGENTS.md` / `.agents/rules/` budgets without stripping verification locators or tool-call syntax, while input-compressing local proxies add a hop, risk cache-prefix churn, and remain held from host admission—a candidate proxy admission hold that is strictly separate from the Mac broker-port rule (`MAC_BROKER_PORTS=0`), where the signed Mac doctor at [`f071a1cb`](https://github.com/seathatflowsinourveins/mac-sota-ecosystem/commit/f071a1cb) (`seathatflowsinourveins/mac-sota-ecosystem`) accepts loopback XERJ (`9200`) and Ollama (`11434`), flags `7497` even on loopback, and rejects a non-loopback XERJ bind (`55/e8014`). Under `Mac 179/e7449` and `CI 245/e7490` / `e7508`, `0` paid paired workflow arms were admitted (`paid_matched_pairs = 0`, `observed_cache_or_cost_savings = null`), so all upstream percentage-saving claims below remain strictly distinguished from our measurements and no efficiency ranking is asserted; live paid paired A/B comparisons remain explicitly scoped to **`V1.1+`**.

| Candidate & Upstream Source (Dated 648-Star Inventory `9d40b94e`) | L1 Decision | Upstream Claims vs. Our Measured Benchmark | Redaction, Privacy & Isolation Result |
| :--- | :--- | :--- | :--- |
| **Native AGY Frontier Roster + `Orchestrator` + Direct Official Provider SDKs** ([AGY Models](https://antigravity.google/docs/models.md), [Gemini Caching](https://ai.google.dev/gemini-api/docs/caching), [Claude Caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching); Proprietary / SDK `Apache-2.0`) | **Adopt (Reference Baseline)** | Live `2026-11-28` Artificial Analysis `II v5.0.2` / `CAI` benchmarks govern slot quality. Paired token-efficiency metrics (`uncached_input`, `output`, `cache_read`, `cache_creation`, `retries`, `tokens_per_verified_task`) are **unmeasured** (`0` admitted paid runs, `Mac 179/e7449`, `CI 245/e7490`). | Zero secret egress; consumer OAuth stays strictly in first-party clients (`MAC_BROKER_PORTS=0`, `Home 242/e7425`). Pre-ingestion synthetic redaction gate (`245/e7490`) retained `0/13` injected marker classes and refused `7/7` malformed inputs. |
| **`NVIDIA-NeMo/Switchyard`** ([GitHub](https://github.com/NVIDIA-NeMo/Switchyard), `Apache-2.0`, 3,838 stars, pushed `2026-12-05`) | **Hold / Defer (Delete-to-Add)** | Upstream claims native OpenAI/Anthropic-compatible multi-provider routing and benchmarking. **Measured:** `0` local/hosted runs and `0` cache-hit or latency measurements; duplicates native `Orchestrator` and direct official SDKs while adding an unadmitted proxy hop. | Not installed (`0` host mutations); prompt/response redaction through router logs is unverified. Any future API-key-only pilot on a non-Mac host requires payload-redaction proof and explicit host policy. |
| **`cheaper-inference/OmniRoute`** ([GitHub](https://github.com/cheaper-inference/OmniRoute), `MIT`, 92,455 stars; `v3.8.54` `1c880c5c`) | **Reject / Hold (Retired Mac Binding)** | Upstream claims 375-provider / 1,400+ model gateway routing, quota-aware fallback, caching, and token counting. **Measured:** protected health/catalog checks proved reachability/discovery only; `0` admitted Mac inference runs; retired binding rejected by Mac routing policy. | Not admitted on Mac; consumer OAuth/stealth proxying prohibited (distinct from the Mac broker-port rule `MAC_BROKER_PORTS=0` verified by Mac doctor `f071a1cb`). Any non-Mac API-key pilot requires restricted key scope, refusal-outside-scope proof, and verified log redaction. |
| **`JuliusBrussee/caveman@v5.1.0`** ([GitHub](https://github.com/JuliusBrussee/caveman/tree/35c0b3066f039a5e49f07faec2585270da15e37f), `Apache-2.0`, 125,114 stars; 7-day cooldown clears `2026-12-07T05:32:43Z`) | **Hold / Defer (Cooldown & Unmeasured Lift)** | Upstream claims shorter answers and smaller tool outputs via skill + local proxy with recoverable originals. **External vendor trial (version-specific, not our measurement):** [Caveman's earlier six-fixture vendor trial](https://docs.caveman.so/caveman/benchmarks) reported `18/18` exact answers for direct Claude and Caveman (vs. `15/18` for Headroom `0.33.0`) and `33.2%` lower aggregate input for Caveman while explicitly summing cached and uncached token buckets without price weighting. **Our local measurement:** `0` paired A/B runs (`Mac 179/e7449`, `CI 245/e7490`); local cost savings, accuracy/locator fidelity, and proxy cache-prefix impact are **unmeasured**. | Not installed (`0` host mutations); proxy recovery-store secret/PII redaction is unverified and local proxy mode remains held from host admission (distinct from the Mac broker-port rule `MAC_BROKER_PORTS=0`). Post-cooldown skill-only pilots require `SkillEvaluator` Tiers 1–3 (`skill_lift >= +0.05`) plus paired cache/accuracy proof under `V1.1+`. |
| **`headroomlabs-ai/headroom@v0.45.0`** ([GitHub](https://github.com/headroomlabs-ai/headroom/tree/ce0460cfa8598dc939243dbc7aec4b2d35f4e44a), `Apache-2.0`, 81,581 stars; cooled) | **Hold / Defer (Unmeasured Cache & Fidelity)** | Upstream README claims (via library, proxy, or MCP server): *"Measured: 21–57% fewer input tokens on four agent scenarios, 90%+ on repeated JSON arrays and log lines, little on prose."* **External vendor trial (version-specific, not our measurement):** [Caveman's six-fixture vendor trial](https://docs.caveman.so/caveman/benchmarks) recorded `15/18` exact answers for Headroom `0.33.0` (vs. `18/18` for direct Claude), summing cached and uncached buckets without price weighting. **Our local measurement:** `0` paired A/B runs (`Mac 179/e7449`, `CI 245/e7490`); actual token delta, prefix-cache invalidation on compressed history, and answer fidelity on `v0.45.0` are **unmeasured**. | Not installed (`0` host mutations); compression-pipeline secret/PII handling and egress are unverified. Any future library-only pilot (zero Mac proxy ports) requires pre-ingestion redaction proof and cold/warm cache measurement. |
| **Overlapping Prompt/Text Stars:** `drona23/claude-token-efficient` (`MIT`, 6,242 stars), `ranxianglei/billion-context` (`MIT` verified in `LICENSE`, 9,088 stars), `toon-format/toon` (`MIT`, 25,685 stars), `yamadashy/repomix` (`MIT`, 29,640 stars) | **Hold / Do Not Adopt (Delete-to-Add)** | Upstreams claim terse `CLAUDE.md` output reduction, multi-session compression, compact TOON JSON serialization, and single-file repo packing. **Measured:** `0` paired A/B runs; `claude-token-efficient` overlaps `AGENTS.md` ratchets without Tier-3 lift; `repomix` bulk packing contradicts targeted `L7` AST/hybrid retrieval; `toon` and `billion-context` lack paired accuracy and cache-prefix evidence. | None installed (`0` host mutations). `repomix` whole-repo packing expands accidental secret-inclusion risk if run without strict ignore/gitleaks gating; `billion-context` state-store redaction is unverified. |

### Consequences

- **Good:** Eliminates `2026-11-30` hard breakage across interactive sessions, headless `agy -p` jobs, and SDK scripts; captures native dual-model cost/latency savings via `Orchestrator` without maintaining routing code; enables cross-model adversarial review (Gemini 4 vs. Claude 5.5) under unified AGY auth; dedicates Apple Silicon unified memory cleanly to local embeddings (`Ollama`/`MLX`/`XERJ`) while keeping SDK `LiteRTAgentConfig` / `LocalOpenAIAgentConfig` available (not adopted) if an offline bot trigger arises.
- **Good:** Explicit model pinning in SDK `LocalAgentConfig(model="gemini-4-hydrogen")` immunizes automated pipelines against historical SDK default drift (`3.5 → 3.6 → 3.7 → 3.8 → gemini-4-hydrogen` across `v0.1.0`–`v0.1.24`).
- **Bad:** Paid frontier models (`Gemini 4 Neon`, `Carbon`, `Claude 5.5`) and `Orchestrator` are unavailable on Free/Plus tiers (Free accounts are bounded to `Gemini 4 Hydrogen` post-Nov-30), and Gemini Enterprise restricts `Orchestrator` to Carbon (High) + Hydrogen (High).
- **Bad:** AGY's hosted roster does not include commercial OpenAI GPT/o-series models (open-weights `GPT-OSS-120b` is now absent from AGY following the effective `2026-11-30` sunset); workflows requiring commercial OpenAI models must run at `L6` via `openai-agents` or via an admitted local loopback runtime *(SDK `LocalOpenAIAgentConfig` remains available in `google-antigravity==0.1.24`, not adopted)*.
- **Neutral:** Enterprise-only legacy models (`Gemini 4 Argon`, `Gemini 3.8 Flash`, `Gemini 3.7 Flash`, `3.6 Flash`, `3.1 Pro`) remain accessible solely for legacy Gemini Enterprise compatibility and are banned from all greenfield active slots.

### Confirmation

Run the following executable fitness checks from the repository root (every command must exit `0`):

```bash
# 1. Confirm live AGY CLI exposes required post-Nov-30 slugs; fail independently on any missing slug (Free plans stop after gemini-4-hydrogen)
MODELS="$(agy models 2>/dev/null)" || exit 1
printf '%s\n' "$MODELS" | grep -Fq "gemini-4-hydrogen" || { echo "MISSING: gemini-4-hydrogen" >&2; exit 1; }
# Paid plans (Google AI Pro / Ultra / Enterprise; skip this loop on Free plans):
for slug in gemini-4-neon gemini-4-carbon gemini-pro-orchestrator claude-opus-5-5 claude-sonnet-5-5; do
  printf '%s\n' "$MODELS" | grep -Fq "$slug" || { echo "MISSING: $slug" >&2; exit 1; }
done

# 2. Enforce zero effective Nov-30 sunset model slugs across repo customizations & workflows (explicit exit 1 = no matches)
pattern="$(jq -er '.deprecations_and_sunsets.sunsets[] | select(.id == "sunset_2026_11_30_models").detection_pattern' manifest/compounding_manifest.v2.json)" || exit 1
rc=0
rg --hidden -e "$pattern" .agents/ .github/ plugins/ workflows/ || rc=$?
test "$rc" -eq 1

# 3. Verify host non-secret ecosystem hygiene strictly (fails on HIGH retiring-model hits)
python3 scripts/audit_ecosystem_hygiene.py --json --strict >/dev/null

# 4. Run sealed 18-gate Compounding Manifest verifier (enforces RETIRING_NOV30_RE across all active slots)
python3 scripts/verify_manifest.py --verify
```

## Pros and Cons of the Options

### Option 1: Native AGY Post-Nov-30 Frontier Lineup + Native `Orchestrator` + Local Embedding Plane

- **Pro:** Zero custom routing code (passes the 5-Question Zero-Self-Invention Gate cleanly: upstream feature exists natively, 0 wrapper LOC, exact version/model pins, clean install, removes legacy pins).
- **Pro:** Native thinking-effort budgeting (`low`/`medium`/`high`/`xhigh`/`max`), mid-turn model switching (`App v2.35.2`–`v2.36.0`), and SDK `RetryConfig` / `Retry-After` handling out of the box.
- **Pro:** Seamless headless billing via `modelProvider: "gemini"` + `GEMINI_API_KEY` or `vertex=True` / GCP Pay As You Go without consumer OAuth ToS risk.
- **Con:** Bounded to AGY's hosted model roster on interactive surfaces unless routing through Enterprise custom LLM gateways or SDK local backends.

### Option 2: Custom Multi-Provider Proxy / Self-Invented Routing Middleware

- **Pro:** Arbitrary third-party commercial model mixing behind one self-hosted proxy.
- **Con (Disqualifying — Fails Zero-Self-Invention Gate):** Re-invents AGY's native `Orchestrator`, breaks prompt-cache locality and native thinking-level mappings (`ThinkingLevel.EXTRA_HIGH -> xhigh`), adds network latency and credential-handling attack surface, and risks violating consumer AGY Terms of Service if wrapping consumer OAuth sessions.

### Option 3: Static Single-Model Pinning or Unaudited Legacy Defaults

- **Pro:** Trivial one-line config.
- **Con (Disqualifying — Outage & Quota Waste):** Any unmigrated `gemini-4-argon`, `gemini-3.8-flash`, `gpt-oss-120b`, or `claude-4-6` pin violates the effective `2026-11-30` sunset (`GPT-OSS-120b` & `Claude 4.6` absent from AGY; `Gemini 4 Argon` & `Gemini 3.8 Flash` restricted to Gemini Enterprise legacy) and fails CI/manifest gates; unpinned SDK scripts silently drift across minor releases (`0.1.8` → `0.1.24`); running a single max-effort frontier model for every step burns quota unnecessarily.

### Option 4: Local-Only Execution Everywhere (`LiteRT` / Ollama)

- **Pro:** Zero API spend and complete offline data locality.
- **Con (Disqualifying):** Even 26B on-device checkpoints (requiring `>=24 GB` VRAM/unified memory for Gemma 4 26B A4B) trail frontier 512K-context Gemini 4 Neon/Carbon and Claude 5.5 on complex multi-file architecture and long-horizon verification tasks.

## Clean Upstream Installation & Adapter Boundary

Aligned 1:1 with [`../clean-install-registry.md`](../clean-install-registry.md) (`L1`) and [`../../pyproject.toml`](../../pyproject.toml):

- **Hosted Frontier Models & `Orchestrator`:** Zero separate installation; authenticated through Antigravity App (`2.37.0`) or `agy` CLI (`1.5.22`). Select via `/model`, `--model gemini-4-neon-xhigh` (or `gemini-4-carbon-high` / `claude-opus-5-5-high`), or `--effort low|medium|high|xhigh|max`. For headless CI using API billing without mutating global host config, pass session-only `agy --settings '{"modelProvider":"gemini"}'` with host env `GEMINI_API_KEY` (never commit keys or hand-edit global settings for ephemeral CI). Peer Claude Code (`2.1.332`) and Codex CLI (`0.172.0`) harnesses maximize Tier-1 utilization across `5` Claude (`claude-fable-5-2` + `opus`) and `3/5` paid frontier-capable Codex (`gpt-6.2-astra xhigh` + `gpt-6.2-sol xhigh`; `5` total, excluding `2/5` Free-tier accounts from `gpt-6.2-*` turns) accounts via Orca (`L4`).
- **Pruned Local-Runtime Pins (`2026-12-05`):** `litert-lm` (`0.20.0`) and `LocalOpenAIAgentConfig` were pruned from `pyproject.toml`, `UPSTREAM.md`, and `clean_install_registry` because zero active bots or planes consume them (local embeddings run directly via Ollama/MLX/XERJ). Re-adopt only when a named bot requires on-device `.litertlm` or SDK loopback model execution.
- **Thin Adapter Boundary:** Applications pass only declarative configuration (`model`, `thinking_level`) to official provider SDKs or native CLI flags. Custom HTTP retry loops, manual OpenAPI-to-OpenAI tool-schema rewriters, or custom classifier routers are explicitly forbidden.

## More Information

- Live AGY Models & Effective `2026-11-30` Sunset Notice: `https://antigravity.google/docs/models.md` & `https://antigravity.google/docs/enterprise.md`
- Live AGY Plans & Quota Rules: `https://antigravity.google/docs/plans.md`
- Live AGY SDK Local Models (`LiteRTAgentConfig`, `LocalOpenAIAgentConfig` — available in SDK, not adopted; pins pruned `2026-12-05`): `https://antigravity.google/docs/sdk/local-models.md`
- Live AGY Changelog (Gemini 4 launches & SDK `0.1.24`): `https://antigravity.google/docs/changelog.md`
- PyPI `google-antigravity==0.1.24`: `https://pypi.org/project/google-antigravity/0.1.24/`
- PyPI `litert-lm==0.20.0` (historical/pruned `2026-12-05`): `https://pypi.org/project/litert-lm/0.20.0/`
- Prompt Caching Contracts: `https://ai.google.dev/gemini-api/docs/caching` & `https://platform.claude.com/docs/en/build-with-claude/prompt-caching`
- External Version-Specific Compression/Proxy Studies (distinct from our `0` local paid pairs): [JetBrains SkillsBench RTK study (`Claude Code 2.1.201` / `Sonnet 5`)](https://blog.jetbrains.com/ai/2026/07/rtk-claude-code-token-savings/), [RTK three-task rerun](https://www.rtk-ai.app/blog/rtk-on-skillsbench/), [Caveman six-fixture vendor trial (`Headroom 0.33.0`)](https://docs.caveman.so/caveman/benchmarks).
- Candidate Stars Audited (`2026-12-06` 648-star inventory SHA-256 `9d40b94eb1817c234fe7c99f326573a76ae4f7c1f062eeb4cdf426e0b9feca5e`): `NVIDIA-NeMo/Switchyard`, `cheaper-inference/OmniRoute`, `JuliusBrussee/caveman@v5.1.0`, `headroomlabs-ai/headroom@v0.45.0`, `drona23/claude-token-efficient`, `ranxianglei/billion-context`, `toon-format/toon`, `yamadashy/repomix`; admission & measurement receipts `Mac 179/e7449`, `Home 242/e7425` (`101e62a7...`), `CI 245/e7490` (`70ad9a6f...`), `CI 245/e7508` (`5f6da42e...`), and `55/e8014` (`pr64-landed-two-main-audit.json` `916c365f...`, citing signed Mac doctor `f071a1cb`).
- Repository Cross-References: [`../clean-install-registry.md`](../clean-install-registry.md), [`../convergence-stack.md`](../convergence-stack.md), [`../manifest-guide.md`](../manifest-guide.md).
