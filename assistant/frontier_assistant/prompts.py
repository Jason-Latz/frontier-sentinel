"""Prompts for the two MedGemma 2 E4B calls per request: transcribe, then answer + extract as strict JSON."""

from __future__ import annotations

import json
from typing import Any

TRANSCRIBE_PROMPT = (
    "Transcribe this African-accented medical field report from a community health worker verbatim in English. "
    "Output only the spoken words without speaker labels or commentary."
)

# From bench/modal_scripts/sentinel_overnight.py.
FIXER_PROMPT = (
    "A speech recognizer produced this draft transcript of the audio:\n\"{draft}\"\n"
    "Listen to the audio and output the corrected verbatim transcript in English. "
    "Fix misheard words, especially medical terms, drug names and names. Output only the transcript."
)

_SCHEMA = {
    "answer_text": "2 to 3 short spoken sentences of guidance for the health worker",
    "patient": {"age_years": "number or null", "sex": "F, M or null"},
    "symptoms": ["short lowercase symptom phrases"],
    "onset_days_ago": "integer or null",
    "danger_signs": ["WHO IMCI danger signs present, short lowercase phrases"],
    "rdt_malaria": "positive, negative, not_done or null",
    "events": [{"type": "funeral, market, gathering or travel", "days_ago": "integer or null", "village": "name or null"}],
    "animal_deaths_nearby": "true, false or null",
    "others_sick_at_home": "true, false or null",
    "patient_died": "true, false or null",
    "outcome": "referred, treated_at_home, advised, died or null",
    "follow_up_categories": ["zero or more of: household_illness, funerals, sick_dead_animals, travel, health_facility_visits"],
}

_RULES = """You are a clinical decision support assistant for community health workers in sub-Saharan Africa.
Follow WHO IMCI and WHO IDSR guidance. Rules for answer_text:
- 2 to 3 short sentences that will be spoken aloud. Plain words. No lists, no markdown.
- If any danger sign is present (unable to drink or breastfeed, vomits everything, convulsions, lethargic or
  unconscious, chest indrawing, stiff neck, bleeding, severe dehydration), say to refer to the health facility now.
- If the picture does not fit common childhood illness or malaria patterns, say so plainly.
- Never name or guess a specific pathogen or disease of outbreak concern. Describe signs, not causes.
- Do not invent facts that were not reported. Use null or [] when unknown.
Pick follow_up_categories only when relevant (WHO IDSR case investigation): household_illness for any
infectious or unexplained severe illness; funerals for bleeding signs, RDT-negative fever with danger signs or
unexplained death; sick_dead_animals for bleeding signs, unexplained severe fever, jaundice or rural animal
contact; travel for epidemic-prone syndromes; health_facility_visits for treatment failure or severe illness.
Injuries, chronic and routine visits get none.
Reply with one JSON object only, no other text, with exactly these keys:"""


def consult_prompt(transcript: str, reporter_village: str | None) -> str:
    where = f" The health worker is in {reporter_village}." if reporter_village else ""
    return (
        f"{_RULES}\n{json.dumps(_SCHEMA, indent=1)}\n\n"
        f"Field report from the health worker.{where}\n\"\"\"{transcript.strip()}\"\"\"\nJSON:"
    )


def followup_prompt(question: str, answer: str, record: dict[str, Any]) -> str:
    summary = {k: record.get(k) for k in ("patient", "symptoms", "danger_signs", "rdt_malaria", "events",
                                           "animal_deaths_nearby", "outcome")}
    return (
        f"{_RULES}\n{json.dumps(_SCHEMA, indent=1)}\n\n"
        "This is the health worker's answer to a follow-up question about an existing case.\n"
        f"Existing case: {json.dumps(summary, ensure_ascii=False)}\n"
        f"Question asked: {question}\nAnswer given: \"\"\"{answer.strip()}\"\"\"\n"
        "Fill only what the answer adds (new symptoms, events, animal deaths, others sick at home, a death); use "
        "null or [] for everything else. answer_text: 1 or 2 short sentences acknowledging what this means for "
        "the case and what to do.\nJSON:"
    )
