"""FastAPI server: POST /records in, live feed (server-sent events) out, dashboard served at /."""

import asyncio
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, model_validator

from .benchviews import DEFAULT_RESULTS_DIR, load_benchmark_payload, load_compare_payload
from .engine import Engine, Settings
from .geo import DASHBOARD_DIR, gazetteer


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


class Hub:
    def __init__(self):
        self.subscribers: set[asyncio.Queue] = set()

    def publish(self, kind: str, data: dict):
        msg = f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
        for q in list(self.subscribers):
            q.put_nowait(msg)


def create_app(engine: Engine | None = None, results_dir: Path | None = None) -> FastAPI:
    engine = engine or Engine(gazetteer(), Settings())
    hub = Hub()
    api_key = os.environ.get("SENTINEL_API_KEY")
    app = FastAPI(title="Frontier Sentinel dashboard")
    app.state.engine, app.state.hub = engine, hub
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

    def check_key(x_api_key: str | None):
        if api_key and x_api_key != api_key:
            raise HTTPException(401, "bad or missing X-API-Key")

    @app.get("/healthz")
    def healthz():
        return {"ok": True, "records": len(engine.order), "subscribers": len(hub.subscribers)}

    @app.post("/records", status_code=201)
    def post_record(rec: CaseRecord, x_api_key: str | None = Header(default=None)):
        check_key(x_api_key)
        data = rec.model_dump(exclude_none=True)
        data.setdefault("record_id", str(uuid.uuid4()))
        data.setdefault("created_at", datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"))
        payload, fired = engine.add(data)
        payload["received_ms"] = time.time() * 1000
        hub.publish("record", payload)
        for cluster in fired:
            hub.publish("alert", cluster)
        return {"record_id": data["record_id"], "alert_level": engine.alert["level"],
                "village_resolved": payload["record"]["village"]}

    @app.get("/records")
    def list_records():
        return [engine.records[r].data for r in engine.order]

    @app.get("/state")
    def state():
        return engine.snapshot()

    @app.get("/alert")
    def alert():
        return engine.alert

    @app.post("/reset")
    def reset(x_api_key: str | None = Header(default=None)):
        check_key(x_api_key)
        engine.reset()
        hub.publish("snapshot", engine.snapshot())
        return {"ok": True}

    @app.get("/feed")
    async def feed(request: Request):
        q: asyncio.Queue = asyncio.Queue()
        hub.subscribers.add(q)

        async def stream():
            try:
                yield f"event: snapshot\ndata: {json.dumps(engine.snapshot(), ensure_ascii=False)}\n\n"
                while not await request.is_disconnected():
                    try:
                        yield await asyncio.wait_for(q.get(), timeout=15)
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
            finally:
                hub.subscribers.discard(q)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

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
