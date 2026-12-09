# GitHub SOTA Workflows & Live Public Ecosystem Governance Standard

**As-of Date:** 2026-12-05

**Manifest Baseline:** `v3.4.6` / Schema `2.3.0` (`ADR-0001`, `ADR-0010`, `ADR-0012`)

This guide defines the fail-closed GitHub Actions, supply-chain hardening, and reusable workflow standard shared across the four converged engineering repositories in our workspace ecosystem.

---

## 1. Unified GitHub & Local Workspace Ecosystem Topology

Every repository in the ecosystem adheres to one non-overlapping ownership boundary, one pinned CLI toolchain (`2026-11-28`), and one deterministic GitHub supply-chain baseline:

| Repository | GitHub Visibility & Status (`2026-11-28`) | Exclusive Role | Primary CI & Docs Workflows | Governance Anchor |
| :--- | :--- | :--- | :--- | :--- |
| **[`seathatflowsinourveins/agy-sota-convergence`](https://github.com/seathatflowsinourveins/agy-sota-convergence)** *(this repo)* | **Public (Active)** | Definitive Google Antigravity (`AGY 2.0`) SOTA practice SSOT, bounded 12-ADR MADR 4.0.0 architecture, 38-pin `UPSTREAM.md`, zero-wrapper `plugins/agy-sota-practice/` (`v3.4.0`), and drop-in `.agents/` pack. | `sota-convergence-gates.yml` (delegating to canonical `native-agent-stack/.github` reusable gate + `actionlint` via `prek`), `sota-docs-pages.yml` | `manifest/compounding_manifest.v2.json` (`v3.4.6`, 18 gates) |
| **[`native-agent-stack/.github`](https://github.com/native-agent-stack/.github)** | **Public (Active)** | Organization control plane, shared governance ADRs (`ADR-0045`), `ECOSYSTEM_ORG_MANIFEST.json`, and org-level reusable practice workflow (`reusable-agy-sota-practice.yml`). | `ci.yml`, `reusable-agy-sota-practice.yml` | Organization governance ledger (`45/45` ADRs) |
| **[`seathatflowsinourveins/noesis`](https://github.com/seathatflowsinourveins/noesis)** | **Public (Active)** | Active Tier-0 quantitative research & execution successor to archived `tier0-quant`, governed under zero-live-broker isolation and AGY SOTA CI standards. | Active Tier-0 quant CI & docs suites | Public Tier-0 quant successor |
| **`seathatflowsinourveins/tier0-quant`** | **Archived Private** *(retained locally for continuity)* | Historical Tier-0 quant research baseline audited read-only against `v3.1.0` AGY practice & GitHub supply-chain controls. | `tier0-ci.yml`, `tier0-docs-pages.yml`, `tier0-workstation-dispatch.yml` | Archived private continuity snapshot |
| **`seathatflowsinourveins/sota-research-convergence`** | **Archived Private** *(retained locally for continuity)* | Historical 7-plane scientific & research-engineering convergence stack (`UPSTREAM.md` + `upstream-map.toml`, Marimo notebooks, Zensical portal, `11/11` `check.sh`). | `convergence-ci.yml`, `convergence-docs-pages.yml` | Archived private continuity snapshot |

---

## 2. Mandatory GitHub SOTA Security Controls

Every workflow under `.github/workflows/*.yml` MUST satisfy all eight deterministic supply-chain controls, enforced mechanically by `scripts/verify_manifest.py` Gate `[17]` and `zizmor --strict-collection --offline .github/workflows/`:

1. **40-Character Commit SHA Pinning (Zero Floating Tags):** Every external `uses:` reference MUST pin an exact immutable 40-hex commit SHA accompanied by a version comment (never `@v4`, `@main`, or floating branches).
2. **Runtime Egress Hardening (`step-security/harden-runner`):** Every job starts with `step-security/harden-runner@aebdcf6156ab6691adf63218240e476564a1ed4c # v2.23.0` configured with `egress-policy: audit` (or strict allowlist for locked-down release jobs).
3. **Least-Privilege Token Scoping:** Declare top-level `permissions: {}` and grant only the minimum per-job scope required (typically `permissions: { contents: read }`). Always set `persist-credentials: false` on `actions/checkout`.
4. **Zero Template Injection (`zizmor` Clean):** Never interpolate `${{ inputs.* }}`, `${{ github.event.* }}`, or untrusted context expressions directly inside `run:` shell scripts. Pass all dynamic values via `env:` variables and quote them safely.
5. **Bounded Concurrency & Timeouts:** Declare `concurrency` (`cancel-in-progress: ${{ github.event_name == 'pull_request' }}`) and explicit `timeout-minutes` (`<= 15`) on every job to prevent runaway runners.
6. **Weekday Scheduled Drift Sweeps + Manual Dispatch:** Primary CI gates run on `push` (`main`), `pull_request`, weekday `schedule` (`0 13 * * 1-5`), and `workflow_dispatch` so sunset or upstream drift is caught even during quiet periods.
7. **Pinned Security & Supply-Chain Tooling (`2026-11-28`):**
   - `zizmor==1.33.1` (`--strict-collection --offline .github/workflows/` scanning every workflow file, `0` findings)
   - Hosted CI repeats `zizmor==1.33.1 --strict-collection .github/workflows/` with the job token. Its online audits check that each pinned commit belongs to its official repository and flag known-vulnerable or confusable references. An empty token stops the step with exit `1` before zizmor runs. An API error makes zizmor itself exit nonzero; an independent run saw `101` for an unreachable API, so expect a nonzero code, not a fixed one. The hosted regular run reported one persona-suppressed finding; attributing it to `stale-action-refs` on the untagged org reusable workflow is an inference.
   - A separate step runs `bash scripts/check.sh --verify-upstream-lifecycle .github/workflows` against the official GitHub REST and PyPI JSON APIs on every push, pull request and weekday schedule. For each of the `7` pinned Action references it requires a repository that is not archived, disabled or removed, and a release tag in the pin comment that still resolves to the pinned commit (an untagged pin must sit on the default branch). For each of the `6` exact `uvx` tool pins (`ruff`, `ty`, `zizmor`, `zensical` and `skillevaluator` from the dependency groups, plus `ast-grep-cli`) it requires a published, unyanked release with an unyanked wheel or sdist. A known bad pin exits `1` (`INVALID`); unavailable or inconsistent evidence exits `3` (`UNKNOWN`); both fail the job. The online `zizmor` step attests commit provenance, not package lifecycle.
   - `actionlint@1.7.12` via `prek run actionlint --all-files` (`prek.toml` sets `pass_filenames = false` so bare `actionlint` lints all on-disk `.github/workflows/*.ya?ml` — both tracked and untracked — across `scripts/check.sh` and CI)
   - No recurring lifecycle check covers the `11` dependency-group pins that CI never fetches directly (`16` total in `pyproject.toml`, `5` of which also run via `uvx` plus `ast-grep-cli`), the `10` `mise.toml` tools that `jdx/mise-action` installs (`trivy` replaced by `actionlint`), the remaining reference-only manifest pins, or transitive downloads. Dated upstream readings of those remain observations, not gates.
   - `gitleaks@8.30.1` (`git --redact .` + `dir --redact .`, `0` secrets)
   - `syft@1.57.2` -> `osv-scanner@2.7.1` (CycloneDX SBOM piped into OSV-Scanner, `0` CVEs)
   - `skillevaluator[tier2,tier3]==1.3.1` + `skillspector==2.13.7` (hosted Tier 1 `--no-llm` and pinned CPU `bge-small` Tier 2 across `10` governed skills plus `4/4` strict Tier 3 dataset validations)
   - `ruff==0.17.6`, `ty==1.0.0`, `ast-grep-cli==0.51.3`, `shellcheck@0.11.0`, `zensical==0.1.4`
8. **Repository Governance Metadata:** Every repository ships `.github/CODEOWNERS`, `.github/dependabot.yml` (weekly `uv` + `github-actions`, `open-pull-requests-limit: 5`), and `.github/pull_request_template.md`.

### Pinned GitHub Action Reference Table (`2026-11-28`)

| Action | Immutable 40-Char SHA Pin | Release Comment | Role |
| :--- | :--- | :--- | :--- |
| `step-security/harden-runner` | `aebdcf6156ab6691adf63218240e476564a1ed4c` | `# v2.23.0` | Runner network egress telemetry & hardening |
| `actions/checkout` | `3d3c42e5aac5ba805825da76410c181273ba90b1` | `# v7.0.1` | Repo checkout (`persist-credentials: false`) |
| `actions/setup-python` | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` | `# v7.1.0` | Python `3.12` runtime setup |
| `astral-sh/setup-uv` | `2a39bcff78b189a5800d31cfcf0205c7a3e8381e` | `# v10.4.1` | Pinned `uv 0.13.11` isolated runner (`uv 0.13.12` checksums first appear in `setup-uv v10.4.2`, eligible `2026-12-10T10:31Z`) |
| `jdx/mise-action` | `7e2b3c3d1450331892809a84e22e30e3f52c1e92` | `# v5.5.0` | Pinned `mise 2026.12.0` & `mise.toml` CLI toolchain provisioning (`v5.6.0` / `2026.12.1–2026.12.5` deferred) |
| `actions/upload-artifact` | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` | `# v7.0.2` | Zensical strict portal artifact (`retention-days: 14`) |

---

## 3. Repository Workflow Inventory

| Workflow File | Triggers | What It Enforces |
| :--- | :--- | :--- |
| `.github/workflows/sota-convergence-gates.yml` | `push` (`main`), `pull_request`, weekday `schedule` (`0 13 * * 1-5`), `workflow_dispatch` | Double `18/18` manifest `--verify`, stdlib `unittest` discovery (portable CI suite; `0` skipped enforced fail-closed, `MIN_UNITTESTS=109`), `ast-grep` (+ hidden `.agents/`), `ruff`, `ty`, `shellcheck`, `gitleaks` (`git` + `dir`), `skillevaluator[tier2,tier3]==1.3.1` + `skillspector==2.13.7` (`10` governed skills at Tier 1 & pinned CPU `bge-small` Tier 2 + `4/4` strict Tier 3 dataset validations), `syft`->`osv-scanner`, `zizmor --strict-collection --offline .github/workflows/` + `prek run actionlint --all-files` plus a token-backed online `zizmor` provenance run and the `--verify-upstream-lifecycle` GitHub/PyPI lifecycle check, strict `zensical` (`0.1.4`) build, and the canonical 40-char SHA-pinned `native-agent-stack/.github/.github/workflows/reusable-agy-sota-practice.yml` job. |
| `.github/workflows/sota-docs-pages.yml` | Path-filtered `push` to `main` and `pull_request` (`docs/**`, `zensical.toml`, `UPSTREAM.md`, or the docs workflow file) + `workflow_dispatch` | Strict `zensical==0.1.4 build --clean --strict` generating the full 26-HTML-page portal and uploading a 14-day artifact. |

---

## 4. Adopting the Canonical Org Reusable Practice Gate in Sibling Repositories

To eliminate duplicated workflow regex parsers, all active repositories invoke the **single canonical 40-char SHA-pinned** [`native-agent-stack/.github/.github/workflows/reusable-agy-sota-practice.yml`](https://github.com/native-agent-stack/.github/blob/ab9cf32a1081102b7b3c17c1c2801b690f06ba6a/.github/workflows/reusable-agy-sota-practice.yml):

```yaml
name: AGY SOTA Practice Compliance

on:
  pull_request:
  push:
    branches: [main]
  workflow_dispatch:

permissions: {}

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

jobs:
  canonical-agy-practice:
    permissions:
      contents: read
    uses: native-agent-stack/.github/.github/workflows/reusable-agy-sota-practice.yml@ab9cf32a1081102b7b3c17c1c2801b690f06ba6a
```

### Local Parity Verification

The hosted convergence workflow runs the stdlib suite, including Gate 11 regression cases, and invokes the SBOM verification mode of `scripts/check.sh`. Its separate practice job calls the pinned organization workflow. The docs workflow builds the strict portal and uploads its artifact.

Hosted skill CI runs SkillEvaluator `1.3.1` with the `tier2` and `tier3` extras plus `skillspector==2.13.7` in a disposable Python 3.13 environment. It validates repository datasets with `CI=1 bash scripts/check.sh --validate-skill-datasets`, then runs `bash scripts/check.sh --evaluate-skill-inventory` against the four repository skills and six global skill trees pinned in [ADR-0009](adrs/ADR-0009-L7-tri-layer-compounding-memory.md#more-information). Running `bash scripts/check.sh --evaluate-skill-inventory` standalone requires `skillevaluator[tier2,tier3]==1.3.1` and `skillspector==2.13.7` on `PATH`, GitHub fetch access for the six pinned upstream trees, and the pinned `bge-small` OpenAI-compatible embedding server listening on `http://127.0.0.1:18085/v1` (missing prerequisites fail fast before network fetches). The three Orca stubs are provider-owned. Provider-internal and off-repo domain-specific skills stay on their respective routes.

The Tier 1 output records the evaluator exit, scanner exit and inspected file count for each skill. The two existing SkillSpector bounds on the immutable `security-audit` and `systematic-debugging` trees remain explicit incomplete results. The gate permits those two reviewed gaps at exactly 15/20 and 4/6 files with the existing finding baseline. Other scanner errors, new incompleteness and high or critical findings fail the gate. The reported exceptions carry no publication evidence.

Hosted Tier 2 compares descriptions using the pinned CPU BGE model served by llama.cpp on loopback. It requires every staged `SKILL.md` to be selected and indexed, zero skipped or incomplete scans and zero high or critical matches. Medium matches appear in the CI log with both skill names and scores. Local Tier 2 continues to use its two calibrated Ollama models.

Run `bash scripts/check.sh` locally for all 15 stages. With `CI` unset, Gate 11 runs `skillevaluator tier3 validate "$skill_dir" --strict` for each of the four skills. With `CI` set, it also checks the exit status and JSON from SkillEvaluator 1.3.1's `health-check --tier 3 --json`.

- With the Tier 3 extra installed, a healthy probe proceeds to strict validation. The pinned CLI can also exit 1 because no live LLM provider is configured. Gate 11 recognizes the four-row report for this case when Docker is ready, its executable is absent, or its daemon is stopped. It runs all four static validators and stops on the first validator failure.
- When the sole reported failure is the pinned missing-extra diagnostic, Gate 11 prints the required pinned install specification and exits 1.
- An unrelated probe failure, an unexplained additional error, or a malformed report fails the gate even when the static validators pass.

On the December 5 signed baseline `3e75fef1`, the missing-extra probe exited 1, Gate 11 counted one skip, and a disposable run with local Ollama available and no `agy` on its PATH reported `13/15 executed, 2/15 skipped (CI)` and exited 0. With the fix, Gate 11 stops the same shell entry with exit 1.

```bash
# Run the repository's 15-stage shell harness
bash scripts/check.sh

# Or inspect GitHub Actions supply-chain & workflow syntax hygiene standalone
zizmor --strict-collection --offline .github/workflows/ && prek run actionlint --all-files
```
