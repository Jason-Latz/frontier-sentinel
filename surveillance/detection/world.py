"""Seeded synthetic worlds on the Gueckedou district map (927 real OpenStreetMap places, see server/).

Background: every place has Poisson counts of ill people per day, scaled by place size, a weekly cycle (fewer
visits at weekends) and a seasonal wave. A small share of background cases look unusual (any contract signal).
Cluster: a generic branching process (each case causes a random number of later cases, mean R, spaced by a
generic delay of mean G days) seeded at one household, with one shared funeral early on. Cases spread to the
same household, the same village, or a nearby village. R and G are plain grid values, not any pathogen's.

Every case is drawn once and then observed two ways: by a community health worker (record level, daily) and by
the health facility (counted into weekly aggregates). Both channels see the same people.
"""

import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

SERVER = Path(__file__).resolve().parents[2] / "server"
if str(SERVER) not in sys.path:
    sys.path.insert(0, str(SERVER))

from sentinel.geo import Gazetteer, gazetteer  # noqa: E402

PLACE_WEIGHT = {"city": 10, "town": 5, "village": 2, "hamlet": 1}
DOW = np.array([1.1, 1.1, 1.1, 1.1, 1.1, 0.85, 0.55])  # Mon..Sun, mean 1.0
HOUSEHOLDS_PER_PLACE = 40


@dataclass(frozen=True)
class Params:
    background_per_day: float = 30.0  # ill people seen per day across the district (mean)
    background_unusual: float = 0.04  # share of background cases with a warning signal
    seasonal_amp: float = 0.3  # +-30% seasonal wave
    p_chw: float = 0.7  # case is seen by a CHW who files a record
    p_facility: float = 0.5  # case attends a health facility (counted in weekly aggregates)
    p_cluster_unusual: float = 0.7  # cluster case presents with a warning signal
    p_report_event: float = 0.8  # funeral attendee mentions the funeral to the CHW
    p_attendee_far: float = 0.0  # funeral attendee comes from anywhere in the district, not next door
    p_report_household: float = 1.0  # CHW records the household so cases in one home link
    n_facilities: int = 15
    facility_report_on_time: float = 0.75  # facility weekly report reaches the district review
    review_lag_days: int = 7  # district reviews week w seven days after it ends
    background_funerals_per_day: float = 0.6
    p_background_funeral: float = 0.06
    p_background_market: float = 0.04
    cluster_cap: int = 200


@dataclass
class Case:
    day: int  # day the case seeks care (onset plus care-seeking delay)
    place: int
    household: str
    unusual: bool
    chw_day: int | None  # day the CHW record reaches the server, None if never seen
    facility: bool
    events: list = field(default_factory=list)  # (type, place, day)
    cluster: bool = False
    signals: tuple = ()


@dataclass
class World:
    n_days: int
    doy0: int
    cases: list
    cluster_start: int | None
    cluster_onsets: list  # sorted onset days of cluster cases
    facility_of: np.ndarray
    seed: int


class Geography:
    def __init__(self, gaz: Gazetteer | None = None, n_facilities: int = 15):
        self.gaz = gaz or gazetteer()
        v = self.gaz.villages
        self.villages = v
        lat0 = float(np.mean([x.lat for x in v]))
        self.xy = np.array([[x.lon * 111.32 * math.cos(math.radians(lat0)), x.lat * 110.57] for x in v])
        w = np.array([PLACE_WEIGHT.get(x.place, 1) for x in v], dtype=float)
        self.weight = w / w.sum()
        d = np.sqrt(((self.xy[:, None] - self.xy[None]) ** 2).sum(-1))
        self.near = np.argsort(d, axis=1, kind="stable")[:, 1:9]
        self.facility_of = self._facilities(n_facilities)

    def _facilities(self, k: int) -> np.ndarray:
        """Facility catchments: weighted k-means of places (fixed seed), each place reports to one facility."""
        rng = np.random.default_rng(12345)
        centres = self.xy[rng.choice(len(self.xy), k, replace=False, p=self.weight)]
        for _ in range(25):
            lab = np.argmin(((self.xy[:, None] - centres[None]) ** 2).sum(-1), axis=1)
            for j in range(k):
                if (m := lab == j).any():
                    centres[j] = np.average(self.xy[m], axis=0, weights=self.weight[m])
        return lab


def _care_delay(rng) -> int:
    return int(rng.choice(4, p=[0.35, 0.35, 0.2, 0.1]))


def _upload_delay(rng) -> int:
    return int(rng.choice(4, p=[0.6, 0.25, 0.1, 0.05]))


