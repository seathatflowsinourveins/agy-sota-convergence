---
id: ADR-0010
layer: L8
status: accepted
date: 2026-12-02
decision-makers: SOTA Convergence Swarm (Verified 2026-12-12)
consulted: [sota-ecosystem, cross-session, changelogs, best-practices]
informed: [verifier, coordinator]
---

# ADR-0010: Deterministic Security, Permissions, and Fail-Closed Policy Gates (Layer L8)

## Context and Problem Statement

Autonomous coding agents execute shell commands, read and write repository files, invoke remote MCP tools, and actuate browser sessions across multi-surface Google Antigravity (AGY) workflows (`App v2.40.1`, `agy CLI v1.5.22`, `IDE` (`2.8.0` last evaluated; `2.9.0` published `2026-11-25`), 7 IDE Extensions, and `google-antigravity SDK 0.1.24`). Prompt-level Markdown instructions (`AGENTS.md`, `.agents/rules/*.md`) are probabilistic model guidance and cannot guarantee enforcement against prompt injection, shell metacharacter chaining, secret exfiltration, or credential-bearing browser sessions. At the same time, layering custom global `PreToolUse` Python shims across all workstation harnesses creates security over-engineering, hook-maintenance drift, and unnecessary latency when native OS sandboxes (`macOS Seatbelt`, Linux namespaces, Windows AppContainer) and native harness permission modes (`agentMode: "auto"`, Codex `workspace-write`, Claude `autoMode`/`--restricted`) already enforce deterministic host isolation. Where an opt-in repository or enterprise deployment *does* enable a security `PreToolUse` hook, Antigravity's native hook runtime fails open on non-zero exit codes and therefore requires a strict fail-closed wrapper (`exit 0` + `{"decision":"deny"}`).

How must Layer `L8` enforce least-privilege access, deterministic tool gating, browser actuation isolation, secret hygiene, and enterprise IAM/network perimeters strictly without duplicating `L0` OS/microVM sandboxes or inventing custom policy engines?

## Decision Drivers

- **Zero Probabilistic Security Boundaries:** Security invariants (`Deny > Ask > Allow`, secret path blocking, destructive command refusal) MUST be enforced mechanically outside the LLM context window.
- **Fail-Closed Hook Semantics:** Compensate deterministically for AGY's fail-open non-zero hook exit behavior so malformed JSON, timeouts, or unhandled exceptions block execution rather than silently allowing it.
- **Host-Verified Ground Truth:** Approval dialogs and policy evaluators MUST rely exclusively on host-verified runtime facts (parsed command line, canonical resolved path, Git diff, origin/redirect chain, MIME type), never model-generated summaries.
- **Disjoint Layer Separation (`L8` vs. `L0` / `L9` / `L10`):** `L8` exclusively owns `fine_grained_permission_policy_engine`, `fail_closed_deterministic_lifecycle_hooks`, `browser_actuation_isolation_and_masking`, and `enterprise_iam_vpc_sc_and_secret_hygiene`. Kernel/microVM isolation belongs to `L0`; behavioral red-teaming belongs to `L9`; distributed telemetry and manifest sealing belong to `L10`.
- **Zero-Self-Invention Discipline:** Reuse AGY's native permission engine, hook protocol, built-in isolated browser, enterprise IAM/VPC-SC controls, and pinned upstream static security scanners (`ruff`, `ty`, `ast-grep-cli`, `zizmor`, `actionlint` via `prek`, `gitleaks`, `osv-scanner`, `shellcheck`, `syft`) rather than building custom proxies or custom regex secret engines.

## Considered Options

1. **Option 1 (Adopted): AGY Native Permission Engine (`Deny > Ask > Allow`) + Fail-Closed `PreToolUse` Hook Wrapper + Built-In Isolated Browser + Pinned Upstream Static Security Gates + Enterprise IAM/VPC-SC & CaMeL Separation**
2. **Option 2 (Rejected): Probabilistic Markdown Guardrails Only (`AGENTS.md` / `.agents/rules/*.md` Security Prose)**
3. **Option 3 (Rejected): Custom Proxy / Hand-Rolled RBAC & Secret-Scanning Middleware Wrapping AGY Tools**
4. **Option 4 (Rejected): Fail-Open Shell-Script Hooks + Unisolated Personal Chrome Browser with `Always Allow` JavaScript**

## Decision Outcome

Chosen option: **Option 1 — AGY Native Permission Engine + Fail-Closed `PreToolUse` Hook Wrapper + Built-In Isolated Browser + Pinned Upstream Static Security Gates + Enterprise IAM/VPC-SC & CaMeL Separation**, because it delivers non-probabilistic, defense-in-depth enforcement directly atop AGY's native primitives and industry-standard static scanners while maintaining a strict thin-adapter boundary and zero self-invention.

