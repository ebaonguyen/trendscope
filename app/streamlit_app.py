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
for _name in [m for m in sys.modules if m in ("trendscope", "glance") or m.startswith("trendscope.")]:
    del sys.modules[_name]
import glance  # noqa: E402  (app/glance.py: the picture cards)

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
                 "anilist": "#02a9ff", "openlibrary": "#7a5c3e", "google_trending": "#34a853"}
# Sources that share a hue get a line style too, so color is never the only cue.
SOURCE_DASH = {"steam_charts": "dot", "twitch_viewers": "dash", "roblox_players": "dot", "imgflip": "dash",
               "mastodon": "dash", "trakt": "dash", "lastfm": "dot", "apple_podcasts": "dash",
               "anilist": "dot"}
SOURCE_LABELS = {"reddit": "Reddit", "hackernews": "Hacker News", "wikipedia": "Wikipedia",
                 "google_trends": "Google Trends", "bluesky": "Bluesky", "youtube": "YouTube Shorts",
                 "youtube_views": "YouTube views", "steam_players": "Steam players",
                 "steam_charts": "Steam charts", "twitch_viewers": "Twitch viewers",
                 "roblox_players": "Roblox players", "imgflip": "Imgflip templates", "mastodon": "Mastodon hashtags",
                 "tmdb": "TMDB", "trakt": "Trakt", "lastfm": "Last.fm", "apple_music": "Apple Music",
                 "apple_podcasts": "Apple Podcasts", "apple_apps": "App Store", "anilist": "AniList",
                 "openlibrary": "Open Library", "google_trending": "Google Trending now"}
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
charts_today, media_movers = load("charts_now"), load("media_movers")
wiki_scores, health = load("trend_scores"), load("source_health")
visuals = load("term_visuals")

st.title("TrendScope")
if board.empty:
    st.info("No data yet. Run `make run` (or the daily GitHub Action) to build the marts.")
    st.stop()
as_of = pd.to_datetime(board["as_of"].iloc[0]).date()
st.caption(f"Emerging consumer, meme, and food trends from Reddit, Bluesky, YouTube Shorts, Hacker News, Steam, Twitch, "
           f"Roblox, Imgflip, Mastodon, Wikipedia, Google Trends and daily movie, TV, music, podcast, anime, book and app charts. "
           f"Data through **{as_of:%b %d, %Y}**, refreshed daily.")
COUNT_LABELS = {"reddit": "Reddit posts", "bluesky": "Bluesky posts", "youtube": "YouTube Shorts",
                "hackernews": "HN stories", "wikipedia": "Wikipedia pageview days", "wikipedia_top": "Wikipedia top-article rows",
                "google_trends": "Google Trends points", "steam": "Steam game-days", "twitch": "Twitch game-days",
                "youtube_view_snapshots": "YouTube view snapshots", "roblox": "Roblox game-days",
                "imgflip": "Imgflip template-days", "mastodon": "Mastodon hashtag-days",
                **{s: f"{SOURCE_LABELS[s]} chart rows" for s in CHART_SOURCES}}
if not counts.empty:
    live = counts[counts["rows"] > 0].sort_values("rows", ascending=False)
    warming = set(status.loc[status["status"] != "active", "source"]) if not status.empty else set()
    warming_note = ", ".join(sorted(SOURCE_LABELS.get(w, w) for w in warming))
    st.caption("Collecting: " + " · ".join(f"**{COUNT_LABELS.get(r.source, r.source)}** {int(r.rows):,}" for r in live.itertuples())
               + (f"  \nWarming up (shown in their own tabs, scored once they have 10 days of data): {warming_note}"
                  if warming_note else ""))

broken = health.loc[health["status"].str.startswith("ALERT"), "dataset"] if not health.empty else []
if len(broken):
    st.warning("Some sources look broken today, see the Data sources tab: " + ", ".join(broken))

if os.environ.get("TRENDSCOPE_ROOT"):
    st.warning("Showing data from TRENDSCOPE_ROOT, which may be synthetic demo data.")

cats = sorted(board["category"].unique())
# Every source that has collected data, not only those with scored trends yet.
scored_sources = {s for row in board["sources"] for s in row}
all_sources = sorted(scored_sources | (set(status["source"]) if not status.empty else set()))
f1, f2, f3, f4 = st.columns([3, 3, 1, 1])
picked = f1.multiselect("Categories", cats, default=cats, format_func=lambda c: c.replace("_", " ").title())
picked_sources = f2.multiselect("Sources", all_sources, default=all_sources,
                                format_func=lambda s: SOURCE_LABELS.get(s, s.replace("_", " ").title()),
                                help="Show terms detected by any of these sources.")
group_topics = f3.toggle("Group into topics", value=True, help="Collapse related terms (clustered by co-occurrence).")
new_only = f4.toggle("Brand-new only", value=False)

