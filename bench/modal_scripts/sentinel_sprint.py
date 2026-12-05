"""Sentinel sprint, Sat Dec 5 2026 morning. Plan and approval: docs/next-runs.md.

Puts the strongest public African clinical recognizer (robello large-v3 DoRA) under our MedGemma 2 fixer, and
retrains the fixer from last night's winner on that recognizer's drafts:
  R1  frozen fixer on robello drafts (no training)
  T1  warm-start fixer, robello drafts, 3,000 human clinical clips
  T2  T1 plus ~1,000 new ElevenLabs clips of broad African outbreak vocabulary (supplement, not replacement)
  T3  two-draft fixer: hears the audio and reads both robello and tuned-medium drafts
  CK  checkpoint curve of last night's fixer on dev (is more training worth it)
Everything runs from one detached coordinator; results land in sentinel/sprint/ on the volume.

  cd bench && ../.venv/bin/modal run modal_scripts/sentinel_sprint.py::sprint_smoke          # ~5 min, tiny sizes
  cd bench && ../.venv/bin/modal run --detach modal_scripts/sentinel_sprint.py::sprint_launch
Status: ../.venv/bin/modal volume get frontier-sentinel-vol sentinel/sprint/status.json -
"""

from __future__ import annotations

import json
import math
import random
import time
from pathlib import Path

import modal

from modal_scripts.common import VOLUME_MOUNT, app, image, volume
from modal_scripts.sentinel_overnight import (
    COMMUNITY_WHISPER, FIXER_PROMPT, MEDGEMMA, ROOT, SHARD, WHISPER_DECODE, _decode, _read_shard, _write_shard,
    el, hf, scoring_image,
)

GPU = "H100"
WINNER = f"{ROOT}/ckpt/fixer/final"
SPRINT = f"{ROOT}/sprint"
ROBELLO = ("robello2/whisper-large-v3-dora-r64-afrispeech-clinical", "fdd28c0aee5b647705fa3b235a2b73e97ea3bebc")
WHISPER_BASE = ("openai/whisper-large-v3", "06f233fe06e710322aca913c1bc4249a0d71fce1")
TEST = [f"test_{i}" for i in range(4)]
DEV = ["dev_0", "dev_1", "dev_2"]
TRAIN_SHARDS = [f"train_{i}" for i in range(16)]
N_TRAIN = 3000
N_SYNTH = 1000
CLINICAL_PROMPT = ("A clinical consultation between a doctor and a patient in Nigeria about symptoms, "
                   "medical history, medications and treatment.")
TWO_DRAFT_PROMPT = (
    "Two speech recognizers produced these draft transcripts of the audio:\n"
    "Recognizer A: \"{a}\"\nRecognizer B: \"{b}\"\n"
    "Listen to the audio and output the corrected verbatim transcript in English. Where the drafts disagree, "
    "trust what you hear. Keep words that are already right. Fix misheard words, especially medical terms, "
    "drug names, diseases and place names. Output only the transcript."
)


STATUS_FILE = {"name": "status.json"}


def _sprint_status(**kw) -> None:
    p = Path(SPRINT) / STATUS_FILE["name"]
    p.parent.mkdir(parents=True, exist_ok=True)
    s = json.loads(p.read_text()) if p.exists() else {}
    s.update(kw, updated=time.strftime("%H:%M:%S UTC", time.gmtime()))
    p.write_text(json.dumps(s, indent=2))
    volume.commit()


def _meta_ids(shard: str) -> list[str]:
    volume.reload()
    return [m["id"] for m in json.loads((Path(ROOT) / "data" / f"{shard}.json").read_text())]


def _draft_map(tag: str, shard: str) -> dict:
    """Merge every part file a draft job wrote for this shard (tag/shard.<part>.jsonl or tag/shard.jsonl)."""
    d = Path(ROOT) / tag
    rows = {}
    for p in sorted(d.glob(f"{shard}.jsonl")) + sorted(d.glob(f"{shard}.*.jsonl")):
        for line in p.read_text().splitlines():
            r = json.loads(line)
            rows[r["id"]] = r["hyp"]
    return rows


# ---------------------------------------------------------------- drafts
@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[hf], gpu=GPU, timeout=2700,
              single_use_containers=True)