def _background(geo: Geography, p: Params, rng, n_days: int, doy0: int) -> list:
    cases = []
    funerals = []
    for t in range(n_days):
        if rng.random() < p.background_funerals_per_day:
            funerals.append((t, int(rng.choice(len(geo.weight), p=geo.weight))))
        season = 1 + p.seasonal_amp * math.sin(2 * math.pi * (doy0 + t) / 365.25)
        n = rng.poisson(p.background_per_day * season * DOW[t % 7])
        places = rng.choice(len(geo.weight), size=n, p=geo.weight)
        unusual = rng.random(n) < p.background_unusual
        recent = [f for f in funerals if 0 <= t - f[0] <= 14]
        for place, u in zip(places, unusual):
            if not u:
                continue  # usual cases never reach either detector's unusual count
            events = []
            r = rng.random()
            if recent and r < p.p_background_funeral:
                fd, fp = recent[rng.integers(len(recent))]
                events = [("funeral", fp, fd)]
            elif r < p.p_background_funeral + p.p_background_market:
                events = [("market", int(place), t - int(rng.integers(1, 7)))]
            seen = rng.random() < p.p_chw
            cases.append(Case(
                day=t, place=int(place), household=f"hh-{place}-{rng.integers(HOUSEHOLDS_PER_PLACE)}",
                unusual=True, chw_day=t + _upload_delay(rng) if seen else None,
                facility=bool(rng.random() < p.p_facility), events=events,
                signals=(str(rng.choice(["out_of_protocol", "fever_rdt_negative_with_danger_sign",
                                         "treatment_failure", "death"])),)))
    return cases


def _cluster(geo: Geography, p: Params, rng, start: int, n_days: int, r0: float, gen_days: float):
    """Generic branching process. Returns (onsets, cluster cases); onsets include non-unusual cases."""
    n_places = len(geo.weight)
    home = int(rng.choice(n_places, p=geo.weight))
    hh_counter = [0]

    def new_hh(place):
        hh_counter[0] += 1
        return f"chh-{place}-{hh_counter[0]}"

    funeral_day = start + int(rng.integers(5, 9))
    funeral = ("funeral", home, funeral_day)
    queue = [(start, home, new_hh(home), True, False)]  # (onset, place, household, is_index, at_funeral)
    people = []
    while queue and len(people) < p.cluster_cap:
        queue.sort(key=lambda x: x[0])
        onset, place, hh, is_index, at_funeral = queue.pop(0)
        if onset >= n_days:
            continue
        people.append((onset, place, hh, at_funeral))
        n_off = rng.negative_binomial(1, 1 / (1 + r0))  # geometric offspring, mean r0
        for _ in range(n_off):
            gap = max(1, int(round(rng.gamma(2.0, gen_days / 2.0))))
            if is_index and rng.random() < 0.7:
                if p.p_attendee_far and rng.random() < p.p_attendee_far:
                    attendee = int(rng.choice(n_places, p=geo.weight))
                else:
                    attendee = int(home if rng.random() < 0.5 else geo.near[home][rng.integers(4)])
                queue.append((funeral_day + gap, attendee, new_hh(attendee), False, True))
                continue
            r = rng.random()
            if r < 0.4:
                queue.append((onset + gap, place, hh, False, False))
            elif r < 0.7:
                queue.append((onset + gap, place, new_hh(place), False, False))
            else:
                nb = int(geo.near[place][rng.integers(8)])
                queue.append((onset + gap, nb, new_hh(nb), False, False))
    people.sort(key=lambda x: x[0])
    cases, seen_hh = [], set()
    for onset, place, hh, at_funeral in people:
        unusual = rng.random() < p.p_cluster_unusual
        signals = []
        if unusual:
            signals = ["out_of_protocol"] + (["household_cluster"] if hh in seen_hh else [])
        seen_hh.add(hh)
        day = onset + _care_delay(rng)
        seen = rng.random() < p.p_chw
        events = [funeral] if at_funeral and rng.random() < p.p_report_event else []
        recorded_hh = hh if rng.random() < p.p_report_household else f"{hh}-unrecorded-{len(cases)}"
        cases.append(Case(day=day, place=place, household=recorded_hh, unusual=unusual,
                          chw_day=day + _upload_delay(rng) if seen else None,
                          facility=bool(rng.random() < p.p_facility), events=events, cluster=True,
                          signals=tuple(signals)))
    return [x[0] for x in people], cases


def simulate(geo: Geography, seed: int, n_days: int, cluster_start: int | None = None, r0: float = 1.6,
             gen_days: float = 10.0, params: Params = Params(), min_cluster: int = 10) -> World:
    """One world. With cluster_start, the cluster is redrawn until it reaches min_cluster cases in the horizon."""
    rng = np.random.default_rng(seed)
    doy0 = int(rng.integers(365))
    cases = _background(geo, params, rng, n_days, doy0)
    onsets = []
    if cluster_start is not None:
        for _ in range(1000):
            onsets, ccases = _cluster(geo, params, rng, cluster_start, n_days, r0, gen_days)
            if len(onsets) >= min_cluster:
                break
        cases += ccases
    cases.sort(key=lambda c: c.day)
    return World(n_days, doy0, cases, cluster_start, sorted(onsets), geo.facility_of, seed)
