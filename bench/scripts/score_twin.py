"""Score the twin test (results/twin/*.jsonl) against AfriSpeech-200 references.

Words are split by English frequency (wordfreq Zipf >= 4 = everyday, e.g. "the", "patient", "blood";
below 4 = rare, which in clinical clips is mostly drugs, diseases, anatomy and names).
Recall = share of reference word occurrences that appear in the transcript (counted with multiplicity).

  uv run --with jiwer --with wordfreq python bench/scripts/score_twin.py
"""

from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

import jiwer
from wordfreq import zipf_frequency

RES = Path(__file__).resolve().parents[2] / "results" / "twin"


def norm(t: str) -> list[str]:
    t = t.lower().replace("-", " ")
    t = re.sub(r"[^a-z0-9' ]+", " ", t)
    return [w.strip("'") for w in t.split() if w.strip("'")]


def is_rare(w: str) -> bool:
    return zipf_frequency(w, "en") < 4.0 and not w.isdigit()


def recall(refs: list[list[str]], hyps: list[list[str]], pick) -> tuple[int, int]:
    hit = tot = 0
    for r, h in zip(refs, hyps):
        rc = Counter(w for w in r if pick(w))
        hc = Counter(h)
        hit += sum(min(c, hc[w]) for w, c in rc.items())
        tot += sum(rc.values())
    return hit, tot


def boot_ci(per_clip: list[tuple[int, int]], n: int = 2000) -> tuple[float, float]:
    rng = random.Random(0)
    vals = []
    for _ in range(n):
        s = [per_clip[rng.randrange(len(per_clip))] for _ in per_clip]
        tot = sum(b for _, b in s)
        vals.append(sum(a for a, _ in s) / tot if tot else 0)
    vals.sort()
    return vals[int(0.025 * n)], vals[int(0.975 * n)]


def main() -> None:
    meta = {m["i"]: m for m in json.loads((RES / "meta.json").read_text())}
    models = sorted(p.stem for p in RES.glob("*.jsonl"))
    hyps = {m: {r["i"]: r["hyp"] for r in map(json.loads, (RES / f"{m}.jsonl").read_text().splitlines())}
            for m in models}
    common_ids = sorted(set(meta).intersection(*[set(h) for h in hyps.values()]))
    print(f"clips scored by every model: {len(common_ids)} of {len(meta)}; "
          f"accents: {len({meta[i]['accent'] for i in common_ids})}")
    refs = [norm(meta[i]["transcript"]) for i in common_ids]
    n_rare = sum(1 for r in refs for w in r if is_rare(w))
    n_all = sum(len(r) for r in refs)
    print(f"reference words: {n_all}, rare: {n_rare} ({n_rare / n_all:.0%})")
    rows = {}
    for m in models:
        hs = [norm(hyps[m][i]) for i in common_ids]
        wer = jiwer.wer([" ".join(r) for r in refs], [" ".join(h) if h else "<empty>" for h in hs])
        rh, rt = recall(refs, hs, is_rare)
        ch, ct = recall(refs, hs, lambda w: not is_rare(w))
        per_rare = [recall([r], [h], is_rare) for r, h in zip(refs, hs)]
        per_rare = [x for x in per_rare if x[1]]
        lo, hi = boot_ci(per_rare)
        rows[m] = (wer, rh / rt, lo, hi, ch / ct)
        print(f"{m:18s} WER {wer:6.1%} | rare-word recall {rh / rt:6.1%} (95% CI {lo:.1%}-{hi:.1%}) "
              f"| everyday-word recall {ch / ct:6.1%}")
    (RES / "scores.json").write_text(json.dumps(
        {m: dict(zip(["wer", "rare_recall", "rare_ci_lo", "rare_ci_hi", "everyday_recall"], v))
         for m, v in rows.items()}, indent=2))
    if "-v" in sys.argv:
        for i in common_ids[:15]:
            print("\nREF", meta[i]["accent"], "|", meta[i]["transcript"])
            for m in models:
                print(f"  {m[:12]:12s}", hyps[m][i])


if __name__ == "__main__":
    main()
