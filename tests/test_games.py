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
