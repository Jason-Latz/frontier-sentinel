import json
import re

from frontier_exporters.dhis2 import DE_UID, PROGRAM_STAGE_UID, PROGRAM_UID, dhis2_metadata, dhis2_uid, to_dhis2
from frontier_exporters.record import load_record

UID = re.compile(r"^[a-zA-Z][a-zA-Z0-9]{10}$")


def values(event):
    by_uid = {v["dataElement"]: v["value"] for v in event["dataValues"]}
    return {code: by_uid[uid] for code, uid in DE_UID.items() if uid in by_uid}


def test_event_shape(rec):
    (ev,) = to_dhis2(rec)["events"]
    for k in ("event", "program", "programStage", "orgUnit"):
        assert UID.match(ev[k]), k
    assert ev["program"] == PROGRAM_UID and ev["programStage"] == PROGRAM_STAGE_UID
    assert ev["occurredAt"] == "2026-12-05T09:12:00.000Z"
    assert ev["status"] == "COMPLETED"
    assert ev["geometry"] == {"type": "Point", "coordinates": [-10.06, 8.62]}
    assert all(isinstance(v["value"], str) for v in ev["dataValues"])


def test_data_values(rec):
    v = values(to_dhis2(rec)["events"][0])
    assert v["FS_PATIENT_PSEUDONYM"] == "pseudonym-7f3a"
    assert v["FS_SYMPTOMS"] == "fever, vomiting, bleeding gums"
    assert v["FS_AGE_YEARS"] == "2"
    assert v["FS_ONSET_DAYS_AGO"] == "3"
    assert v["FS_DANGER_SIGN_PRESENT"] == "true"
    assert v["FS_FUNERAL_EXPOSURE"] == "true"
    assert v["FS_ANIMAL_DEATHS_NEARBY"] == "false"
    assert v["FS_SIG_OUT_OF_PROTOCOL"] == "true" and v["FS_SIG_HOUSEHOLD_CLUSTER"] == "true"
    assert "FS_SIG_DEATH" not in v


def test_org_unit_map_override(rec):
    ev = to_dhis2(rec, org_unit_map={"Meliandou": "DiszpKrYNg8"})["events"][0]
    assert ev["orgUnit"] == "DiszpKrYNg8"


def test_metadata_covers_every_data_element(rec):
    meta = dhis2_metadata()
    ids = {d["id"] for d in meta["dataElements"]}
    assert all(UID.match(i) for i in ids) and len(ids) == len(DE_UID)
    stage_ids = {d["dataElement"]["id"] for d in meta["programStages"][0]["programStageDataElements"]}
    used = {v["dataElement"] for v in to_dhis2(rec)["events"][0]["dataValues"]}
    assert used <= ids == stage_ids
    assert meta["programs"][0]["programType"] == "WITHOUT_REGISTRATION"


def test_uid_generator():
    assert dhis2_uid("a") == dhis2_uid("a") != dhis2_uid("b")
    assert all(UID.match(dhis2_uid(str(i))) for i in range(500))


def test_no_free_text_and_deterministic(raw):
    a, b = to_dhis2(load_record(raw)), to_dhis2(load_record(raw))
    assert a == b and "SECRET" not in json.dumps(a)
