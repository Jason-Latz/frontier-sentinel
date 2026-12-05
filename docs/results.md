# Results (as of 2026-12-05 09:55 ET)

The source of truth is [`results/ledger.json`](../results/ledger.json). This page is a readable view of it. Check that every number still matches its result file with `python3 results/check_ledger.py`. Numbers marked *chat* exist only in a chat transcript; recompute them before quoting them publicly.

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

- **We built this eval.** The clips and reference transcripts are AfriSpeech's, but we chose the subset, the normalization, the 269-term medical lexicon and the rare-word metric. Rare-word recall credits a word found anywhere in the clip.
- **The 13.06% result is a post-hoc swap.** The fixer was trained on stock large-v3 drafts and then fed tuned-medium drafts. Dropping 8 test clips whose sentences repeat a training sentence leaves the result at 13.16% vs 17.14% (*chat*).
- **ElevenLabs is unproven.** The 2,000 synthetic clips covered only 31 of the 269 lexicon terms, came from 8 templates and never mention Ebola. The only ablation was a same-size swap (rare recall 67.42% in both arms). The supplement test was never run.
- **The robello adapter is untested on our test set.** It beat everything on dev but hasn't run on the 1,000 test clips or been paired with our fixer.
- **Open questions** are listed in the ledger under `open_questions`.
