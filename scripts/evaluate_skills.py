"""Run the hosted SkillEvaluator gate on repo skills and pinned upstream trees."""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADR = ROOT / "docs/adrs/ADR-0009-L7-tri-layer-compounding-memory.md"
BASELINE = ROOT / ".agents/templates/skillspector.global-baseline.yaml"
PIN_ROW = re.compile(
    r"\| \[([a-z0-9-]+)\]\(https://github\.com/([\w-]+/[\w-]+)/(tree|blob)/"
    r"([a-f0-9]{40})/skills/\1(?:/SKILL\.md)?\) \| "
    r"(Skill directory tree|Installed `?SKILL\.md`? blob) \| `([a-f0-9]{40})` \|"
)
KNOWN_PARTIAL = {"security-audit": (15, 20), "systematic-debugging": (4, 6)}
FORBIDDEN = {"age.txt", "auth.json", "config.json", "mcp_config.json", "mcp_oauth_tokens.json"}
EMBEDDING_HOST = "127.0.0.1"
EMBEDDING_PORT = 18085
PROGRESS_TICKER_RE = re.compile(
    r"^\[\d+/\d+\]\s+\S+\s+(?:\.\.\.|done in \S+ \(ok(?:, \d+ warning\(s\))?\))$"
)


def _exact_int(val: object) -> int | None:
    return val if type(val) is int else None


def _diag_tail(text: str | None, limit: int = 240) -> str:
    kept = [
        line.strip()
        for line in (text or "").splitlines()
        if line.strip() and not PROGRESS_TICKER_RE.match(line.strip())
    ]
    collapsed = " ".join(kept)
    if len(collapsed) <= limit:
        return collapsed
    return "..." + collapsed[-(limit - 3) :]


def _failed_validator_summary(report: dict[str, object], limit: int = 8) -> list[str]:
    results = report.get("results")
    if not isinstance(results, list):
        return []
    summary: list[str] = []
    for row in results:
        if not isinstance(row, dict):
            continue
        if row.get("passed") is True and not row.get("skipped"):
            continue
        vname = str(row.get("validator") or "unknown")
        if row.get("skipped"):
            vname += "[skipped]"
        tags: list[str] = []
        findings = row.get("findings")
        if isinstance(findings, list):
            for f in findings:
                if not isinstance(f, dict):
                    continue
                sev = str(f.get("severity") or "").strip()
                chk = str(f.get("check_name") or f.get("category") or "").strip()
                tag = f"{sev}:{chk}" if sev and chk else (chk or sev)
                if tag and tag not in tags:
                    tags.append(tag)
                if len(tags) >= 3:
                    break
        summary.append(f"{vname}({','.join(tags)})" if tags else vname)
        if len(summary) >= limit:
            break
    return summary


def check_prerequisites() -> None:
    """Fail fast before network fetches when CLIs are missing or 127.0.0.1:18085 refuses TCP.

    Loopback TCP accept checks port connectivity only; tier2() enforces the OpenAI
    /v1/embeddings bge-small contract and collection coverage fail-closed.
    """
    missing = [exe for exe in ("skillevaluator", "skillspector") if shutil.which(exe) is None]
    if missing:
        raise ValueError(
            "missing required executable(s) on PATH: "
            + ", ".join(missing)
            + " (provision skillevaluator[tier2,tier3]==1.3.1 and skillspector==2.13.7)"
        )
    try:
        with socket.create_connection((EMBEDDING_HOST, EMBEDDING_PORT), timeout=2):
            pass
    except OSError as exc:
        raise ValueError(
            f"local bge-small embedding server not reachable at http://{EMBEDDING_HOST}:{EMBEDDING_PORT}/v1 "
            f"({type(exc).__name__}); start the pinned llama-server (see .github/workflows/sota-convergence-gates.yml)"
        ) from None


