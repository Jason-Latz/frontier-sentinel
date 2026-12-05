"""Case record to Go.Data (WHO outbreak investigation tool) payloads.

Field names follow the open-source Go.Data API data model (github.com/WorldHealthOrganization/godata):
case/contact person fields (firstName, visualId, gender, age, classification, dateOfOnset, addresses with
geoLocation, questionnaireAnswers, ...), events, and relationships whose ``persons`` list links a source
and a target. Reference data values use Go.Data's ``LNG_REFERENCE_DATA_CATEGORY_*`` keys.

Privacy: Go.Data requires ``firstName``; we fill it with the pseudonym, never a real name.
Nothing is posted anywhere; ``requests`` lists the API calls an importer would make, in order.
"""

from __future__ import annotations

from typing import Any

from .record import CaseRecord, date_z, iso_z

DEFAULT_OUTBREAK_ID = "frontier-sentinel-demo-outbreak"

RD = "LNG_REFERENCE_DATA_CATEGORY_"
PERSON_TYPE_CASE = RD + "PERSON_TYPE_CASE"
PERSON_TYPE_CONTACT = RD + "PERSON_TYPE_CONTACT"
PERSON_TYPE_EVENT = RD + "PERSON_TYPE_EVENT"
ADDRESS_RESIDENCE = RD + "ADDRESS_TYPE_USUAL_PLACE_OF_RESIDENCE"
CLASSIFICATION_SUSPECT = RD + "CASE_CLASSIFICATION_SUSPECT"
GENDER = {"F": RD + "GENDER_FEMALE", "M": RD + "GENDER_MALE"}
OUTCOME_ALIVE = RD + "OUTCOME_ALIVE"
OUTCOME_RECOVERED = RD + "OUTCOME_RECOVERED"
OUTCOME_DECEASED = RD + "OUTCOME_DECEASED"
RISK_HIGH = RD + "RISK_LEVEL_3_HIGH"
RISK_MEDIUM = RD + "RISK_LEVEL_2_MEDIUM"
RISK_LOW = RD + "RISK_LEVEL_1_LOW"
OCCUPATION_CHILD = RD + "OCCUPATION_CHILD"
CERTAINTY_HIGH = RD + "CERTAINTY_LEVEL_3_HIGH"
CERTAINTY_MEDIUM = RD + "CERTAINTY_LEVEL_2_MEDIUM"
EXPOSURE_PHYSICAL = RD + "EXPOSURE_TYPE_DIRECT_PHYSICAL_CONTACT"
CONTEXT_FUNERAL = RD + "CONTEXT_OF_TRANSMISSION_FUNERAL"
CONTEXT_FAMILY = RD + "CONTEXT_OF_TRANSMISSION_FAMILY"

HIGH_RISK_SIGNALS = {"out_of_protocol", "fever_rdt_negative_with_danger_sign", "death", "household_cluster"}


def _outcome(rec: CaseRecord) -> str:
    if rec.is_death:
        return OUTCOME_DECEASED
    if rec.outcome in {"recovered", "cured"}:
        return OUTCOME_RECOVERED
    return OUTCOME_ALIVE


def _risk(rec: CaseRecord) -> tuple[str, str]:
    flagged = sorted(set(rec.signals) & HIGH_RISK_SIGNALS)
    if flagged or rec.danger_signs:
        reasons = flagged + [f"danger sign: {d}" for d in rec.danger_signs]
        return RISK_HIGH, "; ".join(reasons)
    if rec.signals:
        return RISK_MEDIUM, "; ".join(rec.signals)
    return RISK_LOW, "no surveillance signal"


def _address(rec: CaseRecord, when: str) -> dict[str, Any]:
    addr: dict[str, Any] = {
        "typeId": ADDRESS_RESIDENCE,
        "city": rec.village.name,
        "date": when,
        "geoLocationAccurate": False,
    }
    if rec.village.osm_id:
        addr["locationId"] = f"osm:{rec.village.osm_id}"
    if rec.village.lat is not None and rec.village.lon is not None:
        addr["geoLocation"] = {"lat": rec.village.lat, "lng": rec.village.lon}
    return addr


def _age(years: float | None) -> dict[str, int] | None:
    if years is None:
        return None
    whole = int(years)
    return {"years": whole, "months": int(round((years - whole) * 12))}


def _answers(rec: CaseRecord) -> dict[str, list[dict[str, Any]]]:
    """Go.Data questionnaireAnswers shape: variable -> [{"value": ...}]."""
    qa: dict[str, Any] = {
        "fs_symptoms": list(rec.symptoms),
        "fs_danger_signs": list(rec.danger_signs),
        "fs_rdt_malaria": rec.rdt_malaria,
        "fs_animal_deaths_nearby": "yes" if rec.animal_deaths_nearby else "no",
        "fs_outcome": rec.outcome,
        "fs_signals": list(rec.signals),
        "fs_reporter_id": rec.reporter_id,
        "fs_source_record_id": rec.record_id,
    }
    if rec.model_id:
        qa["fs_model_id"] = rec.model_id
    return {k: [{"value": v}] for k, v in qa.items()}