def asr(model: str, jobs: list, part: str, tag: str) -> int:
    """Transcribe [shard, ids-or-None] jobs with robello or tuned medium; write tag/<shard>.<part>.jsonl."""
    import torch
    from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor, GenerationConfig, pipeline

    volume.reload()
    d = Path(ROOT) / tag
    todo = []
    for shard, ids in jobs:
        want = len(ids) if ids is not None else len(_meta_ids(shard))
        out = d / f"{shard}.{part}.jsonl"
        if not (out.exists() and len(out.read_text().splitlines()) == want):
            todo.append([shard, ids])
    if not todo:
        return 0
    jobs = todo
    gen = dict(WHISPER_DECODE)
    if model in ("robello", "robello_prompt"):
        from peft import PeftModel

        base = AutoModelForSpeechSeq2Seq.from_pretrained(WHISPER_BASE[0], revision=WHISPER_BASE[1],
                                                         dtype=torch.float16, use_safetensors=True).to("cuda")
        net = PeftModel.from_pretrained(base, ROBELLO[0], revision=ROBELLO[1], is_trainable=False)
        net = net.merge_and_unload(safe_merge=True)
        proc = AutoProcessor.from_pretrained(*WHISPER_BASE[:1], revision=WHISPER_BASE[1])
        net.generation_config = GenerationConfig.from_pretrained(WHISPER_BASE[0], revision=WHISPER_BASE[1])
        net.eval()
        pipe = pipeline("automatic-speech-recognition", model=net, tokenizer=proc.tokenizer,
                        feature_extractor=proc.feature_extractor, dtype=torch.float16, device=0)
        if model == "robello_prompt":  # generic clinical context, written before looking at any Dialog error
            gen["prompt_ids"] = proc.get_prompt_ids(CLINICAL_PROMPT, return_tensors="pt").to("cuda")
    elif model == "medium":
        pipe = pipeline("automatic-speech-recognition", model=COMMUNITY_WHISPER, dtype=torch.float16, device="cuda")
    elif model == "large":
        pipe = pipeline("automatic-speech-recognition", model=WHISPER_BASE[0], revision=WHISPER_BASE[1],
                        dtype=torch.float16, device="cuda")
    else:
        raise ValueError(model)
    d.mkdir(parents=True, exist_ok=True)
    total = 0
    for shard, ids in jobs:
        clips = _read_shard(shard)
        if ids is not None:
            keep = set(ids)
            clips = [(m, w) for m, w in clips if m["id"] in keep]
        outs = pipe([{"raw": w, "sampling_rate": 16000} for _, w in clips], batch_size=1 if "prompt_ids" in gen else 16,
                    generate_kwargs=gen)
        rows = [{"id": m["id"], "hyp": o["text"].replace(CLINICAL_PROMPT, "").strip()}
                for (m, _), o in zip(clips, outs, strict=True)]
        (d / f"{shard}.{part}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        volume.commit()
        total += len(rows)
        print(model, shard, len(rows), flush=True)
    return total


# ---------------------------------------------------------------- broad outbreak vocabulary (training only)
DISEASES = ["Ebola", "Lassa fever", "Marburg virus disease", "cholera", "mpox", "yellow fever", "meningitis",
            "measles", "anthrax", "plague", "dengue", "Rift Valley fever", "Crimean-Congo haemorrhagic fever",
            "typhoid", "malaria", "diphtheria", "pertussis", "polio", "rabies", "leptospirosis", "chikungunya",
            "hepatitis E", "tuberculosis", "schistosomiasis", "trypanosomiasis", "onchocerciasis", "kwashiorkor",
            "neonatal tetanus", "bloody diarrhoea", "acute flaccid paralysis", "severe pneumonia", "shigellosis"]
DRUGS = ["artemether-lumefantrine", "artesunate", "amoxicillin", "ceftriaxone", "ciprofloxacin", "metronidazole",
         "cotrimoxazole", "doxycycline", "azithromycin", "gentamicin", "benzylpenicillin", "chloramphenicol",
         "oral rehydration salts", "zinc sulfate", "paracetamol", "ibuprofen", "ribavirin", "tecovirimat",
         "quinine", "sulfadoxine-pyrimethamine", "praziquantel", "albendazole", "ivermectin", "fluconazole",
         "dexamethasone", "oxytocin", "misoprostol", "magnesium sulfate", "rifampicin", "isoniazid",
         "dolutegravir", "tenofovir", "vitamin A", "ferrous sulfate", "diazepam", "salbutamol"]
PLACES = ["Gueckedou", "Meliandou", "Kenema", "Kailahun", "Macenta", "Nzerekore", "Bo", "Makeni", "Lunsar",
          "Monrovia", "Gbarnga", "Voinjama", "Conakry", "Kindia", "Kankan", "Freetown", "Port Loko", "Kambia",
          "Irrua", "Ekpoma", "Owo", "Abakaliki", "Jos", "Maiduguri", "Bauchi", "Gombe", "Yola", "Sokoto",
          "Katsina", "Kano", "Zaria", "Kaduna", "Ilorin", "Ogbomosho", "Oshogbo", "Ibadan", "Abeokuta", "Enugu",
          "Onitsha", "Aba", "Owerri", "Calabar", "Uyo", "Warri", "Benin City", "Lokoja", "Makurdi", "Lafia",
          "Tamale", "Bolgatanga", "Wa", "Kumasi", "Sunyani", "Ho", "Cape Coast", "Takoradi", "Bawku", "Yendi",
          "Gulu", "Lira", "Arua", "Mbarara", "Kasese", "Bundibugyo", "Kagadi", "Mubende", "Kisumu", "Garissa",
          "Mandera", "Turkana", "Kakamega", "Eldoret", "Isiolo", "Marsabit", "Beni", "Butembo", "Mbandaka",
          "Bikoro", "Kikwit", "Tshikapa", "Goma", "Bukavu", "Juba", "Malakal", "Bor", "Kayes", "Mopti", "Sikasso",
          "Tillaberi", "Zinder", "Maradi", "Agadez", "Mokolo", "Garoua", "Bamenda", "Lilongwe", "Mzuzu",
          "Zomba", "Beira", "Nampula", "Tete", "Mwanza", "Dodoma", "Kigoma", "Ndola", "Kitwe", "Chipata"]
SYMPTOMS = ["fever", "bleeding from the gums", "bloody diarrhoea", "rice-water stools", "vomiting", "jaundice",
            "neck stiffness", "convulsions", "a rash with pustules", "swollen lymph nodes", "red eyes",
            "difficulty breathing", "chest pain", "severe headache", "confusion", "hiccups", "muscle pain",
            "dark urine", "weakness of the legs", "a cough with blood", "sores in the mouth", "swelling of the face"]
NAMES = ["Yetunde", "Chinonso", "Aminata", "Fatoumata", "Kwame", "Abena", "Mwangi", "Wanjiru", "Okello", "Nakato",
         "Ibrahim", "Halima", "Tunde", "Ngozi", "Musa", "Zainab", "Kofi", "Akosua", "Mamadou", "Binta"]
TEMPLATES = [
    "{name}, {age}, from {place}: {s1} and {s2} for {days} days. Suspected {disease}. Started {drug}.",
    "We have {n} cases of {s1} in {place}. Two are linked to a funeral in {place2}. Testing for {disease}.",
    "Child from {place} with {s1}. Malaria test negative. No {s2}. We gave {drug}.",
    "Referred to {place2} for {disease} testing. Patient denies {s2}. Gave {drug} and {drug2}.",
    "Alert from {place}: a cluster of {disease} suspected, {n} deaths this week, all with {s1}.",
    "{name} came back from {place2} with {s1}. Not vaccinated. Rule out {disease}.",
    "Health worker in {place} reports {s1}, {s2} and {s3}. Isolated. Sample sent for {disease}.",
    "No fever, no rash. {name} has {s1} only. Continue {drug} for {days} days.",
    "Confirmed {disease} in {place}. Contacts traced in {place2}. Prophylaxis with {drug}.",
    "Mother from {place} says the baby has {s1} and is not feeding. Given {drug}, referred to {place2}.",
    "{disease} negative. {disease2} positive. Patient from {place} started on {drug}.",
    "Market trader from {place2}, {age} years, {s1} since {days} days ago, contact with sick animals. Query {disease}.",
]


EVAL_TEMPLATES = [
    "This is the {place} clinic. {name} presented with {s1}. Our working diagnosis is {disease}.",
    "Please send a team to {place}. Three households report {s1} and two deaths. We fear {disease}.",
    "Lab result for the patient from {place2}: {disease} confirmed. Treatment is {drug}.",
    "{name} travelled through {place} last week. Now {s1} and {s2}. No contact with {disease} cases known.",
    "Week report, {place} district: {n} suspected {disease}, {n} cases of {disease2}, {drug} stock low.",
    "Nurse at {place2} asks if {s1} with {s2} could be {disease}. Patient already took {drug}.",
]
HELD_OUT_PLACES = PLACES[::4]       # never spoken in training clips; tested only
HELD_OUT_DISEASES = DISEASES[::4]


def make_outbreak_reports(n: int, seed: int = 11, held_out: bool = False) -> list[str]:
    """Training (held_out=False): TEMPLATES, held-out names excluded. Eval: EVAL_TEMPLATES, every name allowed."""
    rng = random.Random(seed)
    places = PLACES if held_out else [p for p in PLACES if p not in HELD_OUT_PLACES]
    diseases = DISEASES if held_out else [d for d in DISEASES if d not in HELD_OUT_DISEASES]
    templates = EVAL_TEMPLATES if held_out else TEMPLATES
    out = []
    for _ in range(n):
        s = rng.sample(SYMPTOMS, 3)
        p = rng.sample(places, 2)
        d = rng.sample(DRUGS, 2)
        dz = rng.sample(diseases, 2)
        out.append(rng.choice(templates).format(
            name=rng.choice(NAMES), age=rng.randint(1, 70), place=p[0], place2=p[1], s1=s[0], s2=s[1], s3=s[2],
            drug=d[0], drug2=d[1], disease=dz[0], disease2=dz[1], days=rng.randint(2, 9), n=rng.randint(3, 9)))
    return out


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[el], timeout=3600, cpu=4)
def synth_outbreak(n: int = N_SYNTH, prefix: str = "osynth", held_out: bool = False) -> dict:
    import os
    from concurrent.futures import ThreadPoolExecutor

    import requests

    volume.reload()
    existing = sorted(p.stem for p in (Path(ROOT) / "data").glob(f"{prefix}_*.json"))
    if existing:
        return {"clips": sum(len(_meta_ids(e)) for e in existing), "shards": existing, "reused": True}
    key = os.environ["ELEVENLABS_API_KEY"]
    hdr = {"xi-api-key": key, "accept": "application/json"}
    voices = []
    for accent in ["nigerian", "african", "kenyan", "ghanaian", "south african"]:
        r = requests.get("https://api.elevenlabs.io/v1/shared-voices", headers=hdr,
                         params={"page_size": 30, "accent": accent, "language": "en"}, timeout=30)
        voices += [v["voice_id"] for v in r.json().get("voices", [])]
    voices = list(dict.fromkeys(voices))
    voices = voices[1::2] if held_out else voices[0::2]  # eval voices never used in training
    texts = make_outbreak_reports(n, seed=23 if held_out else 11, held_out=held_out)

    def one(k: int):
        for attempt in range(3):
            r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voices[k % len(voices)]}",
                              params={"output_format": "mp3_22050_32"}, headers={"xi-api-key": key},
                              json={"text": texts[k], "model_id": "eleven_flash_v2_5"}, timeout=60)
            if r.status_code == 200:
                return {"id": f"{prefix}{k}", "speaker": voices[k % len(voices)], "accent": "elevenlabs",
                        "domain": "outbreak_report", "ref": texts[k], "src": "elevenlabs", "wav": _decode(r.content)}
            if r.status_code in (401, 402, 403):
                return None
            time.sleep(2 * (attempt + 1))
        return None

    with ThreadPoolExecutor(5) as ex:
        got = [g for g in ex.map(one, range(n)) if g]
    shards = []
    for k in range(0, len(got), SHARD):
        name = f"{prefix}_{k // SHARD}"
        _write_shard(name, got[k:k + SHARD])
        shards.append(name)
    volume.commit()
    return {"clips": len(got), "voices": len(voices), "chars": sum(len(g["ref"]) for g in got), "shards": shards}


