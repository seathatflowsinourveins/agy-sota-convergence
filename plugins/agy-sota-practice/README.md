# SOTA Convergence Practice (`agy-sota-practice`)

A **zero-wrapper, zero-daemon, zero-idle-token** native Google Antigravity (`AGY 2.0`) practice plugin pack extracted directly from [`seathatflowsinourveins/agy-sota-convergence`](https://github.com/seathatflowsinourveins/agy-sota-convergence).

## What Is Bundled

- **2 Progressive-Disclosure Rules (`rules/`):** `sota-harness-guardrails.md` (`trigger: model_decision`) and `governance-files-guard.md` (`trigger: glob`). Intentionally ships **no** `rules/AGENTS.md` (`0` idle tokens on unrelated turns).
- **3 Orthogonal Grade-A Skills (`skills/`):**
  - `/sota-practice-audit` — Cross-repo SOTA harness, context-budget, hook, and supply-chain compliance audit.
  - `/adr-madr4-review` — Bounded `1..12` MADR 4.0.0 ADR authoring and 5-Question Zero-Self-Invention Gate.
  - `/cross-session-handoff` — Typed SHA-256 `handoff_packet.json` creation and 9-route continuity selection.
- **2 Least-Privilege Verification Subagents (`agents/`):** `sota-auditor` (sandboxed verifier: `commandExecutionPolicy: sandbox`, `inheritMcp: false`, no file-edit tools) and `adr-steward` (strictly read-only: `commandExecutionPolicy: off`, `inheritMcp: false`).
- **Opt-In Fail-Closed & Continuity Hooks (`hooks.json` + `scripts/`):** Ships with `"enabled": false` on both hook groups so installing the plugin never collides with an existing host security policy.
- **Audit workflow and templates** (`workflows/`, `templates/`). CI verifies the packaged files match their repository sources byte for byte. The Python workflow entry point passes a Python 3.8 syntax check. The live ACP probes on `agy 1.5.20` did not enter the main guard or supply `call_tool`. Live `/run-workflow` execution on the pinned `agy 1.5.22` still awaits a re-probe. Run `bash scripts/check.sh` from the source repository root for the audit. [ADR-0005, decision D8](https://github.com/seathatflowsinourveins/agy-sota-convergence/blob/main/docs/adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md#consequences)

## Install & Validate

```bash
# Validate strictly with AGY CLI (expects exit 0 and findings: [])
agy plugin validate --strict --json plugins/agy-sota-practice

# Install this repository’s plugin from its main branch into an AGY 2.0 workstation
agy plugin install https://github.com/seathatflowsinourveins/agy-sota-convergence/tree/main/plugins/agy-sota-practice
```
