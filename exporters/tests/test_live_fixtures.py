"""Tests using the exact case record shapes produced by the live assistant/ and server/ services.

Fixtures mirror assistant/tests (test_api.py, test_record_accuracy.py, test_followup.py) and
server/tests (test_api.py, test_alert.py, sentinel/engine.py, sentinel/replay.py).
"""

from __future__ import annotations

import io
import json

import pytest

from frontier_exporters.cli import export_all, main as cli_main
from frontier_exporters.dhis2 import DE_UID, validate_dhis2
from frontier_exporters.fhir import MODEL_SYSTEM, validate_bundle
from frontier_exporters.godata import validate_godata
from frontier_exporters.record import load_record

# Exact record shapes produced by the live /consult endpoint, offline sync pass, follow-ups,
# and dashboard server (/records, /state, replay).
LIVE_FIXTURES: dict[str, dict] = {
    "assistant_consult_with_fixer": {
        "record_id": "11111111-2222-4333-8444-555555555501",
        "created_at": "2026-12-05T10:15:00Z",
        "reporter_id": "chw-014",
        "village": {"name": "Meliandou"},
        "patient": {"ref": "pseudonym-7f3a", "age_years": 2, "sex": "F", "household_ref": "hh-22a1"},
        "symptoms": ["fever", "vomiting", "bleeding gums"],
        "onset_days_ago": 3,
        "danger_signs": ["unable to drink"],
        "rdt_malaria": "negative",
        "events": [],
        "animal_deaths_nearby": None,
        "outcome": "referred",
        "signals": ["out_of_protocol", "fever_rdt_negative_with_danger_sign"],
        "transcript": "Two year old girl, fever for three days, vomiting, bleeding gums. Malaria rapid test is negative. She cannot drink.",
        "transcript_draft": "Two year old girl, fever for three days, vomiting, bleeding gums. My area rapid test is negative. She cannot think.",
        "audio_uri": "/vol/sentinel/audio/11111111.m4a",
        "model_id": "medgemma-2-e4b-tuned",
    },
    "assistant_offline_sync_rebuilt": {
        "record_id": "11111111-2222-4333-8444-555555555502",
        "created_at": "2026-12-05T09:12:00Z",
        "reporter_id": "chw-014",
        "village": {"name": "Meliandou", "osm_id": "node/123", "lat": 8.62, "lon": -10.06},
        "patient": {"ref": "pseudonym-a1b2", "household_ref": "hh-a1b2", "age_years": 2, "sex": "F"},
        "symptoms": ["fever", "vomiting", "bleeding gums"],
        "onset_days_ago": 3,
        "danger_signs": ["unable to drink"],
        "rdt_malaria": "negative",
        "events": [
            {"type": "travel", "date": "2026-12-04", "village": "Gueckedou"},
            {"type": "funeral", "date": "2026-12-01", "village": "Meliandou"},
        ],
        "animal_deaths_nearby": True,
        "outcome": "referred",
        "signals": ["out_of_protocol", "fever_rdt_negative_with_danger_sign", "household_cluster", "animal_die_off"],
        "transcript": "Two year old girl in Meliandou, fever for three days, vomiting, bleeding gums.",
        "transcript_draft": "Two year old girl in Miliandao, fever for three days, vomiting, bleeding gums.",
        "audio_uri": None,
        "model_id": "medgemma-2-e4b-tuned",
    },
    "assistant_followup_undated_funeral": {
        "record_id": "11111111-2222-4333-8444-555555555503",
        "created_at": "2026-12-05T09:20:00Z",
        "updated_at": "2026-12-05T09:22:14Z",
        "reporter_id": "chw-014",
        "village": {"name": "Meliandou"},
        "patient": {"ref": "pseudonym-c3d4", "age_years": 2, "sex": "F", "household_ref": "hh-9c10"},
        "symptoms": ["fever", "vomiting", "bleeding gums"],
        "onset_days_ago": 3,
        "danger_signs": ["unable to drink"],
        "rdt_malaria": "negative",
        "events": [{"type": "funeral", "village": "Meliandou"}],
        "animal_deaths_nearby": False,
        "outcome": "referred",
        "signals": ["out_of_protocol", "fever_rdt_negative_with_danger_sign", "household_cluster"],
        "transcript": "Initial report.\nQ: Is anyone else sick at home? A: Yes, her brother.\nQ: Any funerals in the last 3 weeks? A: Yes, last week.",
        "audio_uri": None,
        "model_id": "medgemma-2-e4b-stock",
    },
    "server_compact_record_from_state": {
        "record_id": "6c1f1d2e-0000-4000-8000-000000000001",
        "created_at": "2026-12-05T09:12:00Z",
        "reporter_id": "chw-014",
        "village": {"name": "Méliandou", "osm_id": "node/2742838078", "lat": 8.622, "lon": -10.062},
        "patient": {"ref": "pseudonym-7f3a", "age_years": 2, "sex": "F", "household_ref": "hh-22"},
        "symptoms": ["fever", "vomiting", "bleeding gums"],
        "danger_signs": ["unable to drink"],
        "rdt_malaria": "negative",
        "events": [{"type": "funeral", "date": "2026-11-28", "village": "Meliandou"}],
        "outcome": "referred",
        "signals": ["out_of_protocol", "household_cluster", "death"],
        "unusual": True,
        "live": True,
        "model_id": "medgemma-2-e4b-tuned",
        "transcript": "Two year old girl, fever for three days, bleeding gums.",
        "transcript_draft": "Two year old girl, fever for three days, bleeding comes.",
    },
    "server_replay_record": {
        "record_id": "6c1f1d2e-0000-4000-8000-000000000002",
        "created_at": "2026-12-04T14:30:00Z",
        "reporter_id": "chw-021",
        "village": {"name": "Bandalo", "osm_id": "node/2742838001", "lat": 8.61, "lon": -10.05},
        "patient": {"ref": "pseudonym-dead01", "age_years": 31, "sex": "M", "household_ref": "hh-bandal-04"},
        "symptoms": ["fever", "diarrhoea", "fast breathing"],
        "onset_days_ago": 2,
        "danger_signs": [],
        "rdt_malaria": "positive",
        "events": [{"type": "market", "date": "2026-12-01", "village": "Bandalo"}],
        "animal_deaths_nearby": False,
        "outcome": "treated",
        "signals": [],
        "transcript": "",
        "audio_uri": "",
        "model_id": "synthetic-replay",
    },
    "assistant_minimal_nullable_fields": {
        "record_id": "11111111-2222-4333-8444-555555555506",
        "created_at": "2026-12-05T10:30:00Z",
        "reporter_id": None,
        "village": {"name": "Gueckedou"},
        "patient": {"ref": "pseudonym-99ff", "age_years": None, "sex": None, "household_ref": None},
        "symptoms": ["cough"],
        "onset_days_ago": None,
        "danger_signs": [],
        "rdt_malaria": None,
        "events": [],
        "animal_deaths_nearby": None,
        "outcome": None,
        "signals": [],
        "transcript": "Child with cough.",
        "transcript_draft": "Child with cuff.",
        "audio_uri": None,
        "model_id": None,
    },
}


