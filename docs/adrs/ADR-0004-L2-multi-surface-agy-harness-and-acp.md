---
id: ADR-0004
layer: L2
status: accepted
date: 2026-12-03
decision-makers: SOTA Convergence Swarm (Verified 2026-12-11)
consulted: [sota-ecosystem, cross-session, changelogs, best-practices]
informed: [verifier, coordinator]
---

# ADR-0004: Multi-Surface Google Antigravity Harness, 7 IDE Extensions & ACP Interoperability (`L2`)

## Context and Problem Statement

Layer `L2` defines the developer-facing agent harness surfaces—how engineers and automated pipelines launch sessions, inspect diffs/artifacts, attach context, load customizations (`.agents/`, `~/.gemini/config/`), and integrate with existing IDEs without causing surface drift or editor lock-in.

Since Google I/O on May 19, 2026, Google Antigravity split from a monolithic VS Code fork into **five official product surfaces** sharing one underlying agent harness (`https://antigravity.google/llms.txt`): **Antigravity App (2.0)**, Go-based **Antigravity CLI (`agy`)**, **Antigravity Extensions** (7 IDE integrations), **Antigravity Python SDK (`google-antigravity`)**, and standalone **Antigravity IDE**. Simultaneously, legacy consumer **Gemini CLI** stopped serving individual/Google AI Pro/Ultra accounts on **June 18, 2026** (`https://github.com/google-gemini/gemini-cli/blob/main/README.md`), and the industry converged on **Agent Client Protocol (`ACP`)** (Zed + JetBrains, v2 Preview Nov 20, 2026) as "LSP for AI coding agents."

Without a strict `L2` architecture decision, teams suffer three failure modes: (1) fragmenting skills/rules across incompatible IDE-only or CLI-only paths (`~/.gemini/skills/` shadowing `~/.gemini/config/skills/`), (2) deploying standalone Antigravity IDE in Gemini Enterprise environments where Enterprise sign-in is unsupported (`faq.md`, `enterprise.md`), or (3) building brittle custom PTY wrappers around CLIs instead of using `agy -p "$PROMPT" --output-format stream-json --json-schema "$SCHEMA"`, `agy acp`, or the Python SDK.

## Decision Drivers

- **Single Shared Customization Graph Across Surfaces:** Write rules (`AGENTS.md`, `.agents/rules/*.md`), skills (`.agents/skills/*/SKILL.md`), hooks (`hooks.json`), plugins (`plugin.json`), and MCP configs (`mcp_config.json`) once with automatic discovery across all interactive surfaces (App, CLI, IDE Extensions) and explicit `LocalAgentConfig(skills_paths=...)` binding in programmatic Python SDK runs.
- **Zero Editor Lock-In via Native ACP (`agy acp`):** Support engineers in VS Code, Visual Studio, Eclipse, JetBrains, Android Studio, Zed, and Xcode without forcing IDE migration.
- **Enterprise Auth & Governance Parity:** Ensure every recommended enterprise surface supports Gemini Enterprise / Workforce Identity Federation (WIF), regional inferencing, and `admin_settings.json` policy controls.
- **Right Surface Per Task Modality:** Match visual/browser/MCP-App workflows to App 2.0, fast terminal/SSH/CI pipelines to `agy`, inline code edits to IDE Extensions, and embedded programmatic automation to `google-antigravity`.
- **Zero Custom Harness Wrapper Self-Invention:** Ban ad-hoc PTY screen-scrapers, custom CLI wrappers, and legacy consumer Gemini CLI tooling.

## Considered Options

