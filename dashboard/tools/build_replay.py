"""Regenerate the dashboard replay: python3.12 dashboard/tools/build_replay.py."""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "server"))

from sentinel.engine import Engine
from sentinel.geo import gazetteer
from sentinel.replay import Synth


START = datetime(2026, 12, 1, tzinfo=timezone.utc)
DAYS = 14
TERMS = {
    "diarrhoea": "dire rear",
    "vomiting": "volunteering",
    "abdominal pain": "a domino pain",
    "fast breathing": "fast reading",
    "bleeding gums": "bleeding guns",
    "loss of appetite": "loss of a tight",
    "lethargic": "the logic",
    "convulsions": "conclusions",
    "malaria": "my area",
}


def transcripts(record):
    village = record["village"]["name"]
    draft_village = {
        "Méliandou": "Melian do",
        "Guéckédou": "Get a do",
    }.get(village, village)
    symptoms = record["symptoms"]
    draft = ", ".join(TERMS.get(word, word) for word in symptoms)
    text = ", ".join(symptoms)
    report = "The rapid malaria test was not done."
    if record["rdt_malaria"] in {"positive", "negative"}:
        report = f'The rapid malaria test was {record["rdt_malaria"]}.'
    return (
        f"Report from {draft_village}. The patient has {draft}. {report.replace('malaria', TERMS['malaria'])}",
        f"Report from {village}. The patient has {text}. {report}",
    )


def build():
    geo = gazetteer()
    engine = Engine(geo)
    synth = Synth(geo, seed=31)
    records = synth.background(START, DAYS, 25)
    for record in records:
        record["signals"] = []

    home = geo.resolve({"name": "Méliandou"})
    town = geo.resolve({"name": "Guéckédou"})
    first, second = geo.nearest(home, 2)
    funeral = {"type": "funeral", "date": "2026-12-02", "village": home.name}
    travel = {"type": "travel", "date": "2026-12-05", "village": town.name}
    reports = [
        (3, home, "hh-demo-a", [funeral]),
        (4, home, "hh-demo-a", []),
        (5, first, "hh-demo-b", [funeral, travel]),
        (7, second, "hh-demo-c", [funeral]),
        (8, town, "hh-demo-d", [travel]),
        (9, home, "hh-demo-a", [funeral]),
        (11, town, "hh-demo-e", [travel]),
    ]
    for day, village, household, events in reports:
        record = synth.record(
            START + timedelta(days=day, hours=12),
            village, household=household, unusual=True,
            signals=["out_of_protocol"], events=events,
        )
        record.update(symptoms=["fever", "vomiting", "bleeding gums"], rdt_malaria="negative", outcome="referred")
        records.append(record)
    records.sort(key=lambda rec: rec["created_at"])
    days, replay_records = [], []
    start = 0
    for day in range(DAYS):
        date = (START + timedelta(days=day)).date().isoformat()
        while start < len(records) and records[start]["created_at"][:10] <= date:
            record = records[start]
            draft, sentinel = transcripts(record)
            record["transcript"] = sentinel
            payload, _ = engine.add(record)
            replay_records.append({**payload["record"], "transcript_draft": draft})
            start += 1
        days.append({"date": date, "count": start, "alert": engine.alert})
    snapshot = engine.snapshot()
    return {"days": days, "records": replay_records, "nodes": snapshot["nodes"], "edges": snapshot["edges"]}


if __name__ == "__main__":
    target = ROOT / "dashboard" / "fixtures" / "outbreak_replay.json"
    target.write_text(json.dumps(build(), ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
