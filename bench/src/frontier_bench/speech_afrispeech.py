"""Task 4: AfriSpeech-Dialog medical conversation speech eval (WER + entity error rates).

Dataset: intronhealth/afrispeech-dialog (open, CC-BY-NC-SA-4.0, no HF_TOKEN required).
- 20 medical doctor-patient dialogues in Nigerian English across 6 accents
  (Hausa, Isoko, Idoma, Urhobo, Ijaw, Yoruba), ~2.07 hours total.
- 17 of the 20 medical dialogues carry MM:SS:CS timestamps, enabling clean audio slicing
  into <= 28-second segments (safely within MedGemma 2 E4B's 30-second audio limit).
- Split strictly by WHOLE CONVERSATION (no speaker or dialogue leakage) into:
  - train (11 timestamped medical conversations) for LoRA audio-to-transcript fine-tuning
  - test (6 held-out timestamped medical conversations across Hausa, Isoko, Yoruba, Ijaw)
- Metrics:
  - Word Error Rate (WER) via jiwer
  - Medical Term Error Rate (Contract 3 `medical_term_error_rate`)
  - African Name Error Rate
  - African Place Error Rate
  - Combined Entity Error Rate (union of names, places, and medical terms)
"""

from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import jiwer
import requests

from frontier_bench.schema import BenchmarkResult

AFRISPEECH_METADATA_URL = (
    "https://huggingface.co/datasets/intronhealth/afrispeech-dialog/raw/main/metadata.csv"
)
AFRISPEECH_AUDIO_BASE_URL = (
    "https://huggingface.co/datasets/intronhealth/afrispeech-dialog/resolve/main/"
)
DEFAULT_LEXICONS_PATH = Path(__file__).resolve().parent / "assets" / "lexicons.json"

TIMESTAMP_LINE_RE = re.compile(r"^(\d{1,2}):(\d{2}):(\d{2,3})$")
SPEAKER_TAG_RE = re.compile(r"^\[?\s*Speaker\s*\d+\s*\]?\s*:\s*", re.IGNORECASE)


@dataclass(frozen=True)
class DialogTurn:
    start_sec: float
    end_sec: float
    speaker: str
    text: str


@dataclass(frozen=True)
class AudioSegment:
    segment_id: str
    file_name: str
    accent: str
    country: str
    start_sec: float
    end_sec: float
    text: str


@dataclass
class AfriSpeechSplits:
    train_files: list[str]
    test_files: list[str]
    train_segments: list[AudioSegment]
    test_segments: list[AudioSegment]
    audit: dict[str, Any]

    def save_jsonl(self, out_dir: str | Path) -> tuple[Path, Path, Path]:
        target = Path(out_dir)
        target.mkdir(parents=True, exist_ok=True)
        train_path = target / "afrispeech_train_segments.jsonl"
        test_path = target / "afrispeech_test_segments.jsonl"
        audit_path = target / "afrispeech_split_audit.json"
        with train_path.open("w", encoding="utf-8") as f:
            for seg in self.train_segments:
                f.write(json.dumps(asdict(seg), ensure_ascii=False) + "\n")
        with test_path.open("w", encoding="utf-8") as f:
            for seg in self.test_segments:
                f.write(json.dumps(asdict(seg), ensure_ascii=False) + "\n")
        audit_path.write_text(json.dumps(self.audit, indent=2) + "\n", encoding="utf-8")
        return train_path, test_path, audit_path


def parse_mm_ss_cs(ts: str) -> float | None:
    """Parse AfriSpeech-Dialog MM:SS:CS timestamp (e.g. '00:05:98' -> 5.98s)."""
    m = TIMESTAMP_LINE_RE.match(ts.strip())
    if not m:
        return None
    mm, ss, cs = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return mm * 60.0 + ss + (cs / 100.0)