def stage_skills(work: Path, repo_skills: list[str]) -> dict[str, int]:
    """Stage skills in an isolated root using the sealed ADR's immutable inventory."""
    if not repo_skills:
        raise ValueError("at least one repository skill path is required")
    rows = [
        match.groups()
        for line in ADR.read_text().splitlines()
        if (match := PIN_ROW.fullmatch(line))
    ]
    if len(rows) != 9 or len({row[0] for row in rows}) != len(rows):
        raise ValueError(
            "ADR-0009 skill provenance table must declare nine distinct global entries"
        )

    stage = work / "skills"
    stage.mkdir()
    sources = {}
    for name, repo, kind, commit, role, oid in rows:
        if kind == "blob" and repo == "stablyai/orca" and role.startswith("Installed"):
            print(f"Inventory {name}: provider-owned Orca stub {oid}", flush=True)
            continue
        if kind != "tree" or role != "Skill directory tree":
            raise ValueError(f"{name}: invalid source classification")
        if (repo, commit) not in sources:
            source = work / f"source-{len(sources)}"
            subprocess.run(["git", "init", "-q", str(source)], check=True)
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(source),
                    "fetch",
                    "-q",
                    "--depth=1",
                    f"https://github.com/{repo}.git",
                    commit,
                ],
                check=True,
            )
            sources[repo, commit] = source
        git = ["git", "-C", str(sources[repo, commit])]
        tree = subprocess.check_output(
            [*git, "rev-parse", f"{commit}:skills/{name}"], text=True
        ).strip()
        if tree != oid:
            raise ValueError(f"{name}: tree does not match ADR-0009")
        archive = work / f"{name}.tar"
        subprocess.run([*git, "archive", f"--output={archive}", oid], check=True)
        with tarfile.open(archive) as tar:
            members = tar.getmembers()
            if any(
                not (item.isfile() or item.isdir()) or protected(Path(item.name))
                for item in members
            ):
                raise ValueError(f"{name}: protected or non-regular upstream path")
            tar.extractall(stage / name, filter="data")
        print(f"Inventory {name}: pinned upstream tree {oid}", flush=True)

    for source in map(Path, repo_skills):
        if not (source / "SKILL.md").is_file() or any(
            item.is_symlink() or protected(item.relative_to(source)) for item in source.rglob("*")
        ):
            raise ValueError(f"{source.name}: missing SKILL.md or protected or linked path")
        dest = stage / source.name
        if dest.exists():
            raise ValueError(f"{source.name}: duplicate staged skill name")
        shutil.copytree(source, dest)
        print(f"Inventory {source.name}: repository skill", flush=True)

    return {
        skill.name: sum(p.is_file() for p in skill.rglob("*")) for skill in sorted(stage.iterdir())
    }


def protected(path: Path) -> bool:
    return any(part.lower().startswith(".env") or part.lower() in FORBIDDEN for part in path.parts)


def _emit_tier1_diag(
    name: str,
    reason: str,
    evaluator: subprocess.CompletedProcess[str],
    scan: subprocess.CompletedProcess[str],
    *,
    failed_validators: list[str] | None = None,
) -> None:
    parts = [f"[DIAG] Tier 1 {name}: {reason}"]
    if failed_validators:
        parts.append(f"failed_validators={failed_validators}")
    else:
        eval_tail = _diag_tail(evaluator.stderr) or _diag_tail(evaluator.stdout)
        if eval_tail:
            parts.append(f"evaluator_tail={eval_tail!r}")
    scan_tail = _diag_tail(scan.stderr)
    if scan_tail:
        parts.append(f"scanner_stderr={scan_tail!r}")
    print("; ".join(parts), file=sys.stderr, flush=True)


