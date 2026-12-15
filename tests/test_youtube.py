from trendscope.ingest import youtube


def _video(vid, views):
    return {"id": vid,
            "snippet": {"title": f"labubu haul {vid}", "channelTitle": "c", "publishedAt": "2026-06-29T10:00:00Z",
                        "tags": ["labubu", "blindbox"], "description": "d"},
            "statistics": {"viewCount": str(views), "likeCount": "5", "commentCount": "1"}}


def test_ingest_skips_without_key(monkeypatch):
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    posts, stats = youtube.ingest()
    assert posts.empty and stats.empty


def test_ingest_builds_posts_and_stats(monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "k")
    monkeypatch.setattr(youtube, "categories", lambda: {"toys": {"youtube_queries": ["blind box"]}})
    monkeypatch.setattr(youtube, "_recent_ids", lambda: ["old1"])
    calls = []

    def fake_get_json(url, params=None, **_):
        calls.append(url.rsplit("/", 1)[-1])
        if url.endswith("/search"):
            return {"items": [{"id": {"videoId": "a"}}, {"id": {"videoId": "b"}}]}
        if params.get("chart"):
            return {"items": [_video("t1", 900)]}
        return {"items": [_video(i, 100) for i in params["id"].split(",")]}

    monkeypatch.setattr(youtube, "get_json", fake_get_json)
    posts, stats = youtube.ingest()
    assert calls.count("search") == 1                      # 100 quota units
    assert set(posts["id"]) == {"yt_a", "yt_b", "yt_t1"}   # old1 is a stats-only re-check
    assert set(stats["video_id"]) == {"a", "b", "old1", "t1"}
    assert posts.set_index("id").loc["yt_t1", "category"] == "trending"
