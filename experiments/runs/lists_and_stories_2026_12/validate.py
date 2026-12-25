"""Each change on its own, on the board as the daily run builds it. Run from the repo root (about a minute):

    python experiments/runs/lists_and_stories_2026_12/validate.py

1. The Dec 22 run (scores as of Dec 21): top-list sources with absent = 0 (before) and absent = unknown (after).
   That run counted Dec 22 rows towards the 10-day warm-up, so the warm-up is set to 9 days here.
2. The same day with YouTube scored early (8 days of history, 5 of baseline): fragments only, then one row per story
   at three strengths.
"""
from datetime import date, timedelta

from trendscope.config import detection
from trendscope.ml import backtest, quality, score, scoring

AS_OF = date(2026, 12, 21)
STORY = {"off": None, "0.5/0.3": (0.5, 0.3), "0.6/0.4 (shipped)": (0.6, 0.4), "0.7/0.5": (0.7, 0.5)}


def main() -> None:
    cfg = detection()
    known = backtest._known_on(score.load_signals(), AS_OF, backtest.gtrends_fetches())
    generic = score.filter_posts(cfg, AS_OF - timedelta(days=cfg["recent_days"]))
    posts = score.load_posts(AS_OF - timedelta(days=cfg["recent_days"] + 3))
    posts = posts[posts["date"] <= AS_OF]

    def board(c):
        scores, _ = score.compute_scores(known, AS_OF, c, generic)
        b = scoring.leaderboard(scores, top_k=c["top_k"], **c["leaderboard"])
        return b, score._posts_per_term(b, posts)

    quality.MIN_HISTORY_DAYS = 9
    for name, on in (("absent = 0", False), ("absent = unknown", True)):
        b, hits = board({**cfg, "list_sources": {**cfg["list_sources"], "enabled": on}})
        m = score.merge_fragments(b, hits)
        print(f"[lists] {name}: {len(m)} rows, {m['top_source'].value_counts().to_dict()}\n    {', '.join(m['term'])}")

    quality.MIN_HISTORY_DAYS, scoring.MIN_BASELINE_DAYS = 8, 5
    b, hits = board(cfg)
    for name, strength in STORY.items():
        s = strength and {"enabled": True, "min_shared": strength[0], "min_own": strength[1]}
        m = score.merge_fragments(b, hits, s)
        print(f"[stories] {name}: {len(m)} rows; "
              + "; ".join(f"{r.term} (+{len(r.variants)})" if r.variants else r.term for r in m.itertuples()))


if __name__ == "__main__":
    main()
