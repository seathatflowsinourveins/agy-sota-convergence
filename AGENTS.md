# AGY SOTA Convergence — Charter

1. **Upstream-Only (`ADR-0001`):** Adopt pinned upstreams (`docs/clean-install-registry.md`). Zero forks, floating pins, or global `pip` (use `uv`, `mise`, `npm --save-exact`).
2. **12-ADR & Sealed Manifest:** Strictly `12` MADR 4.0.0 ADRs (`ADR-0001` `META` + `ADR-0002`..`0012` <-> `L0`–`L10`). Edits to `docs/adrs/*` or `manifest/compounding_manifest.v2.json` require `--seal` and double `--verify`.
3. **Ratchets:** `AGENTS.md <=45L / <=1,600c`, rules `<=24,000 B` (`trigger:` snake_case), skills `<=1,024c`, eager MCP `<=3`. Zero `2026-11-30` retiring models or MCP `SEP-2577`.
4. **Fail-Closed:** Never touch `.env*`, `config.json`, `mcp_config.json`, `mcp_oauth_tokens.json`, `auth.json`, or `~/Documents/upstream/`. `PreToolUse` hooks exit `0` with `{"decision":"deny"}`; never use `~/` in deny rules.
5. **Merge Gates (`bash scripts/check.sh`):**
   - `python3 scripts/verify_manifest.py --verify` (`18/18`) & `python3 -m unittest discover -s tests -v` (`0` fails)
   - `ruff check . && ruff format --check . && ty check && shellcheck scripts/*.sh`
   - `gitleaks dir --redact . && zizmor --strict-collection --offline .github/workflows/ && prek run actionlint --all-files`
6. Before account-scoped dispatch or on provider failure, follow `plugins/agy-sota-practice/skills/cross-session-handoff/SKILL.md`.
