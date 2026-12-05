import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REPORT_M4A = ROOT / "app-ios/FrontierSentinel/Resources/synthetic_field_report.m4a"
FOLLOWUP_M4A = ROOT / "app-ios/FrontierSentinel/Resources/synthetic_followup_answer.m4a"
SCENARIOS = ROOT / "bench/src/frontier_bench/assets/followups_scenarios.json"

REPORT_TRANSCRIPT = ("Two year old girl, fever for three days, vomiting, bleeding gums. "
                     "Malaria rapid test is negative. She cannot drink.")

REPORT_JSON = {
    "answer_text": "This does not fit the usual malaria or childhood illness patterns. Bleeding gums with a "
                   "negative malaria test and not drinking are danger signs. Refer her to the health center now.",
    "patient": {"age_years": 2, "sex": "F"},
    "symptoms": ["fever", "vomiting", "bleeding gums"],
    "onset_days_ago": 3,
    "danger_signs": ["unable to drink"],
    "rdt_malaria": "negative",
    "events": [],
    "animal_deaths_nearby": None,
    "others_sick_at_home": None,
    "patient_died": None,
    "outcome": "referred",
    "follow_up_categories": ["household_illness", "funerals", "sick_dead_animals"],
}


class FakeModel:
    """Stands in for MedGemma 2 E4B. Records calls; replies are queued per call."""

    def __init__(self, transcripts=None, replies=None):
        self.transcripts = list(transcripts or [REPORT_TRANSCRIPT])
        self.replies = list(replies or [json.dumps(REPORT_JSON)])
        self.transcribe_calls = []
        self.prompts = []

    def transcribe(self, wav):
        self.transcribe_calls.append(wav)
        return self.transcripts.pop(0) if len(self.transcripts) > 1 else self.transcripts[0]

    def generate(self, prompt):
        self.prompts.append(prompt)
        r = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture
def fake_model():
    return FakeModel()


@pytest.fixture
def scenarios():
    return json.loads(SCENARIOS.read_text())
