"""Rescore AfriSpeech-Dialog predictions ignoring apostrophes ("don't" == "dont"), the usual ASR normalization.
The MedGemma fixer writes contractions without apostrophes; the default scorer counted each as an error.
  python3 bench/scripts/score_dialog_apostrophe.py results/sprint/dialog   -> <dir>/scores_apostrophe_insensitive.json
"""
import json
import random
import re
import sys
from pathlib import Path

NEG = {"no", "not", "never", "none", "neither", "nor", "without", "negative"}


def norm(t):
    t = t.lower().replace("-", " ").replace("'", "").replace("’", "")
    return re.sub(r"[^a-z0-9 ]+", " ", t).split()


def align(r, h):
    """Levenshtein with backtrace; returns edits and the set of reference positions that were matched exactly."""
    n, m = len(r), len(h)
    D = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        D[i][0] = i
    for j in range(m + 1):
        D[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            D[i][j] = min(D[i - 1][j] + 1, D[i][j - 1] + 1, D[i - 1][j - 1] + (r[i - 1] != h[j - 1]))
    i, j, ok = n, m, set()
    while i > 0 and j > 0:
        if r[i - 1] == h[j - 1] and D[i][j] == D[i - 1][j - 1]:
            ok.add(i - 1); i, j = i - 1, j - 1
        elif D[i][j] == D[i - 1][j - 1] + 1:
            i, j = i - 1, j - 1
        elif D[i][j] == D[i - 1][j] + 1:
            i -= 1
        else:
            j -= 1
    return D[n][m], ok


def neg_word(w):
    return w in NEG or (w.endswith("nt") and w[:-2] in {"don", "doesn", "didn", "isn", "aren", "wasn", "weren", "can",
                                                       "couldn", "wouldn", "won", "shouldn", "haven", "hasn", "hadn", "ain"})


def main(d: Path):
    refs = {m["id"]: m for m in json.loads((d / "refs.json").read_text())}
    out = {"segments": len(refs), "normalization": "lowercase, apostrophes removed, punctuation removed", "models": {}}
    for f in sorted(d.glob("*.jsonl")):
        hyps = {r["id"]: r["hyp"] for r in map(json.loads, f.read_text().splitlines())}
        if set(hyps) != set(refs):
            continue
        E = N = neg = negerr = 0
        per = {}
        for i, m in refs.items():
            r, h = norm(m["ref"]), norm(hyps[i])
            e, ok = align(r, h)
            E += e; N += len(r)
            ng = [k for k, w in enumerate(r) if neg_word(w)]
            neg += len(ng); negerr += sum(k not in ok for k in ng)
            per[i] = (e, len(r))
        rng = random.Random(0); ids = list(per); b = []
        for _ in range(1000):
            s = [per[rng.choice(ids)] for _ in ids]
            b.append(sum(x[0] for x in s) / sum(x[1] for x in s))
        b.sort()
        out["models"][f.stem] = {"wer": E / N, "wer_ci95": [b[25], b[974]], "negations": neg, "negation_errors": negerr}
    (d / "scores_apostrophe_insensitive.json").write_text(json.dumps(out, indent=2))
    for k, v in out["models"].items():
        print(f"{k:22s} WER {v['wer']*100:6.2f} [{v['wer_ci95'][0]*100:.1f}, {v['wer_ci95'][1]*100:.1f}]  negation errors {v['negation_errors']}/{v['negations']}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
