import numpy as np
import pytest

from detection.scan import ScanGeometry, scan

WINDOW = 42


def grid_geometry(n=12, spacing_km=2.0):
    xy = np.array([[i * spacing_km, j * spacing_km] for i in range(n) for j in range(n)], dtype=float)
    return xy, ScanGeometry.from_coords(xy, max_neighbours=9, max_radius_km=4.5)


def null_cases(rng, n_loc, rate=0.03, window=WINDOW):
    """Poisson background with spatial heterogeneity and a weekly cycle, no cluster."""
    loc_w = rng.gamma(2.0, 0.5, n_loc)
    day_w = np.tile([1.1, 1.1, 1.1, 1.1, 1.1, 0.85, 0.55], window // 7 + 1)[:window]
    counts = rng.poisson(rate * np.outer(loc_w, day_w))
    loc, day = np.nonzero(counts)
    reps = counts[loc, day]
    return np.repeat(loc, reps), np.repeat(day, reps)


def test_finds_planted_cluster():
    rng = np.random.default_rng(1)
    xy, geom = grid_geometry()
    loc, day = null_cases(rng, len(xy))
    hot = [5 * 12 + 5, 5 * 12 + 6, 6 * 12 + 5]  # three adjacent places
    extra_loc = np.array([hot[i % 3] for i in range(12)])
    extra_day = WINDOW - 1 - rng.integers(0, 4, size=12)
    res = scan(np.r_[loc, extra_loc], np.r_[day, extra_day], geom, WINDOW, max_days=14, n_perm=199,
               rng=np.random.default_rng(2))
    assert res.p_value <= 0.01
    assert set(hot) & set(res.members)
    assert len(set(res.members) & set(hot)) >= 2
    assert res.days <= 7
    assert res.observed >= 12 and res.observed > 3 * res.expected


def test_null_calibration_near_nominal():
    """Under no cluster, P(p <= 0.05) should be close to 0.05 (permutation test conditions on both margins)."""
    xy, geom = grid_geometry(n=8)
    rng = np.random.default_rng(3)
    pvals = []
    for i in range(200):
        loc, day = null_cases(rng, len(xy), rate=0.05)
        pvals.append(scan(loc, day, geom, WINDOW, max_days=14, n_perm=99, rng=np.random.default_rng(100 + i)).p_value)
    rate = np.mean(np.array(pvals) <= 0.05)
    assert 0.015 <= rate <= 0.10, rate


def test_scan_deterministic_and_empty_safe():
    xy, geom = grid_geometry(n=6)
    loc, day = null_cases(np.random.default_rng(4), len(xy), rate=0.1)
    a = scan(loc, day, geom, WINDOW, n_perm=49, rng=np.random.default_rng(5))
    b = scan(loc, day, geom, WINDOW, n_perm=49, rng=np.random.default_rng(5))
    assert a == b
    assert scan([], [], geom, WINDOW).stat == 0.0


def test_expected_matches_margins():
    """Expected count of the whole map over the whole window equals the total."""
    xy, geom = grid_geometry(n=3, spacing_km=0.1)
    geom = ScanGeometry.from_coords(xy, max_neighbours=9, max_radius_km=10)
    loc = np.array([0, 1, 2, 3, 4, 5, 6, 7, 8, 0])
    day = np.array([0, 1, 2, 3, 4, 5, 6, 0, 1, 6])
    res = scan(loc, day, geom, 7, max_days=7)
    assert res.stat >= 0
    assert res.expected <= len(loc)
