"""dbt Python model: tokenize post text into terms (unigrams + bigrams).

Tokenizing is awkward in SQL, so this one step is Python. It reuses the same
function the ML code and tests use, so there's one definition of a 'term'.
"""
import os
import sys
from pathlib import Path


def model(dbt, session):
    dbt.config(materialized="table")
    sys.path.insert(0, os.environ.get("TRENDSCOPE_REPO", str(Path.cwd().parent)))  # so `trendscope` imports
    from trendscope.features import extract_terms

    posts = dbt.ref("stg_posts").df()
    posts = posts[["post_id", "post_date", "source", "category", "author", "score", "text"]]
    posts["term"] = posts["text"].map(lambda t: sorted(extract_terms(t)))
    out = posts.drop(columns="text").explode("term").dropna(subset=["term"])
    return out
