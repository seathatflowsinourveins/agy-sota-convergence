# Compounding Convergence Manifest `v3.4.6` — Operational & Verification Guide

- **As of:** `2026-12-12` (`Item 144` Bounded In-Place MADR 4.0.0 ADR Replacement [`ADR-0003`/`0004`/`0006`/`0010`/`0011`/`0012`], `dispatch.md` & Offline Fixture Reconciliation, PR `#79` R2 `NB-1` CLI Decoy-Rejection Test, and `Item 413` Doc/Expiry Cleanup — building on PR `#78` Item `411` P2 Follow-Ups & Layer-A Cooldown Wave 4 `9509b249` [`2026-12-11T19:46Z`, `0` yanks]: GitHub Actions `harden-runner v2.24.0` [`a0aec960...`], `setup-uv v10.4.2` [`36300bab...`] strictly paired with `uv 0.13.12`, `mise 2026.12.3`, `shellcheck 0.12.0`, `ty 1.1.0`, `zensical 0.1.5`, `promptfoo 0.127.0`, `marimo 0.26.1`, `pydantic-ai 2.78.0` [remains the cooled pin; `2.79.0` cleared its `2026-12-11T21:58Z` cooldown awaiting a future wave bump; `2.81.0` observed on PyPI], deferred refs `google-adk 2.16.0`/`langgraph 1.2.25`; per-machine upstream-stable interactive harnesses under `ADR-0004`/`ADR-0006`: `codex 0.175.0` [`0.177.3` Mac live, `gpt-6.3-astra` Standard service], `claude-code 2.1.337` [`2.1.341` Mac live], `gemini-cli 0.72.0`; Mac Orca `v1.4.304` & split Windows `1.4.295`/`1.4.285` vs `1.4.302` dispatch reconciliation [`4bc25c26`], `2026-12-10` Wave 4 Bounded MADR 4.0.0 ADR Revisions, `2026-12-09` Lockfiles-7d / Harnesses-Upstream-Stable-Per-Machine & Tier-0 rule, `2026-12-08` Harbor retirement / Wave 2 cooldown, and Lean Layer-A V1 `v1.0.0-20261206` [`5cbcf62d`])
- **Manifest Version:** `3.4.6` (`schema_version`: `2.3.0`, JSON Schema Draft 2020-12 strict)
- **Architecture Doctrine:** `upstream_only_zero_self_invention` (`strict_ratchet_fail_closed`)
- **Saturation Status:** `saturated` (`0` unresolved contradictions, `0` unverified claims, `111` tracked repository files reconciled 1:1 with `saturation_proof.research_corpus_files`, `12/12` MADR 4.0.0 ADRs sealed under `docs/adrs/` with disk-set equality in Gate `[11]` under the Living ADR Amendment Rule, `11/11` disjoint `L0`–`L10` layers with `38` exclusive domains and `0` overlaps, `12/12` symmetric upstream-cited `runtime_convergence_rationale` decisions separating adopted/deferred standalone peer harnesses [`pi` v1.7.0 vs `opencode` v2.4.3 vs `oh-my-pi` v19.4.1 vs `Hermes Agent` v0.23.5, `Goose`, `Cline`, `Cursor`] from banned CLI wrapper daemons [`OMC`/`OMX`/`OMO`/`Ruflo`], `37/37` live-verified consumer-backed clean-install pins synchronized 1:1 with `UPSTREAM.md` [exact version/URL/SPDX + `bash -n -c` hygiene in Gate `[16]`], `9/9` runtime `.py` adapters mapped 1:1 in `upstream-map.toml`, semantically enforced `compounding_flywheel.multi_hour_cadence` across `6` declared native Orca automation cycles [2026-12-05: at 07:50 UTC the WSL owner confirmed enabled headless definitions `f0fcdd87` (#6 parity) and `ad014647` (#5 heavy evaluation). At 00:45 UTC the headless IDs were `584a256a` and `d3669337`, the native-Windows copies were disabled, and no Mac automation had the `4` declared Mac cycle names] alongside structural PyYAML/stdlib sibling-indentation-enforced 3/3 required lifecycle-key/type, optional Orca `1.4.285` `worktree.sharedDirectories` block/inline allowlist & duplicate-key-checked `orca.yaml` [`setupAgentStartupPolicy`, `scripts.setup`, `scripts.archive`], `25`-file zero-wrapper native AGY Practice Plugin Pack (`plugins/agy-sota-practice/` `v3.4.0`, `8/8` byte-parity synced, `3/3` plugin + `1/1` repo canonical `agentskills.io` `evals/evals.json` datasets, `agy plugin validate --strict --json` `0` findings), `2/2` 40-char SHA-pinned + `harden-runner v2.24.0` + `zensical==0.1.5` tracked GitHub Actions workflows, with the convergence workflow calling the canonical SHA-pinned `native-agent-stack/.github/.github/workflows/reusable-agy-sota-practice.yml` and running `prek run actionlint --all-files`, and both passing `zizmor --strict-collection --offline --persona=pedantic`, `18/18` automated manifest gates passing, zero-skip stdlib unit/contract/mutation/scorecard suite (`MIN_UNITTESTS=109` in Gate `[2]` and CI, including Layer-A registry prune + `actionlint`-via-`prek` pass/fail controls + PR `#65` Gate 11/hosted-workflow regression gates + offline V1.1 template/consumer fixture `tests/test_v11_templates_and_consumers.py` alongside `v3.4.3` historical baseline of eight global skills recorded on December 2 and reconciled to `9/9` on December 5), zero-secret AGY customization audit `PASS` on macOS hosts, live `skillevaluator[tier2,tier3]==1.3.1` Tier-1 `4/4` skills + keyless Tier-3 strict `evals/evals.json` (`4/4` `sufficient=True`) + live local Ollama fail-closed dual-model Tier-2 `similarity-check` PASS, live non-mutating temp-staged `zensical==0.1.5` strict portal build, live `ast-grep` + `shellcheck` + `ruff` + `ty` + `gitleaks` (`dir` + `git`) + `zizmor --strict-collection` + `prek run actionlint --all-files` + `syft` CycloneDX + Syft-JSON SBOM (`7/7` exact GitHub Actions PURLs & `7/7` exact pinned 40-char workflow SHAs verified against `SEALED_ACTION_PINS` across workflows, Syft & OSV + `14/14` exact normalized `(name, version)` `pyproject.toml` Python pins) -> `osv-scanner --no-resolve` (`0` CVEs) passing via `bash scripts/check.sh` `15/15` local)
- **Installed global skills, December 5:** `6/9` external skills and `3/9` bundled Orca stubs (`orca-cli`, `orchestration` and `orca-computer-use`) matched pinned Git objects. The December 5 installed Tier 1 run used SkillEvaluator `1.2.1`, SkillSpector `2.13.6` and `--no-llm`. Seven of nine globals passed. `security-audit` and `systematic-debugging` were incomplete. All three installed AGY practice skills and both tested off-repo Mac skills (`local-rag-ingest` and `noesis-orca-dispatch`) passed. The other three off-repo skills and the repo-local audit skill were outside this run. With the five reviewed fingerprints, SkillSpector generated 12 raw findings for `security-audit` and five for `systematic-debugging`, with zero visible in either scan. It fully inspected 16/20 and 5/6 files respectively. Both SkillEvaluator Tier 1 runs still exited 1 (`incomplete`). [Object IDs and pinned sources](adrs/ADR-0009-L7-tri-layer-compounding-memory.md#more-information)
- **Tamper-Evident Root SHA-256 Seal (Current, 2026-12-12 Item 144 Constitutional MADR 4.0.0 Replacement, `dispatch.md` & Offline Fixtures, PR #79 `NB-1` & `Item 413` Cleanup):** `sha256=ffda3907667df4c3ce6301de96e01348b869ab054cbc6fac258aae30d69c0007` over `179,341` canonical bytes (`111` tracked repository files, `37/37` consumer-backed pins, `9/9` runtime `.py` adapters in `upstream-map.toml`, `14/14` `pyproject.toml` Python pins; distinct from PR #79 / Item 411's `fb98242d...` snapshot, PR #78's `7085f0a1...` Wave 4 snapshot, PR #77's `3bdf2797...` Mac Orca `v1.4.304` snapshot, PR #76's `a536eae9...` Wave 4 bounded-ADR snapshot, PR #75's `3c2fa126...` cross-plane harness-versions snapshot, PR #74's `311c2a68...` Harbor-retirement/cooldown snapshot, PR #73's `0b9296b5...` Wave 2 snapshot, PR #72's `c34b244d...` Mac Orca `v1.4.297` snapshot, PR #71's `a80851ad...` Cross-Plane SOTA Charter snapshot, PR #70's `ad8fb480...` `ty` `0.0.114` snapshot, PR #69's `0456393f...` Orca `v1.4.295` snapshot, PR #67's `aa120cca...` V1.1 snapshot, V1 tag `v1.0.0-20261206` / PR #66's `31273169...` snapshot, PR #64's `904faf35...` snapshot on signed `5cbcf62d`, PR #63's `94a7915e...` snapshot on signed `dd89ca6f`, PR #62's `4a50d184...` snapshot in Section 4.1, and the historical `51428f5a` log in Section 4.2, which sealed `179,560` canonical bytes with `ded271723243ae1db6f82fe1868b7adb15a6f41b77cfeb747d53c81b225a271e`, `8/8` adapters, and `166/166` tests). Recomputed deterministically by `make seal` (`scripts/verify_manifest.py --seal`, verified in-memory before writing) and checked byte-for-byte in Gate `[10]` (`integrity.sha256` inside `manifest/compounding_manifest.v2.json`). Note: unkeyed SHA-256 sealing provides **deterministic drift-evidence**, not cryptographic authenticity (which derives from signed Git commits/tags at human merge).

---

## 1. Repository Governance Pack Inventory

| Path | Role | Verification Contract |
| :--- | :--- | :--- |
| `manifest/compounding_manifest.v2.schema.json` | Strict Draft 2020-12 JSON Schema (`2.3.0`) | Enforces `additionalProperties: false` across all **11** required top-level blocks plus the optional backward-compatible **`runtime_convergence_rationale`** block (`metadata`, `surfaces`, `layers`, `cross_session_routing`, `compounding_flywheel`, `deprecations_and_sunsets`, `security_invariants`, `adr_governance`, `clean_install_registry`, `saturation_proof`, `runtime_convergence_rationale`, `integrity`). |
| `manifest/compounding_manifest.v2.json` | Canonical sealed manifest (`v3.4.6`) | Single machine-readable source of truth binding 5 AGY products / 7 IDE extensions, 11 disjoint layers (`38` domains), 9 cross-session routes + 15-field `handoff_packet`, 7-stage compounding flywheel + strictly-typed `multi_hour_cadence` (`6` declared native Orca cycles; 2026-12-05 readback: `#5`/`#6` enabled on the headless Noesis-WSL-SOTA runtime, no Mac automation with the `4` declared Mac cycle names), 11 sunsets + 4 doc drifts, fail-closed security invariants, **12/12 repo ADR SHA-256 hashes**, **37 pinned consumer-backed clean-install entries**, **12 symmetric upstream-cited `runtime_convergence_rationale` decisions**, and **7-criterion saturation proof** across all `111` tracked files. |
| `plugins/agy-sota-practice/` | Distributable zero-wrapper native AGY Practice Plugin Pack (`v3.4.0`, `25` files) | Conforms to `https://antigravity.google/schemas/v1/plugin.json` (`0` errors / `0` warnings on `agy plugin validate --strict --json`), `2` progressive rules (`0` `rules/AGENTS.md`), `3` Grade-A skills with canonical `evals/evals.json` datasets (`13` cases for cross-session-handoff, `10` for each other skill, `2` negatives per skill), `2` least-privilege subagents (`adr-steward` pure read-only, `sota-auditor` sandboxed verifier with `inheritMcp: false`), opt-in `"enabled": false` root `hooks.json`, and `8/8` SHA-256 byte-parity synced scripts/workflows/templates (`make sync-plugin`). |
| `UPSTREAM.md` + `upstream-map.toml` | Upstream Provenance & Adapter Bijection | `UPSTREAM.md` records 100% (`37/37`) of manifest winners with exact version/URL/SPDX parity (`l4_orca_cli` `MIT`, `l4_bifrost_gateway` single owner `L4`, `l8_actionlint` `1.7.12` `MIT`, `l5_mcp_ts_sdk` `@modelcontextprotocol/{server,client}@2.4.0` `Apache-2.0`); `upstream-map.toml` enforces exact `9/9` bijection across every canonical runtime `.py` file (`scripts/`, `workflows/`, `.agents/scripts/`, `plugins/agy-sota-practice/skills/`). |
| `.github/` (`CODEOWNERS`, `dependabot.yml`, `pull_request_template.md`, 2 tracked workflows) | GitHub SOTA Supply-Chain & Canonical Reusable Gate Suite | Both tracked workflows pin actions to 40-character SHAs and run `step-security/harden-runner@a0aec960f8e7f7f2a0335a089fb53d28a4bedeab # v2.24.0`. The docs workflow builds the strict portal. The convergence workflow calls one external reusable workflow, `native-agent-stack/.github/.github/workflows/reusable-agy-sota-practice.yml@ab9cf32a1081102b7b3c17c1c2801b690f06ba6a`, runs `prek run actionlint --all-files`, and mirrors Gate `[2]` zero-skip (`MIN_UNITTESTS=109`), Gate `[3]` hygiene, and Gate `[13]` `SEALED_ACTION_PINS` + `7/7` exact GitHub Actions PURLs + `7/7` exact pinned 40-char workflow SHAs + `14/14` exact normalized `(name, version)` multiset Python pin OSV coverage. Both tracked workflows restrict permissions and pass `zizmor --strict-collection --offline --persona=pedantic .github/workflows/` (`0` findings). |
| `scripts/verify_manifest.py` | Stdlib-only Python 3 **18-gate** governance verifier & sealer | Zero external dependencies. Validates candidate manifest in-memory before writing on `--seal`, auto-embeds 12/12 live `docs/adrs/ADR-*.md` SHA-256 digests, seals canonical root SHA-256, and verifies all **18 gates** (`exit 0` only on `18/18` `[PASS]`; `exit 1` on any defect). |
| `scripts/check.sh` + `Makefile` | Unified 15-step fail-closed verification harness | Executes double `--verify`, zero-skip fail-closed `unittest` (`MIN_UNITTESTS=109`), host hygiene, `ast-grep`, `ruff`, `ty`, `shellcheck`, `gitleaks` (`dir` + `git`), `zizmor --strict-collection --offline .github/workflows/` + `prek run actionlint --all-files`, `skillevaluator` Tier-1 (`4/4` skills) + keyless Tier-3 strict `evals/evals.json` (`4/4` skills) + local Ollama fail-closed dual-model Tier-2 `similarity-check`, `syft` CycloneDX + Syft-JSON SBOM (`SEALED_ACTION_PINS` + `7/7` exact GitHub Actions PURLs & `7/7` exact pinned 40-char workflow SHAs) + `14/14` exact normalized `(name, version)` `pyproject.toml` Python pins -> `osv-scanner --no-resolve` via `verify_sbom_osv`, temp-staged non-mutating `zensical build --clean --strict`, and `agy plugin validate --strict --json` ([CI-mode skip conditions and the pinned Tier 3 probe](github-sota-workflows.md#local-parity-verification)). |
| `tests/test_manifest_v2.py` | Stdlib `unittest` suite (`113` tests) | Verifies live `18/18` pass, **40+** isolated temp-directory adversarial mutations, Layer-A registry prune & `actionlint`-via-`prek` passing/failing controls, hosted skill inventory evaluator contracts (`TestEvaluateSkills`), reusable workflow owned-file scoping, Gate `[13]` full Syft/OSV/workflow SHA reconciliation, host hygiene fail-closed checks, storage preflight, upstream lifecycle checks, and isolated zero-secret `context_manifest_scorecard` validation. |
| `tests/test_plugin_pack_contract.py` | Portable native plugin & `evals.json` contract tests (`8` tests) | Verifies `plugin.json` `v3.4.0`, `8/8` byte parity, `0755` exec bits, opt-in `assertIs(..., False)` `"enabled": false` hooks, `sota-auditor.md` `inheritMcp: false`, agent tool allowlist (`read_file`, zero `view_file`), scalar `SKILL.md` metadata, strict `zizmor`/`gitleaks dir` skill/eval commands, packaged `pre_tool_fail_closed.py` fail-closed behavior, `4/4` canonical `agentskills.io` `evals/evals.json` datasets (`>= 10` cases / `>= 2` negatives), and zero-skip local fail-closed live `agy plugin validate --strict --json` / CI Gate `[18]` parity. |
| `tests/test_dispatch_route.py` | Dispatch contract tests (`47` tests) | Runs the documented shell commands and exercises admission against simulated native and gateway bindings, terminal release and certified exit, duplicate callbacks against a create-only Git ref, plus offline synthetic fixtures covering folder workspace selectors, usage-reader attribution, unused pools, POSIX/Windows claim-directory checks, alternate-window fit, scrubbed process environments, non-`ok` sign-out reading holds (carrying `usageMetadata.signedOutAt` on active and inactive accounts), and `origin: probe` catalog vs. live usage-meter freshness. |
| `tests/test_hooks_and_handoff.py` | Stdlib `unittest` suite (`40` tests) | Verifies `.agents/scripts/pre_tool_fail_closed.py` (real AGY `toolCall` schema, `.ENV` casefold, `args: null`, `orca mcp env` block / `orca worktree ps` allow, self-protection, read/write split), `.agents/scripts/cross_session_hooks.py` (workspace symlink containment, full `handoff_packet.schema.json` field-type & `verified_evidence` validation, non-ASCII `cross-session-handoff` skill seal/verify round-trip, `seal_checkpoint.py` publication and `--verify` binding each `completed_artifacts` path to its current SHA-256 (valid empty, missing, stale, unreadable, redirected, protected, decoy-symlink CLI rejection vs. opened-entry verdict negative control, legacy and tampered cases), mandatory 15 fields + 64-hex `payload_sha256` + rejection dedup + bounded non-blocking `S_ISREG` FIFO/symlink-to-FIFO/directory/oversized & POSIX+Win32 unreadable packet rejection + fail-closed `Stop` hook non-object JSON/empty-stdin & exception guards), `workflows/sota_convergence_audit.py` (Python `3.8+` AST + exit-code checks), `.agents/hooks.json` (superset modern+MCP+legacy IDE matcher), `handoff_packet.schema.json`, and all 3 templates (absolute sandbox deny paths). |
| `sgconfig.yml` + `rules/ast-grep/*.yml` | Structural `ast-grep` (`0.51.3`) ban rules (`5` files / `7` rules) | Mechanically bans retiring Nov-30 model slugs, live broker ports, deprecated `McpSseServer`/AutoGen/SK imports, fail-open non-zero hook exits, and unauthenticated `0.0.0.0` Python socket/server binds (`0` findings on clean repo). |
| `workflows/sota_convergence_audit.py` + `workflows/workflow.json` | Packaged AGY audit workflow (`<= 300` SLOC) | The descriptor and Python entry point match their packaged copies byte for byte. Tests check Python 3.8 syntax and exit-code handling. On December 3, 2026, native `run_workflow` on Apple Silicon `agy 1.5.22` acknowledged the entry in a temporary workspace plugin without emitting a phase, gate result, audit summary or child exit code. Gate counts remain unmeasured. Run `bash scripts/check.sh` from the repository root. [ADR-0005, decision D8](adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md#consequences) |
| `scripts/audit_ecosystem_hygiene.py` | Stdlib read-only zero-secret host auditor (`<= 800` SLOC) | Audits live user charter, global skill roots/symlinks/caps (using `.resolve()` before forbidden-path checks), hooks, sidecar permissions, and non-secret `.md` sunset hygiene without opening secret files (`HIGH=0, MEDIUM=0, LOW=0`). It also loads `scripts/wsl_storage.py` to check its own worktree, Git directory and common Git directory as hot storage. |
| `scripts/wsl_storage.py` | Stdlib read-only storage preflight | Classifies `--repo`/`--hot`, `--scratch` and declared `--cold` paths by their covering mount in `/proc/self/mountinfo` after symlink resolution. Hot paths refuse DrvFs/9p and tmpfs, scratch refuses DrvFs/9p, and a declared cold backup is accepted on any filesystem but never as hot storage. Exit `0` accepted, `1` refused, `3` unknown; hosts without mountinfo report not applicable. |
| `scripts/evaluate_skills.py` | Hosted 10-skill Tier 1/2 inventory runner | Stages the `4` repo skills and `6` pinned ADR-0009 upstream trees (failing closed on empty repo-skill args, missing `skillevaluator`/`skillspector` CLIs, or unreachable `127.0.0.1:18085` `bge-small` server), enforces `total_skipped == 0` and zero high/critical findings while preserving the two documented incomplete Tier 1 scans (`security-audit` `15/20`, `systematic-debugging` `4/6`), emits bounded stderr diagnostics on failure, and logs Tier 2 medium matches. |

---

## 2. Two-Level Tamper-Evident Drift Seal & All 18 Manifest Gates

1. **Level 1 — 12/12 ADR File Digests (`adr_governance.adrs[].sha256`):** Every `docs/adrs/ADR-0001..0012.md` file is hashed byte-for-byte via SHA-256 (and checked for exact disk-set equality in Gate `[11]` so rogue `ADR-0013` fails). Any single-byte tamper breaks Gate `[12]`.
2. **Level 2 — Canonical Manifest Root Digest (`integrity.sha256`):** With `integrity.sha256` excluded (retaining `algorithm`, `canonicalization`, and `payload_scope`), the full JSON object—including all 12 ADR hashes—is canonically serialized (`sort_keys=True, separators=(",", ":"), ensure_ascii=False`) as UTF-8 bytes and hashed via SHA-256. Any single-byte manifest tamper breaks Gate `[10]`. Because this hash is unkeyed, it provides **drift-evidence** (external authenticity comes from signed Git commits/tags at human review/merge, never author-loop sealing).

| Gate | Name | Enforced Invariant |
| :--- | :--- | :--- |
| `[01]` | `schema_draft_2020_12` | `$schema == "https://json-schema.org/draft/2020-12/schema"` |
| `[02]` | `schema_validation` | Recursive Draft 2020-12 validation across all 11 required blocks plus optional `runtime_convergence_rationale` (`additionalProperties: false`, `0` errors) |
| `[03]` | `disjoint_L0_L10_layers` | Exact 11 unique layers `L0`–`L10`, `38` mutually exclusive domains, `0` overlaps |
| `[04]` | `zero_retiring_nov30_models_active` | Dot/hyphen/underscore normalized scan (`3[._-]8`, `4[._-]6`, `gemini[-_ ]?4[-_ ]?argon`, `gpt[-_ ]?oss[-_ ]?120b`, `sonnet-4.6`, `opus-4-6`, `argon-high`, the Argon Orchestrator slug and display name, and underscore-suffixed model names) across every root block except `deprecations_and_sunsets` |
| `[05]` | `zero_unpinned_placeholders` | Zero unpinned stub/floating tokens across the entire manifest |
| `[06]` | `cross_session_9_routes_complete` | All 9 canonical cross-session routes uniquely present |
| `[07]` | `compounding_7_stages_and_ratchets` | Exact 7 ordered flywheel stages (`1..7`), SkillEvaluator T1/T3 gates, hard anti-bloat ratchets (`24KB` / `20k` / `<=3` project-wide eager MCP / `delete_to_add_policy` / `temporal_invalidation_required`), and semantic `multi_hour_cadence` enforcement (`v3.3.0+`: unique cycle IDs/names, ASCII-only 1–2 digit 5-field cron, vendor-mapped `provider != reviewer_provider`, cross-checked Orca `--extra-agent-args=` allowlist excluding `-p` and `opencode` with repo-relative `--add-dir`, `host_scope` <-> `deployment_state` bijection accepting `active_noesis`/`queued_noesis` for `noesis_remote`, allowlisted `&&`-only `gate_command` banning pipes/wrappers/shell expansion) |
| `[08]` | `security_and_sandbox_invariants` | OS sandbox required (Linux kernel namespaces — zero `bubblewrap` claim on AGY Linux; macOS Seatbelt; Win 11 24H2+ AppContainer), `Deny > Ask > Allow`, resolved absolute deny paths (zero `(~/`), fail-closed hooks, host-verified facts, zero secrets |
| `[09]` | `agy_5_surfaces_7_extensions` | 5 official AGY products, 7 IDE extensions, `agy acp`, standalone IDE `enterprise_supported: false` |
| `[10]` | `sha256_integrity_seal` | Recomputed canonical UTF-8 sorted-key JSON SHA-256 matches `integrity.sha256` |
| `[11]` | `adr_12_bounded_bijection_and_madr4` | Exact 12 ADRs under `docs/adrs/` (`ADR-0001` `META` + 1:1 bijection `ADR-0002`..`ADR-0012` <-> `L0`..`L10`, disk-set equality blocking rogue `ADR-0013`), 7-key YAML frontmatter (`status: accepted`, frontmatter `date` matching each manifest `adr_governance.adrs[].date` entry), H1 prefix `# ADR-00XX:`, and all 9 required MADR 4.0 headings in order |
| `[12]` | `adr_files_sha256_parity` | 12/12 `docs/adrs/ADR-*.md` files match recorded `adr_governance.adrs[].sha256` byte-for-byte |
| `[13]` | `clean_install_registry_coverage` | `11/11` layers (`L0`–`L10`) covered across `37` unique pinned consumer-backed clean-install upstream entries (`0` unpinned/floating tags) |
| `[14]` | `saturation_proof_invariants` | `saturation_status == "saturated"`, `zero_self_invention_verified == true`, `unresolved_contradictions == 0`, `unverified_claims == 0`, `adr_count == 12`, `layer_count == 11`, `disjoint_overlap_count == 0`, `clean_install_layers_covered == 11`, plus `v3.4.0+` `runtime_convergence_rationale` semantic invariants (all 12 required IDs uniquely present, non-whitespace text fields & guardrails, symmetric non-empty `sota_strengths` & `verified_gaps_or_risks`, `oh_my_pi.taxonomy == "peer_standalone_harness"` and `oh_my_pi.decision == "defer_exclude"`, valid HTTPS hostname authority on `upstream_url` and `primary_evidence_urls`) |
| `[15]` | `repo_hygiene_and_anti_bloat_ratchet` | Explicit non-secret owned-file scans only: `AGENTS.md` `<=45` lines and `<=1,600` chars, every `.agents/skills/*/SKILL.md` valid frontmatter with `name == dir` and `description <= 1,024` chars, every `.agents/rules/*.md` snake_case `trigger:` and `<=24,000B`, `.agents/hooks.json` valid JSON object, `0` unexpanded `(~/` deny rules, and programmatic SLOC caps (thin-adapter hooks `<= 220`, workflow `<= 300`, scoped governance verifiers `audit_ecosystem_hygiene.py <= 800` and `verify_manifest.py <= 2500`) |
| `[16]` | `upstream_registry_and_map_parity` | `UPSTREAM.md` matches `37/37` manifest `clean_install_registry` winner IDs, layers, exact `pinned_version`, `official_url`, and valid SPDX allowlist (`l4_orca_cli == MIT`), all `37/37` `install_command` strings pass `bash -n -c` shell syntax hygiene, and `upstream-map.toml` enforces exact `9/9` bijection with all canonical runtime `.py` files under `scripts/`, `workflows/`, `.agents/scripts/`, and `plugins/agy-sota-practice/skills/` |
| `[17]` | `repo_scaffolding_and_portal_integrity` | All required scaffolding & GitHub governance files exist, `scripts/check.sh` is executable, `.gitleaks.toml` valid TOML, `orca.yaml` parsed structurally (PyYAML `SafeLoader` unique-key loader + stdlib sibling-indentation structural parser parity) enforcing all 3 required upstream-parsed lifecycle keys `{setupAgentStartupPolicy, scripts.{setup,archive}}` with valid non-empty string values, strict Orca `1.4.285` `worktree` schema (`sharedDirectories` list of safe relative paths only; unknown nested keys rejected), duplicate-key bans, and `defaultTabs` forbidden, `2/2` workflows strictly 40-char SHA-pinned + `step-security/harden-runner`, and `zensical.toml` resolves `25/25` `nav` docs on disk |
| `[18]` | `agy_practice_plugin_and_zero_wrapper_contract` | `plugins/agy-sota-practice/plugin.json` (`v3.4.0`) conforms strictly to `v1/plugin.json` schema, `0` shadow files (`hooks/hooks.json`, `commands/`, `rules/AGENTS.md`), opt-in `"enabled": false` root `hooks.json` with `0755` scripts, `2` progressive rules, `3` skills + validated canonical `evals/evals.json` datasets (`>= 10` cases / `>= 1` negative), `2` scoped subagents (`adr-steward` pure read-only, `sota-auditor` sandboxed verifier with `inheritMcp: false`), `8/8` SHA-256 byte-parity synced files, `0` banned meta-harness wrappers and `0` excluded standalone peer harness references (`oh-my-pi` or `omp` CLI invocations) in repo configs, `0` path leaks (including `evals.json`), and `docs/agy-harness-frameworks-and-full-landscape.md` wired in `zensical.toml` `nav` |

---

## 3. Sealed 12/12 Repository ADR SHA-256 Ledger

| ID | Layer | Owner | Repository File | Bytes | Verified File SHA-256 |
| :--- | :--- | :--- | :--- | ---: | :--- |
| `ADR-0001` | `META` | `sota-ecosystem` | [`docs/adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md`](adrs/ADR-0001-meta-adr-convergence-and-zero-self-invention.md) | `14,916` | `4c63698c573cb8470ae3990775365bc2e16bd370647ccc61061d1b0149ac607e` |
| `ADR-0002` | `L0` | `cross-session` | [`docs/adrs/ADR-0002-L0-execution-isolation-and-sandboxes.md`](adrs/ADR-0002-L0-execution-isolation-and-sandboxes.md) | `11,993` | `6e97e06ed8ccfcbfedbba80fa285929fb28d49579c9daf6ac95d9bfaaa06e377` |
| `ADR-0003` | `L1` | `changelogs` | [`docs/adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md`](adrs/ADR-0003-L1-frontier-models-routing-and-sunsets.md) | `32,614` | `f28489e8930850fd658a375571c5282c0a34c262630f2b5847a9940f081f5ea7` |
| `ADR-0004` | `L2` | `changelogs` | [`docs/adrs/ADR-0004-L2-multi-surface-agy-harness-and-acp.md`](adrs/ADR-0004-L2-multi-surface-agy-harness-and-acp.md) | `33,496` | `7f89f4b8e656e980a3b762a60f4ecb4dc9610b17fe88cb80ff63b8afe3abe275` |
| `ADR-0005` | `L3` | `cross-session` | [`docs/adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md`](adrs/ADR-0005-L3-intra-session-multi-agent-orchestration.md) | `14,795` | `b247ccedb44f1bb9d71ad5231f5579319022d72f82a67b24a5ccec9cfce0431e` |
| `ADR-0006` | `L4` | `cross-session` | [`docs/adrs/ADR-0006-L4-cross-session-and-federated-messaging.md`](adrs/ADR-0006-L4-cross-session-and-federated-messaging.md) | `35,233` | `b0037ea5b79a13fd23d20d2675e84040904ab7891bebd3a42aa09ba757d75ec2` |
| `ADR-0007` | `L5` | `cross-session` | [`docs/adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md`](adrs/ADR-0007-L5-vertical-mcp-apps-and-code-mode.md) | `35,579` | `970d099f0c7dd0fdb4a3dfbede255046f7df5aaca5a37046c432c96452715e1d` |
| `ADR-0008` | `L6` | `cross-session` | [`docs/adrs/ADR-0008-L6-durable-cloud-workflows-and-frameworks.md`](adrs/ADR-0008-L6-durable-cloud-workflows-and-frameworks.md) | `38,927` | `952664b5c9660485a246fd40f75feb500e4ca84f07c44683956d6d55fed9dbd6` |
| `ADR-0009` | `L7` | `sota-ecosystem` | [`docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md`](adrs/ADR-0009-L7-tri-layer-compounding-memory.md) | `31,064` | `3db8886b494434979a6e78ad479d08aec4f0c4b5251653bc22d78801b8236c2d` |
| `ADR-0010` | `L8` | `best-practices` | [`docs/adrs/ADR-0010-L8-deterministic-security-and-fail-closed-gates.md`](adrs/ADR-0010-L8-deterministic-security-and-fail-closed-gates.md) | `25,600` | `1ffa00eed023e4f0ae4b200ae1031a6190f893725e99ce404a646fa04af5d67a` |
| `ADR-0011` | `L9` | `sota-ecosystem` | [`docs/adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md`](adrs/ADR-0011-L9-adversarial-evals-and-trace-optimization.md) | `50,546` | `9ce39d2cebb4fdf49db0b87ce6af2ec8ba7f0ef24c2fb3bddfd79b2237c0c59d` |
| `ADR-0012` | `L10` | `best-practices` | [`docs/adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md`](adrs/ADR-0012-L10-telemetry-provenance-and-compounding-manifest.md) | `50,206` | `49d677262a9daa228cf45236fcb78fd9811097be73fde4ba17ef55871ed130b6` |

---

## 4. Verbatim 15-Step Unified Verification Evidence (`v3.4.6`)

### 4.1 Prior PR #62 Verification Evidence (`7ac04b9c` / `b5005832`)

Executed live via `bash scripts/check.sh` from the repository root on `2026-12-06T02:42:24Z`–`2026-12-06T02:50:05Z` against commit `7ac04b9cf134aa9d07728a8312ce1f1417c5f14e` (tree `b500583242867476dfc23a9f6eca5613e69236d1`); local paths are shown as `<repo-root>`:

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
[10][PASS] sha256_integrity_seal: verified (164491 canonical bytes) sha256=4a50d184cf062643087fa1e7fa7f188bb641aa2a6fcb463ca8d97752618c2ea0
[11][PASS] adr_12_bounded_bijection_and_madr4: 12/12 bounded MADR 4.0.0 ADRs (ADR-0001 META + ADR-0002..0012 <-> L0..L10), frontmatter & 9 headings verified
[12][PASS] adr_files_sha256_parity: 12/12 ADR markdown files verified byte-for-byte SHA-256 parity
[13][PASS] clean_install_registry_coverage: 11/11 layers (L0-L10) covered across 38 pinned clean-install upstream entries (0 unpinned/latest)
[14][PASS] saturation_proof_invariants: saturation_status='saturated', zero_self_invention_verified=true, 0 contradictions, 0 unverified claims, 12/12 ADRs, 11/11 layers, 0 overlaps, runtime_convergence_rationale (12 symmetric upstream decisions)
[15][PASS] repo_hygiene_and_anti_bloat_ratchet: AGENTS.md (11L/1349c), 1 skill(s) <=1024c, 1 rule(s) snake_case <=24KB, .agents/hooks.json valid, 0 tilde deny rules (5 owned JSONs), SLOC ok (pre_tool_fail_closed.py=209/220, cross_session_hooks.py=213/220, sota_convergence_audit.py=286/300, audit_ecosystem_hygiene.py=800/800, verify_manifest.py=2499/2500)
[16][PASS] upstream_registry_and_map_parity: UPSTREAM.md 38/38 manifest winners (SPDX + HTTPS verified); upstream-map.toml 8/8 runtime .py adapters exact 1:1 bijection
[17][PASS] repo_scaffolding_and_portal_integrity: 16/16 repo scaffolding & GitHub governance files present, scripts/check.sh executable, .gitleaks.toml valid, orca.yaml clean (no defaultTabs), 2/2 workflows 40-char SHA-pinned + harden-runner, zensical.toml 25/25 nav docs verified
[18][PASS] agy_practice_plugin_and_zero_wrapper_contract: plugins/agy-sota-practice valid (2 rules, 3 skills, 2 least-privilege agents, 2 opt-in disabled hook groups, 8/8 byte-parity synced files, 0 shadow files, 0 banned wrappers, full-landscape guide wired in zensical.toml)
CHECKS    : 18/18 passed
RESULT    : VERIFIED PASS

=== [2/15]–[15/15] Live Local Harness Receipts (2026-12-06T02:42:24Z–02:50:05Z) ===
Ran 167 tests in 380.194s
Unittest suite: PASS (167/167 passed, 0 skipped)
Host ecosystem hygiene audit: PASS (strict)
actionlint...............................................................Passed
skillevaluator tier3 validate --strict: PASS (4/4 skills)
skillevaluator similarity-check (local Ollama nemotron-3.5-embed:8b-q8_0@0.75 + embeddinggemma-2:740m-mxfp8@0.88): PASS (4/4 skills selected/indexed, 0 medium/high/critical)
Syft + OSV-Scanner: PASS (10 GitHub SBOM components -> 7/7 exact GitHub Actions PURLs (7/7 exact pinned 40-char workflow SHAs) + 16/16 exact normalized (name,version) pyproject.toml Python pins scanned, 0 vulnerabilities)
No issues found
Build finished in 1.28s
agy plugin validate --strict: PASS (0 errors, 0 warnings)
=== ALL 15 CHECKS PASSED (15/15 executed, 0 skipped) ===
```

### 4.2 Historical Signed-Main Baseline Transcript (`51428f5a` / `732cfa6e`)

Executed live via `bash scripts/check.sh` from the repository root. The `[01]`–`[18]`, `CHECKS`, `RESULT` and `Unittest suite` lines are copied from the run of `2026-12-05T03:57:55Z`–`04:00:37Z` on commit `51428f5a8a17a380392b97420977e21f1e32dd95` (tree `732cfa6e9995aa6edd041099bc817277f0579a6a`); local paths are shown as `<repo-root>`. The stage headings and the condensed rows for stages 3–15 summarize the run recorded on `2026-12-04` UTC. Before this refresh, the `[15]` line kept the `2026-12-04` value `audit_ecosystem_hygiene.py=799/800`:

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
[10][PASS] sha256_integrity_seal: verified (179560 canonical bytes) sha256=ded271723243ae1db6f82fe1868b7adb15a6f41b77cfeb747d53c81b225a271e
[11][PASS] adr_12_bounded_bijection_and_madr4: 12/12 bounded MADR 4.0.0 ADRs (ADR-0001 META + ADR-0002..0012 <-> L0..L10), frontmatter & 9 headings verified
[12][PASS] adr_files_sha256_parity: 12/12 ADR markdown files verified byte-for-byte SHA-256 parity
[13][PASS] clean_install_registry_coverage: 11/11 layers (L0-L10) covered across 65 pinned clean-install upstream entries (0 unpinned/latest)
[14][PASS] saturation_proof_invariants: saturation_status='saturated', zero_self_invention_verified=true, 0 contradictions, 0 unverified claims, 12/12 ADRs, 11/11 layers, 0 overlaps, runtime_convergence_rationale (12 symmetric upstream decisions)
[15][PASS] repo_hygiene_and_anti_bloat_ratchet: AGENTS.md (12L/1576c), 1 skill(s) <=1024c, 1 rule(s) snake_case <=24KB, .agents/hooks.json valid, 0 tilde deny rules (5 owned JSONs), SLOC ok (pre_tool_fail_closed.py=209/220, cross_session_hooks.py=213/220, sota_convergence_audit.py=286/300, audit_ecosystem_hygiene.py=800/800, verify_manifest.py=2499/2500)
[16][PASS] upstream_registry_and_map_parity: UPSTREAM.md 65/65 manifest winners (SPDX + HTTPS verified); upstream-map.toml 8/8 runtime .py adapters exact 1:1 bijection
[17][PASS] repo_scaffolding_and_portal_integrity: 16/16 repo scaffolding & GitHub governance files present, scripts/check.sh executable, .gitleaks.toml valid, orca.yaml clean (no defaultTabs), 2/2 workflows 40-char SHA-pinned + harden-runner, zensical.toml 25/25 nav docs verified
[18][PASS] agy_practice_plugin_and_zero_wrapper_contract: plugins/agy-sota-practice valid (2 rules, 3 skills, 2 least-privilege agents, 2 opt-in disabled hook groups, 8/8 byte-parity synced files, 0 shadow files, 0 banned wrappers, full-landscape guide wired in zensical.toml)
CHECKS    : 18/18 passed
RESULT    : VERIFIED PASS

=== [2/15] python3 -m unittest discover -s tests -v ===
Unittest suite: PASS (166/166 passed, 0 skipped)

=== [3/15] python3 scripts/audit_ecosystem_hygiene.py --json --strict ===
schema_version: 1.1.0 | status: PASS | HIGH=0, MEDIUM=1 (benign NESTED_SKILL_SKIPPED for built-in .system skills), LOW=0 | incomplete_coverage=false | secrets_accessed=false | native_sandbox_assumed=true

=== [4/15]–[9/15] AST, Static, Shell, Secret & Actions Security Gates ===
ast-grep scan && ast-grep scan --no-ignore hidden    -> exit 0 | 0 findings across 5 rule files
ruff check . && ruff format --check .                -> All checks passed!
ty check (ty 0.0.113)                                -> All checks passed!
shellcheck scripts/*.sh (shellcheck 0.11.0)          -> exit 0 | 0 findings
gitleaks dir --redact . && gitleaks git --redact .   -> no leaks found (0 secrets)
zizmor --strict-collection --offline .github/workflows/ (zizmor 1.33.1) -> No findings to report. Good job! (2/2 workflows audited)

=== [10/15]–[15/15] SkillEvaluator Tiers 1–3, Syft + OSV, Zensical & AGY Plugin Validate ===
skillevaluator tier1 (4/4 skills, --no-llm)          -> exit 0 | Grade A across all 4 skills | 0 HIGH/CRIT
skillevaluator tier3 validate --strict (4/4 skills)  -> exit 0 | 0 errors, 0 warnings, sufficient=True (13 handoff cases, 10 for each other skill, 2 negatives per skill)
skillevaluator similarity-check (local Ollama nemotron-3.5-embed:8b-q8_0@0.75 + embeddinggemma-2:740m-mxfp8@0.88, both required fail-closed) -> exit 0 | PASS (4/4 skills selected/indexed, 0 medium/high/critical findings)
syft dir:. + syft file:requirements.txt (1.57.2) + osv-scanner scan source --no-resolve (2.7.1) -> 10 GitHub SBOM components -> 7/7 exact GitHub Actions PURLs (7/7 exact pinned 40-char workflow SHAs verified against SEALED_ACTION_PINS) + 19/19 pyproject.toml Python pins scanned | 0 vulnerabilities
zensical build --clean --strict (0.1.4, temp-staged) -> 0 errors | 26 HTML pages generated (RO-sandbox safe)
agy plugin validate --strict --json plugins/agy-sota-practice -> exit 0 | findings: [] (0 errors, 0 warnings)
```

The earlier PR 31 snapshot recorded 128/128 tests and its own manifest seal. [Verification evidence at `4ab89fe`](https://github.com/seathatflowsinourveins/agy-sota-convergence/blob/4ab89fe2015d67833d95c985518345d9e9fda45f/docs/manifest-guide.md#4-verbatim-15-step-unified-verification-evidence-v346)

Current `2026-12-12` `Item 144` totals (measured separately from the prior PR #62 block in Section 4.1 and the verbatim `51428f5a` block in Section 4.2): `111` tracked files, `37/37` consumer-backed pins (standalone `harbor==0.27.0` and `inspect-harbor==1.0.0` retired `2026-12-08`), `9/9` runtime `.py` adapters in `upstream-map.toml`, `14/14` `pyproject.toml` Python pins (with `[tool.uv] exclude-newer = "7 days"`), `216/216` zero-skip stdlib unit tests (`>= MIN_UNITTESTS`), and canonical manifest seal `sha256=ffda3907667df4c3ce6301de96e01348b869ab054cbc6fac258aae30d69c0007` over `179,341` canonical bytes.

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

---

## 6. Hosted Docs Publishing Path, GitHub-Native `v1.0.0-20261206` Release Contract & `V1.1+` Backlog

### 6.1 Canonical Hosted Docs Publishing Path
- **GitHub Pages:** Disabled (`HTTP 404`) on `seathatflowsinourveins/agy-sota-convergence`.
- **Canonical Hosted Artifact:** Published by the **`SOTA Docs Portal Build`** GitHub Actions workflow (`.github/workflows/sota-docs-pages.yml`) as the downloadable archive **`agy-sota-convergence-docs`** with ephemeral **`14-day` artifact retention** (`retention-days: 14`).
- **Verified `5cbcf62d` Baseline Receipt:** Run [`47631839378`](https://github.com/seathatflowsinourveins/agy-sota-convergence/actions/runs/47631839378), artifact `15979478705`, `756,780` B, `sha256:ab581aa405550971b8ded87807889dfa2a406df600fd7a08bc7d58e4654f6fe4`.

### 6.2 GitHub-Native `v1.0.0-20261206` Release Contract (`Home 30/e8506`, `253/e8517`)
- **Active V1 Release Mechanism:** V1 publication uses the **native GitHub Release and dated tag `v1.0.0-20261206`** pointing at the exact approved, GitHub-verified landed `main` commit—published by Item `55` **only after** independent opposite-family review on Item `253` and event-owned landing on `main`. Zero premature tags or GitHub Releases exist before landing (`0` tags at signed `5cbcf62d`).
- **Mandatory Release Record Fields:** Capture the GitHub Release URL, the `refs/tags/v1.0.0-20261206` tag reference and actual Git ref type, the resolved landed `main` commit SHA and its GitHub signature verification status (recording separate tag-object verification only if the tag has an annotated tag object), the final canonical manifest seal, and the strict `SOTA Docs Portal Build` artifact (`agy-sota-convergence-docs`).
- **Retired Preconditions:** Prior personal SSH signing-key enrollment and local signed-tag-object requirements are retired and are **not** live V1 release conditions.

### 6.3 Explicit `V1.1+` Open Research & Backlog
All `38/38` pins (`0` removals per `70/e8365`, `v1-foundation-consumer-evidence.zip`, `100,434` B, SHA-256 `5001ecd7c272ec4cc02954606fef50f3f83d6a02210e88956992d56e6867f9fe`) and `12/12` ADRs in V1 are strictly grounded in pinned sources and measured offline/CI verification. The following unmeasured work is explicitly routed to **`V1.1+`**:
- `dspy.GEPA` live reflection trials (`ADR-0011`; offline Python `3.13`/`3.14` positive/negative controls verified in `adc27fc9...`).
- `skillevaluator 1.3.1`/`1.4.0` cooldown promotion wave (`harbor[gke]==0.27.0` & `mcp<3,>=2.3.0`; `ADR-0011`).
- Live paid paired A/B workflow comparisons, provider authentication/billing, shared cache outcomes, and live model/skill quality trials (`0` measured paired model lift in V1; `ADR-0003`/`ADR-0011`).
- Isolated `inspect-scout 0.7.0` post-Dec-8 evaluation outside shared `DuckDB 2.x` environments (`ADR-0011`).
- `ADR-0008` durability beyond post-commit single-host SQLite restart: crashes during uncommitted external effects, cross-host recovery, production durability, plus `LangGraph 1.2.25` cross-process persistent saver and `Google ADK 2.16.0` interrupted invocation recovery.
- Current AGY `1.5.25` first-request MCP schema measurement (`79/e6226`; `first_request_*` fields remain `null` in V1; `ADR-0007`).
