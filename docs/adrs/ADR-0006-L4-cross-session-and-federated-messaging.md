---
id: ADR-0006
layer: L4
status: accepted
date: 2026-12-03
decision-makers: SOTA Convergence Swarm (Verified 2026-12-05)
consulted: [sota-ecosystem, cross-session, changelogs, best-practices]
informed: [verifier, coordinator]
---

# ADR-0006: L4 — Cross-Session, Multi-Host, and Federated Agent Messaging

## Context and Problem Statement

Agent work routinely crosses session boundaries, machine boundaries, vendor harnesses, and organizational perimeters: scheduled morning triage jobs must hand verified findings to interactive developer sessions; laptop sleep must not abort remote Linux engineering sessions; heterogeneous teams mix AGY, Claude Code, and Codex CLI across Git worktrees; and external enterprise services must delegate long-running tasks across organizational walls. Critically, AGY's local Conversation Management API (`v2.35.0`) manages session lifecycle and spawning (`Create`/`List`/`Get`/`Update`/`Delete`) but **intentionally omits a `SendMessage` RPC** for follow-up turn injection. How should Layer `L4` unify cross-session, cross-host, and cross-org messaging cleanly with strict idempotency and trust isolation?

## Decision Drivers

- **Exact Channel Routing Without Conflation:** Map every cross-session boundary to its exact native transport rather than forcing one brittle bridge onto every scope.
- **Messages Are Input, Never Authority:** Cross-session payloads, search snippets, and peer mail must never self-approve tool execution, mutate `hooks.json`/`mcp_config.json`, or bypass `L8`.
- **Reactive Wakeups & Idempotent Delivery:** Eliminate polling loops that waste tokens or consume inbox mail; enforce idempotency watermarks, `--retry-launch <operationId>`, and SHA-256 verified `handoff_packet.json` contracts.
- **Permission-Clean Sidecar State Boundaries:** Respect the exact runtime boundary between sidecar process state (`$ANTIGRAVITY_EXECUTABLE_DATA_DIR` for `command` sidecars) and unattended spawned agent workspaces (`${repo_dir}/.agents/scratch/` for `builtin: "schedule"` automations).
- **Open Cross-Org Interoperability:** Standardize cross-vendor / cross-org agent delegation on Linux Foundation AAIF **A2A v1.0** (`contextId`, 9-state lifecycle, SSE/webhooks).

## Considered Options

1. **Option 1 (Chosen): Scoped Upstream Cross-Session Transport Matrix** — native AGY (Conversation Management API for lifecycle/spawning, Sidecars `agentapi new-conversation` & `agentapi send-message` for daemons/cron, Lifecycle Hooks `SessionStart`/`PreInvocation`/`Stop` for hash-deduped hydration, Remote Control / Connect over SSH / Remote Agents / CLI `stream-json` for remote & CI continuity) + **Orca CLI/Orchestration** for heterogeneous local/paired-server multi-vendor harnesses + optional single-owner **`maximhq/bifrost`** (`Mac Hold`, zero admitted gateway inference) + **Google A2A v1.0** protocol note only (`a2a-sdk` / `@a2a-js/sdk` pruned `2026-12-05` as zero-consumer unpinned alternatives; Orca carries cross-host traffic), passing local `handoff_packet.json` paths within one workspace (`L7`) and inline JSON or recipient-accessible immutable artifacts + SHA-256 across separate worktrees, paired remote hosts (Noesis), and future cross-org routes.
2. **Option 2 (Rejected): Terminal PTY Scraping & Raw `terminal send` Text Injection Across Agent Panes.**
3. **Option 3 (Rejected): Custom Local/Cloud HTTP Relay Broker Duplicating `agentapi`, Orca Mail, and A2A v1.0.**

## Decision Outcome

Chosen option: **Option 1 — Scoped Upstream Cross-Session Transport Matrix**, enforcing strict separation across four cross-session scopes:

