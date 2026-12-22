---
id: ADR-0001
layer: META
status: accepted
date: 2026-12-02
decision-makers: SOTA Convergence Swarm (Verified 2026-12-13)
consulted: [sota-ecosystem, cross-session, changelogs, best-practices]
informed: [verifier, coordinator]
---

# ADR-0001: Bounded 12-ADR MADR 4.0.0 Governance, Zero-Self-Invention Gate & Cryptographic Convergence Manifest

## Context and Problem Statement

AI-native software engineering platforms (such as Google Antigravity spanning App 2.0, CLI, IDE, 7 IDE extensions, and Python SDK) evolve at weekly cadence alongside rapid open-protocol shifts (MCP `2026-07-28`, A2A v1.0, ACP v2 Preview, AAIF Agent Skills). Without a machine-verifiable Architectural Knowledge Management (AKM) system, engineering teams suffer three compounding pathologies: (1) **ADR sprawl and context rot** when hundreds of unindexed or contradictory records accumulate, (2) **custom self-invention drift** when engineers or agents hand-roll duplicate orchestration loops, memory stores, or eval harnesses instead of adopting pinned upstream tools, and (3) **silent specification decay** when prose documentation drifts away from live packages, security gates, and sunset calendars (e.g., `2026-11-30` model removals). How should we govern architectural decisions, layer boundaries, upstream installation pins, and research saturation across all 11 layers (`L0`–`L10`)?

## Decision Drivers

