import json

import pytest

from trendscope.ingest import charts


def test_charts_keep_keyless_sources_and_skip_missing_keys(monkeypatch):
    for env in charts.KEYS.values():
        monkeypatch.delenv(env, raising=False)
    monkeypatch.setattr(charts, "load_config", lambda: {"charts": {"size": 50, "country": "us"}})

    def fake_get_json(url, params=None, json=None, **_):
        if "apple.com" in url:
            return {"feed": {"results": [{"name": "Song A", "artistName": "X", "url": "u", "artworkUrl100": "i"}]}}
        if any(h in url for h in ("bsky.app", "mastodon", "polymarket")):
            return []
        if "anilist" in url:
            assert json["variables"]["n"] == 50
            return {"data": {"Page": {"media": [{"title": {"english": None, "romaji": "Anime R"}, "trending": 321}]}}}
        return {"works": [{"title": "Book", "key": "/works/OL1W", "author_name": ["A"], "cover_i": 7}]}

    monkeypatch.setattr(charts, "get_json", fake_get_json)
    def outage(c):
        raise ConnectionError("down")

    # an outage must not drop the rest (and keeps the test off the network)
    monkeypatch.setattr(charts, "COLLECTORS", [outage if f is charts.google_trending else f for f in charts.COLLECTORS])
    df = charts.ingest().set_index("title")
    assert set(df["source"]) == {"apple_music", "apple_podcasts", "apple_apps", "anilist", "openlibrary"}
    assert df.loc["Anime R", "value"] == 321 and df.loc["Book", "rank"] == 1
    assert (df.loc[df["source"] == "apple_apps", "category"] == "apps").all()


def test_google_trending_parses_rss(monkeypatch):
    xml = b"""<rss xmlns:ht="https://trends.google.com/trending/rss"><channel>
      <item><title>dubai chocolate</title><ht:approx_traffic>2,000+</ht:approx_traffic></item>
      <item><title>odd</title><ht:approx_traffic>n/a</ht:approx_traffic></item></channel></rss>"""

    class Resp:
        content = xml

    monkeypatch.setattr(charts, "fetch", lambda *a, **k: Resp())
    rows = charts.google_trending({"country": "us"})
    assert rows[0]["title"] == "dubai chocolate" and rows[0]["value"] == 2000.0
    assert rows[1]["value"] is None and rows[0]["category"] == "search_trends"


def test_trakt_uses_watchers(monkeypatch):
    monkeypatch.setenv("TRAKT_CLIENT_ID", "cid")

    def fake_get_json(url, headers=None, **_):
        assert headers["trakt-api-key"] == "cid"
        kind = "movie" if "movies" in url else "show"
        return [{"watchers": 42, kind: {"title": f"T {kind}", "ids": {"slug": "t"}}}]

    monkeypatch.setattr(charts, "get_json", fake_get_json)
    rows = charts.trakt({"size": 10})
    assert [(r["chart"], r["value"]) for r in rows] == [("movies", 42), ("shows", 42)]


def test_google_trending_categories_maps_page_data(monkeypatch):
    def trend(title, vol, cats):
        return [title, None, "US", [1], None, None, vol, None, 500, [], cats, [], title]

    data = [None, [trend("wicked", 50000, [4]), trend("lakers", 900000, [17]),
                   trend("labubu", 20000, [8, 16]), trend("zelda", 100000, [6, 4]), trend("x", None, [4])]]
    page = f"<script>AF_initDataCallback({{key: 'ds:0', hash: '1', data:{json.dumps(data)}, sideChannel: {{}}}});</script>"

    class Resp:
        text = page

    monkeypatch.setattr(charts, "fetch", lambda *a, **k: Resp())
    c = {"country": "us", "size": 2, "google_categories": {4: "media_entertainment", 6: "games", 8: "activities_hobbies"}}
    rows = [(r["category"], r["rank"], r["title"], r["value"]) for r in charts.google_trending_categories(c)]
    assert rows == [("games", 1, "zelda", 100000.0), ("media_entertainment", 1, "zelda", 100000.0),
                    ("media_entertainment", 2, "wicked", 50000.0), ("activities_hobbies", 1, "labubu", 20000.0)]

    Resp.text = "<html>consent</html>"
    with pytest.raises(ValueError):
        charts.google_trending_categories(c)