def tier1(work: Path, name: str, expected: int) -> bool:
    skill = work / "skills" / name
    baseline = ["--baseline", str(BASELINE)] if name in KNOWN_PARTIAL else []
    evaluator = subprocess.run(
        [
            "skillevaluator",
            "tier1",
            str(skill),
            "--no-llm",
            "-r",
            "json",
            "-o",
            str(work / name),
            *(["--skillspector-baseline", str(BASELINE)] if baseline else []),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    rc = evaluator.returncode
    # SkillEvaluator's portable report records scan status. The upstream scanner
    # report carries its file ledger and inspection counts.
    scan = subprocess.run(
        ["skillspector", "scan", str(skill), "--no-llm", "--format", "json", *baseline],
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        report = json.loads((work / name / "skillevaluator-tier1.json").read_bytes())
        coverage = json.loads(scan.stdout)["analysis_completeness"]
        inspected = coverage["fully_inspected_files"]
        status = report["overall_status"]
        total_skipped = _exact_int(report["total_skipped"])
        total_errors = _exact_int(report["total_errors"])
        security = next(row for row in report["results"] if row["validator"] == "Security Scan")
        clean = (
            report["version"] == "1.3.1"
            and security["scanners"] == {"skillspector": "2.13.7"}
            and report["severity_counts"]["critical"] == report["severity_counts"]["high"] == 0
            and total_skipped == 0
            # SkillSpector also exits 1 when its raw findings exceed its policy.
            # SkillEvaluator applies artifact-role filtering and gates those findings.
            and scan.returncode in (0, 1)
        )
        coverage_status = coverage["status"]
        complete_counts = (
            coverage["total_components"] == expected
            and coverage["entirely_uninspected_files"] == 0
            and coverage["partially_inspected_files"] == expected - inspected
            and coverage["execution_successful"] is True
        )
        passed = (
            rc == 0
            and status == "passed"
            and report["overall_passed"] is True
            and total_errors == 0
            and report["incomplete_scans"] == []
            and coverage_status in {"complete", "complete_with_caveats"}
            and inspected == expected
        )
        partial = (
            rc == 1
            and status == "incomplete"
            and report["overall_passed"] is False
            and total_errors == 1
            and report["incomplete_scans"] == ["skillspector"]
            and coverage_status == "partial"
            and KNOWN_PARTIAL.get(name) == (inspected, expected)
            and security["skillspector_applicability"]["kept_issues"] == 0
            and "reports incomplete analysis (status 'partial')" in security["legacy"]["errors"][0]
            and sum(
                row["reason_code"] == "static_parse_limit" for row in coverage["ledger_exceptions"]
            )
            == expected - inspected
        )
        accepted = clean and complete_counts and (passed or partial)
        label = "ERROR"
        if accepted:
            label = "PASS" if passed else "INCOMPLETE (documented upstream scan bounds)"
        print(
            f"Tier 1 {name}: {label}; inspected={inspected}/{expected}; "
            f"evaluator_exit={rc}; scanner_exit={scan.returncode}; scanner_status={coverage_status}",
            flush=True,
        )
        if not accepted:
            _emit_tier1_diag(
                name,
                (
                    f"status={status!r}, total_errors={report['total_errors']!r}, "
                    f"total_skipped={report['total_skipped']!r}, "
                    f"incomplete_scans={report['incomplete_scans']!r}, "
                    f"severity_counts={report['severity_counts']!r}, "
                    f"clean={clean}, complete_counts={complete_counts}"
                ),
                evaluator,
                scan,
                failed_validators=_failed_validator_summary(report),
            )
        return accepted
    except (IndexError, KeyError, OSError, StopIteration, TypeError, ValueError) as exc:
        print(
            f"Tier 1 {name}: ERROR; inspected=unknown/{expected}; "
            f"evaluator_exit={rc}; scanner_exit={scan.returncode}",
            flush=True,
        )
        _emit_tier1_diag(name, f"{type(exc).__name__}: {exc}", evaluator, scan)
        return False


def tier2(work: Path, skills: dict[str, int]) -> bool:
    output = work / "similarity"
    rc = subprocess.run(
        [
            "skillevaluator",
            "similarity-check",
            str(work / "skills"),
            "--type",
            "skill",
            "--threshold",
            "0.75",
            "-r",
            "json",
            "-o",
            str(output),
        ],
        env=os.environ
        | {
            "SKILL_EVAL_EMBEDDING_PROVIDER": "openai-compatible",
            "SKILL_EVAL_EMBEDDING_BASE_URL": "http://127.0.0.1:18085/v1",
            "SKILL_EVAL_EMBEDDING_MODEL": "bge-small",
            "SKILL_EVAL_EMBEDDING_API_KEY": "local",
        },
        check=False,
    ).returncode
    print(f"Tier 2 collection: evaluator_exit={rc}", flush=True)
    verified = subprocess.run(
        [
            "bash",
            "scripts/check.sh",
            "--verify-sim-json",
            str(output),
            "bge-small@0.75",
            str(len(skills)),
            "advisory-medium",
        ],
        check=False,
    ).returncode
    if rc or verified:
        print("Tier 2 collection: ERROR or INCOMPLETE", flush=True)
        return False
    report = json.loads((output / "skillevaluator-similarity.json").read_bytes())
    matches = {name: 0 for name in skills}
    for result in report["results"]:
        for finding in result["findings"]:
            pair = finding["metadata"]
            left, right = pair["path_a"], pair["path_b"]
            matches[left] += 1
            matches[right] += 1
            print(
                f"Tier 2 {finding['severity']}: {left} / {right}; score={pair['score']}", flush=True
            )
    for name, count in matches.items():
        print(f"Tier 2 {name}: indexed=1/1 SKILL.md; matches={count}", flush=True)
    return True


def main() -> int:
    try:
        repo_skills = sys.argv[1:]
        if not repo_skills:
            raise ValueError("at least one repository skill path is required")
        check_prerequisites()
        with tempfile.TemporaryDirectory(prefix="agy-skill-eval-") as temp:
            work = Path(temp)
            skills = stage_skills(work, repo_skills)
            results = [tier1(work, name, expected) for name, expected in skills.items()]
            comparison_passed = tier2(work, skills)
            return int(not (all(results) and comparison_passed))
    except (KeyError, OSError, subprocess.CalledProcessError, ValueError) as exc:
        print(f"[ERROR] Skill inventory evaluation: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
