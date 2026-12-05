import pytest

from frontier_exporters.record import RecordError, load_record


def test_contract_example_loads(rec):
    assert rec.patient.ref == "pseudonym-7f3a"
    assert rec.onset_date.isoformat() == "2026-12-02"
    assert rec.signals == ("out_of_protocol", "household_cluster")
    assert "transcript" not in rec.extra
    assert "transcript_draft" not in rec.extra
    assert "audio_uri" not in rec.extra


@pytest.mark.parametrize("key", ["name", "first_name", "lastName", "Surname"])
def test_rejects_names_in_patient(raw, key):
    raw["patient"][key] = "Synthetic Person"
    with pytest.raises(RecordError, match="names"):
        load_record(raw)


@pytest.mark.parametrize("ref", ["Aminata Kamara", "7f3a", "pseudonym-", "pseudonym-ZZ TOP"])
def test_rejects_non_pseudonym_ref(raw, ref):
    raw["patient"]["ref"] = ref
    with pytest.raises(RecordError, match="pseudonym"):
        load_record(raw)


@pytest.mark.parametrize(
    "mutate, match",
    [
        (lambda r: r.update(rdt_malaria="maybe"), "rdt_malaria"),
        (lambda r: r.update(record_id="not-a-uuid"), "UUID"),
        (lambda r: r.update(created_at="yesterday"), "ISO 8601"),
        (lambda r: r.update(onset_days_ago=-1), "onset_days_ago"),
        (lambda r: r["events"][0].update(date="28/11/2026"), "YYYY-MM-DD"),
        (lambda r: r.pop("village"), "village"),
    ],
)
def test_rejects_contract_violations(raw, mutate, match):
    mutate(raw)
    with pytest.raises(RecordError, match=match):
        load_record(raw)


def test_stable_ids_are_deterministic(raw):
    assert load_record(raw).stable_uuid("x") == load_record(raw).stable_uuid("x")


def test_tolerates_model_quirks(raw):
    raw["signals"].append("made_up")
    raw["signals"].append("out_of_protocol")
    raw["onset_days_ago"] = 3.0
    raw["whisper_transcript"] = "SECRET-WHISPER-DRAFT"
    rec = load_record(raw)
    assert "made_up" not in rec.signals
    assert rec.signals.count("out_of_protocol") == 1
    assert rec.onset_days_ago == 3
    assert "whisper_transcript" not in rec.extra


def test_accepts_undated_event_and_missing_reporter_id(raw):
    raw["reporter_id"] = None
    raw["events"] = [{"type": "funeral", "village": "Meliandou"}]
    rec = load_record(raw)
    assert rec.reporter_id == "chw-unknown"
    assert len(rec.events) == 1 and rec.events[0].date is None and rec.events[0].type == "funeral"
