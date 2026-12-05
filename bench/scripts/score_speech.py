"""Score speech transcripts: any directory of {id, hyp, tokens} jsonl files against references.

Extends score_twin.py (same normaliser, same recall definition, same bootstrap) with:
  - medical lexicon recall (bench/src/frontier_bench/assets/medical_lexicon.txt) next to the rarity proxy
    (rare = wordfreq Zipf < 4, everyday = the rest);
  - per-accent breakdown;
  - paired bootstrap CIs for every model difference (same clips resampled for both models);
  - confidence AUROC: for each reference lexicon word, the minimum token log-prob over the hypothesis word
    aligned to it (jiwer alignment); AUROC of that score at separating right from wrong words. Reference words
    the model deleted have no hypothesis word to score and are excluded (counted in auroc_n_deleted).

Recall = share of reference word occurrences that appear in the transcript (counted with multiplicity).

Layout: HYP_DIR/<model>.jsonl (twin) or HYP_DIR/<model>/<shard>.jsonl (Modal volume sentinel/eval/<label>/).
Rows: {"id" or "i", "hyp", optional "tokens": [[piece, logprob], ...]}.
References: json lists or jsonl of {"id"/"i"/"audio_id", "ref"/"transcript", "accent"}, merged; defaults to
HYP_DIR/meta.json (twin). For the overnight run use the test shard metadata, sentinel/data/test_*.json.
Optional --ckpt-dir (mirror of sentinel/ckpt: <variant>/loss.json, <variant>/<tag>/meta.json) adds learning
curves and checkpoint steps.

  uv run --python 3.12 --with jiwer --with wordfreq python bench/scripts/score_speech.py results/twin
  # overnight run, after `modal volume get` of sentinel/{eval,data,ckpt} into SRC; Whisper large-v3 drafts
  # (sentinel/draft/test_*.jsonl, no log-probs) are scored as a model if copied to SRC/eval/whisper-large-v3/
  uv run ... score_speech.py SRC/eval --refs SRC/data/test_*.json --ckpt-dir SRC/ckpt \\
      --out results/sentinel/scores.json
"""

from __future__ import annotations

import argparse
import itertools
import json
import random
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

import jiwer
import numpy as np

BENCH = Path(__file__).resolve().parents[1]
LEXICON = BENCH / "src" / "frontier_bench" / "assets" / "medical_lexicon.txt"
RARE_ZIPF = 4.0
N_BOOT = 2000
METRICS = ("wer", "rare_recall", "everyday_recall", "lexicon_recall")
RESERVED = ("learning_curves", "checkpoints", "paired", "meta")
SPECIAL_TOKEN = re.compile(r"^<[^<>\s]+>$")


# ---------------------------------------------------------------- words
def norm(t: str) -> list[str]:
    t = t.lower().replace("-", " ")
    t = re.sub(r"[^a-z0-9' ]+", " ", t)
    return [w.strip("'") for w in t.split() if w.strip("'")]


@cache
def is_rare(w: str) -> bool:
    from wordfreq import zipf_frequency

    return zipf_frequency(w, "en") < RARE_ZIPF and not w.isdigit()


def load_lexicon(path: Path = LEXICON) -> frozenset[str]:
    words = set()
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            words.update(norm(line))
    return frozenset(words)


def _hyp_char_logprobs(hyp: str, pieces: list[tuple[str, float]]) -> list[float | None] | None:
    """Log-prob of the token behind each character of hyp, matching pieces to hyp while ignoring whitespace
    (a tokenizer may decode single pieces without their leading space). None if the pieces do not spell hyp."""
    lps: list[float | None] = [None] * len(hyp)
    j = 0
    for piece, lp in pieces:
        for c in piece:
            if c.isspace():
                continue
            while j < len(hyp) and hyp[j].isspace():
                j += 1
            if j >= len(hyp) or hyp[j] != c:
                return None
            lps[j] = lp
            j += 1
    return lps if not hyp[j:].strip() else None


