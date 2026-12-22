"""The "Roblox & scope" page: which trends are Roblox-native, which are broader trends Roblox adopted, and
which are cross-platform (marts written by trendscope/ml/scope.py). Reads marts only, so it needs no pipeline
dependencies on Streamlit Cloud.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

SCOPE_LABELS = {
    "cross_platform": "🌐 Cross-platform",
    "broader_trend_adopted_by_roblox": "🧩 Broader trend, adopted by Roblox",
    "roblox_native": "🟥 Roblox-native",
    "emerging_unconfirmed": "🌱 Emerging, unconfirmed",
    "uncertain": "❔ Uncertain",
}
SCOPE_HELP = {
    "cross_platform": "Independent activity on 2+ external platform families.",
    "broader_trend_adopted_by_roblox": "Independent evidence outside Roblox, and Roblox games using it.",
    "roblox_native": "Roblox games only: formats, genres, copycats, platform culture.",
    "emerging_unconfirmed": "Early or single-platform signals.",
    "uncertain": "Too little or conflicting evidence.",
}
KIND_LABELS = {"format": "title format", "game": "game", "topic": "topic", "board": "leaderboard term"}
SPREAD_LABELS = {"adopted_by_roblox": "Roblox is adopting it", "spreading_beyond_roblox": "spreading beyond Roblox",
                 "roblox_content_outside": "shared outside Roblox as Roblox content"}
PLATFORM_LABELS = {"youtube": "YouTube", "bluesky": "Bluesky", "hackernews": "Hacker News", "reddit": "Reddit",
                   "wikipedia": "Wikipedia", "google_search": "Google search", "gdelt": "GDELT news",
                   "anilist": "AniList", "tmdb": "TMDB", "steam": "Steam", "twitch_viewers": "Twitch",
                   "mastodon": "Mastodon", "imgflip": "Imgflip", "roblox": "Roblox"}


def scope_label(scope: str) -> str:
    return SCOPE_LABELS.get(scope, str(scope))


def _list(x) -> list:
    return list(x) if isinstance(x, (list, tuple)) or hasattr(x, "tolist") else []


def board_scope(scope: pd.DataFrame, term: str) -> pd.Series | None:
    """The scope row of a leaderboard term, if the scope run classified it."""
    if scope is None or scope.empty:
        return None
    hit = scope[(scope["kind"] == "board") & (scope["topic"] == term)]
    return hit.iloc[0] if len(hit) else None


def _table(df: pd.DataFrame, cols: list[str], key: str, momentum: str):
    show = df.assign(
        scope_label=df["scope"].map(scope_label),
        kind_label=df["kind"].map(KIND_LABELS),
        platforms_l=df["platforms"].map(lambda xs: [PLATFORM_LABELS.get(x, x) for x in _list(xs)]),
        games_l=df["games"].map(_list),
        spread_l=df["spread"].map(lambda s: SPREAD_LABELS.get(s, "")),
    )
    return st.dataframe(
        show[cols], width="stretch", hide_index=True, height=min(35 * len(show) + 38, 420),
        on_select="rerun", selection_mode="single-row", key=key,
        column_config={
            "topic": st.column_config.TextColumn("topic"),
            "scope_label": st.column_config.TextColumn("scope"),
            "kind_label": st.column_config.TextColumn("what it is"),
            "confidence": st.column_config.TextColumn("confidence"),
            momentum: st.column_config.ProgressColumn(momentum.replace("_", " "), min_value=0, max_value=100,
                                                      format="%.0f"),
            "roblox_adoption": st.column_config.ProgressColumn("Roblox adoption", min_value=0, max_value=100,
                                                               format="%.0f"),
            "platforms_l": st.column_config.ListColumn("seen on"),
            "games_l": st.column_config.ListColumn("Roblox games"),
            "n_independent": st.column_config.NumberColumn("independent adopters",
                                                           help="Creators, or clusters of near-identical titles "
                                                                "while creators aren't known: copycats count once."),
            "top_adopter_share": st.column_config.NumberColumn("top adopter share", format="percent"),
            "roblox_players": st.column_config.NumberColumn("players", format="localized"),
            "lifecycle": st.column_config.TextColumn("lifecycle"),
            "spread_l": st.column_config.TextColumn("spread"),
        }).selection.rows


def _inspect(r: pd.Series, platforms: pd.DataFrame, daily: pd.DataFrame):
    with st.container(border=True):
        left, right = st.columns([2, 3], gap="large")
        with left:
            st.markdown(f"### {r['topic']}")
            st.caption(f"{KIND_LABELS.get(r['kind'], r['kind'])} · {r.get('lifecycle', '')}")
            st.markdown(f"**{scope_label(r['scope'])}** · confidence **{r['confidence']}**",
                        help=SCOPE_HELP.get(r["scope"]))
            m1, m2, m3 = st.columns(3)
            m1.metric("Cultural momentum", f"{r['cultural_momentum']:.0f}",
                      help="Independent activity outside Roblox (0-100). Roblox games never count here.")
            m2.metric("Roblox momentum", f"{r['roblox_momentum']:.0f}", help="Activity and growth inside Roblox.")
            m3.metric("Roblox adoption", f"{r['roblox_adoption']:.0f}",
                      help="How strongly Roblox is taking up a topic with independent evidence elsewhere.")
            st.markdown("**Why this classification**")
            for why in _list(r.get("reasons")):
                st.markdown(f"- {why}")
            notes = _list(r.get("confidence_notes"))
            if notes:
                st.caption("Confidence notes: " + "; ".join(notes))
            if isinstance(r.get("timing_note"), str) and r["timing_note"]:
                st.caption(f"Timing: {r['timing_note']}")
            games = _list(r.get("games"))
            if games:
                st.caption("Roblox games: " + ", ".join(games))
            if _list(r.get("formats")):
                st.caption("Title formats: " + ", ".join(_list(r["formats"])))
            with st.expander("Score components"):
                for name in ("cultural_components", "roblox_components", "adoption_components"):
                    comp = r.get(name)
                    if isinstance(comp, dict):
                        st.caption(name.replace("_", " ").capitalize() + ": "
                                   + ", ".join(f"{k} {v:.2f}" for k, v in comp.items() if v is not None))
        with right:
            p = platforms[platforms["topic"] == r["topic"]] if not platforms.empty else platforms
            if not p.empty:
                p = p.assign(label=p["family"].map(lambda f: PLATFORM_LABELS.get(f, f)))
                fig = go.Figure()
                fig.add_bar(y=p["label"], x=p["independent"], orientation="h", name="independent",
                            marker_color=["#257de0" if c else "#b8c7da" for c in p["counts"]])
                fig.add_bar(y=p["label"], x=p["roblox_context"], orientation="h", name="Roblox-context posts",
                            marker_color="#ec4647")
                fig.update_layout(barmode="stack", height=60 + 32 * len(p), margin=dict(l=0, r=0, t=24, b=0),
                                  title=dict(text="Platform evidence (accounts, or days on a list)", font_size=13),
                                  plot_bgcolor="white", legend=dict(orientation="h", y=-0.25),
                                  # one platform can have 100x the accounts of another: log keeps both readable
                                  xaxis=dict(gridcolor="#eeeeee", type="log" if (p["independent"] + p["roblox_context"])
                                             .max() > 50 else "linear"))
                st.plotly_chart(fig, width="stretch")
                st.caption("Dark blue counts as independent evidence; light blue doesn't (see the note). "
                           "Red is Roblox content posted elsewhere, which shows Roblox culture travelling, not "
                           "independent interest.")
                notes = p[p["note"].astype(str) != ""]
                for x in notes.itertuples():
                    st.caption(f"{PLATFORM_LABELS.get(x.family, x.family)}: {x.note}")
            d = daily[daily["topic"] == r["topic"]] if not daily.empty else daily
            if len(d) and d["date"].nunique() >= 2:
                fig = go.Figure()
                for (plat, measure), g in d.groupby(["platform", "measure"]):
                    g = g.sort_values("date")
                    peak = g["value"].max() or 1
                    fig.add_scatter(x=g["date"], y=g["value"] / peak * 100, mode="lines+markers",
                                    name=f"{PLATFORM_LABELS.get(plat, plat)} {measure}",
                                    hovertemplate="%{x|%b %d}: %{customdata:,}<extra></extra>", customdata=g["value"])
                fig.update_layout(height=260, margin=dict(l=0, r=0, t=24, b=0), plot_bgcolor="white",
                                  title=dict(text="Lifecycle: each series as % of its own peak", font_size=13),
                                  legend=dict(orientation="h", y=-0.3), xaxis=dict(gridcolor="#eeeeee"),
                                  yaxis=dict(gridcolor="#eeeeee", range=[0, 105]))
                st.plotly_chart(fig, width="stretch")
            else:
                st.caption("Not enough history for a lifecycle chart yet.")


def page(scope: pd.DataFrame, platforms: pd.DataFrame, daily: pd.DataFrame, history: pd.DataFrame):
    if scope.empty:
        st.info("No trend scope yet. It's written by the daily run (`python -m trendscope.ml.scope`).")
        return
    st.caption("Roblox mirrors internet culture but also has its own formats and copycat waves. Each topic is "
               "classified from independent evidence: Roblox games, and posts, searches, pageviews and charts on "
               "other platforms. Posts that are about Roblox don't count as outside interest, and everyday words "
               "can't confirm anything. The main leaderboard is unchanged.")
    counts = scope["scope"].value_counts()
    for col, s in zip(st.columns(len(SCOPE_LABELS), border=True), SCOPE_LABELS, strict=True):
        col.metric(SCOPE_LABELS[s], int(counts.get(s, 0)), help=SCOPE_HELP[s])

    tabs = st.tabs([":material/public: Cross-platform", ":material/sports_esports: Roblox-native",
                    ":material/input: Roblox adoption", ":material/history: Changes"])
    picked = None
    with tabs[0]:
        cp = scope[scope["scope"].isin(["cross_platform", "broader_trend_adopted_by_roblox"])].sort_values(
            "cultural_momentum", ascending=False)
        st.caption("Topics with independent activity on two or more external platforms (one is enough with an "
                   "encyclopedia or media entry when Roblox games use it). Ranked by cultural momentum.")
        if cp.empty:
            st.info("No topic has independent cross-platform evidence today.")
        else:
            rows = _table(cp, ["topic", "scope_label", "confidence", "cultural_momentum", "roblox_adoption",
                               "platforms_l", "lifecycle", "games_l"], "scope_cp", "cultural_momentum")
            picked = cp.iloc[rows[0]] if rows else picked
    with tabs[1]:
        c1, c2 = st.columns(2)
        kinds = c1.pills("Show", ["format", "topic", "game"], selection_mode="multi", default=["format", "topic"],
                         format_func=lambda k: KIND_LABELS[k] + "s", key="scope_kinds") or ["format", "topic", "game"]
        hide_generic = c2.toggle("Hide everyday-word themes", value=True, key="scope_generic",
                                 help="Themes named by a common word ('egg', 'block') are copycat waves, "
                                      "not topics: they can't be checked against other platforms.")
        rn = scope[(scope["scope"] == "roblox_native") & scope["kind"].isin(kinds)]
        if hide_generic and "generic_name" in rn:
            rn = rn[~(rn["generic_name"].fillna(False).astype(bool) & (rn["kind"] == "topic"))]
        rn = rn.sort_values("roblox_momentum", ascending=False)
        st.caption("Roblox formats, themes and games with no independent activity outside Roblox. Ranked by Roblox "
                   "momentum (player growth, independent adopters, new games, scale).")
        rows = _table(rn, ["topic", "kind_label", "confidence", "roblox_momentum", "n_independent",
                           "top_adopter_share", "roblox_players", "spread_l", "games_l"], "scope_rn", "roblox_momentum")
        picked = rn.iloc[rows[0]] if rows else picked
    with tabs[2]:
        ad = scope[scope["roblox_adoption"] > 0].sort_values("roblox_adoption", ascending=False)
        st.caption("Topics with independent evidence outside Roblox that Roblox games are taking up. "
                   "Timing compares the first Roblox game with the first outside mention we saw; it is never "
                   "proof of where a trend started.")
        if ad.empty:
            st.info("No Roblox adoption of an outside trend detected today.")
        else:
            rows = _table(ad, ["topic", "scope_label", "confidence", "roblox_adoption", "cultural_momentum",
                               "platforms_l", "games_l"], "scope_ad", "roblox_adoption")
            picked = ad.iloc[rows[0]] if rows else picked
    with tabs[3]:
        if history is None or history.empty or history["as_of"].nunique() < 2:
            st.info("Classification is redone every day; changes show here from the second run.")
        else:
            h = history.sort_values("as_of").groupby(["topic", "kind"]).tail(2)
            pairs = h.groupby(["topic", "kind"]).agg(before=("scope", "first"), after=("scope", "last"),
                                                     n=("scope", "size")).reset_index()
            ch = pairs[(pairs["n"] == 2) & (pairs["before"] != pairs["after"])]
            st.dataframe(ch.assign(before=ch["before"].map(scope_label), after=ch["after"].map(scope_label))
                         [["topic", "kind", "before", "after"]], width="stretch", hide_index=True)

    st.subheader("Inspect a topic")
    options = list(scope.sort_values(["cultural_momentum", "roblox_momentum"], ascending=False)["topic"])
    default = options.index(picked["topic"]) if picked is not None and picked["topic"] in options else 0
    name = st.selectbox("Topic", options, index=default, key="scope_topic")
    _inspect(scope[scope["topic"] == name].iloc[0], platforms, daily)
    with st.expander("How the classification works"):
        st.markdown("""
* **Topics** come from Roblox game titles (shared phrases, a big game's subject such as *brainrot* in
  *Steal a Brainrot*, title **formats** such as *steal a ...* or *... rp*), plus today's leaderboard terms.
* **Independent external evidence** is counted per platform family (YouTube posts and views are one family):
  distinct accounts outside a Roblox context, with copy-pasted texts counted once, plus Wikipedia, news,
  search and media lists that name the topic. Everyday words and phrases ("egg", "dress to impress") can't be
  confirmed by posts, and a platform whose posts use none of the other platforms' context words is treated as
  a different meaning.
* **Copycats**: games from one creator, or with near-identical titles while creators aren't known, are one adopter.
* **Scores** (0-100): cultural momentum uses only independent outside evidence; Roblox momentum only Roblox;
  Roblox adoption needs both. Components are listed under each topic.
* Thresholds live in `config/sources.yaml` under `scope:`; details in `docs/trend-scope.md`.
""")
