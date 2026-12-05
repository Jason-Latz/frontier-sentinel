# Devin sprint report (chief of staff, Sat Dec 5)

Written at 11:50 ET, updated at the 12:10 ET code freeze by the chief-of-staff session ([Devin session](https://app.devin.ai/sessions/bab807bb0b424e7996250a1a991b8504)). Nothing was deployed: Claude deploys from Jason's Mac. Nothing in `bench/` or `results/` was touched by this session. All merges are merge commits into `main`.

## Main is green

Gates run by this session on merged `main` at the freeze (`94e1c07`):

| Area | Gate | Result |
|---|---|---|
| server | `cd server && uv run --with pytest python -m pytest -q` | 19 passed |
| dashboard | `cd dashboard && node --test` | 9 passed |
| assistant | `cd assistant && uv run --python 3.12 pytest -q` | 83 passed |
| results page | `uv run --with pytest python -m pytest -q results_page` | 4 passed |
| demo | `pytest demo` and `python demo/check.py --dry-run` | 7 passed; dry run all green |
| exporters | `cd exporters && uv run --with pytest python -m pytest -q` | 90 passed |
| surveillance | `cd surveillance && uv run pytest -q` and `bench.py` | 18 passed; bench reproduced the committed numbers |
| e2e | `npx playwright test` against a local server on merged main | 8 passed |
| app | `./run_ui_test.sh` | Not run here (no Xcode on this VM); the app sessions' simulator runs pass on iPhone 17 Pro, iPhone 16 Pro (Large) and iPhone SE (XXL) per #41 |

## What merged

| PR | Area | What |
|---|---|---|
| [#22](https://github.com/Jason-Latz/frontier-sentinel/pull/22) | server | SSE keepalive, bounded queues, 45 s stream lifetime, Modal Dict persistence, `POST /demo/seed`, load test |
| [#21](https://github.com/Jason-Latz/frontier-sentinel/pull/21) | map | Apple Health light map, live arrival animation, alert banner, transcript diff |
| [#19](https://github.com/Jason-Latz/frontier-sentinel/pull/19) | assistant | `/consult` timing, batched Whisper, fixer skips empty drafts (fixer prompt unchanged) |
| [#18](https://github.com/Jason-Latz/frontier-sentinel/pull/18) | demo | `demo/check.py` live verifier with `--dry-run`, `demo/RUNBOOK.md` |
| [#20](https://github.com/Jason-Latz/frontier-sentinel/pull/20) | results | Results page: medical-word recall chart, paired differences |
| [#23](https://github.com/Jason-Latz/frontier-sentinel/pull/23) | readme | README rewritten for v2 |
| [#26](https://github.com/Jason-Latz/frontier-sentinel/pull/26) | readme | README names the 2,387-word medical-word lexicon |
| [#24](https://github.com/Jason-Latz/frontier-sentinel/pull/24) | factcheck | `docs/factcheck.md` |
| [#25](https://github.com/Jason-Latz/frontier-sentinel/pull/25) | factcheck | Pitch and results page checks added to factcheck |
| [#29](https://github.com/Jason-Latz/frontier-sentinel/pull/29) | factcheck | Sprint delta checks added to factcheck |
| [#27](https://github.com/Jason-Latz/frontier-sentinel/pull/27) | safety | `docs/safety-review.md` |
| [#28](https://github.com/Jason-Latz/frontier-sentinel/pull/28) | exporters | Exporter fixes (optional dates, dedup, FHIR model metadata); transcripts and audio never exported |
| [#30](https://github.com/Jason-Latz/frontier-sentinel/pull/30) | app | Tap to talk, Review card with editable fields, Queued/Sending/Sent, auto upload on reconnect, Apple Health light |
| [#31](https://github.com/Jason-Latz/frontier-sentinel/pull/31) | surveillance | Reproducible detection report: linked rule flags 21 days earlier (paired) |
| [#32](https://github.com/Jason-Latz/frontier-sentinel/pull/32) | e2e | Playwright suite, 8 tests (load, arrival, diff, frame rate, 1440 and 1280 layouts) |
| [#33](https://github.com/Jason-Latz/frontier-sentinel/pull/33) | wave 2 map QA | Same-place cases with different OSM IDs share one marker group |
| [#34](https://github.com/Jason-Latz/frontier-sentinel/pull/34) | wave 2 numbers | README and pitch prose aligned with `results/ledger.json` |
| [#35](https://github.com/Jason-Latz/frontier-sentinel/pull/35) | wave 3 README | Judge-facing top section and screenshot strip (merge conflict with #34 resolved, both kept) |
| [#36](https://github.com/Jason-Latz/frontier-sentinel/pull/36) | wave 2 demo | RUNBOOK aligned with merged code; seed village regression test |
| [#37](https://github.com/Jason-Latz/frontier-sentinel/pull/37) | wave 3 results | Projector-ready recall hero chart |
| [#39](https://github.com/Jason-Latz/frontier-sentinel/pull/39) | wave 3 workflows | `docs/workflows-qa.md` walkthroughs; FHIR no longer duplicates a repeated finding |
| [#40](https://github.com/Jason-Latz/frontier-sentinel/pull/40) | wave 2 app QA | Edited records sync straight to `/records`, so Review-card edits reach the map; event without a date; one recording at a time |
| [#41](https://github.com/Jason-Latz/frontier-sentinel/pull/41) | wave 2 app polish | Dynamic Type, native Settings form, reduced motion, haptics |
| [#42](https://github.com/Jason-Latz/frontier-sentinel/pull/42) | wave 2 map polish | Projector type and spacing, calmer alert animation, selected case survives refresh |

All merges are merge commits; no squash. No PR changed `docs/contracts.md`, the fixer prompt, on-device model code or live URLs.

## What is open

- No open PRs and no unmerged sprint or wave branches at the 12:10 freeze. Report PRs [#38](https://github.com/Jason-Latz/frontier-sentinel/pull/38) and [#43](https://github.com/Jason-Latz/frontier-sentinel/pull/43) are docs only.
- Follow-up fixes requested on merged PRs and not yet delivered: server save failure ([#22](https://github.com/Jason-Latz/frontier-sentinel/pull/22)), map reconnect ([#21](https://github.com/Jason-Latz/frontier-sentinel/pull/21)), all-empty Whisper drafts test ([#19](https://github.com/Jason-Latz/frontier-sentinel/pull/19)), e2e live reset guard ([#32](https://github.com/Jason-Latz/frontier-sentinel/pull/32)).

## What is risky for the 12:45 demo

Demo path (iPhone to `/consult` to map, offline queue, alert):
- **Edited case has no transcript diff ([#40](https://github.com/Jason-Latz/frontier-sentinel/pull/40)).** Edited records now skip `/consult` so the edits survive, which means no `transcript_draft`. Show the Whisper vs Sentinel diff on a case you did not edit.
- **Rebuild the app.** #40 and #41 changed the iPhone app after #30. Install the build from current `main` before the demo.
- **e2e wipes the live map ([#32](https://github.com/Jason-Latz/frontier-sentinel/pull/32)).** `e2e/` targets the live dashboard by default and its teardown calls `POST /reset`. Do not run it after 12:15, or set `E2E_BASE_URL` to a local server or `E2E_SKIP_RESET=1`.
- **Feed reconnects every 45 s ([#21](https://github.com/Jason-Latz/frontier-sentinel/pull/21), [#22](https://github.com/Jason-Latz/frontier-sentinel/pull/22)).** The browser reconnects on its own (`retry: 1000`), but a reconnect can briefly show "Live feed unavailable", and a case that arrives during the gap appears without the arrival animation. Reload the map if it sticks.
- **Modal Dict save failure rejects the record ([#22](https://github.com/Jason-Latz/frontier-sentinel/pull/22)).** A failed save returns 503 and drops the record from memory. The app keeps it queued and retries, so it shows up late rather than never.
- **App gate not run here.** This VM has no Xcode. The app sessions report `./run_ui_test.sh` passing on three simulators (#30, #40, #41). Run it once on the Mac before the demo.
- **Seed and alert.** `demo/check.py --dry-run` is all green. Run `python3 demo/check.py` (live) after Claude deploys and before 12:40.

Claims and safety (from [safety review](safety-review.md) and [factcheck](factcheck.md)):
- **Danger-sign check is weak.** Any answer that mentions "clinic" passes, so "A clinic is not needed. Wait at home." got through. Use a scripted danger-sign case on stage.
- **Partial answers stream before the safety filter** in the on-device app. Not changed this sprint (on-device model code is frozen).
- **Privacy wording.** Do not say "transcripts never leave the device": the synced record carries the transcript and the first recording.
- **Dashboard reads are open.** `/records`, `/state` and `/feed` need no key and show transcripts. Synthetic data only.
- **Pitch deck slide 7 still has placeholder bars.** `pitch/deck/build.py` renders "PLACEHOLDER BARS - AWAITING MODAL RUNS". The script now quotes the ledger ([#34](https://github.com/Jason-Latz/frontier-sentinel/pull/34)) and shows the results page instead of slide 7, so skip slide 7.
