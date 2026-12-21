"""Regression tests for the Dec 2026 detection-quality pass: generic Hacker News words, Wikipedia z-scores
on low or flat baselines, and explainable cross-source confirmation. Synthetic data only, no network."""
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from trendscope.ml import quality, score, scoring

AS_OF = date(2026, 12, 19)
ON = {"enabled": True}


def _wiki(term, before, now, days=31, source="wikipedia"):
    values = [before] * (days - 3) + [now] * 3
    start = AS_OF - timedelta(days=days - 1)
    return pd.DataFrame({"date": [start + timedelta(days=i) for i in range(days)], "source": source,
                         "category": "c", "term": term, "value": values})


def _posts(texts, day=AS_OF):
    return pd.DataFrame({"source": "hackernews", "date": day, "text": texts})


def _scores(terms, source="hackernews"):
    return pd.DataFrame({"term": terms, "source": source, "category": "tech_news", "emergence_score": 30.0,
                         "zscore": 3.0, "velocity": 1.0, "recent_docs": 15})


# Filler so co-term lift has a background: many unrelated stories.
FILLER = [f"Show HN: tool number {i} for spreadsheets and widgets" for i in range(60)]


# ---------- Task 1: generic Hacker News words ----------

def test_generic_word_in_unrelated_stories_is_rejected_with_a_reason():
    texts = ["Build training datasets without migrating your video archive",
             "A filterable archive of 550 computer magazine scans from the 80s",
             "Celebrating 15 years of a public archive of prompts",
             "Swiss cop's huge photo archive of car crashes goes online",
             "An offline archive that fits into your storage space",
             "Volunteer storage for large archives is harder than it looks"]
    out = quality.flag_generic_terms(_scores(["archive"]), _posts(texts + FILLER), AS_OF, 3, ON)
    reason = out.loc[0, "rejected_reason"]
    assert isinstance(reason, str) and reason.startswith("generic word")
    assert "name" in reason and "story" in reason  # says which evidence was missing


def test_single_word_name_used_as_a_name_is_kept():
    # "muse" is a dictionary word (Zipf 3.6), but these posts write it as a product name.
    texts = ["Muse is starting to roll out to smart glasses", "Keptdrive lets Muse make phone calls for you",
             "A voice agent like Muse running on a cheap puck", "Benchmark: why Muse beats the others on insurance",
             "Self-hosted alternative to Muse and other assistants"]
    out = quality.flag_generic_terms(_scores(["muse"]), _posts(texts + FILLER), AS_OF, 3, ON)
    assert pd.isna(out.loc[0, "rejected_reason"])
    assert out.loc[0, "name_share"] == 1.0


def test_dictionary_word_about_one_story_is_kept():
    texts = [f"SpaceX satellites {x}" for x in ("launch delayed again", "now cover the whole ocean",
                                                 "and the night sky problem", "get a new laser link")]
    texts += ["our satellites are getting cheaper", "spacex wants more satellites in low orbit"]
    out = quality.flag_generic_terms(_scores(["satellites"]), _posts(texts + FILLER), AS_OF, 3, ON)
    assert pd.isna(out.loc[0, "rejected_reason"])
    assert out.loc[0, "story_share"] >= 0.6


@pytest.mark.parametrize("term", ["skibidi", "labubu", "skydive"])
def test_rare_meme_and_product_names_are_never_checked(term):
    texts = [f"the {term} thing is everywhere now"] * 5 + FILLER
    out = quality.flag_generic_terms(_scores([term]), _posts(texts), AS_OF, 3, ON)
    assert pd.isna(out.loc[0, "rejected_reason"])
    assert "generic_zipf" not in out or pd.isna(out.loc[0, "generic_zipf"])


def test_duplicate_titles_do_not_count_as_one_story():
    # One syndicated title repeated 8 times + unrelated uses: copies count once, so it's still generic.
    texts = ["New archive tool released by bigcorp today"] * 8 + [
        "video archive migration made simple", "a photo archive of old car crashes",
        "magazine archive scans from the eighties", "prompts archive of refusals", "storage archive for volunteers"]
    out = quality.flag_generic_terms(_scores(["archive"]), _posts(texts + FILLER), AS_OF, 3, ON)
    assert isinstance(out.loc[0, "rejected_reason"], str)


