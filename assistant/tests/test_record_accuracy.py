import ast
import json
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from fastapi.testclient import TestClient

from frontier_assistant.api import create_app
from frontier_assistant.audio import TARGET_SAMPLE_RATE
from frontier_assistant.medgemma import MedGemma
from frontier_assistant.pipeline import Assistant
from frontier_assistant.record_accuracy import RecordAccuracyPass, Whisper

from conftest import REPORT_JSON, REPORT_M4A, REPORT_TRANSCRIPT, FakeModel
from test_api import swift_multipart


def post_sync(client, record, audio=REPORT_M4A):
    body, headers = swift_multipart({"record": json.dumps(record)}, audio)
    response = client.post("/consult", content=body, headers=headers)
    assert response.status_code == 200
    return response.json()


def test_sync_rebuilds_and_forwards_only_corrected_case():
    record = {
        "record_id": "synced-case",
        "created_at": "2026-12-05T09:12:00Z",
        "reporter_id": "chw-014",
        "village": {"name": "Meliandou", "osm_id": "node/123", "lat": 8.62, "lon": -10.06},
        "patient": {"ref": "pseudonym-a", "household_ref": "hh-a", "age_years": 6},
        "symptoms": ["cough"],
        "signals": ["animal_die_off"],
        "transcript": "Stale transcript",
    }
    draft = Mock(return_value=["She cannot think."])
    fix = Mock(return_value=REPORT_TRANSCRIPT)
    reply = dict(REPORT_JSON, events=[{"type": "travel", "days_ago": 1, "village": "Gueckedou"}])
    model = FakeModel(replies=[json.dumps(reply)])
    save = Mock()
    forward = Mock()
    store = {record["record_id"]: {"record": record}}
    assistant = Assistant(model, store, forward=forward, audio_saver=save,
                          correct_transcript=RecordAccuracyPass(draft, fix))
    result = post_sync(TestClient(create_app(lambda: assistant)), record)

    [wav] = draft.call_args.args[0]
    assert wav.ndim == 1 and wav.dtype == np.float32
    assert fix.call_args.args[0] is wav
    assert fix.call_args.args[1] == draft.return_value[0]
    assert model.transcribe_calls == []
    assert REPORT_TRANSCRIPT in model.prompts[0]
    assert draft.return_value[0] not in model.prompts[0]
    corrected = result["record"]
    for key in ("record_id", "created_at", "reporter_id", "village"):
        assert corrected[key] == record[key]
    assert corrected["patient"] == {"ref": "pseudonym-a", "household_ref": "hh-a", "age_years": 2, "sex": "F"}
    assert corrected["events"] == [{"type": "travel", "date": "2026-12-04", "village": "Gueckedou"}]
    assert corrected["symptoms"] == reply["symptoms"]
    assert corrected["transcript"] == result["transcript"] == REPORT_TRANSCRIPT
    assert corrected["transcript_draft"] == draft.return_value[0]
    assert "fever_rdt_negative_with_danger_sign" in corrected["signals"]
    assert "animal_die_off" not in corrected["signals"]
    assert corrected["audio_uri"] is None
    save.assert_not_called()
    forward.assert_called_once_with(corrected)
    assert store["synced-case"]["record"] == corrected


def test_ordinary_consult_does_not_run_record_pass():
    correct = Mock()
    model = FakeModel()
    assistant = Assistant(model, {}, correct_transcript=correct)
    body, headers = swift_multipart({"record_id": "queued-consult"}, REPORT_M4A)
    result = TestClient(create_app(lambda: assistant)).post("/consult", content=body, headers=headers).json()
    assert result["transcript"] == REPORT_TRANSCRIPT
    assert model.transcribe_calls
    correct.assert_not_called()


@pytest.mark.parametrize("failure", ["missing_audio", "missing_id", "correction", "extraction"])
def test_failed_sync_does_not_replace_or_forward(failure):
    record = {"record_id": "case"}
    correct = Mock(return_value=REPORT_TRANSCRIPT, side_effect=RuntimeError if failure == "correction" else None)
    replies = ["not JSON"] if failure == "extraction" else None
    forward = Mock()
    store = {"case": {"record": record}}
    assistant = Assistant(FakeModel(replies=replies), store, forward=forward, correct_transcript=correct)
    result = post_sync(TestClient(create_app(lambda: assistant)), {} if failure == "missing_id" else record,
                       None if failure == "missing_audio" else REPORT_M4A)
    assert result["record"] is None and result["error"]
    forward.assert_not_called()
    assert store == {"case": {"record": record}}