def parse_timestamped_turns(transcript: str, total_duration: float) -> list[DialogTurn]:
    """Parse speaker turns with MM:SS:CS timestamps into (start_sec, end_sec, speaker, text)."""
    lines = [ln.strip() for ln in (transcript or "").splitlines()]
    raw_entries: list[tuple[float, float | None, str, str]] = []

    i = 0
    while i < len(lines):
        start = parse_mm_ss_cs(lines[i])
        if start is None:
            i += 1
            continue
        # Collect text lines until next timestamp or blank line
        i += 1
        text_lines: list[str] = []
        end_ts: float | None = None
        while i < len(lines):
            if not lines[i]:
                i += 1
                if text_lines:
                    break
                continue
            maybe_ts = parse_mm_ss_cs(lines[i])
            if maybe_ts is not None:
                # If we already collected text, this timestamp is either an end timestamp
                # (followed by blank line or another timestamp) or the start of the next turn.
                next_nonempty = ""
                for j in range(i + 1, len(lines)):
                    if lines[j]:
                        next_nonempty = lines[j]
                        break
                if text_lines and (
                    i + 1 >= len(lines)
                    or not lines[i + 1]
                    or parse_mm_ss_cs(next_nonempty) is not None
                ):
                    end_ts = maybe_ts
                    i += 1
                break
            text_lines.append(lines[i])
            i += 1

        if text_lines:
            joined = " ".join(text_lines).strip()
            speaker = "Speaker"
            sm = re.match(r"^\[?\s*(Speaker\s*\d+)\s*\]?\s*:\s*", joined, re.IGNORECASE)
            if sm:
                speaker = sm.group(1)
                joined = SPEAKER_TAG_RE.sub("", joined).strip()
            if joined:
                raw_entries.append((start, end_ts, speaker, joined))

    # Fill missing end timestamps using the next turn's start (or total_duration)
    turns: list[DialogTurn] = []
    for idx, (start, end_ts, speaker, text) in enumerate(raw_entries):
        if end_ts is None or end_ts <= start:
            if idx + 1 < len(raw_entries) and raw_entries[idx + 1][0] > start:
                end_ts = raw_entries[idx + 1][0]
            else:
                end_ts = min(total_duration, start + 15.0)
        end_clamped = min(total_duration, max(end_ts, start + 0.5))
        if end_clamped > start:
            turns.append(DialogTurn(start_sec=start, end_sec=end_clamped, speaker=speaker, text=text))
    return turns


def pack_turns_into_segments(
    file_name: str,
    accent: str,
    country: str,
    turns: list[DialogTurn],
    max_segment_sec: float = 28.0,
    min_words: int = 3,
) -> list[AudioSegment]:
    """Merge consecutive turns into <= max_segment_sec clips for MedGemma 2 E4B (30s cap)."""
    segments: list[AudioSegment] = []
    if not turns:
        return segments

    base_id = Path(file_name).stem[:16]
    cur_start: float | None = None
    cur_end: float = 0.0
    cur_texts: list[str] = []

    def flush() -> None:
        nonlocal cur_start, cur_end, cur_texts
        if cur_start is None:
            return
        merged = " ".join(cur_texts).strip()
        if len(merged.split()) >= min_words and (cur_end - cur_start) <= max_segment_sec + 0.5:
            segments.append(
                AudioSegment(
                    segment_id=f"{base_id}_s{len(segments):03d}",
                    file_name=file_name,
                    accent=accent,
                    country=country,
                    start_sec=round(cur_start, 2),
                    end_sec=round(cur_end, 2),
                    text=merged,
                )
            )
        cur_start = None
        cur_end = 0.0
        cur_texts = []

    for turn in turns:
        turn_dur = turn.end_sec - turn.start_sec
        if turn_dur > max_segment_sec:
            # Flush pending and skip turns longer than model's 30s limit
            flush()
            continue
        if cur_start is None:
            cur_start = turn.start_sec
            cur_end = turn.end_sec
            cur_texts = [turn.text]
        elif (turn.end_sec - cur_start) <= max_segment_sec:
            cur_end = turn.end_sec
            cur_texts.append(turn.text)
        else:
            flush()
            cur_start = turn.start_sec
            cur_end = turn.end_sec
            cur_texts = [turn.text]
    flush()
    return segments


