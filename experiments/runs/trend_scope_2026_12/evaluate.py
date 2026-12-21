"""Evaluate trend scope on the Dec 20 run (scores as of Dec 19) and the next day, with and without its safeguards.

    python experiments/runs/trend_scope_2026_12/evaluate.py      (needs a built warehouse: cd dbt && dbt build)

"naive" counts every post that names a topic: no Roblox-context split, no everyday-word rule, no meaning check.
It's the "before" for how many Roblox phrases would have looked cross-platform without them.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from trendscope.ml import scope  # noqa: E402

OUT = Path(__file__).resolve().parent
NAIVE = {"roblox_markers": ["zzzz-no-marker"], "title_context": False, "single_word_max_zipf": 99,
         "phrase_common_zipf": 99, "meaning_min_overlap": 0.0}
CROSS = ["cross_platform", "broader_trend_adopted_by_roblox"]


def summary(df: pd.DataFrame) -> dict:
    roblox = df[df["n_games"].fillna(0) > 0]
    generic = df["generic_name"].fillna(False).astype(bool) if "generic_name" in df else pd.Series(False, index=df.index)
    return {
        "topics": len(df),
        "by_scope": df["scope"].value_counts().to_dict(),
        "by_kind_scope": {f"{k}/{s}": int(n) for (k, s), n in df.groupby(["kind", "scope"]).size().items()},
        "roblox_native": int((df["scope"] == "roblox_native").sum()),
        "broader_cultural": int(df["scope"].isin(CROSS).sum()),
        "independent_cross_platform_evidence": int(df["platforms"].map(lambda p: len([x for x in p if x != "roblox"]) >= 2).sum()),
        "roblox_topics_labelled_cross": int(roblox["scope"].isin(CROSS).sum()),
        "generic_name_topics": int(generic.sum()),
        "generic_name_labelled_cross": int((generic & df["scope"].isin(CROSS)).sum()),
    }


def main() -> None:
    res, frames = {}, {}
    for as_of in (date(2026, 12, 19), date(2026, 12, 20)):
        inp = scope.load_inputs(as_of)
        for name, cfg in (("guarded", None), ("naive", {**scope.settings(), **NAIVE})):
            df = scope.run(inp, as_of, cfg)["trend_scope"]
            frames[(as_of, name)] = df
            res[f"{as_of}/{name}"] = summary(df)
    g19, n19, g20 = frames[(date(2026, 12, 19), "guarded")], frames[(date(2026, 12, 19), "naive")], frames[(date(2026, 12, 20), "guarded")]
    # what the safeguards changed (naive cross-platform -> guarded something else)
    m = n19[["topic", "kind", "scope", "platforms"]].merge(g19[["topic", "scope", "platforms", "reasons"]], on="topic",
                                                           suffixes=("_naive", "_guarded"))
    flipped = m[m["scope_naive"].isin(CROSS) & ~m["scope_guarded"].isin(CROSS)]
    flipped.to_csv(OUT / "naive_vs_guarded_dec19.csv", index=False)
    # day-to-day transitions (classification is redone daily)
    t = g19[["topic", "kind", "scope"]].merge(g20[["topic", "kind", "scope"]], on=["topic", "kind"], suffixes=("_dec19", "_dec20"))
    t[t["scope_dec19"] != t["scope_dec20"]].to_csv(OUT / "transitions_dec19_dec20.csv", index=False)
    res["naive_cross_that_guarded_rejects"] = len(flipped)
    res["transitions_dec19_to_dec20"] = int((t["scope_dec19"] != t["scope_dec20"]).sum())
    cols = ["topic", "kind", "scope", "confidence", "lifecycle", "spread", "cultural_momentum", "roblox_momentum",
            "roblox_adoption", "n_games", "n_independent", "top_adopter_share", "roblox_players", "roblox_growth",
            "platforms", "roblox_context_platforms", "generic_name", "games", "formats", "timing_note", "reasons"]
    g19[[c for c in cols if c in g19]].to_csv(OUT / "topics_dec19.csv", index=False)
    board = g19[g19["kind"] == "board"][["topic", "scope", "confidence", "platforms", "reasons"]]
    board.to_csv(OUT / "board_scope_dec19.csv", index=False)
    (OUT / "metrics.json").write_text(json.dumps(res, indent=2, default=str))
    print(json.dumps(res, indent=2, default=str))


if __name__ == "__main__":
    main()