# ---------------------------------------------------------------- fixer: prompts, load, train, eval
def _msgs(wav, a: str, b: str | None, target: str | None = None):
    text = TWO_DRAFT_PROMPT.format(a=a, b=b) if b is not None else FIXER_PROMPT.format(draft=a)
    msgs = [{"role": "user", "content": [{"type": "audio", "audio": wav}, {"type": "text", "text": text}]}]
    if target is not None:
        msgs.append({"role": "assistant", "content": [{"type": "text", "text": target}]})
    return msgs


def _load_fixer(adapter: str, trainable: bool):
    import os

    import torch
    from peft import PeftModel
    from transformers import AutoModelForImageTextToText, AutoProcessor

    tok = os.environ.get("HF_TOKEN")
    proc = AutoProcessor.from_pretrained(MEDGEMMA, token=tok)
    model = AutoModelForImageTextToText.from_pretrained(MEDGEMMA, token=tok, torch_dtype=torch.bfloat16,
                                                        device_map="cuda")
    if trainable:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        model.enable_input_require_grads()
    model = PeftModel.from_pretrained(model, adapter, is_trainable=trainable)
    if not trainable:
        model.eval()
    return model, proc


def _examples(items: list[list[str]], tag_a: str, tag_b: str | None) -> list[tuple]:
    """items: [shard, id] pairs. Returns (id, wav, draft_a, draft_b, ref)."""
    by_shard: dict[str, set] = {}
    for shard, cid in items:
        by_shard.setdefault(shard, set()).add(cid)
    data = []
    for shard, ids in by_shard.items():
        a = _draft_map(tag_a, shard)
        b = _draft_map(tag_b, shard) if tag_b else {}
        for m, w in _read_shard(shard):
            if m["id"] in ids:
                if m["id"] not in a or (tag_b and m["id"] not in b):
                    raise ValueError(f"missing draft for {shard}/{m['id']}")
                data.append((m["id"], w, a[m["id"]], b.get(m["id"]) if tag_b else None, m["ref"]))
    if len(data) != len(items):
        raise ValueError(f"loaded {len(data)} of {len(items)} examples")
    return data


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[hf], gpu=GPU, timeout=5400, memory=65536,
              single_use_containers=True)