* Enforce a strictly disjoint 11-layer convergence stack (`L0`–`L10`) with **zero functional overlap** and **zero unowned gaps**.
* Prevent ADR sprawl and token bloat (consistent with ETH Zurich `arXiv:2602.11988` minimal-context evidence and AGY's `20,000`-token aggregate rules budget).
* Mechanically enforce the **Upstream-Only, Native-First Thin Layer** doctrine via an unambiguous falsification gate rather than subjective prose guidelines.
* Evaluate and audit upstream tools and repositories strictly on the **engineering quality and SOTA-ness of the repo itself**—with zero unneeded license-gating friction (owner Decision D3, `2026-12-02`)—while strictly preserving real security, supply-chain, secret-hygiene, and ToS controls (`L8`/`ADR-0006`/`ADR-0007`/`ADR-0010`).
* Convert architectural decisions from passive Markdown into **executable Evolutionary Architecture fitness functions** (MADR 4.0 confirmation checks) backed by cryptographic SHA-256 tamper detection.
* Keep ADRs first-class queryable for both human engineers (via static docs-as-code portal) and AI agents (via AST/hybrid-search MCP servers).

## Considered Options

* **Option 1 (Chosen): Bounded 12-ADR MADR 4.0.0 Set (`META` + 1:1 `L0`–`L10` Bijection) + 5-Question Zero-Self-Invention Gate + SHA-256 Sealed Convergence Manifest (`v3.4.6`, Schema `2.3.0`) + Zensical / `codebase-memory-mcp` / `XERJ` Indexing.**
* **Option 2: Unbounded Per-Feature Nygard ADRs in Git without Manifest Sealing or Automated Fitness Gates.**
* **Option 3: Informal Wiki / Technical Design Docs / Chat Transcripts Only (No Formal ADR Log).**
* **Option 4: Custom Proprietary Governance Service / Database Portal Built In-House.**

## Decision Outcome

Chosen option: **"Option 1: Bounded 12-ADR MADR 4.0.0 Set (`META` + 1:1 `L0`–`L10` Bijection) + 5-Question Zero-Self-Invention Gate + SHA-256 Sealed Convergence Manifest (`v3.4.6`, Schema `2.3.0`)"**, because it is the only option that pairs standardized MADR 4.0.0 human legibility with deterministic 18-gate drift-detection verification (`scripts/verify_manifest.py`, scanning explicit non-secret file allowlists only), prevents ADR sprawl by capping core platform records at exactly 12 (`ADR-0001` `META` + `ADR-0002`..`ADR-0012` <-> `L0`..`L10`, enforced by disk-set equality in Gate `[11]`), and enforces programmatic SLOC caps in Gate `[15]` (thin-adapter hook scripts `<= 220` SLOC and `/run-workflow` scripts `<= 300` SLOC, explicitly distinct from scoped stdlib governance verifiers `scripts/audit_ecosystem_hygiene.py <= 800` SLOC and `scripts/verify_manifest.py <= 2500` SLOC), zero-sunset pins, and zero-wrapper drift automatically in CI.

**2026-12-21 META Living ADR Amendment (Wave 137 Cooled `L7`/`L10` Parity):**
- **Date:** `2026-12-21`
- **Evidence:** Live GitHub/PyPI release cooling checks (`2026-12-21T23:30Z`): `DeusData/codebase-memory-mcp v0.13.0` (`2026-12-09T20:37:26Z`, `12.12d`, MIT), `xerj-org/xerj v1.0.0-rc.107` (`2026-12-13T01:20:36Z`, `8.92d`, commit `aaaebb6d45e61eed8086aac099945d7e6f276c65`, Apache-2.0), and `zensical 0.1.6` (`2026-12-08T16:19:27Z`, `13.30d`, MIT, already promoted in `pyproject.toml` via commit `81e7501`).
- **Consequence:** Synchronizes `UPSTREAM.md`, `manifest/compounding_manifest.v2.json`, workflows, docs, and `tests/test_manifest_v2.py` to those `>= 7d` cooled pins while keeping `N=12` ADRs bounded and holding `< 7d` releases (`skillevaluator 1.5.0`, `inspect-ai 0.3.298`, `pydantic-ai 2.82/2.83`, `ty 1.5.0`, `ruff 0.17.8`, `uv 0.14.0`, `fnox 1.54.0`, `prek 0.6.2`) for their dated cooling windows. Prior states remain traceable in Git.
- **Revisit condition:** Amend in place when the next `>= 7d` cooled Layer-A pin batch clears or `xerj` reaches GA.

**2026-12-19 META Living ADR Amendment (Artifact admission):**
- **Date:** `2026-12-19`
- **Evidence:** Decision D3 evaluated project quality. The public XERJ tree and Claude Python source have narrower scope than their distributions.
- **Consequence:** Record source, build inputs, enabled features and runtime approval separately. Apply all five questions, three verified OSI comparisons and measured non-duplication before adding machinery. Prior states remain traceable in Git.
- **Revisit condition:** Artifact scope or build provenance changes.

**2026-12-19 META Living ADR Amendment (Grand Reset Layer-A Harness SSOT — Cooled Pins, Sole Zero-Self-Invention Rule & Marimo Delete-to-Add):**
- **Date:** `2026-12-19`
- **Evidence:** Live primary-source registry verification at `2026-12-19T02:58Z` (`>= 7d` cooldown, `0` yanks, OSI SPDX): `inspect-ai==0.3.297` (`9.25d`, `MIT`; fixes `GHSA-842h-2m37-r4xw`; `0.3.298` held `2.47d`), `pydantic-ai==2.81.0` (`7.26d`, `MIT`; `2.82.0` held `2.17d`), `skillevaluator==1.4.0` (`7.83d`, `Apache-2.0`; `1.5.0` held `2.96d`), `ty==1.4.0` (`8.23d`, `MIT`; `1.5.0` held `1.69d`), `ruff==0.17.7` (`8.44d`, `MIT`; `0.17.8` held `1.41d`), `uv==0.13.14` (`8.51d`, `MIT OR Apache-2.0`; `0.14.0` held `1.17d`; `setup-uv v10.4.2` pinned via Astral `x86_64-unknown-linux-gnu` SHA-256 `7102a7a85acbd33cd847451ead0b1e955ce28029e17ddb6bcc2bbc35f8fa2595`), `@modelcontextprotocol/server@2.5.0` & `@modelcontextprotocol/client@2.5.0` (`10.47d`, `Apache-2.0`; `2.6.0` held `1.34d`). Evaluated `>= 3` OSI `L9` eval-core candidates (Promptfoo `MIT` `0.127.0`, Inspect AI `MIT` `0.3.297`, DSPy `MIT` `3.5.0`/GEPA, SkillEvaluator `Apache-2.0` `1.4.0`, Marimo `Apache-2.0` `0.26.1`) — Marimo is redundant for Layer-A eval gating and overlaps Layer-B dashboards.
- **Consequence:** Codifies in place without minting `ADR-0013` (prior states remain traceable in Git): (1) **Sole Zero-Self-Invention Rule:** every custom thin-adapter hook script MUST stay **`<= 220` SLOC**, `/run-workflow` scripts **`<= 300` SLOC** (e.g., `workflows/sota_convergence_audit.py` = `286/300` SLOC), and explicitly scoped stdlib governance verifiers (`scripts/audit_ecosystem_hygiene.py <= 800` SLOC, `scripts/verify_manifest.py <= 2500` SLOC) enforced programmatically in Gate `[15]`, AND every governed custom adapter MUST empirically falsify **`>= 3` verified OSI upstream candidates** inside the owning bounded MADR 4.0.0 ADR (`ADR-0001..0012`); (2) **Delete-to-Add (`37 -> 36` pins):** retires/demotes `Marimo` from Layer-A `L9` eval core (`ADR-0011`), keeping `Promptfoo 0.127.0 + Inspect AI 0.3.297 + DSPy 3.5.0/GEPA + SkillEvaluator 1.4.0` as the sole pure-upstream `L9` eval core and deferring `L10` dashboards strictly to Layer-B FINOS/OpenBB/Perspective/Grafana; and (3) preserves `ADR-0002` Layer-A domain neutrality (`dependencies = []`).
- **Revisit condition:** Amend in place when any held release (`inspect-ai 0.3.298`, `pydantic-ai 2.82.0`, `skillevaluator 1.5.0`, `ty 1.5.0`, `ruff 0.17.8`, `uv 0.14.0`, `@modelcontextprotocol/* 2.6.0`) clears 7-day cooldown with zero yanks and verified gate parity.

**2026-12-18 META Living ADR Amendment (Wave B Reconciliation — `sota-research-convergence` P1 Fix F1, Mac `ADR-0004` Loopback Alignment & Codex Inventory / Antigravity Date Precision):**
- **Date:** `2026-12-18`
- **Evidence:** Wave B reconciliation wave on clean signed base `c6f68301` (`Item 473` / `Item 483` / `Item 519` / `Item 506` / `Item 513` / `Item 500`): canonical domain-neutral `plugins/agy-sota-practice/skills/sota-research-convergence/SKILL.md` + `evals/evals.json` (`agy-sota-practice v3.6.0`), `make sync-plugin` `8/8` byte parity (`pre_tool_fail_closed.py` `182/220` SLOC), `scripts/verify_manifest.py --verify` (`18/18` x2), and `bash scripts/check.sh` (`15/15` zero-skip across `5/5` repository skills).
- **Consequence:** Codifies Wave B Layer-A governance precision in place without minting `ADR-0013` (prior states remain traceable in Git): (1) **Mandatory `>= 3` OSI Upstream Falsification Gate (P1 Fix F1 via `sota-research-convergence`):** before proposing or authoring any new framework, runner, evaluator, adapter, or workflow, contributors MUST check `UPSTREAM.md` + `upstream-map.toml`, compare at least three (`>= 3`) verified OSI-licensed upstream candidates from primary sources, and document empirical falsification inside the owning bounded MADR 4.0.0 ADR (`ADR-0001..0012`), forbidding custom shims over maintained upstreams and unverified claims; (2) **Mac `ADR-0004` Loopback Gateway Reconciliation (`473/e22918`):** supersedes stale `2026-12-13` WSL-only loopback wording for active Lane-2 `banked_api` routing, aligning with `seathatflowsinourveins/mac-sota-ecosystem` `ADR-0004` (permitting a qualified API-key-only loopback choice alongside direct official provider SDK use while preserving Lane-1 native interactive OAuth login and `MAC_BROKER_PORTS=0`); and (3) **Inventory & Evidence Precision (`473/e23008`, `483/e22959`, `483/e22897`):** reconciles the Codex manifest entry with `ASTRA-SOTA-ORCHESTRATOR` in Mac inventory, preserves `REVIEW.md` `"NOT"` (`claude-opus-5-5` unthrottled by Fable `<= 50%` cap) as an explicit negative regression test, corrects all six remaining stale `2026-11-30` Antigravity App `2.40.1` dates to `2026-12-14` while preserving Pi host `1.9.0` vs. retained `1.7.0` pin distinction, and reconciles `ADR-0011` Arize Phoenix exclusion with Owner Decision D3.
- **Revisit condition:** Amend in place when the next coordinated lockfile promotion wave advances held PyPI pins (`inspect-ai==0.3.297`, `ty==1.4.0`, `skillevaluator==1.4.0`) or when `sota-research-convergence` / `ADR-0001` falsification thresholds evolve.

**2026-12-16 META Living ADR Amendment (Wave 26 Final SOTA Frameworks, Native CLI Workflows & Layer-A Boundary Convergence):**
- **Date:** `2026-12-16`
- **Evidence:** Wave 26 cross-plane convergence audit paired with live macOS CLI verification (`claude --version` -> `2.1.348 (Claude Code)`, `codex --version` -> `codex-cli 0.177.3` [`codex review --help` + `codex features list` confirming `multi_agent_v2`, `goals`, and `memories` `stable` `true`], `agy --version` -> `1.5.30`, `orca --version` -> `1.4.308`), canonical repo `REVIEW.md`, `bash scripts/check.sh` (`15/15` zero-skip), and `zizmor --strict-collection --offline --persona=pedantic .` (`0` findings).
- **Consequence:** Seals the final Wave 26 Layer-A convergence state in place across the bounded `12/12` ADR bijection (`0` `ADR-0013` and `0` diff lines under `plugins/agy-sota-practice/`) while keeping prior states traceable in Git: (1) **Native CLI Workflows as First-Class Governance** across Claude Code `2.1.348` (`/code-review` & `/eval-builder` historical-PR eval slash/plugin workflows paired with `claude agents`), Codex CLI `0.177.3` (`gpt-6.3-astra` `xhigh`/`persistent`, `codex review`, `multi_agent_v2`, `goals`, `memories`), AGY `1.5.30` (`/swarm` + opposite-family verification), and Orca `1.4.308`; (2) **Frontier-Only Model Routing & Legacy Elimination** (`gpt-6.3-astra`, unthrottled `claude-opus-5-5`, `claude-fable-5-2` alone `<= 50%` Fable weekly cap per `Mac 519/e21282`, `gemini-4-neon`/`carbon`/`hydrogen`, `gemini-embedding-2` benchmark watch; zero active Mac/Layer-A legacy `gemini-2.5*`, `gpt-6.2*`, `claude-4*`, or `OMC`/`OMX`/`OMO`/`OpenClaw`/`Ruflo`/`BMAD-METHOD` slots — declared Mac Cycles `#1`–`#4` target `gpt-6.3-astra` / `claude-fable-5-2` / `gemini-4-neon-xhigh` [with `2026-12-05` Mac readback recording zero automations under those declared names], and remote Noesis Cycles `#5`/`#6` `ad014647`/`f0fcdd87` are marked `queued_noesis` with `gpt-6.3-astra` as the declared Wave 26 provisioning target pending fresh WSL-owner rollover/readback over the `2026-12-05` `gpt-6.2-*` readback); and (3) **Strict Layer-A Domain Neutrality (`ADR-0002`)** keeping upstream Layer-A runtime pins cleanly converged (`PydanticAI 2.79.0 + DBOS 3.7.0`, `Inspect AI 0.3.292`, `Promptfoo 0.127.0`, `Marimo 0.26.1`, OTel `gen_ai.provider.name`, `uv`/`ruff`/`ty`/`prek`/`ast-grep`/`gitleaks`/`zizmor`) while documenting downstream Layer-B consumers (`seathatflowsinourveins/noesis`: `NautilusTrader`, `FINOS OpenBB`) strictly as reference-only downstream packs outside Layer-A `pyproject.toml` (`dependencies = []`).
- **Revisit condition:** Amend in place when live workstation CLIs advance, when held PyPI pins (`inspect-ai==0.3.297`, `ty==1.4.0`, `skillevaluator==1.4.0`) clear 7-day cooldown, or when new Layer-A architectural invariants supersede Wave 26 targets.

**2026-12-13 META Living ADR Amendment (Cross-Repo ADR Qualification, Eligible Layer-A Bot Parity & Gate `[11]` ADR-Bypass Hardening — Item 473):**
- **Date:** `2026-12-13`
- **Evidence:** Owner `2026-12-13 09:43 EST` standing governance directive, Sunday Opening `478` cross-plane governance sync (`Item 473`, signed base `ea5f9a76`), and deterministic Gate `[11]` disk-set and Markdown-aware heading counterexample tests (`tests/test_manifest_v2.py`).
- **Consequence:** Hardens cross-repo Layer-A governance precision, eligible-bot instruction parity, and Gate `[11]` structural enforcement in place without minting `ADR-0013` (prior states remain traceable in Git): (1) **Repository-Qualified Cross-Repo ADR References** — every cross-repo Layer-A governance document MUST qualify ADR identifiers by owning repository, explicitly distinguishing **`seathatflowsinourveins/agy-sota-convergence` `ADR-0001..0012`** from **`seathatflowsinourveins/mac-sota-ecosystem` `ADR-0001..0008`** so overlapping ADR numbers cannot be conflated across repositories; (2) **Effective Runtime Instruction Parity for Eligible Layer-A Bots** — standing Layer-A governance applies consistently across eligible Layer-A bots (**`MAC MASter`**, **`UPSTREAM-CONVERGER`**, **`MAC-CI-SEC`**, **`MAC-RELEASE-HYGIENE`**) while strictly excluding isolated domain, studio, and private-vault homes (preserving `seathatflowsinourveins/agy-sota-convergence` `ADR-0002` Mac domain neutrality, `MAC_BROKER_PORTS=0`, and zero local OTel listeners on Mac, with WSL OmniRoute `:20128` staying strictly WSL-side *[2026-12-18 Reconciliation: superseded for active Lane-2 `banked_api` routing by the `2026-12-14` Owner Directive and `seathatflowsinourveins/mac-sota-ecosystem` `ADR-0004`, which permit a qualified API-key-only loopback choice alongside direct official provider SDK use while preserving Lane-1 native interactive login and `MAC_BROKER_PORTS=0`]*); and (3) **Gate `[11]` ADR-Bypass Hardening** — `scripts/verify_manifest.py` enforces a recursive case-insensitive `*.md` disk-set scan under `docs/adrs/` (excluding only `docs/adrs/CATALOG.md`, failing closed with exact repo-relative paths on lowercase/mixed-case `adr-*.md`, nested `docs/adrs/<subdir>/.../*.md`, and stray/uncatalogued non-`ADR-` Markdown files) alongside pure-stdlib Markdown-aware H1 / 9-heading extraction that ignores headings inside backtick/tilde fenced code blocks, 4-space/tab indented code blocks, and single-line/multi-line HTML comments.
- **Revisit condition:** Amend in place if the eligible Layer-A bot roster changes, if additional companion repositories introduce overlapping ADR numbering series, or if MADR 4.0.0 structural verification contracts evolve.

**2026-12-13 META Living ADR Amendment (Repository Authority, Activation-vs-Discovery Separation & Missing-Plugin Rollback Gate):**
- **Date:** `2026-12-13`
- **Evidence:** Archived multi-runtime skill-selection matrix `codex_skill_selection_20261212.md` (`sha256:7224108ba8c70b118ca624e400456c69b97939258b2c6d0fe5c9a1a62f16c5d8`; `24/24` files matched upstream `obra/superpowers` `v7.0.2` vs `v7.1.0` blobs with `4/12` differing pairs; offline `0.177.3` `debug prompt-input` negative controls), archived activation-collision counterexample `item444_which_skill_ran_20261213.md` (`sha256:ad7b0e7f6ece7e5eafc5e93915cd1e7ed12dd7f784e2aa6dc5076d271f6410cc`; two overlapping names advertised by dual sources while four cached names remained absent from conversation availability), and `Item 444` signed baseline `aa4c02c8cf17a4a5cf6e1309d48f870668313c1d`.
- **Consequence:** Establishes **Repository Authority** as the top architectural rule in place (prior states remain traceable in Git): **Actual Current State (Observed)** — signed repository revisions, owning accepted MADR 4.0.0 ADRs, and deterministic tests outrank local caches, selector inventories, provider labels, and duplicate names. All cross-plane governance and verification receipts MUST strictly separate four distinct evidentiary layers: **(1) provenance** (signed Git revision and exact blob SHA-256), **(2) installation / discovery** (selector inventory or disk presence), **(3) invocation / activation** (recording **`unreported_by_runtime`** whenever a runtime does not emit an activation signal—never inferring execution from discovery lists, provider labels, or matching names), and **(4) useful output** (verified native execution result and test/gate evidence). Extending `delete_to_add_policy`, all `5` shared `~/.agents/skills/` Superpowers directories stay preserved for Antigravity and Claude Code, cached-version `7.0.2` path filters and qualified `superpowers:*` hiding (`4` hidden names referenced by retained skills) are rejected, and any future skill-consolidation or shared-directory exclusion MUST pass a **plugin-absent negative control** and **tested rollback** before adoption (cross-linked with [`ADR-0009`](ADR-0009-L7-tri-layer-compounding-memory.md)). **Planned Target (Unshipped)** — parent and child role/skill assignments record their immutable source, any runtime-reported origin (`unreported_by_runtime` otherwise), a concrete operational constraint, and verified output on the assigned signed revision before any promotion.
- **Revisit condition:** Amend in place if runtimes expose verified non-redacted skill/role activation telemetry, if an approved pinned plugin profile passes the plugin-absent negative control and rollback gate for skill consolidation, or if the owner revises Repository Authority governance.

**2026-12-12 META Living ADR Amendment (4-Part Rule Traceability & Delete-to-Add Replacement/Rollback Proof):**
- **Date:** `2026-12-12`
- **Evidence:** Bounded 12-ADR MADR 4.0.0 semantic convergence audit (`Item 431`, signed baseline `d367e1cab8f90563957e62be1bf633452fe106b0`, `12/12` ADRs already MADR 4.0.0 compliant with `0` format-conversion churn and `0` `ADR-0013`), mutation-verified counterexample unit tests (`tests/test_manifest_v2.py`, `tests/test_v11_templates_and_consumers.py`), and `bash scripts/check.sh` (`15/15` zero-skip local gates).
- **Consequence:** Separates **Actual Current State (Observed)** from **Planned Target (Unshipped)** and hardens the Layer-A governance contract in place (prior states remain traceable in Git): **Actual Current State (Observed)** — every retained Layer-A rule MUST trace across **4 mandatory parts**: (1) a **verified primary upstream source** (official specification, signed release, or sealed receipt), (2) a **pinned implementation** (`UPSTREAM.md`, `upstream-map.toml`, `mise.toml`, `pyproject.toml`, or stdlib gate), (3) a **bounded MADR 4.0.0 decision** within the fixed `1..12` ADR bijection (`ADR-0001`..`ADR-0012`, `0` `ADR-0013`), and (4) a **repeatable counterexample test** (deterministic positive + negative/mutated control proving enforcement fails when an invariant breaks). Under `delete_to_add_policy`, redundant components, overlapping prose, or superseded shims are removed **only after proving their canonical replacement and rollback path** (Git revision/revert or pinned fallback verified before removal). **Planned Target (Unshipped)** — downstream consumer repositories adopting this Layer-A charter inherit the same 4-part traceability rule and replacement/rollback proof discipline during their own bounded ADR convergence waves without introducing un-converged tools or Layer-A domain bleed (`ADR-0002`).
- **Revisit condition:** Amend in place when any retained Layer-A rule lacks one of the 4 traceability links, when a newly discovered failure class requires an additional deterministic counterexample test, or when the owner revises the bounded 12-ADR profile or `delete_to_add_policy` replacement/rollback proof contract.

**Living ADR Amendment Rule, V1.1 Convergence & 2026-12-09 Tier-0 SOTA Upstream Convergence Constitutional Amendment (In-Place):**
- **Date:** `2026-12-09`
- **Evidence:** Owner `2026-12-08` 23:38 EST constitutional directive (`windows native ORCA MASTER`), Cross-Plane SOTA Charter propagation (`2026-12-08`), and prior `2026-12-06` V1.1 convergence receipts (`tests/test_v11_templates_and_consumers.py`, `0` duplicate `SOUL`/`AGENTS` templates, `AGENTS.md <= 45L / <= 1,600c`, `bash scripts/check.sh` `15/15` zero-skip local gates).
- **Consequence:** Codifies six constitutional governance invariants in place without minting `ADR-0013` (prior states remain traceable in Git): (0) **TIER-0 RULE — SOTA Upstream Convergence Always:** always converge on verified OSI upstream SOTA libraries, frameworks, data feeds, and workflows first with zero custom shims, zero ad-hoc reinvention, zero fake-green shortcuts, and strict Delete-to-Add (Harbor retired/removed), preserving `MAC_BROKER_PORTS=0`, domain isolation (`ADR-0002`), and zero raw secrets; (1) **Upstream-First Autonomous Resolution** — resolve upstream-first autonomously with zero routine owner questioning, reserving only irreducible human gates (login/credentials, real-capital LIVE orders, destructive restarts, OS UAC, physical consent) for the owner; (2) **Living ADR Amendment Rule & Delete-to-Add Zero Bloat** — amend the owning ADR in place with four mandatory fields (**Date**, **Evidence**, **Consequence**, **Revisit condition**) and replace overlap/redundant prose or templates rather than appending bloat (`delete_to_add_policy`); (3) **Strict Anti-False-Green Empirical Grading** — require fresh verbatim gate/command output before any completion claim and never treat partial or unverified runs as green; (4) **One-Tool-Per-Job V1.1 Doctrine** — bind optional consumers (`templates/consumers/`) to exact pins outside main installs (`pyproject.toml` `dependencies = []`); and (5) **Short Root `AGENTS.md` Pointer & Canonical Templates** — keep root `AGENTS.md <= 45L / <= 1,600c` pointing to single canonical `templates/SOUL.template.md` and `templates/AGENTS.template.md`.
- **Revisit condition:** Amend in place when any pinned upstream clears cooldown with verified consumer evidence, when an overlapping template or optional package triggers retirement, when an AGY/AAIF customization-budget change takes effect, or when the `2026-12-08`/`2026-12-10` Cross-Plane SOTA Charter (irreducible human-gate boundaries, anti-false-green verification doctrine, or Tier-0 convergence invariants) is revised by the owner.

### Consequences

* Good, because every architectural layer (`L0`–`L10`) has **exactly one** authoritative MADR 4.0.0 ADR whose byte-level SHA-256 digest is sealed inside `manifest/compounding_manifest.v2.json` and checked against the exact `docs/adrs/ADR-*.md` disk set in Gate `[11]`, making silent drift, rogue `ADR-0013` creation, or unauthorized edits fail CI immediately (`exit 1`).
* Good, because the **5-Question Zero-Self-Invention Falsification Gate** (Upstream Existence, Thin-Adapter SLOC Ratchet vs. Scoped Governance Verifiers, Pin/Provenance, Clean-Install-Without-Fork, Delete-to-Add & Fitness Proof) eliminates subjective debates over custom glue vs. upstream adoption and applies `delete_to_add_policy` to both the upstream registry (`37` consumer-backed pins after pruning `28` zero-consumer entries and adding `actionlint 1.7.12` on `2026-12-05`, re-verified under the Lean `2026-12-06` Layer-A V1 `v1.0.0-20261206` release candidate via `MAC-RELEASE-HYGIENE` `70/e8365`, and retiring standalone `harbor==0.27.0` / `inspect-harbor==1.0.0` on `2026-12-08`) and the governance code itself (zero net governance bloat).
* Good, because Git-checked Markdown files (`docs/adrs/ADR-0001..0012.md`) remain the single source of truth (`SSOT`) rendered directly by `Zensical` (`0.1.6`) and indexed directly by `XERJ` (`v1.0.0-rc.107` Candle neural `thenlper/gte-small`), while `codebase-memory-mcp` (`0.13.0` `manage_adr`) maintains an optional index-stored ADR mirror inside CBM's graph database (separate from Git Markdown).
* Bad, because every legitimate architectural update requires updating the corresponding ADR, syncing pinned versions/hashes, and running `--seal` + double `--verify` before merge.
* Neutral, because historical superseded rationale lives in Git commit history rather than multiplying active ADR files past `N = 12`.

### Confirmation

Compliance is verified deterministically via the stdlib-only 18-gate manifest verifier, bounded ADR inventory check, and Zensical portal validation from the repository root:

```bash
# 1. Run all 18 cryptographic, MADR 4.0.0 bijection, ADR SHA-256 parity, clean-install, saturation, hygiene, upstream parity, portal & native plugin gates (twice)
python3 scripts/verify_manifest.py --verify && python3 scripts/verify_manifest.py --verify

# 2. Verify exact 12-file bounded ADR inventory (docs/adrs/ADR-0001..ADR-0012) and zensical.toml parse
python3 -c '
import pathlib, tomllib
adrs = sorted(p.name for p in pathlib.Path("docs/adrs").glob("ADR-*.md"))
assert len(adrs) == 12, f"Expected 12 ADRs, got {len(adrs)}: {adrs}"
cfg = tomllib.loads(pathlib.Path("zensical.toml").read_text(encoding="utf-8"))
assert "project" in cfg and "nav" in cfg["project"]
print("OK: 12 bounded ADRs & zensical.toml verified")
'

# 3. Verify static portal compiles cleanly when zensical==0.1.6 is provisioned
zensical --version && zensical build --strict

# 4. Verify Living ADR rule, short AGENTS.md pointer, canonical SOUL/AGENTS templates & offline V1.1 consumers
python3 -m unittest tests/test_v11_templates_and_consumers.py -v
```

## Pros and Cons of the Options

### Option 1: Bounded 12-ADR MADR 4.0.0 Set + Zero-Self-Invention Gate + SHA-256 Sealed Manifest (`v3.4.6`, Schema `2.3.0`)

* Good, because MADR 4.0.0 ([Sep 17, 2024](https://github.com/adr/madr/releases/tag/4.0.0)) natively supports machine-parseable YAML frontmatter (`status`, `date`, `decision-makers`, `consulted`, `informed`) and executable confirmation sections.
* Good, because capping the core convergence log at `12` records enforces a strict 1:1 bijection with `L0`–`L10`, eliminating multi-ADR ambiguity and context rot.
* Good, because passing the **5-Question Zero-Self-Invention Gate** is auditable: adopts upstream MADR 4.0.0, upstream `zensical==0.1.6`, upstream `codebase-memory-mcp==0.13.0`, and upstream `xerj` `v1.0.0-rc.107` with only a thin stdlib Python SHA-256 sealer/verifier.
* Bad, because cross-cutting changes touching multiple layers require coordinated updates across the affected layer ADRs and a fresh manifest seal.

### Option 2: Unbounded Per-Feature Nygard ADRs without Manifest Sealing

* Good, because individual PR authors can append new ADRs quickly without touching a central manifest.
* Bad, because unbounded ADR growth creates conflicting historical records that degrade agent retrieval precision and fail to catch silent drift against deprecated models (`2026-11-30`) or protocol sunsets (`SEP-2577`).
* Bad, because without executable confirmation gates and SHA-256 parity checks, ADRs decay into write-only shelfware.

### Option 3: Informal Wiki / Design Docs / Chat Logs Only

* Good, because zero upfront template discipline is required.
* Bad, because point-in-time design docs and external wikis live outside Git, go stale immediately after launch, cannot be cryptographically verified in CI, and leave AI agents repeating rejected architectural dead ends across sessions.

### Option 4: Custom In-House Governance Database & ADR Web Portal

* Good, because custom dashboards could offer bespoke workflows.
* Bad, because it fails **Q1 (Upstream Existence)**, **Q2 (LOC Ratchet)**, and **Q4 (Clean Install Without Fork)** of the Zero-Self-Invention Gate—re-inventing static docs publishing (`zensical`), Git-native MADR 4.0 files, and MCP ADR indexing (`codebase-memory-mcp` `manage_adr`).

## Clean Upstream Installation & Adapter Boundary

All governance, publishing, and agent-indexing tooling is installed strictly from pinned official upstream releases (zero vendoring, zero forks, zero global `pip install` pollution):

| Component | Exact Pinned Version (`2026-11-28`) | Official Clean Install Command | Post-Install Verify Command | Thin-Adapter Boundary |
| :--- | :--- | :--- | :--- | :--- |
| **Zensical** *(MADR 4.0 static portal)* | `0.1.6` (PyPI, `2026-12-08`) | `uv tool install "zensical==0.1.6"` | `zensical --version` | Declarative `zensical.toml` pointing at `docs/` and `docs/adrs/`; zero custom SSG plugins. |
| **codebase-memory-mcp** *(AST graph + index-stored `manage_adr`)* | `0.13.0` (PyPI / GitHub, `2026-12-09`) | `uv tool install "codebase-memory-mcp==0.13.0"` | `codebase-memory-mcp --version` | Mounted declaratively in `mcp_config.json`; Git Markdown remains ADR SSOT while CBM `manage_adr` stores its index mirror. |
| **XERJ** *(hybrid ADR/docs search MCP)* | `v1.0.0-rc.107` (public source only) | Build the reviewed public tree at `aaaebb6d45e61eed8086aac099945d7e6f276c65` under ADR-0009. | Match the build digest and replay retrieval in a fresh format-3 index. | Declarative MCP config with `--disable-feedback` and a pinned model revision. |
| **Manifest Sealer / Verifier** *(stdlib governance verifier)* | JSON Schema Draft 2020-12 & Python 3.12+ stdlib (zero third-party deps) | Checked directly into repository (`scripts/verify_manifest.py`) | `python3 scripts/verify_manifest.py --verify` | Scoped stdlib governance verifier checking schema, bijection, explicit allowlists, hook SLOC caps, and tamper-evident SHA-256 drift seals; zero duplicated runtime framework. |

## More Information

* [MADR 4.0.0 Official Specification](https://adr.github.io/madr/) & [Release 4.0.0 (Sep 17, 2024)](https://github.com/adr/madr/releases/tag/4.0.0)
* [Michael Nygard — Documenting Architecture Decisions (Nov 15, 2011)](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions)
* [Thoughtworks Technology Radar — Lightweight ADRs](https://www.thoughtworks.com/radar/techniques/lightweight-architecture-decision-records) & [Fitness Function-Driven Development](https://www.thoughtworks.com/insights/articles/fitness-function-driven-development)
* [Zensical Docs Engine (`0.1.6`)](https://zensical.org/) | [codebase-memory-mcp (`0.13.0`)](https://github.com/DeusData/codebase-memory-mcp) | [XERJ (`v1.0.0-rc.107`)](https://github.com/xerj-org/xerj/releases/tag/v1.0.0-rc.107)
* Repository Guides: [`docs/adr-and-convergence-practice.md`](../adr-and-convergence-practice.md), [`docs/convergence-stack.md`](../convergence-stack.md), [`docs/clean-install-registry.md`](../clean-install-registry.md), [`docs/manifest-guide.md`](../manifest-guide.md)
