"""A follow-up answer carrying record_id updates the same record."""

import json

from frontier_assistant.pipeline import Assistant

from conftest import FOLLOWUP_M4A, FakeModel

EMPTY = {"answer_text": "", "symptoms": [], "danger_signs": [], "events": [], "animal_deaths_nearby": None,
         "others_sick_at_home": None, "patient_died": None, "outcome": None}


def start(store, *replies, transcripts=None):
    model = FakeModel(transcripts=transcripts or ["Two year old girl, fever for three days, vomiting, bleeding gums. "
                                                  "Malaria rapid test is negative. She cannot drink."],
                      replies=None)
    a = Assistant(model, store)
    first = a.consult({"reporter_id": "chw-014", "village": "Meliandou", "text": model.transcripts[0]})
    model.replies = [json.dumps(r) for r in replies] or [json.dumps(EMPTY)]
    return a, model, first


def test_household_yes_updates_same_record_and_flags_cluster():
    store = {}
    a, model, first = start(store, dict(EMPTY, others_sick_at_home=True,
                                         answer_text="Two sick children in one home is a household cluster. I flagged it for the district team."))
    rid = first["record"]["record_id"]
    model.transcripts = ["Yes, her older brother is five and he started with fever yesterday."]
    out = a.consult({"record_id": rid, "question": "Is anyone else sick at home?"}, FOLLOWUP_M4A.read_bytes(), "a.m4a")
    rec = out["record"]
    assert rec["record_id"] == rid and len(store) == 1
    assert "household_cluster" in rec["signals"]
    assert store[rid]["record"]["signals"] == rec["signals"]
    assert out["transcript"].startswith("Yes, her older brother")
    assert "Q: Is anyone else sick at home? A: Yes" in rec["transcript"]
    assert rec["patient"] == first["record"]["patient"]
    assert out["follow_up_questions"] == []  # categories cut by the cap of 3 are not re-added


def test_newly_relevant_category_is_added_once():
    a = Assistant(FakeModel(replies=[json.dumps(dict(EMPTY, symptoms=["cough"]))]), {})
    first = a.consult({"text": "Child with cough for two days."})
    assert first["follow_up_questions"] == ["Is anyone else sick at home?"]
    a.model.replies = [json.dumps(dict(EMPTY, symptoms=["bleeding gums", "fever"]))]
    out = a.consult({"record_id": first["record"]["record_id"], "question": "Is anyone else sick at home?",
                     "text": "No. But now she has fever and her gums are bleeding."})
    assert out["follow_up_questions"] == ["Any funerals in the last 3 weeks?"]


def test_household_yes_without_model_flag_uses_yes_no_fallback():
    a, model, first = start({}, "garbled output")
    model.transcripts = ["yes his brother has a fever too"]
    rid = first["record"]["record_id"]
    out = a.consult({"record_id": rid, "question": "Is anyone else sick at home?", "text": "yes his brother has a fever too"})
    assert "household_cluster" in out["record"]["signals"]
    assert "district" in out["answer_text"].lower()


def test_funeral_yes_adds_event_with_date():
    store = {}
    a, _, first = start(store, dict(EMPTY, events=[{"type": "funeral", "days_ago": 7, "village": None}]))
    rid = first["record"]["record_id"]
    out = a.consult({"record_id": rid, "question": "Any funerals in the last 3 weeks?",
                     "text": "Yes, her grandmother's funeral last week. The family washed the body."})
    evs = out["record"]["events"]
    assert len(evs) == 1 and evs[0]["type"] == "funeral" and evs[0]["village"] == "Meliandou"
    assert len(evs[0]["date"]) == 10
    assert "funeral" in out["answer_text"].lower()


def test_animals_no_sets_false_and_no_signal():
    a, _, first = start({}, EMPTY)
    out = a.consult({"record_id": first["record"]["record_id"], "question": "Any sick or dead animals nearby?",
                     "text": "No, the goats and chickens are fine."})
    assert out["record"]["animal_deaths_nearby"] is False
    assert "animal_die_off" not in out["record"]["signals"]
    assert out["answer_text"]


def test_animals_yes_flags_die_off():
    a, _, first = start({}, dict(EMPTY, animal_deaths_nearby=True))
    out = a.consult({"record_id": first["record"]["record_id"], "question": "Any sick or dead animals nearby?",
                     "text": "Yes, many chickens died this week."})
    assert "animal_die_off" in out["record"]["signals"]


def test_three_followups_accumulate_on_one_record():
    store = {}
    a, model, first = start(store, EMPTY)
    rid = first["record"]["record_id"]
    a.consult({"record_id": rid, "question": "Is anyone else sick at home?", "text": "Yes, her brother."})
    a.consult({"record_id": rid, "question": "Any funerals in the last 3 weeks?", "text": "Yes, last week."})
    out = a.consult({"record_id": rid, "question": "Any sick or dead animals nearby?", "text": "No."})
    rec = out["record"]
    assert len(store) == 1
    assert {"household_cluster", "out_of_protocol", "fever_rdt_negative_with_danger_sign"} <= set(rec["signals"])
    assert [e["type"] for e in rec["events"]] == ["funeral"]
    assert rec["animal_deaths_nearby"] is False
    assert rec["transcript"].count("Q: ") == 3


def test_unknown_record_id_creates_record_with_that_id():
    model = FakeModel()
    a = Assistant(model, {})
    out = a.consult({"record_id": "abc-123", "question": "Is anyone else sick at home?", "text": "Yes, her brother."})
    assert out["record"]["record_id"] == "abc-123"


def test_store_failure_still_answers():
    class Broken(dict):
        def get(self, *a, **k):
            raise ConnectionError("dict down")

        def __setitem__(self, k, v):
            raise ConnectionError("dict down")

    out = Assistant(FakeModel(), Broken()).consult({"text": "fever three days"})
    assert out["answer_text"] and out["record"]["record_id"]
