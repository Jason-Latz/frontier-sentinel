"""Case record to a FHIR R4 (4.0.1) transaction Bundle: Patient, Encounter, Condition, Observation.

The Patient carries only a pseudonym identifier and administrative gender (no name, birth date, address
or telecom) and is tagged PSEUDED. It uses a conditional create (``ifNoneExist``) so the same pseudonym
is not duplicated across consultations. Every bundle is validated with fhir.resources (R4 models) before
it is returned. Nothing is posted anywhere.
"""

from __future__ import annotations

import json
from html import escape
from typing import Any

from fhir.resources import __fhir_version__ as FHIR_VERSION
from fhir.resources.bundle import Bundle

from .record import CaseRecord

assert FHIR_VERSION == "4.0.1", f"expected FHIR R4 models, got {FHIR_VERSION}"

FS = "https://jason-latz.github.io/frontier-sentinel/fhir"
PSEUDONYM_SYSTEM = f"{FS}/sid/patient-pseudonym"
REPORTER_SYSTEM = f"{FS}/sid/chw-reporter"
RECORD_SYSTEM = f"{FS}/sid/case-record"
FS_CODES = f"{FS}/CodeSystem/observation"
SIGNAL_CODES = f"{FS}/CodeSystem/surveillance-signal"
MODEL_SYSTEM = f"{FS}/CodeSystem/model"
SNOMED = "http://snomed.info/sct"
LOINC = "http://loinc.org"
UCUM = "http://unitsofmeasure.org"
OBS_CAT = "http://terminology.hl7.org/CodeSystem/observation-category"
COND_CAT = "http://terminology.hl7.org/CodeSystem/condition-category"
COND_CLINICAL = "http://terminology.hl7.org/CodeSystem/condition-clinical"
COND_VER = "http://terminology.hl7.org/CodeSystem/condition-ver-status"
ACT_CODE = "http://terminology.hl7.org/CodeSystem/v3-ActCode"
DISCHARGE = "http://terminology.hl7.org/CodeSystem/discharge-disposition"
SECURITY = "http://terminology.hl7.org/CodeSystem/v3-ObservationValue"

SYMPTOM_SNOMED = {
    "fever": ("386661006", "Fever"),
    "vomiting": ("422400008", "Vomiting"),
    "diarrhea": ("62315008", "Diarrhea"),
    "diarrhoea": ("62315008", "Diarrhea"),
    "cough": ("49727002", "Cough"),
    "headache": ("25064002", "Headache"),
    "rash": ("271807003", "Eruption of skin"),
    "bleeding gums": ("86276007", "Bleeding gums"),
    "convulsions": ("91175000", "Seizure"),
    "difficulty breathing": ("230145002", "Difficulty breathing"),
    "jaundice": ("18165001", "Jaundice"),
    "abdominal pain": ("21522001", "Abdominal pain"),
    "fatigue": ("84229001", "Fatigue"),
    "muscle pain": ("68962001", "Muscle pain"),
}
SEVERE = {"coding": [{"system": SNOMED, "code": "24484000", "display": "Severe"}]}
RDT_VALUE = {
    "positive": {"system": SNOMED, "code": "10828004", "display": "Positive"},
    "negative": {"system": SNOMED, "code": "260385009", "display": "Negative"},
}
GENDER = {"F": "female", "M": "male", "U": "unknown"}


