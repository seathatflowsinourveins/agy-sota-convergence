---
trigger: glob
globs: "docs/adrs/**,manifest/**,.agents/**"
---

# ADR, Manifest & Harness Governance Gates

1. **Bounded 12-ADR MADR 4.0.0 Bijection:** Keep exactly 12 accepted ADRs under `docs/adrs/` (`ADR-0001` `META` + `ADR-0002`..`ADR-0012` mapped 1:1 to `L0`–`L10`). Amend in place (`date`, `evidence`, `consequence`, `revisit condition`; never `ADR-0013`) with all 7 YAML frontmatter keys and 9 ordered MADR 4.0 headings plus executable repo-relative `### Confirmation` commands.
2. **Mandatory Re-Seal & Anti-False-Green Verification:** After edits to `docs/adrs/**`, `manifest/**`, `UPSTREAM.md`, `upstream-map.toml`, `plugins/**`, `AGENTS.md`, or `.agents/**`, run `make sync-plugin` (if `.agents/` or `workflows/` changed), `make seal` (`18/18` x2), and `bash scripts/check.sh` (`0` skipped). Report fresh verbatim gate output before claiming completion; never treat partial or unverified runs as green.
3. **Upstream-First Autonomy & Delete-to-Add Ratchets:** Pass all 5 Zero-Self-Invention questions and resolve upstream-first autonomously (escalate only irreducible human gates: login/creds, real-capital LIVE orders, destructive restarts, OS UAC, physical consent). Keep `AGENTS.md <=45L / <=1,600c`, skills `<=1,024c`, rules `<=24,000B` (snake_case `trigger:`), replacing redundant prose via Delete-to-Add.
4. **Non-Bureaucratic Hygiene & Unthrottled SIM/PAPER:** Keep Layer-A domain-neutral (`ADR-0002`) with sandboxed SIM/PAPER lanes unthrottled. Enforce zero raw secrets, loopback (`127.0.0.1`), `MAC_BROKER_PORTS=0`, resolved absolute deny paths (no `~/`), fail-closed `PreToolUse` hooks (`exit 0` + `{"decision":"deny"}`), and zero `2026-11-30` retiring models, `SEP-2577`, or floating pins.
