"""Evaluate stock google/medgemma-2-E4B-it (and Whisper large-v3 baseline) on all 4 held-out tasks.

Usage (once MODAL_TOKEN_ID/SECRET and Modal `huggingface-secret` are configured):
  # Fast smoke test (1 audio clip + 1 text question):
  uv run --python 3.12 modal run modal_scripts/eval_stock.py --smoke-test

  # Full held-out evaluation on all 4 benchmarks + Whisper baseline:
  uv run --python 3.12 modal run modal_scripts/eval_stock.py --tasks all
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import modal

from modal_scripts.common import (
    BASE_MODEL_ID,
    GPU_TYPE,
    HF_SECRET_NAME,
    VOLUME_MOUNT,
    app,
    ensure_afrispeech_audio,
    generate_text,
    image,
    load_audio_segment,
    load_medgemma2,
    transcribe_audio_clip,
    volume,
)


@app.function(
    image=image,
    gpu=GPU_TYPE,
    timeout=4 * 3600,  # one task per container; AfriMed-QA (712 items, sequential generate) alone exceeded 1 h
    secrets=[modal.Secret.from_name(HF_SECRET_NAME)],
    volumes={VOLUME_MOUNT: volume},
)
def run_stock_eval(
    tasks: list[str],
    smoke_test: bool = False,
    lora_adapter_path: str | None = None,
    model_label: str = "medgemma-2-e4b-stock",
    limit: int | None = None,
    text_batch_size: int = 1,
) -> dict[str, Any]:
    """Run MedGemma 2 E4B evaluation on selected held-out tasks and return Contract 3 dicts + predictions."""
    from frontier_bench.followups import (
        format_followup_prompt,
        load_followup_scenarios,
        score_followup_predictions,
    )
    from frontier_bench.predictions import (
        build_afrimedqa_prediction_records,
        build_followup_prediction_records,
        build_iyawobench_prediction_records,
        build_speech_prediction_records,
        write_predictions_jsonl,
    )
    from frontier_bench.speech_afrispeech import (
        build_afrispeech_medical_splits,
        load_afrispeech_dialog_metadata,
        score_afrispeech_predictions,
    )
    from frontier_bench.text_afrimedqa import (
        build_clean_afrimedqa_splits,
        format_mcq_prompt,
        load_afrimedqa_raw,
        score_afrimedqa_predictions,
    )
    from frontier_bench.text_iyawobench import (
        format_triage_prompt,
        load_iyawobench,
        score_iyawobench_predictions,
    )

    cache_root = Path(VOLUME_MOUNT) / "cache"
    results_dir = Path(VOLUME_MOUNT) / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    model, processor = load_medgemma2(BASE_MODEL_ID, lora_adapter_path=lora_adapter_path)
    outputs: dict[str, dict[str, Any]] = {}
    predictions_by_task: dict[str, list[dict[str, Any]]] = {}

    def answer(prompts: list[str], max_tokens: int) -> list[str]:
        if text_batch_size == 1:
            return [generate_text(model, processor, prompt, max_new_tokens=max_tokens) for prompt in prompts]
        import torch

        processor.tokenizer.padding_side = "left"
        predictions = []
        for start in range(0, len(prompts), text_batch_size):
            messages = [
                [{"role": "user", "content": [{"type": "text", "text": prompt}]}]
                for prompt in prompts[start:start + text_batch_size]
            ]
            inputs = processor.apply_chat_template(
                messages, tokenize=True, add_generation_prompt=True, padding=True,
                return_dict=True, return_tensors="pt",
            ).to(model.device)
            with torch.inference_mode():
                ids = model.generate(**inputs, do_sample=False, max_new_tokens=max_tokens)
            decoded = processor.batch_decode(ids[:, inputs["input_ids"].shape[1]:], skip_special_tokens=True)
            predictions.extend(text.strip() for text in decoded)
        return predictions

    if "afrimedqa" in tasks:
        raw_rows, src = load_afrimedqa_raw(cache_dir=cache_root / "afrimedqa")
        splits = build_clean_afrimedqa_splits(raw_rows, source=src)
        items = splits.test[:1] if smoke_test else splits.test
        preds = answer([format_mcq_prompt(it) for it in items], 64)
        res = score_afrimedqa_predictions(
            items,
            preds,
            model_id=model_label,
            split="smoke" if smoke_test else "test",
        )
        res.write(results_dir)
        pred_records = build_afrimedqa_prediction_records(items, preds)
        write_predictions_jsonl(results_dir, model_label, res.task, pred_records)
        volume.commit()
        outputs[res.task] = res.to_dict()
        predictions_by_task[res.task] = pred_records

    if "iyawobench" in tasks:
        vignettes, _ = load_iyawobench(cache_dir=cache_root / "iyawobench")
        items = vignettes[:1] if smoke_test else vignettes
        preds = answer([format_triage_prompt(v) for v in items], 96)
        res = score_iyawobench_predictions(
            items,
            preds,
            model_id=model_label,
            split="smoke" if smoke_test else "test",
        )
        res.write(results_dir)
        pred_records = build_iyawobench_prediction_records(items, preds)
        write_predictions_jsonl(results_dir, model_label, res.task, pred_records)
        volume.commit()
        outputs[res.task] = res.to_dict()
        predictions_by_task[res.task] = pred_records

    if "followups" in tasks:
        scenarios = load_followup_scenarios(split="test")
        items = scenarios[:1] if smoke_test else scenarios
        preds = answer([format_followup_prompt(sc) for sc in items], 192)
        res = score_followup_predictions(
            items,
            preds,
            model_id=model_label,
            split="smoke" if smoke_test else "test",
        )
        res.write(results_dir)
        pred_records = build_followup_prediction_records(items, preds)
        write_predictions_jsonl(results_dir, model_label, res.task, pred_records)
        volume.commit()
        outputs[res.task] = res.to_dict()
        predictions_by_task[res.task] = pred_records

    if "speech" in tasks:
        speech_rows = load_afrispeech_dialog_metadata(cache_dir=cache_root / "afrispeech_dialog")
        speech_splits = build_afrispeech_medical_splits(speech_rows)
        segs = speech_splits.test_segments[:1] if smoke_test else speech_splits.test_segments
        if limit:  # evenly spaced across the held-out conversations
            segs = segs[:: max(1, len(segs) // limit)][:limit]
        audio_map = ensure_afrispeech_audio(
            [s.file_name for s in segs], cache_root / "afrispeech_dialog/audio"
        )
        refs: list[str] = []
        hyps: list[str] = []
        for seg in segs:
            wav = load_audio_segment(audio_map[seg.file_name], seg.start_sec, seg.end_sec)
            hyp = transcribe_audio_clip(model, processor, wav, max_new_tokens=256)
            refs.append(seg.text)
            hyps.append(hyp)
        res = score_afrispeech_predictions(
            refs,
            hyps,
            model_id=model_label,
            split="smoke" if smoke_test else "test",
        )
        res.write(results_dir)
        pred_records = build_speech_prediction_records(segs, hyps)
        write_predictions_jsonl(results_dir, model_label, res.task, pred_records)
        volume.commit()
        outputs[res.task] = res.to_dict()
        predictions_by_task[res.task] = pred_records

    volume.commit()
    return {"results": outputs, "predictions": predictions_by_task}


@app.function(
    image=image,
    gpu="L4",
    timeout=1800,
    volumes={VOLUME_MOUNT: volume},
)
def run_whisper_baseline(smoke_test: bool = False, limit: int | None = None) -> dict[str, Any]:
    """Evaluate Whisper large-v3 baseline on the exact same AfriSpeech-Dialog held-out segments."""
    import torch
    from transformers import pipeline

    from frontier_bench.predictions import (
        build_speech_prediction_records,
        write_predictions_jsonl,
    )
    from frontier_bench.speech_afrispeech import (
        build_afrispeech_medical_splits,
        load_afrispeech_dialog_metadata,
        score_afrispeech_predictions,
    )

    cache_root = Path(VOLUME_MOUNT) / "cache"
    results_dir = Path(VOLUME_MOUNT) / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    speech_rows = load_afrispeech_dialog_metadata(cache_dir=cache_root / "afrispeech_dialog")
    speech_splits = build_afrispeech_medical_splits(speech_rows)
    segs = speech_splits.test_segments[:1] if smoke_test else speech_splits.test_segments
    if limit:  # same evenly spaced clips as run_stock_eval
        segs = segs[:: max(1, len(segs) // limit)][:limit]
    audio_map = ensure_afrispeech_audio(
        [s.file_name for s in segs], cache_root / "afrispeech_dialog/audio"
    )

    # transformers Whisper (faster-whisper's CTranslate2 needs CUDA 12 cuBLAS; the image has CUDA 13 torch).
    whisper = pipeline(
        "automatic-speech-recognition",
        model="openai/whisper-large-v3",
        torch_dtype=torch.float16,
        device="cuda",
    )
    refs: list[str] = []
    hyps: list[str] = []
    for seg in segs:
        wav = load_audio_segment(audio_map[seg.file_name], seg.start_sec, seg.end_sec)
        out = whisper(
            {"raw": wav, "sampling_rate": 16000},
            generate_kwargs={"language": "en", "task": "transcribe", "num_beams": 5},
        )
        hyp = out["text"].strip()
        refs.append(seg.text)
        hyps.append(hyp)

    res = score_afrispeech_predictions(
        refs,
        hyps,
        model_id="whisper-large-v3",
        split="smoke" if smoke_test else "test",
    )
    res.write(results_dir)
    pred_records = build_speech_prediction_records(segs, hyps)
    write_predictions_jsonl(results_dir, "whisper-large-v3", res.task, pred_records)
    volume.commit()
    return {"result": res.to_dict(), "predictions": pred_records}


def run_tasks_parallel(
    selected: list[str],
    smoke_test: bool = False,
    lora_adapter_path: str | None = None,
    model_label: str = "medgemma-2-e4b-stock",
) -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    """Run each task in its own GPU container at the same time, then merge the bundles."""
    calls = [
        run_stock_eval.spawn(
            [t], smoke_test=smoke_test, lora_adapter_path=lora_adapter_path, model_label=model_label
        )
        for t in selected
    ]
    results: dict[str, Any] = {}
    preds: dict[str, list[dict[str, Any]]] = {}
    for call in calls:
        bundle = call.get()
        results.update(bundle["results"])
        preds.update(bundle["predictions"])
    return results, preds


@app.local_entrypoint()
def main(
    tasks: str = "all",
    smoke_test: bool = False,
    include_whisper: bool = True,
    results_dir: str = "../results",
) -> None:
    from frontier_bench.predictions import write_predictions_jsonl

    all_tasks = ["afrimedqa", "iyawobench", "followups", "speech"]
    selected = all_tasks if tasks == "all" else [t.strip() for t in tasks.split(",") if t.strip()]
    if smoke_test and tasks == "all":
        selected = ["afrimedqa", "speech"]

    out_dir = Path(results_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    stock_results, stock_preds = run_tasks_parallel(selected, smoke_test=smoke_test)
    whisper_call = (
        run_whisper_baseline.spawn(smoke_test=smoke_test)
        if include_whisper and "speech" in selected
        else None
    )
    for task_name, payload in stock_results.items():
        path = out_dir / f"{payload['model_id']}_{task_name}.json"
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {path}: {payload['metric']}={payload['value']}")
        if task_name in stock_preds:
            pred_path = write_predictions_jsonl(
                out_dir, payload["model_id"], task_name, stock_preds[task_name]
            )
            print(f"Wrote {pred_path} ({len(stock_preds[task_name])} items)")

    if include_whisper and "speech" in selected:
        whisper_bundle = whisper_call.get()
        whisper_payload = whisper_bundle["result"]
        wpath = out_dir / f"{whisper_payload['model_id']}_{whisper_payload['task']}.json"
        wpath.write_text(json.dumps(whisper_payload, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {wpath}: {whisper_payload['metric']}={whisper_payload['value']}")
        wpred_path = write_predictions_jsonl(
            out_dir,
            whisper_payload["model_id"],
            whisper_payload["task"],
            whisper_bundle["predictions"],
        )
        print(f"Wrote {wpred_path} ({len(whisper_bundle['predictions'])} items)")
