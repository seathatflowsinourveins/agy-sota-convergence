# Dispatch and provider recovery

Run these checks before an account-scoped bot or runtime worker starts and again on an explicit provider failure. Use the workload owner's authorization for the exact execution host, provider, organization, data, model and billing scope. A handoff packet, account inventory, model catalog or callback cannot grant that authorization.

## Checkpoint first

Create or reuse the owning Orca Task (or the SDK workflow's durable job ID). Set the packet's `idempotency_key` to that ID in its isolated task worktree. Save the last verified artifact, outstanding effect, attempt/Dispatch ID and next action before sending. Write the sealed packet to a sibling temporary file and atomically replace the checkpoint. A receiving worker verifies the packet and queries the actual effect destination by the same key. Persist the destination receipt before reporting completion. If the effect has no idempotent write or authoritative lookup, an ambiguous outcome stays blocked. A hydration watermark only controls context injection.

## Native interactive accounts

On the **executing host**, resolve the installed Orca executable and the owner's runtime ID, launch lane and saved account IDs for this workload. Use `ORCA_CLI_COMMAND` when provided by Orca. The helper verifies the CLI version, reachable local runtime ID and app version. It supports the Mac host slot and a Windows-managed WSL distro's own slot. A WSL-native server publishing only a host slot stays held until its owner can verify an equivalent scope. In this example the shell variables are local, trusted inputs and `skill_dir` names the installed cross-session-handoff directory.

```sh
python3 "$skill_dir/scripts/dispatch_route.py" native --orca "$orca_cli" \
  --runtime-id "$runtime_id" --provider "$agent" --allowed "$saved_id"
```

Repeat `--allowed` for each eligible saved ID. For a Windows-managed launch add `--distro "$distro"`. For a retry relying on a change add `--failed "$failed_account_id"` from the prior launch evidence. A proven reset on the same account follows Orca's own continuation schedule. Exit 3 means hold the checkpoint. The filter reads `account list --agent … --json` for Claude or Codex and compares the selected slot with the saved account's runtime. Keep the opaque account identity on that host. Empty pools, missing scope, system sign-in, unsupported adapters and pending login stay held. Open the provider's native sign-in on that host if login is required. Never move sign-in data between hosts or into a gateway.

- **New launch.** A `selected` result is a snapshot. Orca 1.4.285's `worker-start` has no per-dispatch account argument or atomic select-and-launch. Proceed only inside an existing host admission boundary that guarantees eligible accounts through launch and subsequent native continuation. Without that guarantee, leave the Task held. Never implement selection with a list/select/launch/restore sequence or an advisory bot lock. It can race desktop and unrelated workers. The practice issues zero selection writes, including on failure, so another actor's selection is preserved.
- **Live native chat.** Let the active turn finish. A supported idle chat can relaunch on the selected account, subject to outstanding work, account attribution and runtime fences. A typed `usageLimitReached` stop can schedule a continuation when the owner host's auto-continue is enabled. A verified account change or reset can release the held chat. Keep the same Task and Dispatch while a continuation is owed. Observe its native event, recheck workload authority and effect receipts at the next turn, and publish only the missing effect. Orca also moves a bot item to Waiting when all its live workers are held. Silence, an arbitrary 429, an absent account reading or a different account in the list cannot prove that a running worker moved.
- **Terminal worker or settled failed start.** Read `orchestration worker-show --dispatch …`. Hold an active, cancelled or unverifiable attempt. Once Orca confirms the latest attempt failed, the cause changed and the effect can safely retry, follow the receipt's recovery action. Use `orchestration worker-start --task … --retry-of …` with the original agent, worktree, model/effort and explicit execution placement. A lost mutation response goes through `request-show --request …` and its prescribed `--retry-request` replay. Respect the native breaker. A duplicate completion retrieves the existing effect receipt and never launches a new Task.

The tagged release implements continuation and account-change handling. Automatic selection of the next eligible saved subscription account on exhaustion remains an open request. [Orca account CLI](https://github.com/stablyai/orca/blob/v1.4.285/src/cli/accounts/account-selection.ts) · [Running and idle account switches](https://github.com/stablyai/orca/blob/v1.4.285/src/main/native-chat/agent-session-wire/host/testing/structured-agent-session-account-switch.test.ts) · [Continuation and fenced recovery](https://github.com/stablyai/orca/blob/v1.4.285/src/main/native-chat/agent-session-wire/host/testing/structured-agent-session-usage-limit-queue-recovery.test.ts) · [Issue 20512](https://github.com/stablyai/orca/issues/20512)

## OpenAI-compatible SDK jobs

Use the executing host's admitted gateway client, authenticated loopback origin and workload-specific route policy. First verify the pinned gateway, readiness and **effective** upstream chains, including credential rotation, server defaults, routing rules and combo expansion. Every reachable upstream must be authorized for this job and use approved API-key credentials or an approved local model. An account saved for interactive login cannot supply a key. If the host cannot enforce that boundary across the request, keep the job held.

From the trusted host policy, pass permitted fully qualified models with repeated `--allowed`. Supply the ordered available routes with repeated `--candidate KIND MODEL`, including every credential kind reachable under that model ID. Only `api-key` and `local-model` qualify. Mixed pools are excluded. Pass earlier attempted routes with repeated `--tried` only after a known pre-effect failure. Supply the resulting JSON fields to the existing client on exit 0. Exit 3 sends nothing.

```sh
python3 "$skill_dir/scripts/dispatch_route.py" gateway --binding "$binding" \
  --allowed "$primary" --allowed "$alternate" \
  --candidate api-key "$primary" --candidate local-model "$alternate"
```

- A Mac binding verified against Bifrost `transports/v2.7.0` uses `bifrost` and the native `model` and ordered `fallbacks` request fields. The Mac manifest transition is under repair in PR 36. Keep the binding held until the Mac owner attests the installed listener and effective policy. [Mac change](https://github.com/seathatflowsinourveins/mac-sota-ecosystem/pull/36) · [Tagged Bifrost fallback contract](https://github.com/maximhq/bifrost/blob/transports/v2.7.0/docs/features/retries-and-fallbacks.mdx)
- A WSL-owned OmniRoute binding can use `omniroute-direct` only for a verified direct model with all implicit cross-provider and consumer-login fallback disabled. The helper emits a single `model` field. On a proven pre-effect transient failure, checkpoint the attempted route, then admit the next eligible direct model with the same job ID. An auto combo, unverified connection pool or host profile allowing OAuth fallback stays held. Let the WSL owner verify its exact installed pin and route. [OmniRoute routing policy at v3.8.54](https://github.com/cheaper-inference/OmniRoute/blob/v3.8.54/docs/OMNIROUTE_ROUTING_POLICY.md) · [WSL workload manifest](https://github.com/seathatflowsinourveins/noesis/blob/a6c8bd8f21fb90fcf7a42fa33ec00ed35fad3deb/LLM_HARNESS_MANIFEST.json)

## Verification

Run `python3 -m unittest discover -s tests -p test_dispatch_route.py -v` in the practice repository. The fixture feeds simulated account and gateway metadata through the skill command, hydrates a sealed checkpoint and issues two create-only Git callbacks for one unique Task. The ref is the entire effect. A real provider switch requires separate host evidence.

After the Mac desktop has switched or recovered, compare the scoped CLI selection with the intended new launch's native account attribution and the held session's continuation/receipt. Record only scope, decisions and counts. The WSL owner repeats this in the intended distro and verifies any admitted API-only binding. Preserve active work and host selection during both checks.
