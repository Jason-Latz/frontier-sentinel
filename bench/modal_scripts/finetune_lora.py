"""LoRA fine-tuning of google/medgemma-2-E4B-it on TRAIN splits ONLY (strict test exclusion).

Train data (NEVER includes any held-out test item):
1. AfriMed-QA v2 clean LoRA train split (2,878 expert single-answer MCQs)
2. WHO IDSR / CEBS follow-ups train split (15 rule-labelled scenarios)
3. AfriSpeech-Dialog medical train split (11 whole conversations / 154 audio segments <= 28s)

Strictly excluded from training (verified by `assert_no_test_leakage` before training starts):
- AfriMed-QA v2 held-out test split (722 MCQs)
- IyawoBench v1.0 (all 200 vignettes: strictly external held-out test only)
- WHO IDSR / CEBS follow-ups test split (25 scenarios)
- AfriSpeech-Dialog medical test split (6 whole conversations / 61 segments)

Usage (once MODAL_TOKEN_ID/SECRET and Modal `huggingface-secret` are configured):
  uv run --python 3.12 modal run modal_scripts/finetune_lora.py --epochs 2 --max-steps -1
"""

from __future__ import annotations

import json
import os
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
    image,
    load_audio_segment,
    volume,
)

LORA_OUTPUT_DIR = f"{VOLUME_MOUNT}/checkpoints/medgemma-2-e4b-lora"
LORA_TARGET_MODULES = [
    "q_proj",
    "k_proj",
    "v_proj",
    "o_proj",
    "gate_proj",
    "up_proj",
    "down_proj",
]


def assert_no_test_leakage(
    train_afrimed_ids: set[str],
    test_afrimed_ids: set[str],
    train_followup_ids: set[str],
    test_followup_ids: set[str],
    train_speech_files: set[str],
    test_speech_files: set[str],
    iyawobench_ids: set[str],
) -> None:
    """Hard runtime guard ensuring zero overlap between training and held-out test sets."""
    if not train_afrimed_ids.isdisjoint(test_afrimed_ids):
        raise RuntimeError("LEAKAGE DETECTED: AfriMed-QA train overlaps with held-out test!")
    if not train_afrimed_ids.isdisjoint(iyawobench_ids):
        raise RuntimeError("LEAKAGE DETECTED: IyawoBench IDs found in training set!")
    if not train_followup_ids.isdisjoint(test_followup_ids):
        raise RuntimeError("LEAKAGE DETECTED: Follow-ups train overlaps with held-out test!")
    if not train_speech_files.isdisjoint(test_speech_files):
        raise RuntimeError("LEAKAGE DETECTED: AfriSpeech-Dialog train conversations overlap with test!")


