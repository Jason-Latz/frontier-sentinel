"""Deterministic clinical rules: signals (contract 1), follow-up question selection (WHO IDSR / CEBS
categories), a keyword fallback for symptoms, and answer safety. No model calls in here.

Generic syndromic rules only. Nothing here identifies, names or models a specific pathogen.
"""

from __future__ import annotations

import re
from typing import Any

# The five WHO IDSR / CEBS case-investigation categories (bench/src/frontier_bench/assets/followups_scenarios.json).
CATEGORIES = ("household_illness", "funerals", "sick_dead_animals", "travel", "health_facility_visits")

# Short spoken forms. The first three match the app's mock server so the demo reads the same.
QUESTIONS = {
    "household_illness": "Is anyone else sick at home?",
    "funerals": "Any funerals in the last 3 weeks?",
    "sick_dead_animals": "Any sick or dead animals nearby?",
    "travel": "Any travel outside the village, or visitors from other areas, in the last 3 weeks?",
    "health_facility_visits": "Has the patient been to a clinic, hospital or traditional healer recently?",
}

SIGNALS = ("out_of_protocol", "fever_rdt_negative_with_danger_sign", "treatment_failure",
           "household_cluster", "death", "animal_die_off")


def _rx(*words: str) -> re.Pattern[str]:
    return re.compile(r"\b(" + "|".join(words) + r")", re.IGNORECASE)


FEVER = _rx("fever", "febrile", "hot body", "high temperature", "temperature", "pyrexia", "chills")
BLEEDING = _rx("bleed", "blood", "bloody", "hemorrhag", "haemorrhag", "oozing", "bruis", "petechia",
               "vomiting blood", "hematemesis", "melena")
DIARRHEA = _rx("diarrh", "watery stool", "rice-water", "rice water", "loose stool", "frequent stool")
WATERY_DIARRHEA = _rx("watery", "rice-water", "rice water", "profuse")
RASH = _rx("rash", "spots", "blister", "vesic", "pustul", "lesion", "ulcer", "eschar", "papul")
SPREADING_RASH = _rx("rash", "spots", "blister", "vesic", "pustul", "papul")
VESICULAR = _rx("blister", "vesic", "pustul", "fluid-filled", "fluid filled")
RESP = _rx("cough", "breath", "breathing", "respirat", "pneumon", "chest indrawing", "spo2", "chest pain")
SEVERE_RESP = _rx("short(ness)? of breath", "rapid breathing", "fast breathing", "difficulty breathing",
                  "spo2", "chest indrawing", "respiratory distress", "cannot breathe")
JAUNDICE = _rx("jaundice", "yellow eyes", "yellow sclera", "yellow skin", "yellowing", "dark urine")
MENINGEAL = _rx("stiff neck", "neck stiff", "neck rigidity", "photophobia", "bulging fontanel")
PARALYSIS = _rx("paralys", "flaccid", "sudden weakness", "cannot move (his|her|the) (leg|arm)", "limp")
NEONATAL_SPASM = _rx("unable to suck", "jaw stiff", "spasm", "lockjaw")
DEATH = _rx("died", "dead", "death", "passed away", "deceased")
TREATMENT_FAILURE = _rx("not improv", "no better", "no improvement", "worse after", "returns worse",
                        "came back worse", "still sick after", "still has fever after", "did not respond",
                        "not respond", "failed treatment", "treatment failure", "despite treatment",
                        "after (taking|finishing|completing) (the )?(antimalarial|antibiotic|medicine|treatment)",
                        "took (the )?(antibiotics?|antimalarials?|medicines?|tablets|treatment).{0,40}(now|still)")
ANIMAL_DEATHS = _rx("dead (animals?|chickens?|goats?|rats?|bats?|monkeys?|cattle|cows?|pigs?|birds?)",
                    "(animals?|chickens?|goats?|rats?|livestock|cattle|cows?|pigs?|birds?|poultry) (are |were |have )?(dying|died|dead)",
                    "die-off", "die off")
ANIMAL_CONTACT = _rx("poultry", "livestock", "herder", "hunter", "bushmeat", "forest", "butcher", "slaughter",
                     "rodent", "bats?", "farmer", "cattle", "goats?")
EXPOSURE_DEATH = _rx("funeral", "burial", "washed the body", "corpse")

# IMCI general danger signs and other must-refer signs (WHO IMCI chart booklet, plain wording).
DANGER_SIGNS = {
    "unable to drink": _rx("unable to drink", "cannot drink", "can't drink", "not able to drink",
                           "not drinking", "unable to breastfeed", "cannot breastfeed", "unable to suck"),
    "vomits everything": _rx("vomits everything", "vomiting everything", "persistent vomiting"),
    "convulsions": _rx("convuls", "seizure", "fits"),
    "lethargic or unconscious": _rx("lethargic", "unconscious", "very sleepy", "not waking", "confus", "prostration",
                                    "cannot sit", "unable to sit"),
    "chest indrawing": _rx("chest indrawing"),
    "stiff neck": MENINGEAL,
    "bleeding": BLEEDING,
    "severe dehydration": _rx("sunken eyes", "skin pinch goes back very slowly", "weak pulse"),
}

