from datetime import date, timedelta

import pandas as pd

from trendscope.ingest import youtube
from trendscope.ml import shorts_terms

AS_OF = date(2026, 12, 17)
CFG = {"min_specificity": 0, "min_baseline_days": 3}


def _short(i, category, day, title, tags=(), hashtags=(), description="", channel=None, views=1000, language="en"):
    return {"video_id": f"v{i}", "category": category, "channel": channel or f"ch{i}", "date": day,
            "title": title, "tags": list(tags), "hashtags": list(hashtags), "description": description,
            "language": language, "views_per_day": views, "url": f"https://www.youtube.com/shorts/v{i}"}


def _frame(rows):
    return pd.DataFrame(rows)


def _w(i):
    """A made-up word unique to Short i, so the shared term is the only thing Shorts have in common."""
    return "zq" + "".join(chr(97 + int(d)) for d in str(i))


def test_clean_description_drops_links_socials_and_credits():
    raw = ("Trying the new matcha croissant\u200b\nFollow me on instagram: https://instagram.com/x\n"
           "Song: Some Track - Artist\nBusiness: me@mail.com\n#matcha #croissant @friend www.shop.com")
    assert youtube.clean_description(raw) == "Trying the new matcha croissant"

    assert youtube.clean_description("New horror map\n--Socials--\nPlease check out my socials!:") == "New horror map"


def test_hashtags_from_title_and_description_in_order():
    assert youtube.hashtags("Dubai chocolate #DubaiChocolate #shorts", "so good #shorts #pistachio") == [
        "dubaichocolate", "shorts", "pistachio"]


def test_short_terms_per_field_and_no_bigram_across_hashtags_or_tags():
    f = shorts_terms.short_terms("Labubu haul #blindbox #pistachio", ["labubu", "pop mart"], ["blindbox"],
                                 "the cutest pistachio labubu")
    assert "labubu" in f["title"] and "blindbox pistachio" not in f["title"]
    assert "labubu pop" not in f["tags"] and "pop mart" in f["tags"]
    assert f["hashtags"] == {"blindbox"}
    assert "pistachio labubu" in f["description"]


def test_looks_english():
    assert shorts_terms.looks_english("Trying the viral dubai chocolate bar #shorts")
    assert not shorts_terms.looks_english("Jugamos el primer juego de la casa embrujada")
    assert not shorts_terms.looks_english("Ловушка для читера в игре")
    assert not shorts_terms.looks_english("labubu haul", language="es")


def test_rising_terms_counts_channels_once_and_weights_fields():
    rows = [_short(i, "food", AS_OF, f"tanghulu {_w(i)}") for i in range(4)]
    rows += [_short(10 + i, "food", AS_OF, "mukbang", channel="spam") for i in range(9)]   # one channel
    rows += [_short(20 + i, "food", AS_OF, "dessert", description="kunafa kunafa") for i in range(6)]
    df = shorts_terms.rising_terms(_frame(rows), AS_OF, CFG).set_index("term")
    assert df.loc["tanghulu", "channels"] == 4 and df.loc["tanghulu", "status"] == "warming up"
    assert "mukbang" not in df.index                 # 9 Shorts but one channel
    assert "kunafa" not in df.index                  # only ever in descriptions
    assert df.loc["tanghulu", "found_in"] == "title 4"


def test_rising_needs_lift_once_there_is_a_baseline():
    rows, i = [], 0
    for d in range(3, 10):                       # a week of older uploads: matcha everywhere, no tanghulu
        for _ in range(5):
            rows.append(_short(i, "food", AS_OF - timedelta(days=d), f"matcha {_w(i)}", channel=f"c{i % 8}"))
            i += 1
    for k in range(16):                          # now: tanghulu shows up, matcha as common as before
        rows.append(_short(i, "food", AS_OF, f"{'matcha' if k % 2 else 'tanghulu'} {_w(i)}", channel=f"c{i % 8}"))
        i += 1
    df = shorts_terms.rising_terms(_frame(rows), AS_OF, CFG).set_index("term")
    assert df.loc["tanghulu", "status"] == "new" and df.loc["tanghulu", "lift"] > 1.5
    assert "matcha" not in df.index              # steady, not rising


def test_search_query_and_boilerplate_hashtags_are_not_trends(monkeypatch):
    monkeypatch.setattr(shorts_terms.quality, "query_terms", lambda: {"blind box", "blind", "box", "blindbox"})
    rows = [_short(i, "toys", AS_OF, "skullpanda" if i == 0 else f"blind box {_w(i)}",
                   hashtags=["blindbox", "shortsfeed", "skullpanda"]) for i in range(5)]
    df = shorts_terms.rising_terms(_frame(rows), AS_OF, CFG)
    assert list(df["term"]) == ["skullpanda"]


def test_pasted_tags_no_title_says_are_dropped():
    rows = [_short(i, "tech", AS_OF, _w(i), hashtags=["zorbtech"]) for i in range(5)]
    assert shorts_terms.rising_terms(_frame(rows), AS_OF, CFG).empty
    assert not shorts_terms.rising_terms(_frame(rows), AS_OF, {**CFG, "min_titles": 0}).empty


def test_joined_hashtag_merges_with_spaced_term_and_duplicates_collapse():
    rows = [_short(i, "food", AS_OF, "dubai chocolate bar", hashtags=["dubaichocolate"]) for i in range(4)]
    df = shorts_terms.rising_terms(_frame(rows), AS_OF, CFG)
    assert list(df["term"]) == ["dubai chocolate"]   # not "dubaichocolate", "chocolate bar", "dubai" too
    assert df.iloc[0]["found_in"] == "title 4 · hashtags 4"


def test_non_english_and_trending_are_skipped():
    rows = [_short(i, "food", AS_OF, "tanghulu", language="es") for i in range(4)]
    rows += [_short(10 + i, "trending", AS_OF, "tanghulu") for i in range(4)]
    assert shorts_terms.rising_terms(_frame(rows), AS_OF, CFG).empty


def test_watchlist_phrase_is_shown_past_the_per_category_cap(monkeypatch):
    monkeypatch.setattr(shorts_terms.quality, "allowlist", lambda: frozenset({"in this town"}))
    rows = []
    # A broad tag in 6 big channels outranks the format, which only 3 small channels use.
    for i in range(6):
        rows.append(_short(i, "memes_formats", AS_OF, f"roblox animation {_w(i)}", views=100000))
    for i in range(10, 13):
        rows.append(_short(i, "memes_formats", AS_OF, f"In this town, {_w(i)}", views=100))
    out = shorts_terms.rising_terms(_frame(rows), as_of=AS_OF, cfg={**CFG, "max_per_category": 1})
    assert out["term"].tolist() == ["roblox animation", "in this town"]
