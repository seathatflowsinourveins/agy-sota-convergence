# Compounding Convergence Manifest `v3.3.11` — Operational & Verification Guide

- **As of:** `2026-11-29`
- **Manifest Version:** `3.3.11` (`schema_version`: `2.2.0`, JSON Schema Draft 2020-12 strict)
- **Architecture Doctrine:** `upstream_only_zero_self_invention` (`strict_ratchet_fail_closed`)
- **Saturation Status:** `saturated` (`0` unresolved contradictions, `0` unverified claims, `93` tracked repository files, `12/12` MADR 4.0.0 ADRs sealed under `docs/adrs/` with disk-set equality in Gate `[11]`, `11/11` disjoint `L0`–`L10` layers with `38` exclusive domains and `0` overlaps, `65/65` live-verified clean-install pins synchronized 1:1 with `UPSTREAM.md` [exact version/URL/SPDX + `bash -n -c` hygiene in Gate `[16]`], `5/5` runtime `.py` adapters mapped 1:1 in `upstream-map.toml`, semantically enforced `compounding_flywheel.multi_hour_cadence` across `4` active Mac + `2` LIVE active Noesis [`c43a6700`, `bb0b3c70`] native Orca automation cycles alongside structural PyYAML/stdlib sibling-indentation-enforced 3/3 required lifecycle-key/type, Orca `1.4.280` `worktree.sharedDirectories` block/inline allowlist & duplicate-key-checked `orca.yaml` [`setupAgentStartupPolicy`, `scripts.setup`, `scripts.archive`], `22`-file zero-wrapper native AGY Practice Plugin Pack (`plugins/agy-sota-practice/` `v3.3.11`, `8/8` byte-parity synced, `3/3` plugin + `1/1` repo canonical `agentskills.io` `evals/evals.json` datasets, `agy plugin validate --strict --json` `0` findings), `3/3` 40-char SHA-pinned + `harden-runner v2.23.0` + `zensical==0.1.4` GitHub SOTA workflows passing `zizmor --strict-collection --offline --persona=pedantic`, `18/18` automated manifest gates passing, `76` unit/contract/mutation/scorecard tests run (`76` passed, `0` skipped enforced fail-closed in Gate `[2]` & CI with `MIN_UNITTESTS=76`, zero `@unittest.skip*`, and 100% macOS + Windows NTFS cross-platform parity, incl. workspace symlink containment, full typed `handoff_packet.schema.json` + `verified_evidence` validation, non-ASCII `cross-session-handoff` skill seal/verify round-trip, reusable workflow owned-file scoping & symlinked directory fail-closed coverage, Gate `[13]` exact PEP 503 normalized `(name, version)` multiset Python pins + full Syft-JSON/CycloneDX/OSV/workflow GitHub Actions PURL & pinned 40-char SHA 1:1 bijection reconciliation, unreadable/malformed/missing charter/rule/skill/plugin/sidecar fail-closed host hygiene coverage, bounded non-blocking `S_ISREG` FIFO/directory/oversized packet rejection, Gate `[12]` missing-model, explicit `incomplete_scans == []`, strict 4-key `severity_counts` & `4/4` `collection_coverage` fail-closed tests, `Makefile` `skill-eval` JSON verification parity, Gate `[17]` block+inline `worktree.sharedDirectories` schema enforcement, POSIX+Win32 unreadable `handoff_packet.json`/`hooks.json` & `Makefile` fail-closed checks, `orca.yaml` sibling-indentation/type/duplicate-key rejection & Schema v2 SkillSpector baseline validation), `0` findings on zero-secret AGY customization audit (`scripts/audit_ecosystem_hygiene.py --json --strict`, `secrets_accessed=false`, `incomplete_coverage=false`, `native_sandbox_assumed=true`), live `skillevaluator[tier2,tier3]==1.2.1` Tier-1 Grade `A` across `4/4` sharpened orthogonal skills + keyless Tier-3 strict `evals/evals.json` (`4/4` `sufficient=True`, `10` cases / `2` negatives each) + live local Ollama fail-closed dual-model Tier-2 `similarity-check` PASS (both `nemotron-3.5-embed:8b-q8_0@0.75` and anisotropic-calibrated `embeddinggemma-2:740m-mxfp8@0.88` required locally via `verify_ollama_models` with explicit `selected_count == 4`, `indexed_count == 4`, `skipped_count == 0`, `incomplete_scans == []`, all 4 `severity_counts` keys required as non-negative ints, and `0` medium/high/critical findings via `verify_sim_json` shared by `scripts/check.sh` and `Makefile` `skill-eval`), live non-mutating temp-staged `zensical==0.1.4` strict portal build passing in `chmod -R a-w` read-only sandboxes, live `ast-grep` + `shellcheck` + `ruff` + `ty` + `gitleaks` (`dir` + `git`) + `zizmor --strict-collection` + `syft` CycloneDX + Syft-JSON SBOM (`6/6` exact GitHub Actions PURLs & `6/6` exact pinned 40-char workflow SHAs reconciled across workflows, Syft & OSV + `19/19` exact normalized `(name, version)` `pyproject.toml` Python pins) -> `osv-scanner --no-resolve` (`0` CVEs) passing via `bash scripts/check.sh` `15/15` local [`12/15` executed, `3/15` skipped in keyless CI])
- **Tamper-Evident Root SHA-256 Seal:** Recomputed deterministically by `make seal` (`scripts/verify_manifest.py --seal`, verified in-memory before writing) and checked byte-for-byte in Gate `[10]` (`integrity.sha256` inside `manifest/compounding_manifest.v2.json`). Note: unkeyed SHA-256 sealing provides **deterministic drift-evidence**, not cryptographic authenticity (which derives from signed Git commits/tags at human merge).