def test_fixer_conditions_on_audio_and_overnight_prompt():
    model = MedGemma.__new__(MedGemma)
    model._run = Mock(return_value="corrected")
    model.processor = SimpleNamespace(tokenizer=Mock())
    model.processor.tokenizer.encode.return_value = [1, 2, 3]
    model._fixer_adapter = "fixer"
    wav = np.zeros(TARGET_SAMPLE_RATE, dtype=np.float32)
    draft = "Draft with misheard words."
    assert model.fix_transcript(wav, draft) == "corrected"
    content, _, adapter = model._run.call_args.args
    benchmark = Path(__file__).resolve().parents[2] / "bench/modal_scripts/sentinel_overnight.py"
    prompt = next(ast.literal_eval(n.value) for n in ast.parse(benchmark.read_text()).body
                  if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                  and n.targets[0].id == "FIXER_PROMPT")
    assert content[0]["type"] == "audio" and content[0]["audio"] is wav
    assert content[1] == {"type": "text", "text": prompt.format(draft=draft)}
    assert adapter == "fixer"


@pytest.mark.parametrize(("draft_tokens", "limit"), [(1, 34), (3, 37), (120, 212), (200, 256)])
def test_fixer_cap_uses_medgemma_draft_tokens(draft_tokens, limit):
    model = MedGemma.__new__(MedGemma)
    model._run = Mock(return_value="corrected")
    tokenizer = Mock()
    tokenizer.encode.return_value = [0] * draft_tokens
    model.processor = SimpleNamespace(tokenizer=tokenizer)
    model._fixer_adapter = "fixer"
    model._consult_adapter = None
    wav = np.zeros(TARGET_SAMPLE_RATE, dtype=np.float32)

    assert model.fix_transcript(wav, "draft") == "corrected"
    tokenizer.encode.assert_called_once_with("draft", add_special_tokens=False)
    assert draft_tokens <= model._run.call_args.args[1] == limit
    model.generate("JSON extraction")
    assert model._run.call_args.args[1] == 700


def test_fixer_adapter_is_separate_from_consult_adapter(monkeypatch):
    model = Mock()
    model.disable_adapter.return_value = nullcontext()
    pretrained = Mock(return_value=model)
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(bfloat16=object()))
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(
        AutoProcessor=Mock(), AutoModelForImageTextToText=Mock(),
    ))
    monkeypatch.setitem(sys.modules, "peft", SimpleNamespace(
        PeftModel=SimpleNamespace(from_pretrained=pretrained),
    ))
    fixer_path = "/vol/sentinel/ckpt/fixer/final"
    medgemma = MedGemma(fixer_adapter_path=fixer_path)
    assert pretrained.call_args.args[1] == fixer_path
    assert pretrained.call_args.kwargs == {"adapter_name": "fixer"}
    with medgemma._use_adapter(medgemma._fixer_adapter):
        model.set_adapter.assert_called_once_with("fixer")
    with medgemma._use_adapter(medgemma._consult_adapter):
        model.disable_adapter.assert_called_once()


def test_whisper_large_v3_is_loaded_once(monkeypatch):
    dtype = object()
    asr = Mock(side_effect=[[{"text": " draft "}], [{"text": " first "}, {"text": " second "}]])
    loader = Mock(return_value=asr)
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(float16=dtype))
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(pipeline=loader))
    whisper = Whisper()
    loader.assert_not_called()
    wav = np.zeros(TARGET_SAMPLE_RATE, dtype=np.float32)
    other = np.ones(TARGET_SAMPLE_RATE, dtype=np.float32)
    assert whisper.transcribe([wav]) == ["draft"]
    assert whisper.transcribe([wav, other]) == ["first", "second"]
    loader.assert_called_once_with("automatic-speech-recognition", model="openai/whisper-large-v3",
                                   dtype=dtype, device="cuda")
    assert asr.call_count == 2
    first, second = asr.call_args.args[0]
    assert first["raw"] is wav and second["raw"] is other
    assert first["sampling_rate"] == second["sampling_rate"] == TARGET_SAMPLE_RATE
    assert asr.call_args.kwargs == {
        "batch_size": 2, "generate_kwargs": {"language": "en", "task": "transcribe"},
    }


def test_record_accuracy_batches_all_chunks_and_skips_blank_fixer_input():
    wav = np.repeat(np.arange(1, 4, dtype=np.float32), 30 * TARGET_SAMPLE_RATE)
    draft = Mock(return_value=[" first draft ", " \n ", "third draft"])
    fix = Mock(side_effect=["First fixed.", "Third fixed."])
    corrected = RecordAccuracyPass(draft, fix)(wav)

    assert draft.call_count == 1
    clips = draft.call_args.args[0]
    assert [clip[0] for clip in clips] == [1, 2, 3]
    assert fix.call_count == 2
    for call, clip, expected in zip(fix.call_args_list, [clips[0], clips[2]], ["first draft", "third draft"]):
        assert call.args[0] is clip
        assert call.args[1] == expected
    assert corrected == "First fixed. Third fixed."
    assert corrected.draft == "first draft third draft"


