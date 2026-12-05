import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pollapp.app import create_app

CFG = json.loads((Path(__file__).resolve().parent.parent / "questions.json").read_text())
QIDS = [q["id"] for q in CFG["questions"]]
N1 = [q["id"] for q in CFG["questions"]].index("q1")  # NIH question; q0 opens the poll


def client(monkeypatch=None, key=None):
    if monkeypatch is not None:
        if key:
            monkeypatch.setenv("POLL_ADMIN_KEY", key)
        else:
            monkeypatch.delenv("POLL_ADMIN_KEY", raising=False)
    return TestClient(create_app())


def answers(i=0, **over):
    a = {q: i for q in QIDS}
    a.update(over)
    return {"answers": a}


@pytest.fixture
def app_client(monkeypatch):
    with client(monkeypatch) as c:
        yield c


def new_voter(app):
    c = TestClient(app)
    c.get("/vote")
    return c


def test_vote_page_sets_random_cookie(app_client):
    r = app_client.get("/vote")
    assert r.status_code == 200 and "Frontier Sentinel poll" in r.text
    vid = app_client.cookies.get("poll_id")
    assert vid and len(vid) == 32
    other = TestClient(app_client.app)
    other.get("/vote")
    assert other.cookies.get("poll_id") != vid


def test_questions_hide_answers(app_client):
    d = app_client.get("/api/questions").json()
    assert [q["id"] for q in d["questions"]] == QIDS
    assert all(set(q) == {"id", "prompt", "options"} for q in d["questions"])
    assert d["voted"] is False


def test_vote_counts(app_client):
    app_client.get("/vote")
    r = app_client.post("/api/vote", json=answers(1))
    assert r.status_code == 200 and r.json()["ok"] is True
    assert app_client.get("/api/questions").json()["voted"] is True
    res = app_client.get("/results.json").json()
    assert res["count"] == 1
    assert all(q["options"][1]["count"] == 1 and q["answered"] == 1 for q in res["questions"])


def test_one_vote_per_cookie(app_client):
    app_client.get("/vote")
    assert app_client.post("/api/vote", json=answers(0)).status_code == 200
    r = app_client.post("/api/vote", json=answers(2))
    assert r.status_code == 409 and r.json()["already_voted"] is True
    res = app_client.get("/results.json").json()
    assert res["count"] == 1
    assert res["questions"][0]["options"][0]["count"] == 1
    assert res["questions"][0]["options"][2]["count"] == 0


def test_vote_without_cookie_gets_one(app_client):
    c = TestClient(app_client.app)
    r = c.post("/api/vote", json=answers(0))
    assert r.status_code == 200 and c.cookies.get("poll_id")
    assert c.post("/api/vote", json=answers(0)).status_code == 409


@pytest.mark.parametrize(
    "body",
    [{}, {"answers": []}, answers(0, q1=99), answers(0, q2=-1), answers(0, q3="1"), answers(0, q4=True),
     {"answers": {"q1": 0}}],
)
def test_invalid_votes_rejected(app_client, body):
    assert app_client.post("/api/vote", json=body).status_code == 400
    assert app_client.get("/results.json").json()["count"] == 0


def test_aggregation_pct_and_room_guess(app_client):
    picks = [1, 1, 1, 4]
    for p in picks:
        assert new_voter(app_client.app).post("/api/vote", json=answers(p)).status_code == 200
    q1 = app_client.get("/results.json").json()["questions"][N1]
    assert q1["answered"] == 4
    assert [o["count"] for o in q1["options"]] == [0, 3, 0, 0, 1, 0]
    assert [o["pct"] for o in q1["options"]] == [0, 75, 0, 0, 25, 0]
    assert q1["room_guess"] == CFG["questions"][N1]["options"][1]
    assert q1["room_guess_index"] == 1


def test_empty_results(app_client):
    res = app_client.get("/results.json").json()
    assert res["count"] == 0
    assert all(q["room_guess"] is None and q["answered"] == 0 for q in res["questions"])


def test_reveal_marks_truth_and_gap(app_client):
    for p in [1, 1, 4]:
        new_voter(app_client.app).post("/api/vote", json=answers(p))
    before = app_client.get("/results.json").json()["questions"][N1]
    assert before["revealed"] is False and "answer_index" not in before and "truth" not in before
    r = app_client.post("/api/reveal", json={"id": "q1"})
    assert r.json()["revealed"] == ["q1"]
    q = app_client.get("/results.json").json()["questions"]
    assert q[N1]["revealed"] and q[N1]["answer_index"] == CFG["questions"][N1]["answer"]
    assert q[N1]["truth"] == "49x"
    assert q[N1]["gap"] == "The room guessed 2x to 5x; it is 49x."
    assert q[N1]["correct_pct"] == 33
    assert q[N1 + 1]["revealed"] is False
    app_client.post("/api/reveal", json={"id": "q1", "on": False})
    assert app_client.get("/results.json").json()["questions"][N1]["revealed"] is False


