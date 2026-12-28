"""'At a glance' cards for the dashboard: the #1 trend per category with a picture, plus
picture strips of what's hot right now (YouTube Shorts, games).

Pure rendering: image URLs come from the term_visuals mart the daily pipeline builds,
so nothing here calls an API. Items without a real picture of the thing get no picture.
"""
from __future__ import annotations

import base64
import html
import math
import re

import pandas as pd

from trendscope.ml.visuals import norm_key, youtube_thumb

CSS = """
<style>
.tg-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px;margin:4px 0 18px;align-items:start}
.tg-strip{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin:4px 0 14px;align-items:start}
.tg-card{border:1px solid rgba(99,102,241,.12);border-radius:16px;overflow:hidden;background:#fff;
  display:flex;flex-direction:column;color:inherit;text-decoration:none;
  box-shadow:0 1px 2px rgba(30,27,75,.04),0 4px 14px rgba(30,27,75,.06);
  transition:transform .25s ease,box-shadow .25s ease;animation:tg-rise .5s ease both}
.tg-card:hover{transform:translateY(-4px);box-shadow:0 10px 28px rgba(79,70,229,.16)}
.tg-card:hover .tg-img{transform:scale(1.04)}
.tg-grid>*:nth-child(2),.tg-strip>*:nth-child(2){animation-delay:.05s}
.tg-grid>*:nth-child(3),.tg-strip>*:nth-child(3){animation-delay:.1s}
.tg-grid>*:nth-child(4),.tg-strip>*:nth-child(4){animation-delay:.15s}
.tg-grid>*:nth-child(5),.tg-strip>*:nth-child(5){animation-delay:.2s}
.tg-grid>*:nth-child(n+6),.tg-strip>*:nth-child(n+6){animation-delay:.25s}
.tg-strip>a{animation:tg-rise .5s ease both}
@keyframes tg-rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
@keyframes tg-pulse{0%,100%{box-shadow:0 0 0 0 rgba(194,24,91,.45)}50%{box-shadow:0 0 0 6px rgba(194,24,91,0)}}
.tg-img{position:relative;aspect-ratio:16/9;background-size:cover;background-position:center;
  background-color:#eef0fb;transition:transform .4s ease}
.tg-top{display:flex;justify-content:space-between;align-items:flex-start;padding:8px 8px 0}
.tg-img .tg-top{position:absolute;inset:0 0 auto 0}
.tg-rank{background:rgba(0,0,0,.7);color:#fff;font-size:12px;font-weight:600;padding:2px 8px;border-radius:10px}
.tg-growth{background:#006c10;color:#fff;font-size:13px;font-weight:700;padding:2px 8px;border-radius:10px}
.tg-growth.new{background:#c2185b;animation:tg-pulse 2.2s ease-in-out infinite}
.tg-body{padding:10px 12px 12px;display:flex;flex-direction:column;gap:5px}
.tg-cat{font-size:11px;text-transform:uppercase;letter-spacing:.05em;opacity:.65}
.tg-term{font-size:19px;font-weight:700;line-height:1.2}
.tg-small .tg-term{font-size:14px}
.tg-desc{font-size:13px;opacity:.85;line-height:1.35;display:-webkit-box;-webkit-line-clamp:2;
  -webkit-box-orient:vertical;overflow:hidden}
.tg-badges{display:flex;flex-wrap:wrap;gap:4px}
.tg-badge{font-size:11px;font-weight:600;padding:1px 7px 1px 5px;border-radius:9px;border:1px solid rgba(128,128,128,.3);display:inline-flex;align-items:center;gap:4px}
.tg-dot{width:8px;height:8px;border-radius:50%;display:inline-block}
.tg-also{font-size:12px;opacity:.75}
.tg-meta{font-size:12px;opacity:.7}
.tg-card a{color:inherit}
@media (prefers-reduced-motion:reduce){.tg-card,.tg-card .tg-img,.tg-growth.new{animation:none;transition:none}
  .tg-card:hover{transform:none}}
</style>
"""

