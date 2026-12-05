# Frontier Sentinel morning handoff, December 5 at 9:10 am ET

One page for Jason. Read this first in the morning; HQ updates it when overnight results land.


## Slides plan, 1:05 pm (Claude)
Jason (1:00 pm): start the actual slides. Structure follows the rubric step by step. No live poll form; maybe a show-of-hands
poll on the deadliest single disease (smallpox). Intro adds a recent-epidemics stat (Africa CDC: 213 outbreaks in 2024, 166
in 2023; facts 2.3). Then: the reporting workflow and why it fails, our model vs stock, the live demo, and ~15 s on how it
fits real workflows (Percepta prize: DHIS2/Go.Data/FHIR). Codex's 29% late-reports stat is unsourced: dropped.
Jason (1:07 pm): keep the intro as "epidemics kill a lot and are underfunded" (smallpox vs wars, NIH cancer vs pneumonia);
use a recent outbreak (Uganda 2022 Sudan Ebola, facts 2.4) for the workflow example; keep literacy barriers, drop "better tools".
Slides: plain Google Slides, stats and bullets only, no full sentences. Built 14 slides from `pitch/slides/build.py`:
https://docs.google.com/presentation/d/17QfMkhlbN2LJ_zeOT6iqM6_GU19TqEBNkV3iGNjAA6o/edit (sources in speaker notes).

## Household flag from any follow-up, 1:15 pm (Claude)
Cause: the talk button answers the first open follow-up, so "mother sick at home" was likely scored against another question
(the phone only checked household answers to the household question). Now any on-device follow-up answer naming a family member
(or "at home") plus a sickness word sets household_cluster; the server keeps the phone's signal at sync. Installed on Jason's iPhone.

## Jason rehearsal, 1:08 pm (Claude)
Full flow worked: case reached the map tuned, alert fired. Corrections: Milianda -> Meliandou, "artemethyl lupoc..." ->
artemether-lumefantrine. Missed: "Giduku" -> "Ikeduku" (not Gueckedou). The follow-up answer "mother sick at home" did not
add a household_cluster signal to the synced record (signals: out_of_protocol only; events: funeral).

## Backup case button, 1:10 pm (Claude)
Dashboard header has "Backup case": seeds the 4 linked cases if the map is empty, then posts the scripted Meliandou report
(Whisper draft + Sentinel correction), firing the alert. If Modal is down, run the dashboard on the laptop:
`cd server && uv run uvicorn sentinel.app:app --port 8765`, open http://localhost:8765, click Backup case. Verified locally.

## Drug-name lines, 1:05 pm (Claude)
Live /consult, macOS `say`: Whisper "artem otherlu mephentrine" -> Sentinel "artemether-lumefantrine"; "bethamethasone" -> "betamethasone";
"Dwekutu" -> "Gueckedou"; "Miliandao"/"Meliandao" -> "Meliandou". Cotrimoxazole, metronidazole, ceftriaxone, paracetamol were right in both.
Sync latency on reconnect ~28 s = server Whisper + fixer + record rebuild (expected). Repo made public at Jason's request (secret scan clean).
Sonnet agent wrote docs/technical-merit.md (commit a9bfe60).

## Demo line test, 12:55 pm (Claude)
Live /consult with macOS `say` (Samantha): Whisper got every medical word right in clear US English (convulsions, artesunate,
amoxicillin, ceftriaxone, hematemesis), so the fixer only had place names to fix: Dwekudu -> Gueckedou, Miliandau -> Meliandou,
Kisadugu -> Kissidougou, all corrected in one line. On the African-accent test set the fixer's medical-word wins were drug
names (propranolol, captopril, omeprazole, betamethasone). Map reset and re-seeded after the test.

## Past patients, 12:47 pm (Claude)
Home screen lists past patients (in memory, tap to reopen); a house button on an open case returns home and files the case.
Repo pushed at 12:47 for the 1:00 submission. Jason asked whether the tuned model can go on the phone after submission:
not before the demo (needs merge + LiteRT-LM conversion + 4 GB copy + device test; the fixer is a speech-correction model, not the advice model).

