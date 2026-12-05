"""Run the stock and trained MedGemma models on the same three clinical tasks."""

from modal_scripts.common import GPU_TYPE, HF_SECRET_NAME, VOLUME_MOUNT, app, image, volume
from modal_scripts.eval_stock import run_stock_eval
from modal_scripts.finetune_lora import LORA_OUTPUT_DIR

import modal


@app.function(image=image, gpu=GPU_TYPE, timeout=1800, single_use_containers=True,
              secrets=[modal.Secret.from_name(HF_SECRET_NAME)], volumes={VOLUME_MOUNT: volume})
def score(task: str, tuned: bool) -> dict:
    label = "medgemma-2-e4b-clinical-" + ("tuned" if tuned else "stock")
    result = run_stock_eval.local(
        [task], model_label=label, lora_adapter_path=LORA_OUTPUT_DIR if tuned else None, text_batch_size=8,
    )
    return result["results"]


@app.local_entrypoint()
def compare() -> None:
    calls = [(task, tuned, score.spawn(task, tuned))
             for task in ("afrimedqa", "iyawobench", "followups") for tuned in (False, True)]
    for task, tuned, call in calls:
        print(task, tuned, call.get())
