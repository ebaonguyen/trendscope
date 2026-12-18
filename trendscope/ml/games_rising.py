"""Rising games: smaller Steam games and Roblox experiences whose player counts are climbing.

Steam's top 100 and Roblox's "top playing" chart are mostly the same giants every day. This ranks
games by growth instead of size, and leaves out established games that already had a huge player
base a week ago (a brand-new game is kept even when it's already big: that's a breakout).

  now      players on the latest run day
  before   players on the earliest run day of the last `window_days` (same weekday once a week exists)
  growth   now / before - 1
  status   "rising"  growth >= min_growth
           "new"     released/created within `new_days` and not enough history yet to measure growth
  score    log2(1 + growth) * log10(players): doubling at 5,000 players beats doubling at 50
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

DEFAULTS = {
    "window_days": 7,
    "min_growth": 0.25,
    "new_days": 60,
    "top_k": 25,
    "min_players": {"steam": 200, "roblox": 500},
    "established_players": {"steam": 20000, "roblox": 50000},
}
# "[UPD 3.97🔌] Spin and Hide" -> "Spin and Hide": update tags and emoji change every week.
_TAGS = re.compile(r"[\[(【][^\])】]*[\])】]")
_SYMBOLS = re.compile(r"[^\w\s'&:!?.,+\-]")


def clean_name(name: str) -> str:
    out = re.sub(r"\s+", " ", _SYMBOLS.sub("", _TAGS.sub("", str(name or "")))).strip(" -:|")
    return out or str(name or "")


def rank_rising(snap: pd.DataFrame, cfg: dict | None = None) -> pd.DataFrame:
    """snap: one row per platform/id/date with columns platform, id, date, name, players, age_days, url.

    Returns the top rising and new games per platform, best first.
    """
    cfg = {**DEFAULTS, **(cfg or {})}
    cols = ["platform", "game", "players", "players_before", "growth", "days_compared", "age_days",
            "status", "score", "url"]
    if snap is None or snap.empty:
        return pd.DataFrame(columns=cols)
    snap = snap.assign(date=pd.to_datetime(snap["date"]))
    out = []
    for platform, df in snap.groupby("platform"):
        latest = df["date"].max()
        now = df[df["date"] == latest].set_index("id")
        prior = df[(df["date"] < latest) & (df["date"] >= latest - pd.Timedelta(days=cfg["window_days"]))]
        first = prior.sort_values("date").groupby("id").first()
        g = now.join(first[["players", "date"]].rename(columns={"players": "players_before", "date": "before_date"}))
        g["days_compared"] = (latest - g["before_date"]).dt.days
        g["growth"] = g["players"] / g["players_before"].where(g["players_before"] > 0) - 1
        is_new = g["age_days"].notna() & (g["age_days"] <= cfg["new_days"])
        size = g["players_before"].fillna(g["players"])
        established = (size >= cfg["established_players"].get(platform, np.inf)) & ~is_new
        big_enough = g["players"] >= cfg["min_players"].get(platform, 0)
        rising = g["growth"] >= cfg["min_growth"]
        new_unmeasured = is_new & g["growth"].isna()
        g = g[big_enough & ~established & (rising | new_unmeasured)].copy()
        if g.empty:
            continue
        g["status"] = np.where(g["growth"].notna(), "rising", "new")
        log_players = np.log10(g["players"].clip(lower=1))
        # unmeasured new games rank as if they had grown 50%, so a strong newcomer still shows up
        g["score"] = np.log2(1 + g["growth"].fillna(0.5)) * log_players
        g["platform"] = platform
        g["game"] = g["name"].map(clean_name)
        out.append(g.sort_values("score", ascending=False).head(cfg["top_k"]))
    if not out:
        return pd.DataFrame(columns=cols)
    return pd.concat(out).reset_index(drop=True)[cols]
