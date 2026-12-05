# Sentinel iPhone app status

Branch: `devin/sprint-app` (sprint brief 1, docs/devin-sprint.md), based on `main`.

## In plain English
Sentinel is a voice-first iPhone app for field reports, in an Apple Health light look (system grouped
background, white cards, teal `#30B0C7` for normal, Health pink-red `#FF2D55` for alerts and listening).
There is one control: a large **tap to talk** button. Tap to start, tap again to stop and send. The transcript
and Sentinel's answer appear as cards, then the follow-up questions. The big button answers the highlighted
question, shown above it; tapping a question answers that one instead.

After the conversation a **Review** card shows the structured record exactly as it will be sent (patient, age,
sex, village, symptoms, onset, danger signs, RDT, events, animal deaths, outcome, signals). The health worker
taps a field to fix it, then taps **Send**. This is the human-in-the-loop step. Each record shows its delivery
state: Review, **Queued** (no signal), Sending, or **Sent**.

Connectivity is automatic. With no signal (airplane mode) a "No signal" card and toolbar label appear, the
on-device model answers when installed, and the record shows Queued. When signal returns (NWPathMonitor, or
the "Simulate no signal" switch) the record uploads with no tap and flips to Sent. Routing is unchanged: see
[ONDEVICE.md](ONDEVICE.md) for the on-device model. Defaults point at the live assistant (mock off).

## App capabilities
- Tap to talk records AAC m4a (16 kHz mono) with a live level ring and elapsed time; tap again to send.
- `POST {base}/consult` multipart (contract 2): `audio` (m4a, `audio/mp4`) plus `reporter_id` and `village`.
  Follow-up answers also send `record_id` and `question` so the server can update the same record.
  (Extra fields are optional and ignored by a server that only reads `audio`/`text`; HQ may want to add them to contracts.md.)
- Decodes the contract 2 response and contract 1 case record (snake_case). Unknown or missing fields are tolerated.
- Speaks `answer_text` with AVSpeechSynthesizer. If `answer_audio_url` is an http(s) URL it plays that instead,
  and falls back to speech if the download fails.
- Follow-up questions answered with the big button (or by tapping one); answered rows show the transcript with a check.
- Review card (`ReviewCard`, `RecordFieldKey` in `CaseRecordCard.swift`): pink chips for urgent signals and every
  contract 1 field as an editable row (`EditFieldSheet`); edited rows are marked "Edited". **Send** calls
  `AppModel.sendRecord()`, which hands the reviewed record to `RecordSync` (the existing `/consult` with audio pass,
  then the `/records` fallback). In mock mode delivery is simulated and nothing is posted to the live dashboard.
- Delivery state per record (`AppModel.delivery`): `.review`, `.pending` (shown as Queued offline, Sending online),
  `.sent` (the record left the `RecordSync` outbox). On-device records are marked pending automatically.
- Offline queue: disk-backed outbox in Application Support (survives relaunch). Sends automatically when
  NWPathMonitor reports the network is back, when the Settings sheet closes, or with "Send queued now".
  "Simulate no signal" in Settings makes this demoable (and testable) without touching Wi-Fi.
- Settings: mock server toggle (default on), base URL, reporter ID, village, speak answers, offline queue,
  on-device model, and dashboard record sync.
- Record sync: when signal returns, each on-device record goes to `POST {base}/consult` with `record` (JSON) and the first
  report's recording. The server re-hears it (Whisper, then the trained MedGemma 2 fixer), rebuilds the record, keeps follow-up
  facts and forwards it to the dashboard. If that fails, the phone's own record goes to `{dashboard}/records`.
- Defaults point at the live assistant (mock off). The UI test passes `-mockMode YES`.
- Light UI, portrait iPhone, iOS 17.0 deployment target.
- Microphone permission string is in Info.plist (`NSMicrophoneUsageDescription`), so real mic recording works on device.

