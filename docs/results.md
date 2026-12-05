# Results (as of 2026-12-05 12:40 ET)

The source of truth is [`results/ledger.json`](../results/ledger.json). This page is a readable view of it. Check that every number still matches its result file with `python3 results/check_ledger.py`. Numbers marked *chat* exist only in a chat transcript; recompute them before quoting them publicly.

## Headline (12:37 ET): real doctor-patient conversations, 19% fewer medical-word errors

AfriSpeech-Dialog: all 17 recorded medical conversations (215 segments, 732 medical terms), an independent benchmark. Each conversation is fixed by a model retrained on the *other* conversations, never on itself (3-fold cross-validation). Whisper-normalized scoring. Source: `results/sprint/dialog/scores_crossval_all17.json`.

| System | Medical-term errors | WER | Rare words | Negation errors |
|---|---:|---:|---:|---:|
| robello (best public African clinical Whisper) | 102 | 17.34% | 80.74% | 89 |
| robello + last night's fixer | 98 | 21.29% | 83.98% | 199 |
| **robello + conversation-tuned fixer (T4)** | **83** | **16.35%** | **84.90%** | **83** |
| T4 + gated merge | 79 | 16.99% | 84.75% | 87 |

T4 vs robello: 19 fewer medical-term errors (conversation-paired 95% CI 10 to 29 fewer), lower WER, fewer negation errors. With gated merge: 23 fewer (CI 14 to 33).

## Read speech (sprint, 10:44 ET): the fixer improves every recognizer

Same 1,000 held-out human AfriSpeech clips. The fixer is last night's frozen MedGemma 2 model, not retrained for any of these recognizers.

| Recognizer | Alone WER | + our fixer WER | Rare words alone → fixed | Medical-term errors alone → fixed |
|---|---:|---:|---:|---:|
| Stock Whisper large-v3 | 33.15% | 17.19% | 67.55% → 78.36% | 56 → 36 |
| AfriSpeech-tuned Whisper medium | 17.04% | 13.06% | 76.06% → 81.23% | 40 → 34 |
| robello large-v3 clinical DoRA (best public) | 16.47% | **12.78%** | 79.45% → 81.41% | 39 → 35 |

robello + fixer vs robello alone: rare-word recall +1.96 pp (speaker-paired 95% CI 1.01 to 2.94).

## Outbreak words (held-out synthetic set, 240 clips)

Eval-only voices and sentence templates; 1 in 4 place names and diseases never spoken in today's training clips. Scorer: `bench/scripts/score_oeval.py`.

| System | WER | All outbreak terms | Diseases never trained on | Places never trained on | Drugs |
|---|---:|---:|---:|---:|---:|
| robello alone | 16.8% | 65.4% | 54.9% | 45.0% | 82.5% |
| robello + fixer | 10.4% | 82.4% | 90.2% | 65.0% | 91.3% |
| tuned medium alone | 14.1% | 67.4% | 48.8% | 55.0% | 77.0% |
| tuned medium + fixer | 9.9% | **83.6%** | **92.7%** | **70.0%** | 87.3% |

## Is more training on the same data worth it? (dev, 300 clips)

The fixer's dev WER at step 750: 22.75%; step 1,500: 20.66%; step 2,250: 20.91%. It has flattened, so the retraining runs change the data (robello drafts, outbreak clips, two drafts) instead of training longer.

## Speech: 1,000 held-out clips (183 speakers, 565 medical terms)

| System | WER ↓ | Rare words ↑ | Medical-term errors ↓ |
|---|---:|---:|---:|
| Stock MedGemma 2, audio only | 41.29% | 63.24% | 64 |
| Stock Whisper large-v3 | 33.15% | 67.55% | 56 |
| Whisper large-v3 + stock MedGemma fixer | 26.30% | 70.76% | 45 |
| AfriSpeech-tuned Whisper medium (Professor) | 17.04% | 76.06% | 40 |
| Whisper large-v3 + our trained fixer | 17.19% | 78.36% | 36 |
| **Tuned Whisper medium + our trained fixer** | **13.06%** | **81.23%** | **34** |

Best vs tuned medium alone: 23% fewer word errors, +5.17 pp rare-word recall (speaker-paired 95% CI 4.02 to 6.31).

