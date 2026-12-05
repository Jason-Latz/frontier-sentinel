"""Record graph and linked-cluster alert.

Every case record becomes a node linked to its household, its village and any events it reports
(a funeral, a market day). Unusual cases (any warning signal from the contract) inside a rolling window
are joined when they share a household, share an event, or were seen within a few days in the same or a
nearby village. A joined group of unusual cases that crosses the size threshold raises an alert.

This counts generic linked cases only. It never models any specific pathogen.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from .geo import Gazetteer, Village, km, norm

UNUSUAL_SIGNALS = {
    "out_of_protocol",
    "fever_rdt_negative_with_danger_sign",
    "treatment_failure",
    "household_cluster",
    "death",
    "animal_die_off",
}


@dataclass
class Settings:
    window_days: int = 21
    colocate_days: int = 7
    nearby_km: float = 2.0
    event_date_slack_days: int = 3
    watch_size: int = 3
    alert_size: int = 5
    min_households: int = 2


@dataclass
class Rec:
    data: dict
    t: datetime
    village: Village | None
    household: str | None
    events: list[str]
    unusual: bool


def parse_time(value) -> datetime:
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            dt = datetime.now(timezone.utc)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def parse_date(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


class _DSU:
    def __init__(self, items):
        self.p = {i: i for i in items}

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


@dataclass
class Engine:
    gaz: Gazetteer
    settings: Settings = field(default_factory=Settings)

    def __post_init__(self):
        self.reset()

    def reset(self):
        self.records: dict[str, Rec] = {}
        self.order: list[str] = []
        self.nodes: dict[str, dict] = {}
        self.events_by_key: dict[tuple[str, str], list[tuple[date, str]]] = {}
        self.fired: dict[str, dict] = {}
        self.alert = {"level": "quiet", "clusters": [], "settings": self.settings.__dict__}

    # graph -------------------------------------------------------------
    def _node(self, node_id: str, kind: str, label: str, **extra) -> dict:
        if node_id not in self.nodes:
            self.nodes[node_id] = {"id": node_id, "kind": kind, "label": label, **extra}
        return self.nodes[node_id]

    def _event_node(self, ev: dict, home: Village | None) -> str | None:
        etype = norm(ev.get("type")) or "event"
        ev_village = self.gaz.resolve({"name": ev.get("village")}) if ev.get("village") else home
        vkey = ev_village.osm_id if ev_village else norm(ev.get("village"))
        d = parse_date(ev.get("date"))
        known = self.events_by_key.setdefault((etype, vkey), [])
        if d is not None:
            for kd, node_id in known:
                if abs((kd - d).days) <= self.settings.event_date_slack_days:
                    return node_id
        node_id = f"event:{etype}:{vkey}:{d or 'undated'}"
        vname = ev_village.name if ev_village else (ev.get("village") or "?")
        self._node(node_id, "event", f"{ev.get('type', 'event')} in {vname}" + (f" {d:%b %d}" if d else ""),
                   type=etype, village=vname, date=str(d) if d else None)
        known.append((d or date.min, node_id))
        return node_id

    def add(self, record: dict) -> tuple[dict, list[dict]]:
        """Add a record. Returns (feed payload, newly fired alerts)."""
        rid = record["record_id"]
        existing = rid in self.records  # follow-up answers update the same record
        village = self.gaz.resolve(record.get("village"))
        patient = record.get("patient") or {}
        hh = patient.get("household_ref")
        signals = [s for s in record.get("signals") or [] if isinstance(s, str)]
        unusual = bool(UNUSUAL_SIGNALS.intersection(signals))

        edges = []
        new_nodes_before = set(self.nodes)
        if village:
            self._node(f"village:{village.osm_id}", "village", village.name, lat=village.lat, lon=village.lon)
            edges.append({"source": rid, "target": f"village:{village.osm_id}", "kind": "village"})
        household = f"household:{hh}" if hh else None
        if household:
            self._node(household, "household", hh)
            edges.append({"source": rid, "target": household, "kind": "household"})
        event_ids = []
        for ev in record.get("events") or []:
            if isinstance(ev, dict) and (node_id := self._event_node(ev, village)):
                event_ids.append(node_id)
                edges.append({"source": rid, "target": node_id, "kind": "event"})

        compact = {
            "record_id": rid,
            "created_at": record.get("created_at"),
            "reporter_id": record.get("reporter_id"),
            "village": {"name": village.name, "osm_id": village.osm_id, "lat": village.lat, "lon": village.lon}
            if village else record.get("village"),
            "patient": {k: patient.get(k) for k in ("ref", "age_years", "sex", "household_ref")},
            "symptoms": record.get("symptoms") or [],
            "danger_signs": record.get("danger_signs") or [],
            "rdt_malaria": record.get("rdt_malaria"),
            "events": record.get("events") or [],
            "outcome": record.get("outcome"),
            "signals": signals,
            "unusual": unusual,
            "live": not str(record.get("model_id") or "").startswith("synthetic"),
            "model_id": record.get("model_id"),
            "transcript": (record.get("transcript") or "")[:400],
            "transcript_draft": (record.get("transcript_draft") or "")[:400] or None,
        }
        self.records[rid] = Rec(compact, parse_time(record.get("created_at")), village, household, event_ids, unusual)
        if not existing:
            self.order.append(rid)
        new_nodes = [self.nodes[n] for n in self.nodes if n not in new_nodes_before]

        fired = self._detect()
        payload = {"record": compact, "nodes": new_nodes, "edges": edges, "alert": self.alert, "updated": existing}
        return payload, fired

    # detection ---------------------------------------------------------
    def _linked(self, a: Rec, b: Rec) -> str | None:
        if a.household and a.household == b.household:
            return "household"
        if set(a.events) & set(b.events):
            return "event"
        if a.village and b.village and abs((a.t - b.t).total_seconds()) <= self.settings.colocate_days * 86400:
            if a.village.osm_id == b.village.osm_id or km(a.village, b.village) <= self.settings.nearby_km:
                return "nearby"
        return None

    def _detect(self) -> list[dict]:
        s = self.settings
        if not self.records:
            return []
        anchor = max(r.t for r in self.records.values())
        start = anchor - timedelta(days=s.window_days)
        recent = [rid for rid in self.order if self.records[rid].unusual and self.records[rid].t >= start]
        dsu = _DSU(recent)
        links = []
        for i, a in enumerate(recent):
            for b in recent[i + 1:]:
                if kind := self._linked(self.records[a], self.records[b]):
                    dsu.union(a, b)
                    links.append((a, b, kind))
        groups: dict[str, list[str]] = {}
        for rid in recent:
            groups.setdefault(dsu.find(rid), []).append(rid)

        clusters, fired = [], []
        for members in groups.values():
            if len(members) < s.watch_size:
                continue
            members.sort(key=lambda r: self.records[r].t)
            recs = [self.records[r] for r in members]
            households = {r.household for r in recs if r.household}
            villages = sorted({r.village.name for r in recs if r.village})
            ev_counts: dict[str, int] = {}
            for r in recs:
                for e in dict.fromkeys(r.events):
                    ev_counts[e] = ev_counts.get(e, 0) + 1
            shared = [self.nodes[e]["label"] for e, c in sorted(ev_counts.items(), key=lambda x: -x[1]) if c >= 2]
            level = "alert" if len(members) >= s.alert_size and len(households) >= s.min_households else "watch"
            cid = members[0]
            mset = set(members)
            cluster = {
                "id": cid,
                "level": level,
                "size": len(members),
                "record_ids": members,
                "villages": villages,
                "households": len(households),
                "shared_events": shared,
                "first_case": recs[0].data["created_at"],
                "last_case": recs[-1].data["created_at"],
                "links": [{"a": a, "b": b, "kind": k} for a, b, k in links if a in mset],
                "summary": self._summary(len(members), villages, len(households), shared),
            }
            if level == "alert" and cid not in self.fired:
                self.fired[cid] = {"fired_at_record": self.order[-1], "fired_at": recs[-1].data["created_at"]}
                fired.append(cluster)
            cluster["fired"] = self.fired.get(cid)
            clusters.append(cluster)
        clusters.sort(key=lambda c: (c["level"] != "alert", -c["size"]))
        level = clusters[0]["level"] if clusters else "quiet"
        self.alert = {"level": level, "clusters": clusters, "settings": s.__dict__}
        return fired

    @staticmethod
    def _summary(n: int, villages: list[str], households: int, shared: list[str]) -> str:
        where = ", ".join(villages[:3]) + (f" and {len(villages) - 3} more" if len(villages) > 3 else "")
        text = f"{n} linked unusual cases in {where} ({len(villages)} villages, {households} households)"
        if shared:
            text += f"; shared event: {shared[0]}"
        return text

    def snapshot(self) -> dict:
        return {
            "records": [self.records[r].data for r in self.order],
            "nodes": list(self.nodes.values()),
            "edges": [
                {"source": rid, "target": t, "kind": k}
                for rid in self.order
                for t, k in self._edges_of(self.records[rid])
            ],
            "alert": self.alert,
        }

    @staticmethod
    def _edges_of(r: Rec):
        if r.village:
            yield f"village:{r.village.osm_id}", "village"
        if r.household:
            yield r.household, "household"
        for e in r.events:
            yield e, "event"
