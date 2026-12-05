"""Detection benchmark. Usage: uv run python bench.py [--worlds-per-cell 150 --null-worlds 200 --jobs 8]

Same simulated worlds, five detectors, thresholds matched on false alarms per district-month.
Writes results/detection.json and results/detection.png.
"""

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from detection.detectors import ears_c2, engine_scores, scan_scores, weekly_counts
from detection.metrics import false_alarms_per_month, first_alert, summarize
from detection.scan import ScanGeometry
from detection.world import Geography, Params, simulate

OUT = Path(__file__).resolve().parent / "results"
GRID_R = [1.3, 1.6, 2.0]  # mean new cases per case (generic grid)
GRID_G = [7, 12]  # mean days between linked cases (generic grid)
BURN_IN = 70  # days of background before the cluster (baselines for C2 and the scan window)
HORIZON = 120  # days followed after the first case
NULL_DAYS = 365
SCAN_WINDOW, SCAN_MAX_DAYS = 56, 14
TARGETS = [0.02, 0.05, 0.1, 0.25, 0.5, 1.0]  # false alarms per district-month
HEADLINE = 0.1

SHORT = {
    "A_status_quo_c2": "A. Status quo, C2",
    "A_status_quo_threshold": "A'. Status quo, threshold",
    "B_weekly_no_delay_c2": "B. Weekly, no delay, C2",
    "C_records_server_rule": "C. CHW records, linked rule",
    "C_records_scan": "C'. CHW records, scan",
}
DETECTORS = {
    "A_status_quo_c2": "A. Status quo: weekly facility aggregates, delayed and incomplete, EARS C2",
    "A_status_quo_threshold": "A'. Status quo: same aggregates, district count threshold",
    "B_weekly_no_delay_c2": "B. Weekly aggregates, no delay, complete, EARS C2",
    "C_records_server_rule": "C. Daily CHW records, server linked-cluster rule",
    "C_records_scan": "C'. Daily CHW records, space-time permutation scan",
}
THRESHOLDS = {
    "A_status_quo_c2": np.round(np.arange(0.5, 12.01, 0.25), 2),
    "A_status_quo_threshold": np.arange(1, 81),
    "B_weekly_no_delay_c2": np.round(np.arange(0.5, 12.01, 0.25), 2),
    "C_records_server_rule": np.arange(2, 21),
    "C_records_scan": np.round(np.arange(2.0, 15.01, 0.1), 2),
}

_G = {}


def _geo():
    if "geo" not in _G:
        _G["geo"] = Geography()
        _G["geom"] = ScanGeometry.from_coords(_G["geo"].xy)
    return _G["geo"], _G["geom"]


def run_world(job):
    """Simulate one world and return every detector's (days, scores) plus the cluster's case onsets."""
    seed, r0, gen, null = job
    geo, geom = _geo()
    params = Params()
    if null:
        world = simulate(geo, seed, BURN_IN + NULL_DAYS, None, params=params)
    else:
        world = simulate(geo, seed, BURN_IN + HORIZON, BURN_IN, r0, gen, params=params)
    rng = np.random.default_rng(seed + 10**9)
    out = {}
    d, c = weekly_counts(world, params, True, rng)
    out["A_status_quo_c2"] = (d, ears_c2(c))
    out["A_status_quo_threshold"] = (d, c)
    d, c = weekly_counts(world, params, False, rng)
    out["B_weekly_no_delay_c2"] = (d, ears_c2(c))
    out["C_records_server_rule"] = engine_scores(world, geo, None if null else int(THRESHOLDS["C_records_server_rule"][-1]))
    out["C_records_scan"] = scan_scores(world, geom, SCAN_WINDOW, SCAN_MAX_DAYS, first_day=0 if null else BURN_IN)
    return {"seed": seed, "r0": r0, "gen": gen, "null": null, "onsets": world.cluster_onsets,
            "n_days": world.n_days, "scores": {k: (np.asarray(a), np.asarray(b, dtype=float)) for k, (a, b) in out.items()}}


def jobs(worlds_per_cell: int, null_worlds: int, seed0: int):
    out = [(seed0 + i, None, None, True) for i in range(null_worlds)]
    s = seed0 + 100_000
    for r0 in GRID_R:
        for g in GRID_G:
            for _ in range(worlds_per_cell):
                out.append((s, r0, g, False))
                s += 1
    return out


