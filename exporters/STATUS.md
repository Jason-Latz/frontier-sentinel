# Exporters status (workstream 3)

Last updated: Fri Dec 4, late evening ET. Branch `devin/exporters`.

## What works
- `frontier_exporters/record.py`: loads and validates a case record (contract 1). Rejects anything that is
  not a pseudonym in `patient.ref`, any name field in the patient block, unknown signals, bad dates.
  `transcript` and `audio_uri` are never exported (they could contain names).
- `godata.py`: Go.Data case + household contact + exposure events + relationships, using Go.Data API field
  names (`firstName`, `visualId`, `classification`, `dateOfOnset`, `addresses[].geoLocation`,
  `questionnaireAnswers`, `persons[source/target]`) and `LNG_REFERENCE_DATA_CATEGORY_*` reference keys.
  Also lists the ordered API calls (`POST /api/outbreaks/{id}/cases`, `/events`, `/contacts`,
  `/cases/{id}/relationships/contacts|exposures`). Go.Data needs a `firstName`; we put the pseudonym there.
- `dhis2.py`: DHIS2 tracker event for `POST /api/tracker` (event program, no person registry, GPS point,
  one data value per field plus one yes/no data element per surveillance signal). `samples/dhis2/metadata.json`
  is the matching program, stage and data element metadata for `POST /api/metadata`.
- `fhir.py`: FHIR R4 (4.0.1) transaction Bundle: Patient (pseudonym identifier and gender only, tagged
  PSEUDED, conditional create so the same pseudonym is not duplicated), Encounter, one Condition per symptom
  or danger sign (SNOMED codes where known), Observations (age, malaria RDT, exposure events, animal deaths,
  surveillance signals). Every bundle is validated with `fhir.resources` 6.1.0 (the R4 models).
- All ids are deterministic, so exporting the same record twice updates instead of duplicating.
- `samples/`: 20 synthetic records (`records/` and `records.jsonl`) and their payloads in `godata/`,
  `dhis2/`, `fhir/`. Includes a funeral-linked household cluster in Meliandou with one death, an animal
  die-off pair in Kolobengou, and routine malaria, pneumonia and diarrhoea cases.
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
.............................................................            [100%]
61 passed in 0.33s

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
The patient is only ever a pseudonym, never a name, and the transcript never leaves the device. The FHIR
output passes the official HL7 validator with zero errors."
