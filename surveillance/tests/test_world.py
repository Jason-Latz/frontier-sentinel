import json

import numpy as np
import pytest

import bench
from detection.detectors import ears_c2, engine_scores, weekly_counts
from detection.metrics import episodes
from detection.world import Geography, Params, simulate


@pytest.fixture(scope="module")
def geo():
    return Geography()


def _sig(world):
    return [(c.day, c.place, c.household, c.unusual, c.chw_day, c.facility, tuple(c.events), c.cluster)
            for c in world.cases]


def test_world_deterministic_by_seed(geo):
    a = simulate(geo, 11, 160, 70, 1.6, 10)
    b = simulate(geo, 11, 160, 70, 1.6, 10)
    c = simulate(geo, 12, 160, 70, 1.6, 10)
    assert _sig(a) == _sig(b) and a.cluster_onsets == b.cluster_onsets
    assert _sig(a) != _sig(c)


def test_cluster_shape(geo):
    w = simulate(geo, 3, 190, 70, 2.0, 7)
    cl = [c for c in w.cases if c.cluster]
    assert len(w.cluster_onsets) >= 10 and w.cluster_onsets[0] == 70
    assert any(c.events and c.events[0][0] == "funeral" for c in cl)
    hh = [c.household for c in cl]
    assert len(set(hh)) < len(hh), "some cluster cases share a household"


def test_background_weekly_and_seasonal(geo):
    w = simulate(geo, 5, 728)
    days = np.array([c.day for c in w.cases])
    by_dow = np.bincount(days % 7, minlength=7)
    assert by_dow[6] < 0.75 * by_dow[:5].mean()
    rate = 30 * 0.04
    assert abs(len(days) / 728 - rate) < 0.2 * rate


def test_status_quo_delay_and_incompleteness(geo):
    w = simulate(geo, 6, 365)
    p = Params()
    d_late, c_late = weekly_counts(w, p, True, np.random.default_rng(0))
    d_now, c_now = weekly_counts(w, p, False, np.random.default_rng(0))
    assert (d_late - d_now == p.review_lag_days).all()
    assert c_late.sum() < c_now.sum()
    assert 0.6 < c_late.sum() / c_now.sum() < 0.9


def test_ears_c2_flags_spike():
    counts = np.array([5, 6, 4, 5, 6, 5, 4, 5, 6, 5, 20], dtype=float)
    z = ears_c2(counts)
    assert np.isinf(z[:9]).all() and z[10] > 3


def test_server_rule_fires_on_cluster(geo):
    w = simulate(geo, 8, 190, 70, 2.0, 7)
    days, scores = engine_scores(w, geo)
    assert scores[days >= 70].max() >= 5


def test_episodes_merge():
    assert episodes([1, 2, 3, 20, 27, 40]) == 4
    assert episodes(range(0, 70)) == 10


def test_benchmark_deterministic_small(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "NULL_DAYS", 120)
    js = bench.jobs(2, 2, seed0=7)[:3] + bench.jobs(2, 2, seed0=7)[-1:]
    r1 = [bench.run_world(j) for j in js]
    r2 = [bench.run_world(j) for j in js]
    for a, b in zip(r1, r2):
        for k in a["scores"]:
            assert np.array_equal(a["scores"][k][1], b["scores"][k][1])
    rep = json.dumps(bench.analyse(r1, targets=[1.0], headline=1.0), sort_keys=True, default=str)
    assert rep == json.dumps(bench.analyse(r2, targets=[1.0], headline=1.0), sort_keys=True, default=str)