def build_case(rec: CaseRecord, outbreak_id: str = DEFAULT_OUTBREAK_ID) -> dict[str, Any]:
    reported = iso_z(rec.created_at)
    risk, reason = _risk(rec)
    case: dict[str, Any] = {
        "id": rec.stable_uuid("godata", "case"),
        "outbreakId": outbreak_id,
        "visualId": rec.patient.ref,
        "firstName": rec.patient.ref,
        "classification": CLASSIFICATION_SUSPECT,
        "dateOfReporting": reported,
        "isDateOfReportingApproximate": False,
        "outcomeId": _outcome(rec),
        "riskLevel": risk,
        "riskReason": reason,
        "wasContact": False,
        "transferRefused": False,
        "addresses": [_address(rec, reported)],
        "questionnaireAnswers": _answers(rec),
        "vaccinesReceived": [],
        "documents": [],
        "dateRanges": [],
    }
    if rec.patient.sex in GENDER:
        case["gender"] = GENDER[rec.patient.sex]
    age = _age(rec.patient.age_years)
    if age:
        case["age"] = age
        if age["years"] < 15:
            case["occupation"] = OCCUPATION_CHILD
    if rec.onset_date:
        case["dateOfOnset"] = date_z(rec.onset_date)
        case["isDateOfOnsetApproximate"] = True
    if rec.is_death:
        case["dateOfOutcome"] = reported
    return case


def build_contacts(rec: CaseRecord, outbreak_id: str = DEFAULT_OUTBREAK_ID) -> list[dict[str, Any]]:
    """One pseudonymous household contact to follow up, when the record names a household."""
    hh = rec.patient.household_ref
    if not hh:
        return []
    reported = iso_z(rec.created_at)
    clustered = "household_cluster" in rec.signals
    return [
        {
            "id": rec.stable_uuid("godata", "contact", hh),
            "outbreakId": outbreak_id,
            "visualId": f"{hh}-contact-1",
            "firstName": f"{hh}-contact-1",
            "dateOfReporting": reported,
            "isDateOfReportingApproximate": False,
            "dateOfLastContact": date_z(rec.created_at.date()),
            "riskLevel": RISK_HIGH if clustered else RISK_MEDIUM,
            "riskReason": f"household member of {rec.patient.ref}"
            + ("; household cluster reported" if clustered else ""),
            "addresses": [_address(rec, reported)],
            "vaccinesReceived": [],
            "documents": [],
        }
    ]


def build_events(rec: CaseRecord, outbreak_id: str = DEFAULT_OUTBREAK_ID) -> list[dict[str, Any]]:
    out = []
    for i, ev in enumerate(rec.events):
        place = ev.village or rec.village.name
        address = _address(rec, date_z(ev.date))
        if place != rec.village.name:
            address = {"typeId": ADDRESS_RESIDENCE, "city": place, "date": date_z(ev.date)}
        out.append(
            {
                "id": rec.stable_uuid("godata", "event", str(i)),
                "outbreakId": outbreak_id,
                "name": f"{ev.type} in {place}",
                "date": date_z(ev.date),
                "dateOfReporting": iso_z(rec.created_at),
                "isDateOfReportingApproximate": False,
                "description": f"Exposure event reported by {rec.reporter_id} for {rec.patient.ref}",
                "address": address,
            }
        )
    return out


def build_relationships(
    rec: CaseRecord, case: dict, contacts: list[dict], events: list[dict]
) -> list[dict[str, Any]]:
    rels = []
    for contact in contacts:
        rels.append(
            {
                "id": rec.stable_uuid("godata", "rel", contact["id"]),
                "persons": [
                    {"id": case["id"], "type": PERSON_TYPE_CASE, "source": True},
                    {"id": contact["id"], "type": PERSON_TYPE_CONTACT, "target": True},
                ],
                "contactDate": contact["dateOfLastContact"],
                "contactDateEstimated": False,
                "certaintyLevelId": CERTAINTY_HIGH,
                "exposureTypeId": EXPOSURE_PHYSICAL,
                "socialRelationshipTypeId": CONTEXT_FAMILY,
            }
        )
    for event, src in zip(events, rec.events):
        rels.append(
            {
                "id": rec.stable_uuid("godata", "rel", event["id"]),
                "persons": [
                    {"id": event["id"], "type": PERSON_TYPE_EVENT, "source": True},
                    {"id": case["id"], "type": PERSON_TYPE_CASE, "target": True},
                ],
                "contactDate": event["date"],
                "contactDateEstimated": False,
                "certaintyLevelId": CERTAINTY_MEDIUM,
                "socialRelationshipTypeId": CONTEXT_FUNERAL if src.type == "funeral" else None,
            }
        )
        if rels[-1]["socialRelationshipTypeId"] is None:
            del rels[-1]["socialRelationshipTypeId"]
    return rels


def to_godata(rec: CaseRecord, outbreak_id: str = DEFAULT_OUTBREAK_ID) -> dict[str, Any]:
    case = build_case(rec, outbreak_id)
    contacts = build_contacts(rec, outbreak_id)
    events = build_events(rec, outbreak_id)
    rels = build_relationships(rec, case, contacts, events)
    base = f"/api/outbreaks/{outbreak_id}"
    requests = [{"method": "POST", "path": f"{base}/cases", "body": case}]
    requests += [{"method": "POST", "path": f"{base}/events", "body": e} for e in events]
    requests += [{"method": "POST", "path": f"{base}/contacts", "body": c} for c in contacts]
    for rel in rels:
        sub = "contacts" if rel["persons"][1]["type"] == PERSON_TYPE_CONTACT else "exposures"
        requests.append({"method": "POST", "path": f"{base}/cases/{case['id']}/relationships/{sub}", "body": rel})
    return {
        "format": "godata",
        "source_record_id": rec.record_id,
        "outbreakId": outbreak_id,
        "case": case,
        "contacts": contacts,
        "events": events,
        "relationships": rels,
        "requests": requests,
    }
