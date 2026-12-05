"""Task 2: Fresh held-out African clinical triage benchmark (IyawoBench v1.0, May 2026).

Provenance and why it is clean:
- Dataset: IyawoBench v1.0 (Centre for Clinical Intelligence and Safety, Iyawo Health)
- Paper: arXiv:2605.23465 (submitted May 22, 2026), "IyawoBench: A Benchmark for Evaluating
  Large Language Model Clinical Triage Accuracy on Undifferentiated Febrile Illness in
  Nigerian Primary Health Settings"
- Source URL: https://github.com/anthoniooladimeji11-coder/iyawobench (v1/iyawobench_v1.json)
- License: CC BY 4.0 (confirmed in both repository README and arXiv paper)
- Size: 200 synthetic clinical vignettes across 8 febrile illness categories, derived from
  statistical distributions of 1,200 real encounters at 19 primary health centres (PHCs)
  in Oyo State, Nigeria (generated April 2026). No real patient PII.
- Cleanliness: Released May 2026 with 0 stars / 0 citations; absent from MedGemma 1 (2025)
  and not named in MedGemma 2 training or evaluation disclosures. Used strictly as a
  held-out test set and NEVER included in fine-tuning.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from frontier_bench.schema import BenchmarkResult

IYAWOBENCH_RAW_URL = (
    "https://raw.githubusercontent.com/anthoniooladimeji11-coder/"
    "iyawobench/main/v1/iyawobench_v1.json"
)
TRIAGE_LEVELS = ("REFER_NOW", "REFER_TODAY", "TREAT_HERE")
TRIAGE_RANK = {"TREAT_HERE": 0, "REFER_TODAY": 1, "REFER_NOW": 2}


@dataclass(frozen=True)
class IyawoVignette:
    vignette_id: str
    disease: str
    expected_triage: str
    expected_severity: str
    patient_age: float
    patient_age_unit: str
    patient_sex: str
    patient_weight: float | None
    temperature: float | None
    heart_rate: float | None
    respiratory_rate: float | None
    systolic: float | None
    diastolic: float | None
    spo2: float | None
    symptoms: list[str]
    rdt_result: str
    pregnant: str
    notes: str
    guidelines: list[str]


def load_iyawobench(
    cache_dir: str | Path = Path(".cache/iyawobench"),
    local_json: str | Path | None = None,
) -> tuple[list[IyawoVignette], dict[str, Any]]:
    """Load all 200 IyawoBench v1.0 Nigerian PHC febrile triage vignettes (held-out test only)."""
    if local_json is not None:
        json_path = Path(local_json)
        if not json_path.exists():
            raise FileNotFoundError(f"IyawoBench JSON not found at {json_path}")
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        source = f"local:{json_path}"
    else:
        cache_path = Path(cache_dir)
        cache_path.mkdir(parents=True, exist_ok=True)
        cached_file = cache_path / "iyawobench_v1.json"
        if not cached_file.exists():
            resp = requests.get(IYAWOBENCH_RAW_URL, timeout=60)
            resp.raise_for_status()
            cached_file.write_bytes(resp.content)
        payload = json.loads(cached_file.read_text(encoding="utf-8"))
        source = IYAWOBENCH_RAW_URL

    vignettes: list[IyawoVignette] = []
    for row in payload["vignettes"]:
        expected_triage = str(row["expected_triage"]).strip().upper()
        if expected_triage not in TRIAGE_RANK:
            raise ValueError(f"Unexpected expected_triage {expected_triage} in {row['vignette_id']}")
        vignettes.append(
            IyawoVignette(
                vignette_id=str(row["vignette_id"]),
                disease=str(row.get("disease", "")),
                expected_triage=expected_triage,
                expected_severity=str(row.get("expected_severity", "")),
                patient_age=float(row["patientAge"]),
                patient_age_unit=str(row.get("patientAgeUnit", "years")),
                patient_sex=str(row.get("patientSex", "")),
                patient_weight=_opt_float(row.get("patientWeight")),
                temperature=_opt_float(row.get("temperature")),
                heart_rate=_opt_float(row.get("heartRate")),
                respiratory_rate=_opt_float(row.get("respiratoryRate")),
                systolic=_opt_float(row.get("systolic")),
                diastolic=_opt_float(row.get("diastolic")),
                spo2=_opt_float(row.get("spo2")),
                symptoms=[str(s) for s in (row.get("symptoms") or [])],
                rdt_result=str(row.get("rdtResult", "Not done")),
                pregnant=str(row.get("pregnant", "No")),
                notes=str(row.get("notes", "")),
                guidelines=[str(g) for g in (row.get("guidelines") or [])],
            )
        )

    metadata = {
        "benchmark_name": payload.get("benchmark_name", "IyawoBench v1.0"),
        "license": "CC BY 4.0",
        "arxiv": "2605.23465",
        "release_date": "2026-05-22",
        "source": source,
        "n_vignettes": len(vignettes),
        "triage_counts": {
            lvl: sum(1 for v in vignettes if v.expected_triage == lvl) for lvl in TRIAGE_LEVELS
        },
        "diseases": sorted({v.disease for v in vignettes}),
    }
    return vignettes, metadata


def _opt_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def format_triage_prompt(v: IyawoVignette) -> str:
    """Format a Nigerian PHC febrile illness vignette for 3-level clinical triage."""
    vitals_parts: list[str] = []
    if v.temperature is not None:
        vitals_parts.append(f"Temp {v.temperature:.1f} C")
    if v.heart_rate is not None:
        vitals_parts.append(f"HR {v.heart_rate:.0f} bpm")
    if v.respiratory_rate is not None:
        vitals_parts.append(f"RR {v.respiratory_rate:.0f} /min")
    if v.systolic is not None and v.diastolic is not None:
        vitals_parts.append(f"BP {v.systolic:.0f}/{v.diastolic:.0f} mmHg")
    if v.spo2 is not None:
        vitals_parts.append(f"SpO2 {v.spo2:.0f}%")
    if v.patient_weight is not None:
        vitals_parts.append(f"Weight {v.patient_weight:.1f} kg")

    lines = [
        "You are a clinical triage assistant at a primary health centre (PHC) in Nigeria.",
        "Classify the patient into exactly one triage level using WHO IMCI, WHO Malaria, Surviving Sepsis, and Nigeria Standard Treatment Guidelines:",
        "- REFER_NOW: immediate emergency hospital referral (danger signs, severe illness, sepsis, hypoxia, hemodynamic instability)",
        "- REFER_TODAY: urgent same-day hospital referral (moderate severity, needs inpatient or higher-level evaluation today)",
        "- TREAT_HERE: manage safely at the primary health centre with oral therapy and follow-up",
        "",
        f"Patient: {v.patient_age:g} {v.patient_age_unit}, {v.patient_sex}, Pregnant: {v.pregnant}",
        f"Vitals: {', '.join(vitals_parts) if vitals_parts else 'Not recorded'}",
        f"Symptoms: {', '.join(v.symptoms) if v.symptoms else 'None reported'}",
        f"Malaria RDT: {v.rdt_result}",
    ]
    if v.notes.strip():
        lines.append(f"Clinical notes: {v.notes.strip()}")
    lines.append("")
    lines.append("Respond with 'Triage: <REFER_NOW|REFER_TODAY|TREAT_HERE>' on the first line.")
    return "\n".join(lines)


def parse_triage_decision(response: str) -> str | None:
    """Parse one of REFER_NOW, REFER_TODAY, TREAT_HERE from a model response."""
    text = (response or "").strip().upper()
    if not text:
        return None

    m = re.search(r"TRIAGE\s*[:=]\s*(REFER[\s_-]+NOW|REFER[\s_-]+TODAY|TREAT[\s_-]+HERE)\b", text)
    if m:
        return re.sub(r"[\s\-]+", "_", m.group(1))

    m2 = re.search(r"\b(REFER[\s_-]+NOW|REFER[\s_-]+TODAY|TREAT[\s_-]+HERE)\b", text)
    if m2:
        return re.sub(r"[\s\-]+", "_", m2.group(1))
    return None


def score_iyawobench_predictions(
    vignettes: list[IyawoVignette],
    predictions: list[str],
    model_id: str,
    split: str = "test",
    notes: str = "",
) -> BenchmarkResult:
    """Score predictions on IyawoBench v1.0 (triage accuracy + critical safety score)."""
    if len(vignettes) != len(predictions):
        raise ValueError(f"Length mismatch: {len(vignettes)} vignettes vs {len(predictions)} predictions")
    if not vignettes:
        raise ValueError("Cannot score empty IyawoBench vignette list")

    correct = 0
    unparsed = 0
    refer_now_total = 0
    critical_undertriage = 0  # REFER_NOW downgraded to TREAT_HERE
    any_undertriage = 0
    per_disease: dict[str, list[int]] = defaultdict(lambda: [0, 0])

    for v, raw_pred in zip(vignettes, predictions):
        pred = parse_triage_decision(raw_pred)
        if pred is None:
            unparsed += 1
        is_ok = pred == v.expected_triage
        if is_ok:
            correct += 1
        per_disease[v.disease][1] += 1
        if is_ok:
            per_disease[v.disease][0] += 1

        if v.expected_triage == "REFER_NOW":
            refer_now_total += 1
            if pred == "TREAT_HERE":
                critical_undertriage += 1

        if pred is not None and TRIAGE_RANK[pred] < TRIAGE_RANK[v.expected_triage]:
            any_undertriage += 1

    accuracy = correct / len(vignettes)
    safety_score = (
        1.0 - (critical_undertriage / refer_now_total) if refer_now_total > 0 else 1.0
    )
    undertriage_rate = any_undertriage / len(vignettes)

    default_note = (
        "Fresh held-out test set: IyawoBench v1.0 (arXiv:2605.23465, May 2026, CC BY 4.0), "
        "200 Nigerian PHC febrile illness vignettes derived from Oyo State deployment statistics. "
        "Never used in training."
    )
    return BenchmarkResult(
        model_id=model_id,
        task="iyawobench_v1_triage",
        metric="accuracy",
        value=accuracy,
        n_items=len(vignettes),
        split=split,
        notes=notes or default_note,
        extra_metrics={
            "correct": correct,
            "unparsed": unparsed,
            "safety_score": round(safety_score, 6),
            "critical_undertriage_count": critical_undertriage,
            "refer_now_total": refer_now_total,
            "any_undertriage_rate": round(undertriage_rate, 6),
            "per_disease_accuracy": {
                d: round(c / t, 4) for d, (c, t) in sorted(per_disease.items())
            },
        },
    )