view = board[board["category"].isin(picked) & board["sources"].map(lambda xs: bool(set(xs) & set(picked_sources)))]
_status = status.set_index("source")["status"].to_dict() if not status.empty else {}
_waiting = [x for x in picked_sources if x not in scored_sources]
if _waiting:
    _tab_for = {"youtube": "YouTube Shorts", "youtube_views": "YouTube Shorts", "steam_players": "Games",
                "steam_charts": "Games", "twitch_viewers": "Games", "roblox_players": "Games",
                "wikipedia": "Wikipedia", "imgflip": "Memes & formats", "mastodon": "Memes & formats",
                **dict.fromkeys(CHART_SOURCES, "Media & charts")}
    st.info("No leaderboard terms yet from: " + "; ".join(
        f"{SOURCE_LABELS.get(x, x)}: {_status.get(x, 'no rising terms today')}"
        + (f", see the {_tab_for[x]} tab" if x in _tab_for else "") for x in _waiting))
if new_only:
    view = view[view["is_new"]]

# ---------- At a glance: #1 per category with pictures, then what's hot right now ----------
st.subheader("At a glance")
st.caption("The #1 rising trend in each category: growth vs the previous 4 weeks, where it was spotted, "
           "its recent trend line, and the next risers in that category.")
_spot = glance.spotlight_html(view, visuals, ts, posts, SOURCE_LABELS, SOURCE_COLORS)
if _spot:
    st.html(_spot)
else:
    st.info("No rising trends match these filters.")
_games_title, _games_html = glance.games_strip(games, games_today, visuals, SOURCE_LABELS)
_strips = [("▶️ Fastest-growing YouTube Shorts", glance.shorts_strip(
               shorts[~shorts["category"].isin(set(cats) - set(picked))] if not shorts.empty else shorts)),
           (f"🎮 {_games_title}", _games_html if "games" in picked else "")]
_strips = [(t, h) for t, h in _strips if h]
if _strips:
    for _tab, (_t, _h) in zip(st.tabs([t for t, _ in _strips]), _strips, strict=True):
        with _tab:
            _tab.html(_h)
if group_topics:
    view = (view.sort_values("trend_score", ascending=False)
            .groupby("topic", as_index=False)
            .agg(term=("topic", "first"), category=("category", "first"), trend_score=("trend_score", "max"),
                 related=("term", lambda t: ", ".join(list(t)[1:6])), sources=("sources", "first"),
                 velocity=("velocity", "max"), zscore=("zscore", "max"), is_new=("is_new", "max"),
                 anomaly=("anomaly", "max"), recent_docs=("recent_docs", "sum"),
                 **{c: (c, "first") for c in ("cooling", "format", "evidence") if c in view}))
view = view.sort_values("trend_score", ascending=False).head(25).reset_index(drop=True)

# Rank change vs the previous run.
if not history.empty:
    prev_day = sorted(d for d in history["as_of"].unique() if d != board["as_of"].iloc[0])
    if prev_day:
        prev = history[history["as_of"] == prev_day[-1]].sort_values("trend_score", ascending=False)
        prev_rank = {t: i + 1 for i, t in enumerate(prev["term"])}
        view["vs_yesterday"] = [("new" if t not in prev_rank else f"{prev_rank[t] - (i + 1):+d}")
                                for i, t in enumerate(view["term"])]

k1, k2, k3 = st.columns(3)
k1.metric("Emerging terms", len(board))
k2.metric("Brand-new this week", int(board["is_new"].sum()))
k3.metric("Confirmed by 2+ sources", int((board["n_sources_agree"] >= 2).sum()))

left, right = st.columns([3, 2])
with left:
    st.subheader("Leaderboard")
    top = view.head(15).iloc[::-1]
    fig = go.Figure(go.Bar(
        x=top["trend_score"], y=top["term"], orientation="h", marker_color=SERIES_1,
        customdata=top[["category", "velocity", "zscore"]],
        hovertemplate="<b>%{y}</b><br>score %{x:.1f}<br>%{customdata[0]}"
                      "<br>velocity %{customdata[1]:.2f} (log2 growth)<br>z-score %{customdata[2]:.1f}<extra></extra>",
    ))
    fig.update_layout(height=480, margin=dict(l=0, r=10, t=10, b=30), xaxis_title="Trend score",
                      plot_bgcolor="white", bargap=0.35, xaxis=dict(gridcolor="#eeeeee"))
    st.plotly_chart(fig, width="stretch")

