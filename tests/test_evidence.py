from datetime import date, timedelta

import duckdb
import pandas as pd

from trendscope import evidence

LAST = date(2026, 6, 30)


def test_dossier_shows_spike_resurgence_and_copy_paste(tmp_path, monkeypatch):
    db = tmp_path / "w.duckdb"
    days = [LAST - timedelta(days=i) for i in range(60)][::-1]
    sig = pd.DataFrame({"signal_date": days, "source": "bluesky", "category": "c", "term": "zorb",
                        "value": [50.0 if d == days[5] else (30.0 if d == LAST else 1.0) for d in days],
                        "docs": 3.0})
    posts = pd.DataFrame({"post_id": [f"p{i}" for i in range(4)], "source": "bluesky", "category": "c",
                          "author": ["a", "b", "c", "d"], "post_date": LAST,
                          "title": ["drop a zorb"] * 3 + ["my zorb review"], "url": "u", "channel": "", "text": "",
                          "score": 0, "num_comments": 0, "created_at": pd.Timestamp(LAST, tz="UTC")})
    terms = posts[["post_id", "post_date", "source", "category", "author"]].assign(score=0, format="post", term="zorb")
    with duckdb.connect(str(db)) as con:
        for name, df in {"fct_term_signals": sig, "stg_posts": posts, "int_post_terms": terms}.items():
            con.register("df", df)
            con.execute(f"create table {name} as select * from df")
    monkeypatch.setattr(evidence, "WAREHOUSE", db)
    monkeypatch.setattr(evidence, "MARTS_DIR", tmp_path)
    d = evidence.gather("#zorbs")  # spelling variants match through term_key
    s = d["series"][0]
    assert d["found"] and s["max_before_baseline"] == 50.0 and s["spike_share"] > 0.9
    assert d["authors"]["copy_paste_share"] == 0.75 and d["authors"]["distinct_authors"] == 4
