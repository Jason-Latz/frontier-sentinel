import XCTest

/// Drives the whole demo flow against the built-in mock server with a bundled synthetic clip
/// (the simulator has no microphone in automation) and saves a screenshot at each step.
/// Set SCREENSHOT_DIR (pass TEST_RUNNER_SCREENSHOT_DIR to xcodebuild) to also write PNGs to disk.
final class FullFlowUITests: XCTestCase {
    var app: XCUIApplication!

    override func setUp() {
        continueAfterFailure = false
        app = XCUIApplication()
        app.launchArguments = ["-resetState", "-useBundledClip", "-muteSpeech", "-mockMode", "YES"]
        app.launchEnvironment["SLOW_FIRST_FOLLOW_UP"] = "1"
        app.launch()
    }

    func testFullVoiceFlow() {
        XCTAssertTrue(el("introText").waitForExistence(timeout: 10))
        snap("01_home")

        // Tap to talk, tap again to stop and send.
        let talk = el("tapToTalk")
        XCTAssertTrue(talk.waitForExistence(timeout: 5))
        assertAccessibleTarget(talk, label: "Tap to talk")
        let newCase = app.buttons["newCaseButton"]
        let settings = app.buttons["settingsButton"]
        let done = app.buttons["settingsDone"]
        XCTAssertEqual(newCase.label, "New case")
        XCTAssertEqual(settings.label, "Settings")
        talk.tap()
        XCTAssertTrue(app.staticTexts["Listening. Tap to stop."].firstMatch.waitForExistence(timeout: 3)
                      || el("talkHint").label.contains("Listening"))
        sleep(1)
        snap("02_recording")
        talk.tap()
        XCTAssertTrue(el("answerText").waitForExistence(timeout: 15))
        XCTAssertTrue(el("transcriptTurn").exists)
        bringNearTop(el("transcriptTurn"))
        sleep(1)
        snap("03_answer")

        // Leave the report before answering its first follow-up, then return to the same case.
        settings.tap()
        XCTAssertTrue(done.waitForExistence(timeout: 5))
        XCTAssertEqual(done.label, "Done")
        snap("03b_settings_before_followup")
        done.tap()

        // Follow-ups: the big button answers the highlighted question.
        let first = el("followUpMic_0")
        XCTAssertTrue(first.waitForExistence(timeout: 10))
        scrollIntoView(first)
        for i in 0..<3 {
            let followUp = el("followUpMic_\(i)")
            if !followUp.isHittable { scrollIntoView(followUp) }
            XCTAssertTrue(followUp.isHittable, "follow-up \(i) not visible")
        }
        XCTAssertTrue(el("nextQuestion").exists)
        for i in 0..<3 {
            XCTAssertTrue(talk.label.hasPrefix("Answer: "))
            talk.tap()
            XCTAssertEqual(talk.label, "Stop and send")
            sleep(1)
            talk.tap()
            if i == 0 {
                XCTAssertTrue(el("sendingIndicator").exists)
                snap("03a_followup_sending")
                XCTAssertFalse(talk.isEnabled, "Another recording can start while the previous answer is sending")
            }
            XCTAssertTrue(el("followUpAnswer_\(i)").waitForExistence(timeout: 15), "follow-up \(i) not answered")
        }
        bringNearTop(el("followUpAnswer_0"))
        sleep(1)
        snap("04_followups")

        // Review card: the record exactly as it will be sent.
        let review = el("reviewCard")
        XCTAssertTrue(review.waitForExistence(timeout: 5))
        XCTAssertTrue(el("status_review").exists)
        XCTAssertTrue(el("signal_household_cluster").exists)
        XCTAssertTrue(el("signal_out_of_protocol").exists)
        bringNearTop(el("status_review"))
        sleep(1)
        snap("05_review")

        // Human in the loop: fix a field.
        let symptoms = el("field_symptoms")
        scrollIntoView(symptoms)
        XCTAssertGreaterThanOrEqual(symptoms.frame.height, 44)
        symptoms.tap()
        let tf = app.textFields["editFieldText"].firstMatch
        XCTAssertTrue(tf.waitForExistence(timeout: 5))
        tf.coordinate(withNormalizedOffset: CGVector(dx: 0.97, dy: 0.5)).tap()
        let tip = app.buttons["Continue"].firstMatch
        if tip.waitForExistence(timeout: 2) { tip.tap() }
        tf.typeText(", red eyes")
        sleep(1)
        snap("06_edit_field")
        app.buttons["editSave"].tap()
        XCTAssertTrue(el("editedMark_symptoms").waitForExistence(timeout: 5))
        XCTAssertTrue(symptoms.label.contains("red eyes"), symptoms.label)

        // Send with signal: Sent.
        let send = el("sendRecordButton")
        scrollIntoView(send)
        assertAccessibleTarget(send, label: "Send")
        send.tap()
        XCTAssertTrue(el("status_sent").waitForExistence(timeout: 10))
        sleep(1)
        snap("07_sent_reviewed")

        // No signal (stands in for airplane mode): the phone still answers and the record shows Queued.
        settings.tap()
        let offline = app.switches["simulateOfflineToggle"].firstMatch
        revealInSettings(offline)
        snap("07a_settings_queue")
        flip(offline)
        done.tap()
        newCase.tap()
        XCTAssertTrue(el("introText").waitForExistence(timeout: 5))
        XCTAssertTrue(app.staticTexts["No signal"].firstMatch.exists || el("noSignalToolbar").exists)
        talk.tap()
        sleep(1)
        talk.tap()
        XCTAssertTrue(el("answerText").waitForExistence(timeout: 15))
        let queued = el("status_queued")
        XCTAssertTrue(queued.waitForExistence(timeout: 10))
        bringNearTop(queued)
        sleep(1)
        snap("08_queued_no_signal")

        let events = el("field_events")
        scrollIntoView(events)
        events.tap()
        let eventEditor = el("editFieldText")
        XCTAssertTrue(eventEditor.waitForExistence(timeout: 5))
        eventEditor.typeText("funeral,, Meliandou")
        app.buttons["editSave"].tap()
        XCTAssertTrue(el("editedMark_events").waitForExistence(timeout: 5))
        events.tap()
        XCTAssertTrue(eventEditor.waitForExistence(timeout: 5))
        XCTAssertEqual(eventEditor.value as? String, "funeral, , Meliandou")
        snap("08a_event_without_date")
        app.buttons["editSave"].tap()

        // A third case can be recorded without losing the earlier queued case.
        newCase.tap()
        XCTAssertTrue(el("introText").waitForExistence(timeout: 5))
        talk.tap()
        sleep(1)
        talk.tap()
        XCTAssertTrue(el("answerText").waitForExistence(timeout: 15))
        XCTAssertTrue(queued.waitForExistence(timeout: 10))
        bringNearTop(queued)
        snap("08b_third_case_queued")

        // Signal returns: uploads by itself and flips to Sent, no tap on Send.
        settings.tap()
        revealInSettings(offline)
        flip(offline)
        done.tap()
        XCTAssertTrue(el("status_sent").waitForExistence(timeout: 15))
        XCTAssertFalse(el("status_queued").exists)
        bringNearTop(el("status_sent"))
        sleep(1)
        snap("09_sent_after_reconnect")

        settings.tap()
        let dashboard = app.textFields["dashboardURLField"]
        revealInSettings(dashboard)
        XCTAssertEqual(dashboard.label, "Dashboard URL")
        snap("09a_settings_dashboard")
        done.tap()
    }