def evaluate(results, det, threshold):
    clusters = [r for r in results if not r["null"]]
    delays, sizes, alerts, r10, r30, o10, o30 = [], [], [], [], [], [], []
    for r in clusters:
        days, scores = r["scores"][det]
        on = r["onsets"]
        a = first_alert(days, scores, threshold, BURN_IN)
        alerts.append(a)
        delays.append(a - BURN_IN if a is not None else np.inf)
        sizes.append(int(np.searchsorted(on, a, side="right")) if a is not None else None)
        r10.append(len(on) >= 10)
        r30.append(len(on) >= 30)
        o10.append(on[9] if len(on) >= 10 else None)
        o30.append(on[29] if len(on) >= 30 else None)
    return summarize(delays, sizes, r10, r30, o10, o30, alerts), delays


def analyse(results, targets=TARGETS, headline=HEADLINE):
    nulls = [r for r in results if r["null"]]
    clusters = [r for r in results if not r["null"]]
    report = {"detectors": {}, "headline_false_alarms_per_district_month": headline}
    for det, label in DETECTORS.items():
        null_series = [r["scores"][det] for r in nulls]
        fa = {float(h): false_alarms_per_month(null_series, h, BURN_IN, BURN_IN + NULL_DAYS)
              for h in THRESHOLDS[det]}
        curve = []
        for h in THRESHOLDS[det]:
            s, _ = evaluate(results, det, h)
            curve.append({"threshold": float(h), "false_alarms_per_district_month": fa[float(h)], **s})
        matched = {}
        for t in targets:
            ok = [h for h in THRESHOLDS[det] if fa[float(h)] <= t]
            if not ok:
                matched[str(t)] = None
                continue
            h = float(min(ok))
            s, delays = evaluate(results, det, h)
            by_cell = {}
            for r0 in GRID_R:
                for g in GRID_G:
                    sel = [d for d, r in zip(delays, clusters) if r["r0"] == r0 and r["gen"] == g]
                    arr = np.array(sel, dtype=float)
                    by_cell[f"R={r0},G={g}"] = {
                        "n": len(sel), "median_days": float(np.median(arr)) if len(arr) and np.isfinite(arr).mean() >= 0.5 else None,
                        "detected": float(np.isfinite(arr).mean()) if len(arr) else None}
            matched[str(t)] = {"threshold": h, "false_alarms_per_district_month": fa[h], **s, "by_cell": by_cell,
                               "_delays": [None if not np.isfinite(d) else d for d in delays]}
        report["detectors"][det] = {"label": label, "roc": curve, "matched": matched}
    report["paired_days_earlier"] = paired(report, str(headline))
    return report


def paired(report, head):
    """Per-world paired difference (status quo days minus ours). A miss counts as the horizon, so the
    difference is a lower bound whenever the status quo missed."""
    out = {}
    for ours in ("C_records_server_rule", "C_records_scan"):
        for base in ("A_status_quo_c2", "A_status_quo_threshold", "B_weekly_no_delay_c2"):
            mo, mb = report["detectors"][ours]["matched"][head], report["detectors"][base]["matched"][head]
            if not mo or not mb:
                continue
            fill = lambda x: HORIZON if x is None else x  # noqa: E731
            diff = np.array([fill(b) - fill(o) for o, b in zip(mo["_delays"], mb["_delays"])], dtype=float)
            out[f"{base}_minus_{ours}"] = {
                "median_days_earlier": float(np.median(diff)),
                "p25": float(np.percentile(diff, 25)), "p75": float(np.percentile(diff, 75)),
                "share_ours_earlier": float(np.mean(diff > 0)), "share_tied": float(np.mean(diff == 0))}
    return out


