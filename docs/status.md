# Status: review point (Sat 2026-12-05, ~12:05 am ET)

One page for Jason. Read this first in the morning; HQ updates it when overnight results land.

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
