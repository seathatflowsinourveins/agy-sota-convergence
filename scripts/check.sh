#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

export PYTHONDONTWRITEBYTECODE=1

SKILL_DIRS=(
  ".agents/skills/sota-convergence-audit"
  "plugins/agy-sota-practice/skills/sota-practice-audit"
  "plugins/agy-sota-practice/skills/adr-madr4-review"
  "plugins/agy-sota-practice/skills/cross-session-handoff"
)

REQUIRED_OLLAMA_MODELS=(
  "nemotron-3.5-embed:8b-q8_0"
  "embeddinggemma-2:740m-mxfp8"
)

verify_ollama_models() {
  local tags_file="$1"
  shift
  python3 - "$tags_file" "$@" <<'PY'
import json
import sys
from pathlib import Path

tags_path = Path(sys.argv[1])
required = sys.argv[2:]
if not required:
    sys.exit("[ERROR] No required Ollama models specified")
try:
    payload = json.loads(tags_path.read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError) as exc:
    sys.exit(f"[ERROR] Failed to parse local Ollama tags JSON: {exc}")
models = payload.get("models", []) if isinstance(payload, dict) else []
if not isinstance(models, list):
    sys.exit("[ERROR] Local Ollama tags JSON missing 'models' list")
present: set[str] = set()
for item in models:
    if isinstance(item, dict):
        for key in ("name", "model"):
            val = item.get(key)
            if isinstance(val, str) and val:
                present.add(val)
missing = [m for m in required if m not in present]
if missing:
    sys.exit(
        f"[ERROR] Required local Ollama embedding model(s) missing: {', '.join(missing)} "
        f"(present={sorted(present)})"
    )
PY
}

verify_sim_json() {
  local report_dir="$1"
  local model_label="$2"
  local expected_skills="${3:-${#SKILL_DIRS[@]}}"
  python3 - "$report_dir" "$model_label" "$expected_skills" <<'PY'
import json
import sys
from pathlib import Path

report_dir, model_label, expected_skills = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
reports = sorted(report_dir.glob("*.json"))
if len(reports) != 1:
    sys.exit(f"[ERROR] {model_label}: expected 1 JSON similarity report in {report_dir}, found {len(reports)}")
data = json.loads(reports[0].read_text(encoding="utf-8"))
if not isinstance(data, dict):
    sys.exit(f"[ERROR] {model_label}: similarity report root must be a JSON object")


def _exact_nonneg_int(val: object) -> int | None:
    return val if isinstance(val, int) and not isinstance(val, bool) and val >= 0 else None


sev = data.get("severity_counts")
if not isinstance(sev, dict):
    sys.exit(f"[ERROR] {model_label}: similarity report missing required 'severity_counts' object")
sev_vals: dict[str, int] = {}
for sev_key in ("critical", "high", "medium", "low"):
    if sev_key not in sev:
        sys.exit(
            f"[ERROR] {model_label}: similarity report 'severity_counts' missing required key {sev_key!r}"
        )
    parsed_cnt = _exact_nonneg_int(sev[sev_key])
    if parsed_cnt is None:
        sys.exit(
            f"[ERROR] {model_label}: similarity report severity_counts[{sev_key!r}] "
            f"must be a non-negative integer, got {sev[sev_key]!r}"
        )
    sev_vals[sev_key] = parsed_cnt

bad = sev_vals["critical"] + sev_vals["high"] + sev_vals["medium"]
if (
    data.get("overall_passed") is not True
    or _exact_nonneg_int(data.get("total_errors")) != 0
    or _exact_nonneg_int(data.get("total_skipped")) != 0
    or data.get("incomplete_scans")
    or bad != 0
):
    sys.exit(
        f"[ERROR] {model_label}: fail-closed similarity gate rejected "
        f"(overall_passed={data.get('overall_passed')}, errors={data.get('total_errors')}, "
        f"skipped={data.get('total_skipped')}, severity_counts={sev})"
    )

coverage_meta: dict[str, object] | None = None
results = data.get("results", [])
if not isinstance(results, list) or not results:
    sys.exit(f"[ERROR] {model_label}: similarity report missing results list")
for res in results:
    if not isinstance(res, dict):
        sys.exit(f"[ERROR] {model_label}: non-dict entry in similarity results")
    if res.get("passed") is not True or res.get("skipped"):
        sys.exit(
            f"[ERROR] {model_label}: similarity validator failed or skipped "
            f"(validator={res.get('validator')!r}, passed={res.get('passed')!r}, skipped={res.get('skipped')!r})"
        )
    for detail in res.get("success_details", []):
        if isinstance(detail, dict) and detail.get("check") == "collection_coverage":
            meta = detail.get("metadata")
            if isinstance(meta, dict):
                coverage_meta = meta
                break
if coverage_meta is None:
    sys.exit(f"[ERROR] {model_label}: missing collection_coverage metadata in similarity report")
selected_count = _exact_nonneg_int(coverage_meta.get("selected_count"))
indexed_count = _exact_nonneg_int(coverage_meta.get("indexed_count"))
skipped_count = _exact_nonneg_int(coverage_meta.get("skipped_count"))
if (
    selected_count != expected_skills
    or indexed_count != expected_skills
    or skipped_count != 0
):
    sys.exit(
        f"[ERROR] {model_label}: collection_coverage mismatch "
        f"(selected_count={coverage_meta.get('selected_count')!r}, "
        f"indexed_count={coverage_meta.get('indexed_count')!r}, "
        f"skipped_count={coverage_meta.get('skipped_count')!r}; "
        f"expected selected_count=={expected_skills}, indexed_count=={expected_skills}, skipped_count==0)"
    )
PY
}

