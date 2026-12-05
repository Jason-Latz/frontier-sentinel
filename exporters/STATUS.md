# Exporters status (workstream 3)

Last updated: Sat Dec 5, morning ET. Branch `devin/sprint-exporters`.

## What works
- `frontier_exporters/record.py`: loads and validates a case record (contract 1) plus live service shapes from
  `assistant/` and `server/` (including `transcript_draft`, `model_id`, `signals`, optional `events[].date`
  from follow-ups, optional `reporter_id`, and server fields `live`, `unusual`, `updated_at`). Rejects
  anything that is not a pseudonym in `patient.ref`, any name field in the patient block, bad dates.
  `transcript`, `transcript_draft`, `whisper_transcript`, and `audio_uri` are never exported.
- `godata.py`: Go.Data case + household contact + exposure events + relationships, using Go.Data API field
  names (`firstName`, `visualId`, `classification`, `dateOfOnset`, `addresses[].geoLocation`,
  `questionnaireAnswers`, `persons[source/target]`) and `LNG_REFERENCE_DATA_CATEGORY_*` reference keys.
  Also lists the ordered API calls (`POST /api/outbreaks/{id}/cases`, `/events`, `/contacts`,
  `/cases/{id}/relationships/contacts|exposures`). Go.Data needs a `firstName`; we put the pseudonym there.
  Validates every output payload with `validate_godata()`.
- `dhis2.py`: DHIS2 tracker event for `POST /api/tracker` (event program, no person registry, GPS point,
  one data value per field plus one yes/no data element per surveillance signal). `samples/dhis2/metadata.json`
  is the matching program, stage and data element metadata for `POST /api/metadata`. Validates every output
  payload with `validate_dhis2()` (UIDs, timestamps, GeoJSON coordinates, compulsory elements, value types).
- `fhir.py`: FHIR R4 (4.0.1) transaction Bundle: Patient (pseudonym identifier and gender only, tagged
  PSEUDED, conditional create so the same pseudonym is not duplicated), Encounter (tagged with `model_id`),
  one Condition per symptom or danger sign (SNOMED codes where known), Observations (age, malaria RDT,
  exposure events, animal deaths, surveillance signals). Every bundle is validated with `fhir.resources` 6.1.0
  (the R4 models).
- All ids are deterministic, so exporting the same record twice updates instead of duplicating.
- `samples/`: 20 synthetic records (`records/` and `records.jsonl`) and their payloads in `godata/`,
  `dhis2/`, `fhir/`. Includes a funeral-linked household cluster in Meliandou with one death, an animal
  die-off pair in Kolobengou, and routine malaria, pneumonia and diarrhoea cases.
- `README.md`: documents the demo export workflow from the live dashboard `/records` endpoint and target APIs.
- Nothing is posted to any external server.

## Commands
```
cd exporters
uv sync                                         # Python 3.12
uv run pytest -q                                # unit + golden sample tests
uv run fs-export samples/records/case-01.json   # all three formats to stdout (--format godata|dhis2|fhir)
uv run fs-export --samples                      # regenerate samples/
./validate_hl7.sh                               # optional: official HL7 Java validator, offline
```

## Latest test output
```
$ uv run pytest -q
........................................................................ [ 80%]
.................                                                        [100%]
89 passed in 0.43s

$ ./validate_hl7.sh
bundles: 20  errors: 0  warnings: 88
```
The 88 warnings are expected: our own code systems (signals, observation codes) are not published, and the
validator runs without a terminology server, so it cannot check the UCUM unit.

## Known limits
- Go.Data reference keys for risk, certainty and exposure type are standard-style keys; a real instance may
  use slightly different ones and would need a small mapping.
- DHIS2 org units are placeholder ids per village; pass `org_unit_map` for a real instance.
- Live posting to public DHIS2 and FHIR sandboxes is not done (needs Jason's approval per docs/workstreams.md).

## What Jason can say on stage
"Every conversation leaves a structured case record. The same record goes out, untouched by hand, in the
three formats health systems already use: Go.Data, which WHO outbreak teams use for contact tracing; DHIS2,
the national health information system in over 70 countries; and FHIR, the standard hospitals and EHRs speak.
The exported payloads carry only a pseudonym, never a name or transcript, and the FHIR output passes the
official HL7 validator with zero errors."
