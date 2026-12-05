#!/usr/bin/env python3
"""Read-only effective-storage preflight for operational paths on WSL and other Linux hosts.

Resolves each path through symlinks, finds its covering mount in /proc/self/mountinfo (bind
mounts carry the source filesystem type) and classifies it by declared role:

- hot: persistent operational state (worktree, Git dirs, outputs). DrvFs/9p and tmpfs refuse.
- scratch: ephemeral working space. DrvFs/9p refuse; tmpfs is accepted.
- cold: an explicitly declared backup location. Accepted on any filesystem, never as hot storage.

Exit 0 when every path is accepted, 1 when any is refused, 3 when evidence is unknown, 2 on usage.
Hosts without /proc/self/mountinfo (macOS, Windows) report not applicable and exit 0.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

LIVE_MOUNTINFO = Path("/proc/self/mountinfo")
WINDOWS_FSTYPES = frozenset(("9p", "v9fs", "drvfs"))
VOLATILE_FSTYPES = frozenset(("tmpfs", "ramfs"))
DRIVE_SOURCE_RE = re.compile(r"^[A-Za-z]:[\\/]")
OCTAL_RE = re.compile(r"\\([0-7]{3})")


def parse_mountinfo(text: str) -> list[tuple[str, str, str, str]]:
    """Return (mount point, fstype, source, options) rows; raise ValueError if malformed."""
    rows = []
    for line in text.splitlines():
        head, sep, tail = line.partition(" - ")
        fields, rest = head.split(), tail.split()
        if not sep or len(fields) < 6 or len(rest) < 2:
            raise ValueError(f"malformed mountinfo line: {line[:80]!r}")
        point = OCTAL_RE.sub(lambda m: chr(int(m[1], 8)), fields[4])
        rows.append((point, rest[0], rest[1], ",".join([fields[5], *rest[2:]])))
    if not rows:
        raise ValueError("empty mountinfo")
    return rows


def covering_mount(path: str, rows: list[tuple[str, str, str, str]]) -> tuple[str, ...] | None:
    best: tuple[str, ...] | None = None
    for row in rows:  # Later rows over-mount earlier ones at the same point.
        if path == row[0] or path.startswith(row[0].rstrip("/") + "/"):
            if best is None or len(row[0]) >= len(best[0]):
                best = row
    return best


def classify(paths: list[tuple[str, str]], rows: list[tuple[str, str, str, str]]) -> list[dict]:
    """Classify (role, path) pairs; a hot path inside a declared cold location also refuses."""
    cold = [os.path.realpath(p) for role, p in paths if role == "cold"]
    results = []
    for role, path in paths:
        real = os.path.realpath(path)
        entry = {"role": role, "path": path, "effective": real, "redirected": real != path}
        row = covering_mount(real, rows)
        if row is None:
            results.append({**entry, "verdict": "unknown", "reason": "no covering mount"})
            continue
        point, fstype, source, options = row
        entry.update(mount=point, fstype=fstype)
        windows = (
            fstype in WINDOWS_FSTYPES
            or "aname=drvfs" in options
            or bool(DRIVE_SOURCE_RE.match(source))
        )
        inside_cold = any(real == c or real.startswith(c.rstrip("/") + "/") for c in cold)
        if role == "cold":
            verdict, reason = "accepted", "declared cold backup location"
        elif windows:
            verdict, reason = "refused", "DrvFs/9p mount is not native Linux storage"
        elif role == "hot" and inside_cold:
            verdict, reason = "refused", "hot path inside a declared cold backup location"
        elif role == "hot" and fstype in VOLATILE_FSTYPES:
            verdict, reason = "refused", "volatile filesystem cannot hold persistent hot state"
        else:
            verdict, reason = "accepted", f"native {fstype} storage"
        results.append({**entry, "verdict": verdict, "reason": reason})
    return results


def repo_paths(repo: Path) -> list[str]:
    """Return the worktree, its Git directory and the common Git directory."""
    paths, dot = [str(repo)], repo / ".git"
    gitdir = dot
    if dot.is_file():
        gitdir = Path(dot.read_text(encoding="utf-8").partition("gitdir:")[2].strip())
        gitdir = gitdir if gitdir.is_absolute() else repo / gitdir
    paths.append(str(gitdir))
    common = gitdir / "commondir"
    if common.is_file():
        paths.append(os.path.normpath(gitdir / common.read_text(encoding="utf-8").strip()))
    return list(dict.fromkeys(paths))


def preflight(paths: list[tuple[str, str]], mountinfo: Path | None = None) -> dict:
    source = mountinfo or LIVE_MOUNTINFO
    report: dict = {"mountinfo": str(source), "replayed": mountinfo is not None, "paths": []}
    try:
        rows = parse_mountinfo(source.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if mountinfo is None and not sys.platform.startswith("linux"):
            return {**report, "applicable": False, "platform": sys.platform, "status": "ok"}
        return {**report, "applicable": True, "status": "unknown", "error": "mountinfo missing"}
    except (OSError, ValueError) as exc:
        return {**report, "applicable": True, "status": "unknown", "error": str(exc)}
    report.update(applicable=True, paths=classify(paths, rows))
    verdicts = {r["verdict"] for r in report["paths"]}
    report["status"] = (
        "refused" if "refused" in verdicts else "unknown" if "unknown" in verdicts else "ok"
    )
    return report


def repo_storage(repo: Path | None = None) -> tuple[dict, list[dict[str, str]]]:
    """Hygiene-audit hook: classify this repository's worktree and Git directories as hot."""
    root = repo or Path(__file__).resolve().parents[1]
    report = preflight([("hot", p) for p in repo_paths(root)])
    findings = [
        {"severity": "HIGH", "code": f"WSL_HOT_STORAGE_{r['verdict'].upper()}", "detail": str(r)}
        for r in report["paths"]
        if r["verdict"] != "accepted"
    ]
    if report["status"] == "unknown" and not findings:
        findings.append(
            {"severity": "HIGH", "code": "WSL_HOT_STORAGE_UNKNOWN", "detail": str(report)}
        )
    return report, findings


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Read-only effective-storage preflight.")
    p.add_argument("--repo", type=Path, help="Add a worktree and its Git directories as hot.")
    for role in ("hot", "scratch", "cold"):
        p.add_argument(f"--{role}", action="append", default=[], metavar="PATH")
    p.add_argument("--mountinfo", type=Path, help="Replay a captured or synthetic mount table.")
    args = p.parse_args(argv)
    paths = [("hot", path) for path in repo_paths(args.repo.resolve())] if args.repo else []
    paths += [(role, path) for role in ("hot", "scratch", "cold") for path in getattr(args, role)]
    if not paths:
        p.error("give --repo or at least one --hot/--scratch/--cold path")
    report = preflight(paths, args.mountinfo)
    print(json.dumps(report, indent=2, sort_keys=True))
    return {"ok": 0, "refused": 1}.get(report["status"], 3)


if __name__ == "__main__":
    raise SystemExit(main())
