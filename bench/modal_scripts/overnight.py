"""Train the LoRA adapter, then evaluate it on all held-out tests, entirely on Modal.

Runs with the laptop closed:
  uv run --python 3.12 --extra modal modal run --detach modal_scripts/overnight.py::overnight --epochs 1

Results land on the volume (frontier-sentinel-vol: /results, /checkpoints). Fetch them with:
  modal volume get frontier-sentinel-vol results ../results --force
"""

from __future__ import annotations

import json
from typing import Any

from modal_scripts.common import app, image
from modal_scripts.eval_stock import run_stock_eval
from modal_scripts.finetune_lora import LORA_OUTPUT_DIR, train_medgemma2_lora

ALL_TASKS = ["afrimedqa", "iyawobench", "followups", "speech"]


@app.function(image=image, timeout=6 * 3600)
def train_then_eval(epochs: int = 1, max_steps: int = -1) -> dict[str, Any]:
    summary = train_medgemma2_lora.remote(epochs=epochs, max_steps=max_steps)
    print("TRAIN", json.dumps(summary, default=str)[:2000])
    tuned = run_stock_eval.remote(
        ALL_TASKS,
        smoke_test=False,
        lora_adapter_path=LORA_OUTPUT_DIR,
        model_label="medgemma-2-e4b-tuned",
    )
    for task, payload in tuned["results"].items():
        print(f"TUNED {task}: {payload['metric']}={payload['value']}")
    return {"train": summary, "tuned": tuned["results"]}


@app.local_entrypoint()
def overnight(epochs: int = 1, max_steps: int = -1) -> None:
    out = train_then_eval.remote(epochs=epochs, max_steps=max_steps)
    for task, payload in out["tuned"].items():
        print(f"TUNED {task}: {payload['metric']}={payload['value']}")
