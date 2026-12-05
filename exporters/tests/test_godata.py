import json
import re

from frontier_exporters.godata import (
    CLASSIFICATION_SUSPECT,
    OUTCOME_DECEASED,
    PERSON_TYPE_CASE,
    PERSON_TYPE_CONTACT,
    PERSON_TYPE_EVENT,
    RISK_HIGH,
    RISK_LOW,
    to_godata,
)
from frontier_exporters.record import load_record

ISO_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


def test_case_fields(rec):
    case = to_godata(rec)["case"]
    assert case["firstName"] == case["visualId"] == "pseudonym-7f3a"
    assert "lastName" not in case and "middleName" not in case
    assert case["gender"] == "LNG_REFERENCE_DATA_CATEGORY_GENDER_FEMALE"
    assert case["age"] == {"years": 2, "months": 0}
    assert case["classification"] == CLASSIFICATION_SUSPECT
    assert case["dateOfOnset"] == "2026-12-02T00:00:00.000Z"
    assert case["riskLevel"] == RISK_HIGH and "out_of_protocol" in case["riskReason"]
    for k in ("dateOfReporting", "dateOfOnset"):
        assert ISO_Z.match(case[k])
    addr = case["addresses"][0]
    assert addr["typeId"].endswith("USUAL_PLACE_OF_RESIDENCE")
    assert addr["geoLocation"] == {"lat": 8.62, "lng": -10.06}
    qa = case["questionnaireAnswers"]
    assert qa["fs_symptoms"] == [{"value": ["fever", "vomiting", "bleeding gums"]}]
    assert qa["fs_source_record_id"][0]["value"] == rec.record_id


def test_contact_event_and_relationships(rec):
    out = to_godata(rec)
    case, (contact,), (event,) = out["case"], out["contacts"], out["events"]
    assert contact["firstName"] == "hh-22-contact-1"
    assert event["name"] == "funeral in Meliandou" and event["date"] == "2026-11-28T00:00:00.000Z"
    rel_contact, rel_event = out["relationships"]
    assert rel_contact["persons"] == [
        {"id": case["id"], "type": PERSON_TYPE_CASE, "source": True},
        {"id": contact["id"], "type": PERSON_TYPE_CONTACT, "target": True},
    ]
    assert rel_event["persons"][0] == {"id": event["id"], "type": PERSON_TYPE_EVENT, "source": True}
    assert rel_event["persons"][1]["id"] == case["id"]
    paths = [r["path"] for r in out["requests"]]
    assert paths[0].endswith("/cases")
    assert paths[-2].endswith(f"/cases/{case['id']}/relationships/contacts")
    assert paths[-1].endswith(f"/cases/{case['id']}/relationships/exposures")


def test_no_household_no_contact_no_events(raw):
    raw["patient"].pop("household_ref")
    raw["events"] = []
    raw["signals"], raw["danger_signs"] = [], []
    out = to_godata(load_record(raw))
    assert out["contacts"] == [] and out["events"] == [] and out["relationships"] == []
    assert out["case"]["riskLevel"] == RISK_LOW
    assert len(out["requests"]) == 1


def test_death_outcome(raw):
    raw["signals"].append("death")
    case = to_godata(load_record(raw))["case"]
    assert case["outcomeId"] == OUTCOME_DECEASED and "dateOfOutcome" in case


def test_deterministic_and_no_free_text(rec):
    a, b = to_godata(rec), to_godata(rec)
    assert a == b
    text = json.dumps(a)
    assert "SECRET" not in text
