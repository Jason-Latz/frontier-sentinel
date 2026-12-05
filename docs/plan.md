# Plan v2 (HQ, Fri 2026-12-04 9:30 pm ET). Supersedes v1 and the idea section of context.md.

## The product in one breath
A voice-first medical assistant for aid workers in sub-Saharan Africa, built on MedGemma 2 (released 2026-12-03)
and measurably better than stock MedGemma 2 at understanding African-accented medical speech and African
clinical questions. Phase 1 earns trust (aid workers use it because it is better at their job). Phase 2 is the
payoff: every conversation leaves a structured case record that flows into the systems ministries already run
(Go.Data, DHIS2, EHRs via FHIR) and pools into an outbreak graph that surfaces clusters early.

## Why this shape (judge feedback, Fri evening)
- Sell to aid workers, not consumers. Win on a benchmark of their task, like OpenEvidence/Hippocratic.
- Cloud is fine (records upload when there is signal), so the phone memory limit no longer binds.
- Novelty anchor: MedGemma 2's E4B takes audio directly (audio is E4B-only). Nobody can have measured how it
  handles African-accented medical speech; it is two days old.

## The benchmark (the technical core)
1. Spoken: AfriSpeech-Dialog (open; 20 simulated doctor-patient conversations, ~2 h, Nigerian accents, with
   transcripts). Metric: word error rate and medical-term error rate of MedGemma 2 E4B listening directly,
   vs a Whisper baseline, vs our LoRA-tuned E4B. AfriSpeech-200 (200 h, clinical) requested Fri 9:20 pm;
   approval is manual and other requests have sat for days, so plan without it.
2. Text: AfriMed-QA v2 (15,275 rows, open to us). Caveat: MedGemma 1 trained on 1,003 AfriMed-QA examples
   (MedGemma tech report), so remove that overlap and add a fresh held-out set.
3. Chart: stock vs tuned, per task. "Better at what you do, measured."

## MedGemma 2 card facts (read Fri 10:15 pm)
- Card reports MedGemma 2 4B AfriMed-QA accuracy 68: there is headroom.
- Post-training data is described only as de-identified and licensed medical data; AfriSpeech is not named, so we cannot rule it in or out.
- Audio evals on the card: de-identified medical dictation (WER 10-15%), not African accents.
- Decision: remove overlap from AfriMed-QA and add a fresh held-out set; no contamination line on the slide.

## The demo (3:00)
Neglect slide (NIH: cancer $7.85B vs pneumonia $159M) and the problem; Jason speaks a field report into the
iPhone; it answers by voice and a structured case record appears; the record shows up in Go.Data/DHIS2/FHIR
format ("fits your workflow" slide); pooled records light a cluster on the outbreak graph; benchmark chart.

## Tonight (Jason has until ~10:15)
1. `modal setup` + redeem Modal credits (guide's Tools & Credits form). HF token (`hf auth login`).
2. HQ commits + pushes docs so Devin can read them (Jason approves the commit).
3. HQ starts the workstream sessions; MedGemma 2 smoke test on Modal before bed.

## Saturday
7:00 read HQ summary. 8:00-10:00 integrate at venue, walk every demo beat. 10:00 freeze. 10-11 slides +
backup video. 11-12 rehearse 3x. 12:00-12:30 README, push, submit.

## Cut list (in order)
1. Live posts to public DHIS2/FHIR servers (keep validated payloads). 2. Outbreak graph polish.
3. Text benchmark (keep spoken). Never cut: voice in the app, the stock-vs-tuned chart, the workflow slide.

## People to connect with (Jason asked, Fri 7:50 pm)
- Raj Mehta, Percepta (judge; Percepta Transformation Prize $1,500 = fits real workflows).
- Hippocratic AI: Vishal Parikh (CPO, judge). Jason already talked to him Fri evening. Ask him for a CEO intro if that matters.
- Eashan Sinha, Cognition (judge). Devin can own one bounded workstream (exporters).
- Tyler Olkowski, General Catalyst (judge): draft email in Gmail asking for his MedGemma 2 talk materials.
- Best window: Sat 8:00-9:00 breakfast, before judging. Notes on each: Jason's people page (link in `event.md`).