# Page look: a soft indigo-to-sky wash behind white cards, glassy sidebar, lifted containers.
PAGE_CSS = """
<style>
.stApp{background:radial-gradient(1100px 520px at 0% -10%,#e7e3ff 0%,rgba(231,227,255,0) 60%),
  radial-gradient(900px 480px at 100% 0%,#d9f1ff 0%,rgba(217,241,255,0) 55%),#f6f7fb}
[data-testid="stHeader"]{background:transparent}
[data-testid="stSidebar"]{background:rgba(255,255,255,.72);backdrop-filter:blur(10px);
  border-right:1px solid rgba(99,102,241,.12)}
[data-testid="stVerticalBlockBorderWrapper"]:has(>div>[data-testid="stVerticalBlock"]){background:#fff;border-radius:16px;
  box-shadow:0 4px 14px rgba(30,27,75,.06);transition:box-shadow .25s ease}
[data-testid="stMetric"]{animation:tg-rise .5s ease both}
[data-testid="stDataFrame"]{border-radius:12px;overflow:hidden;box-shadow:0 4px 14px rgba(30,27,75,.06)}
.block-container{padding-top:3.6rem}
.tg-head{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap;margin-bottom:2px}
.tg-logo{font-size:30px;font-weight:800;letter-spacing:-.5px;background:linear-gradient(90deg,#4f46e5,#0ea5e9);
  -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent}
.tg-tag{color:#5b5f7a;font-size:14px}
.tg-fresh{font-size:12px;font-weight:600;padding:2px 10px;border-radius:10px;background:#e6f4ea;color:#0b6b2e}
.tg-fresh.stale{background:#fff4e0;color:#8a5300}
@keyframes tg-rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){[data-testid="stMetric"]{animation:none}}
</style>
"""


def header_html(as_of, stale: bool = False) -> str:
    """Compact title row: name, one-line purpose and how fresh the data is (amber when a run was missed)."""
    fresh = f"⚠ Stale: data through {as_of:%b %d}" if stale else f"● Updated {as_of:%b %d}"
    return ('<div class="tg-head"><span class="tg-logo">TrendScope</span>'
            '<span class="tg-tag">What\'s starting to trend, before it peaks</span>'
            f'<span class="tg-fresh{" stale" if stale else ""}">{_e(fresh)}</span></div>')


def _e(x) -> str:
    return html.escape("" if x is None or (not isinstance(x, str) and pd.isna(x)) else str(x), quote=True)


def growth_label(velocity, is_new=False) -> tuple[str, bool]:
    """Velocity is log2(now / before). Brand-new terms have no meaningful 'before'."""
    if (not pd.isna(is_new) and bool(is_new)) or velocity is None or pd.isna(velocity):
        return "NEW", True
    g = 2 ** float(velocity) - 1
    if g >= 10:
        return f"▲ {g + 1:.0f}×", False
    return (f"▲ +{g:.0%}" if g >= 0 else f"▼ {g:.0%}"), False


def compact(n) -> str:
    n = float(n)
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(n) >= div:
            return f"{n / div:.1f}".rstrip("0").rstrip(".") + suf
    return f"{n:.0f}"


def sparkline(values: list[float], color: str = "#257de0", w: int = 220, h: int = 34) -> str:
    vals = [float(v) for v in values if v is not None and not pd.isna(v)]
    if len(vals) < 3:
        return ""
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1.0
    step = w / (len(vals) - 1)
    pts = " ".join(f"{i * step:.1f},{h - 3 - (v - lo) / span * (h - 6):.1f}" for i, v in enumerate(vals))
    last_x, last_y = pts.split(" ")[-1].split(",")
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
           f'<polyline fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" points="{pts}"/>'
           f'<circle cx="{last_x}" cy="{last_y}" r="3" fill="{color}"/></svg>')
    # st.html strips inline <svg>, so ship it as an image.
    uri = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
    tip = f"Last {len(vals)} days · latest {compact(vals[-1])} · peak {compact(hi)}"
    return f'<img class="tg-spark" src="{uri}" alt="{tip}" title="{tip}" style="width:100%;height:{h}px">'


