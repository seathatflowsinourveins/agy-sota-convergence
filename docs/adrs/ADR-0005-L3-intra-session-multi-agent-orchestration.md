---
id: ADR-0005
layer: L3
status: accepted
date: 2026-12-02
decision-makers: SOTA Convergence Swarm (Verified 2026-12-13)
consulted: [sota-ecosystem, cross-session, changelogs, best-practices]
informed: [verifier, coordinator]
---

# ADR-0005: L3 — Intra-Session Multi-Agent Orchestration (AGY 4-Tier Native Routing)

## Context and Problem Statement

Complex software engineering, research, and audit tasks routinely outgrow a single linear context window: exploratory reads bloat token budgets, sequential file audits stall wall-clock throughput, and a single author reviewing its own edits suffers from confirmation bias. However, deploying a single multi-agent pattern for every task either wastes quota (spawning full swarms for a 20-second lookup) or collapses into brittle custom thread pools. How should Layer `L3` standardize **intra-session** multi-agent coordination cleanly without encroaching on `L4` (cross-session/cross-host messaging) or `L6` (multi-day crash-proof cloud durability)?

## Decision Drivers

- **Task-Shape Alignment:** Distinct workload shapes (focused side-lookup, peer-collaborative feature split, deterministic N-file fan-out, adversarial deep debugging, multi-milestone repo migration) demand purpose-built coordination topologies.
- **Zero-Token Idle Waiting & Context Hygiene:** Idle workers must sleep without burning generation tokens; verbose tool outputs must stay isolated from the coordinator's main context window.
- **Filesystem Safety for Parallel Edits:** Concurrent editors must operate on exclusive file slices or isolated working copies (`workspace: "branch"` / `"share"`) and land changes before worker teardown.
- **Independent Verification:** Multi-worker outputs must pass an independent verifier (`@verifier`, adversarial improvement rounds, or milestone audit gates) before returning to the user.
- **Zero Self-Invention:** Eliminate bespoke Python `asyncio.gather` LLM fan-out harnesses when AGY natively ships Subagents, `/swarm`, `/run-workflow`, `/boost`, and `/teamwork`.

## Considered Options

1. **Option 1 (Chosen): AGY 4-Tier Native Intra-Session Orchestration Matrix** — strictly routing by task shape across **Subagents** (`invoke_subagent`/`send_message`), **Native Swarms** (`/swarm`), **Dynamic Python Workflows** (`/run-workflow` & SDK `beta.workflows`), and **Specialized Paid Orchestrators** (`/boost` & `/teamwork`).
2. **Option 2 (Rejected): Single-Agent Monolithic Context with Manual `/compact` Only.**
3. **Option 3 (Rejected): Custom In-House Python `ThreadPoolExecutor` / `asyncio` Multi-Agent Orchestrator Calling Raw Model APIs.**

## Decision Outcome

Chosen option: **Option 1 — AGY 4-Tier Native Intra-Session Orchestration Matrix**, matching each intra-session multi-agent workload to the lightest sufficient native tier (note: `/swarm` starts only when the user types it (CLI v1.5.13: the swarm skill is no longer offered to the agent)):

- **Focused side delegation (seconds–minutes):** Built-in or `.agents/agents/*.md` **Subagents** (`invoke_subagent`, `send_message`, `manage_subagents`; max 10-level nesting depth; clean context; `Running`/`Idle`/`Killed` lifecycle).
- **Broad peer-collaborative work (minutes–hours):** **Native Swarm (`/swarm`)** — coordinator + named workers/pools + `@verifier` + `@monitor` (`swarm_monitor` skill with `*/3 * * * *` `IsDaemon: true` stall detection) on an ordered public board with `@mentions` (wakeup doorbells, never CCs), optional channels, `fork`, zero-token `swarm_wait{since: LAST}`, and history-preserving `swarm{action:"model"}` quota recovery.
- **Deterministic scripted fan-out / staged pipelines:** **Dynamic Python Workflows (`/run-workflow` / SDK `beta.workflows`)** — launched in SDK `v0.1.22` (Oct 12, 2026), expanded in SDK `v0.1.23` (Oct 26, 2026: `call_tool`, stateful multi-turn `WorkflowAgent`, `args`), and shipped in App `v2.32.0` (Nov 13, 2026) and CLI `v1.5.9` (Nov 14, 2026). Uses `phase()`, `parallel()` (fail-fast), `pipeline()`, `await trajectory()`, and JSON Schema `finish` outputs so isolated agents never pollute the parent context.
- **Hard algorithmic/concurrency bugs or multi-milestone campaigns (paid plans):** **`/boost`** (`Orchestrator` -> `DeepCoder`/`DeepInvestigator` -> challenge/fix rounds) for depth, and **`/teamwork`** (`Sentinel`, `Project Orchestrator` with milestone successor rotation, `Critic`, `Challenger`, `Auditor`, `Success Auditor` in `~/teamwork_projects/{PROJECT_NAME}`) for multi-day campaigns.