if [[ $# -gt 0 ]]; then
  case "$1" in
    --verify-ollama-models)
      shift
      verify_ollama_models "$@"
      exit 0
      ;;
    --verify-sim-json)
      shift
      verify_sim_json "$@"
      exit 0
      ;;
    *)
      echo "[ERROR] Unknown argument to scripts/check.sh: $1" >&2
      exit 2
      ;;
  esac
fi

TMP_DIR="$(mktemp -d)"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

export RUFF_CACHE_DIR="$TMP_DIR/ruff-cache"

SKIPPED=0
MIN_UNITTESTS=63

echo "=== [1/15] Manifest Verification (18/18 gates, double determinism run) ==="
python3 scripts/verify_manifest.py --verify
python3 scripts/verify_manifest.py --verify

echo "=== [2/15] Stdlib Unittest Suite (zero-skip, >=${MIN_UNITTESTS} tests) ==="
UNITTEST_LOG="$TMP_DIR/unittest.log"
if ! python3 -m unittest discover -s tests -v >"$UNITTEST_LOG" 2>&1; then
  cat "$UNITTEST_LOG"
  exit 1
fi
cat "$UNITTEST_LOG"
UNITTEST_RAN="$(sed -nE 's/^Ran ([0-9]+) tests? in .*/\1/p' "$UNITTEST_LOG" | tail -n 1)"
UNITTEST_SUMMARY="$(grep -E '^OK($| \()' "$UNITTEST_LOG" | tail -n 1 || true)"
if [[ -z "$UNITTEST_RAN" || "$UNITTEST_RAN" -lt "$MIN_UNITTESTS" ]]; then
  echo "[ERROR] Unittest suite ran ${UNITTEST_RAN:-0} tests (< required minimum ${MIN_UNITTESTS})" >&2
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

echo "=== [9/15] Zizmor GitHub Actions Security Audit (--strict-collection) ==="
zizmor --strict-collection --offline .github/workflows/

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
if curl -fsS --max-time 2 http://127.0.0.1:11434/api/tags -o "$TMP_DIR/ollama_tags.json" 2>/dev/null; then
  verify_ollama_models "$TMP_DIR/ollama_tags.json" "${REQUIRED_OLLAMA_MODELS[@]}"
  SKILL_EVAL_EMBEDDING_PROVIDER="openai-compatible" \
  SKILL_EVAL_EMBEDDING_BASE_URL="http://127.0.0.1:11434/v1" \
  SKILL_EVAL_EMBEDDING_API_KEY="ollama" \
  SKILL_EVAL_EMBEDDING_MODEL="nemotron-3.5-embed:8b-q8_0" \
  skillevaluator similarity-check . --type skill --threshold 0.75 -r cli,json -o "$TMP_DIR/sim-nemotron"
  verify_sim_json "$TMP_DIR/sim-nemotron" "nemotron-3.5-embed:8b-q8_0@0.75" "${#SKILL_DIRS[@]}"

  # EmbeddingGemma-2 has an empirical ~0.60 anisotropic cosine floor on unrelated English sentences
  # vs ~0.08 for Nemotron; threshold 0.88 matches the calibrated 0.75 Nemotron cutoff while failing closed >=0.88.
  SKILL_EVAL_EMBEDDING_PROVIDER="openai-compatible" \
  SKILL_EVAL_EMBEDDING_BASE_URL="http://127.0.0.1:11434/v1" \
  SKILL_EVAL_EMBEDDING_API_KEY="ollama" \
  SKILL_EVAL_EMBEDDING_MODEL="embeddinggemma-2:740m-mxfp8" \
  skillevaluator similarity-check . --type skill --threshold 0.88 -r cli,json -o "$TMP_DIR/sim-gemma"
  verify_sim_json "$TMP_DIR/sim-gemma" "embeddinggemma-2:740m-mxfp8@0.88" "${#SKILL_DIRS[@]}"
  echo "skillevaluator similarity-check (local Ollama nemotron-3.5-embed:8b-q8_0@0.75 + embeddinggemma-2:740m-mxfp8@0.88): PASS (${#SKILL_DIRS[@]}/${#SKILL_DIRS[@]} skills selected/indexed, 0 medium/high/critical)"
