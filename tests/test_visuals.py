import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from trendscope.ml import visuals

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import glance  # noqa: E402

NOW = datetime(2026, 12, 15, tzinfo=UTC)


def test_pick_wiki_page_rejects_ambiguous_hits():
    disamb = {"title": "Astra", "index": 1, "pageprops": {"disambiguation": ""}}
    qualified = {"title": "Astra (rocket)", "index": 2}
    assert visuals.pick_wiki_page("astra", [disamb, qualified]) is None
    # Only the thing's own article: the brand is not the product.
    assert visuals.pick_wiki_page("crybaby pop mart", [{"title": "Pop Mart", "index": 1}]) is None
    assert visuals.pick_wiki_page("freeze dried candy", [{"title": "Freeze-dried candy", "index": 1}])
    assert visuals.pick_wiki_page("drop plushie", [{"title": "Plush toy", "index": 1}]) is None


def test_youtube_video_id():
    assert visuals.youtube_video_id("https://www.youtube.com/shorts/-TakdYTIvtc") == "-TakdYTIvtc"
    assert visuals.youtube_video_id("https://bsky.app/profile/x") is None


def test_build_visuals_priorities_and_cache():
    items = pd.DataFrame({"term": ["Rust", "rust", "matcha", "italian brainrot", "astra", "Counter-Strike 2"],
                          "game": [False, False, False, False, False, True]})
    posts = pd.DataFrame({"term": ["italian brainrot"], "source": ["youtube"], "score": [10],
                          "url": ["https://www.youtube.com/shorts/abcdefghijk"]})
    previous = pd.DataFrame([{"key": "matcha", "wiki_title": "Matcha", "wiki_description": "Powdered green tea",
                              "wiki_image": "https://upload.wikimedia.org/matcha.jpg",
                              "wiki_url": "https://en.wikipedia.org/wiki/Matcha",
                              "wiki_checked_at": NOW - timedelta(days=2)}])
    calls = []

    def lookup(term):
        calls.append(term)
        return None

    out = visuals.build_visuals(items, posts=posts, steam_ids={"rust": 252490, "counter-strike 2": 730},
                                previous=previous, lookup=lookup, now=NOW).set_index("key")
    assert len(out) == 5                                          # "Rust" and "rust" are one term
    assert pd.isna(out.loc["rust", "image_url"])                  # not a game: no Steam art
    assert "730/header.jpg" in out.loc["counter-strike 2", "image_url"]
    assert out.loc["matcha", "image_source"] == "wikipedia"       # reused from cache
    assert out.loc["matcha", "description"] == "Powdered green tea"
    assert out.loc["italian brainrot", "image_url"].endswith("/abcdefghijk/hqdefault.jpg")
    assert "matcha" not in calls and "astra" in calls and "Counter-Strike 2" not in calls


def test_build_visuals_survives_lookup_errors_and_budget():
    def boom(term):
        raise ConnectionError("offline")

    items = pd.DataFrame({"term": ["a", "b"], "game": False})
    out = visuals.build_visuals(items, lookup=boom, now=NOW, max_lookups=1)
    assert out["image_url"].isna().all()
    assert out["wiki_checked_at"].notna().sum() == 1              # "b" waits for the next run


def test_glance_cards_escape_and_fall_back():
    board = pd.DataFrame({"term": ["<b>x</b>", "matcha"], "category": ["food_desserts", "food_desserts"],
                          "trend_score": [50.0, 20.0], "velocity": [1.0, 0.5], "is_new": [False, True],
                          "sources": [["bluesky"], ["wikipedia"]]})
    html = glance.spotlight_html(board, pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), {}, {})
    assert "&lt;b&gt;x&lt;/b&gt;" in html and "<b>x</b>" not in html
    assert "class=\"tg-img\"" not in html                                 # no picture, no stand-in
    assert "+100%" in html and "NEW" in html
    assert glance.growth_label(5.0) == ("▲ 32×", False)
    assert glance.growth_label(5.0, pd.Series([True]).iloc[0]) == ("NEW", True)   # numpy bool from parquet
    assert 'href=""' not in glance._strip([{"title": "g", "link": float("nan")}])


def test_stage_and_charts():
    assert glance.stage(1.0, 0.5, False) == "Accelerating"
    assert glance.stage(1.0, -0.5, False) == "Peaking"
    assert glance.stage(-1.0, 0, False) == "Fading"
    assert glance.stage(0.1, 0, False) == "Steady"
    assert glance.stage(0.1, 0, True) == "New"
    scores = pd.DataFrame({"term": ["a", "b"], "category": "x", "source": "bluesky", "velocity": [1.0, 0.0],
                           "zscore": [3.0, 1e6], "accel": [1.0, 0.0], "is_new": [False, True]})
    assert glance.momentum_map(scores, {"a"}).data[0].x.max() == 10    # huge z-scores are capped
    ts = pd.DataFrame({"date": pd.to_datetime(["2026-12-01", "2026-12-03"]), "source": "bluesky",
                       "term": "a", "value": [2.0, 4.0], "docs": [1.0, 2.0]})
    z = glance.takeoff_heatmap(ts, ["a"]).data[0].z
    assert z[0][-1] == 1 and z[0][-2] == 0                             # a missing post day is zero


def test_trend_table_rows():
    view = pd.DataFrame({"term": ["a", "b"], "category": ["food_desserts", "games"], "stage": ["New", "Peaking"],
                         "velocity": [5.0, 1.0], "trend_score": [50.0, 20.0], "sources": [["bluesky"], ["reddit"]]})
    t = glance.trend_table(view, pd.DataFrame(), pd.DataFrame(), {"bluesky": "Bluesky"})
    assert pd.isna(t.loc[0, "growth"]) and t.loc[1, "growth"] == 100   # no % for brand-new terms
    assert t.loc[0, "sources"] == ["Bluesky"] and t.loc[0, "category"] == "Food desserts"


def test_compare_chart_scales_each_term_to_its_peak():
    ts = pd.DataFrame({"date": ["2026-01-01", "2026-01-02"] * 2, "source": "wikipedia",
                       "term": ["a", "a", "b", "b"], "value": [5, 10, 100, 50], "docs": None})
    fig = glance.compare_chart(ts, ["a", "b"], days=2)
    assert [list(t.y) for t in fig.data] == [[50, 100], [100, 50]]
    assert glance.compare_chart(ts, []) is None


def test_header_marks_stale_data():
    assert "stale" in glance.header_html(pd.Timestamp("2026-01-01"), stale=True)
    assert "Updated Jan 01" in glance.header_html(pd.Timestamp("2026-01-01"))