def token_words(tokens: list, hyp: str | None = None) -> list[tuple[str, float]]:
    """Words (same normaliser as norm) with the minimum log-prob over the tokens that make them up. Word
    boundaries come from hyp when the tokens spell it, else from the concatenated pieces. Special tokens such
    as <end_of_turn> are skipped."""
    pieces = [(p, float(lp)) for p, lp in tokens if not SPECIAL_TOKEN.match(p.strip())]
    lps = _hyp_char_logprobs(hyp, pieces) if hyp is not None else None
    if lps is not None:
        text = hyp
    else:
        text = "".join(p for p, _ in pieces)
        lps = [lp for p, lp in pieces for _ in p]
    # length-preserving version of norm(): every char maps to itself (lowercased) or a space
    chars = []
    for c in text:
        lc = c.lower()
        chars.append(lc if len(lc) == 1 and re.match(r"[a-z0-9']", lc) else " ")
    out = []
    for m in re.finditer(r"\S+", "".join(chars)):
        w = m.group().strip("'")
        if not w:
            continue
        s = m.start() + len(m.group()) - len(m.group().lstrip("'"))
        vals = [x for x in lps[s:s + len(w)] if x is not None]
        out.append((w, min(vals) if vals else float("nan")))
    return out


def aligned_pairs(ref: list[str], hyp: list[str]) -> list[int | None]:
    """For each reference word, the index of the hypothesis word jiwer aligns to it (None if deleted)."""
    out: list[int | None] = [None] * len(ref)
    if not ref or not hyp:
        return out
    for ch in jiwer.process_words(" ".join(ref), " ".join(hyp)).alignments[0]:
        if ch.type in ("equal", "substitute"):
            for j in range(ch.ref_end_idx - ch.ref_start_idx):
                out[ch.ref_start_idx + j] = ch.hyp_start_idx + j
    return out


