"""News coverage from the GDELT DOC 2.0 API (free, no key, updated every 15 minutes).

For each watchlist term we ask for the number of matching news articles per day over the last
90 days (GDELT's DOC API keeps a rolling 3 months). Like Wikipedia pageviews, every run refetches
the whole window, so terms added to the watchlist later get their full history too.

`value` is the raw article count. `total` is every article GDELT monitored that day (its "norm"),
kept so coverage share can be computed later if GDELT's own volume shifts.

GDELT asks for at most one request every 5 seconds, and answers too-fast callers with a plain-text
message instead of JSON, so non-JSON replies are skipped. From GitHub's servers it refused most requests
after waits of 5, 25 and 50 seconds alike (Dec 2026). Waiting that out took 35-39 minutes of the daily run's 45 and cost every source its data
on Dec 23 2026, so each term gets one try per run and the whole source stops after `max_seconds`.
"""
from __future__ import annotations

import logging
import time
from datetime import UTC, datetime, timedelta

import pandas as pd

from ..config import categories, load_config
from .http import fetch

log = logging.getLogger(__name__)
URL = "https://api.gdeltproject.org/api/v2/doc/doc"
PAUSE = 10.0  # between requests; GDELT's published limit is one every 5 seconds


def settings() -> dict:
    return {"language": "english", "days": 90, "max_seconds": 300, **(load_config().get("news", {}).get("gdelt") or {})}


def build_query(term: str, language: str | None = None, country: str | None = None) -> str:
    """Exact phrase match (GDELT needs quotes around multi-word terms), plus optional source filters."""
    parts = [f'"{term}"' if " " in term.strip() else term.strip()]
    if language:
        parts.append(f"sourcelang:{language}")
    if country:
        parts.append(f"sourcecountry:{country}")
    return " ".join(parts)


def parse_timeline(data: dict | None) -> pd.DataFrame:
    """GDELT timelinevolraw JSON -> one row per day with `value` (articles) and `total` (all articles).

    Sums by calendar day, so it works whatever resolution GDELT picked for the window.
    """
    points = [p for series in (data or {}).get("timeline", []) for p in series.get("data", [])]
    if not points:
        return pd.DataFrame(columns=["date", "value", "total"])
    df = pd.DataFrame({
        "date": pd.to_datetime([str(p["date"])[:8] for p in points], format="%Y%m%d").date,
        "value": [float(p.get("value", 0)) for p in points],
        "total": [float(p.get("norm", 0)) for p in points],
    })
    return df.groupby("date", as_index=False).sum()


def fetch_term(term: str, start: datetime, end: datetime, language: str | None = None,
               country: str | None = None) -> pd.DataFrame:
    params = {"query": build_query(term, language, country), "mode": "timelinevolraw", "format": "json",
              "startdatetime": f"{start:%Y%m%d%H%M%S}", "enddatetime": f"{end:%Y%m%d%H%M%S}"}
    resp = fetch(URL, params=params, retries=1, pause=0)  # ingest_watchlist spaces the requests
    if resp is None:
        return parse_timeline(None)
    try:
        data = resp.json()
    except ValueError:  # rate-limit notice or a query GDELT rejected (e.g. a keyword that is too short)
        log.warning("gdelt: no data for %r: %s", term, resp.text[:200].strip())
        return parse_timeline(None)
    return parse_timeline(data)


def ingest_watchlist() -> pd.DataFrame:
    cfg = settings()
    # Whole UTC days only: stop at midnight so today's partial count never looks like a drop.
    end = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    start = end - timedelta(days=int(cfg["days"]))
    terms = [(category, term) for category, ccfg in categories().items() for term in ccfg.get("gdelt", [])]
    if terms:  # start somewhere else each day, so a run cut short doesn't always skip the same terms
        first = end.toordinal() * 5 % len(terms)
        terms = terms[first:] + terms[:first]
    deadline = time.monotonic() + float(cfg["max_seconds"])
    frames, tried = [], 0
    for category, term in terms:
        if tried:
            time.sleep(PAUSE)
        if time.monotonic() >= deadline:
            break
        tried += 1
        df = fetch_term(term, start, end, cfg.get("language"), cfg.get("country"))
        if not df.empty:
            frames.append(df.assign(source="gdelt", category=category, term=term.lower()))
    log.warning("gdelt: %d of %d terms landed, %d not tried (%ss limit)", len(frames), len(terms), len(terms) - tried,
                cfg["max_seconds"])
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    out["fetched_at"] = pd.Timestamp.now(tz="UTC")
    return out
