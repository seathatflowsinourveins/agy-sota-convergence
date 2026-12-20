#!/usr/bin/env bash
set -euo pipefail

unset CDPATH
CALLER_DIR="$(pwd -P)"
REPO_ROOT="$(cd -P "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd -P "$REPO_ROOT"

export PYTHONDONTWRITEBYTECODE=1

SKILL_DIRS=(
  ".agents/skills/sota-convergence-audit"
  "plugins/agy-sota-practice/skills/sota-practice-audit"
  "plugins/agy-sota-practice/skills/adr-madr4-review"
  "plugins/agy-sota-practice/skills/cross-session-handoff"
  "plugins/agy-sota-practice/skills/sota-research-convergence"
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
  local allow_medium="${4:-false}"
  python3 - "$report_dir" "$model_label" "$expected_skills" "$allow_medium" <<'PY'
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

bad = sev_vals["critical"] + sev_vals["high"]
if sys.argv[4:] != ["advisory-medium"]:
    bad += sev_vals["medium"]
if "incomplete_scans" not in data or not isinstance(data["incomplete_scans"], list) or data["incomplete_scans"] != []:
    sys.exit(
        f"[ERROR] {model_label}: similarity report 'incomplete_scans' must be present and equal to [], "
        f"got {data.get('incomplete_scans')!r} (present={'incomplete_scans' in data})"
    )
if (
    data.get("overall_passed") is not True
    or _exact_nonneg_int(data.get("total_errors")) != 0
    or _exact_nonneg_int(data.get("total_skipped")) != 0
    or bad != 0
):
    sys.exit(
        f"[ERROR] {model_label}: fail-closed similarity gate rejected "
        f"(overall_passed={data.get('overall_passed')}, errors={data.get('total_errors')}, "
        f"skipped={data.get('total_skipped')}, incomplete_scans={data.get('incomplete_scans')!r}, "
        f"severity_counts={sev})"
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

verify_upstream_lifecycle() {
  local workflows_dir="${1:-.github/workflows}"
  local github_api="${2:-https://api.github.com}"
  local pypi_api="${3:-https://pypi.org}"
  python3 - "$workflows_dir" "$github_api" "$pypi_api" <<'PY'
"""Live lifecycle of every pinned Action and every exact uvx tool pin in the workflows.

Reads only the official GitHub REST and PyPI JSON APIs. INVALID (exit 1) is a known bad pin:
archived, disabled or removed repository, a release tag that is missing or moved, a pinned
commit that is absent or off the default branch, a removed or yanked release, or no eligible
file. UNKNOWN (exit 3) is unavailable or inconsistent evidence. Both fail admission.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

wf_dir, gh_api, pypi_api = Path(sys.argv[1]), sys.argv[2].rstrip("/"), sys.argv[3].rstrip("/")
token = os.environ.get("GH_TOKEN", "")
USES_RE = re.compile(
    r"^\s*(?:-\s+)?uses:\s+([\w.-]+)/([\w.-]+)(/\S*)?@([0-9a-f]{40})(?:\s+#\s+(\S+))?\s*$", re.M
)
UVX_RE = re.compile(r"\buvx(?:\s+--python\s+\S+)?\s+(?:--from\s+)?([A-Za-z0-9._-]+)==([A-Za-z0-9._+!-]+)")


class Unknown(Exception):
    pass


def get(url, github):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    req.add_header("User-Agent", "agy-sota-convergence-upstream-lifecycle")
    if github and token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (404, 410, 422):
            return None
        raise Unknown(f"HTTP {exc.code} from {url}") from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise Unknown(f"{type(exc).__name__} from {url}") from None


def check_action(owner, repo, sha, tag):
    meta = get(f"{gh_api}/repos/{owner}/{repo}", True)
    if meta is None:
        return "INVALID", "repository unavailable (removed, renamed or private)"
    if not isinstance(meta, dict) or str(meta.get("full_name", "")).lower() != f"{owner}/{repo}".lower():
        return "UNKNOWN", f"inconsistent repository metadata: {str(meta.get('full_name') if isinstance(meta, dict) else meta)[:60]}"
    if not isinstance(meta.get("archived"), bool) or not isinstance(meta.get("disabled"), bool):
        return "UNKNOWN", "repository lifecycle fields missing"
    if meta["archived"] or meta["disabled"]:
        return "INVALID", "repository archived" if meta["archived"] else "repository disabled"
    if tag:
        commit = get(f"{gh_api}/repos/{owner}/{repo}/commits/{tag}", True)
        if commit is None:
            return "INVALID", f"release tag {tag} missing"
        if not isinstance(commit, dict) or "sha" not in commit:
            return "UNKNOWN", f"malformed commit for tag {tag}"
        if commit["sha"] != sha:
            return "INVALID", f"tag {tag} resolves to {str(commit['sha'])[:12]}, not the pin"
        return "OK", f"maintained; tag {tag} is the pinned commit"
    if get(f"{gh_api}/repos/{owner}/{repo}/commits/{sha}", True) is None:
        return "INVALID", "pinned commit absent"
    branch = meta.get("default_branch")
    cmp = get(f"{gh_api}/repos/{owner}/{repo}/compare/{branch}...{sha}", True) if branch else None
    if not isinstance(cmp, dict) or cmp.get("status") not in ("identical", "behind", "ahead", "diverged"):
        return "UNKNOWN", "default-branch comparison unavailable"
    if cmp["status"] not in ("identical", "behind"):
        return "INVALID", f"pinned commit is {cmp['status']} of {branch}, not on it"
    return "OK", f"maintained; untagged pin is on {branch}"


def norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def check_tool(name, version):
    data = get(f"{pypi_api}/pypi/{name}/{version}/json", False)
    if data is None:
        return "INVALID", "release not on PyPI (removed or never published)"
    info = data.get("info") if isinstance(data, dict) else None
    files = data.get("urls") if isinstance(data, dict) else None
    if not isinstance(info, dict) or not isinstance(files, list):
        return "UNKNOWN", "malformed PyPI release metadata"
    if norm(str(info.get("name", ""))) != norm(name) or info.get("version") != version:
        return "UNKNOWN", f"inconsistent PyPI metadata: {info.get('name')}=={info.get('version')}"
    if info.get("yanked") is True:
        return "INVALID", f"release yanked: {str(info.get('yanked_reason') or 'no reason given')[:80]}"
    eligible = [
        f for f in files
        if isinstance(f, dict) and f.get("yanked") is False and f.get("packagetype") in ("bdist_wheel", "sdist")
    ]
    if not eligible:
        return "INVALID", "no unyanked wheel or sdist"
    return "OK", f"available; {len(eligible)} eligible release files"


texts = [p.read_text(encoding="utf-8") for p in sorted(wf_dir.glob("*.y*ml"))]
actions = sorted({m.groups() for t in texts for m in USES_RE.finditer(t)})
tools = sorted({m.groups() for t in texts for m in UVX_RE.finditer(t)})
results = []
for owner, repo, path, sha, tag in actions:
    label = f"action {owner}/{repo}{path or ''}@{sha[:12]}" + (f" ({tag})" if tag else "")
    try:
        results.append((*check_action(owner, repo, sha, tag), label))
    except Unknown as exc:
        results.append(("UNKNOWN", str(exc), label))
for name, version in tools:
    try:
        results.append((*check_tool(name, version), f"uvx {name}=={version}"))
    except Unknown as exc:
        results.append(("UNKNOWN", str(exc), f"uvx {name}=={version}"))
if not actions or not tools:
    results.append(("UNKNOWN", "no pinned Actions or uvx tools discovered", str(wf_dir)))
for state, reason, label in results:
    print(f"[{state}] {label}: {reason}")
counts = {k: sum(r[0] == k for r in results) for k in ("OK", "INVALID", "UNKNOWN")}
print(
    f"Upstream lifecycle: {counts['OK']} OK, {counts['INVALID']} INVALID, {counts['UNKNOWN']} UNKNOWN "
    f"({len(actions)} pinned Actions, {len(tools)} exact uvx tools)"
)
sys.exit(1 if counts["INVALID"] else 3 if counts["UNKNOWN"] else 0)
PY
}

verify_uv_lock() {
  if [[ $# -gt 1 ]]; then
    echo "[ERROR] --verify-uv-lock accepts at most 1 directory argument, got $#" >&2
    return 2
  fi
  local project_dir="${1-$REPO_ROOT}"
  if [[ -n "$project_dir" && "$project_dir" != /* ]]; then
    project_dir="$CALLER_DIR/$project_dir"
  fi
  if [[ ! -d "$project_dir" ]]; then
    echo "[ERROR] Project directory not found for uv lock verification: $project_dir" >&2
    return 1
  fi
  if ! command -v uv >/dev/null 2>&1; then
    echo "[ERROR] uv binary missing on PATH for fail-closed lock verification" >&2
    return 1
  fi
  (
    cd -P -- "$project_dir"
    if [[ ! -f pyproject.toml || -L pyproject.toml ]]; then
      echo "[ERROR] Expected a local pyproject.toml in $PWD" >&2
      exit 1
    fi

    # Keep cache location and offline policy, never inherit uv selection or resolver overrides.
    local key workspace
    for key in "${!UV_@}"; do
      case "$key" in
        UV_CACHE_DIR|UV_OFFLINE) ;;
        *) unset "$key" ;;
      esac
    done
    unset VIRTUAL_ENV CONDA_PREFIX
    local target=(--no-config --project "$PWD" --directory "$PWD" --no-python-downloads)
    # --project still discovers parent workspaces. Only the workspace root owns uv.lock.
    workspace="$(uv workspace dir "${target[@]}")"
    if [[ "$workspace" != "$PWD" ]]; then
      echo "[ERROR] uv workspace root differs from lock target: $PWD" >&2
      exit 1
    fi

    local policy=("${target[@]}" --no-build --exclude-newer "7 days")
    if [[ -e uv.lock || -L uv.lock ]]; then
      if [[ ! -f uv.lock || -L uv.lock ]]; then
        echo "[ERROR] Expected a regular, non-symlink uv.lock in $PWD" >&2
        exit 1
      fi
      uv lock --check "${policy[@]}"
      echo "uv lock --check: PASS (existing uv.lock matches pyproject.toml under exclude-newer)"
    else
      uv lock --dry-run --quiet "${policy[@]}"
      if [[ -e uv.lock || -L uv.lock ]]; then
        echo "[ERROR] uv lock --dry-run unexpectedly created uv.lock" >&2
        exit 1
      fi
      echo "uv lock --dry-run: PASS (pyproject.toml resolves cleanly under exclude-newer; uv.lock stays gitignored)"
    fi
  )
}

verify_sbom_osv() {
  local repo_sbom="$1"
  local py_sbom="$2"
  local osv_json="$3"
  local req_file="$4"
  local workflows_dir="${5:-}"
  local repo_syft_json="${6:-}"
  local action_pins_json="${7:-}"
  python3 - "$repo_sbom" "$py_sbom" "$osv_json" "$req_file" "$workflows_dir" "$repo_syft_json" "$action_pins_json" <<'PY'
import json
import posixpath
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sbom = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
py_sbom = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
osv = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
req_lines = [ln.strip() for ln in Path(sys.argv[4]).read_text(encoding="utf-8").splitlines() if ln.strip()]
wf_dir_arg = sys.argv[5] if len(sys.argv) > 5 else ""
syft_json_arg = sys.argv[6] if len(sys.argv) > 6 else ""
action_pins_arg = sys.argv[7] if len(sys.argv) > 7 else ""

SEALED_ACTION_PINS: dict[tuple[str, str], str] = {
    ("step-security/harden-runner", "a0aec960f8e7f7f2a0335a089fb53d28a4bedeab"): "v2.24.0",
    ("actions/checkout", "3d3c42e5aac5ba805825da76410c181273ba90b1"): "v7.0.1",
    ("actions/setup-python", "6d4fd22b20465ccc0f7354476588e8df7c9ca0e0"): "v7.1.0",
    ("astral-sh/setup-uv", "36300bab3f61b84e19f32b6bd26b7897f3c7e951"): "v10.4.2",
    ("jdx/mise-action", "7e2b3c3d1450331892809a84e22e30e3f52c1e92"): "v5.5.0",
    ("actions/upload-artifact", "cf430e030ddbb5b0abf93d22962f4752f3646cd9"): "v7.0.2",
    (
        "native-agent-stack/.github/.github/workflows/reusable-agy-sota-practice.yml",
        "ab9cf32a1081102b7b3c17c1c2801b690f06ba6a",
    ): "ab9cf32a",
}
if action_pins_arg:
    raw_pins = json.loads(Path(action_pins_arg).read_text(encoding="utf-8"))
    if not isinstance(raw_pins, dict):
        sys.exit("[ERROR] Gate 13 action_pins_json must be a JSON object")
    action_pins: dict[tuple[str, str], str] = {}
    for k, v in raw_pins.items():
        act_k, sha_k = str(k).split("@", 1)
        action_pins[(act_k.lower(), sha_k.lower())] = str(v).strip()
else:
    action_pins = SEALED_ACTION_PINS

pin_re = re.compile(r"^([A-Za-z0-9._-]+)(?:\[[A-Za-z0-9._,-]+\])?==([^\s,;*]+)$")
sha40_re = re.compile(r"^[0-9a-fA-F]{40}$")


def _norm_pep503(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name.strip()).lower()


def _split_gh_purl(purl: str) -> tuple[str, str]:
    action_ref = purl.removeprefix("pkg:github/")
    subpath = ""
    if "#" in action_ref:
        action_ref, subpath = action_ref.split("#", 1)
    if "@" not in action_ref:
        sys.exit(f"[ERROR] Malformed Syft GitHub Actions PURL: {purl!r}")
    act, ver = action_ref.split("@", 1)
    if not act or not ver:
        sys.exit(f"[ERROR] Malformed Syft GitHub Actions PURL: {purl!r}")
    if subpath:
        act = f"{act}/{subpath.lstrip('/')}"
    return act, ver


expected: Counter[tuple[str, str]] = Counter()
for ln in req_lines:
    m = pin_re.match(ln)
    if not m:
        sys.exit(f"[ERROR] Invalid requirement pin line: {ln!r}")
    expected[(_norm_pep503(m.group(1)), m.group(2))] += 1
if not expected:
    sys.exit("[ERROR] Expected requirements pin list is empty")

gh_components = [c for c in sbom.get("components", []) if str(c.get("purl", "")).startswith("pkg:github/")]
if len(gh_components) < 1:
    sys.exit(f"[ERROR] Syft repo SBOM cataloged {len(gh_components)} GitHub Actions components (<1)")
syft_cdx_purls: Counter[str] = Counter()
for comp in gh_components:
    purl = str(comp.get("purl", "")).strip()
    _split_gh_purl(purl)
    syft_cdx_purls[purl] += 1
syft_gh_purls: set[str] = set(syft_cdx_purls)

pinned_sha_count = 0
if wf_dir_arg:
    wf_dir = Path(wf_dir_arg)
    if not wf_dir.is_dir():
        sys.exit(f"[ERROR] Workflows directory not found for Gate 13 reconciliation: {wf_dir}")
    wf_rel_dir = (
        ".github/workflows"
        if wf_dir.parts[-2:] == (".github", "workflows")
        else posixpath.normpath(wf_dir.as_posix().lstrip("/"))
    )
    uses_re = re.compile(r"^\s*(?:-\s*)?uses:\s*['\"]?([^'\"\s#]+)['\"]?(?:\s*#\s*(.+?))?\s*$")
    wf_uses: Counter[tuple[str, str, str]] = Counter()
    wf_action_shas: set[tuple[str, str]] = set()
    wf_comments: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for wf in sorted(wf_dir.glob("*.y*ml")):
        wf_rel = f"{wf_rel_dir}/{wf.name}"
        for ln in wf.read_text(encoding="utf-8").splitlines():
            um = uses_re.match(ln)
            if not um:
                continue
            target = um.group(1).strip()
            if target.startswith("./") or target.startswith("docker://"):
                continue
            if "@" not in target:
                sys.exit(f"[ERROR] Unpinned workflow action missing @SHA in {wf.name}: {target!r}")
            act_raw, ref_raw = target.split("@", 1)
            if not act_raw or not sha40_re.fullmatch(ref_raw):
                sys.exit(
                    f"[ERROR] Workflow action not pinned to 40-char commit SHA in {wf.name}: {target!r}"
                )
            act_l, sha_l = act_raw.lower(), ref_raw.lower()
            expected_tag = action_pins.get((act_l, sha_l))
            if expected_tag is None:
                sys.exit(
                    f"[ERROR] Unsealed workflow action SHA in {wf.name}: "
                    f"{act_l}@{sha_l} is not in the sealed pin registry"
                )
            key = (wf_rel, act_l, sha_l)
            wf_uses[key] += 1
            wf_action_shas.add((act_l, sha_l))
            comment_raw = (um.group(2) or "").strip()
            if comment_raw:
                if not (comment_raw == expected_tag or comment_raw.startswith(expected_tag + " ")):
                    sys.exit(
                        f"[ERROR] Stale/mismatched workflow release comment in {wf.name} for "
                        f"{act_l}@{sha_l}: comment={comment_raw!r}, expected={expected_tag!r}"
                    )
                wf_comments[key].add(comment_raw)

    if syft_json_arg:
        syft_path = Path(syft_json_arg)
        if not syft_path.is_file():
            sys.exit(f"[ERROR] Syft JSON SBOM not found for Gate 13 SHA reconciliation: {syft_path}")
        syft_doc = json.loads(syft_path.read_text(encoding="utf-8"))
        syft_gh_arts = [
            a
            for a in syft_doc.get("artifacts", [])
            if isinstance(a, dict)
            and (a.get("type") == "github-action" or str(a.get("purl", "")).startswith("pkg:github/"))
        ]
        syft_json_purls: Counter[str] = Counter()
        syft_uses: Counter[tuple[str, str, str]] = Counter()
        sha_to_purls: dict[tuple[str, str], set[str]] = defaultdict(set)
        purl_to_shas: dict[str, set[tuple[str, str]]] = defaultdict(set)
        for art in syft_gh_arts:
            purl = str(art.get("purl", "")).strip()
            if not purl.startswith("pkg:github/"):
                sys.exit(f"[ERROR] Syft JSON github-action artifact missing pkg:github/ PURL: {purl!r}")
            purl_act, purl_ver = _split_gh_purl(purl)
            syft_json_purls[purl] += 1
            meta = art.get("metadata")
            if not isinstance(meta, dict):
                sys.exit(f"[ERROR] Syft JSON artifact missing metadata object for {purl!r}")
            val = str(meta.get("value", "")).strip()
            if "@" not in val:
                sys.exit(f"[ERROR] Syft JSON artifact metadata.value missing @SHA for {purl!r}: {val!r}")
            val_act, val_sha = val.split("@", 1)
            if val_act.lower() != purl_act.lower() or not sha40_re.fullmatch(val_sha):
                sys.exit(
                    f"[ERROR] Syft JSON artifact metadata.value SHA/action mismatch for {purl!r}: {val!r}"
                )
            act_l, sha_l = val_act.lower(), val_sha.lower()
            expected_tag = action_pins.get((act_l, sha_l))
            if expected_tag is None:
                sys.exit(
                    f"[ERROR] Unsealed Syft GitHub Action SHA: "
                    f"{act_l}@{sha_l} is not in the sealed pin registry"
                )
            meta_comment = str(meta.get("comment", "")).strip()
            if meta_comment:
                if not (meta_comment == expected_tag or meta_comment.startswith(expected_tag + " ")):
                    sys.exit(
                        f"[ERROR] Syft JSON comment {meta_comment!r} mismatches sealed tag "
                        f"{expected_tag!r} for {act_l}@{sha_l}"
                    )
                if purl_ver != expected_tag and purl_ver.lower() != sha_l:
                    sys.exit(
                        f"[ERROR] Syft JSON PURL version {purl_ver!r} does not match sealed tag "
                        f"{expected_tag!r} or SHA {sha_l!r} for {act_l}"
                    )
            elif purl_ver.lower() != sha_l:
                sys.exit(
                    f"[ERROR] Syft JSON PURL version {purl_ver!r} does not match pinned SHA "
                    f"{sha_l!r} for {act_l}"
                )
            locs = art.get("locations")
            if not isinstance(locs, list) or not locs:
                sys.exit(f"[ERROR] Syft JSON artifact missing locations for {purl!r}")
            for loc in locs:
                loc_path = str(loc.get("path", "")).strip() if isinstance(loc, dict) else ""
                if not loc_path:
                    sys.exit(f"[ERROR] Syft JSON artifact missing location path for {purl!r}")
                raw_loc = loc_path.replace("\\", "/").lstrip("/")
                if not raw_loc or any(seg in {"", ".", ".."} for seg in raw_loc.split("/")):
                    sys.exit(
                        f"[ERROR] Invalid Syft JSON artifact location path for {purl!r}: {loc_path!r}"
                    )
                loc_norm = posixpath.normpath(raw_loc)
                if not loc_norm.startswith(f"{wf_rel_dir}/"):
                    sys.exit(
                        f"[ERROR] Invalid Syft JSON artifact location path for {purl!r}: {loc_path!r}"
                    )
                key = (loc_norm, act_l, sha_l)
                syft_uses[key] += 1
                if meta_comment:
                    comments = wf_comments.get(key, set())
                    if not any(c == meta_comment or c.startswith(meta_comment + " ") for c in comments):
                        sys.exit(
                            f"[ERROR] Syft JSON comment {meta_comment!r} for {key} not present in workflow"
                        )
            sha_to_purls[(act_l, sha_l)].add(purl)
            purl_to_shas[purl].add((act_l, sha_l))

        if syft_json_purls != syft_cdx_purls:
            missing_cdx = sorted((syft_cdx_purls - syft_json_purls).elements())
            extra_syft = sorted((syft_json_purls - syft_cdx_purls).elements())
            sys.exit(
                f"[ERROR] Syft JSON vs CycloneDX GitHub Actions PURL multiset mismatch: "
                f"missing={missing_cdx}, extra={extra_syft}"
            )
        if syft_uses != wf_uses:
            missing_uses = sorted((wf_uses - syft_uses).elements())
            extra_uses = sorted((syft_uses - wf_uses).elements())
            sys.exit(
                f"[ERROR] Workflow vs Syft GitHub Actions pinned SHA multiset mismatch: "
                f"missing={missing_uses}, extra={extra_uses}"
            )
        multi_purl = {k: sorted(v) for k, v in sha_to_purls.items() if len(v) != 1}
        if multi_purl:
            sys.exit(
                f"[ERROR] Pinned workflow action SHA mapped to multiple Syft PURLs: {multi_purl}"
            )
        multi_sha = {k: sorted(v) for k, v in purl_to_shas.items() if len(v) != 1}
        if multi_sha:
            sys.exit(
                f"[ERROR] Multiple distinct workflow commit SHAs collapsed onto one Syft PURL: {multi_sha}"
            )
        pinned_sha_count = len(wf_action_shas)
    else:
        syft_cdx_action_shas: set[tuple[str, str]] = set()
        non_sha_purls: list[str] = []
        for purl in sorted(syft_gh_purls):
            act, ver = _split_gh_purl(purl)
            if not sha40_re.fullmatch(ver):
                non_sha_purls.append(purl)
            else:
                syft_cdx_action_shas.add((act.lower(), ver.lower()))
        if non_sha_purls:
            sys.exit(
                f"[ERROR] Release-tag GitHub Actions PURLs require syft-json metadata to reconcile "
                f"pinned 40-char workflow SHAs: {non_sha_purls}"
            )
        if syft_cdx_action_shas != wf_action_shas:
            missing_wf = sorted(wf_action_shas - syft_cdx_action_shas)
            extra_wf = sorted(syft_cdx_action_shas - wf_action_shas)
            sys.exit(
                f"[ERROR] Workflow vs Syft GitHub Actions pinned SHA set mismatch: "
                f"missing={missing_wf}, extra={extra_wf}"
            )
        pinned_sha_count = len(wf_action_shas)

syft_py: Counter[tuple[str, str]] = Counter(
    (_norm_pep503(str(c.get("name", ""))), str(c.get("version", "")))
    for c in py_sbom.get("components", [])
    if str(c.get("purl", "")).startswith("pkg:pypi/")
)
if syft_py != expected:
    missing = sorted((expected - syft_py).elements())
    extra = sorted((syft_py - expected).elements())
    sys.exit(
        f"[ERROR] Syft Python pins multiset mismatch: expected {sum(expected.values())} pins, "
        f"missing={missing}, extra={extra}"
    )

lock_pkgs: list[dict[str, object]] = []
sbom_pkgs: list[dict[str, object]] = []
for res in osv.get("results", []):
    if not isinstance(res, dict):
        continue
    src = res.get("source")
    stype = src.get("type") if isinstance(src, dict) else None
    pkgs = res.get("packages")
    if not isinstance(pkgs, list):
        continue
    if stype == "lockfile":
        lock_pkgs.extend(p for p in pkgs if isinstance(p, dict))
    elif stype == "sbom":
        sbom_pkgs.extend(p for p in pkgs if isinstance(p, dict))

osv_py: Counter[tuple[str, str]] = Counter()
for item in lock_pkgs:
    pkg = item.get("package")
    if isinstance(pkg, dict):
        osv_py[(_norm_pep503(str(pkg.get("name", ""))), str(pkg.get("version", "")))] += 1
if osv_py != expected:
    missing = sorted((expected - osv_py).elements())
    extra = sorted((osv_py - expected).elements())
    sys.exit(
        f"[ERROR] OSV-Scanner Python pins multiset mismatch: expected {sum(expected.values())} pins, "
        f"missing={missing}, extra={extra}"
    )
osv_gh_purls: set[str] = set()
for item in sbom_pkgs:
    pkg = item.get("package")
    if not isinstance(pkg, dict):
        continue
    purl = str(pkg.get("purl", "")).strip()
    if purl.startswith("pkg:github/"):
        osv_gh_purls.add(purl)
if osv_gh_purls != syft_gh_purls:
    missing_gh = sorted(syft_gh_purls - osv_gh_purls)
    extra_gh = sorted(osv_gh_purls - syft_gh_purls)
    sys.exit(
        f"[ERROR] OSV-Scanner GitHub Actions PURL set mismatch: "
        f"expected {len(syft_gh_purls)} unique PURLs, missing={missing_gh}, extra={extra_gh}"
    )

vulns = 0
for pkgs in (lock_pkgs, sbom_pkgs):
    for item in pkgs:
        v = item.get("vulnerabilities")
        if isinstance(v, list):
            vulns += len(v)
if vulns != 0:
    sys.exit(f"[ERROR] OSV-Scanner reported {vulns} vulnerabilities")
expected_total = sum(expected.values())
sha_note = f" ({pinned_sha_count}/{pinned_sha_count} exact pinned 40-char workflow SHAs)" if wf_dir_arg else ""
print(
    f"Syft + OSV-Scanner: PASS ({len(gh_components)} GitHub SBOM components -> "
    f"{len(osv_gh_purls)}/{len(syft_gh_purls)} exact GitHub Actions PURLs{sha_note} + "
    f"{expected_total}/{expected_total} exact normalized (name,version) pyproject.toml Python pins scanned, 0 vulnerabilities)"
)
PY
}

validate_skill_datasets() {
  local tier3_probe=ready tier3_rc=0 skill_dir
  if [[ -n "${CI:-}" ]]; then
    skillevaluator health-check --tier 3 --json >"$TMP_DIR/tier3.json" 2>"$TMP_DIR/tier3.err" || tier3_rc=$?
    tier3_probe="$(python3 - "$TMP_DIR" "$tier3_rc" <<'PY'
import json
import sys
from pathlib import Path

root, rc = Path(sys.argv[1]), int(sys.argv[2])
missing = {
    "check": "Tier 3 extra",
    "status": "fail",
    "detail": "Tier 3 dependencies are not installed. Install skillevaluator[tier3] and try again.",
}

def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate health-check field")
    return result

def keyless_readiness(checks):
    # SkillEvaluator 1.4.0 emits these four rows when no LLM provider is configured.
    # Match the complete diagnostics: the same labels also report configuration and import errors.
    rows = {row["check"]: (row["status"], row["detail"]) for row in checks}
    docker = rows.pop("docker prerequisite", None)
    return len(checks) == 4 and rows == {
        "CLI package": ("pass", "skillevaluator 1.4.0"),
        "Public LLM provider": ("fail", """No provider is configured.

For NVIDIA Build, set:
  export SKILL_EVAL_LLM_PROVIDER=nv_build
  export NVIDIA_API_KEY='your-api-key'
  Get a key: https://build.nvidia.com

Other SKILL_EVAL_LLM_PROVIDER values and their keys:
  openai     -> OPENAI_API_KEY
  anthropic  -> ANTHROPIC_API_KEY

More providers and setup options:
  https://docs.nvidia.com/skills/skillevaluator/configuration"""),
        "Harbor agents": ("warn", "automatic selection requires a configured provider"),
    } and docker in {
        ("pass", "ready"),
        ("fail", "Docker Compose v2 is required for Tier 3 Docker mode: [Errno 2] No such file or directory: 'docker'"),
        ("fail", "Harbor environment 'docker' is not ready: Docker daemon is not running. Please start Docker and try again."),
    }

def classify(data):
    checks, status = data["tiers"][0]["checks"], data["status"]
    expected = {
        "schema_version": 1, "command": "health-check", "status": status,
        "tiers": [{"tier": "3", "status": status, "checks": checks}],
    }
    if type(data["schema_version"]) is not int or data != expected:
        return "malformed report"
    if not isinstance(checks, list) or not checks or not all(
        isinstance(row, dict) and row.keys() == missing.keys()
        and all(isinstance(value, str) for value in row.values()) and row["check"]
        for row in checks
    ):
        return "malformed report"
    # The pinned CLI reports the worst row status and exits 1 exactly when a row fails.
    rank = ("pass", "warn", "fail")
    if status != max((row["status"] for row in checks), key=rank.index):
        return "malformed report"
    if rc != int(status == "fail"):
        return "process failure"
    if rc == 0:
        return "ready"
    if checks == [missing]:
        return "missing"
    if keyless_readiness(checks):
        return "keyless"

    # Render only local labels, once each, even for repeated or unrecognized upstream names.
    known = (
        "Tier 3 extra", "CLI package", "Public LLM provider", "Agent model plan",
        "Agent runtime credential", "Codex runtime credential", "Claude Code runtime credential",
        "OpenCode runtime credential", "Harbor agents", "docker prerequisite",
    )
    failed = {row["check"] for row in checks if row["status"] == "fail"}
    labels = [name for name in known if name in failed]
    if failed.difference(known):
        labels.append("unrecognized check")
    return "failed checks: " + ", ".join(labels)

if rc not in (0, 1) or (rc == 1 and (root / "tier3.err").stat().st_size):
    state = "process failure"
else:
    try:
        state = classify(json.loads((root / "tier3.json").read_bytes(), object_pairs_hook=unique_fields))
    except (IndexError, KeyError, RecursionError, TypeError, ValueError):
        state = "malformed report"
print(state)
PY
  )"
  fi
  if [[ "$tier3_probe" == missing ]]; then
    echo "[ERROR] Tier 3 health-check (exit $tier3_rc): install skillevaluator[tier3]==1.4.0" >&2
    return "$tier3_rc"
  else
    if [[ "$tier3_probe" == keyless ]]; then
      echo "CI runner with Tier 3 installed and no live provider: running strict static validation (health-check exit 1)"
    elif [[ "$tier3_probe" != ready ]]; then
      echo "[ERROR] Tier 3 health-check (exit $tier3_rc): $tier3_probe" >&2
    fi
    for skill_dir in "${SKILL_DIRS[@]}"; do
      skillevaluator tier3 validate "$skill_dir" --strict
    done
    if [[ "$tier3_probe" != ready && "$tier3_probe" != keyless ]]; then
      return "$((tier3_rc == 0 ? 1 : tier3_rc))"
    fi
    echo "skillevaluator tier3 validate --strict: PASS (${#SKILL_DIRS[@]}/${#SKILL_DIRS[@]} skills)"
  fi
}

