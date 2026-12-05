"""The /consult pipeline: audio -> transcript -> one JSON call -> case record + spoken answer + follow-ups.

The model is anything with `transcribe(wav_16k) -> str` and `generate(prompt) -> str`, so tests mock it.
`store` is any mutable mapping (a modal.Dict in production, a dict in tests).
"""

from __future__ import annotations

import logging
import math
import re
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, MutableMapping, Protocol

from . import audio as audio_mod
from . import clinical
from .jsonfix import parse_model_json
from .prompts import consult_prompt, followup_prompt
from .timing import stage

log = logging.getLogger("frontier_assistant")

STOCK_MODEL_ID = "medgemma-2-e4b-stock"
TUNED_MODEL_ID = "medgemma-2-e4b-tuned"

NO_INPUT_ANSWER = "I did not hear a report. Hold the button and describe the patient's age, symptoms and how many days they have been sick."
FOLLOWUP_THANKS = "Thank you, I added that to the record."
ACK = {
    "household_cluster": "Another sick person in the same home makes this a household cluster, so I flagged it for the district team. Refer them too and keep the sick apart from others.",
    "funeral": "Contact with a body at a funeral is an important exposure. I added the funeral to the record so the district can trace who else attended.",
    "animal_die_off": "Sick or dead animals nearby are important. I flagged this for the district team, and nobody should touch or eat those animals.",
    "death": "I am sorry. I recorded the death, and the district team needs to know today. Do not wash or touch the body without gloves.",
}


class Model(Protocol):
    def transcribe(self, wav_16k: Any) -> str: ...
    def generate(self, prompt: str) -> str: ...


class RecordSyncError(Exception):
    pass


def _metadata_string(value: Any) -> str | None:
    return (value.strip() or None) if isinstance(value, str) else None


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _str_list(v: Any) -> list[str]:
    if isinstance(v, str):
        v = [p for p in re.split(r"[;,]", v)]
    if not isinstance(v, list):
        return []
    out: list[str] = []
    for x in v:
        if isinstance(x, (str, int, float)) and str(x).strip():
            s = str(x).strip().lower().rstrip(".")
            if s not in out and s not in {"none", "null", "unknown", "n/a"}:
                out.append(s)
    return out


def _union(a: list[str], b: list[str]) -> list[str]:
    out = list(a)
    for x in b:
        if x not in out:
            out.append(x)
    return out


def _int(v: Any) -> int | None:
    try:
        if v is None or isinstance(v, bool):
            return None
        return int(round(float(v)))
    except (TypeError, ValueError):
        return None


def _num(v: Any) -> float | int | None:
    try:
        if v is None or isinstance(v, bool):
            return None
        f = float(v)
        return int(f) if f.is_integer() else round(f, 2)
    except (TypeError, ValueError):
        m = re.search(r"\d+(\.\d+)?", str(v))
        return _num(m.group(0)) if m else None


def _bool(v: Any) -> bool | None:
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        s = v.strip().lower()
        if s in {"true", "yes", "y"}:
            return True
        if s in {"false", "no", "n"}:
            return False
    return None


def _sex(v: Any) -> str | None:
    s = str(v or "").strip().lower()
    if s in {"f", "female", "girl", "woman"}:
        return "F"
    if s in {"m", "male", "boy", "man"}:
        return "M"
    return None


def _rdt(v: Any) -> str | None:
    s = str(v or "").strip().lower().replace(" ", "_")
    if s in {"positive", "negative", "not_done"}:
        return s
    if s in {"pos", "+"}:
        return "positive"
    if s in {"neg", "-"}:
        return "negative"
    return None


OUTCOMES = {"referred", "treated_at_home", "advised", "died"}


def _outcome(v: Any) -> str | None:
    s = str(v or "").strip().lower().replace(" ", "_")
    if s in {"dead", "death", "deceased"}:
        return "died"
    return s if s in OUTCOMES else None