def test_bluesky_trending_maps_categories_and_skips_unmapped(monkeypatch):
    trends = [
        {"displayName": "Dune: Part Three hits theaters", "category": "entertainment", "postCount": 332,
         "link": "/profile/did:plc:x/feed/abc"},
        {"displayName": "Big game tonight", "category": "sports", "postCount": 9000, "link": "/f/1"},
        {"displayName": "Epstein files release", "category": "politics", "postCount": 4471, "link": "/f/2"},
        {"displayName": "Elder millennials meme", "category": "culture", "postCount": 0, "link": ""},
    ]
    monkeypatch.setattr(charts, "get_json", lambda url, **_: {"trends": trends})
    rows = charts.bluesky_trending({"size": 50, "bluesky_categories": {"culture": None}})
    got = [(r["category"], r["rank"], r["title"], r["value"], r["url"]) for r in rows]
    assert got == [("media_entertainment", 1, "Dune: Part Three hits theaters", 332.0,
                    "https://bsky.app/profile/did:plc:x/feed/abc"),
                   ("society", 1, "Epstein files release", 4471.0, "https://bsky.app/f/2")]


def test_mastodon_links_sum_two_days_of_accounts(monkeypatch):
    link = {"title": " Story ", "provider_name": "PBS News", "url": "https://pbs.org/a",
            "history": [{"day": "2", "uses": "113", "accounts": "110"}, {"day": "1", "uses": "3", "accounts": "3"},
                        {"day": "0", "uses": "50", "accounts": "50"}]}
    calls = []

    def fake_get_json(url, params=None, **_):
        calls.append(params["offset"])
        return [link]  # a short page: no second request

    monkeypatch.setattr(charts, "get_json", fake_get_json)
    rows = charts.mastodon_links({"size": 50})
    assert calls == [0]
    assert (rows[0]["title"], rows[0]["creator"], rows[0]["value"], rows[0]["category"]) == \
        ("Story", "PBS News", 113.0, "society")


def test_polymarket_ranks_per_tag(monkeypatch):
    def fake_get_json(url, params=None, **_):
        assert params["order"] == "volume24hr" and params["closed"] == "false"
        return [{"title": f"{params['tag_slug']} A", "slug": "a", "volume24hr": 1200.5}, {"title": "B", "slug": "b"}]

    monkeypatch.setattr(charts, "get_json", fake_get_json)
    rows = charts.polymarket({"size": 50, "polymarket_tags": {"pop-culture": None}})
    assert [(r["chart"], r["rank"], r["title"], r["value"]) for r in rows] == \
        [("politics", 1, "politics A", 1200.5), ("politics", 2, "B", None)]
    assert rows[0]["url"] == "https://polymarket.com/event/a" and rows[0]["category"] == "society"


def test_nyt_most_viewed(monkeypatch):
    monkeypatch.setenv("NYT_API_KEY", "k")
    result = {"title": "Headline", "section": "U.S.", "url": "https://nyt.com/x",
              "media": [{"media-metadata": [{"url": "https://img/1.jpg"}]}]}

    def fake_get_json(url, params=None, **_):
        assert params["api-key"] == "k"
        return {"results": [result, {"title": "Two", "media": []}]}

    monkeypatch.setattr(charts, "get_json", fake_get_json)
    rows = charts.nyt({"size": 50})
    assert [(r["rank"], r["title"], r["creator"], r["image_url"]) for r in rows] == \
        [(1, "Headline", "U.S.", "https://img/1.jpg"), (2, "Two", None, None)]
