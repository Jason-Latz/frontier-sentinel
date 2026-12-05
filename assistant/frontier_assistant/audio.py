"""Decode any upload (m4a, wav, ...) to 16 kHz mono float32 with ffmpeg and split into <=30 s chunks."""

from __future__ import annotations

import subprocess

import numpy as np

TARGET_SAMPLE_RATE = 16000
MAX_CHUNK_SECONDS = 30.0  # MedGemma 2 E4B audio input cap
MAX_TOTAL_SECONDS = 120.0  # bound latency for one request


class AudioError(Exception):
    pass


def decode_to_16k_mono(data: bytes, timeout: float = 60.0) -> np.ndarray:
    if not data:
        raise AudioError("empty audio upload")
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
        "-ac", "1", "-ar", str(TARGET_SAMPLE_RATE), "-f", "f32le", "pipe:1",
    ]
    try:
        proc = subprocess.run(cmd, input=data, capture_output=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise AudioError(f"ffmpeg failed: {e}") from e
    if proc.returncode != 0 or not proc.stdout:
        raise AudioError(f"ffmpeg could not decode audio: {proc.stderr.decode(errors='replace')[:200]}")
    wav = np.frombuffer(proc.stdout, dtype=np.float32).copy()
    return wav[: int(MAX_TOTAL_SECONDS * TARGET_SAMPLE_RATE)]


def chunk(wav: np.ndarray, sr: int = TARGET_SAMPLE_RATE, max_seconds: float = MAX_CHUNK_SECONDS,
          min_seconds: float = 0.5) -> list[np.ndarray]:
    step = int(max_seconds * sr)
    pieces = [wav[i : i + step] for i in range(0, len(wav), step)]
    keep = [p for p in pieces if len(p) >= int(min_seconds * sr)]
    return keep or pieces[:1]


def duration_seconds(wav: np.ndarray, sr: int = TARGET_SAMPLE_RATE) -> float:
    return len(wav) / float(sr)
