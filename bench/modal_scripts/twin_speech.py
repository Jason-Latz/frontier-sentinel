"""Twin test: does MedGemma 2's medical training make it hear medical words better through African accents?

Same clips, same prompt, three models:
  - google/medgemma-2-E4B-it  (medical)
  - google/gemma-4-E4B-it     (its general-purpose sibling: same size, same audio path, no medical training)
  - openai/whisper-large-v3   (the standard speech recognizer)
Data: clinical-domain clips from the AfriSpeech-200 test split (public copy evie-8/afrispeech-200).

  cd bench && ../.venv/bin/modal run modal_scripts/twin_speech.py --n 300
Raw transcripts land in ../results/twin/<model>.jsonl; score with scripts/score_twin.py.
"""

from __future__ import annotations

import json
from pathlib import Path

from modal_scripts.common import HF_SECRET_NAME, VOLUME_MOUNT, app, image, volume

import modal

TWIN_DIR = f"{VOLUME_MOUNT}/twin"
CHUNKS = ["data/test-00000-of-00012.parquet", "data/test-00005-of-00012.parquet",
          "data/test-00010-of-00012.parquet"]
NEUTRAL_PROMPT = "Transcribe this audio verbatim in English. Output only the spoken words."
hf_secret = modal.Secret.from_name(HF_SECRET_NAME)


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[hf_secret], timeout=1800, cpu=4)
def prep(n: int, seed: int = 0) -> list[dict]:
    import io

    import librosa
    import numpy as np
    import pandas as pd
    import soundfile as sf
    from huggingface_hub import hf_hub_download

    frames = []
    for c in CHUNKS:
        p = hf_hub_download("evie-8/afrispeech-200", c, repo_type="dataset")
        frames.append(pd.read_parquet(p))
    df = pd.concat(frames)
    df = df[(df["domain"] == "clinical") & (df["duration"] <= 29.0)]
    df = df.sample(n=min(n, len(df)), random_state=seed)
    out = Path(TWIN_DIR)
    out.mkdir(parents=True, exist_ok=True)
    meta, arrays = [], {}
    for i, row in enumerate(df.itertuples()):
        wav, sr = sf.read(io.BytesIO(row.audio["bytes"]), dtype="float32")
        if wav.ndim > 1:
            wav = wav.mean(axis=1)
        if sr != 16000:
            wav = librosa.resample(wav, orig_sr=sr, target_sr=16000)
        arrays[f"a{i}"] = wav.astype(np.float32)
        meta.append({"i": i, "audio_id": row.audio_id, "speaker_id": row.speaker_id, "accent": row.accent,
                     "country": row.country, "duration": float(row.duration), "transcript": row.transcript.strip()})
    np.savez(out / "clips.npz", **arrays)
    (out / "meta.json").write_text(json.dumps(meta))
    volume.commit()
    print(f"selected {len(meta)} clinical clips, {len({m['accent'] for m in meta})} accents")
    return meta


def _load_clips(shard: int, n_shards: int):
    import numpy as np

    volume.reload()
    meta = json.loads(Path(f"{TWIN_DIR}/meta.json").read_text())
    arrays = np.load(f"{TWIN_DIR}/clips.npz")
    mine = [m for m in meta if m["i"] % n_shards == shard]
    return [(m, arrays[f"a{m['i']}"][: 16000 * 29]) for m in mine]  # stay under 30 s for every model


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[hf_secret], gpu="A100-40GB", timeout=2400)
def run_gemma(model_id: str, shard: int, n_shards: int) -> list[dict]:
    import time

    import torch

    from modal_scripts.common import load_medgemma2

    clips = _load_clips(shard, n_shards)  # reload the volume before model loading opens files on it
    model, processor = load_medgemma2(model_id)
    out = []
    t0 = time.time()
    for m, wav in clips:
        messages = [{"role": "user", "content": [{"type": "audio", "audio": wav},
                                                 {"type": "text", "text": NEUTRAL_PROMPT}]}]
        inputs = processor.apply_chat_template(messages, add_generation_prompt=True, tokenize=True,
                                               return_dict=True, return_tensors="pt").to(model.device)
        n_in = inputs["input_ids"].shape[-1]
        with torch.inference_mode():
            ids = model.generate(**inputs, max_new_tokens=200, do_sample=False)
        hyp = processor.decode(ids[0][n_in:], skip_special_tokens=True).strip()
        out.append({"i": m["i"], "hyp": hyp})
    print(f"{model_id} shard {shard}: {len(out)} clips in {time.time() - t0:.0f}s")
    return out


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, gpu="L4", timeout=2400)
def run_whisper(shard: int, n_shards: int) -> list[dict]:
    import torch
    from transformers import pipeline

    clips = _load_clips(shard, n_shards)
    asr = pipeline("automatic-speech-recognition", model="openai/whisper-large-v3",
                   torch_dtype=torch.float16, device="cuda")
    out = []
    for m, wav in clips:
        r = asr({"raw": wav, "sampling_rate": 16000},
                generate_kwargs={"language": "en", "task": "transcribe", "num_beams": 5})
        out.append({"i": m["i"], "hyp": r["text"].strip()})
    return out


