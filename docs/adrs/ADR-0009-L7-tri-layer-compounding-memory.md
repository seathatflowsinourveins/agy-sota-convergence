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
1. **Procedural Plane (Native Cross-Runtime + AAIF Standards & Zero-Fork Global Skill Governance):** Keep `AGENTS.md` strictly minimal (`<= 45` lines, `<= 1,600` chars; non-discoverable invariants only), package reusable procedures as progressive-disclosure `SKILL.md` directories conforming to the **`agentskills/agentskills` specification** (`docs/specification.mdx`, commit `83021e2be457a9b6679148719c1f6074f0ad975e`, `2026-11-04`, Apache-2.0 code / CC-BY-4.0 docs), capture session lessons via AGY `/learn` (human-reviewed `learning_proposal.md` -> `L9` eval gate), and escalate repeated violations into `L8` deterministic checks/linters (deleting superseded prose). Leverage **Antigravity App `2.37.0` + `agy 1.5.22` native `~/.agents/skills` discovery (introduced in App `v2.36.0`)**, paired with symlinked parity across **Claude Code `2.1.332`**, **Codex `0.172.0`**, **OpenCode `2.4.3`**, and **Pi `1.7.0`**. Retain the six cooled MIT skills from Cloudflare and Superpowers and the three MIT stubs from the pinned Orca release. On December 5, all nine non-hidden global skill directories matched their pinned sources: `6/9` external skills and `3/9` bundled Orca stubs (`orca-cli`, `orchestration` and `orca-computer-use`). The four runtime links resolve to the same directory; the hidden `.system/` collection is excluded. Keep the reviewed Schema v2 SkillSpector baseline outside the installed directories and exclude the deprecated `openai/skills` `gh-fix-ci`.

   The December 5 installed Tier 1 run used SkillEvaluator `1.2.1`, SkillSpector `2.13.6` and `--no-llm`. Seven of nine globals passed. `security-audit` and `systematic-debugging` were incomplete. All three installed AGY practice skills and both tested off-repo Mac skills (`local-rag-ingest` and `noesis-orca-dispatch`) passed. The other three off-repo skills and the repo-local audit skill were outside this run. With the five reviewed fingerprints, SkillSpector generated 12 raw findings for `security-audit` and five for `systematic-debugging`, with zero visible in either scan. It fully inspected 16/20 and 5/6 files respectively. Both SkillEvaluator Tier 1 runs still exited 1 (`incomplete`).
