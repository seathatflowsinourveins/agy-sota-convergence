# AGY SOTA Convergence Repository

A clean, self-contained, tamper-evident SHA-256 sealed **SOTA Convergence & Compounding Engineering** repository for **Google Antigravity (AGY 2.0)** and the late-2026 open AI agent ecosystem (`as-of 2026-12-06`).

Built strictly under the **Upstream-Only, Native-First Thin Layer** doctrine ([`ADR-0001`](docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md)): **11 strictly disjoint layers (`L0`–`L10`)**, **12 bounded MADR 4.0.0 ADRs**, **37 live-verified consumer-backed upstream install pins** (`UPSTREAM.md` + `upstream-map.toml`), **5 `ast-grep` structural ban rules** (including Python `0.0.0.0` wildcard-bind protection), a **drop-in fail-closed `.agents/` harness pack**, a **distributable zero-wrapper native AGY Practice Plugin (`plugins/agy-sota-practice/` `v3.4.0`, `agy plugin validate --strict` `0` findings)**, **4/4 canonical `agentskills.io` `evals/evals.json` behavioral datasets**, a **statically checked AGY audit workflow**, **two tracked GitHub Actions workflows** (the convergence workflow calls one SHA-pinned organization workflow and runs `actionlint` via `prek`, and the docs workflow builds the portal), a **strict-verified 26-page Zensical (`0.1.4`) portal**, a **one-command 15-step verifier (`scripts/check.sh`, `15/15` locally, with [CI-mode prerequisites](docs/github-sota-workflows.md#local-parity-verification))**, and an **18-gate SHA-256 sealed manifest verifier (`v3.4.6`, schema `2.3.0`)**.

---

## Repository Layout

```text
agy-sota-convergence/
├── AGENTS.md                         # Concise cross-harness repo pointer (<=45L, <=1,600c)
├── README.md                         # This overview & unified verification quickstart
├── LICENSE                           # MIT License (2026)
├── SECURITY.md                       # Fail-closed security policy & immutable boundaries
├── UPSTREAM.md                       # Canonical 37-entry L0-L10 upstream & SPDX registry
├── upstream-map.toml                 # Machine-verified 1:1 runtime .py -> upstream mapping
├── Makefile                          # Shortcuts (check, seal, sync-plugin, audit, docs, sbom)
├── orca.yaml                         # Orca worktree lifecycle automation (3 upstream keys; no defaultTabs)
├── .gitleaks.toml                    # Custom Gitleaks secret scanning config
├── .gitignore                        # Ignores site/, .cache/, .venv/, sbom*.json & reports/
├── pyproject.toml                    # Segregated uv dependency groups + ruff/ty config (v3.4.6)
├── mise.toml                         # Pinned CLI toolchain versions (2026-12-05, incl. actionlint)
├── sgconfig.yml                      # ast-grep (0.51.3) rule discovery configuration
├── zensical.toml                     # Zensical (0.1.4) MADR 4.0 docs portal config (25 nav pages)
├── .agents/
│   ├── hooks.json                    # Fail-closed PreToolUse + dedup SessionStart/Stop hooks
│   ├── rules/                        # Path-scoped ADR & manifest rules (snake_case trigger:)
│   ├── skills/                       # Progressive-disclosure AAIF skills (SKILL.md, Grade A 100)
│   ├── scripts/                      # Fail-closed PreToolUse & cross-session hook scripts (<=220 SLOC)
│   ├── schemas/                      # Typed 15-field handoff_packet.schema.json
│   └── templates/                    # Operator permissions, sidecar & Schema v2 SkillSpector templates
├── plugins/
│   └── agy-sota-practice/            # Distributable zero-wrapper AGY plugin pack (v3.4.0, 25 files, 0 findings)
├── rules/ast-grep/                   # 5 structural AST ban rules (models/brokers/MCP/hooks/0.0.0.0)
├── workflows/                        # AGY workflow descriptor and statically checked Python entry point
├── docs/
│   ├── index.md                      # Zensical portal landing page
│   ├── adr-and-convergence-practice.md
│   ├── agy-surfaces-and-changelogs.md    # 5 AGY surfaces, 7 extensions & 2026 changelogs
│   ├── cross-session-and-agy-practice.md # 9-route messaging, security & operational playbooks
│   ├── ecosystem-frameworks-matrix.md    # Late-2026 sandboxes, runtimes, memory & eval matrix
│   ├── agy-harness-frameworks-and-full-landscape.md # 19-project meta-harness audit & 6-pillar practice
│   ├── convergence-stack.md          # Disjoint L0-L10 stack & cross-session routing
│   ├── compounding-flywheel.md       # 7-stage flywheel, anti-bloat ratchets & KPIs
│   ├── clean-install-registry.md     # 37 live-verified L0-L10 upstream install pins
│   ├── context-manifest-audit.md     # Startup context telemetry & zero-secret scorecard
│   ├── github-sota-workflows.md      # Live public ecosystem GitHub SOTA workflow & reusable gate guide
│   ├── manifest-guide.md             # Sealed manifest v3.4.6 SHA-256 ledger & verifier guide
│   └── adrs/
│       ├── CATALOG.md                # Indexed catalog across all 12 bounded ADRs
│       └── ADR-0001..ADR-0012.md     # Bounded 12-ADR MADR 4.0.0 set (META + L0-L10)
├── manifest/
│   ├── compounding_manifest.v2.schema.json
│   └── compounding_manifest.v2.json  # Tamper-evident SHA-256 sealed canonical manifest (v3.4.6)
├── scripts/
│   ├── check.sh                      # One-command 15-step fail-closed verification harness
│   ├── evaluate_skills.py            # Hosted 10-skill Tier 1/2 inventory runner (requires skillspector 2.13.7 + 127.0.0.1:18085 bge-small)
│   ├── verify_manifest.py            # Stdlib-only 18-gate --seal / --verify governance verifier
│   ├── audit_ecosystem_hygiene.py    # Read-only zero-secret host hygiene auditor (also checks its checkout's storage)
│   └── wsl_storage.py                # Read-only hot/scratch/cold storage preflight (refuses DrvFs/9p hot paths)
├── templates/
│   ├── README.md                     # Single canonical V1.1 consumer templates & drop-in index
│   ├── SOUL.template.md              # Reusable V1.1 consumer SOUL template + Living ADR rule
│   ├── AGENTS.template.md            # Reusable <=45L / <=1,600c consumer AGENTS.md pointer template
│   └── consumers/                    # Concrete offline-verifiable V1.1 drop-in consumer modules & configs
├── tests/
│   ├── test_dispatch_route.py        # Native account and gateway admission, retry, launch capacity, workload choice, funded API & documented command tests (35)
│   ├── test_hooks_and_handoff.py     # Fail-closed hook, symlink/schema/evidence, linked-artifact checkpoint, CLI, Stop & workflow tests (32)
│   ├── test_manifest_v2.py           # 18-gate pass + 40+ adversarial guards + hygiene/SBOM/CI/Win32 parity, storage, actionlint-prek & upstream lifecycle
│   ├── test_plugin_pack_contract.py  # Native plugin pack v3.4.0 parity, evals, hook & zero-skip AGY suite (8)
│   └── test_v11_templates_and_consumers.py # Strictly offline V1.1 Living ADR, SOUL/AGENTS template & drop-in consumer fixture
└── .github/
    ├── CODEOWNERS                    # Repository ownership (@seathatflowsinourveins)
    ├── dependabot.yml                # Weekly uv & github-actions updates (limit 5)
    ├── pull_request_template.md      # 5-item AGY SOTA merge checklist
    └── workflows/
        ├── sota-convergence-gates.yml           # Hardened 18-gate CI + canonical org reusable AGY practice gate
        └── sota-docs-pages.yml                  # Path-filtered Zensical strict artifact build
```

---

## Quickstart Verification (One-Command 15-Step Suite)

On December 3, 2026, native `run_workflow` on Apple Silicon `agy 1.5.22` acknowledged the entry in a temporary workspace plugin without emitting a phase, gate result, audit summary or child exit code. Gate counts remain unmeasured. Run the repository audit from the root with the command below. [Packaged ACP measurement and earlier D8 probes](docs/adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md#consequences)

```bash
# Run all 15 empirical verification steps in one command (or `make check`)
bash scripts/check.sh
```

Or invoke individual gates directly:

```bash
# 1. Verify all 18 cryptographic, MADR 4.0.0 bijection, upstream parity, workflow & plugin gates
python3 scripts/verify_manifest.py --verify && python3 scripts/verify_manifest.py --verify

# 2. Run the complete unit, adversarial manifest mutation, actionlint-prek, plugin/evals contract, and offline V1.1 template/consumer tests
#    (on POSIX [macOS/Linux], standalone discovery explicitly skips the live Syft alias integration test and can exit 0 if `syft` is absent from PATH, whereas native Windows returns early before probing `syft`;
#     canonical zero-skip + >= MIN_UNITTESTS fail-closed enforcement runs via `bash scripts/check.sh` [sets `AGY_CANONICAL_GATE=1`] or hosted Ubuntu CI [`CI=true`])
python3 -m unittest discover -s tests -v

# 3. Validate the zero-wrapper AGY Practice Plugin Pack strictly
agy plugin validate --strict --json plugins/agy-sota-practice

# 4. Run the read-only zero-secret local host customization hygiene audit
python3 scripts/audit_ecosystem_hygiene.py --json --strict

# 5. Run ast-grep structural ban rules across scripts, workflows, plugins, and hidden .agents/ hooks
ast-grep scan && ast-grep scan --no-ignore hidden

# 6. Build the Zensical (0.1.4) MADR 4.0 portal in strict mode (zero warnings, 26 HTML pages)
zensical build --clean --strict

# 7. Run static code, type, shell, secret, skill, SBOM/OSV, and CI-workflow security gates
ruff check . && ruff format --check . && ty check
shellcheck scripts/*.sh
gitleaks dir --redact . && gitleaks git --redact .
zizmor --strict-collection --offline .github/workflows/
prek run actionlint --all-files
```

### Re-Sealing After an Authorized ADR or Manifest Update

```bash
make seal
# Equivalent to:
# python3 scripts/verify_manifest.py --seal && python3 scripts/verify_manifest.py --verify && python3 scripts/verify_manifest.py --verify
```

---

## Publishing the Zensical ADR Portal

This repository ships a strict-verified `zensical.toml` configuration targeting **Zensical `0.1.4`** (the Rust-core successor to Material for MkDocs):

```bash
# Provision Zensical cleanly in an isolated tool environment (zero global pip)
uv tool install "zensical==0.1.4" && zensical --version

# Preview locally with live reload or execute a strict CI build (outputs to ignored site/)
make docs-serve   # zensical serve
make docs         # zensical build --clean --strict
```

---

## Key Documentation Entry Points

* **Portal Index:** [`docs/index.md`](docs/index.md)
* **ADR Catalog (`12/12` Bounded ADRs):** [`docs/adrs/CATALOG.md`](docs/adrs/CATALOG.md)
* **Canonical Upstream Registry (`37` Pins & SPDX):** [`UPSTREAM.md`](UPSTREAM.md) + [`upstream-map.toml`](upstream-map.toml)
* **AGY Surfaces, Extensions & Changelogs:** [`docs/agy-surfaces-and-changelogs.md`](docs/agy-surfaces-and-changelogs.md)
* **Cross-Session Messaging & Operational Practice:** [`docs/cross-session-and-agy-practice.md`](docs/cross-session-and-agy-practice.md)
* **Late-2026 Ecosystem & Frameworks Matrix:** [`docs/ecosystem-frameworks-matrix.md`](docs/ecosystem-frameworks-matrix.md)
* **AGY Harness Frameworks & Full-Landscape Practice:** [`docs/agy-harness-frameworks-and-full-landscape.md`](docs/agy-harness-frameworks-and-full-landscape.md)
* **Zero-Wrapper AGY Practice Plugin Pack:** [`plugins/agy-sota-practice/README.md`](plugins/agy-sota-practice/README.md)
* **Disjoint `L0`–`L10` Convergence Stack:** [`docs/convergence-stack.md`](docs/convergence-stack.md)
* **7-Stage Compounding Flywheel & KPIs:** [`docs/compounding-flywheel.md`](docs/compounding-flywheel.md)
* **ADR Practice, Saturation Gate & Zero-Self-Invention Rubric:** [`docs/adr-and-convergence-practice.md`](docs/adr-and-convergence-practice.md)
* **Clean Upstream Installation Registry (`37` Pins):** [`docs/clean-install-registry.md`](docs/clean-install-registry.md)
* **Context Telemetry & Scorecard Audit:** [`docs/context-manifest-audit.md`](docs/context-manifest-audit.md)
* **GitHub SOTA Workflows & Reusable Gate:** [`docs/github-sota-workflows.md`](docs/github-sota-workflows.md)
* **Manifest v3.4.6 Tamper-Evident Guide:** [`docs/manifest-guide.md`](docs/manifest-guide.md)
* **Security Policy:** [`SECURITY.md`](SECURITY.md)
* **Meta-ADR (`ADR-0001`):** [`docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md`](docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md)