def train(name: str, items: list[list[str]], tag_a: str, tag_b: str | None = None, lr: float = 5e-5,
          accum: int = 8, wall_seconds: int = 3000, epochs: int = 1, init: str = "") -> dict:
    """Warm-start last night's winning fixer (fresh optimizer) on new drafts."""
    import torch

    volume.reload()
    done = Path(SPRINT) / "ckpt" / name / "final" / "meta.json"
    if done.exists():
        return json.loads(done.read_text())
    torch.manual_seed(3)
    data = _examples(items, tag_a, tag_b) * epochs
    random.Random(3).shuffle(data)
    model, proc = _load_fixer(init or WINNER, trainable=True)
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=0.01)
    total = len(data) // accum
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 15) * max(0.1, 1 - s / max(1, total)))
    out = Path(SPRINT) / "ckpt" / name
    out.mkdir(parents=True, exist_ok=True)
    log, t0, step, run = [], time.time(), 0, 0.0
    model.train()
    for i, (_, wav, a, b, ref) in enumerate(data):
        msgs = _msgs(wav, a, b, ref)
        batch = proc.apply_chat_template(msgs, tokenize=True, return_dict=True, return_tensors="pt").to("cuda")
        plen = proc.apply_chat_template(msgs[:1], add_generation_prompt=True, tokenize=True, return_dict=True,
                                        return_tensors="pt")["input_ids"].shape[-1]
        labels = batch["input_ids"].clone()
        labels[:, :plen] = -100
        loss = model(**batch, labels=labels).loss
        value = float(loss.detach())
        if not math.isfinite(value):
            raise FloatingPointError(f"{name}: nonfinite loss at example {i + 1}")
        (loss / accum).backward()
        run += value
        if (i + 1) % accum == 0:
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step()
            sched.step()
            opt.zero_grad()
            step += 1
            if step % 10 == 0:
                log.append({"step": step, "of": total, "loss": round(run / (10 * accum), 4),
                            "elapsed": round(time.time() - t0)})
                run = 0.0
                (out / "loss.json").write_text(json.dumps(log))
                volume.commit()
                print(name, log[-1], flush=True)
            if step == total or time.time() - t0 > wall_seconds:
                break
    d = out / "final"
    model.save_pretrained(str(d))
    meta = {"name": name, "step": step, "of": total, "examples": step * accum, "init": init or WINNER,
            "tag_a": tag_a, "tag_b": tag_b, "lr": lr, "minutes": round((time.time() - t0) / 60, 1)}
    (d / "meta.json").write_text(json.dumps(meta))
    volume.commit()
    return meta


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, secrets=[hf], gpu=GPU, timeout=2700,
              single_use_containers=True)
def fix(label: str, shard: str, adapter: str, tag_a: str, tag_b: str | None = None, limit: int = 0) -> int:
    """Run a fixer on one shard; writes eval/<label>/<shard>.jsonl in the overnight format."""
    import torch

    volume.reload()
    path = Path(ROOT) / "eval" / label / f"{shard}.jsonl"
    clips = _read_shard(shard)
    if limit:
        clips = clips[:limit]
    if path.exists() and len(path.read_text().splitlines()) == len(clips):
        return len(clips)
    a = _draft_map(tag_a, shard)
    b = _draft_map(tag_b, shard) if tag_b else {}
    model, proc = _load_fixer(adapter, trainable=False)
    rows = []
    for m, w in clips:
        inputs = proc.apply_chat_template(_msgs(w, a[m["id"]], b[m["id"]] if tag_b else None),
                                          add_generation_prompt=True, tokenize=True, return_dict=True,
                                          return_tensors="pt").to("cuda")
        n = inputs["input_ids"].shape[-1]
        with torch.inference_mode():
            g = model.generate(**inputs, max_new_tokens=200, do_sample=False)
        rows.append({"id": m["id"], "hyp": proc.decode(g[0][n:], skip_special_tokens=True).strip()})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    volume.commit()
    return len(rows)


# ---------------------------------------------------------------- scoring
@app.function(image=scoring_image, volumes={VOLUME_MOUNT: volume}, timeout=1800, cpu=2)
def score_systems(split: str, systems: dict[str, str], baseline: str, out_name: str) -> dict:
    """systems: name -> directory under ROOT holding <split>_*.jsonl predictions."""
    import sys

    sys.path.insert(0, "/root/scripts")
    from score_sentinel import paired_interval, read_predictions, score, unique_rows

    volume.reload()
    shards = {"test": TEST, "dev": DEV}.get(split) or [split]
    refs = unique_rows([m for s in shards for m in json.loads((Path(ROOT) / "data" / f"{s}.json").read_text())])
    ids = sorted(refs)
    clinical = set(json.loads(Path("/root/src/frontier_bench/assets/lexicons.json").read_text())["medical_terms"])
    scored, missing = {}, {}
    for name, rel in systems.items():
        if split in ("test", "dev"):
            rows = read_predictions(Path(ROOT) / rel, {}, split)
        else:
            rows = unique_rows([{"id": k, "hyp": v} for k, v in _draft_map(rel, split).items()])
        if set(rows) != set(refs):
            missing[name] = len(set(refs) - set(rows))
            continue
        scored[name] = score(refs, rows, ids, clinical)
    report = {"split": split, "clips": len(ids), "baseline": baseline, "systems": systems, "incomplete": missing,
              "models": {k: v[0] for k, v in scored.items()}, "paired_rare_recall_vs_baseline": {}}
    if baseline in scored:
        _, base_clips = scored[baseline]
        for name, (metrics, clips) in scored.items():
            if name != baseline:
                report["paired_rare_recall_vs_baseline"][name] = {
                    "gain": metrics["rare_recall"] - scored[baseline][0]["rare_recall"],
                    "speaker_paired_95ci": paired_interval(
                        [(refs[i]["speaker"], clips[i][0], base_clips[i][0], clips[i][1]) for i in ids])}
    p = Path(SPRINT) / f"{out_name}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(report, indent=2))
    volume.commit()
    return report


