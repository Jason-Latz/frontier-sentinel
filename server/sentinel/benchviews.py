"""Data loaders for /compare and /benchmark dashboard views.

Reads real Modal evaluation outputs from `results/` and `results/predictions/` when present,
falling back to clearly marked fixture files under `dashboard/fixtures/` before real results land.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .geo import DASHBOARD_DIR

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RESULTS_DIR = Path(os.environ.get("RESULTS_DIR", REPO_ROOT / "results"))
AFRISPEECH_AUDIO_BASE_URL = (
    "https://huggingface.co/datasets/intronhealth/afrispeech-dialog/resolve/main/"
)
COMPARE_MODEL_IDS = (
    "whisper-large-v3",
    "medgemma-2-e4b-stock",
    "medgemma-2-e4b-tuned",
)
CONTRACT3_REQUIRED = ("model_id", "task", "metric", "value", "n_items")


def _compute_stock_vs_tuned_gap(models: dict[str, dict[str, Any]]) -> float:
    stock = models.get("medgemma-2-e4b-stock") or {}
    tuned = models.get("medgemma-2-e4b-tuned") or {}
    s_ter = stock.get("term_error_rate")
    t_ter = tuned.get("term_error_rate")
    if isinstance(s_ter, (int, float)) and isinstance(t_ter, (int, float)):
        return round(float(s_ter) - float(t_ter), 6)
    s_wer = stock.get("wer")
    t_wer = tuned.get("wer")
    if isinstance(s_wer, (int, float)) and isinstance(t_wer, (int, float)):
        return round(float(s_wer) - float(t_wer), 6)
    return 0.0


def load_compare_payload(
    results_dir: Path | None = None,
    dashboard_dir: Path | None = None,
) -> dict[str, Any]:
    """Load per-clip speech comparison data from real predictions JSONL or fixture."""
    res_dir = Path(results_dir) if results_dir is not None else DEFAULT_RESULTS_DIR
    dash_dir = Path(dashboard_dir) if dashboard_dir is not None else DASHBOARD_DIR
    pred_dir = res_dir / "predictions"

    by_clip: dict[str, dict[str, Any]] = {}
    found_real = False

    if pred_dir.is_dir():
        for model_id in COMPARE_MODEL_IDS:
            path = pred_dir / f"{model_id}_afrispeech_dialog_medical.jsonl"
            if not path.is_file():
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                item_id = str(rec.get("item_id") or "")
                if not item_id:
                    continue
                found_real = True
                clip = by_clip.setdefault(
                    item_id,
                    {
                        "item_id": item_id,
                        "file_name": rec.get("file_name", ""),
                        "accent": rec.get("accent", ""),
                        "country": rec.get("country", ""),
                        "start_sec": rec.get("start_sec", 0.0),
                        "end_sec": rec.get("end_sec", 0.0),
                        "audio_url": (
                            f"{AFRISPEECH_AUDIO_BASE_URL}{rec['file_name']}"
                            if rec.get("file_name")
                            else ""
                        ),
                        "reference": rec.get("reference", ""),
                        "models": {},
                    },
                )
                clip["models"][model_id] = {
                    "prediction": rec.get("prediction", ""),
                    "wer": rec.get("wer"),
                    "terms": rec.get("terms", []),
                    "term_hits": rec.get("term_hits", 0),
                    "term_total": rec.get("term_total", 0),
                    "term_error_rate": rec.get("term_error_rate"),
                }

    if found_real and by_clip:
        clips = list(by_clip.values())
        for clip in clips:
            clip["stock_vs_tuned_gap"] = _compute_stock_vs_tuned_gap(clip["models"])
        clips.sort(key=lambda c: (-c["stock_vs_tuned_gap"], c["item_id"]))
        return {
            "source": "real",
            "fixture_notice": None,
            "default_clip_id": clips[0]["item_id"],
            "clips": clips,
        }

    fixture_path = dash_dir / "fixtures" / "compare_predictions.json"
    if fixture_path.is_file():
        payload = json.loads(fixture_path.read_text(encoding="utf-8"))
        clips = payload.get("clips", [])
        for clip in clips:
            clip["stock_vs_tuned_gap"] = _compute_stock_vs_tuned_gap(clip.get("models", {}))
        clips.sort(key=lambda c: (-c["stock_vs_tuned_gap"], c["item_id"]))
        payload["source"] = "fixture"
        payload["clips"] = clips
        if clips:
            payload["default_clip_id"] = clips[0]["item_id"]
        return payload

    return {
        "source": "empty",
        "fixture_notice": "No speech predictions or fixture file found.",
        "default_clip_id": None,
        "clips": [],
    }


def load_benchmark_payload(
    results_dir: Path | None = None,
    dashboard_dir: Path | None = None,
) -> dict[str, Any]:
    """Load Contract 3 aggregate benchmark results from results/*.json or fixture."""
    res_dir = Path(results_dir) if results_dir is not None else DEFAULT_RESULTS_DIR
    dash_dir = Path(dashboard_dir) if dashboard_dir is not None else DASHBOARD_DIR

    real_results: list[dict[str, Any]] = []
    if res_dir.is_dir():
        for path in sorted(res_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict) and all(k in data for k in CONTRACT3_REQUIRED):
                real_results.append(data)

    if real_results:
        return {
            "source": "real",
            "fixture_notice": None,
            "results": real_results,
        }

    fixture_path = dash_dir / "fixtures" / "benchmark_results.json"
    if fixture_path.is_file():
        payload = json.loads(fixture_path.read_text(encoding="utf-8"))
        payload["source"] = "fixture"
        return payload

    return {
        "source": "empty",
        "fixture_notice": "No benchmark results or fixture file found.",
        "results": [],
    }
