"""After every create or update the record is POSTed to DASHBOARD_URL + /records (server/ dashboard)."""

import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from frontier_assistant.dashboard import make_forwarder
from frontier_assistant.pipeline import Assistant

from conftest import ROOT, FakeModel


def recording_client(status=201):
    seen = []

    def handler(request: httpx.Request):
        seen.append(request)
        return httpx.Response(status, json={"ok": True})

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def test_create_and_update_are_forwarded():
    client, seen = recording_client()
    fwd = make_forwarder(url="https://dash.example/", api_key="k1", client=client)
    a = Assistant(FakeModel(), {}, forward=fwd)
    first = a.consult({"text": "fever, bleeding gums, RDT negative, cannot drink", "village": "Meliandou"})
    a.consult({"record_id": first["record"]["record_id"], "question": "Is anyone else sick at home?", "text": "Yes"})
    assert [str(r.url) for r in seen] == ["https://dash.example/records"] * 2
    assert all(r.headers["X-API-Key"] == "k1" for r in seen)
    import json
    bodies = [json.loads(r.content) for r in seen]
    assert bodies[0]["record_id"] == bodies[1]["record_id"]
    assert "household_cluster" in bodies[1]["signals"]


def test_no_url_means_no_forward(monkeypatch):
    monkeypatch.delenv("DASHBOARD_URL", raising=False)
    client, seen = recording_client()
    assert make_forwarder(client=client)({"record_id": "x"}) is False and seen == []


def test_dashboard_down_does_not_break_consult():
    def boom(request):
        raise httpx.ConnectError("down")

    fwd = make_forwarder(url="https://dash.example", client=httpx.Client(transport=httpx.MockTransport(boom)))
    out = Assistant(FakeModel(), {}, forward=fwd).consult({"text": "fever"})
    assert out["record"]["record_id"]
    assert make_forwarder(url="https://dash.example", client=recording_client(500)[0])({"record_id": "x"}) is False


def test_real_dashboard_server_accepts_our_record():
    sys.path.insert(0, str(ROOT / "server"))
    try:
        from sentinel.app import create_app as create_dashboard
    except ImportError as e:  # pragma: no cover
        pytest.skip(f"server deps missing: {e}")
    dash = TestClient(create_dashboard())
    fwd = make_forwarder(url="http://testserver", client=dash)
    out = Assistant(FakeModel(), {}, forward=fwd).consult({"text": "x", "village": "Meliandou", "reporter_id": "chw-014"})
    state = dash.get("/state").json()
    assert [r["record_id"] for r in state["records"]] == [out["record"]["record_id"]]
    got = state["records"][0]
    assert got["live"] is True and "out_of_protocol" in got["signals"] and got["village"]["lat"]