def _events(v: Any, default_village: str | None, today: date) -> list[dict[str, Any]]:
    if not isinstance(v, list):
        return []
    out = []
    for e in v:
        if not isinstance(e, dict):
            continue
        etype = str(e.get("type") or "").strip().lower()
        if not etype or etype in {"null", "none"}:
            continue
        ev: dict[str, Any] = {"type": etype}
        days = _int(e.get("days_ago"))
        if days is not None and 0 <= days <= 365:
            ev["date"] = (today - timedelta(days=days)).isoformat()
        elif isinstance(e.get("date"), str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", e["date"]):
            ev["date"] = e["date"]
        village = e.get("village") if isinstance(e.get("village"), str) and e.get("village").strip() else default_village
        if village and str(village).lower() not in {"null", "none"}:
            ev["village"] = village
        out.append(ev)
    return out


def yes_no(answer: str) -> bool | None:
    a = (answer or "").strip().lower()
    if re.match(r"^(no|nope|none|nobody|no one|not that i know|they are fine|all fine)\b", a):
        return False
    if re.match(r"^(yes|yeah|yep|yes,|true|there (was|were|is|are))\b", a):
        return True
    return None


class Assistant:
    def __init__(self, model: Model, store: MutableMapping[str, Any], *, model_id: str = STOCK_MODEL_ID,
                 forward: Callable[[dict[str, Any]], Any] | None = None,
                 audio_saver: Callable[[bytes, str, str], str | None] | None = None,
                 correct_transcript: Callable[[Any], str] | None = None,
                 record_sync_model_id: str | None = None, fix_consult_audio: bool = False,
                 max_follow_ups: int = 3, today: Callable[[], date] | None = None):
        self.model = model
        self.store = store
        self.model_id = model_id
        self.forward = forward or (lambda record: None)
        self.audio_saver = audio_saver
        self.correct_transcript = correct_transcript
        self.record_sync_model_id = record_sync_model_id or model_id
        self.fix_consult_audio = fix_consult_audio and correct_transcript is not None
        self.max_follow_ups = max_follow_ups
        self.today = today or (lambda: datetime.now(timezone.utc).date())

    # ---------- entry point ----------

    def consult(self, fields: dict[str, str | None], audio_bytes: bytes | None = None,
                audio_filename: str | None = None) -> dict[str, Any]:
        """Never raises. Returns a contract 2 response dict."""
        try:
            return self._consult(fields, audio_bytes, audio_filename)
        except Exception:  # noqa: BLE001
            log.exception("consult failed; returning safe answer")
            return self._safe_response(fields, transcript=fields.get("text") or "")

    def _consult(self, fields, audio_bytes, audio_filename) -> dict[str, Any]:
        text = (fields.get("text") or "").strip()
        transcript = ""
        if audio_bytes:
            try:
                first_report = not (fields.get("record_id") or "").strip() and not (fields.get("question") or "").strip()
                transcript = self._transcribe(audio_bytes, fix=first_report)
            except audio_mod.AudioError as e:
                log.warning("audio decode failed: %s", e)
            except Exception:  # noqa: BLE001
                log.exception("transcription failed")
        if not transcript:
            transcript = text
        if not transcript:
            return {"transcript": "", "answer_text": NO_INPUT_ANSWER, "answer_audio_url": "",
                    "follow_up_questions": [], "record": None}

        record_id = (fields.get("record_id") or "").strip() or None
        question = (fields.get("question") or "").strip() or None
        entry = self._get(record_id) if record_id else None
        if entry is not None and question:
            return self._follow_up(entry, question, transcript, audio_bytes, audio_filename)
        if entry is not None and not question:
            question = "Additional information"
            return self._follow_up(entry, question, transcript, audio_bytes, audio_filename)
        return self._new_case(fields, transcript, audio_bytes, audio_filename, record_id, question,
                              draft=_metadata_string(getattr(transcript, "draft", None)))

    def sync_record(self, source: dict[str, Any], audio_bytes: bytes | None) -> dict[str, Any]:
        """Rebuild a phone-generated case from audio without persisting the upload."""
        record_id = _metadata_string(source.get("record_id"))
        if not record_id or not audio_bytes:
            raise RecordSyncError("record sync requires record.record_id and an audio upload")
        if self.correct_transcript is None:
            raise RecordSyncError("record accuracy pass is unavailable")
        try:
            with stage("decode"):
                wav = audio_mod.decode_to_16k_mono(audio_bytes)
            corrected = self.correct_transcript(wav)
            transcript = corrected.strip()
            draft = _metadata_string(getattr(corrected, "draft", None))
        except Exception:  # noqa: BLE001
            log.exception("record transcript correction failed")
            raise RecordSyncError("record transcript correction failed") from None
        if not transcript:
            raise RecordSyncError("record transcript correction returned no text")
        village = source.get("village")
        fields = {
            "reporter_id": _metadata_string(source.get("reporter_id")),
            "village": _metadata_string(village.get("name")) if isinstance(village, dict) else None,
        }
        return self._new_case(fields, transcript, None, None, record_id, None, source=source, draft=draft)

    # ---------- steps ----------

    def _transcribe(self, audio_bytes: bytes, fix: bool = False) -> str:
        with stage("decode"):
            wav = audio_mod.decode_to_16k_mono(audio_bytes)
        if fix and self.fix_consult_audio:
            try:
                corrected = self.correct_transcript(wav)
                if corrected.strip():
                    return corrected
            except Exception:  # noqa: BLE001
                log.exception("record accuracy pass failed on consult audio; using MedGemma alone")
        with stage("transcribe"):
            parts = [self.model.transcribe(c) for c in audio_mod.chunk(wav)]
        return re.sub(r"\s+", " ", " ".join(p.strip() for p in parts if p and p.strip())).strip()

    def _ask_model(self, prompt: str) -> dict[str, Any] | None:
        with stage("extraction"):
            return self._generate_json(prompt)

    def _generate_json(self, prompt: str) -> dict[str, Any] | None:
        try:
            raw = self.model.generate(prompt)
        except Exception:  # noqa: BLE001
            log.exception("model generate failed")
            return None
        parsed = parse_model_json(raw)
        if parsed is None:
            log.warning("model returned unparseable JSON: %r", (raw or "")[:300])
        return parsed

    def _new_case(self, fields, transcript, audio_bytes, audio_filename, record_id, question, *,
                  source: dict[str, Any] | None = None, draft: str | None = None) -> dict[str, Any]:
        transcript = str(transcript)
        village = (fields.get("village") or "").strip() or None
        parsed = self._ask_model(consult_prompt(transcript, village))
        if source is not None and not parsed:
            raise RecordSyncError("could not extract a corrected record")
        p = parsed or {}
        rid = record_id or str(uuid.uuid4())

        symptoms = _str_list(p.get("symptoms")) or clinical.keyword_symptoms(transcript)
        danger = _str_list(p.get("danger_signs")) or clinical.keyword_danger_signs(transcript)
        patient_in = p.get("patient") if isinstance(p.get("patient"), dict) else {}
        patient = {"ref": "pseudonym-" + secrets.token_hex(2), "age_years": _num(patient_in.get("age_years")),
                   "sex": _sex(patient_in.get("sex")), "household_ref": "hh-" + secrets.token_hex(2)}
        outcome = _outcome(p.get("outcome"))
        if _bool(p.get("patient_died")):
            outcome = "died"
        if danger and outcome in (None, "advised", "treated_at_home"):
            outcome = "referred"

        created_at = now_iso()
        event_day = self.today()
        village_data = {"name": village} if village else None
        if source is not None:
            source_patient = source.get("patient")
            if isinstance(source_patient, dict):
                for key in ("ref", "household_ref"):
                    patient[key] = _metadata_string(source_patient.get(key)) or patient[key]
            source_village = source.get("village")
            if village_data is not None and isinstance(source_village, dict):
                if osm_id := _metadata_string(source_village.get("osm_id")):
                    village_data["osm_id"] = osm_id
                for key in ("lat", "lon"):
                    coord = source_village.get(key)
                    if type(coord) is int or (type(coord) is float and math.isfinite(coord)):
                        village_data[key] = coord
            if reported_at := _metadata_string(source.get("created_at")):
                try:
                    event_day = datetime.fromisoformat(reported_at).date()
                    created_at = reported_at
                except ValueError:
                    pass

        record: dict[str, Any] = {
            "record_id": rid,
            "created_at": created_at,
            "reporter_id": (fields.get("reporter_id") or "").strip() or None,
            "village": village_data,
            "patient": patient,
            "symptoms": symptoms,
            "onset_days_ago": _int(p.get("onset_days_ago")),
            "danger_signs": danger,
            "rdt_malaria": _rdt(p.get("rdt_malaria")) or clinical.keyword_rdt(transcript),
            "events": _events(p.get("events"), village, event_day),
            "animal_deaths_nearby": _bool(p.get("animal_deaths_nearby")),
            "outcome": outcome,
            "signals": [],
            "transcript": transcript if not question else f"Q: {question} A: {transcript}",
            "audio_uri": self._save_audio(audio_bytes, audio_filename, rid),
            "model_id": self.record_sync_model_id if source is not None else self.model_id,
        }
        if draft and draft != transcript:
            record["transcript_draft"] = draft
        context = {"others_sick_at_home": _bool(p.get("others_sick_at_home")),
                   "patient_died": _bool(p.get("patient_died")), "asked": []}
        if source is not None:
            # Follow-up answers live only in the phone's record (the audio is the first report): keep them.
            def event_key(e: dict[str, Any]) -> tuple:
                return (str(e.get("type") or "").lower(), str(e.get("village") or "").strip().lower(), e.get("date"))
            seen = {event_key(e) for e in record["events"] if isinstance(e, dict)}
            for event in source.get("events") or []:
                if isinstance(event, dict) and event_key(event) not in seen:
                    seen.add(event_key(event))
                    record["events"].append(event)
            if source.get("animal_deaths_nearby") is True:
                record["animal_deaths_nearby"] = True
            source_signals = source.get("signals") or []
            if "household_cluster" in source_signals:
                context["others_sick_at_home"] = True
            if "death" in source_signals or source.get("outcome") == "died":
                context["patient_died"] = True
        record["signals"] = clinical.compute_signals(record, context)

        cats = clinical.rule_categories(record, record["signals"])
        if cats:
            model_cats = [c for c in _str_list(p.get("follow_up_categories")) if c in clinical.CATEGORIES]
            cats = [c for c in clinical.CATEGORIES if c in cats or c in model_cats]
        context["considered"] = cats
        cats = [c for c in cats if not self._already_known(c, record, context)][: self.max_follow_ups]
        questions = [clinical.QUESTIONS[c] for c in cats]
        context["asked"] = questions

        answer = clinical.safe_answer_text(p.get("answer_text"), danger) if parsed else (
            clinical.safe_answer_text("", danger) if danger else clinical.SAFE_ANSWER)
        if questions and parsed:
            answer = f"{answer} I have {self._count(len(questions))} quick question{'s' if len(questions) > 1 else ''}."
        forwarded = self._put(rid, record, context)
        if source is not None and not forwarded:
            # The phone deletes its copy on success, so a record the dashboard never got must fail the sync.
            raise RecordSyncError("corrected record could not be forwarded to the dashboard")
        return {"transcript": transcript, "answer_text": answer, "answer_audio_url": "",
                "follow_up_questions": questions, "record": record}

    def _follow_up(self, entry, question, transcript, audio_bytes, audio_filename) -> dict[str, Any]:
        record = dict(entry["record"])
        context = dict(entry.get("context") or {})
        category = clinical.category_of_question(question)
        before = set(record.get("signals") or [])
        n_events_before = len(record.get("events") or [])

        parsed = self._ask_model(followup_prompt(question, transcript, record))
        p = parsed or {}
        village = (record.get("village") or {}).get("name") if isinstance(record.get("village"), dict) else None

        new_danger = [d for d in _str_list(p.get("danger_signs")) if d not in (record.get("danger_signs") or [])]
        record["symptoms"] = _union(record.get("symptoms") or [], _str_list(p.get("symptoms")))
        record["danger_signs"] = _union(record.get("danger_signs") or [], new_danger)
        events = list(record.get("events") or [])
        for ev in _events(p.get("events"), village, self.today()):
            if not any(e.get("type") == ev["type"] and e.get("date") == ev.get("date") for e in events):
                events.append(ev)

        yn = yes_no(transcript)
        others = _bool(p.get("others_sick_at_home"))
        animals = _bool(p.get("animal_deaths_nearby"))
        died = _bool(p.get("patient_died"))
        if category == "household_illness" and others is None:
            others = yn
        if category == "sick_dead_animals" and animals is None:
            animals = yn
        if category == "funerals" and yn is True and not any(e.get("type") == "funeral" for e in events):
            ev: dict[str, Any] = {"type": "funeral"}
            if village:
                ev["village"] = village
            events.append(ev)
        record["events"] = events
        if others is not None:
            context["others_sick_at_home"] = others
        if animals is not None:
            record["animal_deaths_nearby"] = animals
        if died:
            context["patient_died"] = True
            record["outcome"] = "died"
        elif _outcome(p.get("outcome")) == "referred" and record.get("outcome") is None:
            record["outcome"] = "referred"

        record["transcript"] = "\n".join(x for x in [record.get("transcript"), f"Q: {question} A: {transcript}"] if x)
        uri = self._save_audio(audio_bytes, audio_filename, record["record_id"])
        if uri and not record.get("audio_uri"):
            record["audio_uri"] = uri
        record["updated_at"] = now_iso()
        record["model_id"] = self.model_id
        record["signals"] = clinical.compute_signals(record, context)

        added = set(record["signals"]) - before
        acks = [ACK[s] for s in ("death", "household_cluster", "animal_die_off") if s in added]
        if len(events) > n_events_before and any(e.get("type") == "funeral" for e in events[n_events_before:]):
            acks.append(ACK["funeral"])
        model_answer = clinical.safe_answer_text(p.get("answer_text"), new_danger, max_sentences=2) if parsed and p.get("answer_text") else ""
        if acks:
            answer = acks[0] if not model_answer else model_answer
            if not re.search(r"flag|district|record", answer, re.IGNORECASE):
                answer = f"{answer} {acks[0]}"
        else:
            answer = model_answer or FOLLOWUP_THANKS
        if new_danger and not re.search(r"\brefer", answer, re.IGNORECASE):
            answer = f"{answer} {clinical.REFER_SENTENCE}"

        asked = list(context.get("asked") or [])
        if question not in asked:
            asked.append(question)
        considered = list(context.get("considered") or [])
        new_cats = [c for c in clinical.rule_categories(record, record["signals"])
                    if c not in considered and clinical.QUESTIONS[c] not in asked
                    and not self._already_known(c, record, context)]
        context["considered"] = considered + new_cats
        new_questions = [clinical.QUESTIONS[c] for c in new_cats][:1]
        context["asked"] = asked + new_questions

        self._put(record["record_id"], record, context)
        return {"transcript": transcript, "answer_text": answer, "answer_audio_url": "",
                "follow_up_questions": new_questions, "record": record}

    # ---------- helpers ----------

    @staticmethod
    def _count(n: int) -> str:
        return {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}.get(n, str(n))

    @staticmethod
    def _already_known(cat: str, record: dict[str, Any], context: dict[str, Any]) -> bool:
        if cat == "household_illness":
            return context.get("others_sick_at_home") is not None
        if cat == "sick_dead_animals":
            return record.get("animal_deaths_nearby") is not None
        if cat == "funerals":
            return any(e.get("type") == "funeral" for e in record.get("events") or [])
        if cat == "travel":
            return any(e.get("type") == "travel" for e in record.get("events") or [])
        return False

    def _save_audio(self, data: bytes | None, filename: str | None, rid: str) -> str | None:
        if not data or self.audio_saver is None:
            return None
        try:
            with stage("persist_forward"):
                return self.audio_saver(data, filename or "audio.m4a", rid)
        except Exception:  # noqa: BLE001
            log.exception("saving audio failed")
            return None

    def _get(self, rid: str) -> dict[str, Any] | None:
        try:
            v = self.store.get(rid)
        except Exception:  # noqa: BLE001
            log.exception("record store read failed")
            return None
        return v if isinstance(v, dict) and isinstance(v.get("record"), dict) else None

    def _put(self, rid: str, record: dict[str, Any], context: dict[str, Any]) -> bool:
        """Stores and forwards; False only when the forwarder reports a failure."""
        with stage("persist_forward"):
            return self._store_and_forward(rid, record, context)

    def _store_and_forward(self, rid: str, record: dict[str, Any], context: dict[str, Any]) -> bool:
        try:
            self.store[rid] = {"record": record, "context": context}
        except Exception:  # noqa: BLE001
            log.exception("record store write failed")
        try:
            return self.forward(record) is not False
        except Exception:  # noqa: BLE001
            log.exception("dashboard forward failed")
            return False

    def _safe_response(self, fields: dict[str, Any], transcript: str) -> dict[str, Any]:
        rid = (fields.get("record_id") or "").strip() or str(uuid.uuid4())
        village = (fields.get("village") or "").strip() or None
        danger = clinical.keyword_danger_signs(transcript)
        record = {
            "record_id": rid, "created_at": now_iso(),
            "reporter_id": (fields.get("reporter_id") or "").strip() or None,
            "village": {"name": village} if village else None,
            "patient": {"ref": "pseudonym-" + secrets.token_hex(2)},
            "symptoms": clinical.keyword_symptoms(transcript), "danger_signs": danger,
            "events": [], "signals": [], "transcript": transcript or None, "model_id": self.model_id,
        }
        try:
            record["signals"] = clinical.compute_signals(record)
        except Exception:  # noqa: BLE001
            pass
        return {"transcript": transcript, "answer_text": clinical.safe_answer_text("", danger) if danger else clinical.SAFE_ANSWER,
                "answer_audio_url": "", "follow_up_questions": [], "record": record}