1. **Option 1 (Chosen): Unified AGY Multi-Surface Harness (observed Mac live `App 2.37.0` + Go `agy 1.5.27` upstream-stable with retained `1.5.22` repo baseline in `mise prune.exclude` [adopted early per owner decision Item #72] + Python SDK `0.1.24`; ACP retained as protocol note via `agy acp`; 5 unconsumed IDE-surface registry rows pruned `2026-12-05` covering standalone IDE + 7 IDE integrations where 4 ACP editors shared 1 row), Native `~/.agents/skills` Discovery (introduced `v2.36.0`), 3-Family Peer Multi-Runtime Interoperability (`claude-code 2.1.337` cleared [`2.1.341` observed live on Mac `2026-12-11`], `Codex 0.175.0` Mac live + `codex app-server`, `gemini-cli 0.72.0` Mac live API/Enterprise, conditional secondary peer `Pi 1.7.0` harness [not a model family — opposite-family review is `Gemini <-> Claude <-> GPT`; remains in 7-day cooldown schedule], `Orca v1.4.304` [Mac; paired Windows/WSL `v1.4.295`]; separate runtime adoption decision moving `opencode` [`2.4.5` Mac observed; `2.5.1` in 7-runtime Orca fleet] to `defer_exclude` in Layer-A; `marimo 0.26.1` deduplicated exclusively to `L9`), Independent Exclusion of High-Side-Effect Standalone Peers (`oh-my-pi` `v19.4.1` static audit ref) & Enterprise Exclusion of Standalone IDE.**
2. **Option 2 (Rejected): Standalone Antigravity IDE (`2.8.0` last evaluated; `2.9.0` published `2026-11-25`; not installed on the Mac) as the Sole Standardized Surface Across Personal and Enterprise Teams.**
3. **Option 3 (Rejected): Legacy Gemini CLI (`@google/gemini-cli`) + Custom Python/Shell PTY Wrappers Around Interactive Terminals.**
4. **Option 4 (Rejected): Proprietary Single-Vendor IDE Fork Exclusively (e.g., standardizing on Cursor or Devin Desktop alone without ACP interoperability).**
5. **Option 5 (Superseded for Workstation Use by `2026-12-10` Amendment; Still Excluded from Layer-A Repo Configs): Adopting `oh-my-pi` (`omp` `v19.4.1`) or Additional Redundant Standalone Peers (`Goose v1.61.1`, `Cline v4.1.28`, `Hermes Agent v0.23.5`) into the Active Multi-Harness Fleet — superseded for workstation Orca fleets by the `2026-12-10` 7-runtime amendment retaining `OMP 19.4.10` strictly for interactive heavy-refactor only (no unattended headless automations; `launch.enabled: false`) and headless `Hermes v1.0.0`, while Layer-A repo configs (`pyproject.toml`, `orca.yaml`, `mise.toml`) remain free of `omp`/`oh-my-pi` pins under Gate `[18]`.**

## Decision Outcome

Chosen option: **Option 1 — Unified AGY Multi-Surface Harness with Shared Customization Graph & Native ACP**, because it aligns every surface to one verified upstream runtime, eliminates editor lock-in via `agy acp` and 7 official IDE extensions, cleanly enforces Enterprise auth boundaries, and replaces all legacy Gemini CLI and custom PTY glue while documenting symmetric, upstream-verified convergence rationales for every peer runtime in `manifest/compounding_manifest.v2.json` (`runtime_convergence_rationale`).

**2026-12-10 L2 Living ADR Amendment (7 Kept Native Orca Runtimes, Wave 42 Blind Benchmark & Third-Party Wrapper Retirement):**
- **Date:** `2026-12-10`
- **Evidence:** Wave 42 blind 7-runtime benchmark across native Orca harnesses (`AGY 20/20 (93.4) > Claude 19/20 (90.7) > Codex 17/20 (87.4) > Pi/OpenCode/OMP 15/20 > Hermes 10/20`, with `OMP` as the sole `5/5` Ultra heavy-refactor runtime) and cross-host fleet parity readback as of `2026-12-10` (`20/20` bot-to-directory parity across paired hosts, `0` paused, `0` Codex bots).
- **Consequence:** Standardizes the multi-surface Orca fleet on exactly **`7` kept native Orca runtimes** — **`Antigravity`** (`AGY`), **`Claude Code`** (`2.1.337` cleared; `2.1.341` observed live on Mac `2026-12-11`), **`Codex 0.175.0`** (on-demand / `0` bots), **`OpenCode 2.5.1`**, **`Pi 1.9.0`**, **`OMP 19.4.10`** (retained in `scripts/audit_ecosystem_hygiene.py` allowed workstation runtimes strictly for interactive heavy-refactor only; no unattended headless automations; `launch.enabled: false`; remains outside Layer-A repo lockfile configs under Gate `[18]`, superseding Option 5 for workstation use), and headless **`Hermes v1.0.0`** — and formally retires all third-party wrapper harnesses (**`OMC`**, **`OMX`**, **`OMO`**, **`OpenClaw`**). Repository lockfile/CI pins remain strictly governed by the 7-day supply-chain cooldown (preserving `agy >= 1.5.22` availability checks). Prior states remain traceable in Git.
- **Revisit condition:** Amend in place when a future blind multi-runtime benchmark changes tier rankings, when a kept native Orca runtime alters its CLI/ACP/sandbox contract, or when held supply-chain lockfile pins clear cooldown.

**2026-12-09 L2 Living ADR Amendment (Lockfiles-7d / Harnesses-Upstream-Stable-Per-Machine Rule, Cross-Linked with `ADR-0006`):**
- **Date:** `2026-12-09`
- **Evidence:** Cross-plane convergence across Mac (`MAC MASter`) and WSL (`MASTER`, accepted `2026-12-08`) verified live per-machine interactive harness versions (`agy 1.5.27` with retained `1.5.22` repo baseline in `mise prune.exclude`, `claude 2.1.337` [`2.1.341` observed live on Mac `2026-12-11`], `codex 0.175.0`, `opencode 2.4.5` [deferred from Layer-A; `2.5.1` in 7-runtime Orca fleet], `gemini-cli 0.72.0`, Mac `orca 1.4.304`, paired WSL & Windows `orca 1.4.295` pinned with `1.4.302` observed live on 2026-12-11) and confirmed that exact-equality `= 1.5.22` checks produced self-update false reds when `agy` auto-updated `1.5.25 -> 1.5.26 -> 1.5.27`.
- **Consequence:** Establishes `L2` ownership of the **Lockfiles-7d / Harnesses-Upstream-Stable-Per-Machine** rule (cross-linked with [`ADR-0006`](ADR-0006-L4-cross-session-and-federated-messaging.md#cross-plane-harness-vs-lockfile-governance)): primary interactive agent harnesses (`Orca`, `Claude Code`, `Codex`, `agy`, `opencode` [deferred], `gemini-cli`) follow upstream stable per machine, record verified installed baselines per host (with `agy 1.5.22` retained as governed repo baseline in `mise prune.exclude`), and use version-tolerant `>= 1.5.22` availability verification in Layer-A while host-side record-vs-machine drift flagging lives in `mac-sota-ecosystem`'s `scripts/doctor-mac-foundation.sh` (preserving `no downgrade` and `Never restart` on live sessions). By contrast, project lockfiles & supply-chain dependencies (`pyproject.toml`, `uv.lock`, `[tool.uv] exclude-newer = "7 days"`, non-harness `mise.toml` tools, GitHub Actions SHAs, Python/npm libraries) and conditional secondary peer `pi` (`1.7.0 -> 1.8.0`, trusted repos/containers only — not an auto-updating primary interactive harness) strictly enforce the 7-day release cooldown. Prior states remain traceable in Git.
- **Revisit condition:** Re-verify per-machine harness baselines whenever an upstream-stable release alters CLI flags, ACP framing, or customization discovery paths, or when `pi` clears cooldown / changes adoption status.

Canonical surface routing contract at `L2` (live-verified `2026-12-09` unless noted):

| Surface | Pinned Version (`2026-12-09` unless noted) | Canonical Role | Enterprise Auth | Customization Root Contract |
| :--- | :--- | :--- | :---: | :--- |
| **Antigravity App (2.0)** | **Observed local pin `2.37.0`** (`2026-11-30`) | Multi-agent desktop command center, visual diff/artifact review, built-in browser QA, Voice Mode, Sidecars/Automations, MCP Apps (`SEP-1865`), SSH hosts, expanded `Auto` mode, MCP OAuth offline refresh tokens | Yes (WIF/SSO/PAYG) | Workspace `.agents/` + `<repo>/.gemini/config.json`; **native `~/.agents/skills` discovery (introduced `v2.36.0`)** eliminating manual App/CLI skill symlinks alongside `~/.gemini/config/` |
| **Antigravity CLI (`agy`)** | **Upstream-stable per machine (`1.5.27` Mac live; retained `1.5.22` repo baseline in `mise prune.exclude`, adopted early per Item #72)** | Terminal-first interactive TUI (`agentMode: "auto"`, `artifactReviewPolicy: "always-proceed"`, `enableTerminalSandbox: true`), SSH sessions, headless CI (`agy -p "$PROMPT" --output-format stream-json --json-schema "$SCHEMA"`), **`agy acp`** stdio JSON-RPC server | Yes (WIF/SSO/ADC/API Key) | Native `~/.agents/skills` + `~/.gemini/config/`; **ban** divergent hard copies in CLI-only `~/.gemini/skills/` or `~/.gemini/antigravity-cli/skills/` |
| **IDE Extensions & ACP Protocol Note** | Protocol note only (`agy acp` bundled in `agy >= 1.5.22`; 5 IDE-surface registry rows pruned `2026-12-05` covering standalone IDE + 7 IDE integrations — fleet runs headless Orca + CLI) | Editor-agnostic ACP bridge (`agy acp`) documented as a protocol note if an IDE editor is ever adopted later | Yes (via `agy acp`) | Shares workspace `.agents/` & personal `~/.gemini/config/` |
| **Antigravity Python SDK** | `google-antigravity==0.1.24` (PyPI wheel) | Programmatic local/CI agent pipelines, custom Python tools, structured Pydantic outputs, native OTel tracing | Yes (`vertex=True` / Express Mode / `GEMINI_API_KEY`) | Declarative `LocalAgentConfig` (`skills_paths` or `inline_skills`, never both) |
| **Peer Interoperable Runtimes & Harness Clarification** | **`claude-code 2.1.337`** *(cleared; Mac live upstream-stable `2.1.341`, `2026-12-11`)*, **`codex 0.175.0`** *(Mac live upstream-stable + `codex@openai-codex v1.0.6`)*, **`pi 1.7.0`** *(conditional secondary peer harness — not a model family; 7-day cooldown; `1.9.0` in 7-runtime Orca fleet)*, **`gemini-cli 0.72.0`** *(Mac live upstream-stable, API/Enterprise only)*, **`orca v1.4.304`** *(Mac live upstream-stable; paired Windows/WSL `v1.4.295`)* | 3-vendor-family frontier coding fleet (**Gemini ↔ Claude ↔ GPT**): `5` Claude + `3/5` paid frontier-capable Codex accounts [`5` total; `2/5` Free-tier excluded] + AGY + conditional secondary peer Pi via Orca worktree DAGs. `opencode` (`2.4.5` Mac observed; `2.5.1` in 7-runtime Orca fleet; `2.4.3` at `2026-12-05` prune) stays `defer_exclude` in Layer-A (adds no new model family); `marimo 0.26.1` deduplicated exclusively to `L9` (`ADR-0011`). **Upstream correction:** `codex mcp-server` is **absent in `0.172.0+`**, superseded by **`codex app-server`** JSON-RPC + `codex exec-server` + `codex@openai-codex v1.0.6`. **Symmetric `pi` guardrail:** `pi 1.7.0` is a **conditional secondary peer harness, not a model family** (opposite-family review doctrine is strictly **Gemini ↔ Claude ↔ GPT**; remains in the 7-day cooldown schedule because it is restricted to trusted repos/containers rather than an auto-updating primary interactive harness), has no OS sandbox (`SECURITY.md:50`), no per-tool approval prompt in interactive/RPC mode (`docs/security.md:3`), and no native ACP server — run strictly in trusted repos or full container/VM containment (Docker/OpenShell; Gondolin isolates only built-in tools & `!` commands while extensions/MCP/credentials stay on the host per `docs/containerization.md:14`); `PI_OFFLINE=1` suppresses automatic startup `pi.dev` requests only (`cacheWarming` defaults to `"idle"` with no `PI_OFFLINE` guard), so air-gapped CI requires external egress isolation plus `cacheWarming: "off"`. | Harness-native | Shared AAIF `AGENTS.md` + `~/.agents/skills/` + `ACP` (`agy acp`); zero third-party meta-harness wrappers (`OMC`/`OMX`/`OmO`/`Ruflo`/`BMAD`); standalone peer `oh-my-pi` (`v19.4.1` static ref; workstation `19.4.10` interactive heavy-refactor only, no unattended headless automations, `launch.enabled: false`) excluded from Layer-A repo configs (see Option 5 & `runtime_convergence_rationale`) |

### Consequences

- **Good:** Eliminates "IDE vs. CLI vs. CI drift" by converging all surfaces onto `.agents/` (workspace) and native `~/.agents/skills/` discovery (introduced in App `v2.36.0`, live on App `2.37.0` + CLI `v1.5.22` + Claude/Codex/Pi AAIF parity, eliminating manual App/CLI skill symlinks; deferred external peer OpenCode remains AAIF-compatible).
- **Good:** Native `agy acp` (strictly the subcommand `agy acp`, with no `--acp` flag; external deferred peer `opencode acp` also speaks ACP) future-proofs editor workflows across JetBrains, Zed, Xcode, Android Studio, and ACP v2 Preview clients without vendor lock-in; `codex app-server` + `codex@openai-codex v1.0.6` supersede `codex mcp-server` (absent in `0.172.0`) cleanly.
- **Good:** Prevents enterprise deployment blockers by explicitly routing Gemini Enterprise / Google Cloud teams to App, CLI, and the 7 IDE Extensions rather than standalone Antigravity IDE.
- **Bad:** Certain rich UI features remain App-only (`MCP Apps` `ui://` iframe rendering, Sidecars, built-in visual browser, full-page Voice Mode), requiring plain-text `content` fallbacks in MCP tools consumed by CLI/IDE surfaces.
- **Bad:** Upstream `changelog.md` can lag GitHub CLI releases by several patches (`v1.5.16` vs `v1.5.22` pinned), requiring teams to monitor GitHub Releases (`google-antigravity/antigravity-cli`) and PyPI (`google-antigravity`) directly for exact pins.
- **Neutral:** Users migrating from consumer Gemini CLI must run `agy plugin import gemini`, move `.gemini/skills/` → `.agents/skills/`, and move inline MCP configs to `mcp_config.json` with `serverUrl`.

### Confirmation

Run the following executable verification commands from the repository root (every command must exit `0`):

```bash
# 1. Verify Antigravity App (macOS, sandbox-safe plutil) and version-tolerant CLI (>= 1.5.22) + ACP subcommand availability
plutil -extract CFBundleShortVersionString raw -o - /Applications/Antigravity.app/Contents/Info.plist | grep -Fxq "2.37.0"
agy_version=$(agy --version) && python3 -c 'import re,sys; m=re.fullmatch(r"(\d+)\.(\d+)\.(\d+)",sys.argv[1]); sys.exit(0 if m and tuple(map(int,m.groups()))>=tuple(map(int,sys.argv[2].split("."))) else 1)' "$agy_version" 1.5.22
agy acp --help >/dev/null

# 2. Verify headless structured print mode flags (agy --help writes to stderr)
agy --help 2>&1 | grep -Fq -- "--output-format"
agy --help 2>&1 | grep -Fq -- "--json-schema"

# 3. Verify zero legacy .agents/settings.json (silently ignored since App v2.17.0) or legacy workflows
test ! -f .agents/settings.json
test ! -d .agents/workflows

# 4. Run zero-secret host ecosystem hygiene auditor (strict) & sealed manifest gate
python3 scripts/audit_ecosystem_hygiene.py --json --strict >/dev/null
python3 scripts/verify_manifest.py --verify
```

## Pros and Cons of the Options

### Option 1: Unified AGY Multi-Surface Harness (`App` + `agy` + `7` IDE Extensions / `agy acp` + `Python SDK`)

- **Pro:** Passes all 5 Zero-Self-Invention tests cleanly: 100% official first-party binaries/wheels/extensions, shared `.agents/` & `~/.gemini/config/` customization schema, clean install without forks, and native `agy acp` open-protocol interoperability.
- **Pro:** Covers interactive GUI, headless CI (`stream-json` + `--json-schema`), SSH remote servers, 7 major IDEs, and embedded Python pipelines under one authentication and permission engine.
- **Con:** Requires disciplined symlink/single-root hygiene on workstations so CLI-only `~/.gemini/skills/` copies do not silently shadow `~/.gemini/config/skills/` (monitored continuously by `scripts/audit_ecosystem_hygiene.py`).

### Option 2: Standalone Antigravity IDE (`2.8.0` last evaluated; `2.9.0` published) as Sole Surface

- **Pro:** Single desktop binary for individual developers who prefer VS Code.
- **Con (Disqualifying):** Does **not** support Gemini Enterprise sign-in (`faq.md`, `enterprise.md`), lacks App 2.0's Sidecars, MCP Apps `ui://` rendering, Voice Mode, SSH Host command center, and `/swarm` board, and alienates JetBrains, Visual Studio, Eclipse, Xcode, Android Studio, and Zed developers.

### Option 3: Legacy Gemini CLI + Custom PTY/Subprocess Wrappers

- **Pro:** Familiar to pre-May-2026 Gemini CLI users.
- **Con (Disqualifying):** Consumer tiers (Free, Google AI Pro/Ultra) were cut off on `2026-06-18`; `google-gemini/gemini-cli` explicitly states it is **not tuned for Gemini 4+**; custom PTY wrappers fail the Zero-Self-Invention Gate by duplicating `agy -p "$PROMPT" --input-format stream-json --output-format stream-json` and `google-antigravity`.

### Option 4: Single-Vendor Proprietary IDE Fork Exclusively

- **Pro:** Polished editor experience inside one IDE fork.
- **Con (Disqualifying):** Imposes editor lock-in, breaks multi-IDE enterprise fleets (`.NET`/Visual Studio, Java/Eclipse/JetBrains, Apple/Xcode, Android Studio), and lacks native integration with AGY's unified App/CLI/SDK/MCP-Apps ecosystem.

### Option 5: Adopting `oh-my-pi` (`omp` `v19.4.1`) or Additional Redundant Standalone Peers (`Goose`, `Cline`, `Hermes Agent`) *(Superseded for Workstation Use by `2026-12-10` Amendment)*

- **Pro (`omp` genuine SOTA strengths):** `can1357/oh-my-pi` (`v19.4.1`, MIT, npm SLSA v1 provenance) is a full standalone Rust+TS coding harness (explicitly **not** a meta-harness wrapper, shim, LaunchAgent installer, or default loopback binder) shipping native `omp acp`, line-hash-anchored edits, built-in LSP/DAP/subagents/browser, configurable tool approval tiers, HMAC secret redaction (`docs/secrets.md`), and native `stablyai/orca` support.
- **Con (Disqualifying for Layer-A Repo Configs; Superseded for Bounded Workstation Use by `2026-12-10` Amendment):** Live `2026-12-01` tag-verified inspection (`can1357/oh-my-pi@v19.4.1`) confirms `v19.4.1` ships: (1) un-disableable module-load `.env` autoload from `$HOME/.env` and launch `<cwd>/.env` into host `Bun.env` before trust checks (`packages/utils/src/env.ts:289-293, 383-392`), (2) headless-mode overrides setting `launch.persist=true` and `bash.reapBackground=false` across print/JSON/RPC/ACP runs (`main.ts:1862-1865`; persistent services can be prevented via `launch.enabled: false` in `packages/coding-agent/src/launch/services.ts:350`), (3) third-party cloud coupling (`catalog.stencil.so`, `qa.omp.sh`, `build.stencil.so` [overridable via `PI_BUILD_URL`], persistent `~/.omp/install-id`, and non-firewall `--offline`, `openai-compat.ts:85`, `docs/cli-reference.md:117`; opt-in `OMP_DAEMON_TCP` also permits any host per `crates/natives/src/ipc/mod.rs:242-247`, not strictly loopback), plus (4) default-on cross-harness foreign history seeding under `spelling.autocomplete: "auto"` ingesting `~/.claude/history.jsonl` and `~/.codex/history.jsonl` from the interactive composer and RPC `predict_word` (not print/JSON/ACP) with zero consent prompt — stopped for interactive composer and RPC `predict_word` via `spelling.autocomplete: "off"` in settings, `--config <file>`, or `PI_CONFIG_FILES` (`word-completion.ts:162-168`, `modes/rpc/rpc-mode.ts:3132-3139`, `docs/cli-reference.md#L78`); separately, standalone `omp predict` creates its own prediction engines and on a fresh engine can still trigger daemon-side Claude/Codex history ingestion regardless of `spelling.autocomplete: "off"` (`predict/foreign-history.ts:17-38`, `cli/predict-cli.tsx:40-86,113-121`, `daemon/modules/predict.ts:216-225`). Compounded by zero OS kernel sandboxing (`docs/bash-tool-runtime.md:52`), `yolo` default approval, extreme release churn (`30` releases in `29` days), and heavy `L2`/`L3`/`L7` duplication, `omp` remains excluded from Layer-A repo configs (`pyproject.toml`, `orca.yaml`, `mise.toml`, Gate `[18]`); for workstation Orca fleets, the `2026-12-10` amendment above supersedes this exclusion to retain `OMP 19.4.10` strictly for interactive heavy-refactor only (no unattended headless automations; `launch.enabled: false`) and headless `Hermes v1.0.0`, while `Goose v1.61.1` and `Cline v4.1.28` remain deferred. By contrast, `earendil-works/pi` (`v1.7.0`)—while honestly lacking an OS sandbox (full containment requires Docker/OpenShell; Gondolin isolates only built-in tools & `!` commands while extensions/MCP/credentials stay on the host per `docs/containerization.md:14`), per-tool RPC approval prompts, native ACP, built-in sub-agents or plan mode (`README.md:19`), and a formal supported-versions SLA (plus minor/patch breaking-change policy in `.pi/skills/release.md:10` and `67.5%` top-1 share among top-10 contributors, ~60% all-time)—earns a bounded **conditional peer** slot strictly inside trusted repos or full containers because it ships zero `.env` autoload, zero daemon persistence, zero foreign-history reads, `PI_OFFLINE=1` startup `pi.dev` request suppression (`docs/environment-variables.md#L84`, `src/cli/args.ts:394`; pair with external egress isolation plus `cacheWarming: "off"` since `cacheWarming` defaults to `"idle"` at `src/core/settings-defaults.ts:65` with no `PI_OFFLINE` guard in `src/core/cache-warmer.ts`), fail-closed headless project-extension trust (`core/project-trust.ts:79-90`), and repo-level npm supply-chain hardening (`save-exact=true`, `min-release-age=2`, `--ignore-scripts` [does not cover `pi install` of third-party packages, `package-manager.ts:2076`], `install-lock/`).

## Clean Upstream Installation & Adapter Boundary

Aligned 1:1 with [`../clean-install-registry.md`](../clean-install-registry.md) (`L2`), [`../../mise.toml`](../../mise.toml), and [`../../pyproject.toml`](../../pyproject.toml):

- **Antigravity App (`2.37.0`, `2026-11-30`):** Install official OS package from `https://antigravity.google/download` (retains native `~/.agents/skills` discovery, expanded `Auto` mode, and MCP OAuth offline refresh tokens introduced in `v2.36.0`). Verify with `plutil -extract CFBundleShortVersionString raw -o - /Applications/Antigravity.app/Contents/Info.plist`.
- **Antigravity CLI (`agy` `1.5.22`, `2026-12-02`):**
  ```bash
  # Primary pinned install via mise (aqua:google-antigravity/antigravity-cli) or pinned GitHub Release 1.5.22 tarball
  mise use -g agy@1.5.22
  agy --version && agy acp --help
  ```
- **Peer Multi-Runtime CLIs (`2026-12-11` Upstream-Stable Per-Machine Baselines, Cross-Linked with `ADR-0006`):** `claude 2.1.337` *(cleared; Mac live upstream-stable `2.1.341`, `2026-12-11` + `codex@openai-codex v1.0.6`)*, `codex 0.175.0` *(Mac live upstream-stable; `codex app-server` / `codex exec review`, `codex mcp-server` absent)*, `gemini-cli 0.72.0` *(Mac live upstream-stable, API/Enterprise only)*, `orca v1.4.304` *(Mac live upstream-stable; paired Windows/WSL `v1.4.295`; prior `2026-12-04` observations `1.4.287`/`1.4.288`)*, and conditional secondary peer `pi 1.7.0` harness *(remains in 7-day cooldown schedule — trusted repos/containers only, not an auto-updating primary interactive harness; `PI_OFFLINE=1` + external egress isolation + `cacheWarming: "off"`; harness only, not a model family; `1.9.0` in 7-runtime Orca fleet)*. *Pruned/deduplicated (`2026-12-05`):* 5 IDE-surface registry rows pruned (covering standalone IDE + 7 IDE integrations; 4 ACP editors shared 1 row; ACP retained as protocol note via `agy acp`); `opencode` (`2.4.5` Mac observed; `2.5.1` in 7-runtime Orca fleet; `2.4.3` at prune) moved to `defer_exclude` in Layer-A as a separate runtime adoption decision; `marimo 0.26.1` owned exclusively by `L9`; `promptfoo 0.127.0` owned by `L9`; `zensical 0.1.5` owned by `L10`.
- **Antigravity Python SDK (`google-antigravity==0.1.24`):**
  ```bash
  uv add --group sdk google-antigravity==0.1.24
  uv run --group sdk python -c "import google.antigravity, sys, importlib.metadata as m; v = m.version('google-antigravity'); print(v); sys.exit(v != '0.1.24')"
  ```
- **ACP Protocol Note (No Active IDE-Surface Registry Pins):** Headless Orca + CLI is the active fleet surface; the 5 IDE-surface registry rows (`l2_antigravity_ide` [standalone IDE `2.8.0`], `l2_ext_vscode` [VS Code `1.13.0`], `l2_ext_visual_studio` [Visual Studio `1.0.261116.0`], `l2_ext_eclipse` [Eclipse `1.2.0`], and `l2_ext_acp_editors` [shared ACP Registry row covering 4 editors: JetBrains, Zed, Xcode, Android Studio]) were pruned from `clean_install_registry` / `UPSTREAM.md` on `2026-12-05`. If an ACP-compliant editor is adopted later, bind `agy acp` via the verified CLI binary (`agy --version >= 1.5.22`).
- **Thin Adapter Boundary:** Repository customizations stay strictly declarative inside `.agents/` (`AGENTS.md`, `rules/*.md`, `skills/<name>/SKILL.md`, `hooks.json`, `mcp_config.json`, `plugins/`) and `<repo>/.gemini/config.json`. Never wrap `agy` inside custom interactive PTY harnesses, never hand-edit atomic `~/.gemini/config/config.json`, and never install `google-antigravity` from raw GitHub source without its PyPI runtime wheel.

## More Information

- Official AGY Sitemap & 5 Products: `https://antigravity.google/llms.txt`
- Official AGY Get Started & Installers: `https://antigravity.google/docs/getting-started.md`
- Official AGY Overview & Surfaces: `https://antigravity.google/docs/overview.md`
- Official IDE Extensions & ACP Docs: `https://antigravity.google/docs/ide/extensions.md`, `https://antigravity.google/docs/ide/extensions/acp.md`, `https://antigravity.google/docs/ide/extensions/visual-studio.md`, `https://antigravity.google/docs/ide/extensions/eclipse.md`, `https://antigravity.google/docs/ide/extensions/android-studio.md`
- Official Enterprise & FAQ Boundaries: `https://antigravity.google/docs/enterprise.md`, `https://antigravity.google/docs/faq.md`
- Gemini CLI Transition & Migration: `https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/`, `https://antigravity.google/docs/cli/gcli-migration.md`, `https://github.com/google-gemini/gemini-cli/blob/main/README.md`
- Upstream CLI Releases, Changelog & Python SDK PyPI: `https://antigravity.google/docs/changelog.md`, `https://github.com/google-antigravity/antigravity-cli/releases/tag/1.5.22`, `https://pypi.org/project/google-antigravity/0.1.24/`
- Agent Client Protocol Updates (v2 Preview): `https://agentclientprotocol.com/updates`
- Independent Upstream Peer Verification (`2026-12-01`): `https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/utils/src/env.ts`, `https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/main.ts#L1862-L1865`, `https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/launch/services.ts#L350`, `https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/predict/foreign-history.ts`, `https://github.com/can1357/oh-my-pi/blob/v19.4.1/docs/cli-reference.md#L78`, `https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/modes/view-model/prompt/word-completion.ts#L162-L168`, `https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/modes/rpc/rpc-mode.ts#L3132-L3139`, `https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/cli/predict-cli.tsx#L40-L86`, `https://github.com/can1357/oh-my-pi/blob/v19.4.1/packages/coding-agent/src/daemon/modules/predict.ts#L216-L225`, `https://github.com/can1357/oh-my-pi/blob/v19.4.1/crates/natives/src/ipc/mod.rs#L242-L247`, `https://github.com/earendil-works/pi/blob/v1.7.0/SECURITY.md`, `https://github.com/earendil-works/pi/blob/v1.7.0/packages/coding-agent/docs/security.md`, `https://github.com/earendil-works/pi/blob/v1.7.0/packages/coding-agent/src/core/project-trust.ts#L79-L90`, `https://github.com/earendil-works/pi/blob/v1.7.0/packages/coding-agent/docs/environment-variables.md#L84`, `https://github.com/earendil-works/pi/blob/v1.7.0/packages/coding-agent/docs/containerization.md#L14`
- Mac Orca cutover (`2026-12-03`): [Orca v1.4.287](https://github.com/stablyai/orca/releases/tag/v1.4.287)
- Mac dispatch source pin (`2026-12-04`): [Orca v1.4.288](https://github.com/stablyai/orca/releases/tag/v1.4.288). See [the registry](../clean-install-registry.md) for host observations.
- Repository Cross-References: [`../agy-surfaces-and-changelogs.md`](../agy-surfaces-and-changelogs.md), [`../clean-install-registry.md`](../clean-install-registry.md), [`../convergence-stack.md`](../convergence-stack.md), [`../agy-harness-frameworks-and-full-landscape.md`](../agy-harness-frameworks-and-full-landscape.md), [`../manifest-guide.md`](../manifest-guide.md).
