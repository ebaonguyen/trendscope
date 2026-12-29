"""Numbers behind docs/goals/project-goals.md and docs/agent-work/framework-evaluation.md.

    PYTHONPATH=. python experiments/runs/framework_eval_2026_12/evaluate.py      (~90 s, needs `cd dbt && dbt build`)

Read-only: replays production scoring for Nov 24 - Dec 27 2026 and one exploratory variant (velocity measured
against one account instead of a fixed 1 per 1,000). Boards are before same-story folding, Gemini and
still-popular formats, like every backtest.
"""
import warnings
from datetime import date, timedelta
from multiprocessing import Pool

import numpy as np
import pandas as pd

from trendscope import review
from trendscope.config import categories, detection
from trendscope.ml import backtest, score, scoring

warnings.filterwarnings("ignore")
DAYS = [date(2026, 11, 24) + timedelta(days=i) for i in range(34)]
CFG = detection()


def one_account(s: pd.DataFrame) -> pd.DataFrame:
    """velocity = log2((now + u) / (before + u)) with u = what one account is worth in that series."""
    post = (s["recent_docs"].fillna(0) > 0) & (s["source"] != "youtube_views")  # views are ln(1 + views), not shares
    unit = (s["recent_mean"] * CFG["recent_days"] / s["recent_docs"].where(post)).clip(lower=1)
    v = np.log2((s["recent_mean"] + unit) / (s["baseline_mean"] + unit))
    s = s.assign(velocity=s["velocity"].where(~post, v))
    s["score_velocity"] = scoring.WEIGHTS["velocity"] * s["velocity"].clip(0, 5) / 5
    base = s["score_z"] + s["score_velocity"] + s["score_accel"]  # the other parts stay as production made them
    return s.assign(emergence_score=(100 * base * s["support_mult"] * s["novelty_mult"]).round(2))


def day(d: date):
    sig = backtest._known_on(score.load_signals(), d, backtest.gtrends_fetches())
    s, _ = score.compute_scores(sig, d, CFG, score.filter_posts(CFG, d - timedelta(days=CFG["recent_days"])))
    if s.empty:
        return s, s
    return tuple(scoring.leaderboard(x, top_k=CFG["top_k"], **CFG["leaderboard"]).assign(as_of=d)
                 for x in (s, one_account(s.reset_index(drop=True))))


def lead(first: pd.DataFrame) -> pd.Series:
    """Days from a term's first flag to its series' highest day (28 days before the flag onward)."""
    sig = score.load_signals()
    series = sig.groupby(["source", "category", "term", "date"])["value"].sum().sort_index()

    def one(r):
        x = series.loc[(r.top_source, r.category, r.term)]
        return (x[x.index >= r.as_of - timedelta(days=28)].idxmax() - r.as_of).days

    return first.apply(one, axis=1)


def main():
    labels = review.load().set_index("term")["verdict"]
    with Pool(4) as pool:
        days = pool.map(day, DAYS, chunksize=1)
    boards = {n: pd.concat([d[i] for d in days if len(d[i])], ignore_index=True) for i, n in enumerate(["production", "one_account"])}
    for name, b in boards.items():
        first = b.sort_values(["as_of", "trend_score"], ascending=[True, False]).drop_duplicates("term").copy()
        first["verdict"] = first["term"].map(labels).replace("", np.nan)
        print(f"\n## {name}\nflags {len(b)}, terms {len(first)}, per day {len(b) / len(DAYS):.1f}")
        print("verdicts", first["verdict"].value_counts(dropna=False).to_dict())
        print("noise", first.loc[first.verdict == "noise", "term"].tolist())
        by = b.groupby("top_source")
        print(pd.DataFrame({"flags": by.size(), "zero_baseline": by["baseline_mean"].agg(lambda x: (x == 0).sum()),
                            "one_day_spike": by["spike_share"].agg(lambda x: (x > 2 / 3).sum()),
                            "max_velocity": by["velocity"].max().round(1), "max_z": by["zscore"].max().round(1)}).to_string())
        if name == "production":
            two = b[b["n_sources_agree"] >= 2]
            print(f"2+ independent families: {len(two)} flags, terms {sorted(two.term.unique())}")
            first["lead"] = lead(first)
            for v in ("real", "too_late", "noise"):
                x = first.loc[first.verdict == v, "lead"]
                print(f"days to peak, {v}: n={len(x)} median={x.median()} after flag={(x > 0).sum()} "
                      f"same day={(x == 0).sum()} before={(x < 0).sum()}")
            m = b.assign(verdict=b["term"].map(labels), spike=b["spike_share"] > 2 / 3)
            for v in ("real", "noise"):
                print(f"{v} terms ever flagged on a one-day spike:", sorted(m[(m.verdict == v) & m.spike].term.unique()))
        else:
            base = boards["production"]
            print("dropped", {t: labels.get(t, "") for t in sorted(set(base.term) - set(b.term))})
            print("added", {t: labels.get(t, "") for t in sorted(set(b.term) - set(base.term))})
            zelda = [x[x.term == "zelda"][["as_of", "velocity", "trend_score"]].round(2).values.tolist() for x in (base, b)]
            print("zelda, production vs variant", zelda)
    gd = [len(c.get("gdelt", [])) for c in categories().values()]
    print("\nGDELT watchlist terms", sum(gd))


if __name__ == "__main__":
    main()
