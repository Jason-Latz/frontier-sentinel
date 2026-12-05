import json

import pytest
from pydantic import ValidationError

from frontier_exporters.fhir import FHIR_VERSION, MODEL_SYSTEM, PSEUDONYM_SYSTEM, to_fhir, validate_bundle
from frontier_exporters.record import load_record


def by_type(bundle, rtype):
    return [e["resource"] for e in bundle["entry"] if e["resource"]["resourceType"] == rtype]


def test_is_valid_r4_transaction(rec):
    assert FHIR_VERSION == "4.0.1"
    bundle = to_fhir(rec)
    assert bundle["type"] == "transaction"
    validate_bundle(bundle)
    assert {e["resource"]["resourceType"] for e in bundle["entry"]} == {
        "Patient", "Encounter", "Condition", "Observation"
    }
    assert all(e["request"]["method"] == "POST" for e in bundle["entry"])


def test_patient_is_pseudonym_only(rec):
    bundle = to_fhir(rec)
    (patient,) = by_type(bundle, "Patient")
    assert set(patient) == {"resourceType", "id", "meta", "text", "identifier", "gender"}
    assert patient["identifier"] == [{"system": PSEUDONYM_SYSTEM, "value": "pseudonym-7f3a"}]
    assert patient["meta"]["security"][0]["code"] == "PSEUDED"
    entry = bundle["entry"][0]
    assert entry["request"]["ifNoneExist"] == f"identifier={PSEUDONYM_SYSTEM}|pseudonym-7f3a"


def test_references_resolve_inside_bundle(rec):
    bundle = to_fhir(rec)
    full_urls = {e["fullUrl"] for e in bundle["entry"]}
    refs = []

    def walk(node):
        if isinstance(node, dict):
            if "reference" in node:
                refs.append(node["reference"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(bundle)
    assert refs and set(refs) <= full_urls


def test_repeated_findings_do_not_duplicate_fhir_entries(raw):
    raw["symptoms"] += [" Fever ", "unable to drink"]
    raw["danger_signs"] += [" Unable to drink "]
    bundle = to_fhir(load_record(raw))

    full_urls = [entry["fullUrl"] for entry in bundle["entry"]]
    assert len(full_urls) == len(set(full_urls))
    conditions = by_type(bundle, "Condition")
    assert [c["code"]["text"] for c in conditions] == [
        "fever", "vomiting", "bleeding gums", "unable to drink", "unable to drink"
    ]
    (encounter,) = by_type(bundle, "Encounter")
    assert encounter["reasonReference"] == [
        {"reference": f"urn:uuid:{condition['id']}"} for condition in conditions
    ]


def test_conditions_and_observations(rec):
    bundle = to_fhir(rec)
    conds = by_type(bundle, "Condition")
    assert [c["code"]["text"] for c in conds] == ["fever", "vomiting", "bleeding gums", "unable to drink"]
    assert conds[0]["code"]["coding"][0] == {"system": "http://snomed.info/sct", "code": "386661006", "display": "Fever"}
    assert conds[-1]["severity"]["coding"][0]["code"] == "24484000"
    assert all(c["onsetDateTime"] == "2026-12-02" for c in conds)
    obs = {o["code"]["coding"][0]["code"]: o for o in by_type(bundle, "Observation")}
    assert obs["rdt-malaria"]["valueCodeableConcept"]["coding"][0]["code"] == "260385009"
    assert obs["30525-0"]["valueQuantity"]["value"] == 2
    assert obs["exposure-event"]["valueString"] == "funeral in Meliandou"
    assert [c["code"]["coding"][0]["code"] for c in obs["surveillance-signals"]["component"]] == [
        "out_of_protocol", "household_cluster"
    ]
    (enc,) = by_type(bundle, "Encounter")
    assert enc["hospitalization"]["dischargeDisposition"]["coding"][0]["code"] == "other-hcf"
    assert enc["meta"]["tag"] == [{"system": MODEL_SYSTEM, "code": "medgemma-2-e4b-tuned"}]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda b: b["entry"][0]["resource"].update(name=[{"family": "Synthetic"}], nickname="x"),
        lambda b: b["entry"][-1]["resource"].pop("status"),
        lambda b: b["entry"][1]["resource"].update(period={"start": "not-a-date"}),
        lambda b: b.pop("type"),
    ],
    ids=["unknown-element", "missing-required", "bad-datetime", "bundle-type-missing"],
)
def test_validator_rejects_bad_bundle(rec, mutate):
    bundle = to_fhir(rec)
    mutate(bundle)
    with pytest.raises(ValidationError):
        validate_bundle(bundle)


def test_no_free_text_and_deterministic(raw):
    a, b = to_fhir(load_record(raw)), to_fhir(load_record(raw))
    assert a == b and "SECRET" not in json.dumps(a)
