# On-device mode: MedGemma 2 E4B on the iPhone, no signal needed

Branch `claude/ondevice-d42818`. Updated Sat 2026-12-05.

## What runs where

| Step | With signal | Without signal (airplane mode or "Simulate no signal") |
|---|---|---|
| Speech to text | Server (`POST /consult` gets the m4a) | Apple on-device recognizer (`SFSpeechRecognizer`, `requiresOnDeviceRecognition`), with a compiled custom vocabulary for village names |
| Spoken answer | Server MedGemma 2 | **MedGemma 2 E4B on the phone** (LiteRT-LM, GPU), streamed into the answer bubble |
| Record fields, `signals`, follow-up choice | Server rules (`assistant/.../clinical.py`) | The same rules ported to Swift (`ClinicalRules.swift`), deterministic, no model |
| Record to the dashboard | Server posts it | Queued on the phone (`RecordSync`), sent as `POST {dashboard}/records` the moment signal returns |

Routing (`AppModel.send`): offline goes on device; online goes to the server; if the server is unreachable the
app falls back to the phone. Follow-ups on a case the phone made stay on the phone (the server never saw it).
If on-device fails (no model, speech off), the recording is queued for the server exactly as before.

The model writes only the short spoken answer (110 tokens max, greedy). The record is built by rules so the
flags are reproducible and match the server. Every answer is generated live; nothing is cached or canned
(the one warm-up generation at launch is discarded). A badge shows `On device: MedGemma 2 E4B` and the
measured decode tokens/s of the last answer; Settings shows first-token time and total answer time.
The badge and `model_id` name the file actually loaded, so a stand-in test model is never shown as MedGemma.

## Runtime choice: LiteRT-LM (not llama.cpp)

- Google ships `litert-community/medgemma-2-e4b-it-litert-lm` and an official LiteRT-LM Swift API with a
  prebuilt iOS xcframework (device and Simulator slices). The model card reports ~0.5 GB memory on iPhone,
  because the per-layer embeddings stream from flash. The ungated GGUF Q4_K_M is 5.6 GB and llama.cpp loads it
  into memory, too close to the 8 GB iPhone 16 Pro limit.
- `Packages/LiteRTLM` is a local copy of the official package at tag v0.20.1: the Swift sources verbatim
  (Apache 2.0) plus the release xcframeworks fetched by URL and checksum. Reason: SPM clones the whole
  upstream repo (multi-GB, Git LFS) and the clone timed out after 6 minutes.

## Build and run

Model file (never committed; 4.7 GB):

```bash
cd /Users/jason/code/frontier-sentinel
.venv/bin/hf download litert-community/medgemma-2-e4b-it-litert-lm medgemma-2-e4b-it.litertlm --local-dir ~/models/medgemma-2-e4b
```

The repo is gated: the Hugging Face account must have clicked "agree" on the model page once.

### Simulator (CPU backend, reads the model straight from the Mac's disk)

```bash
cd app-ios
xcodegen generate
xcodebuild -project FrontierSentinel.xcodeproj -scheme FrontierSentinel \
  -destination 'platform=iOS Simulator,name=iPhone 17 Pro' -derivedDataPath build build
xcrun simctl install booted build/Build/Products/Debug-iphonesimulator/FrontierSentinel.app
xcrun simctl launch booted org.frontiersentinel.app -simulateOffline YES -useBundledClip \
  -dashboardURL http://127.0.0.1:8000 -modelPath ~/models/medgemma-2-e4b/medgemma-2-e4b-it.litertlm
```

`-autoReport` (with `-useBundledClip`) presses the button for you once the model is loaded, then answers the
first follow-up: a measurement hook for a phone on USB; inference is live as usual.
Launch arguments set UserDefaults for that run only (`-simulateOffline YES` pins the toggle on).
`-useBundledClip` sends `Resources/synthetic_field_report.m4a`, the demo report spoken by macOS `say`.

### Jason's iPhone 16 Pro (GPU backend)

Signing uses Jason's team `Z6A48QCHBR` from the command line, so no Xcode clicks are needed:

```bash
cd app-ios
xcodebuild -project FrontierSentinel.xcodeproj -scheme FrontierSentinel -destination 'generic/platform=iOS' \
  -derivedDataPath build -allowProvisioningUpdates DEVELOPMENT_TEAM=Z6A48QCHBR build
xcrun devicectl list devices                        # phone must be plugged in and unlocked
xcrun devicectl device install app --device <ID> build/Build/Products/Debug-iphoneos/FrontierSentinel.app
xcrun devicectl device copy to --device <ID> --domain-type appDataContainer \
  --domain-identifier org.frontiersentinel.app \
  --source ~/models/medgemma-2-e4b/medgemma-2-e4b-it.litertlm --destination Documents/medgemma-2-e4b-it.litertlm
xcrun devicectl device process launch --device <ID> org.frontiersentinel.app
```

The copy is only needed once per install (Finder, the phone, Files tab, also works: the app has file sharing on).
The app finds the model in this order: `-modelPath` argument, any `*.litertlm` in Documents, the app bundle.

### Dashboard on the Mac

