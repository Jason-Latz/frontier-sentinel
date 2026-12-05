"""Unit tests for Task 4: AfriSpeech-Dialog timestamp parsing, splitting, and WER + entity TER."""

from __future__ import annotations

import pytest

from frontier_bench.speech_afrispeech import (
    pack_turns_into_segments,
    parse_mm_ss_cs,
    parse_timestamped_turns,
    score_afrispeech_predictions,
)


def test_parse_mm_ss_cs() -> None:
    assert parse_mm_ss_cs("00:05:98") == pytest.approx(5.98)
    assert parse_mm_ss_cs("01:02:50") == pytest.approx(62.50)
    assert parse_mm_ss_cs("00:03:100") == pytest.approx(4.00)
    assert parse_mm_ss_cs("not a ts") is None


def test_parse_turns_and_pack_under_28s() -> None:
    transcript = (
        "00:00:00\n"
        "[Speaker 1]: Good afternoon Mr Ade what brought you here\n"
        "00:04:00\n\n"
        "00:05:00\n"
        "[Speaker 2]: Doctor I have malaria fever and rectal bleeding from Kogi\n"
        "00:12:00\n\n"
        "00:35:00\n"
        "[Speaker 1]: Have you taken paracetamol or visited a clinic in Lagos\n"
        "00:44:00\n"
    )
    turns = parse_timestamped_turns(transcript, total_duration=50.0)
    assert len(turns) == 3
    segs = pack_turns_into_segments("data/sample.wav", "Hausa", "NG", turns, max_segment_sec=28.0)
    assert len(segs) == 2
    assert all((s.end_sec - s.start_sec) <= 28.0 for s in segs)
    assert "Ade" in segs[0].text and "Kogi" in segs[0].text


def test_wer_and_entity_error_rates() -> None:
    refs = [
        "Good afternoon Mr Ade from Kogi with malaria fever and paracetamol",
        "Chidinma in Lagos has severe pneumonia and cough",
    ]
    # Misrecognize Ade -> Eddie, Kogi -> Corgi, malaria -> mall area, keep everything else right
    hyps = [
        "Good afternoon Mr Eddie from Corgi with mall area fever and paracetamol",
        "Chidinma in Lagos has severe pneumonia and cough",
    ]
    res = score_afrispeech_predictions(refs, hyps, model_id="medgemma-2-e4b-stock")
    assert res.task == "afrispeech_dialog_medical"
    assert res.metric == "wer"
    assert res.value > 0.0
    # Names: Ade (missed), Chidinma (correct) -> 0.5
    assert res.extra_metrics["african_name_occurrences"] == 2
    assert res.extra_metrics["african_name_error_rate"] == pytest.approx(0.5)
    # Places: Kogi (missed), Lagos (correct) -> 0.5
    assert res.extra_metrics["african_place_occurrences"] == 2
    assert res.extra_metrics["african_place_error_rate"] == pytest.approx(0.5)
    # Medical terms: malaria (missed), fever, paracetamol, pneumonia, cough (4 correct) -> 1/5 = 0.2
    assert res.extra_metrics["medical_term_occurrences"] == 5
    assert res.medical_term_error_rate == pytest.approx(0.2)
