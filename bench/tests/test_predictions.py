"""Unit tests for per-item prediction serialization and Modal eval CLI compatibility."""

from __future__ import annotations

import ast
import json
from pathlib import Path

from frontier_bench.followups import FollowUpScenario
from frontier_bench.predictions import (
    build_afrimedqa_prediction_records,
    build_followup_prediction_records,
    build_iyawobench_prediction_records,
    build_speech_prediction_records,
    write_predictions_jsonl,
)
from frontier_bench.speech_afrispeech import AudioSegment, score_afrispeech_predictions
from frontier_bench.text_afrimedqa import AfriMedQAItem
from frontier_bench.text_iyawobench import IyawoVignette

BENCH_ROOT = Path(__file__).resolve().parents[1]


def test_speech_prediction_records_and_jsonl(tmp_path: Path) -> None:
    segs = [
        AudioSegment(
            segment_id="conv01_s000",
            file_name="audio/conv01.wav",
            accent="Yoruba",
            country="NG",
            start_sec=0.0,
            end_sec=12.4,
            text="Amina came from Kano with malaria fever and took paracetamol.",
        ),
        AudioSegment(
            segment_id="conv01_s001",
            file_name="audio/conv01.wav",
            accent="Yoruba",
            country="NG",
            start_sec=12.4,
            end_sec=20.0,
            text="Patient has typhoid and cough in Lagos.",
        ),
    ]
    hyps = [
        "Amira came from Canoe with malaria fever and took para set a mall.",
        "",
    ]

    records = build_speech_prediction_records(segs, hyps)
    assert len(records) == 2

    rec0 = records[0]
    assert rec0["item_id"] == "conv01_s000"
    assert rec0["reference"] == segs[0].text
    assert rec0["prediction"] == hyps[0]
    by_term = {t["term"]: t for t in rec0["terms"]}
    assert by_term["amina"]["category"] == "african_name"
    assert by_term["amina"]["hit"] is False
    assert by_term["kano"]["category"] == "african_place"
    assert by_term["kano"]["hit"] is False
    assert by_term["malaria"]["category"] == "medical_term"
    assert by_term["malaria"]["hit"] is True
    assert by_term["fever"]["hit"] is True
    assert by_term["paracetamol"]["hit"] is False

    # Empty hypothesis marks all lexicon terms as misses
    rec1 = records[1]
    assert rec1["wer"] == 1.0
    assert rec1["term_total"] >= 3
    assert rec1["term_hits"] == 0
    assert rec1["term_error_rate"] == 1.0

    # Aggregate counts from per-item records match score_afrispeech_predictions
    agg = score_afrispeech_predictions(
        [s.text for s in segs], hyps, model_id="medgemma-2-e4b-stock"
    )
    med_terms = [t for r in records for t in r["terms"] if "medical_term" in t["categories"]]
    assert len(med_terms) == agg.extra_metrics["medical_term_occurrences"]
    assert sum(1 for t in med_terms if not t["hit"]) == agg.extra_metrics["medical_term_errors"]

    out_path = write_predictions_jsonl(
        tmp_path, "medgemma-2-e4b-stock", "afrispeech_dialog_medical", records
    )
    assert out_path == tmp_path / "predictions" / "medgemma-2-e4b-stock_afrispeech_dialog_medical.jsonl"
    lines = [json.loads(ln) for ln in out_path.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 2
    assert lines[0]["item_id"] == "conv01_s000"


def test_text_task_prediction_records(tmp_path: Path) -> None:
    mcq_items = [
        AfriMedQAItem(
            sample_id="q-001",
            question="First-line treatment for uncomplicated P. falciparum malaria?",
            options={"A": "Chloroquine", "B": "Artemether-lumefantrine", "C": "Amoxicillin"},
            correct_letter="B",
            correct_option_key="option2",
            answer_rationale="ACT is first-line.",
            specialty="Infectious Disease",
            country="Nigeria",
            region_specific=True,
            tier="expert",
            original_split="test",
        )
    ]
    mcq_recs = build_afrimedqa_prediction_records(mcq_items, ["Answer: B"])
    assert mcq_recs[0]["question_id"] == "q-001"
    assert mcq_recs[0]["gold"] == "B"
    assert mcq_recs[0]["predicted"] == "B"
    assert mcq_recs[0]["correct"] is True

    vignettes = [
        IyawoVignette(
            vignette_id="IYW-001",
            disease="Severe Malaria",
            expected_triage="REFER_NOW",
            expected_severity="severe",
            patient_age=4,
            patient_age_unit="years",
            patient_sex="M",
            patient_weight=15.0,
            temperature=39.6,
            heart_rate=140,
            respiratory_rate=44,
            systolic=85,
            diastolic=55,
            spo2=91,
            symptoms=["convulsions", "unable to drink"],
            rdt_result="Positive",
            pregnant="No",
            notes="",
            guidelines=["WHO IMCI"],
        )
    ]
    iyawo_recs = build_iyawobench_prediction_records(vignettes, ["Triage: REFER_TODAY"])
    assert iyawo_recs[0]["question_id"] == "IYW-001"
    assert iyawo_recs[0]["gold"] == "REFER_NOW"
    assert iyawo_recs[0]["predicted"] == "REFER_TODAY"
    assert iyawo_recs[0]["correct"] is False

    scenarios = [
        FollowUpScenario(
            scenario_id="fu-001",
            split="test",
            syndrome="hemorrhagic_fever",
            report="Adult with high fever and bleeding gums for 3 days.",
            expected_categories=("household_illness", "funerals"),
            rule_rationale="Check contacts and funerals.",
        )
    ]
    fu_recs = build_followup_prediction_records(
        scenarios,
        ['{"follow_up_questions": ["Is anyone else sick at home?", "Any recent funerals?"]}'],
    )
    assert fu_recs[0]["question_id"] == "fu-001"
    assert fu_recs[0]["gold"] == ["funerals", "household_illness"]
    assert fu_recs[0]["predicted"] == ["funerals", "household_illness"]
    assert fu_recs[0]["exact_match"] is True

    path = write_predictions_jsonl(tmp_path, "medgemma-2-e4b-tuned", "afrimedqa_v2_mcq", mcq_recs)
    assert path.exists()


def test_modal_eval_cli_flags_unchanged() -> None:
    # Entrypoints have unique names so scripts can import each other on one Modal app.
    def get_main_args(rel_path: str, name: str = "main") -> list[str]:
        tree = ast.parse((BENCH_ROOT / rel_path).read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == name:
                return [arg.arg for arg in node.args.args]
        raise AssertionError(f"{name}() not found in {rel_path}")

    assert get_main_args("modal_scripts/eval_stock.py") == [
        "tasks",
        "smoke_test",
        "include_whisper",
        "results_dir",
    ]
    assert get_main_args("modal_scripts/eval_tuned.py", "eval_tuned_main") == [
        "tasks",
        "smoke_test",
        "adapter_path",
        "results_dir",
    ]
