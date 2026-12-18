---
name: sota-research-convergence
description: Use before proposing or building any new library, framework, runner, evaluator, or workflow to survey at least three verified OSI upstream candidates, record falsification in a bounded ADR, and enforce upstream-only convergence. Do not use for manifest sealing, CI supply-chain audits, or session handoffs.
metadata:
  author: Antigravity SOTA Convergence Team <sota-convergence@antigravity.local>
  tags: "research, upstream, falsification, convergence, osi"
---

# SOTA Research Convergence & Upstream Falsification Gate

## Purpose

Prevent custom framework reinvention, bespoke shims, and unverified tool adoption by running a deterministic, primary-source research convergence gate (**P1 Fix F1**) before introducing any new library, framework, runner, evaluator, adapter, or workflow in a domain-neutral Layer-A or downstream repository.

## Prerequisites

- Read-only access to the repository's `UPSTREAM.md`, `upstream-map.toml`, `pyproject.toml`, `mise.toml`, and `docs/adrs/` (or `docs/adr/`).
- Python `>= 3.12` for deterministic registry and cooldown checks.
- Access to primary upstream metadata sources (official Git repositories, release tags, PyPI JSON API, or npm Registry API) with zero reads of secret files or host credentials.

## Instructions

1. **Check existing governed winners and adapter mappings first (Zero Duplication):**
   Inspect `UPSTREAM.md` and `upstream-map.toml` to confirm whether an already-pinned upstream or native harness primitive covers `>= 80%` of the requirement:
   ```bash
   python3 -c '
   import tomllib
   from pathlib import Path
   data = tomllib.loads(Path("upstream-map.toml").read_text(encoding="utf-8"))
   print(f"GOVERNED_ADAPTERS: {len(data.get(\"adapters\", []))}")
   for row in data.get("adapters", []):
       print(f" - {row[\"layer\"]} {row[\"adr\"]}: {row[\"path\"]} -> {row[\"upstream_winners\"]}")
   '
   ```
   If an existing pinned upstream or native primitive already solves the job, adopt it directly and stop—do not add a parallel dependency or wrapper shim.

2. **Enforce P1 Fix F1 (`>= 3` Verified OSI Upstream Candidates Falsified in a Bounded ADR):**
   Before proposing or authoring ANY new framework, runner, evaluator, adapter, or workflow:
   - Identify **at least three (`>= 3`) verified OSI-licensed upstream candidates** from primary sources (official repository URL, exact release tag or commit SHA, SPDX license identifier, release publish timestamp, and active maintenance status).
   - For lockfile and library pins, verify the **7-day release cooldown** (`release_age >= 7 days`, `0` yanks) from the registry API rather than relying on memory or secondary blogs.
   - Evaluate every candidate symmetrically on the same rubric: native fit, security/sandbox boundary, dependency conflicts, exact install path without forks, and measurable behavioral substance.
   - If custom thin code is still proposed (`<= 220` SLOC thin-adapter cap), record explicit empirical falsification of **all `>= 3` OSI upstream candidates** inside the **owning bounded MADR 4.0.0 ADR** (`ADR-0001..0012` in-place amendment with `Date`, `Evidence`, `Consequence`, `Revisit condition`; never create `ADR-0013` or unreferenced scratch scripts).

3. **Forbid Self-Invented Shims and Unverified Claims (Epistemic Grading):**
   - Never wrap a maintained OSI upstream behind a custom daemon, bespoke proxy shim, or ad-hoc orchestration loop.
   - Label every capability statement, benchmark number, and compatibility check explicitly across three distinct evidentiary tiers:
     - **`locally_verified`**: reproduced in the current checkout with exact command, exit code, and verbatim output.
     - **`upstream_reported`**: cited from a primary upstream release/paper/external companion run (never presented as local proof or host authorization).
     - **`unverified/unknown`**: not yet measured on the target host or checkout (kept explicitly open rather than extrapolated).

4. **Enforce Delete-to-Add and Substance Over Name-Only Compliance:**
   - Naming an upstream library or achieving a zero-error build never suffices; verify real functional behavior against concrete positive and negative counterexample tests.
   - Whenever a newly qualified upstream supersedes an existing pin or prose rule, prove replacement and rollback in Git and retire the overlapping entry under Delete-to-Add (keeping `project.dependencies = []` and isolated optional groups in stdlib governance repos).

## Examples

### Example 1: Falsifying three OSI candidates before proposing a thin adapter

```text
Candidate 1: <owner/repo-a> vX.Y.Z (MIT, published YYYY-MM-DD, >=7d cooled)
  Falsification: requires daemon socket incompatible with loopback-only boundary (verified in repo-a/src/server.py).
Candidate 2: <owner/repo-b> vA.B.C (Apache-2.0, published YYYY-MM-DD, >=7d cooled)
  Falsification: pulls conflicting transitive dependency range (verified via isolated uv pip compile exit 1).
Candidate 3: <owner/repo-c> vD.E.F (BSD-3-Clause, published YYYY-MM-DD, >=7d cooled)
  Falsification: lacks deterministic JSON schema output required by CI gate (verified in repo-c CLI --help).
Decision: Amend owning bounded ADR in place; authorize thin stdlib adapter (<=220 SLOC) mapped in upstream-map.toml with positive + negative unit tests.
```

### Example 2: Verifying a PyPI candidate's release timestamp and yank status

```bash
python3 -c '
import json, urllib.request
from datetime import datetime, timezone
pkg, ver = "ruff", "0.17.6"
data = json.loads(urllib.request.urlopen(f"https://pypi.org/pypi/{pkg}/{ver}/json", timeout=15).read())
assert data["info"]["yanked"] is False
ts = min(u["upload_time_iso_8601"] for u in data["urls"] if not u.get("yanked"))
age_d = (datetime.now(timezone.utc) - datetime.fromisoformat(ts.replace("Z", "+00:00"))).total_seconds() / 86400
print(f"PYPI_VERIFIED: {pkg}=={ver} uploaded={ts} age_days={age_d:.2f}")
'
```

## Limitations

- Strictly domain-neutral (`ADR-0002`): defers domain-specific libraries, indicators, or application rules to downstream Layer-B repository `AGENTS.md` and ADR overlays.
- Offline environments cannot query live PyPI, npm, or GitHub APIs; mark unqueried release ages or host behaviors `unverified/unknown` rather than guessing versions or bypassing 7-day cooldown checks.
- Does not auto-edit lockfiles, spawn `ADR-0013`, or merge PRs without independent verification and deterministic CI gates.

## Troubleshooting

| Symptom / Error | Root Cause | Resolution |
| :--- | :--- | :--- |
| Proposed script duplicates an existing pinned tool | `UPSTREAM.md` and `upstream-map.toml` were not checked before coding. | Delete the custom script and route through the pinned upstream or native primitive directly. |
| Fewer than 3 OSI candidates evaluated | Researcher stopped after inspecting one familiar library. | Complete primary-source comparison of at least `3` OSI candidates and record falsification in the owning bounded ADR (Fix F1). |
| External benchmark cited as local verification | Upstream or external run numbers were blended with host proof. | Separate `locally_verified`, `upstream_reported`, and `unverified/unknown` explicitly with exact citations. |
| Lockfile pin fails 7-day cooldown audit | Newly released version was pinned before 7 days elapsed. | Hold the new release on the watch list and keep the latest cooled, unyanked pin until cooldown clears. |
