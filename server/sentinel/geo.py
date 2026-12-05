"""Cached OpenStreetMap places for Gueckedou prefecture, Guinea (see dashboard/tools/build_villages.py)."""

import json
import math
import os
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DASHBOARD_DIR = Path(os.environ.get("DASHBOARD_DIR", Path(__file__).resolve().parents[2] / "dashboard"))
GEOJSON = DASHBOARD_DIR / "geo" / "gueckedou.geojson"
PLACE_RANK = {"city": 0, "town": 1, "village": 2, "hamlet": 3}


@dataclass(frozen=True)
class Village:
    osm_id: str
    name: str
    lat: float
    lon: float
    place: str


def norm(text: str | None) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", text.lower())


def km(a: Village, b: Village) -> float:
    dlat = math.radians(b.lat - a.lat)
    dlon = math.radians(b.lon - a.lon) * math.cos(math.radians((a.lat + b.lat) / 2))
    return 6371.0 * math.hypot(dlat, dlon)


class Gazetteer:
    def __init__(self, villages: list[Village]):
        self.villages = villages
        self.by_id = {v.osm_id: v for v in villages}
        self.by_name: dict[str, Village] = {}
        for v in sorted(villages, key=lambda v: PLACE_RANK.get(v.place, 9)):
            self.by_name.setdefault(norm(v.name), v)

    def resolve(self, village: dict | None) -> Village | None:
        village = village or {}
        if (v := self.by_id.get(village.get("osm_id") or "")) is not None:
            return v
        if (v := self.by_name.get(norm(village.get("name")))) is not None:
            return v
        lat, lon = village.get("lat"), village.get("lon")
        if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
            name = village.get("name") or f"{lat:.3f},{lon:.3f}"
            return Village(f"name/{norm(name)}", name, float(lat), float(lon), "unknown")
        return None

    def nearest(self, v: Village, n: int) -> list[Village]:
        return sorted((o for o in self.villages if o.osm_id != v.osm_id), key=lambda o: km(v, o))[:n]


@lru_cache(maxsize=1)
def gazetteer() -> Gazetteer:
    data = json.loads(GEOJSON.read_text())
    villages = [
        Village(p["osm_id"], p["name"], f["geometry"]["coordinates"][1], f["geometry"]["coordinates"][0], p["place"])
        for f in data["features"]
        if (p := f["properties"])["kind"] == "village"
    ]
    return Gazetteer(villages)
