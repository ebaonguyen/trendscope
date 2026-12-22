"""Validation of copied_posts: the board as the daily run shows it (after merge_fragments), check off vs on.

The experiment runner skips merge_fragments, so it counts every fragment of one pasted text as a separate noise
term. Run from the repo root: python experiments/runs/copied_posts_2026_12/live_board.py (slow if scores aren't cached)
"""
from datetime import date, timedelta

import pandas as pd

from trendscope import review
from trendscope.config import detection
from trendscope.ml import backtest, experiment, quality, score, scoring

START, END = date(2026, 11, 24), date(2026, 12, 20)


def main() -> None:
    cfg, labels = detection(), review.load()
    days = [START + timedelta(days=i) for i in range((END - START).days + 1)]
    scores: dict[date, pd.DataFrame] = {}

    def keep(s, _sig, as_of, _cfg):
        scores[as_of] = s
        return s

    experiment.replay(score.load_signals(), days, {**cfg, "copied_posts": None}, transform=keep,
                      fetches=backtest.gtrends_fetches())
    posts = score.load_posts(START - timedelta(days=6))
    for name, settings in (("off", None), ("on", {**cfg["copied_posts"], "enabled": True})):
        boards = []
        for as_of, s in scores.items():
            board = scoring.leaderboard(quality.flag_copied_posts(s, settings), top_k=cfg["top_k"], **cfg["leaderboard"])
            window = posts[(posts["date"] <= as_of) & (posts["date"] >= as_of - timedelta(days=6))]
            boards.append(score.merge_fragments(board, score._posts_per_term(board, window)).assign(as_of=as_of))
        flags = pd.concat(boards)
        verdict = flags["term"].map(labels.set_index("term")["verdict"])
        real, noise = (flags.loc[verdict == v, "term"].nunique() for v in ("real", "noise"))
        print(name, {"rows": len(flags), "real": real, "noise": noise, "precision": round(real / (real + noise), 3),
                     "noise_rows": int((verdict == "noise").sum()), **experiment.ranking(flags, labels)})


if __name__ == "__main__":
    main()
