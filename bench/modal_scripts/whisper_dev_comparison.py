"""Raw Whisper comparisons on the established 300-clip development split."""

import json
from pathlib import Path

from modal_scripts.common import VOLUME_MOUNT, app, image, volume
from modal_scripts.sentinel_overnight import WHISPER_DECODE, _read_shard

BASE = "openai/whisper-large-v3"
BASE_REVISION = "06f233fe06e710322aca913c1bc4249a0d71fce1"
MODELS = {
    "whisper-large-v3-afrispeech": (
        "Professor/whisper-large-v3-afrispeech", "18b651549bf1e272fd96783c3bb152d30d72aecf", False
    ),
    "whisper-large-v3-dora-clinical": (
        "robello2/whisper-large-v3-dora-r64-afrispeech-clinical", "fdd28c0aee5b647705fa3b235a2b73e97ea3bebc", True
    ),
}


@app.function(image=image, volumes={VOLUME_MOUNT: volume}, gpu="A100-40GB", timeout=1500,
              single_use_containers=True)
def recognize(label: str) -> dict:
    import hashlib

    import torch
    from huggingface_hub import hf_hub_download
    from peft import PeftConfig, PeftModel
    from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor, GenerationConfig, pipeline

    volume.reload()
    repo, revision, adapter = MODELS[label]
    model_repo, model_rev = (BASE, BASE_REVISION) if adapter else (repo, revision)
    config_file = Path(hf_hub_download(model_repo, "config.json", revision=model_rev))
    if config_file.parent.name != model_rev:
        raise ValueError("Resolved Whisper snapshot differs from the pinned checkpoint")
    model = AutoModelForSpeechSeq2Seq.from_pretrained(
        model_repo, revision=model_rev, dtype=torch.float16, use_safetensors=True
    ).to("cuda")
    evidence = {"repo": repo, "revision": revision, "weights": "DoRA adapter" if adapter else "full",
                "underlying_checkpoint": model_repo, "underlying_revision": model_rev,
                "verified_snapshot_revision": config_file.parent.name}
    if adapter:
        config = PeftConfig.from_pretrained(repo, revision=revision)
        if not config.use_dora or config.base_model_name_or_path != BASE:
            raise ValueError("The checked-out adapter does not declare DoRA for the expected Whisper base")
        model = PeftModel.from_pretrained(model, repo, revision=revision, is_trainable=False)
        adapted_modules = [module for module in model.modules() if "default" in getattr(module, "lora_B", {})]
        adapted = next(module for module in adapted_modules if "default" in module.lora_magnitude_vector)
        original = adapted.get_base_layer().weight.detach().clone()
        model = model.merge_and_unload(safe_merge=True)
        delta = (adapted.get_base_layer().weight.detach() - original).abs().max().item()
        if not delta > 0:
            raise ValueError("Verification projection did not change after merging the adapter")
        adapter_file = Path(hf_hub_download(repo, "adapter_model.safetensors", revision=revision))
        if adapter_file.parent.name != revision:
            raise ValueError("Resolved DoRA snapshot differs from the pinned adapter")
        with adapter_file.open("rb") as handle:
            fingerprint = hashlib.file_digest(handle, "sha256").hexdigest()
        evidence.update(dora_rank=config.r, adapted_modules=len(adapted_modules), merge_probe_max_abs_delta=delta,
                        adapter_sha256=fingerprint)
    processor = AutoProcessor.from_pretrained(BASE, revision=BASE_REVISION)
    model.generation_config = GenerationConfig.from_pretrained(BASE, revision=BASE_REVISION)
    model.eval()
    asr = pipeline("automatic-speech-recognition", model=model, tokenizer=processor.tokenizer,
                   feature_extractor=processor.feature_extractor, device=0)
    results = []
    for shard in ("dev_0", "dev_1", "dev_2"):
        for row, wav in _read_shard(shard):
            output = asr({"raw": wav, "sampling_rate": 16000}, generate_kwargs=WHISPER_DECODE)
            results.append({"id": row["id"], "hyp": output["text"].strip()})
        print(label, shard, len(results), flush=True)
    if len(results) != 300 or len({row["id"] for row in results}) != 300:
        raise ValueError("Expected exactly 300 unique development predictions")
    return {"rows": results, "provenance": {**evidence, "decoder": WHISPER_DECODE, "batch_size": 1,
                                            "frontend_repo": BASE, "frontend_revision": BASE_REVISION}}


@app.local_entrypoint()
def compare() -> None:
    out = Path(__file__).resolve().parents[2] / "results/sentinel/whisper_dev"
    out.mkdir(parents=True, exist_ok=True)
    calls = {label: recognize.spawn(label) for label in MODELS}
    errors = {}
    for label, call in calls.items():
        try:
            result = call.get()
        except Exception as error:  # noqa: BLE001 - Preserve the independent run when a worker fails.
            errors[label] = str(error)[:300]
            continue
        (out / f"{label}.jsonl").write_text("".join(json.dumps(row) + "\n" for row in result["rows"]))
        (out / f"{label}.provenance.json").write_text(json.dumps(result["provenance"], indent=2) + "\n")
        print(label, len(result["rows"]), "predictions")
    if errors:
        raise RuntimeError(errors)
