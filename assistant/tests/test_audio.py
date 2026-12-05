import subprocess

import numpy as np
import pytest

from frontier_assistant.audio import AudioError, chunk, decode_to_16k_mono, duration_seconds

from conftest import FOLLOWUP_M4A, REPORT_M4A


def test_decode_app_m4a_to_16k_mono():
    wav = decode_to_16k_mono(REPORT_M4A.read_bytes())
    assert wav.dtype == np.float32 and wav.ndim == 1
    assert 1.0 < duration_seconds(wav) < 60
    assert np.abs(wav).max() > 0.01


def test_decode_wav_and_chunk_long_audio():
    proc = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=70",
                           "-ar", "44100", "-ac", "2", "-f", "wav", "pipe:1"], capture_output=True, check=True)
    wav = decode_to_16k_mono(proc.stdout)
    assert abs(duration_seconds(wav) - 70) < 0.1
    parts = chunk(wav)
    assert [round(len(p) / 16000) for p in parts] == [30, 30, 10]


def test_chunk_drops_tiny_tail_but_keeps_short_clip():
    assert len(chunk(np.zeros(16000 * 30 + 100, dtype=np.float32))) == 1
    assert len(chunk(np.zeros(100, dtype=np.float32))) == 1


def test_followup_clip_decodes():
    assert duration_seconds(decode_to_16k_mono(FOLLOWUP_M4A.read_bytes())) > 1


@pytest.mark.parametrize("data", [b"", b"definitely not audio"])
def test_bad_audio_raises_audio_error(data):
    with pytest.raises(AudioError):
        decode_to_16k_mono(data)