if [[ $# -gt 0 ]]; then
  case "$1" in
    --validate-skill-datasets)
      TMP_DIR="$(mktemp -d)"
      trap 'rm -rf "$TMP_DIR"' EXIT
      validate_skill_datasets
      exit 0
      ;;
    --evaluate-skill-inventory)
      shift
      exec python3 scripts/evaluate_skills.py "$@" "${SKILL_DIRS[@]}"
      ;;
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
    --verify-sbom-osv)
      shift
      verify_sbom_osv "$@"
      exit 0
      ;;
    --verify-upstream-lifecycle)
      shift
      verify_upstream_lifecycle "$@"
      exit 0
      ;;
    --verify-uv-lock)
      shift
      verify_uv_lock "$@"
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
MIN_UNITTESTS=109

echo "=== [1/15] Manifest Verification (18/18 gates, double determinism run) ==="
python3 scripts/verify_manifest.py --verify
python3 scripts/verify_manifest.py --verify

echo "=== [2/15] Stdlib Unittest Suite (zero-skip, >=${MIN_UNITTESTS} tests) ==="
UNITTEST_LOG="$TMP_DIR/unittest.log"
if ! AGY_CANONICAL_GATE=1 python3 -m unittest discover -s tests -v >"$UNITTEST_LOG" 2>&1; then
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

