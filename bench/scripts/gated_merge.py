"""Gated merge: Whisper writes, MedGemma corrects only the hard words.

Align the recognizer's draft with the MedGemma fixer's output (both Whisper-normalized). Keep the draft's words,
and accept a fixer edit only where the draft word is hard (word frequency below a Zipf threshold, so rare or
garbled) or the fixer's word is a lexicon term (medical term, African place or name). The single threshold is
chosen on the AfriSpeech dev clips, then frozen and applied to test, AfriSpeech-Dialog and the outbreak set.

  uv run --with wordfreq --with whisper-normalizer python bench/scripts/gated_merge.py
Reads results/sprint/merge/<set>/{ref,draft,fix}_<shard>.json(l); writes results/sprint/merge/scores.json.
"""
import difflib
import json
from pathlib import Path

from whisper_normalizer.english import EnglishTextNormalizer
from wordfreq import zipf_frequency

ROOT = Path(__file__).resolve().parents[2]
M = ROOT / "results/sprint/merge"
LEX = json.loads((ROOT / "bench/src/frontier_bench/assets/lexicons.json").read_text())
MED = {w.lower() for w in LEX["medical_terms"]}
TERMS = MED | {w.lower() for k in ("african_places", "african_names") for w in LEX[k]}
NEG = {"no", "not", "never", "none", "neither", "nor", "without", "negative"}
N = EnglishTextNormalizer()
THRESHOLDS = [2.5, 3.0, 3.5, 4.0, 4.5]


def toks(t: str) -> list[str]:
    return N(t).split()


def rows(path: Path) -> dict:
    if path.suffix == ".json":
        return {m["id"]: m["ref"] for m in json.loads(path.read_text())}
    return {r["id"]: r["hyp"] for r in map(json.loads, path.read_text().splitlines())}


def merge(d: list[str], f: list[str], thr: float) -> list[str]:
    hard = lambda w: zipf_frequency(w, "en") < thr and not w.isdigit()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, d, f, autojunk=False).get_opcodes():
        db, fb = d[i1:i2], f[j1:j2]
        if op == "equal":
            out += db
        elif op == "replace":
            out += fb if (any(hard(w) for w in db) or any(w in TERMS for w in fb)) else db
        elif op == "delete":
            out += [] if all(hard(w) for w in db) else db
        else:  # insert
            out += fb if any(w in TERMS for w in fb) else []
    return out


def score(refs: dict, hyps: dict) -> dict:
    E = W = rare = rare_hit = med = med_err = neg = neg_err = 0
    for i, r in refs.items():
        h = hyps[i]
        sm = difflib.SequenceMatcher(None, r, h, autojunk=False)
        ok = set()
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == "equal":
                ok.update(range(i1, i2))
            else:
                E += max(i2 - i1, j2 - j1)
        W += len(r)
        hc = {}
        for w in h:
            hc[w] = hc.get(w, 0) + 1
        for k, w in enumerate(r):
            if zipf_frequency(w, "en") < 4.0 and not w.isdigit():
                rare += 1
                if hc.get(w, 0) > 0:
                    rare_hit += 1
                    hc[w] -= 1
            if w in MED:
                med += 1
                med_err += k not in ok
            if w in NEG:
                neg += 1
                neg_err += k not in ok
    return {"wer": E / W, "rare_recall": rare_hit / rare, "medical_terms": med, "medical_term_errors": med_err,
            "negations": neg, "negation_errors": neg_err, "reference_words": W}


def load(set_name: str, draft="draft", fix="fix"):
    d = M / set_name
    refs, drafts, fixes = {}, {}, {}
    for p in sorted(d.glob("ref_*.json")):
        shard = p.stem[4:]
        refs.update({k: toks(v) for k, v in rows(p).items()})
        drafts.update({k: toks(v) for k, v in rows(d / f"{draft}_{shard}.jsonl").items()})
        fixes.update({k: toks(v) for k, v in rows(d / f"{fix}_{shard}.jsonl").items()})
    return refs, drafts, fixes


def main() -> None:
    report = {"method": __doc__.strip().splitlines()[0], "normalizer": "whisper EnglishTextNormalizer",
              "note": "WER here uses difflib alignment (max of block lengths), so it can differ slightly from jiwer.",
              "dev_grid": {}, "sets": {}}
    refs, drafts, fixes = load("dev")
    for thr in THRESHOLDS:
        report["dev_grid"][str(thr)] = score(refs, {k: merge(drafts[k], fixes[k], thr) for k in refs})
    best = min(THRESHOLDS, key=lambda t: report["dev_grid"][str(t)]["wer"])
    report["chosen_threshold_on_dev"] = best
    for set_name, pairs in {"dev": [("robello", "draft", "fix")],
                            "test": [("robello", "draft", "fix"), ("tuned_medium", "mdraft", "mfix")],
                            "dialog": [("robello", "draft", "fix")], "oeval": [("robello", "draft", "fix")]}.items():
        for label, dname, fname in pairs:
            refs, drafts, fixes = load(set_name, dname, fname)
            report["sets"][f"{set_name}/{label}"] = {
                "n": len(refs),
                "alone": score(refs, drafts),
                "plus_fixer": score(refs, fixes),
                "gated_merge": score(refs, {k: merge(drafts[k], fixes[k], best) for k in refs}),
            }
    (M / "scores.json").write_text(json.dumps(report, indent=2))
    print("dev grid (WER, rare):", {t: (round(v["wer"] * 100, 2), round(v["rare_recall"] * 100, 2))
                                    for t, v in report["dev_grid"].items()}, "-> chosen", best)
    for k, v in report["sets"].items():
        print(f"\n{k} (n={v['n']})")
        for s in ("alone", "plus_fixer", "gated_merge"):
            m = v[s]
            print(f"  {s:12s} WER {m['wer']*100:6.2f}  rare {m['rare_recall']*100:6.2f}  "
                  f"med_err {m['medical_term_errors']}/{m['medical_terms']}  neg_err {m['negation_errors']}/{m['negations']}")


if __name__ == "__main__":
    main()
