---
id: ADR-0007
layer: L5
status: accepted
date: 2026-12-03
decision-makers: SOTA Convergence Swarm (Orca pin verified 2026-12-03)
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
3. **API-key and MCP gateway admission.** On Mac, `maximhq/bifrost` `transports/v2.7.0` is **Hold**, staged disabled with zero admitted gateway inference. Launch requires an upstream release-supported control that disables the consumer-login relay (Codex passthrough and WebSocket), or enforces provider denial before connecting while preserving local inference. The Mac launcher refuses admission and startup at this pin. A healthy listener proves only reachability. On a separately admitted non-Mac host, Bifrost can provide API-key failover, semantic caching, OTel or an MCP gateway for approved API-key and local-model workloads. Consumer OAuth stays in first-party CLIs. Consumer-OAuth proxying through CLIProxyAPI or OmniRoute’s OAuth/stealth modes remains prohibited. [Mac routing policy](https://github.com/seathatflowsinourveins/mac-sota-ecosystem/blob/c2c5ec699a0554dc71e9a0e1f38767ee1c70e559/docs/adr/ADR-0004.md#L33-L35) · [Mac staging and cutover](https://github.com/seathatflowsinourveins/mac-sota-ecosystem/blob/c2c5ec699a0554dc71e9a0e1f38767ee1c70e559/docs/adr/ADR-0008.md#L32) · [Mac admission and startup checks](https://github.com/seathatflowsinourveins/mac-sota-ecosystem/blob/c2c5ec699a0554dc71e9a0e1f38767ee1c70e559/scripts/launch_bifrost.py#L110-L127)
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
| **API-Key & MCP Gateway (Optional)** | Bifrost (`maximhq/bifrost`, Apache-2.0 Go) | GitHub Releases / npm (`@maximhq/bifrost`) | `transports/v2.7.0` (`2026-11-27`) / published `@maximhq/bifrost@1.6.3` (`2026-05-20`) | **Mac Hold.** Staged disabled. Other hosts follow their own admission and installation procedure. | Zero admitted gateway inference on Mac. Listener health establishes reachability only. [Mac admission and startup checks](https://github.com/seathatflowsinourveins/mac-sota-ecosystem/blob/c2c5ec699a0554dc71e9a0e1f38767ee1c70e559/scripts/launch_bifrost.py#L110-L127) |
| **AGY MCP Client, Plugins & Apps Host** | Antigravity MCP Client + Marketplace Core (`chrome-devtools-plugin`, `context7`, `egm`, `parallel`, `google-antigravity-sdk`, `google-developer-knowledge`; optional official `gdocs`, `scientific-literature`) | Bundled in AGY App / CLI / SDK | App `2.37.0` / CLI `1.5.22` / SDK `0.1.24` | Bundled; declare servers in `.agents/mcp_config.json` or Marketplace plugins with OAuth PKCE offline refresh / CIMD / ADC | `agy plugin validate --strict <plugin-dir>` |

**Thin-Adapter Boundary:** Custom code in `L5` is restricted to thin declarative `mcp_config.json` bindings (using `enabledTools` allowlists, lazy default with `<= 3` project-wide eager tools, and `${PLUGIN_ROOT}`/`${PLUGIN_DATA}` variables) and domain-specific MCP tool/resource handlers built directly on `mcp==2.3.0`, `@modelcontextprotocol/server@2.4.0` + `@modelcontextprotocol/client@2.4.0`, and `@modelcontextprotocol/ext-apps@2.0.4`. Zero custom JSON-RPC transports, zero hardcoded secrets, zero `SEP-2577` primitives.

## More Information

- MCP `2026-07-28` Specification & Release Notes: `https://modelcontextprotocol.io/specification/2026-07-28`, `https://blog.modelcontextprotocol.io/posts/2026-07-28/`
- MCP Apps Extension (`SEP-1865`): `https://modelcontextprotocol.io/extensions/apps/overview`
- Antigravity MCP & MCP Apps Docs: `https://antigravity.google/docs/mcp.md`, `https://antigravity.google/docs/mcp-apps.md`
- Anthropic Code Execution with MCP & Programmatic Tool Calling: `https://www.anthropic.com/research/code-execution-with-mcp`, `https://www.anthropic.com/research/advanced-tool-use`
- Cloudflare Code Mode for MCP: `https://blog.cloudflare.com/code-mode-mcp`
- Repository Architecture & Registry: [Convergence Stack](../convergence-stack.md), [Clean Upstream Installation Registry](../clean-install-registry.md), [Manifest Guide](../manifest-guide.md)
