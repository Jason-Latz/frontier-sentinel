"""Prospective space-time permutation scan statistic (Kulldorff et al. 2005, PLoS Med 2(3):e59).

Cases are (location, day) pairs inside a study window that ends today. Candidate clusters are cylinders:
a circle around one location (that location plus its k nearest neighbours, up to a radius cap) times a time
interval that ends today. The expected count of a cylinder comes only from the margins of the case table
(cases per location times cases per day over all cases), so no population data or baseline model is needed,
and purely spatial or purely temporal variation (market towns, weekends, seasons) cancels out. Significance
comes from Monte Carlo: shuffle the day labels among cases (both margins stay fixed) and rescan.
"""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ScanGeometry:
    """Neighbour lists for every candidate centre, nearest first, centre itself at column 0."""

    neighbours: np.ndarray  # (V, K) int location indices
    valid: np.ndarray  # (V, K) bool, False where the neighbour is beyond the radius cap

    @classmethod
    def from_coords(cls, xy_km: np.ndarray, max_neighbours: int = 10, max_radius_km: float = 8.0):
        d = np.sqrt(((xy_km[:, None, :] - xy_km[None, :, :]) ** 2).sum(-1))
        k = min(max_neighbours, len(xy_km))
        order = np.argsort(d, axis=1, kind="stable")[:, :k]
        valid = np.take_along_axis(d, order, axis=1) <= max_radius_km
        valid[:, 0] = True
        return cls(order, valid)


@dataclass(frozen=True)
class ScanResult:
    stat: float
    center: int
    n_locations: int
    days: int
    observed: int
    expected: float
    members: tuple[int, ...]
    p_value: float | None = None


def _counts(loc: np.ndarray, day: np.ndarray, n_loc: int, window: int) -> np.ndarray:
    c = np.zeros((n_loc, window), dtype=np.int64)
    np.add.at(c, (loc, day), 1)
    return c


def _stats(counts: np.ndarray, geom: ScanGeometry, max_days: int, nv_cum, nd_cum, n_total):
    """Log likelihood ratio for every cylinder (centre, k, length). counts: (V, W), last column = today."""
    recent = counts[:, ::-1][:, :max_days].cumsum(axis=1)  # (V, L): cases in the last 1..L days
    obs = recent[geom.neighbours].cumsum(axis=1).astype(float)  # (V, K, L)
    exp = nv_cum[:, :, None] * nd_cum[None, None, :] / n_total
    with np.errstate(divide="ignore", invalid="ignore"):
        inside = np.where(obs > 0, obs * np.log(obs / exp), 0.0)
        rest = n_total - obs
        outside = np.where(rest > 0, rest * np.log(rest / (n_total - exp)), 0.0)
        llr = inside + outside
    llr = np.where((obs > exp) & geom.valid[:, :, None], llr, 0.0)
    return np.nan_to_num(llr, nan=0.0, posinf=0.0), obs, exp


def scan(loc, day, geom: ScanGeometry, window: int, max_days: int = 14, n_perm: int = 0,
         rng: np.random.Generator | None = None) -> ScanResult:
    """Scan cases at locations `loc` on days `day` (0..window-1, window-1 = today) for a cluster ending today.

    With n_perm > 0 the p-value is the Monte Carlo rank of the observed maximum among permuted maxima.
    """
    loc = np.asarray(loc, dtype=np.int64)
    day = np.asarray(day, dtype=np.int64)
    n_loc = geom.neighbours.shape[0]
    n_total = len(loc)
    if n_total < 2:
        return ScanResult(0.0, -1, 0, 0, 0, 0.0, (), 1.0 if n_perm else None)
    max_days = min(max_days, window)
    counts = _counts(loc, day, n_loc, window)
    nv = counts.sum(axis=1).astype(float)
    nd = counts.sum(axis=0)[::-1][:max_days].cumsum().astype(float)
    nv_cum = nv[geom.neighbours].cumsum(axis=1)
    llr, obs, exp = _stats(counts, geom, max_days, nv_cum, nd, n_total)
    c, k, length = np.unravel_index(int(np.argmax(llr)), llr.shape)
    best = float(llr[c, k, length])
    p = None
    if n_perm:
        rng = rng or np.random.default_rng(0)
        ge = 0
        for _ in range(n_perm):
            perm = _counts(loc, rng.permutation(day), n_loc, window)
            ge += _stats(perm, geom, max_days, nv_cum, nd, n_total)[0].max() >= best - 1e-9
        p = (ge + 1) / (n_perm + 1)
    members = tuple(int(m) for m in geom.neighbours[c, : k + 1][geom.valid[c, : k + 1]])
    return ScanResult(best, int(c), len(members), int(length) + 1, int(obs[c, k, length]),
                      float(exp[c, k, length]), members, p)
