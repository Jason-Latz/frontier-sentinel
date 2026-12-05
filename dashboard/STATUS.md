# Workstream 4: live dashboard (`dashboard/` + `server/`)

Updated Sat Dec 5 for the map sprint.

## Status
- The light dashboard uses local geography, replays, and Leaflet assets. No internet connection is needed
  when serving it locally. The live view uses the existing `/feed` SSE contract.
- New cases drop onto the map and open the latest case card without moving keyboard focus. Manually selecting
  a case pauses auto-follow until the inspector is closed. New links draw as arcs; the alert threshold turns
  the cluster red, expands a ring, and slides in the server's plain-language alert reason.
- The card shows structured case data and highlights changed words in `transcript_draft` (Whisper heard)
  and `transcript` (Sentinel). Motion honors the browser's reduced-motion setting.
- Verified against local FastAPI in Chrome. See [the capture](https://app.devin.ai/attachments/f2a082aa-12fb-46e8-9a7b-92e687800ee4/sentinel-live-alert.mp4)
  and [the browser timing sample](verification.json). No server contract change or deployment.

## Run it locally
```bash
# From the repository root, terminal 1
cd server && uv run uvicorn sentinel.app:app --host 127.0.0.1 --port 8000

# From the repository root, terminal 2. Seed resets only the local demo server.
node dashboard/tools/live-demo.mjs seed
# Open http://127.0.0.1:8000 and wait for "Watching linked cases".
node dashboard/tools/live-demo.mjs arrive
```
Other endpoints: `GET /state` (everything), `GET /alert`, `GET /records`, `POST /reset`, `GET /healthz`.
Dashboard on another host: `index.html?server=https://...`.

## Live demo notes
Start in Live mode with the inspector closed so the new case panel can slide in. The demo script includes both
transcripts so the corrected place name and medical term are visible. For the phone path, use a report from
Meliandou carrying a warning signal, such as `out_of_protocol`. A funeral event is a bonus link.

## Deploy to Modal (release owner only)
```bash
cd server
uv run --group deploy modal serve modal_app.py    # temporary URL
uv run --group deploy modal deploy modal_app.py   # stable URL, then set the app's POST target to <url>/records
```
One container holds state in memory (`max_containers=1`). Optional write key: Modal secret
`frontier-sentinel-dashboard` with `SENTINEL_API_KEY`, deploy with `SENTINEL_USE_SECRET=1`; then POSTs need
the `X-API-Key` header. Leave it off for the demo unless the URL is shared publicly.

## Gates
```sh
(cd dashboard && node --test)
(cd server && uv run --with pytest python -m pytest -q)
```

## Screenshot
The synthetic `arrive` case tips the local live feed into an alert:

![dashboard](screenshot.png)

## Plain-English explanation (for the stage)
Every conversation with the assistant leaves a case record: which village, which household (a code, never a
name), what symptoms, and anything the family mentions like a funeral or a market day. The dashboard puts each
record on a map of the real villages of Gueckedou and joins records into a web: two records connect if they
share a household, report the same event, or come from the same or neighbouring villages in the same week.
Most records are routine. A few carry a warning sign, such as "this does not fit any protocol" or "fever, malaria
test negative, and a danger sign". One unusual case means nothing. When five or more unusual cases join up
across at least two households within three weeks, the banner turns red and says where, how many and what links
them. In the test run it fired seven days after the first linked case, while the district would otherwise still
be waiting for paper reports. It only counts linked cases; it never guesses what disease it is.

## How the alert works (exact rules, `server/sentinel/engine.py`)
- Unusual = record has any contract signal: `out_of_protocol`, `fever_rdt_negative_with_danger_sign`,
  `treatment_failure`, `household_cluster`, `death`, `animal_die_off`.
- Window: unusual records in the last 21 days (relative to the newest record).
- Link two unusual records if: same `household_ref`; or same event (type + village, dates within 3 days); or
  within 7 days of each other in the same village or villages within 2 km.
- Connected groups of 3+ = Watching linked cases; 5+ spanning 2+ households = Cluster alert.

## Data
- `dashboard/geo/gueckedou.geojson`: prefecture boundary (OSM relation 3401661) and 927 named places
  (1 city, 6 towns, 60 villages, 860 hamlets) from the Geofabrik Guinea extract, built once by
  `dashboard/tools/build_villages.py`. (c) OpenStreetMap contributors, ODbL.
- The map styles the bundled GeoJSON directly, with no tile service, CDN, or remote fonts.
  Leaflet 1.9.4 and d3 7.9.0 are vendored in `dashboard/vendor/`.
- All case records are synthetic. Background: about 25 records a day for 8 weeks, about 4% carry a random
  warning signal, random funerals and market days. Hidden cluster: 7 unusual cases in 4 households in
  Meliandou and its two nearest villages after one funeral. Symptoms for both come from the same generic pool;
  nothing models transmission or any specific pathogen. Patients are pseudonyms; the API rejects a
  `patient.name` field.
