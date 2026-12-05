"""Score AfriSpeech-Dialog with long segments transcribed whole (no 29 s cut), for every system, plus gated merge.

The pipeline used to keep only the first 29 s of each clip. Segments longer than that are now cut into windows under
28 s at the quietest point (sentinel_sprint.py::dialog_windows), each window transcribed and fixed, and the windows
joined here. Every system, baselines included, gets the same windows.

  uv run --with wordfreq --with whisper-normalizer --with jiwer python bench/scripts/score_dialog_long.py
Reads results/sprint/dialog_long/{refs.json,windows.json,<system>.<shard>.jsonl}; writes scores.json there.
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bench/scripts"))
import gated_merge as gm  # noqa: E402
from score_sentinel import score as default_score  # noqa: E402

D = ROOT / "results/sprint/dialog_long"
CLINICAL = set(json.loads((ROOT / "bench/src/frontier_bench/assets/lexicons.json").read_text())["medical_terms"])
PAIRS = {  # fixer system -> the draft it corrects
    "robello_plus_fixer": "robello_alone", "medium_plus_fixer": "medium_alone", "large_plus_fixer": "large_alone",
    "t1_robello": "robello_alone", "t2_robello_outbreak": "robello_alone", "t3_two_draft": "robello_alone",
    "t4_dialog": "robello_alone", "t4_crossval": "robello_alone", "t5_crossval": "robello_alone", "robello_prompt_plus_fixer": "robello_prompt_alone", "t5_crossval": "robello_alone",
}


def jsonl(p: Path) -> dict:
    return {r["id"]: r["hyp"] for r in map(json.loads, p.read_text().splitlines())} if p.exists() else {}


def load(system: str, windows: list[dict]) -> dict:
    base = {}
    for p in sorted(D.glob(f"{system}.dialog_*.jsonl")):
        if not p.stem.endswith("dialog_long"):
            base.update(jsonl(p))
    win = jsonl(D / f"{system}.dialog_long.jsonl")
    parents = {}
    for w in sorted(windows, key=lambda w: (w["parent"], w["window"])):
        if w["id"] in win:
            parents.setdefault(w["parent"], []).append(win[w["id"]])
        else:
            parents[w["parent"]] = None  # incomplete: keep the truncated hypothesis
    for pid, parts in parents.items():
        if parts and pid in base:
            base[pid] = " ".join(parts)
    return base, sum(1 for v in parents.values() if v)


def conv_boot(refs: dict, a: dict, b: dict, ids: list[str], draws: int = 2000) -> list[float]:
    """Paired bootstrap over conversations of the change in Whisper-normalized medical-term errors (b minus a)."""
    convs = {}
    for i in ids:
        convs.setdefault(refs[i]["speaker"], []).append(i)  # speaker = conversation file
    per = {}
    for c, cids in convs.items():
        r = {i: gm.toks(refs[i]["ref"]) for i in cids}  # Whisper-normalized, the primary metric
        ea = gm.score(r, {i: gm.toks(a[i]) for i in cids})["medical_term_errors"]
        eb = gm.score(r, {i: gm.toks(b[i]) for i in cids})["medical_term_errors"]
        per[c] = eb - ea
    rng, keys, out = random.Random(0), list(per), []
    for _ in range(draws):
        out.append(sum(per[rng.choice(keys)] for _ in keys))
    out.sort()
    return [out[int(0.025 * draws)], out[int(0.975 * draws) - 1]]


def summarize(refs: dict, hyps: dict, ids: list[str]) -> dict:
    m = default_score(refs, {i: {"hyp": hyps[i]} for i in ids}, ids, CLINICAL)[0]
    w = gm.score({i: gm.toks(refs[i]["ref"]) for i in ids}, {i: gm.toks(hyps[i]) for i in ids})
    keep = ("reference_words", "medical_terms", "medical_term_errors", "negations", "negation_errors")
    return {"default": {**{k: m.get(k, 0) for k in keep}, "wer": m.get("wer"), "rare_recall": m.get("rare_recall")},
            "whisper_normalized": w}


def main() -> None:
    refs = {m["id"]: m for m in json.loads((D / "refs.json").read_text())}
    windows = json.loads((D / "windows.json").read_text()) if (D / "windows.json").exists() else []
    sets = {"all_215": sorted(refs), "test_61": sorted(i for i, m in refs.items() if m.get("held_out_split"))}
    systems = sorted({p.name.split(".")[0] for p in D.glob("*.jsonl")})
    hyps, stitched = {}, {}
    for s in systems:
        hyps[s], stitched[s] = load(s, windows)
    for fx, dr in PAIRS.items():  # gated merge, threshold 4.5 frozen from AfriSpeech dev
        if fx in hyps and dr in hyps:
            hyps[f"{fx}_gated"] = {i: " ".join(gm.merge(gm.toks(hyps[dr][i]), gm.toks(h), 4.5))
                                   for i, h in hyps[fx].items() if i in hyps[dr]}
    report = {"note": __doc__.strip().splitlines()[0], "long_segments": sorted({w["parent"] for w in windows}),
              "windows": len(windows), "stitched_long_segments": stitched, "sets": {}}
    base = hyps.get("robello_alone", {})
    for set_name, ids in sets.items():
        out = report["sets"].setdefault(set_name, {})
        for s, h in sorted(hyps.items()):
            if not all(i in h for i in ids):
                continue
            out[s] = summarize(refs, h, ids)
            if base and s != "robello_alone":
                out[s]["medical_error_change_vs_robello_ci95"] = conv_boot(refs, base, h, ids)
    (D / "scores.json").write_text(json.dumps(report, indent=2))
    print("stitched long segments per system:", stitched)
    for set_name, rows in report["sets"].items():
        print(f"\n{set_name}")
        for s, r in sorted(rows.items(), key=lambda kv: kv[1]["whisper_normalized"]["medical_term_errors"]):
            d, w = r["default"], r["whisper_normalized"]
            print(f"  {s:28s} med(wn) {w['medical_term_errors']:3d}/{w['medical_terms']}  (default {d.get('medical_term_errors', 0):3d})"
                  f"  WER {w['wer']*100:5.2f}  rare {w['rare_recall']*100:5.2f}  neg {w['negation_errors']}/{w['negations']}"
                  f"  ci {r.get('medical_error_change_vs_robello_ci95', '')}")


if __name__ == "__main__":
    main()