@app.function(
    image=image,
    gpu=GPU_TYPE,
    timeout=7200,
    secrets=[modal.Secret.from_name(HF_SECRET_NAME)],
    volumes={VOLUME_MOUNT: volume},
)
def train_medgemma2_lora(
    epochs: int = 2,
    learning_rate: float = 1e-4,
    lora_r: int = 16,
    lora_alpha: int = 32,
    grad_accum_steps: int = 8,
    max_steps: int = -1,
    include_speech: bool = True,
) -> dict[str, Any]:
    """Run LoRA SFT on MedGemma 2 E4B using strictly disjoint train splits."""
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForImageTextToText, AutoProcessor

    from frontier_bench.followups import (
        CANONICAL_QUESTIONS,
        format_followup_prompt,
        load_followup_scenarios,
    )
    from frontier_bench.schema import assert_no_test_leakage
    from frontier_bench.speech_afrispeech import (
        build_afrispeech_medical_splits,
        load_afrispeech_dialog_metadata,
    )
    from frontier_bench.text_afrimedqa import (
        build_clean_afrimedqa_splits,
        format_mcq_prompt,
        load_afrimedqa_raw,
    )
    from frontier_bench.text_iyawobench import load_iyawobench

    cache_root = Path(VOLUME_MOUNT) / "cache"

    # Load all splits and run hard leakage guard BEFORE touching the model
    raw_rows, src = load_afrimedqa_raw(cache_dir=cache_root / "afrimedqa")
    afrimed_splits = build_clean_afrimedqa_splits(raw_rows, source=src)
    iyawobench_vignettes, _ = load_iyawobench(cache_dir=cache_root / "iyawobench")
    fu_train = load_followup_scenarios(split="train")
    fu_test = load_followup_scenarios(split="test")
    speech_rows = load_afrispeech_dialog_metadata(cache_dir=cache_root / "afrispeech_dialog")
    speech_splits = build_afrispeech_medical_splits(speech_rows)

    assert_no_test_leakage(
        train_afrimed_ids={x.sample_id for x in afrimed_splits.train},
        test_afrimed_ids={x.sample_id for x in afrimed_splits.test},
        train_followup_ids={x.scenario_id for x in fu_train},
        test_followup_ids={x.scenario_id for x in fu_test},
        train_speech_files=set(speech_splits.train_files),
        test_speech_files=set(speech_splits.test_files),
        iyawobench_ids={v.vignette_id for v in iyawobench_vignettes},
    )

    # Assemble multimodal training examples (text + audio-to-transcript)
    examples: list[dict[str, Any]] = []

    for item in afrimed_splits.train:
        target = f"Answer: {item.correct_letter}"
        if item.answer_rationale:
            target = f"{target}\nRationale: {item.answer_rationale[:400]}"
        examples.append(
            {
                "kind": "text",
                "prompt": format_mcq_prompt(item),
                "target": target,
            }
        )

    for sc in fu_train:
        qs = [CANONICAL_QUESTIONS[c] for c in sc.expected_categories]
        examples.append(
            {
                "kind": "text",
                "prompt": format_followup_prompt(sc),
                "target": json.dumps({"follow_up_questions": qs}),
            }
        )

    speech_count = 0
    if include_speech:
        audio_map = ensure_afrispeech_audio(
            speech_splits.train_files, cache_root / "afrispeech_dialog/audio"
        )
        for seg in speech_splits.train_segments:
            examples.append(
                {
                    "kind": "audio",
                    "wav_path": str(audio_map[seg.file_name]),
                    "start_sec": seg.start_sec,
                    "end_sec": seg.end_sec,
                    "target": seg.text,
                }
            )
            speech_count += 1

    # Load base model + attach LoRA
    token = os.environ.get("HF_TOKEN")
    processor = AutoProcessor.from_pretrained(BASE_MODEL_ID, token=token)
    model = AutoModelForImageTextToText.from_pretrained(
        BASE_MODEL_ID,
        token=token,
        torch_dtype=torch.bfloat16,
        device_map="auto",
    )
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()

    def _language_model_targets(m) -> list[str]:
        # Only plain nn.Linear layers of the language model: the audio and vision towers use
        # Gemma4ClippableLinear, which PEFT cannot wrap.
        names = [
            n for n, mod in m.named_modules()
            if type(mod) is torch.nn.Linear and n.split(".")[-1] in LORA_TARGET_MODULES
        ]
        lm = [n for n in names if "language_model" in n]
        chosen = lm or [n for n in names if "audio" not in n and "vision" not in n]
        print(f"LoRA targets: {len(chosen)} linear layers (e.g. {chosen[:2]})")
        return chosen

    lora_cfg = LoraConfig(
        r=lora_r,
        lora_alpha=lora_alpha,
        lora_dropout=0.05,
        bias="none",
        target_modules=_language_model_targets(model),
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, lora_cfg)
    model.print_trainable_parameters()

    optimizer = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad],
        lr=learning_rate,
        weight_decay=0.01,
    )

    model.train()
    global_step = 0
    running_loss = 0.0
    optimizer.zero_grad()

    import random

    rng = random.Random(42)
    for epoch in range(epochs):
        rng.shuffle(examples)
        for idx, ex in enumerate(examples):
            if ex["kind"] == "text":
                messages = [
                    {"role": "user", "content": [{"type": "text", "text": ex["prompt"]}]},
                    {"role": "assistant", "content": [{"type": "text", "text": ex["target"]}]},
                ]
            else:
                wav = load_audio_segment(Path(ex["wav_path"]), ex["start_sec"], ex["end_sec"])
                messages = [
                    {
                        "role": "user",
                        "content": [
                            {"type": "audio", "audio": wav},
                            {
                                "type": "text",
                                "text": (
                                    "Transcribe this African-accented medical conversation verbatim in English. "
                                    "Output only the spoken words without speaker labels or commentary."
                                ),
                            },
                        ],
                    },
                    {"role": "assistant", "content": [{"type": "text", "text": ex["target"]}]},
                ]

            batch = processor.apply_chat_template(
                messages,
                tokenize=True,
                return_dict=True,
                return_tensors="pt",
            ).to(model.device)

            # Mask prompt tokens so loss is computed only on assistant target tokens
            prompt_messages = [messages[0]]
            prompt_inputs = processor.apply_chat_template(
                prompt_messages,
                add_generation_prompt=True,
                tokenize=True,
                return_dict=True,
                return_tensors="pt",
            )
            prompt_len = prompt_inputs["input_ids"].shape[-1]
            labels = batch["input_ids"].clone()
            labels[:, :prompt_len] = -100

            outputs = model(**batch, labels=labels)
            loss = outputs.loss / grad_accum_steps
            loss.backward()
            running_loss += float(outputs.loss.item())

            if (idx + 1) % grad_accum_steps == 0:
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()
                optimizer.zero_grad()
                global_step += 1
                if max_steps > 0 and global_step >= max_steps:
                    break
        if max_steps > 0 and global_step >= max_steps:
            break

    out_dir = Path(LORA_OUTPUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(out_dir))
    processor.save_pretrained(str(out_dir))

    manifest = {
        "base_model": BASE_MODEL_ID,
        "adapter_path": LORA_OUTPUT_DIR,
        "epochs": epochs,
        "global_steps": global_step,
        "mean_loss": round(running_loss / max(1, global_step * grad_accum_steps), 4),
        "train_counts": {
            "afrimedqa_train": len(afrimed_splits.train),
            "followups_train": len(fu_train),
            "afrispeech_train_segments": speech_count,
        },
        "excluded_test_counts": {
            "afrimedqa_test": len(afrimed_splits.test),
            "iyawobench_test": len(iyawobench_vignettes),
            "followups_test": len(fu_test),
            "afrispeech_test_segments": len(speech_splits.test_segments),
        },
        "leakage_guard_passed": True,
    }
    (out_dir / "train_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    volume.commit()
    return manifest


@app.local_entrypoint()
def finetune_main(
    epochs: int = 2,
    learning_rate: float = 1e-4,
    lora_r: int = 16,
    max_steps: int = -1,
    include_speech: bool = True,
) -> None:
    manifest = train_medgemma2_lora.remote(
        epochs=epochs,
        learning_rate=learning_rate,
        lora_r=lora_r,
        max_steps=max_steps,
        include_speech=include_speech,
    )
    print(json.dumps(manifest, indent=2))