## Home screen and map zoom, 12:50 pm (Claude)
Jason's 12:43 report reached the map whole (server transcript complete, Melianda -> Meliandou); the "first 5 s cut off" was
the phone's live caption box truncating to 4 lines from the head. Captions now show in full. Home is just "Sentinel" at the
top and the talk button centered; no intro text. Map trackpad zoom: zoomSnap 0, wheelPxPerZoomLevel 25 (deployed; the old
container had already exited, state kept). Earlier Meliandou cases vanished from the map because Claude re-seeded at 12:45.
Not done: past patients list; on-device fine-tune (needs a LiteRT-LM conversion of the merged weights).

## Phone answers on device, minimal screen, 12:45 pm (Claude)
Jason (12:40): the server path is too slow (~30 s of thinking); advice must be fast on the phone, data robust on the server.
Now: with a model ready, every answer comes from MedGemma 2 on the phone; the record and recording then sync to /consult in the
background (Whisper + tuned fixer rebuild it) and show Sent with no tap; fields stay editable. Removed the Sentinel title,
the New case button and the Online pill; a new report after the follow-ups starts a fresh case. Jason's real test at 12:40
reached the map with Whisper "Meliandao" corrected to "Meliandou" and fired the alert. The UI test still taps the removed
newCaseButton (not updated).

## iPhone fixes, 12:36 pm (Claude)
Jason asked for live captions plus a waveform while recording, and for Review to be optional. Done and installed on his iPhone:
the recorder shows Apple's on-device partial transcript and a 40-bar waveform (preview only; the m4a is still what is sent);
an online report is marked Sent once the server forwards it. A 0.9 s test clip at 12:34 was not a rehearsal (Jason).
On-device model = stock MedGemma 2 E4B (.litertlm, 4.37 GB); our fine-tunes run only on the server at /consult and at sync.
Online, the phone waits for the server (~26 s); offline, the on-device answer took ~4.4 s on this phone earlier.

## Final model runs, Devin, live check, 12:30 pm (Claude)
- **All sprint runs finished** (every bench app stopped by 12:04). Final scores in `results/sprint/final/*.json`, ledger `sprint.final_test_1000` and `sprint.final_oeval_240` (check_ledger: 0 mismatches).
- **1,000 held-out AfriSpeech clips:** robello alone 16.47% WER, 39/565 medical errors. Best WER is T3 (two-draft fixer) 12.38%, rare recall 81.6%, 37/565 medical. T1 (fixer retrained on robello drafts) 12.86% WER, negation errors 2/102 (frozen fixer on robello: 6/102). Medical-term errors stay 34 to 39 of 565 across every system: no clear medical-word gain on read AfriSpeech.
- **Synthetic outbreak set (240 clips, held-out voices and templates; SYNTHETIC speech):** robello 78/580 medical errors, 16.8% WER; T2 (trained with synthetic outbreak clips) 6/580, 7.2% WER, rare recall 92.0%. T2's training data matches this synthetic style, so say "synthetic" on stage.
- **Dialog scored 12:30 (real recorded medical conversations, all 215 segments, every conversation fixed by a model that never heard it):** medical-term errors robello alone 102/732 -> T4 cross-validated 83 (95% CI -29 to -10), gated T4 79 (CI -33 to -14); WER 17.34% -> 16.35%; negation errors 89 -> 83 of 609. T5 (warm-start from T1) 85, no better than T4. Ledger `sprint.dialog_crossval`. Long-window stitching was not applied (2 long turns truncated equally for every system).
- iPhone (12:28): app with all Devin changes installed on Jason's iPhone 16 Pro and launched; on-device model already in Documents. The live assistant still runs last night's frozen fixer: no model change before the demo.
- **Devin:** all PRs #30 to #44 merged; local main pulled (26 commits). Live dashboard was stale (missing #42 map polish and #37 results chart): server tests 19 passed, redeployed, live files now match main.
- **demo/check.py live: 10/10 green twice**, /consult 26 s (L40S warm).

