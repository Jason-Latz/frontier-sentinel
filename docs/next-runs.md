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
- 10:44 R1 scored (robello + fixer 12.78% test WER), outbreak set scored locally (results/sprint/oeval/scores.json), all in ledger key 'sprint' and docs/results.md. 10:47 launched independent AfriSpeech-Dialog benchmark (coordinator fc-01M93E72QSDWBPK32J1SMA49QR): robello, tuned medium and stock large-v3, each alone and + frozen fixer, on all 17 timestamped medical conversations.
- 11:06 Dialog scored. Fixer writes contractions without apostrophes (dont); default scorer counted them as errors (negation errors 96 -> 205). Apostrophe-insensitive rescoring (bench/scripts/score_dialog_apostrophe.py): robello 19.90% -> 20.36% WER (CIs overlap), negation errors 69 -> 72 of 471, rare words +2.97 pp (CI 1.38 to 4.75), medical errors 120 -> 119 of 732. On real conversation the fixer is neutral on WER and helps rare words; it was trained on read speech.
- 11:12 launched T4 conversation retraining (coordinator fc-01M93FN71CEDAW9NGP9DMVDZSC): warm-start on the Dialog train split (11 conversations, 3 epochs), scored on the 6 held-out conversations. 11:14 gated merge (bench/scripts/gated_merge.py, threshold 4.5 chosen on dev): on Dialog it keeps WER at parity with robello (17.34 -> 17.25, Whisper-normalized) while keeping the fixer's rare-word gain (80.74 -> 83.98) and negations (89 -> 90 errors); on AfriSpeech test it lands between robello alone (15.30) and the full fixer (11.53) at 13.33. Results: results/sprint/merge/scores.json.
- 11:20 launched Dialog push queue (coordinator fc-01M93G38M6Z75N9680V6CRP7N6, entrypoint `sprint_dialog_push`): waits for T1, T2, T3 checkpoints and fixes all 215 Dialog segments with each as soon as it exists (T3 with robello + medium drafts); also re-runs robello on Dialog with a generic clinical prompt (written before reading any Dialog error) and the frozen fixer on those drafts. Scores to `sprint/dialog_push_scores.json`. Goal (Jason 11:15): significantly fewer Dialog medical-term errors by noon; baseline robello alone 120/732 default scorer, 102/732 Whisper-normalized.
- 11:22 finding: on Dialog, 2 of 215 segments (dlg11, dlg127) are single speaker turns longer than 29 s, and our audio loader kept only the first 29 s (MAX_AUDIO_SECONDS), so every system, baselines included, transcribed about 25 to 30 of their 184 and 253 words. These two segments hold 38 of robello's 120 medical-term errors (default scorer). 11:24 launched `sprint_dialog_long` (coordinator fc-01M93GAKT79473X1GY07MS79NW): reloads those turns at full length, cuts them into windows under 28 s at the quietest point (model-independent), runs robello, medium, large and every fixer (frozen, T1, T2, T3, T4) on the windows; `bench/scripts/score_dialog_long.py` stitches and rescores all systems the same way. This is a fix to our pipeline that helps every system equally; the fixer's own effect is measured against the stitched baselines, never against the truncated ones.
- 11:25 T4 scored (results/sprint/dialog/scores_t4_heldout_truncated.json, ledger `sprint.dialog_t4_heldout_6_conversations`): on the 6 held-out Dialog conversations, Whisper-normalized medical-term errors robello 40 -> T4 34 of 268 (conversation-paired 95% CI -10 to -2), gated T4 32; WER 16.52 -> 15.22; negation errors 20 -> 20. First Dialog result where medical errors fall with a CI that excludes zero. Caveat: only 6 conversations; T4's training set included dlg127, whose audio was cut at 29 s but whose text was not.
- 11:26 launched Dialog cross-validation (`sprint_dialog_cv`, coordinator fc-01M93GES0WAMWAQPRS18TA9AKC): T4's exact recipe on two more folds (6 and 5 of the 11 training conversations held out each), so all 17 conversations get a fixer that never heard them. Long segments left out of these folds' training.
- 11:28 Jason (in Uber): "figure out what to run, make sure all the GPUs are being used... do whatever is most important." Priority set: Dialog medical-term errors first. Main sprint (T1 to T3 evals on read speech) briefly stopped at 11:28 and relaunched right after the Dialog jobs were queued; all its steps skip finished work. 11:28 launched T5 (`sprint_dialog_t5`, coordinator fc-01M93GJ457BAWW39R2PWHB9NSR): T4's recipe on the same 3 conversation folds but warm-started from T1 (the fixer retrained on robello drafts) instead of last night's fixer. Variant fixed before any fold B/C result; T4 and T5 both reported.
- 12:37 Dialog cross-validation scored (results/sprint/dialog/scores_crossval_all17.json, ledger `sprint.dialog_crossval_all_17_conversations`): all 17 conversations, Whisper-normalized medical-term errors robello 102 -> T4 cross-validated 83 of 732 (CI 10 to 29 fewer), gated 79; WER 17.34 -> 16.35; negation errors 89 -> 83. T5 (warm start from T1) 85, no better. T1 to T3 on Dialog: 96 to 98, no real gain. Clinical prompt made robello worse (102 -> 109). The long-segment rerun produced no output before the deadline.
