"""Print median stage timings for synthetic audio and mock inference, not GPU latency."""

import argparse
import io
import json
import sys
import wave
from pathlib import Path
from statistics import median
from time import sleep

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from frontier_assistant.audio import TARGET_SAMPLE_RATE  # noqa: E402
from frontier_assistant.pipeline import Assistant  # noqa: E402
from frontier_assistant.record_accuracy import RecordAccuracyPass, Whisper  # noqa: E402
from frontier_assistant.timing import STAGES, profile_request  # noqa: E402

DRAFT = "She has a fever and cannot drink."


def recording(seconds: int) -> bytes:
    samples = np.full(seconds * TARGET_SAMPLE_RATE, 1000, dtype="<i2")
    if seconds > 60:
        samples[30 * TARGET_SAMPLE_RATE:60 * TARGET_SAMPLE_RATE] = 0
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, TARGET_SAMPLE_RATE, 0, "NONE", "not compressed"))
        wav.writeframes(samples.tobytes())
    return buf.getvalue()


class MockMedGemma:
    def transcribe(self, wav):
        raise AssertionError("profiling unexpectedly used the fallback transcription")

    def fix_transcript(self, wav, draft):
        sleep(0.012)
        return draft or "Quiet pause."

    def generate(self, prompt):
        sleep(0.015)
        return json.dumps({"answer_text": "Refer to the health facility now.", "symptoms": ["fever"],
                           "danger_signs": ["unable to drink"]})


def mock_asr(inputs, **kwargs):
    clips = inputs if isinstance(inputs, list) else [inputs]
    sleep(0.008 + 0.002 * len(clips))
    results = [{"text": DRAFT if clip["raw"][0] else " "} for clip in clips]
    return results if isinstance(inputs, list) else results[0]


def profile(seconds: int, runs: int) -> dict[str, float]:
    model = MockMedGemma()
    whisper = Whisper()
    whisper._pipeline = mock_asr
    assistant = Assistant(model, {}, forward=lambda _: sleep(0.002), fix_consult_audio=True,
                          correct_transcript=RecordAccuracyPass(whisper.transcribe, model.fix_transcript))
    audio = recording(seconds)
    samples = []
    for _ in range(runs):
        with profile_request() as timings:
            result = assistant.consult({}, audio, "synthetic.wav")
        if not result["record"] or not result["transcript"]:
            raise RuntimeError("mock consult did not produce a report")
        samples.append(timings)
    return {name: 1000 * median(sample[name] for sample in samples) for name in STAGES}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    one, three = (profile(seconds, args.runs) for seconds in (1, 61))
    print(f"Mock model timing, median of {args.runs} runs; 3 chunks include 1 empty draft")
    print("| Stage | 1 chunk (ms) | 3 chunks (ms) |")
    print("| --- | ---: | ---: |")
    for name in STAGES:
        print(f"| {name} | {one[name]:.2f} | {three[name]:.2f} |")


if __name__ == "__main__":
    main()
