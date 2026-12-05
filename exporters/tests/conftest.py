import copy

import pytest

CONTRACT_EXAMPLE = {
    "record_id": "0b8a1e2c-3d4f-4a5b-8c6d-7e8f9a0b1c2d",
    "created_at": "2026-12-05T09:12:00Z",
    "reporter_id": "chw-014",
    "village": {"name": "Meliandou", "osm_id": "node/123", "lat": 8.62, "lon": -10.06},
    "patient": {"ref": "pseudonym-7f3a", "age_years": 2, "sex": "F", "household_ref": "hh-22"},
    "symptoms": ["fever", "vomiting", "bleeding gums"],
    "onset_days_ago": 3,
    "danger_signs": ["unable to drink"],
    "rdt_malaria": "negative",
    "events": [{"type": "funeral", "date": "2026-11-28", "village": "Meliandou"}],
    "animal_deaths_nearby": False,
    "outcome": "referred",
    "signals": ["out_of_protocol", "household_cluster"],
    "transcript": "SECRET-TRANSCRIPT-TEXT",
    "transcript_draft": "SECRET-DRAFT-TEXT",
    "audio_uri": "local://SECRET-AUDIO.wav",
    "model_id": "medgemma-2-e4b-tuned",
}


@pytest.fixture
def raw():
    return copy.deepcopy(CONTRACT_EXAMPLE)


@pytest.fixture
def rec(raw):
    from frontier_exporters import load_record

    return load_record(raw)
