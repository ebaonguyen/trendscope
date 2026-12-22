"""Trend scope regression tests (trendscope/ml/scope.py). Synthetic fixtures only: no network, no real data."""
from datetime import date, timedelta

import pandas as pd
import pytest

from trendscope.ml import scope

AS_OF = date(2026, 12, 19)
S = scope.settings()  # the shipped config/sources.yaml thresholds


def snap(games: list[dict], days: int = 5) -> pd.DataFrame:
    """Roblox snapshots: each game is seen on the last `days` days, players growing by `growth` overall."""
    rows = []
    for i, g in enumerate(games):
        for d in range(days):
            frac = d / max(days - 1, 1)
            rows.append({"signal_date": AS_OF - timedelta(days=days - 1 - d), "universe_id": g.get("id", i + 1),
                         "game": g["name"], "players": int(g.get("players", 2000) * (1 + g.get("growth", 0) * frac)),
                         "created": pd.Timestamp(g.get("created", "2026-06-01"), tz="UTC"),
                         "creator_id": g.get("creator"), "description": g.get("description")})
    return pd.DataFrame(rows)


def posts(source: str, texts: list[str], start: date | None = None, authors: list[str] | None = None) -> list[dict]:
    start = start or AS_OF - timedelta(days=len(texts) - 1)
    return [{"post_id": f"{source}_{abs(hash((t, i)))}", "source": source,
             "author": (authors or [f"{source}_user{i}" for i in range(len(texts))])[i],
             "date": min(start + timedelta(days=i), AS_OF), "text": t} for i, t in enumerate(texts)]


def levels(rows: list[tuple]) -> pd.DataFrame:
    """(source, term, first_day, last_day, value) -> one row per day."""
    out = []
    for src, term, d0, d1, v in rows:
        d = d0
        while d <= d1:
            out.append({"date": d, "source": src, "term": term, "value": float(v)})
            d += timedelta(days=1)
    return pd.DataFrame(out, columns=["date", "source", "term", "value"])


def run(games=(), post_rows=(), level_rows=(), board=None, **cfg):
    inp = scope.Inputs(snap(list(games)) if games else pd.DataFrame(),
                       pd.DataFrame(list(post_rows), columns=["post_id", "source", "author", "date", "text"]),
                       levels(list(level_rows)), board)
    out = scope.run(inp, AS_OF, {**S, **cfg})
    return out["trend_scope"].set_index("topic"), out


# ---------- title parsing ----------

@pytest.mark.parametrize("name,fmt,subject", [
    ("[🎄] Steal a Brainrot", "steal a ...", "brainrot"),
    ("Steal An Egg", "steal a ...", "egg"),
    ("Brookhaven 🏡RP", "... rp", "brookhaven"),
    ("99 Nights in the Forest 🔦", "N nights ...", "in the forest"),
    ("[W4] +1 Speed Keyboard Escape", "+1 ...", "speed keyboard escape"),
    ("obby but you shrink every stage", "... but ...", "obby"),
    ("Squid Game X", None, "squid game x"),
    ("Blox Fruits", None, "blox fruits"),
])
def test_parse_title_splits_format_and_subject(name, fmt, subject):
    t = scope.parse_title(name, S)
    assert (t.format, t.subject) == (fmt, subject)


def test_everyday_words_are_ambiguous_names_are_not():
    assert scope.is_ambiguous("egg", S) and scope.is_ambiguous("dress to impress", S)
    assert scope.is_ambiguous("murder mystery", S)
    assert not scope.is_ambiguous("brainrot", S) and not scope.is_ambiguous("squid game", S)
    assert scope.is_ambiguous("attack on titan", S) and not scope.is_ambiguous("attack on titan", S, named=True)


# ---------- regression cases ----------

def test_generic_steal_a_format_is_roblox_native_not_cross_platform():
    games = [{"name": "Steal a Brainrot", "players": 120000}, {"name": "Steal an Egg", "players": 80000},
             {"name": "Steal a Car", "players": 3000}]
    # "steal a car" posts outside Roblox (crime news) must not turn the format into a cultural trend
    news = posts("bluesky", [f"police say they tried to steal a car on main street {i}" for i in range(8)])
    out, _ = run(games, news)
    fmt = out.loc["steal a ..."]
    assert fmt["scope"] == "roblox_native" and fmt["kind"] == "format"
    assert fmt["n_independent"] == 3 and fmt["cultural_momentum"] == 0


