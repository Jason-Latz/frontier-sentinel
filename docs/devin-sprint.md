# Devin sprint, Sat Dec 5, 10:30 am to 12:15 pm ET (read docs/status.md first)

Demo at about 12:45. Jason presents a 3-minute screen share: iPhone app plus the live map. Every session: branch
`devin/<name>` off `main`, PR into `main` by **11:45 am**, touch only your folder, keep every existing test green, add
tests for what you build, screenshots or a screen recording in the PR. No em dashes in any copy. Synthetic data only.
Never commit secrets. Use the strongest model and think hard. Ship small, safe, working increments: a polished 80% beats
a broken 100%. Do not change contracts in `docs/contracts.md` without saying so in the PR.

**Look (everything):** minimal, Apple Health light mode. White and system-gray backgrounds, SF Pro / system font, one
accent (Health pink-red `#FF2D55` for alerts, teal `#30B0C7` for normal), rounded cards, generous spacing, no clutter.

Live URLs (read-only for you; Claude on Jason's Mac deploys):
- Assistant `POST /consult`: https://jason-latz--frontier-sentinel-assistant.us-east.modal.run
- Dashboard + map: https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run (results at `/results_page/`)

## 1. app (`app-ios/`)
The iPhone app, demoed live on Jason's iPhone 16 Pro. Build and test in the iOS Simulator.
- One screen, one control: a large **tap to talk** button (tap to start, tap to stop; no hold). Nothing else competes.
- After the conversation (report plus follow-ups), a **Review** card shows the structured record exactly as it will be
  sent (patient, symptoms, danger signs, RDT, events, signals, village). The health worker can edit a field or tap
  **Send**. This is the human-in-the-loop step. Keep the automatic path working too.
- Connectivity must be obvious and automatic: airplane mode on shows **Queued** on the record (on-device MedGemma still
  answers); airplane mode off uploads automatically within seconds and flips it to **Sent**, no tap. Use
  NWPathMonitor; the outbox already exists (`RecordSync.swift`, `UploadQueue.swift`). Keep the sync through `/consult`
  with audio and the fallback to `/records`.
- Instant feel: show the transcript as it arrives, an immediate visual response on tap, no spinners longer than needed.
- Apple Health light look. Remove anything decorative. Do not change the on-device model code paths.
Gate: `./run_ui_test.sh` green with the new flow (update the UI test), screenshots of every state in the PR.

## 2. map (`dashboard/`)
The map is half the demo. Make it beautiful and instant.
- Apple Health light mode: light basemap (local tiles or the existing GeoJSON styled light), soft shadows, clean type.
- A new case appears within a second of the record arriving (existing SSE feed): a point that drops in with a soft
  pulse, the case card slides in. Linked cases draw an animated arc. When the cluster crosses the threshold the cluster
  glows red, a ring expands, and an alert banner slides in at the top with the plain reason.
- Case panel: structured record plus "Whisper heard" vs "Sentinel" transcript diff (`transcript_draft` vs
  `transcript`), corrected words highlighted.
- 60 fps with a few hundred points on a laptop, works offline from local assets, no CDN.
Gate: `node --test` in `dashboard/` plus the server tests; a screen recording of a case arriving and the alert firing.

## 3. server (`server/`)
Make the dashboard server impossible to break during a 3-minute demo.
- Known failure: a redeploy while a browser holds the SSE feed open left the app hanging (`max_containers=1`). Fix it:
  SSE keepalive pings, bounded stream lifetime with client auto-reconnect, and anything else that prevents it.
- Records survive a container restart (persist to a `modal.Dict` or the volume; reload on start).
- `/reset` and a `POST /demo/seed` that loads a scenario one case short of the alert (synthetic, in `server/`).
- Load test: 200 records and 20 SSE clients, p95 latency from POST to SSE event under 300 ms in-process.
Gate: `cd server && uv run --with pytest python -m pytest -q`.

## 4. assistant (`assistant/`)
`/consult` takes about 40 s per report on one L4 (Whisper large-v3 draft, MedGemma 2 fixer, MedGemma 2 extraction).
Cut it without hurting accuracy: profile each stage with mocks, cap generation lengths, run Whisper in fp16 with
batched chunks, consider moving to an A10G or L40S (`ASSISTANT_GPU`), and skip the fixer pass when a chunk's draft is
empty. Keep the fixer prompt byte-identical (it matches training). If your VM has a GPU, measure for real with the
public models; otherwise measure with mocks and say so. Report a stage-by-stage latency table in the PR.
Gate: `cd assistant && uv run --python 3.12 pytest -q`.

## 5. demo-path (`demo/`, new folder)
One command proves the whole demo works against the live URLs: `python demo/check.py`.
- Reset the map, seed one case short of alert, send the bundled field report audio to `/consult`, confirm the record on
  the map within N seconds, send a record plus audio as an offline sync, confirm `transcript_draft` and the alert
  firing. Print a green or red line per step with timings.
- `demo/RUNBOOK.md`: the exact 3-minute click path, what to do if any step fails, and the reset command.
Gate: the script runs (use `--dry-run` against mocks if the live service is cold).

## 6. results (`results_page/`)
Restyle to the Apple Health light look and make it judge-readable in 10 seconds: one headline chart (medical-word
recall, five systems, 95% intervals) above the tables, Sentinel highlighted. Keep every number read from
`results/sentinel/scores.json`; no number typed by hand. Gate: `uv run --with pytest python -m pytest -q results_page`.

## 0. chief of staff (no folder of its own)
Coordinate the six sessions above. Every 15 minutes: read their PRs, run each PR's gate, review the diff for bugs and
for anything that would break the live demo, comment with concrete fixes, and merge PRs into `main` once green and
reviewed (merge, do not squash). Resolve conflicts. At 11:50 write `docs/devin-sprint-report.md`: what merged, what is
open, what is risky, with links.
