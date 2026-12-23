"""Meme candidate rules on made-up posts. These check the logic; they say nothing about real-world accuracy."""
from datetime import date, timedelta

import pandas as pd
import pytest

from trendscope.ml import memes, quality

AS_OF = date(2026, 12, 20)
CATS = ["gaming", "food", "beauty", "roblox"]
FILLER = ["quiet lake sunrise", "vintage radio repair", "garden shed paint", "marathon pacing tips", "pottery glaze test"]


@pytest.fixture(autouse=True)
def _no_config(monkeypatch):
    monkeypatch.setattr(memes, "allowlist", lambda: frozenset())
    monkeypatch.setattr(quality, "query_terms", lambda: frozenset())
    monkeypatch.setattr(quality, "blocklist", lambda: frozenset({"official"}))


def _post(i, day, text, author=None, category="gaming", source="youtube", score=1):
    return {"post_id": f"{source}{i}", "date": day, "source": source, "category": category, "author": author or f"{source}-u{i}",
            "title": text, "text": text, "score": score, "url": f"https://x.test/{i}"}


def _background(source="youtube", days=20, per_day=30, start=100_000):
    """Ordinary posts, the same every day, so nothing in them rises."""
    return [_post(start + d * per_day + n, AS_OF - timedelta(days=d), f"{FILLER[n % 5]} part{n}x{d}", category=CATS[n % 4], source=source)
            for d in range(days) for n in range(per_day)]


def _spread(phrase, n=16, cats=CATS, days=3, source="youtube", start=0, same_text=False):
    return [_post(start + i, AS_OF - timedelta(days=i % days), phrase if same_text else f"{phrase} | clip{i} zq{i}",
                  category=cats[i % len(cats)], source=source) for i in range(n)]


def _find(rows, **cfg):
    return memes.find(pd.DataFrame(rows), AS_OF, cfg).set_index("topic")


def test_spreading_phrase_is_a_candidate_and_steady_phrases_are_not():
    out = _find(_background() + _spread("wobble goblin"))
    assert out.loc["wobble goblin", "status"] == "candidate"
    assert out.loc["wobble goblin", "accounts"] == 16
    assert not set(FILLER) & set(out.index)


def test_hashtag_and_spaced_spelling_are_one_phrase():
    assert set(memes.phrases("wobble goblin")) & set(memes.phrases("#wobblegoblin")) == {"wobblegoblin"}
    half = _spread("wobble goblin", 8) + _spread("#wobblegoblin", 8, start=50)
    out = _find(_background() + half)
    assert out.loc["wobble goblin", "accounts"] == 16


@pytest.mark.parametrize("rows, code", [
    (_spread("wobble goblin", same_text=True), "copied"),
    (_spread("wobble goblin", days=1), "one_day_burst"),
    (_spread("wobble goblin", cats=["gaming"]), "narrow"),
    (_spread("christmas goblin"), "seasonal"),
    (_spread("official trailer"), "everyday"),
])
def test_each_rejection_names_its_reason(rows, code):
    out = _find(_background() + rows, seasonal_words=["christmas"])
    row = out[out["failed"].map(lambda f: code in f)]
    assert len(row) and (row["status"] == "rejected").all() and row["reason"].str.len().min() > 10


def test_copies_with_enough_independent_versions_still_pass():
    """The leaderboard rejects mostly copied text; here copying is fine once enough people made their own version."""
    copied = _spread("wobble goblin original clip", 14, same_text=True)
    own = _spread("wobble goblin", 6, start=50)
    row = _find(_background() + copied + own).loc["wobble goblin"]
    assert row["status"] == "candidate" and row["copied_share"] > 0.5 and row["confidence"] == "low"


def test_our_own_search_phrase_is_rejected(monkeypatch):
    monkeypatch.setattr(quality, "query_terms", lambda: frozenset({"wobble goblin"}))
    assert "search_artifact" in _find(_background() + _spread("wobble goblin")).loc["wobble goblin", "failed"]


def test_near_miss_is_listed_and_does_not_change_what_passes():
    rows = _background() + _spread("wobble goblin")
    g2 = _find(rows).loc["wobble goblin", "g2"]
    strict = {"min_g2": g2 + 1}
    near = _find(rows, near_miss_g2=g2 - 1, **strict).loc["wobble goblin"]
    assert near["status"] == "rejected" and near["failed"] == ["not_rising"] and "days of history" in near["reason"]
    assert "wobble goblin" not in _find(rows, near_miss_g2=g2 + 0.5, **strict).index


def test_two_platforms_confirm():
    rows = (_background() + _background("bluesky", start=500_000) + _spread("wobble goblin")
            + _spread("wobble goblin", source="bluesky"))
    row = _find(rows).loc["wobble goblin"]
    assert row["status"] == "confirmed" and sorted(row["sources"]) == ["bluesky", "youtube"]


def test_future_posts_never_change_the_answer():
    rows = _background() + _spread("wobble goblin")
    later = [_post(900 + i, AS_OF + timedelta(days=1 + i % 3), "wobble goblin later", category=CATS[i % 4]) for i in range(40)]
    pd.testing.assert_frame_equal(_find(rows), _find(rows + later))


def test_too_little_history_gives_no_candidates():
    assert _find(_background(days=6) + _spread("wobble goblin")).empty
    assert memes.find(pd.DataFrame(columns=list(_post(0, AS_OF, "x"))), AS_OF).empty


def test_history_keeps_one_run_per_day(tmp_path, monkeypatch):
    from trendscope import storage
    monkeypatch.setattr(storage, "MARTS_DIR", tmp_path)
    df = memes.find(pd.DataFrame(_background() + _spread("wobble goblin")), AS_OF)
    memes.write(df, AS_OF)
    memes.write(df, AS_OF)
    memes.write(df.assign(as_of=AS_OF + timedelta(days=1)), AS_OF + timedelta(days=1))
    assert len(pd.read_parquet(tmp_path / "meme_candidates_history.parquet")) == 2 * len(df)