SYMPTOM_WORDS = {
    "fever": FEVER, "vomiting": _rx("vomit"), "diarrhea": DIARRHEA, "cough": _rx("cough"),
    "rash": RASH, "headache": _rx("headache"), "bleeding": BLEEDING, "jaundice": JAUNDICE,
    "difficulty breathing": SEVERE_RESP, "weakness": _rx("weak"), "abdominal pain": _rx("abdominal pain", "stomach pain", "belly pain"),
    "stiff neck": MENINGEAL, "red eyes": _rx("red eyes"),
}


def _text(*parts: Any) -> str:
    out = []
    for p in parts:
        if isinstance(p, str):
            out.append(p)
        elif isinstance(p, (list, tuple)):
            out.extend(str(x) for x in p if x)
    return " . ".join(out)


_NEGATED = re.compile(r"\b(no|without|denies|negative for)\s+(\w+)(\s+(and|or)\s+\w+)?", re.IGNORECASE)
_STOOL_BLOOD = re.compile(r"blood(y)?\s+(and mucus\s+)?(in\s+)?(the\s+)?(stools?|diarrh\w*)|stools?\s+with\s+(visible\s+)?blood"
                          r"|bloody\s+(stools?|diarrh\w*)|blood and mucus", re.IGNORECASE)


def strip_negations(text: str) -> str:
    return _NEGATED.sub(" ", text or "")


def clinical_text(record: dict[str, Any]) -> str:
    return strip_negations(_text(record.get("symptoms"), record.get("danger_signs"), record.get("transcript")))


def keyword_symptoms(text: str) -> list[str]:
    text = strip_negations(text or "")
    out = [name for name, rx in SYMPTOM_WORDS.items() if rx.search(_STOOL_BLOOD.sub(" ", text))]
    if _STOOL_BLOOD.search(text):
        out.append("bloody diarrhea")
    return out


def keyword_danger_signs(text: str) -> list[str]:
    text = _STOOL_BLOOD.sub(" ", strip_negations(text or ""))
    return [name for name, rx in DANGER_SIGNS.items() if rx.search(text)]


def keyword_rdt(text: str) -> str | None:
    t = (text or "").lower()
    if not re.search(r"\b(rdt|rapid (diagnostic )?test|malaria test|test for malaria)", t):
        return None
    if re.search(r"negative|came back clear|no malaria", t):
        return "negative"
    if re.search(r"positive", t):
        return "positive"
    return None


def _has_fever(record: dict[str, Any], text: str) -> bool:
    return bool(FEVER.search(_text(record.get("symptoms"))) or FEVER.search(text))


def compute_signals(record: dict[str, Any], context: dict[str, Any] | None = None) -> list[str]:
    """Contract 1 `signals` from record fields plus per-record context facts gathered by follow-ups."""
    ctx = context or {}
    text = clinical_text(record)
    fever = _has_fever(record, text)
    rdt_negative = str(record.get("rdt_malaria") or "").lower() == "negative"
    danger = bool(record.get("danger_signs"))
    signals: set[str] = set()

    if fever and rdt_negative and danger:
        signals.add("fever_rdt_negative_with_danger_sign")
    if TREATMENT_FAILURE.search(text) or ctx.get("treatment_failure") is True:
        signals.add("treatment_failure")
    if ctx.get("others_sick_at_home") is True:
        signals.add("household_cluster")
    outcome = str(record.get("outcome") or "").lower()
    if outcome in {"died", "dead", "death", "deceased"} or ctx.get("patient_died") is True:
        signals.add("death")
    if record.get("animal_deaths_nearby") is True:
        signals.add("animal_die_off")

    # Outside the IMCI / malaria pathways a CHW can manage: bleeding signs, fever with jaundice,
    # RDT-negative fever with a danger sign, sudden flaccid weakness, or a death. Generic, never named.
    symptom_text = _text(record.get("symptoms"), record.get("danger_signs"))
    if ("fever_rdt_negative_with_danger_sign" in signals or BLEEDING.search(symptom_text)
            or (fever and JAUNDICE.search(text)) or PARALYSIS.search(symptom_text) or "death" in signals):
        signals.add("out_of_protocol")
    return [s for s in SIGNALS if s in signals]


