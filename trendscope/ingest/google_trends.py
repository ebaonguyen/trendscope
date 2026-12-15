"""Google Trends via pytrends (unofficial, free, rate-limited).

Google Trends values are relative (0-100 within each request), so each term is
queried on its own and we only ever compare a term against its own history.
Failures are expected now and then (HTTP 429), so every call is best-effort.
"""
from __future__ import annotations

import logging
import time

import pandas as pd

from ..config import categories

log = logging.getLogger(__name__)


def fetch_terms(terms: list[tuple[str, str]], timeframe: str = "today 3-m") -> pd.DataFrame:
    try:
        from pytrends.request import TrendReq
    except ImportError:
        log.warning("pytrends not installed, skipping Google Trends")
        return pd.DataFrame()
    # retries/backoff must stay 0: pytrends passes a urllib3 argument that urllib3 2.x removed.
    try:
        py = TrendReq(hl="en-US", tz=0, retries=0, backoff_factor=0)
    except Exception as e:  # noqa: BLE001  the constructor already calls Google
        log.warning("google trends unavailable: %s", e)
        return pd.DataFrame()
    frames = []
    for category, term in terms:
        try:
            py.build_payload([term], timeframe=timeframe, geo="US")
            df = py.interest_over_time()
        except Exception as e:  # noqa: BLE001  pytrends raises many types
            log.warning("google trends failed for %r: %s", term, e)
            time.sleep(10)
            continue
        if df.empty:
            continue
        frames.append(pd.DataFrame({
            "date": df.index.date,
            "source": "google_trends",
            "category": category,
            "term": term.lower(),
            "value": df[term].astype(float).values,
        }))
        time.sleep(3)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def ingest_watchlist() -> pd.DataFrame:
    terms = [(c, t) for c, cfg in categories().items() for t in cfg.get("google_trends", [])]
    return fetch_terms(terms)