def load_afrispeech_dialog_metadata(
    cache_dir: str | Path = Path(".cache/afrispeech_dialog"),
    local_csv: str | Path | None = None,
) -> list[dict[str, str]]:
    """Load AfriSpeech-Dialog metadata.csv (open dataset, no HF_TOKEN needed)."""
    if local_csv is not None:
        csv_path = Path(local_csv)
        if not csv_path.exists():
            raise FileNotFoundError(f"AfriSpeech-Dialog metadata not found at {csv_path}")
    else:
        cache_path = Path(cache_dir)
        cache_path.mkdir(parents=True, exist_ok=True)
        csv_path = cache_path / "metadata.csv"
        if not csv_path.exists():
            resp = requests.get(AFRISPEECH_METADATA_URL, timeout=60)
            resp.raise_for_status()
            csv_path.write_bytes(resp.content)
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def build_afrispeech_medical_splits(
    rows: list[dict[str, str]],
    max_segment_sec: float = 28.0,
) -> AfriSpeechSplits:
    """Build whole-conversation train/test splits of timestamped medical dialogues.

    Test split holds out 6 entire conversations across 4 accents (2 Hausa, 2 Isoko,
    1 Yoruba, 1 Ijaw); train split uses the remaining 11 timestamped medical conversations
    (4 Hausa, 5 Isoko, 1 Idoma, 1 Urhobo). Zero conversation or speaker overlap.
    """
    med_rows = [r for r in rows if (r.get("domain") or "").strip().lower() == "medical"]
    by_accent: dict[str, list[dict[str, str]]] = defaultdict(list)
    untimestamped: list[str] = []

    for r in sorted(med_rows, key=lambda x: x["file_name"]):
        turns = parse_timestamped_turns(r["transcript"], float(r["duration"]))
        if not turns:
            untimestamped.append(r["file_name"])
            continue
        by_accent[r["accent"].strip()].append(r)

    test_rows: list[dict[str, str]] = []
    train_rows: list[dict[str, str]] = []

    # Deterministic whole-conversation holdout by accent:
    # - Hausa (6): last 2 -> test, first 4 -> train
    # - Isoko (7): last 2 -> test, first 5 -> train
    # - Yoruba (1), Ijaw (1) -> test (tests accent generalization!)
    # - Idoma (1), Urhobo (1) -> train
    test_singleton_accents = {"Yoruba", "Ijaw"}
    for accent in sorted(by_accent.keys()):
        group = by_accent[accent]
        if len(group) >= 4:
            n_test = 2
            train_rows.extend(group[:-n_test])
            test_rows.extend(group[-n_test:])
        elif accent in test_singleton_accents:
            test_rows.extend(group)
        else:
            train_rows.extend(group)

    train_files = [r["file_name"] for r in train_rows]
    test_files = [r["file_name"] for r in test_rows]
    assert set(train_files).isdisjoint(set(test_files)), "Conversation overlap between train and test!"

    train_segments: list[AudioSegment] = []
    for r in train_rows:
        turns = parse_timestamped_turns(r["transcript"], float(r["duration"]))
        train_segments.extend(
            pack_turns_into_segments(
                r["file_name"], r["accent"], r["country"], turns, max_segment_sec=max_segment_sec
            )
        )

    test_segments: list[AudioSegment] = []
    for r in test_rows:
        turns = parse_timestamped_turns(r["transcript"], float(r["duration"]))
        test_segments.extend(
            pack_turns_into_segments(
                r["file_name"], r["accent"], r["country"], turns, max_segment_sec=max_segment_sec
            )
        )

    audit = {
        "total_medical_conversations": len(med_rows),
        "timestamped_medical_conversations": len(train_rows) + len(test_rows),
        "untimestamped_excluded_conversations": len(untimestamped),
        "train_conversations": len(train_files),
        "test_conversations": len(test_files),
        "train_accents": sorted({r["accent"] for r in train_rows}),
        "test_accents": sorted({r["accent"] for r in test_rows}),
        "train_segments": len(train_segments),
        "test_segments": len(test_segments),
        "max_segment_sec": max_segment_sec,
        "whole_conversation_disjoint": True,
    }
    return AfriSpeechSplits(
        train_files=train_files,
        test_files=test_files,
        train_segments=train_segments,
        test_segments=test_segments,
        audit=audit,
    )


