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
    if model == "robello":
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
    elif model == "medium":
        pipe = pipeline("automatic-speech-recognition", model=COMMUNITY_WHISPER, dtype=torch.float16, device="cuda")
    else:
        raise ValueError(model)
    d.mkdir(parents=True, exist_ok=True)
    total = 0
    for shard, ids in jobs:
        clips = _read_shard(shard)
        if ids is not None:
            keep = set(ids)
            clips = [(m, w) for m, w in clips if m["id"] in keep]
        outs = pipe([{"raw": w, "sampling_rate": 16000} for _, w in clips], batch_size=16,
                    generate_kwargs=WHISPER_DECODE)
        rows = [{"id": m["id"], "hyp": o["text"].strip()} for (m, _), o in zip(clips, outs, strict=True)]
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
          accum: int = 8, wall_seconds: int = 3000) -> dict:
    """Warm-start last night's winning fixer (fresh optimizer) on new drafts."""
    import torch

    volume.reload()
    done = Path(SPRINT) / "ckpt" / name / "final" / "meta.json"
    if done.exists():
        return json.loads(done.read_text())
    torch.manual_seed(3)
    data = _examples(items, tag_a, tag_b)
    random.Random(3).shuffle(data)
    model, proc = _load_fixer(WINNER, trainable=True)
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
    meta = {"name": name, "step": step, "of": total, "examples": step * accum, "init": WINNER,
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
        rows = read_predictions(Path(ROOT) / rel, {}, split)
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