@app.local_entrypoint()
def main(n: int = 300, shards: int = 2, skip_prep: bool = False) -> None:
    res_dir = Path(__file__).resolve().parents[2] / "results" / "twin"
    res_dir.mkdir(parents=True, exist_ok=True)
    if not skip_prep:
        (res_dir / "meta.json").write_text(json.dumps(prep.remote(n)))
    jobs = {
        "medgemma-2-e4b": [run_gemma.spawn("google/medgemma-2-E4B-it", s, shards) for s in range(shards)],
        "gemma-4-e4b": [run_gemma.spawn("google/gemma-4-E4B-it", s, shards) for s in range(shards)],
        "whisper-large-v3": [run_whisper.spawn(s, shards) for s in range(shards)],
    }
    for name, calls in jobs.items():
        rows = []
        for c in calls:
            try:
                rows += c.get()
            except Exception as e:  # keep the other models' results
                print(f"{name} shard failed: {e!r}")
        rows.sort(key=lambda r: r["i"])
        (res_dir / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        print(f"wrote {name}: {len(rows)} transcripts")


COMBO_PROMPT = (
    "A speech recognizer produced this draft transcript of the audio:\n\"{draft}\"\n"
    "Listen to the audio and output the corrected verbatim transcript in English. "
    "Fix misheard words, especially medical terms, drug names and names. Output only the transcript."
)


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[hf_secret], gpu="A100-40GB", timeout=2400)
def run_combo(model_id: str, shard: int, n_shards: int, drafts: dict) -> list[dict]:
    import torch

    from modal_scripts.common import load_medgemma2

    clips = _load_clips(shard, n_shards)
    model, processor = load_medgemma2(model_id)
    out = []
    for m, wav in clips:
        prompt = COMBO_PROMPT.format(draft=drafts[str(m["i"])])
        messages = [{"role": "user", "content": [{"type": "audio", "audio": wav}, {"type": "text", "text": prompt}]}]
        inputs = processor.apply_chat_template(messages, add_generation_prompt=True, tokenize=True,
                                               return_dict=True, return_tensors="pt").to(model.device)
        n_in = inputs["input_ids"].shape[-1]
        with torch.inference_mode():
            ids = model.generate(**inputs, max_new_tokens=200, do_sample=False)
        out.append({"i": m["i"], "hyp": processor.decode(ids[0][n_in:], skip_special_tokens=True).strip()})
    return out


@app.local_entrypoint()
def combo(shards: int = 3) -> None:
    res_dir = Path(__file__).resolve().parents[2] / "results" / "twin"
    drafts = {str(r["i"]): r["hyp"] for r in map(json.loads, (res_dir / "whisper-large-v3.jsonl").read_text().splitlines())}
    calls = [run_combo.spawn("google/medgemma-2-E4B-it", s, shards, drafts) for s in range(shards)]
    rows = sorted((r for c in calls for r in c.get()), key=lambda r: r["i"])
    (res_dir / "combo-whisper+medgemma.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote combo: {len(rows)} transcripts")
