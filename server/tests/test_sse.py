import asyncio
import json
import math
import time
from contextlib import AsyncExitStack, asynccontextmanager
from statistics import median

from httpx import ASGITransport, AsyncClient

from sentinel.app import create_app
from sentinel.store import MemoryRecordStore


class Feed:
    def __init__(self, *, stall=False):
        self.frames = asyncio.Queue()
        self.disconnected = asyncio.Event()
        self.stalled = asyncio.Event()
        self.stall = stall

    async def __call__(self, app):
        async def receive():
            await self.disconnected.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            if message["type"] == "http.response.start":
                assert message["status"] == 200
                headers = dict(message["headers"])
                assert headers[b"content-type"].startswith(b"text/event-stream")
                assert headers[b"x-accel-buffering"] == b"no"
                return
            if not message["more_body"]:
                self.frames.put_nowait((None, time.perf_counter()))
                return
            body = message["body"].decode()
            if self.stall and body.startswith("event: record\n"):
                self.stalled.set()
                await asyncio.Future()
            self.frames.put_nowait((body, time.perf_counter()))

        await app(
            {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"},
             "method": "GET", "scheme": "http", "path": "/feed", "query_string": b"", "headers": []},
            receive, send,
        )

    async def next(self):
        body, _ = await asyncio.wait_for(self.frames.get(), 2)
        return body

    async def event(self, kind):
        body = await self.next()
        assert body.startswith(f"event: {kind}\ndata: ")
        return json.loads(body.split("data: ", 1)[1])


@asynccontextmanager
async def open_feed(app, *, stall=False):
    feed = Feed(stall=stall)
    task = asyncio.create_task(feed(app))
    try:
        assert await feed.next() == "retry: 1000\n\n"
        yield feed
    finally:
        feed.disconnected.set()
        await asyncio.wait_for(task, 2)


def http(app):
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://sentinel")


def test_feed_keepalive_and_lifetime_then_reconnect():
    async def run():
        app = create_app(sse_keepalive=0.02, sse_lifetime=0.15)
        async with app.router.lifespan_context(app), http(app) as client:
            async with open_feed(app) as feed:
                assert await feed.event("snapshot") == (await client.get("/state")).json()
                assert await feed.next() == ": keepalive\n\n"
                async with asyncio.timeout(1):
                    while (body := await feed.next()) is not None:
                        assert body == ": keepalive\n\n"
            assert (await client.get("/healthz")).json()["subscribers"] == 0
            assert (await client.post("/records", json={"record_id": "while-disconnected"})).status_code == 201
            async with open_feed(app) as feed:
                snapshot = await feed.event("snapshot")
                assert snapshot == (await client.get("/state")).json()
                assert snapshot["records"][0]["record_id"] == "while-disconnected"

    asyncio.run(run())


def test_shutdown_drains_idle_and_backpressured_streams():
    async def run():
        app = create_app()
        async with AsyncExitStack() as feeds:
            async with app.router.lifespan_context(app), http(app) as client:
                idle = await feeds.enter_async_context(open_feed(app))
                stalled = await feeds.enter_async_context(open_feed(app, stall=True))
                await idle.event("snapshot")
                await stalled.event("snapshot")
                assert (await client.post("/records", json={})).status_code == 201
                await idle.event("record")
                await asyncio.wait_for(stalled.stalled.wait(), 2)
            assert await idle.next() is None
            assert await stalled.next() is None
            assert not app.state.hub.subscribers

    asyncio.run(run())


def test_slow_client_is_evicted_without_blocking_post_or_a_fast_client():
    async def run():
        app = create_app(sse_queue_size=1)
        async with app.router.lifespan_context(app), http(app) as client:
            async with open_feed(app, stall=True) as slow, open_feed(app) as fast:
                assert await slow.event("snapshot") == await fast.event("snapshot")
                for i in range(3):
                    assert (await client.post("/records", json={"record_id": str(i)})).status_code == 201
                    assert (await fast.event("record"))["record"]["record_id"] == str(i)
                    await asyncio.wait_for(slow.stalled.wait(), 2)
                assert await slow.next() is None
                assert (await client.get("/healthz")).json()["subscribers"] == 1
            async with open_feed(app) as reconnected:
                snapshot = await reconnected.event("snapshot")
                assert snapshot == (await client.get("/state")).json()
                assert [r["record_id"] for r in snapshot["records"]] == ["0", "1", "2"]

    asyncio.run(run())


