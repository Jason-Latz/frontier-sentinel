"""Synthetic replay: about 8 weeks of generic background case records plus an optional hidden linked cluster.

Everything here is synthetic. Patients are pseudonyms, symptoms are drawn from one generic pool for both
background and cluster records, and the cluster is a fixed handful of linked case counts placed in time by
hand. Nothing models transmission or any specific pathogen.

  uv run python -m sentinel.replay --url http://localhost:8000 --duration 60
  uv run python -m sentinel.replay --null            # background only, alert should stay quiet
  uv run python -m sentinel.replay --cluster-size 4  # stop one short; a live record tips it over
"""

import argparse
import random
import time
import uuid
from datetime import datetime, timedelta, timezone

from .geo import Gazetteer, Village, gazetteer, norm

SYMPTOMS = ["fever", "cough", "diarrhoea", "vomiting", "headache", "rash", "fast breathing", "abdominal pain",
            "weakness", "sore throat", "joint pain", "red eyes", "loss of appetite", "bleeding gums"]
DANGER = ["unable to drink", "convulsions", "lethargic", "vomits everything", "chest indrawing"]
BACKGROUND_SIGNALS = ["out_of_protocol", "fever_rdt_negative_with_danger_sign", "treatment_failure", "death"]
PLACE_WEIGHT = {"city": 10, "town": 5, "village": 2, "hamlet": 1}
CLUSTER_HOME = "Méliandou"


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class Synth:
    def __init__(self, gaz: Gazetteer, seed: int):
        self.gaz = gaz
        self.rng = random.Random(seed)
        self.weights = [PLACE_WEIGHT.get(v.place, 1) for v in gaz.villages]

    def pseudonym(self) -> str:
        return f"pseudonym-{self.rng.getrandbits(24):06x}"

    def household(self, v: Village, n_households: int = 40) -> str:
        return f"hh-{norm(v.name)[:6]}-{self.rng.randrange(n_households):02d}"

    def record(self, t: datetime, v: Village, *, household: str | None = None, unusual: bool = False,
               signals: list[str] | None = None, events: list[dict] | None = None) -> dict:
        rng = self.rng
        symptoms = rng.sample(SYMPTOMS, rng.randint(1, 3))
        danger = rng.sample(DANGER, 1) if (unusual or rng.random() < 0.08) else []
        fever = "fever" in symptoms
        rdt = ("negative" if unusual else rng.choice(["positive", "negative"])) if fever else "not_done"
        return {
            "record_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
            "created_at": _iso(t),
            "reporter_id": f"chw-{sum(v.osm_id.encode()) % 60 + 1:03d}",
            "village": {"name": v.name, "osm_id": v.osm_id, "lat": v.lat, "lon": v.lon},
            "patient": {"ref": self.pseudonym(), "age_years": rng.choice([1, 2, 3, 4, 6, 9, 15, 24, 31, 45, 60]),
                        "sex": rng.choice(["F", "M"]), "household_ref": household or self.household(v)},
            "symptoms": symptoms,
            "onset_days_ago": rng.randint(1, 5),
            "danger_signs": danger,
            "rdt_malaria": rdt,
            "events": events or [],
            "animal_deaths_nearby": False,
            "outcome": rng.choice(["treated", "treated", "referred", "advised"]),
            "signals": signals or [],
            "transcript": "",
            "audio_uri": "",
            "model_id": "synthetic-replay",
        }

    def background(self, start: datetime, days: int, per_day: float) -> list[dict]:
        rng, out = self.rng, []
        funerals: list[tuple[datetime, Village]] = []
        for d in range(days):
            day = start + timedelta(days=d)
            if rng.random() < 0.6:
                funerals.append((day, rng.choices(self.gaz.villages, self.weights)[0]))
            for _ in range(max(0, round(rng.gauss(per_day, per_day ** 0.5)))):
                t = day + timedelta(seconds=rng.randrange(7 * 3600, 19 * 3600))
                v = rng.choices(self.gaz.villages, self.weights)[0]
                events = []
                recent = [f for f in funerals if 0 <= (t - f[0]).days <= 14]
                if recent and rng.random() < 0.06:
                    fday, fv = rng.choice(recent)
                    events = [{"type": "funeral", "date": fday.date().isoformat(), "village": fv.name}]
                elif rng.random() < 0.04:
                    events = [{"type": "market", "date": (t - timedelta(days=rng.randint(1, 6))).date().isoformat(),
                               "village": v.name}]
                unusual = rng.random() < 0.04
                out.append(self.record(t, v, unusual=unusual, events=events,
                                       signals=[rng.choice(BACKGROUND_SIGNALS)] if unusual else []))
        return out

    def cluster(self, end: datetime, size: int) -> list[dict]:
        """A hidden group of generic unusual cases linked by one funeral and shared households."""
        rng = self.rng
        home = self.gaz.resolve({"name": CLUSTER_HOME})
        neighbours = self.gaz.nearest(home, 2)
        funeral_day = (end - timedelta(days=17)).replace(hour=10, minute=0, second=0, microsecond=0)
        funeral = {"type": "funeral", "date": funeral_day.date().isoformat(), "village": home.name}
        households = [(home, self.household(home)), (home, self.household(home)),
                      (neighbours[0], self.household(neighbours[0])), (neighbours[1], self.household(neighbours[1]))]
        out = []
        for i in range(size):
            v, hh = households[i % len(households)]
            t = funeral_day + timedelta(days=4 + i * 12 / max(size, 1), hours=rng.randint(0, 8))
            attended = i < len(households) or rng.random() < 0.5
            sig = ["out_of_protocol"] + (["fever_rdt_negative_with_danger_sign"] if rng.random() < 0.6 else [])
            if i >= len(households):
                sig.append("household_cluster")
            out.append(self.record(t, v, household=hh, unusual=True, signals=sig,
                                   events=[dict(funeral)] if attended else []))
        return out


