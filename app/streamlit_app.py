"""TrendScope dashboard. Deploy free on Streamlit Community Cloud (main file: app/streamlit_app.py).

Reads only the small Parquet marts the pipeline commits, so it starts fast and
picks up each daily run automatically after the cache expires.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# Streamlit only reloads changed modules inside app/, so after a deploy the server
# can keep an old trendscope package in memory (ImportError on new names). Drop it.
for _name in [m for m in sys.modules if m in ("trendscope", "glance", "scope_page") or m.startswith("trendscope.")]:
    del sys.modules[_name]
import glance  # noqa: E402  (app/glance.py: the picture cards)
import scope_page  # noqa: E402  (app/scope_page.py: Roblox-native vs cross-platform)

from trendscope import review  # noqa: E402
from trendscope.config import CHART_SOURCES, MARTS_DIR  # noqa: E402

st.set_page_config(page_title="TrendScope", page_icon="📈", layout="wide")

# Fixed color per source (identity follows the source, never its rank).
SOURCE_COLORS = {"reddit": "#257de0", "hackernews": "#f47230", "wikipedia": "#00b894",
                 "google_trends": "#6a4ce2", "bluesky": "#ee7fac", "youtube": "#ec4647",
                 "youtube_views": "#008a17", "steam_players": "#f2a600", "steam_charts": "#f2a600",
                 "twitch_viewers": "#6a4ce2", "roblox_players": "#ec4647", "imgflip": "#f47230",
                 "mastodon": "#257de0", "tmdb": "#01b4e4", "trakt": "#ed1c24", "lastfm": "#b90000",
                 "apple_music": "#fa2d48", "apple_podcasts": "#9933cc", "apple_apps": "#0d96f6",
                 "anilist": "#02a9ff", "openlibrary": "#7a5c3e", "google_trending": "#34a853",
                 "gdelt": "#7a5c3e", "bluesky_trending": "#0a7aff", "mastodon_links": "#6364ff",
                 "polymarket": "#2e5cff", "nyt": "#121212"}
# Sources that share a hue get a line style too, so color is never the only cue.
SOURCE_DASH = {"steam_charts": "dot", "twitch_viewers": "dash", "roblox_players": "dot", "imgflip": "dash",
               "mastodon": "dash", "trakt": "dash", "lastfm": "dot", "apple_podcasts": "dash",
               "anilist": "dot", "gdelt": "dash", "bluesky_trending": "dot", "mastodon_links": "dot",
               "polymarket": "dash"}
SOURCE_LABELS = {"reddit": "Reddit", "hackernews": "Hacker News", "wikipedia": "Wikipedia",
                 "google_trends": "Google Trends", "bluesky": "Bluesky", "youtube": "YouTube Shorts",
                 "youtube_views": "YouTube views", "steam_players": "Steam players",
                 "steam_charts": "Steam charts", "twitch_viewers": "Twitch viewers",
                 "roblox_players": "Roblox players", "imgflip": "Imgflip templates", "mastodon": "Mastodon hashtags",
                 "tmdb": "TMDB", "trakt": "Trakt", "lastfm": "Last.fm", "apple_music": "Apple Music",
                 "apple_podcasts": "Apple Podcasts", "apple_apps": "App Store", "anilist": "AniList",
                 "openlibrary": "Open Library", "google_trending": "Google Trending now",
                 "gdelt": "GDELT news", "bluesky_trending": "Bluesky trending", "mastodon_links": "Mastodon news links",
                 "polymarket": "Polymarket", "nyt": "NYT most viewed"}
SERIES_1 = "#257de0"


@st.cache_data(ttl=3600)
def load(name: str) -> pd.DataFrame:
    p = MARTS_DIR / f"{name}.parquet"
    return pd.read_parquet(p) if p.exists() else pd.DataFrame()


board, ts, posts = load("leaderboard"), load("timeseries"), load("sample_posts")
wiki, history = load("wiki_breakouts"), load("leaderboard_history")
shorts, games, memes = load("youtube_top_shorts"), load("games_movers"), load("memes_now")
shorts_terms = load("youtube_rising_terms")
status, counts, games_today = load("source_status"), load("source_counts"), load("games_now")
games_rising = load("games_rising")
charts_today, media_movers = load("charts_now"), load("media_movers")
wiki_scores, health = load("trend_scores"), load("source_health")
visuals = load("term_visuals")
rejected, rejected_hist = load("rejected_terms"), load("rejected_history")
scope, scope_platforms = load("trend_scope"), load("trend_scope_platforms")
scope_daily, scope_history = load("trend_scope_daily"), load("trend_scope_history")
if "rejected_reason" in wiki_scores:  # rejected candidates stay in trend_scores for review, not for charts
    wiki_scores = wiki_scores[wiki_scores["rejected_reason"].isna()]

st.html(glance.PAGE_CSS)
if board.empty:
    st.info("No data yet. Run `make run` (or the daily GitHub Action) to build the marts.")
    st.stop()
as_of = pd.to_datetime(board["as_of"].iloc[0]).date()
_age = (pd.Timestamp.now().normalize() - pd.Timestamp(as_of)).days
st.html(glance.header_html(as_of, stale=_age > 2))
COUNT_LABELS = {"reddit": "Reddit posts", "bluesky": "Bluesky posts", "youtube": "YouTube Shorts",
                "hackernews": "HN stories", "wikipedia": "Wikipedia pageview days", "wikipedia_top": "Wikipedia top-article rows",
                "google_trends": "Google Trends points", "steam": "Steam game-days", "twitch": "Twitch game-days",
                "youtube_view_snapshots": "YouTube view snapshots", "roblox": "Roblox game-days",
                "imgflip": "Imgflip template-days", "mastodon": "Mastodon hashtag-days",
                "gdelt": "GDELT news term-days",
                **{s: f"{SOURCE_LABELS[s]} chart rows" for s in CHART_SOURCES}}

broken = health.loc[health["status"].str.startswith("ALERT"), "dataset"] if not health.empty else []
if len(broken):
    st.warning("Some sources look broken today, see the Data sources tab: " + ", ".join(broken))

if os.environ.get("TRENDSCOPE_ROOT"):
    st.warning("Showing data from TRENDSCOPE_ROOT, which may be synthetic demo data.")

cats = sorted(board["category"].unique())
# Every source that has collected data, not only those with scored trends yet.
scored_sources = {s for row in board["sources"] for s in row}
all_sources = sorted(scored_sources | (set(status["source"]) if not status.empty else set()))
STAGES = ["New", "Accelerating", "Peaking", "Steady", "Cooling off", "Fading"]
_accel_by_term = wiki_scores.groupby("term")["accel"].max() if not wiki_scores.empty else pd.Series(dtype=float)
board["stage"] = [glance.stage(v, a, n, cooling=c) for v, a, n, c in zip(
    board["velocity"], board["term"].map(_accel_by_term).fillna(0), board["is_new"],
    board["cooling"] if "cooling" in board else [False] * len(board), strict=True)]

# ---------- Right now on each platform, for the picked category ----------
def _in_cat(df: pd.DataFrame) -> pd.DataFrame:
    return df if df.empty or cat == ALL or "category" not in df else df[df["category"] == cat]


def show_shorts():
    sh, terms = _in_cat(shorts), _in_cat(shorts_terms)
    st.html(glance.shorts_strip(sh))
    st.caption("Shorts from this week's searches, ranked by how fast they're gaining views.")
    if not terms.empty:
        with st.expander("Words rising in Shorts titles, tags and descriptions"):
            st.caption("Each channel counts once (half if it's only in the description). *Warming up* means there "
                       "isn't a week of older uploads to compare against yet.")
            st.dataframe(
                terms[["term", "category", "trend_score", "status", "channels", "shorts", "views_per_day",
                       "found_in", "example_title", "example_url"]],
                width="stretch", hide_index=True,
                column_config={
                    "trend_score": st.column_config.ProgressColumn("score", min_value=0, max_value=100, format="%.0f"),
                    "views_per_day": st.column_config.NumberColumn("views / day", format="%d"),
                    "found_in": st.column_config.TextColumn("found in (Shorts)"),
                    "example_title": st.column_config.TextColumn("top Short"),
                    "example_url": st.column_config.LinkColumn("link", display_text="watch"),
                })
    with st.expander("All fastest-growing Shorts"):
        st.dataframe(
            sh[["title", "category", "channel", "views_per_day", "views", "like_rate", "url"]],
            width="stretch", hide_index=True,
            column_config={
                "url": st.column_config.LinkColumn("link", display_text="watch"),
                "views_per_day": st.column_config.NumberColumn("views / day", format="%d"),
                "views": st.column_config.NumberColumn(format="%d"),
                "like_rate": st.column_config.NumberColumn("like rate", format="percent"),
            })


def show_memes():
    img = memes[memes["source"] == "imgflip"] if not memes.empty else memes
    tags = memes[memes["source"] == "mastodon"] if not memes.empty else memes
    st.caption("Catchphrases and video formats (e.g. \"in this town\") are found as phrases in YouTube Shorts, "
               "Bluesky and Reddit posts. Add phrases to always track in config/phrases.txt.")
    c1, c2 = st.columns(2)
    if not img.empty:
        c1.markdown("**Imgflip top templates** (most captioned, last 30 days)")
        c1.dataframe(img[["rank", "item", "change", "value", "url"]], width="stretch", hide_index=True,
                     column_config={"item": "template",
                                    "change": st.column_config.NumberColumn("places climbed (7d)", format="%+d",
                                                                            help="Empty = new on the chart, or no earlier snapshot yet"),
                                    "value": st.column_config.NumberColumn("captions (all time)", format="%d"),
                                    "url": st.column_config.LinkColumn("image", display_text="view")})
    if not tags.empty:
        c2.markdown("**Mastodon trending hashtags** (accounts using it, latest full day)")
        c2.dataframe(tags[["rank", "item", "value", "change", "url"]], width="stretch", hide_index=True,
                     column_config={"item": "hashtag",
                                    "value": st.column_config.NumberColumn("accounts", format="%d"),
                                    "change": st.column_config.NumberColumn("vs prior 6 days", format="percent"),
                                    "url": st.column_config.LinkColumn("link", display_text="open")})


def show_games():
    _title, _html = glance.games_strip(games, games_today, visuals, SOURCE_LABELS)
    if _html:
        st.markdown(f"**{_title}**")
        st.html(_html)
    if not games_rising.empty:
        st.markdown("**Rising games** (smaller Steam games and Roblox experiences growing fastest; "
                    "big established games left out)")
        st.dataframe(games_rising[["platform", "game", "status", "players", "players_before", "days_compared",
                                   "growth", "age_days", "url"]],
                     width="stretch", hide_index=True, column_config={
                         "players": st.column_config.NumberColumn("players now", format="%d"),
                         "players_before": st.column_config.NumberColumn("before", format="%d"),
                         "days_compared": st.column_config.NumberColumn("days apart", format="%d"),
                         "growth": st.column_config.NumberColumn("growth", format="percent"),
                         "age_days": st.column_config.NumberColumn("days since release", format="%d"),
                         "url": st.column_config.LinkColumn("link", display_text="open")})
    with st.expander("Full games lists (Steam, Twitch, Roblox)"):
        if not games.empty:
            st.markdown("**On the rise** (last 3 days vs the 28 before)")
            g = games.assign(source=games["source"].replace(SOURCE_LABELS), growth=(2 ** games["velocity"] - 1))
            st.dataframe(
                g[["term", "source", "recent_mean", "baseline_mean", "growth", "zscore", "emergence_score"]],
                width="stretch", hide_index=True,
                column_config={
                    "term": "game",
                    "recent_mean": st.column_config.NumberColumn("now (avg/day)", format="%d"),
                    "baseline_mean": st.column_config.NumberColumn("before (avg/day)", format="%d"),
                    "growth": st.column_config.NumberColumn("growth", format="percent"),
                    "zscore": st.column_config.NumberColumn("z-score", format="%.1f"),
                    "emergence_score": st.column_config.ProgressColumn("score", min_value=0, max_value=100, format="%.1f"),
                })
        if not games_today.empty:
            st.markdown("**Top games right now** (Steam daily peak players, Twitch live viewers, Steam store charts)")
            st.dataframe(games_today, width="stretch", hide_index=True, column_config={
                "steam_peak_players": st.column_config.NumberColumn("Steam peak players", format="%d"),
                "twitch_viewers": st.column_config.NumberColumn("Twitch viewers", format="%d"),
                "store_charts": "Steam store charts"})
        rbx = memes[memes["source"] == "roblox"] if not memes.empty else memes
        if not rbx.empty:
            st.markdown("**Roblox right now** (live players, roblox.com charts)")
            st.dataframe(rbx[["rank", "item", "value", "change", "url"]], width="stretch", hide_index=True,
                         column_config={"item": "game",
                                        "value": st.column_config.NumberColumn("players", format="%d"),
                                        "change": st.column_config.NumberColumn("vs a week ago", format="percent"),
                                        "url": st.column_config.LinkColumn("link", display_text="open")})


def show_charts():
    ch, movers = _in_cat(charts_today), _in_cat(media_movers)
    st.html(glance.charts_strip(ch, SOURCE_LABELS))
    st.caption("Today's chart toppers. Growth scores appear once each chart has 10 days of history. "
               "Movie and TV data from TMDB: this product uses the TMDB API but is not endorsed or certified by TMDB.")
    if not movers.empty:
        st.markdown("**Climbing the charts** (last 3 days vs the 28 before)")
        st.dataframe(movers.assign(source=movers["source"].map(lambda x: SOURCE_LABELS.get(x, x)),
                                   growth=2 ** movers["velocity"] - 1)
                     [["term", "category", "source", "growth", "zscore", "emergence_score"]],
                     width="stretch", hide_index=True, column_config={
                         "growth": st.column_config.NumberColumn("growth", format="percent"),
                         "zscore": st.column_config.NumberColumn("z-score", format="%.1f"),
                         "emergence_score": st.column_config.ProgressColumn("score", min_value=0, max_value=100,
                                                                            format="%.1f")})
    for src, g in ch.groupby("source"):
        with st.expander(f"{SOURCE_LABELS.get(src, src)} ({', '.join(sorted(g['chart'].unique()))})"):
            st.dataframe(g[["chart", "rank", "title", "creator", "value", "url"]], width="stretch", hide_index=True,
                         column_config={"url": st.column_config.LinkColumn("link", display_text="open"),
                                        "value": st.column_config.NumberColumn("metric", format="%d")})


def page_trends():
    global view  # grouping into topics replaces the filtered rows for this page
    # KPI row: the three numbers a skim needs, with change since the previous run.
    _prev = sorted(d for d in history["as_of"].unique() if d != board["as_of"].iloc[0]) if not history.empty else []
    _prev_n = int((history["as_of"] == _prev[-1]).sum()) if _prev else None
    _kb = board[board["category"].isin(picked)]
    if cat != ALL and _prev_n is not None:
        _prev_n = int(((history["as_of"] == _prev[-1]) & (history["category"] == cat)).sum())
    if _kb.empty:
        st.info(f"No {cat.replace('_', ' ')} term cleared the rising bar today.")
        st.page_link(PAGES[1], label="See what's popular on the platforms", icon=":material/arrow_forward:")
    else:
        k1, k2, k3, k4 = st.columns(4, border=True)
        _h = history if cat == ALL else history[history["category"] == cat]
        k1.metric("Rising terms", len(_kb), delta=None if _prev_n is None else len(_kb) - _prev_n,
                  chart_data=_runs if len(_runs := _h.groupby("as_of").size().tolist()) >= 5 else None,
                  chart_type="area",
                  help="Terms that cleared the leaderboard bar today. The bars are the last few daily runs.")
        k2.metric("Brand-new", int(_kb["is_new"].sum()), help="Barely mentioned in the 4 weeks before.")
        k3.metric("Still accelerating", int((_kb["stage"] == "Accelerating").sum()))
        k4.metric("Confirmed by 2+ sources", int((_kb["n_sources_agree"] >= 2).sum()),
                  help="Seen rising independently on more than one source: the most trustworthy signals. "
                       "Sources that share content (YouTube posts and views, Bluesky and its trending list) count once.")

        # ---------- At a glance: #1 per category with pictures, then what's hot right now ----------
        st.subheader("Top trends" if cat == ALL else f"Top {cat.replace('_', ' ')} trends")
        st.caption("The #1 riser in each category, growth vs the previous 4 weeks." if cat == ALL else
                   "The biggest risers in this category, growth vs the previous 4 weeks.")
        _spot = glance.spotlight_html(view, visuals, ts, posts, SOURCE_LABELS, SOURCE_COLORS, per_category=cat == ALL)
        if _spot:
            st.html(_spot)
        else:
            st.info("No rising trends match these filters.")
        if group_topics:
            view = (view.sort_values("trend_score", ascending=False)
                    .groupby("topic", as_index=False)
                    .agg(term=("topic", "first"), category=("category", "first"), trend_score=("trend_score", "max"),
                         related=("term", lambda t: ", ".join(list(t)[1:6])), sources=("sources", "first"),
                         velocity=("velocity", "max"), zscore=("zscore", "max"), is_new=("is_new", "max"),
                         recent_docs=("recent_docs", "sum"),
                         stage=("stage", "first"),
                         **{c: (c, "first") for c in ("cooling", "format", "evidence") if c in view}))
        view = view.sort_values("trend_score", ascending=False).head(50).reset_index(drop=True)

        # Rank change vs the previous run.
        if _prev:
            prev = history[history["as_of"] == _prev[-1]].sort_values("trend_score", ascending=False)
            prev_rank = {t: i + 1 for i, t in enumerate(prev["term"])}
            view["vs_yesterday"] = [("new" if t not in prev_rank else f"{prev_rank[t] - (i + 1):+d}")
                                    for i, t in enumerate(view["term"])]

        st.subheader("All rising trends")
        if view.empty:
            st.caption("Nothing matches these filters.")
        else:
            st.caption("Click a row to see its details below. Click a column header to sort.")
            table = glance.trend_table(view, ts, wiki_scores, SOURCE_LABELS)
            rows = st.dataframe(
                table, width="stretch", hide_index=True, height=min(35 * len(table) + 38, 460),
                on_select="rerun", selection_mode="single-row", key="trend_table",
                column_config={
                    "term": st.column_config.TextColumn("trend"),
                    "growth": st.column_config.NumberColumn("growth", format="%+d%%",
                                                            help="Last 3 days vs the 4 weeks before. Empty for brand-new terms."),
                    "trend": st.column_config.LineChartColumn("last 30 days"),
                    "score": st.column_config.ProgressColumn("score", min_value=0, max_value=100, format="%.0f"),
                    "sources": st.column_config.ListColumn("seen on"),
                    "started": st.column_config.DateColumn("first seen", format="MMM D"),
                }).selection.rows

            # Detail panel for the picked row (the top trend until one is clicked).
            term = table["term"].iloc[rows[0] if rows else 0]
            r = view[view["term"] == term].iloc[0]
            v = visuals.set_index("key").to_dict("index").get(" ".join(term.lower().split()), {}) if not visuals.empty else {}
            with st.container(border=True):
                info, chart = st.columns([2, 3], gap="large")
                with info:
                    if isinstance(v.get("image_url"), str):
                        st.image(v["image_url"], width="stretch")
                    st.markdown(f"### {term}")
                    st.caption(f"{r['category'].replace('_', ' ').title()} · {r['stage']}"
                               + (f" · {v['description']}" if isinstance(v.get("description"), str) else ""))
                    m1, m2, m3 = st.columns(3)
                    m1.metric("Growth", glance.growth_label(r["velocity"], r["stage"] == "New")[0])
                    m2.metric("Score", f"{r['trend_score']:.0f}")
                    m3.metric("Sources", len(r["sources"]))
                    if isinstance(r.get("related"), str) and r["related"]:
                        st.caption(f"Related: {r['related']}")
                    _sc = scope_page.board_scope(scope, term)
                    if _sc is not None:
                        st.caption(f"Scope: {scope_page.scope_label(_sc['scope'])} (confidence {_sc['confidence']}). "
                                   + " · ".join(scope_page._list(_sc["reasons"])[:1]))
                    # Grouped topics drop the per-term columns: explain the topic's best board term.
                    _ex = board[board["term"] == term]
                    if _ex.empty and "topic" in board:
                        _ex = board[board["topic"] == term].sort_values("trend_score", ascending=False)
                    if not _ex.empty and "score_z" in _ex and pd.notna(_ex.iloc[0]["score_z"]):
                        with st.expander("Why this score" + ("" if _ex.iloc[0]["term"] == term
                                                             else f" ({_ex.iloc[0]['term']})")):
                            st.html(glance.explain_html(_ex.iloc[0], SOURCE_LABELS))
                with chart:
                    s = ts[ts["term"] == term]
                    if s.empty:
                        st.caption("No time series for this term.")
                    else:
                        # Sources have wildly different units, so index each to its own early average = 100.
                        fig2 = go.Figure()
                        for src, g in s.groupby("source"):
                            g = g.sort_values("date")
                            base = g["value"].head(max(len(g) // 2, 1)).mean() or 1
                            fig2.add_trace(go.Scatter(
                                x=g["date"], y=g["value"] / base * 100, mode="lines", name=SOURCE_LABELS.get(src, src),
                                line=dict(width=2, color=SOURCE_COLORS.get(src, "#666666"), dash=SOURCE_DASH.get(src, "solid")),
                                hovertemplate="%{x|%b %d}: %{y:.0f}<extra>" + SOURCE_LABELS.get(src, src) + "</extra>"))
                        fig2.update_layout(height=280, margin=dict(l=0, r=0, t=10, b=0), hovermode="x unified",
                                           yaxis_title="Index (early avg = 100)", plot_bgcolor="white",
                                           legend=dict(orientation="h", y=-0.2), xaxis=dict(gridcolor="#eeeeee"),
                                           yaxis=dict(gridcolor="#eeeeee"))
                        st.plotly_chart(fig2, width="stretch")
                p = posts[posts["term"] == term]
                if not p.empty:
                    st.markdown("**What people are posting**")
                    for x in p.itertuples():
                        unit = "views" if x.source == "youtube" else "pts"
                        title = str(x.title).replace("\n", " ")[:120]
                        st.markdown(f"- [{title}]({x.url}) · {SOURCE_LABELS.get(x.source, x.source)} · {x.score:,} {unit}"
                                    if x.url else f"- {title}")


def page_platforms():
    # Which platform panels belong to which category ("Everything" shows them all as tabs).
    _platforms = [
        (":material/smart_display: YouTube Shorts", show_shorts, not _in_cat(shorts).empty),
        (":material/mood: Memes", show_memes, cat in (ALL, "memes_internet", "memes_formats") and not memes.empty),
        (":material/sports_esports: Games", show_games, cat in (ALL, "games") and not (games.empty and games_today.empty)),
        (":material/leaderboard: Charts", show_charts, not _in_cat(charts_today).empty),
    ]
    _platforms = [(t, f) for t, f, ok in _platforms if ok]
    if cat in ("media_entertainment", "apps", "search_trends", "society"):  # charts are these categories' main feed
        _platforms.sort(key=lambda p: p[1] is not show_charts)
    if _platforms:
        st.subheader("Right now on each platform" if cat == ALL else "Right now on the platforms")
        for _tab, (_t, _f) in zip(st.tabs([t for t, _ in _platforms]), _platforms, strict=True):
            with _tab:
                _f()


def page_insights():
    # Compare a few terms on one chart, each scaled to its own peak (the Google/Pinterest Trends view).
    _choices = list(dict.fromkeys([*view["term"], *board["term"], *(wiki_scores["term"] if not wiki_scores.empty else [])]))
    _pick = st.multiselect("Compare trends", _choices, default=_choices[:3], max_selections=4, key="compare",
                           placeholder="Pick up to 4 terms")
    _fig = glance.compare_chart(ts, _pick)
    if _fig:
        st.plotly_chart(_fig, width="stretch")
    _scored = wiki_scores[wiki_scores["category"].isin(picked)] if not wiki_scores.empty else wiki_scores
    _fig = glance.momentum_map(_scored, set(board["term"]))
    if _fig:
        st.markdown("**Momentum map**: every scored term. Top right = growing fast *and* unusual for that term; "
                    "dotted lines are the leaderboard's bars (+25% growth, z-score 1.5).")
        st.plotly_chart(_fig, width="stretch")
    _fig = glance.takeoff_heatmap(ts, view["term"].head(15).tolist())
    if _fig:
        st.markdown("**Take-off heatmap**: each leaderboard term's daily activity as a share of its own peak, "
                    "so you can see the day it took off.")
        st.plotly_chart(_fig, width="stretch")
    with st.expander("How the score works"):
        st.markdown("""
