---
id: ADR-0008
layer: L6
status: accepted
date: 2026-12-02
decision-makers: SOTA Convergence Swarm (Verified 2026-12-02)
consulted: [sota-ecosystem, cross-session, changelogs, best-practices]
informed: [verifier, coordinator]
---

# ADR-0008: L6 — Durable Cloud Workflow Execution and Production Agent Frameworks

## Context and Problem Statement

Interactive developer harnesses (`L2`/`L3`) excel at laptop-local and short-to-medium coding loops, but production backend agent pipelines routinely run across hours or weeks, hit `429` rate limits, survive container restarts and rolling deploys, and suspend indefinitely waiting on human approvals or external A2A/webhook signals. Re-running non-idempotent side-effect tools or re-burning millions of prompt tokens after a pod eviction is operationally unacceptable. Meanwhile, legacy Microsoft multi-agent frameworks (`AutoGen`, now archived, and `Semantic Kernel`, in maintenance mode) were superseded in 2026 by typed, durable-execution-native stacks. How should Layer `L6` pair durable execution engines with typed application frameworks without overlapping `L3` (intra-session orchestration) or `L7` (semantic/temporal memory)?

## Decision Drivers

- **Crash-Proof Event-Sourced Replay:** Long-running agent loops must resume at the exact post-tool checkpoint after host crashes, OOM kills, or deployments with zero duplicate side-effect execution.
- **Zero-Compute Indefinite HITL Suspension:** Multi-day human approval gates and async external webhooks must not hold idle worker containers or open HTTP sockets.
- **Right-Sized Operational Footprint:** Single-database teams need zero-cluster durability (`DBOS`), serverless edge/event teams need replicated-log scale-to-zero (`Restate`), and enterprise multi-service fleets need battle-tested replay orchestration (`Temporal`).
- **Typed Framework Convergence (Zero Legacy Debt):** Select strictly active, production-typed frameworks (**Google ADK**, **PydanticAI v2**, **LangGraph 1.0**, **Mastra 1.0**, **Microsoft Agent Framework 1.0 GA**, **OpenAI Agents SDK**, **Claude Agent SDK**, **AWS Strands Agents**) and ban archived `AutoGen` and maintenance-mode `Semantic Kernel` for greenfield work.
- **Strict Layer Disjointness (`L6` vs. `L7`):** `L6` owns execution checkpointing and activity replay; cross-session semantic/bi-temporal knowledge stays exclusively in `L7`.

## Considered Options

1. **Option 1 (Chosen): Layered Upstream Durability (`DBOS` / `Restate` / `Temporal`) Hosting Typed Production Frameworks (`Google ADK`, `PydanticAI v2`, `LangGraph 1.0`, `Mastra 1.0`, `MAF 1.0`)** — with AGY App `v2.35.1+` (`2.37.0`) auto-resume + SDK `LocalAgentConfig(save_dir, conversation_id)` reserved strictly for single-node local persistence.
2. **Option 2 (Rejected): Archived/Maintenance-Mode Legacy Frameworks (`AutoGen` / `Semantic Kernel`) or Bare In-Memory Async Loops with Cron/SQL Polling Retries.**
3. **Option 3 (Rejected): Custom In-House Distributed Workflow / State-Machine Queue Engine Built on Redis/Postgres.**

## Decision Outcome

Chosen option: **Option 1 — Layered Upstream Durability (`DBOS` / `Restate` / `Temporal`) Hosting Typed Production Frameworks**, selecting the durability engine by operational scale and the application framework by runtime ecosystem:

- **Durability Engine Selection (Disjoint by Scale):**
  - **Lightweight / Zero-Cluster (Postgres/SQLite already present):** **`DBOS`** (`dbos==3.7.0`) — journals the operations the integration wraps in Postgres or SQLite. Give side-effecting function tools explicit durable steps or idempotency before relying on replay. DBOS integrates with PydanticAI (`DBOSDurability`) and LangGraph.
  - **Serverless / Scale-to-Zero Event Services:** **`Restate`** (`restate-sdk==1.5.5`) — replicated execution log + embedded KV state for pausable, steerable agents (OpenAI Agents SDK, the Restate SDK’s `RestateAgent`).
  - **Enterprise Multi-Service / Multi-Week Workflows:** **`Temporal`** (`temporalio==1.37.0`) — gold-standard deterministic event-sourced replay wrapping LLM/tool calls as Activities with native Signals for indefinite HITL pauses (Temporal LangGraph Plugin, PydanticAI `TemporalDurability`, OpenAI Agents SDK).
  - **Single-Node Local SDK Persistence (Non-Clustered):** AGY App `v2.35.1+` (`2.37.0`) restart auto-resume + `google-antigravity==0.1.24` `LocalAgentConfig(save_dir=..., conversation_id=...)` (strictly `>= 32` chars, `[A-Za-z0-9-]` only, no underscores).
- **Typed Framework Selection (Disjoint by Stack):**
  - **Google Cloud / Polyglot / Native A2A+MCP:** **Google ADK** (`google-adk==2.15.1`).
  - **Python Strict Type Safety + Multi-Durability Adapters:** **PydanticAI v2** (`pydantic-ai==2.77.0`, nine documented durable engines).
  - **Explicit Cyclical State Graphs + Time-Travel Checkpoints:** **LangGraph 1.0** (`langgraph==1.2.24` / `@langchain/langgraph@1.7.5`).
  - **TypeScript Full-Stack (Next.js/Node):** **Mastra 1.0** (`mastra@1.40.2`, `@mastra/core@1.86.0`; core is Apache-2.0, while `@mastra/core` also exports `./auth/ee` and `./agent-builder/ee` under a source-available enterprise license—keep `./*/ee` opt-in/excluded under OSI-only deployments).
  - **Microsoft / .NET / Azure Enterprise:** **Microsoft Agent Framework 1.0 GA** (`agent-framework==1.26.0`, NuGet `Microsoft.Agents.AI 1.28.0`, officially superseding AutoGen + Semantic Kernel).
  - **First-Party Lab / AWS Cloud Native:** **OpenAI Agents SDK** (`openai-agents==0.26.1`), **Claude Agent SDK** (`claude-agent-sdk==0.2.189`, bidirectional `ClaudeSDKClient` + in-process `@tool` MCP servers + 1h prompt-cache), **AWS Strands Agents** (`strands-agents==1.68.0`).
- **Max-Utilization Tier-5 Escalation Path (`2026-11-28`):** Graduate interactive/Orca research & engineering workflows cleanly to `PydanticAI` / `Google ADK` backed by **`DBOS`** (zero-daemon local/Mac SQLite/Postgres durability), **`Restate`** (single-binary serverless durability), or **`Temporal`** (distributed enterprise replay), paired with reactive **`Marimo` (`0.26.0`)** notebooks for reproducible eval/analysis visualization and `L9` `Inspect AI` / `Harbor` verification. Keep persistent off-laptop autonomous agents (e.g., `NousResearch/hermes-agent`) strictly on isolated remote/serverless sandboxes (Modal/Daytona/VPS)—never polluting the local workstation global stack.