with right:
    st.subheader("Drill down")
    term = st.selectbox("Term", view["term"].tolist())
    s = ts[ts["term"] == term].copy()
    if s.empty:
        st.write("No time series for this term.")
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
        fig2.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0), hovermode="x unified",
                           yaxis_title="Index (early avg = 100)", plot_bgcolor="white",
                           legend=dict(orientation="h", y=-0.2), xaxis=dict(gridcolor="#eeeeee"),
                           yaxis=dict(gridcolor="#eeeeee"))
        st.plotly_chart(fig2, width="stretch")
    p = posts[posts["term"] == term]
    for r in p.itertuples():
        unit = "views" if r.source == "youtube" else "pts"
        label = SOURCE_LABELS.get(r.source, r.source)
        st.markdown(f"- [{r.title}]({r.url}) · {label} · {r.score:,} {unit}" if r.url else f"- {r.title}")

tab_details, tab_map, tab_yt, tab_memes, tab_games, tab_media, tab_wiki, tab_sources, tab_review = st.tabs(
    ["Details", "Trend map", "YouTube Shorts", "Memes & formats", "Games", "Media & charts", "Watchlist", "Data sources",
     "Review"])

with tab_details:
    _accel = view["term"].map(wiki_scores.groupby("term")["accel"].max()).fillna(0) if not wiki_scores.empty else 0
    _cooling = view["cooling"] if "cooling" in view else [False] * len(view)  # boards from before this column
    view["stage"] = [glance.stage(v, a, n, cooling=c)
                     for v, a, n, c in zip(view["velocity"], _accel, view["is_new"], _cooling, strict=False)]
    cols = [c for c in ["term", "category", "format", "evidence", "stage", "trend_score", "vs_yesterday", "related", "sources", "velocity",
                        "zscore", "recent_docs", "is_new", "anomaly", "gt_confirmed"] if c in view]
    st.dataframe(view[cols], width="stretch", hide_index=True,
                 column_config={"trend_score": st.column_config.ProgressColumn("trend score", min_value=0,
                                                                               max_value=100, format="%.1f")})

with tab_map:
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

with tab_yt:
    if shorts.empty:
        st.info("No YouTube data yet. Add the YOUTUBE_API_KEY secret (see README).")
    else:
        if not shorts_terms.empty:
            _terms = shorts_terms[~shorts_terms["category"].isin(set(cats) - set(picked))]
            st.markdown("**Rising in Shorts titles, tags and descriptions**")
            st.caption("Words and phrases more creators are using in their Shorts' titles, tags, hashtags and "
                       "descriptions, per category. Each channel counts once (half if it's only in the description). "
                       "*Warming up* means there isn't a week of older uploads to compare against yet, so terms rank "
                       "on how many channels use them and how fast those Shorts gain views.")
            st.dataframe(
                _terms[["term", "category", "trend_score", "status", "channels", "shorts", "views_per_day",
                        "found_in", "example_title", "example_url"]],
                width="stretch", hide_index=True,
                column_config={
                    "trend_score": st.column_config.ProgressColumn("score", min_value=0, max_value=100, format="%.0f"),
                    "views_per_day": st.column_config.NumberColumn("views / day", format="%d"),
                    "found_in": st.column_config.TextColumn("found in (Shorts)"),
                    "example_title": st.column_config.TextColumn("top Short"),
                    "example_url": st.column_config.LinkColumn("link", display_text="watch"),
                })
            st.markdown("**Fastest-growing Shorts**")
        st.caption("Shorts from this week's searches, ranked by how fast they're gaining views. "
                   "This works from day one; YouTube terms join the leaderboard after 10 days of data.")
        st.dataframe(
            shorts[["title", "category", "channel", "views_per_day", "views", "like_rate", "url"]],
            width="stretch", hide_index=True,
            column_config={
                "url": st.column_config.LinkColumn("link", display_text="watch"),
                "views_per_day": st.column_config.NumberColumn("views / day", format="%d"),
                "views": st.column_config.NumberColumn(format="%d"),
                "like_rate": st.column_config.NumberColumn("like rate", format="percent"),
            })

with tab_memes:
    st.caption("Catchphrases and video formats (e.g. \"in this town\") are found as phrases in YouTube Shorts, "
               "Bluesky and Reddit posts and show up on the leaderboard under Memes Formats. "
               "Add phrases to always track in config/phrases.txt.")
    meme_board = board[board["category"] == "memes_formats"]
    if not meme_board.empty:
        st.markdown("**Rising memes and formats**")
        st.dataframe(meme_board[[c for c in ["term", "trend_score", "sources", "velocity", "zscore", "recent_docs",
                                             "is_new"] if c in meme_board]],
                     width="stretch", hide_index=True, column_config={
                         "trend_score": st.column_config.ProgressColumn("trend score", min_value=0, max_value=100,
                                                                        format="%.1f")})
    img = memes[memes["source"] == "imgflip"] if not memes.empty else memes
    tags = memes[memes["source"] == "mastodon"] if not memes.empty else memes
    if img.empty and tags.empty:
        st.info("No Imgflip or Mastodon data yet. Both need no key; they appear after the next daily run.")
    else:
        st.caption("Today's lists, shown from day one. Their trends are scored once each source has 10 days of data.")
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

