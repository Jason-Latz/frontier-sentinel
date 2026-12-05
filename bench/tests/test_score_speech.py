import json
import sys
from pathlib import Path

import numpy as np
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import score_speech as ss

LEX = frozenset({"amoxicillin", "malaria", "fever"})


def rare(w: str) -> bool:  # fake rarity so tests do not need wordfreq
    return w in {"amoxicillin", "malaria", "gueckedou"}


def test_norm_matches_score_twin():
    assert ss.norm("Pt's BP-120, {comma} 'ok'") == ["pt's", "bp", "120", "comma", "ok"]


def test_token_words_min_logprob_and_special_tokens():
    toks = [["Give", -0.1], [" amox", -2.0], ["icillin", -0.5], [",", -0.3], [" now", -0.2],
            ["<end_of_turn>", -9.0]]
    assert ss.token_words(toks) == [("give", -0.1), ("amoxicillin", -2.0), ("now", -0.2)]


def test_token_words_uses_hyp_boundaries_when_pieces_lack_spaces():
    toks = [["Give", -0.1], ["amox", -2.0], ["icillin", -0.5], ["now", -0.2], ["<eos>", -5.0]]
    assert ss.token_words(toks, "Give amoxicillin now") == [("give", -0.1), ("amoxicillin", -2.0), ("now", -0.2)]
    # pieces that do not spell hyp fall back to the concatenated pieces
    assert ss.token_words([["fever", -0.3]], "malaria") == [("fever", -0.3)]


def test_token_words_quotes_and_hyphen():
    assert ss.token_words([["'", -1.0], ["re", -0.5], ["-test", -0.2]]) == [("re", -0.5), ("test", -0.2)]


def test_aligned_pairs():
    assert ss.aligned_pairs(["give", "malaria", "drug"], ["give", "malarial", "drug"]) == [0, 1, 2]
    assert ss.aligned_pairs(["give", "malaria", "drug"], ["give", "drug"]) == [0, None, 1]
    assert ss.aligned_pairs(["a"], []) == [None]


def test_auroc():
    assert ss.auroc(np.array([-0.1, -0.2]), np.array([-3.0, -2.0])) == 1.0
    assert ss.auroc(np.array([-3.0]), np.array([-0.1])) == 0.0
    assert ss.auroc(np.array([-1.0]), np.array([-1.0])) == 0.5
    assert ss.auroc(np.array([-1.0]), np.array([])) is None


def test_score_clip_counts_and_confidence():
    row = {"hyp": "give amoxicilin for malaria",
           "tokens": [["give", -0.1], [" amoxi", -1.5], ["cilin", -2.5], [" for", -0.1], [" malaria", -0.3]]}
    c = ss.score_clip("x", "hausa", "Give amoxicillin for malaria fever", row, LEX, rare)
    assert c.n_ref == 5 and c.edits == 2  # one substitution, one deletion
    assert c.counts["lexicon_recall"] == (1, 3)
    assert c.counts["rare_recall"] == (1, 2)
    assert c.counts["everyday_recall"] == (2, 3)
    assert c.conf == [(-2.5, False), (-0.3, True)]
    assert c.deleted == 1


