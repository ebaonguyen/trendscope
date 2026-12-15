from trendscope.ingest import charts


def test_charts_keep_keyless_sources_and_skip_missing_keys(monkeypatch):
    for k in ("TMDB_API_KEY", "TRAKT_CLIENT_ID", "LASTFM_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(charts, "load_config", lambda: {})

    def fake_get_json(url, params=None, json=None, **_):
        if "apple.com" in url:
            return {"feed": {"results": [{"name": "Song A", "artistName": "X", "url": "u", "artworkUrl100": "i"}]}}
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

        def raise_for_status(self):
            pass

    monkeypatch.setattr(charts._session, "get", lambda *a, **k: Resp())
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