elif [[ -z "${CI:-}" ]]; then
  echo "[ERROR] Local Ollama http://127.0.0.1:11434 unavailable for Tier 2 similarity-check" >&2
  exit 1
else
  SKIPPED=$((SKIPPED + 1))
  echo "CI runner without local Ollama :11434: skipped Tier 2 embedding similarity-check"
fi

echo "=== [13/15] Syft CycloneDX SBOM + pyproject.toml Python Pins -> OSV-Scanner ==="
PY_PIN_COUNT="$(
  python3 - "$TMP_DIR/requirements.txt" <<'PY'
import re
import sys
import tomllib
from pathlib import Path

data = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
pins: list[str] = [str(d).strip() for d in data.get("project", {}).get("dependencies", [])]
for _grp, deps in sorted(data.get("dependency-groups", {}).items()):
    pins.extend(str(d).strip() for d in deps)
pin_re = re.compile(r"^[A-Za-z0-9._-]+(?:\[[A-Za-z0-9._,-]+\])?==[^\s,;]+$")
if not pins:
    sys.exit("[ERROR] pyproject.toml declared 0 Python pins")
bad = [p for p in pins if not pin_re.match(p)]
if bad:
    sys.exit(f"[ERROR] Unpinned pyproject.toml specs: {bad}")
Path(sys.argv[1]).write_text("\n".join(pins) + "\n", encoding="utf-8")
print(len(pins))
PY
)"
syft dir:. -o cyclonedx-json="$TMP_DIR/sbom.cdx.json"
syft "file:$TMP_DIR/requirements.txt" -o cyclonedx-json="$TMP_DIR/python-pins.cdx.json"
osv-scanner scan source --no-resolve --format json --all-packages \
  -L "$TMP_DIR/sbom.cdx.json" -L "$TMP_DIR/requirements.txt" >"$TMP_DIR/osv.json"
python3 - "$TMP_DIR/sbom.cdx.json" "$TMP_DIR/python-pins.cdx.json" "$TMP_DIR/osv.json" "$PY_PIN_COUNT" <<'PY'
import json
import sys
from pathlib import Path

sbom = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
py_sbom = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
osv = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
expected_pins = int(sys.argv[4])

gh_components = [c for c in sbom.get("components", []) if str(c.get("purl", "")).startswith("pkg:github/")]
py_components = [c for c in py_sbom.get("components", []) if str(c.get("purl", "")).startswith("pkg:pypi/")]
if len(gh_components) < 1:
    sys.exit(f"[ERROR] Syft repo SBOM cataloged {len(gh_components)} GitHub Actions components (<1)")
if len(py_components) != expected_pins:
    sys.exit(f"[ERROR] Syft Python pins SBOM cataloged {len(py_components)} != {expected_pins} PyPI pins")

by_type = {r.get("source", {}).get("type"): r.get("packages", []) for r in osv.get("results", [])}
lock_pkgs = by_type.get("lockfile", [])
sbom_pkgs = by_type.get("sbom", [])
if len(lock_pkgs) != expected_pins or len(sbom_pkgs) < 1:
    sys.exit(
        f"[ERROR] OSV-Scanner coverage mismatch: lockfile={len(lock_pkgs)}/{expected_pins}, sbom={len(sbom_pkgs)}"
    )
vulns = sum(len(p.get("vulnerabilities", [])) for pkgs in (lock_pkgs, sbom_pkgs) for p in pkgs)
if vulns != 0:
    sys.exit(f"[ERROR] OSV-Scanner reported {vulns} vulnerabilities")
print(
    f"Syft + OSV-Scanner: PASS ({len(gh_components)} GitHub SBOM components -> {len(sbom_pkgs)} unique + "
    f"{len(lock_pkgs)}/{expected_pins} pyproject.toml Python pins scanned, 0 vulnerabilities)"
)
PY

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