def _write(tmp: Path) -> None:
    refs = [
        {"i": 0, "audio_id": "c0", "accent": "hausa", "transcript": "give amoxicillin for malaria"},
        {"i": 1, "audio_id": "c1", "accent": "yoruba", "transcript": "fever since monday"},
        {"i": 2, "audio_id": "c2", "accent": "hausa", "transcript": "malaria in gueckedou"},
    ]
    (tmp / "meta.json").write_text(json.dumps(refs))
    good = [{"i": 0, "hyp": "give amoxicillin for malaria"}, {"i": 1, "hyp": "fever since monday"},
            {"i": 2, "hyp": "malaria in gueckedou"}]
    (tmp / "whisper.jsonl").write_text("".join(json.dumps(r) + "\n" for r in good))
    shard = tmp / "medgemma-final"
    shard.mkdir()
    rows = [{"id": "c0", "hyp": "give amoxicilin for malaria",
             "tokens": [["give", -0.1], [" amox", -2.0], ["icilin", -1.0], [" for", -0.1], [" malaria", -0.2]]},
            {"id": "c1", "hyp": "fever", "tokens": [["fever", -0.4]]}]
    (shard / "test_0.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows[:1]))
    (shard / "test_1.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows[1:]))
    ck = tmp / "ckpt" / "medgemma"
    (ck / "final").mkdir(parents=True)
    (ck / "loss.json").write_text(json.dumps([{"step": 25, "loss": 1.2, "elapsed": 9}, {"step": 50, "loss": 0.8}]))
    (ck / "final" / "meta.json").write_text(json.dumps({"step": 60, "of": 60, "examples": 480}))


def test_score_end_to_end(tmp_path):
    _write(tmp_path)
    res = ss.score(tmp_path, lexicon=LEX, rare=rare, ckpt_dir=tmp_path / "ckpt", n_boot=50)
    assert set(res) == {"whisper", "medgemma-final", "paired", "learning_curves", "checkpoints", "meta"}
    w, m = res["whisper"], res["medgemma-final"]
    assert list(w)[:5] == ["wer", "rare_recall", "rare_ci_lo", "rare_ci_hi", "everyday_recall"]
    assert w["wer"] == 0 and w["lexicon_recall"] == 1 and w["auroc"] is None and w["n_clips"] == 3
    assert m["n_clips"] == 2  # shards are merged; model scored on the clips it has
    assert m["lexicon_recall"] == pytest.approx(2 / 3)
    assert m["wer"] == pytest.approx(3 / 7)
    assert m["auroc"] == 1.0 and m["auroc_n_right"] == 2 and m["auroc_n_wrong"] == 1
    assert m["per_accent"]["yoruba"] == {"n_clips": 1, "wer": pytest.approx(2 / 3), "rare_recall": None,
                                         "everyday_recall": pytest.approx(1 / 3), "lexicon_recall": 1.0}
    p = {(x["a"], x["b"], x["metric"]): x for x in res["paired"]}
    lex = p[("medgemma-final", "whisper", "lexicon_recall")]
    assert lex["diff"] == pytest.approx(-1 / 3) and lex["n_clips"] == 2 and lex["ci_lo"] <= lex["ci_hi"]
    assert res["learning_curves"] == {"medgemma": [{"step": 25, "loss": 1.2}, {"step": 50, "loss": 0.8}]}
    assert res["checkpoints"] == {"medgemma": [{"tag": "final", "step": 60, "of": 60, "model": "medgemma-final"}]}
    assert res["meta"]["n_clips"] == 3 and res["meta"]["n_accents"] == 2
    common = ss.score(tmp_path, lexicon=LEX, rare=rare, common=True, n_boot=20)
    assert common["whisper"]["n_clips"] == 2


def test_cli_writes_json(tmp_path):
    _write(tmp_path)
    lex = tmp_path / "lex.txt"
    lex.write_text("# header\namoxicillin\nmalaria\nfever\n")
    assert ss.load_lexicon(lex) == LEX
    pytest.importorskip("wordfreq")
    ss.main([str(tmp_path), "--lexicon", str(lex), "--boot", "20", "--out", str(tmp_path / "s.json")])
    assert "whisper" in json.loads((tmp_path / "s.json").read_text())


def test_bootstrap_matches_score_twin():
    import random

    rng = random.Random(0)
    first = [rng.randrange(7) for _ in range(7)]
    assert ss.boot_index(7, 3)[0].tolist() == first


def test_reproduces_twin_scores():
    pytest.importorskip("wordfreq")
    twin = Path(__file__).resolve().parents[2] / "results" / "twin"
    if not (twin / "meta.json").exists():
        pytest.skip("results/twin not present")
    old = json.loads((twin / "scores.json").read_text())
    res = ss.score(twin, lexicon=LEX)
    for model, vals in old.items():
        for k, v in vals.items():
            assert res[model][k] == pytest.approx(v, abs=1e-12), (model, k)


def test_refs_merge_shards(tmp_path):
    (tmp_path / "test_0.json").write_text(json.dumps([{"id": "a", "ref": "fever", "accent": "igbo"}]))
    (tmp_path / "test_1.jsonl").write_text(json.dumps({"id": "b", "ref": "malaria"}) + "\n")
    refs = ss.load_refs([tmp_path / "test_0.json", tmp_path / "test_1.jsonl"])
    assert refs["a"]["accent"] == "igbo" and refs["b"]["accent"] == "unknown"
    assert refs["b"]["order"] == 1 and refs["b"]["ref"] == "malaria"
