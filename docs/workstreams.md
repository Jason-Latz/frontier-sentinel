# Workstreams v2 (HQ map, Fri 2026-12-04 9:30 pm ET)

## Rules for every workstream session
- This repo; edit only your own directory. Read anything. Shared shapes are in `docs/contracts.md`; ask HQ
  (or Jason) to change them, never edit `docs/`.
- Keep `<your dir>/STATUS.md`: done, next, blockers, gate command and its last output, and a plain-English
  explanation Jason can say on stage. Done = gate passes and STATUS.md shows it.
- No git commits (Jason commits). No em dashes in prose. Synthetic or public research data only, never real
  patients. Subagents use `model: "sonnet"`. Verify facts at the source before writing them down.
- Modal spend cap for the whole project: $60. Use the project venv: `.venv/bin/modal`, `.venv/bin/python`.

| # | Workstream | Dir | Gate |
|---|---|---|---|
| 1 | Benchmark + fine-tune (critical path) | `bench/` | `results/*.json` for stock vs tuned on spoken + text; chart |
| 2 | Voice-first iPhone app | `app-ios/` | simulator: record audio, get answer + case record; then Jason's phone |
| 3 | Case records + exporters (Devin candidate) | `exporters/` | Go.Data, DHIS2 and FHIR payloads validate; tests pass |
| 4 | Outbreak graph + dashboard | `dashboard/` | synthetic district: records in, cluster alert out; tests pass |
| 5 | Pitch + facts | `pitch/` | every slide number traces to `facts.md` or `results/` |

## 1. Benchmark + fine-tune (`bench/`, writes `results/`)
- Modal app serving MedGemma 2 E4B (audio + text). Smoke test first: one audio clip and one text question.
- Spoken eval: AfriSpeech-Dialog medical conversations (open dataset). Transcribe turns with E4B (audio in),
  Whisper large-v3 as baseline. Metrics: WER, and error rate on medical terms (drug, disease, symptom words).
  Hold out whole conversations/speakers for test.
- Fine-tune: LoRA on E4B audio-to-transcript with the train split (plus AfriSpeech-200 clinical if access
  lands). Re-run eval. Report honestly even if the gain is small.
- Text eval: AfriMed-QA v2 MCQ test split, stock vs tuned, deduped against the 1,003 examples MedGemma 1 used
  if identifiable; otherwise state the overlap risk in results.
- Output `results/<model>_<task>.json` (contract) and `results/benchmark.png`.

## 2. Voice-first iPhone app (`app-ios/`)
- SwiftUI. Hold-to-talk records a field report or question; uploads audio to the Modal endpoint (queues
  offline, sends when signal returns); plays the spoken answer; shows the structured case record card.
- Start against a stub endpoint returning the contract; switch to Modal when #1's endpoint is up.
- Gate: simulator flow works end to end with a recorded clip; then Jason's iPhone 16 Pro.

## 3. Case records + exporters (`exporters/`)
- Python: case record (contract) to Go.Data case/contact JSON (per the open-source Go.Data API model, GitHub
  WorldHealthOrganization/godata), DHIS2 tracker event, FHIR R4 bundle (Patient, Encounter, Condition,
  Observation). Validate FHIR with a validator; DHIS2 and FHIR may be posted to public sandboxes only if
  Jason approves.
- Gate: unit tests per exporter; sample payloads in `exporters/samples/`.

## 4. Outbreak graph + dashboard (`dashboard/`)
- Synthetic district (OpenStreetMap villages, Gueckedou, Guinea) with a hidden generic outbreak linked by
  shared events (funeral, market). Records in the contract shape; link records into a graph (people,
  households, villages, events, symptoms); space-time cluster alert. Web page: map + growing graph + alert.
- Generic case-count process only; never model a specific pathogen's properties.
- Gate: tests show the alert fires on injected clusters and stays quiet on null runs; screenshot in STATUS.

## 5. Pitch + facts (`pitch/`)
- Facts already gathered: `docs/neglect-data.md`, `docs/problems.md`. Add: DHIS2 country count, Go.Data
  deployments, FHIR/OpenMRS use in Africa, AfriSpeech/AfriMed-QA citations, MedGemma 2 card facts.
- Slide outline + timed 3:00 script following `docs/plan.md`; numbers from `results/` as placeholders.

## Devin sessions (launched Fri 2026-12-04 ~10:25 pm ET, wrap up by midnight, each opens a PR)
- Exporters (branch devin/exporters): https://app.devin.ai/sessions/c63d5434c9324b1582012760c50b4b92
- Live dashboard + server (devin/dashboard), benchmark data + harness (devin/bench): see Devin sidebar.
- Voice-first iPhone app on macOS (devin/ios-app): https://app.devin.ai/sessions/1689187d56c242fe92d154db5094072e
- Secrets still missing in Devin: MODAL_TOKEN_ID, MODAL_TOKEN_SECRET, HF_TOKEN (add in Devin settings, not git).