Specifically, Layer `L8` mandates:
1. **Zero Custom Global Hooks / LLM-Native Full Automation (2026-11-28 Resolution):** On local developer workstations, AGY OS-native macOS Seatbelt sandbox (`enableTerminalSandbox: true`) + expanded `agentMode: "auto"` (`artifactReviewPolicy: "always-proceed"`) + native harness permissions (AGY `Deny > Ask > Allow`, Codex `workspace-write` + `canon-worker` denying `auth.json`, Claude `autoMode` / `--restricted`) replace custom global `PreToolUse` shims completely (**`0` custom global AGY hooks in `~/.gemini/config/hooks.json`, the only hooks file `audit_ecosystem_hygiene.py` `audit_hooks()` reads**, alongside Orca's name-exempt `orca-status` group; zero security over-engineering; `scripts/audit_ecosystem_hygiene.py --json --strict` passes with `native_sandbox_assumed: true` and `PASS (0 HIGH; 1 benign MEDIUM NESTED_SKILL_SKIPPED for built-in .system skills)` on macOS hosts with built-in `.system` skills, or `0` findings on minimal homes). Domain-specific guardrails remain strictly scoped to their dedicated project repositories—never global configs or generic plugins.
2. **Standing Permission Baseline (`Deny > Ask > Allow`):** Configure explicit `Deny` rules using **resolved absolute paths** (never unexpanded `~/` since Antigravity does not expand `~` in permission or customization manifests, and relative paths fail under the terminal sandbox on pinned `agy 1.5.22`): `command(rm -rf)`, `command(sudo)`, `command(regex:curl .*)`, `write_file(/Users/<your-user>/<workspace>/.git/)`, `write_file(/Users/<your-user>/<workspace>/.agents/hooks.json)`, `write_file(/Users/<your-user>/<workspace>/.agents/mcp_config.json)`, `read_file(/Users/<your-user>/.ssh)`, and `read_file(/Users/<your-user>/.aws)`. Rely on AGY's shell metacharacter matching rules (`permissions.md`): prefix rules still match pipelines and `&&`/`||`/`;` chains; an exact match is required only for `$(...)`, backticks, `<(...)`, `$((...))`, brace expansion, non-literal command names, network/FD redirections, and subcommand-executing flags.
3. **Opt-In Fail-Closed `PreToolUse` Lifecycle Hook Contract (Disabled by Default):** Opt-in fail-closed hooks ship **disabled by default** (`"enabled": false`) inside `plugins/agy-sota-practice/hooks.json` for regulated or untrusted repositories requiring custom synchronous interception. Whenever a security `PreToolUse` hook *is* enabled in a repo or plugin, it MUST execute inside a catch-all exception trap that emits valid JSON `{"decision":"deny","reason":"..."}` and exits with code **`0`** on any violation, malformed stdin, or runtime failure (compensating for AGY failing open on non-zero hook exits), validated against all 6 live `hooks.md` values (`allow`, `deny`, `ask`, `force_ask`, `auto_approve`, `deny_unless_prior_grant`).
4. **Browser Actuation Isolation & Masking:** Default to AGY's **Built-in Isolated Browser** (`App v2.30.0+`: IdP/payment page blocking, cross-origin iframe masking, scrubbed network logs, per-port `localhost` isolation, explicit-only sensitive Google subdomains, prompt-gated file uploads & blob downloads, blocked executable/markup downloads). When Chrome `/browser` is required, keep JavaScript execution policy strictly at `Request Review` or `Disabled`.
5. **Least-Privilege Credentials, Plugin Accounts & Enterprise Perimeter:** Authenticate via OAuth 2.0 PKCE (CIMD/DCR + App `v2.36.0` offline refresh tokens), Google ADC (`AGY_ADC_AUTH=true` / `google_credentials`), or plugin `variables` prompts; never hardcode bearer tokens or read/commit `.env*`, `~/.gemini/config/config.json`, or `mcp_oauth_tokens.json`. Scope MCP servers via `enabledTools` allowlists, pin multi-account CLI invocations with `AGY_ACCOUNT=<account-name>` (inspected via `list_plugin_accounts`), never rely on `_meta.ui.visibility: ["app"]` to hide tools in `agy` CLI, and enforce Gemini Enterprise SSO, BYOID/Workforce Identity Federation, `admin_settings.json` MDM policies, and Google Cloud VPC-SC (`businessaicode.googleapis.com`, `aiplatform.googleapis.com`) + regional PSC endpoints. Apply CaMeL capability separation (`arXiv:2503.18813`) by ingesting untrusted external content inside read-only subagents lacking shell, write, or network tools, and when automated compounding cycles consume cross-session handoffs, validate strict JSON schemas, host allowlists, and structured `(package, version)` tuples deterministically before any privileged mutation.
6. **Pinned Static Security & Supply-Chain Gates:** Enforce deterministic CI checks using upstream pinned `ruff`, `ty`, `ast-grep-cli`, `zizmor`, `actionlint` (`1.7.12`, wired via `prek` in `prek.toml`, `scripts/check.sh`, and CI for GitHub Actions workflow syntax/expression validation), `gitleaks`, `osv-scanner`, `shellcheck`, and `syft` (in this zero-third-party-runtime stdlib repository, `syft dir:.` inventories GitHub Actions workflows and repo files into CycloneDX for `osv-scanner`, and `uv.lock` is git-ignored in `.gitignore`; `pyproject.toml` enforces `[tool.uv] exclude-newer = "7 days"` for 7-day supply-chain cooldowns, and OSV scans all `14` pyproject pins via the CI step). **`trivy` pruning scope (`2026-12-05`):** `trivy` is pruned strictly from `agy-sota-convergence` (`mise.toml`, `UPSTREAM.md`, `clean_install_registry`) because it has zero AGY gate/workflow consumers and is redundant with `osv-scanner` for a stdlib repo; **`noesis` keeps `trivy` in L8** (`just security`, `just license-audit`, `.github/workflows/security.yml`).

**2026-12-19 L8 Living ADR Amendment (Fix-only permissions):**
- **Date:** `2026-12-19`
- **Evidence:** The earlier `Edit(tests/**)` and `Edit(evals/**)` examples lacked explicit project roots. The 17 ineffective path-scoped Claude write entries each had a matching `Edit` rule. Eleven pair with `Read`, six protect readable configuration and hooks. The two `live-age.txt` patterns deny reads only.
- **Consequence:** Preserve fail-closed sandbox settings. Apply `Edit(./tests/**)` and `Edit(./evals/**)` plus independent filesystem protection to fixers only. Keep authorized test authors writable. Probe denied reads, writes and allowed controls on each host before relying on the policy. Prior states remain traceable in Git.
- **Revisit condition:** Host permission semantics or the CI boundary changes.

**Guardrail decision (2026-12-03).** Native permissions, L0 isolation and enabled project hooks enforce access. The repository’s static gates inspect source and artifacts. A probabilistic assessment may flag a case for review. It cannot authorize an operation, override a denial, or establish that a tool is safe when the model times out or abstains. Keep global model-driven hooks and cloud inspection of tool output out of the workstation policy.

**Prospective Pi-only pilot.** The published `pi-warden@2.18.0` documents deterministic command checks and in-memory tracking from sensitive inputs to outbound actions in Pi. Evaluate only its offline subset in a disposable Pi 1.7.0 project. Leave cloud judgments and model downloads disabled. The separate Claude Code and Codex integrations have their own hook contracts. Neither inherits a Pi pilot result, and this release supplies no AGY integration for adoption here. Reject a global rollout. The similarly named `@y0usaf/pi-jev` and unscoped `pi-jev` identify different npm projects and neither is an approved enforcement dependency. [Pinned Warden modes](https://github.com/DevMortimer/pi-warden/blob/1b2d99bcbf1744a9d141c97cb46fed670bb74850/README.md) · [Claude hook scope](https://github.com/DevMortimer/pi-warden/blob/1b2d99bcbf1744a9d141c97cb46fed670bb74850/docs/claude-code.md) · [Codex hook scope](https://github.com/DevMortimer/pi-warden/blob/1b2d99bcbf1744a9d141c97cb46fed670bb74850/docs/codex.md) · [Scoped package](https://registry.npmjs.org/@y0usaf%2Fpi-jev/0.2.0) · [Unscoped package](https://registry.npmjs.org/pi-jev/0.8.0)

**Evidence required.** Use synthetic fixtures with expected allow and hold outcomes, no real secrets or destructive effects. Record missed denials, false holds on ordinary edit/test work, latency and observed outbound connections. Require all prohibited fixtures to stop before effects, zero outbound connections and a recorded benign baseline. Separate deterministic checks from any later model-scoring experiment. Local weights and newer package versions require their own provenance, cooldown and measurements. The npm 2.18.2 release is eligible for cooldown review on December 4. No pilot measurements are available here. [Package release history](https://registry.npmjs.org/pi-warden)

**2026-12-19 L8 Living ADR Amendment (Grand Reset Cooled Static-Gate Promotions — `ruff==0.17.7`, `ty==1.4.0`, `uv==0.13.14`):**
- **Date:** `2026-12-19`
- **Evidence:** Live PyPI JSON API verification (`2026-12-19T02:58Z`, `yanked=false`, OSI SPDX): `ruff==0.17.7` (`2026-12-10T16:21:38.636058Z`, `8.44d`, `MIT`; `0.17.8` held `1.41d`), `ty==1.4.0` (`2026-12-10T21:25:31.604846Z`, `8.23d`, `MIT`; `1.5.0` held `1.69d`), and `uv==0.13.14` (`2026-12-10T14:47:38.142725Z`, `8.51d`, `MIT OR Apache-2.0`; `0.14.0` held `1.17d`). Verified `astral-sh/setup-uv` `v10.4.2` accepts explicit `checksum:` and cross-verified `x86_64-unknown-linux-gnu-0.13.14` SHA-256 `7102a7a85acbd33cd847451ead0b1e955ce28029e17ddb6bcc2bbc35f8fa2595` identically against both the Astral `.sha256` release asset and `setup-uv` `main`'s `known-checksums.json`.
- **Consequence:** Promotes `ruff` (`0.17.6 -> 0.17.7`), `ty` (`1.1.0 -> 1.4.0`), and `uv` (`0.13.12 -> 0.13.14` with explicit CI checksum pinning on `setup-uv v10.4.2`) across `pyproject.toml`, `mise.toml`, `.github/workflows/*.yml`, `scripts/check.sh`, `.agents/skills/sota-convergence-audit/SKILL.md`, `UPSTREAM.md`, `docs/clean-install-registry.md`, and `manifest/compounding_manifest.v2.json`, preserving `0` custom global AGY hooks, `MAC_BROKER_PORTS=0`, and `0` `trivy` drift in `agy-sota-convergence` (prior states remain traceable in Git).
- **Revisit condition:** Amend in place when `ruff==0.17.8`, `ty==1.5.0`, or `uv==0.14.0` clear 7-day cooldown with zero yanks and verified gate parity.

**2026-12-17 L8 Living ADR Amendment (Wave 47–52 Zero-Legacy `0/0/0/0` Ratchet, `149/149` SHA-Pinned Actions, Zero-TOCTOU Eval-Transport Guards & `python -O` Invariant Parity):**
- **Date:** `2026-12-17`
- **Evidence:** External companion Wave 51 cross-repo static & security audit (recorded outside this checkout): `4/4` ecosystem repositories verified `dirty=0`, **`0/0/0/0`** active legacy-model violations, **`149/149`** external GitHub Actions 40-char SHA-pinned (`10` in `agy-sota-convergence`, `15` in `mac-sota-ecosystem`, `18` in `native-agent-stack/.github`, `106` in downstream consumer; excluding repo-local `./` actions), `0` credential leaks on `gitleaks` across all four `main` branches, pure-stdlib declarative lane-wiring verification preventing cross-lane credential/workload contamination (`6` lanes / `65` upstreams / `346` files), zero-TOCTOU closure-pinned callable `ToolSource` / strict `extra_body` allowlist / recursive fail-closed cache-TTL rank lattice in off-hot-path eval harnesses, and verified identical fail-closed behavior under both normal `python` and `python -O` (`0` bare `assert` runtime security guards).
- **Consequence:** Separates **Actual Current State (Observed)** from **Planned Target (Unshipped)** in place without minting `ADR-0013` (prior states remain traceable in Git):
  - **Actual Current State (Observed):** (1) **Zero-Bare-`assert` Security Invariant (`python` == `python -O`):** Every deterministic policy check, budget guard, path-escape guard, and lane-wiring validator MUST raise explicit typed exceptions rather than relying on `assert` statements stripped by `python -O`; (2) **Zero-TOCTOU Eval & Payload Hygiene:** Off-hot-path evaluation adapters MUST pin callable tool descriptors via immutable closures, restrict `extra_body` keys to explicit allowlists, validate nested cache-TTL fields recursively without silent fallback to shorter/unapproved TTLs, and meter whole-object DAG payloads before provider dispatch; (3) **Cross-Repo Supply-Chain & Zero-Legacy Floor:** Maintains `100%` 40-char SHA pinning across all external GitHub Actions (`149/149` ecosystem-wide), `0` active legacy-model violations across all four repositories, `0` custom global AGY hooks in `~/.gemini/config/hooks.json`, and `MAC_BROKER_PORTS=0`; and (4) **Cross-Host `shellcheck 0.12.0` Awareness:** Records that macOS `shellcheck 0.12.0` emits new `SC2337` diagnostics on `printf | grep -Eq` patterns that pass on older Linux CI runners, requiring clean POSIX/shellcheck-`0.12.0` scripting for all newly authored scripts.
  - **Planned Target (Unshipped):** Advance static gate pins (`ruff==0.17.7` cleared `2026-12-17T16:21Z`; `ty==1.4.0` clearing `2026-12-17T21:26Z`) in a dedicated cross-repo lockfile refresh wave once scheduled maintenance windows open, preserving `0` OSV/gitleaks/zizmor findings.
- **Revisit condition:** Amend in place when `ruff==0.17.7` or `ty==1.4.0` is promoted across `mise.toml`/`pyproject.toml`, or when static supply-chain or zero-TOCTOU gate requirements expand.

**2026-12-16 L8 Living ADR Amendment (Worker-Scoped Test/Eval Oracle Write-Lock `permissions.deny` Profile for Autonomous Convergence Loops):**
- **Date:** `2026-12-16`
- **Evidence:** Dec 2026 autonomous bug-fix reward-hacking analyses demonstrating that unconstrained coding workers weaken or delete test assertions / eval fixtures to achieve false-green passes when test files remain writable during fix-only convergence passes; paired with native harness `Deny > Ask > Allow` precedence across AGY (`write_file(<abs-repo>/tests/)`, `write_file(<abs-repo>/evals/)`) and Claude Code `2.1.x` (`permissions.deny`: `Edit(./tests/**)`, `Edit(./evals/**)`), requiring zero custom global hooks (`0` diff lines under `plugins/agy-sota-practice/` tree `afc5f844`).
- **Consequence:** Separates **Actual Current State (Observed)** from **Planned Target (Unshipped)** in place without minting `ADR-0013` (prior states remain traceable in Git): **Actual Current State (Observed)** — establishes a **worker-scoped test/eval oracle write-lock profile** at `L8` strictly for autonomous bug-fixing and SIM/PAPER convergence workers (requiring independent filesystem protection plus Claude `Edit` denies on `./tests/**` and `./evals/**` via native harness `permissions.deny` / resolved absolute AGY `write_file(...)` deny rules so fixing workers cannot weaken oracles to fake green), while explicitly preserving writable test paths for dedicated **TDD authoring roles** and human-reviewed test-expansion PRs (never locking out legitimate test authorship globally, and never adding custom global hooks in `~/.gemini/config/hooks.json`). **Planned Target (Unshipped)** — downstream consumer repositories running autonomous convergence fixers should bind this worker-scoped `permissions.deny` profile to fixer worktrees alongside `ADR-0011` zero-mock and mutation-testing ratchets.
- **Revisit condition:** Amend in place if AGY, Claude Code, or Codex introduces native role-scoped read-only path grants (`--read-only-paths`) or if downstream autonomous fixer workflows require refined oracle-path deny globs.

**2026-12-16 L8 Living ADR Amendment (Wave 26 Static Gate Parity & First-Class Native CLI Review Enforcement):**
- **Date:** `2026-12-16`
- **Evidence:** Live verified Wave 26 local static & security toolchain (`mise exec -- uv` `0.13.12` [distinct from host `uv 0.13.13` dated waiver], `ruff 0.17.6` [`0.17.7` uploaded `2026-12-10T16:21:38Z`, clears `2026-12-17T16:21Z`], `ty 1.1.0`, `prek 0.6.1`, `ast-grep 0.51.3`, `gitleaks 8.30.1`, `zizmor 1.33.1` `--strict-collection --offline --persona=pedantic`, `actionlint 1.7.12`, `osv-scanner 2.7.1`, `shellcheck 0.12.0`, `syft 1.57.2`), `REVIEW.md` fail-closed contract (`REVIEW.md:3` review surfaces & `REVIEW.md:40-47` Required Verification Gates), and macOS live CLI checks (`claude 2.1.348`, `codex 0.177.3`, `agy 1.5.30`).
- **Consequence:** Reaffirms the non-probabilistic `L8` static/supply-chain gate stack (`uv`, `ruff`, `ty`, `prek`, `ast-grep`, `gitleaks`, `zizmor`) and integrates native CLI adversarial reviews (`Claude Code 2.1.348` `/code-review`, `Codex CLI 0.177.3` `codex review` / `codex exec -m gpt-6.3-astra -c model_reasoning_effort="xhigh"`, and AGY `/swarm` `@verifier` — named as canonical review surfaces in `REVIEW.md:3`) alongside the deterministic Required Verification Gates Before Approval (`REVIEW.md:40-47`: `mise exec -- bash scripts/check.sh` and `zizmor --strict-collection --offline --persona=pedantic .`) while keeping zero custom global hooks (`0` in `~/.gemini/config/hooks.json`), `MAC_BROKER_PORTS=0`, and zero `trivy` drift in `agy-sota-convergence`. Prior states remain traceable in Git.
- **Revisit condition:** Amend in place when cooldown-held static checkers (`ty==1.4.0` [`2026-12-17T21:26Z`], `ruff==0.17.7` [`2026-12-17T16:21Z`]) clear the 7-day release gate or when `REVIEW.md` fail-closed checks expand.

**2026-12-14 L8 Living ADR Amendment (Wave 5A Cooled Gate Provisioner Promotions — `prek==0.6.1`, `mise==2026.12.4` & Strict Holds on `ty`/`inspect-ai`/`skillevaluator`):**
- **Date:** `2026-12-14`
- **Evidence:** Live GitHub Releases and PyPI JSON API verification (`2026-12-14T18:28Z`, `0` yanks): `j178/prek` `v0.6.1` (`2026-12-07T08:24:33Z`, `7.42d`, `draft=false`, `prerelease=false`) and `jdx/mise` `v2026.12.4` (`2026-12-06T11:05:15Z`, `8.31d`) cleared `>= 7d` cooldown, whereas `ty==1.4.0` (`2026-12-10T21:26:22Z`, `3.88d`, clears `2026-12-17T21:26Z`), `inspect-ai==0.3.297` (`2026-12-09T21:02:26Z`, `4.89d`, clears `2026-12-16T21:02Z`; skip vulnerable `0.3.295` *[2026-12-16 Clarifying Erratum: `GHSA-842h-2m37-r4xw` affects all `< 0.3.297` versions including retained `0.3.292` and skipped `0.3.295` — trusted/offline datasets in isolated containers only until cleared per `ADR-0011`]*), and `skillevaluator==1.4.0` (`2026-12-11T07:07:01Z`, `3.47d`, clears `2026-12-18T07:07Z`) remain strictly held in cooldown (`fnox` is unpinned in Layer-A `agy-sota-convergence`).
- **Consequence:** Promotes `prek` (`0.6.0 -> 0.6.1` in `mise.toml`, `prek.toml`, and `docs/clean-install-registry.md`, continuing to wire `actionlint 1.7.12` across `scripts/check.sh` and CI) and CI `mise` (`2026.12.3 -> 2026.12.4` in `.github/workflows/sota-convergence-gates.yml`) while strictly holding `ty==1.1.0` (holding vs. Dependabot #92 `1.2.0` pending `1.4.0` clearance `2026-12-17`), `inspect-ai==0.3.292`, `skillevaluator==1.3.1`, and `uv==0.13.12`. Prior states remain traceable in Git.
- **Revisit condition:** Amend in place when `inspect-ai==0.3.297` (`2026-12-16T21:02Z`), `ty==1.4.0` (`2026-12-17T21:26Z`), `ruff==0.17.7` (`2026-12-17`), or `skillevaluator==1.4.0` (`2026-12-18T07:07Z`) clear 7-day cooldown with zero CVEs.

**2026-12-12 L8 Living ADR Amendment (Claude Code `2.1.x` Native `permissions.deny` & Built-In OTel Superseding Custom Claude Hooks Under Delete-to-Add):**
- **Date:** `2026-12-12`
- **Evidence:** Owner `2026-12-12 02:21 EST` constitutional convergence directive (`adr-madr4-review`, `0` `ADR-0013`) paired with verified December 2026 Claude Code `2.1.x` native permission-engine (`deny -> ask -> allow` precedence) and built-in OpenTelemetry configuration semantics (`CLAUDE_CODE_ENABLE_TELEMETRY=1`, `OTEL_LOG_USER_PROMPTS=0`).
- **Consequence:** Codifies **Claude Code `2.1.x` native `permissions.deny` (`deny -> ask -> allow`)** alongside AGY OS Seatbelt + `Deny > Ask > Allow` and Codex `workspace-write` as the deterministic workstation access boundary, superseding custom Claude security and telemetry hooks under **Delete-to-Add** (`ADR-0001`). Cross-links `ADR-0012` for built-in Claude Code OpenTelemetry (`CLAUDE_CODE_ENABLE_TELEMETRY=1`, `OTEL_LOG_USER_PROMPTS=0`, OTLP `http://127.0.0.1:4318` strictly where a verified local collector is actively listening, and zero-dead-socket `OTEL_METRICS_EXPORTER=none` / `OTEL_LOGS_EXPORTER=none` on hosts without a local collector, preserving `MAC_BROKER_PORTS=0`). Custom hooks remain strictly opt-in, disabled by default in `plugins/agy-sota-practice/hooks.json`, and scoped to regulated project repositories. Prior states remain traceable in Git.
- **Revisit condition:** Amend in place if Claude Code `2.1.x` changes native `permissions.deny` evaluation precedence, if built-in OpenTelemetry exporter controls change defaults, or if a regulated repository requires an opt-in fail-closed hook beyond native permissions.

**2026-12-11 L8 Living ADR Amendment (Mode A Technical Path-Deny & `srt` Mitigation + Wave 4 Scanner Pins):**
- **Date:** `2026-12-11`
- **Evidence:** Wave 4 security hygiene and toolchain convergence (`ty==1.1.0` published `2026-12-03T11:09:36Z`, `shellcheck@0.12.0` in `mise.toml` while keeping PyPI `shellcheck-py` at `0.11.0.1`, `step-security/harden-runner@v2.24.0` `a0aec960f8e7f7f2a0335a089fb53d28a4bedeab`, `0` yanks) paired with Mode A technical path-deny and `srt` isolation mitigation verification.
- **Consequence:** Documents Mode A technical path-deny policies paired with `srt` containment mitigation at `L8` (complementing `ADR-0002` `L0` isolation without re-introducing custom global hooks) and promotes pinned static gates to `ty==1.1.0` and `shellcheck==0.12.0` (`mise.toml`) while keeping `zizmor==1.33.1` co-pinned across `mise.toml` and `pyproject.toml` `[dependency-groups].dev` for PATH + Gate 13 OSV PyPI coverage. Prior states remain traceable in Git.
- **Revisit condition:** Amend in place when `L8` static scanners clear future 7-day cooldown waves or when Mode A path-deny / `srt` policy contracts evolve.

**2026-12-08 Cross-Plane SOTA Charter & V1.1 In-Place Living ADR Amendment (Non-Bureaucratic Hygiene, Anti-False-Green & Telemetry Boundary):**
- **Date:** `2026-12-08`
- **Evidence:** Owner `2026-12-08` Cross-Plane SOTA Charter propagation plus prior `2026-12-06` C5 template/telemetry receipts (`AGENTS.md <= 45L / <= 1,600c`, `0` HTML comments, `0` duplicate `SOUL`/`AGENTS` templates, pinned `opentelemetry-sdk==1.45.2`/`mlflow==3.18.0`/`inspect-ai==0.3.292`, `tests/test_v11_templates_and_consumers.py`, `bash scripts/check.sh` `15/15` zero-skip).
- **Consequence:** Enforces four fail-closed `L8` boundaries in place (prior states remain traceable in Git): (1) **Basic Non-Bureaucratic Security Hygiene** — zero raw secrets, loopback-only local listeners (`127.0.0.1`), `MAC_BROKER_PORTS=0` (outbound-only Mac), pinned supply chain (`gitleaks`, `zizmor`, `actionlint`, `syft`/`osv-scanner`), and zero custom global hooks over-engineering; (2) **Irreducible Human Gates & Unthrottled SIM/PAPER** — resolve autonomously and reserve only irreducible human gates (login/credentials, real-capital LIVE orders, destructive restarts, OS UAC, physical consent) for the owner without gating or throttling sandboxed SIM/PAPER experimental lanes (`ADR-0002`); (3) **Strict Anti-False-Green Empirical Grading** — completion claims require fresh verbatim gate/command output (`bash scripts/check.sh`, zero skipped), never partial or unverified runs; and (4) **Template Hygiene & Split OTel Boundary** — short root `AGENTS.md` pointer (`<= 45L / <= 1,600c`), single canonical `templates/SOUL.template.md` + `templates/AGENTS.template.md` (`delete_to_add_policy`), and allowlist-redacted OTel `gen_ai.*` metrics -> Prometheus/Grafana, traces -> MLflow `3.18.0` OTLP (`127.0.0.1:5000` WSL), and eval logs -> Inspect View via `templates/consumers/otel_genai_routing.py`.
- **Revisit condition:** Amend in place when AGY updates customization discovery limits, when a pinned L8 static scanner or OTel package clears cooldown and is promoted, when a live pre-export OTel redaction processor is measured in production, or when the `2026-12-08`/`2026-12-10` Cross-Plane SOTA Charter (irreducible human gates, non-bureaucratic hygiene, `MAC_BROKER_PORTS=0`, or anti-false-green verification gates) is revised by the owner.

### Consequences

- **Good:** Native permissions and the opt-in hook deny covered operations before execution. L0 supplies OS sandboxing (Linux native kernel namespaces, macOS `sandbox-exec` Seatbelt SBPL, Windows 11 24H2+ AppContainer Process Security Environments).
- **Good:** Every rule graduated from Markdown prose into a `PreToolUse` hook or static scanner triggers **delete-to-add** removal of the redundant prose from `AGENTS.md`, shrinking token overhead.
- **Bad:** Adds minor per-tool-call latency (typically `<50 ms` for a local stdlib Python `PreToolUse` hook) and requires engineers to substitute explicit absolute home paths (no `~/`) in standing `Deny` rules.
- **Neutral:** Enterprise MDM (`admin_settings.json`) and VPC-SC apply to App, CLI, Extensions, and SDK, while standalone Antigravity IDE (`2.8.0` last evaluated; `2.9.0` published `2026-11-25`) remains non-Enterprise (`enterprise_supported: false`).

### Confirmation

Execute the following deterministic fitness functions from the repository root (all commands MUST exit `0`):

```bash
# 1. Fail-closed PreToolUse hook self-test (malformed stdin + real AGY schema protected .env deny + benign allow)
printf '{invalid-json' | python3 .agents/scripts/pre_tool_fail_closed.py | python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d["decision"]=="deny" else 1)'
printf '{"toolCall":{"name":"read_file","args":{"Path":".env.local"}},"workspacePaths":["/tmp/ws"]}' | python3 .agents/scripts/pre_tool_fail_closed.py | python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d["decision"]=="deny" and "protected file" in d.get("reason","").lower() else 1)'
printf '{"toolCall":{"name":"read_file","args":{"Path":"/tmp/ws/README.md"}},"workspacePaths":["/tmp/ws"]}' | python3 .agents/scripts/pre_tool_fail_closed.py | python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d["decision"]=="allow" else 1)'

# 2. Repo hook unit tests, static lint, type, GitHub Actions, and secret gates
python3 -m unittest tests/test_hooks_and_handoff.py -v
ruff check . && ruff format --check .
ty check
zizmor --strict-collection --offline .github/workflows/
prek run actionlint --all-files
gitleaks dir --redact .

# 3. Verify standing deny rules contain zero unexpanded tilde (~/) paths, canonical templates & OTel redaction contract, and all 18 manifest gates pass
python3 scripts/verify_manifest.py --verify
python3 -m unittest tests/test_v11_templates_and_consumers.py -v
```

## Pros and Cons of the Options

### Option 1: AGY Native Permission Engine + Fail-Closed `PreToolUse` Hook Wrapper + Built-In Isolated Browser + Pinned Static Security Gates + Enterprise IAM/VPC-SC & CaMeL Separation

- **Good:** Zero custom policy engine to maintain; directly leverages AGY's host-verified approval facts, shell metacharacter parser, built-in browser masking, and enterprise IAM/VPC-SC.
- **Good:** Passes all 5 Zero-Self-Invention falsification checks: upstream primitives exist natively, the fail-closed hook wrapper stays a thin declarative adapter (`<=220` SLOC stdlib Python, programmatically verified in Gate `[15]`) serving as defense-in-depth behind AGY's OS sandbox (`L0`) and native `permissions.deny`, all scanners are version-pinned, zero upstream forks are required, and prose rules are deleted on escalation.
- **Bad:** Requires maintaining pinned versions across 9 upstream static security CLIs in `mise.toml` and `pyproject.toml`.

### Option 2: Probabilistic Markdown Guardrails Only (`AGENTS.md` / `.agents/rules/*.md`)

- **Good:** Zero setup friction and zero tool-call latency.
- **Bad:** Trivially defeated by indirect prompt injection in repository files, MCP responses, or web pages; ETH Zurich (`arXiv:2602.11988`) also showed verbose context prose inflates token costs by `>20%` without reliable compliance. **Rejected.**

### Option 3: Custom Proxy / Hand-Rolled RBAC & Secret-Scanning Middleware

- **Good:** Full control over bespoke policy syntax.
- **Bad:** Fails the **Zero-Self-Invention falsification gate** on every axis: duplicates AGY's native permission engine, duplicates `gitleaks`/`osv-scanner`/`ast-grep` (and `trivy` in `noesis`), introduces maintenance drift on every AGY tool-schema release, and widens the trusted computing base. **Rejected.**

### Option 4: Fail-Open Shell-Script Hooks + Unisolated Personal Chrome with `Always Allow` JavaScript

- **Good:** Quick ad-hoc bash snippets and access to existing logged-in browser tabs.
- **Bad:** Any `jq` parse error or bash crash exits non-zero, causing AGY to fail open and permit blocked commands; unisolated personal Chrome exposes authenticated IdP/banking/cloud cookies to indirect web prompt injection. **Rejected.**

## Clean Upstream Installation & Adapter Boundary

All versions below are verified live against PyPI JSON API and GitHub Releases API as of `2026-11-28` (zero global `pip` pollution; zero unpinned `curl | sh` installers):

| Component | Channel | Verified Pin (`2026-11-28`) | Clean Pinned Install Command | Post-Install Verify Command |
| :--- | :--- | :--- | :--- | :--- |
| AGY Permissions, Hooks & Built-In Isolated Browser | Bundled in AGY App / CLI | App `2.40.1` / CLI `1.5.22` | Bundled natively (zero extra install; zero custom global hooks required under OS Seatbelt + `agentMode: "auto"`) | `agy --version` |
| `ruff` | PyPI (`uv tool`) | `0.17.7` | `uv tool install ruff==0.17.7` | `ruff --version` |
| `ty` | PyPI (`uv tool`) | `1.4.0` | `uv tool install ty==1.4.0` | `ty --version` |
| `ast-grep-cli` | PyPI (`uv tool`) | `0.51.3` | `uv tool install ast-grep-cli==0.51.3` | `ast-grep --version` |
| `zizmor` | PyPI (`uv tool`) | `1.33.1` | `uv tool install zizmor==1.33.1` | `zizmor --version` |
| `gitleaks` | GitHub Release (`mise`) | `v8.30.1` | `mise use gitleaks@8.30.1` | `gitleaks version` |
| `actionlint` | GitHub Release (`mise` + `prek`) | `v1.7.12` | `mise use actionlint@1.7.12` | `prek run actionlint --all-files` |
| `osv-scanner` | GitHub Release (`mise`) | `v2.7.1` | `mise use osv-scanner@2.7.1` | `osv-scanner --version` |
| `shellcheck` | GitHub Release (`mise`) | `v0.12.0` *(PyPI `shellcheck-py` kept at `0.11.0.1`)* | `mise use shellcheck@0.12.0` | `shellcheck --version` |
| `syft` | GitHub Release (`mise`) | `v1.57.2` | `mise use syft@1.57.2` | `syft version` |

**Thin-Adapter Boundary:** Custom code in `L8` is strictly restricted to declarative JSON permission/hook manifests (`.agents/hooks.json`, `.agents/templates/permissions.baseline.json`, `admin_settings.json`, `ast-grep` YAML rules) and minimal stdlib-only fail-closed `PreToolUse` / `Stop` Python adapters (`.agents/scripts/pre_tool_fail_closed.py`, `<=220` SLOC enforced programmatically in Gate `[15]`) that provide defense-in-depth pattern/path checks behind AGY's OS sandbox (`L0`) and native `permissions.deny`, mapping stdin tool payloads to AGY's documented `{"decision":"deny"}` schema. Regex checks in hooks are defense-in-depth—never a substitute for kernel/OS confinement or native `permissions.deny`. Never re-implement secret regex engines, vulnerability databases, SBOM parsers, or browser sandboxes.

## More Information

- Antigravity Permissions Specification: https://antigravity.google/docs/permissions.md
- Antigravity Lifecycle Hooks Specification: https://antigravity.google/docs/hooks.md
- Antigravity OS Sandbox Specification (`L0` boundary reference): https://antigravity.google/docs/sandbox.md
- Antigravity Browser Security & Isolation: https://antigravity.google/docs/browser.md and https://antigravity.google/docs/ide/browser.md
- Antigravity Enterprise IAM, MDM & VPC-SC: https://antigravity.google/docs/enterprise.md
- CaMeL Capability Separation (`arXiv:2503.18813`): https://arxiv.org/abs/2503.18813
- Upstream Static Security Tools: https://docs.astral.sh/ruff/, https://docs.astral.sh/ty/, https://ast-grep.github.io/, https://docs.zizmor.sh/, https://github.com/rhysd/actionlint, https://github.com/gitleaks/gitleaks, https://google.github.io/osv-scanner/, https://www.shellcheck.net/, https://github.com/anchore/syft
- Repository Cross-References: [Convergence Stack](../convergence-stack.md), [Clean Install Registry](../clean-install-registry.md), [Manifest Guide](../manifest-guide.md)