def test_seed_auth_replacement_snapshot_and_next_case_alert(monkeypatch):
    monkeypatch.setenv("SENTINEL_API_KEY", "test-key")

    async def run():
        app = create_app()
        async with app.router.lifespan_context(app), http(app) as client, open_feed(app) as feed:
            await feed.event("snapshot")
            headers = {"X-API-Key": "test-key"}
            assert (await client.post("/records", headers=headers, json={"record_id": "old"})).status_code == 201
            await feed.event("record")
            assert (await client.post("/demo/seed")).status_code == 401
            assert (await client.post("/demo/seed", headers=headers)).json() == {
                "ok": True, "records": 4, "alert_level": "watch",
            }
            snapshot = await feed.event("snapshot")
            assert snapshot == (await client.get("/state")).json()
            assert len(snapshot["records"]) == snapshot["alert"]["clusters"][0]["size"] == 4
            assert all(not r["live"] and r["record_id"] != "old" for r in snapshot["records"])
            report = {"record_id": "live", "village": {"name": "Meliandou"},
                      "patient": {"household_ref": "hh-live"}, "signals": ["out_of_protocol"]}
            assert (await client.post("/records", headers=headers, json=report)).json()["alert_level"] == "alert"
            payload = await feed.event("record")
            assert payload["record"]["record_id"] == "live" and payload["record"]["live"]
            cluster = await feed.event("alert")
            assert cluster == payload["alert"]["clusters"][0]
            assert cluster["size"] == 5 and "live" in cluster["record_ids"]
            assert (await client.post("/reset", headers=headers)).json() == {"ok": True}
            reset = await feed.event("snapshot")
            assert reset == (await client.get("/state")).json()
            assert reset["records"] == [] and reset["alert"]["level"] == "quiet"

    asyncio.run(run())


def test_concurrent_posts_wait_for_persistence_before_ack_and_fanout():
    async def run():
        class PausedStore(MemoryRecordStore):
            async def save(self, records):
                if len(records) == 1:
                    writing.set()
                    await release.wait()
                await super().save(records)

        writing, release = asyncio.Event(), asyncio.Event()
        store = PausedStore()
        app = create_app(store=store)
        async with app.router.lifespan_context(app), http(app) as client, open_feed(app) as feed:
            await feed.event("snapshot")
            async with asyncio.TaskGroup() as group:
                first = group.create_task(client.post("/records", json={"record_id": "first"}))
                try:
                    await asyncio.wait_for(writing.wait(), 2)
                    second = group.create_task(client.post("/records", json={"record_id": "second"}))
                    await asyncio.sleep(0)
                    assert not first.done() and not second.done()
                    assert await store.load() == [] and feed.frames.empty()
                finally:
                    release.set()
            assert first.result().status_code == second.result().status_code == 201
            assert [(await feed.event("record"))["record"]["record_id"] for _ in range(2)] == ["first", "second"]
            assert [r["record_id"] for r in await store.load()] == ["first", "second"]

    asyncio.run(run())


def test_post_to_event_latency_200_records_20_clients(capsys):
    async def run():
        app = create_app()
        record_count, client_count = 200, 20
        sent = {}

        async def submit(client, i):
            rid = str(i)
            sent[rid] = time.perf_counter()
            response = await client.post("/records", json={
                "record_id": rid, "village": {"name": "Meliandou"}, "symptoms": ["fever"],
                "patient": {"ref": f"pseudonym-{i}", "household_ref": f"hh-{i}"},
                "signals": ["out_of_protocol"] if i % 10 == 0 else [],
            })
            assert response.status_code == 201

        async def receive(feed):
            ids, latencies = [], []
            while len(ids) < record_count:
                frame, at = await feed.frames.get()
                assert frame is not None
                if frame.startswith("event: record\n"):
                    rid = json.loads(frame.split("data: ", 1)[1])["record"]["record_id"]
                    ids.append(rid)
                    latencies.append((at - sent[rid]) * 1000)
            return ids, latencies

        async with app.router.lifespan_context(app), http(app) as client, AsyncExitStack() as stack:
            feeds = [await stack.enter_async_context(open_feed(app)) for _ in range(client_count)]
            for feed in feeds:
                assert (await feed.event("snapshot"))["records"] == []
            assert (await client.get("/healthz")).json()["subscribers"] == client_count
            async with asyncio.timeout(10), asyncio.TaskGroup() as group:
                results = [group.create_task(receive(feed)) for feed in feeds]
                for start in range(0, record_count, 4):
                    await asyncio.gather(*(submit(client, i) for i in range(start, start + 4)))
            order = results[0].result()[0]
            assert set(order) == set(sent)
            latencies = []
            for result in results:
                received, samples = result.result()
                assert received == order
                latencies.extend(samples)
            assert len(latencies) == record_count * client_count
            return sorted(latencies)

    latencies = asyncio.run(run())
    p95 = latencies[math.ceil(len(latencies) * 0.95) - 1]
    with capsys.disabled():
        print(f"\nSSE load ({len(latencies)} deliveries): "
              f"p50={median(latencies):.2f} ms p95={p95:.2f} ms max={latencies[-1]:.2f} ms")
    assert p95 < 300
