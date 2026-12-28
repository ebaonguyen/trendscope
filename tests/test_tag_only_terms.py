"""YouTube terms that live in pasted tag blocks, and everyday phrases that name nothing."""
from datetime import date

import pandas as pd

from trendscope.ml import quality

AS_OF = date(2026, 12, 24)
ON = {"enabled": True}


def _scores(terms, source="youtube"):
    return pd.DataFrame({"term": terms, "source": source, "category": "games",
                         "rejected_reason": pd.Series([pd.NA] * len(terms), dtype=object)})


def _posts(titles, body="", source="youtube", day=AS_OF):
    return pd.DataFrame({"source": source, "date": day, "title": titles, "text": [f"{t} | {body}" for t in titles]})


def _reason(out, term):
    return out.set_index("term")["rejected_reason"][term]


def test_term_only_in_pasted_tags_is_rejected():
    spam = _posts([f"Girl rider level {i}" for i in range(12)], "bhoot wala cartoon")
    real = _posts([f"Zelda movie trailer reaction {i}" for i in range(6)], "nintendo")
    out = quality.flag_tag_only_terms(_scores(["bhoot wala", "zelda movie"]), pd.concat([spam, real]), AS_OF, 3, ON)
    assert _reason(out, "bhoot wala").startswith("only in tags: 0%")
    assert pd.isna(_reason(out, "zelda movie"))


def test_title_share_reads_only_the_recent_window_and_youtube():
    old = _posts(["bhoot wala"] * 10, day=date(2026, 12, 1))
    later = _posts(["bhoot wala"] * 10, day=date(2026, 12, 25))
    now = _posts([f"rider {i}" for i in range(10)], "bhoot wala")
    out = quality.flag_tag_only_terms(_scores(["bhoot wala"]), pd.concat([old, later, now]), AS_OF, 3, ON)
    assert out.loc[0, "title_share"] == 0
    hn = quality.flag_tag_only_terms(_scores(["bhoot wala"], "hackernews"), now, AS_OF, 3, ON)
    assert hn["rejected_reason"].isna().all()


def test_off_switch_exempt_terms_and_earlier_reasons(monkeypatch):
    now, s = _posts(["rider"] * 10, "in this town"), _scores(["in this town"])
    assert quality.flag_tag_only_terms(s, now, AS_OF, 3, {"enabled": False})["rejected_reason"].isna().all()
    assert quality.flag_tag_only_terms(s, None, AS_OF, 3, ON)["rejected_reason"].isna().all()
    monkeypatch.setattr(quality, "allowlist", lambda: frozenset())
    kept = quality.flag_tag_only_terms(s.assign(rejected_reason="generic word"), now, AS_OF, 3, ON)
    assert _reason(kept, "in this town") == "generic word"
    monkeypatch.setattr(quality, "allowlist", lambda: frozenset({"in this town"}))
    assert quality.flag_tag_only_terms(s, now, AS_OF, 3, ON)["rejected_reason"].isna().all()


def test_everyday_phrase_must_be_written_as_a_name():
    texts = ["we made internet friends and lost them", "are internet friends really friends today",
             "why internet friends matter so much"] + [f"launch week with Claude Code and tools number {i}" for i in range(4)]
    posts = pd.DataFrame({"source": "hackernews", "date": AS_OF, "text": texts})
    s = _scores(["internet friends", "claude code"], "hackernews")
    names = {**ON, "phrases": True, "min_zipf": 3.0, "min_story_share": None}
    out = quality.flag_generic_terms(s, posts, AS_OF, 3, names)
    assert "generic word" in _reason(out, "internet friends") and pd.isna(_reason(out, "claude code"))
    assert quality.flag_generic_terms(s, posts, AS_OF, 3, ON)["rejected_reason"].isna().all()  # phrases off by default
