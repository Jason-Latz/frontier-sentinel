# Frontier Sentinel demo safety review

**Demo decision:** Use scripted synthetic reports only. Do not invite unscripted reports or accept real patient information. Describe the map as a demonstration of flagging unusual patterns for investigation, not diagnosing an infection or confirming an outbreak. Do not claim the app is clinically validated.

Scope: tracked repository files and reachable Git history on the sprint base, including fixtures, benchmark artifacts, demo and pitch copy, phone strings and prompts, and server data paths. The deployed map, speech results, benchmark and comparison page sources matched the reviewed checkout. Live checks were read-only; no reports, audio or patient records were submitted, and live case response bodies were not retained or reviewed. The physical phone and current live model responses were not independently exercised.

## Critical

No confirmed committed credential or real patient record was found. That is not an attestation that the deployment is safe for real reports.

## High

### A danger sign does not reliably force immediate referral

- **Evidence:** `assistant/frontier_assistant/clinical.py:238-248` and `app-ios/FrontierSentinel/ClinicalRules.swift:303-320` treat a mention of “clinic” or “hospital” as sufficient. A local call to the Python guard with a synthetic danger-sign case returned “A clinic is not needed. Wait at home.” unchanged. The server initial-answer path invokes this guard at `assistant/frontier_assistant/pipeline.py:369-370`; the phone invokes its equivalent at `app-ios/FrontierSentinel/OnDeviceEngine.swift:180-181`. Phone follow-up passes `dangerSigns: []` at `app-ios/FrontierSentinel/OnDeviceEngine.swift:217-232`; the server follow-up uses only model-extracted `new_danger` at `assistant/frontier_assistant/pipeline.py:391-393,435-443`. Neither path deterministically rechecks both known danger signs and the new follow-up text before advising.
- **Fix:** For a current or newly reported danger sign, replace free-form guidance with clinician-reviewed immediate referral wording; do not append referral to potentially contradictory advice. For other cases, acknowledge and flag the pattern without diagnosis, medication, dosing or assurances that care can wait. Test negated referral wording, pre-existing danger signs and newly disclosed danger signs on both paths. Until then, use a scripted referral line in the demo rather than relying on a generated answer.

### The phone shows unreviewed medical guidance before the final filter

- **Evidence:** `app-ios/FrontierSentinel/OnDeviceEngine.swift:251-269` invokes `onPartial(text)` on raw output. `app-ios/FrontierSentinel/AppModel.swift:223-230` assigns that text to `liveAnswer`; `app-ios/FrontierSentinel/ContentView.swift:48-49` renders it. The final guard and prompt restrictions cannot prevent transient reassurance, advice without referral, or a named cause from appearing. This is a reachable offline UI path, not a claim that a specific unsafe response was observed on the phone.
- **Fix:** Stream the worker's transcript and show a neutral progress label, but only render and speak guidance after validation. Use clinician-reviewed message templates rather than a keyword blocklist to enforce referral and prevent named-cause or treatment output. Test that prohibited synthetic output never appears, even transiently.

### The privacy promise does not match the connected path or the record contents

