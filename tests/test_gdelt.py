from datetime import date

import pytest

from trendscope.ingest import gdelt


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    """A fake clock: sleeping moves it, so nothing really waits."""
    now = [0.0]
    monkeypatch.setattr(gdelt.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(gdelt.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    return now


class _Resp:
    def __init__(self, payload=None, text=""):
        self._payload, self.text = payload, text

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


def _timeline(points):
    return {"timeline": [{"series": "Article Count",
                          "data": [{"date": d, "value": v, "norm": n} for d, v, n in points]}]}


def test_build_query_quotes_phrases_and_adds_filters():
    assert gdelt.build_query("dubai chocolate", "english") == '"dubai chocolate" sourcelang:english'
    assert gdelt.build_query("matcha", None, "US") == "matcha sourcecountry:US"


def test_parse_timeline_sums_to_days():
    df = gdelt.parse_timeline(_timeline([("20261215T000000Z", 3, 1000), ("20261215T120000Z", 2, 900),
                                         ("20261216T000000Z", 0, 1500)]))
    assert list(df["date"]) == [date(2026, 12, 15), date(2026, 12, 16)]
    assert list(df["value"]) == [5.0, 0.0] and list(df["total"]) == [1900.0, 1500.0]
    assert gdelt.parse_timeline(None).empty and gdelt.parse_timeline({}).empty


def test_ingest_watchlist(monkeypatch):
    monkeypatch.setattr(gdelt, "categories", lambda: {"food": {"gdelt": ["Dubai Chocolate", "matcha"]},
                                                      "toys": {"wikipedia": ["Labubu"]}})
    monkeypatch.setattr(gdelt, "load_config", lambda: {"news": {"gdelt": {"days": 30, "country": "US"}}})
    queries = []

    def fake_fetch(url, params=None, **_):
        queries.append(params)
        if params["query"].startswith("matcha"):
            return _Resp(text="Please limit requests to one every 5 seconds")  # GDELT's plain-text throttle
        return _Resp(_timeline([("20261216T000000Z", 12, 1000)]))

    monkeypatch.setattr(gdelt, "fetch", fake_fetch)
    df = gdelt.ingest_watchlist()
    assert sorted(q["query"] for q in queries) == ['"Dubai Chocolate" sourcelang:english sourcecountry:US',
                                                   "matcha sourcelang:english sourcecountry:US"]
    assert queries[0]["mode"] == "timelinevolraw" and queries[0]["enddatetime"].endswith("000000")
    assert len(df) == 1
    row = df.iloc[0]
    assert (row["source"], row["category"], row["term"], row["value"]) == ("gdelt", "food", "dubai chocolate", 12.0)
    assert "fetched_at" in df


def test_ingest_watchlist_empty(monkeypatch):
    monkeypatch.setattr(gdelt, "categories", lambda: {"food": {"gdelt": ["matcha"]}})
    monkeypatch.setattr(gdelt, "fetch", lambda *a, **k: None)
    assert gdelt.ingest_watchlist().empty


def test_stops_at_the_time_limit_and_keeps_what_landed(monkeypatch, clock):
    terms = [f"term{i}" for i in range(27)]
    monkeypatch.setattr(gdelt, "categories", lambda: {"food": {"gdelt": terms}})
    monkeypatch.setattr(gdelt, "load_config", lambda: {"news": {"gdelt": {"max_seconds": 300}}})
    calls = []

    def slow_fetch(url, params=None, retries=3, **_):
        assert retries == 1  # waiting out refusals is what used up the daily run
        calls.append(params["query"].split()[0])
        clock[0] += 30  # the slowest a request can be: fetch's timeout
        return _Resp(_timeline([("20261216T000000Z", 5, 1000)])) if len(calls) % 4 == 0 else None

    monkeypatch.setattr(gdelt, "fetch", slow_fetch)
    df = gdelt.ingest_watchlist()
    assert clock[0] <= 330 and len(calls) < len(terms)
    assert df["term"].nunique() == len(calls) // 4 > 0


def test_every_term_gets_a_turn_across_days(monkeypatch):
    terms = [f"term{i}" for i in range(27)]
    monkeypatch.setattr(gdelt, "categories", lambda: {"food": {"gdelt": terms}})
    monkeypatch.setattr(gdelt, "load_config", lambda: {"news": {"gdelt": {"max_seconds": 45}}})  # five tries a day
    seen = set()
    monkeypatch.setattr(gdelt, "fetch", lambda url, params=None, **_: seen.add(params["query"].split()[0]))

    class Day(gdelt.datetime):
        n = 1

        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, cls.n, 18, tzinfo=tz)

    monkeypatch.setattr(gdelt, "datetime", Day)
    for Day.n in range(1, 8):
        gdelt.ingest_watchlist()
    assert seen == set(terms)
