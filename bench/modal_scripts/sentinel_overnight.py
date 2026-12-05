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
  5. eval: stock + every checkpoint on the held-out clinical test clips; community AfriSpeech Whisper as reference

  cd bench && uv run --python 3.12 --extra modal modal run --detach modal_scripts/sentinel_overnight.py
Status: modal volume get frontier-sentinel-vol sentinel/status.json -
"""

from __future__ import annotations

import json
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
TRAIN_WALL_SECONDS = 3 * 3600  # each fine-tune stops and saves at 3 h whatever its progress
hf = modal.Secret.from_name(HF_SECRET_NAME)
el = modal.Secret.from_name("elevenlabs-secret")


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
    arr = np.load(d / f"{name}.npz")
    return [(m, arr[f"a{k}"][: 16000 * 29]) for k, m in enumerate(meta)]


def _decode(audio_bytes: bytes):
    import io

    import librosa
    import numpy as np
    import soundfile as sf

    try:
        wav, sr = sf.read(io.BytesIO(audio_bytes), dtype="float32")
    except Exception:  # mp3 from ElevenLabs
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
def build_sets(exclude_ids: list[str]) -> dict:
    import pandas as pd

    volume.reload()
    raw = Path(ROOT) / "raw"
    cols = ["audio", "audio_id", "speaker_id", "accent", "domain", "duration", "transcript"]
    test = pd.concat([pd.read_parquet(raw / c, columns=cols) for c in TEST_CHUNKS])
    test = test[(test.domain == "clinical") & (test.duration <= 29) & ~test.audio_id.isin(set(exclude_ids))]
    test = test.sample(n=min(N_TEST, len(test)), random_state=1)
    test_speakers = set(test.speaker_id)
    train = pd.concat([pd.read_parquet(raw / c, columns=cols) for c in TRAIN_CHUNKS])
    n_before = len(train)
    train = train[(train.duration <= 29) & ~train.speaker_id.isin(test_speakers)]
    train = train.sample(n=min(N_TRAIN, len(train)), random_state=2)
    assert not set(train.speaker_id) & test_speakers, "speaker leak"
    assert not set(train.audio_id) & set(test.audio_id), "clip leak"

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
            "test_speakers": len(test_speakers)}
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
        fields = dict(name=rng.choice(NAMES), age=rng.randint(1, 70), place=p[0], place2=p[1], s1=s[0], s2=s[1],
                      s3=s[2], drug=d[0], drug2=d[1], days=rng.randint(2, 9), n=rng.randint(3, 9))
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
@app.function(image=image, volumes={VOLUME_MOUNT: volume}, gpu="L4", timeout=3600)
def whisper_drafts(shard: str, model_id: str = "openai/whisper-large-v3", tag: str = "draft") -> int:
    import torch
    from transformers import pipeline

    volume.reload()
    clips = _read_shard(shard)
    asr = pipeline("automatic-speech-recognition", model=model_id, torch_dtype=torch.float16, device="cuda")
    outs = asr([{"raw": w, "sampling_rate": 16000} for _, w in clips], batch_size=16,
               generate_kwargs={"language": "en", "task": "transcribe"})
    rows = [{"id": m["id"], "hyp": o["text"].strip()} for (m, _), o in zip(clips, outs)]
    d = Path(ROOT) / tag
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{shard}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    volume.commit()
    return len(rows)


def _drafts(shard: str, tag: str = "draft") -> dict:
    p = Path(ROOT) / tag / f"{shard}.jsonl"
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
        if audio_state and Path(audio_state).exists():
            missing = model.load_state_dict(torch.load(audio_state), strict=False)
            print("audio tower loaded; unexpected keys:", len(missing.unexpected_keys))
    model.eval()
    return model, proc


def _messages(wav, draft: str | None, target: str | None = None):
    text = FIXER_PROMPT.format(draft=draft) if draft is not None else NEUTRAL_PROMPT
    msgs = [{"role": "user", "content": [{"type": "audio", "audio": wav}, {"type": "text", "text": text}]}]
    if target is not None:
        msgs.append({"role": "assistant", "content": [{"type": "text", "text": target}]})
    return msgs


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[hf], gpu="A100-80GB", timeout=5 * 3600,
              memory=65536)
def finetune(variant: str, shards: list[str], lr: float = 1e-4, accum: int = 8, limit: int = 0,
             run_name: str = "") -> dict:
    import random

    import torch

    cfg = VARIANTS[variant]
    volume.reload()
    data = []
    for s in shards:
        drafts = _drafts(s) if cfg["draft"] else {}
        for m, w in _read_shard(s):
            data.append((w, drafts.get(m["id"]) if cfg["draft"] else None, m["ref"]))
    random.Random(3).shuffle(data)
    if limit:
        data = data[:limit]
    model, proc = _load(train=cfg)
    lora = [p for n, p in model.named_parameters() if p.requires_grad and "lora" in n]
    tower = [p for n, p in model.named_parameters() if p.requires_grad and "lora" not in n]
    groups = [{"params": lora, "lr": lr}] + ([{"params": tower, "lr": lr / 10}] if tower else [])
    opt = torch.optim.AdamW(groups, weight_decay=0.01)
    total = len(data) // accum
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 30) * max(0.1, 1 - s / max(1, total)))
    out = Path(ROOT) / "ckpt" / (run_name or variant)
    out.mkdir(parents=True, exist_ok=True)
    log, t0, step, run = [], time.time(), 0, 0.0
    saves = {total // 3: "third", 2 * total // 3: "two_thirds"}
    model.train()
    for i, (wav, draft, ref) in enumerate(data):
        msgs = _messages(wav, draft, ref)
        batch = proc.apply_chat_template(msgs, tokenize=True, return_dict=True, return_tensors="pt").to("cuda")
        plen = proc.apply_chat_template(msgs[:1], add_generation_prompt=True, tokenize=True, return_dict=True,
                                        return_tensors="pt")["input_ids"].shape[-1]
        labels = batch["input_ids"].clone()
        labels[:, :plen] = -100
        loss = model(**batch, labels=labels).loss
        (loss / accum).backward()
        run += float(loss)
        if (i + 1) % accum == 0:
            torch.nn.utils.clip_grad_norm_([p for g in groups for p in g["params"]], 1.0)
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
            over = time.time() - t0 > TRAIN_WALL_SECONDS
            if name or over or i + accum >= len(data):
                tag = "final" if (over or i + accum >= len(data)) else name
                d = out / tag
                model.save_pretrained(str(d))
                if tower:
                    torch.save({n: p.detach().cpu() for n, p in model.named_parameters()
                                if p.requires_grad and "lora" not in n}, d / "audio_tower.pt")
                (d / "meta.json").write_text(json.dumps({"step": step, "of": total, "examples": i + 1,
                                                         "elapsed": round(time.time() - t0)}))
                volume.commit()
                print(variant, "saved", tag, "at step", step)
                if tag == "final":
                    break
    return {"variant": variant, "steps": step, "of": total, "examples": len(data), "minutes": round((time.time() - t0) / 60)}


# ---------------------------------------------------------------- stage 5: eval
@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[hf], gpu="A100-40GB", timeout=3 * 3600)
def evaluate(label: str, shard: str, use_draft: bool, adapter: str | None = None) -> int:
    import torch

    volume.reload()
    clips = _read_shard(shard)
    drafts = _drafts(shard) if use_draft else {}
    audio_state = f"{adapter}/audio_tower.pt" if adapter else None
    model, proc = _load(adapter=adapter, audio_state=audio_state)
    rows = []
    for m, w in clips:
        inputs = proc.apply_chat_template(_messages(w, drafts.get(m["id"]) if use_draft else None),
                                          add_generation_prompt=True, tokenize=True, return_dict=True,
                                          return_tensors="pt").to("cuda")
        n = inputs["input_ids"].shape[-1]
        with torch.inference_mode():
            g = model.generate(**inputs, max_new_tokens=200, do_sample=False, output_scores=True,
                               return_dict_in_generate=True)
        ids = g.sequences[0][n:]
        lps = [float(torch.log_softmax(s[0].float(), -1)[t]) for s, t in zip(g.scores, ids)]
        toks = [proc.decode([t]) for t in ids]
        rows.append({"id": m["id"], "hyp": proc.decode(ids, skip_special_tokens=True).strip(),
                     "tokens": list(zip(toks, [round(x, 4) for x in lps]))})
    d = Path(ROOT) / "eval" / label
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{shard}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    volume.commit()
    return len(rows)


# ---------------------------------------------------------------- orchestrator
@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=12 * 3600, cpu=1)
def orchestrate(exclude_ids: list[str], skip_data: bool = False) -> dict:
    t0 = time.time()
    _status(stage="start", started=time.strftime("%H:%M UTC", time.gmtime()))
    synth_call = None if skip_data else synth.spawn()
    if not skip_data:
        list(fetch.map(TRAIN_CHUNKS + TEST_CHUNKS))
        _status(stage="downloaded", minutes=round((time.time() - t0) / 60))
        info = build_sets.remote(exclude_ids)
        _status(stage="sets built", sets=info)
    volume.reload()
    data_dir = Path(ROOT) / "data"
    try:
        sinfo = synth_call.get() if synth_call else {}
    except Exception as e:  # synthetic data is a bonus; never block the night on it
        sinfo = {"error": repr(e)}
    volume.reload()
    shards = sorted(p.stem for p in data_dir.glob("*.json"))
    train_shards = [s for s in shards if s.startswith(("train_", "synth_"))]
    test_shards = [s for s in shards if s.startswith("test_")]
    _status(stage="drafting", synth=sinfo, train_shards=train_shards, test_shards=test_shards)
    drafts = list(whisper_drafts.map(train_shards + test_shards, return_exceptions=True))
    ref_whisper = [whisper_drafts.spawn(s, "Professor/whisper-medium-afrispeech", "eval/whisper-medium-afrispeech")
                   for s in test_shards]
    _status(stage="training", drafts=[str(d) for d in drafts])
    stock = [evaluate.spawn("medgemma2-stock", s, False) for s in test_shards] + \
            [evaluate.spawn("medgemma2-stock-fixer", s, True) for s in test_shards]
    trains = {v: finetune.spawn(v, train_shards) for v in VARIANTS}
    results = {}
    for v, c in trains.items():
        try:
            results[v] = c.get()
        except Exception as e:
            results[v] = {"error": repr(e)}
        _status(stage=f"trained {v}", train=results)
    evals = []
    for v in VARIANTS:
        for tag in ["third", "two_thirds", "final"]:
            ck = Path(ROOT) / "ckpt" / v / tag
            if ck.exists():
                shards_for = test_shards if tag == "final" else test_shards[:1]
                evals += [evaluate.spawn(f"{v}-{tag}", s, VARIANTS[v]["draft"], str(ck)) for s in shards_for]
    for c in stock + evals + ref_whisper:
        try:
            c.get()
        except Exception as e:
            print("eval failed:", repr(e))
    _status(stage="done", hours=round((time.time() - t0) / 3600, 2), train=results)
    return results


@app.local_entrypoint()
def main(skip_data: bool = False) -> None:
    twin = Path(__file__).resolve().parents[2] / "results" / "twin" / "meta.json"
    exclude = [m["audio_id"] for m in json.loads(twin.read_text())]
    print(orchestrate.remote(exclude, skip_data))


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

    volume.reload()
    arr = np.load(f"{VOLUME_MOUNT}/twin/clips.npz")
    items = [{"id": m["audio_id"], "speaker": m["speaker_id"], "accent": m["accent"], "domain": "clinical",
              "ref": m["transcript"], "src": "smoke", "wav": arr[f"a{m['i']}"]} for m in meta]
    d = Path(ROOT) / "draft"
    d.mkdir(parents=True, exist_ok=True)
    (d / "smoke_0.jsonl").write_text("".join(json.dumps({"id": m["audio_id"], "hyp": drafts[str(m["i"])]}) + "\n"
                                             for m in meta))
    _write_shard("smoke_0", items)
    volume.commit()
