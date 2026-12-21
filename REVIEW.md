# Code Review Contract (`seathatflowsinourveins/agy-sota-convergence`)

Canonical fail-closed review standard for automated and opposite-family PR reviews (`2026-12-21` native Claude Code `2.1.354` `--model claude-opus-5-6` `/code-review` & `/eval-builder` promoting `claude-opus-5-6` + `claude-sonnet-5-6` superseding `claude-fable-5-2`; `2026-12-19` comparisons subject to per-machine qualification under ADR-0004, prior Claude Code `2.1.352`, Codex `0.179.0` `codex review` / `codex exec -m gpt-6.3-astra -c model_reasoning_effort="xhigh"`, AGY `1.6.0` `/swarm` `@verifier`, and Gemini PR review). The December 16 Mac checks covered Claude `2.1.348`, Codex `0.177.3` and AGY `1.5.30`. Recheck CLI behavior on each admitted host. **Rule-loading trust boundary (`473/e21453`):** Claude Code `/code-review` loads trusted base/default `REVIEW.md` automatically, whereas Codex, AGY, and Gemini reviewers do not auto-load `REVIEW.md` and require explicit operator/prompt input anchored to the trusted base ref (never untrusted PR-head overrides). Every finding must cite an exact file path, line range, and reproducible verification command or counterexample.

## Severity & Merge Policy

- **P0 / P1 (Block Before Merge):** Any violation of the invariants below, unsealed manifest/ADR drift, unintended plugin mutation, supply-chain regression, secret exposure, or unverified safety/policy claim.
- **P2 (Fix or Explicitly Track):** Stale documentation versions, missing negative-control tests, or narrow edge-case precision gaps.
- **Merge Strategy:** This repository requires **`--merge`** (rejects `--squash`); never bypass `prek` (`--no-verify`) or branch rulesets (`--admin`).

## Fail-Closed Review Invariants

### 1. Bounded `12/12` MADR 4.0.0 ADR Bijection (`L0`–`L10`)
- Strictly **`12/12`** ADRs under `docs/adrs/` (`ADR-0001` `META` + `ADR-0002..0012` mapped 1:1 to `L0`–`L10`); **`0` `ADR-0013`** or stray/nested `*.md` files under `docs/adrs/` (excluding `docs/adrs/CATALOG.md`).
- All Living ADR amendments occur in place in uniform newest-first order with exact `- **Date:** \`YYYY-MM-DD\`` (no trailing prose on the `Date` bullet), `- **Evidence:**`, `- **Consequence:**` explicitly noting `traceable in Git`, and `- **Revisit condition:**`.

### 2. `plugins/agy-sota-practice/` Seal Immutability (`v3.6.0`)
- Docs, ADR, manifest, and governance PRs MUST produce **`0` diff lines** under `plugins/agy-sota-practice/` (preserving signed plugin tree integrity across Mac/WSL installs).
- Any intentional plugin change MUST run `make sync-plugin` (`8/8` SHA-256 byte parity), preserve opt-in `"enabled": false` hooks and `inheritMcp: false` on `sota-auditor`, pass `agy plugin validate --strict --json` (`0` errors, `0` warnings), and preserve canonical `agentskills.io` `evals/evals.json` negative cases.

### 3. Manifest Seal & Tracked-Corpus Parity
- Any change to `docs/adrs/`, `manifest/compounding_manifest.v2.json`, or tracked repository files MUST update `saturation_proof.research_corpus_files` (1:1 sorted match with `git ls-files`), re-run `make seal` (`18/18` gates PASS), and update `docs/manifest-guide.md` (canonical root `sha256=...`, byte count, and 12/12 ADR SHA-256 ledger).
- Keep all programmatic SLOC caps intact (`pre_tool_fail_closed.py <= 220`, `cross_session_hooks.py <= 220`, `sota_convergence_audit.py <= 300`, `audit_ecosystem_hygiene.py <= 800`, `verify_manifest.py <= 2500`).

