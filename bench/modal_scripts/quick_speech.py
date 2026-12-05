"""Quick, cheap check of the speech hypothesis: N held-out AfriSpeech-Dialog clips, stock vs tuned vs Whisper.

  uv run --python 3.12 --extra modal modal run modal_scripts/quick_speech.py::quick_speech --n 10
Prints WER and medical-term error rate per model. Writes nothing to ../results (results stay on the volume
under results/, overwritten by the full run).
"""

from __future__ import annotations

from modal_scripts.common import app
from modal_scripts.eval_stock import run_stock_eval, run_whisper_baseline
from modal_scripts.finetune_lora import LORA_OUTPUT_DIR


@app.local_entrypoint()
def quick_speech(n: int = 10, whisper_too: bool = True) -> None:
    stock = run_stock_eval.spawn(["speech"], limit=n)
    tuned = run_stock_eval.spawn(
        ["speech"], limit=n, lora_adapter_path=LORA_OUTPUT_DIR, model_label="medgemma-2-e4b-tuned"
    )
    whisper = run_whisper_baseline.spawn(limit=n) if whisper_too else None
    rows = [next(iter(stock.get()["results"].values())),
            next(iter(tuned.get()["results"].values())),
            *([whisper.get()["result"]] if whisper else [])]
    for r in rows:
        print(f"{r['model_id']:28s} WER={r['value']:.3f}  medical_term_err={r.get('medical_term_error_rate')}  n={r['n_items']}")