---

## 1. Repository Governance Pack Inventory

| Path | Role | Verification Contract |
| :--- | :--- | :--- |
| `manifest/compounding_manifest.v2.schema.json` | Strict Draft 2020-12 JSON Schema | Enforces `additionalProperties: false` across all **11** top-level blocks (`metadata`, `surfaces`, `layers`, `cross_session_routing`, `compounding_flywheel`, `deprecations_and_sunsets`, `security_invariants`, `adr_governance`, `clean_install_registry`, `saturation_proof`, `integrity`). |
| `manifest/compounding_manifest.v2.json` | Canonical sealed manifest (`v3.3.11`) | Single machine-readable source of truth binding 5 AGY products / 7 IDE extensions, 11 disjoint layers (`38` domains), 9 cross-session routes + 15-field `handoff_packet`, 7-stage compounding flywheel + strictly-typed `multi_hour_cadence` (`4` active Mac + `2` LIVE active Noesis native Orca cycles), 10 sunsets + 4 doc drifts, fail-closed security invariants, **12/12 repo ADR SHA-256 hashes**, **65 pinned clean-install entries**, and **7-criterion saturation proof** across all `93` tracked files. |
| `plugins/agy-sota-practice/` | Distributable zero-wrapper native AGY Practice Plugin Pack (`v3.3.11`, `22` files) | Conforms to `https://antigravity.google/schemas/v1/plugin.json` (`0` errors / `0` warnings on `agy plugin validate --strict --json`), `2` progressive rules (`0` `rules/AGENTS.md`), `3` Grade-A `100.0/100` skills with canonical `evals/evals.json` datasets (`10` cases / `2` negatives each), `2` least-privilege subagents (`adr-steward` pure read-only, `sota-auditor` sandboxed verifier with `inheritMcp: false`), opt-in `"enabled": false` root `hooks.json`, and `8/8` SHA-256 byte-parity synced scripts/workflows/templates (`make sync-plugin`). |
| `UPSTREAM.md` + `upstream-map.toml` | Upstream Provenance & Adapter Bijection | `UPSTREAM.md` records 100% (`65/65`) of manifest winners with exact version/URL/SPDX parity (`l4_orca_cli` `MIT`, `l5_mcp_ts_sdk` `@modelcontextprotocol/{server,client}@2.4.0` `Apache-2.0`); `upstream-map.toml` enforces exact `5/5` bijection across every canonical runtime `.py` file (`scripts/`, `workflows/`, `.agents/scripts/`). |
| `.github/` (`CODEOWNERS`, `dependabot.yml`, `pull_request_template.md`, 3 workflows) | GitHub SOTA Supply-Chain & Reusable Gate Suite | All `3/3` workflows strictly 40-char SHA-pinned, run `step-security/harden-runner@aebdcf6156ab6691adf63218240e476564a1ed4c # v2.23.0`, enforce top-level `permissions: {}` + `contents: read`, mirror Gate `[2]` zero-skip (`MIN_UNITTESTS=76`), Gate `[3]` hygiene, and Gate `[13]` `6/6` exact GitHub Actions PURLs + `6/6` exact pinned 40-char workflow SHAs + `19/19` exact normalized `(name, version)` multiset Python pin OSV coverage, scope the reusable gate strictly to owned public `.agents/` files with fail-closed symlinked directory rejection, and pass `zizmor --strict-collection --offline --persona=pedantic .github/workflows/` (`0` findings). |
| `scripts/verify_manifest.py` | Stdlib-only Python 3 **18-gate** governance verifier & sealer | Zero external dependencies. Validates candidate manifest in-memory before writing on `--seal`, auto-embeds 12/12 live `docs/adrs/ADR-*.md` SHA-256 digests, seals canonical root SHA-256, and verifies all **18 gates** (`exit 0` only on `18/18` `[PASS]`; `exit 1` on any defect). |
| `scripts/check.sh` + `Makefile` | Unified 15-step fail-closed verification harness | Executes double `--verify`, zero-skip fail-closed `unittest` (`MIN_UNITTESTS=76`), host hygiene, `ast-grep`, `ruff`, `ty`, `shellcheck`, `gitleaks` (`dir` + `git`), `zizmor --strict-collection --offline .github/workflows/`, `skillevaluator` Tier-1 (`4/4` skills) + keyless Tier-3 strict `evals/evals.json` (`4/4` skills) + local Ollama fail-closed dual-model Tier-2 `similarity-check` (both `nemotron-3.5-embed:8b-q8_0@0.75` and `embeddinggemma-2:740m-mxfp8@0.88` required via `verify_ollama_models`, asserting `selected_count == 4`, `indexed_count == 4`, `skipped_count == 0`, `incomplete_scans == []`, all 4 `severity_counts` keys required as non-negative ints, and `0` medium/high/critical findings via `verify_sim_json` shared with `make skill-eval`), `syft` CycloneDX + Syft-JSON SBOM (`6/6` exact GitHub Actions PURLs & `6/6` exact pinned 40-char workflow SHAs reconciled across workflows, Syft & OSV) + `19/19` exact normalized `(name, version)` `pyproject.toml` Python pins -> `osv-scanner --no-resolve` via `verify_sbom_osv`, temp-staged non-mutating `zensical build --clean --strict` (read-only sandbox safe), and `agy plugin validate --strict --json` with temp cleanup trap and `SHELL := /bin/bash` + `set -euo pipefail` in `Makefile` (`12/15 executed, 3/15 skipped (CI)` when `skillevaluator[tier3]`, Ollama `:11434`, and `agy` CLI are absent in CI). |
| `tests/test_manifest_v2.py` | Stdlib `unittest` suite (`49` tests) | Verifies live `18/18` pass, **31+** isolated temp-directory adversarial mutations (incl. Gate `[07]` ASCII cron/vendor-model/gate-command allowlist/`active_noesis`, Gate `[11]` rogue `ADR-0013` disk-set check, Gate `[15]` SLOC caps, Gate `[16]` UPSTREAM/shell hygiene, Gate `[17]` `orca.yaml` sibling-indentation/3-key/string-type/Orca `1.4.280` block+inline `worktree.sharedDirectories` schema/unknown & duplicate-key rejection), reusable workflow owned-file scoping & symlinked directory fail-closed coverage, Gate `[13]` full Syft-JSON/CycloneDX/OSV/workflow GitHub Actions PURL & pinned 40-char SHA 1:1 bijection reconciliation + exact PEP 503 normalized `(name, version)` multiset Syft/OSV checks, host hygiene unreadable/malformed/missing charter/rule/skill/plugin/sidecar fail-closed coverage, Gate `[12]` missing-model, explicit `incomplete_scans == []`, strict 4-key `severity_counts` & `4/4` `collection_coverage` fail-closed tests, `Makefile` `skill-eval` JSON verification parity, POSIX+Win32 `Makefile` & `HOOKS_JSON_UNREADABLE` parity, `v3.2.x` schema backward compatibility, symlink-safe hygiene tests, Schema v2 SkillSpector baseline checks, and isolated zero-secret `context_manifest_scorecard` validation. |
| `tests/test_plugin_pack_contract.py` | Portable native plugin & `evals.json` contract tests (`5` tests) | Verifies `plugin.json` `v3.3.11`, `8/8` byte parity, `0755` exec bits, opt-in `assertIs(..., False)` `"enabled": false` hooks, `sota-auditor.md` `inheritMcp: false`, packaged `pre_tool_fail_closed.py` fail-closed behavior, `4/4` canonical `agentskills.io` `evals/evals.json` datasets (`>= 10` cases / `>= 2` negatives), and zero-skip local fail-closed live `agy plugin validate --strict --json` / CI Gate `[18]` parity. |
| `tests/test_hooks_and_handoff.py` | Stdlib `unittest` suite (`22` tests) | Verifies `.agents/scripts/pre_tool_fail_closed.py` (real AGY `toolCall` schema, `.ENV` casefold, `args: null`, self-protection, read/write split), `.agents/scripts/cross_session_hooks.py` (workspace symlink containment, full `handoff_packet.schema.json` field-type & `verified_evidence` validation, non-ASCII `cross-session-handoff` skill seal/verify round-trip, mandatory 15 fields + 64-hex `payload_sha256` + rejection dedup + bounded non-blocking `S_ISREG` FIFO/symlink-to-FIFO/directory/oversized & POSIX+Win32 unreadable packet rejection + fail-closed `Stop` hook non-object JSON/empty-stdin & exception guards), `workflows/sota_convergence_audit.py` (Python `3.8+` AST + exit-code checks), `.agents/hooks.json`, `handoff_packet.schema.json`, and all 3 templates. |
| `sgconfig.yml` + `rules/ast-grep/*.yml` | Structural `ast-grep` (`0.51.3`) ban rules (`5` files / `7` rules) | Mechanically bans retiring Nov-30 model slugs, live broker ports, deprecated `McpSseServer`/AutoGen/SK imports, fail-open non-zero hook exits, and unauthenticated `0.0.0.0` Python socket/server binds (`0` findings on clean repo). |
| `workflows/sota_convergence_audit.py` + `workflows/workflow.json` | Reusable AGY `/run-workflow` programmatic audit pipeline (`<= 300` SLOC) | Python `3.8+` compatible `TypeVar` script orchestrating parallel manifest, host hygiene, `ast-grep`, and unit-test checks with explicit exit-code parsing. |
| `scripts/audit_ecosystem_hygiene.py` | Stdlib read-only zero-secret host auditor (`<= 800` SLOC) | Audits live user charter, global skill roots/symlinks/caps (using `.resolve()` before forbidden-path checks), hooks, sidecar permissions, and non-secret `.md` sunset hygiene without opening secret files (`HIGH=0, MEDIUM=0, LOW=0`). |

