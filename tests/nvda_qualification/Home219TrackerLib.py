"""Robot Framework library for qualifying NVDA 2026.3.1 Chrome speechSpy on frozen tracker.html.

Uses upstream NVDA SystemTestSpy (speechSpySynthDriver / speechSpyGlobalPlugin)
via NvdaLib and WindowsLib. Does not use CDP or browser AXTree inspection.
"""

from __future__ import annotations

import datetime as _datetime
import hashlib as _hashlib
import json as _json
import re as _re
from pathlib import Path as _Path

import _chromeArgs  # ty: ignore[import-not-found]
import NvdaLib as _NvdaLib  # ty: ignore[import-not-found]
import WindowsLib as _WindowsLib  # ty: ignore[import-not-found]
from robot.libraries.BuiltIn import BuiltIn as _BuiltIn  # ty: ignore[import-not-found]
from robot.libraries.Process import Process as _ProcessLib  # ty: ignore[import-not-found]
from SystemTestSpy import _blockUntilConditionMet, _getLib  # ty: ignore[import-not-found]
from SystemTestSpy.windows import GetWindowWithTitle, Window  # ty: ignore[import-not-found]

_builtIn: _BuiltIn = _BuiltIn()
_process: _ProcessLib = _getLib("Process")
_windowsLib: _WindowsLib = _getLib("WindowsLib")


