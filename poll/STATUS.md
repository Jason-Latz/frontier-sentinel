# poll/ STATUS (Devin, Fri 2026-12-04 ~11:20 pm ET)

Live audience poll for the first beat of the pitch. Attendees scan a QR code, answer 4 multiple-choice
guesses anonymously (4 taps, about 20 seconds), and the projector shows the room's guesses live. A reveal key
marks the true answer and the gap, for example "The room guessed 2x to 5x; it is 49x."

## Done
- FastAPI app (`pollapp/app.py`): `/vote` (phones, dark, big tap targets, auto-advance), `/results` (16:9
  projector, live bar charts over server-sent events, falls back to polling), `/qr` (big QR of the `/vote`
  URL, prints well), `/qr.svg`, `/results.json` (for the pitch deck, CORS open), `/api/reveal`, `/api/reset`.
- One vote per browser: a random 128-bit cookie id (`poll_id`). A second vote from the same browser gets 409.
- No personal data: only the random id and the 4 option indices are stored. No IP, no user agent, no names.
- Questions, options, true answers and sources live in `questions.json` (edit there, no code change).
- State: in memory locally; on Modal, one container plus a `modal.Dict` named `frontier-sentinel-poll`,
  so a container restart keeps the votes (`pollapp/store.py`).
- No external CDNs or fonts at runtime; the QR code is generated on the server (segno).
- Not deployed yet (no Modal token on the Devin VM). Deploy commands below.

## Gate
`cd poll && uv run --group dev pytest -q` (voting, one vote per cookie, invalid votes, aggregation, reveal,
admin key, reset, SSE, QR, modal.Dict persistence, no personal data). Last output:
```
23 passed, 2 warnings in 0.50s
```
Screenshots (synthetic votes): `cd poll && uv run --group dev python tools/screenshots.py`
(first time: `uv run --group dev python -m playwright install chromium`). Output in `screenshots/`:
`vote_iphone.png`, `vote_iphone_q2.png`, `vote_iphone_done.png` (iPhone 15 Pro, 393x852 @3x),
`results_1920x1080.png`, `results_revealed_1920x1080.png`, `results_focus_q1_1920x1080.png`, `qr_1920x1080.png`.

## Deploy from Jason's Mac (HQ)
```
cd frontier-sentinel/poll
POLL_ADMIN_KEY=pick-a-word uv run --group deploy modal deploy modal_app.py
# or with the project venv: POLL_ADMIN_KEY=pick-a-word ../.venv/bin/modal deploy modal_app.py
```
Modal prints the URL, expected `https://jason-latz--frontier-sentinel-poll-web.modal.run`. Then:
- Sign or slide: open `<URL>/qr` (Cmd+P prints it on one page). The QR encodes `<URL>/vote`.
- Projector: `<URL>/results?key=pick-a-word` (the key is only needed for reveal; without POLL_ADMIN_KEY at
  deploy time anyone can reveal or reset).
- Clear test votes before 8 am: `curl -X POST "<URL>/api/reset?key=pick-a-word"`
- Deck data: `curl <URL>/results.json`
- Local run: `cd poll && uv run uvicorn pollapp.app:create_app --factory --port 8090` then
  http://localhost:8090/results (phones on the same wifi can use http://<mac-ip>:8090/vote).
- Cost: one small CPU container, scales to zero after 30 min idle.

## Results page keys
`1`-`4` reveal or hide that question, `A` (or `R`) reveal all, `H` hide all, `F` focus one question full
screen, arrows or space step through questions, `G` or Esc back to the grid. Each card also has a small
Reveal button. `/results?q=1` opens focused on question 1.

## Questions and true answers (all in `questions.json`)
| # | True answer | Source |
|---|---|---|
| 1 | 26x to 60x (49x: cancer $7,853M vs pneumonia $159M, FY2025) | NIH RCDC https://report.nih.gov/funding/categorical-spending, via docs/neglect-data.md |
| 2 | Malaria (17% of deaths after the first month) | UNICEF on UN IGME 2024 data, via docs/neglect-data.md |
| 3 | 9 to 13 weeks (26 Dec 2013 first case to 23 Mar 2014 WHO notification = 87 days, about 12 weeks) | WHO pages cited in docs/problems.md |
| 4 | A community health worker | docs/context.md only: NO primary source yet |

## Open questions for Jason / HQ
- Q4 has no cited source in docs/. A primary source (for example WHO/UNICEF iCCM statement) is needed before
  revealing it on stage; drug shops and traditional healers are often first contact too, so the reveal text
  says "often". Edit `source` and `source_url` in `questions.json`.
- Q3 wording: WHO's headline says the outbreak "smoulders undetected for more than 3 months", but first case
  to WHO notification is 87 days (just under 13 weeks), so the answer bucket is "9 to 13 weeks".
- docs/demo.md planned a "pandemic prep vs cancer" question; this build uses the cancer vs pneumonia question
  as requested. "Room guess" is the most-picked option.

## Next
Deploy, scan the QR from a phone, reset, print the sign.

## Say it on stage
"This morning we asked this room four questions. You guessed NIH spends [room guess] more on cancer than on
pneumonia. It is 49 times."