def normalize_asr_text(text: str) -> str:
    """Normalize ASR reference/hypothesis text (strip speaker tags, lowercase, remove punctuation)."""
    cleaned = SPEAKER_TAG_RE.sub("", text or "")
    cleaned = cleaned.replace("\u2019", "'").replace("\u2018", "'")
    cleaned = re.sub(r"[^a-zA-Z0-9'\s]", " ", cleaned.lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def load_lexicons(path: str | Path = DEFAULT_LEXICONS_PATH) -> dict[str, set[str]]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {k: {w.lower().strip() for w in v} for k, v in raw.items()}


def compute_term_error_rate(
    references: list[str],
    hypotheses: list[str],
    lexicon: set[str],
) -> tuple[float | None, int, int]:
    """Compute error rate (substitutions + deletions) on reference tokens present in `lexicon`.

    Returns (error_rate_or_None_if_zero_occurrences, n_errors, n_total_lexicon_tokens).
    """
    total_terms = 0
    error_terms = 0

    for ref_raw, hyp_raw in zip(references, hypotheses):
        ref = normalize_asr_text(ref_raw)
        hyp = normalize_asr_text(hyp_raw)
        if not ref:
            continue
        if not hyp:
            ref_tokens = ref.split()
            for tok in ref_tokens:
                if tok in lexicon:
                    total_terms += 1
                    error_terms += 1
            continue

        out = jiwer.process_words(ref, hyp)
        ref_words = out.references[0]
        for chunk in out.alignments[0]:
            if chunk.type == "insert":
                continue
            for idx in range(chunk.ref_start_idx, chunk.ref_end_idx):
                tok = ref_words[idx]
                if tok in lexicon:
                    total_terms += 1
                    if chunk.type != "equal":
                        error_terms += 1

    if total_terms == 0:
        return None, 0, 0
    return error_terms / total_terms, error_terms, total_terms


def score_afrispeech_predictions(
    references: list[str],
    hypotheses: list[str],
    model_id: str,
    split: str = "test",
    lexicons_path: str | Path = DEFAULT_LEXICONS_PATH,
    notes: str = "",
) -> BenchmarkResult:
    """Compute WER + African names, places, and medical term error rates per Contract 3."""
    if len(references) != len(hypotheses):
        raise ValueError(f"Length mismatch: {len(references)} refs vs {len(hypotheses)} hyps")
    if not references:
        raise ValueError("Cannot score empty AfriSpeech prediction list")

    norm_refs = [normalize_asr_text(r) for r in references]
    norm_hyps = [normalize_asr_text(h) for h in hypotheses]

    # Filter out any empty references after normalization
    paired = [(r, h) for r, h in zip(norm_refs, norm_hyps) if r]
    if not paired:
        raise ValueError("No non-empty reference transcripts after normalization")
    refs_clean = [p[0] for p in paired]
    hyps_clean = [p[1] for p in paired]

    overall_wer = float(jiwer.wer(refs_clean, hyps_clean))
    lexicons = load_lexicons(lexicons_path)

    med_er, med_err, med_n = compute_term_error_rate(refs_clean, hyps_clean, lexicons["medical_terms"])
    name_er, name_err, name_n = compute_term_error_rate(refs_clean, hyps_clean, lexicons["african_names"])
    place_er, place_err, place_n = compute_term_error_rate(
        refs_clean, hyps_clean, lexicons["african_places"]
    )
    combined_lex = (
        lexicons["medical_terms"] | lexicons["african_names"] | lexicons["african_places"]
    )
    comb_er, comb_err, comb_n = compute_term_error_rate(refs_clean, hyps_clean, combined_lex)

    default_note = (
        "AfriSpeech-Dialog medical conversations (intronhealth/afrispeech-dialog, CC-BY-NC-SA-4.0), "
        "whole-conversation held-out test split (<=28s segments for MedGemma 2 E4B 30s audio cap)."
    )
    return BenchmarkResult(
        model_id=model_id,
        task="afrispeech_dialog_medical",
        metric="wer",
        value=overall_wer,
        medical_term_error_rate=med_er if med_er is not None else 0.0,
        n_items=len(refs_clean),
        split=split,
        notes=notes or default_note,
        extra_metrics={
            "medical_term_errors": med_err,
            "medical_term_occurrences": med_n,
            "african_name_error_rate": round(name_er, 6) if name_er is not None else None,
            "african_name_errors": name_err,
            "african_name_occurrences": name_n,
            "african_place_error_rate": round(place_er, 6) if place_er is not None else None,
            "african_place_errors": place_err,
            "african_place_occurrences": place_n,
            "combined_entity_error_rate": round(comb_er, 6) if comb_er is not None else None,
            "combined_entity_errors": comb_err,
            "combined_entity_occurrences": comb_n,
        },
    )