## Live check and Devin wave 3, 11:30 am (Claude)
Redeployed merged main (assistant L4 warm with fixer, dashboard). Server 19 and assistant 83 tests pass. `demo/check.py` live:
8 of 9 steps green; /consult took 72 s online and 66 s for the offline sync (morning: about 45 s; cause not yet known).
The red alert step was a checker bug: the new seed spans Bandalo and Meliandou and the offline record took Bandalo. Fixed to
use SEED_VILLAGE; a manual repro with Meliandou fired the 5/5 alert. Jason's stage line says Meliandou, so the stage path works.
Jason left for 30 min (11:30) and asked for another Devin round on product polish, real-life workflows, prettiness and iOS
best practices. Added that scope to app-qa (sole owner of app-ios/) and map-qa (sole owner of dashboard/ and server/);
new wave 3: workflows (docs/workflows-qa.md, fixes in exporters/ and surveillance/), results-pretty, readme-pretty. Chief of
staff merges waves 2 and 3 until a 12:10 freeze.

## Assistant on L40S, 11:40 am (Claude)
Warm /consult on L4 was 62 s, over the runbook's ~55 s sync window. Redeployed with ASSISTANT_GPU=L40S (MIN_CONTAINERS=1, fixer
adapter): 37.6 s and 38.1 s warm. Keep L40S for the demo; redeploy command needs ASSISTANT_GPU=L40S or it reverts to L4.
Jason (11:40): hand remaining work to Devin rather than Claude doing it hands-on.