def test_generic_filter_off_or_other_sources_reject_nothing():
    texts = ["an archive of things", "the archive of stuff", "archive again here"] + FILLER
    off = quality.flag_generic_terms(_scores(["archive"]), _posts(texts), AS_OF, 3, {"enabled": False})
    other = quality.flag_generic_terms(_scores(["archive"], source="bluesky"), _posts(texts), AS_OF, 3, ON)
    assert off["rejected_reason"].isna().all() and other["rejected_reason"].isna().all()


def test_rejected_series_never_reach_the_leaderboard():
    s = _scores(["archive", "skydive"]).assign(is_new=False, g2=20.0)
    s["rejected_reason"] = ["generic word", pd.NA]
    board = scoring.leaderboard(s)
    assert list(board["term"]) == ["skydive"]


# ---------- Task 2: Wikipedia z-scores ----------

LOG = {"log_sources": {"wikipedia"}}


def test_small_page_ratio_does_not_outrank_a_big_page():
    df = pd.concat([_wiki("tiny", 1, 20), _wiki("big", 1000, 10000)])
    s = scoring.score_series(df, AS_OF, 3, 28, **LOG).set_index("term")
    assert s.loc["big", "zscore"] > 3 * s.loc["tiny", "zscore"]
    assert 2 < s.loc["tiny", "zscore"] < 5          # 1 -> 20 is notable, not extreme
    assert s.loc["big", "abs_growth"] == pytest.approx(9000)
    assert s.loc["tiny", "abs_growth"] == pytest.approx(19)
    assert (s["zscore_method"] == "robust_log").all()


def test_zero_baseline_gives_a_finite_moderate_zscore():
    s = scoring.score_series(_wiki("new page", 0, 20), AS_OF, 3, 28, **LOG).iloc[0]
    assert np.isfinite(s["zscore"]) and s["zscore"] == pytest.approx(np.log(21), rel=1e-6)
    old = scoring.score_series(_wiki("new page", 0, 20), AS_OF, 3, 28).iloc[0]
    assert old["zscore"] == pytest.approx(40)  # the old formula: 20 / 0.5 floor


def test_zero_variance_baseline_uses_the_noise_floor():
    s = scoring.score_series(_wiki("flat", 1000, 1500), AS_OF, 3, 28, **LOG).iloc[0]
    assert s["zscore"] == pytest.approx((np.log(1501) - np.log(1001)) / scoring.MIN_LOG_SPREAD, rel=1e-6)


def test_one_odd_baseline_day_does_not_hide_a_rise():
    df = _wiki("p", 500, 1500)
    df.loc[5, "value"] = 50000  # one viral day four weeks ago
    s = scoring.score_series(df, AS_OF, 3, 28, **LOG).iloc[0]
    plain = scoring.score_series(df, AS_OF, 3, 28).iloc[0]
    assert s["zscore"] > 5 and plain["zscore"] < 1


def test_min_abs_growth_drops_a_big_ratio_on_few_views():
    df = pd.concat([_wiki("tiny", 60, 140), _wiki("big", 1000, 3000)])
    s = scoring.score_series(df, AS_OF, 3, 28, **LOG)
    kept = score._source_filters(s, {"wikipedia": {"min_level": 100, "min_abs_growth": 100}})
    assert list(kept["term"]) == ["big"]


def test_top_list_gaps_are_censored_at_the_cutoff_not_zero():
    # Day by day top list: "filler" sets the cutoff at 5,000; "breakout" only appears in the last 3 days.
    filler = _wiki("filler", 5000, 5000, source="wikipedia_top")
    breakout = _wiki("breakout", 0, 90000, source="wikipedia_top").tail(3)
    top = scoring.fill_censored(pd.concat([filler, breakout]))
    assert top["censored"].sum() == 28
    s = scoring.score_series(top.drop(columns="censored"), AS_OF, 3, 28,
                             log_sources={"wikipedia_top"}).set_index("term")
    assert s.loc["breakout", "baseline_mean"] == 5000
    assert 10 < s.loc["breakout", "zscore"] < 40   # was 90000 / 0.5 = 180,000 with zero-filled gaps