**Runtime and provider boundaries (2026-12-03).** The 2.77.0 durability guide lists nine engines. The slim wheel includes the DBOS, Temporal and Prefect integrations. Restate supplies `RestateAgent` from `restate.ext.pydantic`. The separately documented Render Workflows integration can retry an entire agent run and repeat completed work. Use one durability engine per agent and check which operations it journals. [Pinned engine table](https://github.com/pydantic/pydantic-ai/blob/435f94ca8864c5d7dea257b130b10744a64bf3ab/docs/durable_execution/overview.md#L14-L28) · [One engine per agent](https://github.com/pydantic/pydantic-ai/blob/435f94ca8864c5d7dea257b130b10744a64bf3ab/docs/durable_execution/overview.md#L30-L31) · [Restate 1.5.5 public exports](https://github.com/restatedev/sdk-python/blob/26dc900317b7c7b9f6020eef874acc8952a084fc/python/restate/ext/pydantic/__init__.py) · [Render retry semantics](https://github.com/pydantic/pydantic-ai/blob/435f94ca8864c5d7dea257b130b10744a64bf3ab/docs/harness/render-workflows.md)

Use provider-specific extras only where the application requires them. Pydantic’s `TypeSafeModel` supports typed decisions, and `OllamaModel` targets a compatible local server. Google ADK exposes `AnthropicLlm` and `LiteLlm` through its extensions. Each backend requires a scoped API credential or an admitted loopback endpoint. Exclude the `openai-codex` and `openai-chatgpt` subscription providers from backend jobs. AGY owns interactive orchestration at L3, A2A messaging belongs to L4, and framework evaluation helpers provide development feedback. L9 owns promotion evidence. [Pydantic model selection](https://github.com/pydantic/pydantic-ai/blob/435f94ca8864c5d7dea257b130b10744a64bf3ab/pydantic_ai_slim/pydantic_ai/models/__init__.py) · [ADK model adapters](https://github.com/google/adk-python/tree/4798b7fe4c2a41134b3d9cea1e3986a7d04211b6/src/google/adk/models)

Batch requests use the upstream `BatchModelRequests` capability. Applications exposing Pydantic agents over A2A use the separately distributed FastA2A adapter. Neither capability creates another durability engine. [Pinned batching API](https://github.com/pydantic/pydantic-ai/blob/435f94ca8864c5d7dea257b130b10744a64bf3ab/pydantic_ai_slim/pydantic_ai/capabilities/batch_model_requests.py) · [FastA2A distribution](https://pypi.org/pypi/fasta2a/2.1.1/json)

**Dependency and release review.** Resolve incompatible extras in separate consuming projects or independently locked environments. ADK 2.15.1 requests `openai<3` for its OpenAI and extensions extras and `daytona<1` for its Daytona extra. Pydantic AI Slim 2.77.0’s OpenAI extra requires `openai>=3.50.0,<4`, and L0 references Daytona 2.4.0. Local import, DBOS crash/restart without duplicate effects and ADK provider/trace parity remain acceptance work. Keep Python `openai-agents==0.26.1` pinned. Review 0.26.2 on December 8 for its fix preserving per-call approval decisions across a change of default during resume. [ADK wheel requirements](https://pypi.org/pypi/google-adk/2.15.1/json) · [Slim wheel requirements](https://pypi.org/pypi/pydantic-ai-slim/2.77.0/json) · [OpenAI Agents Python release](https://github.com/openai/openai-agents-python/releases/tag/v0.26.2)

### Consequences

- **Good:** Durable engines can reuse completed, journaled results after a crash. Workflows can isolate model and tool I/O in explicit activities or steps. The selected frameworks avoid archived `AutoGen` and maintenance-mode `Semantic Kernel`.
- **Good:** Native first-party integrations (Temporal LangGraph Plugin, PydanticAI `TemporalDurability`/`DBOSDurability` and Restate SDK `RestateAgent`) require minimal glue code and emit OTel GenAI traces (`L10`).
- **Bad:** Unjournaled calls and in-flight retries can repeat external side effects. DBOS leaves directly registered function tools in workflow code unless explicitly wrapped. Render can rerun completed model requests and tools when the root task retries. Make external writes idempotent wherever a retry can repeat them. [DBOS function tools](https://github.com/pydantic/pydantic-ai/blob/435f94ca8864c5d7dea257b130b10744a64bf3ab/docs/durable_execution/dbos.md#L52-L57) · [Render root-task retries](https://github.com/pydantic/pydantic-ai/blob/435f94ca8864c5d7dea257b130b10744a64bf3ab/docs/harness/render-workflows.md#L14-L16)
- **Bad:** Deterministic workflow replay (Temporal/Restate) requires strict discipline—no unguarded `datetime.now()`, random UUIDs, or direct network I/O outside durable Activities/steps; Temporal clusters carry operational overhead unwarranted for simple single-machine jobs (use DBOS or AGY SDK persistence there).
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
```

## Pros and Cons of the Options

### Option 1: Layered Upstream Durability (`DBOS`/`Restate`/`Temporal`) + Typed Production Frameworks
- **Pros:** Proven crash recovery, zero-compute HITL suspension, clean scaling ladder from SQLite (`DBOS`) to enterprise distributed clusters (`Temporal`), full type safety, zero vendor lock-in; passes the 5-Question Zero-Self-Invention test.
- **Cons:** Developers must respect deterministic workflow-code vs. side-effect Activity boundaries.

### Option 2: Archived/Maintenance-Mode Legacy Frameworks (`AutoGen`/`Semantic Kernel`) or Bare Async Loops
- **Pros:** Low initial learning curve for throwaway prototypes.
- **Cons:** **Rejected** — `AutoGen` (archived) and `Semantic Kernel` (maintenance mode) are officially superseded by Microsoft Agent Framework 1.0 GA; bare async loops lose state on pod eviction, duplicate side effects on retry, and tie up compute during human approval pauses.

### Option 3: Custom In-House Postgres/Redis Job-Queue State Machine
- **Pros:** No external workflow SDK dependency.
- **Cons:** **Rejected (Fails Zero-Self-Invention Gate)** — inevitably recreates a buggy subset of DBOS/Restate/Temporal (handling partial retries, poison pills, signal races, replay versioning, and dead-letter recovery) with high ongoing maintenance drag.

## Clean Upstream Installation & Adapter Boundary

| Scope | Canonical Upstream | Registry / Channel | Exact Verified Version (`2026-11-28` unless noted) | Clean Pinned Install Command | Post-Install Smoke / Verify Command |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Zero-Cluster Durability** | DBOS Python (`dbos`) | PyPI | `3.7.0` (`2026-11-24`) | `uv add --group cloud "dbos==3.7.0"` | `uv run --group cloud python -c "import dbos, sys, importlib.metadata as m; v = m.version('dbos'); print(dbos.__name__, v); sys.exit(v != '3.7.0')"` |
| **Enterprise Durability** | Temporal Python SDK (`temporalio`) | PyPI | `1.37.0` (`2026-11-24`) | `uv add "temporalio==1.37.0"` | `uv run python -c "import temporalio, sys, importlib.metadata as m; v = m.version('temporalio'); print(temporalio.__name__, v); sys.exit(v != '1.37.0')"` |
| **Serverless Durability** | Restate Python SDK (`restate-sdk`) | PyPI | `1.5.5` (`2026-11-24`) | `uv add "restate-sdk==1.5.5"` | `uv run python -c "import restate, sys, importlib.metadata as m; v = m.version('restate-sdk'); print(restate.__name__, v); sys.exit(v != '1.5.5')"` |
| **Google Cloud / Polyglot** | Google ADK (`google-adk`) | PyPI | `2.15.1` (`2026-11-25`) | `uv add "google-adk==2.15.1"` | `uv run adk --version` |
| **Typed Python + Durable Execution** | PydanticAI v2 (`pydantic-ai`) | PyPI | `2.77.0` (`2026-11-28`) | `uv add --group cloud "pydantic-ai==2.77.0"` | `uv run --group cloud python -c "import pydantic_ai, sys, importlib.metadata as m; v = m.version('pydantic-ai'); print(pydantic_ai.__name__, v); sys.exit(v != '2.77.0')"` |
| **Cyclical State Graph** | LangGraph 1.0 (`langgraph` / `@langchain/langgraph`) | PyPI / npm | Python `1.2.24` (`2026-11-20`) / npm `1.7.5` | `uv add "langgraph==1.2.24"` *(TS: `npm install --save-exact @langchain/langgraph@1.7.5`)* | `uv run python -c "import langgraph, sys, importlib.metadata as m; v = m.version('langgraph'); print(langgraph.__name__, v); sys.exit(v != '1.2.24')"` *(TS: `npm ls --depth=0 @langchain/langgraph@1.7.5 && node -e "import('@langchain/langgraph').then(() => console.log('ok'))"`)* |
| **Microsoft Enterprise** | Microsoft Agent Framework 1.0 (`agent-framework`) | PyPI | `1.26.0` (`2026-11-12`) | `uv add "agent-framework==1.26.0"` | `uv run python -c "import agent_framework, sys, importlib.metadata as m; v = m.version('agent-framework'); print(agent_framework.__name__, v); sys.exit(v != '1.26.0')"` |
| **TypeScript Full-Stack** | Mastra 1.0 (`mastra`, `@mastra/core`; note `./auth/ee` & `./agent-builder/ee` are source-available enterprise) | npm | `1.40.2` / `1.86.0` | `npm install --save-exact mastra@1.40.2 @mastra/core@1.86.0` | `npx mastra --version` |
| **Lab / AWS SDKs** | `openai-agents` / `claude-agent-sdk` / `strands-agents` | PyPI | `0.26.1` (`2026-11-30`) / `0.2.189` / `1.68.0` | `uv add "openai-agents==0.26.1" "claude-agent-sdk==0.2.189" "strands-agents==1.68.0"` *(install individually as needed; the verify command expects all three)* | `uv run python -c "import agents, claude_agent_sdk, strands, sys, importlib.metadata as m; v = (m.version('openai-agents'), m.version('claude-agent-sdk'), m.version('strands-agents')); print(*v); sys.exit(v != ('0.26.1', '0.2.189', '1.68.0'))"` |

**Thin-Adapter Boundary:** Application code defines only declarative typed schemas/graphs and thin Activity/Step wrappers binding chosen `L6` frameworks to `DBOS`/`Restate`/`Temporal` (or local AGY SDK `save_dir` + `conversation_id`). Never write custom replay logs, distributed lock managers, or retry state machines.

## More Information

- Temporal AI & Temporal LangGraph Plugin: `https://docs.temporal.io/ai`, `https://temporal.io/blog/temporal-langgraph-plugin-durable-execution`
- Restate Durable Orchestration: `https://www.restate.dev/blog/durable-orchestration-for-ai-agents-with-restate-and-openai-sdk`
- DBOS Crash-Proof AI Agents: `https://www.dbos.dev/blog/durable-execution-crashproof-ai-agents`
- LangGraph Persistence & Checkpointers: `https://docs.langchain.com/oss/python/langgraph/persistence`
- PydanticAI v2 & Durable Execution Adapters: `https://pydantic.dev/articles/pydantic-ai-v2`, `https://pydantic.dev/docs/ai/capabilities/durable_execution/overview/`
- Microsoft Agent Framework 1.0 (superseding AutoGen/SK): `https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-at-build-2026-announce/`
- Google ADK & Mastra 1.0: `https://developers.googleblog.com/en/agent-development-kit-easy-to-build-multi-agent-applications/`, `https://mastra.ai/blog/announcing-mastra-1`
- Antigravity SDK Session Persistence: `https://antigravity.google/docs/sdk/lifecycle.md`, `https://github.com/google-antigravity/antigravity-sdk-python/blob/main/examples/getting_started/persistence.py`
- Repository Architecture & Registry: [Convergence Stack](../convergence-stack.md), [Clean Upstream Installation Registry](../clean-install-registry.md), [Manifest Guide](../manifest-guide.md)
