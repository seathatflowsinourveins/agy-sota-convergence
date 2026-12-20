# Agent frameworks, protocols and evaluation evidence

**Decision guide, 20 December 2026.** Start with the job and the accepted
[decision](adrs/CATALOG.md). Use the repository's `pyproject.toml` for Python
dependency groups and the [installation registry](clean-install-registry.md)
for recorded versions. Check the installed artifact separately. This guide
summarizes decisions and the evidence needed to revisit them.

## Choose the smallest environment that runs the job

The foundation has no required project dependencies. Optional groups have
different purposes. The [uv conflict declaration](https://docs.astral.sh/uv/concepts/projects/config/#conflicting-dependencies)
keeps `sdk` and `cloud` in separate environments because their telemetry
requirements differ. A passing development install establishes neither group.

| Job | Local choice | Evidence to collect |
|---|---|---|
| Interactive coding | Use an approved native client with its own login. Follow [ADR-0003](adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md) and the [current model roster](https://antigravity.google/docs/models.md). | Identify the client, actual model, effort, permissions and worktree. A vendor login confers no API allowance. |
| Work within one session | Use the [native orchestration contract](adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md). | Identify who owns each path. A second agent using the author's model family cannot supply independent review. |
| Work across hosts | Use the [supervised Orca contract](adrs/ADR-0006-L4-cross-session-and-federated-messaging.md). | Check the admitted build on each host, request, completion and resulting commit. A [release tag](https://github.com/stablyai/orca/releases/tag/v1.4.315) alone cannot qualify a host. |
| AGY SDK and telemetry | The `sdk` group pins `google-antigravity`, MCP and OpenTelemetry. | Check the resolved group, exported attributes and redaction. Leave prompt and tool payload capture off by default. |
| Typed durable workflow | The `cloud` group pairs PydanticAI `2.81.0` with DBOS `3.7.0` under [ADR-0008](adrs/ADR-0008-L6-durable-cloud-workflows-and-frameworks.md). | Test an interrupted workflow in isolation. Verify replay, the stored result and side effects before accepting recovery. |
| Evaluation and learning | The `eval` group pins Inspect AI `0.3.297`, DSPy `3.5.0` and SkillEvaluator `1.4.0`. Promptfoo runs separately. | Record the cases, provider, scorer and skips. Keep template tests, mock runs, live calls and independent review results separate. |

The PydanticAI admission history records eligibility for `2.80.0` at
`2026-12-16T01:14:46Z` and `2.81.0` at `2026-12-18T20:51Z`. The latter was
selected. Eligibility is a local supply-chain decision. For execution, follow
[PydanticAI's DBOS integration](https://ai.pydantic.dev/durable_execution/dbos/)
and the [DBOS workflow and recovery model](https://docs.dbos.dev/python/tutorials/workflow-tutorial).
Scope side effects to steps that tolerate retry.

### Where another framework would overlap

- PydanticAI owns typed orchestration and DBOS alone owns recovery.
  [ADR-0008](adrs/ADR-0008-L6-durable-cloud-workflows-and-frameworks.md)
  defers Temporal and the Restate integration. It rejects the
  [Restate 1.8.2 server](https://github.com/restatedev/restate/blob/v1.8.2/LICENSE)
  (BUSL-1.1) and [Inngest 1.58.0 server](https://github.com/inngest/inngest/blob/v1.58.0/LICENSE.md)
  (SSPL-1.0).
- Under the same decision, [OpenAI Agents SDK 0.26.2](https://pypi.org/project/openai-agents/0.26.2/)
  is conditional on a typed handoff using the banked API lane. The
  [Claude Python SDK 0.2.189](https://pypi.org/project/claude-agent-sdk/0.2.189/)
  supplies source evidence only. Its bundled runtime remains on hold.
  The [commercial npm release 0.3.333](https://registry.npmjs.org/@anthropic-ai%2fclaude-agent-sdk/0.3.333)
  is excluded.
- Google ADK, LangGraph, Microsoft Agent Framework, Strands, Mastra, CrewAI
  and LlamaIndex Workflows have no selected role in this installation.
  Historical comparisons confer no installation or routing authority.
- Follow [ADR-0002](adrs/ADR-0002-L0-execution-isolation-and-sandboxes.md)
  for host isolation. Verify the effective filesystem, network and approval
  policy on the executing host. Keep cloud sandboxes and downstream domain
  packages outside the base install.

## Select the interface by boundary

| Boundary | Upstream contract | Local choice |
|---|---|---|
| Client to tools | [MCP tool discovery and calls](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) | Preserve deterministic ordering and respect authorization scope. Discover additional tools lazily under [ADR-0007](adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md). |
| Editor to coding agent | [AGY ACP](https://antigravity.google/docs/cli/acp.md) | Use `agy acp` for an approved editor. Validate the permissions its client actually conveys. |
| Agent to external agent | [A2A specification](https://a2a-protocol.org/latest/specification/) | Keep the SDK deferred while native orchestration and supervised handoff meet the requirement. |
| Repository instructions and skills | [AGY discovery](https://antigravity.google/docs/customization-discovery.md) and the [Agent Skills specification](https://agentskills.io/specification) | Keep one reviewed source for each skill. Check which file each client resolves and whether a nested rule takes precedence. |
| Telemetry | [OpenTelemetry GenAI conventions](https://github.com/open-telemetry/semantic-conventions-genai) | Record provider and model separately using the pinned version's schema. Confirm `gen_ai.provider.name` in a sanitized trace before claiming interoperability. |

The repository limits `AGENTS.md` to 45 lines and 1,600 characters, skill
descriptions to 1,024 characters and eager MCP tools to three. These are
local limits. Preserve the underlying access controls when reducing context.

## Measure cache behavior and effort

1. Hold the model, test cases, tools, permissions and scoring rule constant.
   Keep common instructions and tool descriptions stable. Append changing
   task inputs after reusable context.
2. For [Gemini](https://ai.google.dev/gemini-api/docs/caching), check the
   model's current eligibility and returned cached-token count. For
   [Claude](https://platform.claude.com/docs/en/build-with-claude/prompt-caching),
   measure cache creation and reads separately. Missing usage stays unknown.
3. Compare cold and warm trials. Record success, latency, input and output
   tokens, cache use and actual cost. Change one supported
   [effort setting](https://antigravity.google/docs/cli/commands/effort.md)
   at a time. Only compare runs with the same task and access scope.
4. For a large tool catalog, compare lazy discovery against an authorized
   alternative on the same cases. [Cloudflare's Code Mode evaluation](https://blog.cloudflare.com/code-mode-mcp/)
   measures its own API. It supplies no universal endpoint cutoff or guaranteed
   token reduction. Check isolation and auditability before granting code execution.

## What constitutes independent evidence?

| Check | What it can establish | What still needs evidence |
|---|---|---|
| [Promptfoo](https://www.promptfoo.dev/docs/configuration/guide/) | A configured assertion passed on a specified response. | A fixture cannot establish live model performance, account routing or entitlement. |
| [Inspect AI](https://inspect.aisi.org.uk/tasks.html) | A named task ran with a dataset, solver and scorer. | Reusing the same cases and provider across runners leaves shared failure modes. Check the sample log for errors and skipped cases. |
| [DSPy GEPA](https://dspy.ai/api/optimizers/GEPA/overview/) | A candidate was proposed or optimized against the training cases. | Measure it on a separate holdout with a frozen scorer. A reflection trace alone establishes no improvement. |
| Independent review | A different model family examined the exact commit in read-only mode. | Check the review disposition, outstanding findings and required CI on that commit. A changed head invalidates earlier approval. |

[SkillsBench v4](https://arxiv.org/abs/2602.12670v4) measured average pass rates
of 33.9% without skills and 50.5% with curated skills across 87 tasks and 18
model–harness configurations. [The context-file study](https://arxiv.org/abs/2602.11988v3)
found higher costs and limited benefits in its settings. Neither study
establishes a local skill's effect. Test the same tasks with and without the
candidate under [ADR-0011](adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md).

[OpenAI explained why it stopped using SWE-bench Verified](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/).
That decision concerns its evaluations. Record the benchmark version, task
selection and contamination controls for any local comparison.
