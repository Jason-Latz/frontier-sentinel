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
        app.launch()
    }

    func testFullVoiceFlow() {
        XCTAssertTrue(app.descendants(matching: .any)["introText"].firstMatch.waitForExistence(timeout: 10))
        snap("01_home")

        // Hold to talk: field report.
        let talk = app.descendants(matching: .any)["holdToTalk"].firstMatch
        XCTAssertTrue(talk.waitForExistence(timeout: 5))
        talk.press(forDuration: 1.5)
        XCTAssertTrue(app.descendants(matching: .any)["answerText"].firstMatch.waitForExistence(timeout: 15))
        sleep(1)
        snap("02_answer")

        // Answer each follow-up by voice.
        let answer = app.descendants(matching: .any)["answerText"].firstMatch
        answer.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.9))
            .press(forDuration: 0.1, thenDragTo: answer.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.25)),
                   withVelocity: .slow, thenHoldForDuration: 0.2)
        for i in 0..<3 {
            let mic = app.descendants(matching: .any)["followUpMic_\(i)"].firstMatch
            XCTAssertTrue(mic.waitForExistence(timeout: 10), "follow-up \(i) missing")
            scrollIntoView(mic)
            if i == 0 {
                for index in 0..<3 {
                    XCTAssertTrue(app.descendants(matching: .any)["followUpMic_\(index)"].firstMatch.isHittable,
                                  "follow-up \(index) not visible")
                }
                snap("03_followups")
            }
            mic.press(forDuration: 1.2)
            XCTAssertTrue(app.descendants(matching: .any)["followUpAnswer_\(i)"].firstMatch.waitForExistence(timeout: 15))
            sleep(1)
        }
        let firstAnswer = app.descendants(matching: .any)["followUpAnswer_0"].firstMatch
        var tries = 0
        while tries < 6 && !firstAnswer.isHittable { app.swipeDown(velocity: .slow); tries += 1 }
        sleep(1)
        snap("04_followups_answered")

        let card = app.descendants(matching: .any)["caseRecordCard"].firstMatch
        XCTAssertTrue(card.waitForExistence(timeout: 5))
        XCTAssertTrue(app.descendants(matching: .any)["signal_household_cluster"].firstMatch.exists)
        XCTAssertTrue(app.descendants(matching: .any)["signal_out_of_protocol"].firstMatch.exists)
        let cluster = app.descendants(matching: .any)["signal_out_of_protocol"].firstMatch
        scrollIntoView(cluster)
        sleep(1)
        snap("05_case_record")
        app.swipeUp()
        sleep(1)
        snap("06_case_record_detail")

        // Offline: queue, then retry when signal returns.
        app.buttons["settingsButton"].tap()
        let offline = app.switches["simulateOfflineToggle"].firstMatch
        XCTAssertTrue(offline.waitForExistence(timeout: 5))
        flip(offline)
        sleep(1)
        snap("07_settings_offline")
        app.buttons["settingsDone"].tap()

        app.buttons["newCaseButton"].tap()
        sleep(1)
        talk.press(forDuration: 1.5)
        XCTAssertTrue(app.descendants(matching: .any)["queueBanner"].firstMatch.waitForExistence(timeout: 10))
        sleep(1)
        snap("08_queued_offline")

        app.buttons["settingsButton"].tap()
        XCTAssertTrue(offline.waitForExistence(timeout: 5))
        flip(offline)
        app.buttons["settingsDone"].tap()
        XCTAssertTrue(app.descendants(matching: .any)["answerText"].firstMatch.waitForExistence(timeout: 15))
        let gone = NSPredicate(format: "exists == false")
        expectation(for: gone, evaluatedWith: app.descendants(matching: .any)["queueBanner"].firstMatch)
        waitForExpectations(timeout: 10)
        sleep(1)
        snap("09_sent_after_reconnect")
    }

    private func flip(_ sw: XCUIElement) {
        let before = sw.value as? String
        sw.coordinate(withNormalizedOffset: CGVector(dx: 0.92, dy: 0.5)).tap()
        if (sw.value as? String) == before { sw.switches.firstMatch.tap() }
    }

    private func scrollIntoView(_ el: XCUIElement) {
        var tries = 0
        let window = app.windows.firstMatch.frame
        while tries < 6 && (el.frame.maxY > window.maxY - 220 || !el.isHittable) {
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