def _image(url, rank_label: str = "", growth: tuple[str, bool] | None = None) -> str:
    """The item's own picture with rank and growth on top; without a picture, just those two."""
    top = '<div class="tg-top">' + (f'<span class="tg-rank">{_e(rank_label)}</span>' if rank_label else "<span></span>")
    if growth:
        top += f'<span class="tg-growth{" new" if growth[1] else ""}">{_e(growth[0])}</span>'
    top += "</div>"
    if isinstance(url, str) and url.startswith("https://"):
        return f'<div class="tg-img" style="background-image:url(\'{_e(url)}\')">{top}</div>'
    return top


def _badges(sources, labels: dict, colors: dict) -> str:
    return '<div class="tg-badges">' + "".join(
        f'<span class="tg-badge"><span class="tg-dot" style="background:{colors.get(s, "#666")}"></span>'
        f'{_e(labels.get(s, s))}</span>'
        for s in sources) + "</div>"


def _visual_lookup(visuals: pd.DataFrame) -> dict:
    return {} if visuals is None or visuals.empty else visuals.set_index("key").to_dict("index")


def _series(ts: pd.DataFrame, term: str, source: str | None, days: int = 45) -> list[float]:
    if ts is None or ts.empty:
        return []
    s = ts[ts["term"] == term]
    if source and (s["source"] == source).any():
        s = s[s["source"] == source]
    text = s["docs"].notna().any() if "docs" in s else False
    s = s.groupby(pd.to_datetime(s["date"]))["value"].sum().sort_index()
    if s.empty or not text:
        return s.tail(days).tolist()
    # Post sources have no row on days nobody mentioned the term: those days are zero.
    idx = pd.date_range(s.index.max() - pd.Timedelta(days=days - 1), s.index.max(), freq="D")
    return s.reindex(idx, fill_value=0).tolist()


def _headline(posts: pd.DataFrame, term: str) -> str | None:
    if posts is None or posts.empty:
        return None
    p = posts[posts["term"] == term].sort_values("score", ascending=False)
    if p.empty:
        return None
    t = re.sub(r"\s+", " ", str(p.iloc[0]["title"])).strip()
    return f"“{t[:110]}{'…' if len(t) > 110 else ''}”"


def spotlight_html(board: pd.DataFrame, visuals: pd.DataFrame, ts: pd.DataFrame, posts: pd.DataFrame,
                   labels: dict, colors: dict, also: int = 3, per_category: bool = True, top_n: int = 6) -> str:
    """One card per category: its #1 rising term, with picture, growth, sources, sparkline,
    one line of context and the next few risers in that category.
    per_category=False: one card for each of the top_n terms (the view of a single category)."""
    if board.empty:
        return ""
    vis = _visual_lookup(visuals)
    ranked = board.sort_values("trend_score", ascending=False)
    groups = (sorted(ranked.groupby("category", sort=False), key=lambda kv: -kv[1]["trend_score"].max())
              if per_category else [(r["category"], ranked.iloc[[i]]) for i, (_, r) in enumerate(ranked.head(top_n).iterrows())])
    cards = []
    for rank, (cat, g) in enumerate(groups, 1):
        top = g.iloc[0]
        v = vis.get(norm_key(top["term"]), {})
        sources = list(top["sources"]) if top.get("sources") is not None else []
        desc = v.get("description")
        desc = desc if isinstance(desc, str) and desc else _headline(posts, top["term"])
        spark = sparkline(_series(ts, top["term"], sources[0] if sources else None), colors.get(
            sources[0] if sources else "", "#257de0"))
        rest = g.iloc[1:1 + also]
        also_html = ("Also: " + " · ".join(
            f"{_e(r.term)} <b>{_e(growth_label(r.velocity, r.is_new)[0])}</b>" for r in rest.itertuples())
            if len(rest) else "")
        title = _e(top["term"])
        if isinstance(v.get("link"), str):
            title = f'<a href="{_e(v["link"])}" target="_blank" rel="noopener">{title}</a>'
        cards.append(
            '<div class="tg-card">'
            + _image(v.get("image_url"), "#1" if per_category else f"#{rank}", growth_label(top["velocity"], top["is_new"]))
            + '<div class="tg-body">'
            + f'<div class="tg-cat">{_e(cat.replace("_", " "))}'
            + f' · score {float(top["trend_score"]):.0f}</div>'
            + f'<div class="tg-term">{title}</div>'
            + (f'<div class="tg-desc">{_e(desc)}</div>' if desc else "")
            + _badges(sources, labels, colors)
            + spark
            + (f'<div class="tg-also">{also_html}</div>' if also_html else "")
            + "</div></div>")
    return CSS + '<div class="tg-grid">' + "".join(cards) + "</div>"


