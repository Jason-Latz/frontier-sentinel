"""FastAPI app: POST /consult (contract 2) and GET /healthz. Every /consult reply is HTTP 200 JSON."""

from __future__ import annotations

import json
import logging
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.datastructures import UploadFile

from . import clinical
from .pipeline import Assistant, RecordSyncError
from .timing import profile_request

log = logging.getLogger("frontier_assistant.api")
timing_log = logging.getLogger("frontier_assistant.timing")

FIELDS = ("text", "record_id", "question", "reporter_id", "village")
MAX_UPLOAD_BYTES = 25 * 1024 * 1024


def _safe(detail: str = "") -> JSONResponse:
    return JSONResponse({"transcript": "", "answer_text": clinical.SAFE_ANSWER, "answer_audio_url": "",
                         "follow_up_questions": [], "record": None, "error": detail[:200]}, status_code=200)


def create_app(get_assistant: Callable[[], Assistant], info: Callable[[], dict[str, Any]] | None = None) -> FastAPI:
    app = FastAPI(title="Frontier Sentinel assistant")
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(RequestValidationError)
    async def _validation(_req: Request, exc: RequestValidationError):
        return _safe(f"bad request: {exc}")

    @app.get("/healthz")
    def healthz():
        return {"ok": True, **(info() if info else {})}

    @app.post("/consult")
    async def consult(request: Request):
        try:
            with profile_request() as timings:
                return await consult_request(request)
        finally:
            timing_log.info("consult timing ms: %s", " ".join(f"{name}={value * 1000:.2f}"
                                                             for name, value in timings.items()))

    async def consult_request(request: Request):
        try:
            fields: dict[str, str | None] = {}
            audio_bytes: bytes | None = None
            audio_name: str | None = None
            sync_record: dict[str, Any] | None = None
            ctype = request.headers.get("content-type", "")
            if ctype.startswith("application/json"):
                body = await request.json()
                fields = {k: (str(body[k]) if body.get(k) is not None else None) for k in FIELDS if isinstance(body, dict) and k in body}
            else:
                form = await request.form()
                for k in FIELDS:
                    v = form.get(k)
                    if isinstance(v, str):
                        fields[k] = v
                upload = form.get("audio")
                if isinstance(upload, UploadFile):
                    audio_bytes = (await upload.read())[:MAX_UPLOAD_BYTES] or None
                    audio_name = upload.filename
                elif isinstance(upload, str) and upload:
                    log.warning("audio field sent as text, ignoring")
                if "record" in form:
                    raw_record = form.get("record")
                    try:
                        sync_record = json.loads(raw_record) if isinstance(raw_record, str) else None
                    except ValueError:
                        return _safe("record must be a JSON object")
                    if not isinstance(sync_record, dict):
                        return _safe("record must be a JSON object")
        except Exception as e:  # noqa: BLE001
            log.exception("could not parse /consult request")
            return _safe(f"could not parse request: {e}")
        try:
            assistant = get_assistant()
            if sync_record is not None:
                result = await run_in_threadpool(assistant.sync_record, sync_record, audio_bytes)
            else:
                result = await run_in_threadpool(assistant.consult, fields, audio_bytes, audio_name)
        except RecordSyncError as e:
            return _safe(str(e))
        except Exception as e:  # noqa: BLE001
            log.exception("assistant unavailable")
            return _safe(f"assistant unavailable: {e}")
        return JSONResponse(result, status_code=200)

    return app
