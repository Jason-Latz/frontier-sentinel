# app-ios STATUS (workstream 2: voice-first iPhone app)

Updated: Fri 2026-12-04, about 10:30 pm ET. Branch `devin/ios-app`.

## In plain English
This is the iPhone app Jason talks to on stage. He holds one big button and speaks a field report. When he
lets go, the app sends the recording to the assistant server, reads the answer out loud, shows the
follow-up questions the server asks (anyone else sick at home, funerals, sick or dead animals), and lets him
answer each one by holding a small mic next to it. Everything the server learns lands in a case record card
at the bottom. Urgent signals such as "Out of protocol" and "Household cluster" are the only things painted
in the alarm color (amber fading to red). If there is no signal, recordings are saved on the phone and sent
automatically when the network comes back.

The real Modal endpoint (workstream 1) does not exist yet, so the app ships with a built-in mock server that
answers on the phone with realistic, contract-shaped synthetic responses. Mock mode is the default, so the
whole demo works with no backend and no internet. Flip it off in Settings and type the Modal base URL to go live.

## What works (verified in the iOS Simulator by the UI test)
- Hold-to-talk records AAC m4a (16 kHz mono) with a live level ring; release to send.
- `POST {base}/consult` multipart (contract 2): `audio` (m4a, `audio/mp4`) plus `reporter_id` and `village`.
  Follow-up answers also send `record_id` and `question` so the server can update the same record.
  (Extra fields are optional and ignored by a server that only reads `audio`/`text`; HQ may want to add them to contracts.md.)
- Decodes the contract 2 response and contract 1 case record (snake_case). Unknown or missing fields are tolerated.
- Speaks `answer_text` with AVSpeechSynthesizer. If `answer_audio_url` is an http(s) URL it plays that instead,
  and falls back to speech if the download fails.
- Follow-up questions list, each answered by voice; answered rows show the transcript with a check.
- Case record card: signals as chips (urgent ones in the alarm gradient, plus an alarm border), patient pseudonym,
  age, sex, village, symptoms, onset, danger signs, malaria RDT, events (funeral), animal deaths, outcome,
  reporter, model; "Share record JSON" exports the record.
- Offline queue: disk-backed outbox in Application Support (survives relaunch). Sends automatically when
  NWPathMonitor reports the network is back, when the Settings sheet closes, or with "Send queued now".
  "Simulate no signal" in Settings makes this demoable (and testable) without touching Wi-Fi.
- Settings: mock server toggle (default on), base URL, reporter ID, village, speak answers, offline queue.
- Dark UI, large type, portrait iPhone, iOS 17.0 deployment target.
- Microphone permission string is in Info.plist (`NSMicrophoneUsageDescription`), so real mic recording works on device.

## Not done / next
- Not yet run on Jason's iPhone 16 Pro (needs his Apple ID as signing team; see below). The Simulator here has
  no iPhone 16 Pro image (Xcode 26.6 ships iPhone 17 family), so tests run on iPhone 17 Pro (same 6.3 inch size class).
- Real endpoint untested until workstream 1 is up. Then: Settings, turn off mock, paste the Modal URL.
- Mock mode does not transcribe: it always returns the same synthetic report and answers chosen by question.
- No posting to the dashboard (`POST /records`, contract 4) from the phone; the server is expected to do that.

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
home, hold to talk, spoken answer appears, answers all three follow-ups by holding each mic, checks the
`out_of_protocol` and `household_cluster` signals are on the card, then turns on "Simulate no signal", records
a new case (queued banner), turns signal back on and checks the queued report is sent. Screenshots:

| Step | File |
|---|---|
| Home | `screenshots/01_home.png` |
| Spoken answer | `screenshots/02_answer.png` |
| Follow-up questions | `screenshots/03_followups.png` |
| Follow-ups answered | `screenshots/04_followups_answered.png` |
| Case record with alarm signals | `screenshots/05_case_record.png` |
| Case record details | `screenshots/06_case_record_detail.png` |
| Settings, no signal | `screenshots/07_settings_offline.png` |
| Queued offline | `screenshots/08_queued_offline.png` |
| Sent after reconnect | `screenshots/09_sent_after_reconnect.png` |

## Last output
Fri 2026-12-04 ~10:25 pm ET, Xcode 26.6, iOS Simulator iPhone 17 Pro (iOS 26.5):

```
$ xcodebuild -project FrontierSentinel.xcodeproj -scheme FrontierSentinel \
    -destination 'platform=iOS Simulator,name=iPhone 17 Pro,OS=26.5' -derivedDataPath build build
** BUILD SUCCEEDED **

$ ./run_ui_test.sh
Executed 1 test, with 0 failures (0 unexpected) in 64.100 (64.103) seconds
01_home.png ... 09_sent_after_reconnect.png
```

## Files
- `project.yml`: XcodeGen spec (source of truth for the project).
- `FrontierSentinel/`: app sources. `AppModel.swift` (flow), `ConsultClient.swift` (contract 2 HTTP),
  `MockServer.swift` (synthetic responses), `UploadQueue.swift` (offline outbox), `Recorder.swift`, `Speaker.swift`,
  views in `ContentView.swift`, `FollowUpSection.swift`, `CaseRecordCard.swift`, `SettingsView.swift`.
- Synthetic data only. No real patients, names are pseudonyms.