## Devin wave 2, 11:17 am (Claude)
All 15 sprint PRs (#18 to #32) are merged to main; only the chief of staff is still working. Launched 4 fix-only Fusion
QA sessions on merged main, with PRs due by an 11:55 code freeze: demo-rehearsal (demo/check.py plus every gate), map-qa,
app-qa (simulator UI test) and numbers-audit (prose against the ledger). Next: Claude deploys the merged assistant and
dashboard, runs demo/check.py live, then installs the app on Jason's iPhone.

## Poll opener added, 11 am (Claude)
Jason wants the demo to open with "what killed the most people in the 20th century?" Answer: smallpox, about 300M
(more than all the century's wars combined, about 231M, and about 6x the 1918 flu, about 50M). Added as `q0`, the first
question in `poll/questions.json` (poll is now 5 questions; tests updated, 23 passed), fact 0.1 in `pitch/facts.md`, line
in `pitch/script.md` Beat 1 (adds ~8s: trim elsewhere), ledger `poll_opener_20th_century_killers`. Do not claim it beat cancer or heart disease: heart disease (~600M, our rough estimate) clearly beat it and cancer (~200-300M) is too close
to call; say "deadliest single disease". Jason (11 am): pitch script only, no slides yet; do not build or edit slides.
Live poll redeployed with q0 at ~11:15 am and votes reset to 0 (Jason had not shared it yet). Motivation facts 0.2 (smallpox
timeline, ~4M/yr) and 0.3 (R0s, H5N1 48% CFR, no human-to-human spread) added to pitch/facts.md.

## Map sprint (Devin)

- The light map, case arrival, case links, and cluster alert were verified against local FastAPI. The map uses bundled assets and the existing SSE contract. See [local demo steps and capture](../dashboard/STATUS.md). No deployment from this branch.

## Integrated product, 10:10 am (Claude)

- **Merged:** Devin PRs #11 to #16 and the on-device branch (#17). Main has the Sentinel app with on-device MedGemma 2, the record pass, scorer v2, the results page, the outbreak map and the fact sheet.
- **Live `/consult` runs the trained fixer** (`RECORD_FIXER_ADAPTER_PATH=/vol/sentinel/ckpt/fixer/final`, one warm L4). Every live report and every offline sync now runs Whisper large-v3, then our MedGemma 2 fixer, then record extraction. The record carries `transcript_draft` (Whisper) next to `transcript` (Sentinel). The map's case panel shows the word diff. Example from the bundled report: Whisper "Miliandao", Sentinel "Meliandou". A live consult takes about 40 s on the L4.
- **Offline to sync, verified in the iPhone 17 Pro simulator with the real on-device model:** offline report, on-device answer, a follow-up added household_cluster, then on reconnect the phone posted record plus recording to `/consult`. 38 s later the dashboard showed the record rebuilt by `medgemma-2-e4b-tuned`, with the follow-up facts (funeral, household cluster) kept. If the pass fails, the phone posts its own record to the dashboard, so no record is lost.
- **App defaults now point at the live server** (mock off). A fresh install on the iPhone needs no Settings change. Not yet run on the physical iPhone, which was not connected.
- **Results page** lives at `<dashboard>/results_page/` and is linked as "Speech results" on the map. It shows the held-out table with a medical-word column, the head-to-head against both Whispers, the learning curve, and per-clip held-out transcripts. Scores come from `bench/scripts/score_speech.py`, which reproduced Codex's WER and rare-word numbers exactly (`results/sentinel/scores.json`).
- **Head to head on 1,000 held-out clips, paired 95% intervals:** against stock Whisper, medical-word recall +4.4 (+3.2 to +5.5), rare-word +10.8, WER -16.0. Against the AfriSpeech-tuned Whisper, medical-word +2.6 (+1.1 to +4.0), rare-word +2.3 (+0.7 to +3.9), WER +0.2 (-3.7 to +4.3, no clear difference).
- **Review fixes (Sonnet reviewer):** a sync now fails if the server cannot forward to the dashboard, so the phone keeps the record and posts its own copy. A slow `/consult` keeps the record queued instead of racing the corrected copy. Merged events are deduplicated. Follow-up answers skip the fixer, which runs only on first reports. Rerun in the simulator: offline record in 12 s, synced in 37 s, rebuilt by the tuned model with the follow-up facts kept.
- **Dashboard gotcha:** a redeploy while a browser holds the live feed open left the dashboard hanging. Fix: `.venv/bin/modal container list`, then `.venv/bin/modal container stop -y <dashboard container>`. Do not redeploy during the demo. Reset test records before presenting (`POST /reset`).

## Final speech result

Whisper large-v3 plus the trained MedGemma 2 fixer won the development selection. The frozen adapter completed 2,250 steps on 16,000 AfriSpeech human clips and 2,000 ElevenLabs synthetic clips. A fresh worker reloaded the saved weights and ran the full two-pass inference path. The synthetic load check reused a training example and establishes operability. Quality numbers below come from 1,000 distinct held-out clinical clips with matching predictions from every model.

| Model | Word error rate ↓ | Rare-word recall ↑ | Medical lexicon errors ↓ |
|---|---:|---:|---:|
| Stock Whisper large-v3 | 33.15% | 67.55% | 56/565 |
| Stock MedGemma 2 | 41.29% | 63.24% | 64/565 |
| Stock Whisper plus stock MedGemma 2 | 26.30% | 70.76% | 45/565 |
| AfriSpeech-tuned Whisper medium | 17.04% | 76.06% | 40/565 |
| Stock Whisper plus our trained MedGemma 2 | 17.19% | 78.36% | 36/565 |

Rare-word recall gained 10.8 percentage points over stock Whisper (paired 95% interval +9.6 to +12.1). Negation errors were 9/102 for our system and 8/102 for stock Whisper. The tuned Whisper comparison gives two different leaders across the primary recall metric and overall WER. The matched synthetic-data ablation reported below did not show a development rare-recall gain from synthetic augmentation alone.

The checkpoint is at `/vol/sentinel/ckpt/fixer/final` on `frontier-sentinel-vol`. From `bench/`, reproduce the load check with `../.venv/bin/modal run modal_scripts/sentinel_overnight.py::verify --variant fixer --adapter /vol/sentinel/ckpt/fixer/final`. The frozen model revisions, weight hashes and decoding settings are in [selection.json](../results/sentinel/selection.json). The complete five-model comparison is in [test_scores.json](../results/sentinel/test_scores.json). The tuned inference path is verified on Modal. The iPhone simulator check below used stock mobile weights.

Modal reported $56.03 metered and $0 billed at 9:10 am. The detached selection and scoring finished while Sol's chat was usage-limited. The earlier snapshots below describe overnight work in progress.

## Additional clinical and offline checks

- The existing clinical adapter completed 380 optimizer steps on 2,878 AfriMed-QA training questions, 15 follow-up examples and 154 conversational speech segments. Full paired evaluation on 712 African medical questions, 200 synthetic triage vignettes and 25 follow-up scenarios launched in Modal app `ap-CkemDXvO5nXmgBwJQPMLIg`. Previous clinical JSONs from single-item smoke checks do not establish accuracy.
- In the booted iPhone 17 Pro iOS 26.3 Simulator, the stock 4.7 GB mobile MedGemma bundle with its audio encoder on CPU transcribed the bundled synthetic field recording directly. The transcript preserved “bleeding gums,” “malaria rapid test is negative,” and “she cannot drink.” This probe bypassed Apple Speech and used no network inference. The shipping offline app uses Apple Speech. The physical iPhone was unavailable, and the trained speech adapter still needs device-format conversion and verification.

## Speech training handoff (Dec 5, 5:18 am ET)

- **Current development leader verified.** The hard-draft fixer reached **70.7% rare-word recall and 22.6% WER** on all 300 development clips. It missed **13/175 medical lexicon occurrences** and made one negation error, with zero deleted negation words. Wrong-word AUROC was 0.711 across 4,024 emitted words. The 122 omitted reference words had no token confidence. Both training count and sampling differ from the 1,000-example ablation. The domain-matched random control used 2,400 human clips per arm, domain mix, seed, and 300 optimizer steps (`ap-WDmAsvFEHRhASRvd0YFMgF`). It reached 68.6% rare-word recall and 26.6% WER, with 19/175 medical lexicon misses and two negation errors. The hard-draft arm gained 2.2 recall points over random (speaker-paired 95% interval 0.6 to 3.8). The hard-draft terms were chosen on these development clips, so this comparison is exploratory.
- The current leader loads from `/vol/sentinel/ckpt/fixer_hard/final`. From `bench/`, run `../.venv/bin/modal run modal_scripts/sentinel_overnight.py::verify --variant fixer_hard --adapter /vol/sentinel/ckpt/fixer_hard/final`. Fresh app `ap-TAzlDBdLRZq5b5G1tFZbEe` loaded and drafted in 25.36 s, and decoded in 3.05 s. It preserved Yetunde and amoxicillin on `synth0` but still rendered Gueckedou as “Gwekido.”

- **Earlier tuned fallback verified.** LoRA weights are at `/vol/sentinel/ckpt/fixer_ablation_human/final` on `frontier-sentinel-vol`. From `bench/`, run `../.venv/bin/modal run modal_scripts/sentinel_overnight.py::verify --variant fixer_ablation_human --adapter /vol/sentinel/ckpt/fixer_ablation_human/final`. Fresh app `ap-1i0CatzwCpDlhgydHTGnbG` loaded the adapter, drafted in 22.75 s including model loads, and decoded in 3.14 s. It preserved Yetunde and amoxicillin on `synth0` and still transcribed Gueckedou as “Gwekido.”
- Both 125-step ablation arms consumed 1,000 examples. On the same 300 development clips, both reached **67.4% rare-word recall**. Human-only had **24.9% WER**, human plus synthetic had **27.2%**, and the stock combination had **35.2%**. The human-only recall gain over stock combination was **3.7 points** (speaker-paired 95% interval **1.6 to 6.1**). The synthetic swap changed rare-word recall by **0.0 points** (95% interval **−1.4 to +1.5**).
- Human-only and mixed arms missed 24/175 and 20/175 medical lexicon occurrences, respectively. They made three and two negation errors, respectively, with zero deleted negation words in both. Wrong-word detection AUROC was 0.722 and 0.695. Confidence covered all 4,049 and 4,136 emitted words, respectively. The 121 and 115 omitted reference words had no confidence score.

- **Usable fallback verified in a fresh Modal worker.** `openai/whisper-large-v3` drafts the English transcript, then `google/medgemma-2-E4B-it` receives the same audio and the draft. The fixer uses the prompt in `bench/modal_scripts/sentinel_overnight.py`, greedy decoding and a 200-token cap. From `bench/`, run `../.venv/bin/modal run modal_scripts/sentinel_overnight.py::verify`.
- Synthetic clip `synth0` read back “We referred Yetunde to the health center in Gwekido for a cough, started amoxicillin before transfer.” The reference place is Gueckedou. Load plus draft ran in 27.91 s, and MedGemma decoding took 2.50 s on an A100-40GB. Modal app `ap-VfcBo3OijusB6nbb9iWPcQ`.
- On the 300 development clips, Whisper plus stock MedGemma reported **63.8% rare-word recall and 35.2% WER**, versus **60.8% and 39.2%** for stock Whisper. The paired recall gain was **3.0 percentage points** (95% interval **1.7 to 4.3**). Rare words are a frequency-based proxy. The separate medical lexicon marked 175 reference occurrences, of which the fixer missed 27 (15.4%) and Whisper missed 30 (17.1%). The fixer made 593 insertions versus 689, with three negation errors each. These clips informed development.
- The original training app `ap-zZLg1UM7eopLdyiGL55ofS` started at 2:27 am and stopped at 2:31 am on a clip-ID overlap. The smoke app `ap-PL1lSminP7pQ4MZ2g3smNn` stopped at 2:34 am after saving smoke weights and hitting a warm-worker volume reload error. The split rebuild `ap-XOrmnUbbcGUsky8Ob2rc3d` finished at 2:41 am from 22 cached files.
- Verified splits contain 16,000 human training clips (9,703 clinical), 2,000 previously generated synthetic clips used only for training, 300 development clips and 1,000 clinical test clips. Training overlaps neither evaluation split by clip ID or speaker. Development and test use distinct clip IDs and share 61 speakers.
- Recovery app `ap-bsYVYsYcgdzbKYVR3ngGh0` started at 2:41 am. The audio-only ear reached step 25 at 154 s with finite mean loss of 1.2033. A fresh worker reloaded the step-1 LoRA checkpoint and all 272 saved audio-tower tensors (`ap-q06t93JNZwQ0C6h8pmb8zA`). It transcribed the synthetic example in 5.59 s after a 62.74 s load. The step-1 transcript preserved amoxicillin and missed Gueckedou and Yetunde. The stock fallback has evidence across 300 clips.
- Batch-16 Whisper hit GPU memory limits. The 20-clip batch-4 smoke wrote predictions (`ap-0a9rW9vMF2CXtp8HzqHnco`). Retry app `ap-HXk47SHMwNb8Qm53ZnzyC6` committed all 22 missing draft shards at 3:39 am with five beams, matching the development drafts. Both full fixer runs entered training. Stock MedGemma and community Whisper each wrote four test prediction shards.
- Matched fixer ablation `ap-DjPw0GwXae6bjfuMsf4ScR` started both GPU arms after the original CPU wait expired on a final pending shard. The arms each use 800 identical human clips. One adds 200 human clinical clips and the other adds 200 synthetic field reports. Both use the same seed and 125 optimizer steps.
- A bounded fixer run `ap-OD59gwNCd1YPRJiGYfNigq` trains on 2,400 human clips, emphasizing input drafts with missed clinical terms, names, places or negations. It uses development errors to choose terms, then selects only from training clips.
- Development selection and fresh-worker verification run in `ap-UkYXeVZ0RbabCnwq7kWUC7`. It has verified all 300 development reference IDs. The chosen checkpoint, model revisions and decoding settings will be recorded in `sentinel/selection.json` on `frontier-sentinel-vol` before scoring the held-out comparison to `sentinel/test_scores.json`. Held-out scores are pending.
- At 5:04 am, Modal reported $41.11 metered and $0 billed. The conservative cumulative bound is approximately $105 including unposted usage, the matched control, remaining production of development and held-out scores, verification, and CPU and storage margin. The overnight ceiling is $150, the workspace usage limit is $220, and paid spend stays at $0.

## Clinical and device checks

- The iPhone simulator ran the stock MedGemma 2 E4B mobile model on the bundled synthetic audio and preserved the negative rapid-test result and danger signs. A physical iPhone was unavailable for this speech check. The existing iPhone latency figures below are for local answer generation.
The clinical comparison uses the existing 380-step adapter and batch-8 greedy decoding. Its weights are separate from the speech candidates. Aggregates are in `frontier-sentinel-vol/results/medgemma-2-e4b-clinical-*.json`.

| Held-out task | Stock MedGemma 2 | Clinical adapter |
|---|---:|---:|
| AfriMed-QA MCQ (712) | 208/712 (29.2%) | 473/712 (66.4%) |
| IyawoBench triage (200) | 143/200 (71.5%) | 141/200 (70.5%) |
| IyawoBench critical undertriage (100 urgent cases) | 0/100 | 0/100 |
| Protocol follow-up questions (25), micro F1 | 23.9% | 70.3% |

AfriMed-QA had 209 unparsed stock responses and zero unparsed tuned responses with this prompt and parser. The accuracy gain includes improved answer formatting. Follow-up recall rose from 13.8% to 67.2%, and precision fell from 88.9% to 73.6%. Exact scenario match fell from 28% to 24%.

## Live now (Modal, workspace jason-latz)
| What | URL | State |
|---|---|---|
| Dashboard (map, linked-case graph, cluster alert) | https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run | deployed, 200 OK |
| Breakfast poll (`/vote`, `/results`, `/qr`) | https://jason-latz--frontier-sentinel-poll-web.us-east.modal.run | deployed, 200 OK; admin key in `.env` (`POLL_ADMIN_KEY`) |
| Assistant `POST /consult` (MedGemma 2 E4B, forwards records to the dashboard) | https://jason-latz--frontier-sentinel-assistant.us-east.modal.run | deployed, no warm GPU overnight (cold start) |

Modal spend guard: usage limit $220, spend limit $0, credits $230. Jason's card cannot be charged.

## What exists (all on `main`, every gate green: 182 Python tests + iOS UI test)
| Part | Dir | Gate | One line |
|---|---|---|---|
| iPhone app | `app-ios/` | Xcode UI test, 9 screenshots | Hold to talk, spoken answer, WHO follow-ups, case card, offline queue |
| Assistant | `assistant/` | 58 tests (model mocked) | Audio to transcript to answer + record; signals by fixed rules; never returns 500 |
| Dashboard + server | `server/`, `dashboard/` | 10 tests | 927 real Gueckedou places; upserts records; alert fires on linked unusual cases |
| Exporters | `exporters/` | 61 tests, HL7 validator 0 errors | One record to Go.Data, DHIS2 tracker, FHIR R4 |
| Benchmark + fine-tune | `bench/` | 18 tests; Modal smoke passed | 4 held-out tests; LoRA on train splits only, leak guard |
| Benchmark views | `dashboard/compare.html`, `benchmark.html` | in server tests | "Hear the difference" transcripts; stock vs tuned bars |
| Detection benchmark | `surveillance/` | 12 tests | Days to alert: linked CHW records vs today's weekly reporting |
| Poll | `poll/` | 23 tests | QR poll, live bars, reveal |
| Pitch | `pitch/` | Playwright gate | `facts.md` (sourced), `script.md` (3:00), 10-slide HTML deck |
| On-device | branch `ondevice` (separate session) | in progress | MedGemma 2 E4B on the iPhone (LiteRT-LM), airplane-mode demo |

## Results so far
- **End to end works (12:15 am):** the synthetic field report m4a went to `/consult` on Modal and came back in 55 s
  (cold start included). MedGemma 2 transcript: "Two-year-old girl, fever for three days, vomiting, bleeding gums,
  malaria rapid test is negative, she cannot drink." Answer: urgent referral. Follow-ups: funerals, travel,
  facility visits. Signals `out_of_protocol`, `fever_rdt_negative_with_danger_sign`. Record appeared live on the dashboard.
- **On-device (branch `claude/ondevice-d42818`, 13 commits):** MedGemma 2 E4B answers on device in the Simulator;
  offline records sync when signal returns. **Measured on Jason's iPhone 16 Pro (GPU): 17.6 tok/s decode, 1.19 s to first
  token, 4.4 s from releasing the button to the full answer (follow-up 3.0 s), model load 2.6 to 4 s.** A no-signal record
  synced to the live dashboard on reconnect (f84b8bed; carries a spurious animal_die_off from a reused test clip: reset before demo).
- **Detection (simulated, 900 outbreaks in Gueckedou's real villages, matched at <= 0.1 false alarms per district-month):**
  median days from first case to alert: today's weekly reporting 55, linked CHW records 28. Paired: **21 days earlier**
  (IQR 9 to 38), earlier in 84% of outbreaks. Caught before 30 cases: 92% vs 20%. At 40% CHW coverage the gain is 14.5 days.
  Source: `surveillance/results/detection.json`, chart `detection.png`, assumptions in `surveillance/README.md`.
- **MedGemma 2 smoke (1 clip, means nothing yet):** word error rate stock MedGemma 2 36%, Whisper large-v3 12%.
- **Data splits (checked against real data):** AfriMed-QA 2,878 train / **712** held-out (10 paraphrases of train items removed);
  IyawoBench 200 test only; follow-ups 15 train / 25 test; AfriSpeech-Dialog 11 train / 6 test conversations (154 / 61 clips).

## Running overnight (Modal, survives the laptop closing)
1. Stock MedGemma 2 + Whisper on all 4 held-out tests (`eval_stock.py --tasks all`).
2. `overnight.py::overnight --epochs 1`: LoRA train, then the same 4 tests on the tuned model.
   Results land on volume `frontier-sentinel-vol`; fetch: `.venv/bin/modal volume get frontier-sentinel-vol results results --force`.
3. On-device session: download the 4.7 GB LiteRT model, wire it into the app; may need one Xcode signing click.

## Rubric scorecard (judging: Impact 30, AI 30, Feasibility 25, Demo 15)
| Criterion | What we show | Gap to close by 10 am |
|---|---|---|
| Impact & problem (30%) | Ebola 2014 detection lag; 7-1-7 tail; GSMA 1 in 10 uncovered; Senegal CHWs asked for better reporting tools; **21 days earlier** in simulation | Jason's referral story; poll numbers |
| AI innovation & technical (30%) | MedGemma 2 audio in, two days old; held-out African benchmark with leak guard; LoRA; on-device E4B (LiteRT-LM); deterministic signals; linked-case detection | Real stock vs tuned numbers (overnight); on-device tok/s on Jason's phone |
| Feasibility, safety, privacy, deployment (25%) | Working loop phone to Modal to dashboard; offline queue; on-device mode; Go.Data/DHIS2/FHIR (HL7 0 errors); pseudonyms; never characterizes pathogens; refers on danger signs | **Fix the privacy claim** (below); a safety and privacy slide |
| Presentation & demo (15%) | Volunteer, card, alert flips red; airplane mode; backup video | Rehearse 3x |

Privacy claim fix: the deck and `pitch/script.md` say "audio and transcripts never leave the device". False on the server path:
the app uploads audio to `/consult` and `assistant/` saves it on the Modal volume. True statements: exports (Go.Data, DHIS2, FHIR)
carry a pseudonym and no transcript; in on-device mode audio never leaves the phone. Either reword, or stop saving audio server-side.

## Decisions for the review
1. **If fine-tuning gains little:** chart "stock MedGemma 2 vs our system" (MedGemma 2 + local word list + WHO checklist + LoRA), labelled as a system.
2. **Demo climax:** volunteer reads a scenario card; dashboard pre-loaded one case short; their case flips the alert red. Airplane mode only if on-device lands.
3. **Detection wording:** say "in simulation" and "21 days earlier"; the scan statistic (47 days) loses to the simple linked rule, so do not pitch the scan.
4. **Poll questions** (`poll/questions.json`) and the personal-story slot in `pitch/script.md` need Jason.
5. **Warm GPU:** set `MIN_CONTAINERS=1` 30 min before presenting (about $1/hour from credits).

## Morning commands
```bash
.venv/bin/modal volume get frontier-sentinel-vol results results --force   # benchmark JSON
uv run --python 3.12 --with playwright python pitch/deck/gate.py            # real bars into the deck
cd assistant && DASHBOARD_URL=https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run MIN_CONTAINERS=1 ../.venv/bin/modal deploy modal_app.py
curl -X POST "https://jason-latz--frontier-sentinel-poll-web.us-east.modal.run/api/reset?key=$POLL_ADMIN_KEY"
```
iPhone: Settings, turn off mock server, base URL = the assistant URL.

## Caveats (all in one place)
- Detection numbers come from a simulator with stated assumptions (reporting delay, completeness, CHW coverage), not field data.
- Benchmark numbers are not in yet; the 1-clip smoke result is not evidence.
- Coverage: GSMA verified 10% (2025 ed.) / 9% (2026 ed.) of SSA with no mobile broadband; nothing verified about Meliandou itself.
- Fine-tuned weights run on the server only; the phone runs stock MedGemma 2.

- 2026-12-05 (Claude, outbreak words): built `results/outbreak_words/lexicon.json` (1,015 places, 101 diseases, written from knowledge before looking at test text) and `bench/scripts/score_outbreak_words.py`. The 1,000-clip test set has only 2 place and 10 disease occurrences, so the score is too small to quote as evidence. Numbers in ledger key `outbreak_words`. Score a new system: `uv run --with jiwer --with wordfreq python bench/scripts/score_outbreak_words.py "LABEL=PATH" ...`.
