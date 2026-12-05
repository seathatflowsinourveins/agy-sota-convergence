*** Settings ***
Documentation	Home 219 NVDA 2026.3.1 Chrome speechSpy qualification on frozen neutral tracker HTML (9914b0ea).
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
Qualify Frozen Neutral Tracker HTML SpeechSpy
	[Documentation]	Opens unmodified frozen neutral tracker.html (9914b0ea) in Chrome and captures NVDA speechSpy output for Waiting filter, Clear filter, and keyboard table navigation.
	[Tags]	home219_tracker_qual
	qualify_frozen_tracker_html	${TRACKER_HTML_PATH}	${TRANSCRIPT_OUT_PATH}