def _strip(items: list[dict]) -> str:
    cards = []
    for it in items:
        body = (f'<div class="tg-body"><div class="tg-term">{_e(it["title"])}</div>'
                f'<div class="tg-meta">{_e(it.get("meta", ""))}</div></div>')
        card = '<div class="tg-card tg-small">' + _image(it.get("image"), it.get("rank", ""), it.get("growth")) + body + "</div>"
        if isinstance(it.get("link"), str):  # parquet gives NaN, not None, for a missing link
            card = f'<a href="{_e(it["link"])}" target="_blank" rel="noopener" style="text-decoration:none;color:inherit">{card}</a>'
        cards.append(card)
    return CSS + '<div class="tg-strip">' + "".join(cards) + "</div>" if cards else ""


def shorts_strip(shorts: pd.DataFrame, n: int = 6) -> str:
    if shorts is None or shorts.empty:
        return ""
    items = []
    for i, r in enumerate(shorts.sort_values("views_per_day", ascending=False).head(n).itertuples(), 1):
        items.append({"title": str(r.title)[:70], "image": youtube_thumb(r.video_id),
                      "category": r.category, "rank": f"#{i}", "link": r.url,
                      "meta": f"{compact(r.views_per_day)} views/day · {r.channel}"})
    return _strip(items)


def charts_strip(charts: pd.DataFrame, labels: dict, n: int = 12) -> str:
    """Today's chart toppers (movies, songs, apps...) with the art the chart itself provides."""
    if charts is None or charts.empty:
        return ""
    top = charts.sort_values("rank").groupby(["source", "chart"]).head(2).sort_values("rank").head(n)
    return _strip([{"title": str(r.title)[:60], "image": getattr(r, "image_url", None), "rank": f"#{int(r.rank)}",
                    "link": r.url, "meta": f"{r.chart.replace('_', ' ')} · {labels.get(r.source, r.source)}"}
                   for r in top.itertuples()])


def games_strip(games_movers: pd.DataFrame, games_now: pd.DataFrame, visuals: pd.DataFrame,
                labels: dict, n: int = 6) -> tuple[str, str]:
    """Rising games when growth scores exist, otherwise today's most played. Returns (title, html)."""
    vis = _visual_lookup(visuals)
    items = []
    if games_movers is not None and not games_movers.empty:
        title = "Games on the rise"
        g = games_movers.sort_values("emergence_score", ascending=False).drop_duplicates("term").head(n)
        for i, r in enumerate(g.itertuples(), 1):
            v = vis.get(norm_key(r.term), {})
            items.append({"title": r.term, "image": v.get("image_url"), "rank": f"#{i}",
                          "growth": growth_label(r.velocity, r.is_new), "link": v.get("link"),
                          "meta": f"{compact(r.recent_mean)}/day · {labels.get(r.source, r.source)}"})
    elif games_now is not None and not games_now.empty:
        title = "Most played games today"
        for i, r in enumerate(games_now.head(n).itertuples(), 1):
            v = vis.get(norm_key(r.game), {})
            meta = []
            if pd.notna(r.steam_peak_players):
                meta.append(f"{compact(r.steam_peak_players)} Steam players")
            if pd.notna(r.twitch_viewers):
                meta.append(f"{compact(r.twitch_viewers)} Twitch viewers")
            items.append({"title": r.game, "image": v.get("image_url"), "rank": f"#{i}",
                          "link": v.get("link"), "meta": " · ".join(meta)})
    else:
        return "", ""
    return title, _strip(items)


