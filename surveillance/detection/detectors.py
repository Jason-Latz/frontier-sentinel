"""Alarm scores per decision day for each detector, computed on the same world.

Each function returns (decision_days, scores). An alarm is raised on a decision day when score >= threshold;
thresholds are swept later so every detector can be compared at the same false alarm rate.
"""

from datetime import datetime, timedelta, timezone

import numpy as np

from .scan import ScanGeometry, scan
from .world import Geography, Params, World  # puts server/ on sys.path

from sentinel.engine import Engine, Settings  # noqa: E402  isort: skip

EPOCH = datetime(2026, 1, 5, tzinfo=timezone.utc)  # a Monday; day 0 of every world


def weekly_counts(world: World, params: Params, delayed: bool, rng: np.random.Generator):
    """District weekly aggregate of unusual facility cases as the district sees it at review time.

    delayed=True (status quo): each facility's weekly report reaches the review with probability
    params.facility_report_on_time, and week w is reviewed params.review_lag_days after it ends.
    delayed=False: every report is complete and the week is reviewed the day it ends.
    """
    n_weeks = world.n_days // 7
    per_fac = np.zeros((n_weeks, int(world.facility_of.max()) + 1))
    for c in world.cases:
        if c.unusual and c.facility and c.day < n_weeks * 7:
            per_fac[c.day // 7, world.facility_of[c.place]] += 1
    if delayed:
        per_fac *= rng.random(per_fac.shape) < params.facility_report_on_time
    counts = per_fac.sum(axis=1)
    days = np.arange(n_weeks) * 7 + 6 + (params.review_lag_days if delayed else 0)
    return days, counts


def ears_c2(counts: np.ndarray, guard: int = 2, baseline: int = 7, sd_floor: float = 1.0) -> np.ndarray:
    """CDC EARS C2 on weekly counts: z of this week against weeks t-9..t-3 (2-week guard band)."""
    z = np.full(len(counts), -np.inf)
    for t in range(guard + baseline, len(counts)):
        b = counts[t - guard - baseline: t - guard]
        z[t] = (counts[t] - b.mean()) / max(b.std(ddof=1), sd_floor)
    return z


def _record(i: int, c, geo: Geography) -> dict:
    v = geo.villages[c.place]
    t = EPOCH + timedelta(days=c.chw_day, hours=8 + i % 10)
    return {
        "record_id": f"r{i}",
        "created_at": t.isoformat().replace("+00:00", "Z"),
        "village": {"osm_id": v.osm_id, "name": v.name},
        "patient": {"household_ref": c.household},
        "events": [{"type": e[0], "village": geo.villages[e[1]].name,
                    "date": (EPOCH + timedelta(days=e[2])).date().isoformat()} for e in c.events],
        "signals": list(c.signals),
        "model_id": "synthetic-detection",
    }


def engine_scores(world: World, geo: Geography, stop_at: int | None = None):
    """The server's linked-cluster rule (server/sentinel/engine.py), fed daily CHW records.

    Score on a day = size of the largest linked group of unusual cases spanning >= min_households households,
    i.e. the alert fires at threshold s exactly when the server would fire with alert_size = s.
    """
    settings = Settings(watch_size=2)
    eng = Engine(geo.gaz, settings)
    recs = sorted((c for c in world.cases if c.chw_day is not None and c.unusual and c.chw_day < world.n_days),
                  key=lambda c: c.chw_day)
    days, scores = [], []
    i = 0
    for d in range(world.n_days):
        added = False
        while i < len(recs) and recs[i].chw_day == d:
            eng.add(_record(i, recs[i], geo))
            i += 1
            added = True
        if not added:
            continue
        best = max((c["size"] for c in eng.alert["clusters"] if c["households"] >= settings.min_households),
                   default=0)
        days.append(d)
        scores.append(best)
        if stop_at is not None and world.cluster_start is not None and d >= world.cluster_start and best >= stop_at:
            break
    return np.array(days, dtype=int), np.array(scores, dtype=float)


def scan_scores(world: World, geom: ScanGeometry, window: int = 56, max_days: int = 14, first_day: int = 0):
    """Daily prospective space-time permutation scan over the last `window` days of CHW records."""
    recs = [(c.chw_day, c.place) for c in world.cases if c.chw_day is not None and c.unusual]
    rd = np.array([r[0] for r in recs], dtype=int)
    rp = np.array([r[1] for r in recs], dtype=int)
    days = np.arange(max(window - 1, first_day), world.n_days)
    scores = np.zeros(len(days))
    for j, t in enumerate(days):
        m = (rd <= t) & (rd > t - window)
        scores[j] = scan(rp[m], rd[m] - (t - window + 1), geom, window, max_days).stat
    return days, scores