def chart(report, n_cluster, n_null, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    head = str(report["headline_false_alarms_per_district_month"])
    dets = list(DETECTORS)
    colors = ["#c0392b", "#e67e22", "#7f8c8d", "#16a085", "#2980b9"]
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(13, 5.2), gridspec_kw={"width_ratios": [1.4, 1]})
    data, labels = [], []
    for det in dets:
        m = report["detectors"][det]["matched"][head]
        d = [HORIZON + 5 if x is None else x for x in m["_delays"]]
        data.append(d)
        med = "none" if m["median_days"] is None else f"{m['median_days']:.0f} d"
        labels.append(f"{SHORT[det]}\nmedian {med}")
    bp = ax.boxplot(data, orientation="horizontal", whis=(10, 90), showfliers=False, patch_artist=True, widths=0.55,
                    medianprops={"color": "k", "lw": 1.5})
    for patch, c in zip(bp["boxes"], colors):
        patch.set_facecolor(c)
        patch.set_alpha(0.75)
    ax.set_yticks(range(1, len(dets) + 1), labels, fontsize=9)
    ax.invert_yaxis()
    ax.axvline(HORIZON, color="k", lw=0.8, ls=":")
    ax.set_xlabel(f"days from first case to alert (box 25-75%, whiskers 10-90%; >{HORIZON} = missed)")
    ax.set_title(f"Days to alert at matched false alarms ({head} per district-month)", fontsize=11)
    for det, c in zip(dets, colors):
        roc = report["detectors"][det]["roc"]
        xs = [p["false_alarms_per_district_month"] for p in roc]
        ys = [p["median_days"] if p["median_days"] is not None else np.nan for p in roc]
        ax2.plot(xs, ys, "o-", ms=3, color=c, label=SHORT[det])
    ax2.axvline(float(head), color="k", lw=0.8, ls="--")
    ax2.set_xscale("symlog", linthresh=0.01)
    ax2.set_xlim(0, 3)
    ax2.set_xlabel("false alarms per district-month (null worlds)")
    ax2.set_ylabel("median days to alert")
    ax2.set_title("Tradeoff: speed vs false alarms", fontsize=11)
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3)
    fig.text(0.5, 0.01, f"Synthetic Gueckedou district, {n_cluster} cluster worlds (generic branching grid "
             f"R {GRID_R}, G {GRID_G} days) and {n_null} null worlds x {NULL_DAYS} days; generic counts only.",
             ha="center", fontsize=9)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(path, dpi=150)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--worlds-per-cell", type=int, default=150)
    ap.add_argument("--null-worlds", type=int, default=200)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    t0 = time.time()
    js = jobs(a.worlds_per_cell, a.null_worlds, a.seed)
    with ProcessPoolExecutor(a.jobs) as ex:
        results = list(ex.map(run_world, js, chunksize=4))
    report = analyse(results)
    n_cluster = sum(not r["null"] for r in results)
    n_null = len(results) - n_cluster
    a.out.mkdir(parents=True, exist_ok=True)
    chart(report, n_cluster, n_null, a.out / "detection.png")
    report.update({
        "n_cluster_worlds": n_cluster, "n_null_worlds": n_null, "null_days_per_world": NULL_DAYS,
        "district_months": n_null * NULL_DAYS / 30.44, "burn_in_days": BURN_IN, "horizon_days": HORIZON,
        "grid": {"R": GRID_R, "G_days": GRID_G}, "params": Params().__dict__, "seed": a.seed,
        "runtime_seconds": round(time.time() - t0, 1),
    })
    for det in report["detectors"].values():
        for m in det["matched"].values():
            if m:
                m["delays_days"] = m.pop("_delays")
    (a.out / "detection.json").write_text(json.dumps(report, indent=1))
    h = str(HEADLINE)
    print(f"{n_cluster} cluster + {n_null} null worlds in {report['runtime_seconds']} s; at {h} FA/district-month:")
    for k, det in report["detectors"].items():
        m = det["matched"][h]
        if m:
            print(f"  {k:24s} thr={m['threshold']:<6} FA={m['false_alarms_per_district_month']:.3f} "
                  f"median={m['median_days']} p90={m['p90_days']} det={m['detected_within_horizon']:.2f} "
                  f"P<10={m['p_detect_before_10_cases']} P<30={m['p_detect_before_30_cases']} "
                  f"cases@alert={m['median_cases_at_alert']}")
    for k, v in report["paired_days_earlier"].items():
        print(f"  {k:50s} median {v['median_days_earlier']:+.0f} d (IQR {v['p25']:.0f} to {v['p75']:.0f}), "
              f"ours earlier in {v['share_ours_earlier']:.0%}")


if __name__ == "__main__":
    main()