with tab_games:
    if not games.empty:
        st.markdown("**On the rise** (last 3 days vs the 28 before)")
        g = games.assign(source=games["source"].replace(SOURCE_LABELS),
                         growth=(2 ** games["velocity"] - 1))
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
    if games_today.empty:
        st.info("No game data yet. Steam needs no key; Twitch needs TWITCH_CLIENT_ID/SECRET (see README).")
    else:
        st.markdown("**Top games right now** (Steam daily peak players, Twitch live viewers, Steam store charts)")
        if games.empty:
            st.caption("Growth scores appear once Steam and Twitch have 10 days of data.")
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

with tab_media:
    if not media_movers.empty:
        st.markdown("**Climbing the charts** (last 3 days vs the 28 before)")
        st.dataframe(media_movers.assign(source=media_movers["source"].map(lambda x: SOURCE_LABELS.get(x, x)),
                                         growth=2 ** media_movers["velocity"] - 1)
                     [["term", "category", "source", "growth", "zscore", "emergence_score"]],
                     width="stretch", hide_index=True, column_config={
                         "growth": st.column_config.NumberColumn("growth", format="percent"),
                         "zscore": st.column_config.NumberColumn("z-score", format="%.1f"),
                         "emergence_score": st.column_config.ProgressColumn("score", min_value=0, max_value=100,
                                                                            format="%.1f")})
    if charts_today.empty:
        st.info("No chart data yet. Apple, AniList, Open Library and Google Trending need no key; "
                "TMDB, Trakt and Last.fm need free keys (see README).")
    else:
        st.caption("Today's charts. Growth scores appear once each chart has 10 days of history. "
                   "Movie and TV data from TMDB: this product uses the TMDB API but is not endorsed or certified by TMDB.")
        for src, g in charts_today.groupby("source"):
            with st.expander(f"{SOURCE_LABELS.get(src, src)} ({', '.join(sorted(g['chart'].unique()))})"):
                st.dataframe(g[["chart", "rank", "title", "creator", "value", "url"]], width="stretch", hide_index=True,
                             column_config={"url": st.column_config.LinkColumn("link", display_text="open"),
                                            "value": st.column_config.NumberColumn("metric", format="%d")})

with tab_wiki:
    st.caption("Every seed term from config/sources.yaml, rising or not. Only clear risers make the leaderboard.")
    for src, title, unit in [("google_trends", "Google Trends (US search interest, 0-100)", "interest"),
                             ("wikipedia", "Wikipedia articles (daily pageviews)", "views/day")]:
        part = wiki_scores[wiki_scores["source"] == src] if not wiki_scores.empty else wiki_scores
        if part.empty:
            continue
        st.markdown(f"**{title}**")
        st.dataframe(part.assign(growth=2 ** part["velocity"] - 1, rising=part["term"].isin(board["term"]))
                     [["term", "category", "recent_mean", "baseline_mean", "growth", "zscore", "rising"]]
                     .sort_values("growth", ascending=False),
                     width="stretch", hide_index=True, column_config={
                         "recent_mean": st.column_config.NumberColumn(f"{unit} now", format="%d"),
                         "baseline_mean": st.column_config.NumberColumn(f"{unit} before", format="%d"),
                         "growth": st.column_config.NumberColumn("growth", format="percent"),
                         "zscore": st.column_config.NumberColumn("z-score", format="%.1f"),
                         "rising": st.column_config.CheckboxColumn("on leaderboard")})
    if not wiki.empty:
        st.markdown("**Breakouts across all of Wikipedia** (articles that jumped into the daily top 1000)")
        st.dataframe(wiki[["term", "recent_mean", "baseline_mean", "velocity", "zscore", "emergence_score"]]
                     .rename(columns={"recent_mean": "views/day now", "baseline_mean": "views/day before"}),
                     width="stretch", hide_index=True)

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
    if not counts.empty:
        st.markdown("**Rows collected**")
        st.dataframe(counts.assign(source=counts["source"].replace(COUNT_LABELS)),
                     width="stretch", hide_index=True)

with tab_review:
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

with st.expander("How the score works"):
    st.markdown("""
Each term's daily share of posts (or pageviews / search interest) over the last **3 days** is
compared with the **28 days** before that:
* **velocity** = log2 growth ratio, **z-score** = how unusual the jump is against the term's own noise,
  **accel** = is it still speeding up.
* An **Isolation Forest** flags statistical outliers across all terms.
* Terms with more posts behind them get more weight, brand-new terms get a small boost,
  and agreement across sources multiplies the score.
* Related terms are clustered into **topics** with TF-IDF vectors of the posts that mention them.
""")
