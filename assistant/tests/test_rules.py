"""Signals are computed in Python from the fields (never by the model); follow-ups follow the IDSR rules."""

import json

import pytest

from frontier_assistant import clinical
from frontier_assistant.pipeline import Assistant

from conftest import REPORT_JSON, REPORT_TRANSCRIPT, FakeModel


def rec(**kw):
    base = {"symptoms": [], "danger_signs": [], "rdt_malaria": None, "events": [], "animal_deaths_nearby": None,
            "outcome": None, "transcript": ""}
    base.update(kw)
    return base


def test_demo_case_signals():
    r = rec(symptoms=["fever", "vomiting", "bleeding gums"], danger_signs=["unable to drink"], rdt_malaria="negative",
            transcript=REPORT_TRANSCRIPT)
    assert clinical.compute_signals(r) == ["out_of_protocol", "fever_rdt_negative_with_danger_sign"]


@pytest.mark.parametrize("record,ctx,expected", [
    (rec(symptoms=["fever"], rdt_malaria="positive"), {}, []),
    (rec(symptoms=["fever"], rdt_malaria="negative"), {}, []),
    (rec(symptoms=["fever"], rdt_malaria="negative", danger_signs=["convulsions"]), {},
     ["out_of_protocol", "fever_rdt_negative_with_danger_sign"]),
    (rec(symptoms=["fever"], transcript="took the antimalarials for three days and is still sick after treatment"), {},
     ["treatment_failure"]),
    (rec(symptoms=["cough"]), {"others_sick_at_home": True}, ["household_cluster"]),
    (rec(symptoms=["fever"], outcome="died"), {}, ["out_of_protocol", "death"]),
    (rec(symptoms=["fever"]), {"patient_died": True}, ["out_of_protocol", "death"]),
    (rec(symptoms=["fever"], animal_deaths_nearby=True), {}, ["animal_die_off"]),
    (rec(symptoms=["fever"], animal_deaths_nearby=False), {}, []),
    (rec(symptoms=["fever", "yellow eyes"]), {}, ["out_of_protocol"]),
    (rec(symptoms=["cut on forearm"], transcript="no fever, no bleeding now"), {}, []),
])
def test_signal_rules(record, ctx, expected):
    assert clinical.compute_signals(record, ctx) == expected


def test_model_supplied_signals_are_ignored():
    reply = dict(REPORT_JSON, signals=["animal_die_off", "death"], symptoms=["cough"], danger_signs=[], rdt_malaria=None)
    a = Assistant(FakeModel(replies=[json.dumps(reply)]), {})
    out = a.consult({"text": "child with cough for two days, playing and eating well"})
    assert out["record"]["signals"] == []


def _keyword_record(report):
    return rec(symptoms=clinical.keyword_symptoms(report), danger_signs=clinical.keyword_danger_signs(report),
               rdt_malaria=clinical.keyword_rdt(report), transcript=report)


def test_followup_rules_match_idsr_benchmark(scenarios):
    tp = fp = fn = 0
    for s in scenarios["scenarios"]:
        got = set(clinical.rule_categories(_keyword_record(s["report"])))
        exp = set(s["expected_categories"])
        tp, fp, fn = tp + len(got & exp), fp + len(got - exp), fn + len(exp - got)
        if s["syndrome"].startswith("negative_control"):
            assert got == set(), s["scenario_id"]
    assert tp / (tp + fn) >= 0.95 and tp / (tp + fp) >= 0.95


def test_demo_report_gets_all_five_categories(scenarios):
    s = next(x for x in scenarios["scenarios"] if x["scenario_id"] == "FU-TEST-01")
    assert clinical.rule_categories(_keyword_record(s["report"])) == list(clinical.CATEGORIES)


def test_model_cannot_add_followups_to_non_infectious_case():
    reply = dict(REPORT_JSON, symptoms=["ankle swelling"], danger_signs=[], rdt_malaria=None,
                 follow_up_categories=["funerals", "travel"], answer_text="Rest the ankle and use a cold cloth.")
    a = Assistant(FakeModel(replies=[json.dumps(reply)]), {})
    out = a.consult({"text": "Seventeen year old twisted his ankle playing football. No fever."})
    assert out["follow_up_questions"] == []


def test_question_category_mapping():
    for cat, q in clinical.QUESTIONS.items():
        assert clinical.category_of_question(q) == cat
    assert clinical.category_of_question("Has the patient or family attended any funerals?") == "funerals"


def test_answer_safety_never_names_pathogens_and_adds_referral():
    out = clinical.safe_answer_text("This could be Ebola virus. Keep her hydrated. Wear gloves. Extra sentence.",
                                    ["unable to drink"])
    assert "ebola" not in out.lower() and "virus" not in out.lower()
    assert "refer" in out.lower()
    assert "\u2014" not in clinical.safe_answer_text("Refer now \u2014 today.", [])