    private func assertAccessibleTarget(_ element: XCUIElement, label: String, line: UInt = #line) {
        XCTAssertEqual(element.label, label, line: line)
        XCTAssertGreaterThanOrEqual(element.frame.width, 44, line: line)
        XCTAssertGreaterThanOrEqual(element.frame.height, 44, line: line)
    }

    private func revealInSettings(_ element: XCUIElement) {
        for _ in 0..<5 where !element.isHittable { app.swipeUp(velocity: .slow) }
        XCTAssertTrue(element.isHittable)
    }

    /// Drags the scroll view so the element sits just under the navigation bar, without momentum.
    private func bringNearTop(_ el: XCUIElement) {
        for _ in 0..<3 {
            let bounds = consultationBounds
            let delta = el.frame.minY - bounds.minY - 24
            if abs(delta) < 40 { return }
            scrollConsultation(by: delta, in: bounds)
            sleep(1)
        }
    }

    private func el(_ id: String) -> XCUIElement { app.descendants(matching: .any)[id].firstMatch }

    private func flip(_ sw: XCUIElement) {
        let before = sw.value as? String
        sw.coordinate(withNormalizedOffset: CGVector(dx: 0.92, dy: 0.5)).tap()
        if (sw.value as? String) == before { sw.switches.firstMatch.tap() }
    }

    private func scrollIntoView(_ el: XCUIElement) {
        for _ in 0..<7 {
            let bounds = consultationBounds
            if el.isHittable, bounds.minY <= el.frame.midY, el.frame.midY <= bounds.maxY { return }
            scrollConsultation(by: el.frame.midY - bounds.midY, in: bounds)
        }
    }

    private var consultationBounds: CGRect {
        let window = app.windows.firstMatch.frame
        let top = max(70, app.navigationBars.firstMatch.frame.maxY)
        let bottom = el("tapToTalk").frame.minY - 36
        return CGRect(x: window.minX, y: top, width: window.width, height: max(1, bottom - top))
    }

    private func scrollConsultation(by delta: CGFloat, in bounds: CGRect) {
        let startY = bounds.minY + bounds.height * (delta > 0 ? 0.82 : 0.18)
        let limit = bounds.height * 0.64
        let start = app.windows.firstMatch.coordinate(withNormalizedOffset: .zero)
            .withOffset(CGVector(dx: bounds.midX, dy: startY))
        let end = start.withOffset(CGVector(dx: 0, dy: -min(max(delta, -limit), limit)))
        start.press(forDuration: 0.05, thenDragTo: end, withVelocity: .slow, thenHoldForDuration: 0.25)
    }

    private func snap(_ name: String) {
        let shot = XCUIScreen.main.screenshot()
        let att = XCTAttachment(screenshot: shot)
        att.name = name
        att.lifetime = .keepAlways
        add(att)
        if let dir = ProcessInfo.processInfo.environment["SCREENSHOT_DIR"], !dir.isEmpty {
            let url = URL(fileURLWithPath: dir).appendingPathComponent(name + ".png")
            try? shot.pngRepresentation.write(to: url)
        }
    }
}
