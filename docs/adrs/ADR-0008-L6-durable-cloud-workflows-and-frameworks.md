---
id: ADR-0008
layer: L6
status: accepted
date: 2026-12-02
decision-makers: SOTA Convergence Swarm (Verified 2026-12-06)
consulted: [sota-ecosystem, cross-session, changelogs, best-practices]
informed: [verifier, coordinator]
---

# ADR-0008: L6 — Durable Cloud Workflow Execution and Production Agent Frameworks

## Context and Problem Statement

Interactive developer harnesses (`L2`/`L3`) excel at laptop-local and short-to-medium coding loops, but production backend agent pipelines routinely run across hours or weeks, hit `429` rate limits, survive container restarts and rolling deploys, and suspend indefinitely waiting on human approvals or external A2A/webhook signals. Re-running non-idempotent side-effect tools or re-burning millions of prompt tokens after a pod eviction is operationally unacceptable. Meanwhile, legacy Microsoft multi-agent frameworks (`AutoGen`, now archived, and `Semantic Kernel`, in maintenance mode) were superseded in 2026 by typed, durable-execution-native stacks. How should Layer `L6` pair durable execution engines with typed application frameworks without overlapping `L3` (intra-session orchestration) or `L7` (semantic/temporal memory)?

## Decision Drivers

- **Crash-Proof Event-Sourced Replay:** Long-running agent loops must resume at the exact post-tool checkpoint after host crashes, OOM kills, or deployments with zero duplicate side-effect execution.
- **Zero-Compute Indefinite HITL Suspension:** Multi-day human approval gates and async external webhooks must not hold idle worker containers or open HTTP sockets.
- **Right-Sized Operational Footprint:** Standardize on **DBOS (`dbos==3.7.0`)** as the sole durable workflow engine (zero-cluster Postgres/SQLite durability) rather than pinning redundant engines (`temporalio`, `restate-sdk` pruned `2026-12-05`).
- **Typed Framework Convergence (Zero Legacy Debt & Zero Pin Sprawl):** Standardize on **`pydantic-ai==2.77.0` + `dbos==3.7.0`** plus conditional vendor-native SDKs (`openai-agents`, `claude-agent-sdk`) for banked-API lanes; prune zero-consumer framework pins (`google-adk`, `langgraph`, `agent-framework`, `strands-agents`, `mastra`) and ban archived `AutoGen` and maintenance-mode `Semantic Kernel` for greenfield work.
- **Strict Layer Disjointness (`L6` vs. `L7`):** `L6` owns execution checkpointing and activity replay; cross-session semantic/bi-temporal knowledge stays exclusively in `L7`.

## Considered Options

1. **Option 1 (Chosen): Single Durable Engine (`DBOS 3.7.0`) Hosting Typed `PydanticAI v2` (`2.77.0`) + Conditional Vendor SDKs (`openai-agents`, `claude-agent-sdk`)** — with AGY App `v2.35.1+` (`2.37.0`) auto-resume + SDK `LocalAgentConfig(save_dir, conversation_id)` reserved strictly for single-node local persistence.
2. **Option 2 (Rejected): Archived/Maintenance-Mode Legacy Frameworks (`AutoGen` / `Semantic Kernel`) or Bare In-Memory Async Loops with Cron/SQL Polling Retries.**
3. **Option 3 (Rejected): Custom In-House Distributed Workflow / State-Machine Queue Engine Built on Redis/Postgres.**

## Decision Outcome

Chosen option: **Option 1 — Single Durable Engine (`DBOS 3.7.0`) Hosting Typed `PydanticAI v2` + Conditional Vendor SDKs**, eliminating redundant durable-engine and unconsumed framework pin sprawl (`2026-12-05` Layer-A registry prune):

- **Sole Durable Workflow Engine:**
  - **`DBOS`** (`dbos==3.7.0`, installed in `pyproject.toml` `cloud` group) — zero-cluster Postgres/SQLite crashproof checkpointing paired natively with `pydantic-ai` (`DBOSDurability`). Give side-effecting function tools explicit durable steps or idempotency before relying on replay. (`temporalio` and `restate-sdk` pruned `2026-12-05`: three durable engines for zero production workflows adds redundancy without value.)
  - **Single-Node Local SDK Persistence (Non-Clustered):** AGY App `v2.35.1+` (`2.37.0`) restart auto-resume + `google-antigravity==0.1.24` `LocalAgentConfig(save_dir=..., conversation_id=...)` (strictly `>= 32` chars, `[A-Za-z0-9-]` only, no underscores).