# ---------- Trend charts ----------
INK, INK_2, GRID, MUTED = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def stage(velocity, accel, is_new, rising: float = 0.32, cooling=False, still_popular=False) -> str:
    """Where a term is in its life: rising = growth past the leaderboard's +25% bar (log2 0.32).

    cooling: the latest day gave back over half the rise (scoring.score_series), so it's likely past its peak.
    still_popular: an established meme format that didn't pass the rising bar (trendscope/ml/formats.py).
    """
    if not pd.isna(still_popular) and bool(still_popular):
        return "Still popular"
    if not pd.isna(cooling) and bool(cooling):
        return "Cooling off"
    if not pd.isna(is_new) and bool(is_new):
        return "New"
    if velocity >= rising:
        return "Accelerating" if accel > 0 else "Peaking"
    return "Fading" if velocity <= -rising else "Steady"


def momentum_map(scores: pd.DataFrame, on_board: set, min_z: float = 1.5, rising: float = 0.32):
    """Growth vs how unusual the jump is, for every scored series. Top-right = clear risers;
    high growth with a low z-score is a noisy series; high volume but flat sits on the x axis."""
    import plotly.graph_objects as go

    if scores.empty:
        return None
    d = scores.assign(
        x=scores["zscore"].clip(-3, 10), y=scores["velocity"].clip(-2, 5),
        growth=[growth_label(v, n)[0] for v, n in zip(scores["velocity"], scores["is_new"], strict=False)],
        stage=[stage(v, a, n, rising, c) for v, a, n, c in zip(
            scores["velocity"], scores["accel"], scores["is_new"],
            scores["cooling"] if "cooling" in scores else [False] * len(scores), strict=False)],
        hit=scores["term"].isin(on_board))
    fig = go.Figure()
    for hit, color, name in [(False, MUTED, "Other scored terms"), (True, "#257de0", "On the leaderboard")]:
        p = d[d["hit"] == hit]
        fig.add_trace(go.Scatter(
            x=p["x"], y=p["y"], mode="markers", name=name,
            marker=dict(size=10, color=color, line=dict(width=2, color="white")),
            customdata=p[["term", "category", "source", "growth", "zscore", "stage"]],
            hovertemplate="<b>%{customdata[0]}</b> · %{customdata[1]}<br>%{customdata[2]}<br>"
                          "growth %{customdata[3]} · z-score %{customdata[4]:.1f}<br>%{customdata[5]}<extra></extra>"))
    # Name only the clear risers; points that land on the same spot share one label.
    top = d[d["hit"] & (d["x"] >= min_z) & (d["y"] >= rising)]
    for i, ((x, y), g) in enumerate(top.groupby([top["x"].round(1), top["y"].round(1)])):
        fig.add_annotation(x=x, y=y, text=", ".join(sorted(set(g["term"]))), showarrow=False,
                           yshift=14 if i % 2 == 0 else -14,  # alternate above/below so neighbours don't collide
                           xanchor="right" if x > 8 else "center", font=dict(color=INK, size=11))
    # Thresholds the leaderboard uses, as recessive guides.
    fig.add_vline(x=min_z, line=dict(color=MUTED, width=1, dash="dot"))
    fig.add_hline(y=rising, line=dict(color=MUTED, width=1, dash="dot"))
    fig.add_annotation(x=10, y=rising, text="clear risers ↗", showarrow=False, xanchor="right", yanchor="bottom",
                       font=dict(color=INK_2, size=12))
    ticks = [-0.5, 0, 0.25, 1, 3, 15, 31]
    fig.update_layout(
        height=440, margin=dict(l=0, r=10, t=10, b=0), plot_bgcolor="white",
        legend=dict(orientation="h", y=-0.15), hovermode="closest",
        xaxis=dict(title="How unusual the jump is (z-score, capped at 10)", gridcolor=GRID, zeroline=False),
        yaxis=dict(title="Growth vs previous 4 weeks", gridcolor=GRID, zeroline=False,
                   tickvals=[math.log2(1 + g) for g in ticks],
                   ticktext=["-50%", "0%", "+25%", "+100%", "4×", "16×", "32×+"]))
    return fig


