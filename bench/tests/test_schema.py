"""Unit tests for Contract 3 benchmark result schema."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from frontier_bench.schema import BenchmarkResult, load_results_dir, validate_result_dict


def test_benchmark_result_write_and_reload(tmp_path: Path) -> None:
    res = BenchmarkResult(
        model_id="medgemma-2-e4b-stock",
        task="afrispeech_dialog_medical",
        metric="wer",
        value=0.245,
        medical_term_error_rate=0.312,
        n_items=61,
        split="test",
        notes="Whole-conversation held-out split.",
    )
    written = res.write(tmp_path)
    assert written.name == "medgemma-2-e4b-stock_afrispeech_dialog_medical.json"

    raw = json.loads(written.read_text(encoding="utf-8"))
    validate_result_dict(raw)
    assert raw["medical_term_error_rate"] == 0.312

    loaded = load_results_dir(tmp_path)
    assert len(loaded) == 1
    assert loaded[0].model_id == "medgemma-2-e4b-stock"
    assert loaded[0].value == pytest.approx(0.245)


def test_validate_result_rejects_missing_keys() -> None:
    with pytest.raises(ValueError, match="Missing required Contract 3 keys"):
        validate_result_dict({"model_id": "x"})
