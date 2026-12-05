"""Deterministic synthetic case records for demos and tests. No real patients."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

SYNTH_NS = uuid.UUID("2c9a4b7e-1f3d-4e6a-8b5c-9d0e1f2a3b4c")
BASE = datetime(2026, 12, 5, 6, 0, tzinfo=timezone.utc)

# Village coordinates are approximate and osm ids are synthetic placeholders.
VILLAGES = {
    "Meliandou": ("node/900001", 8.62, -10.06),
    "Guéckédou": ("node/900002", 8.56, -10.13),
    "Kolobengou": ("node/900003", 8.51, -10.02),
    "Koindu": ("node/900004", 8.46, -10.33),
    "Foya": ("node/900005", 8.36, -10.21),
    "Kailahun": ("node/900006", 8.28, -10.57),
}

# (hours_before_base, village, age, sex, household, symptoms, onset, danger, rdt, events, animals, outcome, signals)
SCENARIOS: list[tuple] = [
    (60, "Meliandou", 2, "F", "hh-22", ["fever", "vomiting", "bleeding gums"], 3, ["unable to drink"], "negative",
     [("funeral", 7)], False, "referred", ["out_of_protocol", "household_cluster", "fever_rdt_negative_with_danger_sign"]),
    (52, "Meliandou", 31, "F", "hh-22", ["fever", "headache", "vomiting", "fatigue"], 2, [], "negative",
     [("funeral", 7)], False, "referred", ["out_of_protocol", "household_cluster"]),
    (40, "Meliandou", 46, "M", "hh-07", ["fever", "diarrhea", "muscle pain"], 4, ["lethargic"], "negative",
     [("funeral", 7)], False, "referred", ["out_of_protocol", "fever_rdt_negative_with_danger_sign"]),
    (30, "Meliandou", 64, "F", "hh-07", ["fever", "vomiting", "bleeding gums"], 5, ["unconscious"], "negative",
     [("funeral", 7)], False, "died", ["out_of_protocol", "household_cluster", "death"]),
    (18, "Guéckédou", 27, "M", "hh-41", ["fever", "abdominal pain", "vomiting"], 2, [], "negative",
     [("funeral", 7)], False, "referred", ["out_of_protocol"]),
    (70, "Kolobengou", 38, "M", "hh-13", ["fever", "headache"], 2, [], "negative",
     [], True, "treated_at_home", ["animal_die_off"]),
    (44, "Kolobengou", 9, "F", "hh-15", ["fever", "cough"], 1, [], "negative",
     [], True, "treated_at_home", ["animal_die_off"]),
    (90, "Koindu", 4, "M", "hh-30", ["fever"], 2, [], "positive", [], False, "treated_at_home", []),
    (85, "Koindu", 1.5, "F", "hh-31", ["fever", "vomiting"], 1, [], "positive", [], False, "treated_at_home", []),
    (80, "Foya", 6, "M", "hh-50", ["fever", "headache"], 3, [], "positive", [], False, "treated_at_home", []),
    (75, "Foya", 3, "F", "hh-52", ["fever", "convulsions"], 2, ["convulsions"], "positive", [], False, "referred", []),
    (66, "Kailahun", 25, "F", "hh-60", ["fever"], 2, [], "positive", [], False, "recovered", []),
    (58, "Kailahun", 0.8, "M", "hh-61", ["fever", "cough", "difficulty breathing"], 3, ["chest indrawing"],
     "negative", [], False, "referred", ["fever_rdt_negative_with_danger_sign"]),
    (50, "Guéckédou", 2, "F", "hh-44", ["cough", "difficulty breathing"], 4, [], "not_done", [], False,
     "treated_at_home", []),
    (36, "Koindu", 1, "M", "hh-33", ["diarrhea", "vomiting"], 2, [], "not_done", [], False, "treated_at_home", []),
    (28, "Foya", 3, "F", "hh-55", ["diarrhea"], 3, ["unable to drink"], "not_done", [], False, "referred", []),
    (22, "Kailahun", 7, "M", "hh-63", ["fever", "headache"], 6, [], "positive", [], False, "referred",
     ["treatment_failure"]),
    (14, "Koindu", 5, "F", "hh-35", ["fever", "rash", "cough"], 3, [], "negative", [], False, "treated_at_home", []),
    (10, "Guéckédou", 12, "M", "hh-47", ["fever", "jaundice"], 5, [], "negative", [], False, "referred",
     ["out_of_protocol"]),
    (4, "Foya", 40, "F", None, ["headache", "fatigue"], 2, [], "negative", [], False, "recovered", []),
]


def synthetic_records() -> list[dict[str, Any]]:
    out = []
    for i, (hrs, vname, age, sex, hh, symptoms, onset, danger, rdt, events, animals, outcome, signals) in enumerate(
        SCENARIOS, start=1
    ):
        created = BASE - timedelta(hours=hrs)
        osm, lat, lon = VILLAGES[vname]
        record_id = str(uuid.uuid5(SYNTH_NS, f"record-{i}"))
        patient: dict[str, Any] = {
            "ref": "pseudonym-" + hashlib.sha256(record_id.encode()).hexdigest()[:4],
            "age_years": age,
            "sex": sex,
        }
        if hh:
            patient["household_ref"] = hh
        out.append(
            {
                "record_id": record_id,
                "created_at": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "reporter_id": f"chw-{(i % 5) + 10:03d}",
                "village": {"name": vname, "osm_id": osm, "lat": lat, "lon": lon},
                "patient": patient,
                "symptoms": symptoms,
                "onset_days_ago": onset,
                "danger_signs": danger,
                "rdt_malaria": rdt,
                "events": [
                    {"type": t, "date": (BASE - timedelta(days=d)).date().isoformat(), "village": "Meliandou"}
                    for t, d in events
                ],
                "animal_deaths_nearby": animals,
                "outcome": outcome,
                "signals": signals,
                "transcript": f"[synthetic consultation {i}; transcript is never exported]",
                "transcript_draft": f"[synthetic whisper draft {i}; transcript_draft is never exported]",
                "audio_uri": f"local://synthetic/consult-{i:02d}.wav",
                "model_id": "medgemma-2-e4b-tuned",
            }
        )
    return out
