from __future__ import annotations

import logging
import time

import requests

from ..config import USER_AGENT

log = logging.getLogger(__name__)
_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT


def get_json(url: str, *, params=None, headers=None, json=None, retries: int = 3, pause: float = 1.0):
    """GET (or POST when `json` is given) with polite retries and backoff on 429/5xx. Returns None on 404/403."""
    for attempt in range(retries):
        resp = _session.request("POST" if json else "GET", url, params=params, headers=headers, json=json, timeout=30)
        if resp.status_code in (403, 404):
            log.warning("%s -> %s, skipping", url, resp.status_code)
            return None
        if resp.status_code == 429 or resp.status_code >= 500:
            wait = pause * 2 ** attempt * 5
            log.warning("%s -> %s, retrying in %.0fs", url, resp.status_code, wait)
            time.sleep(wait)
            continue
        resp.raise_for_status()
        time.sleep(pause)  # stay well under free rate limits
        return resp.json()
    log.error("giving up on %s", url)
    return None
