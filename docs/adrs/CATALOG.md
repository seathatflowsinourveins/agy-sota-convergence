# Architecture Decision Record Catalog (Bounded 12-ADR MADR 4.0.0 Set)

**Catalog Baseline:** 2026-12-02 *(`ADR-0001`, `ADR-0003`, `ADR-0004`, `ADR-0006`–`ADR-0010`, `ADR-0012` updated `2026-12-02` for App `2.37.0`, effective `2026-11-30` sunset, Orca `1.4.285` primitives & host MCP plane, DBOS/LangGraph `importlib.metadata` checks + `@langchain/langgraph@1.7.5`, XERJ Decision D3 quality-and-SOTA-only frictionless adoption & feedback opt-out, skill/spec provenance (`6/8` cooled + `2/8` Mac-live Orca `v1.4.285`), `agy-sota-practice` `v3.4.0` + `ADR-0010` accuracy & `rtk` hygiene parity & Manifest `v3.4.4`; `e2b`, `daytona`, `a2a-sdk`, and `openai-agents` pin deltas updated `2026-11-30` / re-verified `2026-12-01`)*

**Governance Invariant:** Strictly **12** accepted MADR 4.0.0 records — `ADR-0001` (`META`) plus a 1:1 bijection between `ADR-0002`..`ADR-0012` and architectural layers `L0`–`L10`. Revise or supersede in place; never spawn `ADR-0013` or duplicate layer decisions.

---

## 1. Structural & Cryptographic Verification Contract

Every ADR linked in this catalog is mechanically verified by `scripts/verify_manifest.py --verify` (`Gate [11]` `adr_12_bounded_bijection_and_madr4` structural contract + `Gate [12]` `adr_files_sha256_parity` per-file SHA-256 parity against `manifest/compounding_manifest.v2.json`):

1. **7-Key YAML Frontmatter:** `id`, `layer`, `status: accepted`, `date` (equal to `adr_governance.adrs[].date`), `decision-makers`, `consulted`, `informed`.
2. **9 Ordered MADR 4.0.0 Headings:** `## Context and Problem Statement`, `## Decision Drivers`, `## Considered Options`, `## Decision Outcome`, `### Consequences`, `### Confirmation`, `## Pros and Cons of the Options`, `## Clean Upstream Installation & Adapter Boundary`, and `## More Information`.
3. **Zero-Self-Invention & Repo-Relative Fitness Checks:** Every ADR passes the 5-Question Zero-Self-Invention Gate (`ADR-0001`) and includes executable repo-relative `### Confirmation` commands.

---

## 2. Master 12-ADR Decision Matrix (`ADR-0001`–`ADR-0012`)