# ---------------------------------------------------------------- coordinator
def _pick_training(n: int, seed: int = 5) -> list[list[str]]:
    rows = [[s, m["id"], m.get("domain", "")] for s in TRAIN_SHARDS for m in json.loads(
        (Path(ROOT) / "data" / f"{s}.json").read_text())]
    clinical = [r for r in rows if r[2] == "clinical"]
    pool = clinical if len(clinical) >= n else rows
    return [r[:2] for r in random.Random(seed).sample(pool, n)]


def _wait(calls: dict, label: str) -> dict:
    out = {}
    for k, c in calls.items():
        try:
            out[k] = c.get()
        except Exception as e:  # keep the sprint alive; record the failure
            out[k] = {"error": repr(e)[:500]}
        _sprint_status(**{label: out})
    return out


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=4 * 3600, cpu=1)
def coordinate(smoke: bool = False) -> dict:
    volume.reload()
    STATUS_FILE["name"] = "status_smoke.json" if smoke else "status.json"
    n_train = 32 if smoke else N_TRAIN
    lim = 4 if smoke else 0
    sfx = "_smoke" if smoke else ""
    items = _pick_training(n_train)
    (Path(SPRINT)).mkdir(parents=True, exist_ok=True)
    (Path(SPRINT) / f"train_items{sfx}.json").write_text(json.dumps(items))
    _sprint_status(started=time.strftime("%H:%M:%S UTC", time.gmtime()), smoke=smoke, n_train=len(items))
    rob, med = f"draft_robello{sfx}", f"draft_medium{sfx}"

    # Phase 1: drafts (R1-critical first), synthetic audio, checkpoint curve
    by_shard: dict[str, list[str]] = {}
    for s, cid in items:
        by_shard.setdefault(s, []).append(cid)
    def chunks(pairs, k):
        return [pairs[i::k] for i in range(k) if pairs[i::k]]

    first = {}
    if smoke:
        ids0 = {sh: [m["id"] for m in json.loads((Path(ROOT) / "data" / f"{sh}.json").read_text())[:lim]]
                for sh in (TEST[0], DEV[0])}
        first["rob:eval"] = asr.spawn("robello", [[sh, ids] for sh, ids in ids0.items()], "all", rob)
        first["med:eval"] = asr.spawn("medium", [[sh, ids] for sh, ids in ids0.items()], "all", med)
    else:
        for sh in TEST:
            first[f"rob:{sh}"] = asr.spawn("robello", [[sh, None]], "all", rob)
        first["rob:dev"] = asr.spawn("robello", [[sh, None] for sh in DEV], "all", rob)
        first["med:dev"] = asr.spawn("medium", [[sh, None] for sh in DEV], "all", med)
    pairs = sorted(by_shard.items())
    later = {}
    for k, part in enumerate(chunks(pairs, 1 if smoke else 4)):
        later[f"rob:train{k}"] = asr.spawn("robello", [[sh, ids] for sh, ids in part], "sel", rob)
    for k, part in enumerate(chunks(pairs, 1 if smoke else 2)):
        later[f"med:train{k}"] = asr.spawn("medium", [[sh, ids] for sh, ids in part], "sel", med)
    oeval_call = synth_outbreak.spawn(4 if smoke else 240, "oevalsmoke" if smoke else "oeval", True)
    try:
        syn = synth_outbreak.spawn(8 if smoke else N_SYNTH, "osmoke" if smoke else "osynth")
    except Exception as e:
        syn, _ = None, _sprint_status(synth_error=repr(e))
    curve = {}
    if not smoke:
        for tag in ("third", "two_thirds"):
            for s in DEV:
                curve[f"{tag}:{s}"] = fix.spawn(f"sprint-curve-{tag}", s, f"{ROOT}/ckpt/fixer/{tag}", "draft")

    # R1: frozen winner on robello drafts, as soon as the test drafts exist
    _wait(first, "drafts_eval_sets")
    r1 = {}
    for s in (TEST[:1] if smoke else TEST + DEV):
        r1[s] = fix.spawn(f"sprint-r1{sfx}", s, WINNER, rob, None, lim)
    _wait(later, "drafts_train")
    try:
        syn_out = syn.get() if syn else {}
    except Exception as e:
        syn_out = {"error": repr(e)[:500]}
    _sprint_status(synth=syn_out)
    syn_items = []
    for sh in syn_out.get("shards", []):
        syn_items += [[sh, i] for i in _meta_ids(sh)]
    try:
        oeval = oeval_call.get()
    except Exception as e:
        oeval = {"error": repr(e)[:500]}
    _sprint_status(outbreak_eval_set=oeval)
    oshards = oeval.get("shards", [])
    if oshards:
        _wait({"rob:oeval": asr.spawn("robello", [[sh, None] for sh in oshards], "all", rob),
               "med:oeval": asr.spawn("medium", [[sh, None] for sh in oshards], "all", med)}, "drafts_oeval")
        for sh in oshards:
            r1[sh] = fix.spawn(f"sprint-r1{sfx}", sh, WINNER, rob, None, lim)
            r1[f"medfix:{sh}"] = fix.spawn(f"sprint-medfix{sfx}", sh, WINNER, med, None, lim)
    if syn_out.get("shards"):
        _wait({"rob:synth": asr.spawn("robello", [[sh, None] for sh in syn_out["shards"]], "all", rob)},
              "drafts_synth")

    # Phase 2: three training arms in parallel
    arms = {
        f"t1_robello{sfx}": train.spawn(f"t1_robello{sfx}", items, rob, None),
        f"t2_robello_outbreak{sfx}": train.spawn(f"t2_robello_outbreak{sfx}", items + syn_items, rob, None),
        f"t3_two_draft{sfx}": train.spawn(f"t3_two_draft{sfx}", items, rob, med),
    }
    r1_done = _wait(r1, "r1")
    if not smoke:
        score_systems.spawn("test", {"robello_alone": rob, "tuned_medium_alone": "eval/whisper-medium-afrispeech",
                                     "tuned_medium_plus_fixer": "eval/community-whisper-frozen-fixer",
                                     "robello_plus_fixer": "eval/sprint-r1"},
                            "robello_alone", "r1_test").get()
        _sprint_status(r1_scored=True)
        _wait(curve, "curve")
        score_systems.spawn("dev", {"stock_drafts_fixer_final": "eval/dev-fixer-final",
                                    "fixer_two_thirds": "eval/sprint-curve-two_thirds",
                                    "fixer_third": "eval/sprint-curve-third", "robello_alone": rob,
                                    "robello_plus_fixer": "eval/sprint-r1"}, "robello_alone", "curve_dev")
    trained = _wait(arms, "train")

    # Phase 3: every arm on dev and test (robello drafts; T3 also reads medium drafts)
    evals = {}
    for name, meta in trained.items():
        if "error" in meta:
            continue
        adapter = f"{SPRINT}/ckpt/{name}/final"
        tag_b = med if "two_draft" in name else None
        for s in (TEST[:1] if smoke else DEV + TEST) + oshards:
            if tag_b and s in TEST and not smoke:
                tag_b_test = "eval/whisper-medium-afrispeech" if not smoke else med
            else:
                tag_b_test = tag_b
            evals[f"{name}:{s}"] = fix.spawn(f"sprint-{name}", s, adapter, rob, tag_b_test, lim)
    _wait(evals, "evals")
    if smoke:
        return {"ok": True}
    systems = {"robello_alone": rob, "tuned_medium_plus_fixer": "eval/community-whisper-frozen-fixer",
               "robello_plus_fixer": "eval/sprint-r1"}
    systems.update({name: f"eval/sprint-{name}" for name in trained if "error" not in trained[name]})
    final = {split: score_systems.spawn(split, systems, "robello_alone", f"final_{split}").get()
             for split in ("dev", "test")}
    for sh in oshards:
        osys = {"robello_alone": rob, "tuned_medium_alone": med, "robello_plus_fixer": "eval/sprint-r1",
                "tuned_medium_plus_fixer": "eval/sprint-medfix"}
        osys.update({name: f"eval/sprint-{name}" for name in trained if "error" not in trained[name]})
        final[sh] = score_systems.spawn(sh, osys, "robello_alone", f"final_{sh}").get()
    _sprint_status(done=True)
    return {"final": {k: v["models"] for k, v in final.items()}}


