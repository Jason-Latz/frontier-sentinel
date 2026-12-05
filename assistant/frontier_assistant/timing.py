"""Request-local wall clock measurements, including time spent waiting for inference."""

from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter

STAGES = ("decode", "whisper", "fixer", "transcribe", "extraction", "persist_forward", "total")
_active: ContextVar[dict[str, float] | None] = ContextVar("consult_timings", default=None)


@contextmanager
def profile_request():
    timings = dict.fromkeys(STAGES, 0.0)
    token = _active.set(timings)
    try:
        with stage("total"):
            yield timings
    finally:
        _active.reset(token)


@contextmanager
def stage(name: str):
    timings = _active.get()
    if timings is None:
        yield
        return
    started = perf_counter()
    try:
        yield
    finally:
        timings[name] += perf_counter() - started