# ---------- Task 3: cross-source confirmation ----------

def _rows(terms, sources, z=6.0):
    return pd.DataFrame({"term": terms, "source": sources, "category": "c", "emergence_score": 40.0,
                         "velocity": 2.0, "zscore": z, "recent_docs": 20, "is_new": False})


def test_normalize_term_handles_cross_source_naming():
    n = scoring.normalize_term
    assert n("Nothing (company)") == "nothing"
    assert n("[🏆] Rivals") == "rivals"
    assert n("The Game Awards") == "game awards"
    assert n("Pokémon™ Legends: Z-A") == "pokémon legends z a"
    assert scoring.term_key("#InternetFriends") == scoring.term_key("internet friends")


def test_legit_cross_platform_confirmation_is_explained():
    board = scoring.leaderboard(_rows(["internet friends", "#internetfriends"], ["hackernews", "mastodon"]))
    r = board.set_index("term").loc["internet friends"]
    assert r["n_sources_agree"] == 2 and r["trend_score"] == pytest.approx(50.0)
    assert any("mastodon: '#internetfriends' (normalized" in c for c in r["confirmed_by"])
    assert any("(direct" in c for c in r["confirmed_by"])
    assert r["confidence"] == "high"


def test_dependent_sources_confirm_once_with_families():
    rows = _rows(["grow a garden", "grow a garden"], ["youtube", "youtube_views"])
    fam = scoring.leaderboard(rows, confirm_by="families").iloc[0]
    old = scoring.leaderboard(rows, confirm_by="sources").iloc[0]
    assert fam["n_sources_agree"] == 1 and old["n_sources_agree"] == 2


def test_aliases_are_labelled_as_alias_matches(monkeypatch):
    monkeypatch.setattr(scoring, "aliases", lambda: {"gtavi": "gta6", "gta6": "gta6"})
    board = scoring.leaderboard(_rows(["gta 6", "gta vi"], ["hackernews", "wikipedia"]))
    r = board.iloc[0]
    assert r["n_sources_agree"] == 2
    assert any("(alias" in c for c in r["confirmed_by"])


def test_weak_second_source_does_not_confirm():
    rows = pd.concat([_rows(["labubu"], ["bluesky"]), _rows(["labubu"], ["wikipedia"], z=1.6)])
    assert scoring.leaderboard(rows).iloc[0]["n_sources_agree"] == 1


# ---------- Task 4: explainability ----------

def test_score_components_add_up_to_the_emergence_score():
    df = pd.concat([_wiki("a", 100, 400), _wiki("b", 200, 260)])
    s = scoring.score_series(df, AS_OF, 3, 28)
    parts = (s["score_z"] + s["score_velocity"] + s["score_accel"]) * s["support_mult"] * s["novelty_mult"] * 100
    assert np.allclose(parts.round(2), s["emergence_score"], atol=0.01)
    board = scoring.leaderboard(s)
    assert {"score_z", "abs_growth", "spike_share", "confidence", "confirm_mult"} <= set(board.columns)


def test_one_day_spike_is_low_confidence():
    df = _wiki("spiky", 100, 100)
    df.loc[df.index[-1], "value"] = 2000
    s = scoring.score_series(df, AS_OF, 3, 28)
    board = scoring.add_confidence(s.assign(n_sources_agree=1))
    assert board.iloc[0]["confidence"] == "low"
    assert "one-day spike" in board.iloc[0]["confidence_notes"][0]


def test_log_zscore_survives_series_dropped_for_thin_history():
    thin = _wiki("thin", 50, 500).tail(5)  # under 7 baseline days: dropped before z is computed
    s = scoring.score_series(pd.concat([thin, _wiki("ok", 100, 300)]), AS_OF, 3, 28, **LOG)
    assert list(s["term"]) == ["ok"]