@app.local_entrypoint()
def sprint_smoke() -> None:
    print(json.dumps(coordinate.remote(smoke=True), indent=2))


@app.local_entrypoint()
def sprint_launch() -> None:
    call = coordinate.spawn(smoke=False)
    print("coordinator:", call.object_id)


# ---------------------------------------------------------------- independent benchmark: AfriSpeech-Dialog
@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=3600, cpu=4, memory=32768)
def dialog_prepare() -> dict:
    """All timestamped medical AfriSpeech-Dialog conversations as <=28 s segments, shard 'dialog_0'.
    Neither the speech fixer nor robello's adapter was trained on AfriSpeech-Dialog by us."""
    from modal_scripts.common import ensure_afrispeech_audio, load_audio_segment
    from frontier_bench.speech_afrispeech import build_afrispeech_medical_splits, load_afrispeech_dialog_metadata

    volume.reload()
    if (Path(ROOT) / "data" / "dialog_0.json").exists():
        return {"segments": len(_meta_ids("dialog_0")), "reused": True}
    cache = Path(VOLUME_MOUNT) / "cache"
    splits = build_afrispeech_medical_splits(load_afrispeech_dialog_metadata(cache_dir=cache / "afrispeech_dialog"))
    segs = list(splits.test_segments) + list(splits.train_segments)
    audio = ensure_afrispeech_audio(sorted({x.file_name for x in segs}), cache / "afrispeech_dialog/audio")
    items = []
    for k, x in enumerate(segs):
        wav = load_audio_segment(audio[x.file_name], x.start_sec, x.end_sec)
        items.append({"id": f"dlg{k}", "speaker": x.file_name, "accent": x.accent, "domain": "dialog_medical",
                      "ref": x.text, "src": "afrispeech-dialog",
                      "held_out_split": x in splits.test_segments, "wav": wav})
    _write_shard("dialog_0", items)
    volume.commit()
    return {"segments": len(items), "conversations": len({x.file_name for x in segs}),
            "minutes": round(sum(x.end_sec - x.start_sec for x in segs) / 60, 1)}


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=3 * 3600, cpu=1)
def dialog_run() -> dict:
    prep = dialog_prepare.remote()
    _sprint_status(dialog_prepare=prep)
    sh = "dialog_0"
    drafts = _wait({m: asr.spawn(m, [[sh, None]], "all", f"draft_{m}_dialog") for m in ("robello", "medium", "large")},
                   "dialog_drafts")
    fixes = _wait({m: fix.spawn(f"sprint-dialog-{m}-fixer", sh, WINNER, f"draft_{m}_dialog")
                   for m in ("robello", "medium", "large")}, "dialog_fixes")
    systems = {f"{m}_alone": f"draft_{m}_dialog" for m in ("robello", "medium", "large")}
    systems.update({f"{m}_plus_fixer": f"eval/sprint-dialog-{m}-fixer" for m in ("robello", "medium", "large")})
    report = score_systems.remote(sh, systems, "robello_alone", "dialog_scores")
    _sprint_status(dialog_scored=True)
    return {"prep": prep, "drafts": drafts, "fixes": fixes, "models": report["models"]}


