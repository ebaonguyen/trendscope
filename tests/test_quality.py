from datetime import date, timedelta

import pandas as pd

from trendscope.ml import quality

AS_OF = date(2026, 12, 14)


def _rows(source, category, term, value, days=3, docs=20):
    return [{"date": AS_OF - timedelta(days=d), "source": source, "category": category, "term": term,
             "value": value, "docs": docs} for d in range(days)]


def test_generic_word_dropped_specific_word_kept():
    cats = ["food", "toys", "tech", "memes"]
    rows = []
    for c in cats:  # "weird" is equally common everywhere -> generic
        rows += _rows("bluesky", c, "weird", 10)
    rows += _rows("bluesky", "food", "tanghulu", 30)  # only in food -> specific
    rows += _rows("bluesky", "toys", "tanghulu", 1)
    out = quality.category_specific(pd.DataFrame(rows), AS_OF, 3)
    assert "weird" not in set(out["term"])
    assert set(out.loc[out["term"] == "tanghulu", "category"]) == {"food"}


def test_single_category_source_untouched():
    rows = _rows("hackernews", "tech_news", "rust", 10)
    assert len(quality.category_specific(pd.DataFrame(rows), AS_OF, 3)) == 3


def test_blocklist_covers_phrases_made_of_blocked_words(monkeypatch):
    monkeypatch.setattr(quality, "blocklist", lambda: frozenset({"christmas", "eve", "houston"}))
    monkeypatch.setattr(quality, "query_terms", lambda: set())
    monkeypatch.setattr(quality, "MIN_HISTORY_DAYS", 1)
    rows = []
    for t in ["christmas eve", "houston", "dubai chocolate"]:
        rows += _rows("wikipedia", "food", t, 100, docs=None)
    out, _ = quality.clean_signals(pd.DataFrame(rows), AS_OF, 3)
    assert set(out["term"]) == {"dubai chocolate"}


def test_common_single_words_are_flagged_but_phrases_and_rare_words_are_not():
    assert quality.is_common_word("week") and quality.is_common_word("perfect")
    assert not quality.is_common_word("matcha")
    assert not quality.is_common_word("labubu")
    assert not quality.is_common_word("dubai chocolate")


def test_plural_and_joined_forms_of_search_queries_count_as_searched():
    q = {"plushie", "indie game", "indie", "game", "blind box", "blind", "box", "blindbox"}
    for t in ["plushies", "indiegames", "indie games", "blind boxes"]:
        assert quality._searched(t, q), t
    for t in ["drop plushie", "labubu", "boss", "gamedev"]:
        assert not quality._searched(t, q), t
