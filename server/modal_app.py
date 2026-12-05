"""Modal web endpoint for the dashboard server.

  cd server && uv run --group deploy modal serve modal_app.py    # temporary URL while it runs
  cd server && uv run --group deploy modal deploy modal_app.py   # stable https://<workspace>--frontier-sentinel-dashboard-web.modal.run

The function is pinned to one writer container; records are restored from a named Modal Dict on startup.
Optional write key: create a Modal secret
named frontier-sentinel-dashboard with SENTINEL_API_KEY and set SENTINEL_USE_SECRET=1 when deploying;
POST /records, /reset and /demo/seed then require the X-API-Key header.
"""

import os
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parent.parent

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("fastapi>=0.115", "uvicorn>=0.30", "pydantic>=2.7")
    .env({"DASHBOARD_DIR": "/root/dashboard", "RESULTS_DIR": "/root/results", "RESULTS_PAGE_DIR": "/root/results_page"})
    .add_local_dir(ROOT / "dashboard", "/root/dashboard", ignore=["tools", "STATUS.md", "*.png"])
    .add_local_dir(ROOT / "results_page", "/root/results_page", ignore=["fixtures", "*.py", "STATUS.md", "README.md"])
    .add_local_dir(ROOT / "results", "/root/results", ignore=["smoke"])
    .add_local_python_source("sentinel")
)
secrets = [modal.Secret.from_name("frontier-sentinel-dashboard")] if os.environ.get("SENTINEL_USE_SECRET") else []
app = modal.App("frontier-sentinel-dashboard", image=image)
records = modal.Dict.from_name("frontier-sentinel-dashboard-records", create_if_missing=True)


@app.function(max_containers=1, scaledown_window=1800, timeout=3600, secrets=secrets)
@modal.concurrent(max_inputs=500)
@modal.asgi_app()
def web():
    from sentinel.app import create_app
    from sentinel.store import ModalDictStore

    return create_app(store=ModalDictStore(records))