Each term's daily share of posts (or pageviews / search interest) over the last **3 days** is
compared with the **28 days** before that:
* **velocity** = log2 growth ratio, **z-score** = how unusual the jump is against the term's own noise,
  **accel** = is it still speeding up.
* Terms with more posts behind them get more weight, brand-new terms get a small boost,
  and agreement across independent sources multiplies the score (+25% per extra source family).
* Wikipedia uses a robust z-score on log pageviews, so a page going from 1 to 20 views/day can't
  outrank one going from 1,000 to 10,000; absolute growth (extra views/day) is shown too.
* Single dictionary words from Hacker News need context (used as a name, or about one story),
  or they're rejected; see Data & review.
* Each term's detail panel has a **Why this score** breakdown.
* Related terms are clustered into **topics** with TF-IDF vectors of the posts that mention them.
""")


def page_watchlist():
    st.caption("Every seed term from config/sources.yaml, rising or not. Only clear risers make the leaderboard.")
    for src, title, unit in [("google_trends", "Google Trends (US search interest, 0-100)", "interest"),
                             ("wikipedia", "Wikipedia articles (daily pageviews)", "views/day"),
                             ("gdelt", "GDELT news coverage (articles per day)", "articles/day")]:
        part = wiki_scores[wiki_scores["source"] == src] if not wiki_scores.empty else wiki_scores
        if part.empty:
            continue
        st.markdown(f"**{title}**")
        st.dataframe(part.assign(growth=2 ** part["velocity"] - 1, rising=part["term"].isin(board["term"]))
                     [["term", "category", "recent_mean", "baseline_mean", "growth", "zscore", "rising"]
                      + (["abs_growth"] if "abs_growth" in part else [])]
                     .sort_values("growth", ascending=False),
                     width="stretch", hide_index=True, column_config={
                         "recent_mean": st.column_config.NumberColumn(f"{unit} now", format="%d"),
                         "baseline_mean": st.column_config.NumberColumn(f"{unit} before", format="%d"),
                         "growth": st.column_config.NumberColumn("growth", format="percent"),
                         "zscore": st.column_config.NumberColumn("z-score", format="%.1f"),
                         "abs_growth": st.column_config.NumberColumn(f"extra {unit}", format="%+d"),
                         "rising": st.column_config.CheckboxColumn("on leaderboard")})
    if not wiki.empty:
        st.markdown("**Breakouts across all of Wikipedia** (articles that jumped into the daily top 1000)")
        st.dataframe(wiki[["term", "recent_mean", "baseline_mean", "velocity", "zscore", "emergence_score"]]
                     .rename(columns={"recent_mean": "views/day now", "baseline_mean": "views/day before"}),
                     width="stretch", hide_index=True)


def page_data():
    tab_sources, tab_review = st.tabs([":material/database: Data sources", ":material/rate_review: Review"])
    with tab_sources:
        if not health.empty:
            st.markdown("**Today's collection** (an alert means no rows today, or under a quarter of the usual count)")
            st.dataframe(health, width="stretch", hide_index=True, column_config={
                "rows_today": st.column_config.NumberColumn("rows today", format="%d"),
                "usual_rows": st.column_config.NumberColumn("usual (median of last 14 runs)", format="%d"),
                "last_data": "last data"})
        st.caption("New sources warm up for 10 days of data before their trends are scored. "
                   "Mastodon returns a week of history on its first run; YouTube, Steam, Twitch, Roblox and Imgflip "
                   "can't look back, so they need about 10 daily runs.")
        if not status.empty:
            st.dataframe(status.assign(source=status["source"].replace(SOURCE_LABELS))
                         [["source", "days_of_history", "status"]], width="stretch", hide_index=True)
        _waiting = sorted(SOURCE_LABELS.get(x, x) for x in all_sources if x not in scored_sources)
        if _waiting:
            st.caption("Collecting but no rising terms yet (new sources need 10 days of data): " + ", ".join(_waiting))
        if not counts.empty:
            st.markdown("**Rows collected**")
            st.dataframe(counts.assign(source=counts["source"].replace(COUNT_LABELS)),
                         width="stretch", hide_index=True)
    with tab_review:
        if not rejected.empty:
            st.markdown(f"**Rejected today** ({len(rejected)}): everyday words used neither as a name nor about one story, and "
                        "terms whose posts are mostly copies of the same text. Their data is kept; thresholds are under "
                        "`detection.generic_terms` and `detection.copied_posts`.")
            st.dataframe(rejected[["term", "source", "rejected_reason", "emergence_score", "zscore", "recent_docs"]]
                         .sort_values("emergence_score", ascending=False),
                         width="stretch", hide_index=True, column_config={
                             "rejected_reason": st.column_config.TextColumn("why", width="large"),
                             "emergence_score": st.column_config.NumberColumn("score it would have had", format="%.0f"),
                             "zscore": st.column_config.NumberColumn("z-score", format="%.1f")})
            if not rejected_hist.empty and rejected_hist["as_of"].nunique() > 1:
                st.caption(f"{rejected_hist['term'].nunique()} distinct terms rejected over "
                           f"{rejected_hist['as_of'].nunique()} runs (rejected_history mart).")
        log = review.load()
        st.caption("Each leaderboard term is logged once in data/review/leaderboard_review.csv. Edit that file on "
                   "GitHub (or in a spreadsheet) and set verdict to real, noise or too_late. Precision = real / marked.")
        if log.empty:
            st.info("No leaderboard terms logged yet.")
        else:
            prec = review.precision(log)
            if not prec.empty:
                st.dataframe(prec, width="stretch", hide_index=True,
                             column_config={"precision": st.column_config.NumberColumn(format="percent")})
            todo = log[~log["verdict"].isin(review.VERDICTS)]
            st.markdown(f"**To review** ({len(todo)})")
            st.dataframe(todo, width="stretch", hide_index=True)
            if sugg := review.blocklist_suggestions(log):
                st.markdown("**Blocklist suggestions** (marked noise; paste into config/blocklist.txt)")
                st.code("\n".join(sugg), language=None)


# ---------- Pages: each one shows only the controls it uses ----------
PAGES = [st.Page(page_trends, title="Trends", icon=":material/local_fire_department:", default=True),
         st.Page(page_platforms, url_path="platforms", title="Platforms", icon=":material/smart_display:"),
         st.Page(page_insights, url_path="insights", title="Insights", icon=":material/scatter_plot:"),
         st.Page(page_watchlist, url_path="watchlist", title="Watchlist", icon=":material/visibility:"),
         st.Page(lambda: scope_page.page(scope, scope_platforms, scope_daily, scope_history), url_path="scope",
                 title="Roblox & scope", icon=":material/hub:"),
         st.Page(page_data, url_path="data", title="Data & review", icon=":material/database:")]
pg = st.navigation(PAGES, position="top")
# Widgets that aren't drawn on a page lose their value; re-assigning keeps choices across pages.
for _k in ("cat", "query", "stages", "sources", "group"):
    if _k in st.session_state:
        st.session_state[_k] = st.session_state[_k]
st.session_state.setdefault("group", True)
st.session_state.setdefault("cat", "all")

ALL = "all"
cat, query, picked_stages, picked_sources, group_topics = ALL, "", [], all_sources, True
if pg.title in ("Trends", "Platforms", "Insights"):
    # One navigation: pick a category and everything on the page follows it.
    CAT_EMOJI = {"collectibles_toys": "🧸", "tech_gadgets": "⌨️", "memes_internet": "😂", "memes_formats": "🎬",
                 "food_desserts": "🍰", "fashion_beauty": "💄", "activities_hobbies": "🧶", "games": "🎮",
                 "tech_news": "📰", "media_entertainment": "🎵", "apps": "📱", "search_trends": "🔎",
                 "society": "🗞️"}
    nav_cats = sorted(set(cats) | (set(shorts["category"]) if not shorts.empty else set())
                      | (set(charts_today["category"]) if not charts_today.empty else set())
                      | ({"games"} if not (games_today.empty and games.empty) else set()))
    nav_cats = [c for c in nav_cats if c != "trending"]
    cat = st.pills("Category", [ALL, *nav_cats], label_visibility="collapsed", key="cat", bind="query-params",
                   format_func=lambda c: "🔥 Everything" if c == ALL
                   else f"{CAT_EMOJI.get(c, '•')} {c.replace('_', ' ').capitalize()}") or ALL
picked = cats if cat == ALL else [cat]

if pg.title == "Trends":
    # Search stays in view; the rarely used refinements fold away.
    with st.sidebar:
        query = st.text_input("Search trends", placeholder="e.g. matcha", key="query", bind="query-params",
                              help="Matches part of a term or topic.")
        with st.expander("More filters"):
            # Empty means "all", so the defaults stay short instead of a wall of chips.
            picked_stages = st.pills("Stage", STAGES, selection_mode="multi", key="stages",
                                     help="New: barely existed before. Accelerating: rising and speeding up. "
                                          "Peaking: rising but slowing. Cooling off: gave back most of its jump today.")
            picked_sources = st.multiselect("Sources", all_sources, placeholder="All sources", key="sources",
                                            format_func=lambda s: SOURCE_LABELS.get(s, s.replace("_", " ").title()),
                                            help="Show terms detected by any of these sources.") or all_sources
            group_topics = st.toggle("Group into topics", key="group",
                                     help="Collapse related terms (clustered by co-occurrence).")

view = board[board["category"].isin(picked) & board["sources"].map(lambda xs: bool(set(xs) & set(picked_sources)))
             & board["stage"].isin(picked_stages or STAGES)]
if query:
    view = view[view["term"].str.contains(query, case=False, regex=False)
                | view["topic"].astype(str).str.contains(query, case=False, regex=False)]
pg.run()
