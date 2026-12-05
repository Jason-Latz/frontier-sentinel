"""Golden tests: the committed samples match what the exporters produce today."""

import json
from pathlib import Path

import pytest

from frontier_exporters.cli import SAMPLES_DIR, export_all, write_samples
from frontier_exporters.dhis2 import validate_dhis2
from frontier_exporters.fhir import validate_bundle
from frontier_exporters.godata import validate_godata
from frontier_exporters.record import load_record
from frontier_exporters.synth import synthetic_records

RECORDS = sorted((SAMPLES_DIR / "records").glob("case-*.json"))
EXPORTERS_DIR = Path(__file__).resolve().parent.parent


def test_twenty_synthetic_records():
    assert len(RECORDS) == 20
    refs = [json.loads(p.read_text())["patient"]["ref"] for p in RECORDS]
    assert len(set(refs)) == 20


@pytest.mark.parametrize("path", RECORDS, ids=lambda p: p.stem)
def test_sample_payloads_are_current_and_valid(path):
    raw = json.loads(path.read_text())
    load_record(raw)
    for name, payload in export_all(raw).items():
        committed = json.loads((SAMPLES_DIR / name / path.name).read_text())
        assert committed == payload, f"{name}/{path.name} is stale; run `uv run fs-export --samples`"
        text = json.dumps(committed)
        assert "transcript" not in text and "transcript_draft" not in text and "audio_uri" not in text
    validate_godata(json.loads((SAMPLES_DIR / "godata" / path.name).read_text()))
    validate_dhis2(json.loads((SAMPLES_DIR / "dhis2" / path.name).read_text()))
    validate_bundle(json.loads((SAMPLES_DIR / "fhir" / path.name).read_text()))


def test_generator_matches_committed(tmp_path):
    write_samples(tmp_path)
    assert [json.loads(p.read_text()) for p in sorted((tmp_path / "records").glob("*.json"))] == synthetic_records()
    for p in tmp_path.rglob("*.json"):
        assert p.read_text() == (SAMPLES_DIR / p.relative_to(tmp_path)).read_text(), p


def test_no_em_dashes_in_prose():
    for p in [*EXPORTERS_DIR.glob("*.md"), *EXPORTERS_DIR.rglob("*.py")]:
        if ".venv" in p.parts:
            continue
        assert "\u2014" not in p.read_text(), p


def test_no_name_fields_anywhere_in_samples():
    for p in RECORDS:
        patient = json.loads(p.read_text())["patient"]
        assert set(patient) <= {"ref", "age_years", "sex", "household_ref"}, p
        fhir = json.loads((SAMPLES_DIR / "fhir" / p.name).read_text())
        (pat,) = [e["resource"] for e in fhir["entry"] if e["resource"]["resourceType"] == "Patient"]
        assert set(pat) == {"resourceType", "id", "meta", "text", "identifier", "gender"}, p
        case = json.loads((SAMPLES_DIR / "godata" / p.name).read_text())["case"]
        assert case["firstName"] == patient["ref"] and "lastName" not in case, p