### 4. Supply-Chain, GitHub Actions & Zero-Secret Hygiene
- **`0` unpinned GitHub Actions:** Every external workflow `uses:` must be pinned to a full 40-char commit SHA (exempting repo-local `./` actions and `docker://...@sha256:` image digests per `scripts/verify_manifest.py`) with `step-security/harden-runner` and least-privilege `permissions: {}`.
- **Routine version-update cooldown vs. security updates:** Lockfiles and Dependabot (`uv`, `github-actions`) enforce the **7-day release cooldown** strictly for routine version updates; security updates / urgent CVE fixes are triaged separately and MUST never silently bypass cooldown without an explicit documented `[tool.uv.exclude-newer-package]` exception or verified security-advisory review, while interactive harnesses follow upstream-stable per machine (retaining `agy 1.5.22` in `mise prune.exclude`).
- Must pass `zizmor --strict-collection --offline --persona=pedantic .` (`0` findings), `prek run actionlint --all-files` (`0` findings), `syft` + `osv-scanner --no-resolve` (`0` CVEs), and `gitleaks dir` & `git` (`0` leaks).
- Never read, print, or commit raw secrets (`.env*`, `age.txt`, tokens, credentials, `config.json`); reject tilde (`~/`) paths in sandbox deny rules and fail-open non-zero `PreToolUse` hook exits.

