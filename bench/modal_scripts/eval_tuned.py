"""Evaluate LoRA fine-tuned google/medgemma-2-E4B-it on all 4 held-out test sets and plot results.

Usage (after running finetune_lora.py):
  uv run --python 3.12 modal run modal_scripts/eval_tuned.py::eval_tuned_main --tasks all
"""

from __future__ import annotations

import json
from pathlib import Path

from modal_scripts.common import app
from modal_scripts.eval_stock import run_stock_eval
from modal_scripts.finetune_lora import LORA_OUTPUT_DIR


@app.local_entrypoint()
def eval_tuned_main(
    tasks: str = "all",
    smoke_test: bool = False,
    adapter_path: str = LORA_OUTPUT_DIR,
    results_dir: str = "../results",
) -> None:
    from frontier_bench.plot import plot_from_results_dir

    all_tasks = ["afrimedqa", "iyawobench", "followups", "speech"]
    selected = all_tasks if tasks == "all" else [t.strip() for t in tasks.split(",") if t.strip()]

    out_dir = Path(results_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    tuned_results = run_stock_eval.remote(
        selected,
        smoke_test=smoke_test,
        lora_adapter_path=adapter_path,
        model_label="medgemma-2-e4b-tuned",
    )
    for task_name, payload in tuned_results.items():
        path = out_dir / f"{payload['model_id']}_{task_name}.json"
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {path}: {payload['metric']}={payload['value']}")

    chart_path = plot_from_results_dir(out_dir)
    print(f"Updated benchmark chart: {chart_path}")
