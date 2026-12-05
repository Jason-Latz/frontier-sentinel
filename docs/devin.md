# Devin briefs, Sat 2026-12-05 overnight (read docs/plan.md first)

Shared rules for every session: work on your own branch `devin/<name>` off `main`, open a PR, touch only your
folder, keep tests green, no em dashes in any copy, synthetic data only, never commit secrets. Finish by 7:30 am ET.
Every number you write must come from a file in `results/` or a primary source you link. Use your strongest model
and think carefully: this ships at noon.

## 1. results-page (`results_page/`)
Static HTML page (no build step, one `index.html` + JS reading JSON) that shows the speech benchmark:
- Table of models (rare-word recall, everyday-word recall, WER, 95% CIs) from `results/twin/scores.json` now and
  `results/sentinel/scores.json` later (same shape; design for both, plus a `learning_curves` key:
  `{variant: [{step, loss}], ...}` and per-checkpoint scores).
- Side-by-side transcripts per clip (reference, Whisper, MedGemma 2, combination) from `results/twin/*.jsonl` with
  `meta.json`; rare words (wordfreq Zipf < 4) highlighted green when right, red when missed. Filter by accent.
- Plain, clean, judge-readable. One-line caption per view (what it shows, n). Caveats in one section at the end.
Gate: `python -m http.server` and open it; add a tiny pytest that the JSON loaders accept both shapes.

## 2. scorer-v2 (`bench/scripts/`, `bench/tests/`)
Extend `bench/scripts/score_twin.py` into `score_speech.py` that scores any directory of `{id, hyp, tokens}` jsonl
files against references:
- Medical lexicon labels in addition to the rarity proxy: build `bench/src/frontier_bench/assets/medical_lexicon.txt`
  from public lists (WHO Model List of Essential Medicines names, ICD-10 chapter terms, common anatomy); cite sources
  in a header comment. Report recall on lexicon words, rare words, everyday words.
- Per-accent breakdown; paired bootstrap CIs for model differences (copy the approach in score_twin.py).
- Confidence AUROC: for each reference medical word, take the model's minimum token log-prob over the hypothesis
  word that aligns to it (jiwer alignment); AUROC of that score at separating right from wrong words.
- Writes `scores.json` in the shape the results page reads. Unit tests with tiny fake data.

## 3. sentinel-app (`app-ios/`, base it on branch `claude/ondevice-d42818`)
Redesign the iPhone app as **Sentinel**: clean native iOS look (SF Symbols, system fonts, generous spacing, one
accent color), large hold-to-talk control, answer card, follow-up chips, a record card that shows the structured
fields. Remove the line "Talk, do not fill in forms." and any stage copy. Keep on-device MedGemma 2, offline queue,
sync. Build in the simulator, screenshots in the PR. Do not change the model code paths.

## 4. record-pass (`assistant/`)
Add a record-accuracy pass to the `/consult` service: when a record syncs with its audio, run Whisper large-v3 to
draft and MedGemma 2 to fix the draft (prompt in `bench/modal_scripts/sentinel_overnight.py`, `FIXER_PROMPT`),
then rebuild the structured record from the corrected transcript. Optional LoRA adapter path from an env var
(the overnight run writes adapters to the Modal volume under `sentinel/ckpt/<variant>/final`). Tests with mocks;
no deploy needed (no Modal tokens in Devin).

## 5. facts (`docs/facts.md`)
One fact sheet for the pitch, every line with a primary-source link and the exact quote: AfriSpeech-200 (size,
accents, license), Afonja et al. 2024 (Interspeech: entity errors, fine-tuning gains), AfriSpeech-MultiBench 2025
(Sahara, GPT-4o, Gemini, Whisper medical WER, African-name WER), Intron's training data claims, MedGemma 2 release
and E4B audio input, Ebola 2014 detection timeline (WHO), 7-1-7 detection study, GSMA coverage gap (read GSMA's own
PDF, not news). Flag anything you could not confirm at the source.

## 6. outbreak-map (`dashboard/`)
Make the dashboard map the most striking thing on screen, for a 3-minute live demo:
- Full-bleed interactive map of the Gueckedou area (the 927 real places already in `dashboard/`), dark basemap,
  smooth zoom and pan. Cases appear as pulsing points the moment a record arrives (existing live feed).
- Links between cases (shared funeral, household, travel) drawn as animated arcs; a cluster that crosses the alert
  threshold glows red with a ring that expands, and the alert banner slides in.
- A time slider that replays the synthetic outbreak day by day, and a side panel for a clicked case: the structured
  record, and the transcript with corrected medical words highlighted (Whisper draft vs Sentinel), from the record.
- Smooth on a laptop at 60 fps with a few hundred points; works offline from local assets (no CDN at demo time).
Keep the existing server contract and tests green; add a screen recording or screenshots to the PR.

## Training backstop on request

Sol owns the live Modal training, the checkpoint selection and the $150 cumulative ceiling. The detached coordinator handles training progress and scoring if the chat pauses. If a recovery or scoring stage fails, give Devin the current code diff and a sanitized error excerpt. Devin can reproduce the failure on small fixtures, check split and prediction integrity, and prepare a tested patch on its own branch. Sol checks live checkpoint state and budget before applying a recovery. The new training changes are local until Jason asks to publish them.
