"""Live audience poll: /vote (phones), /results (projector, live via SSE), /qr, /results.json.

No personal data: the only thing stored per voter is a random cookie id and their option indices.
"""

from __future__ import annotations

import asyncio
import io
import json
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse

from .store import MemoryStore

HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"
DEFAULT_CONFIG = HERE.parent / "questions.json"
COOKIE = "poll_id"


def load_config(path: Path | None = None) -> dict:
    path = path or Path(os.environ.get("POLL_CONFIG", DEFAULT_CONFIG))
    cfg = json.loads(Path(path).read_text())
    for q in cfg["questions"]:
        assert 0 <= q["answer"] < len(q["options"]), q["id"]
    return cfg


def public_questions(cfg: dict) -> list[dict]:
    return [{"id": q["id"], "prompt": q["prompt"], "options": q["options"]} for q in cfg["questions"]]


def aggregate(cfg: dict, store: MemoryStore) -> dict:
    """Counts per option, the room's top guess, and (once revealed) the true answer and the gap line."""
    votes = list(store.votes.values())
    out = []
    for q in cfg["questions"]:
        counts = [0] * len(q["options"])
        for v in votes:
            i = v.get(q["id"])
            if isinstance(i, int) and 0 <= i < len(counts):
                counts[i] += 1
        n = sum(counts)
        top = max(range(len(counts)), key=lambda i: counts[i]) if n else None
        item = {
            "id": q["id"],
            "prompt": q["prompt"],
            "answered": n,
            "options": [
                {"label": label, "count": c, "pct": round(100 * c / n) if n else 0}
                for label, c in zip(q["options"], counts)
            ],
            "room_guess": q["options"][top] if top is not None else None,
            "room_guess_index": top,
            "revealed": q["id"] in store.revealed,
        }
        if item["revealed"]:
            a = q["answer"]
            room = q["options"][top] if top is not None else "nothing yet"
            item.update(
                answer_index=a,
                answer_label=q["options"][a],
                truth=q["truth"],
                detail=q.get("detail", ""),
                source=q.get("source", ""),
                source_url=q.get("source_url", ""),
                correct_pct=round(100 * counts[a] / n) if n else 0,
                gap=q["reveal"].format(room=room),
            )
        out.append(item)
    return {"title": cfg.get("title", ""), "count": len(votes), "version": store.version, "questions": out}


def public_base(request: Request) -> str:
    env = os.environ.get("POLL_PUBLIC_URL")
    if env:
        return env.rstrip("/")
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host", request.headers.get("host", request.url.netloc))
    if host.endswith(".modal.run"):
        proto = "https"
    return f"{proto}://{host}"


def create_app(store: MemoryStore | None = None, config_path: Path | None = None) -> FastAPI:
    cfg = load_config(config_path)
    store = store or MemoryStore()
    qids = [q["id"] for q in cfg["questions"]]
    nopts = {q["id"]: len(q["options"]) for q in cfg["questions"]}
    admin_key = os.environ.get("POLL_ADMIN_KEY", "")
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await store.load()
        yield

    app = FastAPI(title="Frontier Sentinel poll", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.store = store
    app.state.cfg = cfg

    def check_admin(request: Request) -> None:
        if admin_key and not secrets.compare_digest(
            request.headers.get("x-admin-key", "") or request.query_params.get("key", ""), admin_key
        ):
            raise HTTPException(403, "admin key required")

    def voter_id(request: Request) -> str | None:
        v = request.cookies.get(COOKIE, "")
        return v if 16 <= len(v) <= 64 and v.isalnum() else None

    def with_cookie(resp: Response, vid: str) -> Response:
        resp.set_cookie(COOKIE, vid, max_age=60 * 60 * 24 * 14, httponly=True, samesite="lax")
        return resp

    @app.get("/")
    async def root() -> Response:
        return RedirectResponse("/vote")

    @app.get("/vote")
    async def vote_page(request: Request) -> Response:
        resp = FileResponse(STATIC / "vote.html", headers={"Cache-Control": "no-store"})
        vid = voter_id(request)
        return resp if vid else with_cookie(resp, secrets.token_hex(16))

    @app.get("/results")
    async def results_page() -> Response:
        return FileResponse(STATIC / "results.html", headers={"Cache-Control": "no-store"})

    @app.get("/qr")
    async def qr_page() -> Response:
        return FileResponse(STATIC / "qr.html", headers={"Cache-Control": "no-store"})

    @app.get("/qr.svg")
    async def qr_svg(request: Request) -> Response:
        import segno

        buf = io.BytesIO()
        segno.make(public_base(request) + "/vote", error="m").save(
            buf, kind="svg", scale=10, border=4, dark="#000", light="#fff", xmldecl=False
        )
        return Response(buf.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})

    @app.get("/api/questions")
    async def questions(request: Request) -> Response:
        vid = voter_id(request)
        body = {"title": cfg.get("title", ""), "questions": public_questions(cfg), "voted": bool(vid and vid in store.votes)}
        resp = JSONResponse(body, headers={"Cache-Control": "no-store"})
        return resp if vid else with_cookie(resp, secrets.token_hex(16))

    @app.get("/api/vote-url")
    async def vote_url(request: Request) -> dict:
        return {"url": public_base(request) + "/vote"}

    @app.post("/api/vote")
    async def vote(request: Request) -> Response:
        try:
            body = await request.json()
            answers = body["answers"]
            assert isinstance(answers, dict)
        except Exception:
            raise HTTPException(400, "expected {\"answers\": {question_id: option_index}}")
        clean: dict[str, int] = {}
        for qid in qids:
            i = answers.get(qid)
            if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < nopts[qid]:
                raise HTTPException(400, f"missing or invalid answer for {qid}")
            clean[qid] = i
        vid = voter_id(request) or secrets.token_hex(16)
        ok = await store.add_vote(vid, clean)
        resp = JSONResponse({"ok": ok, "already_voted": not ok, "count": len(store.votes)}, status_code=200 if ok else 409)
        return with_cookie(resp, vid)

    @app.get("/results.json")
    async def results_json() -> Response:
        return JSONResponse(
            aggregate(cfg, store),
            headers={"Cache-Control": "no-store", "Access-Control-Allow-Origin": "*"},
        )

    @app.get("/results/stream")
    async def stream(request: Request) -> Response:
        async def gen():
            last = -1
            idle = 0.0
            yield "retry: 2000\n\n"
            while True:
                if await request.is_disconnected():
                    break
                if store.version != last:
                    last = store.version
                    idle = 0.0
                    yield f"data: {json.dumps(aggregate(cfg, store))}\n\n"
                elif idle >= 15:
                    idle = 0.0
                    yield ": keepalive\n\n"
                await asyncio.sleep(0.5)
                idle += 0.5

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/reveal")
    async def reveal(request: Request) -> dict:
        """Body: {"id": "q1", "on": true} for one question, or {"all": true/false}."""
        check_admin(request)
        body = await request.json()
        if "all" in body:
            new = set(qids) if body["all"] else set()
        else:
            qid = body.get("id")
            if qid not in qids:
                raise HTTPException(400, "unknown question id")
            new = set(store.revealed)
            (new.add if body.get("on", True) else new.discard)(qid)
        await store.set_revealed(new)
        return {"revealed": sorted(store.revealed)}

    @app.post("/api/reset")
    async def reset(request: Request) -> dict:
        check_admin(request)
        await store.reset()
        return {"ok": True}

    @app.get("/healthz")
    async def healthz() -> dict:
        return {"ok": True, "count": len(store.votes)}

    return app
