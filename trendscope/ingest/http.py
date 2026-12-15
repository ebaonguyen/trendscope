from __future__ import annotations

import logging
import time

import requests

from ..config import USER_AGENT

log = logging.getLogger(__name__)
_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT


def post_json(url: str, **kwargs) -> dict:
    """POST on the shared session (User-Agent set), for login/token calls. Raises on HTTP errors."""
    resp = _session.post(url, timeout=30, **kwargs)
    resp.raise_for_status()
    return resp.json()


def fetch(url: str, *, method="GET", params=None, headers=None, json=None, retries: int = 3, pause: float = 1.0):
    """HTTP call with polite retries and backoff on 429/5xx. Returns None on 404/403 or after giving up."""
    for attempt in range(retries):
        wait = pause * 2 ** attempt * 5
        try:
            resp = _session.request(method, url, params=params, headers=headers, json=json, timeout=30)
        except (requests.ConnectionError, requests.Timeout) as e:
            # One dropped connection shouldn't throw away every other request of the run.
            log.warning("%s -> %s, retrying in %.0fs", url, e, wait)
            if attempt + 1 < retries:
                time.sleep(wait)
            continue
        if resp.status_code in (403, 404):
            log.warning("%s -> %s, skipping", url, resp.status_code)
            return None
        if resp.status_code == 429 or resp.status_code >= 500:
            log.warning("%s -> %s, retrying in %.0fs", url, resp.status_code, wait)
            if attempt + 1 < retries:
                time.sleep(wait)
            continue
        resp.raise_for_status()
        time.sleep(pause)  # stay well under free rate limits
        return resp
    log.error("giving up on %s", url)
    return None


def get_json(url: str, **kwargs):
    resp = fetch(url, **kwargs)
    return resp.json() if resp is not None else None