@pytest.mark.parametrize("name", sorted(LIVE_FIXTURES))
def test_live_fixture_exports_and_validates_all_three_formats(name):
    raw = LIVE_FIXTURES[name]
    rec = load_record(raw)
    outputs = export_all(raw)

    validate_godata(outputs["godata"])
    validate_dhis2(outputs["dhis2"])
    validate_bundle(outputs["fhir"])

    # Privacy: free text and audio paths must never appear in any export.
    for fmt, payload in outputs.items():
        dumped = json.dumps(payload)
        for secret_key in ("transcript", "transcript_draft", "audio_uri"):
            val = raw.get(secret_key)
            if isinstance(val, str) and len(val) >= 6:
                assert val not in dumped, f"{fmt} leaked {secret_key}"
        assert "transcript_draft" not in dumped

    # Signals round-trip into all three formats.
    if rec.signals:
        assert outputs["godata"]["case"]["questionnaireAnswers"]["fs_signals"] == [{"value": list(rec.signals)}]
        dhis_by_uid = {dv["dataElement"]: dv["value"] for dv in outputs["dhis2"]["events"][0]["dataValues"]}
        for sig in rec.signals:
            assert dhis_by_uid[DE_UID["FS_SIG_" + sig.upper()]] == "true"
        obs = [e["resource"] for e in outputs["fhir"]["entry"] if e["resource"]["resourceType"] == "Observation"]
        sig_obs = next(o for o in obs if o["code"]["coding"][0]["code"] == "surveillance-signals")
        assert [c["code"]["coding"][0]["code"] for c in sig_obs["component"]] == list(rec.signals)

    # model_id round-trips into all three formats when present.
    enc = next(e["resource"] for e in outputs["fhir"]["entry"] if e["resource"]["resourceType"] == "Encounter")
    if rec.model_id:
        assert outputs["godata"]["case"]["questionnaireAnswers"]["fs_model_id"] == [{"value": rec.model_id}]
        dhis_by_uid = {dv["dataElement"]: dv["value"] for dv in outputs["dhis2"]["events"][0]["dataValues"]}
        assert dhis_by_uid[DE_UID["FS_MODEL_ID"]] == rec.model_id
        assert enc["meta"]["tag"] == [{"system": MODEL_SYSTEM, "code": rec.model_id}]
    else:
        assert "fs_model_id" not in outputs["godata"]["case"]["questionnaireAnswers"]
        assert "meta" not in enc


def test_undated_followup_event_sets_estimated_flag_in_godata():
    outputs = export_all(LIVE_FIXTURES["assistant_followup_undated_funeral"])
    rel = next(r for r in outputs["godata"]["relationships"] if "contactDateEstimated" in r and r["persons"][0]["type"].endswith("EVENT"))
    assert rel["contactDateEstimated"] is True
    assert outputs["godata"]["events"][0]["date"] == "2026-12-05T00:00:00.000Z"


def test_cli_stdin_export_works_for_demo_pipeline(monkeypatch, capsys):
    raw = LIVE_FIXTURES["server_compact_record_from_state"]
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(raw)))
    rc = cli_main(["-", "--format", "fhir"])
    assert rc == 0
    bundle = json.loads(capsys.readouterr().out)
    validate_bundle(bundle)
    assert "transcript_draft" not in json.dumps(bundle)
