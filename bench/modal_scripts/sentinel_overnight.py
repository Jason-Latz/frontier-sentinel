"""Sentinel overnight run (Sat Dec 5, 2026). Plan: docs/plan.md.

Question: can MedGemma 2 E4B, trained on African-accented speech, get more of the medical words right than Whisper,
alone ("ear") or by listening to the audio and fixing Whisper's draft ("fixer")? Tested only on real human
recordings from AfriSpeech-200 test speakers that never appear in training.

Stages (one detached orchestrator on Modal, survives the Mac sleeping):
  1. download AfriSpeech-200 parquet chunks (public copy evie-8/afrispeech-200) and build train/test sets
     (speaker-disjoint; the 300 exploration clips in results/twin are excluded from the test set)
  2. ElevenLabs field reports (Nigerian-accented voices, place/drug/symptom vocabulary): TRAINING ONLY
  3. Whisper large-v3 drafts for every train, synthetic and test clip
  4. three fine-tunes in parallel: fixer (LoRA), fixer+ear (LoRA + audio tower), ear (LoRA + audio tower)
  5. development checkpoint selection, then held-out evaluation of the frozen winner and stock baselines

  cd bench && uv run --python 3.12 --extra modal modal run --detach modal_scripts/sentinel_overnight.py::main
Status: modal volume get frontier-sentinel-vol sentinel/status.json -
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path

import modal

from modal_scripts.common import HF_SECRET_NAME, VOLUME_MOUNT, app, image, volume

ROOT = f"{VOLUME_MOUNT}/sentinel"
REPO = "evie-8/afrispeech-200"
TRAIN_CHUNKS = [f"data/train-{i:05d}-of-00028.parquet" for i in range(0, 28, 3)]  # 10 of 28 chunks
TEST_CHUNKS = [f"data/test-{i:05d}-of-00012.parquet" for i in range(12)]
N_TRAIN = 16000
N_TEST = 1000
N_SYNTH = 2000
WHISPER = "openai/whisper-large-v3"
COMMUNITY_WHISPER = "Professor/whisper-medium-afrispeech"
WHISPER_DECODE = {"language": "en", "task": "transcribe", "num_beams": 5}
SHARD = 1000
MEDGEMMA = "google/medgemma-2-E4B-it"
NEUTRAL_PROMPT = "Transcribe this audio verbatim in English. Output only the spoken words."
FIXER_PROMPT = (
    "A speech recognizer produced this draft transcript of the audio:\n\"{draft}\"\n"
    "Listen to the audio and output the corrected verbatim transcript in English. "
    "Fix misheard words, especially medical terms, drug names and names. Output only the transcript."
)
VARIANTS = {
    "fixer": {"draft": True, "audio_tower": False},
    "fixer_ear": {"draft": True, "audio_tower": True},
    "ear": {"draft": False, "audio_tower": True},
}
ABLATION_VARIANTS = ("fixer_ablation_human", "fixer_ablation_mixed")
HARD_FIXER = "fixer_hard"
RANDOM_FIXER = "fixer_random_2400"
SHORT_FIXERS = (*ABLATION_VARIANTS, HARD_FIXER, RANDOM_FIXER)
CANDIDATES = {**VARIANTS, **dict.fromkeys(SHORT_FIXERS, VARIANTS["fixer"])}
TRAIN_WALL_SECONDS = 3 * 3600  # each fine-tune stops and saves at 3 h whatever its progress
hf = modal.Secret.from_name(HF_SECRET_NAME)
el = modal.Secret.from_name("elevenlabs-secret")


def _reload() -> None:
    volume.reload()


def _status(**kw) -> None:
    p = Path(ROOT) / "status.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    s = json.loads(p.read_text()) if p.exists() else {}
    s.update(kw, updated=time.strftime("%H:%M:%S UTC", time.gmtime()))
    p.write_text(json.dumps(s, indent=2))
    volume.commit()


def _write_shard(name: str, items: list[dict]) -> None:
    import numpy as np

    d = Path(ROOT) / "data"
    d.mkdir(parents=True, exist_ok=True)
    np.savez(d / f"{name}.npz", **{f"a{k}": it.pop("wav") for k, it in enumerate(items)})
    (d / f"{name}.json").write_text(json.dumps(items))


def _read_shard(name: str):
    import numpy as np

    d = Path(ROOT) / "data"
    meta = json.loads((d / f"{name}.json").read_text())
    with np.load(d / f"{name}.npz") as arr:
        return [(m, arr[f"a{k}"][: 16000 * 29]) for k, m in enumerate(meta)]


def _decode(audio_bytes: bytes):
    import io

    import librosa
    import numpy as np
    import soundfile as sf

    try:
        wav, sr = sf.read(io.BytesIO(audio_bytes), dtype="float32")
    except RuntimeError:  # mp3 from ElevenLabs
        wav, sr = librosa.load(io.BytesIO(audio_bytes), sr=None, mono=True)
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    if sr != 16000:
        wav = librosa.resample(wav, orig_sr=sr, target_sr=16000)
    return wav.astype(np.float32)


# ---------------------------------------------------------------- stage 1: data
@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[hf], timeout=3600, cpu=2)
def fetch(path: str) -> str:
    from huggingface_hub import hf_hub_download

    p = hf_hub_download(REPO, path, repo_type="dataset", local_dir=f"{ROOT}/raw")
    volume.commit()
    return p


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=3600, cpu=8, memory=65536)
def build_sets(exclude_ids: list[str], dev_speakers: list[str]) -> dict:
    import pandas as pd

    _reload()
    raw = Path(ROOT) / "raw"
    cols = ["audio", "audio_id", "speaker_id", "accent", "domain", "duration", "transcript"]
    test = pd.concat([pd.read_parquet(raw / c, columns=cols) for c in TEST_CHUNKS])
    eligible_test = test[(test.domain == "clinical") & (test.duration <= 29)]
    test = eligible_test[~eligible_test.audio_id.isin(exclude_ids)].drop_duplicates("audio_id")
    test = test.sample(n=N_TEST, random_state=1)
    reserved_speakers = set(test.speaker_id) | set(dev_speakers)
    reserved_ids = set(test.audio_id) | set(exclude_ids)
    train = pd.concat([pd.read_parquet(raw / c, columns=cols) for c in TRAIN_CHUNKS])
    n_before = len(train)
    train = train[(train.duration <= 29) & ~train.speaker_id.isin(reserved_speakers)
                  & ~train.audio_id.isin(reserved_ids)].drop_duplicates("audio_id")
    train = train.sample(n=min(N_TRAIN, len(train)), random_state=2)
    assert not set(train.speaker_id) & reserved_speakers, "speaker leak"
    assert not set(train.audio_id) & reserved_ids, "clip leak"

    def items(df, tag):
        return [{"id": r.audio_id, "speaker": r.speaker_id, "accent": r.accent, "domain": r.domain,
                 "ref": r.transcript.strip(), "src": tag, "wav": _decode(r.audio["bytes"])}
                for r in df.itertuples()]

    for k in range(0, len(test), SHARD // 4):  # small test shards = more parallel eval
        _write_shard(f"test_{k // (SHARD // 4)}", items(test.iloc[k:k + SHARD // 4], "test"))
    for k in range(0, len(train), SHARD):
        _write_shard(f"train_{k // SHARD}", items(train.iloc[k:k + SHARD], "afrispeech"))
    info = {"train_clips": len(train), "train_pool": n_before, "train_clinical": int((train.domain == "clinical").sum()),
            "test_clips": len(test), "test_accents": test.accent.nunique(), "train_accents": train.accent.nunique(),
            "test_speakers": test.speaker_id.nunique(), "dev_speakers": len(set(dev_speakers))}
    volume.commit()
    return info


# ---------------------------------------------------------------- stage 2: ElevenLabs field reports
PLACES = ["Meliandou", "Gueckedou", "Macenta", "Kissidougou", "Nzerekore", "Kailahun", "Kenema", "Kono", "Foya",
          "Voinjama", "Beni", "Butembo", "Mbandaka", "Kikwit", "Bikoro", "Ikom", "Obudu", "Ogoja", "Ilesha",
          "Owo", "Kabale", "Kasese", "Bundibugyo", "Mubende", "Kagadi", "Kakwa", "Lofa", "Bomi"]
NAMES = ["Fassou", "Mamadou", "Aminata", "Fatoumata", "Sia", "Kadiatou", "Ngozi", "Chukwuemeka", "Amina", "Musa",
         "Bintu", "Esther", "Ousmane", "Mariama", "Kwame", "Abena", "Tunde", "Yetunde", "Ifeoma", "Nkechi"]
DRUGS = ["artesunate", "artemether-lumefantrine", "amoxicillin", "cotrimoxazole", "oral rehydration salts",
         "zinc", "paracetamol", "ceftriaxone", "gentamicin", "metronidazole", "quinine", "ciprofloxacin",
         "doxycycline", "ampicillin", "ibuprofen", "albendazole"]
SYMPTOMS = ["high fever", "bloody diarrhoea", "vomiting", "bleeding gums", "red eyes", "hiccups", "jaundice",
            "convulsions", "a stiff neck", "a rash", "a cough", "difficulty breathing", "unexplained bruising",
            "severe headache", "muscle pain", "sore throat", "blood in the urine", "nosebleeds", "weakness"]
EVENTS = ["Her grandmother was buried last week and the family washed the body.",
          "They attended a funeral in {place} five days ago.",
          "Dead monkeys were found near their farm.", "The family eats bats from the forest.",
          "Two neighbours in the same compound are also sick.", "He came back from the market in {place}.",
          "The traditional healer treated three people with the same illness.",
          "A goat in the household died suddenly.", "Her husband died of a similar illness last month."]
TEMPLATES = [
    "{name}, {age} years old, from {place}, has {s1} and {s2} for {days} days.",
    "Child from {place}, {age} years, with {s1}. Malaria test negative. We gave {drug}.",
    "Patient {name} in {place} presents with {s1}, {s2} and {s3}. {event}",
    "We referred {name} to the health centre in {place2} for {s1}. Started {drug} before transfer.",
    "{age} year old woman from {place}, {s1} since {days} days, not improving on {drug}. {event}",
    "Third sick person in {name}'s compound in {place}. {s1} and {s2}. {event}",
    "Follow up visit in {place}: {name} still has {s1}. Continue {drug} and {drug2}.",
    "Alert from {place}: {n} people with {s1} and {s2} this week. {event}",
]


def make_reports(n: int, seed: int = 7) -> list[str]:
    import random

    rng = random.Random(seed)
    out = []
    for _ in range(n):
        s = rng.sample(SYMPTOMS, 3)
        p = rng.sample(PLACES, 2)
        d = rng.sample(DRUGS, 2)
        fields = {"name": rng.choice(NAMES), "age": rng.randint(1, 70), "place": p[0], "place2": p[1],
                  "s1": s[0], "s2": s[1], "s3": s[2], "drug": d[0], "drug2": d[1],
                  "days": rng.randint(2, 9), "n": rng.randint(3, 9)}
        fields["event"] = rng.choice(EVENTS).format(place=p[1])
        out.append(rng.choice(TEMPLATES).format(**fields))
    return out


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[el], timeout=3600, cpu=4)
def synth(n: int = N_SYNTH) -> dict:
    import os
    from concurrent.futures import ThreadPoolExecutor

    import requests

    key = os.environ["ELEVENLABS_API_KEY"]
    hdr = {"xi-api-key": key, "accept": "application/json"}
    voices = []
    for accent in ["nigerian", "african"]:
        r = requests.get("https://api.elevenlabs.io/v1/shared-voices", headers=hdr,
                         params={"page_size": 30, "accent": accent, "language": "en"}, timeout=30)
        voices += [v["voice_id"] for v in r.json().get("voices", [])]
    voices = list(dict.fromkeys(voices))[:24]
    texts = make_reports(n)

    def one(k: int):
        for attempt in range(3):
            r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voices[k % len(voices)]}",
                              params={"output_format": "mp3_22050_32"}, headers={"xi-api-key": key},
                              json={"text": texts[k], "model_id": "eleven_flash_v2_5"}, timeout=60)
            if r.status_code == 200:
                return {"id": f"synth{k}", "speaker": voices[k % len(voices)], "accent": "elevenlabs",
                        "domain": "field_report", "ref": texts[k], "src": "elevenlabs", "wav": _decode(r.content)}
            if r.status_code in (401, 402, 403):  # out of credits or bad key: stop cleanly
                return None
            time.sleep(2 * (attempt + 1))
        return None

    with ThreadPoolExecutor(5) as ex:
        got = [g for g in ex.map(one, range(n)) if g]
    for k in range(0, len(got), SHARD):
        _write_shard(f"synth_{k // SHARD}", got[k:k + SHARD])
    volume.commit()
    return {"synth_clips": len(got), "voices": len(voices), "chars": sum(len(g["ref"]) for g in got)}


# ---------------------------------------------------------------- stage 3: Whisper drafts
@app.function(image=image, volumes={VOLUME_MOUNT: volume}, gpu="L4", timeout=2700, single_use_containers=True)
def whisper_drafts(shard: str, model_id: str = WHISPER, tag: str = "draft", preview: int = 0) -> int:
    import torch
    from transformers import pipeline

    _reload()
    clips = _read_shard(shard)
    if preview:
        if tag == "draft":
            raise ValueError("Preview requires a separate output path")
        clips = clips[:preview]
    expected = {m["id"] for m, _ in clips}
    if _complete_predictions(Path(ROOT) / tag / f"{shard}.jsonl", expected):
        return len(expected)
    asr = pipeline("automatic-speech-recognition", model=model_id, dtype=torch.float16, device="cuda")
    outs = asr([{"raw": w, "sampling_rate": 16000} for _, w in clips], batch_size=4,
               generate_kwargs=WHISPER_DECODE)
    rows = [{"id": m["id"], "hyp": o["text"].strip()} for (m, _), o in zip(clips, outs, strict=True)]
    d = Path(ROOT) / tag
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{shard}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    volume.commit()
    return len(rows)


def _complete_predictions(path: Path, expected: set[str]) -> bool:
    if not path.is_file():
        return False
    try:
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        return len(rows) == len(expected) and {r["id"] for r in rows} == expected and all(
            isinstance(r["hyp"], str) for r in rows
        )
    except (ValueError, KeyError, TypeError):
        return False


def _drafts(shard: str, expected: set[str], directory: str = "draft") -> dict:
    p = Path(ROOT) / directory / f"{shard}.jsonl"
    if not _complete_predictions(p, expected):
        raise ValueError(f"missing, duplicate, or mismatched draft IDs for {shard}")
    return {r["id"]: r["hyp"] for r in map(json.loads, p.read_text().splitlines())}


# ---------------------------------------------------------------- stage 4: fine-tunes
def _load(adapter: str | None = None, audio_state: str | None = None, train: dict | None = None):
    import os

    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    tok = os.environ.get("HF_TOKEN")
    proc = AutoProcessor.from_pretrained(MEDGEMMA, token=tok)
    model = AutoModelForImageTextToText.from_pretrained(MEDGEMMA, token=tok, torch_dtype=torch.bfloat16,
                                                        device_map="cuda")
    if train is not None:
        from peft import LoraConfig, get_peft_model

        names = [n for n, m in model.named_modules() if type(m) is torch.nn.Linear and "language_model" in n
                 and n.split(".")[-1] in {"q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"}]
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        model.enable_input_require_grads()
        model = get_peft_model(model, LoraConfig(r=32, lora_alpha=64, lora_dropout=0.05, target_modules=names,
                                                 task_type="CAUSAL_LM"))
        if train["audio_tower"]:
            for n, p in model.named_parameters():
                if "audio" in n and "lora" not in n:
                    p.requires_grad = True
        return model, proc
    if adapter:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, adapter)
        if audio_state:
            state = torch.load(audio_state, map_location="cpu", weights_only=True)
            expected = {n for n, _ in model.named_parameters() if "audio" in n and "lora" not in n}
            if not expected or set(state) != expected:
                raise ValueError(f"Audio tower keys differ: {len(state)} saved, {len(expected)} expected")
            result = model.load_state_dict(state, strict=False)
            if result.unexpected_keys or expected.intersection(result.missing_keys):
                raise ValueError("Audio tower checkpoint was not loaded")
            print("audio tower loaded:", len(state), "tensors")
    model.eval()
    return model, proc


def _messages(wav, draft: str | None, target: str | None = None):
    text = FIXER_PROMPT.format(draft=draft) if draft is not None else NEUTRAL_PROMPT
    msgs = [{"role": "user", "content": [{"type": "audio", "audio": wav}, {"type": "text", "text": text}]}]
    if target is not None:
        msgs.append({"role": "assistant", "content": [{"type": "text", "text": target}]})
    return msgs


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[hf], gpu="A100-80GB", timeout=3 * 3600 + 900,
              memory=65536, single_use_containers=True)
def finetune(variant: str, shards: list[str], lr: float = 1e-4, accum: int = 8, limit: int = 0,
             run_name: str = "", selected_ids: list[str] | None = None, wall_seconds: int = TRAIN_WALL_SECONDS) -> dict:
    import random

    import torch

    cfg = CANDIDATES[variant]
    _reload()
    torch.manual_seed(3)
    ordering = {clip: idx for idx, clip in enumerate(selected_ids or ())}
    data = []
    for s in shards:
        clips = _read_shard(s)
        drafts = _drafts(s, {m["id"] for m, _ in clips}) if cfg["draft"] else {}
        for m, w in clips:
            if not ordering or m["id"] in ordering:
                data.append((m["id"], w, drafts[m["id"]] if cfg["draft"] else None, m["ref"]))
    if ordering:
        if len(data) != len(ordering) or len({clip for clip, *_ in data}) != len(ordering):
            raise ValueError("Ablation selected IDs were not all loaded exactly once")
        data.sort(key=lambda row: ordering[row[0]])
    random.Random(3).shuffle(data)
    if limit:
        data = data[:limit]
    model, proc = _load(train=cfg)
    lora = [p for n, p in model.named_parameters() if p.requires_grad and "lora" in n]
    tower = [p for n, p in model.named_parameters() if p.requires_grad and "lora" not in n]
    groups = [{"params": lora, "lr": lr}] + ([{"params": tower, "lr": lr / 10}] if tower else [])
    opt = torch.optim.AdamW(groups, weight_decay=0.01)
    total = len(data) // accum
    if total < 1:
        raise ValueError("Not enough examples for one optimizer step")
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 30) * max(0.1, 1 - s / max(1, total)))
    out = Path(ROOT) / "ckpt" / (run_name or variant)
    out.mkdir(parents=True, exist_ok=True)
    log, t0, step, run = [], time.time(), 0, 0.0
    saves = {min(25, total): "early", total // 3: "third", 2 * total // 3: "two_thirds"}
    if len(data) > 100:
        saves[1] = "first_step"
    print(variant, "training examples:", len(data), "optimizer steps:", total, flush=True)
    model.train()
    for i, (_, wav, draft, ref) in enumerate(data):
        msgs = _messages(wav, draft, ref)
        batch = proc.apply_chat_template(msgs, tokenize=True, return_dict=True, return_tensors="pt").to("cuda")
        plen = proc.apply_chat_template(msgs[:1], add_generation_prompt=True, tokenize=True, return_dict=True,
                                        return_tensors="pt")["input_ids"].shape[-1]
        labels = batch["input_ids"].clone()
        labels[:, :plen] = -100
        loss = model(**batch, labels=labels).loss
        value = float(loss.detach())
        if not math.isfinite(value):
            raise FloatingPointError(f"{variant} produced nonfinite loss at example {i + 1}")
        (loss / accum).backward()
        run += value
        if (i + 1) % accum == 0:
            torch.nn.utils.clip_grad_norm_([p for g in groups for p in g["params"]], 1.0, error_if_nonfinite=True)
            opt.step()
            sched.step()
            opt.zero_grad()
            step += 1
            if step % 25 == 0:
                log.append({"step": step, "loss": run / (25 * accum), "elapsed": round(time.time() - t0)})
                run = 0.0
                (out / "loss.json").write_text(json.dumps(log))
                print(variant, log[-1], f"of {total} steps")
                volume.commit()
            name = saves.get(step)
            over = time.time() - t0 > wall_seconds
            if name or over or step == total:
                tag = "final" if (over or step == total) else name
                d = out / tag
                model.save_pretrained(str(d))
                if tower:
                    torch.save({n: p.detach().cpu() for n, p in model.named_parameters()
                                if p.requires_grad and "lora" not in n}, d / "audio_tower.pt")
                (d / "meta.json").write_text(json.dumps({"step": step, "of": total, "examples": i + 1,
                                                         "elapsed": round(time.time() - t0), "loss": value, "variant": variant}))
                volume.commit()
                print(variant, "saved", tag, "at step", step)
                if tag == "final":
                    break
    return {"variant": variant, "steps": step, "of": total, "examples": step * accum, "minutes": round((time.time() - t0) / 60)}


# ---------------------------------------------------------------- stage 5: eval
@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[hf], gpu="A100-40GB", timeout=2400, single_use_containers=True)
def evaluate(label: str, shard: str, use_draft: bool, adapter: str | None = None,
             draft_directory: str = "draft") -> int:
    _reload()
    clips = _read_shard(shard)
    expected = {m["id"] for m, _ in clips}
    path = Path(ROOT) / "eval" / label / f"{shard}.jsonl"
    if _complete_predictions(path, expected):
        return len(expected)
    drafts = _drafts(shard, expected, draft_directory) if use_draft else {}
    audio_state = None
    if adapter:
        meta = json.loads((Path(adapter) / "meta.json").read_text())
        if CANDIDATES[meta["variant"]]["audio_tower"]:
            audio_state = f"{adapter}/audio_tower.pt"
    model, proc = _load(adapter=adapter, audio_state=audio_state)
    rows = [_predict(model, proc, m, w, drafts[m["id"]] if use_draft else None) for m, w in clips]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    volume.commit()
    return len(rows)


def _predict(model, proc, meta, wav, draft):
    import torch

    inputs = proc.apply_chat_template(_messages(wav, draft), add_generation_prompt=True, tokenize=True,
                                      return_dict=True, return_tensors="pt").to("cuda")
    n = inputs["input_ids"].shape[-1]
    with torch.inference_mode():
        g = model.generate(**inputs, max_new_tokens=200, do_sample=False, output_scores=True,
                           return_dict_in_generate=True)
        sequence = g.sequences[0][n:].tolist()
        scores = torch.stack(g.scores)[:, 0].float().log_softmax(-1)
        generated = g.sequences[0][n:]
        logprobs = scores.gather(1, generated[:, None]).squeeze(1).tolist()
    pieces = proc.convert_ids_to_tokens(sequence) if hasattr(proc, "convert_ids_to_tokens") else (
        proc.tokenizer.convert_ids_to_tokens(sequence)
    )
    return {"id": meta["id"], "hyp": proc.decode(sequence, skip_special_tokens=True).strip(),
            "tokens": list(zip(pieces, [round(x, 4) for x in logprobs], strict=True))}


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[hf], gpu="A100-40GB", timeout=900,
              single_use_containers=True)
def verify_model(variant: str = "stock_fixer", adapter: str = "") -> dict:
    """Use one synthetic example to verify model loading and the actual transcription path."""
    import gc
    import hashlib

    import torch
    from transformers import pipeline

    t0 = time.monotonic()
    _reload()
    meta, wav = _read_shard("synth_0")[0]
    draft = None
    if variant == "stock_fixer" or CANDIDATES[variant]["draft"]:
        whisper = pipeline("automatic-speech-recognition", model=WHISPER, dtype=torch.float16, device="cuda")
        draft = whisper({"raw": wav, "sampling_rate": 16000},
                        generate_kwargs=WHISPER_DECODE)["text"].strip()
        del whisper
        gc.collect()
        torch.cuda.empty_cache()
    audio_state = f"{adapter}/audio_tower.pt" if adapter and CANDIDATES[variant]["audio_tower"] else None
    model, proc = _load(adapter=adapter or None, audio_state=audio_state)
    loaded = time.monotonic()
    result = _predict(model, proc, meta, wav, draft)
    decoded_at = time.monotonic()
    fingerprints = {}
    if adapter:
        for path in sorted(Path(adapter).glob("*")):
            if path.suffix in {".json", ".safetensors", ".pt"}:
                with path.open("rb") as handle:
                    fingerprints[path.name] = hashlib.file_digest(handle, "sha256").hexdigest()
    if not result["hyp"]:
        raise ValueError("Model generated an empty transcript on the synthetic verification clip")
    return {"variant": variant, "adapter": adapter, "id": meta["id"], "reference": meta["ref"],
            "draft": draft, "transcript": result["hyp"], "load_and_draft_seconds": round(loaded - t0, 2),
            "medgemma_decode_seconds": round(decoded_at - loaded, 2), "checkpoint_sha256": fingerprints}


@app.local_entrypoint()
def verify(variant: str = "stock_fixer", adapter: str = "") -> None:
    print(json.dumps(verify_model.remote(variant, adapter), indent=2))


# ---------------------------------------------------------------- orchestrator
def _split_rows(shards: list[str]) -> list[dict]:
    return [row for shard in shards for row in json.loads((Path(ROOT) / "data" / f"{shard}.json").read_text())]


def _validate_sets(train: list[str], synth_shards: list[str], test: list[str], dev: list[dict]) -> dict:
    train_rows, synth_rows, test_rows = (_split_rows(group) for group in (train, synth_shards, test))
    train_ids, synth_ids, test_ids = ({row["id"] for row in rows} for rows in (train_rows, synth_rows, test_rows))
    dev_ids = {row["audio_id"] for row in dev}
    train_speakers = {row["speaker"] for row in train_rows}
    test_speakers = {row["speaker"] for row in test_rows}
    dev_speakers = {row["speaker_id"] for row in dev}
    assert train_rows and len(train_ids) == len(train_rows)
    assert len(test_ids) == len(test_rows) == N_TEST
    assert len(dev_ids) == len(dev) == 300
    assert len(synth_ids) == len(synth_rows) and not synth_ids & (train_ids | test_ids | dev_ids)
    assert not train_ids & (test_ids | dev_ids) and not test_ids & dev_ids
    assert not train_speakers & (test_speakers | dev_speakers)
    assert {r["src"] for r in train_rows} == {"afrispeech"}
    assert all(r["src"] == "test" and r["domain"] == "clinical" for r in test_rows)
    assert all(r["src"] == "elevenlabs" for r in synth_rows)
    return {"train": len(train_ids), "synthetic": len(synth_ids), "test": len(test_ids), "dev": len(dev_ids),
            "test_speakers": len(test_speakers), "dev_speakers": len(dev_speakers),
            "dev_test_speaker_overlap": len(dev_speakers & test_speakers)}


def _collect(calls: dict) -> dict:
    results = {}
    for label, call in calls.items():
        try:
            results[label] = call.get()
        except Exception as error:  # noqa: BLE001 - Modal propagates worker exceptions.
            results[label] = {"error": repr(error)[:600]}
        print(label, results[label], flush=True)
    return results


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=6 * 3600, cpu=1)
def orchestrate(dev: list[dict], dev_drafts: dict, skip_data: bool = False) -> dict:
    t0 = time.time()
    if not skip_data:
        list(fetch.map(TRAIN_CHUNKS + TEST_CHUNKS))
        build_sets.remote([row["audio_id"] for row in dev], [row["speaker_id"] for row in dev])
    _reload()
    shards = sorted(p.stem for p in (Path(ROOT) / "data").glob("*.json"))
    train = [s for s in shards if s.startswith("train_")]
    synthetic = [s for s in shards if s.startswith("synth_")]
    test = [s for s in shards if s.startswith("test_")]
    sets = _validate_sets(train, synthetic, test, dev)
    print("validated splits", sets, flush=True)
    training = train + synthetic
    dev_shards = setup_dev.remote(dev, dev_drafts)
    _status(stage="drafting", sets=sets)

    trains = {"ear": finetune.spawn("ear", training)}
    baselines = {f"stock:{s}": evaluate.spawn("medgemma2-stock", s, False) for s in test}
    test_drafts = {s: whisper_drafts.spawn(s) for s in test}
    baselines.update({f"community:{s}": whisper_drafts.spawn(s, COMMUNITY_WHISPER, "eval/whisper-medium-afrispeech")
                      for s in test})
    draft_results = _collect({s: whisper_drafts.spawn(s) for s in training})
    if all(isinstance(n, int) for n in draft_results.values()):
        trains.update({v: finetune.spawn(v, training) for v in ("fixer", "fixer_ear")})
    test_draft_results = _collect(test_drafts)
    baselines.update({f"combo:{s}": evaluate.spawn("medgemma2-stock-fixer", s, True)
                      for s, n in test_draft_results.items() if isinstance(n, int)})
    _status(stage="training", train_drafts=draft_results, test_drafts=test_draft_results)
    trained = _collect(trains)
    _reload()
    dev_calls = {}
    checkpoints = {}
    for variant in trained:
        for tag in ("final", "two_thirds", "third", "early", "first_step"):
            checkpoint = Path(ROOT) / "ckpt" / variant / tag
            if (checkpoint / "meta.json").exists():
                checkpoints[variant] = str(checkpoint)
                for shard in dev_shards:
                    dev_calls[f"{variant}:{shard}"] = evaluate.spawn(
                        f"dev-{variant}-{tag}", shard, VARIANTS[variant]["draft"], str(checkpoint)
                    )
                break
    _status(stage="development evaluation", train=trained, checkpoints=checkpoints)
    dev_results = _collect(dev_calls)
    baseline_results = _collect(baselines)
    _status(stage="ready for development selection", train=trained, development=dev_results,
            baselines=baseline_results, hours=round((time.time() - t0) / 3600, 2))
    return checkpoints


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=900)
def setup_dev(meta: list[dict], drafts: dict) -> list[str]:
    import numpy as np

    _reload()
    names = []
    draft_dir = Path(ROOT) / "draft"
    draft_dir.mkdir(parents=True, exist_ok=True)
    with np.load(f"{VOLUME_MOUNT}/twin/clips.npz") as audio:
        for start in range(0, len(meta), 100):
            name = f"dev_{start // 100}"
            batch = meta[start:start + 100]
            items = [{"id": m["audio_id"], "speaker": m["speaker_id"], "accent": m["accent"],
                      "domain": "clinical", "ref": m["transcript"], "src": "dev", "wav": audio[f"a{m['i']}"]}
                     for m in batch]
            _write_shard(name, items)
            (draft_dir / f"{name}.jsonl").write_text("".join(
                json.dumps({"id": m["audio_id"], "hyp": drafts[str(m["i"])]}) + "\n" for m in batch
            ))
            names.append(name)
    volume.commit()
    return names


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=3600)
def evaluate_final(variant: str, adapter: str) -> dict:
    _reload()
    shards = sorted(p.stem for p in (Path(ROOT) / "data").glob("test_*.json"))
    return _collect({s: evaluate.spawn("selected", s, CANDIDATES[variant]["draft"], adapter) for s in shards})


@app.local_entrypoint()
def final(variant: str, adapter: str) -> None:
    print(evaluate_final.remote(variant, adapter))


@app.local_entrypoint()
def main(skip_data: bool = False) -> None:
    twin = Path(__file__).resolve().parents[2] / "results" / "twin"
    dev = json.loads((twin / "meta.json").read_text())
    drafts = {str(row["i"]): row["hyp"]
              for row in map(json.loads, (twin / "whisper-large-v3.jsonl").read_text().splitlines())}
    print(orchestrate.remote(dev, drafts, skip_data))


@app.local_entrypoint()
def smoke() -> None:
    """Code-path check on the 300 exploration clips (dev data, never the test set): build a shard, train each
    variant for 16 examples, save, reload, generate. Writes only under sentinel/smoke*; deleted after."""
    res = Path(__file__).resolve().parents[2] / "results" / "twin"
    meta = json.loads((res / "meta.json").read_text())[:16]
    drafts = {r["i"]: r["hyp"] for r in map(json.loads, (res / "whisper-large-v3.jsonl").read_text().splitlines())}
    smoke_setup.remote(meta, {str(k): v for k, v in drafts.items()})
    outs = [finetune.spawn(v, ["smoke_0"], 1e-4, 4, 16, f"smoke_{v}") for v in VARIANTS]
    for o in outs:
        print(o.get())
    for v in VARIANTS:
        print(v, evaluate.remote(f"smoke_{v}", "smoke_0", VARIANTS[v]["draft"], f"{ROOT}/ckpt/smoke_{v}/final"))


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=900)
def smoke_setup(meta: list[dict], drafts: dict) -> None:
    import numpy as np

    _reload()
    arr = np.load(f"{VOLUME_MOUNT}/twin/clips.npz")
    items = [{"id": m["audio_id"], "speaker": m["speaker_id"], "accent": m["accent"], "domain": "clinical",
              "ref": m["transcript"], "src": "smoke", "wav": arr[f"a{m['i']}"]} for m in meta]
    d = Path(ROOT) / "draft"
    d.mkdir(parents=True, exist_ok=True)
    (d / "smoke_0.jsonl").write_text("".join(json.dumps({"id": m["audio_id"], "hyp": drafts[str(m["i"])]}) + "\n"
                                             for m in meta))
    _write_shard("smoke_0", items)
    volume.commit()


@app.local_entrypoint()
def recover_data() -> None:
    """Build only the disjoint data splits from existing raw parquet files."""
    dev_path = Path(__file__).resolve().parents[2] / "results" / "twin" / "meta.json"
    dev = json.loads(dev_path.read_text())
    print(build_sets.remote([m["audio_id"] for m in dev], [m["speaker_id"] for m in dev]))


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=5 * 3600, cpu=1)
def recover_fixers() -> dict:
    """Reuse complete Whisper drafts and train only the two missing fixer variants."""
    deadline = time.monotonic() + 45 * 60
    while True:
        _reload()
        status = json.loads((Path(ROOT) / "status.json").read_text())
        if "train_drafts" in status and "test_drafts" in status:
            break
        if time.monotonic() >= deadline:
            raise TimeoutError("Original draft calls have not settled. Kept existing workers intact.")
        time.sleep(20)
    training_failures = any(isinstance(n, dict) for n in status["train_drafts"].values())
    if not training_failures:
        raise ValueError("Original training drafts succeeded. Original fixer workers should remain in control.")
    names = sorted(p.stem for p in (Path(ROOT) / "data").glob("*.json"))
    training = [s for s in names if s.startswith(("train_", "synth_"))]
    test = [s for s in names if s.startswith("test_")]
    dev = [s for s in names if s.startswith("dev_")]
    if len(test) != 4 or len(dev) != 3 or not training:
        raise ValueError("Unexpected committed speech split layout")
    expected = {s: {row["id"] for row in _split_rows([s])} for s in training + test}
    missing = [s for s in training + test if not _complete_predictions(
        Path(ROOT) / "draft" / f"{s}.jsonl", expected[s]
    )]
    print("Retrying drafts for missing shards:", missing, flush=True)
    calls = {s: whisper_drafts.spawn(s) for s in missing}
    train_drafts = _collect({s: calls[s] for s in missing if s in training})
    if any(train_drafts[s] != len(expected[s]) for s in train_drafts):
        raise ValueError("Incomplete training drafts after bounded retry")
    trains = {v: finetune.spawn(v, training) for v in ("fixer", "fixer_ear")}
    test_drafts = _collect({s: calls[s] for s in missing if s in test})
    stock_fixers = {s: evaluate.spawn("medgemma2-stock-fixer", s, True)
                    for s, n in test_drafts.items() if n == len(expected[s])}
    trained = _collect(trains)
    _reload()
    evaluations = {}
    checkpoints = {}
    for variant in trains:
        for tag in ("final", "two_thirds", "third", "early", "first_step"):
            checkpoint = Path(ROOT) / "ckpt" / variant / tag
            if (checkpoint / "meta.json").is_file():
                checkpoints[variant] = str(checkpoint)
                evaluations.update({f"{variant}:{s}": evaluate.spawn(
                    f"dev-{variant}-{tag}", s, True, str(checkpoint)) for s in dev})
                break
    results = {"train": trained, "checkpoints": checkpoints,
               "development": _collect(evaluations), "stock_fixers": _collect(stock_fixers)}
    (Path(ROOT) / "fixer_recovery.json").write_text(json.dumps(results, indent=2))
    volume.commit()
    return results


@app.local_entrypoint()
def retry_fixers() -> None:
    print(json.dumps(recover_fixers.remote(), indent=2))


scoring_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("huggingface_hub", "jiwer>=3.0.4", "wordfreq")
    .env({"HF_HOME": f"{VOLUME_MOUNT}/hf_cache"})
    .add_local_dir(str(Path(__file__).resolve().parents[1] / "scripts"), remote_path="/root/scripts")
    .add_local_dir(str(Path(__file__).resolve().parent), remote_path="/root/modal_scripts")
    .add_local_file(
        str(Path(__file__).resolve().parents[1] / "src/frontier_bench/assets/lexicons.json"),
        remote_path="/root/src/frontier_bench/assets/lexicons.json",
    )
)


def _candidate_checkpoints(dev_shards: list[str], expected: set[str]) -> dict[str, tuple[str, dict]]:
    from score_sentinel import read_predictions

    candidates = {}
    eval_root = Path(ROOT) / "eval"
    for variant in CANDIDATES:
        for tag in ("final", "two_thirds", "third", "early", "first_step"):
            label = f"dev-{variant}-{tag}"
            path = eval_root / label
            if variant in SHORT_FIXERS and tag != "final":
                continue
            if not all((path / f"{s}.jsonl").is_file() for s in dev_shards):
                continue
            predictions = read_predictions(path, {}, "dev")
            if predictions.keys() == expected:
                candidates[variant] = (f"{ROOT}/ckpt/{variant}/{tag}", predictions)
                break
    return candidates


def _record_report(name: str, data: dict) -> None:
    path = Path(ROOT) / name
    path.write_text(json.dumps(data, indent=2) + "\n")
    volume.commit()


@app.function(image=scoring_image, volumes={VOLUME_MOUNT: volume}, timeout=6 * 3600, cpu=1)
def choose_and_score(stock_dev: dict, wait_minutes: int) -> dict:
    """Select using only development predictions and score the frozen model once."""
    import sys

    sys.path.insert(0, "/root/scripts")
    from score_sentinel import paired_interval, read_predictions, score, unique_rows

    if not 0 <= wait_minutes <= 290:
        raise ValueError("Development wait must leave time inside the six-hour job cap")
    deadline = time.monotonic() + wait_minutes * 60
    _reload()
    lock = Path(ROOT) / "selection.json"
    if lock.exists():
        raise ValueError("A selection already exists in the shared volume")
    dev_shards = ["dev_0", "dev_1", "dev_2"]
    refs = unique_rows(_split_rows(dev_shards))
    ids = sorted(refs)
    if len(ids) != 300 or stock_dev.keys() != refs.keys():
        raise ValueError("Expected exactly 300 aligned development clips")
    lexicon = Path("/root/src/frontier_bench/assets/lexicons.json")
    clinical = set(json.loads(lexicon.read_text())["medical_terms"])
    print("Validated 300 development references and stock predictions. Waiting for candidate development runs.",
          flush=True)
    while True:
        _reload()
        candidates = _candidate_checkpoints(dev_shards, set(ids))
        if candidates.keys() == CANDIDATES.keys() or time.monotonic() >= deadline:
            break
        time.sleep(30)
    candidates["stock_fixer"] = ("", {cid: {"id": cid, "hyp": hyp} for cid, hyp in stock_dev.items()})
    development = {label: score(refs, preds, ids, clinical)[0] for label, (_, preds) in candidates.items()}
    ranked = sorted(development, key=lambda label: (-development[label]["rare_recall"], development[label]["wer"]))
    errors = {}
    for choice in ranked:
        adapter = candidates[choice][0]
        try:
            verification = verify_model.remote(choice, adapter)
            break
        except Exception as error:  # noqa: BLE001 - Verification can fail inside model code.
            errors[choice] = repr(error)[:600]
    else:
        raise RuntimeError(f"No speech model passed fresh verification: {errors}")

    from huggingface_hub import try_to_load_from_cache

    def revision(model_id: str) -> str:
        path = try_to_load_from_cache(model_id, "config.json")
        if not isinstance(path, str):
            raise TypeError(f"Missing cached model revision for {model_id}")
        return Path(path).parent.name

    _reload()
    selection = {"choice": choice, "adapter": adapter, "verification": verification, "ranking": ranked,
                 "development": development, "failed_verification": errors,
                 "selected_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                 "medgemma": {"id": MEDGEMMA, "revision": revision(MEDGEMMA),
                              "max_new_tokens": 200, "do_sample": False,
                              "prompt": NEUTRAL_PROMPT if choice == "ear" else FIXER_PROMPT},
                 "whisper": {"id": WHISPER, "revision": revision(WHISPER), **WHISPER_DECODE}}
    _record_report("selection.json", selection)
    print("Frozen development selection:", choice, adapter, flush=True)
    if adapter:
        evaluate_final.remote(choice, adapter)

    # Wait briefly for independently running baselines, without examining predictions before the freeze.
    baseline_paths = {"whisper": Path(ROOT) / "draft",
                      "medgemma2-stock": Path(ROOT) / "eval" / "medgemma2-stock",
                      "stock_fixer": Path(ROOT) / "eval" / "medgemma2-stock-fixer",
                      "whisper-medium-afrispeech": Path(ROOT) / "eval" / "whisper-medium-afrispeech"}
    if adapter:
        baseline_paths[choice] = Path(ROOT) / "eval" / "selected"
    deadline = time.monotonic() + 10 * 60
    while True:
        _reload()
        outputs = {label: read_predictions(path, {}, "test") if path.is_dir() else {}
                   for label, path in baseline_paths.items()}
        if all(len(rows) == 1000 for rows in outputs.values()) or time.monotonic() >= deadline:
            break
        time.sleep(20)
    refs = unique_rows(_split_rows(["test_0", "test_1", "test_2", "test_3"]))
    mandatory = [choice, "whisper", "medgemma2-stock", "stock_fixer"]
    peer = "whisper-medium-afrispeech"
    if outputs[peer]:
        mandatory.append(peer)
    included = {label: outputs[label] for label in mandatory}
    common = sorted(set(refs).intersection(*included.values()))
    complete = len(refs) == 1000 and all(rows.keys() == refs.keys() for rows in included.values())
    report = {"choice": choice, "matched_clips": len(common), "expected_clips": 1000,
              "complete": complete, "coverage": {label: len(set(refs) & rows.keys()) for label, rows in outputs.items()},
              "medical_lexicon": lexicon.name, "models": {}}
    if common:
        scored = {label: score(refs, rows, common, clinical) for label, rows in included.items()}
        whisper_score, whisper_clips = scored["whisper"]
        for label, (metrics, clips) in scored.items():
            metrics["paired_rare_recall_gain"] = metrics["rare_recall"] - whisper_score["rare_recall"]
            metrics["paired_rare_recall_gain_95ci"] = paired_interval([
                (refs[cid]["speaker"], clips[cid][0], whisper_clips[cid][0], clips[cid][1]) for cid in common
            ])
            report["models"][label] = metrics
    _record_report("test_scores.json", report)
    return report


@app.local_entrypoint()
def finish(wait_minutes: int = 275) -> None:
    """Run the bounded selection and evaluation handoff even if the laptop sleeps."""
    print(json.dumps(choose_and_score.remote(_stock_development_predictions(), wait_minutes), indent=2))


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[hf], gpu="A100-80GB", timeout=2100,
              memory=65536, single_use_containers=True)
def train_ablation(variant: str, shards: list[str], selected_ids: list[str]) -> dict:
    return finetune.local(variant, shards, selected_ids=selected_ids, wall_seconds=1500)


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=2 * 3600, cpu=1)
def paired_ablation() -> dict:
    import random

    _reload()
    names = sorted(p.stem for p in (Path(ROOT) / "data").glob("*.json"))
    human_shards = [name for name in names if name.startswith("train_")]
    synthetic_shards = [name for name in names if name.startswith("synth_")]
    human, synthetic = (_split_rows(shards) for shards in (human_shards, synthetic_shards))
    expected = {name: {row["id"] for row in _split_rows([name])} for name in human_shards + synthetic_shards}
    deadline = time.monotonic() + 75 * 60
    while True:
        _reload()
        missing = [name for name, ids in expected.items()
                   if not _complete_predictions(Path(ROOT) / "draft" / f"{name}.jsonl", ids)]
        if not missing:
            break
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Training drafts are incomplete for {len(missing)} shards")
        time.sleep(30)

    randomizer = random.Random(3)
    shared = randomizer.sample(human, 800)
    shared_ids = [row["id"] for row in shared]
    shared_set = set(shared_ids)
    replacement_human = randomizer.sample(
        [row for row in human if row["domain"] == "clinical" and row["id"] not in shared_set], 200
    )
    replacement_synthetic = randomizer.sample(synthetic, 200)
    human_only, mixed = ABLATION_VARIANTS
    selected = {human_only: [row["id"] for row in replacement_human],
                mixed: [row["id"] for row in replacement_synthetic]}
    _record_report("ablation_design.json", {"shared_human_ids": shared_ids, "replacements": selected,
                                           "seed": 3, "steps_per_arm": 125, "examples_per_arm": 1000})
    trained = _collect({
        human_only: train_ablation.spawn(human_only, human_shards, shared_ids + selected[human_only]),
        mixed: train_ablation.spawn(mixed, human_shards + synthetic_shards, shared_ids + selected[mixed]),
    })
    dev_calls = {}
    for variant, result in trained.items():
        if result.get("examples") != 1000:
            continue
        adapter = f"{ROOT}/ckpt/{variant}/final"
        for shard in ("dev_0", "dev_1", "dev_2"):
            dev_calls[f"{variant}:{shard}"] = evaluate.spawn(f"dev-{variant}-final", shard, True, adapter)
    report = {"training": trained, "development": _collect(dev_calls)}
    _record_report("ablation_status.json", report)
    return report


@app.local_entrypoint()
def ablation() -> None:
    print(json.dumps(paired_ablation.remote(), indent=2))


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[hf], gpu="A100-80GB", timeout=5400,
              memory=65536, single_use_containers=True)
def train_targeted_fixer(variant: str, shards: list[str], selected_ids: list[str]) -> dict:
    return finetune.local(variant, shards, selected_ids=selected_ids, wall_seconds=4800)


def _run_targeted_fixer(variant: str, shards: list[str], selected: list[str]) -> dict:
    trained = train_targeted_fixer.remote(variant, shards, selected)
    if trained["examples"] != 2400:
        raise ValueError(f"Expected 2400 examples, consumed {trained['examples']}")
    adapter = f"{ROOT}/ckpt/{variant}/final"
    dev_scores = _collect({shard: evaluate.spawn(f"dev-{variant}-final", shard, True, adapter)
                           for shard in ("dev_0", "dev_1", "dev_2")})
    return {"training": trained, "development": dev_scores, "adapter": adapter}


@app.function(image=scoring_image, volumes={VOLUME_MOUNT: volume}, timeout=3 * 3600, cpu=1)
def hard_fixer(stock_dev: dict) -> dict:
    """Train on real speech whose draft drops clinical terms, names, places, or negations."""
    import random
    import sys
    from collections import Counter

    sys.path.insert(0, "/root/scripts")
    from score_sentinel import NEGATIONS
    from score_twin import norm

    _reload()
    dev_shards = ["dev_0", "dev_1", "dev_2"]
    dev = _split_rows(dev_shards)
    if {row["id"] for row in dev} != stock_dev.keys():
        raise ValueError("Hard-case sampling requires the reserved development predictions")
    lexicon = json.loads(Path("/root/src/frontier_bench/assets/lexicons.json").read_text())
    focus_words = set().union(*lexicon.values(), NEGATIONS)
    failures = Counter()
    for row in dev:
        missed = Counter(norm(row["ref"])) - Counter(norm(stock_dev[row["id"]]))
        failures.update({word: count for word, count in missed.items() if word in focus_words})
    hard_terms = {word for word, _ in failures.most_common(30)} | NEGATIONS
    shards = sorted(p.stem for p in (Path(ROOT) / "data").glob("train_*.json"))
    hard, regular = [], []
    for shard in shards:
        metadata = _split_rows([shard])
        drafts = _drafts(shard, {row["id"] for row in metadata})
        for row in metadata:
            missed = Counter(norm(row["ref"])) - Counter(norm(drafts[row["id"]]))
            (hard if hard_terms.intersection(missed) else regular).append(row["id"])
    if len(hard) < 400 or len(hard) + len(regular) < 2400:
        raise ValueError(f"Insufficient hard or overall training examples: {len(hard)}, {len(hard) + len(regular)}")
    chosen_hard = min(len(hard), 1200)
    rng = random.Random(3)
    selected = rng.sample(hard, chosen_hard) + rng.sample(regular, 2400 - chosen_hard)
    _record_report("hard_fixer_design.json", {"seed": 3, "hard_clips": chosen_hard, "hard_pool": len(hard),
                                             "ordinary_clips": 2400 - chosen_hard,
                                             "clinical_or_name_terms": sorted(hard_terms), "ids": selected})
    report = _run_targeted_fixer(HARD_FIXER, shards, selected)
    _record_report("hard_fixer_status.json", report)
    return report


def _stock_development_predictions() -> dict:
    twin = Path(__file__).resolve().parents[2] / "results" / "twin"
    indices = {row["i"]: row["audio_id"] for row in json.loads((twin / "meta.json").read_text())}
    return {indices[row["i"]]: row["hyp"]
            for row in map(json.loads, (twin / "combo-whisper+medgemma.jsonl").read_text().splitlines())}


@app.local_entrypoint()
def hard() -> None:
    print(json.dumps(hard_fixer.remote(_stock_development_predictions()), indent=2))


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=2 * 3600 + 900, cpu=1)
def matched_control() -> dict:
    """Match the hard-draft arm on sample count, source, domain mix, seed, and optimizer steps."""
    import random
    from collections import Counter

    _reload()
    design = json.loads((Path(ROOT) / "hard_fixer_design.json").read_text())
    targeted_ids = set(design["ids"])
    shards = sorted(p.stem for p in (Path(ROOT) / "data").glob("train_*.json"))
    rows = _split_rows(shards)
    targets = Counter(row["domain"] for row in rows if row["id"] in targeted_ids)
    if len(targeted_ids) != 2400 or sum(targets.values()) != 2400:
        raise ValueError("Hard-draft design must name 2,400 unique human training IDs")
    rng = random.Random(3)
    selected = []
    for domain, count in sorted(targets.items()):
        selected.extend(rng.sample([row["id"] for row in rows if row["domain"] == domain], count))
    _record_report("random_fixer_design.json", {"seed": 3, "domain_counts": targets, "ids": selected})
    report = _run_targeted_fixer(RANDOM_FIXER, shards, selected)
    _record_report("random_fixer_status.json", report)
    return report


@app.local_entrypoint()
def control() -> None:
    print(json.dumps(matched_control.remote(), indent=2))


@app.function(image=scoring_image, volumes={VOLUME_MOUNT: volume}, timeout=3600, cpu=1)
def compare_tuned_frontend() -> dict:
    """Test a fixed draft-model swap after the original benchmark was opened."""
    import sys

    sys.path.insert(0, "/root/scripts")
    from score_sentinel import paired_interval, read_predictions, score, unique_rows

    _reload()
    root = Path(ROOT)
    frozen = json.loads((root / "selection.json").read_text())
    if frozen["choice"] != "fixer":
        raise ValueError("This comparison expects the frozen Whisper-draft fixer")
    shards = [f"test_{i}" for i in range(4)]
    label = "community-whisper-frozen-fixer"
    community = "eval/whisper-medium-afrispeech"
    calls = [evaluate.spawn(label, shard, True, frozen["adapter"], community) for shard in shards]
    counts = [call.get() for call in calls]
    _reload()
    refs = unique_rows(_split_rows(shards))
    ids = sorted(refs)
    if sum(counts) != 1000 or len(ids) != 1000:
        raise ValueError("Expected all 1,000 held-out clips")
    lexicon = Path("/root/src/frontier_bench/assets/lexicons.json")
    clinical = set(json.loads(lexicon.read_text())["medical_terms"])
    scored = {}
    for name, path in [("tuned_pair", root / "eval" / label),
                       ("tuned_whisper", root / community), ("original_pair", root / "eval/selected")]:
        rows = read_predictions(path, {}, "test")
        if rows.keys() != refs.keys():
            raise ValueError(f"Unexpected clip IDs for {name}")
        scored[name] = score(refs, rows, ids, clinical)
    paired = {}
    metrics, clips = scored["tuned_pair"]
    for name in ("original_pair", "tuned_whisper"):
        baseline, other = scored[name]
        paired[name] = {"rare_recall_gain": metrics["rare_recall"] - baseline["rare_recall"],
                        "speaker_paired_95ci": paired_interval([
                            (refs[i]["speaker"], clips[i][0], other[i][0], clips[i][1]) for i in ids
                        ])}
    report = {"design": "Post-hoc draft swap with frozen adapter and original decoding",
              "checkpoint": frozen["adapter"], "draft_model": COMMUNITY_WHISPER, "clips": len(ids),
              "models": {k: v[0] for k, v in scored.items()}, "paired": paired}
    _record_report("tuned_frontend_comparison.json", report)
    return report


@app.local_entrypoint()
def compare_frontends() -> None:
    print(json.dumps(compare_tuned_frontend.remote()))
