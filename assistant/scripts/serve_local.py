"""Run the real /consult API locally with a rule-based stand-in for MedGemma (no GPU, no Modal).

  cd assistant && uv run python scripts/serve_local.py           # http://0.0.0.0:8090/consult
  DASHBOARD_URL=http://localhost:8000 uv run python scripts/serve_local.py

The stand-in returns a fixed synthetic transcript for audio and keyword-extracted fields, so the iPhone app,
dashboard forwarding and follow-up updates can be exercised end to end before the GPU endpoint is up.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import uvicorn  # noqa: E402

from frontier_assistant import clinical  # noqa: E402
from frontier_assistant.api import create_app  # noqa: E402
from frontier_assistant.dashboard import make_forwarder  # noqa: E402
from frontier_assistant.pipeline import Assistant  # noqa: E402

SYNTHETIC_REPORT = ("Two year old girl, fever for three days, vomiting, bleeding gums. "
                    "Malaria rapid test is negative. She cannot drink.")


class RuleModel:
    def __init__(self):
        self.n = 0

    def transcribe(self, wav):
        self.n += 1
        return SYNTHETIC_REPORT if self.n == 1 else "Yes, her older brother started with fever yesterday."

    def generate(self, prompt):
        report = prompt.rsplit('"""', 2)[-2] if '"""' in prompt else prompt
        return json.dumps({
            "answer_text": "Local stand-in model. Check the danger signs and refer if any are present.",
            "symptoms": clinical.keyword_symptoms(report),
            "danger_signs": clinical.keyword_danger_signs(report),
            "rdt_malaria": clinical.keyword_rdt(report),
        })


if __name__ == "__main__":
    assistant = Assistant(RuleModel(), {}, model_id="local-rule-stand-in", forward=make_forwarder())
    app = create_app(lambda: assistant, info=lambda: {"model_id": "local-rule-stand-in"})
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8090")))
