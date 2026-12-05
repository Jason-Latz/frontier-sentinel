"""FastAPI server: POST /records in, live feed (server-sent events) out, dashboard served at /."""

import asyncio
import os
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, model_validator

from .benchviews import DEFAULT_RESULTS_DIR, load_benchmark_payload, load_compare_payload
from .engine import Engine, Settings
from .feed import FeedResponse, Hub
from .geo import DASHBOARD_DIR, gazetteer
from .replay import Synth
from .store import MemoryRecordStore, RecordStore


class _Loose(BaseModel):
    model_config = ConfigDict(extra="allow")


class VillageIn(_Loose):
    name: str | None = None
    osm_id: str | None = None
    lat: float | None = None
    lon: float | None = None


class PatientIn(_Loose):
    ref: str | None = None
    age_years: float | None = None
    sex: str | None = None
    household_ref: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _no_names(cls, v):
        if isinstance(v, dict) and set(v) & {"name", "first_name", "last_name", "full_name"}:
            raise ValueError("patient names are never accepted; use patient.ref (a pseudonym)")
        return v


class CaseRecord(_Loose):
    """Contract 1 case record (docs/contracts.md). Lenient so a live demo record is never rejected."""

    record_id: str | None = None
    created_at: str | None = None
    reporter_id: str | None = None
    village: VillageIn | None = None
    patient: PatientIn | None = None
    symptoms: list[str] = []
    onset_days_ago: float | None = None
    danger_signs: list[str] = []
    rdt_malaria: str | None = None
    events: list[dict] = []
    animal_deaths_nearby: bool | None = None
    outcome: str | None = None
    signals: list[str] = []
    transcript: str | None = None
    audio_uri: str | None = None
    model_id: str | None = None


def create_app(engine: Engine | None = None, results_dir: Path | None = None, *,
               store: RecordStore | None = None, sse_keepalive: float = 15,
               sse_lifetime: float | None = None, sse_queue_size: int = 64) -> FastAPI:
    engine = engine or Engine(gazetteer(), Settings())
    reload_on_start = store is not None
    store = MemoryRecordStore() if store is None else store
    if sse_lifetime is None:
        sse_lifetime = float(os.environ.get("SENTINEL_SSE_LIFETIME", "45"))
    if not (0 < sse_keepalive < float("inf") and 0 < sse_lifetime < float("inf") and sse_queue_size > 0):
        raise ValueError("SSE intervals and queue size must be positive and finite")
    hub = Hub(sse_queue_size)
    mutation_lock = asyncio.Lock()
    history = [engine.records[r].data for r in engine.order]

    def restore(records: list[dict]) -> None:
        engine.reset()
        for record in records:
            engine.add(record)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        nonlocal history
        if reload_on_start:
            history = await store.load()
            restore(history)
        hub.shutdown.clear()
        try:
            yield
        finally:
            hub.stop()

    api_key = os.environ.get("SENTINEL_API_KEY")
    app = FastAPI(title="Frontier Sentinel dashboard", lifespan=lifespan)
    app.state.engine, app.state.hub = engine, hub
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

    def check_key(x_api_key: str | None):
        if api_key and x_api_key != api_key:
            raise HTTPException(401, "bad or missing X-API-Key")

    async def mutate(records: list[dict], *, replace: bool):
        nonlocal history
        async with mutation_lock:
            next_history = records if replace else [*history, *records]
            try:
                if replace:
                    engine.reset()
                for record in records:
                    payload, fired = engine.add(record)
                try:
                    await store.save(next_history)
                except Exception as exc:
                    raise HTTPException(503, "record storage unavailable") from exc
            except Exception:
                restore(history)
                raise
            history = next_history
            if replace:
                hub.publish("snapshot", engine.snapshot())
                return {"ok": True, "records": len(engine.order), "alert_level": engine.alert["level"]}
            payload["received_ms"] = time.time() * 1000
            hub.publish("record", payload)
            for cluster in fired:
                hub.publish("alert", cluster)
            return {"record_id": records[0]["record_id"], "alert_level": engine.alert["level"],
                    "village_resolved": payload["record"]["village"]}

    async def commit(records: list[dict], *, replace: bool = False):
        # A cancelled request must not release the lock while its store write is still running.
        task = asyncio.create_task(mutate(records, replace=replace))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            await task
            raise

    @app.get("/healthz")
    async def healthz():
        async with mutation_lock:
            return {"ok": True, "records": len(engine.order), "subscribers": len(hub.subscribers)}

    @app.post("/records", status_code=201)
    async def post_record(rec: CaseRecord, x_api_key: str | None = Header(default=None)):
        check_key(x_api_key)
        data = rec.model_dump(mode="json", exclude_none=True)
        data.setdefault("record_id", str(uuid.uuid4()))
        try:
            datetime.fromisoformat(data["created_at"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            data["created_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        return await commit([data])

    @app.get("/records")
    async def list_records():
        async with mutation_lock:
            return [engine.records[r].data for r in engine.order]

    @app.get("/state")
    async def state():
        async with mutation_lock:
            return engine.snapshot()

    @app.get("/alert")
    async def alert():
        async with mutation_lock:
            return engine.alert

    @app.post("/reset")
    async def reset(x_api_key: str | None = Header(default=None)):
        check_key(x_api_key)
        await commit([], replace=True)
        return {"ok": True}

    @app.post("/demo/seed")
    async def seed(x_api_key: str | None = Header(default=None)):
        check_key(x_api_key)
        records = Synth(engine.gaz, seed=7).cluster(datetime.now(timezone.utc), engine.settings.alert_size - 1)
        return await commit(records, replace=True)

    @app.get("/feed")
    async def feed():
        async with mutation_lock:
            q, closed = hub.subscribe()
            return FeedResponse(hub, q, closed, engine.snapshot(), sse_keepalive, sse_lifetime)

    @app.get("/api/compare")
    def api_compare():
        return load_compare_payload(results_dir=results_dir, dashboard_dir=DASHBOARD_DIR)

    @app.get("/api/benchmark")
    def api_benchmark():
        return load_benchmark_payload(results_dir=results_dir, dashboard_dir=DASHBOARD_DIR)

    @app.get("/compare")
    def compare_page():
        page = DASHBOARD_DIR / "compare.html"
        if not page.is_file():
            raise HTTPException(404, "compare.html not found")
        return FileResponse(page)

    @app.get("/benchmark")
    def benchmark_page():
        page = DASHBOARD_DIR / "benchmark.html"
        if not page.is_file():
            raise HTTPException(404, "benchmark.html not found")
        return FileResponse(page)

    # Speech benchmark page (results_page/) reads ../results/<run>/ next to it.
    page_dir = Path(os.environ.get("RESULTS_PAGE_DIR", DASHBOARD_DIR.parent / "results_page"))
    res_dir = Path(results_dir) if results_dir is not None else DEFAULT_RESULTS_DIR
    if page_dir.is_dir() and res_dir.is_dir():
        app.mount("/results_page", StaticFiles(directory=page_dir, html=True), name="results_page")
        app.mount("/results", StaticFiles(directory=res_dir), name="results")

    if DASHBOARD_DIR.is_dir():
        app.mount("/", StaticFiles(directory=DASHBOARD_DIR, html=True), name="dashboard")
    return app


app = create_app()
