"""Group emerging terms into topics using the posts they appear in.

Each term becomes a 'document' made of the recent titles that mention it.
TF-IDF + cosine distance + agglomerative clustering then puts e.g. "labubu",
"pop mart", and "blind box" in the same topic because they co-occur in posts.
"""
from __future__ import annotations

import pandas as pd
from sklearn.cluster import AgglomerativeClustering
from sklearn.feature_extraction.text import TfidfVectorizer

from ..features import tokenize


def cluster_terms(board: pd.DataFrame, posts: pd.DataFrame, hits: dict[str, list],
                  distance_threshold: float = 0.85) -> pd.DataFrame:
    """hits: term -> index labels of the posts mentioning it (score._posts_per_term)."""
    board = board.copy()
    board["cluster_id"] = range(len(board))
    board["topic"] = board["term"]
    if len(board) < 3 or posts.empty:
        return board

    docs = []
    for term in board["term"]:
        texts = posts.loc[hits[term][:200], "text"]
        docs.append(" ".join(texts) if len(texts) else term)

    vec = TfidfVectorizer(tokenizer=tokenize, token_pattern=None, lowercase=False,
                          ngram_range=(1, 2), sublinear_tf=True)
    X = vec.fit_transform(docs).toarray()
    model = AgglomerativeClustering(
        n_clusters=None, metric="cosine", linkage="average", distance_threshold=distance_threshold
    )
    board["cluster_id"] = model.fit_predict(X)
    # Name each topic after its highest-scoring term.
    lead = board.sort_values("trend_score", ascending=False).groupby("cluster_id")["term"].first()
    board["topic"] = board["cluster_id"].map(lead)
    return board
