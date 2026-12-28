"""Checks beyond the report for the two ranking experiments. Run after the experiment (uses its score cache):

    PYTHONPATH=. python experiments/runs/ranking_2026_12/validate.py [ranking_rarity_2026_12]

off-board  labelled terms scored in the range but never on the baseline board; each term's best score over its days.
           Held out in ranking_2026_12, in-sample in ranking_rarity_2026_12. "+rejected" adds the ones a filter
           already removes (that is how round 1 was first run)
paired     bootstrap over terms of (variant - baseline) rank_auc on the board's labels
blind      the 41 terms Eric marked after the round 2 spec was committed (blind_terms.csv); every term's best score,
           on the board or not. pooled = board labels + blind
halves     board rank_auc for terms first flagged before / from Dec 11
holds      chance that a flag that held outranks one that didn't (label-free, per flag, bootstrap over terms)
"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from trendscope import review
from trendscope.config import detection
from trendscope.ml import backtest, experiment, quality, score

HERE = Path(__file__).parent


def wins(real, noise):
    real, noise = np.asarray(real, float), np.asarray(noise, float)
    return (real[:, None] > noise) + 0.5 * (real[:, None] == noise)


def paired(base: pd.DataFrame, other: pd.DataFrame, reps: int = 4000) -> str:
    """Both frames: index term, columns verdict, score; same terms."""
    r, n = (base.index[base["verdict"] == k] for k in ("real", "noise"))
    a, b = (wins(f.loc[r, "score"], f.loc[n, "score"]) for f in (base, other))
    rng = np.random.default_rng(0)
    d = []
    for _ in range(reps):
        ix = np.ix_(rng.integers(0, len(r), len(r)), rng.integers(0, len(n), len(n)))
        d.append(b[ix].mean() - a[ix].mean())
    lo, hi = np.percentile(d, [2.5, 97.5])
    return (f"n={len(r)} real, {len(n)} noise: {a.mean():.3f} -> {b.mean():.3f}, "
            f"diff 95% [{lo:+.3f}, {hi:+.3f}], P(better) {np.mean(np.array(d) > 0):.2f}")


def main() -> None:
    cfg = detection()
    review_log = review.load()
    missed = pd.read_csv(HERE.parents[2] / "data/review/missed_trends.csv", dtype=str, keep_default_na=False)
    labels = pd.concat([review_log, missed])[["term", "verdict"]].drop_duplicates("term").set_index("term")["verdict"]
    labels = labels[labels.isin(["real", "noise"])]
    blind = pd.read_csv(HERE.parent / "ranking_rarity_2026_12/blind_terms.csv").set_index("term")["verdict"]
    blind = blind[blind.isin(["real", "noise"])]
    labels = labels[~labels.index.isin(blind.index)]
    sig, fetches = score.load_signals(), backtest.gtrends_fetches()
    run = sys.argv[1] if len(sys.argv) > 1 else HERE.name
    spec = experiment.load_spec(HERE.parents[1] / f"specs/{run}.yaml")
    variants = {x["name"]: experiment._transform(x.get("scores_transform")) for x in spec["variants"]}
    flags = {k: pd.read_csv(HERE.parent / run / f"flags_{k}.csv") for k in variants}
    on_board = set(flags["baseline"]["term"])
    score_cfg = experiment.json.dumps({k: cfg.get(k) for k in experiment.SCORE_KEYS}, sort_keys=True, default=str)
    key = (f"{experiment._fingerprint(sig)}-{experiment._fetches_key(fetches)}-{experiment._code_fingerprint()}-"
           f"{experiment.hashlib.sha256(score_cfg.encode()).hexdigest()[:12]}")
    start, end = (date.fromisoformat(str(spec[k])) for k in ("start", "end"))
    frames = [pd.read_parquet(experiment.CACHE_DIR / key / f"{start + timedelta(days=i)}.parquet")
              for i in range((end - start).days + 1)]
    frames = [quality.flag_copied_posts(f, cfg.get("copied_posts")) for f in frames]

    off, off_all, board, new, pooled = {}, {}, {}, {}, {}
    for name, fn in variants.items():
        s = pd.concat([fn(f, None, None, cfg) if fn else f for f in frames])
        every = s
        s = s[s["term"].isin(set(labels.index) - on_board) & (s["zscore"] > 0)]
        for out, part in ((off_all, s), (off, s[s["rejected_reason"].isna()])):
            best = part.groupby("term")["emergence_score"].max()
            out[name] = pd.DataFrame({"score": best, "verdict": labels.reindex(best.index)})
        old = labels[labels.index.isin(on_board)]
        for out, lab in ((new, blind), (pooled, pd.concat([old, blind]))):
            best = every[every["term"].isin(lab.index)].groupby("term")["emergence_score"].max()
            out[name] = pd.DataFrame({"score": best, "verdict": lab.reindex(best.index)})
        f = flags[name]
        b = f.groupby("term")["trend_score"].max()
        first = f.groupby("term")["as_of"].min()
        board[name] = pd.DataFrame({"score": b, "verdict": labels.reindex(b.index), "first": first}).dropna()
    for name in list(variants)[1:]:
        print(f"\n{name}")
        print("  off-board", paired(off["baseline"], off[name]))
        print("  +rejected", paired(off_all["baseline"], off_all[name]))
        print("  blind    ", paired(new["baseline"], new[name]))
        print("  pooled   ", paired(pooled["baseline"], pooled[name]))
        both = board["baseline"].index.intersection(board[name].index)
        x, y = board["baseline"].loc[both], board[name].loc[both]
        print("  board    ", paired(x, y))
        for label, pick in (("first half", x["first"] < "2026-12-11"), ("second half", x["first"] >= "2026-12-11")):
            print(f"  {label:11}", paired(x[pick], y[pick]))
    print("\nholds")
    for name, f in flags.items():
        f = f.dropna(subset=["held"]).assign(held=lambda d: d["held"].astype(str) == "True")
        rng, groups = np.random.default_rng(0), [g for _, g in f.groupby("term")]
        boot = []
        for _ in range(500):
            g = pd.concat([groups[i] for i in rng.integers(0, len(groups), len(groups))])
            boot.append(wins(g.loc[g["held"], "trend_score"], g.loc[~g["held"], "trend_score"]).mean())
        w = wins(f.loc[f["held"], "trend_score"], f.loc[~f["held"], "trend_score"])
        print(f"  {name:20} {w.mean():.3f} [{np.percentile(boot, 2.5):.3f}, {np.percentile(boot, 97.5):.3f}] "
              f"n={w.shape[0]} held, {w.shape[1]} not")


if __name__ == "__main__":
    main()
