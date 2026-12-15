"""'At a glance' cards for the dashboard: the #1 trend per category with a picture, plus
picture strips of what's hot right now (YouTube Shorts, games).

Pure rendering: image URLs come from the term_visuals mart the daily pipeline builds,
so nothing here calls an API. A missing or broken image falls back to a colored tile.
"""
from __future__ import annotations

import base64
import html
import re

import pandas as pd

from trendscope.ml.visuals import norm_key, youtube_thumb

CATEGORY_EMOJI = {"collectibles_toys": "🧸", "tech_gadgets": "⌨️", "memes_internet": "😂",
                  "food_desserts": "🍫", "fashion_beauty": "💄", "games": "🎮", "tech_news": "📰", "general": "🌐"}
CATEGORY_TINT = {"collectibles_toys": "#f6e3c9", "tech_gadgets": "#dbe8f8", "memes_internet": "#f9dce8", "food_desserts": "#f4e1d4", "fashion_beauty": "#f3def3",
                 "games": "#e1dcf7", "tech_news": "#dfeee5", "general": "#e8e8e8"}

CSS = """
<style>
.tg-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px;margin:4px 0 18px}
.tg-strip{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:10px;margin:4px 0 14px}
.tg-card{border:1px solid rgba(128,128,128,.25);border-radius:12px;overflow:hidden;background:transparent;
  display:flex;flex-direction:column;color:inherit;text-decoration:none}
.tg-img{position:relative;aspect-ratio:16/9;background-size:cover;background-position:center;
  display:flex;align-items:center;justify-content:center;font-size:40px}
.tg-img .tg-rank{position:absolute;top:8px;left:8px;background:rgba(0,0,0,.7);color:#fff;font-size:12px;
  font-weight:600;padding:2px 8px;border-radius:10px}
.tg-img .tg-growth{position:absolute;top:8px;right:8px;background:#006c10;color:#fff;font-size:13px;
  font-weight:700;padding:2px 8px;border-radius:10px}
.tg-img .tg-growth.new{background:#c2185b}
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
</style>
"""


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


def _image(url, category: str, rank_label: str = "", growth: tuple[str, bool] | None = None) -> str:
    tint = CATEGORY_TINT.get(category, "#e8e8e8")
    # The image is layered over a tinted tile with the category emoji: if it's missing or
    # fails to load, the tile shows through instead of a broken-image icon.
    style = f"background-color:{tint};"
    emoji = _e(CATEGORY_EMOJI.get(category, "📈"))
    if url and isinstance(url, str) and url.startswith("https://"):
        style += f"background-image:url('{_e(url)}');"
        emoji = ""
    out = f'<div class="tg-img" style="{style}">{emoji}'
    if rank_label:
        out += f'<span class="tg-rank">{_e(rank_label)}</span>'
    if growth:
        out += f'<span class="tg-growth{" new" if growth[1] else ""}">{_e(growth[0])}</span>'
    return out + "</div>"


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
                   labels: dict, colors: dict, also: int = 3) -> str:
    """One card per category: its #1 rising term, with picture, growth, sources, sparkline,
    one line of context and the next few risers in that category."""
    if board.empty:
        return ""
    vis = _visual_lookup(visuals)
    ranked = board.sort_values("trend_score", ascending=False)
    cards = []
    for cat, g in sorted(ranked.groupby("category", sort=False), key=lambda kv: -kv[1]["trend_score"].max()):
        top = g.iloc[0]
        v = vis.get(norm_key(top["term"]), {})
        sources = list(top["sources"]) if top.get("sources") is not None else []
        desc = v.get("description")
        desc = desc if isinstance(desc, str) and desc else _headline(posts, top["term"])
        spark = sparkline(_series(ts, top["term"], sources[0] if sources else None), colors.get(
            sources[0] if sources else "", "#257de0"))
        rest = g.iloc[1:1 + also]
        also_html = ("Also rising: " + " · ".join(
            f"{_e(r.term)} <b>{_e(growth_label(r.velocity, r.is_new)[0])}</b>" for r in rest.itertuples())
            if len(rest) else "")
        title = _e(top["term"])
        if isinstance(v.get("link"), str):
            title = f'<a href="{_e(v["link"])}" target="_blank" rel="noopener">{title}</a>'
        cards.append(
            '<div class="tg-card">'
            + _image(v.get("image_url"), cat, "#1", growth_label(top["velocity"], top["is_new"]))
            + '<div class="tg-body">'
            + f'<div class="tg-cat">{_e(CATEGORY_EMOJI.get(cat, "📈"))} {_e(cat.replace("_", " "))}'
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
        card = '<div class="tg-card tg-small">' + _image(it.get("image"), it.get("category", "general"),
                                                           it.get("rank", ""), it.get("growth")) + body + "</div>"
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
            items.append({"title": r.term, "image": v.get("image_url"), "category": "games", "rank": f"#{i}",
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
            items.append({"title": r.game, "image": v.get("image_url"), "category": "games", "rank": f"#{i}",
                          "link": v.get("link"), "meta": " · ".join(meta)})
    else:
        return "", ""
    return title, _strip(items)
