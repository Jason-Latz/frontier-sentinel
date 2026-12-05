"""Task 1: AfriMed-QA v2 loader, MedGemma 1 overlap removal, clean splits, and MCQ scorer.

MedGemma 1 technical report (arXiv:2507.05201, Table 1 and Section 2.1.1) reports using
1,003 AfriMed-QA examples from the official train split during distillation and RL.
In AfriMed-QA v2 (afri_med_qa_15k_v2.4_phase_2_15275.csv, 15,275 rows), the `split == 'train'`
partition contains 8,366 crowdsourced consumer queries (without correct_answer labels),
877 crowdsourced SAQs, and 129 crowdsourced MCQs (877 + 129 = 1,006 non-consumer-query
train examples, matching the 1,003 pool after minor filtering).

To prevent train/test contamination from both MedGemma 1's training pool and our own LoRA
fine-tuning:
1. Every row in `split == 'train'` (all 9,372 rows, including all 1,006 crowdsourced SAQ/MCQ)
   is excluded from evaluation.
2. Any candidate test MCQ whose normalized question text or 5-gram shingle Jaccard similarity
   (>= 0.6) matches any `split == 'train'` item is removed.
3. Internal duplicates among expert single-answer MCQs are removed.
4. Remaining clean expert single-answer MCQs are stratified-split (80/20 by specialty and
   region_specific) into disjoint LoRA `train` and held-out `test` splits, with hard
   assertions verifying zero ID or text overlap.
"""

from __future__ import annotations

import ast
import csv
import json
import logging
import os
import random
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import requests

from frontier_bench.schema import BenchmarkResult

GATED_HF_REPO = "intronhealth/afrimedqa_v2"
PUBLIC_CSV_URL = (
    "https://huggingface.co/datasets/afrimedqa/afrimedqa_v2/"
    "resolve/main/afri_med_qa_15k_v2.4_phase_2_15275.csv"
)
OPTION_LETTERS = ("A", "B", "C", "D", "E")


@dataclass(frozen=True)
class AfriMedQAItem:
    sample_id: str
    question: str
    options: dict[str, str]  # {"A": "...", "B": "...", ...}
    correct_letter: str
    correct_option_key: str
    answer_rationale: str
    specialty: str
    country: str
    region_specific: bool
    tier: str
    original_split: str


@dataclass
class AfriMedQASplits:
    train: list[AfriMedQAItem]
    test: list[AfriMedQAItem]
    audit: dict[str, Any]

    def save_jsonl(self, out_dir: str | Path) -> tuple[Path, Path, Path]:
        target = Path(out_dir)
        target.mkdir(parents=True, exist_ok=True)
        train_path = target / "afrimedqa_train.jsonl"
        test_path = target / "afrimedqa_test.jsonl"
        audit_path = target / "afrimedqa_split_audit.json"
        with train_path.open("w", encoding="utf-8") as f:
            for item in self.train:
                f.write(json.dumps(asdict(item), ensure_ascii=False) + "\n")
        with test_path.open("w", encoding="utf-8") as f:
            for item in self.test:
                f.write(json.dumps(asdict(item), ensure_ascii=False) + "\n")
        audit_path.write_text(json.dumps(self.audit, indent=2) + "\n", encoding="utf-8")
        return train_path, test_path, audit_path


