from datetime import date

from trendscope.ingest import gdelt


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
    assert [q["query"] for q in queries] == ['"Dubai Chocolate" sourcelang:english sourcecountry:US',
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
