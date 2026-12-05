"""Case record to a DHIS2 tracker event (event program, no registration).

Payload targets the DHIS2 tracker importer (``POST /api/tracker``, DHIS2 2.36+):
``{"events": [{event, program, programStage, orgUnit, occurredAt, status, geometry, dataValues}]}``.
An event program (no tracked entity) keeps the patient out of DHIS2's person registry; only the pseudonym
travels, as a data value. ``dhis2_metadata()`` builds the matching program, stage and data elements for
``POST /api/metadata`` so a fresh instance can accept the events. Nothing is posted anywhere.

DHIS2 UIDs are 11 characters, a letter then 10 letters or digits. We derive them deterministically so
re-exporting the same record updates the same event instead of duplicating it.
"""

from __future__ import annotations

import hashlib
from typing import Any

from .record import ALLOWED_SIGNALS, CaseRecord, iso_z

_ALNUM = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
_LETTERS = _ALNUM[:52]


def dhis2_uid(seed: str) -> str:
    digest = hashlib.sha256(seed.encode()).digest()
    return _LETTERS[digest[0] % 52] + "".join(_ALNUM[b % 62] for b in digest[1:11])


PROGRAM_CODE = "FS_CHW_CASE_REPORT"
PROGRAM_UID = dhis2_uid("program:" + PROGRAM_CODE)
PROGRAM_STAGE_UID = dhis2_uid("programStage:" + PROGRAM_CODE)

# code -> (display name, DHIS2 valueType)
DATA_ELEMENTS: dict[str, tuple[str, str]] = {
    "FS_SOURCE_RECORD_ID": ("FS source record id", "TEXT"),
    "FS_PATIENT_PSEUDONYM": ("FS patient pseudonym", "TEXT"),
    "FS_HOUSEHOLD_REF": ("FS household reference", "TEXT"),
    "FS_AGE_YEARS": ("FS age in years", "NUMBER"),
    "FS_SEX": ("FS sex", "TEXT"),
    "FS_SYMPTOMS": ("FS symptoms", "LONG_TEXT"),
    "FS_ONSET_DAYS_AGO": ("FS days since symptom onset", "INTEGER_ZERO_OR_POSITIVE"),
    "FS_DANGER_SIGNS": ("FS danger signs", "LONG_TEXT"),
    "FS_DANGER_SIGN_PRESENT": ("FS any danger sign", "BOOLEAN"),
    "FS_RDT_MALARIA": ("FS malaria RDT result", "TEXT"),
    "FS_EXPOSURE_EVENTS": ("FS exposure events", "LONG_TEXT"),
    "FS_FUNERAL_EXPOSURE": ("FS funeral attended in last 21 days", "BOOLEAN"),
    "FS_ANIMAL_DEATHS_NEARBY": ("FS sick or dead animals nearby", "BOOLEAN"),
    "FS_OUTCOME": ("FS outcome", "TEXT"),
    "FS_SIGNALS": ("FS surveillance signals", "LONG_TEXT"),
    "FS_REPORTER_ID": ("FS reporter id", "TEXT"),
    "FS_MODEL_ID": ("FS model id", "TEXT"),
}
for _sig in sorted(ALLOWED_SIGNALS):
    DATA_ELEMENTS["FS_SIG_" + _sig.upper()] = (f"FS signal {_sig.replace('_', ' ')}", "TRUE_ONLY")

DE_UID = {code: dhis2_uid("dataElement:" + code) for code in DATA_ELEMENTS}


def org_unit_uid(rec: CaseRecord, org_unit_map: dict[str, str] | None = None) -> str:
    """Instance-specific mapping wins; otherwise a stable placeholder UID per village."""
    if org_unit_map and rec.village.name in org_unit_map:
        return org_unit_map[rec.village.name]
    return dhis2_uid("orgUnit:" + (rec.village.osm_id or rec.village.name))


def _bool(v: bool) -> str:
    return "true" if v else "false"


def _num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else str(v)


