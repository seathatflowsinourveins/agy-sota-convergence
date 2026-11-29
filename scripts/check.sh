#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

TMP_DIR="$(mktemp -d)"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

SKIPPED=0

SKILL_DIRS=(
  ".agents/skills/sota-convergence-audit"
  "plugins/agy-sota-practice/skills/sota-practice-audit"
  "plugins/agy-sota-practice/skills/adr-madr4-review"
  "plugins/agy-sota-practice/skills/cross-session-handoff"
)

echo "=== [1/15] Manifest Verification (18/18 gates, double determinism run) ==="
python3 scripts/verify_manifest.py --verify
python3 scripts/verify_manifest.py --verify

echo "=== [2/15] Stdlib Unittest Suite ==="
UNITTEST_LOG="$TMP_DIR/unittest.log"
if ! python3 -m unittest discover -s tests -v >"$UNITTEST_LOG" 2>&1; then
  cat "$UNITTEST_LOG"
  exit 1
fi
cat "$UNITTEST_LOG"
UNITTEST_RAN="$(sed -nE 's/^Ran ([0-9]+) tests? in .*/\1/p' "$UNITTEST_LOG" | tail -n 1)"
UNITTEST_SUMMARY="$(grep -E '^OK($| \()' "$UNITTEST_LOG" | tail -n 1 || true)"
if [[ -z "$UNITTEST_RAN" || "$UNITTEST_RAN" -lt 1 ]]; then
  echo "[ERROR] Unittest suite failed to report executed test count" >&2
  exit 1
fi
if [[ "$UNITTEST_SUMMARY" != "OK" ]] || grep -Eq '^OK \(.*skipped=|skipped=[0-9]+' "$UNITTEST_LOG"; then
  echo "[ERROR] Unittest suite reported skipped or non-clean summary: ${UNITTEST_SUMMARY:-missing} (0 skipped required)" >&2
  exit 1
fi
echo "Unittest suite: PASS (${UNITTEST_RAN}/${UNITTEST_RAN} passed, 0 skipped)"

echo "=== [3/15] Zero-Secret Ecosystem Hygiene Audit ==="
python3 scripts/audit_ecosystem_hygiene.py --json --strict >/dev/null
if [[ -n "${CI:-}" && ! -d "${HOME}/.agents" ]]; then
  echo "CI environment without \$HOME/.agents: strict audit executed on empty home (PASS)"
else
  echo "Host ecosystem hygiene audit: PASS (strict)"
fi

echo "=== [4/15] ast-grep Structural Ban Scan ==="
ast-grep scan
ast-grep scan --no-ignore hidden

echo "=== [5/15] Ruff Lint & Format Check ==="
ruff check .
ruff format --check .

echo "=== [6/15] ty Static Type Check ==="
ty check

echo "=== [7/15] ShellCheck Static Analysis ==="
shellcheck scripts/*.sh

echo "=== [8/15] Gitleaks Secret Scan ==="
gitleaks dir --redact .
if git rev-parse --verify HEAD >/dev/null 2>&1; then
  gitleaks git --redact .
fi

echo "=== [9/15] Zizmor GitHub Actions Security Audit ==="
zizmor --offline .github/workflows/

echo "=== [10/15] SkillEvaluator Tier 1 Keyless Gate (4/4 skills) ==="
for skill_dir in "${SKILL_DIRS[@]}"; do
  skillevaluator tier1 "$skill_dir" --no-llm --output-dir "$TMP_DIR/skilleval/$(basename "$skill_dir")"
done

echo "=== [11/15] SkillEvaluator Tier 3 Strict evals/evals.json Gate (4/4 skills) ==="
if [[ -n "${CI:-}" ]] && skillevaluator health-check --tier 3 --json 2>/dev/null | grep -Fq '"Tier 3 extra"'; then
  SKIPPED=$((SKIPPED + 1))
  echo "CI runner without skillevaluator[tier3] extra: skipped live tier3 validate (Gate [18] & unittest evals.json contract passed)"
else
  for skill_dir in "${SKILL_DIRS[@]}"; do
    skillevaluator tier3 validate "$skill_dir" --strict
  done
  echo "skillevaluator tier3 validate --strict: PASS (4/4 skills)"
fi

echo "=== [12/15] SkillEvaluator Tier 2 Local Ollama Similarity Check (4/4 skills) ==="
if curl -fsS --max-time 2 http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
  SKILL_EVAL_EMBEDDING_PROVIDER="openai-compatible" \
  SKILL_EVAL_EMBEDDING_BASE_URL="http://127.0.0.1:11434/v1" \
  SKILL_EVAL_EMBEDDING_API_KEY="ollama" \
  SKILL_EVAL_EMBEDDING_MODEL="nemotron-3.5-embed:8b-q8_0" \
  skillevaluator similarity-check . --type skill -r cli
  echo "skillevaluator similarity-check (local Ollama nemotron-3.5-embed:8b-q8_0): PASS (4/4 skills)"
elif [[ -z "${CI:-}" ]]; then
  echo "[ERROR] Local Ollama http://127.0.0.1:11434 unavailable for Tier 2 similarity-check" >&2
  exit 1
else
  SKIPPED=$((SKIPPED + 1))
  echo "CI runner without local Ollama :11434: skipped Tier 2 embedding similarity-check"
fi

echo "=== [13/15] Syft CycloneDX SBOM -> OSV-Scanner ==="
syft dir:. -o cyclonedx-json="$TMP_DIR/sbom.cdx.json"
osv-scanner scan source -L "$TMP_DIR/sbom.cdx.json"

echo "=== [14/15] Zensical Strict Portal Build ==="
mkdir -p "$TMP_DIR/zensical-portal"
cp "$REPO_ROOT/zensical.toml" "$TMP_DIR/zensical-portal/zensical.toml"
cp -R "$REPO_ROOT/docs" "$TMP_DIR/zensical-portal/docs"
chmod -R u+w "$TMP_DIR/zensical-portal"
zensical build --clean --strict -f "$TMP_DIR/zensical-portal/zensical.toml"

echo "=== [15/15] AGY Native Plugin Strict Validation ==="
if command -v agy >/dev/null 2>&1; then
  agy plugin validate --strict --json plugins/agy-sota-practice >/dev/null
  echo "agy plugin validate --strict: PASS (0 errors, 0 warnings)"
elif [[ -z "${CI:-}" ]]; then
  echo "[ERROR] agy binary missing on local workstation" >&2
  exit 1
else
  SKIPPED=$((SKIPPED + 1))
  echo "CI runner without agy CLI: skipped live agy CLI check (Gate [18] stdlib verifier passed)"
fi

EXECUTED=$((15 - SKIPPED))
if [[ "$SKIPPED" -eq 0 ]]; then
  echo "=== ALL 15 CHECKS PASSED (${EXECUTED}/15 executed, 0 skipped) ==="
else
  echo "=== CHECKS PASSED (${EXECUTED}/15 executed, ${SKIPPED}/15 skipped (CI)) ==="
fi