echo "=== [6/15] ty Static Type Check & uv Lock Resolution ==="
if command -v uvx >/dev/null 2>&1 && uvx ty==1.4.0 --version >/dev/null 2>&1; then
  uvx ty==1.4.0 check
else
  echo "[WARN] uvx ty==1.4.0 unavailable (offline/uncached); falling back to host ty check" >&2
  ty check
fi
verify_uv_lock

echo "=== [7/15] ShellCheck Static Analysis ==="
shellcheck scripts/*.sh

echo "=== [8/15] Gitleaks Secret Scan ==="
gitleaks dir --redact .
if git rev-parse --verify HEAD >/dev/null 2>&1; then
  gitleaks git --redact .
fi

echo "=== [9/15] Zizmor & Actionlint (via prek) GitHub Actions Gates ==="
zizmor --strict-collection --offline .github/workflows/
# prek invokes bare `actionlint` (pass_filenames = false) so both tracked and untracked on-disk workflows are linted
prek run actionlint --all-files

echo "=== [10/15] SkillEvaluator Tier 1 Keyless Gate (${#SKILL_DIRS[@]}/${#SKILL_DIRS[@]} skills) ==="
SKILLEVAL_ACTUAL_VER=""
SKILLEVAL_VER_RC=0
SKILLEVAL_ACTUAL_VER="$(skillevaluator --version 2>"$TMP_DIR/skilleval_ver.err")" || SKILLEVAL_VER_RC=$?
if [[ "$SKILLEVAL_VER_RC" -ne 0 || ! "$SKILLEVAL_ACTUAL_VER" =~ ^skillevaluator,[[:space:]]+version[[:space:]]+1\.4\.0$ ]]; then
  if command -v uvx >/dev/null 2>&1; then
    echo "[WARN] host skillevaluator (rc=${SKILLEVAL_VER_RC}, out='${SKILLEVAL_ACTUAL_VER:-missing}') != exact 1.4.0; using pinned uvx skillevaluator[tier2,tier3]==1.4.0" >&2
    skillevaluator() { uvx --quiet --from 'skillevaluator[tier2,tier3]==1.4.0' skillevaluator "$@"; }
    SKILLEVAL_VER_RC=0
    SKILLEVAL_ACTUAL_VER="$(skillevaluator --version 2>"$TMP_DIR/skilleval_ver.err")" || SKILLEVAL_VER_RC=$?
  fi
fi
if [[ "$SKILLEVAL_VER_RC" -ne 0 || ! "$SKILLEVAL_ACTUAL_VER" =~ ^skillevaluator,[[:space:]]+version[[:space:]]+1\.4\.0$ ]]; then
  echo "[ERROR] exact skillevaluator==1.4.0 required (rc=${SKILLEVAL_VER_RC}, out='${SKILLEVAL_ACTUAL_VER:-missing}', err='$(cat "$TMP_DIR/skilleval_ver.err" 2>/dev/null || true)')" >&2
  exit 1
fi
for skill_dir in "${SKILL_DIRS[@]}"; do
  skillevaluator tier1 "$skill_dir" --no-llm --output-dir "$TMP_DIR/skilleval/$(basename "$skill_dir")"
done

echo "=== [11/15] SkillEvaluator Tier 3 Strict evals/evals.json Gate (${#SKILL_DIRS[@]}/${#SKILL_DIRS[@]} skills) ==="
validate_skill_datasets

echo "=== [12/15] SkillEvaluator Tier 2 Local Ollama Similarity Check (${#SKILL_DIRS[@]}/${#SKILL_DIRS[@]} skills) ==="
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
python3 - "$TMP_DIR/requirements.txt" <<'PY'
import re
import sys
import tomllib
from pathlib import Path

data = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
pins: list[str] = [str(d).strip() for d in data.get("project", {}).get("dependencies", [])]
for _grp, deps in sorted(data.get("dependency-groups", {}).items()):
    pins.extend(str(d).strip() for d in deps)
pin_re = re.compile(r"^[A-Za-z0-9._-]+(?:\[[A-Za-z0-9._,-]+\])?==[^\s,;*]+$")
if not pins:
    sys.exit("[ERROR] pyproject.toml declared 0 Python pins")
bad = [p for p in pins if not pin_re.match(p)]
if bad:
    sys.exit(f"[ERROR] Unpinned pyproject.toml specs: {bad}")
Path(sys.argv[1]).write_text("\n".join(pins) + "\n", encoding="utf-8")
PY
cd -P .
syft dir:. --exclude './.venv/**' --exclude './.venv-*/**' --exclude './uv.lock' -o cyclonedx-json="$TMP_DIR/sbom.cdx.json" -o syft-json="$TMP_DIR/sbom.syft.json"
syft "file:$TMP_DIR/requirements.txt" -o cyclonedx-json="$TMP_DIR/python-pins.cdx.json"
osv-scanner scan source --no-resolve --format json --all-packages \
  -L "$TMP_DIR/sbom.cdx.json" -L "$TMP_DIR/requirements.txt" >"$TMP_DIR/osv.json"
verify_sbom_osv "$TMP_DIR/sbom.cdx.json" "$TMP_DIR/python-pins.cdx.json" "$TMP_DIR/osv.json" "$TMP_DIR/requirements.txt" ".github/workflows" "$TMP_DIR/sbom.syft.json"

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
