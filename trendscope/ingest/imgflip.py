"""Imgflip meme templates (no key needed).

GET https://api.imgflip.com/get_memes returns the ~100 templates captioned most in the last
30 days, in that order, with an all-time caption estimate. A template climbing this chart
(or entering it) is a meme format taking off. https://imgflip.com/api
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime

import pandas as pd

from .http import get_json

log = logging.getLogger(__name__)
API = "https://api.imgflip.com/get_memes"


def ingest() -> pd.DataFrame:
    now = datetime.now(UTC)
    data = get_json(API) or {}
    memes = data.get("data", {}).get("memes", []) if data.get("success") else []
    rows = [{"date": now.date(), "fetched_at": now, "template_id": str(m["id"]), "name": m.get("name", ""),
             "rank": rank, "captions": int(m.get("captions") or 0), "url": m.get("url", "")}
            for rank, m in enumerate(memes, start=1) if m.get("id")]
    log.info("imgflip: %d templates", len(rows))
    return pd.DataFrame(rows)