- **Evidence:** `pitch/script.md:116` says “Transcripts never leave the device,” `pitch/deck/build.py:1162` and `pitch/deck/index.html:1068` say “audio and transcripts never leave the device,” and `docs/plan.md:50-51` says “only the record travels.” Connected, non-mock mode is the app default (`app-ios/FrontierSentinel/AppModel.swift:15-25,110-114,165-176,188-204`). It uploads both the first report and server-handled follow-up recordings (`app-ios/FrontierSentinel/ConsultClient.swift:49-68`); queued consult requests can do the same on reconnect (`app-ios/FrontierSentinel/AppModel.swift:237-240,258-272`). Direct consults save submitted clips to the Modal volume (`assistant/frontier_assistant/pipeline.py:334-335,423-426,478-482`; `assistant/modal_app.py:78-89`).
- **Offline path:** A successful on-device consult can keep answer generation and follow-up audio local; sync sends a record plus the first report recording if present (`app-ios/FrontierSentinel/AppModel.swift:223-248`; `app-ios/FrontierSentinel/RecordSync.swift:62-75,98-114`). But the on-device record contains verbatim report text and may include follow-up questions and answers (`app-ios/FrontierSentinel/OnDeviceEngine.swift:149-151,217-220`). The text is in the serialized request, even though a successful server accuracy pass rebuilds the transcript and does not use the ordinary audio saver (`assistant/frontier_assistant/pipeline.py:227-249,334-355`). The fallback sends the original record JSON unchanged (`app-ios/FrontierSentinel/RecordSync.swift:127-135`).
- **Fix:** Before recording, disclose what leaves the phone and that the demo uses synthetic speech. For today's offline demo: “Sentinel generates answers on this phone while offline. When the connection returns, the case record can include report and follow-up text, and the first recording may be sent to improve transcription. Use fictional information only.” If showing server mode, add that it sends and stores recordings, including follow-ups. Update the script and both deck sources if used. To meet the intended privacy contract, make conversations local in all modes, strip verbatim follow-up text from all outbound record variants, limit upload to the first report at sync, and verify both normal and fallback requests.

### Unauthenticated dashboard reads can return raw case text

- **Evidence:** `server/sentinel/app.py:47-65,86-114,127-143` accepts and returns records with `transcript`; the read routes have no key check, and the feed emits snapshots and new records. `server/sentinel/engine.py:247-249` returns full records, and `dashboard/app.js:154-158,183-195` renders identifying context and transcript text. The deployed `/records` and `/state` returned HTTP success without credentials; this establishes public access to the endpoints, not that any real case was present. The name validator at `server/sentinel/app.py:33-44` blocks certain structured keys, not names spoken into free text.
- **Fix:** Keep the public demo synthetic and label the live map accordingly. Before a pilot, authenticate and scope all case reads and the feed, publish only necessary sanitized fields, remove raw clinical speech from logs (`app-ios/FrontierSentinel/OnDeviceEngine.swift:124-127`), and set an explicit recording retention policy. Add tests that names in transcripts and other free text are never exposed in public responses.

## Medium

### Human benchmark transcripts are publicly served, not synthetic demo material

- **Evidence:** `bench/scripts/score_twin.py:1`, `bench/modal_scripts/sentinel_overnight.py:4-8` and `docs/results.md:39-50` distinguish human AfriSpeech data from synthetic clips. `results/twin/meta.json:1` and `results/sentinel/transcripts/meta.json:1` contain per-clip references or metadata; `results_page/page.mjs:3-15,239-283` loads per-clip references and model outputs. `server/sentinel/app.py:168-173` exposes the results directory; the live Twin metadata URL returned HTTP success. Public corpus provenance is not proof that every utterance is fictional, cleared for republication, or safe to show. No actual patient identity was verified in these assets.
- **Fix:** For the demo, display aggregate results and use a clearly labeled synthetic transcript example. Do not expose raw corpus identifiers, references, or predictions from the public deployment without confirming licensing, consent or synthetic provenance and completing a privacy review. If these assets are kept, explicitly label human benchmark material as distinct from synthetic demo cases.

### Historical outbreak copy can make the synthetic scenario look like a named-pathogen prediction

- **Evidence:** `docs/plan.md:47-53` places an explicitly named historical outbreak alongside the product and describes how its cases presented. `docs/problems.md:44-49` links named historical confirmation to a clinical presentation; `pitch/deck/build.py:1018-1075` names the organism on the historical slide, `poll/questions.json:27-35` names the outbreak, and `pitch/script.md:49-57,74-88` later uses the same village for a synthetic alert. These are history references, not a specific pathogen model, but the juxtaposition can imply that the alert identifies one.
- **Fix:** Remove named agents and symptom descriptions tied to them from product-facing demo and poll copy. If historical sourcing is kept for reference, label it as historical and visually separate it from the synthetic case. In the app and pitch say: “These linked reports do not fit known patterns. Investigate the cluster. This is not a diagnosis.”

