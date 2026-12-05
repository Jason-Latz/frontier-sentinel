"""Bounded SSE streams. Every connection starts with a snapshot, not a replay."""

import asyncio
import json
from contextlib import suppress

from fastapi.responses import StreamingResponse


def frame(kind: str, data: dict) -> str:
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


class Hub:
    def __init__(self, queue_size: int):
        self.queue_size = queue_size
        self.subscribers: set[asyncio.Queue] = set()
        self._closed: dict[asyncio.Queue, asyncio.Event] = {}
        self.shutdown = asyncio.Event()

    def subscribe(self) -> tuple[asyncio.Queue, asyncio.Event]:
        q: asyncio.Queue = asyncio.Queue(maxsize=self.queue_size)
        closed = asyncio.Event()
        if self.shutdown.is_set():
            closed.set()
        else:
            self.subscribers.add(q)
            self._closed[q] = closed
        return q, closed

    def close(self, q: asyncio.Queue) -> None:
        self.subscribers.discard(q)
        if (closed := self._closed.pop(q, None)) is not None:
            closed.set()

    def stop(self) -> None:
        self.shutdown.set()
        for q in tuple(self.subscribers):
            self.close(q)

    def publish(self, kind: str, data: dict) -> None:
        if not self.subscribers:
            return
        msg = frame(kind, data)
        for q in tuple(self.subscribers):
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                self.close(q)


class FeedResponse(StreamingResponse):
    def __init__(self, hub: Hub, q: asyncio.Queue, closed: asyncio.Event, snapshot: dict,
                 keepalive: float, lifetime: float):
        self.hub, self.queue, self.closed = hub, q, closed
        self.lifetime = lifetime

        async def stream():
            yield "retry: 1000\n\n"
            yield frame("snapshot", snapshot)
            while True:
                try:
                    yield await asyncio.wait_for(q.get(), timeout=keepalive)
                except TimeoutError:
                    yield ": keepalive\n\n"

        super().__init__(stream(), media_type="text/event-stream",
                         headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    async def stream_response(self, send):
        loop = asyncio.get_running_loop()

        async def watch_for_close(deadline):
            await self.closed.wait()
            deadline.reschedule(loop.time())

        started = False

        async def track_start(message):
            nonlocal started
            await send(message)
            if message["type"] == "http.response.start":
                started = True

        try:
            async with asyncio.timeout(self.lifetime) as deadline:
                watcher = asyncio.create_task(watch_for_close(deadline))
                try:
                    await super().stream_response(track_start)
                finally:
                    watcher.cancel()
        except TimeoutError:
            if started:
                with suppress(TimeoutError):
                    async with asyncio.timeout(1):
                        await send({"type": "http.response.body", "body": b"", "more_body": False})

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.hub.close(self.queue)
            await self.body_iterator.aclose()