def test_reveal_all_and_hide_all(app_client):
    assert app_client.post("/api/reveal", json={"all": True}).json()["revealed"] == sorted(QIDS)
    q = app_client.get("/results.json").json()["questions"]
    assert all(x["revealed"] for x in q)
    assert q[N1 + 1]["gap"] == "The room said nothing yet; it is malaria."
    assert app_client.post("/api/reveal", json={"all": False}).json()["revealed"] == []
    assert app_client.post("/api/reveal", json={"id": "nope"}).status_code == 400


def test_admin_key_guards_reveal_and_reset(monkeypatch):
    with client(monkeypatch, key="s3cret") as c:
        assert c.post("/api/reveal", json={"all": True}).status_code == 403
        assert c.post("/api/reset").status_code == 403
        assert c.post("/api/reveal?key=s3cret", json={"all": True}).status_code == 200
        assert c.post("/api/reveal", json={"all": False}, headers={"X-Admin-Key": "s3cret"}).status_code == 200


def test_reset_clears_votes_and_reveals(app_client):
    app_client.post("/api/vote", json=answers(0))
    app_client.post("/api/reveal", json={"all": True})
    assert app_client.post("/api/reset").json() == {"ok": True}
    res = app_client.get("/results.json").json()
    assert res["count"] == 0 and not any(q["revealed"] for q in res["questions"])
    assert app_client.post("/api/vote", json=answers(0)).status_code == 200


def test_sse_stream_sends_snapshot(app_client):
    app_client.post("/api/vote", json=answers(0))
    with app_client.stream("GET", "/results/stream") as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        for line in r.iter_lines():
            if line.startswith("data: "):
                assert json.loads(line[6:])["count"] == 1
                break


def test_pages_and_qr(app_client):
    for path in ["/results", "/qr"]:
        r = app_client.get(path)
        assert r.status_code == 200 and "<html" in r.text
        assert "http://" not in r.text.replace("http://www.w3.org", "") and "https://" not in r.text
    svg = app_client.get("/qr.svg")
    assert svg.status_code == 200 and svg.text.lstrip().startswith("<svg")
    assert app_client.get("/api/vote-url").json()["url"] == "http://testserver/vote"
    assert app_client.get("/results.json").headers["access-control-allow-origin"] == "*"


def test_vote_url_on_modal_is_https(app_client):
    r = app_client.get("/api/vote-url", headers={"host": "jason-latz--frontier-sentinel-poll-web.modal.run"})
    assert r.json()["url"] == "https://jason-latz--frontier-sentinel-poll-web.modal.run/vote"


def test_no_personal_data_stored(app_client):
    app_client.post("/api/vote", json=answers(0), headers={"User-Agent": "Secret Phone", "X-Forwarded-For": "1.2.3.4"})
    stored = app_client.app.state.store.votes
    assert len(stored) == 1
    assert list(stored.values()) == [{q: 0 for q in QIDS}]
    assert "Secret" not in repr(stored) and "1.2.3.4" not in repr(stored)


class FakeMethod:
    def __init__(self, fn):
        self.aio = fn


class FakeDict:
    def __init__(self, data=None):
        self.data = dict(data or {})

        async def items():
            for k, v in list(self.data.items()):
                yield k, v

        async def put(k, v):
            self.data[k] = v

        async def clear():
            self.data.clear()

        self.items, self.put, self.clear = FakeMethod(items), FakeMethod(put), FakeMethod(clear)


def test_modal_dict_store_persists_and_reloads(monkeypatch):
    from pollapp.store import ModalDictStore

    monkeypatch.delenv("POLL_ADMIN_KEY", raising=False)
    store = ModalDictStore.__new__(ModalDictStore)
    ModalDictStore.__bases__[0].__init__(store)
    store.d = FakeDict()
    with TestClient(create_app(store=store)) as c:
        c.post("/api/vote", json=answers(2))
        c.post("/api/reveal", json={"id": "q2"})
    saved = store.d.data
    assert saved["revealed"] == ["q2"] and len([k for k in saved if k.startswith("v:")]) == 1

    restarted = ModalDictStore.__new__(ModalDictStore)
    ModalDictStore.__bases__[0].__init__(restarted)
    restarted.d = FakeDict(saved)
    with TestClient(create_app(store=restarted)) as c:
        res = c.get("/results.json").json()
        assert res["count"] == 1 and res["questions"][N1 + 1]["revealed"] is True
        c.post("/api/reset")
    assert restarted.d.data == {}