**2026-12-19 L3 Living ADR Amendment (Independent review):**
- **Date:** `2026-12-19`
- **Evidence:** The native workflow adapter still lacks a runtime receipt.
- **Consequence:** Retain native orchestration and independent opposite-family review. A packaged workflow alone cannot establish execution. Prior states remain traceable in Git.
- **Revisit condition:** A workflow run supplies independent runtime evidence.

**2026-12-19 L3 Living ADR Amendment (`workflows/sota_convergence_audit.py` `>= 3` OSI Workflow-Orchestration Falsification):**
- **Date:** `2026-12-19`
- **Evidence:** Evaluated `>= 3` OSI-licensed workflow-orchestration alternatives against AGY native `/run-workflow` (`286/300` SLOC thin adapter in `workflows/sota_convergence_audit.py`, Gate `[15]`): `langchain-ai/langgraph` (`MIT`, external graph runtime; zero consumers in Layer-A, pruned `2026-12-05`), `microsoft/autogen` (`MIT`, redundant intra-session message loop duplicating native Subagents/`/swarm`), and `crewAIInc/crewAI` (`MIT`, extra agent-role runtime overlapping native `.agents/agents/*.md` and `beta.workflows`).
- **Consequence:** Falsifies all three external `L3` orchestration frameworks inside owning `ADR-0005`, keeping `workflows/sota_convergence_audit.py` strictly bound to AGY native `/run-workflow` primitives (`<= 300` SLOC, `dependencies = []`, zero custom executors). Prior states remain traceable in Git.
- **Revisit condition:** Re-evaluate only if AGY removes native dynamic workflow primitives or a concrete cross-process DAG requires an external orchestrator.

