"""Unit tests for benchmark chart generation and Modal script integrity/leakage guards."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from frontier_bench.plot import plot_from_results_dir
from frontier_bench.schema import BenchmarkResult, assert_no_test_leakage

BENCH_ROOT = Path(__file__).resolve().parents[1]


def test_plot_generates_valid_png(tmp_path: Path) -> None:
    sample_results = [
        BenchmarkResult("medgemma-2-e4b-stock", "afrimedqa_v2_mcq", "accuracy", 0.68, 722, "test", "ok"),
        BenchmarkResult("medgemma-2-e4b-tuned", "afrimedqa_v2_mcq", "accuracy", 0.74, 722, "test", "ok"),
        BenchmarkResult("medgemma-2-e4b-stock", "iyawobench_v1_triage", "accuracy", 0.61, 200, "test", "ok"),
        BenchmarkResult("medgemma-2-e4b-tuned", "iyawobench_v1_triage", "accuracy", 0.69, 200, "test", "ok"),
        BenchmarkResult("medgemma-2-e4b-stock", "who_idsr_followups", "f1", 0.58, 25, "test", "ok"),
        BenchmarkResult("medgemma-2-e4b-tuned", "who_idsr_followups", "f1", 0.84, 25, "test", "ok"),
        BenchmarkResult(
            "whisper-large-v3",
            "afrispeech_dialog_medical",
            "wer",
            0.29,
            61,
            "test",
            "ok",
            medical_term_error_rate=0.33,
        ),
        BenchmarkResult(
            "medgemma-2-e4b-stock",
            "afrispeech_dialog_medical",
            "wer",
            0.34,
            61,
            "test",
            "ok",
            medical_term_error_rate=0.38,
        ),
        BenchmarkResult(
            "medgemma-2-e4b-tuned",
            "afrispeech_dialog_medical",
            "wer",
            0.22,
            61,
            "test",
            "ok",
            medical_term_error_rate=0.21,
        ),
    ]
    for r in sample_results:
        r.write(tmp_path)

    out_png = plot_from_results_dir(tmp_path)
    assert out_png.exists()
    header = out_png.read_bytes()[:8]
    assert header == b"\x89PNG\r\n\x1a\n"


def test_modal_scripts_valid_syntax_and_no_em_dash() -> None:
    modal_dir = BENCH_ROOT / "modal_scripts"
    scripts = sorted(modal_dir.glob("*.py"))
    assert len(scripts) >= 4
    for path in scripts:
        src = path.read_text(encoding="utf-8")
        ast.parse(src, filename=str(path))
        assert "\u2014" not in src, f"Em dash found in {path}"


def test_leakage_guard_catches_overlap() -> None:
    # Disjoint passes
    assert_no_test_leakage({"a1"}, {"a2"}, {"f1"}, {"f2"}, {"s1.wav"}, {"s2.wav"}, {"IYW-1"})

    # Overlap raises RuntimeError
    with pytest.raises(RuntimeError, match="LEAKAGE DETECTED"):
        assert_no_test_leakage({"a1", "a2"}, {"a2"}, {"f1"}, {"f2"}, {"s1.wav"}, {"s2.wav"}, {"IYW-1"})
    with pytest.raises(RuntimeError, match="LEAKAGE DETECTED"):
        assert_no_test_leakage({"IYW-1"}, {"a2"}, {"f1"}, {"f2"}, {"s1.wav"}, {"s2.wav"}, {"IYW-1"})
    with pytest.raises(RuntimeError, match="LEAKAGE DETECTED"):
        assert_no_test_leakage({"a1"}, {"a2"}, {"f1"}, {"f2"}, {"s1.wav"}, {"s1.wav"}, {"IYW-1"})
