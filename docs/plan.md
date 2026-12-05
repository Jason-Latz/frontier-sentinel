# Plan v3: Sentinel (Sat 2026-12-05, 2:45 am ET). Supersedes v2 (in git history) and context.md's idea section.

Launched 2:45 am after Jason said to build a robust plan and spend the credits; Jason subsequently set the cumulative overnight usage cap at $150, with $60 reserved for tomorrow. Submit the repo by 12:30 pm, hard deadline 1:00, 3-minute screen-share demo.

## The claim we are testing
African health workers' speech is where medical AI breaks: drug names, diseases and village names get misheard,
and those are the words a case record and an outbreak alert depend on. Google's MedGemma 2 (out Dec 3) is a medical
model that listens. We measure whether its medical knowledge makes it hear medicine better, and train it to do so.

Honest ceiling: Intron's commercial Sahara (about 16,000 hours of data, by their account) leads published
benchmarks. We cannot beat that overnight on 200 hours. Our defensible claim is "beats Whisper on medical words,
open and offline-capable", and only if the numbers say so.

## Measured tonight (300 clinical clips, 26 accents, AfriSpeech-200 test speakers; `results/twin/`, ~$3)
| Model | Rare words right | Everyday words right | WER |
|---|---|---|---|
| Gemma 4 E4B (MedGemma 2's general sibling) | 52.1% | 78.8% | 43.2% |
| MedGemma 2 E4B | 57.3% | 80.7% | 45.2% |
| Whisper large-v3 | 60.8% | 86.1% | 39.2% |
| Whisper draft, then MedGemma 2 listens and fixes it (no training) | 63.8% | 87.0% | 35.2% |
Paired bootstrap: MedGemma 2 vs its sibling on rare words +5.2 points (95% CI +2.8 to +7.7), on everyday +2.0;
combination vs Whisper on rare words +3.0 (+1.7 to +4.3). "Rare" = Zipf frequency < 4 (mostly drugs, diseases,
anatomy, names); a proxy, not entity labels. These 300 clips are now dev data and are excluded from the test set.

## Overnight run (Modal, detached: `bench/modal_scripts/sentinel_overnight.py`)
1. Data: 10 of 28 AfriSpeech-200 train chunks (public copy `evie-8/afrispeech-200`, approved by Jason), 16,000
   clips, both domains (Afonja et al. 2024: general-only training hurts clinical). Test: 1,000 clinical clips from
   test speakers; train speakers that appear in test are dropped (asserted).
2. ElevenLabs: up to 2,000 synthetic field reports (Nigerian-accented voices; Meliandou, Gueckedou, drug and
   symptom vocabulary). Training only. Never tested on.
3. Whisper large-v3 drafts for every clip.
4. Three fine-tunes of MedGemma 2 in parallel, 3 h wall cap each, checkpoints at 1/3, 2/3, end:
   fixer (audio + Whisper draft in, transcript out; LoRA), fixer_ear (same plus audio tower unfrozen),
   ear (audio only; LoRA plus audio tower).
5. Eval on the 1,000 test clips: stock MedGemma 2, stock fixer, every final checkpoint (mid checkpoints on 250),
   a community AfriSpeech-fine-tuned Whisper (`Professor/whisper-medium-afrispeech`) as the fine-tuned-Whisper
   reference. Per-token log-probs saved for the confidence AUROC (read-back feature).
Cumulative Modal workspace usage through tonight is capped at $150, including earlier jobs (original training estimate $40 to $70). Modal's own usage limit $220 and spend limit $0 stay.
Jason expanded the overnight mandate. Aim for $120 to $140 of useful cumulative experimentation under the $150 hard ceiling. Queue matched speech experiments, the paired clinical assessment and the offline compatibility test. Preserve enough budget and time for final verification.

## Outcomes and the story for each (decided before results)
- Fine-tuned MedGemma 2 (ear) beats Whisper on rare words: lead with it.
- Fixer beats Whisper and the fine-tuned Whisper: "Whisper hears, MedGemma 2 understands"; architecture slide.
- Nothing beats Whisper after training: the twin result (medical training measurably improves hearing of medical
  words, controlled against its own general sibling) plus the untrained combination (+3.0 points).

## Product and demo (Jason scripts the demo; no slide deck)
- On the phone, offline: MedGemma 2 answers in about 6 s (measured on Jason's iPhone 16 Pro, branch
  `claude/ondevice-d42818`).
- At sync, on the server: Whisper plus MedGemma 2 fixer makes the record right before it reaches DHIS2/Go.Data/FHIR.
  Nobody waits on it, so latency is free. Privacy: the conversation stays on the phone; only the record travels.
- Why accuracy matters: a misheard village cannot be linked to its cluster (Ebola 2014 went undetected for more
  than 3 months while the cases looked like diarrhoea); a misheard drug is a wrong record.
- Name: Sentinel.

## Morning (Jason up about 8:30)
1. 8:30 read `docs/status.md`: the results table, learning curves, which outcome happened.
2. Plug the winning model into `/consult` (record path) and the results page into the dashboard.
3. Jason scripts and rehearses; README; submit by 12:30.

## Devin overnight (no GPU; branches and PRs; briefs in `docs/devin.md`)
Results page, scorer v2 (medical lexicon, per-accent, AUROC), Sentinel app redesign, interactive outbreak map, record-accuracy pass in
`/consult`, fact sheet with primary sources.