def _cc(text: str, *codings: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {"text": text}
    if codings:
        out["coding"] = list(codings)
    return out


def _cat(system: str, code: str) -> list[dict[str, Any]]:
    return [{"coding": [{"system": system, "code": code}]}]


def _symptom_cc(name: str) -> dict[str, Any]:
    if name in SYMPTOM_SNOMED:
        code, display = SYMPTOM_SNOMED[name]
        return _cc(name, {"system": SNOMED, "code": code, "display": display})
    return _cc(name)


def _disposition(rec: CaseRecord) -> dict[str, Any]:
    if rec.is_death:
        return _cc(rec.outcome, {"system": DISCHARGE, "code": "exp", "display": "Expired"})
    if rec.outcome == "referred":
        return _cc(rec.outcome, {"system": DISCHARGE, "code": "other-hcf", "display": "Other healthcare facility"})
    return _cc(rec.outcome, {"system": DISCHARGE, "code": "home", "display": "Home"})


def build_resources(rec: CaseRecord) -> list[dict[str, Any]]:
    created = rec.created_at.isoformat().replace("+00:00", "Z")
    pid = rec.stable_uuid("fhir", "patient", rec.patient.ref)
    eid = rec.stable_uuid("fhir", "encounter")
    patient_ref = {"reference": f"urn:uuid:{pid}"}
    enc_ref = {"reference": f"urn:uuid:{eid}"}
    reporter = {"identifier": {"system": REPORTER_SYSTEM, "value": rec.reporter_id}}

    patient = {
        "resourceType": "Patient",
        "id": pid,
        "meta": {"security": [{"system": SECURITY, "code": "PSEUDED", "display": "pseudonymized"}]},
        "identifier": [{"system": PSEUDONYM_SYSTEM, "value": rec.patient.ref}],
        "gender": GENDER[rec.patient.sex],
    }

    conditions = []
    for kind, names in (("symptom", rec.symptoms), ("danger-sign", rec.danger_signs)):
        for name in dict.fromkeys(names):
            cond: dict[str, Any] = {
                "resourceType": "Condition",
                "id": rec.stable_uuid("fhir", "condition", kind, name),
                "clinicalStatus": {"coding": [{"system": COND_CLINICAL, "code": "active"}]},
                "verificationStatus": {"coding": [{"system": COND_VER, "code": "provisional"}]},
                "category": _cat(COND_CAT, "encounter-diagnosis"),
                "code": _symptom_cc(name),
                "subject": patient_ref,
                "encounter": enc_ref,
                "recordedDate": created,
                "note": [{"text": f"Reported as {kind} by community health worker"}],
            }
            if kind == "danger-sign":
                cond["severity"] = SEVERE
            if rec.onset_date:
                cond["onsetDateTime"] = rec.onset_date.isoformat()
            conditions.append(cond)

    def obs(key: str, code: dict, category: str, **value: Any) -> dict[str, Any]:
        return {
            "resourceType": "Observation",
            "id": rec.stable_uuid("fhir", "observation", key),
            "status": "final" if category != "survey" else "preliminary",
            "category": _cat(OBS_CAT, category),
            "code": code,
            "subject": patient_ref,
            "encounter": enc_ref,
            "effectiveDateTime": value.pop("effective", created),
            "performer": [reporter],
            **value,
        }

    observations = []
    if rec.patient.age_years is not None:
        observations.append(
            obs("age", _cc("Age", {"system": LOINC, "code": "30525-0", "display": "Age"}), "social-history",
                valueQuantity={"value": rec.patient.age_years, "unit": "year", "system": UCUM, "code": "a"})
        )
    if rec.rdt_malaria in RDT_VALUE:
        observations.append(
            obs("rdt-malaria", _cc("Malaria rapid diagnostic test", {"system": FS_CODES, "code": "rdt-malaria"}),
                "laboratory", valueCodeableConcept=_cc(rec.rdt_malaria, RDT_VALUE[rec.rdt_malaria]))
        )
    for i, ev in enumerate(rec.events):
        place = ev.village or rec.village.name
        observations.append(
            obs(f"exposure-{i}", _cc("Exposure event", {"system": FS_CODES, "code": "exposure-event"}),
                "social-history", effective=ev.date.isoformat() if ev.date else created,
                valueString=f"{ev.type} in {place}")
        )
    observations.append(
        obs("animal-deaths", _cc("Sick or dead animals nearby", {"system": FS_CODES, "code": "animal-deaths-nearby"}),
            "social-history", valueBoolean=rec.animal_deaths_nearby)
    )
    if rec.signals:
        observations.append(
            obs("signals", _cc("Surveillance signals", {"system": FS_CODES, "code": "surveillance-signals"}), "survey",
                component=[
                    {"code": _cc(s.replace("_", " "), {"system": SIGNAL_CODES, "code": s}), "valueBoolean": True}
                    for s in rec.signals
                ])
        )

    encounter: dict[str, Any] = {
        "resourceType": "Encounter",
        "id": eid,
        "identifier": [{"system": RECORD_SYSTEM, "value": rec.record_id}],
        "status": "finished",
        "class": {"system": ACT_CODE, "code": "HH", "display": "home health"},
        "subject": patient_ref,
        "participant": [{"individual": reporter}],
        "period": {"start": created, "end": created},
        "reasonReference": [{"reference": f"urn:uuid:{c['id']}"} for c in conditions],
        "hospitalization": {"dischargeDisposition": _disposition(rec)},
        "location": [{"location": {"display": rec.village.name}}],
    }
    if not conditions:
        del encounter["reasonReference"]
    if rec.model_id:
        encounter["meta"] = {"tag": [{"system": MODEL_SYSTEM, "code": rec.model_id}]}
    resources = [patient, encounter, *conditions, *observations]
    for res in resources:
        res["text"] = {"status": "generated", "div": _narrative(res)}
    return resources


def _narrative(res: dict[str, Any]) -> str:
    rtype = res["resourceType"]
    if rtype == "Patient":
        summary = f"Pseudonymous patient {res['identifier'][0]['value']}"
    elif rtype == "Encounter":
        summary = f"Community health worker consultation, outcome: {res['hospitalization']['dischargeDisposition']['text']}"
    elif rtype == "Condition":
        summary = f"Reported finding: {res['code']['text']}"
    else:
        summary = f"{res['code']['text']}"
    return f'<div xmlns="http://www.w3.org/1999/xhtml">{escape(summary)}</div>'


def to_fhir(rec: CaseRecord) -> dict[str, Any]:
    entries = []
    for res in build_resources(rec):
        request: dict[str, Any] = {"method": "POST", "url": res["resourceType"]}
        if res["resourceType"] == "Patient":
            request["ifNoneExist"] = f"identifier={PSEUDONYM_SYSTEM}|{rec.patient.ref}"
        entries.append({"fullUrl": f"urn:uuid:{res['id']}", "resource": res, "request": request})
    raw = {
        "resourceType": "Bundle",
        "id": rec.stable_uuid("fhir", "bundle"),
        "type": "transaction",
        "entry": entries,
    }
    return json.loads(validate_bundle(raw).json())


def validate_bundle(raw: dict[str, Any]) -> Bundle:
    """Parse with fhir.resources R4 models; raises pydantic.ValidationError on any schema violation."""
    return Bundle.parse_obj(raw)
