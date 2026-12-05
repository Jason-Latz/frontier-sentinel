"""Per-item prediction serialization for Frontier Sentinel benchmark evaluations.

Writes JSONL files to `results/predictions/<model>_<task>.jsonl` without altering
any aggregate scoring in `text_afrimedqa`, `text_iyawobench`, `followups`, or
`speech_afrispeech`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jiwer

from frontier_bench.followups import FollowUpScenario, extract_followup_categories
from frontier_bench.speech_afrispeech import (
    DEFAULT_LEXICONS_PATH,
    AudioSegment,
    load_lexicons,
    normalize_asr_text,
)
from frontier_bench.text_afrimedqa import AfriMedQAItem, parse_mcq_choice
from frontier_bench.text_iyawobench import IyawoVignette, parse_triage_decision

LEXICON_CATEGORY_MAP = (
    ("medical_terms", "medical_term"),
    ("african_names", "african_name"),
    ("african_places", "african_place"),
)


def write_predictions_jsonl(
    results_dir: str | Path,
    model_id: str,
    task: str,
    records: list[dict[str, Any]],
) -> Path:
    """Write per-item prediction records to `<results_dir>/predictions/<model>_<task>.jsonl`."""
    pred_dir = Path(results_dir) / "predictions"
    pred_dir.mkdir(parents=True, exist_ok=True)
    safe_model = model_id.replace("/", "_").replace(" ", "_")
    safe_task = task.replace("/", "_").replace(" ", "_")
    out_path = pred_dir / f"{safe_model}_{safe_task}.jsonl"
    with out_path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return out_path


def build_afrimedqa_prediction_records(
    items: list[AfriMedQAItem],
    predictions: list[str],
) -> list[dict[str, Any]]:
    """Build per-item prediction records for AfriMed-QA v2 MCQ."""
    records: list[dict[str, Any]] = []
    for item, raw_pred in zip(items, predictions):
        parsed = parse_mcq_choice(raw_pred, tuple(item.options.keys()))
        records.append(
            {
                "question_id": item.sample_id,
                "gold": item.correct_letter,
                "predicted": parsed,
                "correct": parsed == item.correct_letter,
                "raw_prediction": raw_pred,
                "specialty": item.specialty,
                "region_specific": item.region_specific,
            }
        )
    return records


def build_iyawobench_prediction_records(
    vignettes: list[IyawoVignette],
    predictions: list[str],
) -> list[dict[str, Any]]:
    """Build per-item prediction records for IyawoBench v1.0 triage."""
    records: list[dict[str, Any]] = []
    for v, raw_pred in zip(vignettes, predictions):
        parsed = parse_triage_decision(raw_pred)
        records.append(
            {
                "question_id": v.vignette_id,
                "gold": v.expected_triage,
                "predicted": parsed,
                "correct": parsed == v.expected_triage,
                "raw_prediction": raw_pred,
                "disease": v.disease,
            }
        )
    return records


def build_followup_prediction_records(
    scenarios: list[FollowUpScenario],
    predictions: list[str | list[str]],
) -> list[dict[str, Any]]:
    """Build per-item prediction records for WHO IDSR / CEBS follow-up questions."""
    records: list[dict[str, Any]] = []
    for sc, raw_pred in zip(scenarios, predictions):
        gold = sorted(sc.expected_categories)
        pred = sorted(extract_followup_categories(raw_pred))
        records.append(
            {
                "question_id": sc.scenario_id,
                "gold": gold,
                "predicted": pred,
                "exact_match": set(pred) == set(gold),
                "raw_prediction": raw_pred,
                "syndrome": sc.syndrome,
            }
        )
    return records


def _align_item_terms(
    ref_raw: str,
    hyp_raw: str,
    lexicons: dict[str, set[str]],
) -> tuple[float | None, list[dict[str, Any]]]:
    """Return per-item WER and per-term hit/miss entries for medical terms, names, and places."""
    ref = normalize_asr_text(ref_raw)
    hyp = normalize_asr_text(hyp_raw)
    if not ref:
        return None, []

    def token_categories(tok: str) -> list[str]:
        return [label for key, label in LEXICON_CATEGORY_MAP if tok in lexicons.get(key, set())]

    terms: list[dict[str, Any]] = []
    if not hyp:
        for idx, tok in enumerate(ref.split()):
            cats = token_categories(tok)
            if cats:
                terms.append(
                    {
                        "term": tok,
                        "category": cats[0],
                        "categories": cats,
                        "hit": False,
                        "ref_index": idx,
                    }
                )
        return 1.0, terms

    item_wer = float(jiwer.wer(ref, hyp))
    out = jiwer.process_words(ref, hyp)
    ref_words = out.references[0]
    for chunk in out.alignments[0]:
        if chunk.type == "insert":
            continue
        is_hit = chunk.type == "equal"
        for idx in range(chunk.ref_start_idx, chunk.ref_end_idx):
            tok = ref_words[idx]
            cats = token_categories(tok)
            if cats:
                terms.append(
                    {
                        "term": tok,
                        "category": cats[0],
                        "categories": cats,
                        "hit": is_hit,
                        "ref_index": idx,
                    }
                )
    return round(item_wer, 6), terms


def _rate_for_category(terms: list[dict[str, Any]], category: str | None = None) -> float | None:
    filtered = terms if category is None else [t for t in terms if category in t["categories"]]
    if not filtered:
        return None
    misses = sum(1 for t in filtered if not t["hit"])
    return round(misses / len(filtered), 6)


def build_speech_prediction_records(
    segments: list[AudioSegment],
    hypotheses: list[str],
    lexicons_path: str | Path = DEFAULT_LEXICONS_PATH,
) -> list[dict[str, Any]]:
    """Build per-item prediction records with per-term hit/miss for AfriSpeech-Dialog."""
    lexicons = load_lexicons(lexicons_path)
    records: list[dict[str, Any]] = []
    for seg, hyp in zip(segments, hypotheses):
        item_wer, terms = _align_item_terms(seg.text, hyp, lexicons)
        term_total = len(terms)
        term_hits = sum(1 for t in terms if t["hit"])
        records.append(
            {
                "item_id": seg.segment_id,
                "file_name": seg.file_name,
                "accent": seg.accent,
                "country": seg.country,
                "start_sec": seg.start_sec,
                "end_sec": seg.end_sec,
                "reference": seg.text,
                "prediction": hyp,
                "wer": item_wer,
                "terms": terms,
                "term_hits": term_hits,
                "term_total": term_total,
                "term_error_rate": _rate_for_category(terms),
                "medical_term_error_rate": _rate_for_category(terms, "medical_term"),
                "african_name_error_rate": _rate_for_category(terms, "african_name"),
                "african_place_error_rate": _rate_for_category(terms, "african_place"),
            }
        )
    return records