---

## 2. Two-Level Tamper-Evident Drift Seal & All 18 Manifest Gates

1. **Level 1 — 12/12 ADR File Digests (`adr_governance.adrs[].sha256`):** Every `docs/adrs/ADR-0001..0012.md` file is hashed byte-for-byte via SHA-256 (and checked for exact disk-set equality in Gate `[11]` so rogue `ADR-0013` fails). Any single-byte tamper breaks Gate `[12]`.
2. **Level 2 — Canonical Manifest Root Digest (`integrity.sha256`):** With `integrity.sha256` excluded (retaining `algorithm`, `canonicalization`, and `payload_scope`), the full JSON object—including all 12 ADR hashes—is canonically serialized (`sort_keys=True, separators=(",", ":"), ensure_ascii=False`) as UTF-8 bytes and hashed via SHA-256. Any single-byte manifest tamper breaks Gate `[10]`. Because this hash is unkeyed, it provides **drift-evidence** (external authenticity comes from signed Git commits/tags at human review/merge, never author-loop sealing).

| Gate | Name | Enforced Invariant |
| :--- | :--- | :--- |
| `[01]` | `schema_draft_2020_12` | `$schema == "https://json-schema.org/draft/2020-12/schema"` |
| `[02]` | `schema_validation` | Recursive Draft 2020-12 validation across all 11 blocks (`additionalProperties: false`, `0` errors) |
| `[03]` | `disjoint_L0_L10_layers` | Exact 11 unique layers `L0`–`L10`, `38` mutually exclusive domains, `0` overlaps |
| `[04]` | `zero_retiring_nov30_models_active` | Dot/hyphen/underscore normalized scan (`3[._-]8`, `4[._-]6`, `gemini[-_ ]?4[-_ ]?argon`, `gpt[-_ ]?oss[-_ ]?120b`, `sonnet-4.6`, `opus-4-6`, `argon-high`) across every root block except `deprecations_and_sunsets` |
| `[05]` | `zero_unpinned_placeholders` | Zero unpinned stub/floating tokens across the entire manifest |
| `[06]` | `cross_session_9_routes_complete` | All 9 canonical cross-session routes uniquely present |
| `[07]` | `compounding_7_stages_and_ratchets` | Exact 7 ordered flywheel stages (`1..7`), SkillEvaluator T1/T3 gates, hard anti-bloat ratchets (`24KB` / `20k` / `<=3` project-wide eager MCP / `delete_to_add_policy` / `temporal_invalidation_required`), and semantic `multi_hour_cadence` enforcement (`v3.3.0+`: unique cycle IDs/names, ASCII-only 1–2 digit 5-field cron, vendor-mapped `provider != reviewer_provider`, cross-checked Orca `--extra-agent-args=` allowlist excluding `-p` and `opencode` with repo-relative `--add-dir`, `host_scope` <-> `deployment_state` bijection accepting `active_noesis`/`queued_noesis` for `noesis_remote`, allowlisted `&&`-only `gate_command` banning pipes/wrappers/shell expansion) |
| `[08]` | `security_and_sandbox_invariants` | OS sandbox required (Linux kernel namespaces — zero `bubblewrap` claim on AGY Linux; macOS Seatbelt; Win 11 24H2+ AppContainer), `Deny > Ask > Allow`, resolved absolute deny paths (zero `(~/`), fail-closed hooks, host-verified facts, zero secrets |
| `[09]` | `agy_5_surfaces_7_extensions` | 5 official AGY products, 7 IDE extensions, `agy acp`, standalone IDE `enterprise_supported: false` |
| `[10]` | `sha256_integrity_seal` | Recomputed canonical UTF-8 sorted-key JSON SHA-256 matches `integrity.sha256` |
| `[11]` | `adr_12_bounded_bijection_and_madr4` | Exact 12 ADRs under `docs/adrs/` (`ADR-0001` `META` + 1:1 bijection `ADR-0002`..`ADR-0012` <-> `L0`..`L10`, disk-set equality blocking rogue `ADR-0013`), 7-key YAML frontmatter (`status: accepted`, `date: 2026-11-28`), H1 prefix `# ADR-00XX:`, and all 9 required MADR 4.0 headings in order |
| `[12]` | `adr_files_sha256_parity` | 12/12 `docs/adrs/ADR-*.md` files match recorded `adr_governance.adrs[].sha256` byte-for-byte |
| `[13]` | `clean_install_registry_coverage` | `11/11` layers (`L0`–`L10`) covered across `65` unique pinned clean-install upstream entries (`0` unpinned/floating tags) |
| `[14]` | `saturation_proof_invariants` | `saturation_status == "saturated"`, `zero_self_invention_verified == true`, `unresolved_contradictions == 0`, `unverified_claims == 0`, `adr_count == 12`, `layer_count == 11`, `disjoint_overlap_count == 0`, `clean_install_layers_covered == 11` |
| `[15]` | `repo_hygiene_and_anti_bloat_ratchet` | Explicit non-secret owned-file scans only: `AGENTS.md` `<=45` lines and `<=1,600` chars, every `.agents/skills/*/SKILL.md` valid frontmatter with `name == dir` and `description <= 1,024` chars, every `.agents/rules/*.md` snake_case `trigger:` and `<=24,000B`, `.agents/hooks.json` valid JSON object, `0` unexpanded `(~/` deny rules, and programmatic SLOC caps (thin-adapter hooks `<= 220`, workflow `<= 300`, scoped governance verifiers `audit_ecosystem_hygiene.py <= 800` and `verify_manifest.py <= 2500`) |
| `[16]` | `upstream_registry_and_map_parity` | `UPSTREAM.md` matches `65/65` manifest `clean_install_registry` winner IDs, layers, exact `pinned_version`, `official_url`, and valid SPDX allowlist (`l4_orca_cli == MIT`), all `65/65` `install_command` strings pass `bash -n -c` shell syntax hygiene, and `upstream-map.toml` enforces exact `5/5` bijection with all canonical runtime `.py` files under `scripts/`, `workflows/`, and `.agents/scripts/` |
| `[17]` | `repo_scaffolding_and_portal_integrity` | All required scaffolding & GitHub governance files exist, `scripts/check.sh` is executable, `.gitleaks.toml` valid TOML, `orca.yaml` parsed structurally (PyYAML `SafeLoader` unique-key loader + stdlib sibling-indentation structural parser parity) enforcing all 3 required upstream-parsed lifecycle keys `{setupAgentStartupPolicy, scripts.{setup,archive}}` with valid non-empty string values, strict Orca `1.4.280` `worktree` schema (`sharedDirectories` list of safe relative paths only; unknown nested keys rejected), duplicate-key bans, and `defaultTabs` forbidden, `3/3` workflows strictly 40-char SHA-pinned + `step-security/harden-runner`, and `zensical.toml` resolves `25/25` `nav` docs on disk |
| `[18]` | `agy_practice_plugin_and_zero_wrapper_contract` | `plugins/agy-sota-practice/plugin.json` (`v3.3.11`) conforms strictly to `v1/plugin.json` schema, `0` shadow files (`hooks/hooks.json`, `commands/`, `rules/AGENTS.md`), opt-in `"enabled": false` root `hooks.json` with `0755` scripts, `2` progressive rules, `3` skills + validated canonical `evals/evals.json` datasets (`>= 10` cases / `>= 1` negative), `2` scoped subagents (`adr-steward` pure read-only, `sota-auditor` sandboxed verifier with `inheritMcp: false`), `8/8` SHA-256 byte-parity synced files, `0` banned meta-harness wrappers in configs, `0` path leaks (including `evals.json`), and `docs/agy-harness-frameworks-and-full-landscape.md` wired in `zensical.toml` `nav` |

