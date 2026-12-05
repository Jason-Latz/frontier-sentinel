"""Case record (docs/contracts.md, contract 1): parsing, validation and shared helpers.

Privacy rules enforced here so every exporter inherits them:
- the patient is identified only by a pseudonym (``patient.ref`` starting with ``pseudonym-``);
- any name-like key in the patient block is rejected;
- free text that could carry names (``transcript``, ``transcript_draft``, ``audio_uri``) is never exported.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

ALLOWED_SIGNALS = frozenset(
    {
        "out_of_protocol",
        "fever_rdt_negative_with_danger_sign",
        "treatment_failure",
        "household_cluster",
        "death",
        "animal_die_off",
    }
)
RDT_VALUES = frozenset({"positive", "negative", "not_done", "invalid"})
SEX_VALUES = frozenset({"F", "M", "U"})
PSEUDONYM_RE = re.compile(r"^pseudonym-[0-9a-z]{3,32}$")
NAME_KEYS = frozenset(
    {"name", "first_name", "firstname", "last_name", "lastname", "surname", "full_name", "given", "family"}
)
NEVER_EXPORTED = ("transcript", "transcript_draft", "whisper_transcript", "audio_uri")

# Fixed namespace so the same record always yields the same downstream ids (idempotent re-export).
NAMESPACE = uuid.UUID("6f1c2b8e-5d1a-4c3e-9a7b-0f5e1d2c3b4a")


class RecordError(ValueError):
    """Raised when a case record breaks the contract or the privacy rules."""


@dataclass(frozen=True)
class Village:
    name: str
    osm_id: str | None
    lat: float | None
    lon: float | None


@dataclass(frozen=True)
class Patient:
    ref: str
    age_years: float | None
    sex: str
    household_ref: str | None


@dataclass(frozen=True)
class ExposureEvent:
    type: str
    date: date | None
    village: str | None


@dataclass(frozen=True)
class CaseRecord:
    record_id: str
    created_at: datetime
    reporter_id: str
    village: Village
    patient: Patient
    symptoms: tuple[str, ...]
    onset_days_ago: int | None
    danger_signs: tuple[str, ...]
    rdt_malaria: str
    events: tuple[ExposureEvent, ...]
    animal_deaths_nearby: bool
    outcome: str
    signals: tuple[str, ...]
    model_id: str | None
    extra: dict[str, Any] = field(default_factory=dict, compare=False)

    @property
    def onset_date(self) -> date | None:
        if self.onset_days_ago is None:
            return None
        return (self.created_at - timedelta(days=self.onset_days_ago)).date()

    @property
    def is_death(self) -> bool:
        return "death" in self.signals or self.outcome in {"died", "death", "deceased"}

    def stable_uuid(self, *parts: str) -> str:
        """Deterministic UUID for a derived resource (patient, encounter, event, ...)."""
        return str(uuid.uuid5(NAMESPACE, "/".join((self.record_id, *parts))))


def _require(d: dict, key: str, ctx: str) -> Any:
    if key not in d or d[key] is None:
        raise RecordError(f"{ctx}.{key} is required")
    return d[key]


def _parse_datetime(value: str) -> datetime:
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as exc:
        raise RecordError(f"created_at is not ISO 8601: {value!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _str_list(value: Any, ctx: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise RecordError(f"{ctx} must be a list of non-empty strings")
    return tuple(v.strip().lower() for v in value)


def load_record(data: dict[str, Any]) -> CaseRecord:
    """Validate a raw contract-1 dict and return a typed CaseRecord."""
    if not isinstance(data, dict):
        raise RecordError("record must be a JSON object")

    p = _require(data, "patient", "record")
    lowered = {k.lower() for k in p}
    if lowered & NAME_KEYS:
        raise RecordError(f"patient block must not contain names: {sorted(lowered & NAME_KEYS)}")
    ref = _require(p, "ref", "patient")
    if not isinstance(ref, str) or not PSEUDONYM_RE.match(ref):
        raise RecordError(f"patient.ref must be a pseudonym like 'pseudonym-7f3a', got {ref!r}")
    sex = (p.get("sex") or "U").upper()
    if sex not in SEX_VALUES:
        raise RecordError(f"patient.sex must be one of {sorted(SEX_VALUES)}")
    age = p.get("age_years")
    if age is not None and (not isinstance(age, (int, float)) or not 0 <= age < 130):
        raise RecordError("patient.age_years must be a number between 0 and 130")

    v = _require(data, "village", "record")
    village = Village(
        name=_require(v, "name", "village"),
        osm_id=v.get("osm_id"),
        lat=v.get("lat"),
        lon=v.get("lon"),
    )

    signals = _str_list(data.get("signals"), "signals")
    # Drop signals outside the allowed set instead of rejecting the whole record (model output may add extras).
    signals = tuple(dict.fromkeys(s for s in signals if s in ALLOWED_SIGNALS))

    rdt = (data.get("rdt_malaria") or "not_done").lower()
    if rdt not in RDT_VALUES:
        raise RecordError(f"rdt_malaria must be one of {sorted(RDT_VALUES)}")

    events = []
    for i, e in enumerate(data.get("events") or []):
        raw_date = e.get("date")
        d: date | None = None
        if raw_date is not None and raw_date != "":
            try:
                d = date.fromisoformat(str(raw_date))
            except ValueError as exc:
                raise RecordError(f"events[{i}].date is not YYYY-MM-DD") from exc
        events.append(ExposureEvent(type=_require(e, "type", f"events[{i}]"), date=d, village=e.get("village")))

    onset = data.get("onset_days_ago")
    if isinstance(onset, float) and onset.is_integer():
        onset = int(onset)
    if onset is not None and (not isinstance(onset, int) or onset < 0):
        raise RecordError("onset_days_ago must be a non-negative integer")

    record_id = str(_require(data, "record_id", "record"))
    try:
        uuid.UUID(record_id)
    except ValueError as exc:
        raise RecordError("record_id must be a UUID") from exc

    raw_reporter = data.get("reporter_id")
    reporter_id = str(raw_reporter).strip() if raw_reporter is not None else ""
    if not reporter_id:
        reporter_id = "chw-unknown"

    raw_model = data.get("model_id")
    model_id = str(raw_model).strip() if isinstance(raw_model, str) and raw_model.strip() else None

    known = {
        "record_id", "created_at", "reporter_id", "village", "patient", "symptoms", "onset_days_ago",
        "danger_signs", "rdt_malaria", "events", "animal_deaths_nearby", "outcome", "signals", "model_id",
    }
    return CaseRecord(
        record_id=record_id,
        created_at=_parse_datetime(_require(data, "created_at", "record")),
        reporter_id=reporter_id,
        village=village,
        patient=Patient(ref=ref, age_years=age, sex=sex, household_ref=p.get("household_ref")),
        symptoms=_str_list(data.get("symptoms"), "symptoms"),
        onset_days_ago=onset,
        danger_signs=_str_list(data.get("danger_signs"), "danger_signs"),
        rdt_malaria=rdt,
        events=tuple(events),
        animal_deaths_nearby=bool(data.get("animal_deaths_nearby", False)),
        outcome=str(data.get("outcome") or "unknown").lower(),
        signals=signals,
        model_id=model_id,
        extra={k: v for k, v in data.items() if k not in known and k not in NEVER_EXPORTED},
    )


def iso_z(dt: datetime) -> str:
    """UTC timestamp with milliseconds and Z suffix (the format Go.Data and DHIS2 emit)."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def date_z(d: date) -> str:
    return f"{d.isoformat()}T00:00:00.000Z"
