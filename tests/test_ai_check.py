"""The optional Gemini check: nothing without a key, never fatal, and it only removes what `reject` lists."""
import json
from datetime import date, timedelta

import pandas as pd
import pytest
import requests

from trendscope import storage
from trendscope.ml import ai_check, score

AS_OF = date(2026, 12, 27)
ON = {"enabled": True, "reject": ["filler"]}
BOARD = pd.DataFrame({"term": ["socials", "zelda movie"], "category": ["games", "movies"]})
POSTS = pd.DataFrame({"title": ["Zelda movie trailer", "New map"], "text": ["Zelda movie trailer", "New map | socials"],
                      "score": [5, 9]})


class Reply:
    def __init__(self, rows):
        self.rows = rows

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": "hmm", "thought": True}, {"text": json.dumps(self.rows)}]}}]}


@pytest.fixture
def gemini(monkeypatch, tmp_path):
    """Answers from a dict, and records what was asked."""
    calls, kinds = [], {"socials": "filler", "zelda movie": "thing"}

    def fetch(url, **kw):
        items = json.loads(kw["json"]["contents"][0]["parts"][0]["text"].removeprefix(ai_check.PROMPT))
        calls.append({"url": url, "items": items, **kw})
        return Reply([{"term": i["term"], "why": "because", "kind": kinds[i["term"]]} for i in items if i["term"] in kinds])

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(ai_check.http, "fetch", fetch)
    monkeypatch.setattr(ai_check, "exempt", frozenset)
    monkeypatch.setattr(storage, "MARTS_DIR", tmp_path)
    return calls, kinds


def test_no_key_asks_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "MARTS_DIR", tmp_path)
    monkeypatch.setattr(ai_check.http, "fetch", lambda *a, **k: pytest.fail("called without a key"))
    for value in (None, "", " "):  # an unset GitHub secret arrives as an empty string
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        if value is not None:
            monkeypatch.setenv("GEMINI_API_KEY", value)
        assert ai_check.verdicts(BOARD, POSTS, AS_OF, ON).empty
    assert not list(tmp_path.iterdir())


def test_sends_titles_and_keeps_the_key_out_of_the_url(gemini):
    calls, _ = gemini
    out = ai_check.verdicts(BOARD, POSTS, AS_OF, ON).set_index("term")
    assert out["kind"].to_dict() == {"socials": "filler", "zelda movie": "thing"}
    assert calls[0]["items"][1] == {"term": "zelda movie", "category": "movies", "titles": ["Zelda movie trailer"]}
    assert "test-key" not in calls[0]["url"] and calls[0]["headers"]["x-goog-api-key"] == "test-key"


def test_answers_are_reused_until_they_expire(gemini):
    calls, _ = gemini
    ai_check.verdicts(BOARD, POSTS, AS_OF, ON)
    ai_check.verdicts(BOARD, POSTS, AS_OF + timedelta(days=5), ON)
    assert len(calls) == 2  # one question, asked twice
    ai_check.verdicts(BOARD, POSTS, AS_OF + timedelta(days=31), ON)
    assert len(calls) == 4


@pytest.mark.parametrize("reply", [None, Reply("nonsense"), Reply([{"term": "other", "kind": "filler"}]),
                                   Reply([{"term": "socials", "kind": "rubbish"}]), requests.HTTPError("400")])
def test_a_bad_reply_means_no_answer(gemini, monkeypatch, reply):
    def fetch(*a, **k):
        if isinstance(reply, Exception):
            raise reply
        return reply
    monkeypatch.setattr(ai_check.http, "fetch", fetch)
    assert ai_check.verdicts(BOARD, POSTS, AS_OF, ON).empty


def test_two_different_answers_reject_nothing(gemini, monkeypatch):
    replies = iter(["filler", "thing"])
    monkeypatch.setattr(ai_check.http, "fetch", lambda *a, **k: Reply([{"term": "crypto", "why": "w", "kind": next(replies)}]))
    found = ai_check.verdicts(pd.DataFrame({"term": ["crypto"], "category": ["tech"]}), POSTS, AS_OF, ON)
    assert found["kind"].tolist() == ["unsure"]
    assert ai_check.rejections(found, ON) == {}


def test_a_failed_second_ask_is_no_answer(gemini, monkeypatch):
    replies = iter([Reply([{"term": "socials", "why": "w", "kind": "filler"}]), None])
    monkeypatch.setattr(ai_check.http, "fetch", lambda *a, **k: next(replies))
    assert ai_check.verdicts(BOARD, POSTS, AS_OF, ON).empty


def test_reject_decides_what_leaves(gemini):
    found = ai_check.verdicts(BOARD, POSTS, AS_OF, ON)
    assert ai_check.rejections(found, ON) == {"socials": "AI check: filler (because)"}
    assert ai_check.rejections(found, {**ON, "reject": []}) == {}


def test_rejected_terms_leave_the_scores_in_every_spelling(gemini, monkeypatch):
    calls, kinds = gemini
    kinds["late"] = "filler"
    scores = pd.DataFrame({"term": ["socials", "Socials", "zelda movie", "late"], "source": "youtube", "category": "games",
                           "rejected_reason": pd.Series([pd.NA] * 4, dtype=object)})

    def leaderboard(s, **_):  # room for two terms: "late" only gets on once "socials" is gone
        return s[s["rejected_reason"].isna()].drop_duplicates("term").iloc[[0, -1 if len(s[s["rejected_reason"].isna()]) < 3 else 2]]
    monkeypatch.setattr(score.scoring, "leaderboard", leaderboard)
    out = score._ai_rejections(scores, POSTS, AS_OF, {"top_k": 50, "ai_check": ON})
    assert out["rejected_reason"].notna().tolist() == [True, True, False, True]
    assert [len(c["items"]) for c in calls] == [2, 2, 1, 1]  # the second round asks only about the newcomer
    assert set(pd.read_parquet(storage.MARTS_DIR / "rejected_terms.parquet")["term"]) == {"socials", "Socials", "late"}


def test_without_rejections_the_scores_are_untouched(gemini, monkeypatch):
    monkeypatch.setattr(score.scoring, "leaderboard", lambda s, **_: s)
    scores = BOARD.assign(rejected_reason=pd.NA)
    assert score._ai_rejections(scores, POSTS, AS_OF, {"top_k": 50, "ai_check": {**ON, "reject": []}}) is scores


def test_measure_counts_lost_trends_and_removed_noise():
    labels = pd.DataFrame({"term": ["a", "b", "c", "d"], "verdict": ["noise", "noise", "real", "too_late"]})
    answers = {"a": {"kind": "filler", "why": ""}, "b": {"kind": "kind", "why": ""}, "c": {"kind": "thing", "why": ""},
               "d": {"kind": "kind", "why": ""}}
    m = ai_check.measure(labels, answers, {"filler"})
    assert (m["noise_rejected"], m["real_rejected"], m["passes"]) == (1, 0, True)
    assert not ai_check.measure(labels, answers, {"filler", "kind"})["passes"]
    assert "| filler | 1 of 2 | 0 of 2 | yes |" in ai_check.report(labels, answers, 4, "m")
