"""Shared Modal configuration, image, volume, and MedGemma 2 E4B inference helpers.

Requires (when executing on Modal):
- MODAL_TOKEN_ID and MODAL_TOKEN_SECRET configured (`modal setup`)
- A Modal secret named `huggingface-secret` containing `HF_TOKEN` with accepted access to
  `google/medgemma-2-E4B-it` (and optionally `intronhealth/afrimedqa_v2`).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import modal

APP_NAME = "frontier-sentinel-bench"
BASE_MODEL_ID = "google/medgemma-2-E4B-it"
VOLUME_NAME = "frontier-sentinel-vol"
VOLUME_MOUNT = "/vol"
HF_SECRET_NAME = "huggingface-secret"
GPU_TYPE = "A100-40GB"
MAX_AUDIO_SECONDS = 30.0
TARGET_SAMPLE_RATE = 16000

BENCH_ROOT = Path(__file__).resolve().parents[1]

app = modal.App(APP_NAME)
volume = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True)

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg", "libsndfile1")
    .pip_install(
        "torch>=2.5.0",
        "torchvision",
        "transformers>=5.15.0",
        "accelerate>=1.2.0",
        "peft>=0.14.0",
        "trl>=0.14.0",
        "bitsandbytes>=0.45.0",
        "datasets>=3.0.0",
        "huggingface_hub>=0.28.0",
        "jiwer>=3.0.4",
        "librosa>=0.10.2",
        "soundfile>=0.12.1",
        "matplotlib>=3.9.0",
        "numpy>=1.26.0",
        "pandas>=2.2.0",
        "requests>=2.32.0",
        "faster-whisper>=1.1.0",
    )
    .env(
        {
            "HF_HOME": f"{VOLUME_MOUNT}/hf_cache",
            "PYTHONPATH": "/root/src",
            "TOKENIZERS_PARALLELISM": "false",
        }
    )
    .add_local_dir(str(BENCH_ROOT / "src"), remote_path="/root/src")
    # The entrypoints import `modal_scripts.common`, so ship the package too (/root is on sys.path).
    .add_local_dir(str(BENCH_ROOT / "modal_scripts"), remote_path="/root/modal_scripts")
)


def load_medgemma2(
    model_id: str = BASE_MODEL_ID,
    lora_adapter_path: str | None = None,
) -> tuple[Any, Any]:
    """Load MedGemma 2 E4B-it (and optional PEFT LoRA adapter) in bfloat16 on CUDA."""
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    token = os.environ.get("HF_TOKEN")
    processor = AutoProcessor.from_pretrained(model_id, token=token)
    model = AutoModelForImageTextToText.from_pretrained(
        model_id,
        token=token,
        torch_dtype=torch.bfloat16,
        device_map="auto",
    )
    if lora_adapter_path is not None:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, lora_adapter_path)
    model.eval()
    return model, processor


def generate_text(
    model: Any,
    processor: Any,
    prompt: str,
    max_new_tokens: int = 128,
) -> str:
    """Run deterministic greedy text generation with MedGemma 2 E4B chat template."""
    import torch

    messages = [{"role": "user", "content": [{"type": "text", "text": prompt}]}]
    inputs = processor.apply_chat_template(
        messages,
        add_generation_prompt=True,
        tokenize=True,
        return_dict=True,
        return_tensors="pt",
    ).to(model.device)

    input_len = inputs["input_ids"].shape[-1]
    with torch.inference_mode():
        output_ids = model.generate(
            **inputs,
            max_new_tokens=max_new_tokens,
            do_sample=False,
        )
    generated = output_ids[0][input_len:]
    return processor.decode(generated, skip_special_tokens=True).strip()


def transcribe_audio_clip(
    model: Any,
    processor: Any,
    wav_16k: Any,
    sample_rate: int = TARGET_SAMPLE_RATE,
    max_new_tokens: int = 256,
) -> str:
    """Transcribe a <=30s 16 kHz mono audio array directly with MedGemma 2 E4B."""
    import torch

    max_samples = int(MAX_AUDIO_SECONDS * sample_rate)
    if len(wav_16k) > max_samples:
        wav_16k = wav_16k[:max_samples]

    messages = [
        {
            "role": "user",
            "content": [
                {"type": "audio", "audio": wav_16k},
                {
                    "type": "text",
                    "text": (
                        "Transcribe this African-accented medical conversation verbatim in English. "
                        "Output only the spoken words without speaker labels or commentary."
                    ),
                },
            ],
        }
    ]
    inputs = processor.apply_chat_template(
        messages,
        add_generation_prompt=True,
        tokenize=True,
        return_dict=True,
        return_tensors="pt",
    ).to(model.device)

    input_len = inputs["input_ids"].shape[-1]
    with torch.inference_mode():
        output_ids = model.generate(
            **inputs,
            max_new_tokens=max_new_tokens,
            do_sample=False,
        )
    generated = output_ids[0][input_len:]
    return processor.decode(generated, skip_special_tokens=True).strip()


def ensure_afrispeech_audio(file_names: list[str], audio_cache_dir: Path) -> dict[str, Path]:
    """Download required AfriSpeech-Dialog .wav files into persistent Modal volume cache."""
    import requests

    from frontier_bench.speech_afrispeech import AFRISPEECH_AUDIO_BASE_URL

    audio_cache_dir.mkdir(parents=True, exist_ok=True)
    local_paths: dict[str, Path] = {}
    for rel in sorted(set(file_names)):
        dest = audio_cache_dir / Path(rel).name
        if not dest.exists():
            url = f"{AFRISPEECH_AUDIO_BASE_URL}{rel}"
            resp = requests.get(url, timeout=120)
            resp.raise_for_status()
            dest.write_bytes(resp.content)
        local_paths[rel] = dest
    return local_paths


def load_audio_segment(
    wav_path: Path,
    start_sec: float,
    end_sec: float,
    target_sr: int = TARGET_SAMPLE_RATE,
) -> Any:
    """Load [start_sec, end_sec] slice from wav_path resampled to 16 kHz mono float32."""
    import librosa

    duration = min(MAX_AUDIO_SECONDS, max(0.5, end_sec - start_sec))
    wav, _ = librosa.load(str(wav_path), sr=target_sr, mono=True, offset=start_sec, duration=duration)
    return wav
