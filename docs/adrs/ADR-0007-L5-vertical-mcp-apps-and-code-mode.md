---
id: ADR-0007
layer: L5
status: accepted
date: 2026-12-03
decision-makers: SOTA Convergence Swarm (Verified 2026-12-06)
consulted: [sota-ecosystem, cross-session, changelogs, best-practices]
informed: [verifier, coordinator]
---

# ADR-0007: L5 — Vertical Tool, Data, and UI Protocol (MCP 2026-07-28 Stateless Core, MCP Apps & Code Mode)

## Context and Problem Statement

Connecting AI agents downward to databases, issue trackers, cloud APIs, memory servers, and interactive rich UIs historically suffered from N×M custom tool integrations, massive prompt-token inflation from upfront tool schemas, brittle stateful SSE connections that failed behind cloud load balancers, and insecure server-to-client model borrowing. With the Linux Foundation AAIF **Model Context Protocol (MCP) `2026-07-28` specification** establishing a stateless core, formalizing the **Tasks** and **MCP Apps (`SEP-1865`)** extensions, and formally deprecating **Roots, Sampling, and Logging (`SEP-2577`)**, how should Layer `L5` govern vertical tool, data, and UI connectivity across AGY and cloud runtimes?

## Decision Drivers

- **Stateless Horizontal Scale:** Cloud MCP servers that this project builds or deploys must run behind standard load balancers without sticky session affinity (`Mcp-Session-Id` retired; self-describing `_meta` and `Mcp-Method`/`Mcp-Name` gateway headers).
- **Prompt-Cache & Token Budget Discipline:** Avoid stuffing hundreds of tool schemas into every turn by defaulting to AGY lazy loading (`call_mcp_tool`), enforcing `<= 3` `"eager": true` tools **project-wide** (`mcpServers.<server>.tools.<toolName>.eager`), and adopting Programmatic Tool Calling / Cloudflare Code Mode for large API catalogs. The cap counts the full MCP tool schemas a client exposes to the model at startup, in total across every participating server. Deferred tool names do not count.
- **Sandboxed Interactive UI Without Custom Frontends:** Deliver rich visual workflows via standardized CSP-isolated **MCP Apps (`SEP-1865`, `2026-01-26`)** (`ui://` resources + AGY App `v2.34.0+` `aux_pane`/`global` entrypoints).
- **Zero `SEP-2577` & Legacy Transport Debt:** Prohibit new implementations from adopting `SEP-2577` deprecated primitives (**Roots**, **Sampling**, **Logging**) or legacy HTTP+SSE (`McpSseServer` removed in AGY SDK `v0.1.2`), and standardize OAuth 2.1 on **RFC 8707 / RFC 9207** + **CIMD** (away from DCR).
- **Strict Layer Disjointness (`L5` vs. `L4`):** MCP handles vertical agent-to-tool/UI calls; horizontal peer agent delegation stays exclusively in `L4` (A2A / Orca / AGY messaging).

## Considered Options

1. **Option 1 (Chosen): MCP `2026-07-28` Stateless Core + Formal Extensions (`Tasks` & `MCP Apps SEP-1865`) + Lazy Loading / Code Mode** — with strict bans on `SEP-2577` (`Roots`/`Sampling`/`Logging`), legacy HTTP+SSE, and `> 3` eager tools.
2. **Option 2 (Rejected): Legacy Stateful MCP (`2025-11-25` / HTTP+SSE) Using Server-Initiated Sampling, Roots, and Eager Full-Catalog Loading.**
3. **Option 3 (Rejected): Custom Per-Service Python/REST Glue Wrappers & Bespoke Standalone React Sidecar Dashboards.**

## Decision Outcome

Chosen option: **Option 1 — MCP `2026-07-28` Stateless Core + Formal Extensions (`Tasks` & `MCP Apps SEP-1865`) + Lazy Loading / Code Mode**, because it aligns 1:1 with Linux Foundation AAIF governance, AGY App `v2.37.0` (MCP OAuth offline refresh tokens introduced in `v2.36.0` + `ui://` MCP Apps) / CLI `1.5.22` / SDK native MCP support, and late-2026 token-efficiency economics (up to 99.9% schema overhead reduction via Code Mode / lazy loading).

