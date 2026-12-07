# AGY SOTA Convergence — Charter Pointer

1. **Upstream-Only (`ADR-0001`):** One-tool-per-job pinned upstreams (`docs/clean-install-registry.md`, `UPSTREAM.md`); zero forks, floating pins, or global `pip`. Keep optional packages in `pyproject.toml` dependency groups (`dependencies = []`).
2. **Living 12-ADR Rule:** Strictly `12` MADR 4.0.0 ADRs (`docs/adrs/CATALOG.md`, zero `ADR-0013`). When verified upstream evidence or measured usage changes a decision, amend the owning ADR in place with `date`, `evidence`, `consequence`, and `revisit condition` (prior states traceable in Git), then run `make seal`.
3. **Templates:** Canonical starters & drop-ins live in `templates/` (`SOUL.template.md`, `AGENTS.template.md`, `consumers/`); retire duplicates (`delete_to_add_policy`).
4. **Ratchets & Fail-Closed:** `AGENTS.md <=45L / <=1,600c`, rules `<=24,000 B` (`trigger:` snake_case), skills `<=1,024c`, eager MCP `<=3`; zero `2026-11-30` retiring models or MCP `SEP-2577`. Never touch `.env*`, `config.json`, `mcp_config.json`, `mcp_oauth_tokens.json`, `auth.json`, or `~/Documents/upstream/`; `PreToolUse` hooks exit `0` + `{"decision":"deny"}`; never `~/` in deny rules.
5. **Gates (`bash scripts/check.sh`):** `verify_manifest.py --verify` (`18/18` x2), `unittest`, `ruff`/`ty`/`shellcheck`/`ast-grep`, `gitleaks dir --redact .`, `zizmor --strict-collection --offline .github/workflows/`, `prek run actionlint --all-files`.
6. **Handoffs:** Follow `plugins/agy-sota-practice/skills/cross-session-handoff/SKILL.md` before account-scoped dispatch or on provider failure.
