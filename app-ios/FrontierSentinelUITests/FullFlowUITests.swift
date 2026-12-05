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

        // Follow-ups: the big button answers the highlighted question.
        let first = el("followUpMic_0")
        XCTAssertTrue(first.waitForExistence(timeout: 10))
        scrollIntoView(first)
        for i in 0..<3 {
            XCTAssertTrue(el("followUpMic_\(i)").isHittable, "follow-up \(i) not visible")
        }
        XCTAssertTrue(el("nextQuestion").exists)
        for i in 0..<3 {
            talk.tap()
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
        send.tap()
        XCTAssertTrue(el("status_sent").waitForExistence(timeout: 10))
        sleep(1)
        snap("07_sent_reviewed")

        // No signal (stands in for airplane mode): the phone still answers and the record shows Queued.
        app.buttons["settingsButton"].tap()
        let offline = app.switches["simulateOfflineToggle"].firstMatch
        XCTAssertTrue(offline.waitForExistence(timeout: 5))
        flip(offline)
        app.buttons["settingsDone"].tap()
        app.buttons["newCaseButton"].tap()
        XCTAssertTrue(app.staticTexts["No signal"].firstMatch.waitForExistence(timeout: 5))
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

        // Signal returns: uploads by itself and flips to Sent, no tap on Send.
        app.buttons["settingsButton"].tap()
        XCTAssertTrue(offline.waitForExistence(timeout: 5))
        flip(offline)
        app.buttons["settingsDone"].tap()
        XCTAssertTrue(el("status_sent").waitForExistence(timeout: 15))
        XCTAssertFalse(el("status_queued").exists)
        bringNearTop(el("status_sent"))
        sleep(1)
        snap("09_sent_after_reconnect")
    }

    /// Drags the scroll view so the element sits just under the navigation bar, without momentum.
    private func bringNearTop(_ el: XCUIElement) {
        let window = app.windows.firstMatch
        for _ in 0..<3 {
            let delta = el.frame.minY - 150
            if abs(delta) < 40 { return }
            let start = window.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: delta > 0 ? 0.6 : 0.25))
            let end = start.withOffset(CGVector(dx: 0, dy: -min(max(delta, -350), 350)))
            start.press(forDuration: 0.05, thenDragTo: end, withVelocity: .slow, thenHoldForDuration: 0.4)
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
        var tries = 0
        let window = app.windows.firstMatch.frame
        while tries < 6 && (el.frame.maxY > window.maxY - 300 || !el.isHittable) {
            app.swipeUp(velocity: .slow)
            tries += 1
        }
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