1. **Local AGY Lifecycle & Tag/Group Management:** The Conversation Management API uses the Connect HTTP+JSON service `product.v1.ConversationService`. Send `POST http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/<Method>` with `Connect-Protocol-Version: 1` and `x-antigravity-csrf-token: $ANTIGRAVITY_CSRF_TOKEN`. Pass `projectId: "$ANTIGRAVITY_PROJECT_ID"` explicitly. If the sandbox blocks loopback with HTTP `403` or `"Port ... not allowed for HTTP"`, rerun only the approved API call outside the sandbox. Use Sidecars for follow-up turn delivery. [Endpoint and CLI artifact](../cross-session-and-agy-practice.md#13-conversationservice-connect-httpjson-reference)
2. **Local AGY Unattended Scheduling & Follow-Up Injection:**
   - Recurring unattended runs (`.agents/templates/sidecar.scheduled.json`: `"builtin": "schedule"`, `CRON_TZ=<IANA zone>`, `restart_policy: "always"`, `agentapi new-conversation -- "<prompt>"`) persist watermarks inside `${repo_dir}/.agents/scratch/` (covered by `workspace_uris`) and pre-validate minimal `access_grants` (zero wildcards).
   - Persistent event-driven daemons (illustrative skeleton `.agents/templates/sidecar.relay.json`: `"command"` sidecars requiring an operator-supplied relay executable; zero `relay.py` ships in-repo) persist deduplication cursors in `$ANTIGRAVITY_EXECUTABLE_DATA_DIR` (`~/.gemini/antigravity/sidecar_data/<sidecarId>/data/`) and inject follow-ups via `agentapi send-message <conversation_id> <prompt>`.
   - Same-workspace session hydration uses `.agents/hooks.json` + `.agents/scripts/cross_session_hooks.py` (`SessionStart` + canonical `payload_sha256`-deduplicated `PreInvocation` enforcing all 15 required fields, 64-hex `payload_sha256`, and `trust_level == "untrusted_data_never_authority"` + loop-safe `Stop` validating the same contract alongside `continuationActive` and `executionNum`). Because `.agents/scratch/handoff_packet.json` is gitignored and local to one workspace, cross-worktree, cross-host (Noesis), and A2A routes MUST transmit inline validated JSON or a recipient-accessible immutable artifact + SHA-256 checksum.
3. **Cross-Machine & Headless Continuity:** AGY **Connect over SSH** (`v2.33.0+`, `~/.antigravity-hub-server/`, `ForwardAgent=no`, separate `$HOME` per host), **Remote Control** (`/remote-control` or `agy remote-control start` OS daemon), **Remote Agents** (`agy --remote-agent`, respecting partitioned cloud history), and headless CLI (`agy -p "$PROMPT" --conversation <id>` / `-r <id>` or bidirectional `--input-format stream-json --output-format stream-json`).
4. **Heterogeneous Multi-Vendor 5-Tier Orca Workflow & Cross-Org Federation (Max Utilization Across All Runtimes):**
   - **Tier 1 (Intra-Repo AGY):** Native AGY `/swarm` & `/run-workflow` (`App 2.37.0` / `CLI 1.5.22`: Gemini 4 Neon XHigh / Carbon High / Claude Opus 5.5 + `egm`, `parallel`, `scientific-literature`, `context7`).
   - **Tier 2 (In-Session 2-Vendor Author + Adversarial Critic):** Claude Code `2.1.332` (`claude-fable-5-2` + `opus` teammates) invoking native **`codex@openai-codex` `v1.0.6`** (`/codex:review`, `/codex:adversarial-review`, `/codex:rescue`, `/codex:transfer`) over `codex app-server` JSON-RPC (noting `codex mcp-server` is absent in `codex 0.172.0`), plus `claude ultrareview` for high-stakes PRs.
   - **Tier 3 (Orca Dual-Host Multi-Runtime Worktree DAG & Multi-Hours Compounding Automations):** **Orca CLI & Orchestration** (Mac `v1.4.288`; Windows-managed WSL `v1.4.285` compatibility tested with fixtures only; initial handoffs via `orca worktree create --name <name> --no-parent --agent <id> --prompt "..."` and idempotent launch recovery strictly via separate `--retry-launch <operationId>`; supervised orchestration via `orca orchestration run-create` / `task-create` / `send` / `ask` / `reply` / `check` [with `--peek` for non-consuming inspection while consuming `check` belongs solely to the agent] / `request-show`, worker lifecycle `worker-start` / `worker-show` / `worker-read` / `worker-stop` / `worker-abandon` / `worker-release` / `worker-keep-open` / `worker-list`, decision gates `gate-create` / `gate-resolve` / `gate-list`, and `deny` with `--retry-of <dispatch_id>`, `--retry-request <id>`, and `unverifiable` liveness discipline — strictly distinct from `orca terminal send` submission-observation receipts `input_accepted` vs `turn_started` [`--wait-submit`, `--retry-request`], which belong exclusively to interactive shell/REPL panes and never inter-agent mail). Coordinators may `deny` a worker's permission prompt with a reason even while Orca's host setting *"Let coordinators approve worker permission prompts"* is off; only `allow` (via `orca orchestration approve`) requires enabling that opt-in setting (otherwise approvals stay user-owned and incoming orchestration mail never self-approves permissions). Parallel Tier-1 frontier lanes stripe across **`5` Claude accounts** (`4` Orca-managed + `1` system), **`3/5` paid frontier-capable Codex accounts on Mac** (`3` Orca-managed paid accounts on `gpt-6.2-astra xhigh` + `gpt-6.2-sol xhigh` / `-p sol`; `2/5` Free-tier accounts excluded from `gpt-6.2-*` turns; native `usage-limit-auto-continue` & reset credits) plus paid `promax` Codex on paired Windows **Noesis**, AGY, and conditional Pi (`1.7.0`; `OpenCode 2.4.3` moved to `defer_exclude` `2026-12-05`)—sharing `codebase-memory-mcp 0.12.1` + neural `xerj :9200` (`thenlper/gte-small`). `orca.yaml` declares 3 required upstream-parsed workspace lifecycle keys (`setupAgentStartupPolicy`, `scripts.setup`, `scripts.archive`) plus optional Orca `1.4.285` `worktree.sharedDirectories` (`<=100` safe relative paths, validated in Gate `[17]`; `defaultTabs` forbidden); recurring multi-hour compounding schedules live natively in `orca automations create` (`--timezone America/New_York`, `--precheck`, model/effort-only `--extra-agent-args=` for supported providers excluding OpenCode): **`4` declared Mac cycles** (`#1`–`#4`, dedicated `agy-compounding-sentinel` worktree for `<=6h` sweeps and atomic `idempotency_key`-gated `new-per-run` worktree for Cycle `#3`; no Mac automation carried these names on the 2026-12-05 readback) plus **`2` Noesis cycles** enabled on the paired headless Noesis-WSL-SOTA runtime with native ext4 worktrees, strictly isolated from domain-specific directories: **Cycle `#6` (`f0fcdd87`, `noesis-codex-global-parity-sentinel`)** and **Cycle `#5` (`ad014647`, `noesis-codex-heavy-eval-and-sandbox`)**. The WSL owner confirmed these enabled definitions on 2026-12-05 at 07:50 UTC. The 00:45 UTC readback recorded `584a256a` for parity and `d3669337` for heavy evaluation. The native-Windows copies were disabled at that earlier readback; on 2026-12-02 `bb0b3c70` was active and `c43a6700` deployed-dormant at its Docker Desktop precheck. Orca marked the December 2 run `completed`. Cycle `#5` requires a report with `publication_status == "pass"` from SkillEvaluator. Its retained December 2 run exited 1 with missing Tier 3 dependencies and produced no report. Schedules remain in native Orca automations.
   - **Tier 4 (Headless Programmatic SDK & Eval Sweeps):** `agy -p "$PROMPT" --output-format stream-json --json-schema "$SCHEMA"`, `google-antigravity` SDK `0.1.24`, `claude -p --bare --exclude-dynamic-system-prompt-sections`, `claude-agent-sdk 0.2.189`, `codex exec review --uncommitted --json --output-schema "$SCHEMA"` / warm `codex app-server daemon start`, `Inspect AI`/`Harbor`/`Promptfoo 0.126.0` (conditional through Dec 9 pending Noesis JEV T4 acceptance)/`Marimo 0.26.0` (`L9`). **Direct official provider SDKs (key-only) are the primary path for banked T1–T5.** **`maximhq/bifrost` (`transports/v2.7.0`) is owned exclusively by `L4` (deduplicated out of `L5` on `2026-12-05`), optional post-admission only, and remains Mac Hold** (staged disabled with zero admitted gateway inference; on WSL it must bind `:20129` because `optuna-dashboard` owns `:8080`). Use Ollama, `mlx-lm` or local vLLM directly on Mac. Keep consumer cloud login inside the provider’s native CLI. Consumer-OAuth proxying through CLIProxyAPI or OmniRoute’s OAuth/stealth modes remains prohibited. [Mac routing policy](https://github.com/seathatflowsinourveins/mac-sota-ecosystem/blob/c2c5ec699a0554dc71e9a0e1f38767ee1c70e559/docs/adr/ADR-0004.md#L33-L35)
   - **Tier 5 (Durable Execution & Protocol Notes):** `DBOS 3.7.0` (sole durable engine at `L6`), **ACP** (`agy acp`), and **A2A v1.0** protocol note (`a2a-sdk` / `@a2a-js/sdk` pins pruned `2026-12-05` — zero cross-org agents exist and Orca carries cross-host traffic).

### Consequences

- **Good:** Eliminates duplicate dispatch, prompt corruption, and polling token burn; preserves strict privilege separation ("messages are input, never authority"); handles follow-up turn delivery cleanly despite the lifecycle API's omission of `SendMessage`.
- **Good:** Typed `.agents/schemas/handoff_packet.schema.json` (15 required fields with `payload_sha256`, `conversation://` link, git commits, and timestamped default-FAIL `verified_evidence`) cuts cross-session context transfer from tens of thousands of transcript tokens to a verified compact pointer.
- **Bad:** Operators must learn distinct local channels (Conversation Management API vs. sidecar `agentapi` vs. CLI `stream-json` vs. Orca mail) rather than one monolithic IPC socket; AGY sidecars remain Antigravity App-only.
- **Neutral:** Cross-session links (`conversation://<uuid>`) and App `@conversation:` mentions rely on local retention (unlimited by default as of App `v2.35.0` / CLI `v1.5.15`).

### Confirmation

Run the following executable fitness gates from the repository root:

```bash
# 1. Execute full unit test suite validating hooks.json, hash dedup, Stop guards, handoff schema & sidecar templates
python3 -m unittest tests/test_hooks_and_handoff.py -v

# 2. Ensure no tracked hook/script/workflow uses raw terminal send or CSRF token echoing (paths-only, fail-closed: only exit 1 = no matches passes; excludes untracked/secret configs)
rc=0; git grep -l -E "(terminal send|echo.*ANTIGRAVITY_CSRF_TOKEN)" -- .agents/scripts/ scripts/ workflows/ plugins/agy-sota-practice/scripts/ plugins/agy-sota-practice/workflows/ .github/workflows/ || rc=$?; [ "$rc" -eq 1 ] || exit 1

# 3. Verify Orca CLI version where installed locally
orca --version

# 4. Verify manifest seal & cross-session routing invariants
python3 scripts/verify_manifest.py --verify
```

## Pros and Cons of the Options

### Option 1: Scoped Upstream Cross-Session Transport Matrix
- **Pros:** Respects native security, idempotency, and liveness invariants at every perimeter (local App/CLI, SSH/Remote Control, Orca multi-vendor, A2A cross-org); passes the 5-Question Zero-Self-Invention test (declarative `.agents/hooks.json`, `.agents/templates/sidecar.*.json`, `.agents/schemas/handoff_packet.schema.json`, and thin upstream SDK clients only).
- **Cons:** Requires documenting channel selection clearly (addressed in [Convergence Stack](../convergence-stack.md)).

### Option 2: Terminal PTY Scraping & Raw `terminal send` Injection
- **Pros:** Works superficially on arbitrary CLI TUIs without protocol integration.
- **Cons:** **Rejected** — corrupts interactive prompts and permission menus, misuses `orca terminal send` PTY submission receipts (`input_accepted` vs. `turn_started`, designed only for interactive shells/REPLs/own pane) in place of structured orchestration mailbox delivery (`orca orchestration send` / `ask` / `reply` / `request-show`), fails entirely on chat-surface agents with no PTY, and violates Orca's and AGY's explicit safety boundaries.

### Option 3: Custom HTTP Relay Broker Duplicating `agentapi`, Orca, and A2A
- **Pros:** Single bespoke API surface.
- **Cons:** **Rejected (Fails Zero-Self-Invention Gate)** — re-invents solved CSRF/OAuth auth, push notifications, durable replay receipts, and multi-org discovery already standardized by `agentapi`, Orca, and LF AAIF A2A v1.0.

## Clean Upstream Installation & Adapter Boundary

| Scope | Canonical Upstream | Registry / Channel | Exact Verified Version (`2026-11-28` unless noted) | Clean Pinned Install Command | Post-Install Smoke / Verify Command |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Local AGY Messaging** | Conversation Management API, Sidecars (`agentapi`), Hooks, Remote Control, SSH, CLI `stream-json` | Bundled in AGY App / `agy` CLI | App `2.37.0` / CLI `1.5.22` | Bundled in Antigravity App & `agy` (enable sidecars via App **Automations** dashboard; never hand-edit `config.json`) | `agy --version && agy remote-control --help` |
| **Heterogeneous Local / Paired Host** | Orca CLI & Orchestration (`orca`; bundled Layer-A skills `orca-cli`, `orchestration` and `orca-computer-use`) | GitHub Releases (`stablyai/orca`, MIT) | `v1.4.288 (Mac)` | Install official Orca app & CLI binary (resolve via `ORCA_CLI_COMMAND` / `orca`) | `orca --version && orca status --json` |
| **API-Key Multi-Provider Gateway (Optional, Single Owner `L4`)** | Bifrost (`maximhq/bifrost`, Apache-2.0 Go) | GitHub Releases / npm (`@maximhq/bifrost`) | `transports/v2.7.0` (`2026-11-27`) / published `@maximhq/bifrost@1.6.3` (`2026-05-20`) | **Mac Hold.** Staged disabled; optional post-admission only (direct official provider SDKs primary; WSL `:20129`). Other hosts follow their own admission and installation procedure. | Zero admitted gateway inference on Mac. Listener health establishes reachability only. [Mac admission and startup checks](https://github.com/seathatflowsinourveins/mac-sota-ecosystem/blob/c2c5ec699a0554dc71e9a0e1f38767ee1c70e559/scripts/launch_bifrost.py#L110-L127) |

*Pruned zero-consumer pins (`2026-12-05`):* `a2a-sdk` (`1.4.0`) and `@a2a-js/sdk` (`1.3.0`) were pruned from `pyproject.toml`, `UPSTREAM.md`, and `clean_install_registry` because no cross-org agents exist and Orca carries cross-host traffic.

**Thin-Adapter Boundary:** Project repositories supply only `.agents/schemas/handoff_packet.schema.json`, `.agents/hooks.json` + `.agents/scripts/cross_session_hooks.py`, and `.agents/templates/sidecar.*.json`. Zero custom message brokers or PTY scrapers.

## More Information

- Antigravity Sidecars (`agentapi`) & Automations: `https://antigravity.google/docs/sidecars.md`, `https://antigravity.google/docs/commands/automation.md`
- Antigravity Hooks, Remote Control, Remote Agents, SSH & CLI Headless: `https://antigravity.google/docs/hooks.md`, `https://antigravity.google/docs/remote-control.md`, `https://antigravity.google/docs/remote-agents.md`, `https://antigravity.google/docs/ssh.md`, `https://antigravity.google/docs/cli/headless.md`
- Agent2Agent (A2A) Protocol v1.0 & SDKs (protocol note; `a2a-sdk` / `@a2a-js/sdk` pins pruned `2026-12-05`): `https://github.com/a2aproject/A2A`, `https://pypi.org/project/a2a-sdk/1.4.0/`, `https://github.com/a2aproject/a2a-js`
- Orca Mac dispatch source (2026-12-04): [v1.4.288](https://github.com/stablyai/orca/releases/tag/v1.4.288), annotated tag `69de765da6a9bc6816aedc5fcbeeb13964a45660`, peeled commit `ef8cac5d3286ccdee82a25714860b2834288699a`. The arm64 ZIP (267,280,196 bytes) matches release SHA-256 `25ffa357379041efd18c8da6f89ec3d07c334e7d0db402f05279fb487f040dd0` and its SHA-512 in `latest-mac.yml` (feed SHA-256 `6e8048e94fe950d6b03e575e1299ab136837171adcf91328ef583f394c8ebd40`). The extracted arm64 app passed strict signature and notarization assessment. Its bundled CLI reported 1.4.288. At 01:26:05 UTC on December 4, the Mac owner observed a ready, reachable `darwin` CLI/app at `1.4.287` with matching status and host runtime identities. The ready Mac runtime and graph still served 1.4.287 at 02:13 UTC. At 04:26:12 UTC the owner verified the installed CLI and serving app on `darwin/1.4.288` with a ready graph. The packaged capacity check uses the executing host’s rateLimits snapshot ahead of scheduled bot launches and in cooperating worker callers. Manual and event starts and direct worker calls have no universal pre-launch hook. Real profile selection and end-to-end bot and worker admission require separate host acceptance.
- Previous Mac release and conditional Windows provenance (`orca-cli` & `orchestration`, MIT): [Mac v1.4.287](https://github.com/stablyai/orca/releases/tag/v1.4.287), annotated tag `8a57e15795f971c8e5829f960eab32c15efda365`, commit `2b532cbb78828706c43415fb5052adddca152c19`. The arm64 update ZIP SHA-256 is `7f90fef4c8ba54365969f7f864083af8e046b6fa0fd02fde6dd3f853590c8388`. The Mac acceptance receipt records the matching download, strict code signature and notarization. [Conditional Windows compatibility source](https://github.com/stablyai/orca/releases/tag/v1.4.285), commit `d363d41b6f31840b566b9d810ef327acf83331e0`, defines the CLI/app contract tested for a Windows-managed distro at 1.4.285. The native Windows CLI/app advanced from the signed-desktop `win32/1.4.287` observation to `win32/1.4.288` by 01:39 UTC on December 4. Neither qualifies the managed distro. The saved Windows-managed route named an absent distro and returned `remote_runtime_unavailable` (exit 1). It stays held pending evidence for the exact caller distro, serving runtime and account slot. The recovered WSL GUI and separately measured headless WSL both ran `linux/1.4.285`. The GUI routing challenge establishes peer transport only. Linux account dispatch stays held, including on the isolated 1.4.288 control.
- Repository Architecture & Registry: [Convergence Stack](../convergence-stack.md), [Clean Upstream Installation Registry](../clean-install-registry.md), [Manifest Guide](../manifest-guide.md)
