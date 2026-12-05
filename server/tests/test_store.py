import asyncio
import threading

from fastapi.testclient import TestClient

from sentinel.app import create_app
from sentinel.store import MemoryRecordStore, ModalDictStore


def test_reload_posts_upserts_seed_and_reset():
    store = MemoryRecordStore()
    with TestClient(create_app(store=store)) as client:
        for rid, village in [("a", "Meliandou"), ("b", "Gueckedou"), ("a", "Gueckedou"), ("c", "Gueckedou")]:
            response = client.post("/records", json={
                "record_id": rid, "village": {"name": village},
                "patient": {"household_ref": f"hh-{rid}"},
                "created_at": "2026-12-05T10:00:00Z",
                "events": [{"type": kind, "date": "2026-12-05", "village": "Gueckedou"}
                           for kind in ("market", "funeral")],
                "signals": ["out_of_protocol"],
                "transcript_draft": "draft", "transcript": "corrected",
            })
            assert response.status_code == 201
        before_restart = client.get("/state").json()
        assert [r["record_id"] for r in before_restart["records"]] == ["a", "b", "c"]
        shared = before_restart["alert"]["clusters"][0]["shared_events"]
        assert [event.split()[0] for event in shared] == ["market", "funeral"]

    with TestClient(create_app(store=store)) as client:
        assert client.get("/state").json() == before_restart
        assert client.post("/demo/seed").json()["alert_level"] == "watch"
        seeded = client.get("/state").json()

    with TestClient(create_app(store=store)) as client:
        assert client.get("/state").json() == seeded
        response = client.post("/records", json={"village": {"name": "Meliandou"},
                                                 "signals": ["out_of_protocol"]})
        assert response.json()["alert_level"] == "alert"
        active = client.get("/state").json()

    with TestClient(create_app(store=store)) as client:
        assert client.get("/state").json() == active
        assert client.post("/reset").json() == {"ok": True}
        reset = client.get("/state").json()
        assert reset["records"] == reset["nodes"] == reset["edges"] == []
        assert reset["alert"]["level"] == "quiet"

    with TestClient(create_app(store=store)) as client:
        assert client.get("/state").json() == reset


def test_failed_store_write_does_not_publish_or_change_state():
    class FailingStore(MemoryRecordStore):
        async def save(self, records):
            raise OSError("storage unavailable")

    app = create_app(store=FailingStore())
    with TestClient(app) as client:
        events = asyncio.Queue()
        app.state.hub.subscribers.add(events)
        before = client.get("/state").json()
        assert client.post("/records", json={"record_id": "uncommitted"}).status_code == 503
        assert client.post("/demo/seed").status_code == 503
        assert client.get("/state").json() == before
        assert events.empty()


def test_modal_dict_store_preserves_order_and_uses_worker_threads():
    loop_thread = threading.get_ident()

    class FakeModalDict(dict):
        def get(self, key, default):
            assert threading.get_ident() != loop_thread
            return super().get(key, default)

        def __setitem__(self, key, value):
            assert threading.get_ident() != loop_thread
            super().__setitem__(key, value)

    async def run():
        backing = FakeModalDict()
        store = ModalDictStore(backing)
        assert await store.load() == []
        writes = [{"record_id": "b"}, {"record_id": "a"}, {"record_id": "b", "signals": ["out_of_protocol"]}]
        await store.save(writes)
        restarted = ModalDictStore(backing)
        assert await restarted.load() == writes
        await restarted.save([])
        assert await store.load() == []

    asyncio.run(run())
