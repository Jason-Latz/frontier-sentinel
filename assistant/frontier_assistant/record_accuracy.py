"""Whisper drafts and audio-conditioned MedGemma corrections for record sync."""

from __future__ import annotations

import threading
from typing import Any, Callable

from .audio import TARGET_SAMPLE_RATE, chunk
from .timing import stage

WHISPER_MODEL_ID = "openai/whisper-large-v3"


class Whisper:
    def __init__(self):
        self._pipeline = None
        self._lock = threading.Lock()

    def transcribe(self, wav_16k: Any) -> str:
        with self._lock:
            if self._pipeline is None:
                import torch
                from transformers import pipeline

                self._pipeline = pipeline(
                    "automatic-speech-recognition", model=WHISPER_MODEL_ID, dtype=torch.float16, device="cuda",
                )
            out = self._pipeline({"raw": wav_16k, "sampling_rate": TARGET_SAMPLE_RATE},
                                 generate_kwargs={"language": "en", "task": "transcribe"})
        return out["text"].strip()


class Corrected(str):
    """The corrected transcript; `.draft` keeps the Whisper draft it was fixed from."""

    draft: str = ""


class RecordAccuracyPass:
    def __init__(self, draft: Callable[[Any], str], fix: Callable[[Any, str], str]):
        self.draft = draft
        self.fix = fix

    def __call__(self, wav_16k: Any) -> Corrected:
        drafts, corrected = [], []
        for clip in chunk(wav_16k):
            with stage("whisper"):
                draft = self.draft(clip).strip()
            with stage("fixer"):
                text = self.fix(clip, draft).strip()
            if not text:
                raise ValueError("fixer returned an empty transcript chunk")
            drafts.append(draft)
            corrected.append(text)
        out = Corrected(" ".join(corrected))
        out.draft = " ".join(drafts)
        return out
