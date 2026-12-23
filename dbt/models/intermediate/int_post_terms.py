"""dbt Python model: tokenize post text into terms (unigrams + bigrams, plus phrases).

Categories with `phrases: true` in config/sources.yaml (memes_formats) also get 3-4 word
n-grams and quoted phrases, so catchphrases and video formats like "in this town" are counted.

Chain posts ("If you see this, drop a plushie", copied by many accounts) are internet memes,
not product demand: they move to the memes_internet category with format "chain_post", so
they never count toward a product category (see trendscope.features.chain_posts).

`copy_id` identifies the post's text (features.copy_key), so copies of one text can be counted once.

Tokenizing is awkward in SQL, so this one step is Python. It reuses the same
function the ML code and tests use, so there's one definition of a 'term'.
"""
import os
import sys
from pathlib import Path


def model(dbt, session):
    dbt.config(materialized="table")
    sys.path.insert(0, os.environ.get("TRENDSCOPE_REPO", str(Path.cwd().parent)))  # so `trendscope` imports
    import pandas as pd

    from trendscope.features import CHAIN_CATEGORY, chain_posts, copy_key, extract_terms, phrase_categories

    posts = dbt.ref("stg_posts").df()
    posts = posts[["post_id", "post_date", "source", "category", "author", "score", "text"]]
    chain = chain_posts(posts)
    posts["format"] = chain.map({True: "chain_post", False: "post"})
    posts.loc[chain, "category"] = CHAIN_CATEGORY
    posts["copy_id"] = pd.util.hash_array(posts["text"].map(copy_key).to_numpy(object)).astype("int64")
    phrase_cats = phrase_categories()
    posts["term"] = [sorted(extract_terms(t, phrases=c in phrase_cats))
                     for t, c in zip(posts["text"], posts["category"], strict=True)]
    out = posts.drop(columns="text").explode("term").dropna(subset=["term"])
    return out
