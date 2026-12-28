"""tags_and_words_2026_12 on every label (the report only reads the review log, which misses the blind sheet).

    PYTHONPATH=. python experiments/runs/tags_and_words_2026_12/evaluate.py      # after the experiment

Folds same-story terms like production does, so one block of tags isn't counted ten times.
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from trendscope import review
from trendscope.config import detection
from trendscope.ml import experiment, score

HERE = Path(__file__).parent


def labels() -> pd.DataFrame:
    log = review.load()
    missed = pd.read_csv(HERE.parents[2] / "data/review/missed_trends.csv", dtype=str, keep_default_na=False)
    blind = pd.read_csv(HERE.parent / "ranking_rarity_2026_12/blind_terms.csv")
    both = pd.concat([log[log["verdict"] != ""], missed[missed["verdict"] != ""], blind])[["term", "verdict"]]
    return both.drop_duplicates("term")


def fold(flags: pd.DataFrame, posts: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    out = []
    for day, b in flags.groupby("as_of"):
        d = date.fromisoformat(str(day))
        recent = posts[(posts["date"] <= d) & (posts["date"] >= d - timedelta(days=cfg["recent_days"] + 3))]
        out.append(score.merge_fragments(b, score._posts_per_term(b, recent), cfg.get("same_story")))
    return pd.concat(out)


def main() -> None:
    cfg, lab = detection(), labels()
    verdict = lab.set_index("term")["verdict"]
    spec = experiment.load_spec(HERE.parents[1] / "specs/tags_and_words_2026_12.yaml")
    posts = score.load_posts(date.fromisoformat(str(spec["start"])) - timedelta(days=7))
    base = None
    for v in spec["variants"]:
        f = fold(pd.read_csv(HERE / f"flags_{v['name']}.csv"), posts, cfg)
        m = experiment.metrics(f, lab)
        if base is None:
            base = f
        terms = set(f["term"])
        print(f"{v['name']:18} rows/day {m['avg_board']:4} | real {m['real_found']} noise {m['noise_flagged']} "
              f"precision {m['precision']} (n={m['labelled']}) | auc {m['rank_auc']} "
              f"[{m['rank_auc_low']}, {m['rank_auc_high']}] top3 {m['top3_precision']} top1 noise {m['top1_noise']} | "
              f"hold {m['hold_rate']} (n={m['held_judged']})")
        for kind, diff in (("dropped", set(base["term"]) - terms), ("added", terms - set(base["term"]))):
            if diff:
                print(f"    {kind}: " + ", ".join(f"{t} [{verdict.get(t, '?')}]" for t in sorted(diff)))


if __name__ == "__main__":
    main()