def _peak_share(ts: pd.DataFrame, terms: list[str], days: int):
    """Daily activity per term (rows) and the same as a share of each term's own peak, so terms
    from sources with different units line up."""
    if ts.empty or not terms:
        return None, None
    rows = {t: s.groupby(pd.to_datetime(s["date"]))["value"].sum()
            for t in terms if not (s := ts[ts["term"] == t]).empty}
    if not rows:
        return None, None
    m = pd.DataFrame(rows).T
    m = m.reindex(columns=pd.date_range(m.columns.max() - pd.Timedelta(days=days - 1), m.columns.max()))
    # Missing days: zero for post sources (nobody posted), blank otherwise.
    text_terms = set(ts.loc[ts["docs"].notna(), "term"]) if "docs" in ts else set()
    m.loc[m.index.isin(text_terms)] = m.loc[m.index.isin(text_terms)].fillna(0)
    return m, m.div(m.max(axis=1).replace(0, 1), axis=0)


def takeoff_heatmap(ts: pd.DataFrame, terms: list[str], days: int = 45):
    """Each row is a term's daily activity as a share of its own peak, so you can see the day it
    took off regardless of source units."""
    import plotly.graph_objects as go

    m, share = _peak_share(ts, terms, days)
    if m is None:
        return None
    fig = go.Figure(go.Heatmap(
        z=share.values, x=share.columns, y=share.index, zmin=0, zmax=1, xgap=2, ygap=2,
        colorscale=[[0, "#f3f7fd"], [1, "#0d4ea6"]], customdata=m.values,
        colorbar=dict(title=dict(text="share of peak", side="right"), tickformat=".0%", thickness=10),
        hovertemplate="<b>%{y}</b> %{x|%b %d}<br>%{z:.0%} of its peak (raw %{customdata:,.0f})<extra></extra>"))
    fig.update_layout(height=max(220, 28 * len(share) + 80), margin=dict(l=0, r=0, t=10, b=0),
                      plot_bgcolor="white", yaxis=dict(autorange="reversed"))
    return fig


def trend_table(view: pd.DataFrame, ts: pd.DataFrame, scores: pd.DataFrame, labels: dict, days: int = 30) -> pd.DataFrame:
    """The main trends list, one row per term: the Google Trends / Exploding Topics layout of
    name, status, growth, a sparkline, when it started and where it was seen."""
    if view.empty:
        return pd.DataFrame()
    started = scores.groupby("term")["first_seen"].min() if not scores.empty and "first_seen" in scores else {}
    out = pd.DataFrame({
        "term": view["term"],
        "stage": view["stage"],
        # Percent, rounded. New terms had ~nothing before, so a growth % would be meaningless.
        "growth": [float("nan") if s == "New" else round((2 ** v - 1) * 100)
                   for s, v in zip(view["stage"], view["velocity"], strict=True)],
        "trend": [_series(ts, t, (list(s) or [None])[0], days) for t, s in zip(view["term"], view["sources"],
                                                                                strict=True)],
        "score": view["trend_score"],
        "category": view["category"].str.replace("_", " ").str.capitalize(),
        "sources": [[labels.get(x, x) for x in s] for s in view["sources"]],
        "started": pd.to_datetime(view["term"].map(started)) if len(started) else pd.NaT,
    })
    return out.reset_index(drop=True)


COMPARE_COLORS = ["#257de0", "#f47230", "#00b894", "#6a4ce2"]  # fixed order: first pick is always blue