```bash
cd server && uv run uvicorn sentinel.app:app --host 0.0.0.0 --port 8000
ipconfig getifaddr en0                               # the Mac's LAN IP
```

The app's default dashboard is the live Modal one
(`https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run`). For a local server: Settings,
Outbreak dashboard, `http://<LAN IP>:8000`. If the server sets `SENTINEL_API_KEY`,
pass the same key with `-dashboardKey <key>`.

## Demo flow (what Jason does on stage)

1. App open, model loaded (Settings, On-device model, Status: Ready). Turn on airplane mode.
2. Badge appears: `On device: MedGemma 2 E4B`. Volunteer holds the button and says the field report.
3. Transcript appears, MedGemma's answer streams in and is spoken, follow-up questions appear, the case record
   card shows `Out of protocol` and `Fever, RDT negative, danger sign`. Banner: 1 case record waiting to sync.
4. Answer a follow-up ("Is anyone else sick at home?" "Yes, her brother has fever") to add `Household cluster`.
5. Airplane mode off. The banner clears and the record lands on the dashboard.

## Measured

Jason's iPhone 16 Pro (8 GB), GPU backend, Sat 2026-12-05 ~00:20 ET, demo report from the bundled clip,
answers spoken aloud muted (`-autoReport -useBundledClip -muteSpeech -simulateOffline YES`):

| Step | First token | Decode | Model time | Release of button to full answer |
|---|---|---|---|---|
| Model load + warm-up, first launch ever (GPU kernels compiled and cached) | | | 130.7 s | |
| Model load + warm-up, every later launch | | | 2.6 to 4.1 s | |
| New case (Meliandou report, 44 tokens) | 1.19 s | **17.6 tok/s** | 3.66 s | **4.37 s** (speech to text 0.69 s) |
| Follow-up answer (29 tokens) | 1.19 s | 17.4 tok/s | 2.82 s | 2.98 s |

- While the previous answer was still being read aloud, a follow-up was much slower (3.6 to 14.5 tok/s,
  first token up to 6 s, 13 to 14 s total). On stage, let the answer finish (or hold the mic, which stops
  the speech) before answering a follow-up.
- After installing, open the app once well before the demo: the first launch compiles GPU kernels (about 2 min).
- Simulator on the M4 Pro Mac, CPU backend, for comparison: 30.1 tok/s, first token 0.66 s.

MedGemma 2 E4B's answer on the phone (verbatim): "The bleeding gums do not fit common childhood illness or
malaria patterns. Refer to the health facility now and give the child a small drink of water on the way. Use
gloves when handling the child and avoid body fluids." Then "I have 3 quick questions." (household, animals,
travel; funerals skipped because the report already names a death).

Real airplane-mode round trip (00:41 to 00:51 ET): with airplane mode on, the phone answered the report in
5.9 s from release (14.1 tok/s, first token 1.27 s) and the follow-up in 3.5 s; record 3c76b8cc sat in the
phone's outbox and not on the dashboard. When airplane mode went off the app posted it by itself (on the
dashboard at 00:51:00, outbox empty) and the dashboard alert went from quiet to `watch` (cluster of 4 at
Méliandou). The exact moment airplane mode was switched off was not logged, so the reconnect delay is unmeasured.

Earlier sync check: a record made on the phone with no signal (`record_id` f84b8bed) reached the live Modal dashboard as soon
as the app had signal again, with `model_id` `medgemma-2-e4b-it-litertlm-ondevice` and Méliandou on the map.

## Verified

- Simulator, iPhone 17 Pro (iOS 26.3), Xcode 26.6: full offline flow with the LiteRT-LM runtime using an
  ungated 468 MB stand-in model (Granite 4.0 350M) while the MedGemma repo was gated: on-device transcript,
  streamed answer, rule-chosen follow-ups (household, animals, travel; funerals skipped because the report
  already names a death), record card with alarm signals, follow-up answer adds `household_cluster`, and on
  relaunch with signal the record reached the local dashboard (`GET /records`, village resolved to Méliandou).
- Simulator with the real MedGemma 2 E4B file (CPU backend): demo report answered as above, follow-up
  "Yes, her older brother started with fever yesterday" answered on device (29.7 tok/s) and set
  `household_cluster`; record card shows `Out of protocol`, `Fever, RDT negative, danger sign`, `Household cluster`.
- Existing UI test (`./run_ui_test.sh`): 1 test, 0 failures (mock mode, unchanged).

## Limits

- Speech to text is Apple's, not MedGemma's: the LiteRT-LM Swift API accepts audio, but the transcript must be
  shown and parsed reliably, so the proven recognizer is used. Apple's on-device model heard the synthetic
  "Meliandou" as "million dollar" even with the custom vocabulary; the village on the record comes from
  Settings, so the record and the dashboard are right either way.
- Record fields come from keyword rules (the server's fallback extractor), not from the model, so unusual
  phrasing can miss a symptom. Signals and follow-ups are deterministic by design.
- Follow-up answers are read as yes or no plus keywords; "travel" adds a bare travel event.
- The model file is copied to the phone by hand for the dev build; it is not in the app bundle.
