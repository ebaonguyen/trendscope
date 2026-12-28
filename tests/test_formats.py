"""Established meme formats: "in this town" is found, pasted tag blocks ("funnyvideo finger") aren't."""
from datetime import date, timedelta

import pandas as pd

from trendscope.ml import formats

AS_OF = date(2026, 12, 26)


def _post(i, title, tags=(), category="memes_formats", day=0, views=1000, channel=None):
    text = " | ".join([title, *tags])
    return {"post_id": f"{title}-{i}-{category}", "category": category, "channel": channel or f"{title}-{i}",
            "date": AS_OF - timedelta(days=day), "title": title, "text": text, "score": views}


def _posts(*groups):
    filler = [_post(i, f"unrelated clip number{i}", category=c, day=i % 14, views=500, channel=f"filler{c}{i}")
              for c in ("memes_formats", "memes_internet", "gaming") for i in range(40)]
    return pd.DataFrame([r for g in groups for r in g] + filler)


def _town():
    """Six channels per spelling and category: under the 12-account bar each way, 12 together."""
    spaced = [_post(i, "In this town, nobody blinks", ["inthistown"] if i < 2 else [], day=i, views=9000)
              for i in range(8)]
    joined = [_post(i, "The bunny is back", ["inthistown"], category="memes_internet", day=i, views=9000)
              for i in range(4)]
    return spaced + joined


def test_counts_every_spelling_and_meme_category_together():
    out = formats.still_popular(_posts(_town()), AS_OF).set_index("term")
    assert list(out.index) == ["in this town"]
    assert out.loc["in this town", "channels"] == 12
    assert out.loc["in this town", "hashtag_channels"] == 6


def test_pasted_tags_are_not_a_format():
    pasted = [_post(i, f"my clip {i}", ["funnyvideo finger", "funnyvideofinger"], day=i, views=90_000) for i in range(13)]
    assert formats.still_popular(_posts(pasted), AS_OF).empty


def test_title_phrase_without_a_hashtag_is_not_a_format():
    said = [_post(i, "wait for it bro", day=i, views=90_000) for i in range(13)]
    assert formats.still_popular(_posts(said), AS_OF).empty


def test_needs_views_recency_and_mostly_memes():
    base = _town()
    assert formats.still_popular(_posts([{**p, "score": 1} for p in base]), AS_OF).empty
    assert formats.still_popular(_posts([p for p in base if p["date"] < AS_OF - timedelta(days=3)]), AS_OF).empty
    game = [_post(i, "In this town the game", ["inthistown"], category="gaming", day=i % 14, views=9000, channel=f"g{i}")
            for i in range(12)]
    assert formats.still_popular(_posts(base, game), AS_OF).empty


def test_reads_nothing_after_as_of():
    posts = _posts(_town())
    later = _posts([_post(i, "Later thing here", ["laterthing"], day=-1 - i % 3, views=9000) for i in range(20)])
    a = formats.still_popular(posts, AS_OF)
    b = formats.still_popular(pd.concat([posts, later[later["date"] > AS_OF]]), AS_OF)
    pd.testing.assert_frame_equal(a, b)


def test_same_shorts_become_one_row_named_after_the_opening_phrase():
    copies = [_post(i, "Boom Clap | Vice City", ["boomclap", "vicecity"], day=i, views=9000, channel=f"c{i}") for i in range(12)]
    out = formats.still_popular(_posts(copies), AS_OF)
    assert out["term"].tolist() == ["boom clap"]
    assert out["also"].tolist() == [["vice city"]]


def test_ranked_by_channels_from_the_rising_bar_up_and_never_twice():
    found = formats.still_popular(_posts(_town()), AS_OF)
    board = pd.DataFrame({"term": ["zelda movie"], "category": ["movies"], "trend_score": [12.0], "variants": [[]]})
    out = formats.add_to_board(board, found)
    assert out["term"].tolist() == ["zelda movie", "in this town"]
    assert out["still_popular"].tolist() == [False, True]
    assert out["trend_score"].iloc[1] == 11.43  # 12 channels
    assert formats.add_to_board(board, found.assign(channels=10))["trend_score"].iloc[1] == 10.0  # just qualifies
    rising = board.assign(term="inthistown")
    assert formats.add_to_board(rising, found)["term"].tolist() == ["inthistown"]
    assert formats.add_to_board(pd.DataFrame(), found)["term"].tolist() == ["in this town"]


def test_a_month_old_format_is_still_listed():
    old = [_post(i, "In this town, nobody blinks", ["inthistown"], day=i, views=9000) for i in range(45)]
    for day in (0, 7, 14):  # 31 to 45 days after it began
        out = formats.still_popular(_posts(old), AS_OF - timedelta(days=day))
        assert out["term"].tolist() == ["in this town"]
