---
id: ADR-0009
layer: L7
status: accepted
date: 2026-12-03
decision-makers: SOTA Convergence Swarm (Orca pin verified 2026-12-03)
consulted: [sota-ecosystem, cross-session, changelogs, best-practices]
informed: [verifier, coordinator]
---

# ADR-0009: L7 Tri-Layer Compounding Memory (Procedural, Episodic & Bi-Temporal Semantic MCP)

## Context and Problem Statement

Autonomous coding agents operating across sessions, hosts, and multi-day projects face three distinct memory requirements that single-mechanism solutions consistently fail to satisfy: (1) **procedural memory** (durable repo invariants and reusable workflows), (2) **episodic memory** (auditable session traces, handoff packets, and git-versioned working memory), and (3) **semantic, temporal & structural memory** (evolving enterprise facts where truth changes over time, plus code call-graphs and documentation search). Empirical 2025–2026 studies demonstrate that naive approaches actively harm agents: ETH Zurich ([arXiv:2602.11988](https://arxiv.org/abs/2602.11988), Feb 12, 2026) showed boilerplate `AGENTS.md` files inflate inference cost by **>20%** while failing to improve task success; Stanford/SambaNova/Berkeley's ACE ([arXiv:2510.04618](https://arxiv.org/abs/2510.04618), Oct 6, 2025) proved monolithic LLM rewrites cause **brevity bias** and **context collapse**; and naive vector RAG retrieves contradictory superseded facts simultaneously. How should Layer `L7` architect compounding memory cleanly without bloat, drift, or custom memory-engine self-invention?

## Decision Drivers

* Maintain strict separation between **procedural** (rules/skills), **episodic** (transcripts/handoffs/MemFS), and **semantic/temporal/structural** (bi-temporal KG, entity facts, AST/BM25+kNN search) memory planes.
* Enforce hard anti-bloat ratchets (`AGENTS.md <= 45` lines / `1,600` chars, `rule_file_max_bytes: 24000`, `rules_aggregate_budget_tokens: 20000`, `delete_to_add_policy: true`) and **non-destructive bi-temporal invalidation** (`t_valid` / `t_invalid`) so outdated facts never poison future runs.
* Prevent context collapse via **itemized structured deltas** and Git-backed diffs rather than whole-file LLM summarization rewrites.
* Mount external memory backends over standard **MCP** interfaces targeting **`2026-07-28`** stateless semantics (strictly excluding deprecated `SEP-2577` Roots/Sampling/Logging; noting `xerj mcp` `v1.0.0-rc.105` echoes the client's protocol version over stdio and defaults to `2025-06-18` over `--http`) so memory stays portable across AGY App, CLI, IDE, and cloud frameworks.
* Satisfy the **5-Question Zero-Self-Invention Gate** (`ADR-0001`) by adopting pinned upstream memory engines rather than building custom vector/graph databases.

## Considered Options

* **Option 1 (Chosen): Strictly Partitioned Tri-Layer Compounding Memory — Procedural (`AGENTS.md` + `SKILL.md` + AGY `/learn`), Episodic (AGY JSONL Transcripts + Typed Handoff Packets + Letta Sleep-Time/MemFS), and Semantic/Temporal/Structural via MCP (`graphiti-core`, `mem0ai`, `xerj`, `codebase-memory-mcp`).**
* **Option 2: Monolithic Always-On Context Files (`AGENTS.md` / `CLAUDE.md` Dump) Rewritten Periodically by an LLM.**
* **Option 3: Unstructured Append-Only Vector RAG Database (Flat Chroma/FAISS Dump without Temporal Invalidation).**
* **Option 4: Custom In-House SQLite + Embedding + Graph Memory Server.**

## Decision Outcome

Chosen option: **"Option 1: Strictly Partitioned Tri-Layer Compounding Memory"**, because each memory modality has fundamentally different access, mutation, and decay semantics across our dual-host multi-runtime cognitive stack (local Apple Silicon workstation + paired remote CUDA host):
1. **Procedural Plane (Native Cross-Runtime + AAIF Standards & Zero-Fork Global Skill Governance):** Keep `AGENTS.md` strictly minimal (`<= 45` lines, `<= 1,600` chars; non-discoverable invariants only), package reusable procedures as progressive-disclosure `SKILL.md` directories conforming to the **`agentskills/agentskills` specification** (`docs/specification.mdx`, commit `83021e2be457a9b6679148719c1f6074f0ad975e`, `2026-11-04`, Apache-2.0 code / CC-BY-4.0 docs), capture session lessons via AGY `/learn` (human-reviewed `learning_proposal.md` -> `L9` eval gate), and escalate repeated violations into `L8` deterministic checks/linters (deleting superseded prose). Leverage **Antigravity App `2.37.0` + `agy 1.5.22` native `~/.agents/skills` discovery (introduced in App `v2.36.0`)**, paired with symlinked parity across **Claude Code `2.1.332`**, **Codex `0.172.0`**, **OpenCode `2.4.3`**, and **Pi `1.7.0`**. Record exact upstream provenance for all `8/8` already-installed Layer-A global skills (`6/8` cooled upstream + `2/8` Mac-live Orca `v1.4.287` bundled skills published `2026-12-02`, clearing 7-day cooldown `2026-12-09T11:08:56Z`; zero new unvetted installs; byte-identical zero-fork): (a) **`cloudflare/security-audit-skill`** (`c1c8a8c1471069fb0e188eeaff69b8e8db6564a8`, `2026-09-14`, MIT — `security-audit`, cooled), (b) **`obra/superpowers` `v7.0.2`** (`22f0b463e7a5e579904dd6211a520321035526f7`, `2026-11-03`, MIT — 5 cherry-picked skills: `test-driven-development`, `systematic-debugging`, `verification-before-completion`, `requesting-code-review`, `receiving-code-review`; full 15-skill plugin excluded, cooled), and (c) **`stablyai/orca` `v1.4.287`** (`2b532cbb7882`, `2026-12-02`, MIT — 2 Mac-live bundled skills: `orca-cli`, `orchestration`, clears 7-day cooldown `2026-12-09T11:08:56Z`), explicitly excluding deprecated `openai/skills` `gh-fix-ci`. Govern unmodified upstream global skills via an external reviewed **Schema v2 SkillSpector baseline** (`.agents/templates/skillspector.global-baseline.yaml`, never stored inside scanned skill dirs) so upstream skills remain zero-fork byte-for-byte.
2. **Episodic & Multi-Runtime Native Memory Plane (Trace Continuity, Runtime Isolation & Offline Consolidation):** Retain immutable AGY `transcript.jsonl` / `transcript_full.jsonl` logs and typed `handoff_packet` artifacts (`L4`) for cross-session continuity while harnessing each runtime's native cognitive primitives without custom wrappers: **AGY `2.37.0/1.5.22`** (`/learn`, brain artifacts, `/swarm`), **Codex `0.172.0`** (`[agents]` with read-only `reviewer`/`explorer` roles, native `memories`, `multi_agent_v2`), **Claude Code `2.1.332`** (`Agent Teams`, `autoMemory`; `ty` is sole Python type checker, zero `pyright-lsp`), **Gemini CLI `0.71.1`** (`trustedFolders` workspace gating), **OpenCode `2.4.3`** (v2 schema + Rule 5 secret denies), and **Pi `1.7.0`**. For long-lived autonomous background workers requiring self-editing memory, adopt-on-trigger **Letta (`0.34.12`)** Git-backed **MemFS / Context Repositories** with asynchronous **Sleep-Time Compute** consolidation ([arXiv:2504.13171](https://arxiv.org/abs/2504.13171), [Context Repos](https://www.letta.com/blog/context-repositories/)).
3. **Semantic, Temporal & Structural Plane (MCP-Mounted Upstream Engines + Local Neural Specialization):**
   - **Global Domain-Agnostic Neural Search & Memory (`org.xerj.node` managed `launchd`, `xerj v1.0.0-rc.105` on `:9200` — Adopted Directly under Quality & SOTA-Only Evaluation Policy, Decision D3 `2026-12-02`):** Runs in-process Candle neural embeddings using host-configured Hugging Face Hub override **`thenlper/gte-small`** *(mutable Hub model ID unless pinned to a specific commit SHA; `BertModel`, `384`-dim mean-pooling + L2 normalization, no query prefix—matching XERJ `memory_api.rs`'s hardcoded `384`-dim `/_memory/{ns}` constraint while upgrading BEIR/MTEB retrieval by **+7.5 nDCG@10** over `all-MiniLM-L6-v2` and avoiding CLS/projection mismatches)*. **Technical Compatibility & Egress Controls (`v1.0.0-rc.105` @ `7ba0069e4e48a1de64e81a39801f4061e472bcfb`, `2026-11-23`; `104` `v1.0.0-rc.*` pre-release tags, no stable `v1.0.0` release):** (a) **Quality-Only Adoption & Index Format Compatibility:** Under owner Decision D3 (`2026-12-02`), upstream tool/repo evaluation and adoption audits are based strictly on engineering quality and SOTA-ness of the repo itself, with **zero unneeded license friction** and no opt-in license env gate (prebuilt `v1.0.0-rc.105` release binary is adopted directly with zero license hold). Purely technical compatibility fact: prebuilt release binaries since `v1.0.0-rc.101` bundle model crates (`xerj-infer`, `xerj-serve`, `xerj-exec`) using index format 4/5, whereas a public-source (`nix`) build writes index format 3 and refuses format-4/format-5 directories—so source and release builds are **not interchangeable** across index rebuilds; (b) **Default-On Feedback Egress (Privacy/Security Control):** `v1.0.0-rc.105` enables agent field-report feedback by default (opening a GitHub PR via local `gh` identity or POSTing to `xerj.org`), so the `L7` adapter boundary MUST pin **`xerj mcp --disable-feedback`** or **`XERJ_DISABLE_FEEDBACK=true`** (host `mcp_config.json` opt-out is owner-owned); (c) **MCP Protocol Version:** `xerj mcp` echoes the client's negotiated version over stdio and defaults to `2025-06-18` over `--http`.
   - **Dual-Host Tier-B Local Embedding Plane (`Ollama v0.40.19`):** Dedicated exclusively to SOTA local RAG/retrieval corpora & offline `skillevaluator` Tier-2 deduplication (zero local coding spillover): locally imported custom GGUF Ollama tag **`nemotron-3.5-embed:8b-q8_0`** *(not an official `/library/` Ollama registry model; `8.5 GB`, `4096`-dim, `#1 RTEB-16 = 78.46`, MMTEB Retrieval `75.45`)* paired with Apple Silicon MLX **`embeddinggemma-2:740m-mxfp8`** (`1.4 GB`, Apache-2.0, `768`-dim multimodal text+image+VisDoc, MTEB Code `78.68`) and remote CUDA **`embeddinggemma-2:740m-q8_0`** (`768`-dim Apache-2.0), all verified live `200 OK` on `/v1/embeddings` (zero community Ollama rerankers since Ollama `0.40.19` lacks native `/api/rerank` and official `/library/` rerankers).
   - **AST / Call-Graph & ADR Index (`codebase-memory-mcp 0.12.1`):** Provisioned on macOS via `mise`'s GitHub release backend (noting the PyPI wheel is a `16 KB` downloader shim that fetches the compiled binary) across global coding harnesses (`AGY`, `Claude Code`, `Codex`, `OpenCode`, `Gemini CLI`, `Pi`) for tree-sitter AST/call-graph + `manage_adr` queries (`17` MCP tools including `search_graph`, `trace_path`, and `manage_adr`, which stores one index document per project). **Open Upstream Issue `#2530`:** open investigation reported on `0.11.0` with `19–38 s` macOS stdio `initialize` latency (not measured on `0.12.1`; exceeding standard `30 s` MCP client timeouts, while daemon startup fixes such as PR `#1767` remain unreleased on `main`), so fall back cleanly to `xerj` / direct reads when connect times out.
   - **Strict Global / Project Separation (Layer-A Isolation):** Global `:9200` XERJ and global MCP configs stay strictly domain-agnostic (`0` domain-specific workspace indices or domain MCPs globally); domain-specific corpora run exclusively inside isolated project-scoped indices/ports.
   - **Bi-Temporal Graph, Entity & Scale-Out Vector Watch Triggers (Zero Custom RAG Wrappers):** Adopt-on-trigger pinned registry upstreams over MCP without building bespoke RAG/memory servers: **`graphiti-core==0.32.1`** (`Apache-2.0`, trigger: `>100` evolving entities requiring auditable `t_valid`/`t_invalid` succession; [arXiv:2501.13956](https://arxiv.org/html/2501.13956v1)); **`letta==0.34.12`** (`Apache-2.0`, trigger: autonomous background workers requiring sleep-time MemFS consolidation); **`mem0ai==2.2.1`** (`Apache-2.0`, trigger: multi-user cross-session preference memory; [arXiv:2504.19413](https://arxiv.org/abs/2504.19413)); plus **reviewed `WATCH` candidates** (not in the 65-entry active clean-install registry): **`lancedb`** *(reviewed `0.41.0`, `Apache-2.0`; trigger: local multimodal Arrow/Lance corpora outgrowing single-node JSONL/XERJ)* and **`qdrant-client`** *(reviewed `1.20.0`, `Apache-2.0`; trigger: multi-tenant distributed vector filtering exceeding single-node embedded stores)*.

### Consequences

* Good, because `AGENTS.md` and always-on rules stay compact (`<= 45L / 1,600c` charter; `<= 24 KB` per rule file; `<= 20,000` aggregate tokens), avoiding ETH Zurich's `>20%` context-bloat tax while preserving high-lift progressive-disclosure skills (`+16.6 pp` in SkillsBench).
* Good, because bi-temporal edge invalidation (`graphiti-core`) and Git-backed diffs (`MemFS`) preserve full audit trails ("what was true on date $T$?") and allow instant rollback of corrupt memory edits.
* Good, because offline sleep-time consolidation and ACE-style itemized deltas prevent both latency spikes on live turns and catastrophic context collapse.
* Bad, because operating optional cloud/graph backends (`graphiti-core` requiring a graph store such as Neo4j/FalkorDB, or `letta` server) introduces external storage dependencies when enabled beyond local AGY + `codebase-memory-mcp` + `xerj`.
* Neutral, because local single-developer workflows only need AGY native procedural/episodic memory plus `codebase-memory-mcp` and `xerj`, activating `graphiti-core`/`letta`/`mem0ai` progressively when multi-entity temporal timelines or autonomous background workers are required.

### Confirmation

Verify repository procedural anti-bloat budgets (`AGENTS.md` + `.agents/rules/*.md`), read-only host hygiene, and clean upstream memory tool availability from the repository root:

```bash
# 1. Verify AGENTS.md & .agents/rules budgets via Gate [15] and standalone host hygiene audit (strict)
python3 scripts/verify_manifest.py --verify && python3 scripts/audit_ecosystem_hygiene.py --json --strict

# 2. Verify pinned local structural & hybrid-search MCP binaries match exact expected version strings
codebase-memory-mcp --version | grep -Fxq "codebase-memory-mcp 0.12.1" && xerj --version | grep -Fxq "xerj v1.0.0-rc.105"

# 3. Verify optional Python temporal/semantic memory libraries import cleanly in isolated ephemeral uv env
uv run --no-project --with graphiti-core==0.32.1 --with mem0ai==2.2.1 python -c 'import graphiti_core, mem0; print("OK: graphiti-core & mem0ai importable")'
```

## Pros and Cons of the Options

### Option 1: Tri-Layer Compounding Memory (Native Procedural/Episodic + MCP Temporal/Structural Upstreams)

* Good, because each layer uses the exact right data structure (Git-checked Markdown for rules/skills, append-only JSONL + MemFS for episodes, bi-temporal graphs for evolving facts, tree-sitter/BM25+kNN for code/docs).
* Good, because it passes all 5 questions of the **Zero-Self-Invention Gate** (`ADR-0001`): adopts pinned upstream `graphiti-core==0.32.1`, `letta==0.34.12`, `mem0ai==2.2.1`, `codebase-memory-mcp==0.12.1`, and `xerj` `v1.0.0-rc.105` via declarative MCP configs with zero custom storage engines.
* Bad, because teams must maintain discipline on the boundary between `AGENTS.md` (invariants) vs. `SKILL.md` (procedures) vs. temporal KG (facts).

### Option 2: Monolithic Always-On Context Files Rewritten by LLMs

* Good, because it requires zero external services.
* Bad, because ETH Zurich ([arXiv:2602.11988](https://arxiv.org/abs/2602.11988)) empirically proved bloated repo-level context files inflate cost `>20%` and degrade/stall task success, while ACE ([arXiv:2510.04618](https://arxiv.org/abs/2510.04618)) showed iterative monolithic LLM rewrites suffer brevity bias and sudden context collapse.

### Option 3: Flat Append-Only Vector RAG Dump

* Good, because basic cosine similarity over chunked chat transcripts is trivial to prototype.
* Bad, because flat vector stores lack temporal invalidation (`t_invalid`)—retrieving obsolete API patterns or retired Nov-30 model directives alongside current ones with equal cosine similarity and poisoning agent runs.

### Option 4: Custom In-House Memory Server

* Good, because schemas can be tailored arbitrarily.
* Bad, because it fails **Q1 (Upstream Existence)**, **Q2 (LOC Ratchet)**, and **Q4 (Clean Install Without Fork)** of `ADR-0001`, duplicating years of upstream bi-temporal graph (`graphiti-core`), sleep-time MemFS (`letta`), and hybrid Rust search (`xerj`) engineering.

## Clean Upstream Installation & Adapter Boundary

All `L7` memory engines are installed from exact pinned official releases (zero unpinned version specs, zero vendored forks, zero custom vector/graph engines):

| Memory Modality & Upstream | Exact Pinned Version (`2026-11-28`) | Official Clean Install Command | Post-Install Verify Command | Thin-Adapter Boundary |
| :--- | :--- | :--- | :--- | :--- |
| **Procedural / Episodic Base** *(AGY native `/learn`, `AGENTS.md`, `~/.agents/skills`, transcripts)* | Bundled in AGY App `2.37.0` / CLI `1.5.22` | Native (zero separate install; App discovers `~/.agents/skills` natively since `v2.36.0`) | `agy --version` | Repo-checked `AGENTS.md` (`<= 45L / 1,600c`), `.agents/skills/*/SKILL.md`, and `L4` `handoff_packet` JSON. |
| **Bi-Temporal Knowledge Graph** *(`graphiti-core`)* | `0.32.1` (PyPI, `2026-11-24`) | `uv add "graphiti-core==0.32.1"` | `uv run python -c "import graphiti_core, sys, importlib.metadata as m; v = m.version('graphiti-core'); print(graphiti_core.__name__, v); sys.exit(v != '0.32.1')"` | Declarative MCP server config + graph-store env URI; zero custom temporal resolution engine. |
| **Self-Editing / Sleep-Time MemFS** *(`letta` / `letta-client`)* | `letta==0.34.12` (`2026-10-12`); `letta-client==1.12.1` (`2026-06-02`) | `uv tool install "letta==0.34.12"` / `uv add "letta-client==1.12.1"` | `letta --version` / `uv run python -c "import letta_client, sys, importlib.metadata as m; v = m.version('letta-client'); print(letta_client.__name__, v); sys.exit(v != '1.12.1')"` | Declarative `/memfs` & `/sleeptime` config; zero custom context-paging OS. |
| **Entity / User Preference Memory** *(`mem0ai` / OpenMemory)* | `2.2.1` (PyPI, `2026-09-25`) | `uv add "mem0ai==2.2.1"` | `uv run python -c "import mem0, sys, importlib.metadata as m; v = m.version('mem0ai'); print(mem0.__name__, v); sys.exit(v != '2.2.1')"` | Mounted over MCP (`OpenMemory`); zero custom fact-extraction pipeline. |
| **AST / Call-Graph & ADR Memory** *(`codebase-memory-mcp`)* | `0.12.1` (GitHub / `mise` / PyPI shim, `2026-10-16`) | `mise use -g github:DeusData/codebase-memory-mcp@v0.12.1` *(macOS primary; PyPI `uv tool install "codebase-memory-mcp==0.12.1"` installs a 16 KB downloader shim)* | `codebase-memory-mcp --version \| grep -Fxq "codebase-memory-mcp 0.12.1"` | Mounted in `mcp_config.json`; exposes `17` MCP tools incl. `search_graph`, `trace_path`, `manage_adr` (one index doc/project); note open macOS startup latency issue `#2530` (19–38 s `initialize` reported on `0.11.0`, not measured on `0.12.1`). |
| **Hybrid BM25+Neural Docs/Corpus Search** *(`xerj` managed `launchd` `org.xerj.node`)* | `v1.0.0-rc.105` (`7ba0069e4e48`, `2026-11-23`; no stable tag) + host override **`thenlper/gte-small`** (`384`-dim) | **Release binary (adopted directly under Decision D3 quality-and-SOTA-only policy; bundles `xerj-infer`/`xerj-serve`/`xerj-exec`, index format 4/5):** download pinned `v1.0.0-rc.105` release archive; **Source build (index format 3 only — not interchangeable with format 4/5 across rebuilds):** `nix run github:xerj-org/xerj/v1.0.0-rc.105 -- --version` *(runs once without installing on `PATH`; launch via `nix run github:xerj-org/xerj/v1.0.0-rc.105 -- mcp --disable-feedback` or explicit Nix `result/bin/xerj` path)* | **Release binary:** `xerj --version \| grep -Fxq "xerj v1.0.0-rc.105"`; **Nix source build:** `nix run github:xerj-org/xerj/v1.0.0-rc.105 -- --version \| grep -Fxq "xerj v1.0.0-rc.105"` | Mounted via **`xerj mcp --disable-feedback`** (or `XERJ_DISABLE_FEEDBACK=true` to disable default-on PR/POST field reports; `xerj mcp` echoes client version over stdio and defaults to `2025-06-18` over `--http`) + `xerj autoindex --fresh`; domain-agnostic global index (`0` domain-specific indices globally); zero license-gating friction (Decision D3 quality-and-SOTA-only policy); paired with local custom GGUF Ollama `v0.40.19` `nemotron-3.5-embed:8b-q8_0` (`4096`-dim) + Apple Silicon MLX `embeddinggemma-2:740m-mxfp8` / CUDA `embeddinggemma-2:740m-q8_0` (`768`-dim Apache-2.0 multimodal); reviewed `WATCH` candidates (outside 65-entry registry): `lancedb` (reviewed `0.41.0`) & `qdrant-client` (reviewed `1.20.0`, Apache-2.0). |

## More Information

* [Zep / Graphiti: A Temporal Knowledge Graph Architecture (arXiv:2501.13956)](https://arxiv.org/html/2501.13956v1) & [Graphiti Docs](https://help.getzep.com/graphiti/graphiti/overview)
* [Letta Sleep-Time Compute (arXiv:2504.13171)](https://arxiv.org/abs/2504.13171), [Context Repositories / MemFS (Feb 12, 2026)](https://www.letta.com/blog/context-repositories/) & [Memory & Dreaming Docs](https://docs.letta.com/configuration/memory)
* [Mem0 Scalable Long-Term Memory (arXiv:2504.19413)](https://arxiv.org/abs/2504.19413) & [PyPI `mem0ai`](https://pypi.org/project/mem0ai/)
* [ACE: Agentic Context Engineering (arXiv:2510.04618, Oct 6, 2025)](https://arxiv.org/abs/2510.04618)
* [ETH Zurich: Evaluating AGENTS.md (arXiv:2602.11988, Feb 12, 2026)](https://arxiv.org/abs/2602.11988)
* [Agent Skills Specification (`agentskills/agentskills` @ `83021e2be457a9b6679148719c1f6074f0ad975e`)](https://github.com/agentskills/agentskills/blob/83021e2be457a9b6679148719c1f6074f0ad975e/docs/specification.mdx)
* Installed Layer-A Global Skill Provenance (`8/8` byte-identical, zero new unvetted installs): [cloudflare/security-audit-skill (`c1c8a8c1471069fb0e188eeaff69b8e8db6564a8`, MIT)](https://github.com/cloudflare/security-audit-skill/tree/c1c8a8c1471069fb0e188eeaff69b8e8db6564a8) | [obra/superpowers `v7.0.2` (`22f0b463e7a5e579904dd6211a520321035526f7`, MIT, 5 skills)](https://github.com/obra/superpowers/releases/tag/v7.0.2) | [stablyai/orca `v1.4.287` (`2b532cbb7882`, MIT, `orca-cli` & `orchestration`)](https://github.com/stablyai/orca/releases/tag/v1.4.287)
* [Google Antigravity `/learn` Docs](https://antigravity.google/docs/commands/learn) | [codebase-memory-mcp](https://github.com/DeusData/codebase-memory-mcp) | [XERJ](https://github.com/xerj-org/xerj/releases/tag/v1.0.0-rc.105)
* Repository Guides: [`docs/compounding-flywheel.md`](../compounding-flywheel.md), [`docs/convergence-stack.md`](../convergence-stack.md), [`docs/clean-install-registry.md`](../clean-install-registry.md)
