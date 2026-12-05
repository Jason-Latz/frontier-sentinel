# Sentinel iPhone app status

Branch: `devin/sentinel-app`, based on `claude/ondevice-d42818`.

## In plain English
Sentinel is a voice-first iPhone app for field reports. Hold the large microphone button to speak and release
it to submit. Sentinel shows the reply in an answer card and can read it aloud. Hold a follow-up chip to
answer it, then review the structured case record and share its JSON. The redesign uses system fonts,
SF Symbols, a light grouped background, and a teal accent. Red is reserved for urgent case signals.

The redesign leaves routing unchanged. With no signal and a model installed, MedGemma 2 E4B can answer on
the phone and Sentinel queues the structured record for dashboard sync. Without the on-device model,
recordings are queued for the assistant server. See [ONDEVICE.md](ONDEVICE.md) for model setup.
The built-in mock server is on by default and uses synthetic responses. Turn it off in Settings to set the
assistant server URL.

## App capabilities
- Hold-to-talk records AAC m4a (16 kHz mono) with a live level ring; release to send.
- `POST {base}/consult` multipart (contract 2): `audio` (m4a, `audio/mp4`) plus `reporter_id` and `village`.
  Follow-up answers also send `record_id` and `question` so the server can update the same record.
  (Extra fields are optional and ignored by a server that only reads `audio`/`text`; HQ may want to add them to contracts.md.)
- Decodes the contract 2 response and contract 1 case record (snake_case). Unknown or missing fields are tolerated.
- Speaks `answer_text` with AVSpeechSynthesizer. If `answer_audio_url` is an http(s) URL it plays that instead,
  and falls back to speech if the download fails.
- Follow-up chips that can each be answered by voice; answered rows show the transcript with a check.
- Case record card: red chips for urgent signals, patient pseudonym,
  age, sex, village, symptoms, onset, danger signs, malaria RDT, events (funeral), animal deaths, outcome,
  reporter, model; "Share record" exports the record as JSON.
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
`FrontierSentinelUITests/FullFlowUITests.swift` launches with `-resetState -useBundledClip -muteSpeech` and:
home, hold to talk, answer card appears, answers all three follow-ups by holding each chip, checks the
`out_of_protocol` and `household_cluster` signals are on the card, then turns on "Simulate no signal", records
a new case (queued banner), turns signal back on and checks the queued report is sent. Screenshots:

| Step | File |
|---|---|
| Sentinel home and hold-to-talk button | [01_home.png](screenshots/01_home.png) |
| Sentinel answer card | [02_answer.png](screenshots/02_answer.png) |
| All three hold-to-answer chips | [03_followups.png](screenshots/03_followups.png) |
| Follow-ups with recorded responses | [04_followups_answered.png](screenshots/04_followups_answered.png) |
| Case record with urgent signal chips and clinical fields | [05_case_record.png](screenshots/05_case_record.png) |
| Case record details and JSON share control | [06_case_record_detail.png](screenshots/06_case_record_detail.png) |
| Settings with simulated signal loss | [07_settings_offline.png](screenshots/07_settings_offline.png) |
| Offline recording saved in the queue | [08_queued_offline.png](screenshots/08_queued_offline.png) |
| Answer received and queue cleared after reconnect | [09_sent_after_reconnect.png](screenshots/09_sent_after_reconnect.png) |

## Last output
Sat 2026-12-05, Xcode 26.6, iPhone 17 Pro Simulator (iOS 26.5):

```
$ xcodebuild -project FrontierSentinel.xcodeproj -scheme FrontierSentinel \
    -destination 'platform=iOS Simulator,name=iPhone 17 Pro,OS=26.5' -derivedDataPath build build
** BUILD SUCCEEDED **

$ ./run_ui_test.sh
	 Executed 1 test, with 0 failures (0 unexpected) in 63.300 (63.301) seconds
	 Executed 1 test, with 0 failures (0 unexpected) in 63.300 (63.302) seconds
	 Executed 1 test, with 0 failures (0 unexpected) in 63.300 (63.303) seconds
01_home.png
02_answer.png
03_followups.png
04_followups_answered.png
05_case_record.png
06_case_record_detail.png
07_settings_offline.png
08_queued_offline.png
09_sent_after_reconnect.png
```

## Files
- `project.yml`: XcodeGen spec (source of truth for the project).
- `FrontierSentinel/`: app sources. `AppModel.swift` (flow), `ConsultClient.swift` (contract 2 HTTP),
  `MockServer.swift` (synthetic responses), `UploadQueue.swift` (offline outbox), `Recorder.swift`, `Speaker.swift`,
  views in `ContentView.swift`, `FollowUpSection.swift`, `CaseRecordCard.swift`, `SettingsView.swift`.
- Synthetic data only. No real patients, names are pseudonyms.