def generate(seed: int = 7, weeks: int = 8, per_day: float = 25, cluster_size: int = 7,
             end: datetime | None = None, gaz: Gazetteer | None = None) -> tuple[list[dict], set[str]]:
    """Return (records sorted by time, ids of hidden cluster records)."""
    gaz = gaz or gazetteer()
    end = end or datetime.now(timezone.utc)
    start = (end - timedelta(weeks=weeks)).replace(hour=0, minute=0, second=0, microsecond=0)
    synth = Synth(gaz, seed)
    records = synth.background(start, weeks * 7, per_day)
    hidden = synth.cluster(end, cluster_size) if cluster_size > 0 else []
    records += hidden
    records = [r for r in records if r["created_at"] <= _iso(end)]
    records.sort(key=lambda r: r["created_at"])
    return records, {r["record_id"] for r in hidden}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--duration", type=float, default=60, help="wall-clock seconds for the whole replay")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--weeks", type=int, default=8)
    ap.add_argument("--per-day", type=float, default=25)
    ap.add_argument("--cluster-size", type=int, default=7)
    ap.add_argument("--null", action="store_true", help="background only, no hidden cluster")
    ap.add_argument("--no-reset", action="store_true")
    ap.add_argument("--api-key", default=None)
    args = ap.parse_args()

    import httpx

    records, _ = generate(args.seed, args.weeks, args.per_day, 0 if args.null else args.cluster_size)
    headers = {"X-API-Key": args.api_key} if args.api_key else {}
    with httpx.Client(base_url=args.url, headers=headers, timeout=20) as client:
        if not args.no_reset:
            client.post("/reset").raise_for_status()
        t0, first = time.monotonic(), datetime.fromisoformat(records[0]["created_at"].replace("Z", "+00:00"))
        span = (datetime.fromisoformat(records[-1]["created_at"].replace("Z", "+00:00")) - first).total_seconds()
        level = "quiet"
        for i, rec in enumerate(records):
            t = datetime.fromisoformat(rec["created_at"].replace("Z", "+00:00"))
            due = (t - first).total_seconds() / max(span, 1) * args.duration
            if (wait := due - (time.monotonic() - t0)) > 0:
                time.sleep(wait)
            r = client.post("/records", json=rec)
            r.raise_for_status()
            new_level = r.json().get("alert_level", level)
            if new_level != level:
                print(f"[{rec['created_at']}] record {i + 1}/{len(records)}: alert level {level} -> {new_level}")
                level = new_level
        print(f"replayed {len(records)} records; final alert level: {level}")


if __name__ == "__main__":
    main()
