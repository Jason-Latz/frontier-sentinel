"""Unit tests for Task 1: AfriMed-QA v2 overlap removal, splitting, and scoring."""

from __future__ import annotations

import json

import pytest

from frontier_bench.text_afrimedqa import (
    AfriMedQAItem,
    build_clean_afrimedqa_splits,
    format_mcq_prompt,
    parse_mcq_choice,
    score_afrimedqa_predictions,
)


def _make_row(
    sample_id: str,
    split: str,
    question: str,
    question_type: str = "mcq",
    tier: str = "expert",
    correct_answer: str = "option1",
    specialty: str = "Infectious Disease",
    region_specific: str = "No",
) -> dict[str, str]:
    opts = json.dumps({"option1": "Artemether", "option2": "Aspirin", "option3": "Insulin"})
    return {
        "sample_id": sample_id,
        "split": split,
        "question_type": question_type,
        "tier": tier,
        "question": question,
        "question_clean": question,
        "answer_options": opts,
        "correct_answer": correct_answer,
        "answer_rationale": "Clinical rationale.",
        "specialty": specialty,
        "country": "NG",
        "region_specific": region_specific,
    }


def test_overlap_removal_and_zero_leakage() -> None:
    rows = [
        # MedGemma 1 likely train pool (split == train)
        _make_row(
            "train-1",
            "train",
            "What is the first line treatment for uncomplicated Plasmodium falciparum malaria in Nigeria?",
            tier="crowdsourced",
        ),
        # Exact duplicate of official train inside split == test -> must be removed
        _make_row(
            "test-exact-dup",
            "test",
            "What is the first line treatment for uncomplicated Plasmodium falciparum malaria in Nigeria?",
        ),
        # Near duplicate (5-gram Jaccard >= 0.6) -> must be removed
        _make_row(
            "test-near-dup",
            "test",
            "What is the first line treatment for uncomplicated Plasmodium falciparum malaria in Nigeria today?",
        ),
        # Multi-answer MCQ -> must be removed
        _make_row("test-multi", "test", "Select two drugs for severe malaria.", correct_answer="option1,option2"),
        # Internal duplicate -> second copy must be removed
        _make_row("test-ok-1", "test", "Which vaccine prevents yellow fever in West Africa?"),
        _make_row("test-ok-1-dup", "test", "Which vaccine prevents yellow fever in West Africa?"),
        # Clean distinct items
        _make_row("test-ok-2", "test", "What is the incubation period of Lassa fever in adults?", region_specific="Yes"),
        _make_row("test-ok-3", "test", "How is bacterial meningitis diagnosed via lumbar puncture?"),
        _make_row("test-ok-4", "test", "What is the WHO oral rehydration solution osmolarity?"),
        _make_row("test-ok-5", "test", "Which antibiotic treats acute uncomplicated typhoid fever?", region_specific="Yes"),
        _make_row("test-ok-6", "test", "What is the hallmark rash distribution of measles in children?"),
    ]
    splits = build_clean_afrimedqa_splits(rows, test_fraction=0.34, seed=42)
    assert splits.audit["medgemma1_excluded_train_split_rows"] == 1
    assert splits.audit["removed_exact_overlap_with_official_train"] == 1
    assert splits.audit["removed_near_dup_with_official_train"] == 1
    assert splits.audit["removed_multi_answer_mcq"] == 1
    assert splits.audit["removed_internal_duplicates"] == 1
    assert splits.audit["clean_expert_single_answer_mcq_total"] == 6
    assert splits.audit["overlap_checks_passed"] is True

    train_ids = {x.sample_id for x in splits.train}
    test_ids = {x.sample_id for x in splits.test}
    assert train_ids.isdisjoint(test_ids)
    assert "train-1" not in test_ids
    assert "test-exact-dup" not in test_ids
    assert "test-near-dup" not in test_ids


def test_parse_mcq_and_scoring() -> None:
    assert parse_mcq_choice("Answer: B\nBecause of clinical findings.") == "B"
    assert parse_mcq_choice("C. Artemether-lumefantrine") == "C"
    assert parse_mcq_choice("The best option is (D).") == "D"
    assert parse_mcq_choice("") is None

    items = [
        AfriMedQAItem(
            sample_id="id1",
            question="Q1?",
            options={"A": "x", "B": "y"},
            correct_letter="A",
            correct_option_key="option1",
            answer_rationale="",
            specialty="Pediatrics",
            country="NG",
            region_specific=True,
            tier="expert",
            original_split="test",
        ),
        AfriMedQAItem(
            sample_id="id2",
            question="Q2?",
            options={"A": "x", "B": "y"},
            correct_letter="B",
            correct_option_key="option2",
            answer_rationale="",
            specialty="Pediatrics",
            country="KE",
            region_specific=False,
            tier="expert",
            original_split="test",
        ),
    ]
    assert "Question: Q1?" in format_mcq_prompt(items[0])
    res = score_afrimedqa_predictions(items, ["Answer: A", "Answer: A"], model_id="test-model")
    assert res.value == pytest.approx(0.5)
    assert res.extra_metrics["region_specific_accuracy"] == pytest.approx(1.0)