- **Typed Framework Selection:**
  - **Primary Provider-Neutral Framework:** **PydanticAI v2** (`pydantic-ai==2.77.0`, installed in `pyproject.toml` `cloud` group), strictly typed and OTel-native.
  - **Conditional Vendor-Native SDKs (banked-API lanes only):** **OpenAI Agents SDK** (`openai-agents==0.26.1` / `@openai/agents@0.23.0`) and **Claude Agent SDK** (`claude-agent-sdk==0.2.189` / `@anthropic-ai/claude-agent-sdk@0.3.333`, bidirectional `ClaudeSDKClient` + in-process `@tool` MCP servers + 1h prompt-cache).
  - **Pruned Zero-Consumer Pins (`2026-12-05`):** `google-adk`, `langgraph` / `@langchain/langgraph`, `agent-framework` / `Microsoft.Agents.AI`, `strands-agents`, and `mastra` / `@mastra/core` were empirically verified to have zero consumers in `agy-sota-convergence`, `noesis`, and `mac-sota-ecosystem` and removed from active pins. `marimo 0.26.0` is deduplicated exclusively to `L9` (`ADR-0011`).
- **Max-Utilization Tier-5 Escalation Path (`2026-12-05`):** Graduate interactive/Orca research & engineering workflows cleanly to `PydanticAI` backed by **`DBOS 3.7.0`** (zero-daemon local/Mac SQLite/Postgres durability), leaving reactive notebooks exclusively in `L9` (`Marimo 0.26.0`) alongside `Inspect AI` / `Harbor` verification. Keep persistent off-laptop autonomous agents strictly on isolated remote/serverless sandboxes—never polluting the local workstation global stack.

