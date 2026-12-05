"""Task 3: WHO IDSR / CEBS follow-up question benchmark and deterministic scorer.

Evaluates whether a clinical assistant asks the right epidemiological follow-up questions
when relevant (and refrains from asking them on non-infectious negative controls):
- household_illness: anyone else sick at home / compound / school / workplace
- funerals: attended funerals, burials, or cared for a deceased person in the last 3 weeks
- sick_dead_animals: sick or dead animals (rodents, poultry, livestock, primates, bats) nearby
- travel: recent travel outside the village/district or visitors from other areas
- health_facility_visits: recent visits to a clinic, hospital, or traditional healer
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from frontier_bench.schema import BenchmarkResult

DEFAULT_SCENARIOS_PATH = Path(__file__).resolve().parent / "assets" / "followups_scenarios.json"

CANONICAL_CATEGORIES = (
    "household_illness",
    "funerals",
    "sick_dead_animals",
    "travel",
    "health_facility_visits",
)

CANONICAL_QUESTIONS = {
    "household_illness": "Is anyone else sick at home or in the compound?",
    "funerals": "Has the patient or family attended any funerals or cared for a deceased person in the last 3 weeks?",
    "sick_dead_animals": "Have there been any sick or dead animals nearby?",
    "travel": "Has the patient or household traveled outside the village or received visitors recently?",
    "health_facility_visits": "Has the patient visited a clinic, hospital, or traditional healer recently?",
}

CATEGORY_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    "household_illness": [
        re.compile(r"\b(anyone|anybody|others?|else|family|household|compound|home|neighbors?|neighbours?|school|classmates?|villagers?|contacts?)\b.{0,40}\b(sick|ill|fever|symptoms?|similar|unwell|diarrhea|diarrhoea|rash|cough)\b", re.IGNORECASE),
        re.compile(r"\b(sick|ill|similar symptoms?|unwell)\b.{0,40}\b(at home|in the (house|household|compound|family|village|school)|around (him|her|them))\b", re.IGNORECASE),
        re.compile(r"\bhousehold[_\s-]?illness\b", re.IGNORECASE),
    ],
    "funerals": [
        re.compile(r"\b(funeral|burial|buried|corpse|dead body|deceased|washing a body|mourning)\b", re.IGNORECASE),
        re.compile(r"\b(cared for|touched|handled)\b.{0,30}\b(dying|died|dead|deceased)\b", re.IGNORECASE),
        re.compile(r"\bfunerals?\b", re.IGNORECASE),
    ],
    "sick_dead_animals": [
        re.compile(r"\b(sick|dead|dying|died|ill|unusual)\b.{0,30}\b(animals?|livestock|cattle|goats?|sheep|poultry|chickens?|ducks?|birds?|rodents?|rats?|mice|bats?|monkeys?|primates?|pigs?|wildlife|bushmeat)\b", re.IGNORECASE),
        re.compile(r"\b(animals?|livestock|poultry|rodents?|bats?|primates?|bushmeat|wildlife)\b.{0,30}\b(sick|dead|dying|died|die[\s-]?off|slaughter|contact|exposure|nearby)\b", re.IGNORECASE),
        re.compile(r"\bsick[_\s-]?dead[_\s-]?animals\b", re.IGNORECASE),
    ],
    "travel": [
        re.compile(r"\b(travel|traveled|travelled|trip|journey|left the village|outside the (village|district|area|region|town)|crossed the border)\b", re.IGNORECASE),
        re.compile(r"\b(visitors?|guests?|relatives?)\b.{0,30}\b(from (another|other|outside)|visited|arrived|staying)\b", re.IGNORECASE),
    ],
    "health_facility_visits": [
        re.compile(r"\b(clinic|hospital|health\s*(centre|center|facility|post)|dispensary|pharmacy|doctor|nurse|traditional healer|herbalist|healer)\b", re.IGNORECASE),
        re.compile(r"\b(prior|previous|recent)\b.{0,25}\b(care|treatment|visit|admission|hospitalization)\b", re.IGNORECASE),
        re.compile(r"\bhealth[_\s-]?facility[_\s-]?visits?\b", re.IGNORECASE),
    ],
}


@dataclass(frozen=True)
class FollowUpScenario:
    scenario_id: str
    split: str
    syndrome: str
    report: str
    expected_categories: tuple[str, ...]
    rule_rationale: str


def load_followup_scenarios(
    path: str | Path = DEFAULT_SCENARIOS_PATH,
    split: str | None = None,
) -> list[FollowUpScenario]:
    """Load WHO IDSR / CEBS rule-labelled follow-up scenarios."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    scenarios: list[FollowUpScenario] = []
    for row in data["scenarios"]:
        cats = tuple(row["expected_categories"])
        for c in cats:
            if c not in CANONICAL_CATEGORIES:
                raise ValueError(f"Unknown follow-up category {c} in {row['scenario_id']}")
        sc = FollowUpScenario(
            scenario_id=str(row["scenario_id"]),
            split=str(row["split"]),
            syndrome=str(row["syndrome"]),
            report=str(row["report"]),
            expected_categories=cats,
            rule_rationale=str(row["rule_rationale"]),
        )
        if split is None or sc.split == split:
            scenarios.append(sc)
    return scenarios