## Verification scope
- The redesign was built and visually checked on iPhone 17 Pro (iOS 26.5 Simulator), not on a physical iPhone.
- The UI test uses bundled synthetic audio and the mock server. It does not exercise microphone capture,
  spoken playback, live inference, the Modal endpoint, or dashboard record sync.

## Demo and test hooks (launch arguments)
- `-useBundledClip`: skip the microphone and send a bundled synthetic m4a (`Resources/synthetic_*.m4a`, made with macOS `say`).
- `-muteSpeech`: do not speak answers.
- `-resetState`: reset settings to defaults (mock on) and clear the offline queue.
- Simulator stand-in: with the mock server on, "Simulate no signal" on and no model file, `consultMockOnPhone`
  answers from the mock locally and queues the record, as a phone with MedGemma 2 on board does.

## Build and run
Requires Xcode 26+ (built with Xcode 26.6) and XcodeGen 2.49 (`brew install xcodegen`) only if you change `project.yml`.
The generated `FrontierSentinel.xcodeproj` is committed, so XcodeGen is optional.

```bash
cd app-ios
xcodegen generate                       # only after editing project.yml
# Build for the simulator
xcodebuild -project FrontierSentinel.xcodeproj -scheme FrontierSentinel \
  -destination 'platform=iOS Simulator,name=iPhone 17 Pro' -derivedDataPath build build
# Full-flow UI test plus screenshots into ./screenshots
./run_ui_test.sh                        # or ./run_ui_test.sh "iPhone 17 Pro Max"
```

On Jason's iPhone: open `FrontierSentinel.xcodeproj` in Xcode, select the FrontierSentinel target, Signing and
Capabilities, pick your Personal Team (change the bundle ID if it clashes), plug in the phone, Run.
Allow the microphone when asked. If the phone shows "Untrusted Developer": Settings, General, VPN and Device
Management, trust your Apple ID.

## UI test: what it does
`FrontierSentinelUITests/FullFlowUITests.swift` launches with `-resetState -useBundledClip -muteSpeech -mockMode YES`
and: home, tap to record, tap to stop, transcript and answer, answers all three follow-ups with the big button,
checks the Review card and the `out_of_protocol` and `household_cluster` signals, edits Symptoms, taps Send and
waits for Sent, turns on "Simulate no signal" (stands in for airplane mode), records a new case that the phone
answers with the record Queued, turns signal back on and checks the record flips to Sent with no tap.

| Step | File |
|---|---|
| Home with the tap to talk button | [01_home.png](screenshots/01_home.png) |
| Recording (listening, elapsed time) | [02_recording.png](screenshots/02_recording.png) |
| Transcript and answer | [03_answer.png](screenshots/03_answer.png) |
| Follow-ups answered | [04_followups.png](screenshots/04_followups.png) |
| Review card | [05_review.png](screenshots/05_review.png) |
| Editing a field | [06_edit_field.png](screenshots/06_edit_field.png) |
| Sent after review | [07_sent_reviewed.png](screenshots/07_sent_reviewed.png) |
| Queued with no signal | [08_queued_no_signal.png](screenshots/08_queued_no_signal.png) |
| Sent automatically after reconnect | [09_sent_after_reconnect.png](screenshots/09_sent_after_reconnect.png) |

## Last output
Sat 2026-12-05, Xcode 26.6, iPhone 17 Pro Simulator (iOS 26.5):

```
$ ./run_ui_test.sh
Executed 1 test, with 0 failures (0 unexpected) in 117.275 seconds
```

## Files
- `project.yml`: XcodeGen spec (source of truth for the project).
- `FrontierSentinel/`: app sources. `AppModel.swift` (flow), `ConsultClient.swift` (contract 2 HTTP),
  `MockServer.swift` (synthetic responses), `UploadQueue.swift` (offline outbox), `Recorder.swift`, `Speaker.swift`,
  views in `ContentView.swift` (tap to talk, connectivity), `FollowUpSection.swift`, `CaseRecordCard.swift` (Review card,
  field editing), `SettingsView.swift`.
- Synthetic data only. No real patients, names are pseudonyms.
