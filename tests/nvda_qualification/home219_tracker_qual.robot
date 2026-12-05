*** Settings ***
Documentation	Home 219 NVDA 2026.3.1 Chrome speechSpy qualification on corrected frozen neutral tracker HTML (4234a766) and runtime-derived genuine empty-data state.
Force Tags	NVDA	browser	chrome	home219_tracker_qual

Library	NvdaLib.py
Library	Home219TrackerLib.py
Library	ScreenCapLibrary

Test Setup	Qualification Setup
Test Teardown	Qualification Teardown

*** Keywords ***
Qualification Setup
	logForegroundWindowTitle
	start NVDA	standard-dontShowWelcomeDialog.ini
	logForegroundWindowTitle
	enable_verbose_debug_logging_if_requested

Qualification Teardown
	logForegroundWindowTitle
	${screenshotName}=	create_preserved_test_output_filename	failedTest.png
	Run Keyword If Test Failed	Take Screenshot	${screenshotName}
	dump_speech_to_log
	dump_braille_to_log
	close_tracker_chrome_tab
	quit NVDA

*** Test Cases ***
Qualify Corrected Frozen Neutral Tracker HTML SpeechSpy
	[Documentation]	Opens unmodified corrected tracker.html (4234a766) in Chrome and captures NVDA speechSpy output for Waiting filter, Clear filter, and keyboard table navigation.
	[Tags]	home219_tracker_qual
	qualify_frozen_tracker_html	${TRACKER_HTML_PATH}	${TRANSCRIPT_OUT_PATH}

Qualify Genuine Empty Data Zero Record State SpeechSpy
	[Documentation]	Derives a neutral zero-record variant at runtime (leaving tracked tracker.html untouched) and captures NVDA speechSpy output confirming genuine 0-record status and hidden filter/table controls.
	[Tags]	home219_tracker_qual
	qualify_genuine_empty_data_state	${TRACKER_HTML_PATH}	${EMPTY_TRANSCRIPT_OUT_PATH}