def auroc(right: np.ndarray, wrong: np.ndarray) -> float | None:
    """P(score of a right word > score of a wrong word), ties count half (Mann-Whitney U / n1 n2)."""
    if len(right) == 0 or len(wrong) == 0:
        return None
    allv = np.concatenate([right, wrong])
    order = np.argsort(allv, kind="mergesort")
    ranks = np.empty(len(allv))
    sv = allv[order]
    i = 0
    while i < len(sv):
        j = i
        while j + 1 < len(sv) and sv[j + 1] == sv[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    u = ranks[: len(right)].sum() - len(right) * (len(right) + 1) / 2
    return float(u / (len(right) * len(wrong)))


# ---------------------------------------------------------------- per clip
@dataclass
class Clip:
    id: str
    order: int  # position in the references file; bootstrap resamples in this order, like score_twin
    accent: str
    edits: int
    n_ref: int
    counts: dict[str, tuple[int, int]]  # metric -> (hit, tot) for rare, everyday, lexicon
    conf: list[tuple[float, bool]] = field(default_factory=list)  # (min log-prob, right) per lexicon word
    deleted: int = 0


def bag_recall(ref: list[str], hyp: list[str], pick: Callable[[str], bool]) -> tuple[int, int]:
    rc = Counter(w for w in ref if pick(w))
    hc = Counter(hyp)
    return sum(min(c, hc[w]) for w, c in rc.items()), sum(rc.values())


def score_clip(cid: str, accent: str, ref_text: str, row: dict, lexicon: frozenset[str],
               rare: Callable[[str], bool], order: int = 0) -> Clip | None:
    ref = norm(ref_text)
    if not ref:
        return None
    hyp = norm(row.get("hyp") or "")
    o = jiwer.process_words(" ".join(ref), " ".join(hyp) if hyp else "<empty>")
    picks = {"rare_recall": rare, "everyday_recall": lambda w: not rare(w),
             "lexicon_recall": lambda w: w in lexicon}
    clip = Clip(cid, order, accent, o.substitutions + o.deletions + o.insertions, len(ref),
                {k: bag_recall(ref, hyp, p) for k, p in picks.items()})
    if row.get("tokens"):
        tw = token_words(row["tokens"], row.get("hyp"))
        align = aligned_pairs(ref, [w for w, _ in tw])
        for k, w in enumerate(ref):
            if w not in lexicon:
                continue
            j = align[k]
            if j is None:
                clip.deleted += 1
            elif not np.isnan(tw[j][1]):
                clip.conf.append((tw[j][1], tw[j][0] == w))
    return clip


# ---------------------------------------------------------------- bootstrap
@cache
def boot_index(n: int, n_boot: int = N_BOOT) -> np.ndarray:
    """Resample indices drawn exactly as score_twin.boot_ci draws them (random.Random(0), randrange)."""
    rng = random.Random(0)
    return np.array([[rng.randrange(n) for _ in range(n)] for _ in range(n_boot)], dtype=np.int64)


def pair_arrays(clips: list[Clip], metric: str) -> tuple[np.ndarray, np.ndarray]:
    if metric == "wer":
        return np.array([c.edits for c in clips], float), np.array([c.n_ref for c in clips], float)
    return (np.array([c.counts[metric][0] for c in clips], float),
            np.array([c.counts[metric][1] for c in clips], float))


def point(clips: list[Clip], metric: str) -> float | None:
    a, b = pair_arrays(clips, metric)
    return float(a.sum() / b.sum()) if b.sum() else None


def boot_ratio(a: np.ndarray, b: np.ndarray, n_boot: int) -> np.ndarray:
    idx = boot_index(len(a), n_boot)
    tot = b[idx].sum(1)
    return np.where(tot > 0, a[idx].sum(1) / np.where(tot > 0, tot, 1), 0.0)


def pct(vals: np.ndarray) -> tuple[float, float]:
    v = np.sort(vals)
    return float(v[int(0.025 * len(v))]), float(v[int(0.975 * len(v))])


def ci(clips: list[Clip], metric: str, n_boot: int) -> tuple[float | None, float | None]:
    a, b = pair_arrays(clips, metric)
    keep = b > 0  # like score_twin: resample only clips that have words of this kind
    if not keep.any():
        return None, None
    return pct(boot_ratio(a[keep], b[keep], n_boot))


def paired_ci(ca: list[Clip], cb: list[Clip], metric: str, n_boot: int) -> tuple[float, float] | None:
    a1, b = pair_arrays(ca, metric)
    a2, _ = pair_arrays(cb, metric)
    keep = b > 0
    if not keep.any():
        return None
    return pct(boot_ratio(a1[keep], b[keep], n_boot) - boot_ratio(a2[keep], b[keep], n_boot))


def auroc_ci(clips: list[Clip], n_boot: int) -> tuple[float | None, float | None]:
    with_words = [c for c in clips if c.conf]
    if not with_words:
        return None, None
    vals = []
    for row in boot_index(len(with_words), n_boot):
        conf = [x for k in row for x in with_words[k].conf]
        r = auroc(np.array([s for s, ok in conf if ok]), np.array([s for s, ok in conf if not ok]))
        if r is not None:
            vals.append(r)
    return pct(np.array(vals)) if vals else (None, None)


# ---------------------------------------------------------------- io
def load_refs(paths: Path | list[Path]) -> dict[str, dict]:
    rows = []
    for path in [paths] if isinstance(paths, Path) else paths:
        text = path.read_text()
        rows += json.loads(text) if path.suffix == ".json" else [json.loads(x) for x in text.splitlines() if x.strip()]
    out = {}
    for n, r in enumerate(rows):
        rec = {"ref": r.get("ref", r.get("transcript", "")), "accent": r.get("accent") or "unknown", "order": n}
        for key in ("id", "i", "audio_id"):
            if key in r:
                out[str(r[key])] = rec | {"key": str(r.get("id", r.get("audio_id", r.get("i"))))}
    return out


def load_hyps(hyp_dir: Path) -> dict[str, dict[str, dict]]:
    """model -> clip id -> row. Top-level *.jsonl are models; subdirectories of *.jsonl shards are models."""
    files: dict[str, list[Path]] = {p.stem: [p] for p in sorted(hyp_dir.glob("*.jsonl"))}
    for d in sorted(p for p in hyp_dir.iterdir() if p.is_dir()):
        shards = sorted(d.glob("*.jsonl"))
        if shards:
            files[d.name] = shards
    out = {}
    for model, paths in files.items():
        rows = {}
        for p in paths:
            for line in p.read_text().splitlines():
                if line.strip():
                    r = json.loads(line)
                    rows[str(r.get("id", r.get("i")))] = r
        out[model] = rows
    return out


def load_ckpts(ckpt_dir: Path, models: set[str]) -> tuple[dict, dict]:
    curves, ckpts = {}, {}
    for v in sorted(p for p in ckpt_dir.iterdir() if p.is_dir()):
        if (v / "loss.json").exists():
            curves[v.name] = [{"step": x["step"], "loss": x["loss"]} for x in json.loads((v / "loss.json").read_text())]
        tags = []
        for tag in ("third", "two_thirds", "final"):
            if (v / tag / "meta.json").exists():
                m = json.loads((v / tag / "meta.json").read_text())
                label = f"{v.name}-{tag}"
                tags.append({"tag": tag, "step": m.get("step"), "of": m.get("of"),
                             "model": label if label in models else None})
        if tags:
            ckpts[v.name] = tags
    return curves, ckpts


# ---------------------------------------------------------------- main
def score(hyp_dir: Path, refs_path: Path | list[Path] | None = None, lexicon: frozenset[str] | None = None,
          rare: Callable[[str], bool] = is_rare, ckpt_dir: Path | None = None, common: bool = False,
          n_boot: int = N_BOOT) -> dict:
    refs = load_refs(refs_path or hyp_dir / "meta.json")
    lexicon = load_lexicon() if lexicon is None else lexicon
    hyps = load_hyps(hyp_dir)
    if not hyps:
        raise SystemExit(f"no *.jsonl under {hyp_dir}")
    clips: dict[str, dict[str, Clip]] = {}
    for model, rows in hyps.items():
        cs = {}
        for hid, row in rows.items():
            if hid in refs:
                r = refs[hid]
                c = score_clip(r["key"], r["accent"], r["ref"], row, lexicon, rare, r["order"])
                if c:
                    cs[c.id] = c
        clips[model] = cs
    if common:
        keep = set.intersection(*[set(c) for c in clips.values()])
        clips = {m: {k: c for k, c in cs.items() if k in keep} for m, cs in clips.items()}

    out: dict = {}
    for model, cs in clips.items():
        cl = sorted(cs.values(), key=lambda c: c.order)
        if not cl:
            continue
        e: dict = {}
        for metric, short in zip(METRICS, ("wer", "rare", "everyday", "lexicon")):
            e[metric] = point(cl, metric)
            e[f"{short}_ci_lo"], e[f"{short}_ci_hi"] = ci(cl, metric, n_boot)
        conf = [x for c in cl for x in c.conf]
        right = np.array([s for s, ok in conf if ok])
        wrong = np.array([s for s, ok in conf if not ok])
        has_tokens = any(hyps[model][k].get("tokens") for k in hyps[model])
        e["auroc"] = auroc(right, wrong) if has_tokens else None
        e["auroc_ci_lo"], e["auroc_ci_hi"] = auroc_ci(cl, n_boot) if e["auroc"] is not None else (None, None)
        e["auroc_n_right"], e["auroc_n_wrong"] = len(right), len(wrong)
        e["auroc_n_deleted"] = sum(c.deleted for c in cl)
        e["n_clips"] = len(cl)
        e["n_words"] = {k: int(pair_arrays(cl, k)[1].sum()) for k in METRICS}
        by_acc = defaultdict(list)
        for c in cl:
            by_acc[c.accent].append(c)
        e["per_accent"] = {a: {"n_clips": len(v), **{k: point(v, k) for k in METRICS}}
                           for a, v in sorted(by_acc.items())}
        # legacy keys of results/twin/scores.json first, so old readers see the same object
        legacy = ("wer", "rare_recall", "rare_ci_lo", "rare_ci_hi", "everyday_recall")
        out[model] = {k: e[k] for k in legacy} | {k: v for k, v in e.items() if k not in legacy}
    models = sorted(out)

    paired = []
    for a, b in itertools.combinations(models, 2):
        ids = sorted(set(clips[a]) & set(clips[b]), key=lambda k: clips[a][k].order)
        if not ids:
            continue
        ca, cb = [clips[a][k] for k in ids], [clips[b][k] for k in ids]
        for metric in METRICS:
            pa, pb = point(ca, metric), point(cb, metric)
            r = paired_ci(ca, cb, metric, n_boot)
            if pa is None or pb is None or r is None:
                continue
            paired.append({"a": a, "b": b, "metric": metric, "diff": pa - pb, "ci_lo": r[0], "ci_hi": r[1],
                           "n_clips": len(ids)})
    out["paired"] = paired
    if ckpt_dir:
        out["learning_curves"], out["checkpoints"] = load_ckpts(ckpt_dir, set(models))
    accents = {c.accent for cs in clips.values() for c in cs.values()}
    out["meta"] = {
        "models": models, "n_refs": len({r["key"] for r in refs.values()}),
        "n_clips": max(out[m]["n_clips"] for m in models), "n_accents": len(accents),
        "lexicon_size": len(lexicon), "rare_zipf_below": RARE_ZIPF, "bootstrap": n_boot, "seed": 0,
        "common_clips_only": common,
        "notes": "Recall counts reference word occurrences found anywhere in the hypothesis (multiset). "
                 "CIs: 95% percentile bootstrap over clips. paired.diff = a - b on clips both models scored. "
                 "auroc: lexicon words only; higher min token log-prob should mean right; deleted words "
                 "excluded; null when the model has no token log-probs.",
    }
    return out


def fmt(x: float | None) -> str:
    return "   n/a" if x is None else f"{x:6.1%}"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("hyp_dir", type=Path)
    ap.add_argument("--refs", type=Path, nargs="+", help="reference files, merged (default HYP_DIR/meta.json)")
    ap.add_argument("--out", type=Path, help="output (default HYP_DIR/scores.json)")
    ap.add_argument("--lexicon", type=Path, default=LEXICON)
    ap.add_argument("--ckpt-dir", type=Path)
    ap.add_argument("--common", action="store_true", help="score every model on the clips all models share")
    ap.add_argument("--boot", type=int, default=N_BOOT)
    a = ap.parse_args(argv)
    res = score(a.hyp_dir, a.refs, load_lexicon(a.lexicon), ckpt_dir=a.ckpt_dir, common=a.common,
                n_boot=a.boot)
    out = a.out or a.hyp_dir / "scores.json"
    out.write_text(json.dumps(res, indent=2))
    print(f"{res['meta']['n_clips']} clips, {res['meta']['n_accents']} accents, lexicon {res['meta']['lexicon_size']}")
    for m in res["meta"]["models"]:
        e = res[m]
        au = "  n/a" if e["auroc"] is None else f"{e['auroc']:.3f}"
        print(f"{m:28s} n={e['n_clips']:4d} WER {fmt(e['wer'])} | lexicon {fmt(e['lexicon_recall'])} "
              f"| rare {fmt(e['rare_recall'])} | everyday {fmt(e['everyday_recall'])} | AUROC {au}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
