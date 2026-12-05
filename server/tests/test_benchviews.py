"""Tests for /compare and /benchmark routes and real-vs-fixture data loading."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from sentinel.app import create_app
from sentinel.geo import DASHBOARD_DIR


def test_compare_and_benchmark_pages_and_fixture_fallback(tmp_path: Path):
    # Empty results_dir triggers fixture fallback
    client = TestClient(create_app(results_dir=tmp_path))

    r_cmp = client.get("/compare")
    assert r_cmp.status_code == 200
    assert "Hear the Difference" in r_cmp.text

    r_bench = client.get("/benchmark")
    assert r_bench.status_code == 200
    assert "Better at African Clinical Speech" in r_bench.text

    cmp_data = client.get("/api/compare").json()
    assert cmp_data["source"] == "fixture"
    assert cmp_data["fixture_notice"]
    assert len(cmp_data["clips"]) >= 3
    # Default clip must be the one with the biggest stock-vs-tuned gap
    max_gap = max(c["stock_vs_tuned_gap"] for c in cmp_data["clips"])
    default_clip = next(c for c in cmp_data["clips"] if c["item_id"] == cmp_data["default_clip_id"])
    assert default_clip["stock_vs_tuned_gap"] == max_gap

    bench_data = client.get("/api/benchmark").json()
    assert bench_data["source"] == "fixture"
    assert bench_data["fixture_notice"]
    tasks = {r["task"] for r in bench_data["results"]}
    assert tasks == {
        "afrispeech_dialog_medical",
        "afrimedqa_v2_mcq",
        "iyawobench_v1_triage",
        "who_idsr_followups",
    }
    models = {r["model_id"] for r in bench_data["results"]}
    assert {"whisper-large-v3", "medgemma-2-e4b-stock", "medgemma-2-e4b-tuned"} <= models


def test_real_results_and_predictions_override_fixtures(tmp_path: Path):
    pred_dir = tmp_path / "predictions"
    pred_dir.mkdir(parents=True)

    stock_rows = [
        {
            "item_id": "clip_small",
            "file_name": "data/a.wav",
            "accent": "Hausa",
            "country": "NG",
            "start_sec": 0.0,
            "end_sec": 8.0,
            "reference": "Patient has malaria in Kano.",
            "prediction": "Patient has malaria in Kano.",
            "wer": 0.0,
            "terms": [
                {"term": "malaria", "category": "medical_term", "categories": ["medical_term"], "hit": True, "ref_index": 2},
                {"term": "kano", "category": "african_place", "categories": ["african_place"], "hit": True, "ref_index": 4},
            ],
            "term_hits": 2,
            "term_total": 2,
            "term_error_rate": 0.0,
        },
        {
            "item_id": "clip_big_gap",
            "file_name": "data/b.wav",
            "accent": "Yoruba",
            "country": "NG",
            "start_sec": 10.0,
            "end_sec": 22.0,
            "reference": "Amina took paracetamol in Kogi.",
            "prediction": "Amira took para in Corgi.",
            "wer": 0.6,
            "terms": [
                {"term": "amina", "category": "african_name", "categories": ["african_name"], "hit": False, "ref_index": 0},
                {"term": "paracetamol", "category": "medical_term", "categories": ["medical_term"], "hit": False, "ref_index": 2},
                {"term": "kogi", "category": "african_place", "categories": ["african_place"], "hit": False, "ref_index": 4},
            ],
            "term_hits": 0,
            "term_total": 3,
            "term_error_rate": 1.0,
        },
    ]
    tuned_rows = [
        dict(stock_rows[0]),
        {
            **stock_rows[1],
            "prediction": "Amina took paracetamol in Kogi.",
            "wer": 0.0,
            "terms": [
                {"term": "amina", "category": "african_name", "categories": ["african_name"], "hit": True, "ref_index": 0},
                {"term": "paracetamol", "category": "medical_term", "categories": ["medical_term"], "hit": True, "ref_index": 2},
                {"term": "kogi", "category": "african_place", "categories": ["african_place"], "hit": True, "ref_index": 4},
            ],
            "term_hits": 3,
            "term_total": 3,
            "term_error_rate": 0.0,
        },
    ]
    (pred_dir / "medgemma-2-e4b-stock_afrispeech_dialog_medical.jsonl").write_text(
        "\n".join(json.dumps(r) for r in stock_rows) + "\n", encoding="utf-8"
    )
    (pred_dir / "medgemma-2-e4b-tuned_afrispeech_dialog_medical.jsonl").write_text(
        "\n".join(json.dumps(r) for r in tuned_rows) + "\n", encoding="utf-8"
    )

    real_agg = {
        "model_id": "medgemma-2-e4b-tuned",
        "task": "afrispeech_dialog_medical",
        "metric": "wer",
        "value": 0.18,
        "medical_term_error_rate": 0.15,
        "n_items": 61,
        "split": "test",
        "notes": "real run",
    }
    (tmp_path / "medgemma-2-e4b-tuned_afrispeech_dialog_medical.json").write_text(
        json.dumps(real_agg), encoding="utf-8"
    )

    client = TestClient(create_app(results_dir=tmp_path))

    cmp_data = client.get("/api/compare").json()
    assert cmp_data["source"] == "real"
    assert cmp_data["fixture_notice"] is None
    assert cmp_data["default_clip_id"] == "clip_big_gap"
    assert cmp_data["clips"][0]["stock_vs_tuned_gap"] == 1.0

    bench_data = client.get("/api/benchmark").json()
    assert bench_data["source"] == "real"
    assert len(bench_data["results"]) == 1
    assert bench_data["results"][0]["value"] == 0.18


def test_no_em_dash_in_new_views():
    for name in ("compare.html", "benchmark.html"):
        text = (DASHBOARD_DIR / name).read_text(encoding="utf-8")
        assert "\u2014" not in text, f"Em dash found in {name}"
