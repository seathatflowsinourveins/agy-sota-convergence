# AGY Harness Frameworks, Meta-Harness Audit & Full-Landscape SOTA Practice

**As-of Date:** 2026-12-02

**Manifest Baseline:** `v3.4.6` / Schema `2.3.0` (`ADR-0001`, `ADR-0004`, `ADR-0005`, `ADR-0010`, `ADR-0012`)

This guide answers the decisive architectural question for late-2026 **Google Antigravity (`AGY 2.0`)** teams: **should you install a third-party meta-harness wrapper daemon (`OMC`, `OMX`, `OmO`, `OmA`, `Ruflo`, `BMAD`) on top of AGY, or build directly on native AGY primitives plus a thin, `agy plugin validate`-verified plugin pack?**

---

## 1. Empirical Thesis: Native-First Runtime + Thin Plugin Pack > Wrapper Daemons

Empirical benchmarks, security advisories, and live ecosystem audits across `2026` converge on an unambiguous rule: **never layer a stateful meta-harness wrapper daemon on top of AGY 2.0.** Adopt the winning engineering *patterns* natively, and distribute only thin, zero-daemon declarative guardrails, Grade-A skills, least-privilege subagents, and opt-in fail-closed hooks via a validated native plugin (`plugins/agy-sota-practice/`).

Four primary empirical sources anchor this doctrine:

1. **Harness Design Drives Performance — Not Persona Bloat (Stanford *Meta-Harness*, Mar 2026 — [`arXiv:2603.28052`](https://arxiv.org/abs/2603.28052)):** Automated harness optimization over raw execution traces produced `+7pp` to `+15pp` gains on Terminal-Bench 2.0 on frozen model weights by improving tool interfaces, context selection, and error feedback — *not* by injecting dozens of eager role personas.
2. **Curated Lean Skills Beat Bulk Skill Dumps (*SkillsBench*, Feb 2026 — [`arXiv:2602.12670`](https://arxiv.org/abs/2602.12670)):** Controlled ablations across 84+ tasks prove that tightly scoped, evaluated skills deliver measurable Skill Lift, whereas uncurated or self-generated skill dumps degrade reliability and inflate variance.
3. **Bloated Context Files Hurt Cost Without Lifting Accuracy (ETH Zurich *Evaluating AGENTS.md*, Feb 2026 — [`arXiv:2602.11988`](https://arxiv.org/abs/2602.11988)):** Over-specified repository context files failed to lift SWE-bench pass rates while raising inference costs by `>20%` via redundant exploration — directly motivating our `AGENTS.md <= 45L / <= 1,600c` (`0` HTML comments) + progressive-disclosure `.agents/rules/*.md` ratchet.
4. **Wrapper Daemons & Unauthenticated Bridges Create Catastrophic Risk (Ruflo *"RufRoot"* — [`CVE-2026-59726`](https://nvd.nist.gov/vuln/detail/CVE-2026-59726) / [`GHSA-c4hm-4h84-2cf3`](https://github.com/advisories/GHSA-c4hm-4h84-2cf3), CVSS `10.0`):** `ruvnet/ruflo < v3.16.3` shipped a default Docker Compose MCP bridge (`POST /mcp`) bound to `0.0.0.0:3001` with zero authentication and no tool deny-list, enabling unauthenticated Remote Code Execution (`ruflo__terminal_execute`), container `process.env` API-key exfiltration, and persistent `AgentDB` memory poisoning. This repository blocks unauthenticated `0.0.0.0` **Python** socket/server binds structurally via `rules/ast-grep/no-wildcard-mcp-bridge-bind.yml` (`language: python`; Docker Compose / IaC YAML wildcard-bind audits apply in companion container repos via `trivy` / IaC linters).

---

## 2. Live-Verified (`2026-12-01`) Meta-Harness Wrapper, Standalone Peer & AGY Kit Census

Every star count, license, release tag, and URL below was verified live (`2026-11-26`–`2026-12-01` against GitHub APIs, npm attestations, and primary source files, all URLs HTTP `200`). Wrapper daemons (Group A1) are separated strictly from standalone peer coding harnesses (Group A2) so standalone peers such as `oh-my-pi` are never misclassified as wrappers.

### 2.1 Group A1 — CLI Wrapper Daemons & Multi-Model Meta-Harnesses (Quarantine / Ban)

| Project | Repository | Stars | License | Verified Release (`Date`) | Observed Footprint | Failure Modes & Risk | AGY 2.0 Verdict |
| :--- | :--- | ---: | :--- | :--- | :--- | :--- | :--- |
| **`oh-my-claudecode` (`OMC`)** | [`Yeachan-Heo/oh-my-claudecode`](https://github.com/Yeachan-Heo/oh-my-claudecode) | `41,084` | `MIT` | [`v5.8.10`](https://github.com/Yeachan-Heo/oh-my-claudecode/releases/tag/v5.8.10) (published as of `2026-12-01`; prior snapshot `v5.8.9`, `2026-11-25`) | `19` agents, `85` skills, `2` hook suites, Node/TS `.omc` state | Prompt/skill bloat (`85` skills), full-privilege shell hooks, redundant with AGY `/goal`, `/swarm`, `/teamwork` | **Quarantine Wrapper / Adopt Patterns Natively** |
| **`oh-my-codex` (`OMX`)** | [`Yeachan-Heo/oh-my-codex`](https://github.com/Yeachan-Heo/oh-my-codex) | `33,852` | `MIT` | [`v0.22.35`](https://github.com/Yeachan-Heo/oh-my-codex/releases/tag/v0.22.35) (published as of `2026-12-01`; prior snapshot `v0.22.29`, `2026-11-26`) | `29` skills, Rust + Node wrapper, HUDs | Wrapper drift across fast-moving `openai/codex` (`rust-v0.172.0`); duplicates AGY `/plan`, `/swarm`, `/statusline` | **Quarantine Wrapper / Adopt Patterns Natively** |
| **`oh-my-openagent` (`OmO`, fka `oh-my-opencode`)** | [`code-yeongyu/oh-my-openagent`](https://github.com/code-yeongyu/oh-my-openagent) | `71,146` | **SUL-1.0** *(non-OSI)* | [`v5.1.90`](https://github.com/code-yeongyu/oh-my-openagent/releases/tag/v5.1.90) (published as of `2026-12-01`; prior snapshot `v5.1.84`, `2026-11-26`) | Rust + Node multi-model graph wrapper | **Non-OSI Sustainable Use License 1.0**; multi-model MCP prompt-injection surface; superseded by AGY `Orchestrator` + `/boost` + `codebase-memory-mcp` | **Quarantine / Ban Wrapper** |
| **`Ruflo` (fka `claude-flow`)** | [`ruvnet/ruflo`](https://github.com/ruvnet/ruflo) | `82,511` | `MIT` | [`v3.81.0`](https://github.com/ruvnet/ruflo/releases/tag/v3.81.0) (published as of `2026-12-01`; prior snapshot `v3.80.9`, `2026-11-26`) | Rust + Node swarm/MCP/Docker meta-harness | **CVSS `10.0` `CVE-2026-59726` / `GHSA-c4hm-4h84-2cf3`** (`< v3.16.3` unauthenticated `0.0.0.0:3001` RCE + key theft + `AgentDB` poisoning); massive daemon surface | **Quarantine / Ban Wrapper** |

Under Decision D3, the license column records provenance. The `oh-my-openagent` quarantine rests on its overlapping orchestration and MCP prompt-injection exposure. [ADR-0001](adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md)

### 2.1b Group A2 — Standalone Peer Harnesses (Symmetric Evaluation: `omp` vs. `pi` & Deferred Peers)

| Project | Repository | Stars | License & Provenance | Verified Release (`2026-12-01`) | Verified SOTA Strengths | Verified Upstream Gaps & Structural Risks | Convergence Verdict |
| :--- | :--- | ---: | :--- | :--- | :--- | :--- | :--- |
| **`oh-my-pi` (`OMP`)** | [`can1357/oh-my-pi`](https://github.com/can1357/oh-my-pi) | `40,310` | `MIT` + npm SLSA v1 | `v19.4.1` (`2026-12-01`) | Standalone Rust + TS peer harness (**not** a wrapper, shim, LaunchAgent, or default loopback binder); native `omp acp` with stdout isolation, hash-anchored edits, built-in LSP/DAP/subagents/browser, configurable tool approval tiers, HMAC secret redaction, Unix socket/named-pipe daemon (`0600` token; opt-in `OMP_DAEMON_TCP` permits any host per [`ipc/mod.rs#L242-L247`](https://github.com/can1357/oh-my-pi/blob/v19.4.1/crates/natives/src/ipc/mod.rs#L242-L247), not strictly loopback), native `Orca` support | In `v19.4.1`: (1) un-disableable module-load `.env` autoload into host `Bun.env` (`packages/utils/src/env.ts:289-293, 383-392`), (2) headless-mode `launch.persist=true` & `bash.reapBackground=false` overrides ([`main.ts#L1862-L1865`](https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/main.ts#L1862-L1865); persistent services prevented via `launch.enabled: false` at [`launch/services.ts#L350`](https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/launch/services.ts#L350)), (3) third-party cloud coupling (`catalog.stencil.so`, `qa.omp.sh`, `build.stencil.so` [overridable via `PI_BUILD_URL`], persistent `~/.omp/install-id`, non-firewall `--offline`, `openai-compat.ts:85`, `docs/cli-reference.md:117`) — **plus** default-on cross-harness foreign history seeding under `spelling.autocomplete: "auto"` ingesting `~/.claude` + `~/.codex` histories in the interactive composer and RPC `predict_word` (not print/JSON/ACP) with zero consent prompt (stopped for interactive composer and RPC `predict_word` via `spelling.autocomplete: "off"` in settings, `--config <file>`, or `PI_CONFIG_FILES`, [`cli-reference.md#L78`](https://github.com/can1357/oh-my-pi/blob/v19.4.1/docs/cli-reference.md#L78), [`word-completion.ts#L162-L168`](https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/modes/view-model/prompt/word-completion.ts#L162-L168), [`rpc-mode.ts#L3132-L3139`](https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/modes/rpc/rpc-mode.ts#L3132-L3139)); separately, standalone `omp predict` creates its own prediction engines and on a fresh engine can still trigger daemon-side Claude/Codex history ingestion regardless of `spelling.autocomplete: "off"` ([`predict-cli.tsx#L40-L86`](https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/cli/predict-cli.tsx#L40-L86), [`L113-L121`](https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/cli/predict-cli.tsx#L113-L121), [`daemon/modules/predict.ts#L216-L225`](https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/daemon/modules/predict.ts#L216-L225)). Also zero OS kernel sandbox (`docs/bash-tool-runtime.md:52`), `yolo` default approval, `30` releases in `29` days (`12,002` files), and `18`-line `.github/SECURITY.md` | **Exclude / Defer Standalone Peer** *(Not a Wrapper; Cherry-Pick Hash-Edit / ACP / HMAC Patterns Only)* |
| **`Pi` (`earendil-works/pi`)** | [`earendil-works/pi`](https://github.com/earendil-works/pi) | `125,095` | `MIT` + npm SLSA v1 + `install-lock` | `v1.7.0` (`2026-11-27`) | Zero `.env` autoload, zero persistent daemon, zero foreign-history scraping; `PI_OFFLINE=1` / `--offline` suppresses automatic startup `pi.dev` requests ([`environment-variables.md#L84`](https://github.com/earendil-works/pi/blob/v1.7.0/packages/coding-agent/docs/environment-variables.md#L84), `src/cli/args.ts:394`); fail-closed headless project-extension trust ([`core/project-trust.ts:79-90`](https://github.com/earendil-works/pi/blob/v1.7.0/packages/coding-agent/src/core/project-trust.ts#L79-L90)); QuickJS `codemode`, BM25 `tool_search`, native MCP + OAuth CIMD/DCR; `4` patched pre-1.0 GHSAs (published `2026-06-08`) & repo-level npm `min-release-age=2` / `--ignore-scripts` hardening (does not cover `pi install` of third-party packages, `package-manager.ts:2076`) | **No built-in OS sandbox** (`SECURITY.md:50` Out Of Scope; full containment requires Docker/OpenShell whereas Gondolin runs `pi` on the host isolating only built-in tools & `!` commands per [`containerization.md#L14`](https://github.com/earendil-works/pi/blob/v1.7.0/packages/coding-agent/docs/containerization.md#L14); air-gapped runs require external egress isolation plus `cacheWarming: "off"` since `cacheWarming` defaults to `"idle"` at `src/core/settings-defaults.ts:65` with no `PI_OFFLINE` guard in `src/core/cache-warmer.ts`), **no per-tool approval prompt** in interactive or `--mode rpc` (`docs/security.md:3`), incomplete pre-trust boundary (`sessionDir` read pre-trust; `AGENTS.md` always loaded), breaking changes in minor/patch releases (`.pi/skills/release.md:10`; patches `1.0.3`/`1.5.1`/`1.6.1`), **no native ACP server** (requires external `pi-acp`), no built-in sub-agents or plan mode (`README.md:19`), no supported-versions SLA table in `SECURITY.md`, and `67.5%` top-1 share among top-10 contributors (~60% all-time, `badlogic`) | **Adopt Conditional Peer** *(Trusted Repos / Full Containers Only; `PI_OFFLINE=1` + `cacheWarming: "off"` + External Egress Isolation for Air-Gapped CI)* |
| **`Hermes Agent`** | [`NousResearch/hermes-agent`](https://github.com/NousResearch/hermes-agent) | `267,520` | `MIT` | `v0.23.5` (`2026-11-28`) | Exceptionally thorough `349`-line `SECURITY.md` trust boundary; strong open-weight/local model support; native Orca CLI compatibility | General-assistant scope outside repo-governed coding stack; high canary churn (`54,092` open issues and pull requests); no bug bounty | **Defer / Watch** |

### 2.2 Group B — Methodology, Skill-Pack & Specification Frameworks

| Project | Repository | Stars | License | Verified Release (`Date`) | Observed Footprint | Trade-Offs & Failure Modes | AGY 2.0 Verdict |
| :--- | :--- | ---: | :--- | :--- | :--- | :--- | :--- |
| **`Superpowers`** | [`obra/superpowers`](https://github.com/obra/superpowers) | `327,538` | `MIT` | [`v7.0.2`](https://github.com/obra/superpowers/releases/tag/v7.0.2) (`22f0b463e7a5`, `2026-11-03`) | `15` skills, `4` hooks, `.agents/` + `.claude-plugin/` | Strong TDD/worktree/verification habits; full 15-skill pack excluded, while 5 cherry-picked skills (`test-driven-development`, `systematic-debugging`, `verification-before-completion`, `requesting-code-review`, `receiving-code-review`) are installed byte-identical | **Adopt Patterns Natively / Cherry-Pick 5 Audited Skills Only** |
| **`Compound Engineering Plugin`** | [`EveryInc/compound-engineering-plugin`](https://github.com/EveryInc/compound-engineering-plugin) | `26,249` | `MIT` | `v3.38.3` (`2026-11-23`) | `39` skills, `plugin.json` + `.claude-plugin/` | Pioneered `brainstorm -> plan -> work -> review -> compound` flywheel; bulk-loading `39` skills bloats routing & `docs/solutions/` rots without compaction | **Adopt Flywheel Natively (`/plan`, `/swarm`, `/learn`, ADRs) / Cherry-Pick <=3 Skills** |
| **`gstack`** | [`garrytan/gstack`](https://github.com/garrytan/gstack) | `142,746` | `MIT` | `v1.104.0.0` (`2026-11-26`) | `23` opinionated startup-role workflows + browser QA | Proven role-separated perspective switching & browser QA; `23` overlapping prompts duplicate AGY `/grill-me`, `agents/*.md`, and built-in isolated browser | **Adopt Verifier + Browser QA Patterns / Quarantine 23-Command Pack** |
| **`GitHub Spec Kit`** | [`github/spec-kit`](https://github.com/github/spec-kit) | `151,687` | `MIT` | `v1.4.5` (`2026-11-25`) | Python CLI enforcing 6-stage SDD pipeline | Strong greenfield alignment; `5x`–`9x` process overhead & spec-to-code markdown drift on brownfield fixes | **Cherry-Pick Greenfield Only / Quarantine on Brownfield** |
| **`BMAD-METHOD`** | [`bmad-code-org/BMAD-METHOD`](https://github.com/bmad-code-org/BMAD-METHOD) | `55,800` | `MIT` | [`v7.1.0`](https://github.com/bmad-code-org/BMAD-METHOD/releases/tag/v7.1.0) (published as of `2026-12-01`; prior snapshot `v6.12.4`, `2026-10-14`) | Multi-persona agile methodology (`skills/`) | Heavy ceremony and sprawling story artifacts causing context pollution ("lost in the middle") | **Quarantine Wrapper** *(use bounded 1..12 MADR 4.0.0 ADRs + `/swarm`)* |

### 2.3 Group C — External Memory & Cross-Terminal Utilities

| Project | Repository | Stars | License | Verified Release (`Date`) | Observed Footprint | Trade-Offs & Failure Modes | AGY 2.0 Verdict |
| :--- | :--- | ---: | :--- | :--- | :--- | :--- | :--- |
| **`Beads` (`bd`, fka `steveyegge/beads`)** | [`gastownhall/beads`](https://github.com/gastownhall/beads) | `29,131` | `MIT` | `v1.3.4` (`2026-11-04`) | Go + Dolt distributed graph issue tracker | Adds heavy Dolt database daemon duplicating GitHub Issues, AGY `update_steps` + `/swarm`, and disjoint `L7` (`codebase-memory-mcp`, `Graphiti`, `Letta`) | **Retire / Do Not Bundle** |
| **`hcom`** | [`aannoo/hcom`](https://github.com/aannoo/hcom) | `678` | `MIT` | `v0.7.31` (`2026-10-21`) | Rust cross-terminal PTY/CLI relay | Terminal/PTY fragility across CLI updates; cleanly superseded by Conversation Management API, `agy acp`, `Orca` typed mail, and AAIF `A2A v1.0` | **Quarantine / Retire Wrapper** |

### 2.4 Group D — Late-2026 AGY Official Marketplaces & Community Kits

| Project / Channel | Live URL | Stars | License | Verified Release (`Date`) | Evaluation & AGY 2.0 Verdict |
| :--- | :--- | ---: | :--- | :--- | :--- |
| **Official AGY Marketplaces** (`antigravity-plugins-official`, `antigravity-plugins-partners`) | [`plugins.md`](https://antigravity.google/docs/plugins.md) & [`marketplace.md`](https://antigravity.google/docs/marketplace.md) | Official | Proprietary / Partner | Live (observed local pins `App 2.40.1` / `CLI 1.5.22`, adopted early `2026-12-02` per Item #72) | **ADOPT NATIVELY (Primary Distribution Channel)** — curated global core (`chrome-devtools-plugin`, `context7`, `egm`, `parallel`, `google-antigravity-sdk`, `google-developer-knowledge`; optional official `gdocs`, `scientific-literature`), atomic enable/disable, native `agy plugin validate` compliance |
| **`Conductor` (`gemini-cli-extensions`)** | [`gemini-cli-extensions/conductor`](https://github.com/gemini-cli-extensions/conductor) | `3,808` | `Apache-2.0` | Active (`2026-09-01`) | **ADOPT ARCHITECTURE PATTERN** — gold-standard thin dual-harness (`plugin.json` + `.claude-plugin/`, `1` rule, `6` skills) reference |
| **`Agentic Awesome Skills` (fka `antigravity-awesome-skills`)** | [`sickn33/agentic-awesome-skills`](https://github.com/sickn33/agentic-awesome-skills) | `50,397` | `MIT` | `v21.4.0` (`2026-11-26`) | **QUARANTINE BULK INSTALL / CHERRY-PICK ONLY** — `3,151` skills; never bulk-install; cherry-pick single skills gated by `skillevaluator==1.2.1` + SHA lock |
| **`oh-my-antigravity` (`OmA` — Joonghyun-Lee-Frieren)** | [`Joonghyun-Lee-Frieren/oh-my-antigravity`](https://github.com/Joonghyun-Lee-Frieren/oh-my-antigravity) | `229` | `MIT` | `v1.2.0` (`2026-11-17`) | **QUARANTINE WRAPPER** — reproduces `OMC` bloat (`16` agents + `64` skills) on top of native AGY 2.0 primitives |
| **`oh-my-antigravity` (`HengWeiBin`)** | [`HengWeiBin/oh-my-antigravity`](https://github.com/HengWeiBin/oh-my-antigravity) | `10` | `MIT` | `v0.6.0` (`2026-11-23`) | **QUARANTINE WRAPPER** — early `OmO` port (`11` agents + `47` skills) duplicating native AGY orchestration |
| **`agy-fast`** | [`INK-Q/agy-fast`](https://github.com/INK-Q/agy-fast) | `1,730` | `MIT` | Active (`2026-11-27`) | **DO NOT LAYER (Redundant with `L7`)** — disjoint `codebase-memory-mcp 0.12.1` + `xerj v1.0.0-rc.105` already eliminates redundant file-read turns cleanly |
| **`wshobson/agents` & `awesome-antigravity-plugins`** | [`wshobson/agents`](https://github.com/wshobson/agents) (`42,935★`) / [`awesome-antigravity-plugins`](https://github.com/biTQ-m/awesome-antigravity-plugins) (`80★`) | `42.9k` / `80` | `MIT` / Index | Active (`2026-11-24` / `26`) | **DISCOVERY / CHERRY-PICK ONLY** — audit any individual plugin against `agy plugin validate --strict` + `skillevaluator` + `gitleaks`; pair authoring style with [`anthropics/skills`](https://github.com/anthropics/skills) (`201k★`) and [`vercel-labs/agent-skills`](https://github.com/vercel-labs/agent-skills) (`35k★`) |

### 2.5 Group E — Multi-Provider API-Key Gateways vs. Consumer-OAuth Proxies (`2026-11-28`)

The table records the November 28 evaluation. Current Mac Bifrost admission is **Hold** on `transports/v2.7.0`. The transport is staged disabled with zero admitted gateway inference. Other hosts require independent admission. [Mac routing policy](https://github.com/seathatflowsinourveins/mac-sota-ecosystem/blob/c2c5ec699a0554dc71e9a0e1f38767ee1c70e559/docs/adr/ADR-0004.md#L33-L35)

| Project | Repository | License | Verified Release | Architectural Role & Risk Boundary | Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`Bifrost`** | [`maximhq/bifrost`](https://github.com/maximhq/bifrost) | `Apache-2.0` (core) | `transports/v2.7.0` (`2026-11-27`) / npm `1.6.3` (`2026-05-20`) · Go | `<200µs` overhead; native OpenAI + Anthropic `/v1/messages` + Ollama/vLLM + OTel + semantic cache + MCP Gateway / Code Mode; zero consumer-OAuth scraping | **ADOPT (API-Key / SDK / Eval Gateway Only)** |
| **`OpenRouter` (BYOK)** | [`openrouter.ai`](https://openrouter.ai) | SaaS | Managed (`2026`) | `0%` BYOK fee up to `$25k/mo` list-price volume for zero-ops cloud evals (`promptfoo`/`inspect-ai`) | **CONDITIONAL (Cloud Evals)** |
| **`OmniRoute`** | [`cheaper-inference/OmniRoute`](https://github.com/cheaper-inference/OmniRoute) | `MIT` | `v3.8.54` (`2026-11-17`) · Node | Ships consumer-OAuth pooling, TLS stealth & MITM modes; **NEVER connect Claude/Codex/AGY consumer OAuth** | **HARD BAN OAuth Mode** *(API-key lab only)* |
| **`CLIProxyAPI`** | [`router-for-me/CLIProxyAPI`](https://github.com/router-for-me/CLIProxyAPI) | `MIT` | `v8.1.8` (`2026-11-27`) · Go | Pure consumer-OAuth-to-API wrapper; high account-ban hazard and 100% obsolete under Orca native multi-account dispatch (authorized paid Claude & frontier Codex accounts on Mac & eligible paid Codex profile on Noesis) | **HARD SKIP / BAN** |

The OmniRoute source citations use GitHub tag `v3.8.54` at `1c880c5c95b3f0240d5e4c6c8f0947ec46b5d25e`. The SLSA attestation for the published npm package `omniroute@3.8.54` records `590c5513e29ad8bb7895e1bada708ed6dec04f99`, four commits later. The cited routing sources match across these revisions. [Upstream comparison](https://github.com/cheaper-inference/OmniRoute/compare/1c880c5c95b3f0240d5e4c6c8f0947ec46b5d25e...590c5513e29ad8bb7895e1bada708ed6dec04f99) · [npm attestation](https://registry.npmjs.org/-/npm/v1/attestations/omniroute@3.8.54)

For an SDK job, the executing host may admit an `omniroute-direct` binding at `omniroute@3.8.54`. Verify the effective model and all reachable credentials against the workload allowlist, require a direct target, and disable emergency fallback. The binding accepts approved API keys or local models. Consumer OAuth pooling and stealth modes stay prohibited. The published Bifrost npm launcher `@maximhq/bifrost@1.6.3` and transport `transports/v2.7.0` identify the evaluated artifacts. [Account and gateway dispatch](https://github.com/seathatflowsinourveins/agy-sota-convergence/blob/main/plugins/agy-sota-practice/skills/cross-session-handoff/references/dispatch.md)

---

## 3. Exhaustive 14-Row Meta-Harness → Native AGY 2.0 Primitive Mapping

Every capability popularized by `OMC`, `OMX`, `Superpowers`, `Compound Engineering`, `Beads`, and `hcom` maps directly onto a native AGY 2.0 primitive (App `2.40.1`, CLI `1.5.22`, SDK `0.1.24`; runtime evidence varies by surface), leaving only **six thin, zero-daemon declarative gaps** filled by `plugins/agy-sota-practice/`:

| # | Meta-Harness Capability | Native AGY 2.0 Primitive | Surface Coverage | Native vs. Thin Gap Verdict |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **Persistent Autonomous Loop** (`OMC` `autopilot` / `ralph`) | `/goal` + `Stop` hook (`continuationActive` / `executionNum`) + App `v2.35.1` auto-resume + `/schedule` | App, CLI, SDK | **Native Wins** — zero external watchdog daemon; optional thin `Stop` verifier in `hooks.json`. |
| **2** | **Parallel Multi-Agent Team** (`OMC` `ultrawork`/`team`, `OMX` tmux) | Native `/swarm` (`add`/`tasks`/`share`/`branch`/`fork`, `post_message`, zero-token `swarm_wait`, `@verifier`, `@monitor`) & `/teamwork` | App, CLI | **Native Wins Decisively** — zero tmux fragility, zero polling token burn (`swarm_wait` costs 0 tokens). |
| **3** | **Deep Multi-Round Reasoning** (`OMC` heavy escalation) | `/boost` + `Orchestrator` (Gemini 4 Neon/Carbon planner + Hydrogen executor) + `--effort` (`low\|medium\|high\|xhigh`) + mid-turn switch | App, CLI, IDEs | **Native Wins Decisively** — native effort tiers and dual-model routing without proxy/OAuth ToS risk. |
| **4** | **Scripted Fan-Out / Staged DAG** | Dynamic Workflows (`/run-workflow` and SDK `beta.workflows`) | App, CLI, SDK | **Native workflow support.** The Apple Silicon `agy 1.5.22` ACP run acknowledged the entry in a temporary workspace plugin without reporting audit results. Gate counts remain unmeasured. Use `bash scripts/check.sh` at the repository root. [ADR-0005, D8](adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md#consequences) |
| **5** | **Structured Planning & Design Interview** (`ralplan`, `brainstorming`) | `/plan` (read-only exploration + reviewable artifact) + `/grill-me` + `ask_question` UI widget | All Surfaces | **Native Wins** — reviewable UI artifacts beat terminal prompt macros. |
| **6** | **Live HUD / Progress Tracker** (`OMC`/`OMX` tmux HUD) | CLI `/statusline` + `update_steps` / `update_focus` + App Overview panel & Sidecar pills | App, CLI | **Native Wins** — structured status widgets without scraping PTY streams. |
| **7** | **Specialized Role Subagents** (`OMC` 19–30 agents) | `agents/<name>.md` (`mainAgent`, `subagent`, `model`, least-privilege `tools`, `commandExecutionPolicy`) + `invoke_subagent` | All Surfaces | **Native Engine + Thin Gap** — avoid 30-agent bloat; ship **2** surgical subagents (`adr-steward` pure read-only, `sota-auditor` sandboxed verifier with `inheritMcp: false`). |
| **8** | **Verification Before Completion** (`superpowers`, `ultraqa`) | `hooks.json` (`PreToolUse`/`Stop`) + pinned static gates (`ast-grep`, `ruff`, `ty`, `gitleaks`, `zizmor`, `actionlint` via `prek`, `shellcheck`, `syft`->`osv-scanner`, `verify_manifest.py`) | All Surfaces + CI | **Thin Declarative Gap (High Leverage)** — fail-closed exit-0 hooks, `ast-grep` bans, and unified `scripts/check.sh`. |
| **9** | **Persistent Memory & Task Graph** (`beads`, `OMC` notepad) | Tri-Layer Memory (`ADR-0009`): Procedural (`AGENTS.md` + rules + `/learn`), Episodic/Code (`codebase-memory-mcp` + `xerj` `/_memory` + SQLite + `/compact`; `Graphiti`/`Letta`/`Mem0` pruned `2026-12-05` to unpinned adopt-on-trigger watch notes) | All Surfaces + MCP | **Native + Pinned Upstreams Win** — AST call graphs & hybrid search replace fragile JSON notepads and Dolt daemons. |
| **10** | **Cross-Session Relay & Multi-Harness Mail** (`hcom`) | Conversation Management API (`v2.35.0+` lifecycle only) + Sidecars (`agentapi`) + typed SHA-256 `handoff_packet.json` + `agy acp` + `Orca` + `A2A v1.0` *(protocol note; SDKs pruned `2026-12-05`)* | App, CLI, Cross-Org | **Native + Thin Gap** — ship typed `handoff_packet.schema.json` + SHA-256-dedup `cross_session_hooks.py`. |
| **11** | **Reusable Skill Packs & Slash Commands** (`superpowers`, `gstack`) | Native AGY Plugin (`plugin.json` + `skills/<name>/SKILL.md` -> `/<name>`) gated by `agy plugin validate --strict` + `skillevaluator 1.3.1` | All Surfaces | **Native Engine + Thin Gap** — ship `1–3` orthogonal Grade-A (`>=95/100`) domain skills, never mega-packs. |
| **12** | **Compounding Retrospective Loop** (`/workflows:compound`) | Native `/learn` + `/compact` + `/btw` + 7-Stage Compounding Flywheel + `DSPy 3.5.0` *(providing verified `dspy.GEPA` via transitive `gepa>=0.1.4,<0.2`; standalone `gepa` pin pruned `2026-12-05`)* | App, CLI, Eval CI | **Native + Thin Gap** — enforce delete-to-add anti-bloat ratchet & prose -> `ast-grep`/hook escalation. |
| **13** | **Execution Isolation & Security Guardrails** | Native OS Sandboxing (Linux namespaces, macOS Seatbelt, Windows AppContainer) + `Deny > Ask > Allow` (`agentMode: "auto"`, `0` custom global AGY hooks in `~/.gemini/config/hooks.json`, the only hooks file `audit_ecosystem_hygiene.py` `audit_hooks()` reads) + opt-in fail-closed `PreToolUse` + isolated browser | App, CLI, SDK | **Native Wins Globally / Opt-In Thin Gap** — zero custom global AGY hooks on workstations; opt-in fail-closed (`exit 0` + `deny`) ships disabled by default in `plugins/agy-sota-practice/`. |
| **14** | **Interactive Dashboards & Tool UIs** | Native Generative UI + MCP Apps (`SEP-1865`, `io.modelcontextprotocol/ui` + `com.google.antigravity/ui` `ui://` iframes) | App + CLI fallback | **Native Wins** — sandboxed iframes eliminate side-running web dashboards. |

---

## 4. Full-Landscape 6-Pillar SOTA Practice (10 Harnesses × `L0`–`L10`)

### 4.1 The 6 Pillars Mapped to Disjoint Layers `L0`–`L10`

| Pillar | Layers | Native AGY 2.0 Core | Portable Cross-Harness SOTA Stack (`2026-12-05`) | Wrappers Eliminated / Unconverged Harnesses |
| :--- | :--- | :--- | :--- | :--- |
| **P1 — Isolated Execution & Frontier Routing** | `L0`, `L1`, `L2` | OS-native [Sandbox](https://antigravity.google/docs/sandbox.md) + `scripts/wsl_storage.py`, post-Nov-30 [Models](https://antigravity.google/docs/models.md) + `Orchestrator` + `/effort`, AGY surfaces (`App 2.40.1` / `agy 1.5.30` [`1.5.22` repo baseline] / SDK `0.1.24`) + `agy acp` protocol note | Tier-1 Artificial Analysis frontier roster (`Claude Fable 5.2` alone `<= 50%` Fable weekly cap per `Mac 519/e21282`, `GPT-6.3 Astra` `xhigh`/`persistent`, `Gemini 4 Neon/Carbon`, unthrottled `Opus 5.5`), local Apple Silicon GPU dedicated to embeddings (`Ollama`/`MLX`/`XERJ`; `gemini-embedding-2` watch); cloud microVMs (`E2B`, `Daytona`, `Modal`, `Cloudflare Sandbox`) and `LiteRT-LM` pruned `2026-12-05` to unpinned adopt-on-trigger/deferred status; symmetric `runtime_convergence_rationale` across late-2026 peers | Wrappers (`OmO`, `CLIProxyAPI`); unconverged standalone peer (`OMP` global install — see §2.1b) |
| **P2 — Progressive Customizations & Thin Plugin** | `L2`, `L3` | `AGENTS.md` (`<=45L/1,600c`, `0` HTML comments), native `~/.agents/skills` discovery (introduced `App v2.36.0`), snake_case `.agents/rules/*.md`, `SKILL.md` (`<=1,024c`), `plugins/agy-sota-practice/` `v3.5.0` (`agy plugin validate --strict` `0` findings) | Dual-harness SSOT: `AGENTS.md` (+ `CLAUDE.md` symlink), AAIF `SKILL.md`, `1–3` Grade-A skills + `2` scoped subagents (`adr-steward`, `sota-auditor`) | `OMC` (`85` skills), `OmA` (`64` skills), `agentic-awesome-skills` bulk dumps |
| **P3 — Tiered Orchestration & Durability** | `L3`, `L4`, `L6` | `swarm`, `/teamwork`, `goal`, `/run-workflow`, `/plan`, `/grill-me`, Conversation Management API, Sidecars, `agy acp` | 5-Tier Multi-Runtime Orca Workflow (`Orca v1.4.314` Mac source pin; paired Windows/WSL `v1.4.295`; authorized paid Claude & frontier Codex accounts on Mac + eligible paid Codex profile on Noesis, `codex@openai-codex v1.0.6`), single-owner `L4` `maximhq/bifrost` `transports/v2.7.0` (Mac Hold, zero admitted gateway inference), `A2A v1.0` protocol note, accepted sole durable engine **`DBOS 3.7.0`** + **`PydanticAI 2.81.0`** + conditional `openai-agents`/`claude-agent-sdk` *(pruned `2026-12-05` as historical/deferred alternatives: `Temporal`, `Restate`, `Google ADK`, `LangGraph`, `MAF`, `Strands`, `Mastra`, and A2A SDKs)* | `OMC`/`OMX`/`OmO`/`Ruflo` swarm daemons; `hcom`; `BMAD-METHOD` |
| **P4 — Protocol-Native Tools & Disjoint Memory** | `L5`, `L7` | `MCP 2026-07-28` (`0` `SEP-2577`), App `v2.36.0+` (`2.40.1`) OAuth offline refresh, clean Marketplace plugin core, MCP Apps (`ui://`), `/learn`, `/compact` | `codebase-memory-mcp 0.12.1` + managed `launchd` `org.xerj.node` (`xerj v1.0.0-rc.105` Candle `thenlper/gte-small` 384d, `0` domain-specific indices globally) + Tier-B `nemotron-3.5-embed` *(optional `bifrost` gateway owned exclusively by `L4`; `Graphiti`/`Letta`/`Mem0` pruned `2026-12-05` to unpinned adopt-on-trigger watch notes)* | `Beads` Dolt daemon; `Ruflo` `0.0.0.0` MCP bridges; `agy-fast`; removed `codex mcp-server` |
| **P5 — Zero Custom Global Hooks & Supply-Chain CI** | `L8` | OS Seatbelt sandbox + `agentMode: "auto"` + `Deny > Ask > Allow` (`0` `~/`), `0` custom global AGY hooks in `~/.gemini/config/hooks.json` (`audit_hooks()`), opt-in `"enabled": false` root `hooks.json` (`exit 0` + `deny`), isolated browser | `ast-grep 0.51.3` (incl. `no-wildcard-mcp-bridge-bind`), `ruff`, `ty`, `shellcheck`, `gitleaks 8.30.1`, `zizmor 1.33.1`, `actionlint 1.7.12` via `prek`, `syft`->`osv-scanner` *(`trivy` pruned strictly in `agy-sota-convergence`; `noesis` retains `trivy` in `L8`)*, 40-char SHA + `harden-runner v2.24.0` | Custom global `PreToolUse` shims; unvetted third-party shell hooks; prose-only safety rules |
| **P6 — Adversarial Evals & Sealed Governance** | `L9`, `L10` | Native SDK OTel GenAI tracing, 18-gate sealed manifest, bounded 12 MADR 4.0.0 ADRs | `Inspect AI 0.3.297` *(standalone `Harbor 0.27.0` / `inspect-harbor` retired `2026-12-08` under Delete-to-Add)* + `Promptfoo 0.127.0` *(wired in signed Noesis CI via `noesis#265` / `8bb7ad60` + `LIVE_WIRED_RUNTIME` `40/40 PASS` `b735985c`; pinned reference in Layer-A)* + `skillevaluator 1.4.0` + `DSPy 3.5.0` *(providing verified `dspy.GEPA` via transitive `gepa>=0.1.4,<0.2`; standalone `gepa` pin pruned `2026-12-05`)* + single-owner `L9` `Marimo 0.26.1` + `OTel 1.46.1` + `Zensical 0.1.5` | Unmeasured prompt packs; drifting `Spec Kit`/`BMAD` markdown |

### 4.2 Live-Verified Late-2026 Harness Interoperability & Convergence Matrix (`2026-12-01`)

| Coding Harness | Live Canonical Source | Verified Release (`2026-12-01`) | License | Charter / Rules | Skills / Plugins & Isolation Posture | Protocols |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Google Antigravity (`AGY 2.0`)** | [`google-antigravity/antigravity-cli`](https://github.com/google-antigravity/antigravity-cli) · [`changelog.md`](https://antigravity.google/docs/changelog.md) | Observed/pinned `App 2.40.1` / `CLI 1.5.22` / `SDK 0.1.24` (`IDE 2.8.0` last evaluated, `2.9.0` published `2026-11-25`, not installed on Mac; [`CLI 1.5.22`](https://github.com/google-antigravity/antigravity-cli/releases/tag/1.5.22) published `2026-12-02`, adopted early per Item #72) | Proprietary (`SDK`: Apache-2.0) | `AGENTS.md` + `.agents/rules/*.md` | Native `~/.agents/skills` + `SKILL.md` + `plugin.json`; OS kernel sandbox (`Adopt Primary`) | `MCP 2026-07-28`, `agy acp`, `A2A` |
| **Anthropic Claude Code** | [`anthropics/claude-code`](https://github.com/anthropics/claude-code) | `v2.1.337` *(Wave 4 cleared; Mac live upstream-stable `2.1.341` `2026-12-11` per `ADR-0004`/`ADR-0006`; `157,788★`)* | Proprietary | `CLAUDE.md` (`@AGENTS.md`) + `.claude/rules/` | `SKILL.md` + `.claude-plugin/` (`codex@openai-codex v1.0.6`); OS sandbox (`Adopt Peer`) | `MCP`, Agent SDK |
| **OpenAI Codex CLI** | [`openai/codex`](https://github.com/openai/codex) | `rust-v0.175.0` *(Wave 4 cleared `2026-12-11` per `ADR-0004`/`ADR-0006`; `137,006★`)* | `Apache-2.0` | `AGENTS.md` + `.codex/rules/` | `SKILL.md` + `.agents/skills`; OS Seatbelt/bubblewrap+seccomp (`Adopt Peer`) | `MCP` client, `codex app-server` (`mcp-server` removed), Agents SDK |
| **OpenCode** | [`anomalyco/opencode`](https://github.com/anomalyco/opencode) | `v2.4.3` (`230,472★`) | `MIT` | `AGENTS.md` + `opencode.json` | `SKILL.md` + plugin hooks; no OS sandbox (`Defer / Exclude` — moved to `defer_exclude` `2026-12-05`; adds no new model family beyond Gemini/Claude/GPT) | `MCP`, `ACP` (`opencode acp`) |
| **Pi (`earendil-works/pi`)** | [`earendil-works/pi`](https://github.com/earendil-works/pi) | `v1.7.0` (`125,095★`) | `MIT` | `AGENTS.md` | QuickJS `codemode` + `tool_search` + MCP; **no OS sandbox, no RPC tool prompts, no native ACP**; `PI_OFFLINE=1` suppresses startup `pi.dev` requests (external egress isolation + `cacheWarming: "off"` for air-gap) + fail-closed headless project trust (`core/project-trust.ts:79-90`; `Adopt Conditional`) | `--mode rpc` JSONL, `MCP` |
| **Oh My Pi (`omp`)** | [`can1357/oh-my-pi`](https://github.com/can1357/oh-my-pi) | `v19.4.1` (`40,310★`) | `MIT` | `AGENTS.md` + `.omp/config.yml` | Built-in LSP/DAP/subagents/browser/HMAC secrets; **no OS sandbox**, un-disableable `.env` autoload, headless `launch.persist=true` override (`launch.enabled: false` prevents persistent services), cloud coupling (`PI_BUILD_URL` overrides `build.stencil.so`), and default-on foreign history seeding in the interactive composer and RPC `predict_word` (stopped for those two paths via `spelling.autocomplete: "off"` in settings, `--config <file>`, or `PI_CONFIG_FILES`, [`config-usage.md#L162-L169`](https://github.com/can1357/oh-my-pi/blob/v19.4.1/docs/config-usage.md#L162-L169), [`rpc-mode.ts#L3132-L3139`](https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/modes/rpc/rpc-mode.ts#L3132-L3139); separately, standalone `omp predict` creates its own prediction engines and can still trigger daemon-side Claude/Codex history ingestion per [`predict-cli.tsx#L40-L86`](https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/cli/predict-cli.tsx#L40-L86), [`L113-L121`](https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/cli/predict-cli.tsx#L113-L121), [`daemon/modules/predict.ts#L216-L225`](https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/daemon/modules/predict.ts#L216-L225); `Defer / Exclude Standalone Peer`) | `MCP`, `ACP` (`omp acp`), `RPC` |
| **Gemini CLI** | [`google-gemini/gemini-cli`](https://github.com/google-gemini/gemini-cli) | `v0.72.0` *(Wave 4 cleared `2026-12-11`; `109,198★`)* | `Apache-2.0` | `AGENTS.md` / `GEMINI.md` | `SKILL.md` + extensions (`conductor`) *(API/Enterprise only)* | `MCP`, `ACP`, `A2A` |
| **AAIF Goose** | [`aaif-goose/goose`](https://github.com/aaif-goose/goose) | `v1.61.1` (`57,210★`) | `Apache-2.0` | `AGENTS.md` / recipes | `SKILL.md` + MCP extensions; delegates OS sandbox to VM/Docker (`Defer`) | `MCP`, `ACP`, `A2A` |
| **Cline** | [`cline/cline`](https://github.com/cline/cline) | `v4.1.28` / CLI `v3.0.76` (`72,031★`) | `Apache-2.0` | `AGENTS.md` / `.clinerules` | IDE-centric + CLI approvals; Bugcrowd VDP (`Defer`) | `MCP` |
| **Hermes Agent** | [`NousResearch/hermes-agent`](https://github.com/NousResearch/hermes-agent) | `v0.23.5` (`267,520★`) | `MIT` | General-assistant config | `349`-line `SECURITY.md`; high canary churn (`Defer / Watch`) | `MCP`, CLI |
| **OpenHands** | [`OpenHands/OpenHands`](https://github.com/OpenHands/OpenHands) | `v1.46.0` (`94,493★`) | `MIT` | Repo instructions / microagents | `SKILL.md` + microagents | `MCP`, `ACP`, Cloud SDK |
| **Cursor** | [`cursor.com/docs`](https://cursor.com/docs) · [macOS stable API](https://cursor.com/api/download?platform=darwin-universal&releaseTrack=stable) | `3.32.24` (macOS stable, `2026-11-30` artifact) | Proprietary | `AGENTS.md` + `.cursor/rules/` | `SKILL.md` + marketplace plugins (`Defer / Exclude SSOT`) | `MCP`, `ACP` |
| **Windsurf** | [`docs.windsurf.com`](https://docs.windsurf.com/) | Rolling (`2026`) | Proprietary | `AGENTS.md` + `.windsurf/rules/` | `SKILL.md` + workflows | `MCP` |

---

## 5. Five-Harness Single-Source-of-Truth (SSOT) Portability Topology

One clean repository serves **AGY 2.0, Claude Code, Codex CLI, and Orca** (plus conditional Pi, while deferred external peer OpenCode remains AAIF-compatible) with **zero wrapper daemons** and **zero hook collisions**:

```mermaid
flowchart TD
    subgraph SSOT["Single-Source-of-Truth Repository Core (Zero Wrapper Daemons)"]
        CH["AGENTS.md (<=45L / <=1,600c, 0 HTML comments)"]
        SK[".agents/skills/*/SKILL.md (AAIF standard, <=1,024c desc, Grade A)"]
        RU[".agents/rules/*.md (snake_case trigger:, <=24KB)"]
        PL["plugins/agy-sota-practice/ (Self-contained AGY plugin, opt-in hooks)"]
        HK[".agents/hooks.json + .agents/scripts/*.py (Fail-closed stdlib)"]
        OR["orca.yaml (No defaultTabs, scripts.setup & scripts.archive)"]
        GT["scripts/check.sh (15/15) + .github/workflows/* (40-char SHA, harden-runner v2.24.0, zizmor, actionlint via prek)"]
    end

    subgraph RUNTIMES["Native Upstream Harnesses (Zero OMC/OMX/OMO Wrappers; Excluded Standalone Peer: OMP; Deferred: OpenCode)"]
        AGY["AGY 2.0 (App 2.40.1 / Go agy 1.5.22 / SDK / agy acp)"]
        CC["Claude Code (CLAUDE.md -> AGENTS.md, native hooks/skills)"]
        CX["Codex CLI (reads AGENTS.md + .agents/skills + Seatbelt/bubblewrap+seccomp)"]
        OC["OpenCode (deferred external peer; reads AGENTS.md + .agents/skills + MCP/ACP)"]
        ORCA["Orca Multiplexer (reads orca.yaml; typed mail + Git worktrees)"]
    end

    CH --> AGY
    CH -->|"CLAUDE.md -> AGENTS.md"| CC
    CH --> CX
    CH --> OC
    SK --> AGY
    SK --> CC
    SK --> CX
    SK --> OC
    RU --> AGY
    PL -->|"agy plugin validate --strict / install"| AGY
    HK --> AGY
    OR --> ORCA
    ORCA -->|"Typed mail & worktrees (never PTY send)"| AGY
    ORCA --> CC
    ORCA --> CX
    ORCA --> OC
    GT -->|"Harness-agnostic merge gate"| SSOT
```

---

## 6. Using the Zero-Wrapper AGY Practice Plugin Pack (`plugins/agy-sota-practice/`)

This repository ships a self-contained, `agy plugin validate --strict --json`-clean native AGY plugin pack (`plugins/agy-sota-practice/`) governed mechanically by `scripts/verify_manifest.py` **Gate `[18]`** (`agy_practice_plugin_and_zero_wrapper_contract`):

- **Zero Idle Token Tax:** Ships two progressive-disclosure rules (`rules/sota-harness-guardrails.md` [`model_decision`] and `rules/governance-files-guard.md` [`glob`]) and intentionally omits `rules/AGENTS.md` (`0` tokens on unrelated turns).
- **Three packaged skills (Tier 1 requires at least 70/100 and zero HIGH/CRIT findings):** `skills/sota-practice-audit/SKILL.md`, `skills/adr-madr4-review/SKILL.md`, and `skills/cross-session-handoff/SKILL.md`.
- **Two Least-Privilege Scoped Subagents:** `agents/sota-auditor.md` (sandboxed verifier: `commandExecutionPolicy: sandbox`, `inheritMcp: false`) and `agents/adr-steward.md` (pure read-only: `commandExecutionPolicy: off`, `inheritMcp: false`).
- **Zero Global Hook Collision:** Root `hooks.json` ships both `sota-practice-fail-closed-opt-in` and `sota-practice-continuity-opt-in` with `"enabled": false` and relative `./scripts/*.py` (`0755`) commands.
- **Mathematically Guaranteed Zero Drift:** All `8` packaged scripts, workflow pipelines, schemas, and templates are synced via `make sync-plugin` and verified byte-for-byte via SHA-256 in Gate `[18]`.

```bash
# Validate the packaged plugin strictly with AGY CLI (must exit 0 with findings: [])
agy plugin validate --strict --json plugins/agy-sota-practice

# Install from a clean local checkout of the reviewed commit.
agy plugin install ./plugins/agy-sota-practice

# For a remote preview, AGY 1.5.22 accepts the branch name in this URL.
# main moves as changes merge. Use the local checkout for an immutable revision.
agy plugin validate https://github.com/seathatflowsinourveins/agy-sota-convergence/tree/main/plugins/agy-sota-practice --strict --json

# Sync canonical .agents/ and workflows/ into the plugin pack after any authorized edit
make sync-plugin && bash scripts/check.sh
```