def test_all_blank_drafts_keep_consult_fallback_and_fail_sync_safely():
    fix = Mock()
    forward = Mock()
    correction = RecordAccuracyPass(lambda _: [" "], fix)
    model = FakeModel()
    assistant = Assistant(model, {}, forward=forward, correct_transcript=correction, fix_consult_audio=True)
    client = TestClient(create_app(lambda: assistant))

    sync = post_sync(client, {"record_id": "blank"})
    assert sync["record"] is None
    assert "returned no text" in sync["error"]
    forward.assert_not_called()
    assert not model.transcribe_calls and not model.prompts
    body, headers = swift_multipart({}, REPORT_M4A)
    consult = client.post("/consult", content=body, headers=headers).json()
    assert consult["transcript"] == REPORT_TRANSCRIPT
    assert len(model.transcribe_calls) == 1
    fix.assert_not_called()


def test_consult_audio_uses_fixer_when_enabled_and_keeps_draft():
    draft = Mock(return_value=["She cannot think."])
    fix = Mock(return_value=REPORT_TRANSCRIPT)
    model = FakeModel()
    assistant = Assistant(model, {}, correct_transcript=RecordAccuracyPass(draft, fix), fix_consult_audio=True)
    body, headers = swift_multipart({"reporter_id": "chw-1"}, REPORT_M4A)
    result = TestClient(create_app(lambda: assistant)).post("/consult", content=body, headers=headers).json()
    assert model.transcribe_calls == []
    assert result["record"]["transcript"] == REPORT_TRANSCRIPT
    assert result["record"]["transcript_draft"] == "She cannot think."
    json.dumps(result["record"])


def test_consult_falls_back_to_medgemma_when_fixer_fails():
    model = FakeModel()
    assistant = Assistant(model, {}, correct_transcript=Mock(side_effect=RuntimeError), fix_consult_audio=True)
    body, headers = swift_multipart({"reporter_id": "chw-1"}, REPORT_M4A)
    result = TestClient(create_app(lambda: assistant)).post("/consult", content=body, headers=headers).json()
    assert model.transcribe_calls
    assert result["record"]["transcript"] == REPORT_TRANSCRIPT
    assert "transcript_draft" not in result["record"]


def test_sync_keeps_follow_up_facts_from_the_phone_record():
    record = {"record_id": "fu-case", "events": [{"type": "funeral", "date": "2026-12-01", "village": "Meliandou"}],
              "signals": ["household_cluster"], "animal_deaths_nearby": True}
    assistant = Assistant(FakeModel(), {}, correct_transcript=Mock(return_value=REPORT_TRANSCRIPT))
    corrected = post_sync(TestClient(create_app(lambda: assistant)), record)["record"]
    assert {"type": "funeral", "date": "2026-12-01", "village": "Meliandou"} in corrected["events"]
    assert "household_cluster" in corrected["signals"]
    assert "animal_die_off" in corrected["signals"]


def test_sync_fails_when_dashboard_forward_fails():
    store = {}
    assistant = Assistant(FakeModel(), store, forward=Mock(return_value=False),
                          correct_transcript=Mock(return_value=REPORT_TRANSCRIPT))
    result = post_sync(TestClient(create_app(lambda: assistant)), {"record_id": "lost-case"})
    assert result["record"] is None and result["error"]


def test_follow_up_answers_skip_the_fixer():
    correct = Mock(return_value="a long hallucinated line")
    model = FakeModel()
    assistant = Assistant(model, {}, correct_transcript=correct, fix_consult_audio=True)
    body, headers = swift_multipart({"record_id": "case-1", "question": "Is anyone else sick at home?"}, REPORT_M4A)
    TestClient(create_app(lambda: assistant)).post("/consult", content=body, headers=headers)
    correct.assert_not_called()
    assert model.transcribe_calls


def test_sync_merges_events_without_near_duplicates():
    record = {"record_id": "dup", "events": [{"type": "Travel", "date": "2026-12-04", "village": "gueckedou"}]}
    reply = dict(REPORT_JSON, events=[{"type": "travel", "days_ago": 1, "village": "Gueckedou"}])
    assistant = Assistant(FakeModel(replies=[json.dumps(reply)]), {}, correct_transcript=Mock(return_value=REPORT_TRANSCRIPT),
                          today=lambda: __import__("datetime").date(2026, 12, 5))
    corrected = post_sync(TestClient(create_app(lambda: assistant)), record)["record"]
    assert len([e for e in corrected["events"] if e["type"].lower() == "travel"]) == 1