def rule_categories(record: dict[str, Any], signals: list[str] | None = None) -> list[str]:
    """Which IDSR follow-up categories are relevant, per the rules in followups_scenarios.json."""
    text = clinical_text(record)
    signals = signals if signals is not None else compute_signals(record)
    fever = _has_fever(record, text)
    rdt_negative = str(record.get("rdt_malaria") or "").lower() == "negative"
    danger = bool(record.get("danger_signs")) or bool(keyword_danger_signs(text))
    diarrhea = bool(DIARRHEA.search(text))
    watery = diarrhea and bool(WATERY_DIARRHEA.search(text))
    bloody_diarrhea = diarrhea and bool(_STOOL_BLOOD.search(text))
    died = "death" in signals or bool(DEATH.search(text) and fever)
    jaundice = bool(JAUNDICE.search(text))
    non_stool_bleeding = bool(BLEEDING.search(_STOOL_BLOOD.sub(" ", text)))
    hemorrhagic = non_stool_bleeding and (fever or died)
    rdt_neg_severe = fever and rdt_negative and (danger or bool(re.search(r"vomit", text, re.IGNORECASE)) and not jaundice)
    rash_fever = fever and bool(SPREADING_RASH.search(text))
    vesicular_fever = fever and bool(VESICULAR.search(text))
    resp = bool(RESP.search(text))
    severe_resp = bool(SEVERE_RESP.search(text)) and (fever or resp)
    meningeal = bool(MENINGEAL.search(text))
    paralysis = bool(PARALYSIS.search(text))
    neonatal = bool(NEONATAL_SPASM.search(text))
    tx_fail = "treatment_failure" in signals
    funeral_exposure = bool(EXPOSURE_DEATH.search(text))
    animal_exposure = bool(ANIMAL_CONTACT.search(text)) or bool(ANIMAL_DEATHS.search(text))
    infectious = (fever or diarrhea or resp or jaundice or meningeal or paralysis or hemorrhagic or died
                  or bool(RASH.search(text) and fever))

    cats = set()
    if infectious:
        cats.add("household_illness")
    if hemorrhagic or rdt_neg_severe or died or tx_fail or funeral_exposure:
        cats.add("funerals")
    if (hemorrhagic or rdt_neg_severe or jaundice or died or vesicular_fever or (severe_resp and animal_exposure)
            or (fever and animal_exposure and RASH.search(text)) or ANIMAL_DEATHS.search(text)):
        cats.add("sick_dead_animals")
    if (hemorrhagic or watery or bloody_diarrhea or rash_fever or meningeal or severe_resp or jaundice
            or rdt_neg_severe or paralysis):
        cats.add("travel")
    if tx_fail or hemorrhagic or rdt_neg_severe or died or (rash_fever and resp) or severe_resp or paralysis or neonatal:
        cats.add("health_facility_visits")
    return [c for c in CATEGORIES if c in cats]


def category_of_question(question: str | None) -> str | None:
    q = (question or "").lower()
    for cat, text in QUESTIONS.items():
        if q.strip() == text.lower():
            return cat
    if re.search(r"funeral|burial|deceased|dead body", q):
        return "funerals"
    if re.search(r"animal|livestock|poultry|rodent|bat", q):
        return "sick_dead_animals"
    if re.search(r"travel|visitor|outside the village|trip", q):
        return "travel"
    if re.search(r"clinic|hospital|healer|health (centre|center|facility)", q):
        return "health_facility_visits"
    if re.search(r"anyone else|at home|household|family|compound|sick", q):
        return "household_illness"
    return None


# Never name or characterize specific pathogens in spoken guidance (project scope guardrail).
_PATHOGEN_NAMES = _rx("ebola", "marburg", "lassa", "crimean", "congo hemorrhagic", "rift valley", "yellow fever virus",
                      "anthrax", "plague", "mpox", "monkeypox", "smallpox", "nipah", "hantavirus", "h5n1",
                      "avian influenza", "bird flu", "coronavirus", "sars", "mers", "virus", "viral hemorrhagic",
                      "bioweapon", "pathogen")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")

SAFE_ANSWER = ("I could not fully process that report. If the patient cannot drink, vomits everything, has "
               "convulsions, is very sleepy, or is bleeding, refer to the health facility now. "
               "Please tell me the main symptoms again.")
REFER_SENTENCE = "These are danger signs, so refer the patient to the nearest health facility now."


def safe_answer_text(answer: Any, danger_signs: list[str] | None, max_sentences: int = 3) -> str:
    text = answer if isinstance(answer, str) else ""
    text = re.sub(r"\s+", " ", text.replace("\u2014", ", ").replace("\u2013", "-")).strip()
    sentences = [s for s in _SENTENCE.split(text) if s and not _PATHOGEN_NAMES.search(s)]
    sentences = sentences[:max_sentences]
    if not sentences:
        return SAFE_ANSWER if not danger_signs else REFER_SENTENCE + " Keep the patient drinking small sips if they can."
    out = " ".join(sentences)
    if danger_signs and not re.search(r"\b(refer|health (centre|center|facility)|hospital|clinic)", out, re.IGNORECASE):
        out = f"{out} {REFER_SENTENCE}"
    return out
