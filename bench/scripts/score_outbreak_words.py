"""Outbreak-words score: recall of African place names and priority diseases on the 1,000 held-out clips.

Lexicon: results/outbreak_words/lexicon.json (written independently of the test transcripts).
Recall = reference occurrences of lexicon entries found in the hypothesis (multiset, as in rare-word recall),
with a 95% bootstrap CI over speakers.

  uv run --with jiwer --with wordfreq python bench/scripts/score_outbreak_words.py \
      LABEL=PATH [LABEL=PATH ...]
PATH is a directory of test_*.jsonl shards or one .jsonl with {"id","hyp"} rows.
Defaults: existing systems under results/sentinel/transcripts plus results/outbreak_words/raw/*.
Writes results/outbreak_words/scores.json.
"""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from score_twin import norm

ROOT = Path(__file__).resolve().parents[2]
OW = ROOT / "results/outbreak_words"
REFS = OW / "refs"


def ngrams_index(entries: list[str]) -> dict[tuple, str]:
    return {tuple(norm(e)): e for e in entries if norm(e)}


def count_entries(words: list[str], index: dict[tuple, str], lengths: list[int]) -> Counter:
    """Greedy longest-first, non-overlapping matches of lexicon entries in a token list."""
    found, i = Counter(), 0
    while i < len(words):
        for n in lengths:
            gram = tuple(words[i:i + n])
            if len(gram) == n and gram in index:
                found[index[gram]] += 1
                i += n
                break
        else:
            i += 1
    return found


def read_hyps(path: Path) -> dict[str, str]:
    files = sorted(path.glob("test_*.jsonl")) if path.is_dir() else [path]
    rows = {}
    for f in files:
        for line in f.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                rows[r["id"]] = r["hyp"]
    return rows


def interval(clusters: list[tuple[int, int]], draws: int = 2000) -> list[float] | None:
    if not any(t for _, t in clusters):
        return None
    rng = random.Random(0)
    vals = []
    for _ in range(draws):
        s = rng.choices(clusters, k=len(clusters))
        tot = sum(t for _, t in s)
        if tot:
            vals.append(sum(h for h, _ in s) / tot)
    vals.sort()
    return [vals[int(len(vals) * 0.025)], vals[int(len(vals) * 0.975)]]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("models", nargs="*", metavar="LABEL=PATH")
    ap.add_argument("--output", type=Path, default=OW / "scores.json")
    args = ap.parse_args()
    specs = args.models or [
        f"whisper-large-v3 (stock)={ROOT}/results/sentinel/transcripts/whisper-large-v3.jsonl",
        f"whisper-medium-afrispeech-tuned={ROOT}/results/sentinel/transcripts/whisper-medium-afrispeech-tuned.jsonl",
        f"whisper+sentinel-medgemma2={ROOT}/results/sentinel/transcripts/whisper+sentinel-medgemma2.jsonl",
        f"tuned-whisper-medium+fixer={OW}/raw/community-whisper-frozen-fixer",
    ]
    refs = {r["id"]: r for f in sorted(REFS.glob("test_*.json")) for r in json.loads(f.read_text())}
    lex = json.loads((OW / "lexicon.json").read_text())
    cats = lex["categories"]
    idx = {c: ngrams_index(v) for c, v in cats.items()}
    lens = {c: sorted({len(k) for k in i}, reverse=True) for c, i in idx.items()}
    ref_counts = {i: {c: count_entries(norm(r["ref"]), idx[c], lens[c]) for c in cats} for i, r in refs.items()}
    out = {"clips": len(refs), "speakers": len({r["speaker"] for r in refs.values()}),
           "lexicon": {c: len(v) for c, v in cats.items()},
           "reference_occurrences": {}, "models": {}}
    for c in cats:
        tot = Counter()
        clips = 0
        for i in refs:
            tot.update(ref_counts[i][c])
            clips += bool(ref_counts[i][c])
        out["reference_occurrences"][c] = {"occurrences": sum(tot.values()), "clips": clips,
                                           "distinct_words": len(tot), "by_word": dict(tot.most_common())}
    for spec in specs:
        label, path = spec.split("=", 1)
        hyps = read_hyps(Path(path))
        missing = set(refs) - set(hyps)
        if missing:
            raise SystemExit(f"{label}: missing {len(missing)} of {len(refs)} clips")
        res = {}
        for c in cats:
            per_speaker = defaultdict(lambda: [0, 0])
            hit_by_word, tot_by_word = Counter(), Counter()
            for i, r in refs.items():
                rc = ref_counts[i][c]
                if not rc:
                    continue
                hc = count_entries(norm(hyps[i]), idx[c], lens[c])
                for w, n in rc.items():
                    h = min(n, hc[w])
                    hit_by_word[w] += h
                    tot_by_word[w] += n
                    per_speaker[r["speaker"]][0] += h
                    per_speaker[r["speaker"]][1] += n
            hits, tot = sum(hit_by_word.values()), sum(tot_by_word.values())
            res[c] = {"hits": hits, "occurrences": tot, "recall": hits / tot if tot else None,
                      "recall_95ci_speaker_bootstrap": interval([tuple(v) for v in per_speaker.values()]),
                      "speakers_with_occurrences": len(per_speaker),
                      "by_word": {w: [hit_by_word[w], tot_by_word[w]] for w, _ in tot_by_word.most_common()}}
        both_h = sum(res[c]["hits"] for c in cats)
        both_t = sum(res[c]["occurrences"] for c in cats)
        res["all"] = {"hits": both_h, "occurrences": both_t, "recall": both_h / both_t if both_t else None}
        out["models"][label] = res
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, indent=1) + "\n")
    for c, v in out["reference_occurrences"].items():
        print(f"{c}: {v['occurrences']} occurrences in {v['clips']} clips, {v['distinct_words']} distinct words")
    for label, res in out["models"].items():
        print(label, {c: (None if res[c]["recall"] is None else round(res[c]["recall"], 3)) for c in res})


if __name__ == "__main__":
    main()
