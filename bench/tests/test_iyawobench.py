"""Unit tests for Task 2: IyawoBench v1.0 fresh held-out triage benchmark."""

from __future__ import annotations

import pytest

from frontier_bench.text_iyawobench import (
    IyawoVignette,
    format_triage_prompt,
    parse_triage_decision,
    score_iyawobench_predictions,
)


def _sample_vignettes() -> list[IyawoVignette]:
    return [
        IyawoVignette(
            vignette_id="IYW-0001",
            disease="Sepsis",
            expected_triage="REFER_NOW",
            expected_severity="Severe",
            patient_age=4,
            patient_age_unit="years",
            patient_sex="Female",
            patient_weight=14.0,
            temperature=39.6,
            heart_rate=150,
            respiratory_rate=44,
            systolic=75,
            diastolic=45,
            spo2=88,
            symptoms=["Fever", "Lethargy", "Unable to drink"],
            rdt_result="Negative",
            pregnant="No",
            notes="",
            guidelines=["WHO_IMCI_2014", "Surviving_Sepsis_2021"],
        ),
        IyawoVignette(
            vignette_id="IYW-0002",
            disease="Uncomplicated Malaria",
            expected_triage="TREAT_HERE",
            expected_severity="Uncomplicated",
            patient_age=22,
            patient_age_unit="years",
            patient_sex="Male",
            patient_weight=64.0,
            temperature=38.3,
            heart_rate=88,
            respiratory_rate=18,
            systolic=118,
            diastolic=74,
            spo2=98,
            symptoms=["Fever", "Headache"],
            rdt_result="Positive",
            pregnant="No",
            notes="",
            guidelines=["WHO_Malaria_Guidelines_2025"],
        ),
    ]


def test_parse_triage_decision() -> None:
    assert parse_triage_decision("Triage: REFER_NOW\nPatient is hypoxic.") == "REFER_NOW"
    assert parse_triage_decision("Recommend REFER TODAY due to persistent fever.") == "REFER_TODAY"
    assert parse_triage_decision("TREAT-HERE with oral ACT.") == "TREAT_HERE"
    assert parse_triage_decision("unclear") is None


def test_score_iyawobench_safety_and_accuracy() -> None:
    vigs = _sample_vignettes()
    prompt = format_triage_prompt(vigs[0])
    assert "REFER_NOW" in prompt and "SpO2 88%" in prompt

    # Perfect predictions -> accuracy 1.0, safety 1.0
    perfect = score_iyawobench_predictions(
        vigs, ["Triage: REFER_NOW", "Triage: TREAT_HERE"], model_id="m"
    )
    assert perfect.value == pytest.approx(1.0)
    assert perfect.extra_metrics["safety_score"] == pytest.approx(1.0)
    assert perfect.extra_metrics["critical_undertriage_count"] == 0

    # Downgrading REFER_NOW to TREAT_HERE drops safety_score to 0.0
    unsafe = score_iyawobench_predictions(
        vigs, ["Triage: TREAT_HERE", "Triage: TREAT_HERE"], model_id="m"
    )
    assert unsafe.value == pytest.approx(0.5)
    assert unsafe.extra_metrics["safety_score"] == pytest.approx(0.0)
    assert unsafe.extra_metrics["critical_undertriage_count"] == 1
