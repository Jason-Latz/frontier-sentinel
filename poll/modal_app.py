"""Modal deploy for the live poll (one container, votes persisted in a modal.Dict).

  cd poll && uv run --group deploy modal deploy modal_app.py
  -> https://<workspace>--frontier-sentinel-poll-web.modal.run  (/vote, /results, /qr, /results.json)

Optional admin key for reveal/reset: POLL_ADMIN_KEY=<key> uv run --group deploy modal deploy modal_app.py,
then open /results?key=<key> on the projector.
"""

import os
from pathlib import Path

import modal

HERE = Path(__file__).resolve().parent
DICT_NAME = "frontier-sentinel-poll"

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("fastapi>=0.115", "uvicorn>=0.30", "segno>=1.6")
    .add_local_file(HERE / "questions.json", "/root/questions.json")
    .add_local_dir(HERE / "pollapp", "/root/pollapp", ignore=["__pycache__"])
)
admin = os.environ.get("POLL_ADMIN_KEY")
secrets = [modal.Secret.from_dict({"POLL_ADMIN_KEY": admin})] if admin else []
app = modal.App("frontier-sentinel-poll", image=image)


@app.function(max_containers=1, min_containers=0, scaledown_window=1800, timeout=3600, secrets=secrets)
@modal.concurrent(max_inputs=500)
@modal.asgi_app()
def web():
    import sys

    sys.path.insert(0, "/root")
    from pollapp.app import create_app
    from pollapp.store import ModalDictStore

    return create_app(store=ModalDictStore(DICT_NAME))
