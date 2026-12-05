# Clean Upstream Installation & Framework Provisioning Registry (`L0`–`L10`)

**Latest verification:** 2026-12-05 (Layer-A registry prune to `38` active consumer-backed entries, single-owner deduplication of `maximhq/bifrost` into `L4` and `marimo` into `L9`, AGY-only `trivy` prune while preserving `noesis` L8 retention, and `actionlint 1.7.12` wiring via `prek`). Held Dec 8/9/11/12 cooldown pins are preserved without early bumps.

**Pruned Zero-Consumer Pins (Removed per `delete_to_add_policy`, 2026-12-05):**
- **L0:** `e2b`, `e2b-code-interpreter`, `@e2b/code-interpreter`, `daytona`, `@daytona/sdk`, `modal`, `@cloudflare/sandbox` + `wrangler` (0 live consumers; adopt one Harbor-supported backend on trigger).
- **L1:** `litert-lm` (`0.20.0`), `LocalOpenAIAgentConfig` (0 live consumers; local embeddings run via Ollama/MLX/XERJ).
- **L2:** 7 IDE-surface entries (`Antigravity IDE` `2.8.0`, VS Code `1.13.0`, Visual Studio `1.0.261116.0`, Eclipse `1.2.0`, ACP editor registry `antigravity-acp 1.5.0`; fleet runs headless Orca + CLI; ACP retained as protocol note via `agy acp`) and `opencode` (`2.4.3`, adds no new model family beyond Gemini/Claude/GPT).
- **L4:** `a2a-sdk` (`1.4.0`), `@a2a-js/sdk` (`1.3.0`) (0 cross-org consumers; Orca carries cross-host traffic).
- **L6:** `temporalio`, `restate-sdk` (`dbos==3.7.0` is sole durable engine), `google-adk`, `langgraph` / `@langchain/langgraph`, `agent-framework` / `Microsoft.Agents.AI`, `strands-agents`, `mastra` / `@mastra/core` (0 verified consumers in `agy-sota-convergence`, `noesis`, or `mac-sota-ecosystem`).
- **L7:** `graphiti-core`, `letta` / `letta-client`, `mem0ai` (moved to concise adopt-on-trigger watch note in `ADR-0009`).
- **L8 (`agy-sota-convergence` only):** `trivy` (`0.76.2`, 0 gate/workflow consumers in AGY; redundant with `osv-scanner` for `dependencies = []`; **`noesis` retains `trivy` in L8**).
- **L9:** redundant direct `gepa` (`0.1.4`) pin pruned (official `dspy==3.5.0` wheel metadata transitively requires `gepa>=0.1.4,<0.2` on Python `<3.15` for verified `dspy.GEPA`, asserted via `from dspy.teleprompt.gepa.gepa import GEPA; assert dspy.GEPA is GEPA`).

**Verification Method:** 100% live read-only queries against PyPI JSON API, npm Registry API, GitHub Release tags, Homebrew Formulae JSON API, and live `antigravity.google/docs/*.md` mirrors. Zero unpinned placeholders; zero global `pip install`.

---

## 1. Clean Provisioning & Isolation Hygiene Standards

To prevent global dependency pollution, binary/wheel skew, and non-reproducible CI builds across `L0`–`L10`, every upstream dependency MUST satisfy five invariants:

1. **Zero Global `pip install`:** Manage Python packages via `uv` (`0.13.10`) using locked project environments (`uv add <pkg>==<ver>`, plus committed `uv.lock` on projects with third-party runtime deps; this stdlib repository intentionally ships zero third-party runtime deps) or isolated tool environments (`uv tool install <pkg>==<ver>`).
2. **Exact Version Pinning & Lockfiles:** Pin Node/TypeScript dependencies with `--save-exact` and restore in CI with `npm ci`. Pin CLI/security binaries in repo-scoped [`mise.toml`](../mise.toml) (`mise` `2026.11.14`).
3. **Binary-Coupled Wheel Integrity:** Packages shipping compiled native runtimes inside wheels (`google-antigravity==0.1.24`, `ruff==0.17.6`, `ty==0.0.113`, `ast-grep-cli==0.51.3`, `zizmor==1.33.1`) MUST install from official wheels/releases—never raw source checkouts lacking the compiled runtime binary (note `codebase-memory-mcp==0.12.1` on PyPI is instead a `16 KB` pure-Python launcher shim that downloads the compiled binary; on macOS install via `mise`'s pinned GitHub release backend).
4. **Segregated Dependency Groups:** Keep SDK, cloud (`pydantic-ai`, `dbos`), eval (`inspect-ai`, `inspect-harbor`, `harbor`, `dspy`, `skillevaluator`), and dev tools isolated in separate [`pyproject.toml`](../pyproject.toml) dependency groups (`16` exact Python pins total).
5. **Host Secret Isolation:** Keep provider API keys and OAuth tokens exclusively in host OS keyrings or CI secret stores—never in `mise.toml`, `pyproject.toml`, `package.json`, `.agents/mcp_config.json`, or eval configs.

### Provisioner Baseline (Verified 2026-11-28)

| Tool | Registry / Channel | Verified Version (2026-11-28) | Clean Pinned Install Command | Post-Install Verify Command | Official URL |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`uv`** | Homebrew / Astral / `mise` | `0.13.10` | `mise use -g uv@0.13.10` *(or Homebrew / pinned `0.13.10` GitHub Release tarball)* | `uv --version` | `https://docs.astral.sh/uv/` |
| **`mise`** | Homebrew / JDX Releases | `2026.11.14` | `brew install mise` *(or pinned `v2026.11.14` GitHub Release archive + `mise self-update 2026.11.14`)* | `mise --version` | `https://mise.jdx.dev/` |
| **`prek`** | PyPI / GitHub / `mise` (`j178/prek`) | `0.5.12` (`2026-11-26`) | `mise use prek@0.5.12` | `prek --version` | `https://github.com/j178/prek` |

---

## 2. Master Clean Upstream Install Registry (`L0`–`L10`, `38` Entries)

### `L0` — Execution Isolation & Sandboxes

| Canonical Upstream | Registry / Channel | Exact Verified Version (2026-11-28 unless noted) | Clean Pinned Install Command | Post-Install Smoke / Verify Command | Zero-Self-Invention Boundary | Official URL |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **AGY OS-Native Terminal Sandbox** | Bundled in AGY App & CLI | App `2.37.0` (2026-11-30, [App changelog](https://antigravity.google/docs/changelog.md)) / CLI `1.5.22` (2026-12-02, [CLI release](https://github.com/google-antigravity/antigravity-cli/releases/tag/1.5.22)) | Bundled (zero separate install); enforce via `agy --sandbox`, `enableTerminalSandbox: true`, or App **Settings > Agent > Terminal Sandbox** | `agy --version \| grep -Fxq '1.5.22' && agy --help 2>&1 \| grep -Fq -- '--sandbox'` | Uses Linux kernel namespaces, macOS `sandbox-exec` (Seatbelt), and Windows AppContainer natively paired with `scripts/wsl_storage.py` (refuses DrvFs/9p hot paths); cloud sandboxes (Modal/Daytona) remain adopt-on-trigger when Harbor trials start | `https://antigravity.google/docs/sandbox.md` |

### `L1` — Frontier Models, Effort Routing & Sunset Enforcement

| Canonical Upstream | Registry / Channel | Exact Verified Version (2026-11-28) | Clean Pinned Install Command | Post-Install Smoke / Verify Command | Zero-Self-Invention Boundary | Official URL |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **AGY Hosted Frontier Roster & Orchestrator** | Hosted via AGY Auth (App/CLI/Extensions) | Post-Nov-30 safe lineup: `gemini-4-neon` (512K), `gemini-4-carbon`, `gemini-4-hydrogen`, `Orchestrator`, `claude-opus-5-5`, `claude-sonnet-5-5` | Bundled via `agy` / Antigravity App sign-in (zero package install); **never pin** retiring Nov-30 slugs (`gemini-4-argon`, `gemini-3.8-flash`, `gpt-oss-120b`, `claude-4-6`) | `agy models 2>/dev/null \| grep -Fq 'gemini-4-hydrogen'` *(paid plans additionally verify `gemini-4-neon`, `gemini-4-carbon`, `gemini-pro-orchestrator`, `claude-opus-5-5`, `claude-sonnet-5-5`)* | Use native AGY Orchestrator (paid plans) & `--effort` (`low\|medium\|high\|xhigh\|max`) instead of custom model routers; Apple Silicon GPU dedicated strictly to local embeddings (Ollama/MLX/XERJ) | `https://antigravity.google/docs/models.md` |

### `L2` — Multi-Surface Developer Harness (AGY App, Go CLI, Python SDK & ACP Protocol)

| Canonical Upstream | Registry / Channel | Exact Verified Version (2026-11-28 unless noted) | Clean Pinned Install Command | Post-Install Smoke / Verify Command | Zero-Self-Invention Boundary | Official URL |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Antigravity App (2.0)** | Official OS installer (`antigravity.google/download`) | `2.37.0` (`2026-11-30`) | Install signed release `v2.37.0` from `https://antigravity.google/download` (retains native `~/.agents/skills` discovery, expanded `Auto` mode, and MCP OAuth offline refresh tokens introduced in `v2.36.0`) | `plutil -extract CFBundleShortVersionString raw -o - /Applications/Antigravity.app/Contents/Info.plist` | Desktop multi-agent command center, built-in browser, Voice Mode, SSH, MCP Apps; never fork custom desktop chat shells | `https://antigravity.google/docs/getting-started.md` |
| **Antigravity CLI (`agy`)** | `mise` (`aqua:google-antigravity/antigravity-cli`) + GitHub Releases | `1.5.22` (`2026-12-02` GitHub/local, adopted early per owner decision Item #72; held at `1.5.22` while `1.5.25` fails Gates #18/#19) | `mise use -g agy@1.5.22` *(or pinned GitHub Release `1.5.22` binary archive)* | `agy_version=$(agy --version) && test "$agy_version" = 1.5.22 && agy acp --help` | Native Go TUI (`agentMode: "auto"`, `artifactReviewPolicy: "always-proceed"`), headless `-p`/`stream-json`, `agy acp` stdio JSON-RPC server (ACP protocol note only; 7 IDE-surface registry pins pruned); zero custom PTY/CLI wrappers | `https://github.com/google-antigravity/antigravity-cli/releases/tag/1.5.22` |
| **Antigravity Python SDK (`google-antigravity`)** | PyPI (Apache-2.0, binary-coupled wheel) | `0.1.24` (2026-11-19 PyPI; `2026-11-16` changelog) | `uv add --group sdk google-antigravity==0.1.24` *(always wheel install; never raw GitHub source)* | `uv run --group sdk python -c "import google.antigravity as ag, sys, importlib.metadata as m; v = m.version('google-antigravity'); print(ag.__name__, v); sys.exit(v != '0.1.24')"` | Embeds compiled `localharness` with policies, hooks, subagents, `beta.workflows`, OTel tracing | `https://pypi.org/project/google-antigravity/0.1.24/` |

### `L3` — Intra-Session Multi-Agent Orchestration

| Canonical Upstream | Registry / Channel | Component Version & Evidence Date | Clean Pinned Install Command | Post-Install Smoke / Verify Command | Zero-Self-Invention Boundary | Official URL |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **AGY Native Orchestration Suite** (Subagents, `/swarm`, `/run-workflow`, `/boost`, `/teamwork`) | Bundled in AGY App, CLI & Python SDK | App `2.37.0` (2026-11-30, [App changelog](https://antigravity.google/docs/changelog.md)) / CLI `1.5.22` (2026-12-02, [CLI release](https://github.com/google-antigravity/antigravity-cli/releases/tag/1.5.22)) / SDK `0.1.24` (2026-11-19 [PyPI files](https://pypi.org/project/google-antigravity/0.1.24/#files), 2026-11-16 [SDK changelog](https://antigravity.google/docs/changelog.md)) | Bundled (zero external install; `/run-workflow` unpacks its own bundled Python runtime or respects `ANTIGRAVITY_PYTHON`) | `agy --version && agy agents` | Never build custom multi-agent chat routers, ad-hoc subprocess fan-out managers, or polling loops | `https://antigravity.google/docs/swarm.md`, `https://antigravity.google/docs/dynamic-workflows.md` |

### `L4` — Cross-Session & Multi-Host Messaging

| Canonical Upstream | Registry / Channel | Exact Verified Version (2026-11-28 unless noted) | Clean Pinned Install Command | Post-Install Smoke / Verify Command | Zero-Self-Invention Boundary | Official URL |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **AGY Conversation Management API, Sidecars (`agentapi`), Hooks, Remote Control / Agents / SSH** | Bundled in AGY App & CLI | App `2.37.0` (2026-11-30, [App changelog](https://antigravity.google/docs/changelog.md), Conversation Management API since `v2.35.0`, SSH since `v2.33.0`) / CLI `1.5.22` (2026-12-02, [CLI release](https://github.com/google-antigravity/antigravity-cli/releases/tag/1.5.22), `--remote-agent`, `remote-control`) | Bundled (zero external install); configure declaratively via `.agents/hooks.json` and `~/.gemini/config/sidecars/` | `agy remote-control --help` | Use native Connect HTTP+JSON lifecycle API, `sidecar.json` `agentapi`, and OpenSSH host connections instead of ad-hoc socket daemons | `https://antigravity.google/docs/sidecars.md`, `https://antigravity.google/docs/ssh.md` |
| **`orca`** (Heterogeneous Worktree & Mail Orchestrator) | GitHub Releases (`stablyai/orca`) | `v1.4.288 (Mac)` | Download the official [Mac release](https://github.com/stablyai/orca/releases/tag/v1.4.288) | `orca --version && orca status --json` | Cross-agent (AGY/Claude/Codex/Pi) worktrees, owner-scoped saved-account checks, terminal control, mail orchestration (`ask`, `gate-resolve`, `request-show`, `worker-stop`/`abandon`/`release`, `deny`, `check --peek`), and host-wide domain-neutral MCP (`orca mcp`); never script raw `git worktree` + tmux PTY hacks | `https://github.com/stablyai/orca/releases/tag/v1.4.288` |
| **`maximhq/bifrost`** (Optional API-Key & MCP Gateway — Single Owner `L4`) | GitHub Releases / npm (`@maximhq/bifrost`, Go Apache-2.0) | `transports/v2.7.0` (`2026-11-27`) / `npm @maximhq/bifrost@1.6.3` (`2026-05-20`) | **Mac Hold.** Staged disabled; optional post-admission only (direct official provider SDKs are the primary path for banked T1–T5; WSL port `:20129`). | Mac policy refuses startup and admits zero gateway inference. Listener health establishes reachability only. | Single owning layer `L4` (deduplicated out of `L5`). On Mac, run Ollama, `mlx-lm` or local vLLM directly and use first-party CLI login for consumer accounts; direct provider SDKs carry banked API tranches. Other hosts require independent admission (WSL must bind `:20129` because `optuna-dashboard` owns `:8080`). | `https://github.com/maximhq/bifrost/releases/tag/transports/v2.7.0` · [Mac routing policy](https://github.com/seathatflowsinourveins/mac-sota-ecosystem/blob/c2c5ec699a0554dc71e9a0e1f38767ee1c70e559/docs/adr/ADR-0004.md#L33-L35) · [Mac staging and cutover](https://github.com/seathatflowsinourveins/mac-sota-ecosystem/blob/c2c5ec699a0554dc71e9a0e1f38767ee1c70e559/docs/adr/ADR-0008.md#L32) |

At 01:26:05 UTC on December 4, the Mac owner observed a ready, reachable `darwin` CLI/app at `1.4.287` with matching status and host runtime identities. The ready Mac runtime and graph still served 1.4.287 at 02:13 UTC. At 04:26:12 UTC the owner verified the installed CLI and serving app on `darwin/1.4.288` with a ready graph. This qualifies the host version. Real profile selection and end-to-end bot and worker admission require separate host acceptance.

By 01:39 UTC on December 4 the native Windows CLI and serving app were running `win32/1.4.288` after updating. The separately staged installer was never launched. An earlier native PowerShell check measured `win32/1.4.287` and verified the desktop Authenticode signature. On a native Windows host, the scoped `capacity` and `choose` preflights can pass when the `win32/1.4.288` CLI and serving app match the caller’s runtime, the selected profile is authorized for the workload, model and effort, and fresh readings show sufficient capacity in every applicable window. The workload must also fit its authorized allocation. The legacy `native` host snapshot and `win32/1.4.287` still hold.

On December 4, all 35 dispatch tests passed on Windows NTFS in both the source checkout and the exported practice package. All four physical Codex and Claude probes (host and distro for each) held. The recorded launch, concurrent claim and ledger replay used synthetic fixtures.

The WSL GUI recovered ready on `linux/1.4.285` and returned an authenticated WSL-to-Mac routing challenge. That return establishes peer transport only. The separate headless WSL runtime was last measured on `linux/1.4.285`. The isolated 1.4.288 control qualifies no deployed WSL route. Linux-native account dispatch stays held. The saved Windows-managed route named an absent distro and returned `remote_runtime_unavailable` (exit 1). It stays held pending evidence for the exact caller distro, serving runtime and account slot. Windows-managed `win32/1.4.285` compatibility has fixture coverage only.

### `L5` — Vertical Tool, Data & Interactive UI Protocol (MCP `2026-07-28` + `SEP-1865`)

| Canonical Upstream | Registry / Channel | Exact Verified Version (2026-11-28 unless noted) | Clean Pinned Install Command | Post-Install Smoke / Verify Command | Zero-Self-Invention Boundary | Official URL |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`mcp`** (Python SDK) | PyPI (LF AAIF) | `2.3.0` (2026-10-02) | `uv add --group sdk mcp==2.3.0` | `uv run --group sdk python -c "import mcp, sys, importlib.metadata as m; v = m.version('mcp'); print(mcp.__name__, v); sys.exit(v != '2.3.0')"` | Stateless Streamable HTTP & Stdio MCP servers (`2026-07-28`); **do not** adopt legacy HTTP+SSE transport | `https://pypi.org/project/mcp/2.3.0/` |
| **`@modelcontextprotocol/server` + `@modelcontextprotocol/client`** (TS SDK v2, Apache-2.0) | npm (LF AAIF) | `2.4.0` | `npm install --save-exact @modelcontextprotocol/server@2.4.0 @modelcontextprotocol/client@2.4.0` | `node -e "console.log(require.resolve('@modelcontextprotocol/server'), require.resolve('@modelcontextprotocol/client'))"` | Official AAIF MCP `2026-07-28` split TypeScript server/client SDKs satisfying `@modelcontextprotocol/ext-apps@2.0.4` `^2.0.0` peerDeps (Streamable HTTP, CIMD/RFC 9207) | `https://github.com/modelcontextprotocol/typescript-sdk` |
| **`@modelcontextprotocol/ext-apps`** (MCP Apps `SEP-1865`) | npm (LF AAIF) | `2.0.4` (npm `latest` dist-tag; `2.1.0` enables a WebMCP bridge by default; adoption deferred to maintainer review) | `npm install --save-exact @modelcontextprotocol/ext-apps@2.0.4` | `node -e "import('@modelcontextprotocol/ext-apps').then(() => console.log('ok'))"` | Sandboxed `ui://` HTML MCP Apps rendering inline, side-panel, full-page, and custom viewers in AGY App `v2.34.0+` | `https://modelcontextprotocol.io/extensions/apps/overview` |

### `L6` — Durable Cloud Workflow Execution & Production Agent Frameworks

| Canonical Upstream | Registry / Channel | Exact Verified Version (2026-11-28 unless noted) | Clean Pinned Install Command | Post-Install Smoke / Verify Command | Zero-Self-Invention Boundary | Official URL |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`dbos`** | PyPI | `3.7.0` (2026-11-24) | `uv add --group cloud dbos==3.7.0` | `uv run --group cloud python -c "import dbos, sys, importlib.metadata as m; v = m.version('dbos'); print(dbos.__name__, v); sys.exit(v != '3.7.0')"` | Sole canonical durable workflow engine: crash-proof Postgres/SQLite checkpointing without a separate orchestrator cluster (`dbos 3.7.0` omits `dbos.__version__`; verify via `importlib.metadata.version`) | `https://pypi.org/project/dbos/3.7.0/` |
| **`pydantic-ai`** | PyPI | `2.77.0` (2026-11-28) | `uv add --group cloud pydantic-ai==2.77.0` | `uv run --group cloud python -c "import pydantic_ai, sys, importlib.metadata as m; v = m.version('pydantic-ai'); print(pydantic_ai.__name__, v); sys.exit(v != '2.77.0')"` | Typed, provider-neutral, OTel-native Python agents paired with `dbos==3.7.0` (`DBOSDurability`) | `https://pypi.org/project/pydantic-ai/2.77.0/` |
| **`openai-agents`** / **`@openai/agents`** *(conditional)* | PyPI / npm | Python `0.26.1` · npm `0.23.0` (both 2026-11-30) | Python: `uv add openai-agents==0.26.1` · TS: `npm install --save-exact @openai/agents@0.23.0` | Python: `uv run python -c "import agents, sys, importlib.metadata as m; v = m.version('openai-agents'); print(v); sys.exit(v != '0.26.1')"` · TS: `npm ls --depth=0 @openai/agents@0.23.0 && node -e "import('@openai/agents').then(() => console.log('ok'))"` | Conditional vendor-native OpenAI handoffs & guardrails for banked-API lanes | `https://pypi.org/project/openai-agents/0.26.1/` |
| **`claude-agent-sdk`** / **`@anthropic-ai/claude-agent-sdk`** *(conditional)* | PyPI / npm | Python `0.2.189` · npm `0.3.333` (npm 2026-11-30) | Python: `uv add claude-agent-sdk==0.2.189` · TS: `npm install --save-exact @anthropic-ai/claude-agent-sdk@0.3.333` | Python: `uv run python -c "import claude_agent_sdk; print('ok')"` · TS: `npm ls --depth=0 @anthropic-ai/claude-agent-sdk@0.3.333 && node -e "import('@anthropic-ai/claude-agent-sdk').then(() => console.log('ok'))"` | Conditional vendor-native Claude Code loop, hooks, and MCP embedding for banked-API lanes | `https://pypi.org/project/claude-agent-sdk/0.2.189/` |

### `L7` — Tri-Layer Compounding Memory & Code/Corpus Intelligence

| Canonical Upstream | Registry / Channel | Exact Verified Version (2026-11-28) | Clean Pinned Install Command | Post-Install Smoke / Verify Command | Zero-Self-Invention Boundary | Official URL |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`xerj`** | GitHub Releases (`xerj-org/xerj`) / Nix *(not interchangeable)* | `v1.0.0-rc.105` (`7ba0069e4e48`, `2026-11-23`; no stable tag) | **Release binary (adopted directly under Decision D3 quality-and-SOTA-only policy; bundles `xerj-infer`/`xerj-serve`/`xerj-exec`, index format 4/5):** download pinned release `v1.0.0-rc.105` archive; **Source build (index format 3 only — not interchangeable across rebuilds):** `nix run github:xerj-org/xerj/v1.0.0-rc.105 -- --version` *(executes the pinned Nix build once without installing on `PATH`—a subsequent bare `xerj` could resolve to a previously installed release binary of the same version; launch via `nix run github:xerj-org/xerj/v1.0.0-rc.105 -- mcp --disable-feedback` or an explicit Nix `result/bin/xerj` path)* | **Release binary:** `xerj --version \| grep -Fxq "xerj v1.0.0-rc.105"`; **Nix source build:** `nix run github:xerj-org/xerj/v1.0.0-rc.105 -- --version \| grep -Fxq "xerj v1.0.0-rc.105"` *(or explicit Nix `result/bin/xerj --version`)* | Static Rust hybrid BM25+kNN search + `/_memory/{ns}` MCP engine (pin HF revision SHA for `thenlper/gte-small`); adopted directly with zero license-gating friction (Decision D3); pin `xerj mcp --disable-feedback` / `XERJ_DISABLE_FEEDBACK=true` (or `nix run github:xerj-org/xerj/v1.0.0-rc.105 -- mcp --disable-feedback` for the source build) to disable default-on PR/POST field reports; `xerj mcp` defaults to `2025-06-18` | `https://github.com/xerj-org/xerj/releases/tag/v1.0.0-rc.105` |
| **`codebase-memory-mcp`** | GitHub / `mise` / PyPI shim | `0.12.1` (2026-10-16) | `mise use -g github:DeusData/codebase-memory-mcp@v0.12.1` *(macOS primary; PyPI `uv tool install codebase-memory-mcp==0.12.1` installs a 16 KB downloader shim)* | `codebase-memory-mcp --version \| grep -Fxq "codebase-memory-mcp 0.12.1"` | Native tree-sitter AST/call-graph MCP (`17` tools incl. `search_graph`, `trace_path`) + index-stored `manage_adr` (one doc/project); open upstream issue `#2530` (19–38 s macOS `initialize` reported on `0.11.0`, not measured on `0.12.1`) | `https://github.com/DeusData/codebase-memory-mcp/releases/tag/v0.12.1` |

*Adopt-on-trigger watch note (not pinned in registry):* `graphiti-core`, `letta`, `mem0ai`, `lancedb`, and `qdrant-client` remain unpinned until concrete scale or multi-user triggers are met (`ADR-0009`).

### `L8` — Deterministic Security, Static Analysis & Policy Gates

| Canonical Upstream | Registry / Channel | Exact Verified Version (2026-11-28 unless noted) | Clean Pinned Install Command | Post-Install Smoke / Verify Command | Zero-Self-Invention Boundary | Official URL |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **AGY Permissions, Hooks & Isolated Browser** | Bundled in AGY App & CLI | App `2.37.0` / CLI `1.5.22` | Bundled natively (`0` custom global hooks under OS Seatbelt + `agentMode: "auto"`) | `agy --version` | Native `Deny > Ask > Allow`, resolved absolute deny paths, opt-in fail-closed `PreToolUse` hooks & isolated browser | `https://antigravity.google/docs/permissions.md` |
| **`ruff`** | PyPI / Homebrew / `mise` | `0.17.6` (2026-11-19) | `uv tool install ruff==0.17.6` (or `mise use ruff@0.17.6`) | `ruff --version` | Sub-second Rust Python linter/formatter for `prek` & CI | `https://docs.astral.sh/ruff/` |
| **`ty`** | PyPI | `0.0.113` (`2026-11-29` PyPI & local Mac `mise`; held for Dec 8 cooldown wave) | `uv tool install ty==0.0.113` (or `mise use uv:ty@0.0.113`) | `ty --version` | Fast Rust Python static type verification | `https://pypi.org/project/ty/0.0.113/` |
| **`ast-grep`** (`ast-grep-cli` / `@ast-grep/cli`) | PyPI / npm / Homebrew | `0.51.3` (2026-11-16) | `uv tool install ast-grep-cli==0.51.3` (or `npm install --save-exact @ast-grep/cli@0.51.3`) | `ast-grep --version` | Structural AST rules escalating repeated prose rule violations to CI | `https://ast-grep.github.io/` |
| **`gitleaks`** | GitHub / Homebrew / `mise` | `8.30.1` (`v8.30.1`) | `mise use gitleaks@8.30.1` | `gitleaks version` | Deterministic secret leak prevention in CI (`gitleaks dir --redact .` & `gitleaks git --redact .`) | `https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1` |
| **`actionlint`** | GitHub / Homebrew / `mise` | `1.7.12` (`v1.7.12`, wired via `prek` 2026-12-05) | `mise use actionlint@1.7.12` | `actionlint -version` | Static GitHub Actions workflow syntax, expression & runner-label linter wired via `prek` (`prek run actionlint --all-files`) | `https://github.com/rhysd/actionlint/releases/tag/v1.7.12` |
| **`osv-scanner`** | GitHub / Homebrew / `mise` | `2.7.1` (`v2.7.1`) | `mise use osv-scanner@2.7.1` | `osv-scanner --version` | OSV database SBOM/lockfile vulnerability gating (`syft` CycloneDX SBOM, plus `uv.lock`/`package-lock.json` when present); `trivy` pruned strictly in `agy-sota-convergence` (`noesis` retains `trivy` in L8) | `https://github.com/google/osv-scanner/releases/tag/v2.7.1` |
| **`shellcheck`** | GitHub / Homebrew / `mise` | `0.11.0` (`v0.11.0`) | `mise use shellcheck@0.11.0` | `shellcheck --version` | Static verification of hook and automation shell scripts | `https://github.com/koalaman/shellcheck/releases/tag/v0.11.0` |
| **`zizmor`** | PyPI / GitHub / Homebrew | `1.33.1` (2026-11-22) | `uv tool install zizmor==1.33.1` (or `mise use zizmor@1.33.1`) | `zizmor --version` | Static security audit of `.github/workflows/*.yml` | `https://docs.zizmor.sh/` |
| **`syft`** | GitHub / Homebrew / `mise` | `1.57.2` (`v1.57.2`) | `mise use syft@1.57.2` | `syft version` | CycloneDX/SPDX SBOM provenance generation | `https://github.com/anchore/syft/releases/tag/v1.57.2` |

### `L9` — Adversarial Evaluation, Red-Teaming & Trace-to-Skill Optimization

| Canonical Upstream | Registry / Channel | Exact Verified Version (2026-11-28) | Clean Pinned Install Command | Post-Install Smoke / Verify Command | Zero-Self-Invention Boundary | Official URL |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`inspect-ai`** + **`inspect-harbor`** | PyPI | `inspect-ai` `0.3.292` · `inspect-harbor` `1.0.0` | `uv add --group eval inspect-ai==0.3.292 inspect-harbor==1.0.0` | `uv run --group eval inspect --version` | Isolated Docker/K8s frontier eval framework by UK AISI & Meridian Labs (`pinned, not executed by CI or check.sh`) | `https://inspect.aisi.org.uk/` |
| **`harbor`** | PyPI | `0.27.0` (2026-11-21) | `uv add --group eval harbor==0.27.0` | `uv run --group eval harbor --help` | Multi-sandbox eval & rollout harness powering Terminal-Bench 4.1.0 (`pinned, not executed by CI or check.sh`; note `skillevaluator==1.2.1` `tier3` pulls `harbor[gke]==0.25.0`) | `https://www.harborframework.com/` |
| **`promptfoo`** *(CONDITIONAL KEEP through Dec 9)* | npm | `0.126.0` | `npm install --save-exact --save-dev promptfoo@0.126.0` | `npx -y promptfoo@0.126.0 --version` | **CONDITIONAL KEEP through 2026-12-09** for JEV T4 multi-backend matrix & planted-news red-team; prune if T4 is not wired into CI by Dec 9 (`pinned, not executed by CI or check.sh`) | `https://promptfoo.dev` |
| **`dspy`** *(provides verified `dspy.GEPA`)* | PyPI | `3.5.0` (2026-11-10) | `uv add --group eval dspy==3.5.0` | `uv run --python 3.13 --group eval python -c "import dspy; from dspy.teleprompt.gepa.gepa import GEPA; assert dspy.GEPA is GEPA; print(dspy.__version__)"` | Metric-driven module/prompt compilation including verified `dspy.GEPA` (wheel metadata requires `gepa>=0.1.4,<0.2` on Python `<3.15`; redundant direct `gepa` pin pruned; `pinned, not executed by CI or check.sh`) | `https://pypi.org/project/dspy/3.5.0/` |
| **`skillevaluator`** | PyPI / GitHub (`NVIDIA/SkillEvaluator`) | `1.2.1` (2026-11-25) | `uv tool install --python 3.13 "skillevaluator[tier2,tier3]==1.2.1"` | `skillevaluator --version` | Multi-tier (`Tier 1–3`) static, security/PII, dedup, and live A/B `skill_lift` gating (CI runs `tier1 --no-llm` enforcing `70`; `tier2`/`tier3` run locally; `1.2.1` `tier3` requires `harbor[gke]==0.25.0` and `mcp<2,>=1.30.0`, while `1.3.1`/`1.4.0` move to `harbor[gke]==0.27.0` and `mcp<3,>=2.3.0`) | `https://github.com/NVIDIA/SkillEvaluator/releases/tag/v1.2.1` |
| **`marimo`** *(Single Owner `L9`)* | PyPI (Apache-2.0) | `0.26.0` (`2026-11-24`) | `uv tool install marimo==0.26.0` | `marimo --version` | Single owning layer `L9` (deduplicated from `L2`/`L6`): pure-Python reactive notebooks for reproducible eval telemetry, trace analysis, and research apps | `https://pypi.org/project/marimo/0.26.0/` |

### `L10` — Telemetry, Provenance & ADR Documentation Portal

| Canonical Upstream | Registry / Channel | Exact Verified Version (2026-11-28) | Clean Pinned Install Command | Post-Install Smoke / Verify Command | Zero-Self-Invention Boundary | Official URL |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`opentelemetry-sdk`** + **`opentelemetry-exporter-otlp`** + **`opentelemetry-semantic-conventions`** | PyPI *(complements native AGY SDK `v0.1.5+` OTel)* | `opentelemetry-sdk` `1.45.2` · `opentelemetry-exporter-otlp` `1.45.2` · `opentelemetry-semantic-conventions` `0.66b2` *(canonical GenAI spec: `open-telemetry/semantic-conventions-genai` `v0.1.0`, `d0e74ba6c48b`)* | `uv add --group sdk opentelemetry-sdk==1.45.2 opentelemetry-exporter-otlp==1.45.2 opentelemetry-semantic-conventions==0.66b2` | `uv run --group sdk python -c "import opentelemetry.sdk, opentelemetry.exporter.otlp, opentelemetry.semconv, sys, importlib.metadata as m; v = (m.version('opentelemetry-sdk'), m.version('opentelemetry-exporter-otlp'), m.version('opentelemetry-semantic-conventions')); print(*v); sys.exit(v != ('1.45.2', '1.45.2', '0.66b2'))"` | Vendor-neutral OTel GenAI spans (`gen_ai.invoke_agent.internal` [absorbing `invoke_workflow` span in `v0.1.0` while `gen_ai.operation.name` stays `invoke_workflow`], `execute_tool`, `traceparent` over MCP `params._meta`; `0.66b2` deprecates in-package `gen_ai.*` constants as conventions moved to `open-telemetry/semantic-conventions-genai@v0.1.0`) | `https://github.com/open-telemetry/opentelemetry-python` |
| **`zensical`** | PyPI / GitHub (`zensical/zensical`) | `0.1.4` (`2026-11-27`) | `uv tool install zensical==0.1.4` | `zensical --version` | Modern static documentation & MADR 4.0.0 ADR portal | `https://github.com/zensical/zensical/releases/tag/v0.1.4` |

---

## 3. Observed Workstation Pin-Parity Baseline (2026-12-05 unless noted)

Verified live on macOS `arm64` using native package managers only (`mise`, isolated `uv tool`, and SHA-256-verified official releases; zero `sudo`, zero global `pip`, `0` custom global hooks under OS Seatbelt + `agentMode: "auto"`):

| CLI / Surface | Verified Local Output (`2026-11-28` unless noted) | Registry Pin | Provisioning Channel & Parity Status |
| :--- | :--- | :--- | :---: |
| **`Antigravity.app`** | `2.37.0` *(Mac, 2026-11-30)* | `2.37.0` | Official macOS release (native `~/.agents/skills` introduced `v2.36.0`, expanded `Auto`, OAuth offline refresh) — **`EXACT PARITY`** |
| **`agy`** | `1.5.22` *(Mac live, 2026-12-02)* | `1.5.22` | `mise use -g agy@1.5.22` *(adopted early per owner decision Item #72; held at `1.5.22`)* — **`EXACT PARITY`** |
| **`claude`** | `2.1.332` *(Mac, 2026-11-30)* | `2.1.332` | Official CLI (`5` accounts, `codex@openai-codex v1.0.6`, `claude-fable-5-2`; adoption of `2.1.334` deferred) — **`EXACT PARITY`** |
| **`codex`** | `codex-cli 0.172.0` | `0.172.0` | Official Rust CLI (`3/5` paid frontier-capable Orca accounts out of `5` total on Mac [`2/5` Free-tier excluded] + paid `promax` on Noesis, `gpt-6.2-astra xhigh` + `-p sol`, `codex app-server`) — **`EXACT PARITY`** |
| **`pi`** *(conditional harness)* | `1.7.0` | `1.7.0` | Official CLI (harness, not a model family; opposite-family review is `Gemini <-> Claude <-> GPT`) — **`EXACT PARITY`** |
| **`gemini`** | `0.71.1` | `0.71.1` | Official CLI (API/Enterprise only; consumer tiers retired `2026-06-18`) — **`EXACT PARITY`** |
| **`marimo`** | `0.26.0` | `0.26.0` | `uv tool install marimo==0.26.0` *(single owner `L9`)* — **`EXACT PARITY`** |
| **`promptfoo`** | `0.126.0` | `0.126.0` | npm / global pin *(CONDITIONAL KEEP through Dec 9 for JEV T4)* — **`EXACT PARITY`** |
| **`mise`** | `2026.11.14 macos-arm64 (2026-11-24)` | `2026.11.14` | `mise self-update 2026.11.14` — **`EXACT PARITY`** |
| **`uv`** | `uv 0.13.10` | `0.13.10` | `mise use -g uv@0.13.10` — **`EXACT PARITY`** |
| **`prek`** | `prek 0.5.12` | `0.5.12` | `mise use prek@0.5.12` — **`EXACT PARITY`** |
| **`ty`** | `ty 0.0.113` *(Mac, 2026-11-30)* | `0.0.113` | `mise` + `uv tool install ty==0.0.113` *(held for Dec 8 cooldown wave)* — **`EXACT PARITY`** |
| **`ruff`** | `ruff 0.17.6` | `0.17.6` | `mise` + `uv tool` — **`EXACT PARITY`** |
| **`ast-grep`** | `ast-grep 0.51.3` | `0.51.3` | `mise` + `uv tool` — **`EXACT PARITY`** |
| **`zizmor`** | `zizmor 1.33.1` | `1.33.1` | `uv tool install zizmor==1.33.1` — **`EXACT PARITY`** |
| **`zensical`** | `0.1.4` | `0.1.4` | `uv tool install zensical==0.1.4` — **`EXACT PARITY`** |
| **`gitleaks`** | `8.30.1` | `8.30.1` | `mise` — **`EXACT PARITY`** |
| **`actionlint`** | `1.7.12` *(Mac live, 2026-12-05)* | `1.7.12` | `mise use actionlint@1.7.12` *(wired via `prek`)* — **`EXACT PARITY`** |
| **`osv-scanner`** | `osv-scanner version: 2.7.1` | `2.7.1` | `mise use -g osv-scanner@2.7.1` — **`EXACT PARITY`** |
| **`shellcheck`** | `version: 0.11.0` | `0.11.0` | `mise` — **`EXACT PARITY`** |
| **`syft`** | `1.57.2` | `1.57.2` | `mise use -g syft@1.57.2` — **`EXACT PARITY`** |
| **`skillevaluator`** | `skillevaluator, version 1.2.1` | `1.2.1` | `uv tool install --python 3.13 "skillevaluator[tier2,tier3]==1.2.1"` — **`EXACT PARITY`** |
| **`codebase-memory-mcp`** | `codebase-memory-mcp 0.12.1` | `0.12.1` | `mise` shim across all global harnesses — **`EXACT PARITY`** |
| **`xerj`** | `xerj v1.0.0-rc.105` | `v1.0.0-rc.105` | Managed `launchd` `org.xerj.node` (`:9200`, Candle `thenlper/gte-small` 384d host override, `0` domain-specific indices globally; adopted directly under Decision D3 quality-and-SOTA-only policy with zero license-gating friction; pin `--disable-feedback` / `XERJ_DISABLE_FEEDBACK=true` to disable default-on PR/POST feedback egress) — **`EXACT PARITY`** |
| **`orca`** | `1.4.288` *(Mac CLI/app, 2026-12-04 04:26:12 UTC)* | `v1.4.288` | Installed and serving with a ready graph. The preceding 02:13 UTC runtime observation was 1.4.287. |

**Safe Zero-Secret CLI Settings Check (`~/.gemini/antigravity-cli/settings.json`):** Boolean-only inspection of model-selection keys (`model`, `defaultModel`, `orchestrator`, `models`) confirmed `settings_json_exists: true` and **`retiring_model_hits_count: 0`** against the `2026-11-30` sunset regex (zero raw config contents or credentials accessed).
