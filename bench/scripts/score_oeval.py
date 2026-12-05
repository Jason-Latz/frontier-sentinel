"""Score the held-out synthetic outbreak set (oeval): WER plus recall of place names, diseases and drugs,
split into names spoken in training clips ("seen") and names never spoken in training ("held_out").

  python3 bench/scripts/score_oeval.py results/sprint/oeval   # dir with refs.json and <system>.jsonl files
Writes <dir>/scores.json. Term lists are read from bench/modal_scripts/sentinel_sprint.py without importing it.
"""
import ast
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPRINT = ROOT / "bench/modal_scripts/sentinel_sprint.py"


def norm(t: str) -> list[str]:  # same as bench/scripts/score_twin.py
    t = t.lower().replace("-", " ")
    t = re.sub(r"[^a-z0-9' ]+", " ", t)
    return [w.strip("'") for w in t.split() if w.strip("'")]


def lists() -> dict:
    tree = ast.parse(SPRINT.read_text())
    vals = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in {"PLACES", "DISEASES", "DRUGS"}:
                vals[name] = ast.literal_eval(node.value)
    return vals


def edits(a: list[str], b: list[str]) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def count(tokens: list[str], phrase: list[str]) -> int:
    n = len(phrase)
    return sum(tokens[i:i + n] == phrase for i in range(len(tokens) - n + 1))


def main(d: Path) -> None:
    L = lists()
    held = {"places": set(L["PLACES"][::4]), "diseases": set(L["DISEASES"][::4]), "drugs": set()}
    cats = {"places": L["PLACES"], "diseases": L["DISEASES"], "drugs": L["DRUGS"]}
    refs = {m["id"]: m for m in json.loads((d / "refs.json").read_text())}
    out = {"clips": len(refs), "note": "Synthetic ElevenLabs speech; eval voices and sentence templates never used "
           "in training; held_out names never spoken in any training clip.", "models": {}}
    for f in sorted(d.glob("*.jsonl")):
        hyps = {r["id"]: r["hyp"] for r in map(json.loads, f.read_text().splitlines())}
        if set(hyps) != set(refs):
            print("skip incomplete", f.stem, len(hyps))
            continue
        errs = words = 0
        res = {}
        per_clip = {}
        for cid, m in refs.items():
            r, h = norm(m["ref"]), norm(hyps[cid])
            errs += edits(r, h)
            words += len(r)
            for cat, terms in cats.items():
                for t in terms:
                    p = norm(t)
                    n = count(r, p)
                    if n:
                        hit = min(n, count(h, p))
                        group = "held_out" if t in held[cat] else "seen"
                        for key in (f"{cat}", f"{cat}_{group}", "all_outbreak_terms"):
                            a = res.setdefault(key, [0, 0])
                            a[0] += hit
                            a[1] += n
                        pc = per_clip.setdefault(cid, [0, 0])
                        pc[0] += hit
                        pc[1] += n
        rng = random.Random(0)
        ids = list(per_clip)
        boots = []
        for _ in range(1000):
            s = [per_clip[rng.choice(ids)] for _ in ids]
            boots.append(sum(x[0] for x in s) / max(1, sum(x[1] for x in s)))
        boots.sort()
        out["models"][f.stem] = {
            "wer": errs / words,
            "recall": {k: {"hits": v[0], "n": v[1], "recall": v[0] / v[1]} for k, v in sorted(res.items())},
            "all_terms_recall_ci95": [boots[25], boots[974]],
        }
    (d / "scores.json").write_text(json.dumps(out, indent=2))
    for name, m in out["models"].items():
        r = m["recall"]
        print(f"{name:26s} WER {m['wer']*100:5.1f} | all {r['all_outbreak_terms']['recall']*100:5.1f}"
              f" | places seen {r.get('places_seen', {}).get('recall', 0)*100:5.1f}"
              f" held-out {r.get('places_held_out', {}).get('recall', 0)*100:5.1f}"
              f" | diseases seen {r.get('diseases_seen', {}).get('recall', 0)*100:5.1f}"
              f" held-out {r.get('diseases_held_out', {}).get('recall', 0)*100:5.1f}"
              f" | drugs {r['drugs']['recall']*100:5.1f}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