| ADR | Layer | Status & Date | Title | Canonical Decision Outcome | Primary Pinned Upstreams |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [**ADR-0001**](ADR-0001-meta-adr-convergence-and-zero-self-invention.md) | `META` | `accepted` (`2026-12-02`) | Bounded 12-ADR MADR 4.0.0 Governance, Zero-Self-Invention Gate & Cryptographic Convergence Manifest | Enforce a bounded 12-ADR MADR 4.0.0 bijection (`META` + `L0`–`L10`), mandatory 5-Question Zero-Self-Invention Gate, and SHA-256 sealed compounding manifest (`v3.4.4`, Schema `2.3.0`). | `zensical 0.1.4`, `verify_manifest.py` (stdlib) |
| [**ADR-0002**](ADR-0002-L0-execution-isolation-and-sandboxes.md) | `L0` | `accepted` (`2026-11-28`) | Execution Isolation and Sandboxes (OS-Native Local + MicroVM/gVisor Cloud) | Split isolation cleanly: AGY OS-native terminal sandboxes locally (macOS Seatbelt, Linux namespaces, Windows AppContainer) + Firecracker/gVisor/Edge sandboxes in cloud. | AGY Sandbox (`App 2.37.0` / `agy 1.5.20`), `e2b 2.67.1`, `daytona 2.4.0`, `modal 1.6.4`, `@cloudflare/sandbox 1.0.3` |
| [**ADR-0003**](ADR-0003-L1-frontier-models-routing-and-sunsets.md) | `L1` | `accepted` (`2026-12-02`) | Frontier Models, Thinking Effort Routing, Local Runtimes & Sunset Enforcement | Standardize on Tier-1 Artificial Analysis quality-priority frontier models (`claude-fable-5-2`, `gpt-6.2-astra` + `-p sol`, `gemini-4-neon-xhigh`, `gemini-4-carbon-high`, `claude-opus-5-5`), zero sub-frontier coding spillover, Apple Silicon GPU dedicated strictly to local embeddings, and effective Nov-30 sunset active-slot bans (`GPT-OSS-120b`/`Claude 4.6` absent from AGY; `Gemini 4 Argon`/`3.8 Flash` Enterprise-only legacy). | AGY Hosted Models & `Orchestrator`, `litert-lm 0.20.0`, `google-antigravity 0.1.24` |
| [**ADR-0004**](ADR-0004-L2-multi-surface-agy-harness-and-acp.md) | `L2` | `accepted` (`2026-12-02`) | Multi-Surface Google Antigravity Harness, 7 IDE Extensions & ACP Interoperability | Standardize on unified AGY (`App 2.37.0` observed live, native `~/.agents/skills` introduced `v2.36.0`, `agy 1.5.20`, 7 IDE integrations [3 native extensions and 4 ACP integrations], Python SDK; IDE `2.8.0` last evaluated / `2.9.0` published) plus interoperable peer runtimes (`claude 2.1.332` [Mac live; `2.1.334` published, deferred], `codex 0.172.0` + `codex app-server`, `opencode 2.4.3`, conditional `pi 1.7.0`, `orca v1.4.285`, `marimo 0.26.0`); document symmetric upstream `runtime_convergence_rationale` excluding `oh-my-pi` (`v19.4.1`, standalone peer — not wrapper) and standalone IDE from Enterprise. | `App 2.37.0`, `agy 1.5.20`, `google-antigravity 0.1.24`, `codex 0.172.0`, `claude 2.1.332`, `opencode 2.4.3`, `pi 1.7.0`, `marimo 0.26.0` |
| [**ADR-0005**](ADR-0005-L3-intra-session-multi-agent-orchestration.md) | `L3` | `accepted` (`2026-11-28`) | Intra-Session Multi-Agent Orchestration (AGY 4-Tier Native Routing) | Route intra-session multi-agent tasks deterministically by shape across AGY's four native tiers: `Subagents`, `/run-workflow` (Dynamic Workflows), `/swarm` (Shared Board), and `/teamwork` / `/boost`. | Native AGY `invoke_subagent`, `run_workflow`, `swarm`, `workflows/sota_convergence_audit.py` |
| [**ADR-0006**](ADR-0006-L4-cross-session-and-federated-messaging.md) | `L4` | `accepted` (`2026-12-02`) | Cross-Session, Multi-Host, and Federated Agent Messaging | Partition cross-session transport across the 5-Tier Multi-Runtime Orca Workflow (`AGY /swarm` -> `Claude + codex@openai-codex` -> `Orca v1.4.285 [Mac live] ask/gates/worker lifecycle, 3 required orca.yaml keys + optional worktree.sharedDirectories, 5 Claude + 3/5 paid frontier Codex [Mac] + promax Codex [Noesis] dual-host DAG & 4 active Mac + 2 deployed Noesis [#6 active, #5 dormant] automations` -> `Headless SDK/evals` -> `DBOS/Restate/Temporal + ACP/A2A`), separate `terminal send` receipts from orchestration mail, clean `maximhq/bifrost` API-key gateway boundary (zero OAuth proxying), and SHA-256 handoff packets. | AGY `ConversationService`, Sidecars, `orca v1.4.285` (Mac live), `bifrost v2.7.0`, `a2a-sdk 1.4.0`, `@a2a-js/sdk 1.3.0` |
| [**ADR-0007**](ADR-0007-L5-vertical-mcp-apps-and-code-mode.md) | `L5` | `accepted` (`2026-12-02`) | Vertical Tool, Data, and UI Protocol (MCP 2026-07-28 Stateless Core, MCP Apps & Code Mode) | Adopt MCP `2026-07-28` Stateless Streamable HTTP, CIMD/RFC 9207 + App `2.36.0` offline OAuth refresh, clean global Marketplace plugin core, Orca `1.4.285` host-wide domain-neutral MCP plane, `maximhq/bifrost` API-key/MCP gateway (zero OAuth proxying), MCP Apps (`SEP-1865`), and lazy loading (`<=3` project-wide eager tools) / Code Mode; ban legacy HTTP+SSE (`ast-grep`) & `SEP-2577` & `codex mcp-server`. | `mcp 2.3.0`, `@modelcontextprotocol/server 2.4.0`, `@modelcontextprotocol/client 2.4.0`, `@modelcontextprotocol/ext-apps 2.0.4`, `bifrost v2.7.0` |
| [**ADR-0008**](ADR-0008-L6-durable-cloud-workflows-and-frameworks.md) | `L6` | `accepted` (`2026-12-02`) | Durable Cloud Workflow Execution and Production Agent Frameworks | Layer durable cloud execution (`DBOS` / `Restate` / `Temporal`) beneath typed production frameworks (`google-adk`, `pydantic-ai`, `langgraph` / `@langchain/langgraph 1.7.5`, `agent-framework`, `mastra` [Apache-2.0 core; `./*/ee` enterprise disclosed], `openai-agents`, `claude-agent-sdk`, `strands-agents`) paired with `marimo 0.26.0`, using `importlib.metadata.version` checks; ban archived AutoGen & maintenance-mode Semantic Kernel. | `dbos 3.7.0`, `temporalio 1.37.0`, `restate-sdk 1.5.5`, `google-adk 2.15.1`, `pydantic-ai 2.77.0`, `langgraph 1.2.24 / @langchain/langgraph 1.7.5`, `agent-framework 1.26.0` |
| [**ADR-0009**](ADR-0009-L7-tri-layer-compounding-memory.md) | `L7` | `accepted` (`2026-12-02`) | Tri-Layer Compounding Memory (Procedural, Episodic & Bi-Temporal Semantic MCP) | Partition memory across the Dual-Host Multi-Runtime Cognitive Stack (AGY `2.37.0/1.5.20`, Codex `0.172.0` `[agents]`/`memories`/`multi_agent_v2`, Claude `2.1.332` `Agent Teams`/`autoMemory`, Gemini CLI `0.71.1`, OpenCode `2.4.3`, Pi `1.7.0`; `ty` sole type checker): procedural (`AGENTS.md`, `agentskills/agentskills@83021e2b` spec, native `~/.agents/skills`, exact provenance for `8/8` installed Layer-A skills [`cloudflare/security-audit-skill@c1c8a8c1`, `obra/superpowers v7.0.2`, `stablyai/orca v1.4.285`], Schema v2 SkillSpector baseline), episodic (`transcript.jsonl`, `handoff_packet`, `letta 0.34.12`), and semantic/structural MCP (domain-agnostic `xerj v1.0.0-rc.105` `thenlper/gte-small` 384d [adopted directly under Decision D3 quality-and-SOTA-only policy; format 3 vs 4/5 technical note & `--disable-feedback`] + local custom GGUF Ollama `nemotron-3.5-embed:8b-q8_0` 4096d & Apple Silicon MLX `embeddinggemma-2:740m-mxfp8` / CUDA `embeddinggemma-2:740m-q8_0` 768d + `codebase-memory-mcp 0.12.1` [`17` tools incl. `trace_path`; issue `#2530`]; adopt-on-trigger: `graphiti-core 0.32.1`, `mem0ai 2.2.1`; reviewed `WATCH`: `lancedb` `0.41.0`, `qdrant-client` `1.20.0`). | `codebase-memory-mcp 0.12.1`, `xerj v1.0.0-rc.105` (`gte-small`), `graphiti-core 0.32.1`, `letta 0.34.12`, `mem0ai 2.2.1` |
| [**ADR-0010**](ADR-0010-L8-deterministic-security-and-fail-closed-gates.md) | `L8` | `accepted` (`2026-12-02`) | Deterministic Security, Permissions, and Fail-Closed Policy Gates | Enforce Zero Custom Global Hooks / LLM-Native Full Automation (OS Seatbelt sandbox + `agentMode: "auto"` + native permissions; `0` custom global AGY hooks in `~/.gemini/config/hooks.json`, the only hooks file `audit_ecosystem_hygiene.py` `audit_hooks()` reads; opt-in fail-closed hooks disabled by default in `plugins/agy-sota-practice/` `v3.4.0`), project-scoped domain guardrails, and pinned static security scanners. | AGY `2.37.0`/`1.5.20`, `ruff 0.17.6`, `ty 0.0.113`, `ast-grep 0.51.3`, `gitleaks 8.30.1`, `trivy 0.76.2`, `osv-scanner 2.7.1`, `shellcheck 0.11.0`, `zizmor 1.33.1`, `syft 1.57.2` |
| [**ADR-0011**](ADR-0011-L9-adversarial-evals-and-trace-optimization.md) | `L9` | `accepted` (`2026-11-28`) | Adversarial Evaluation, Isolated Sandboxed Verification & Trace-to-Skill Optimization | Enforce isolated evaluation & optimization: `Inspect AI` + `Harbor` (Terminal-Bench 4.1.0 / SWE-bench Pro V2), `Promptfoo` red-teaming, `SkillEvaluator` `[tier2,tier3]` Tiers 1–3 (`4/4` strict `evals/evals.json` + local Ollama Tier-2 `similarity-check` + Harbor A/B), `DSPy` + `GEPA` trace reflection, `marimo` eval notebooks, and cross-vendor `codex exec review` / `claude ultrareview`. | `inspect-ai 0.3.292`, `harbor 0.27.0`, `promptfoo 0.126.0`, `dspy 3.5.0`, `gepa 0.1.4`, `skillevaluator 1.2.1`, `marimo 0.26.0` |
| [**ADR-0012**](ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md) | `L10` | `accepted` (`2026-12-02`) | Telemetry, Provenance, ADR Governance, and Cryptographic Compounding Manifest | Unify OpenTelemetry GenAI semantic conventions (`open-telemetry/semantic-conventions-genai v0.1.0`), Zensical `0.1.4` strict MADR 4.0.0 publishing, and the stdlib SHA-256 sealed Multi-Hours Compounding Manifest (`v3.4.4` / schema `2.3.0` w/ semantic cadence & symmetric `runtime_convergence_rationale` validation in `scripts/verify_manifest.py` + minimal upstream-parsed `orca.yaml`) for deterministic compounding governance. | `opentelemetry-sdk 1.45.2`, `semantic-conventions-genai v0.1.0`, `zensical 0.1.4`, `scripts/verify_manifest.py` |

