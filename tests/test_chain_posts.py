import pandas as pd

from trendscope import features
from trendscope.ml import scoring


def _posts(texts, source="bluesky"):
    return pd.DataFrame({"post_id": [f"p{i}" for i in range(len(texts))], "source": source,
                         "author": [f"a{i}" for i in range(len(texts))], "text": texts})


def test_same_template_from_five_accounts_is_a_chain_post():
    texts = ["If you see this, drop a plushie 🧸❤️ | ", "you see this, drop a plushie 🧸 | ",
             "If you see this, drop a plushie\\nMy dusty Deadpool plushie! | ",
             "If you see this, drop a plushie 💜😈 | ", "if you see this drop a plushie | ",
             "Got a new plushie today, so soft | "]
    texts[2] = texts[2].replace("\\n", "\n")
    assert features.chain_posts(_posts(texts)).tolist() == [True] * 5 + [False]


def test_four_accounts_short_lines_and_hacker_news_are_not_chains():
    four = ["If you see this, drop a plushie | "] * 4
    assert not features.chain_posts(_posts(four)).any()
    short = ["my plushie! | "] * 9  # too short to be a template
    assert not features.chain_posts(_posts(short)).any()
    hn = ["Show HN: A tiny database written in Rust | "] * 9  # same article submitted many times
    assert not features.chain_posts(_posts(hn, source="hackernews")).any()


def test_label_trends_format_and_evidence():
    board = pd.DataFrame({"term": ["drop plushie", "matcha", "labubu", "astra"],
                          "sources": [["bluesky"], ["wikipedia"], ["bluesky", "google_trends"], ["hackernews"]],
                          "gt_confirmed": [pd.NA, pd.NA, pd.NA, True]})
    out = scoring.label_trends(board, pd.Series({"drop plushie": 0.9, "labubu": 0.1})).set_index("term")
    assert out["format"].to_dict() == {"drop plushie": "chain_post", "matcha": "post", "labubu": "post",
                                       "astra": "post"}
    assert out["evidence"].to_dict() == {"drop plushie": "buzz only", "matcha": "demand",
                                         "labubu": "demand + buzz", "astra": "demand + buzz"}