def compare_chart(ts: pd.DataFrame, terms: list[str], days: int = 60):
    """Up to four terms on one line chart, each scaled so its own peak is 100 (Google Trends style)."""
    import plotly.graph_objects as go

    m, share = _peak_share(ts, terms[:4], days)
    if m is None:
        return None
    fig = go.Figure()
    for (term, row), color in zip(share.iterrows(), COMPARE_COLORS, strict=False):
        fig.add_trace(go.Scatter(
            x=row.index, y=row.values * 100, name=term, mode="lines", connectgaps=True,
            line=dict(color=color, width=2), customdata=m.loc[term].values,
            hovertemplate=f"<b>{_e(term)}</b> %{{x|%b %d}}<br>%{{y:.0f}} of 100 (raw %{{customdata:,.0f}})<extra></extra>"))
    fig.update_layout(height=320, margin=dict(l=0, r=0, t=10, b=0), plot_bgcolor="white", hovermode="x unified",
                      legend=dict(orientation="h", y=-0.15), xaxis=dict(gridcolor=GRID),
                      yaxis=dict(title="Interest (own peak = 100)", gridcolor=GRID, range=[0, 105]))
    return fig


def explain_html(r, labels: dict) -> str:
    """Score breakdown for one board row: the parts of emergence_score, the raw signals and the confidence."""
    def num(x, fmt="{:.2f}"):
        return "-" if x is None or pd.isna(x) else fmt.format(x)

    src = r.get("top_source")
    parts = [("z-score part", r.get("score_z"), f"0.45 x clip(z {num(r.get('zscore'), '{:.1f}')}, 0, 10) / 10"
              + (" (robust, log views)" if r.get("zscore_method") == "robust_log" else "")),
             ("velocity part", r.get("score_velocity"), f"0.35 x clip(v {num(r.get('velocity'))}, 0, 5) / 5"),
             ("acceleration part", r.get("score_accel"), f"slope over the recent days {num(r.get('accel'))}"),
             ("support multiplier", r.get("support_mult"), "0.5 + 0.5 x log(accounts or level), scaled to the day"),
             ("novelty multiplier", r.get("novelty_mult"), "1.15 if first seen in the last ~10 days"),
             ("confirmation multiplier", r.get("confirm_mult"), f"+25% per extra independent source "
              f"({int(r.get('n_sources_agree') or 0)} agreeing)")]
    rows = "".join(f"<tr><td>{_e(n)}</td><td style='text-align:right'>{num(v)}</td><td>{_e(how)}</td></tr>"
                   for n, v, how in parts)
    growth = r.get("recent_mean"), r.get("baseline_mean")
    facts = [f"Top source: {_e(labels.get(src, src))}",
             f"Now {num(growth[0], '{:,.1f}')} vs before {num(growth[1], '{:,.1f}')} per day "
             f"(absolute growth {num(r.get('abs_growth'), '{:+,.1f}')}, relative {glance_ratio(r.get('velocity'))})"]
    if pd.notna(r.get("recent_docs")):
        facts.append(f"{int(r['recent_docs'])} distinct accounts in the recent window"
                     + (f", G2 {r['g2']:.1f}" if pd.notna(r.get("g2")) else ""))
    if pd.notna(r.get("spike_share")):
        facts.append(f"Largest recent day = {r['spike_share']:.0%} of the window; "
                     f"{num(r.get('baseline_days_n'), '{:.0f}')} baseline days collected")
    conf = r.get("confirmed_by")
    if conf is not None and len(conf):
        facts.append("Confirmed by: " + "; ".join(_e(c) for c in conf))
    notes = r.get("confidence_notes")
    facts.append(f"<b>Confidence: {_e(r.get('confidence', '-'))}</b>"
                 + (" (" + "; ".join(_e(n) for n in notes) + ")" if notes is not None and len(notes) else ""))
    return ("<table style='font-size:0.85rem;width:100%'><tr><th>part</th><th>value</th><th>how</th></tr>"
            + rows + "</table><ul style='font-size:0.85rem'>" + "".join(f"<li>{f}</li>" for f in facts) + "</ul>")


def glance_ratio(velocity) -> str:
    return "-" if velocity is None or pd.isna(velocity) else f"x{2 ** velocity:.1f}"