---

## 3. Sealed 12/12 Repository ADR SHA-256 Ledger

| ID | Layer | Owner | Repository File | Bytes | Verified File SHA-256 |
| :--- | :--- | :--- | :--- | ---: | :--- |
| `ADR-0001` | `META` | `sota-ecosystem` | [`docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md`](adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md) | `11,329` | `3e096e73a463c17f394fad96fc08e82eb8db57833184c01bf91d89834a753a6f` |
| `ADR-0002` | `L0` | `cross-session` | [`docs/adrs/ADR-0002-L0-execution-isolation-and-sandboxes.md`](adrs/ADR-0002-L0-execution-isolation-and-sandboxes.md) | `9,596` | `eea25aa7f4b473565194aa614f92f8608c9f09d34f0104c7c0341f255cf62972` |
| `ADR-0003` | `L1` | `changelogs` | [`docs/adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md`](adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md) | `16,879` | `0e726e4c1f2564b8bd5b43d78ef1f9a13dbac34dc6544ad0f9cde8053fd7ab4b` |
| `ADR-0004` | `L2` | `changelogs` | [`docs/adrs/ADR-0004-L2-multi-surface-agy-harness-and-acp.md`](adrs/ADR-0004-L2-multi-surface-agy-harness-and-acp.md) | `15,977` | `ea1340fcd978d72f62af006633e5d03adc4736cf8d0fbd1f19abc7da08c1500e` |
| `ADR-0005` | `L3` | `cross-session` | [`docs/adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md`](adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md) | `10,604` | `96f5b7a7f197fd9764756d6731c6c3c5bf7fc5c6acfd535ce4070495d8ff16a8` |
| `ADR-0006` | `L4` | `cross-session` | [`docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md`](adrs/ADR-0006-L4-cross-session-and-federated-messaging.md) | `15,636` | `c6ca965613b7b109730d51bf444099983333d6eb00827390ec6f448e90f4a7d2` |
| `ADR-0007` | `L5` | `cross-session` | [`docs/adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md`](adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md) | `12,895` | `ffb82f3329c7eef06a93dfe71d918914521f8d79e5778082ee053e699b1d45e5` |
| `ADR-0008` | `L6` | `cross-session` | [`docs/adrs/ADR-0008-L6-durable-cloud-workflows-and-frameworks.md`](adrs/ADR-0008-L6-durable-cloud-workflows-and-frameworks.md) | `13,385` | `7aeab1194c70ab3f6a5b5645e3ac610a4aae872a617a5c4f38c71372870a2287` |
| `ADR-0009` | `L7` | `sota-ecosystem` | [`docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md`](adrs/ADR-0009-L7-tri-layer-compounding-memory.md) | `16,738` | `cd19e0a5160d4c1e085f2caacce688de942e9be15097e6d7de9b5db673c310ee` |
| `ADR-0010` | `L8` | `best-practices` | [`docs/adrs/ADR-0010-L8-deterministic-security-and-fail-closed-gates.md`](adrs/ADR-0010-L8-deterministic-security-and-fail-closed-gates.md) | `16,829` | `e62621cd80aed5fe6a0a72f45ec327ac8eeee8bb8ebf4884712d9d70d5bd1844` |
| `ADR-0011` | `L9` | `sota-ecosystem` | [`docs/adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md`](adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md) | `14,927` | `6e1ee24d9822b07f233c6d135ea5a78d05e877d166ac0faefcf6807ced58ad19` |
| `ADR-0012` | `L10` | `best-practices` | [`docs/adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md`](adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md) | `15,474` | `6f5fdbf797b19a09516580e05a0ff90cde82a37d862e9212ec8a3dc896ea6e42` |