2. **Episodic & Multi-Runtime Native Memory Plane (Trace Continuity, Runtime Isolation & Offline Consolidation):** Retain immutable AGY `transcript.jsonl` / `transcript_full.jsonl` logs and typed `handoff_packet` artifacts (`L4`) for cross-session continuity while harnessing each runtime's native cognitive primitives without custom wrappers: **AGY `2.37.0/1.5.22`** (`/learn`, brain artifacts, `/swarm`), **Codex `0.172.0`** (`[agents]` with read-only `reviewer`/`explorer` roles, native `memories`, `multi_agent_v2`), **Claude Code `2.1.332`** (`Agent Teams`, `autoMemory`; `ty` is sole Python type checker, zero `pyright-lsp`), **Gemini CLI `0.71.1`** (`trustedFolders` workspace gating), **OpenCode `2.4.3`** (v2 schema + Rule 5 secret denies), and **Pi `1.7.0`**. For long-lived autonomous background workers requiring self-editing memory, adopt-on-trigger **Letta (`0.34.12`)** Git-backed **MemFS / Context Repositories** with asynchronous **Sleep-Time Compute** consolidation ([arXiv:2504.13171](https://arxiv.org/abs/2504.13171), [Context Repos](https://www.letta.com/blog/context-repositories/)).
3. **Semantic, Temporal & Structural Plane (MCP-Mounted Upstream Engines + Local Neural Specialization):**
   - **Global Domain-Agnostic Neural Search & Memory (`org.xerj.node` managed `launchd`, `xerj v1.0.0-rc.105` on `:9200` — Adopted Directly under Quality & SOTA-Only Evaluation Policy, Decision D3 `2026-12-02`):** Runs in-process Candle neural embeddings using host-configured Hugging Face Hub override **`thenlper/gte-small`** *(mutable Hub model ID unless pinned to a specific commit SHA; `BertModel`, `384`-dim mean-pooling + L2 normalization, no query prefix—matching XERJ `memory_api.rs`'s hardcoded `384`-dim `/_memory/{ns}` constraint while upgrading BEIR/MTEB retrieval by **+7.5 nDCG@10** over `all-MiniLM-L6-v2` and avoiding CLS/projection mismatches)*. **Technical Compatibility & Egress Controls (`v1.0.0-rc.105` @ `7ba0069e4e48a1de64e81a39801f4061e472bcfb`, `2026-11-23`; `104` `v1.0.0-rc.*` pre-release tags, no stable `v1.0.0` release):** (a) **Quality-Only Adoption & Index Format Compatibility:** Under owner Decision D3 (`2026-12-02`), upstream tool/repo evaluation and adoption audits are based strictly on engineering quality and SOTA-ness of the repo itself, with **zero unneeded license friction** and no opt-in license env gate (prebuilt `v1.0.0-rc.105` release binary is adopted directly with zero license hold). Purely technical compatibility fact: prebuilt release binaries since `v1.0.0-rc.101` bundle model crates (`xerj-infer`, `xerj-serve`, `xerj-exec`) using index format 4/5, whereas a public-source (`nix`) build writes index format 3 and refuses format-4/format-5 directories—so source and release builds are **not interchangeable** across index rebuilds; (b) **Default-On Feedback Egress (Privacy/Security Control):** `v1.0.0-rc.105` enables agent field-report feedback by default (opening a GitHub PR via local `gh` identity or POSTing to `xerj.org`), so the `L7` adapter boundary MUST pin **`xerj mcp --disable-feedback`** or **`XERJ_DISABLE_FEEDBACK=true`** (host `mcp_config.json` opt-out is owner-owned); (c) **MCP Protocol Version:** `xerj mcp` echoes the client's negotiated version over stdio and defaults to `2025-06-18` over `--http`.
   - **Dual-Host Tier-B Local Embedding Plane (`Ollama v0.40.19`):** Dedicated exclusively to SOTA local RAG/retrieval corpora & offline `skillevaluator` Tier-2 deduplication (zero local coding spillover): locally imported custom GGUF Ollama tag **`nemotron-3.5-embed:8b-q8_0`** *(not an official `/library/` Ollama registry model; `8.5 GB`, `4096`-dim, `#1 RTEB-16 = 78.46`, MMTEB Retrieval `75.45`)* paired with Apple Silicon MLX **`embeddinggemma-2:740m-mxfp8`** (`1.4 GB`, Apache-2.0, `768`-dim multimodal text+image+VisDoc, MTEB Code `78.68`) and remote CUDA **`embeddinggemma-2:740m-q8_0`** (`768`-dim Apache-2.0), all verified live `200 OK` on `/v1/embeddings` (zero community Ollama rerankers since Ollama `0.40.19` lacks native `/api/rerank` and official `/library/` rerankers).
   - **AST / Call-Graph & ADR Index (`codebase-memory-mcp 0.12.1`):** Provisioned on macOS via `mise`'s GitHub release backend (noting the PyPI wheel is a `16 KB` downloader shim that fetches the compiled binary) across global coding harnesses (`AGY`, `Claude Code`, `Codex`, `OpenCode`, `Gemini CLI`, `Pi`) for tree-sitter AST/call-graph + `manage_adr` queries (`17` MCP tools including `search_graph`, `trace_path`, and `manage_adr`, which stores one index document per project). **Open Upstream Issue `#2530`:** open investigation reported on `0.11.0` with `19–38 s` macOS stdio `initialize` latency (not measured on `0.12.1`; exceeding standard `30 s` MCP client timeouts, while daemon startup fixes such as PR `#1767` remain unreleased on `main`), so fall back cleanly to `xerj` / direct reads when connect times out.
   - **Strict Global / Project Separation (Layer-A Isolation):** Global `:9200` XERJ and global MCP configs stay strictly domain-agnostic (`0` domain-specific workspace indices or domain MCPs globally); domain-specific corpora run exclusively inside isolated project-scoped indices/ports.
   - **Bi-Temporal Graph, Entity & Scale-Out Vector Watch Triggers (Zero Custom RAG Wrappers):** Adopt-on-trigger pinned registry upstreams over MCP without building bespoke RAG/memory servers: **`graphiti-core==0.32.1`** (`Apache-2.0`, trigger: `>100` evolving entities requiring auditable `t_valid`/`t_invalid` succession; [arXiv:2501.13956](https://arxiv.org/html/2501.13956v1)); **`letta==0.34.12`** (`Apache-2.0`, trigger: autonomous background workers requiring sleep-time MemFS consolidation); **`mem0ai==2.2.1`** (`Apache-2.0`, trigger: multi-user cross-session preference memory; [arXiv:2504.19413](https://arxiv.org/abs/2504.19413)); plus **reviewed `WATCH` candidates** (not in the 65-entry active clean-install registry): **`lancedb`** *(reviewed `0.41.0`, `Apache-2.0`; trigger: local multimodal Arrow/Lance corpora outgrowing single-node JSONL/XERJ)* and **`qdrant-client`** *(reviewed `1.20.0`, `Apache-2.0`; trigger: multi-tenant distributed vector filtering exceeding single-node embedded stores)*.

**Repository retrieval decision (2026-12-03).** Use `codebase-memory-mcp 0.12.1` for symbols and relationships and `xerj v1.0.0-rc.105` for locally indexed passages. Verify cited lines against the checkout. Keep feedback disabled for local-only retrieval and use local embeddings without a remote reranker. Keep project corpora in the owning project. [Local index and feedback boundary](../clean-install-registry.md)

**Hold hosted code search.** The project `dzhng/jevgrep` publishes `@dzhng/jevgrep@0.8.5`. The unscoped npm package `jevgrep@0.6.1` belongs to a different project. The scoped client sends eligible source to the selected service. Consider a pilot only for an approved corpus where cold, unindexed search has demonstrated value and the project owner permits the destination and scoped API credential. Compare the same queries against the local tools, measuring relevant files found, citation accuracy, cold and warm latency, total paid requests and bytes disclosed. These paired results are missing. [Scoped package](https://registry.npmjs.org/@dzhng%2Fjevgrep/0.8.5) · [Unscoped package](https://registry.npmjs.org/jevgrep/0.6.1) · [Upstream source-selection policy](https://github.com/dzhng/jevgrep/blob/v0.8.5/apps/cli/README.md)

**Hold GPT Researcher as a workstation dependency.** Version 0.17.0 includes `gpt_researcher.context.jev_filter.JevContextCompressor`. It scores scraped chunks through a provider and defaults to a floating model alias. The module supplies no provenance for a standalone “Jev filter” package. A local lexical baseline can filter candidates before any separately approved reranking. Any comparison must identify the model, credentials, corpus and egress. Treat retrieved web text as untrusted data. [Released Python package](https://pypi.org/project/gpt-researcher/0.17.0/) · [Tagged compressor](https://github.com/assafelovic/gpt-researcher/blob/597a99e2ef879606229754ec0d575a89eb587464/gpt_researcher/context/jev_filter.py)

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
* The December 5 comparison used the complete directory tree for each external skill and the installed `SKILL.md` blob for each Orca stub. The three stub blobs match both `v1.4.288` and `v1.4.290`; the Mac source pin remains `v1.4.288`. [Orca v1.4.290 source](https://github.com/stablyai/orca/tree/5c2e28d1e17ae3f61c89ba78c667e685485e3dab/skills)

| Installed global skill and pinned source | Compared object | Git object ID |
| --- | --- | --- |
| [security-audit](https://github.com/cloudflare/security-audit-skill/tree/c1c8a8c1471069fb0e188eeaff69b8e8db6564a8/skills/security-audit) | Skill directory tree | `ccbc33ed119b28c3ef7b44a7e2081ab191ad63af` |
| [receiving-code-review](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7/skills/receiving-code-review) | Skill directory tree | `b5e154fc3ec7a6a0b1e710eebacc2168620cc428` |
| [requesting-code-review](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7/skills/requesting-code-review) | Skill directory tree | `f4a6749898702895ea4fd57c7f186cf43205b99a` |
| [systematic-debugging](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7/skills/systematic-debugging) | Skill directory tree | `774f23e27e35cb0a89ede39156e7b079fbb84190` |
| [test-driven-development](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7/skills/test-driven-development) | Skill directory tree | `847144cf0824095922c0d4875648b9fa74877e1a` |
| [verification-before-completion](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7/skills/verification-before-completion) | Skill directory tree | `a4cb0b69aaefeab540947a7f1642bdaad810e37a` |
| [orca-cli](https://github.com/stablyai/orca/blob/ef8cac5d3286ccdee82a25714860b2834288699a/skills/orca-cli/SKILL.md) | Installed `SKILL.md` blob | `c7b269ecbec8476d73228f74125bfc1f994bac38` |
| [orca-computer-use](https://github.com/stablyai/orca/blob/ef8cac5d3286ccdee82a25714860b2834288699a/skills/orca-computer-use/SKILL.md) | Installed `SKILL.md` blob | `7053c35895cd02d0971cf1f47a219abd9b614648` |
| [orchestration](https://github.com/stablyai/orca/blob/ef8cac5d3286ccdee82a25714860b2834288699a/skills/orchestration/SKILL.md) | Installed `SKILL.md` blob | `45f51b3cfc83c2ad4e90912fb619e10f5fac9723` |

* [Google Antigravity `/learn` Docs](https://antigravity.google/docs/commands/learn) | [codebase-memory-mcp](https://github.com/DeusData/codebase-memory-mcp) | [XERJ](https://github.com/xerj-org/xerj/releases/tag/v1.0.0-rc.105)
* Repository Guides: [`docs/compounding-flywheel.md`](../compounding-flywheel.md), [`docs/convergence-stack.md`](../convergence-stack.md), [`docs/clean-install-registry.md`](../clean-install-registry.md)
