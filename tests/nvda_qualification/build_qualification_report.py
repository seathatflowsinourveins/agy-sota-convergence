"""Assemble nvda-speech-qualification.json from CI metadata and Robot outputs."""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path


def _parse_robot_output(xml_path: Path) -> dict[str, object]:
    if not xml_path.exists():
        return {"present": False, "tests": [], "passed": False}
    tree = ET.parse(xml_path)
    root = tree.getroot()
    tests: list[dict[str, object]] = []
    all_passed = True
    for test_el in root.findall(".//test"):
        status_el = test_el.find("status")
        status = status_el.attrib.get("status", "UNKNOWN") if status_el is not None else "UNKNOWN"
        message = (status_el.text or "").strip() if status_el is not None else ""
        if status != "PASS":
            all_passed = False
        tests.append(
            {
                "name": test_el.attrib.get("name", ""),
                "status": status,
                "message": message,
            }
        )
    if not tests:
        all_passed = False
    return {
        "present": True,
        "passed": all_passed,
        "tests": tests,
    }


def _load_json(path: Path) -> dict[str, object]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--qual-dir", required=True)
    parser.add_argument("--positive-exit-code", type=int, required=True)
    parser.add_argument("--tracker-exit-code", type=int, required=True)
    args = parser.parse_args()

    qual_dir = Path(args.qual_dir)
    env_meta = _load_json(qual_dir / "env-metadata.json")
    installer_meta = _load_json(qual_dir / "installer-metadata.json")
    tracker_transcript = _load_json(qual_dir / "tracker-html" / "tracker-speech-transcript.json")
    empty_transcript = _load_json(
        qual_dir / "tracker-html" / "tracker-empty-speech-transcript.json"
    )

    positive_robot = _parse_robot_output(qual_dir / "positive-control" / "output.xml")
    tracker_robot = _parse_robot_output(qual_dir / "tracker-html" / "output.xml")

    report = {
        "schema_version": "1.1.0",
        "qualification_purpose": (
            "Qualify upstream NVDA 2026.3.1 Chrome speechSpy system-test route on an "
            "ephemeral GitHub-hosted Windows runner against corrected PR #60 freeze "
            "commit 1dab0625abcd168e45a48328b2334c3e50f5734a neutral tracker HTML (4234a766) "
            "and runtime-derived genuine zero-record empty state."
        ),
        "baseline_vs_corrected_comparison": {
            "baseline": {
                "freeze_commit": "eff64ccaa58a2ad5bd79b7be114c5f1138f38d8a",
                "frozen_html_relpath": "plugins/agy-sota-practice/skills/tracker-design/assets/tracker.html",
                "frozen_html_bytes": 7882,
                "frozen_html_sha256": "9914b0ea8bfa12c3fd15322057a34889f16507c08220e16aedf45a3e653132e0",
                "qualification_run_id": "47535028759",
                "qualification_job_id": "145720436024",
                "qualification_commit_sha": "0738250d58688c4d28652fb7c9968c6f252680d1",
                "qualification_run_url": (
                    "https://github.com/seathatflowsinourveins/agy-sota-convergence/actions/runs/47535028759"
                ),
                "outcome": "PASS",
            },
            "corrected": {
                "freeze_commit": "1dab0625abcd168e45a48328b2334c3e50f5734a",
                "freeze_tree": "85e4a2e5ed27e4029aba5dba8dfda20c32687382",
                "frozen_html_relpath": env_meta.get("frozen_html_relpath"),
                "frozen_html_bytes": env_meta.get("frozen_html_bytes"),
                "frozen_html_sha256": env_meta.get("frozen_html_sha256"),
                "qualification_run_id": env_meta.get("run_id"),
                "qualification_commit_sha": env_meta.get("commit_sha"),
                "qualification_run_url": env_meta.get("run_url"),
                "key_changes_from_baseline": [
                    "Scoped text/font/background theme properties to <main>.",
                    "Added min-inline-size: 9rem on final table header column.",
                    "Distinguished genuine empty data (rows.length === 0 -> 'No records in this register.' with filters hidden) from zero filter matches.",
                ],
            },
        },
        "speech_channel_distinction": {
            "captured_channel": "NVDA internal speechSpy (speechSpySynthDriver + speechSpyGlobalPlugin)",
            "distinct_from_audio_playback": (
                "Captures NVDA speech command sequences directly inside NVDA's speech pipeline; "
                "does not record or verify OS audio playback or TTS audio hardware."
            ),
            "distinct_from_browser_axtree": (
                "Captures NVDA's actual screen-reader speech utterances generated from its native "
                "Windows virtual buffer / UIA / IAccessible2 interaction with Chrome; does not query "
                "Chrome DevTools Protocol (CDP) or dump the browser accessibility tree."
            ),
        },
        "environment": env_meta,
        "installer": installer_meta,
        "positive_control": {
            "suite": "chromeTests.robot",
            "tag": "chrome_table",
            "test_filter": "Table sayAll commands",
            "exit_code": args.positive_exit_code,
            "robot_result": positive_robot,
        },
        "frozen_neutral_html_test": {
            "suite": "home219_tracker_qual.robot",
            "tag": "home219_tracker_qual",
            "exit_code": args.tracker_exit_code,
            "robot_result": tracker_robot,
            "speech_spy_transcript": tracker_transcript,
            "genuine_empty_data_speech_spy_transcript": empty_transcript,
        },
        "overall_passed": (
            args.positive_exit_code == 0
            and args.tracker_exit_code == 0
            and bool(positive_robot.get("passed"))
            and bool(tracker_robot.get("passed"))
        ),
    }

    out_path = qual_dir / "nvda-speech-qualification.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote {out_path} (overall_passed={report['overall_passed']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
