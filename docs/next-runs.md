# Next runs v2, proposed 2026-12-05 ~10:20 ET (awaiting Jason's approval; nothing launched)

Jason (10:15): v1 finished too late (12:00) and underused money. The story is better speech recognition, above all on clinical words. Avoid every failure from the Codex night (listed below). Numbers live in `results/ledger.json`.

## Constraints (checked)
- **Modal workspace cap: 10 GPUs at once.** Modal emailed "reached your GPU limit" at 02:41 ET overnight (4 evaluate + 4 whisper_drafts + 1 finetune). Raising it needs a paid plan upgrade (Jason's call; never charge his card). The deployed assistant keeps 1 warm L4, so 9 GPUs are usable.
- **The lever is a faster GPU per slot:** H100 instead of A100, about 1.5 to 2x faster. B200 skipped: newer CUDA stack, risk of a broken image under time pressure.
- **Money cannot be the limit:** 9 H100s for 1.5 h is about $55 to 65, of $162 usable. Budget by expected cost, not worst case.

## What the evidence says about clinical words
- The fixer's 34 remaining medical-term errors are on words it saw in training, 32 of them 10+ times. Vocabulary exposure is not the bottleneck on this test set.
- The draft is the bottleneck. A better recognizer under the same fixer cut medical errors 56 → 36 (stock large-v3) and 40 → 34 (tuned medium). robello large-v3 has the fewest medical errors on dev (15/175 vs 22/175 for our current system).
- The fixer breaks 11 correct words. Training on a strong recognizer's drafts teaches it to keep correct words.
- Outbreak words (Ebola, Lassa, mpox, village names) barely appear in AfriSpeech, and the old synthetic set never said Ebola. Broad synthetic vocabulary is for the real-world demo, not mainly for the AfriSpeech score.

## Plan (all parallel, 9 H100 slots)
| When | GPUs | Run |
|---|---|---|
| 10:45 | 4 | robello drafts on the 1,000 test clips |
| 10:45 | 4 | robello drafts on 3,000 clinical-heavy training clips |
| 10:45 | CPU | ElevenLabs: ~1,500 new clips, broad African clinical vocabulary from WHO priority diseases, WHO essential medicines, African place names, varied sentences with negations (82k credits) |
| ~10:58 | 4 | **R1: our frozen fixer on robello test drafts** → robello vs robello + fixer, result ~11:10, no training |
| ~11:00 | 1 each | **T1:** warm-start fixer on robello drafts, 3,000 human clips. **T2:** T1 + the new synthetic clips (supplement). **T3:** two-draft fixer (robello + tuned medium, it sees both), 3,000 human clips |
| ~11:00 | rest | checkpoint curve (steps 750/1500/2250 on dev): is more training worth it |
| ~11:30 | 4 | best of T1 to T3 on dev, then on the 1,000 test clips → ~11:50 |
| if free | 1 to 2 | AfriSpeech-Dialog medical (independent benchmark) on the best system |

Fallback at every point: tuned medium + fixer, 13.06% WER (already measured). R1 likely lands at 11:10 with a better system. T1 to T3 are the upside.

## Codex-night failures this plan avoids
1. Underspent ($56 of a $120 to 140 target) by budgeting worst case → every GPU slot used, H100s.
2. Missed the strongest public baselines → robello head-to-head runs first.
3. ElevenLabs clips replaced human clips, from 8 narrow templates with no Ebola → supplement only, broad vocabulary.
4. Launched without approval → nothing starts until Jason says yes.
5. No validation loss → checkpoint curve.
6. Results lived in chat, the morning handoff was stale → ledger updated as each result lands.
7. Blurred terms ("clinical adapter") and carried the overnight ceiling into the morning → plain language, time is the only constraint.

## Approval (10:25 ET)
Jason: "everything should be go for launch... There's no dollar cap." Approved: the whole v2 plan plus smoke tests, and an outbreak-word mini benchmark (Ebola, rare diseases, village names). The practical ceiling is the Modal workspace ($220 cap, spend limit $0, about $162 of credit left).

## Build notes (10:55 ET)
- Code: `bench/modal_scripts/sentinel_sprint.py`; one detached coordinator; outputs under `sentinel/sprint/` and `sentinel/eval/sprint-*` on the volume. H100 for every GPU job.
- **Outbreak words on AfriSpeech test: n = 12** (2 places, 10 diseases): unusable as evidence. Scorer `bench/scripts/score_outbreak_words.py`, lexicon `results/outbreak_words/lexicon.json` (1,015 places, 101 diseases, written without looking at test transcripts).
- **So the sprint adds a held-out synthetic outbreak test set (`oeval`, 240 ElevenLabs clips):** different voices from training (odd vs even voice list), different sentence templates, different seed, and 1 in 4 place names and diseases (`HELD_OUT_PLACES`, `HELD_OUT_DISEASES`) never spoken in training. Report seen vs never-seen names separately. It is synthetic speech: say so wherever it is quoted.
- Smoke test launched 10:55 (`::smoke`, tiny sizes); full launch right after it passes.
- Full sprint launched 10:14 ET (coordinator fc-01M93CAB1S8RVGH5VCPJRH2V7H, app ap-qPMMLon3gD00SbvZ8MT89L), in parallel with the smoke test.
- 10:17 relaunched after a volume-reload bug the smoke test caught (coordinator fc-01M93CGGV9R96HJ7XPC9T2G5BD); old app stopped. Steps now skip finished work.
- 10:31 smoke test passed end to end (all 3 arms trained 32 to 40 examples and scored). Measured ~0.75 s per training example on H100: T1/T3 (3,000) ~38 min, T2 (~4,000) ~50 min, capped at 50 min.