@app.local_entrypoint()
def sprint_dialog() -> None:
    print("dialog coordinator:", dialog_run.spawn().object_id)


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=1800, cpu=4, memory=32768)
def dialog_split() -> dict:
    """Split dialog_0 into the standard held-out conversations (dialog_test) and the rest (dialog_train)."""
    volume.reload()
    clips = _read_shard("dialog_0")
    drafts = _draft_map("draft_robello_dialog", "dialog_0")
    out = {}
    for name, held in (("dialog_test", True), ("dialog_train", False)):
        if (Path(ROOT) / "data" / f"{name}.json").exists():
            out[name] = len(_meta_ids(name))
            continue
        items = [{**m, "wav": w} for m, w in clips if bool(m.get("held_out_split")) == held]
        ids = [it["id"] for it in items]
        _write_shard(name, items)
        d = Path(ROOT) / "draft_robello_dialog"
        (d / f"{name}.all.jsonl").write_text("".join(json.dumps({"id": i, "hyp": drafts[i]}) + "\n" for i in ids))
        out[name] = len(ids)
    volume.commit()
    return out


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=3 * 3600, cpu=1)
def dialog_finetune_run() -> dict:
    split = dialog_split.remote()
    _sprint_status(dialog_split=split)
    items = [["dialog_train", i] for i in _meta_ids("dialog_train")]
    t4 = train.remote("t4_dialog", items, "draft_robello_dialog", None, 5e-5, 8, 1500, 3)
    _sprint_status(t4=t4)
    fixes = _wait({"t4": fix.spawn("sprint-t4-dialog", "dialog_test", f"{SPRINT}/ckpt/t4_dialog/final",
                                   "draft_robello_dialog"),
                   "frozen": fix.spawn("sprint-dialogtest-frozen", "dialog_test", WINNER, "draft_robello_dialog")},
                  "dialog_t4_fixes")
    report = score_systems.remote("dialog_test", {"robello_alone": "draft_robello_dialog",
                                                  "robello_plus_frozen_fixer": "eval/sprint-dialogtest-frozen",
                                                  "robello_plus_t4_dialog_fixer": "eval/sprint-t4-dialog"},
                                  "robello_alone", "dialog_test_scores")
    _sprint_status(dialog_t4_scored=True)
    return {"split": split, "t4": t4, "models": report["models"]}


@app.local_entrypoint()
def sprint_dialog_t4() -> None:
    print("dialog T4 coordinator:", dialog_finetune_run.spawn().object_id)


def _ckpt_ready(name: str) -> bool:
    volume.reload()
    return (Path(SPRINT) / "ckpt" / name / "final" / "meta.json").exists()


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=2 * 3600, cpu=1)
def dialog_push() -> dict:
    """Queue: score every new fixer on all 215 Dialog segments the moment its checkpoint exists."""
    sh = "dialog_0"
    calls = {"prompt_drafts": asr.spawn("robello_prompt", [[sh, None]], "all", "draft_robello_prompt_dialog")}
    pending = {"t1_robello": ("draft_robello_dialog", None),
               "t2_robello_outbreak": ("draft_robello_dialog", None),
               "t3_two_draft": ("draft_robello_dialog", "draft_medium_dialog")}
    deadline = time.time() + 75 * 60
    prompt_fixed = False
    while (pending or not prompt_fixed) and time.time() < deadline:
        for name in list(pending):
            if _ckpt_ready(name):
                a, b = pending.pop(name)
                calls[name] = fix.spawn(f"sprint-dialog-{name}", sh, f"{SPRINT}/ckpt/{name}/final", a, b)
        if not prompt_fixed and calls["prompt_drafts"].object_id:
            try:
                calls["prompt_drafts"].get(timeout=1)
                calls["prompt_frozen"] = fix.spawn("sprint-dialog-prompt-frozen", sh, WINNER,
                                                   "draft_robello_prompt_dialog")
                prompt_fixed = True
            except TimeoutError:
                pass
            except Exception as e:
                _sprint_status(prompt_error=repr(e)[:400])
                prompt_fixed = True
        _sprint_status(dialog_push_pending=list(pending))
        time.sleep(20)
    done = _wait(calls, "dialog_push")
    systems = {"robello_alone": "draft_robello_dialog", "robello_plus_fixer": "eval/sprint-dialog-robello-fixer",
               "robello_prompt_alone": "draft_robello_prompt_dialog",
               "robello_prompt_plus_fixer": "eval/sprint-dialog-prompt-frozen"}
    systems.update({n: f"eval/sprint-dialog-{n}" for n in ("t1_robello", "t2_robello_outbreak", "t3_two_draft")})
    report = score_systems.remote(sh, systems, "robello_alone", "dialog_push_scores")
    _sprint_status(dialog_push_scored=True)
    return {"done": done, "models": report["models"], "incomplete": report["incomplete"]}


@app.local_entrypoint()
def sprint_dialog_push() -> None:
    print("dialog push coordinator:", dialog_push.spawn().object_id)


# ---------------------------------------------------------------- long Dialog segments
# _read_shard keeps only the first 29 s of each clip. A few Dialog segments are longer, so every system lost their
# tail. Cut those segments into windows under 28 s at the quietest point (model-independent), transcribe and fix each
# window, and stitch the windows back together locally. Every system, baselines included, gets the same windows.
@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=1800, cpu=4)
def dialog_windows(max_s: float = 28.0, min_s: float = 18.0) -> dict:
    import numpy as np

    import librosa
    from modal_scripts.common import ensure_afrispeech_audio
    from frontier_bench.speech_afrispeech import build_afrispeech_medical_splits, load_afrispeech_dialog_metadata

    volume.reload()
    d = Path(ROOT) / "data"
    if (d / "dialog_long.json").exists() and _meta_ids("dialog_long"):
        return {"windows": len(_meta_ids("dialog_long")), "reused": True}
    cache = Path(VOLUME_MOUNT) / "cache"
    splits = build_afrispeech_medical_splits(load_afrispeech_dialog_metadata(cache_dir=cache / "afrispeech_dialog"))
    segs = list(splits.test_segments) + list(splits.train_segments)  # same order as dialog_prepare
    meta = json.loads((d / "dialog_0.json").read_text())
    assert len(meta) == len(segs) and all(m["ref"] == x.text for m, x in zip(meta, segs))
    audio = ensure_afrispeech_audio(sorted({x.file_name for x in segs}), cache / "afrispeech_dialog/audio")
    items, lengths = [], {}
    if True:
        for k, (m, x) in enumerate(zip(meta, segs)):
            if x.end_sec - x.start_sec <= 29:
                continue
            w, _ = librosa.load(str(audio[x.file_name]), sr=16000, mono=True, offset=x.start_sec,
                                duration=x.end_sec - x.start_sec)
            lengths[m["id"]] = round(len(w) / 16000, 1)
            hop = 160  # 10 ms frames
            rms = np.sqrt(np.convolve(w.astype(np.float64) ** 2, np.ones(hop * 3) / (hop * 3), mode="same"))[::hop]
            start, n = 0, 0
            while start < len(w):
                if len(w) - start <= max_s * 16000:
                    end = len(w)
                else:
                    lo, hi = (start + int(min_s * 16000)) // hop, (start + int(max_s * 16000)) // hop
                    end = (lo + int(np.argmin(rms[lo:hi]))) * hop
                items.append({"id": f"{m['id']}__w{n}", "parent": m["id"], "window": n, "ref": "",
                              "start_s": start / 16000, "end_s": end / 16000, "wav": w[start:end].copy()})
                start, n = end, n + 1
    _write_shard("dialog_long", items)
    volume.commit()
    return {"long_segments": lengths, "windows": len(items)}


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=2 * 3600, cpu=1)
def dialog_long_run() -> dict:
    win = dialog_windows.remote()
    _sprint_status(dialog_windows=win)
    sh = "dialog_long"
    _wait({m: asr.spawn(m, [[sh, None]], "all", f"draft_{m}_dialog") for m in ("robello", "medium", "large")},
          "dialog_long_drafts")
    fixers = {"robello-fixer": (WINNER, "draft_robello_dialog", None),
              "medium-fixer": (WINNER, "draft_medium_dialog", None),
              "large-fixer": (WINNER, "draft_large_dialog", None),
              "t1_robello": (f"{SPRINT}/ckpt/t1_robello/final", "draft_robello_dialog", None),
              "t2_robello_outbreak": (f"{SPRINT}/ckpt/t2_robello_outbreak/final", "draft_robello_dialog", None),
              "t3_two_draft": (f"{SPRINT}/ckpt/t3_two_draft/final", "draft_robello_dialog", "draft_medium_dialog"),
              "t4_dialog": (f"{SPRINT}/ckpt/t4_dialog/final", "draft_robello_dialog", None)}
    out = _wait({k: fix.spawn(f"sprint-dialog-{k}", sh, a, ta, tb) for k, (a, ta, tb) in fixers.items()},
                "dialog_long_fixes")
    return {"windows": win, "fixes": out}


