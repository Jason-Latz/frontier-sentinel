# Frontier Sentinel Exporters

Converts Frontier Sentinel case records (contract 1 in `docs/contracts.md`) into the three downstream public-health formats:

1. **Go.Data** (WHO outbreak investigation and contact tracing): case, pseudonymous household contact, exposure events, relationships, and ordered API request list.
2. **DHIS2 Tracker** (national health information system, event program without registration): `POST /api/tracker` event payload plus `samples/dhis2/metadata.json` for `POST /api/metadata`.
3. **FHIR R4 (4.0.1)** (clinical and EHR interoperability): transaction `Bundle` with `Patient` (tagged `PSEUDED`, conditional create), `Encounter` (tagged with `model_id`), `Condition` resources (SNOMED CT where known), and `Observation` resources (age, malaria RDT, exposure events, animal deaths, surveillance signals).

## Privacy and Contract Guarantees

- **Pseudonym only**: `patient.ref` must match `pseudonym-<id>`. Any name-like key in `patient` is rejected.
- **No transcripts or audio references exported**: `transcript`, `transcript_draft`, `whisper_transcript`, and `audio_uri` are stripped on load and never written to Go.Data, DHIS2, or FHIR payloads.
- **Live record compatibility**: accepts the full live service shape from `assistant/` (`POST /consult` and offline sync) and `server/` (`GET /records` and `GET /state`), including `transcript_draft`, `model_id`, `signals`, optional `events[].date` from follow-ups, optional `reporter_id`, and server fields (`live`, `unusual`, `updated_at`).
- **Deterministic IDs**: re-exporting the same `record_id` produces identical downstream IDs. This is not a guarantee that a destination will upsert: the FHIR bundle conditionally creates the Patient but uses ordinary POSTs for the other resources.
- **Built-in output validation**: `to_fhir()` validates every bundle with `fhir.resources` 6.1.0 (FHIR R4 4.0.1); `to_dhis2()` validates UIDs, timestamps, GeoJSON coordinates, compulsory data elements, and DHIS2 value types; `to_godata()` validates required fields, reference data keys, relationship references, and privacy rules.

## Demo Export Workflow (Live Dashboard to Go.Data, DHIS2, FHIR)

Live case records on the deployed dashboard are served as JSON from:

- Live records endpoint: `https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run/records`
- Live full state endpoint: `https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run/state`

To export the case you reviewed, open **Record details** on the live map, copy its **Record ID** and use it below. Do not choose the last item in `/records`: clinic sync can deliver an older report after a newer one, and the last item may not be your case. The exporter reads the selected record from stdin with `-`.

```bash
cd exporters

# Bash: replace the placeholder with the Record ID from the map.
set -o pipefail
record_id='<record ID>'
curl -fsS https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run/records \
  | jq -e --arg id "$record_id" '.[] | select(.record_id == $id)' \
  | uv run fs-export - --format all
# Replace all with godata, dhis2, or fhir for a single destination.
```

Nothing is posted automatically to external servers during the demo. When connected to a real instance, the generated payloads target:

| Format | Target Endpoint | Notes |
|---|---|---|
| Go.Data | `POST /api/outbreaks/{outbreakId}/cases` (plus `/events`, `/contacts`, `/cases/{id}/relationships/{contacts\|exposures}`) | Ordered calls are included in `requests[]` |
| DHIS2 Tracker | `POST /api/tracker?importStrategy=CREATE_AND_UPDATE` | Import `samples/dhis2/metadata.json` once via `POST /api/metadata` |
| FHIR R4 | `POST /` (FHIR base URL) | Transaction `Bundle` with `Patient` `ifNoneExist` conditional create |

For a real DHIS2 instance, replace placeholder organisation units with that district's configured UIDs via the Python `to_dhis2(record, org_unit_map=...)` API. Before resending any payload, verify the destination's update behavior.

## Local Commands and Verification

```bash
cd exporters
uv sync                                         # Python 3.12 environment
uv run pytest -q                                # unit, validator, live-fixture, and golden sample tests
uv run fs-export samples/records/case-01.json   # export one sample record (--format godata|dhis2|fhir|all)
uv run fs-export --samples                      # regenerate samples/ from synthetic scenarios
./validate_hl7.sh                               # official HL7 Java FHIR R4 validator (offline, -tx n/a)
```