---

## 3. Executable Confirmation & Re-Seal Quick Reference

Run the unified fail-closed local gate runner from the repository root to verify all 12 ADRs, hooks, static bans, security scanners, SkillEvaluator Tiers 1–3 (`4/4` Tier 1 + `4/4` strict `evals/evals.json` + local Ollama Tier 2 `similarity-check`), SBOM/OSV, and the strict Zensical portal in one pass (`15/15` local; reports `12/15 executed, 3/15 skipped (CI)` in keyless CI when `skillevaluator[tier3]`, Ollama `:11434`, and `agy` CLI are absent):

```bash
# Unified full verification suite (15/15 local; 12/15 executed + 3/15 skipped in keyless CI)
bash scripts/check.sh

# Or via Makefile
make check
```

### Targeted Per-Domain Confirmation Commands

| Scope | Executable Command (Run From Repository Root) |
| :--- | :--- |
| **Bounded 12-ADR + Tamper-Evident Manifest (`ADR-0001`, `ADR-0012`)** | `python3 scripts/verify_manifest.py --verify && python3 scripts/verify_manifest.py --verify` |
| **Re-Seal After Authorized ADR / Manifest Edit (`ADR-0001`, `ADR-0012`)** | `python3 scripts/verify_manifest.py --seal && python3 scripts/verify_manifest.py --verify && python3 scripts/verify_manifest.py --verify` |
| **Sandboxes, Hooks, Handoff Schema, Manifest & Plugin/Evals Contract (`ADR-0002`, `ADR-0006`, `ADR-0010`)** | `python3 -m unittest discover -s tests -v` *(>= `MIN_UNITTESTS` (`104`) tests, 0 skipped locally & in CI)* |
| **Sunset Models, Live Broker Ports, Legacy Imports & Fail-Open Hook Exits (`ADR-0003`, `ADR-0007`, `ADR-0008`, `ADR-0010`)** | `ast-grep scan && ast-grep scan --no-ignore hidden` |
| **Multi-Surface Harness & ACP Availability (`ADR-0004`)** | `agy --version && agy acp --help >/dev/null` |
| **Read-Only Host Ecosystem & Context Scorecard (`ADR-0009`, `ADR-0010`)** | `python3 scripts/audit_ecosystem_hygiene.py --json --strict` |
| **Static Lint, Type, Shell, Actions, Secret & SBOM/OSV Gates (`ADR-0010`)** | `ruff check . && ruff format --check . && ty check && shellcheck scripts/*.sh && zizmor --strict-collection --offline .github/workflows/ && gitleaks dir --redact . && syft dir:. -o cyclonedx-json=sbom.json && osv-scanner scan source -L sbom.json && rm -f sbom.json` |
| **SkillEvaluator Tier-1, Strict Tier-3 `evals.json` & Local Ollama Tier-2 Gate (`ADR-0011`)** | `make skill-eval` *(runs `tier1 --no-llm` + `tier3 validate --strict` across all `4/4` skills plus local Ollama `nemotron-3.5-embed:8b-q8_0` `similarity-check . --type skill -r cli`)* |
| **Strict MADR 4.0.0 Documentation Portal (`ADR-0001`, `ADR-0012`)** | `zensical build --clean --strict` |

---

## 4. Related Repository Guides

- [Overview](../index.md)
- [Convergence Stack (`L0`–`L10`)](../convergence-stack.md)
- [AGY Surfaces, Changelogs & Sunsets](../agy-surfaces-and-changelogs.md)
- [Clean Upstream Install Registry](../clean-install-registry.md)
- [ADR & Convergence Practice](../adr-and-convergence-practice.md)
- [Compounding Manifest Guide](../manifest-guide.md)