def to_dhis2_event(rec: CaseRecord, org_unit_map: dict[str, str] | None = None) -> dict[str, Any]:
    values: dict[str, str] = {
        "FS_SOURCE_RECORD_ID": rec.record_id,
        "FS_PATIENT_PSEUDONYM": rec.patient.ref,
        "FS_SEX": rec.patient.sex,
        "FS_DANGER_SIGN_PRESENT": _bool(bool(rec.danger_signs)),
        "FS_RDT_MALARIA": rec.rdt_malaria,
        "FS_FUNERAL_EXPOSURE": _bool(any(e.type == "funeral" for e in rec.events)),
        "FS_ANIMAL_DEATHS_NEARBY": _bool(rec.animal_deaths_nearby),
        "FS_OUTCOME": rec.outcome,
        "FS_REPORTER_ID": rec.reporter_id,
    }
    if rec.patient.household_ref:
        values["FS_HOUSEHOLD_REF"] = rec.patient.household_ref
    if rec.patient.age_years is not None:
        values["FS_AGE_YEARS"] = _num(rec.patient.age_years)
    if rec.symptoms:
        values["FS_SYMPTOMS"] = ", ".join(rec.symptoms)
    if rec.onset_days_ago is not None:
        values["FS_ONSET_DAYS_AGO"] = str(rec.onset_days_ago)
    if rec.danger_signs:
        values["FS_DANGER_SIGNS"] = ", ".join(rec.danger_signs)
    if rec.events:
        values["FS_EXPOSURE_EVENTS"] = "; ".join(
            f"{e.type} {e.date.isoformat()}" + (f" {e.village}" if e.village else "") for e in rec.events
        )
    if rec.signals:
        values["FS_SIGNALS"] = ", ".join(rec.signals)
    for sig in rec.signals:
        values["FS_SIG_" + sig.upper()] = "true"
    if rec.model_id:
        values["FS_MODEL_ID"] = rec.model_id

    event: dict[str, Any] = {
        "event": dhis2_uid("event:" + rec.record_id),
        "program": PROGRAM_UID,
        "programStage": PROGRAM_STAGE_UID,
        "orgUnit": org_unit_uid(rec, org_unit_map),
        "occurredAt": iso_z(rec.created_at),
        "status": "COMPLETED",
        "completedAt": iso_z(rec.created_at),
        "storedBy": rec.reporter_id,
        "dataValues": [{"dataElement": DE_UID[c], "value": values[c]} for c in DATA_ELEMENTS if c in values],
    }
    if rec.village.lat is not None and rec.village.lon is not None:
        # GeoJSON order is [longitude, latitude].
        event["geometry"] = {"type": "Point", "coordinates": [rec.village.lon, rec.village.lat]}
    return event


def to_dhis2(rec: CaseRecord, org_unit_map: dict[str, str] | None = None) -> dict[str, Any]:
    """Body for ``POST /api/tracker?importStrategy=CREATE_AND_UPDATE``."""
    return {"events": [to_dhis2_event(rec, org_unit_map)]}


def dhis2_metadata() -> dict[str, Any]:
    """Program, stage and data elements for ``POST /api/metadata``."""
    data_elements = [
        {
            "id": DE_UID[code],
            "code": code,
            "name": name,
            "shortName": code[:50],
            "valueType": vtype,
            "domainType": "TRACKER",
            "aggregationType": "NONE",
        }
        for code, (name, vtype) in DATA_ELEMENTS.items()
    ]
    return {
        "dataElements": data_elements,
        "programs": [
            {
                "id": PROGRAM_UID,
                "code": PROGRAM_CODE,
                "name": "Frontier Sentinel CHW case report",
                "shortName": "FS CHW case report",
                "programType": "WITHOUT_REGISTRATION",
                "featureType": "POINT",
                "programStages": [{"id": PROGRAM_STAGE_UID}],
            }
        ],
        "programStages": [
            {
                "id": PROGRAM_STAGE_UID,
                "name": "CHW consultation",
                "program": {"id": PROGRAM_UID},
                "featureType": "POINT",
                "programStageDataElements": [
                    {"dataElement": {"id": DE_UID[c]}, "compulsory": c in {"FS_SOURCE_RECORD_ID", "FS_PATIENT_PSEUDONYM"}}
                    for c in DATA_ELEMENTS
                ],
            }
        ],
    }
