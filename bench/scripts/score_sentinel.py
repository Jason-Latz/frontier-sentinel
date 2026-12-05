"""Score a Sentinel split on matching clip IDs, with paired speaker-bootstrap intervals."""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

import jiwer
from score_twin import is_rare, norm, recall

LEXICON = Path(__file__).resolve().parents[1] / "src/frontier_bench/assets/lexicons.json"
NEGATIONS = {"no", "not", "never", "none", "neither", "nor", "without", "negative"}


def unique_rows(rows: list[dict]) -> dict[str, dict]:
    indexed = {row["id"]: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError("Duplicate clip IDs")
    return indexed


def read_references(directory: Path, split: str) -> tuple[dict, dict]:
    if split == "dev":
        original = json.loads((directory / "meta.json").read_text())
        by_index = {row["i"]: row["audio_id"] for row in original}
        return unique_rows([{"id": row["audio_id"], "ref": row["transcript"], "speaker": row["speaker_id"]}
                            for row in original]), by_index
    rows = [row for shard in sorted(directory.glob("test_*.json"))
            for row in json.loads(shard.read_text())]
    return unique_rows(rows), {}


def read_predictions(path: Path, by_index: dict, split: str) -> dict:
    paths = sorted(path.glob(f"{split}_*.jsonl")) if path.is_dir() else [path]
    rows = [json.loads(line) for shard in paths for line in shard.read_text().splitlines()]
    for row in rows:
        if "id" not in row:
            row["id"] = by_index[row["i"]]
        if not isinstance(row["hyp"], str):
            raise TypeError(f"Invalid hypothesis in {path}")
    return unique_rows(rows)


def word_confidences(row: dict, words: list[str]) -> list[float] | None:
    text = ""
    scores = []
    for piece, score in row.get("tokens", []):
        if piece.startswith("<") and piece.endswith(">"):
            continue
        piece = piece.replace("▁", " ").replace("Ġ", " ").replace("Ċ", "\n")
        text += piece
        scores.extend([score] * len(piece))
    if not text or norm(text) != words:
        return None
    # Punctuation normalization follows norm() and preserves character offsets for ASCII words.
    import re
    matches = [match for match in re.finditer(r"[a-z0-9']+", text.lower()) if match.group().strip("'")]
    if [match.group().strip("'") for match in matches] != words:
        return None
    return [min(scores[match.start():match.end()]) for match in matches]


def auc(points: list[tuple[float, bool]]) -> float | None:
    """Rank-sum AUROC with average ranks for ties. Lower log probability flags an error."""
    positives = sum(label for _, label in points)
    negatives = len(points) - positives
    if not positives or not negatives:
        return None
    from itertools import groupby

    rank_sum, lower = 0.0, 0
    for _, grouped in groupby(sorted(points, reverse=True), key=lambda p: p[0]):
        group = list(grouped)
        rank_sum += (lower + (len(group) + 1) / 2) * sum(label for _, label in group)
        lower += len(group)
    return (rank_sum - positives * (positives + 1) / 2) / (positives * negatives)


def paired_interval(values: list[tuple[str, int, int, int]], draws: int = 2000) -> list[float]:
    grouped = defaultdict(lambda: [0, 0, 0])
    for speaker, lhs, rhs, total in values:
        row = grouped[speaker]
        row[0] += lhs
        row[1] += rhs
        row[2] += total
    clusters = list(grouped.values())
    rng = random.Random(0)
    gains = []
    for _ in range(draws):
        sample = rng.choices(clusters, k=len(clusters))
        total = sum(row[2] for row in sample)
        if total:
            gains.append(sum(row[0] - row[1] for row in sample) / total)
    gains.sort()
    return [gains[int(len(gains) * p)] for p in (0.025, 0.975)] if gains else []


def score(refs: dict, predictions: dict, ids: list[str], clinical: set[str]) -> tuple[dict, dict]:
    rare = cache(is_rare)
    per_clip = {}
    counts = Counter()
    medical_errors = Counter()
    confidences = []
    for clip in ids:
        row = predictions[clip]
        ref, hyp = norm(refs[clip]["ref"]), norm(row["hyp"])
        hits, n_rare = recall([ref], [hyp], rare)
        per_clip[clip] = (hits, n_rare)
        counts.update(rare_hits=hits, rare_words=n_rare, emitted_words=len(hyp), reference_words=len(ref))
        alignment = jiwer.process_words(" ".join(ref), " ".join(hyp))
        counts.update(insertions=alignment.insertions, substitutions=alignment.substitutions,
                      deletions=alignment.deletions)
        probabilities = word_confidences(row, hyp)
        for chunk in alignment.alignments[0]:
            for word in ref[chunk.ref_start_idx:chunk.ref_end_idx]:
                if word in clinical:
                    counts["medical_terms"] += 1
                    if chunk.type != "equal":
                        counts["medical_term_errors"] += 1
                        medical_errors[word] += 1
                if word in NEGATIONS or word.endswith("n't"):
                    counts["negations"] += 1
                    if chunk.type != "equal":
                        counts["negation_errors"] += 1
                    if chunk.type == "delete":
                        counts["dropped_negations"] += 1
            if probabilities is not None:
                for probability in probabilities[chunk.hyp_start_idx:chunk.hyp_end_idx]:
                    confidences.append((probability, chunk.type != "equal"))
    edits = counts["insertions"] + counts["substitutions"] + counts["deletions"]
    metrics = {**counts, "clips": len(ids), "wer": edits / counts["reference_words"],
               "rare_recall": counts["rare_hits"] / counts["rare_words"],
               "medical_term_error_rate": counts["medical_term_errors"] / counts["medical_terms"]
               if counts["medical_terms"] else None, "frequent_medical_term_errors": medical_errors.most_common(10),
               "confidence": {"auroc": auc(confidences), "scored_emitted_words": len(confidences),
                              "emitted_words": counts["emitted_words"], "omitted_reference_words": counts["deletions"]}}
    return metrics, per_clip


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("dev", "test"))
    parser.add_argument("references", type=Path)
    parser.add_argument("--model", action="append", required=True, metavar="LABEL=PATH")
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--allow-partial", action="store_true")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    refs, by_index = read_references(args.references, args.split)
    expected = 300 if args.split == "dev" else 1000
    predictions = {}
    for item in args.model:
        label, path = item.split("=", maxsplit=1)
        if label in predictions:
            parser.error(f"Duplicate model label {label!r}")
        predictions[label] = read_predictions(Path(path), by_index, args.split)
    if args.baseline not in predictions:
        parser.error("Baseline must be one of the listed models")
    coverage = {label: len(set(refs) & rows.keys()) for label, rows in predictions.items()}
    ids = sorted(set(refs).intersection(*predictions.values()))
    complete = len(refs) == expected and all(rows.keys() == refs.keys() for rows in predictions.values())
    if not ids or (not complete and not args.allow_partial):
        parser.error(f"Expected {expected} matched unique clips. Have {len(refs)} references and coverage {coverage}")
    clinical = set(json.loads(LEXICON.read_text())["medical_terms"])
    results = {label: score(refs, rows, ids, clinical) for label, rows in predictions.items()}
    baseline_metrics, baseline_clips = results[args.baseline]
    models = {}
    for label, (metrics, per_clip) in results.items():
        metrics["paired_rare_recall_gain"] = metrics["rare_recall"] - baseline_metrics["rare_recall"]
        metrics["paired_rare_recall_gain_95ci"] = paired_interval([
            (refs[clip]["speaker"], per_clip[clip][0], baseline_clips[clip][0], per_clip[clip][1])
            for clip in ids
        ])
        models[label] = metrics
    ranking = sorted(models, key=lambda label: (-models[label]["rare_recall"], models[label]["wer"]))
    output = {"split": args.split, "complete": complete, "matched_clips": len(ids), "expected_clips": expected,
              "coverage": coverage, "baseline": args.baseline, "medical_lexicon": LEXICON.name,
              "ranked": ranking, "models": models}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