**Runtime and provider boundaries (2026-12-03; updated 2026-12-05 for DBOS 3.7.0 sole-engine acceptance).** The 2.77.0 durability guide lists nine engines. The slim wheel includes the DBOS, Temporal and Prefect integrations; Restate supplies `RestateAgent` from `restate.ext.pydantic`, and the separately documented Render Workflows integration can retry an entire agent run and repeat completed work. As of `2026-12-05`, **`DBOS 3.7.0`** is the **sole accepted and pinned durable engine** in `L6`, while `Temporal`, `Restate`, `Prefect`, and `Render Workflows` are **historical/deferred alternatives** (unpinned). Use one durability engine per agent and check which operations it journals. [Pinned engine table](https://github.com/pydantic/pydantic-ai/blob/435f94ca8864c5d7dea257b130b10744a64bf3ab/docs/durable_execution/overview.md#L14-L28) · [One engine per agent](https://github.com/pydantic/pydantic-ai/blob/435f94ca8864c5d7dea257b130b10744a64bf3ab/docs/durable_execution/overview.md#L30-L31) · [Restate 1.5.5 public exports](https://github.com/restatedev/sdk-python/blob/26dc900317b7c7b9f6020eef874acc8952a084fc/python/restate/ext/pydantic/__init__.py) · [Render retry semantics](https://github.com/pydantic/pydantic-ai/blob/435f94ca8864c5d7dea257b130b10744a64bf3ab/docs/harness/render-workflows.md)

Use provider-specific extras only where the application requires them. Pydantic’s `TypeSafeModel` supports typed decisions, and `OllamaModel` targets a compatible local server. *(Historical/deferred note: Google ADK—pruned `2026-12-05`—exposes `AnthropicLlm` and `LiteLlm` through its extensions.)* Each backend requires a scoped API credential or an admitted loopback endpoint. Exclude the `openai-codex` and `openai-chatgpt` subscription providers from backend jobs. AGY owns interactive orchestration at L3, A2A messaging belongs to L4, and framework evaluation helpers provide development feedback. L9 owns promotion evidence. [Pydantic model selection](https://github.com/pydantic/pydantic-ai/blob/435f94ca8864c5d7dea257b130b10744a64bf3ab/pydantic_ai_slim/pydantic_ai/models/__init__.py) · [ADK model adapters (deferred)](https://github.com/google/adk-python/tree/4798b7fe4c2a41134b3d9cea1e3986a7d04211b6/src/google/adk/models)

Batch requests use the upstream `BatchModelRequests` capability. Applications exposing Pydantic agents over A2A use the separately distributed FastA2A adapter. Neither capability creates another durability engine. [Pinned batching API](https://github.com/pydantic/pydantic-ai/blob/435f94ca8864c5d7dea257b130b10744a64bf3ab/pydantic_ai_slim/pydantic_ai/capabilities/batch_model_requests.py) · [FastA2A distribution](https://pypi.org/pypi/fasta2a/2.1.1/json)

**Dependency and release review.** Resolve incompatible extras in separate consuming projects or independently locked environments. *(Historical/deferred note: pruned `google-adk 2.15.1` constrains `openai>=2.20,<3` only in extras `openai`/`extensions`/`all`/`test` and `daytona>=0.191,<1` only in `daytona`/`all`/`test`, whereas OpenAI-v3 consumers `pydantic-ai-slim[openai]==2.77.0` (`openai>=3.50.0,<4`) and `openai-agents==0.26.1` (`openai>=3.0.0,<4`) conflict when those `google-adk` OpenAI extras are requested; `google-adk` and `daytona` were pruned `2026-12-05`.)* Local import and DBOS crash/restart without duplicate effects remain acceptance work for the active `dbos==3.7.0` + `pydantic-ai==2.77.0` `cloud` group. Keep Python `openai-agents==0.26.1` pinned. Review 0.26.2 on December 8 for its fix preserving per-call approval decisions across a change of default during resume. [ADK wheel requirements (deferred)](https://pypi.org/pypi/google-adk/2.15.1/json) · [Slim wheel requirements](https://pypi.org/pypi/pydantic-ai-slim/2.77.0/json) · [OpenAI Agents Python release](https://github.com/openai/openai-agents-python/releases/tag/v0.26.2)

**Historical dependency groups, 2026-12-06 four-venv validation environments, registry reconciliation & L6 adoption decisions (2026-12-06).** In signed pre-prune baseline `51428f5a8a17a380392b97420977e21f1e32dd95` (tree `732cfa6e`, incorporating commit `0608655` on `2026-12-03`), `pyproject.toml` defined **5** `[dependency-groups]` (`sdk`, `cloud` containing `pydantic-ai`, `dbos`, and `a2a-sdk` together, `eval`, `local-ml` containing `litert-lm`, and `dev`; `19` pins). Following PR #62 (`4874c7a` -> signed `39ccd8b1`) and PR #63 (signed `dd89ca6f`, `pyproject.toml` blob `e7517bf8e77fc8f3e6af300f2200dad24c93e494`), `pyproject.toml` defines **4** `[dependency-groups]` (`sdk`, `cloud` containing `pydantic-ai` and `dbos`, `eval`, and `dev`; `16` exact Python pins, `dependencies = []`), keeping **`dbos==3.7.0`** and **`pydantic-ai==2.77.0`** active in `[dependency-groups].cloud` and preserving **`openai-agents==0.26.1`** (`l6_openai_agents`) and **`claude-agent-sdk==0.2.189`** (`l6_claude_agent_sdk`) in the 38-entry `clean_install_registry` and `UPSTREAM.md`, while **`langgraph==1.2.24`** and **`google-adk==2.15.1`** remain pruned historical/deferred holds. The four one-package disposable environments below are **2026-12-06 validation environments** (introduced by `WSL 587/e12097` and `Mac arm64` validation receipts, not a signed-source `51428f5a` definition). Exact `uv pip compile` and wheel-metadata checks on `2026-12-06` established the precise extra boundaries: `google-adk==2.15.1` constrains `openai>=2.20,<3` **only** in extras `openai`, `extensions`, `all`, and `test`, and `daytona>=0.191,<1` **only** in extras `daytona`, `all`, and `test`. Consequently, both OpenAI-v3 consumers conflict with `google-adk`'s OpenAI extras—`pydantic-ai==2.77.0` (`pydantic-ai-slim[openai]` requires `openai>=3.50.0,<4`) + `google-adk[openai]==2.15.1` (and `[extensions]`, `[all]`) exits `1`, and **`openai-agents==0.26.1`** (`openai>=3.0.0,<4`) + `google-adk[openai]==2.15.1` also exits `1`—whereas **bare** `pydantic-ai==2.77.0` + `google-adk==2.15.1` co-resolves (`102` pins, `openai==3.65.0`), `pydantic-ai==2.77.0` + `google-adk[daytona]==2.15.1` co-resolves (`131` pins, `openai==3.65.0`; no `daytona` conflict with `pydantic-ai`), and all four bare pins (`dbos==3.7.0` + `pydantic-ai==2.77.0` + `langgraph==1.2.24` + `google-adk==2.15.1`) co-resolve (`125` pins, `openai==3.65.0`). Separate-venv isolation is therefore **mandatory when requesting `google-adk`'s `openai`/`extensions`/`all`/`test` extras alongside OpenAI-v3 consumers (`pydantic-ai`, `openai-agents`)** and is used as disposable validation hygiene via the **`WSL 587/e11895` invariant** (`env -u UV_PROJECT_ENVIRONMENT` with an explicit absolute venv path outside any shared repository `.venv`).

| Validation Venv / L6 Pin & Upstream Source | Registry Parity (`dd89ca6f`: `manifest` / `pyproject` / `UPSTREAM`) | L6 Decision | Upstream Claims vs. Host-Attributed Measured Benchmarks (`2026-12-06`) | Redaction & Isolation Result |
| :--- | :--- | :--- | :--- | :--- |
| **Venv 1: `dbos==3.7.0`** ([PyPI](https://pypi.org/project/dbos/3.7.0/), `MIT`, `2026-11-24`; wheel `dbos-3.7.0-py3-none-any.whl` SHA-256 `8b49380a...`) | Active `l6_dbos` · `[dependency-groups].cloud` · `UPSTREAM.md` | **Adopt (Sole Durable Engine)** | Upstream claims Postgres/SQLite crash-proof workflow replay. **WSL `587/e12097` (`3c5f3690`, `06:11:20Z`):** `5/5` zero exits (`lock`/`create`/`sync`/`dependencies`/`import`), `11` distributions, hash-verified wheel (`lock` `6b427f84...`). **Mac `arm64` (`CPython 3.13.18`, `uv 0.13.10`, `env -u UV_PROJECT_ENVIRONMENT`):** `11` distributions, `import dbos` + `importlib.metadata.version('dbos') == '3.7.0'` **PASS**; disposable `cloud-pair` venv (`dbos==3.7.0` + `pydantic-ai==2.77.0`, `102` distributions) verified `from pydantic_ai.durable_exec.dbos import DBOSDurability` **PASS** *(noting `DBOSAgent` is `@deprecated` in pinned `pydantic-ai==2.77.0` `435f94ca` in favor of `DBOSDurability`)*. Production crash-restart LLM replay remains acceptance work (`0` paid runs). | Zero secrets accessed, zero service/model/broker sessions started; disposable Mac venv removed on exit (`0` repo `.venv` mutations). Production workflow journals must exclude raw credentials and redact tool payloads before storage. |
| **Venv 2: `pydantic-ai==2.77.0`** ([PyPI](https://pypi.org/project/pydantic-ai/2.77.0/), `MIT`, `2026-11-28`; `pydantic/pydantic-ai@435f94ca`; wheel `pydantic_ai-2.77.0-py3-none-any.whl` SHA-256 `b7b85a49...`) | Active `l6_pydantic_ai` · `[dependency-groups].cloud` · `UPSTREAM.md` | **Adopt (Primary L6 Framework)** | Upstream claims typed provider-neutral agents with `DBOSDurability` and native OTel GenAI tracing. **WSL `587/e12097` (`3c5f3690`):** `5/5` zero exits, `94` distributions, hash-verified wheel (`lock` `0e4bd050...`). **Mac `arm64`:** `94` distributions (`openai==3.65.0`, `mcp==2.3.0`), `importlib.metadata.version('pydantic-ai') == '2.77.0'` **PASS**; disposable `cloud-pair` venv (`102` distributions) verified `from pydantic_ai.durable_exec.dbos import DBOSDurability` **PASS** *(`DBOSAgent` is `@deprecated` in `2.77.0` `435f94ca`)*. End-to-end LLM latency/token benchmark remains unmeasured (`0` paid runs). | Zero secrets accessed, zero API calls, disposable Mac venv removed on exit. Runtime OTel payload capture must remain opt-in and redacted (`ADR-0012`). |
| **Venv 3: `langgraph==1.2.24`** ([PyPI](https://pypi.org/project/langgraph/1.2.24/), `MIT`, `2026-11-20`; historical npm `@langchain/langgraph@1.7.5`; wheel `langgraph-1.2.24-py3-none-any.whl` SHA-256 `312f9a75...`) | Pruned `2026-12-05` (formerly `l6_langgraph` in `51428f5a`; absent from `pyproject.toml`, `UPSTREAM.md`, active 38-entry registry) | **Hold (Historical / Deferred)** | Upstream claims cyclical state graphs and checkpointers. **WSL `587/e12097` (`3c5f3690`):** `5/5` zero exits, `38` distributions, `langgraph.graph` imported (`lock` `af07ef9e...`). **Mac `arm64`:** `38` distributions (`langchain-core==1.9.1`, `langgraph-checkpoint==4.3.2`, `langsmith==0.16.8`), `from langgraph.graph import StateGraph` + `importlib.metadata.version('langgraph') == '1.2.24'` (namespace package) **PASS**. Zero active workflow consumers or paired benchmarks justify re-pinning. | Zero secrets accessed, zero LangSmith egress, disposable Mac venv removed on exit. Any future isolated pilot MUST keep LangSmith tracing disabled (`LANGSMITH_TRACING=false`) and redact checkpoint state. |
| **Venv 4: `google-adk==2.15.1`** ([PyPI](https://pypi.org/project/google-adk/2.15.1/), `Apache-2.0`, `2026-11-25`; `google/adk-python@4798b7fe`, 22,565 stars; wheel `google_adk-2.15.1-py3-none-any.whl` SHA-256 `566ed7ed...`) | Pruned `2026-12-05` (formerly `l6_google_adk` in `51428f5a`; absent from `pyproject.toml`, `UPSTREAM.md`, active 38-entry registry) | **Hold (Historical / Deferred)** | Upstream claims polyglot GCP/Vertex agent workflows. **WSL `587/e12097` (`3c5f3690`):** `5/5` zero exits, `48` distributions, `google.adk` imported (`lock` `a022ed6b...`; `20/20` zero exits across all 4 isolated WSL prefixes). **Mac `arm64`:** `48` distributions, `import google.adk` + `importlib.metadata.version('google-adk') == '2.15.1'` **PASS**; wheel metadata confirmed `openai>=2.20,<3` ONLY in extras `openai`/`extensions`/`all`/`test` and `daytona>=0.191,<1` ONLY in `daytona`/`all`/`test`; bare `pydantic-ai==2.77.0` + `google-adk==2.15.1` (`102` pins), `pydantic-ai==2.77.0` + `google-adk[daytona]==2.15.1` (`131` pins), and all four bare pins (`125` pins, `openai==3.65.0`) co-resolve, while `google-adk[openai]`/`[extensions]`/`[all]` + `pydantic-ai==2.77.0` and `google-adk[openai]` + `openai-agents==0.26.1` exit `1`. Live provider/trace parity remains unmeasured (`0` paid runs). | Zero secrets accessed, zero Vertex/GCP egress, disposable Mac venv removed on exit. Separate venv isolation is mandatory when requesting `google-adk`'s `openai`/`extensions`/`all`/`test` extras alongside OpenAI-v3 consumers (`pydantic-ai`, `openai-agents`), with scoped credentials and pre-export trace redaction. |
| **Preserved Conditional Consumers: `openai-agents==0.26.1` & `claude-agent-sdk==0.2.189`** ([PyPI `openai-agents`](https://pypi.org/project/openai-agents/0.26.1/) `MIT`; [PyPI `claude-agent-sdk`](https://pypi.org/project/claude-agent-sdk/0.2.189/) `MIT` Python / npm Commercial ToS) | Preserved `l6_openai_agents` & `l6_claude_agent_sdk` in `manifest` & `UPSTREAM.md` (outside stdlib repo `pyproject.toml`) | **Adopt Conditional (Banked-API Lanes Only)** | Upstreams claim vendor-native handoffs, guardrails, hooks, and MCP embedding. **Mac `arm64`:** disposable venv resolved `39` distributions together (`openai==3.65.0`, `mcp==2.3.0`), `import agents, claude_agent_sdk` + exact `importlib.metadata.version` (`0.26.1` / `0.2.189`) **PASS**; `openai-agents==0.26.1` (`openai>=3.0.0,<4`) + `google-adk[openai]==2.15.1` exits `1`. End-to-end paired LLM benchmarks remain unmeasured (`0` paid runs). | Zero secrets accessed, zero API calls, disposable Mac venv removed on exit. Consumer OAuth tokens remain forbidden on backend SDK lanes (`ADR-0003`); payloads must redact secrets prior to logging. |

### Consequences

- **Good:** Durable engines can reuse completed, journaled results after a crash. Workflows can isolate model and tool I/O in explicit activities or steps. The selected frameworks avoid archived `AutoGen` and maintenance-mode `Semantic Kernel`.
- **Good:** Native first-party integration (**PydanticAI `DBOSDurability`** with accepted **`dbos==3.7.0`**) requires minimal glue code and emits OTel GenAI traces (`L10`); historical/deferred alternatives (`TemporalDurability`, `Temporal LangGraph Plugin`, `RestateAgent`) remain unpinned unless a future cluster/serverless trigger arises.
- **Bad:** Unjournaled calls and in-flight retries can repeat external side effects. DBOS leaves directly registered function tools in workflow code unless explicitly wrapped. *(Historical/deferred note: Render Workflows can rerun completed model requests and tools when the root task retries.)* Make external writes idempotent wherever a retry can repeat them. [DBOS function tools](https://github.com/pydantic/pydantic-ai/blob/435f94ca8864c5d7dea257b130b10744a64bf3ab/docs/durable_execution/dbos.md#L52-L57) · [Render root-task retries (deferred)](https://github.com/pydantic/pydantic-ai/blob/435f94ca8864c5d7dea257b130b10744a64bf3ab/docs/harness/render-workflows.md#L14-L16)
- **Bad:** Durable workflow replay (**DBOS `3.7.0`**, as well as historical/deferred alternatives Temporal/Restate) requires strict discipline—no unguarded `datetime.now()`, random UUIDs, or direct network I/O outside durable steps; Temporal clusters carry operational overhead unwarranted for our current footprint (which is why Temporal and Restate remain unpinned/deferred in favor of DBOS).
- **Neutral:** Framework choice inside `L6` remains cleanly swappable because tools (`L5`), inter-agent calls (`L4`), memory (`L7`), and telemetry (`L10`) sit behind open AAIF/CNCF protocol boundaries.

### Confirmation

Run the following executable fitness gates from the repository root:

```bash
# 1. Verify zero archived AutoGen, maintenance-mode Semantic Kernel, or unadopted community-fork ag2 dependencies in tracked pyproject.toml (paths-only, fail-closed: only exit 1 = no matches passes; note ag2ai/ag2 is an active fork, excluded only to avoid L6 sprawl)
rc=0; git grep -l -Ei "(pyautogen|autogen(-(agentchat|core|ext|studio)|studio)?|ag2|semantic[-_]kernel)" -- pyproject.toml || rc=$?; [ "$rc" -eq 1 ] || exit 1

# 2. Verify manifest schema's sdk_conversation_id_pattern enforces >=32-char alphanumeric+hyphen rule (rejecting underscores)
python3 -c '
import json, pathlib, re
schema = json.loads(pathlib.Path("manifest/compounding_manifest.v2.schema.json").read_text(encoding="utf-8"))
pat = schema["properties"]["cross_session_routing"]["properties"]["security_and_idempotency_invariants"]["properties"]["sdk_conversation_id_pattern"]["const"]
assert re.fullmatch(pat, "session-12345678901234567890123456789012"), "Valid ID rejected"
assert not re.fullmatch(pat, "session_12345678901234567890123456789012"), "Underscore ID must fail"
print("L6_SDK_CONVERSATION_ID_RULE_OK")
'

# 3. Verify manifest seal & L6 clean-install registry pins pass cleanly
python3 scripts/verify_manifest.py --verify

# 4. Manual, network-dependent disposable-venv validation gate across the four 2026-12-06 validation environments
#    (not wired into offline scripts/check.sh or CI; enforces WSL 587/e11895 env -u UV_PROJECT_ENVIRONMENT outside any
#    shared repo .venv, accumulates failures across all four environments, and exits nonzero if any environment fails)
(
  set -u
  TMP_L6="$(mktemp -d /tmp/l6-four-venv.XXXXXX)" || exit 1
  trap 'python3 -c "import shutil, sys; shutil.rmtree(sys.argv[1], ignore_errors=True)" "$TMP_L6"' EXIT
  rc=0
  for spec in "dbos==3.7.0:dbos:dbos" "pydantic-ai==2.77.0:pydantic-ai:pydantic_ai" "langgraph==1.2.24:langgraph:langgraph" "google-adk==2.15.1:google-adk:google.adk"; do
    IFS=":" read -r pkg dist mod <<< "$spec"
    vdir="$TMP_L6/$dist"
    if env -u UV_PROJECT_ENVIRONMENT uv venv --python 3.13 "$vdir" \
      && env -u UV_PROJECT_ENVIRONMENT uv pip install --python "$vdir/bin/python" "$pkg" \
      && env -u UV_PROJECT_ENVIRONMENT "$vdir/bin/python" -c 'import importlib, importlib.metadata as m, sys; importlib.import_module(sys.argv[1]); v = m.version(sys.argv[2]); assert v == sys.argv[3], v; print("OK", sys.argv[2], v)' "$mod" "$dist" "${pkg#*==}"; then
      :
    else
      echo "FAIL $dist ($pkg)" >&2
      rc=1
    fi
  done
  exit "$rc"
)
```

## Pros and Cons of the Options

### Option 1: Single Accepted Durable Engine (`DBOS 3.7.0`) + Typed `PydanticAI v2` & Conditional Vendor SDKs
- **Pros:** Proven zero-cluster SQLite/Postgres crash recovery and zero-compute HITL suspension via accepted **`DBOS 3.7.0`**, full type safety with **`PydanticAI v2` (`2.77.0`)**, zero vendor lock-in, and zero redundant engine sprawl (keeping `Restate`, `Temporal`, `LangGraph`, `Google ADK`, `MAF`, `Strands`, and `Mastra` as unpinned historical/deferred alternatives); passes the 5-Question Zero-Self-Invention test.
- **Cons:** Developers must respect deterministic workflow-code vs. side-effect durable-step boundaries.

### Option 2: Archived/Maintenance-Mode Legacy Frameworks (`AutoGen`/`Semantic Kernel`) or Bare Async Loops
- **Pros:** Low initial learning curve for throwaway prototypes.
- **Cons:** **Rejected** — `AutoGen` (archived) and `Semantic Kernel` (maintenance mode) are officially superseded (by `pydantic-ai` + `dbos` in our Python stack, and by deferred .NET alternative Microsoft Agent Framework 1.0 GA); bare async loops lose state on pod eviction, duplicate side effects on retry, and tie up compute during human approval pauses.

### Option 3: Custom In-House Postgres/Redis Job-Queue State Machine
- **Pros:** No external workflow SDK dependency.
- **Cons:** **Rejected (Fails Zero-Self-Invention Gate)** — inevitably recreates a buggy subset of `DBOS` (or historical/deferred alternatives `Restate`/`Temporal`), handling partial retries, poison pills, signal races, replay versioning, and dead-letter recovery with high ongoing maintenance drag.

## Clean Upstream Installation & Adapter Boundary

| Scope | Canonical Upstream | Registry / Channel | Exact Verified Version (`2026-12-05` unless noted) | Clean Pinned Install Command | Post-Install Smoke / Verify Command |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Sole Durable Engine** | DBOS Python (`dbos`) | PyPI | `3.7.0` (`2026-11-24`) | `uv add --group cloud "dbos==3.7.0"` | `uv run --group cloud python -c "import dbos, sys, importlib.metadata as m; v = m.version('dbos'); print(dbos.__name__, v); sys.exit(v != '3.7.0')"` |
| **Typed Python + Durable Execution** | PydanticAI v2 (`pydantic-ai`) | PyPI | `2.77.0` (`2026-11-28`) | `uv add --group cloud "pydantic-ai==2.77.0"` | `uv run --group cloud python -c "import pydantic_ai, sys, importlib.metadata as m; v = m.version('pydantic-ai'); print(pydantic_ai.__name__, v); sys.exit(v != '2.77.0')"` |
| **Conditional Lab SDKs (Banked-API Lanes)** | `openai-agents` / `claude-agent-sdk` | PyPI / npm | `0.26.1` / `0.2.189` (npm `0.23.0` / `0.3.333`) | `uv add "openai-agents==0.26.1"` / `uv add "claude-agent-sdk==0.2.189"` | `uv run python -c "import agents, sys, importlib.metadata as m; v = m.version('openai-agents'); print(v); sys.exit(v != '0.26.1')"` / `uv run python -c "import claude_agent_sdk; print('ok')"` |

**Thin-Adapter Boundary:** Application code defines only declarative typed schemas and thin durable step wrappers binding `pydantic-ai` to `DBOS 3.7.0` (or local AGY SDK `save_dir` + `conversation_id`). Never write custom replay logs, distributed lock managers, or retry state machines.

## More Information

- DBOS Crash-Proof AI Agents (Accepted Sole Durable Engine): `https://www.dbos.dev/blog/durable-execution-crashproof-ai-agents`
- PydanticAI v2 & Durable Execution Adapters (Active `L6` Pin): `https://pydantic.dev/articles/pydantic-ai-v2`, `https://pydantic.dev/docs/ai/capabilities/durable_execution/overview/`
- Antigravity SDK Session Persistence: `https://antigravity.google/docs/sdk/lifecycle.md`, `https://github.com/google-antigravity/antigravity-sdk-python/blob/main/examples/getting_started/persistence.py`
- Temporal AI & Temporal LangGraph Plugin (historical/deferred alternative): `https://docs.temporal.io/ai`, `https://temporal.io/blog/temporal-langgraph-plugin-durable-execution`
- Restate Durable Orchestration (historical/deferred alternative): `https://www.restate.dev/blog/durable-orchestration-for-ai-agents-with-restate-and-openai-sdk`
- LangGraph Persistence & Checkpointers (historical/deferred alternative): `https://docs.langchain.com/oss/python/langgraph/persistence`
- Microsoft Agent Framework 1.0 (historical/deferred .NET alternative superseding AutoGen/SK): `https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-at-build-2026-announce/`
- Google ADK & Mastra 1.0 (historical/deferred alternatives): `https://developers.googleblog.com/en/agent-development-kit-easy-to-build-multi-agent-applications/`, `https://mastra.ai/blog/announcing-mastra-1`
- Disposable Four-Venv Validation Receipt (`2026-12-06` validation environments, distinct from signed `pyproject.toml` dependency groups): `WSL 587/e12097` (`wsl587-e12097-four-venv-verification.json`, `3,623` B, SHA-256 `3c5f36904b5680c99097b6e8c073eb100a42b3e09c490b836cd2492dd9417cf2`, `20/20` zero exits across 4 isolated WSL prefixes) paired with separate `Mac arm64` disposable-venv validation (`env -u UV_PROJECT_ENVIRONMENT`, including `cloud-pair` `DBOSDurability` verification and positive + early-failure negative controls); machine-specific absolute paths remain strictly inside private receipts.
- Repository Architecture & Registry: [Convergence Stack](../convergence-stack.md), [Clean Upstream Installation Registry](../clean-install-registry.md), [Manifest Guide](../manifest-guide.md)