---

## 4. Verbatim 15-Step Unified Verification Evidence (`v3.3.11`)

Executed live via `bash scripts/check.sh` from the repository root on `2026-11-29`:

```text
=== [1/15] python3 scripts/verify_manifest.py --verify (Run 1 & Run 2 identical) ===
Manifest  : <repo-root>/manifest/compounding_manifest.v2.json
Schema    : <repo-root>/manifest/compounding_manifest.v2.schema.json
Repo Root : <repo-root>
[01][PASS] schema_draft_2020_12: https://json-schema.org/draft/2020-12/schema
[02][PASS] schema_validation: 0 errors
[03][PASS] disjoint_L0_L10_layers: 11 unique layers L0-L10, 38 exclusive domains, 0 overlaps
[04][PASS] zero_retiring_nov30_models_active: 0 retiring Nov 30, 2026 models in active slots (dot/hyphen/underscore normalized)
[05][PASS] zero_unpinned_placeholders: 0 TBD/TODO/FIXME/XXX/PLACEHOLDER/latest tokens across entire manifest
[06][PASS] cross_session_9_routes_complete: All 9 canonical cross-session routes present uniquely
[07][PASS] compounding_7_stages_and_ratchets: 7 stages (1..7), promotion gates (T1>=70/0 HIGH+CRIT, T3>=0.50/lift>=0.05), ratchets (24KB/20k/<=3 eager/delete-to-add), multi_hour_cadence (6 cycles, cross-vendor/cron/allowlist/host-scope verified)
[08][PASS] security_and_sandbox_invariants: OS sandbox required (Linux namespaces/macOS Seatbelt/Win AppContainer), Deny>Ask>Allow, resolved deny paths, fail-closed hooks, host-verified facts, zero secrets
[09][PASS] agy_5_surfaces_7_extensions: 5 AGY products, 7 IDE extensions, `agy acp`, standalone IDE enterprise_supported=false
[10][PASS] sha256_integrity_seal: verified (125678 canonical bytes) sha256=968df49ced287db11d391f43af532c83235b0511a5c4c9e6166b363c52b11fdc
[11][PASS] adr_12_bounded_bijection_and_madr4: 12/12 bounded MADR 4.0.0 ADRs (ADR-0001 META + ADR-0002..0012 <-> L0..L10), frontmatter & 9 headings verified
[12][PASS] adr_files_sha256_parity: 12/12 ADR markdown files verified byte-for-byte SHA-256 parity
[13][PASS] clean_install_registry_coverage: 11/11 layers (L0-L10) covered across 65 pinned clean-install upstream entries (0 unpinned/latest)
[14][PASS] saturation_proof_invariants: saturation_status='saturated', zero_self_invention_verified=true, 0 contradictions, 0 unverified claims, 12/12 ADRs, 11/11 layers, 0 overlaps
[15][PASS] repo_hygiene_and_anti_bloat_ratchet: AGENTS.md (11L/1424c), 1 skill(s) <=1024c, 1 rule(s) snake_case <=24KB, .agents/hooks.json valid, 0 tilde deny rules (5 owned JSONs), SLOC ok (pre_tool_fail_closed.py=202/220, cross_session_hooks.py=213/220, sota_convergence_audit.py=287/300, audit_ecosystem_hygiene.py=791/800, verify_manifest.py=2489/2500)
[16][PASS] upstream_registry_and_map_parity: UPSTREAM.md 65/65 manifest winners (SPDX + HTTPS verified); upstream-map.toml 5/5 runtime .py adapters exact 1:1 bijection
[17][PASS] repo_scaffolding_and_portal_integrity: 17/17 repo scaffolding & GitHub governance files present, scripts/check.sh executable, .gitleaks.toml valid, orca.yaml clean (no defaultTabs), 3/3 workflows 40-char SHA-pinned + harden-runner, zensical.toml 25/25 nav docs verified
[18][PASS] agy_practice_plugin_and_zero_wrapper_contract: plugins/agy-sota-practice valid (2 rules, 3 skills, 2 least-privilege agents, 2 opt-in disabled hook groups, 8/8 byte-parity synced files, 0 shadow files, 0 banned wrappers, full-landscape guide wired in zensical.toml)
CHECKS    : 18/18 passed
RESULT    : VERIFIED PASS

=== [2/15] python3 -m unittest discover -s tests -v ===
Ran 76 tests (76 passed, 0 skipped enforced fail-closed locally & in CI with MIN_UNITTESTS=76 and 100% macOS + Windows NTFS parity — 22 hook/handoff/workflow + 49 manifest/hygiene/CI-parity + 5 plugin/evals contract)

=== [3/15] python3 scripts/audit_ecosystem_hygiene.py --json --strict ===
schema_version: 1.1.0 | status: PASS | HIGH=0, MEDIUM=0, LOW=0 | total_findings=0 | incomplete_coverage=false | secrets_accessed=false | native_sandbox_assumed=true

=== [4/15]–[9/15] AST, Static, Shell, Secret & Actions Security Gates ===
ast-grep scan && ast-grep scan --no-ignore hidden    -> exit 0 | 0 findings across 5 rule files
ruff check . && ruff format --check .                -> All checks passed!
ty check (ty 0.0.112)                                -> All checks passed!
shellcheck scripts/*.sh (shellcheck 0.11.0)          -> exit 0 | 0 findings
gitleaks dir --redact . && gitleaks git --redact .   -> no leaks found (0 secrets)
zizmor --strict-collection --offline .github/workflows/ (zizmor 1.33.1) -> No findings to report. Good job! (3/3 workflows audited)

=== [10/15]–[15/15] SkillEvaluator Tiers 1–3, Syft + OSV, Zensical & AGY Plugin Validate ===
skillevaluator tier1 (4/4 skills, --no-llm)          -> exit 0 | Grade A across all 4 skills (0 quality warnings) | 0 HIGH/CRIT
skillevaluator tier3 validate --strict (4/4 skills)  -> exit 0 | 0 errors, 0 warnings, sufficient=True (10 cases / 2 negatives each)
skillevaluator similarity-check (local Ollama nemotron-3.5-embed:8b-q8_0@0.75 + embeddinggemma-2:740m-mxfp8@0.88, both required fail-closed) -> exit 0 | PASS (4/4 skills selected/indexed, 0 medium/high/critical findings)
syft dir:. + syft file:requirements.txt (1.57.2) + osv-scanner scan source --no-resolve (2.7.1) -> 13 GitHub SBOM components -> 6/6 exact GitHub Actions PURLs (6/6 exact pinned 40-char workflow SHAs) + 19/19 pyproject.toml Python pins scanned | 0 vulnerabilities
zensical build --clean --strict (0.1.4, temp-staged) -> 0 errors | 26 HTML pages generated (RO-sandbox safe)
agy plugin validate --strict --json plugins/agy-sota-practice -> exit 0 | findings: [] (0 errors, 0 warnings; 12/15 executed + 3/15 skipped in keyless CI)
```

---

## 5. Drift-Free Maintenance Commands

```bash
# Sync canonical .agents/ and workflows/ artifacts into plugins/agy-sota-practice/
make sync-plugin

# Run the complete 15-step fail-closed verification harness (or `make check`)
bash scripts/check.sh

# Read-only CI verification (must pass 18/18 and exit 0)
python3 scripts/verify_manifest.py --verify

# Re-seal after authorized ADR or upstream pin updates (embeds 12 ADR hashes + root seal + verifies 18/18)
make seal
```
