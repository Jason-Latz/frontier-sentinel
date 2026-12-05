"""MedGemma 2 E4B loading and generation on GPU.

Adapted from bench/modal_scripts/common.py (load_medgemma2, generate_text, transcribe_audio_clip). Copied
rather than imported because importing that module registers the bench Modal app and image.
"""

from __future__ import annotations

import os
import threading
from typing import Any

from .prompts import TRANSCRIBE_PROMPT

BASE_MODEL_ID = "google/medgemma-2-E4B-it"


class MedGemma:
    def __init__(self, model_id: str = BASE_MODEL_ID, lora_adapter_path: str | None = None):
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        token = os.environ.get("HF_TOKEN")
        self.processor = AutoProcessor.from_pretrained(model_id, token=token)
        model = AutoModelForImageTextToText.from_pretrained(
            model_id, token=token, torch_dtype=torch.bfloat16, device_map="auto")
        if lora_adapter_path:
            from peft import PeftModel

            model = PeftModel.from_pretrained(model, lora_adapter_path)
        model.eval()
        self.model = model
        self._lock = threading.Lock()

    def _run(self, content: list[dict[str, Any]], max_new_tokens: int) -> str:
        import torch

        messages = [{"role": "user", "content": content}]
        inputs = self.processor.apply_chat_template(
            messages, add_generation_prompt=True, tokenize=True, return_dict=True, return_tensors="pt",
        ).to(self.model.device)
        input_len = inputs["input_ids"].shape[-1]
        with self._lock, torch.inference_mode():
            output_ids = self.model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
        return self.processor.decode(output_ids[0][input_len:], skip_special_tokens=True).strip()

    def transcribe(self, wav_16k: Any) -> str:
        return self._run([{"type": "audio", "audio": wav_16k}, {"type": "text", "text": TRANSCRIBE_PROMPT}], 256)

    def generate(self, prompt: str, max_new_tokens: int = 700) -> str:
        return self._run([{"type": "text", "text": prompt}], max_new_tokens)
