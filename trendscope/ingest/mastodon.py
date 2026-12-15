"""Mastodon trending hashtags (public, no key).

GET /api/v1/trends/tags on each configured instance returns up to 20 trending tags per page,
each with 7 days of history (uses and distinct accounts per day), so the first run already has
a week of data. https://docs.joinmastodon.org/methods/trends/
Trending lists are general (news, photography, ...); the shared noise filter and the
leaderboard thresholds decide which tags count.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime

import pandas as pd

from ..config import load_config
from .http import get_json

log = logging.getLogger(__name__)
PAGE = 20  # the API's max limit


def _cfg() -> dict:
    return load_config().get("memes", {}).get("mastodon", {})


def ingest() -> pd.DataFrame:
    now = datetime.now(UTC)
    cfg = _cfg()
    rows = []
    for instance in cfg.get("instances", ["mastodon.social"]):
        for offset in range(0, cfg.get("max_tags", 40), PAGE):
            tags = get_json(f"https://{instance}/api/v1/trends/tags", params={"limit": PAGE, "offset": offset})
            if not tags:
                break
            for t in tags:
                for h in t.get("history", []):
                    rows.append({"date": datetime.fromtimestamp(int(h["day"]), tz=UTC).date(), "fetched_at": now,
                                 "instance": instance, "tag": str(t.get("name", "")).lower(),
                                 "uses": int(h.get("uses") or 0), "accounts": int(h.get("accounts") or 0)})
            if len(tags) < PAGE:
                break
    log.info("mastodon: %d tag-days", len(rows))
    return pd.DataFrame(rows)