def normalize_text(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def word_shingles(text: str, k: int = 5) -> set[tuple[str, ...]]:
    tokens = normalize_text(text).split()
    if len(tokens) < k:
        return {tuple(tokens)} if tokens else set()
    return {tuple(tokens[i : i + k]) for i in range(len(tokens) - k + 1)}


def jaccard_similarity(a: set[Any], b: set[Any]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if inter == 0:
        return 0.0
    return inter / len(a | b)


def parse_answer_options(raw: str) -> dict[str, str]:
    if not raw or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        try:
            parsed = ast.literal_eval(raw)
        except (ValueError, SyntaxError):
            return {}
    if not isinstance(parsed, dict):
        return {}
    return {str(k).strip(): str(v).strip() for k, v in parsed.items() if str(v).strip()}


def load_afrimedqa_raw(
    cache_dir: str | Path = Path(".cache/afrimedqa"),
    local_csv: str | Path | None = None,
    hf_token: str | None = None,
) -> tuple[list[dict[str, str]], str]:
    """Load raw AfriMed-QA v2 rows.

    Order of preference:
    1. Explicit `local_csv` path if provided and exists.
    2. Gated canonical Hugging Face dataset `intronhealth/afrimedqa_v2` if HF_TOKEN is set.
    3. Cached or freshly downloaded public ungated mirror CSV (`afrimedqa/afrimedqa_v2`,
       identical 15,275 rows, CC-BY-SA-4.0).
    """
    if local_csv is not None:
        csv_path = Path(local_csv)
        if not csv_path.exists():
            raise FileNotFoundError(f"AfriMed-QA CSV not found at {csv_path}")
        return _read_csv_rows(csv_path), f"local:{csv_path}"

    token = hf_token or os.environ.get("HF_TOKEN")
    if token:
        try:
            from datasets import load_dataset

            ds = load_dataset(GATED_HF_REPO, split="train", token=token)
            rows = [{k: ("" if v is None else str(v)) for k, v in row.items()} for row in ds]
            return rows, f"hf:{GATED_HF_REPO}"
        except (OSError, RuntimeError, ValueError) as exc:
            logging.getLogger(__name__).warning(
                "Falling back from gated %s to public mirror CSV: %s", GATED_HF_REPO, exc
            )

    cache_path = Path(cache_dir)
    cache_path.mkdir(parents=True, exist_ok=True)
    cached_csv = cache_path / "afri_med_qa_15k_v2.4_phase_2_15275.csv"
    if not cached_csv.exists():
        resp = requests.get(PUBLIC_CSV_URL, timeout=60)
        resp.raise_for_status()
        cached_csv.write_bytes(resp.content)
    return _read_csv_rows(cached_csv), f"hf_public_mirror:{PUBLIC_CSV_URL}"


def _read_csv_rows(csv_path: Path) -> list[dict[str, str]]:
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def build_clean_afrimedqa_splits(
    rows: list[dict[str, str]],
    test_fraction: float = 0.2,
    seed: int = 42,
    jaccard_threshold: float = 0.6,
    source: str = "unknown",
) -> AfriMedQASplits:
    """Remove MedGemma 1 overlap, deduplicate, and build disjoint train/test MCQ splits."""
    train_pool_rows = [r for r in rows if (r.get("split") or "").strip().lower() == "train"]
    train_pool_non_cq = [
        r for r in train_pool_rows if (r.get("question_type") or "").strip().lower() != "consumer_queries"
    ]
    train_pool_ids = {r.get("sample_id", "").strip() for r in train_pool_rows if r.get("sample_id")}
    train_pool_norm_texts = {
        normalize_text(r.get("question_clean") or r.get("question") or "")
        for r in train_pool_rows
    }
    train_pool_norm_texts.discard("")

    # Build inverted index on 5-word shingles of non-CQ train rows (1,006 items) for fast near-dup check
    shingle_to_pool_idx: dict[tuple[str, ...], list[int]] = defaultdict(list)
    pool_shingles: list[set[tuple[str, ...]]] = []
    for idx, r in enumerate(train_pool_non_cq):
        s = word_shingles(r.get("question_clean") or r.get("question") or "", k=5)
        pool_shingles.append(s)
        for sh in s:
            shingle_to_pool_idx[sh].append(idx)

    candidates: list[AfriMedQAItem] = []
    seen_norm: set[str] = set()
    removed_multi_answer = 0
    removed_invalid_options = 0
    removed_train_overlap = 0
    removed_near_dup_train = 0
    removed_internal_dup = 0

    for r in rows:
        if (r.get("split") or "").strip().lower() != "test":
            continue
        if (r.get("question_type") or "").strip().lower() != "mcq":
            continue
        if (r.get("tier") or "").strip().lower() != "expert":
            continue

        correct_raw = (r.get("correct_answer") or "").strip()
        if not correct_raw or "," in correct_raw:
            removed_multi_answer += 1
            continue

        opts_raw = parse_answer_options(r.get("answer_options") or "")
        if len(opts_raw) < 2 or correct_raw not in opts_raw:
            removed_invalid_options += 1
            continue

        question_text = (r.get("question_clean") or r.get("question") or "").strip()
        norm_q = normalize_text(question_text)
        if not norm_q:
            removed_invalid_options += 1
            continue

        if norm_q in train_pool_norm_texts:
            removed_train_overlap += 1
            continue

        cand_shingles = word_shingles(question_text, k=5)
        candidate_hits: set[int] = set()
        for sh in cand_shingles:
            for pool_idx in shingle_to_pool_idx.get(sh, ()):
                candidate_hits.add(pool_idx)
        is_near_dup = any(
            jaccard_similarity(cand_shingles, pool_shingles[pidx]) >= jaccard_threshold
            for pidx in candidate_hits
        )
        if is_near_dup:
            removed_near_dup_train += 1
            continue

        if norm_q in seen_norm:
            removed_internal_dup += 1
            continue
        seen_norm.add(norm_q)

        # Map option1..option5 to A..E in canonical sorted order
        sorted_keys = sorted(opts_raw.keys())
        if len(sorted_keys) > len(OPTION_LETTERS):
            removed_invalid_options += 1
            continue
        letter_options: dict[str, str] = {}
        correct_letter = ""
        for idx, opt_key in enumerate(sorted_keys):
            letter = OPTION_LETTERS[idx]
            letter_options[letter] = opts_raw[opt_key]
            if opt_key == correct_raw:
                correct_letter = letter
        if not correct_letter:
            removed_invalid_options += 1
            continue

        candidates.append(
            AfriMedQAItem(
                sample_id=(r.get("sample_id") or "").strip(),
                question=question_text,
                options=letter_options,
                correct_letter=correct_letter,
                correct_option_key=correct_raw,
                answer_rationale=(r.get("answer_rationale") or "").strip(),
                specialty=(r.get("specialty") or "Unknown").strip() or "Unknown",
                country=(r.get("country") or "Unknown").strip() or "Unknown",
                region_specific=(r.get("region_specific") or "").strip().lower() == "yes",
                tier=(r.get("tier") or "").strip(),
                original_split=(r.get("split") or "").strip(),
            )
        )

    # Stratified deterministic split by (specialty, region_specific)
    rng = random.Random(seed)
    strata: dict[tuple[str, bool], list[AfriMedQAItem]] = defaultdict(list)
    for item in sorted(candidates, key=lambda x: x.sample_id):
        strata[(item.specialty, item.region_specific)].append(item)

    train_items: list[AfriMedQAItem] = []
    test_items: list[AfriMedQAItem] = []
    for key in sorted(strata.keys()):
        bucket = list(strata[key])
        rng.shuffle(bucket)
        n_test = max(1, round(len(bucket) * test_fraction)) if len(bucket) >= 2 else 0
        test_items.extend(bucket[:n_test])
        train_items.extend(bucket[n_test:])

    # Drop held-out items that near-duplicate any LoRA train item (paraphrases across the split).
    train_shingle_index: dict[Any, list[set[Any]]] = defaultdict(list)
    for x in train_items:
        sh = word_shingles(x.question, k=5)
        for g in sh:
            train_shingle_index[g].append(sh)
    kept_test: list[AfriMedQAItem] = []
    removed_near_dup_cross_split = 0
    for x in test_items:
        sh = word_shingles(x.question, k=5)
        hits = {id(t): t for g in sh for t in train_shingle_index.get(g, ())}
        if any(jaccard_similarity(sh, t) >= jaccard_threshold for t in hits.values()):
            removed_near_dup_cross_split += 1
            continue
        kept_test.append(x)
    test_items = kept_test

    # Hard zero-overlap assertions
    train_ids = {x.sample_id for x in train_items}
    test_ids = {x.sample_id for x in test_items}
    train_norms = {normalize_text(x.question) for x in train_items}
    test_norms = {normalize_text(x.question) for x in test_items}

    assert train_ids.isdisjoint(test_ids), "Train and test sample_ids overlap!"
    assert train_norms.isdisjoint(test_norms), "Train and test normalized questions overlap!"
    assert train_pool_ids.isdisjoint(test_ids), "MedGemma 1 train pool overlaps with held-out test!"
    assert train_pool_norm_texts.isdisjoint(test_norms), (
        "MedGemma 1 train pool text overlaps with held-out test!"
    )

    audit = {
        "source": source,
        "total_raw_rows": len(rows),
        "medgemma1_excluded_train_split_rows": len(train_pool_rows),
        "medgemma1_excluded_non_cq_train_rows": len(train_pool_non_cq),
        "removed_multi_answer_mcq": removed_multi_answer,
        "removed_invalid_options": removed_invalid_options,
        "removed_exact_overlap_with_official_train": removed_train_overlap,
        "removed_near_dup_with_official_train": removed_near_dup_train,
        "removed_internal_duplicates": removed_internal_dup,
        "removed_test_near_dup_of_lora_train": removed_near_dup_cross_split,
        "clean_expert_single_answer_mcq_total": len(candidates),
        "lora_train_count": len(train_items),
        "heldout_test_count": len(test_items),
        "lora_train_region_specific_count": sum(1 for x in train_items if x.region_specific),
        "heldout_test_region_specific_count": sum(1 for x in test_items if x.region_specific),
        "seed": seed,
        "test_fraction": test_fraction,
        "jaccard_threshold": jaccard_threshold,
        "overlap_checks_passed": True,
        "contamination_method": (
            "Excluded all 9,372 official split=='train' rows (including the 1,006 crowdsourced "
            "SAQ+MCQ rows corresponding to MedGemma 1's 1,003 training examples in arXiv:2507.05201), "
            "plus exact and 5-gram Jaccard >= 0.6 near-duplicates against official train, "
            "then stratified-split clean expert single-answer MCQs 80/20 with verified zero overlap."
        ),
    }
    return AfriMedQASplits(train=train_items, test=test_items, audit=audit)


def format_mcq_prompt(item: AfriMedQAItem) -> str:
    """Format an AfriMed-QA MCQ item for MedGemma 2 E4B evaluation or fine-tuning."""
    lines = [
        "You are a clinical assistant supporting health workers in sub-Saharan Africa.",
        "Read the following multiple-choice medical question and answer with the single best option letter (A, B, C, D, or E).",
        "",
        f"Question: {item.question}",
        "",
        "Options:",
    ]
    for letter, text in item.options.items():
        lines.append(f"{letter}. {text}")
    lines.append("")
    lines.append("Respond with 'Answer: <LETTER>' on the first line.")
    return "\n".join(lines)


def parse_mcq_choice(response: str, valid_letters: tuple[str, ...] = OPTION_LETTERS) -> str | None:
    """Extract the predicted option letter (A-E) from a model response."""
    text = (response or "").strip()
    if not text:
        return None
    valid_set = set(valid_letters)

    # 1. Explicit "Answer: X" or "Option X"
    m = re.search(r"(?:answer|choice|option)\s*(?:is|:)?\s*\(?([A-E])\)?\b", text, re.IGNORECASE)
    if m and m.group(1).upper() in valid_set:
        return m.group(1).upper()

    # 2. Leading standalone letter like "B." or "(C)" or "A\n"
    m = re.match(r"^\s*\(?([A-E])\)?(?:[\.\):]|\s|$)", text)
    if m and m.group(1).upper() in valid_set:
        return m.group(1).upper()

    # 3. Last bolded or standalone capital letter A-E
    matches = re.findall(r"\b([A-E])\b", text)
    for cand in reversed(matches):
        if cand in valid_set:
            return cand
    return None


def score_afrimedqa_predictions(
    items: list[AfriMedQAItem],
    predictions: list[str],
    model_id: str,
    split: str = "test",
    notes: str = "",
) -> BenchmarkResult:
    """Score model predictions on AfriMed-QA v2 held-out MCQs."""
    if len(items) != len(predictions):
        raise ValueError(f"Length mismatch: {len(items)} items vs {len(predictions)} predictions")
    if not items:
        raise ValueError("Cannot score empty AfriMed-QA item list")

    correct = 0
    unparsed = 0
    region_total = 0
    region_correct = 0
    specialty_stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])

    for item, raw_pred in zip(items, predictions):
        pred = parse_mcq_choice(raw_pred, tuple(item.options.keys()))
        if pred is None:
            unparsed += 1
        is_ok = pred == item.correct_letter
        if is_ok:
            correct += 1
        specialty_stats[item.specialty][1] += 1
        if is_ok:
            specialty_stats[item.specialty][0] += 1
        if item.region_specific:
            region_total += 1
            if is_ok:
                region_correct += 1

    accuracy = correct / len(items)
    region_accuracy = (region_correct / region_total) if region_total > 0 else None

    default_note = (
        "AfriMed-QA v2 expert single-answer MCQ held-out test split; "
        "all 9,372 official split=='train' rows (incl. MedGemma 1's 1,003-example pool) excluded; "
        "zero overlap with LoRA train split."
    )
    return BenchmarkResult(
        model_id=model_id,
        task="afrimedqa_v2_mcq",
        metric="accuracy",
        value=accuracy,
        n_items=len(items),
        split=split,
        notes=notes or default_note,
        extra_metrics={
            "correct": correct,
            "unparsed": unparsed,
            "region_specific_n": region_total,
            "region_specific_accuracy": round(region_accuracy, 6) if region_accuracy is not None else None,
            "n_specialties": len(specialty_stats),
        },
    )