## Speech: 300 dev clips (175 medical terms), recognizers

| Recognizer | WER | Rare words | Medical errors |
|---|---:|---:|---:|
| Stock Whisper large-v3 | 39.16% | 60.79% | 30 |
| Professor large-v3 AfriSpeech (full weights) | 39.16% | 52.23% | 50 |
| robello large-v3 clinical DoRA | **16.05%** | **75.37%** | **15** |
| Large-v3 + our trained fixer | 20.91% | 73.36% | 22 |

## Medical-word audit (tuned medium vs tuned medium + fixer)

The fixer fixed 17 medical words and broke 11, a net gain of 6 out of 565. The 95% interval for the change includes zero (-1.09 to 3.18 pp). All 34 of the fixer's remaining errors are words it saw in human training data, 32 of them 10 or more times.

## Clinical text adapter (separate MedGemma LoRA, not speech)

| Benchmark | Stock | Tuned |
|---|---:|---:|
| AfriMed-QA v2 MCQ (n=712) | 29.21% | 66.43% |
| WHO IDSR follow-ups F1 (n=25, ours) | 23.88% | 70.27% |
| IyawoBench triage (n=200, independent) | 71.5% | 70.5% |

## Training (overnight, Modal)

The winning fixer trained on 16,000 human AfriSpeech clips plus 2,000 ElevenLabs clips: 2,250 steps in 2h 23m (*chat*). Its training loss was still falling (0.564 to 0.382 over 250-step windows, *chat*). Validation loss was never measured. Per-run times are in the ledger.

## Budget (*chat*, 09:21 ET)

- **Modal:** $57.45 used, $0 billed, $162.42 usable under the $220 workspace cap. Jason's direction: spend it all by the end of the hackathon.
- **ElevenLabs:** 82,118 of 131,000 credits left.

## Caveats

- **Dialog: two segments longer than 29 s were cut at 29 s for every system** (our audio loader), so their tails count as errors for all systems equally. A fix was written but did not finish before the deadline.
- **Dialog cross-validation uses only 17 conversations,** so the CI rests on few clusters. T4's fold-A training set included one cut segment (audio cut, text not).

- **The outbreak set is synthetic speech** (ElevenLabs), and last night's fixer may have heard some of the place names in its own synthetic clips. On real AfriSpeech test speech there are only 12 outbreak words (2 places, 10 diseases), too few to measure.
- **Medical-term errors on real speech barely move** with the fixer on the best recognizer (39 → 35 of 565).
- **We built this eval.** The clips and reference transcripts are AfriSpeech's, but we chose the subset, the normalization, the 269-term medical lexicon and the rare-word metric. Rare-word recall credits a word found anywhere in the clip.
- **The 13.06% result is a post-hoc swap.** The fixer was trained on stock large-v3 drafts and then fed tuned-medium drafts. Dropping 8 test clips whose sentences repeat a training sentence leaves the result at 13.16% vs 17.14% (*chat*).
- **ElevenLabs is unproven.** The 2,000 synthetic clips covered only 31 of the 269 lexicon terms, came from 8 templates and never mention Ebola. The only ablation was a same-size swap (rare recall 67.42% in both arms). The supplement test was never run.
- **robello's training data is unknown to us.** It is a public adapter labeled for AfriSpeech clinical audio; it may have seen some of these speakers. Our fixer has not.
- **Open questions** are listed in the ledger under `open_questions`.

## Final sprint scores (pulled 12:22 pm Dec 5; ledger `sprint.final_test_1000`, `sprint.final_oeval_240`)
| System | Test WER | Test rare recall | Test medical errors /565 | Test negation errors /102 | Outbreak set (synthetic) medical errors /580 | Outbreak WER |
|---|---:|---:|---:|---:|---:|---:|
| robello alone | 16.47% | 79.45% | 39 | 2 | 78 | 16.81% |
| robello + frozen fixer | 12.78% | 81.41% | 35 | 6 | 46 | 10.40% |
| T1 fixer on robello drafts | 12.86% | 81.41% | 37 | 2 | 49 | 13.49% |
| T2 = T1 + synthetic outbreak clips | 13.64% | 81.49% | 36 | 2 | 6 | 7.16% |
| T3 two-draft fixer | 12.38% | 81.57% | 37 | 6 | 46 | 11.90% |
