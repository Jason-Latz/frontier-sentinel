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
import math
import re
from typing import Any

from .record import ALLOWED_SIGNALS, CaseRecord, iso_z

UID_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9]{10}$")
ISO_Z_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")
EVENT_STATUSES = frozenset({"ACTIVE", "COMPLETED", "VISITED", "SCHEDULE", "OVERDUE", "SKIPPED"})
COMPULSORY_CODES = frozenset({"FS_SOURCE_RECORD_ID", "FS_PATIENT_PSEUDONYM"})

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
            " ".join(part for part in (e.type, e.date.isoformat() if e.date else None, e.village) if part)
            for e in rec.events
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
    payload = {"events": [to_dhis2_event(rec, org_unit_map)]}
    validate_dhis2(payload)
    return payload


_UID_TO_CODE = {uid: code for code, uid in DE_UID.items()}


def validate_dhis2(payload: dict[str, Any]) -> None:
    """Validate DHIS2 tracker event payload shape (POST /api/tracker); raises ValueError on violation."""
    if not isinstance(payload, dict):
        raise ValueError("DHIS2 payload must be a JSON object")
    events = payload.get("events")
    if not isinstance(events, list) or not events:
        raise ValueError("DHIS2 payload must have a non-empty 'events' list")

    for i, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"events[{i}] must be a JSON object")
        for uid_key in ("event", "program", "programStage", "orgUnit"):
            val = ev.get(uid_key)
            if not isinstance(val, str) or not UID_RE.match(val):
                raise ValueError(f"events[{i}].{uid_key} must be an 11-char DHIS2 UID, got {val!r}")
        if ev["program"] != PROGRAM_UID or ev["programStage"] != PROGRAM_STAGE_UID:
            raise ValueError(f"events[{i}] program/programStage do not match Frontier Sentinel metadata")
        if ev.get("status") not in EVENT_STATUSES:
            raise ValueError(f"events[{i}].status invalid: {ev.get('status')!r}")
        for ts_key in ("occurredAt", "completedAt"):
            if ts_key in ev and (not isinstance(ev[ts_key], str) or not ISO_Z_RE.match(ev[ts_key])):
                raise ValueError(f"events[{i}].{ts_key} must be ISO 8601 UTC, got {ev[ts_key]!r}")
        if "occurredAt" not in ev:
            raise ValueError(f"events[{i}].occurredAt is required")

        if "geometry" in ev:
            geom = ev["geometry"]
            if not isinstance(geom, dict) or geom.get("type") != "Point":
                raise ValueError(f"events[{i}].geometry must be a GeoJSON Point")
            coords = geom.get("coordinates")
            if (
                not isinstance(coords, list)
                or len(coords) != 2
                or not all(isinstance(c, (int, float)) and not isinstance(c, bool) and math.isfinite(c) for c in coords)
                or not (-180 <= coords[0] <= 180 and -90 <= coords[1] <= 90)
            ):
                raise ValueError(f"events[{i}].geometry.coordinates must be valid [lon, lat], got {coords!r}")

        dvs = ev.get("dataValues")
        if not isinstance(dvs, list) or not dvs:
            raise ValueError(f"events[{i}].dataValues must be a non-empty list")
        seen: set[str] = set()
        for j, dv in enumerate(dvs):
            if not isinstance(dv, dict):
                raise ValueError(f"events[{i}].dataValues[{j}] must be an object")
            de_uid = dv.get("dataElement")
            val = dv.get("value")
            if de_uid not in _UID_TO_CODE:
                raise ValueError(f"events[{i}].dataValues[{j}] unknown dataElement UID: {de_uid!r}")
            if de_uid in seen:
                raise ValueError(f"events[{i}] duplicate dataElement UID: {de_uid!r}")
            seen.add(de_uid)
            if not isinstance(val, str) or not val:
                raise ValueError(f"events[{i}].dataValues[{j}].value must be a non-empty string")
            code = _UID_TO_CODE[de_uid]
            _, vtype = DATA_ELEMENTS[code]
            if vtype == "BOOLEAN" and val not in {"true", "false"}:
                raise ValueError(f"events[{i}] {code} must be 'true' or 'false', got {val!r}")
            elif vtype == "TRUE_ONLY" and val != "true":
                raise ValueError(f"events[{i}] {code} must be 'true', got {val!r}")
            elif vtype == "NUMBER":
                try:
                    num = float(val)
                except ValueError as exc:
                    raise ValueError(f"events[{i}] {code} must be a number, got {val!r}") from exc
                if not math.isfinite(num):
                    raise ValueError(f"events[{i}] {code} must be finite, got {val!r}")
            elif vtype == "INTEGER_ZERO_OR_POSITIVE":
                if not val.isdigit():
                    raise ValueError(f"events[{i}] {code} must be a non-negative integer, got {val!r}")

        missing = {c for c in COMPULSORY_CODES if DE_UID[c] not in seen}
        if missing:
            raise ValueError(f"events[{i}] missing compulsory dataElements: {sorted(missing)}")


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