class Home219TrackerLib:
    """Qualifies NVDA speechSpy output on the unmodified frozen neutral tracker HTML."""

    _chromeWindow: Window | None = None
    _processHandle: int | None = None
    _pageTitle = "Evidence register"

    @staticmethod
    def _capture_key(
        key: str,
        wait_for_substring: str | None = None,
        extra_settle_seconds: float = 0.25,
    ) -> dict[str, object]:
        spy = _NvdaLib.getSpyLib()
        spy.wait_for_speech_to_finish()
        before_last_index = spy.get_last_speech_index()
        start_index = spy.get_next_speech_index()
        spy.emulateKeyPress(key)
        spy.wait_for_speech_to_finish(speechStartedIndex=start_index)
        matched_async = None
        if wait_for_substring:
            matched_idx = spy.wait_for_specific_speech_no_raise(
                wait_for_substring,
                afterIndex=before_last_index,
                maxWaitSeconds=3.0,
            )
            matched_async = matched_idx is not None
            spy.wait_for_speech_to_finish()
        elif extra_settle_seconds > 0:
            _builtIn.sleep(f"{extra_settle_seconds} seconds")
            spy.wait_for_speech_to_finish()
        speech = spy.get_speech_at_index_until_now(start_index)
        _builtIn.log(f"[speechSpy] key={key!r} -> {speech!r}")
        result: dict[str, object] = {
            "key": key,
            "speech": speech,
        }
        if wait_for_substring is not None:
            result["waited_for_substring"] = wait_for_substring
            result["matched_async_substring"] = matched_async
        return result

    def close_tracker_chrome_tab(self) -> None:
        spy = _NvdaLib.getSpyLib()
        if Home219TrackerLib._chromeWindow is None:
            _builtIn.log("No tracker Chrome window recorded; skipping tab close.", level="WARN")
            return
        if _windowsLib.isWindowInForeground(Home219TrackerLib._chromeWindow):
            spy.emulateKeyPress("control+w")
        if Home219TrackerLib._processHandle is not None:
            _process.wait_for_process(
                Home219TrackerLib._processHandle,
                timeout=_datetime.timedelta(seconds=10),
                on_timeout="continue",
            )
        Home219TrackerLib._chromeWindow = None
        Home219TrackerLib._processHandle = None

    def _open_and_focus_document(self, html_path: str) -> dict[str, object]:
        spy = _NvdaLib.getSpyLib()
        spy.wait_for_speech_to_finish()
        Home219TrackerLib._processHandle = _process.start_process(
            f'start /wait {_chromeArgs.getChromeArgs()} "{html_path}"',
            shell=True,
            alias="home219ChromeStart",
        )
        _process.process_should_be_running(Home219TrackerLib._processHandle)
        title_pattern = _re.compile(rf"^{_re.escape(self._pageTitle)}")
        success, Home219TrackerLib._chromeWindow = _blockUntilConditionMet(
            getValue=lambda: GetWindowWithTitle(
                title_pattern,
                lambda msg: _builtIn.log(msg, "DEBUG"),
            ),
            giveUpAfterSeconds=15,
            shouldStopEvaluator=lambda win: win is not None,
            intervalBetweenSeconds=0.5,
            errorMessage="Unable to get Chrome window for Evidence register",
        )
        if not success or Home219TrackerLib._chromeWindow is None:
            _builtIn.fatal_error("Unable to get Chrome window for Evidence register")

        _windowsLib.logForegroundWindowTitle()
        title_speech = _NvdaLib.getSpeechAfterKey("NVDA+t")
        if not title_pattern.search(title_speech):
            _windowsLib.taskSwitchToItemMatching(targetWindowNamePattern=title_pattern)
            _windowsLib.logForegroundWindowTitle()
            title_speech = _NvdaLib.getSpeechAfterKey("NVDA+t")
            if not title_pattern.search(title_speech):
                raise AssertionError(f"NVDA unable to report Chrome title; got: {title_speech!r}")

        spy.wait_for_speech_to_finish()
        address_bar = _NvdaLib.getSpeechAfterKey("alt+d")
        if "Address and search bar" not in address_bar:
            address_bar = _NvdaLib.getSpeechAfterKey("nvda+tab")

        focus_doc = self._capture_key("control+F6", extra_settle_seconds=0.5)
        top_doc = self._capture_key("control+home", extra_settle_seconds=0.3)
        current_line = self._capture_key("NVDA+upArrow", extra_settle_seconds=0.2)
        return {
            "window_title_speech": title_speech,
            "address_bar_speech": address_bar,
            "focus_document": focus_doc,
            "control_home": top_doc,
            "top_line": current_line,
        }

    def qualify_frozen_tracker_html(self, html_path: str, transcript_out_path: str) -> None:
        resolved_html = _Path(html_path).resolve()
        html_bytes = resolved_html.read_bytes()
        html_sha256 = _hashlib.sha256(html_bytes).hexdigest()
        if not html_sha256.startswith("9914b0ea"):
            raise AssertionError(
                f"Unexpected tracker HTML SHA-256 {html_sha256}; expected prefix 9914b0ea"
            )

        transcript: dict[str, object] = {
            "html_path": str(resolved_html),
            "html_sha256": html_sha256,
            "html_bytes": len(html_bytes),
            "page_load_and_focus": {},
            "select_waiting_filter": [],
            "activate_clear_filter": [],
            "keyboard_table_navigation": [],
            "assertions": [],
            "full_session_speech_dump": "",
        }
        assertions: list[dict[str, object]] = []

        def _check(name: str, condition: bool, detail: str) -> None:
            assertions.append({"name": name, "passed": bool(condition), "detail": detail})
            if not condition:
                raise AssertionError(f"Assertion failed [{name}]: {detail}")

        try:
            transcript["page_load_and_focus"] = self._open_and_focus_document(str(resolved_html))

            # (a) Selecting/filtering Waiting
            waiting_steps: list[dict[str, object]] = []
            waiting_steps.append(self._capture_key("c"))
            waiting_steps.append(self._capture_key("enter"))
            waiting_steps.append(
                self._capture_key("downArrow", wait_for_substring="1 of 4 records")
            )
            waiting_steps.append(
                self._capture_key("downArrow", wait_for_substring="1 of 4 records")
            )
            waiting_steps.append(self._capture_key("escape"))
            transcript["select_waiting_filter"] = waiting_steps

            waiting_combined = "\n".join(str(s["speech"]) for s in waiting_steps)
            _check(
                "status_combobox_announced",
                "Status" in str(waiting_steps[0]["speech"])
                and "combo box" in str(waiting_steps[0]["speech"]).lower(),
                f"got: {waiting_steps[0]['speech']!r}",
            )
            _check(
                "waiting_option_spoken",
                "Waiting" in str(waiting_steps[3]["speech"]),
                f"got: {waiting_steps[3]['speech']!r}",
            )
            _check(
                "waiting_live_status_spoken",
                "1 of 4 records" in waiting_combined,
                f"got: {waiting_combined!r}",
            )

            # (b) Activating Clear
            clear_steps: list[dict[str, object]] = []
            clear_steps.append(self._capture_key("b"))
            clear_steps.append(self._capture_key("enter", wait_for_substring="4 of 4 records"))
            transcript["activate_clear_filter"] = clear_steps

            clear_combined = "\n".join(str(s["speech"]) for s in clear_steps)
            _check(
                "clear_button_announced",
                "Clear filter" in str(clear_steps[0]["speech"])
                and "button" in str(clear_steps[0]["speech"]).lower(),
                f"got: {clear_steps[0]['speech']!r}",
            )
            _check(
                "clear_live_status_spoken",
                "4 of 4 records" in clear_combined,
                f"got: {clear_combined!r}",
            )

            # (c) Keyboard table navigation (browse mode table keys)
            table_steps: list[dict[str, object]] = []
            table_steps.append(self._capture_key("t"))
            table_steps.append(self._capture_key("downArrow"))
            table_steps.append(self._capture_key("control+alt+rightArrow"))
            table_steps.append(self._capture_key("control+alt+downArrow"))
            table_steps.append(self._capture_key("control+alt+rightArrow"))
            table_steps.append(self._capture_key("control+alt+downArrow"))
            table_steps.append(self._capture_key("control+alt+leftArrow"))
            table_steps.append(self._capture_key("control+alt+leftArrow"))
            transcript["keyboard_table_navigation"] = table_steps

            table_combined = "\n".join(str(s["speech"]) for s in table_steps)
            _check(
                "table_entered_with_caption",
                "table" in str(table_steps[0]["speech"]).lower()
                and "Evidence and next actions" in str(table_steps[0]["speech"]),
                f"got: {table_steps[0]['speech']!r}",
            )
            _check(
                "first_header_cell_item_announced",
                "Item" in str(table_steps[1]["speech"]),
                f"got: {table_steps[1]['speech']!r}",
            )
            _check(
                "column_header_status_announced",
                "Status" in str(table_steps[2]["speech"])
                and "column 2" in str(table_steps[2]["speech"]).lower(),
                f"got: {table_steps[2]['speech']!r}",
            )
            _check(
                "row_header_and_cell_announced",
                "Read draft" in str(table_steps[3]["speech"])
                and "Ready" in str(table_steps[3]["speech"]),
                f"got: {table_steps[3]['speech']!r}",
            )
            _check(
                "reason_column_header_and_cell_announced",
                "Reason" in str(table_steps[4]["speech"])
                and "The draft is available for review." in str(table_steps[4]["speech"]),
                f"got: {table_steps[4]['speech']!r}",
            )
            _check(
                "waiting_row_header_and_cell_announced",
                "Replace the label on the north entrance temperature logger" in table_combined
                and "Waiting" in str(table_steps[6]["speech"]),
                f"got: {table_steps[6]['speech']!r}",
            )
        finally:
            transcript["assertions"] = assertions
            try:
                transcript["full_session_speech_dump"] = _NvdaLib.getSpyLib().get_all_speech()
            except Exception as exc:  # pragma: no cover - best-effort dump on failure
                transcript["full_session_speech_dump_error"] = repr(exc)
            out_path = _Path(transcript_out_path)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(_json.dumps(transcript, indent=2), encoding="utf-8")