@app.local_entrypoint()
def sprint_dialog_long() -> None:
    print("dialog long coordinator:", dialog_long_run.spawn().object_id)


# ---------------------------------------------------------------- Dialog cross-validation (T4 recipe, frozen)
# T4 was scored on 6 held-out conversations. Folds B and C hold out the other 11 (6 + 5, sorted by file), each
# trained on every conversation outside the fold with T4's exact recipe, so all 17 conversations get scored by a
# fixer that never heard them. Segments over 29 s are left out of training (their audio was cut, the text was not).
@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=3 * 3600, cpu=1)
def dialog_cv_run() -> dict:
    volume.reload()
    clips = _read_shard("dialog_0")
    meta = [m for m, _ in clips]
    long_ids = {"dlg11", "dlg127"}
    rest = sorted({m["speaker"] for m in meta if not m.get("held_out_split")})
    folds = {"cv_b": set(rest[:6]), "cv_c": set(rest[6:])}
    drafts = _draft_map("draft_robello_dialog", "dialog_0")
    calls = {}
    for name, convs in folds.items():
        shard = f"dialog_{name}"
        items = [{**m, "wav": w} for m, w in clips if m["speaker"] in convs]
        if not (Path(ROOT) / "data" / f"{shard}.json").exists():
            ids = [it["id"] for it in items]
            _write_shard(shard, items)
            (Path(ROOT) / "draft_robello_dialog" / f"{shard}.all.jsonl").write_text(
                "".join(json.dumps({"id": i, "hyp": drafts[i]}) + "\n" for i in ids))
            volume.commit()
        train_items = [["dialog_0", m["id"]] for m in meta if m["speaker"] not in convs and m["id"] not in long_ids]
        calls[name] = train.spawn(f"t4_{name}", train_items, "draft_robello_dialog", None, 5e-5, 8, 1500, 3)
    trained = _wait(calls, "dialog_cv_train")
    fixes = {}
    for name in folds:
        ad = f"{SPRINT}/ckpt/t4_{name}/final"
        fixes[name] = fix.spawn(f"sprint-dialog-t4_{name}", f"dialog_{name}", ad, "draft_robello_dialog")
        fixes[f"{name}_long"] = fix.spawn(f"sprint-dialog-t4_{name}", "dialog_long", ad, "draft_robello_dialog")
    return {"folds": {k: sorted(v) for k, v in folds.items()}, "trained": trained,
            "fixes": _wait(fixes, "dialog_cv_fixes")}


@app.local_entrypoint()
def sprint_dialog_cv() -> None:
    print("dialog cv coordinator:", dialog_cv_run.spawn().object_id)


# ---------------------------------------------------------------- T5: T4 recipe warm-started from T1 (robello-draft fixer)
# Same 3 conversation folds as T4. Variant decided before seeing any fold-B/C result; both variants are reported.
@app.function(image=image, volumes={VOLUME_MOUNT: volume}, timeout=3 * 3600, cpu=1)
def dialog_t5_run() -> dict:
    volume.reload()
    meta = [m for m, _ in _read_shard("dialog_0")]
    long_ids = {"dlg11", "dlg127"}
    rest = sorted({m["speaker"] for m in meta if not m.get("held_out_split")})
    folds = {"a": {m["speaker"] for m in meta if m.get("held_out_split")}, "cv_b": set(rest[:6]), "cv_c": set(rest[6:])}
    shard = {"a": "dialog_test", "cv_b": "dialog_cv_b", "cv_c": "dialog_cv_c"}
    t1 = f"{SPRINT}/ckpt/t1_robello/final"
    calls = {k: train.spawn(f"t5_{k}", [["dialog_0", m["id"]] for m in meta
                                        if m["speaker"] not in v and m["id"] not in long_ids],
                            "draft_robello_dialog", None, 5e-5, 8, 1500, 3, t1) for k, v in folds.items()}
    trained = _wait(calls, "dialog_t5_train")
    fixes = {}
    for k in folds:
        ad = f"{SPRINT}/ckpt/t5_{k}/final"
        fixes[k] = fix.spawn(f"sprint-dialog-t5_{k}", shard[k], ad, "draft_robello_dialog")
        fixes[f"{k}_long"] = fix.spawn(f"sprint-dialog-t5_{k}", "dialog_long", ad, "draft_robello_dialog")
    return {"trained": trained, "fixes": _wait(fixes, "dialog_t5_fixes")}


@app.local_entrypoint()
def sprint_dialog_t5() -> None:
    print("dialog t5 coordinator:", dialog_t5_run.spawn().object_id)
