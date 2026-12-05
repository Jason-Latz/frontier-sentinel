"""Forward each created or updated record to the live dashboard (server/, POST /records). Best effort."""

from __future__ import annotations

import logging
import os
from typing import Any, Callable

import httpx

log = logging.getLogger("frontier_assistant.dashboard")


def make_forwarder(url: str | None = None, api_key: str | None = None, timeout: float = 5.0,
                   client: httpx.Client | None = None) -> Callable[[dict[str, Any]], bool]:
    base = (url if url is not None else os.environ.get("DASHBOARD_URL", "")).strip().rstrip("/")
    key = api_key if api_key is not None else os.environ.get("DASHBOARD_API_KEY")

    def forward(record: dict[str, Any]) -> bool:
        if not base:
            return False
        headers = {"X-API-Key": key} if key else {}
        try:
            if client is not None:
                r = client.post(f"{base}/records", json=record, headers=headers, timeout=timeout)
            else:
                r = httpx.post(f"{base}/records", json=record, headers=headers, timeout=timeout)
            ok = r.status_code < 300
            if not ok:
                log.warning("dashboard POST /records returned %s: %s", r.status_code, r.text[:200])
            return ok
        except Exception as e:  # noqa: BLE001 - never let the dashboard break a consult
            log.warning("dashboard forward failed: %s", e)
            return False

    return forward