### 5. Lane-1 OAuth vs. Lane-2 `banked_api` Airgap & `MAC_BROKER_PORTS=0`
- **Lane-1 Interactive Consumer OAuth** stays 100% first-party native across all CLIs; consumer-OAuth/stealth proxying is hard-banned. **Caller-side filtering vs. verified host authorization (`473/e21453`):** `dispatch_route.py gateway` performs caller-side candidate filtering only (it excludes routes paired with non-`api-key`/`local-model` kinds and falls through to surviving eligible `api-key`/`local-model` routes at `exit=0`, holding fail-closed `exit=3` strictly when zero eligible routes remain, `binding` is invalid, or a surviving eligible route is malformed/unresolved or under `binding == "omniroute-direct"` uses `auto/*` or `combo/*`, while broad cross-route mixed pools stay policy-prohibited) and does **not** establish verified executing-host gateway authorization, restricted-key refusal, or provider-side enforcement (which belong strictly to the executing host's owner policy such as `seathatflowsinourveins/mac-sota-ecosystem` `ADR-0004`).
- **Lane-2 `banked_api`** (`fnox exec --profile banked_api --no-defaults`) admits seamless `direct <-> omniroute-direct` (`http://127.0.0.1:20128`, `OMNIROUTE_EMERGENCY_FALLBACK=false`, zero combo routing; subject to verified host authorization alongside `dispatch_route.py` caller filtering for `api-key` and `local-model` non-OAuth routing).
- Enforce `MAC_BROKER_PORTS=0` and `127.0.0.1` loopback-only bindings; reject `0.0.0.0` listeners.

### 6. Owner Rule #4 Dual-Workhorse Routing & Zero Banned Wrappers
- `L1` `multi_model_workhorse_routing`: **`Gemini 4 Neon`** (`agy 1.6.0`) + **`GPT-6.3-Astra`** (`codex 0.179.0`, Standard service `service_tier="default"`, `fast_mode=false`, `xhigh` / `persistent` frontier reasoning) are primary dual workhorses; under Claude Code (`2.1.354`; prior `2.1.352` / `2.1.348`), **`claude-opus-5-6`** (`Claude Opus 5.6`, released `2026-12-21`, `FrontierCode 2.0 57.6%`, `AutomationBench ~63%`, flat `$4/M` in / `$20/M` out, `$0.20/M` cache read) and **`claude-sonnet-5-6`** serve as the primary native CLI frontier models superseding **`claude-fable-5-2`** (with **`claude-opus-5-5-high`** / **`claude-sonnet-5-5-high`** retained strictly as AGY-hosted partner fallback until Antigravity exposes `5-6` in its swarm roster); the **`<= 50%`** weekly cap applies strictly to superseded **`claude-fable-5-2` alone** (per Owner rulings `Mac 519/e21282` and `551/e23006`/`551/e23072`, Anthropic's built-in Fable pool already caps Fable at up to 50% of shared weekly, so default routing omits extra `--fable-max-used-percent` caps and relies on Anthropic's 50% shared pool + standing `15%` reserve floor `usedPercent <= 85%`, while explicit `--fable-max-used-percent <N>` stays strictly opt-in and `claude-fable-5-2` retains its Sentinel prohibition; **`claude-opus-5-6`** and **`claude-sonnet-5-6`** are exempt from the Fable `<= 50%` cap, and **`claude-opus-5-5`** is NOT subject to the Fable `<= 50%` cap and remains unthrottled under its own plan windows across the operational 2-account default, expandable to 8 per owner directives). Use opposite-family verification (`Gemini <-> GPT <-> Claude`).
- Reject all retiring Nov-30 model slugs in active slots, all policy-banned meta-harness wrappers (`OMC`, `OMX`, `OMO`, `Ruflo`, `OpenClaw`, `BMAD-METHOD`), and any excluded standalone peer pins (`oh-my-pi`/`omp`) inside Layer-A repo configs (`pyproject.toml`, `orca.yaml`, `mise.toml`; enforced programmatically by Gate `[18]` `BANNED_WRAPPER_RE` / `EXCLUDED_HARNESS_RE` config/manifest scans and `ADR-0004`/`ADR-0005`/`ADR-0011` Delete-to-Add policy).

### 7. Sentinel Critique Rubric, Decisive->Cautious Ordering, Outer Budgets & Post-Compaction Re-Read
- **Low-Openness / Low-Agreeableness Sentinel Stance:** Treat every claim, diff summary, and reported green check as unverified until corroborated by exact `file:line` inspection or fresh verbatim command output; ban sycophantic agreement or softening of P0/P1 defects.
- **Decisive-First -> Cautious-Second Cross-Family Ordering:** Pair decisive implementation / Seat-1 technical review with cautious opposite-family Sentinel verification (`Gemini <-> GPT <-> Claude`). For Claude Code native evals, keep `/eval-builder` (`.claude/code-review/eval/`, `ANTHROPIC_API_KEY` unset, `claude >= 2.1.346`, non-Opus-5 model) strictly in the `<= 50%` subscription lane, and pair `/code-review` + `codex exec review` / `openai/codex-action` (split-job CI: read-only review -> comment publisher) across subscription and banked-API lanes.
- **Outer-Loop Budgets, Oracle Write-Locks & Post-Compaction Re-Anchor:** Verify autonomous loops carry explicit native caps (`codex` `[goals] max_goal_token_budget` / `[agents] max_concurrent_threads_per_session`, `claude` `--max-turns` / `--max-budget-usd` / `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`, SDK `BudgetConfig(scope=LIFETIME)`), autonomous fixers respect worker-scoped `tests/**`/`evals/**` oracle write-locks without mocking away failures, and long-horizon sessions re-read `AGENTS.md` + sealed `handoff_packet.json` from disk immediately after any context compaction.

### 8. Zero-Self-Invention `.py` Debt Ratchet, OPA Rego v1 & Clean Upstream Install Practice
- Enforce declarative OPA `v1.23.3` Rego v1 (`policy/zero_self_invention_agy.rego`, `opa test --fail-on-empty policy -v` plus live repo-derived `opa eval`, provisioned in CI via SHA-256 verified binary or locally via `mise use -g opa@1.23.3`) and `[self_invention_debt_register]` (`ratchet_cap <= 5`, zero `max_loc` growth against frozen baseline) alongside clean pinned upstream installs (`mise`, `uv --locked`, `ast-grep`, `gitleaks 8.30.1`, `ocr v1.14.16`). Keep `plugins/agy-sota-practice/` sealed (`0` diff lines on governance PRs).

## Required Verification Gates Before Approval

```bash
opa test policy -v
mise exec -- bash scripts/check.sh
zizmor --strict-collection --offline --persona=pedantic .
```

- Expect **`ALL 15 CHECKS PASSED (15/15 executed, 0 skipped)`**, `18/18` manifest gates, `0` skipped unittests, `0` `zizmor` findings, `0` `actionlint` findings, `0` `gitleaks` leaks, `0` `ast-grep` findings, and `agy plugin validate --strict` `0` errors / `0` warnings.
