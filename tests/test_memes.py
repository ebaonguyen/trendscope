from datetime import date, timedelta

import pandas as pd

from trendscope import features
from trendscope.ingest import imgflip, mastodon, roblox
from trendscope.ml import quality, scoring

AS_OF = date(2026, 12, 14)


# ---------- phrases ----------

def test_phrase_mode_finds_stopword_formats_without_crossing_tags(monkeypatch):
    monkeypatch.setattr(features, "allowlist", lambda: frozenset())
    text = 'POV: you moved "in this town" | roblox | in this town we | #shorts'
    plain = features.extract_terms(text)
    assert "in this town" not in plain                # stopwords: invisible to normal terms
    got = features.extract_terms(text, phrases=True)
    assert {"in this town", "in this town we"} <= got
    assert "town roblox in" not in got                # n-grams stay inside one tag
    assert "you moved in" not in got                  # or one quoted span


def test_quoted_phrases_and_stopword_only_ngrams():
    got = features.extract_terms('he said "it is what it is" and left', phrases=True)
    assert "it is what it is" not in got              # all stopwords, never a phrase
    got = features.extract_terms('everyone keeps saying "chill guy energy" now', phrases=True)
    assert "chill guy energy" in got


def test_allowlist_phrases_kept_in_every_category(monkeypatch):
    monkeypatch.setattr(features, "allowlist", lambda: frozenset({"6 7", "in this town"}))
    got = features.extract_terms("the 6 7 kid did it again")      # no phrase mode needed
    assert "6 7" in got
    assert "6 7" not in features.extract_terms("6 or 7 kids")


def test_allowlist_file_normalizes_case_and_punctuation(monkeypatch, tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "phrases.txt").write_text("# comment\nIn This Town!\n6 7  # numbers\n\n")
    monkeypatch.setattr(features, "ROOT", tmp_path)
    features.allowlist.cache_clear()
    try:
        assert features.allowlist() == frozenset({"in this town", "6 7"})
    finally:
        features.allowlist.cache_clear()


def _rows(source, category, term, value=10, days=3, docs=20):
    return [{"date": AS_OF - timedelta(days=d), "source": source, "category": category, "term": term,
             "value": value, "docs": docs} for d in range(days)]


def test_allowlisted_phrase_skips_the_noise_filter(monkeypatch):
    monkeypatch.setattr(quality, "blocklist", lambda: frozenset({"town"}))
    monkeypatch.setattr(quality, "query_terms", lambda: {"six", "seven"})
    monkeypatch.setattr(quality, "allowlist", lambda: frozenset({"six seven"}))
    monkeypatch.setattr(quality, "MIN_HISTORY_DAYS", 1)
    rows = (_rows("youtube", "memes_formats", "six seven") + _rows("youtube", "memes_formats", "seven six")
            + _rows("youtube", "memes_formats", "town"))
    out, _ = quality.clean_signals(pd.DataFrame(rows), AS_OF, 3)
    assert set(out["term"]) == {"six seven"}


def test_memes_category_capped_on_leaderboard():
    n = 20
    rows = pd.DataFrame({
        "term": [f"format {i}" for i in range(n)] + ["labubu"], "source": "youtube",
        "category": ["memes_formats"] * n + ["toys"],
        "emergence_score": [80.0 - i for i in range(n)] + [30.0], "velocity": 2.0, "zscore": 5.0,
        "recent_docs": 30, "is_new": False, "anomaly": False,
    })
    board = scoring.leaderboard(rows, per_source=0, max_per_category=12)
    assert (board["category"] == "memes_formats").sum() == 12
    assert "labubu" in set(board["term"])


# ---------- sources ----------

def test_imgflip_ranks_templates(monkeypatch):
    monkeypatch.setattr(imgflip, "get_json", lambda url, **_: {"success": True, "data": {"memes": [
        {"id": "181913649", "name": "Drake Hotline Bling", "captions": 1500000, "url": "u1"},
        {"id": "87743020", "name": "Two Buttons", "captions": 900000, "url": "u2"}]}})
    df = imgflip.ingest()
    assert list(df["rank"]) == [1, 2] and df.iloc[0]["name"] == "Drake Hotline Bling"
    assert df.iloc[1]["captions"] == 900000


def test_imgflip_failure_gives_no_rows(monkeypatch):
    monkeypatch.setattr(imgflip, "get_json", lambda url, **_: None)
    assert imgflip.ingest().empty


def test_mastodon_flattens_history_and_pages(monkeypatch):
    monkeypatch.setattr(mastodon, "_cfg", lambda: {"instances": ["mastodon.social"], "max_tags": 40})
    calls = []

    def fake_get_json(url, params=None, **_):
        calls.append(params["offset"])
        if params["offset"] == 0:
            return [{"name": f"Tag{i}", "history": [{"day": "1765670400", "uses": "13", "accounts": "10"},
                                                     {"day": "1765584000", "uses": "4", "accounts": "3"}]}
                    for i in range(mastodon.PAGE)]
        return [{"name": "InThisTown", "history": [{"day": "1765670400", "uses": "50", "accounts": "40"}]}]

    monkeypatch.setattr(mastodon, "get_json", fake_get_json)
    df = mastodon.ingest()
    assert calls == [0, 20]
    assert len(df) == 2 * mastodon.PAGE + 1
    row = df[df["tag"] == "inthistown"].iloc[0]
    assert row["accounts"] == 40 and row["uses"] == 50 and str(row["date"]) == "2025-12-14"


def test_roblox_keeps_best_player_count_per_game(monkeypatch):
    monkeypatch.setattr(roblox, "_cfg", lambda: {"sorts": ["top-playing-now", "top-trending"]})

    def fake_get_json(url, params=None, **_):
        if params.get("sortId") == "top-playing-now":
            return {"games": [{"universeId": 1, "name": "Grow a Garden", "playerCount": 900},
                              {"universeId": 2, "name": "Obby", "playerCount": 50}, {"name": "no id"}]}
        return {"games": [{"universeId": 2, "name": "Obby", "playerCount": 70}]}

    monkeypatch.setattr(roblox, "get_json", fake_get_json)
    df = roblox.ingest().set_index("universe_id")
    assert df.loc[1, "players"] == 900 and df.loc[2, "players"] == 70 and len(df) == 2


def test_roblox_falls_back_to_home_sorts(monkeypatch):
    monkeypatch.setattr(roblox, "_cfg", lambda: {"sorts": ["top-playing-now"]})

    def fake_get_json(url, params=None, **_):
        if url.endswith("get-sorts"):
            return {"sorts": [{"sortId": "top-trending", "games": [{"universeId": 5, "name": "X", "playerCount": 3}]},
                              {"sortId": "filters", "filters": []}]}
        return None

    monkeypatch.setattr(roblox, "get_json", fake_get_json)
    df = roblox.ingest()
    assert list(df["universe_id"]) == [5] and df.iloc[0]["chart"] == "top-trending"
