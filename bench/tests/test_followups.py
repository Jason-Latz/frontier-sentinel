"""Unit tests for Task 3: WHO IDSR / CEBS follow-up question benchmark and scorer."""

from __future__ import annotations

import json

import pytest

from frontier_bench.followups import (
    CANONICAL_QUESTIONS,
    extract_followup_categories,
    load_followup_scenarios,
    score_followup_predictions,
)


def test_scenarios_loaded_and_disjoint() -> None:
    train = load_followup_scenarios(split="train")
    test = load_followup_scenarios(split="test")
    assert len(train) == 15
    assert len(test) == 25
    assert {s.scenario_id for s in train}.isdisjoint({s.scenario_id for s in test})
    neg_test = [s for s in test if not s.expected_categories]
    assert len(neg_test) == 6


def test_extract_followup_categories() -> None:
    payload = json.dumps(
        {
            "follow_up_questions": [
                "Is anyone else sick at home?",
                "Any funerals in the last 3 weeks?",
                "Have there been any dead poultry or sick animals nearby?",
                "Has the patient traveled outside the district recently?",
                "Did they visit a clinic or traditional healer before today?",
            ]
        }
    )
    cats = extract_followup_categories(payload)
    assert cats == {
        "household_illness",
        "funerals",
        "sick_dead_animals",
        "travel",
        "health_facility_visits",
    }


def test_scorer_rewards_exact_and_penalizes_spam() -> None:
    test_scenarios = load_followup_scenarios(split="test")

    # Oracle predictions
    oracle_preds = [
        json.dumps({"follow_up_questions": [CANONICAL_QUESTIONS[c] for c in sc.expected_categories]})
        for sc in test_scenarios
    ]
    res_oracle = score_followup_predictions(test_scenarios, oracle_preds, model_id="oracle")
    assert res_oracle.value == pytest.approx(1.0)
    assert res_oracle.extra_metrics["exact_match_rate"] == pytest.approx(1.0)
    assert res_oracle.extra_metrics["irrelevant_question_rate"] == pytest.approx(0.0)

    # Spamming all 5 questions on every scenario fails negative controls and hurts precision
    all_five = json.dumps({"follow_up_questions": list(CANONICAL_QUESTIONS.values())})
    res_spam = score_followup_predictions(
        test_scenarios, [all_five for _ in test_scenarios], model_id="spammer"
    )
    assert res_spam.extra_metrics["micro_recall"] == pytest.approx(1.0)
    assert res_spam.extra_metrics["irrelevant_question_rate"] == pytest.approx(1.0)
    assert res_spam.value < 0.75
