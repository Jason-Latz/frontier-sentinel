# Contracts v2 (HQ owns this file)

## 1. Case record (app and model output; exporters and dashboard input)
```json
{
  "record_id": "uuid", "created_at": "2026-12-05T09:12:00Z", "reporter_id": "chw-014",
  "village": {"name": "Meliandou", "osm_id": "node/123", "lat": 8.62, "lon": -10.06},
  "patient": {"ref": "pseudonym-7f3a", "age_years": 2, "sex": "F", "household_ref": "hh-22"},
  "symptoms": ["fever", "vomiting", "bleeding gums"], "onset_days_ago": 3,
  "danger_signs": ["unable to drink"], "rdt_malaria": "negative",
  "events": [{"type": "funeral", "date": "2026-11-28", "village": "Meliandou"}],
  "animal_deaths_nearby": false, "outcome": "referred",
  "signals": ["out_of_protocol", "household_cluster"],
  "transcript": "...", "audio_uri": "s3-or-local-path", "model_id": "medgemma-2-e4b-tuned"
}
```
Pseudonyms only (`patient.ref`), never names. `signals` subset: `out_of_protocol`,
`fever_rdt_negative_with_danger_sign`, `treatment_failure`, `household_cluster`, `death`, `animal_die_off`.

## 2. Assistant endpoint (Modal)
`POST /consult` multipart: `audio` (wav/m4a) or `text`; returns
`{"transcript": "...", "answer_text": "...", "answer_audio_url": "...", "follow_up_questions": ["Is anyone else sick at home?", "Any funerals in the last 3 weeks?", "Any sick or dead animals nearby?"], "record": <case record>}`.
Follow-ups come from WHO case-investigation checklists, asked only when relevant.

## 4. Dashboard server
`POST /records` takes a case record; dashboard subscribes to a live feed and animates each new record.

## 3. Benchmark result (`results/<model>_<task>.json`)
```json
{"model_id": "medgemma-2-e4b-stock", "task": "afrispeech_dialog_medical", "metric": "wer",
 "value": 0.0, "medical_term_error_rate": 0.0, "n_items": 0, "split": "test",
 "notes": "contamination or split caveats here"}
```
