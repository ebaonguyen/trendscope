import pandas as pd

from trendscope.ingest import steam, twitch


def test_steam_ingest_uses_cached_and_store_names(monkeypatch):
    monkeypatch.setattr(steam, "_known_names", lambda: {10: "Counter-Strike 2"})
    looked_up = []

    def fake_get_json(url, params=None, **_):
        if url == steam.FEATURED:
            return {"top_sellers": {"items": [{"id": 20, "name": "Hollow Knight: Silksong"}]},
                    "new_releases": {"items": []}}
        if url == steam.CHARTS:
            return {"response": {"ranks": [
                {"rank": 1, "appid": 10, "concurrent_in_game": 900000, "peak_in_game": 1200000},
                {"rank": 2, "appid": 20, "concurrent_in_game": 300000, "peak_in_game": 500000},
                {"rank": 3, "appid": 30, "concurrent_in_game": 1000, "peak_in_game": 2000}]}}
        looked_up.append(params["appids"])
        return {"30": {"success": True, "data": {"name": "Tiny Game"}}}

    monkeypatch.setattr(steam, "get_json", fake_get_json)
    out = steam.ingest()
    players = out["steam_players"].set_index("appid")
    assert players.loc[10, "name"] == "Counter-Strike 2"           # from cache, no lookup
    assert players.loc[20, "name"] == "Hollow Knight: Silksong"    # from the store chart
    assert players.loc[30, "name"] == "Tiny Game" and looked_up == [30]
    assert set(out["steam_apps"]["appid"]) == {20, 30}             # only new names get cached
    assert out["steam_featured"].iloc[0]["chart"] == "top_sellers"


def test_twitch_skips_without_credentials(monkeypatch):
    monkeypatch.delenv("TWITCH_CLIENT_ID", raising=False)
    monkeypatch.delenv("TWITCH_CLIENT_SECRET", raising=False)
    assert twitch.ingest().empty


def test_twitch_sums_viewers_per_game(monkeypatch):
    monkeypatch.setenv("TWITCH_CLIENT_ID", "id")
    monkeypatch.setenv("TWITCH_CLIENT_SECRET", "secret")
    monkeypatch.setattr(twitch, "_token", lambda *_: "tok")

    def fake_get_json(url, params=None, headers=None, **_):
        assert headers["Authorization"] == "Bearer tok"
        if url.endswith("/games/top"):
            return {"data": [{"id": "1", "name": "Minecraft"}]}
        return {"data": [{"viewer_count": 100}, {"viewer_count": 50}]}

    monkeypatch.setattr(twitch, "get_json", fake_get_json)
    df = twitch.ingest()
    assert df.iloc[0]["name"] == "Minecraft" and df.iloc[0]["viewers"] == 150 and df.iloc[0]["live_channels"] == 2


def test_steam_search_parses_store_rows(monkeypatch):
    html = ('<a href="x" data-ds-appid="111" data-ds-itemkey="App_111"><span class="title">Rob &amp; Run</span>'
            '<div class="search_released responsive_secondrow">Dec 3, 2026</div></a>'
            '<a data-ds-appid="222,333" class="r"><span class="title">Bundle</span></a>')
    monkeypatch.setattr(steam, "get_json", lambda *a, **k: {"results_html": html})
    rows = steam._search("popularnew", 50)
    assert rows[0] == {"appid": 111, "name": "Rob & Run", "released": "Dec 3, 2026"}
    assert rows[1]["appid"] == 222 and rows[1]["released"] is None