**2026-12-16 L3 Living ADR Amendment (Low-Openness/Low-Agreeableness Sentinel Rubric, Decisive-to-Cautious Cross-Family Ordering, Packaged Wave B `v3.5.0` Subagents & Bounded `/goal` / `/teamwork` Outer Caps):**
- **Date:** `2026-12-16`
- **Evidence:** Dec 2026 empirical multi-agent personality and review-ordering findings demonstrating that pairing a decisive technical implementer/first-pass reviewer with a **low-openness, low-agreeableness Sentinel** second-pass critic outperforms symmetric or agreeable review ordering by neutralizing sycophantic deferral; verified Wave A (`templates/SOUL.template.md`, `REVIEW.md`, `docs/compounding-flywheel.md`) plus Wave B (`agy-sota-practice` `v3.5.0`) updates to `plugins/agy-sota-practice/agents/{adr-steward,sota-auditor}.md` preserving exact 8-key `PLUGIN_AGENT_ALLOWED_KEYS` frontmatter and Gate `[18]` per-role bindings (`test_plugin_pack_contract.py` + `agy plugin validate --strict --json` `0` findings).
- **Consequence:** Separates **Actual Current State (Observed)** from **Planned Target (Unshipped)** in place without minting `ADR-0013` (prior states remain traceable in Git): **Actual Current State (Observed)** — codifies and packages the **Sentinel Critique Rubric** (low openness to unverified shortcuts, low agreeableness to uncorroborated green claims; every approval or finding requires exact `file:line` or fresh verbatim command evidence; zero sycophantic softening) and **Decisive-First -> Cautious-Second Cross-Family Ordering** (`Gemini <-> GPT <-> Claude` where Seat 1 executes/reviews decisively and Seat 2 from an opposite model family adversarially falsifies Seat 1's output against disk files) across Layer-A `REVIEW.md`, `templates/SOUL.template.md`, `docs/compounding-flywheel.md`, AND packaged `plugins/agy-sota-practice/agents/{adr-steward,sota-auditor}.md` (`v3.5.0`, preserving `commandExecutionPolicy: off` / `sandbox`, `inheritMcp: false`, and zero write tools), while bounding intra-session `/goal`, `/swarm`, and `/teamwork` loops with explicit native iteration/token/USD ceilings (`BudgetConfig(scope=LIFETIME)` in SDK, native CLI caps, and zero custom polling loops). **Planned Target (Unshipped)** — adopt native `/goal` cumulative token-budget flags once exposed directly by AGY CLI/App.
- **Revisit condition:** Amend in place when AGY introduces native `/goal` cumulative token-budget flags or when future packaged subagent roles are added under `PLUGIN_AGENT_ROLE_BINDINGS`.

**2026-12-16 L3 Living ADR Amendment (First-Class Native CLI Agentic Loops, Opposite-Family `@verifier` Gate & Historical-PR `/eval-builder` Convergence):**
- **Date:** `2026-12-16`
- **Evidence:** Wave 26 agentic-loop convergence across native workstation CLIs (`agy 1.5.30` `/swarm`, `claude 2.1.348` `/code-review` + `/eval-builder`, and `codex 0.177.3` `codex review` / `multi_agent_v2` / `goals` with `gpt-6.3-astra` `xhigh`), `REVIEW.md` fail-closed contract, and `scripts/verify_manifest.py` Gate `[18]` config/manifest zero-wrapper scan (`BANNED_WRAPPER_RE` + `EXCLUDED_HARNESS_RE` scanning `pyproject.toml`, `mise.toml`, `orca.yaml`, `.agents/{hooks.json,schemas/handoff_packet.schema.json,templates/{permissions.baseline,sidecar.scheduled,sidecar.relay}.json}`, `plugins/agy-sota-practice/{plugin.json,hooks.json,templates/*.json,workflows/workflow.json}`, plus `BANNED_WRAPPER_RE` on `manifest/compounding_manifest.v2.json` `clean_install_registry` entries).
- **Consequence:** Formalizes native CLI agentic loops as first-class `L3` orchestration patterns alongside AGY's 4 native tiers (prior states remain traceable in Git): (1) **Opposite-Family `/swarm` `@verifier` Discipline** — every AGY `/swarm` delivery pairs AGY's native worker isolation (`workspace: "share"` copied working trees or `workspace: "branch"` isolated clones, `model` per `swarm{action:"models"}`, zero-token `swarm_wait`) with an external opposite-family verifier (`Gemini 4 Neon` <-> standalone `codex exec -m gpt-6.3-astra -c model_reasoning_effort="xhigh"` / `claude` `/code-review`, or `orca` cross-runtime worker) before `@coordinator [done]`; (2) **Codex `0.177.3` Multi-Agent & Review Loop** — leverages native `multi_agent_v2` (`stable=true`), `goals` (`stable=true`), and `codex review` (`--base`, `--uncommitted`) / `codex exec -m gpt-6.3-astra -c model_reasoning_effort="xhigh"` rather than `OMX` tmux wrappers; and (3) **Claude `2.1.348` `/code-review` + `/eval-builder` Command/Plugin Workflow Loop** — pairs fail-closed PR review with historical-PR regression-eval generation (`/eval-builder`) feeding `L9` (`Promptfoo`/`SkillEvaluator`) while enforcing config/manifest wrapper exclusion via Gate `[18]` (`BANNED_WRAPPER_RE` + `EXCLUDED_HARNESS_RE`) and policy prohibition against `OMC`/`OMX`/`OMO`/`OpenClaw`/`Ruflo`/`BMAD-METHOD`.
- **Revisit condition:** Amend in place when AGY `/swarm`, Codex `multi_agent_v2`/`goals`, or Claude Code `/code-review`/`/eval-builder` change intra-session coordination or verification contracts.

**2026-12-13 L3 Living ADR Amendment (Per-Role Subagent Policy/Toolset Binding & Inventory vs. Selection vs. Child-Use Separation):**
- **Date:** `2026-12-13`
- **Evidence:** Baseline `aa4c02c8cf17a4a5cf6e1309d48f870668313c1d` reproduction (`Item 444`) proved Gate `[18]` previously accepted four role-binding mismatches because both packaged subagents shared the `{"off", "sandbox"}` policy pair and union allowlist (`adr-steward` with `sandbox`, `sota-auditor` with `off`, `adr-steward` granted `run_command`, `sota-auditor` stripped of `run_command`); tightened `scripts/verify_manifest.py` (`PLUGIN_AGENT_ROLE_BINDINGS`, preserving common write-tool/retiring-model guards) + counterexample tests (`tests/test_plugin_pack_contract.py`) with baseline-vs-fixed revert proof and zero edits to `plugins/agy-sota-practice/` (tree `b3d6dba6674475d5fa7c2eb76b84b71da52c269e`); direct `agy agents` probes on both retained `agy 1.5.25` and live `agy 1.5.28` returned `0` main agents; archived `item444_which_skill_ran_20261213.md` (`sha256:ad7b0e7f6ece7e5eafc5e93915cd1e7ed12dd7f784e2aa6dc5076d271f6410cc`). `Item 453` (`PR #86`, closing `PR #84` `P2-1`/`NB-1`/`NB-2`/`NB-6`) further added `PLUGIN_AGENT_ALLOWED_KEYS` exact frontmatter key-set enforcement and `parse_yaml_frontmatter` duplicate-key, quoted flow-list comma, and tab-indented `-` list rejection in `scripts/verify_manifest.py` (with Delete-to-Add SLOC recovery keeping `verify_manifest.py` strictly `< 2500` SLOC) plus negative tests in `tests/test_manifest_v2.py` while keeping `plugins/agy-sota-practice/` byte-identical at tree `7ad0d870eebd4ee8a41d27df72e53ffa44d43453`.
- **Consequence:** Separates **Actual Current State (Observed)** from **Planned Target (Unshipped)** and hardens packaged `L3` subagent enforcement in place (prior states remain traceable in Git): **Actual Current State (Observed)** — Gate `[18]` now binds exact per-role policy, toolset, `name == filename stem` identity, and exact allowed frontmatter key set (`PLUGIN_AGENT_ALLOWED_KEYS = {name, description, model, mainAgent, subagent, commandExecutionPolicy, inheritMcp, tools}`) alongside `parse_yaml_frontmatter` duplicate-key, quoted-key, quoted flow-list comma, and tab-indented `-` list rejection and the common guard: strictly read-only **`adr-steward`** (`commandExecutionPolicy: off`, exact tools `find_by_name`, `grep_search`, `read_file`, `send_message`, `inheritMcp: false`, `subagent: true`, `mainAgent: false`) vs. sandboxed **`sota-auditor`** (`commandExecutionPolicy: sandbox`, exact tools adding `run_command`, zero write tools, `inheritMcp: false`, `subagent: true`, `mainAgent: false`), rejecting policy swaps, union-tool leaks, missing/unbound role files, spoofed frontmatter names, agent-scoped `mcpServers:` or unknown capability keys (`fooPrivilege`), duplicate/quoted keys, quoted flow-list comma splits, and tab-indented list items. Governance explicitly distinguishes **(1) subagent inventory** (packaged `agents/*.md` files and selector listings), **(2) source selection** (exact immutable file/path resolved by a runtime), and **(3) child use** (actual delegated child invocation and returned output, recording `unreported_by_runtime` when the runtime emits no activation signal); **static packaging validation** (`agy plugin validate --strict`, Gate `[18]`) stays strictly distinct from cross-runtime compatibility and actual parent/child use (with domain repositories strictly reference-only and never installed in Layer-A), and **adapter declarations** stay distinct from **source implementation blobs** (bind verifier evidence to exact source revision and Git blob SHA separately from downstream adoption and live installed plugin state). Both `agy` versions (`1.5.25` and `1.5.28`) list neither subagent as a main agent (`agy agents` empty) unless the primary `mainAgent` flag or a global duplicate changes. **Planned Target (Unshipped)** — any future packaged subagent role MUST declare an explicit `PLUGIN_AGENT_ROLE_BINDINGS` entry conforming to `PLUGIN_AGENT_ALLOWED_KEYS` with matching positive/negative counterexample tests before shipping.
- **Revisit condition:** Amend in place if packaged subagent roles or toolsets change under an authorized plugin version bump, if `agy` changes `mainAgent`/`subagent` discovery semantics, or if runtime child-activation telemetry becomes natively verifiable.

### Consequences

- **Good:** Zero custom orchestration infrastructure; idle swarm workers cost zero tokens (`swarm_wait`); workflow agents return strictly JSON-Schema-validated payloads; parallel edit isolation (`workspace: "branch"|"share"`) prevents merge corruption; CLI `v1.5.16` fixed `/swarm` wakeup attribution to `"system"` preventing compaction/timer collisions.
- **Good:** Clean separation from `L4` (cross-session/cross-host) and `L6` (durable cloud crash-replay), with zero overlapping responsibility.
- **Bad:** Parallel workers consume model quota proportionally faster than a single thread; when the CLI runner enables `call_tool()` for a run, it cannot interactively prompt the user (ungranted calls raise `ToolError` with `.denied == True`); `parallel()` cancels all sibling agents on a single failure; `/boost` and `/teamwork` require paid plans.
- **Bad (Observed `agy 1.5.20` ACP `/run-workflow` runtime caveat, D8):** Two live `run_workflow` probes under `agy 1.5.20` (`agy acp`, Orca worker) returned `__name__='builtins'`, a running event loop, injected `parallel`/`pipeline`/`agent`/`phase`/`log`/`args`, **`call_tool` undefined (`NameError`)**, and `main_guard_fired=False`. Consequently, `workflows/sota_convergence_audit.py`'s `if __name__ == "__main__":` guard did not fire in either probe, and `_resolve_runtime()` would also have lacked `call_tool`. Per Decision D8 and owner decision Item #72 (`2026-12-02`), `agy 1.5.22` (which fixes `run_workflow` child agents in Orchestrator sessions) is adopted early—superseding the prior `2026-12-09` cooldown hold for `agy 1.5.22` while preserving other active holds. At that decision the workflow measured `287/300` SLOC.
- **Neutral:** Killing a subagent or swarm worker permanently deletes its `share`/`branch` working copy—changes must always be merged/landed before `kill`.

**Packaged ACP measurement, December 3, 2026 at 15:11 UTC.** The probe used the official Apple Silicon `agy 1.5.22` executable (SHA-256 `3c7890dbe3ecd9311ff89a0b68d82acc3438d4cdd1990e5c178b412e5ed0f90d`). Before and after the run, all 25 files in the temporary workspace plugin matched commit `4ab89fe2015d67833d95c985518345d9e9fda45f`, practice tree `ca5fc44da4c080da7fa405c45ce64b8cc94ab6db`. The sanitized ACP receipt has SHA-256 `05bcfeda6db20ea542ce9b8b41fc4fbf94c04124a6af6982b44f5f6b5935cffb`. [Measured package](https://github.com/seathatflowsinourveins/agy-sota-convergence/tree/4ab89fe2015d67833d95c985518345d9e9fda45f/plugins/agy-sota-practice)

The collector counted 17 advertised commands and retained two names, `run-workflow` and `sota-convergence-audit`. The other 15 names and what the full advertisement showed about the runner’s tool-binding flag remain unknown. The probe requested `check_host_hygiene`, `run_tests` and `strict_portal` off. The recorded `run_workflow` request contained only `ScriptPath` pointing to the packaged `workflows/sota_convergence_audit.py` and `WaitMsBeforeAsync=10000`.

The native tool acknowledged completion and the ACP client exited 0. The entry emitted no visible phase, gate output, audit summary or child exit code. Its internal branch and its counts of executed, passed, failed and denied gates remain unmeasured. A separate diagnostic in the same session observed `__name__='builtins'`, callable `parallel` and no callable `call_tool`. After `session/load`, a second diagnostic again observed `__name__='builtins'` and direct evaluation of `call_tool` raised `NameError`. Run `bash scripts/check.sh` from the repository root for the audit result.

**Runner and SDK contracts.** On each invocation, the 1.5.22 CLI’s embedded Python runner tests `init.get("call_tool")` and adds `call_tool` and `ToolError` when the value is truthy. The host policy that supplies this field and its default are unknown. In a separate replay of that runner, Python resolved the script’s `__name__` to `builtins.__name__` (`'builtins'`). The packaged entry’s `if __name__ == "__main__":` guard stayed false with the binding both disabled and enabled. Enabling the binding alone does not start the audit. The SDK exposes its own `beta.workflows.call_tool`, documented in v0.1.23 and present in the 0.1.24 wheel. [CLI release and Apple Silicon artifact](https://github.com/google-antigravity/antigravity-cli/releases/tag/1.5.22) · [Dynamic Workflows](https://antigravity.google/docs/dynamic-workflows.md) · [SDK changelog](https://antigravity.google/docs/changelog.md) · [0.1.24 wheels](https://pypi.org/project/google-antigravity/0.1.24/#files)

### Confirmation

Distinguish **static CI verification** (deterministic repo checks below) from the **per-run operational `@verifier` gate** (`manifest` `L3` gate: every multi-worker swarm run requires zero overlapping file edits across concurrent writers, landed worktrees before `kill`, and explicit `@verifier` sign-off on diffs). Run the static fitness checks from the repository root:

```bash
# 1. Validate packaged plugin agents strictly (adr-steward & sota-auditor) and verify YAML frontmatter
agy plugin validate --strict --json plugins/agy-sota-practice
python3 -c '
import pathlib, re
expected = ["plugins/agy-sota-practice/agents/adr-steward.md", "plugins/agy-sota-practice/agents/sota-auditor.md"]
for rel in expected:
    p = pathlib.Path(rel)
    assert p.is_file(), f"Missing required agent: {rel}"
    txt = p.read_text(encoding="utf-8")
    assert txt.startswith("---\n") and re.search(r"^name:\s*\S+", txt, re.M), f"Invalid agent frontmatter: {p}"
print("L3_PLUGIN_AGENTS_OK")
'

# 2. Parse-only check for the shipped script on Python 3.8+. See the separate ACP measurement above.
python3 -c '
import ast, pathlib
p = pathlib.Path("workflows/sota_convergence_audit.py")
assert p.is_file(), f"Missing required workflow: {p}"
ast.parse(p.read_text(encoding="utf-8"), feature_version=(3, 8))
print("L3_WORKFLOW_SCRIPT_OK")
'

# 3. Ensure no custom polling loops target read_board or subagent status in tracked .agents/ or workflows/ sources (paths-only, fail-closed under set -e: only exit 1 = no matches passes; excludes untracked/secret configs)
test -d .agents || exit 1; test -d workflows || exit 1; [ -n "$(git ls-files -- .agents/)" ] || exit 1; [ -n "$(git ls-files -- workflows/)" ] || exit 1; rc=0; git grep -l -E "while[[:space:]]+True.*(read_board|manage_subagents)" -- .agents/ workflows/ || rc=$?; [ "$rc" -eq 1 ] || exit 1

# 4. Verify manifest seal & L3 disjointness gate pass cleanly
python3 scripts/verify_manifest.py --verify
```

## Pros and Cons of the Options

### Option 1: AGY 4-Tier Native Intra-Session Orchestration Matrix
- **Pros:** Covers every intra-session topology natively across App `v2.40.1`, CLI `v1.5.22`, and SDK `v0.1.24`; enforces structured schemas (`run_workflow`), public audit trails (`/swarm`), and adversarial verification (`@verifier`, `/boost`, `/teamwork`); passes the 5-Question Zero-Self-Invention test completely (declarative `.agents/agents/*.md` and short workflow scripts only).
- **Cons:** Requires operator discipline to pick the lightest sufficient tier (avoiding `/swarm` for single-file edits or `run_workflow` when peers need organic mid-flight negotiation).

### Option 2: Single-Agent Monolithic Context with Manual `/compact` Only
- **Pros:** Lowest token burn for simple, sequential edits.
- **Cons:** **Rejected** — fails on broad parallel audits and multi-package implementations due to context rot, lossy repeated compactions, lack of independent verification, and serialized wall-clock latency.

### Option 3: Custom Python `asyncio` / Thread-Pool Multi-Agent Orchestrator
- **Pros:** Arbitrary low-level control over HTTP requests.
- **Cons:** **Rejected (Fails Zero-Self-Invention Gate)** — duplicates AGY's native `run_workflow` (`parallel`/`pipeline`/JSON Schema `finish`/bundled Python), loses native UI cards, permission bubbling (`Alt+J`/`Ctrl+K`), OS sandboxing (`L0`), and OTel spans (`L10`), and creates chronic maintenance drag against upstream releases.

## Clean Upstream Installation & Adapter Boundary

| Scope | Canonical Upstream | Registry / Channel | Exact Verified Version (`2026-11-28`) | Clean Pinned Install Command | Post-Install Smoke / Verify Command |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Interactive App / CLI** | AGY Subagents, `/swarm`, `/run-workflow`, `/boost`, `/teamwork` | Bundled in AGY App & `agy` CLI | App `2.40.1` / CLI `1.5.22` | Bundled in Antigravity App & `agy` (bundled Python 3.8+ runtime; shipped `workflows/sota_convergence_audit.py` uses `TypeVar` + `from __future__ import annotations` for clean Python `3.8+` AST parsing; optional `ANTIGRAVITY_PYTHON` override for `3.12+`) | `agy --version && agy agents` |
| **Programmatic Python** | `google-antigravity` SDK (`SubagentConfig`, `beta.workflows`) | PyPI | `0.1.24` (`2026-11-19`) | `UV_PROJECT_ENVIRONMENT=.venv-sdk uv add --group sdk "google-antigravity==0.1.24"` *(wheel includes compiled `localharness` binary; isolate `.venv-sdk` away from `.venv-cloud`)* | `UV_PROJECT_ENVIRONMENT=.venv-sdk uv run --group sdk python -c "import google.antigravity as ag, sys, importlib.metadata as m; v = m.version('google-antigravity'); print(ag.__file__, v); sys.exit(v != '0.1.24')"` |

**Thin-Adapter Boundary:** Repositories contain only declarative `.agents/agents/<name>.md` personas (verifying exact tool names to avoid known hangs on misspelled tools) and concise `run_workflow` `.py` + `workflow.json` scripts using `agent()`, `parallel()`, `pipeline()` and `trajectory()`. CLI workflow scripts can use `call_tool()` when enabled for that run. SDK programs can use `beta.workflows.call_tool`. Zero custom agent-loop runners or polling supervisors.

## More Information

- Antigravity Swarm (`/swarm`): `https://antigravity.google/docs/swarm.md`
- Antigravity Dynamic Workflows (`/run-workflow`): `https://antigravity.google/docs/dynamic-workflows.md`
- Antigravity Custom Subagents: `https://antigravity.google/docs/subagents.md`
- Antigravity Boost (`/boost`) & Teamwork (`/teamwork`): `https://antigravity.google/docs/boost.md`, `https://antigravity.google/docs/teamwork.md`
- Antigravity SDK Subagents: `https://antigravity.google/docs/sdk/subagents.md`
- Repository Architecture & Registry: [Convergence Stack](../convergence-stack.md), [Clean Upstream Installation Registry](../clean-install-registry.md), [Manifest Guide](../manifest-guide.md)