def test_copycat_titles_and_one_developer_count_as_one_adopter():
    games = pd.DataFrame({"title": ["steal a brainrot", "steal a brainrot 2", "steal a brainrot but you can fly",
                                    "brainrot evolution"], "creator_id": [None] * 4})
    assert scope.adopters(games, S).nunique() == 2
    same_dev = pd.DataFrame({"title": ["grow a garden", "grow a farm", "grow a forest"], "creator_id": [7, 7, 7]})
    assert scope.adopters(same_dev, S).nunique() == 1
    # three copycats of one game are not a Roblox-wide wave
    out, _ = run([{"name": "Zorbo Tycoon", "players": 600, "id": 1}, {"name": "Zorbo Tycoon 2", "players": 500, "id": 2},
                  {"name": "Zorbo Tycoon!!", "players": 400, "id": 3}])
    assert "zorbo" not in out.index


def test_roblox_game_based_on_current_media_is_adopted_by_roblox():
    games = [{"name": "Squid Game X", "players": 40000, "created": "2026-12-01"}]
    show = posts("bluesky", [f"squid game season finale had me crying, netflix did it again {i}" for i in range(6)],
                 start=date(2026, 11, 20))
    yt = posts("youtube", [f"squid game finale reaction netflix episode {i}" for i in range(5)], start=date(2026, 11, 21))
    wiki = [("wikipedia_top", "Squid Game", date(2026, 11, 25), AS_OF, 90000)]
    out, _ = run(games, show + yt, wiki)
    r = out.loc["squid game"]
    assert r["scope"] == "broader_trend_adopted_by_roblox"
    assert r["roblox_adoption"] > 0 and r["cultural_momentum"] > 0
    assert r["order"] == "external_first"          # the show was in the data before the game was created


def test_meme_on_several_platforms_without_roblox_is_cross_platform():
    board = pd.DataFrame({"term": ["labubu"], "sources": [["bluesky"]], "velocity": [1.2]})
    bsky = posts("bluesky", [f"got my labubu blind box today pop mart {i}" for i in range(10)])
    yt = posts("youtube", [f"labubu unboxing pop mart blind box haul {i}" for i in range(6)])
    out, _ = run([], bsky + yt, board=board)
    r = out.loc["labubu"]
    assert r["scope"] == "cross_platform" and r["kind"] == "board" and r["roblox_momentum"] == 0
    assert {"bluesky", "youtube"} <= set(r["platforms"])


def test_roblox_native_game_shared_only_as_roblox_content():
    games = [{"name": "[🎄] Grow a Garden 🌶️", "players": 250000, "growth": 0.5}]
    yt = posts("youtube", [f"best seeds in grow a garden #roblox #shorts {i}" for i in range(8)])
    out, _ = run(games, yt)
    r = out.loc["grow a garden"]
    assert r["scope"] == "roblox_native" and r["spread"] == "roblox_content_outside"
    assert r["cultural_momentum"] == 0 and r["roblox_momentum"] > 0
    assert "youtube" in r["roblox_context_platforms"]


def test_roblox_first_game_spreading_outward():
    games = [{"name": "Huss Valley", "players": 30000, "created": "2026-11-10"}]
    # external history starts Oct 1 (a quiet unrelated post), the game is created Nov 10, and from Dec 1
    # people outside a Roblox context start using its name
    quiet = posts("bluesky", ["nice weather today"], start=date(2026, 10, 1)) + posts(
        "youtube", ["cat video"], start=date(2026, 10, 1))
    talk = posts("bluesky", [f"huss valley is my whole personality now lol, valley girls {i}" for i in range(6)],
                 start=date(2026, 12, 1))
    yt = posts("youtube", [f"huss valley valley girls compilation {i}" for i in range(5)], start=date(2026, 12, 2))
    out, _ = run(games, quiet + talk + yt)
    r = out.loc["huss valley"]
    assert r["scope"] == "cross_platform" and r["spread"] == "spreading_beyond_roblox"
    assert r["order"] == "roblox_first" and r["roblox_lag_days"] < 0
    assert "not origin" in r["timing_note"]


def test_generic_word_unrelated_across_sources_does_not_confirm():
    games = [{"name": "Steal An Egg", "players": 90000}, {"name": "Throw An Egg Into Space", "players": 20000},
             {"name": "Eat An Egg", "players": 9000}]
    cooking = posts("bluesky", [f"how long do you boil an egg for breakfast {i}" for i in range(30)])
    out, out_all = run(games, cooking)
    r = out.loc["egg"]
    assert r["scope"] == "roblox_native" and r["cultural_momentum"] == 0 and bool(r["generic_name"])
    plat = out_all["trend_scope_platforms"]
    assert plat.loc[(plat["topic"] == "egg") & (plat["family"] == "bluesky"), "counts"].eq(False).all()


