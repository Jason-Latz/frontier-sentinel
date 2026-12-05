"""Contract 3 benchmark result schema and I/O helpers."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REQUIRED_KEYS = ("model_id", "task", "metric", "value", "n_items", "split", "notes")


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


@dataclass
class BenchmarkResult:
    """Contract 3 result payload written to results/<model>_<task>.json."""

    model_id: str
    task: str
    metric: str
    value: float
    n_items: int
    split: str
    notes: str
    medical_term_error_rate: float | None = None
    extra_metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model_id": self.model_id,
            "task": self.task,
            "metric": self.metric,
            "value": round(float(self.value), 6),
            "n_items": int(self.n_items),
            "split": self.split,
            "notes": self.notes,
        }
        if self.medical_term_error_rate is not None:
            payload["medical_term_error_rate"] = round(float(self.medical_term_error_rate), 6)
        if self.extra_metrics:
            payload["extra_metrics"] = self.extra_metrics
        return payload

    def write(self, results_dir: str | Path) -> Path:
        out_dir = Path(results_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        safe_model = self.model_id.replace("/", "_").replace(" ", "_")
        safe_task = self.task.replace("/", "_").replace(" ", "_")
        out_path = out_dir / f"{safe_model}_{safe_task}.json"
        out_path.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")
        return out_path

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BenchmarkResult:
        validate_result_dict(data)
        return cls(
            model_id=str(data["model_id"]),
            task=str(data["task"]),
            metric=str(data["metric"]),
            value=float(data["value"]),
            n_items=int(data["n_items"]),
            split=str(data["split"]),
            notes=str(data["notes"]),
            medical_term_error_rate=(
                float(data["medical_term_error_rate"])
                if data.get("medical_term_error_rate") is not None
                else None
            ),
            extra_metrics=dict(data.get("extra_metrics") or {}),
        )


def validate_result_dict(data: dict[str, Any]) -> None:
    """Validate that a dictionary conforms to docs/contracts.md Contract 3."""
    missing = [k for k in REQUIRED_KEYS if k not in data]
    if missing:
        raise ValueError(f"Missing required Contract 3 keys: {missing}")
    if not isinstance(data["model_id"], str) or not data["model_id"].strip():
        raise ValueError("model_id must be a non-empty string")
    if not isinstance(data["task"], str) or not data["task"].strip():
        raise ValueError("task must be a non-empty string")
    if not isinstance(data["metric"], str) or not data["metric"].strip():
        raise ValueError("metric must be a non-empty string")
    if not isinstance(data["value"], (int, float)):
        raise TypeError("value must be numeric")
    if not isinstance(data["n_items"], int) or data["n_items"] < 0:
        raise ValueError("n_items must be a non-negative integer")
    if not isinstance(data["split"], str) or not data["split"].strip():
        raise ValueError("split must be a non-empty string")
    if not isinstance(data["notes"], str):
        raise TypeError("notes must be a string")
    if (
        "medical_term_error_rate" in data
        and data["medical_term_error_rate"] is not None
        and not isinstance(data["medical_term_error_rate"], (int, float))
    ):
        raise TypeError("medical_term_error_rate must be numeric when present")


def load_results_dir(results_dir: str | Path) -> list[BenchmarkResult]:
    """Load and validate all Contract 3 JSON files from a results directory."""
    root = Path(results_dir)
    if not root.exists():
        return []
    results: list[BenchmarkResult] = []
    for path in sorted(root.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        results.append(BenchmarkResult.from_dict(data))
    return results