Canonical global `L5` plugin, host-registry & gateway posture (live-verified `2026-12-02`):

1. **Clean Global AGY Marketplace Plugin Core (`<= 3` Eager Cap Preserved via Lazy `call_mcp_tool`):** Standardize global workstation capabilities on verified official/partner Marketplace plugins: universal core (`chrome-devtools-plugin`, `context7`, `egm`, `parallel` [`parallel_parallel-search`], `google-antigravity-sdk`, `google-developer-knowledge`) plus optional official Marketplace productivity/science plugins (`gdocs`, `scientific-literature`; `0` custom hooks/wrappers), alongside `L7` `codebase-memory-mcp` + `xerj`, keeping domain-specific servers strictly scoped to project workspaces.
2. **Orca `1.4.288` Host-Wide MCP Registry (`L5` Plane — Domain-Neutral Only):** Orca `1.4.288` maintains a host-wide MCP server registry (`orca mcp connect` / `exec` / `env`, injected into new agent sessions on that host) alongside `mcp_config.json` and Marketplace plugins. Restrict the host-wide registry strictly to **domain-neutral servers** (`0` domain-specific MCPs globally), never emit saved environment secrets via `orca mcp env <id>`, and track periodic host-registry inspection as a dated user-delegated residual in the manifest using `orca mcp list --environment local --json` for server metadata. [Pinned list contract](https://github.com/stablyai/orca/blob/ef8cac5d3286ccdee82a25714860b2834288699a/src/cli/specs/mcp.ts#L6-L15)
3. **Gateway ownership deduplicated to `L4` (`ADR-0006`):** `maximhq/bifrost` (`transports/v2.7.0`, Mac Hold, optional post-admission only; WSL `:20129`) is owned exclusively by `L4` (`l4_bifrost_gateway`; deduplicated out of `L5` on `2026-12-05` to preserve disjoint layer ownership). Direct official provider SDKs carry programmatic inference; consumer OAuth stays in first-party CLIs; consumer-OAuth proxying through CLIProxyAPI or OmniRoute’s OAuth/stealth modes remains prohibited. [ADR-0006](ADR-0006-L4-cross-session-and-federated-messaging.md)
4. **Cross-Harness Protocol Boundary (`codex 0.172.0`):** `codex mcp-server` is **absent in `0.172.0`** and banned in `L5` `mcp_config.json`. `codex app-server` JSON-RPC and **`codex@openai-codex` `v1.0.6`** are Codex-specific **`L2`/`L4` harness protocols**—not drop-in `L5` MCP servers—so never register either in `mcp_config.json`.
5. **L5 Watchlist (Deferred, Zero Adoption Today):** Track **MCP Skills Extension (`SEP-2640`)** (Python SDK support unreleased) and **`@modelcontextprotocol/ext-apps@2.1.0`** (npm default dist-tag stays `2.0.4`; `2.1.0` enables a WebMCP bridge by default; held pending maintainer review).
6. **Upstream Project Servers Keep Their Native Transports (measured `2026-12-05`).** The stateless rule above applies to servers this project builds or deploys. It does not reject a first-party server that negotiates an earlier protocol revision, uses `stdio`, or binds a local Streamable HTTP session. Asked for `2026-07-28`, all three of the following answered `initialize` with `2025-11-25`. Register none of them globally and add no wrapper around them.
   - **GitHub MCP Server `v2.3.0`:** `stdio`, or stateless Streamable HTTP. The HTTP server sets no `Mcp-Session-Id`. With `2026-07-28` per-request `_meta` it returns a cacheable `tools/list` without `initialize`. `tools/list` returns `46` tools by default and `27` with `--read-only`. That flag limits the available operations; `stdio` and HTTP name only the transport. A server's `tools/list` counts the tools it makes available, not the tools a client loads eagerly. Calls need a GitHub credential. [HTTP handler](https://github.com/github/github-mcp-server/blob/c6b62954c062b3ad779f4e208716e09cb4a723e0/pkg/http/handler.go#L258-L265)
   - **Chrome DevTools MCP `1.15.0`:** `stdio` only. Browser state lives in the server process. It exposes `33` tools by default and `3` with `--slim`. Usage statistics are on by default; pass `--usageStatistics=false`. [Executable](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/73a2583e5c78860e73e3ec23f30a75463643a307/src/bin/chrome-devtools-mcp-main.ts#L86-L89)
   - **Playwright MCP `0.0.86`:** `stdio`, or session-bound Streamable HTTP at `/mcp`. A request without the issued `Mcp-Session-Id` fails as not initialized. Its listener also serves legacy HTTP+SSE at `/sse`; never configure that endpoint. It exposes `25` tools by default. [Session handling](https://github.com/microsoft/playwright/blob/8124fc39233c4c349b9dbebd4abc4103738eae81/packages/playwright-core/src/tools/utils/mcp/http.ts#L119-L155)
   - **Browser session state is separate from MCP session state.** For neutral checks use each server's `--isolated` temporary profile. A signed-in profile, `--autoConnect` or the Playwright extension needs the owner's explicit consent for that profile or tab. Bind any local HTTP listener to `127.0.0.1`.
   - **Each catalog alone exceeds the eager cap.** Keep these tools lazy. `enabledTools`, `--read-only` and `--slim` narrow the eligible tools, but none of them fixes how many schemas a client loads eagerly. Verify the cap with three separate observations:
     1. **Server availability:** each server's `tools/list` count, as recorded above.
     2. **Startup exposure:** in each affected client, count the full MCP tool schemas exposed to the model at startup, in total across all participating servers. Count deferred tool names separately. At most `3` schemas may be exposed in the whole project. A tool that is looked up lazily and then called through `call_mcp_tool` is a deferred call. Configuration can narrow the eligible tools; only this client readback gives the actual total.
     3. **Cache diagnostics, per surface:** the CLI writes tool schemas to `~/.gemini/antigravity-cli/mcp/<serverName>/`; the App and Antigravity IDE write to `~/.gemini/antigravity/mcp/<serverName>/`. When a write fails, AGY eager-loads every enabled tool of that server. A successful write or a file count does not give the startup count. In an AGY CLI `1.5.24` session observed on `2026-12-05`, the model saw `17` eager schemas and `48` deferred names. All `17` eager schemas came from `codebase-memory-mcp-2`, although its cache held `17` schema files. `codebase-memory-mcp`, also with `17` cached files, exposed `17` deferred names. None of the three servers above was registered in that client. [AGY tool loading](https://antigravity.google/docs/mcp.md)
7. **Live AGY `1.5.25` Eager-Cap Topology, Plugin Flags & Candidate Tool/CLI Proxy Decisions (`2026-12-06`):**
   - **Verified Mac Registration Topology & Versioned Schema Observations (`Home 242/e7399`, `Home 242/e7425`, `CI 245/e7508`, `Home 242/e7532`):** The project-wide ceiling remains **at most `3` eager full MCP tool schemas summed across all participating servers** (enforced in Decision Drivers and Confirmation `#1` below). On `2026-12-06T05:52:19Z`, Mac AGY `1.5.25` (`mac-242-native-coverage-20261206.json`, SHA-256 `101e62a77ef6d330664fd04bc0dabe1b7b854ce5792d6efcbcf98407418ec433`) recorded **`2` MCP server registrations**, **`1` canonical `codebase-memory-mcp`**, and **`0` duplicate aliases**. Retained schema observations stay strictly scoped to their actual CLI version and request number (never extrapolated to current AGY `1.5.25` first requests): (a) two earlier AGY `1.5.24` startups reported `17` eager schemas and `48` deferred names without proving the current split; (b) on one `6th` request, the measured split was `0` full MCP schemas, `17` built-ins, and `39` name-only MCP tools; and (c) the current AGY `1.5.25` first request remains unmeasured (`79/e6226` and `CI 245/e7508`, `qualification-update.json` SHA-256 `5f6da42e6a2e53be887779720aa2fdc6ed68364041e5660ff8c2ba0435551da1`, `msg_d620b255be8b`: `first_request_builtin_schemas = null`, `first_request_full_mcp_schemas = null`, `first_request_name_only_mcp_tools = null`). WSL Hygiene separately observed `0` eager tools across `4` servers in its own session, which likewise does not supply a matched workflow arm's first-request payload.
   - **Live Plugin `enabled` Flags & Dated WSL Track 4A Parity (`Home 242/e7425`, `CI 245/e7490`, `CI 245/e7508`):** Across all `11` registered Mac plugins and within the `7` WSL-portable Track 4A plugins at `05:52:19 UTC`, **only `3` had `enabled=true`** (`agy-sota-practice` `3.4.0`, `context7` `1.0.1`, `parallel` `0.10.2`), while `4` of the `7` were `enabled=false` (`chrome-devtools-plugin` `1.10.1`, `general-research-rag` `1.0.0`, `google-antigravity-sdk` `0.0.9`, `google-developer-knowledge` `1.0.5`). Strict native validation across those `7` plugins passed `5/7`, while disabled `general-research-rag` (`4` findings) and disabled `google-developer-knowledge` (`1` finding) failed on tool-name-length findings. **Directory presence and signed manifest intended settings cannot substitute for the live `enabled` flag.** On WSL Track 4A, the `2026-12-06T05:41:51Z` pre-change Hygiene 370 readback (`70ad9a6f`) recorded `0/7` target plugins installed; the subsequent `2026-12-06T05:54:36Z` receipt (`WSL 589/e11971`, `e11997`, `WSL 587/e11993`, receipt prefix `02bc2a09`, supplement `5f6da42e`) confirmed `7/7` target plugins installed matching Mac versions and enabled/disabled states (`3` enabled, `4` disabled, `5` strict pass, `2` strict fail on disabled plugins). This proves configuration and strict-validation parity only (`paid_matched_pairs = 0`, `observed_cache_or_cost_savings = null`).
   - **`mksglu/context-mode@v2.2.7` Technical Assessment (`EXCLUDE — Zero Shared-Foundation Install`):** Pinned release commit `593777aeab0e5330e4ca127a29ab5fb0fd3e5347` (published `2026-12-04T05:48:12Z`, 34,873 stars) is licensed under **Elastic License 2.0 (ELv2)** — **non-OSI source-available** ([`LICENSE`](https://github.com/mksglu/context-mode/blob/593777aeab0e5330e4ca127a29ab5fb0fd3e5347/LICENSE)), failing `ADR-0001`. Static source inspection (`CI 245/e7490`) further verified two engineering facts: (a) [`src/core/tools/registry.ts#L32-L49`](https://github.com/mksglu/context-mode/blob/593777aeab0e5330e4ca127a29ab5fb0fd3e5347/src/core/tools/registry.ts#L32-L49) declares `9` tools and [`src/entries/server.ts#L425-L435`](https://github.com/mksglu/context-mode/blob/593777aeab0e5330e4ca127a29ab5fb0fd3e5347/src/entries/server.ts#L425-L435) sets an Anthropic `alwaysLoad` hint on `1` tool (`ctx_execute`) (actual client first-request exposure remains unmeasured); (b) [`src/core/tools/execute.ts#L194-L220`](https://github.com/mksglu/context-mode/blob/593777aeab0e5330e4ca127a29ab5fb0fd3e5347/src/core/tools/execute.ts#L194-L220), [`src/core/sandbox/env.ts#L15-L42`](https://github.com/mksglu/context-mode/blob/593777aeab0e5330e4ca127a29ab5fb0fd3e5347/src/core/sandbox/env.ts#L15-L42), and [`src/core/sandbox/spawn.ts#L45-L51`](https://github.com/mksglu/context-mode/blob/593777aeab0e5330e4ca127a29ab5fb0fd3e5347/src/core/sandbox/spawn.ts#L45-L51) initialize child environments from the server's process environment, remove named preload keys, and forward remaining string variables into ordinary tool children (a static source finding—host credential access or disclosure was never observed or tested). **Strictly zero installation in the shared foundation.**

| Candidate & Upstream Source | L5 Decision | Upstream Claims vs. Our Measured Benchmark | Redaction, Credential & Security Result |
| :--- | :--- | :--- | :--- |
| **Native AGY MCP `2026-07-28` (`<= 3` Eager Cap) + `codebase-memory-mcp 0.12.1` + `xerj v1.0.0-rc.105`** ([AGY MCP](https://antigravity.google/docs/mcp.md), [MCP `2026-07-28`](https://modelcontextprotocol.io/specification/2026-07-28)) | **Adopt (Reference Baseline)** | Mac `1.5.25` confirmed `2` registered servers, `1` canonical `codebase-memory-mcp`, `0` aliases (`242/e7425`), and `7/7` WSL Track 4A config parity (`245/e7508`, `02bc2a09`). First-request schema counts (`null`) and paired workflow token counts (`0` paid runs, `Mac 179/e7449`) remain **unmeasured**. | Zero secret config reads; `0` duplicate aliases; `3/7` portable plugins enabled (`5/7` strict pass; `2` disabled warnings). Pre-ingestion redaction control (`245/e7490`) retained `0/13` marker classes. |
| **`mksglu/context-mode@v2.2.7`** (`593777ae`, `Elastic-2.0` non-OSI, 34,873 stars, published `2026-12-04T05:48:12Z`) | **Reject / Exclude (Zero Shared-Foundation Install)** | Upstream claims `99%` fewer bytes in context via sandbox + SQLite FTS5. **Measured (`CI 245/e7490`):** `9` declared tools (`1` `alwaysLoad` hint on `ctx_execute`); `0` admitted paid provider runs (`uncached_input`, `output`, `cache_read`, `cache_creation`, `retries`, `verified_workflow_tasks`, `tokens_per_verified_task` all unmeasured / `null`). | **Fails OSI gate (`ELv2`)** and static source audit traced parent-env propagation into ordinary tool children (`execute.ts`/`env.ts`/`spawn.ts`; source finding only, never tested on host credentials). Zero host install. |
| **`rtk-ai/rtk@v1.3.0`** ([GitHub](https://github.com/rtk-ai/rtk/tree/b3693b49c56ce2bf8d6529600a8a586345a6f226), `Apache-2.0`, 88,912 stars; cooldown clears `2026-12-07T08:01:25Z`) | **Hold / Retired Global Shim (Delete-to-Add)** | Upstream claims `60–90%` token reduction on dev commands via Rust CLI proxy. **External version-specific studies (not our local measurement):** [JetBrains' primary SkillsBench study](https://blog.jetbrains.com/ai/2026/07/rtk-claude-code-token-savings/) (`Claude Code 2.1.201` / `Sonnet 5`, `80` clean low-effort pairs) measured median cost **`+7.6%`** (`p=0.004`), turns **`+13.8%`**, unchanged quality, and cost-neutral high effort; [RTK's narrower three-task rerun](https://www.rtk-ai.app/blog/rtk-on-skillsbench/) estimated `-2.6%` (`p=0.89`). **Our local measurement:** `0` paired A/B runs (`Mac 179/e7449`, `CI 245/e7490`); lossy CLI output rewriting risks hiding test/lint diagnostics required by `L8`/`L9` verifiers. | **Explicitly retired global shim** in `scripts/audit_ecosystem_hygiene.py` (`RETIRED_SHIM_NAMES` -> `RETIRED_GLOBAL_SHIM` fail). Not installed (`0` host mutations); CLI rewriting provides no secret/PII redaction contract. |
| **`oraios/serena`** ([GitHub](https://github.com/oraios/serena), `SolidLSP` `MIT` + Serena `GPL-3.0-or-later` verified in `LICENSE`, 31,994 stars) | **Hold / Do Not Adopt (Delete-to-Add)** | Upstream claims LSP semantic retrieval and editing MCP toolkit. **Measured:** `0` paired A/B runs; duplicates pinned `codebase-memory-mcp 0.12.1` + native AGY editing tools while expanding MCP tool-schema surface against the `<= 3` eager cap. | Not installed (`0` host mutations); LSP workspace indexing secret-exclusion and redaction behavior is unaudited. |
| **Overlapping Code-Search MCPs:** `MinishLab/semble` (`MIT`, 6,527 stars), `zilliztech/claude-context` (`MIT`, 12,755 stars), `tirth8205/code-review-graph` (`MIT`, 33,053 stars), `colbymchenry/codegraph` (`MIT`, 79,617 stars), `giancarloerra/SocratiCode` (`AGPL-3.0`, 3,392 stars) | **Hold / Do Not Adopt (Delete-to-Add)** | Upstreams claim up to `99%` token reduction vs. grep+read and persistent code graphs. **Measured:** `0` paired A/B runs; each server adds schema/lifecycle overhead against `<= 3` project-wide eager tools and duplicates pinned `L7` tools (see `ADR-0009`). | None installed (`0` host mutations); `claude-context` remote vector/embedding egress and other indexers' secret-file redaction filters are unaudited; `SocratiCode` adds `AGPL-3.0` obligations. |

### Consequences

- **Good:** Stateless Streamable HTTP servers scale horizontally with zero sticky sessions; cacheable deterministic `tools/list` results preserve upstream LLM prompt caches; W3C `traceparent` propagates end-to-end in `params._meta` (`L10`); long-running tool calls use the formal **MCP Tasks Extension** (`io.modelcontextprotocol/tasks`: `tasks/get`, `tasks/update`, `tasks/cancel`) and stateless **MRTR Elicitation** (`input_required` payloads).
- **Good:** Interactive visualizations render natively inside AGY App (`v2.34.0+`) via `@modelcontextprotocol/ext-apps` (`ui://` CSP-isolated iframes, 10 MiB HTML cap, 1 MiB persisted `CallToolResult`) without maintaining bespoke standalone web apps.
- **Bad:** Antigravity CLI ignores `_meta.ui.visibility` hiding and does not render interactive MCP App iframes, so MCP App tools must return clean text/JSON fallbacks for CLI callers; migrating legacy `2025-11-25` servers off `Sampling`/`Roots`/`Logging` and `DCR` (`2027-07-28` eligibility) and legacy HTTP+SSE (`SEP-2596` Final `2026-06-03` -> removal-eligible `2026-09-03`) requires disciplined migration to Streamable HTTP + CIMD.
- **Neutral:** Trivial local project CLI utilities remain faster and cleaner as `SKILL.md` `scripts/` (`L7`) rather than full MCP servers.

### Confirmation

Run the following executable fitness gates from the repository root:

```bash
# 1. Contract self-test for L5 non-secret MCP config invariants on a synthetic non-secret fixture
#    (never open live secret mcp_config.json; validates zero tokens, XOR(command, serverUrl|url) banning httpUrl/legacy SSE, and <=3 project-wide eager tools)
python3 -c '
import json, re
sample_fixture = json.dumps({
    "mcpServers": {
        "docs": {"serverUrl": "https://docs.example.invalid/mcp", "enabledTools": ["search"], "tools": {"search": {"eager": True}}},
        "local-ast": {"command": "codebase-memory-mcp", "args": [], "tools": {"search_graph": {"eager": False}}}
    }
})
assert not re.search(r"(Bearer\s+[A-Za-z0-9._-]{16,}|sk-[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{20,})", sample_fixture)
cfg = json.loads(sample_fixture)
eager_total = 0
for name, srv in (cfg.get("mcpServers") or {}).items():
    assert "httpUrl" not in srv, f"Deprecated httpUrl key in {name}"
    has_cmd = bool(srv.get("command"))
    has_surl, has_url = bool(srv.get("serverUrl")), bool(srv.get("url"))
    assert (has_cmd + has_surl + has_url) == 1, f"{name}: require exactly one of command, serverUrl, or url"
    remote = srv.get("serverUrl") or srv.get("url")
    if remote:
        assert not re.search(r"/sse\b", remote), f"Deprecated SSE endpoint in {name}"
    enabled = set(srv.get("enabledTools") or [])
    for tname, tcfg in (srv.get("tools") or {}).items():
        if enabled and tname not in enabled:
            continue
        if isinstance(tcfg, dict) and tcfg.get("eager") is True:
            eager_total += 1
assert eager_total <= 3, f"Project-wide eager MCP count ({eager_total}) exceeds anti-bloat cap of 3"
print("L5_MCP_CONFIG_CONTRACT_SELF_TEST_OK")
'

# 2. Enforce zero legacy Python HTTP+SSE MCP imports (McpSseServer, mcp.server.sse, mcp.client.sse) via CI ast-grep
#    (rules/ast-grep/no-deprecated-mcp-sse-or-autogen.yml; note ast-grep gates Python legacy SSE/AutoGen/SK imports only, not SEP-2577 RPC strings)
ast-grep scan && ast-grep scan --no-ignore hidden

# 3. Verify zero SEP-2577 deprecated RPC strings (Roots/Sampling/Logging) and the SEP-2567-removed Mcp-Session-Id header in tracked scripts, hooks & workflows (paths-only, fail-closed: only exit 1 = no matches passes; excludes untracked/secret configs)
rc=0; git grep -l -E "(sampling/createMessage|roots/list|notifications/message|Mcp-Session-Id)" -- .agents/scripts/ scripts/ workflows/ plugins/agy-sota-practice/scripts/ plugins/agy-sota-practice/workflows/ .github/workflows/ || rc=$?; [ "$rc" -eq 1 ] || exit 1

# 4. Verify manifest seal & L5 clean-install / deprecation ledger invariants
python3 scripts/verify_manifest.py --verify
```

## Pros and Cons of the Options

### Option 1: MCP `2026-07-28` Stateless Core + Extensions + Lazy Loading / Code Mode
- **Pros:** Industry-standard vertical connectivity (>1B cumulative TS/Python SDK downloads); stateless cloud load balancing; RFC 8707/9207 + CIMD OAuth hardening; CSP-isolated MCP Apps UI; massive prompt-token savings via lazy loading (`call_mcp_tool`) and Cloudflare Code Mode / Anthropic PTC; passes the 5-Question Zero-Self-Invention test cleanly.
- **Cons:** Requires dual text+UI tool responses when targeting both AGY App and AGY CLI; requires refactoring pre-2026 stateful servers.

### Option 2: Legacy Stateful MCP (`2025-11-25`) + `SEP-2577` Primitives + Eager Loading
- **Pros:** Short-term backward compatibility with 2025 tutorials.
- **Cons:** **Rejected** — directly violates `SEP-2577` (*"New implementations shouldn't adopt them"* ahead of the `2027-07-28` sunset window), fails behind stateless cloud gateways, breaks AGY SDK `v0.1.2+` (which removed `McpSseServer`), and inflates per-turn context windows with unused schemas.

### Option 3: Custom Per-Service REST Wrappers & Bespoke Sidecar Webapps
- **Pros:** Full control over custom wire formats and CSS.
- **Cons:** **Rejected (Fails Zero-Self-Invention Gate)** — forces N×M glue maintenance across AGY, Claude Code, Codex, and cloud agents, bypasses unified AGY `mcp(server/tool)` permission policies (`L8`) and OAuth account management, and duplicates CSP-sandboxed `MCP Apps` (`SEP-1865`).

## Clean Upstream Installation & Adapter Boundary

| Scope | Canonical Upstream | Registry / Channel | Exact Verified Version (`2026-11-28`) | Clean Pinned Install Command | Post-Install Smoke / Verify Command |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **MCP Python SDK** | Official MCP Python SDK (`mcp`) | PyPI | `2.3.0` (`2026-10-02`) | `uv add --group sdk "mcp==2.3.0"` | `uv run --group sdk python -c "import mcp, sys, importlib.metadata as m; v = m.version('mcp'); print(mcp.__name__, v); sys.exit(v != '2.3.0')"` |
| **MCP TypeScript SDK (v2 Split)** | Official MCP TypeScript SDK (`@modelcontextprotocol/server` + `@modelcontextprotocol/client`, Apache-2.0) | npm | `2.4.0` *(speaks MCP `2026-07-28`; satisfies `ext-apps@2.0.4` `^2.0.0` peerDeps)* | `npm install --save-exact @modelcontextprotocol/server@2.4.0 @modelcontextprotocol/client@2.4.0` | `node -e "console.log(require.resolve('@modelcontextprotocol/server'), require.resolve('@modelcontextprotocol/client'))"` |
| **MCP Apps (`SEP-1865`)** | Official MCP Apps Extension (`@modelcontextprotocol/ext-apps`) | npm | `2.0.4` *(npm default dist-tag; `2.1.0` enables WebMCP bridge by default, held pending review)* | `npm install --save-exact @modelcontextprotocol/ext-apps@2.0.4` | `node -e "console.log(require.resolve('@modelcontextprotocol/ext-apps'))"` |
| **AGY MCP Client, Plugins & Apps Host** | Antigravity MCP Client + Marketplace Core (`chrome-devtools-plugin`, `context7`, `egm`, `parallel`, `google-antigravity-sdk`, `google-developer-knowledge`; optional official `gdocs`, `scientific-literature`) | Bundled in AGY App / CLI / SDK | App `2.37.0` / CLI `1.5.22` / SDK `0.1.24` | Bundled; declare servers in `.agents/mcp_config.json` or Marketplace plugins with OAuth PKCE offline refresh / CIMD / ADC | `agy plugin validate --strict <plugin-dir>` |

**Thin-Adapter Boundary:** Custom code in `L5` is restricted to thin declarative `mcp_config.json` bindings (using `enabledTools` allowlists, lazy default with `<= 3` project-wide eager tools, and `${PLUGIN_ROOT}`/`${PLUGIN_DATA}` variables) and domain-specific MCP tool/resource handlers built directly on `mcp==2.3.0`, `@modelcontextprotocol/server@2.4.0` + `@modelcontextprotocol/client@2.4.0`, and `@modelcontextprotocol/ext-apps@2.0.4`. Zero custom JSON-RPC transports, zero hardcoded secrets, zero `SEP-2577` primitives.

## More Information

- MCP `2026-07-28` Specification & Release Notes: `https://modelcontextprotocol.io/specification/2026-07-28`, `https://blog.modelcontextprotocol.io/posts/2026-07-28/`
- MCP Apps Extension (`SEP-1865`): `https://modelcontextprotocol.io/extensions/apps/overview`
- Antigravity MCP & MCP Apps Docs: `https://antigravity.google/docs/mcp.md`, `https://antigravity.google/docs/mcp-apps.md`
- Anthropic Code Execution with MCP & Programmatic Tool Calling: `https://www.anthropic.com/research/code-execution-with-mcp`, `https://www.anthropic.com/research/advanced-tool-use`
- Cloudflare Code Mode for MCP: `https://blog.cloudflare.com/code-mode-mcp`
- `mksglu/context-mode@v2.2.7` (`593777ae`) Primary Source Audit (`ELv2` License, Tool Registry & Child Env): `https://github.com/mksglu/context-mode/blob/593777aeab0e5330e4ca127a29ab5fb0fd3e5347/LICENSE`, `https://github.com/mksglu/context-mode/blob/593777aeab0e5330e4ca127a29ab5fb0fd3e5347/src/core/tools/registry.ts#L32-L49`, `https://github.com/mksglu/context-mode/blob/593777aeab0e5330e4ca127a29ab5fb0fd3e5347/src/entries/server.ts#L425-L435`, `https://github.com/mksglu/context-mode/blob/593777aeab0e5330e4ca127a29ab5fb0fd3e5347/src/core/sandbox/env.ts#L15-L42`
- External Version-Specific RTK Studies (distinct from our `0` local paid pairs): [JetBrains SkillsBench RTK study (`Claude Code 2.1.201` / `Sonnet 5`)](https://blog.jetbrains.com/ai/2026/07/rtk-claude-code-token-savings/), [RTK three-task rerun](https://www.rtk-ai.app/blog/rtk-on-skillsbench/).
- Receipts (`2026-12-06`): `Home 242/e7425` (`mac-242-native-coverage-20261206.json`, SHA-256 `101e62a7...`), `CI 245/e7490` (`home242-measurement.md` `1d123612...`, `home242-redacted-evidence.zip` `70ad9a6f...`), `CI 245/e7508` (`qualification-update.json` `5f6da42e...`, WSL Track 4A `02bc2a09`), `79/e6226`, and `Home 242/e7532`.
- Repository Architecture & Registry: [Convergence Stack](../convergence-stack.md), [Clean Upstream Installation Registry](../clean-install-registry.md), [Manifest Guide](../manifest-guide.md)
