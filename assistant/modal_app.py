"""Modal deployment of the /consult assistant (contract 2) on google/medgemma-2-E4B-it.

  cd assistant && uv run --group deploy modal serve modal_app.py     # https://<workspace>--frontier-sentinel-assistant-dev.modal.run
  cd assistant && uv run --group deploy modal deploy modal_app.py    # https://<workspace>--frontier-sentinel-assistant.modal.run

Deploy-time env vars (read on the machine that runs `modal deploy`, passed into the container):
  ASSISTANT_GPU     L4 (default), A10G or L40S
  MIN_CONTAINERS    0 (default); 1 keeps a warm GPU for the demo (billed while up)
  USE_ADAPTER       1 to load the LoRA adapter at ADAPTER_PATH (default /vol/adapters/latest) if it exists
  ADAPTER_PATH      override adapter dir on the volume
  RECORD_FIXER_ADAPTER_PATH  optional fixer LoRA dir, e.g. /vol/sentinel/ckpt/fixer/final
  DASHBOARD_URL     e.g. https://<workspace>--frontier-sentinel-dashboard-web.modal.run; each record is POSTed to /records
  DASHBOARD_API_KEY X-API-Key for the dashboard, if it was deployed with SENTINEL_USE_SECRET=1
  MAX_FOLLOW_UPS    3 (default)
Secret: `huggingface-secret` with HF_TOKEN (license for google/medgemma-2-E4B-it accepted). Volume: frontier-sentinel-vol.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

import modal

APP_NAME = "frontier-sentinel-assistant"
VOLUME_MOUNT = "/vol"
PASS_ENV = ("USE_ADAPTER", "ADAPTER_PATH", "RECORD_FIXER_ADAPTER_PATH", "DASHBOARD_URL", "DASHBOARD_API_KEY",
            "MAX_FOLLOW_UPS", "ASSISTANT_GPU")

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg")
    .pip_install(
        "torch>=2.5.0", "torchvision", "pillow",
        "transformers>=5.15.0",
        "accelerate>=1.2.0",
        "peft>=0.14.0",
        "librosa>=0.10.2",
        "soundfile>=0.12.1",
        "numpy>=1.26.0",
        "fastapi>=0.115",
        "python-multipart>=0.0.9",
        "httpx>=0.27",
    )
    .env({"HF_HOME": f"{VOLUME_MOUNT}/hf_cache", "TOKENIZERS_PARALLELISM": "false"})
    .add_local_python_source("frontier_assistant")
)

app = modal.App(APP_NAME, image=image)
volume = modal.Volume.from_name("frontier-sentinel-vol", create_if_missing=True)
records = modal.Dict.from_name("frontier-sentinel-assistant-records", create_if_missing=True)
deploy_env = modal.Secret.from_dict({k: os.environ[k] for k in PASS_ENV if os.environ.get(k)})


@app.cls(
    gpu=os.environ.get("ASSISTANT_GPU", "L4"),
    min_containers=int(os.environ.get("MIN_CONTAINERS", "0")),
    scaledown_window=900,
    timeout=600,
    secrets=[modal.Secret.from_name("huggingface-secret"), deploy_env],
    volumes={VOLUME_MOUNT: volume},
)
@modal.concurrent(max_inputs=8)
class Assistant:
    @modal.enter()
    def load(self):
        from frontier_assistant.dashboard import make_forwarder
        from frontier_assistant.medgemma import BASE_MODEL_ID, MedGemma
        from frontier_assistant.pipeline import STOCK_MODEL_ID, TUNED_MODEL_ID, Assistant as Pipeline
        from frontier_assistant.record_accuracy import RecordAccuracyPass, Whisper

        logging.basicConfig()
        logging.getLogger("frontier_assistant.timing").setLevel(logging.INFO)

        adapter = os.environ.get("ADAPTER_PATH", f"{VOLUME_MOUNT}/adapters/latest")
        use_adapter = os.environ.get("USE_ADAPTER") == "1" and Path(adapter).exists()
        self.model_id = TUNED_MODEL_ID if use_adapter else STOCK_MODEL_ID
        self.adapter = adapter if use_adapter else None
        self.fixer_adapter = os.environ.get("RECORD_FIXER_ADAPTER_PATH")
        self.model = MedGemma(BASE_MODEL_ID, lora_adapter_path=self.adapter, fixer_adapter_path=self.fixer_adapter)
        audio_dir = Path(VOLUME_MOUNT) / "assistant" / "audio"

        def save_audio(data: bytes, filename: str, rid: str) -> str:
            ext = Path(filename).suffix or ".m4a"
            d = audio_dir / rid
            d.mkdir(parents=True, exist_ok=True)
            p = d / f"{len(list(d.iterdir())):02d}{ext}"
            p.write_bytes(data)
            return f"modal-volume://frontier-sentinel-vol/{p.relative_to(VOLUME_MOUNT)}"

        self.pipeline = Pipeline(
            self.model, records, model_id=self.model_id, forward=make_forwarder(), audio_saver=save_audio,
            correct_transcript=RecordAccuracyPass(Whisper().transcribe, self.model.fix_transcript),
            record_sync_model_id=TUNED_MODEL_ID if self.fixer_adapter else self.model_id,
            fix_consult_audio=bool(self.fixer_adapter),
            max_follow_ups=int(os.environ.get("MAX_FOLLOW_UPS", "3")))

    @modal.asgi_app(label=APP_NAME)
    def web(self):
        from frontier_assistant.api import create_app

        return create_app(lambda: self.pipeline, info=lambda: {
            "model_id": self.model_id, "adapter": self.adapter,
            "dashboard": bool(os.environ.get("DASHBOARD_URL")), "gpu": os.environ.get("ASSISTANT_GPU", "L4"),
        })
