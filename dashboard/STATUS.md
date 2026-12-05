# Workstream 4: live dashboard (`dashboard/` + `server/`)

Updated Fri Dec 4, 10:15 pm ET.

## Status
- Done: FastAPI server (`POST /records` with contract 1 records, live feed over server-sent events at `/feed`),
  single-page dark dashboard (map of 927 real OpenStreetMap places in Gueckedou prefecture, growing linked-records
  graph, cluster alert banner, latest-record card, records-per-day bars), replay script, tests, Modal entry point.
- Gate passes: alert fires on the injected cluster, stays quiet on 30 null replays (output below).
- Live latency: POST to on-screen is well under 1 s locally (card shows "on screen X s after POST").
- Not deployed to Modal (as asked). Next: `modal deploy` once Modal auth exists, point the iPhone app at it.
- Blockers: none.

## Run it locally
```bash
cd server
uv sync                                                 # Python 3.12, FastAPI, uvicorn
uv run uvicorn sentinel.app:app --host 0.0.0.0 --port 8000
# open http://localhost:8000
uv run python -m sentinel.replay --duration 60          # 8 weeks of records in 60 s; alert fires
uv run python -m sentinel.replay --null                 # background only; stays quiet
uv run python -m sentinel.replay --cluster-size 4       # demo mode: stops one case short ("WATCHING")
curl -X POST localhost:8000/records -H 'content-type: application/json' -d '{"village":{"name":"Meliandou"},"signals":["out_of_protocol"],"symptoms":["fever"],"patient":{"ref":"pseudonym-demo","household_ref":"hh-demo"},"model_id":"medgemma-2-e4b-tuned"}'
uv run pytest -q
```
Other endpoints: `GET /state` (everything), `GET /alert`, `GET /records`, `POST /reset`, `GET /healthz`.
Dashboard on another host: `index.html?server=https://...`.

## Live demo recipe (the 1:20 beat)
1. Start the server, open the dashboard full screen.
2. Before going on stage: `uv run python -m sentinel.replay --duration 60 --cluster-size 4`. Banner ends on
   amber "WATCHING: 4 linked unusual cases ... funeral in Meliandou".
3. On stage Jason speaks a report from Meliandou into the phone. The app POSTs the record; it pops onto the map
   (big cyan pulse, "LIVE: Meliandou") and into the graph, and because it is the fifth linked unusual case the
   banner flips to red "CLUSTER ALERT".
4. For the alert to fire, the phone record must name the village Meliandou (accents optional; matched to the
   OSM place) and carry at least one warning signal (for example `out_of_protocol`). A funeral event is a bonus link.
5. Backup if the phone fails: run the `curl` above.

## Deploy to Modal (not done yet)
```bash
cd server
uv run --group deploy modal serve modal_app.py    # temporary URL
uv run --group deploy modal deploy modal_app.py   # stable URL, then set the app's POST target to <url>/records
```
One container holds state in memory (`max_containers=1`). Optional write key: Modal secret
`frontier-sentinel-dashboard` with `SENTINEL_API_KEY`, deploy with `SENTINEL_USE_SECRET=1`; then POSTs need
the `X-API-Key` header. Leave it off for the demo unless the URL is shared publicly.

## Gate: `cd server && uv run pytest -v -p no:warnings`
```
tests/test_alert.py::test_alert_fires_on_injected_cluster PASSED         [ 14%]
tests/test_alert.py::test_alert_fires_across_seeds PASSED                [ 28%]
tests/test_alert.py::test_null_replay_stays_quiet PASSED                 [ 42%]
tests/test_alert.py::test_one_short_cluster_waits_for_live_record PASSED [ 57%]
tests/test_api.py::test_post_contract_record_and_state PASSED            [ 71%]
tests/test_api.py::test_minimal_record_gets_defaults_and_names_rejected PASSED [ 85%]
tests/test_api.py::test_feed_publishes_new_records PASSED                [100%]
============================== 7 passed in 11.37s ==============================
```
Replay over HTTP (seed 7): `quiet -> watch` at record 1172, `watch -> alert` at record 1270 of 1425, 7 days
after the first linked case and before the cluster finished. Null replay: 1418 records, final level quiet.

## Screenshot
Replay with `--cluster-size 4`, then one live record from Meliandou tips it into an alert:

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
- Connected groups of 3+ = WATCHING (amber); 5+ spanning 2+ households = CLUSTER ALERT (red).

## Data
- `dashboard/geo/gueckedou.geojson`: prefecture boundary (OSM relation 3401661) and 927 named places
  (1 city, 6 towns, 60 villages, 860 hamlets) from the Geofabrik Guinea extract, built once by
  `dashboard/tools/build_villages.py`. (c) OpenStreetMap contributors, ODbL.
- Basemap tiles: Esri World Dark Gray (needs internet; map still shows boundary and villages without it).
  Leaflet 1.9.4 and d3 7.9.0 are vendored in `dashboard/vendor/`.
- All case records are synthetic. Background: about 25 records a day for 8 weeks, about 4% carry a random
  warning signal, random funerals and market days. Hidden cluster: 7 unusual cases in 4 households in
  Meliandou and its two nearest villages after one funeral. Symptoms for both come from the same generic pool;
  nothing models transmission or any specific pathogen. Patients are pseudonyms; the API rejects a
  `patient.name` field.
