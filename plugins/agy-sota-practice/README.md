# SOTA Convergence Practice (`agy-sota-practice`)

A **zero-wrapper, zero-daemon, zero-idle-token** native Google Antigravity (`AGY 2.0`) practice plugin pack extracted directly from [`seathatflowsinourveins/agy-sota-convergence`](https://github.com/seathatflowsinourveins/agy-sota-convergence).

## What Is Bundled

- **2 Progressive-Disclosure Rules (`rules/`):** `sota-harness-guardrails.md` (`trigger: model_decision`) and `governance-files-guard.md` (`trigger: glob`). Intentionally ships **no** `rules/AGENTS.md` (`0` idle tokens on unrelated turns).
- **4 Orthogonal Grade-A Skills (`skills/`):**
  - `/sota-practice-audit` — Cross-repo SOTA harness, context-budget, hook, and supply-chain compliance audit.
  - `/adr-madr4-review` — Bounded `1..12` MADR 4.0.0 ADR authoring and 5-Question Zero-Self-Invention Gate.
  - `/cross-session-handoff` — Typed SHA-256 `handoff_packet.json` creation and 9-route continuity selection.
  - `/sota-research-convergence` — Domain-neutral `>= 3` verified OSI upstream falsification gate (Fix F1), zero-shim discipline, and evidence-graded research convergence.
- **2 Least-Privilege Verification Subagents (`agents/`):** `sota-auditor` (sandboxed verifier: `commandExecutionPolicy: sandbox`, `inheritMcp: false`, no file-edit tools) and `adr-steward` (strictly read-only: `commandExecutionPolicy: off`, `inheritMcp: false`).
- **Opt-In Fail-Closed & Continuity Hooks (`hooks.json` + `scripts/`):** Ships with `"enabled": false` on both hook groups so installing the plugin never collides with an existing host security policy.
- **Audit workflow and templates** (`workflows/`, `templates/`). CI checks source/package byte parity and Python 3.8 syntax. On December 3, 2026, native `run_workflow` on Apple Silicon `agy 1.5.22` acknowledged the entry in a temporary workspace plugin without emitting a phase, gate result, audit summary or child exit code. Gate counts remain unmeasured. For the audit result, run `bash scripts/check.sh` from the source repository root. [ACP measurement](https://github.com/seathatflowsinourveins/agy-sota-convergence/blob/main/docs/adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md#consequences)

## Install & Validate

```bash
# Validate strictly with AGY CLI (expects exit 0 and findings: [])
agy plugin validate --strict --json plugins/agy-sota-practice

# Install this repository’s plugin from its main branch into an AGY 2.0 workstation
agy plugin install https://github.com/seathatflowsinourveins/agy-sota-convergence/tree/main/plugins/agy-sota-practice
```