def test_steam_tracks_new_releases_and_watchlist(monkeypatch):
    from datetime import UTC, datetime
    monkeypatch.setattr(steam, "_watchlist", lambda *_: {999})
    monkeypatch.setattr(steam, "_search", lambda f, n: [{"appid": 50, "name": "Indie Hit", "released": "Dec 1, 2026"}]
                        if f == "popularnew" else [])
    counts = {10: 900000, 50: 4000, 999: 120}
    monkeypatch.setattr(steam, "_current_players", lambda a: counts.get(a))
    names = {10: "Counter-Strike 2"}
    df = steam.track(datetime.now(UTC), names, [10], [{"appid": 77, "chart": "new_releases"}]).set_index("appid")
    assert df.loc[50, "players"] == 4000 and df.loc[50, "lists"] == "popularnew" and df.loc[50, "name"] == "Indie Hit"
    assert df.loc[999, "lists"] == "watchlist" and 77 not in df.index   # no player count -> skipped
    assert names[50] == "Indie Hit"                                      # new name is passed back for caching


def test_roblox_merges_charts_watchlist_and_details(monkeypatch):
    from trendscope.ingest import roblox
    monkeypatch.setattr(roblox, "_cfg", lambda: {"sorts": ["top-trending"]})
    monkeypatch.setattr(roblox, "_watchlist", lambda *_: {3, 1})

    def fake_get_json(url, params=None, **_):
        if url.endswith("get-sorts"):
            return {"sorts": [{"sortId": "up-and-coming"}, {"sortId": "sponsored"}]}
        if url.endswith("get-sort-content"):
            return {"games": [{"universeId": 1 if params["sortId"] == "top-trending" else 2,
                               "name": "Chart Name", "playerCount": 100}]}
        assert set(params["universeIds"].split(",")) == {"1", "2", "3"}
        return {"data": [{"id": 1, "name": "[UPD] Rob Run", "playing": 150, "visits": 10, "favoritedCount": 2,
                          "created": "2026-11-20T00:00:00Z", "genre": "All",
                          "creator": {"id": 77, "name": "Rob Studio", "type": "Group"},
                          "description": "Run from Rob! " + "x" * 900},
                         {"id": 3, "name": "Old Game", "playing": 700, "visits": 99}]}

    monkeypatch.setattr(roblox, "get_json", fake_get_json)
    df = roblox.ingest().set_index("universe_id")
    assert set(df.index) == {1, 2, 3}
    assert df.loc[1, "players"] == 150 and df.loc[1, "name"] == "[UPD] Rob Run" and df.loc[1, "chart"] == "top-trending"
    assert df.loc[2, "chart"] == "up-and-coming" and df.loc[2, "players"] == 100    # discovered sort, no details
    assert df.loc[3, "chart"] == "watchlist" and df.loc[3, "players"] == 700
    assert df.loc[1, "creator_id"] == 77 and df.loc[1, "creator_type"] == "Group" and df.loc[1, "genre"] == "All"
    assert df.loc[1, "description"].startswith("Run from Rob!") and len(df.loc[1, "description"]) == 500
    assert pd.isna(df.loc[3, "creator_id"]) and pd.isna(df.loc[3, "description"])  # no creator in the payload


def test_rank_rising_prefers_growth_over_size():
    import pandas as pd

    from trendscope.ml.games_rising import clean_name, rank_rising
    rows = []
    for d, players in [("2026-12-10", {"giant": 300000, "climber": 2000, "tiny": 10, "flat": 5000, "fading": 9000}),
                       ("2026-12-17", {"giant": 450000, "climber": 8000, "tiny": 80, "flat": 5100, "fading": 3000,
                                       "newcomer": 6000, "new_giant": 200000})]:
        for gid, p in players.items():
            rows.append({"platform": "roblox", "id": gid, "date": d, "name": f"[UPD] {gid} 🎄", "players": p,
                         "age_days": 10 if gid.startswith("new") else 400, "url": f"u/{gid}"})
    out = rank_rising(pd.DataFrame(rows))
    assert list(out["game"]) == ["climber", "new_giant", "newcomer"]
    # giant: established; tiny: under min players; flat/fading: not growing
    assert out.loc[0, "status"] == "rising" and out.loc[0, "growth"] == 3.0 and out.loc[0, "days_compared"] == 7
    assert set(out.loc[1:, "status"]) == {"new"}
    assert clean_name("[UPD 3.97🔌] Spin and Hide") == "Spin and Hide" and clean_name("🎄") == "🎄"
