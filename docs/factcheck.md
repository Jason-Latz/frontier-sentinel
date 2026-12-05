# Fact check (Devin, Sat Dec 5, sprint)

Scope: every number and factual claim in `docs/status.md`, `docs/facts.md`, `docs/results.md`, `README.md`, `results_page/` and `pitch/`, checked against `results/ledger.json`, the result files in `results/` and `surveillance/results/`, or the primary source linked in `docs/facts.md` (each URL fetched today and the quote found in the page or PDF text).

`python3 results/check_ledger.py`: **123 file-backed numbers checked, 15 chat-only, 0 mismatches** (exit 0).

Verdicts: **confirmed** (matches the source after rounding), **wrong** (source says something else), **unsupported** (no file or primary source; chat-only counts here).

## Fix first (what a judge can catch)

1. `README.md` describes the abandoned v1 (tiny distilled IMCI triage model, "planning only, no code yet"). Wrong for the repo being submitted. Rewrite to the v2 one-liner from `CLAUDE.md`.
2. `docs/status.md:50` dev paired recall CI "1.7 to 4.3" is wrong: file says 1.6 to 4.5.
3. Two different 95% intervals for the same headline (+10.8 rare-word recall vs stock Whisper): 9.6 to 12.1 (`test_scores.json`, speaker-paired) in `docs/status.md:28` and 9.6 to 12.0 (`scores.json`, clip-paired, the ledger's) elsewhere. Pick one per page and name the method.
4. "Medical words" means two different lexicons: the 269-term lexicon (565 occurrences, "medical-term errors") and the 2,387-word lexicon (scorer v2, "medical-word recall", 94.3% vs 89.9%). Label which one every time; a judge will ask why 565 errors and 94% recall do not reconcile.
5. Live consult latency is "about 40 s" in `docs/status.md:8` but 45 s in the ledger (chat). Say "about 45 s" or remeasure.
6. `docs/results.md` budget line: $220 cap minus $57.45 used is $162.55, not $162.42. Chat-only either way.
7. `docs/status.md:150` "Benchmark numbers are not in yet" and the "Hold to talk" / "182 Python tests" rows are stale.

## docs/status.md

| Line | Claim | Source | Verdict | Fix |
|---|---|---|---|---|
| 8 | Live consult about 40 s on one L4 | ledger `integration_timings.live_consult_seconds_through_fixer` = 45 (chat) | wrong / unsupported | "about 45 s", chat-only; remeasure before quoting |
| 8 | Whisper "Miliandao", Sentinel "Meliandou" | no saved record | unsupported | save the example record under `results/` |
| 9 | Synced 38 s later | ledger `offline_record_sync_seconds_simulator_to_dashboard` = 38 (chat) | unsupported (chat) | ok internally; chat-only |
| 13 | Offline record 12 s, synced 37 s | none | unsupported | add to ledger or drop |
| 12 | vs stock Whisper: medical-word +4.4 (+3.2 to +5.5), rare +10.8, WER -16.0 | `scores.json#paired.23`, `.21`, `.20` (4.36 [3.18, 5.49]; 10.81; -15.96) | confirmed | name the 2,387-word lexicon |
| 12 | vs tuned Whisper: medical +2.6 (1.1 to 4.0), rare +2.3 (0.7 to 3.9), WER +0.2 (-3.7 to +4.3) | `scores.json#paired.27/.25/.24` | confirmed | none |
| 18 | 2,250 steps, 16,000 human + 2,000 ElevenLabs | ledger `training_runs.fixer (winner)` (chat); `run_meta/status.json` train 16000, synthetic 2000 | confirmed (counts), unsupported (steps, chat) | none |
| 22-26 | Five-row table: WER 33.15/41.29/26.30/17.04/17.19; rare 67.55/63.24/70.76/76.06/78.36; errors 56/64/45/40/36 of 565 | `test_scores.json#models.*`, `scores.json#*.rare_recall` | confirmed | none |
| 28 | Rare-word +10.8 (95% +9.6 to +12.1) | `test_scores.json#models.fixer.paired_rare_recall_gain_95ci` [0.0955, 0.1208] | confirmed | note scorer v2 CI is 9.58 to 11.95; pick one |
| 28 | Negation errors 9/102 vs 8/102 | `test_scores.json#models.fixer/whisper.negation_errors` | confirmed | none |
| 32 | $56.03 metered, $0 billed at 9:10 am | none (ledger has $57.45 at 9:21, chat) | unsupported | use ledger figure, mark chat |
| 36 | Clinical adapter 380 steps, 2,878 / 15 / 154 train | ledger `clinical_text_adapter.what` (380); `docs/status.md:111` splits | unsupported (no result file) | none |
| 37 | Simulator: 4.7 GB stock mobile bundle transcribed the field report | none | unsupported | screenshot or log under `results/` |
| 41 | fixer_hard dev: 70.7% rare, 22.6% WER, 13/175, one negation error | `selection.json#development.fixer_hard` (0.7074, 0.2263, 13, 1) | confirmed | none |
| 41 | AUROC 0.711 over 4,024 words, 122 omitted | `selection.json#development.fixer_hard.confidence` | confirmed | none |
| 41 | Random 2,400: 68.6% rare, 26.6% WER, 19/175, two negation errors | `selection.json#development.fixer_random_2400` | confirmed | none |
| 41 | Hard minus random +2.2 (95% 0.6 to 3.8) | point: 70.74 - 68.56 = 2.18 confirmed; CI in no file | partly unsupported | save the CI or drop it |
| 42-44 | Verify timings 25.36/3.05 s, 22.75/3.14 s | none (`selection.json` has 22.84/3.25 for the winner) | unsupported | none |
| 45 | Ablation arms both 67.4% rare; WER 24.9 / 27.2; stock combo 35.2 | `selection.json#development.fixer_ablation_*`, `whisper_dev/scores.json` | confirmed | none |
| 45 | Human-only gain 3.7 (1.6 to 6.1); swap 0.0 (-1.4 to +1.5) | points confirmed (67.42 - 63.76; 67.42 - 67.42); CIs in no file | partly unsupported | save CIs |
| 46 | Human-only / mixed missed 24/175, 20/175 | `selection.json` | confirmed | none |
| 49 | synth0 27.91 s load, 2.50 s decode, A100 | none | unsupported | none |
| 50 | Dev: 63.8% / 35.2% vs 60.8% / 39.2% | `whisper_dev/scores.json` | confirmed | none |
| 50 | Paired gain 3.0 (95% 1.7 to 4.3) | `whisper_dev/scores.json#models.stock-whisper-plus-medgemma.paired_rare_recall_gain_95ci` = [0.0159, 0.0446] | **wrong** | "3.0 points (95% 1.6 to 4.5)" |
| 50 | 27/175 (15.4%) vs 30/175 (17.1%); 593 vs 689 insertions; 3 negation errors each | `whisper_dev/scores.json` | confirmed | none |
| 52 | 16,000 train, 2,000 synthetic, 300 dev, 1,000 test, 61 shared speakers | `run_meta/status.json` | confirmed | none |
| 52 | 9,703 clinical train clips | not found in `results/` | unsupported | none |
| 58 | $41.11 at 5:04 am, ~$105 bound | none | unsupported | none |
| 67 | AfriMed-QA 208/712 (29.2%) vs 473/712 (66.4%) | `results/clinical/*afrimedqa*` | confirmed | none |
| 68-69 | IyawoBench 143/200 vs 141/200; critical undertriage 0/100 | `results/clinical/*iyawobench*` (`critical_undertriage_count` 0, `refer_now_total` 100) | confirmed | none |
| 70 | Follow-up micro F1 23.9% vs 70.3% | `results/clinical/*who_idsr*` | confirmed | none |
| 72 | 209 unparsed stock, 0 tuned; recall 13.8 to 67.2; precision 88.9 to 73.6; exact 28% to 24% | same files `extra_metrics` | confirmed | none |
| 83 | 182 Python tests | sum of the row counts is 182; collecting needs each dir's env | not re-verified | refresh from gates or drop the count |
| 86 | iPhone "Hold to talk" | `docs/devin-sprint.md` says tap to talk | stale | update after the app PR merges |
| 88 | 927 real Gueckedou places | `dashboard/geo/gueckedou.geojson`: 927 Point features | confirmed | none |
| 103 | iPhone 16 Pro: 17.6 tok/s, 1.19 s first token, 4.4 s, 3.0 s, load 2.6 to 4 s | none in `results/` or ledger | unsupported | add to ledger with source log |
| 107-108 | Detection: median 55 vs 28 days; 21 days earlier (IQR 9 to 38); earlier in 84%; before 30 cases 92% vs 20% | `surveillance/results/detection.json` (`matched["0.1"]`, `paired_days_earlier`) | confirmed | numbers are not in the ledger; add them |
| 108 | 40% CHW coverage: 14.5 days | `surveillance/results/sensitivity.json#scenarios.chw_coverage_40pct` | confirmed | sensitivity run uses 300 worlds, not 900; say so |
| 135 | Scan statistic 47 days | `detection.json#detectors.C_records_scan.matched["0.1"].median_days` | confirmed | none |
| 110 | Smoke WER 36% vs 12% (1 clip) | `results/smoke/*afrispeech_dialog*` | confirmed | n=1, never quote |
| 111-112 | AfriMed-QA 2,878 / 712; IyawoBench 200; follow-ups 15 / 25 | clinical JSON `n_items` (712, 200, 25) | confirmed (test n); train n unsupported | none |
| 150 | "Benchmark numbers are not in yet" | results are in | **wrong** (stale) | delete |
| 151 | GSMA 10% (2025 ed.) / 9% (2026 ed.) | GSMA PDFs | confirmed | none |
| 154 | Lexicon 1,015 places, 101 diseases; 2 place and 10 disease occurrences | `results/outbreak_words/lexicon.json`, `scores.json` | confirmed | none |

## docs/results.md

| Line | Claim | Source | Verdict | Fix |
|---|---|---|---|---|
| 5 | 1,000 clips, 565 medical terms, 90 accents | `test_scores.json`; `transcripts/meta.json` (90 distinct accents) | confirmed | none |
| 5 | 183 speakers | ledger `test_set_1000.what` text only; `run_meta/status.json` says `test_speakers` 304 (full test pool) | unsupported | save speaker count for the 1,000 clips |
| 9-13 | Five rows | `test_scores.json`, `scores.json` | confirmed | none |
| 14 | Tuned medium + fixer 13.06% / 81.23% / 34 | `tuned_frontend_comparison.json#models.tuned_pair` | confirmed | always say post-hoc swap |
| 16 | 23% fewer word errors | (17.04 - 13.06) / 17.04 = 23.4% | confirmed (arithmetic) | ledger marks it chat; can cite the two file values |
| 16 | +5.17 pp (4.02 to 6.31) | `tuned_frontend_comparison.json#paired.tuned_whisper` | confirmed | none |
| 22-25 | Dev recognizers (39.16/60.79/30; 39.16/52.23/50; 16.05/75.37/15; 20.91/73.36/22) | `whisper_dev/scores.json`, `selection.json` | confirmed | identical 39.16% WER for stock and Professor is real (both 1,530 errors over 3,907 words, different mix) |
| 29 | Fixed 17, broke 11, net 6 of 565; CI -1.09 to 3.18; 34 errors seen in training, 32 at 10+ | `medical_error_audit.json` | confirmed | none |
| 35-37 | Clinical 29.21/66.43, 23.88/70.27, 71.5/70.5 | `results/clinical/*` | confirmed | none |
| 41 | 2,250 steps in 2h 23m | ledger (chat) | unsupported | none |
| 41 | Loss 0.564 to 0.382 over 250-step windows | recomputed from `scores.json#learning_curves.fixer` (0.564, 0.441, 0.409, 0.382) | confirmed | ledger can drop `chat` and cite the file |
| 45 | Modal $57.45 used, $162.42 usable | chat; 220 - 57.45 = 162.55 | **wrong** arithmetic / unsupported | recheck the Modal dashboard |
| 46 | ElevenLabs 82,118 of 131,000 left | ledger budget (chat); 131,000 - 48,882 = 82,118 | unsupported (chat), arithmetic ok | none |
| 50 | 269-term lexicon | `medical_error_audit.json#lexicon_size` | confirmed | none |
| 51 | Dedup 13.16% vs 17.14% | ledger (chat) | unsupported | save to a file before quoting |
| 52 | 31 of 269 terms, no Ebola | `medical_error_audit.json` | confirmed | none |
| 52 | 8 templates; ablation 67.42% both arms | ledger (chat); `selection.json` rare_recall 0.67424 both | templates unsupported; 67.42 confirmed | cite `selection.json` |

## docs/facts.md (primary sources, fetched today)

| Claim | Source | Verdict | Fix |
|---|---|---|---|
| AfriSpeech-200: 200 h, 67,577 clips, 2,463 speakers, 120 accents, 13 countries | ACL Anthology TACL 2023 abstract | confirmed | none |
| CC BY-NC-SA 4.0 | TACL PDF p.2 footnote | confirmed | none |
| Afonja: clinical entity errors higher; 25 to 34% relative M-WER gain | Interspeech 2024 abstract | confirmed | none |
| General-domain fine-tuning worsens clinical WER | Afonja PDF p.4 | confirmed | none |
| MultiBench Table 4 / 5: Sahara 19.46/24.24, V2 15.25/12.4, GPT-4o 24.79/67.43, Gemini 23.58/74.12, Whisper large-v3 27.19/73.1; prose 15.26% | IJCNLP 2025 PDF p.8, p.5; "Intron Health" affiliation p.1 | confirmed | none |
| Sahara: 18,000+ speakers, 300+ accents, 30+ countries | intron.io/sahara | confirmed | none |
| 3.5 million clips, 18k+ contributors, 29 countries | LinkedIn post | unsupported (login wall, not fetched) | cite as "per founder's post" only |
| MedGemma 2 released Dec 3, 2026 | Google blog, dated "Dec 03, 2026" | confirmed | none |
| E4B takes audio; A4B text and vision only | Google model card | confirmed | none |
| Ebola: onset 26 Dec 2013, identified 21 Mar 2014; alert 24 Jan; ministry 13 Mar; WHO announced 23 Mar | WHO retrospective | confirmed | none |
| 7-1-7: 22 of 41 (54%) within 7 days, median 6, range 0 to 157; five countries | Bochner et al., PMC abstract | confirmed | none |
| GSMA 2026: SSA coverage gap 9%, usage gap 66% | GSMA 2026 PDF | confirmed, but quote is on PDF page 17 | change link to `#page=17` |
| GSMA 2025: coverage gap 10% | GSMA 2025 Overview PDF p.16 | confirmed | none |

## README.md

| Claim | Verdict | Fix |
|---|---|---|
| "a tiny model distilled from MedGemma 2 that triages childhood illness by the WHO IMCI protocol on a cheap phone" | **wrong** (v1 plan, superseded by v2 in `docs/plan.md`) | "Voice-first medical assistant for aid workers in sub-Saharan Africa on MedGemma 2: a trained MedGemma 2 fixer corrects Whisper on African-accented clinical speech, every conversation becomes a structured case record (Go.Data, DHIS2, FHIR), and linked records raise early cluster alerts." |
| "Status: planning only, no code yet" | **wrong** | point to `docs/status.md` and `docs/results.md` |
| Built at Health Frontier NYC, Dec 4-5 2026 | confirmed (`CLAUDE.md`) | none |
