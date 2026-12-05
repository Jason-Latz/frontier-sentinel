from sentinel.engine import Engine
from sentinel.geo import gazetteer
from sentinel.replay import generate

NULL_SEEDS = range(30)


def run(records):
    engine = Engine(gazetteer())
    fired = []
    for rec in records:
        _, new = engine.add(rec)
        fired += [(rec["created_at"], c) for c in new]
    return engine, fired


def test_alert_fires_on_injected_cluster():
    records, hidden = generate(seed=7)
    assert len(records) > 1000 and len(hidden) == 7
    engine, fired = run(records)
    assert engine.alert["level"] == "alert"
    assert len(fired) == 1
    when, cluster = fired[0]
    members = set(cluster["record_ids"])
    assert len(members & hidden) / len(members) >= 0.8
    assert "funeral" in cluster["summary"]
    hidden_times = sorted(r["created_at"] for r in records if r["record_id"] in hidden)
    assert when < hidden_times[-1], "alert should fire before the last hidden case arrives"


def test_alert_fires_across_seeds():
    for seed in range(5):
        records, hidden = generate(seed=seed)
        engine, fired = run(records)
        assert fired, f"seed {seed}: no alert"
        assert any(set(c["record_ids"]) & hidden for _, c in fired)


def test_null_replay_stays_quiet():
    for seed in NULL_SEEDS:
        records, hidden = generate(seed=seed, cluster_size=0)
        assert not hidden
        engine, fired = run(records)
        assert not fired, f"seed {seed}: false alert {fired[0][1]['summary']}"
        assert engine.alert["level"] != "alert"


def test_one_short_cluster_waits_for_live_record():
    records, hidden = generate(seed=7, cluster_size=4)
    engine, fired = run(records)
    assert not fired and engine.alert["level"] == "watch"
    live = {
        "record_id": "live-1", "created_at": records[-1]["created_at"], "reporter_id": "chw-014",
        "village": {"name": "Meliandou"},
        "patient": {"ref": "pseudonym-live", "age_years": 2, "sex": "F", "household_ref": "hh-live-1"},
        "symptoms": ["fever", "vomiting"], "rdt_malaria": "negative", "danger_signs": ["unable to drink"],
        "events": [{"type": "funeral", "date": "2000-01-01", "village": "Meliandou"}],
        "signals": ["out_of_protocol"], "model_id": "medgemma-2-e4b-tuned",
    }
    payload, fired = engine.add(live)
    assert payload["record"]["live"] and payload["record"]["village"]["name"] == "Méliandou"
    assert fired and "live-1" in fired[0]["record_ids"]