### The recording screen does not clearly disclose the public demo boundary

- **Evidence:** `app-ios/FrontierSentinel/Info.plist:30-33` explains transcription but not server transmission or public display; `app-ios/FrontierSentinel/SettingsView.swift:40-44,68-71` describes uploads only in Settings without distinguishing the two queues. `dashboard/index.html:14-21,37-39` says “Live surveillance,” while `dashboard/app.js:35` labels only replay as synthetic.
- **Fix:** Put “Demo only. Use fictional cases. Do not say names, addresses, or other identifying details.” before the first recording. Label the map “Live synthetic demo,” and “Cluster flag for review, not a diagnosis.” Distinguish what sync sends from what a connected recording sends. Keep the benchmark site's existing clinical-safety caveat (`results_page/index.html:114`) in the spoken pitch too.

## Low

### Some demo and results claims are not backed by a file in `results/`

- **Evidence:** Funding figures in `docs/demo.md:5-8` and `pitch/script.md:23-29` point to narrative sources outside `results/`. The deck's FHIR validation claim at `pitch/deck/build.py:1153-1162` points to an exporter handoff (`exporters/STATUS.md:43-45`), not a result artifact, and its benchmark slide still shows “PLACEHOLDER BARS” (`pitch/deck/index.html:931-947`). The lexicon-size claim at `results_page/index.html:107` points to a bench asset. The relative WER reduction at `docs/results.md:16` is marked `src: "chat"` in `results/ledger.json:150-155`, not a file-backed metric. The dedup figure in `docs/results.md:51` is similarly marked chat-only.
- **Fix:** Drop those numbers and the placeholder comparison from stage copy until backed by a checked-in result and ledger entry. For relative WER reduction, derive and record the figure from the paired systems' WER values in `results/sentinel/tuned_frontend_comparison.json`. Do not imply a speech score establishes clinical readiness. Keep internal dates, identifiers and technical version labels distinct from evidence claims.

### The demo report and README describe stale or stronger behavior

- **Evidence:** `pitch/script.md:77,82` says “Hold-to-talk” and “exact WHO investigation follow-ups”; the sprint requests tap to talk, and `assistant/frontier_assistant/prompts.py:43-47` describes selection with locally implemented categories. `README.md:3-7` promises to flag cases that “match no known condition” and says “planning only, no code yet.”
- **Fix:** Match the merged control when rehearsing. Say “WHO-informed follow-up questions” and “flags reports that do not fit common patterns”; describe the repo as a synthetic-data prototype, not a diagnostic service.

## Checked and clean

- **Credentials:** Scanned tracked text and added lines in the full reachable history for common provider token formats, credential assignments, embedded URL credentials and private-key markers. No plausible committed value or historical environment/key file was found. `.env` is ignored (`.gitignore:5`), and credential labels or environment-variable references are not credentials. Pattern checks cannot prove the absence of custom-format or embedded binary secrets.
- **Demo fixtures:** Bundled phone clips are documented as synthetic (`app-ios/STATUS.md:43-47`); replay, surveillance and export fixtures are documented as synthetic (`dashboard/STATUS.md:90-98`, `surveillance/README.md:101-106`, `exporters/STATUS.md:22-24`). Real village coordinates represent mapped places, not patient homes. No verified real patient identifier was found in the checked case fixtures; benchmark and runtime caveats are above.
- **Syndromic scope:** The written prompts prohibit guessing named causes (`assistant/frontier_assistant/prompts.py:35-42`, `app-ios/FrontierSentinel/OnDeviceEngine.swift:237-249`), and surveillance uses generic simulated case counts (`surveillance/detection/world.py:1-8`). This does not validate generated answers or make the model's lexical blocklist sufficient.
- **Punctuation:** No literal em dash or corresponding HTML entity was found in the reviewed first-party copy. Escaped code points in punctuation filters, gates and tests are not displayed copy.
