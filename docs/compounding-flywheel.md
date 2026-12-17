# Compounding Flywheel, Self-Improving Harnesses, Anti-Bloat Ratchets & KPIs

**As-of Date:** 2026-12-16

High-velocity AI coding without a gated compounding loop accelerates repository entropy rather than team output. This guide codifies the **7-Stage Compounding Flywheel**, **Probabilistic-to-Deterministic Escalation Ladder**, **Prompt-Cache / Effort Pareto Rules**, **Empirical Failure Counter-Measures**, **Quantitative KPIs**, and **Native Multi-Hours Compounding Cadence (`v3.4.6`)** synchronized 1:1 with `manifest/compounding_manifest.v2.json` (`orca.yaml` remains strictly minimal: 3 required upstream-parsed lifecycle keys `setupAgentStartupPolicy`, `scripts.setup`, `scripts.archive` plus optional Orca `1.4.285` `worktree.sharedDirectories`).

---

## 1. Empirical Grounding (2025–2026 Industry & Research Synthesis)

* **Every Inc. Compound Engineering** ([guide](https://every.to/guides/compound-engineering), [plugin](https://github.com/everyinc/compound-engineering-plugin)): Inverts effort to **80% planning & review / 20% execution** via `Plan -> Work -> Review -> Compound`, writing verified lessons back into durable repo artifacts.
* **OpenAI Harness Engineering** ([Feb 11, 2026](https://openai.com/index/harness-engineering/)): Demonstrated ~1M LOC / ~1,500 PRs with zero manual lines; proved manual Friday "AI slop" cleanup fails to scale and replaced it with mechanical **Golden Principles** (linters/structural tests), **automated entropy GC PRs**, and **doc-gardening agents**.
* **Birgitta Böckeler's Guides & Sensors** ([Apr 2, 2026](https://martinfowler.com/articles/harness-engineering.html), [May 27, 2026](https://martinfowler.com/articles/sensors-for-coding-agents.html)): Partitions `Agent = Model + Harness` into **Guides (feedforward)** vs. **Sensors (feedback)** × **Computational (deterministic)** vs. **Inferential (semantic)**.
* **Anthropic Long-Running Harnesses** ([Nov 26, 2025](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents)) & **AGY `/learn`** ([docs](https://antigravity.google/docs/commands/learn)): Pair atomic progress checkpoints and human-reviewed `learning_proposal.md` diffs that prefer updating existing rules/skills over creating duplicates.
* **Self-Improving Harness Research (Frozen Weights, Evolving Outer Loop):**
  * **SkillsBench** ([arXiv:2602.12670](https://arxiv.org/abs/2602.12670), Feb 13, 2026): Curated skills lift pass rates **+16.6 pp** (`33.9% -> 50.5%` across 87 tasks / 18 configs), while **unverified self-generated skills average −1.3 pp** (dropping up to −11.3 pp).
  * **ETH Zurich `AGENTS.md` Audit** ([arXiv:2602.11988](https://arxiv.org/abs/2602.11988), Feb 12, 2026): Boilerplate repo-overview context files fail to improve task success and inflate inference cost by **>20%**.
  * **ACE** ([arXiv:2510.04618](https://arxiv.org/abs/2510.04618), Oct 6, 2025): Prevents *brevity bias* and *context collapse* via **Generator -> Reflector -> Curator** itemized incremental deltas (`+10.6%` agent benchmarks, `+8.6%` finance).
  * **DSPy + GEPA.** Across six Qwen3 8B tasks, the authors report that GEPA scored higher than GRPO on five and used **up to 35× fewer rollouts** to reach its best prompt (`678` rollouts-to-best-prompt within a `3,593` full `GEPA (+Merge)` rollout budget versus `24,000` for GRPO on IFBench). [GEPA study, Table 1](https://arxiv.org/html/2507.19457v2#S4.T1)
  * **Letta Sleep-Time Compute + MemFS** ([arXiv:2504.13171](https://arxiv.org/abs/2504.13171); [Context Repos, Feb 12, 2026](https://www.letta.com/blog/context-repositories/)): Offline background consolidation into Git-backed Markdown+YAML memory trees.
  * **Evolutionary Harness Search:** **AlphaEvolve** ([arXiv:2506.13131](https://arxiv.org/abs/2506.13131)) / **OpenEvolve** ([GitHub](https://github.com/algorithmicsuperintelligence/openevolve)), **Darwin Gödel Machine** ([arXiv:2505.22954](https://arxiv.org/abs/2505.22954), SWE-bench `20.0% -> 50.0%`), **Hyperagents** ([arXiv:2603.19461](https://arxiv.org/abs/2603.19461)), **Meta-Harness** ([yoonholee.com/meta-harness](https://yoonholee.com/meta-harness/)), **Meta-Skills AI4AI** ([arXiv:2609.38143](https://arxiv.org/abs/2609.38143), `+8.95 pp`), and **Harnesses That Improve Themselves** ([arXiv:2611.22299](https://arxiv.org/abs/2611.22299), Nov 17, 2026).

---

## 2. The Canonical 7-Stage Compounding Flywheel

```mermaid
flowchart LR
    S1["1. Capture (Traces, /learn, Review & CI Fails)"] --> S2["2. Distill (Structured Delta / Proposal)"]
    S2 --> S3["3. Deduplicate & Conflict-Check (Tier 2 + Temporal)"]
    S3 --> S4["4. Evaluate & Gate (Tier 1-3, Inspect AI, Promptfoo [Noesis CI wired])"]
    S4 -- "Reject / Regress" --> S2
    S4 -- "Pass (>=70, 0 HIGH/CRIT, Lift >=+0.05)" --> S5["5. Promote & Escalate (Rule -> Skill -> Hook/AST)"]
    S5 --> S6["6. Consolidate (Sleep-Time / Bi-Temporal Sync)"]
    S6 --> S7["7. Prune & GC Ratchet (Delete-to-Add <=24KB / <=20k tok)"]
    S7 -. "Clean Baseline" .-> S1
```

| Stage | Manifest Key | Mandatory Gate & Anti-Bloat Invariant |
| :--- | :--- | :--- |
| **1. Capture** | `capture` | Record failed-vs-fixed evidence with `t_valid`, commit SHA, and model/harness version; zero secrets logged. |
| **2. Distill** | `distill` | Classify into minimal non-discoverable invariant (`AGENTS.md`/Rule) vs. procedure (`SKILL.md`) vs. hard gate (`Hook`/AST); strip boilerplate repo maps. |
| **3. Deduplicate** | `deduplicate` | Run `skillevaluator similarity-check` (Tier 2 embeddings); patch existing artifacts over creating duplicates; bi-temporally invalidate (`t_invalid`) superseded facts. |
| **4. Evaluate & Gate** | `evaluate_gate` | Require `SkillEvaluator` Tier 1 `>= 70` & `0` HIGH/CRIT, blocking Tier 3 (`skillevaluator validate <skill> --tiers 1,3 --block-on-agent-eval --n-attempts 3` / `publication_status == "pass"`, all 5 dims `>= 0.50` & `skill_lift >= +0.05` with `"expected_skill": null` negative case), `agy plugin validate --strict`, and `promptfoo@0.127.0` CI evaluation *(wired in signed Noesis CI offline echo-replay suite via `noesis#265` / `8bb7ad60`, run `47601896416`, `0` live LLM calls, satisfying the prior `2026-12-09` conditional-keep deadline, plus `LIVE_WIRED_RUNTIME` `40/40 PASS` receipt `b735985c` and Mac `0.127.0` `5/5 PASS`; reference-only in Layer-A, not wired in CI or `check.sh`)*. |
| **5. Promote & Escalate** | `promote_escalate` | **Escalation Ladder:** `Chat -> Minimal Rule -> Progressive Skill -> Fail-Closed PreToolUse Hook / AST Lint / CI Test` (delete superseded prose upon escalation!). |
| **6. Consolidate** | `consolidate_memory` | Reconcile episodic traces into local MCP memory (`xerj` `/_memory/{ns}`) and structural AST/ADR graphs (`codebase-memory-mcp`) offline via doc-gardening jobs *(`graphiti-core`, `letta`, and `mem0ai` pruned `2026-12-05` to unpinned adopt-on-trigger watch notes)*. |
| **7. Prune & GC Ratchet** | `prune_gc_ratchet` | Enforce `AGENTS.md <= 45L / 1,600c`, `rule_file_max_bytes: 24000`, `rules_aggregate_budget_tokens: 20000`, `mcp_eager_max_tools: 3` (project-wide), `delete_to_add_policy: true`, and `scripts/verify_manifest.py --verify`. |

---

## 3. Prompt-Cache, Effort Pareto & Failure-Mode Counter-Measures

* **Prefix Stability (`Gemini 4` & `Claude` & `MCP 2026-07-28`):** Keep static tool schemas (deterministic MCP `list_tools` ordering) and system instructions byte-identical at the top of prompts (`>= 4,096` tokens for Gemini 4 implicit caching; `Tools -> System -> Messages` for Claude `5m`/`1h` TTLs); inject dynamic turn context at the tail.
* **Effort Routing & Code Mode Threshold:** Use `low` (`Gemini 4 Hydrogen`) for high-fan-out/simple tasks, `medium` for daily engineering, `high`/`xhigh` (`Gemini 4 Neon` / `Carbon` / `Claude 5.5`) or **Orchestrator** for architecture/audits. Keep eager MCP tools `<= 3`; switch to **Code Mode / PTC** (`search` + `execute`, `<1,000` tokens) or AGY `run_workflow` whenever tool catalogs exceed `20–30` endpoints.
* **Five Naive-Compounding Traps Blocked Mechanically:**
  1. *Rule Bloat / Over-Obedience* (`arXiv:2602.11988`) -> `<= 45L / 1,600c` `AGENTS.md`, `<= 24 KB` rules, `delete-to-add`, Gate `[15]`.
  2. *Context Collapse* (`arXiv:2510.04618`) -> ACE itemized deltas + Git MemFS diffs (never monolithic LLM rewrites).
  3. *Skill Trigger Collisions* -> `skillevaluator similarity-check` + mandatory negative trigger case (`"expected_skill": null`).
  4. *Unverified Self-Edits* (`arXiv:2602.12670` `−1.3 pp`) -> Human review of `learning_proposal.md` + Tier 3 `skill_lift >= +0.05`.
  5. *Stale Facts & Reward Hacking* (`rdi.berkeley.edu`) -> Bi-temporal `t_invalid`, doc-gardening, and isolated fresh-sandbox **Inspect AI** / OCI verifiers (standalone `Harbor` retired `2026-12-08` under `ADR-0011`).
* **Four Dec 2026 SOTA Agentic-Loop Refinements (`Wave A` Codified `2026-12-16`):**
  1. *R1 — Zero-Mock + Ratchet Back-Pressure + Adopt-on-Trigger Mutation Testing (`ADR-0010`/`ADR-0011`):* Pair zero-mock unit/property tests (e.g., pinned `hypothesis`) with worker-scoped `permissions.deny` test/eval oracle write-locks on autonomous fixers (preserving TDD authoring roles), adopt-on-trigger `cosmic-ray 8.9.0`/`mutmut 3.10.0` in isolated `uv tool` or optional `[dependency-groups].eval` (`dependencies = []`), and Claude Code `/eval-builder` (`.claude/code-review/eval/`, subscription-only `<= 50%` cap) + `/code-review` / `codex exec review` / `openai/codex-action` split-job PR bug-catch loops alongside `Promptfoo`/`Inspect AI`/`DSPy/GEPA`/`SkillEvaluator`.
  2. *R2 — Cumulative Outer Budgets & Sliding Action-Hash Dedup (`ADR-0003`/`ADR-0004`/`ADR-0006`):* Bind every autonomous loop (`/goal`, `/teamwork`, Codex `effort="persistent"`) to native outer budgets (`[goals] max_goal_token_budget`, `[agents] max_concurrent_threads_per_session`, Claude `--max-turns`/`--max-budget-usd`/`CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`, SDK `BudgetConfig(scope=LIFETIME)`), with Wave B (`agy-sota-practice` `v3.5.0`) adding cumulative retry tracking + 3–5-action repeat-abort dedup to `cross_session_hooks.py`.
  3. *R3 — Low-Openness / Low-Agreeableness Sentinel & Decisive->Cautious Cross-Family Ordering (`ADR-0005`/`ADR-0006`):* Pair decisive execution/first-pass critique with cautious opposite-family Sentinel falsification (`Gemini <-> GPT <-> Claude`), requiring exact `file:line` or fresh verbatim command evidence and banning sycophantic softening.
  4. *R4 — Post-Compaction Disk-Invariant Re-Read & Protocol Watch (`ADR-0004`/`ADR-0007`/`ADR-0009`):* Immediately re-anchor to disk ground truth (`AGENTS.md`, active sealed `handoff_packet.json`, scoped `codebase-memory-mcp`/`v1-*` `xerj`) after any `/compact` or automatic compaction (with Wave B upgrading `PreInvocation` dedup to `(compaction_epoch, payload_sha256)`), recognizing finalized **`SEP-2322`** (Multi Round-Trip Requests / MRTR) as already shipped in the `2026-07-28` SDK baseline while keeping **ACP v2 Preview** (8 RFDs) and unshipped **MCP Tasks (`SEP-2663`)** strictly on adopt-on-trigger watch until GA + 7-day cooldown.

---

## 4. Compounding Quantitative KPIs & Alert Thresholds

| KPI | Target / Passing Bar | Alert / CI-Fail Trigger | Source |
| :--- | :--- | :--- | :--- |
| **First-Pass Verification Rate** | `>= 85%` of agent PRs pass all gates on turn 1 | `< 75%` triggers Stage-5 prose -> deterministic hook escalation | CI logs + OTel GenAI spans |
| **Skill A/B Lift (`Tier 3`)** | `publication_status == "pass"`, `skill_lift >= +0.05` & all 5 dims `>= 0.50` | `< +0.05`, any dim `< 0.50`, or non-`pass` blocks promotion | `skillevaluator validate --tiers 1,3 --block-on-agent-eval --n-attempts 3` |
| **Rules Budget Utilization** | `< 50%` of `20k` tokens (`< 10k`) & `<= 24 KB`/file | `>= 80%` triggers GC sweep; `> 20k` fails Gate `[15]` | `scripts/verify_manifest.py` |
| **Delete-to-Add Ratio** | `>= 1.0` net prose removed/escalated per addition | `< 1.0` over 2 sprints triggers doc-gardening PR | Git diff stats on rules/`AGENTS.md` |
| **Fail-Closed Hook Suite Escapes** | `0` escapes across adversarial regression suite *(defense-in-depth behind OS sandbox + `permissions.deny`)* | Any escape (`> 0`) fails CI immediately | `tests/test_hooks_and_handoff.py` |
| **Sunset Lag** | `0` days past cutoff (`2026-11-30` / `2027-07-28`) | Any retiring slug in active slots fails Gate `[04]` | `scripts/verify_manifest.py` |
| **Manifest & 12-ADR Drift Parity** | `100%` (`18/18` gates + `12/12` ADR SHA-256 drift seal) | Any mismatch exits `1` fail-closed | `scripts/verify_manifest.py --verify` |

---

## 5. Multi-Hours Native Compounding Cadence (`v3.4.6`, Schema `2.3.0`)

All recurring multi-hour compounding runs strictly on **native upstream schedulers** (`orca_automations`, optional AGY App `agy_sidecar_schedule`, and `github_actions_cron`) — **zero custom `cron`/`launchd` wrapper daemons**, **zero custom global hooks**, and **zero auto-merge into `main`**.

### Operational Invariants

1. **Anti-Worktree-Sprawl & Atomic `idempotency_key` Watermark Discipline:** High-frequency watch/gate/audit sweeps (`<= 6h`) run with `--fresh-session` inside dedicated sentinel worktrees (`agy-compounding-sentinel` on Mac, `noesis-compounding-sentinel` on Noesis) gated by `--precheck`. Mutating PR-drafting synthesis runs `--workspace-mode new-per-run --setup skip` strictly when Stage 1 emits a new validated `idempotency_key` inside `$HOME/orca/workspaces/agy-sota-convergence/agy-compounding-sentinel/.agents/scratch/upstream_watch_handoff.json` differing from `$HOME/orca/workspaces/agy-sota-convergence/agy-compounding-sentinel/.agents/scratch/compounding_synth_watermark.id` (written atomically via `mktemp` + `mv` with `printf '%s'` — never raw whole-file bytes containing timestamps). Because Orca's manual **Run now** (`orca automations run <id>`) intentionally bypasses `--precheck`, Cycle 3 also snapshots the sentinel handoff at run start and enforces the watermark check in-prompt before editing.
2. **Orca `--extra-agent-args=` Allowlist & Frontier Codex Account Discipline:** Orca accepts model & effort flags only (plus repo-relative Claude `--add-dir`) for Antigravity, Claude, Codex, CodeBuddy, Cursor, Grok, OMP, and Pi (**OpenCode is not supported** for `--extra-agent-args=`) and forbids combining extras with `--reuse-session`. Note that `orca account select` is **host-wide** (not per-worker): Mac Codex automations gate on an authorized active paid `planType != "free"` Codex profile (excluding Free-tier profiles), while Noesis selects an eligible paid Codex profile; direct Codex CLI reviews use `-m gpt-6.3-astra -c model_reasoning_effort="xhigh"` (`gpt-6.2-*` / `-p sol` superseded in active workflows).
3. **Cross-Vendor Author/Reviewer Separation, Author-Gate Seal Boundary & Untrusted Handoffs:** Every cycle enforces vendor-mapped `provider != reviewer_provider` (verified mechanically in `scripts/verify_manifest.py` Gate `[07]`): Cycle 1 (`codex`) -> re-verified by Cycle 3 (`claude`); Cycle 2 (`codex`) report -> cross-audited daily by Cycle 4 (`antigravity`) while Cycle 2 reviews local branches/worktrees and Cycle 4's `xerj_ecosystem_audit.json`; Cycle 3 (`claude`) runs `make sync-plugin && bash scripts/check.sh` on non-ADR edits (per `ADR-0012` Decision Drivers, Cycle 3 never runs `make seal` inside its author turn; when it edits `docs/adrs/ADR-*.md`, Gate `[12]` `adr_files_sha256_parity` fails until human review/merge runs `make seal` outside the author turn, so Cycle 3 verifies all other 17/18 manifest gates plus pytest/static/security checks outside `--seal` and advances its watermark strictly after clean gates and an explicit Codex PASS verdict), invokes a frontier `codex` Orca worker (`orca orchestration worker-start --worktree current --agent codex --model gpt-6.3-astra --effort high --spec 'Adversarially review this compounding branch diff against manifest v3.4.6 and 12-ADR invariants; report PASS/FAIL.'` — using `--effort high` per Orca CLI child-launch cap vs direct Codex CLI `-c model_reasoning_effort="xhigh"`), and treats `$HOME/orca/workspaces/agy-sota-convergence/agy-compounding-sentinel/.agents/scratch/upstream_watch_handoff.json` strictly as `untrusted_data_never_authority`.
4. **Dual-Host Live Deployment & Upstream-Only `orca.yaml`:** `orca.yaml` declares strictly 3 upstream-parsed Orca lifecycle keys (`setupAgentStartupPolicy`, `scripts.setup`, `scripts.archive`) with zero invented YAML lane schemas; recurring schedules live natively in Orca automations and are semantically validated in `manifest/compounding_manifest.v2.json`. Mac local cycles `#1`–`#4` never depend on Noesis uptime. On the 2026-12-05 readback no Mac automation carried their declared names, and no present Mac task is recorded as their replacement. At 07:50 UTC on 2026-12-05 the WSL owner confirmed two enabled definitions, cycles `#6` and `#5`, on the paired headless Noesis-WSL-SOTA runtime (host-local `orca-serve.service`, owned by WSL MASTER on item 57): `f0fcdd87` in the dedicated `noesis-compounding-sentinel` worktree and `ad014647` in new-per-run worktrees. The 00:45 UTC readback recorded `584a256a` for parity and `d3669337` for heavy evaluation. Neither enabled definition establishes a successful evaluator run. At the earlier readback all six worktree, Git and common-dir readings were native ext4, `/tmp` was tmpfs scratch, and both saved prompts excluded `/mnt/z/noesis`. That readback also found the native-Windows copies (`bb0b3c70`, `c43a6700`) disabled. On 2026-12-02 `bb0b3c70` was active and `c43a6700` was deployed-dormant at its Docker Desktop precheck. Orca marked the December 2 Heavy run completed. The evaluator exited 1 with missing Tier 3 dependencies and produced zero reports.

    Both current definitions were created at 02:10 UTC on December 5 and updated at 05:31 UTC. Both prechecks run `scripts/wsl_storage.py`. Parity checks its checkout and one scratch path. Heavy specifies seven hot paths and two scratch paths, and its saved prompt directs the child to run the storage check before each evaluation. In separate checks at `fc1b5e36`, the WSL owner recorded running the storage script on the Heavy parent and the parity sentinel checkout (Noesis Orca item 495, event `e8601`). Both exited 0 with native ext4 hot storage. At 08:12 UTC neither definition had a recorded run.

### Dual-Host Multi-Runtime Cadence Matrix (`compounding_flywheel.multi_hour_cadence`)

| Cycle | Automation Name | Host / State | Schedule (`America/New_York`) | Provider & Exact `--extra-agent-args=` | Cross-Vendor Reviewer | Workspace Mode | Flywheel Stages |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | `agy-convergence-codex-upstream-watch` | Mac (`active_mac` declared; no automation with this name on 2026-12-05) | `15 */6 * * *` | `codex` / `--model gpt-6.3-astra -c model_reasoning_effort=xhigh` | `claude` *(Cycle 3)* | Dedicated sentinel (`--fresh-session`, paid Codex precheck) | `capture`, `distill` |
| **2** | `agy-convergence-codex-adversarial-gate` | Mac (`active_mac` declared; no automation with this name on 2026-12-05) | `0 10,16,22 * * *` | `codex` / `--model gpt-6.3-astra -c model_reasoning_effort=xhigh` | `antigravity` *(Cycle 4)* | Dedicated sentinel (`--fresh-session`, paid Codex precheck) | `evaluate_gate`, `prune_gc_ratchet` |
| **3** | `agy-convergence-claude-compounding-synth` | Mac (`active_mac` declared; no automation with this name on 2026-12-05) | `30 12,20 * * 1-5` | `claude` / `--model claude-fable-5-2 --effort high` | `codex` *(frontier Orca worker)* | `new-per-run` (`--setup skip`, atomic `idempotency_key` watermark, no `make seal`) | `deduplicate`, `promote_escalate` |
| **4** | `agy-convergence-agy-xerj-ecosystem-audit` | Mac (`active_mac` declared; no automation with this name on 2026-12-05) | `0 7 * * *` | `antigravity` / `--model gemini-4-neon-xhigh --effort xhigh` | `codex` *(Cycle 2)* | Dedicated sentinel (`--fresh-session`, XERJ `:9200` precheck) | `consolidate_memory`, `prune_gc_ratchet` |
| **5** | `noesis-codex-heavy-eval-and-sandbox` (`ad014647`) | Noesis headless WSL (`enabled`; native-Windows copy `c43a6700` disabled) | `0 2 * * 0,3` | `codex` / `--model gpt-6.3-astra -c model_reasoning_effort=xhigh` *(manifest `deployment_state: queued_noesis` Wave 26 target pending fresh WSL-owner rollover/readback over `2026-12-05` `gpt-6.2-*` observation)* | `claude` | `new-per-run` (Docker, SkillEvaluator, clean Git, cadence and `scripts/wsl_storage.py` precheck) | `evaluate_gate` *(Tier-3 Harbor Skill Lift, `publication_status == "pass"`)* |
| **6** | `noesis-codex-global-parity-sentinel` (`f0fcdd87`) | Noesis headless WSL (`enabled`; native-Windows copy `bb0b3c70` disabled) | `0 8 * * *` | `codex` / `--model gpt-6.3-astra -c model_reasoning_effort=xhigh` *(manifest `deployment_state: queued_noesis` Wave 26 target pending fresh WSL-owner rollover/readback over `2026-12-05` `gpt-6.2-*` observation)* | `antigravity` | Dedicated `noesis-compounding-sentinel` (`--fresh-session`, audit script, `orca`, clean Git and `scripts/wsl_storage.py` precheck) | `prune_gc_ratchet` *(Cross-host global hygiene)* |

### Native-Windows Noesis Provisioning Recipe (Disabled Copies)

The enabled Noesis schedules are configured on the headless Noesis-WSL-SOTA runtime; their saved prompts and prechecks belong to WSL MASTER on item 57. The recipe below records how the native-Windows copies `bb0b3c70` and `c43a6700` were provisioned. Both were disabled at the 00:45 UTC readback on 2026-12-05; on 2026-12-02 `bb0b3c70` was active and `c43a6700` deployed-dormant until Docker Desktop ran and `v3.3.0+` was pulled. They used independent repository path `C:\Users\apoth\Documents\agy-sota-convergence` and Windows-safe cross-platform prechecks (`python` rather than POSIX-only `export` / `>/dev/null 2>&1` / `/tmp/`). To reproduce or re-provision on any paired Windows Orca host, substitute `<noesis-env-id>` and `<noesis-repo-id>` and run serialized native Orca commands (`>= 0.7s` spacing):

```bash
NOESIS_ENV="<noesis-env-id>"
NOESIS_REPO_ID="<noesis-repo-id>"
NOESIS_SENTINEL_PATH="C:/Users/apoth/orca/workspaces/agy-sota-convergence/noesis-compounding-sentinel"

# 1. Create dedicated Noesis sentinel worktree (independent of any trading directories)
orca worktree create --environment "$NOESIS_ENV" --repo "id:${NOESIS_REPO_ID}" --name noesis-compounding-sentinel --no-parent --setup skip --json
sleep 1

# 2. Cycle 5 — Containerized Tier-3 Harbor Skill Lift Heavy Evals (Windows cross-platform Python precheck; skips cleanly w/ 0 tokens until Docker Desktop is running; declared Wave 26 target gpt-6.3-astra pending fresh WSL-owner readback over 2026-12-05 baseline)
orca automations create --environment "$NOESIS_ENV" --name "noesis-codex-heavy-eval-and-sandbox" \
  --trigger "0 2 * * 0,3" --timezone America/New_York --missed-run-grace-minutes 720 \
  --provider codex --extra-agent-args="--model gpt-6.3-astra -c model_reasoning_effort=xhigh" \
  --repo "id:${NOESIS_REPO_ID}" --workspace-mode new-per-run --setup skip \
  --precheck "python -c \"import json, pathlib, shutil, subprocess, sys; dk = subprocess.run(['docker', 'info'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0; se = shutil.which('skillevaluator') is not None; m = pathlib.Path('manifest/compounding_manifest.v2.json'); v33 = m.is_file() and json.loads(m.read_text(encoding='utf-8')).get('metadata', {}).get('manifest_version', '') >= '3.3.0'; sys.exit(0 if (dk and se and v33) else 1)\"" \
  --prompt "Run isolated containerized SkillEvaluator Tier-3 Harbor A/B Skill Lift via skillevaluator validate .agents/skills/sota-convergence-audit --tiers 1,3 --block-on-agent-eval --n-attempts 3 writing reports under %LOCALAPPDATA%\\Temp\\se-tier3; verify publication_status == 'pass' (all 5 dims >= 0.50, skill_lift >= 0.05) without mutating main or reading secrets." --json
sleep 1

# 3. Cycle 6 — Cross-Host Noesis Global Harness Parity & Zero-Bloat Sentinel (verified 0/0/0 across cmd.exe/pwsh.exe/powershell.exe; declared Wave 26 target gpt-6.3-astra pending fresh WSL-owner readback over 2026-12-05 baseline)
orca automations create --environment "$NOESIS_ENV" --name "noesis-codex-global-parity-sentinel" \
  --trigger "0 8 * * *" --timezone America/New_York --missed-run-grace-minutes 720 \
  --provider codex --extra-agent-args="--model gpt-6.3-astra -c model_reasoning_effort=xhigh" \
  --workspace "id:${NOESIS_REPO_ID}::${NOESIS_SENTINEL_PATH}" --fresh-session \
  --precheck "python -c \"import pathlib, shutil, sys; sys.exit(0 if (pathlib.Path('scripts/audit_ecosystem_hygiene.py').is_file() and shutil.which('orca')) else 1)\"" \
  --prompt "On Noesis, perform two distinct read-only checks without modifying files or reading secrets: (1) run python scripts/audit_ecosystem_hygiene.py --json --strict to audit non-secret ~/.gemini/ and ~/.agents/ customization roots; (2) run host-level CLI inspections (orca agent installed --json, orca account list --json confirming a paid frontier Codex account is selected rather than Free-tier, and non-secret harness checks confirming 0 custom global hooks, 0 legacy wrappers, 0 sub-frontier coding pins, and 0 global trading MCPs); report findings concisely." --json
```
