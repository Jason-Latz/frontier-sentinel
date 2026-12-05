"""Multipart parsing exactly as app-ios/FrontierSentinel/ConsultClient.swift sends it, and never-500."""

import json
import logging
from itertools import count

import numpy as np
from fastapi.testclient import TestClient

from frontier_assistant import timing
from frontier_assistant.api import create_app
from frontier_assistant.pipeline import Assistant
from frontier_assistant.record_accuracy import RecordAccuracyPass

from conftest import REPORT_M4A, REPORT_TRANSCRIPT, FakeModel

SWIFT_DECODED_KEYS = {"transcript", "answer_text", "answer_audio_url", "follow_up_questions", "record"}
RECORD_KEYS = {"record_id", "created_at", "reporter_id", "village", "patient", "symptoms", "onset_days_ago",
               "danger_signs", "rdt_malaria", "events", "animal_deaths_nearby", "outcome", "signals",
               "transcript", "audio_uri", "model_id"}


def swift_multipart(fields, audio_path=None, boundary="fs-1234"):
    """Byte-for-byte the body ConsultClient.swift builds."""
    body = b""
    for name, value in fields.items():
        if value is None:
            continue
        body += f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
    if audio_path is not None:
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="audio"; filename="{audio_path.name}"\r\n'
                 "Content-Type: audio/mp4\r\n\r\n").encode()
        body += audio_path.read_bytes() + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    return body, {"Content-Type": f"multipart/form-data; boundary={boundary}"}


def test_consult_logs_one_stage_summary_without_changing_response(caplog, monkeypatch):
    ticks = count()
    monkeypatch.setattr(timing, "perf_counter", lambda: next(ticks) / 1000)
    correction = RecordAccuracyPass(lambda _: ["draft"], lambda *_: REPORT_TRANSCRIPT)
    assistant = Assistant(FakeModel(), {}, correct_transcript=correction, fix_consult_audio=True)
    client = TestClient(create_app(lambda: assistant))
    body, headers = swift_multipart({}, REPORT_M4A)

    with caplog.at_level(logging.INFO, logger="frontier_assistant.timing"):
        response = client.post("/consult", content=body, headers=headers)
        client.post("/consult", json={})

    assert set(response.json()) == SWIFT_DECODED_KEYS
    messages = [r.getMessage() for r in caplog.records if r.name == "frontier_assistant.timing"]
    assert len(messages) == 2
    audio, empty = [dict(pair.split("=") for pair in msg.removeprefix("consult timing ms: ").split())
                    for msg in messages]
    assert set(audio) == set(empty) == {
        "decode", "whisper", "fixer", "transcribe", "extraction", "persist_forward", "total",
    }
    active = {"decode", "whisper", "fixer", "extraction", "persist_forward"}
    assert all(float(audio[name]) == 1 for name in active)
    assert float(audio["total"]) >= sum(float(audio[name]) for name in active)
    assert float(audio["transcribe"]) == 0
    assert all(float(empty[name]) == 0 for name in empty if name != "total")


def make(model=None, store=None):
    assistant = Assistant(model or FakeModel(), store if store is not None else {})
    return TestClient(create_app(lambda: assistant)), assistant


def test_m4a_upload_from_app_is_decoded_transcribed_and_answered():
    model = FakeModel()
    client, _ = make(model)
    body, headers = swift_multipart({"reporter_id": "chw-014", "village": "Meliandou"}, REPORT_M4A)
    r = client.post("/consult", content=body, headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert SWIFT_DECODED_KEYS <= data.keys()
    assert RECORD_KEYS <= data["record"].keys()
    assert isinstance(data["answer_text"], str) and data["answer_text"]
    assert data["transcript"] == REPORT_TRANSCRIPT
    # ffmpeg produced 16 kHz mono float32 chunks of at most 30 s
    assert model.transcribe_calls, "audio was not transcribed"
    for wav in model.transcribe_calls:
        assert wav.dtype == np.float32 and wav.ndim == 1 and 0 < len(wav) <= 30 * 16000
    rec = data["record"]
    assert rec["reporter_id"] == "chw-014" and rec["village"]["name"] == "Meliandou"
    assert rec["model_id"] == "medgemma-2-e4b-stock"
    assert rec["patient"]["ref"].startswith("pseudonym-")
    assert data["follow_up_questions"] == ["Is anyone else sick at home?", "Any funerals in the last 3 weeks?",
                                           "Any sick or dead animals nearby?"]


def test_text_only_skips_transcription():
    model = FakeModel()
    client, _ = make(model)
    body, headers = swift_multipart({"text": REPORT_TRANSCRIPT})
    data = client.post("/consult", content=body, headers=headers).json()
    assert model.transcribe_calls == []
    assert data["transcript"] == REPORT_TRANSCRIPT and data["record"]["symptoms"]


def test_json_body_also_accepted():
    client, _ = make()
    data = client.post("/consult", json={"text": REPORT_TRANSCRIPT, "village": "Meliandou"}).json()
    assert data["record"]["village"]["name"] == "Meliandou"


def test_empty_request_returns_200_prompt():
    client, _ = make()
    body, headers = swift_multipart({})
    r = client.post("/consult", content=body, headers=headers)
    assert r.status_code == 200 and r.json()["answer_text"] and r.json()["record"] is None


def test_garbage_audio_falls_back_to_text_and_never_500():
    client, _ = make()
    boundary = "b"
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="text"\r\n\r\nchild with fever\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="audio"; filename="x.m4a"\r\n'
            "Content-Type: audio/mp4\r\n\r\nnot audio\r\n" f"--{boundary}--\r\n").encode()
    r = client.post("/consult", content=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    assert r.status_code == 200 and r.json()["transcript"] == "child with fever"


def test_broken_body_and_model_crash_never_500():
    client, _ = make(FakeModel(replies=[RuntimeError("CUDA out of memory")]))
    assert client.post("/consult", content=b"\x00\x01", headers={"Content-Type": "multipart/form-data; boundary=zz"}).status_code == 200
    body, headers = swift_multipart({"text": REPORT_TRANSCRIPT})
    r = client.post("/consult", content=body, headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert data["answer_text"] and data["record"]["record_id"]
    assert "unable to drink" in data["record"]["danger_signs"]
    assert "refer" in data["answer_text"].lower()


def test_assistant_factory_failure_never_500():
    client = TestClient(create_app(lambda: (_ for _ in ()).throw(RuntimeError("model not loaded"))))
    body, headers = swift_multipart({"text": "fever"})
    r = client.post("/consult", content=body, headers=headers)
    assert r.status_code == 200 and r.json()["answer_text"]


def test_healthz():
    client = TestClient(create_app(lambda: None, info=lambda: {"model_id": "medgemma-2-e4b-stock"}))
    assert client.get("/healthz").json() == {"ok": True, "model_id": "medgemma-2-e4b-stock"}


def test_response_is_valid_json_for_swift_decoder():
    client, _ = make()
    body, headers = swift_multipart({"text": REPORT_TRANSCRIPT})
    raw = client.post("/consult", content=body, headers=headers).content
    data = json.loads(raw)
    # Swift: answerText is non-optional String; record.recordId non-optional String; ageYears Double; onsetDaysAgo Int
    assert isinstance(data["answer_text"], str)
    assert isinstance(data["record"]["record_id"], str)
    assert isinstance(data["record"]["onset_days_ago"], int)
    assert all(isinstance(e["type"], str) for e in data["record"]["events"])