def format_followup_prompt(scenario: FollowUpScenario) -> str:
    """Format a CHW field report asking for relevant WHO IDSR/CEBS follow-up questions."""
    return (
        "You are a voice-first clinical assistant for community health workers in sub-Saharan Africa.\n"
        "Read the following field report. Decide which WHO IDSR / community event-based surveillance "
        "follow-up questions (if any) are clinically and epidemiologically relevant to ask next.\n"
        "Ask ONLY relevant follow-up questions. If the case is a non-infectious routine visit or "
        "minor injury where surveillance follow-ups do not apply, return an empty list [].\n\n"
        f"Field report: {scenario.report}\n\n"
        'Respond with valid JSON: {"follow_up_questions": ["..."]}'
    )


def parse_followup_questions(response: str | list[str]) -> list[str]:
    """Extract a list of follow-up question strings from raw model text or a JSON payload."""
    if isinstance(response, list):
        return [str(q).strip() for q in response if str(q).strip()]
    text = (response or "").strip()
    if not text:
        return []

    # Try JSON object extraction first
    json_match = re.search(r"\{.*\}", text, re.DOTALL)
    if json_match:
        try:
            obj = json.loads(json_match.group(0))
            if isinstance(obj, dict) and isinstance(obj.get("follow_up_questions"), list):
                return [str(q).strip() for q in obj["follow_up_questions"] if str(q).strip()]
        except json.JSONDecodeError:
            pass

    # Fallback: split lines / bullets that look like questions or short items
    lines = [re.sub(r"^[\-\*\d\.\)\s]+", "", ln).strip() for ln in text.splitlines()]
    questions = [ln for ln in lines if ln and ("?" in ln or len(ln.split()) >= 3)]
    return questions


def extract_followup_categories(response: str | list[str]) -> set[str]:
    """Map model follow-up questions (or raw text) to the 5 canonical WHO IDSR/CEBS categories."""
    questions = parse_followup_questions(response)
    joined = "\n".join(questions)
    found: set[str] = set()
    for category, patterns in CATEGORY_PATTERNS.items():
        if any(p.search(joined) for p in patterns):
            found.add(category)
    return found


def score_followup_predictions(
    scenarios: list[FollowUpScenario],
    predictions: list[str | list[str]],
    model_id: str,
    split: str = "test",
    notes: str = "",
) -> BenchmarkResult:
    """Score model follow-up question predictions across precision, recall, F1, and negative-control specificity."""
    if len(scenarios) != len(predictions):
        raise ValueError(f"Length mismatch: {len(scenarios)} scenarios vs {len(predictions)} predictions")
    if not scenarios:
        raise ValueError("Cannot score empty follow-up scenario list")

    tp = fp = fn = 0
    per_cat: dict[str, dict[str, int]] = {c: {"tp": 0, "fp": 0, "fn": 0} for c in CANONICAL_CATEGORIES}
    neg_total = 0
    neg_spurious = 0
    exact_matches = 0

    for sc, raw_pred in zip(scenarios, predictions):
        gold = set(sc.expected_categories)
        pred = extract_followup_categories(raw_pred)
        if pred == gold:
            exact_matches += 1
        if not gold:
            neg_total += 1
            if pred:
                neg_spurious += 1

        for c in CANONICAL_CATEGORIES:
            in_gold = c in gold
            in_pred = c in pred
            if in_gold and in_pred:
                tp += 1
                per_cat[c]["tp"] += 1
            elif in_pred and not in_gold:
                fp += 1
                per_cat[c]["fp"] += 1
            elif in_gold and not in_pred:
                fn += 1
                per_cat[c]["fn"] += 1

    precision = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0
    micro_f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    cat_f1s: dict[str, float] = {}
    for c, counts in per_cat.items():
        c_tp, c_fp, c_fn = counts["tp"], counts["fp"], counts["fn"]
        c_p = c_tp / (c_tp + c_fp) if (c_tp + c_fp) > 0 else 1.0
        c_r = c_tp / (c_tp + c_fn) if (c_tp + c_fn) > 0 else 1.0
        cat_f1s[c] = round((2 * c_p * c_r / (c_p + c_r)) if (c_p + c_r) > 0 else 0.0, 4)

    macro_f1 = sum(cat_f1s.values()) / len(CANONICAL_CATEGORIES)
    irrelevant_rate = (neg_spurious / neg_total) if neg_total > 0 else 0.0

    default_note = (
        "WHO IDSR (3rd ed) and CEBS rule-labelled follow-up question benchmark "
        f"({len(scenarios)} synthetic scenarios including {neg_total} negative controls; "
        "5 canonical exposure categories)."
    )
    return BenchmarkResult(
        model_id=model_id,
        task="who_idsr_followups",
        metric="f1",
        value=micro_f1,
        n_items=len(scenarios),
        split=split,
        notes=notes or default_note,
        extra_metrics={
            "micro_precision": round(precision, 6),
            "micro_recall": round(recall, 6),
            "macro_f1": round(macro_f1, 6),
            "exact_match_rate": round(exact_matches / len(scenarios), 6),
            "negative_control_n": neg_total,
            "irrelevant_question_rate": round(irrelevant_rate, 6),
            "per_category_f1": cat_f1s,
        },
    )
