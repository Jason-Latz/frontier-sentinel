import asyncio
import json

from fastapi.testclient import TestClient

from sentinel.app import create_app

EXAMPLE = {
    "record_id": "6c1f1d2e-0000-4000-8000-000000000001", "created_at": "2026-12-05T09:12:00Z",
    "reporter_id": "chw-014",
    "village": {"name": "Meliandou", "osm_id": "node/123", "lat": 8.62, "lon": -10.06},
    "patient": {"ref": "pseudonym-7f3a", "age_years": 2, "sex": "F", "household_ref": "hh-22"},
    "symptoms": ["fever", "vomiting", "bleeding gums"], "onset_days_ago": 3,
    "danger_signs": ["unable to drink"], "rdt_malaria": "negative",
    "events": [{"type": "funeral", "date": "2026-11-28", "village": "Meliandou"}],
    "animal_deaths_nearby": False, "outcome": "referred",
    "signals": ["out_of_protocol", "household_cluster"],
    "transcript": "...", "audio_uri": "s3-or-local-path", "model_id": "medgemma-2-e4b-tuned",
}


def test_post_contract_record_and_state():
    app = create_app()
    client = TestClient(app)
    r = client.post("/records", json=EXAMPLE)
    assert r.status_code == 201, r.text
    assert r.json()["village_resolved"]["osm_id"] == "node/2742838078"
    update = {**EXAMPLE, "signals": ["out_of_protocol", "household_cluster", "death"]}
    assert client.post("/records", json=update).status_code == 201  # follow-up updates the same record
    state = client.get("/state").json()
    assert len(state["records"]) == 1 and state["records"][0]["live"] is True
    assert "death" in state["records"][0]["signals"]
    kinds = {n["kind"] for n in state["nodes"]}
    assert kinds == {"village", "household", "event"}
    assert client.get("/").status_code == 200
    assert client.get("/geo/gueckedou.geojson").status_code == 200


def test_minimal_record_gets_defaults_and_names_rejected():
    client = TestClient(create_app())
    r = client.post("/records", json={"village": {"name": "Gueckedou"}, "symptoms": ["fever"]})
    assert r.status_code == 201 and r.json()["record_id"]
    bad = client.post("/records", json={"patient": {"name": "Real Person"}})
    assert bad.status_code == 422


def test_feed_publishes_new_records():
    app = create_app()
    hub = app.state.hub
    q: asyncio.Queue = asyncio.Queue()
    hub.subscribers.add(q)
    TestClient(app).post("/records", json=EXAMPLE)
    msg = q.get_nowait()
    assert msg.startswith("event: record\n")
    payload = json.loads(msg.split("data: ", 1)[1])
    assert payload["record"]["record_id"] == EXAMPLE["record_id"]