def test_same_name_different_meaning_is_not_confirmation():
    games = [{"name": "Jujutsu Shenanigans", "players": 60000}, {"name": "Jujutsu Ragdoll", "players": 3000}]
    hn = posts("hackernews", ["jj-musubi: live sync for jujutsu", "skill to teach agents to use jujutsu vcs",
                              "jujutsu primer", "two-dimensional version control with jujutsu",
                              "jj-stack: stacked github pull requests for jujutsu"])
    yt = posts("youtube", [f"jujutsu kaisen anime edit gojo sukuna {i}" for i in range(5)])
    rbx = posts("youtube", [f"jujutsu shenanigans gojo combo anime #roblox {i}" for i in range(4)])
    out, out_all = run(games, hn + yt + rbx)
    plat = out_all["trend_scope_platforms"]
    hn_row = plat[(plat["topic"] == "jujutsu") & (plat["family"] == "hackernews")].iloc[0]
    assert not hn_row["counts"] and "different meaning" in hn_row["note"]
    assert out.loc["jujutsu", "scope"] != "cross_platform"


def test_many_roblox_titles_never_inflate_cultural_momentum():
    games = [{"name": f"Zorblax {w}", "players": 5000, "id": i} for i, w in
             enumerate(["Tycoon", "Simulator", "Obby", "Tower Defense", "RP", "Battlegrounds", "Legends"])]
    out, _ = run(games)
    r = out.loc["zorblax"]
    assert r["scope"] == "roblox_native" and r["cultural_momentum"] == 0 and r["roblox_adoption"] == 0
    assert r["n_independent"] >= 2


def test_one_external_platform_is_emerging_unconfirmed():
    games = [{"name": "Glorbo Palace", "players": 8000}]
    bsky = posts("bluesky", [f"glorbo palace fan art drop, the palace lore is wild {i}" for i in range(5)])
    out, _ = run(games, bsky)
    assert out.loc["glorbo palace", "scope"] == "emerging_unconfirmed"
    assert out.loc["glorbo palace", "confidence"] == "low"


def test_copy_pasted_posts_count_once():
    texts = ["zentrix drop is live now"] * 8
    bsky = posts("bluesky", texts, authors=[f"bot{i}" for i in range(8)])
    board = pd.DataFrame({"term": ["zentrix"], "sources": [["youtube"]], "velocity": [1.0]})
    _, out_all = run([], bsky, board=board)
    plat = out_all["trend_scope_platforms"]
    row = plat[(plat["topic"] == "zentrix") & (plat["family"] == "bluesky")].iloc[0]
    assert row["independent"] == 1 and not row["counts"]


def test_scores_are_bounded_and_explained():
    games = [{"name": "Steal a Brainrot", "players": 500000, "growth": 3.0, "created": "2026-12-01"}]
    bsky = posts("bluesky", [f"italian brainrot meme tralalero tralala {i}" for i in range(40)])
    yt = posts("youtube", [f"italian brainrot meme compilation tralalero {i}" for i in range(20)])
    out, _ = run(games, bsky + yt)
    r = out.loc["brainrot"]
    for k in ("roblox_momentum", "cultural_momentum", "roblox_adoption"):
        assert 0 <= r[k] <= 100
    assert set(r["cultural_components"]) == set(scope.CULTURE_W)
    assert set(r["roblox_components"]) == set(scope.ROBLOX_W)
    assert r["reasons"]


def test_transitions_report_changed_scopes():
    hist = pd.DataFrame({"as_of": [date(2026, 12, 18), date(2026, 12, 19), date(2026, 12, 18), date(2026, 12, 19)],
                         "topic": ["a", "a", "b", "b"], "kind": ["topic"] * 4,
                         "scope": ["emerging_unconfirmed", "cross_platform", "roblox_native", "roblox_native"]})
    t = scope.transitions(hist)
    assert list(t["topic"]) == ["a"] and t.iloc[0]["after"] == "cross_platform"


def test_empty_inputs_return_empty_marts():
    out = scope.run(scope.Inputs(pd.DataFrame(), pd.DataFrame(columns=["post_id", "source", "author", "date", "text"]),
                                 levels([])), AS_OF, S)
    assert out["trend_scope"].empty


def test_board_term_with_no_matches_still_classifies():
    board = pd.DataFrame({"term": ["skydive"], "sources": [["hackernews"]], "velocity": [1.0]})
    out, _ = run([], board=board)
    assert out.loc["skydive", "scope"] == "emerging_unconfirmed"
