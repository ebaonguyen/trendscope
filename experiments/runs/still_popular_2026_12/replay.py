"""Replay detection.still_popular day by day, then with each bar moved. Needs a built warehouse.

    PYTHONPATH=. python experiments/runs/still_popular_2026_12/replay.py > experiments/runs/still_popular_2026_12/replay.txt
"""
from datetime import date, timedelta

from trendscope.config import detection
from trendscope.ml import formats, score

START, END = date(2026, 12, 18), date(2026, 12, 27)
DAYS = [START + timedelta(days=i) for i in range((END - START).days + 1)]
LOOSER_TIGHTER = {"min_channels": (8, 15), "min_days": (4, 8), "min_title_share": (0.35, 0.65),
                  "min_hashtag_channels": (2, 8), "min_view_rank": (0.0, 0.55), "min_meme_share": (0.5, 0.8)}


def main():
    cfg = detection()
    base = cfg["still_popular"]
    posts = score.load_shorts_posts(START - timedelta(days=base["window_days"]))

    def terms(day, **over):
        return formats.still_popular(posts, day, {**base, **over}, cfg["recent_days"])

    for d in DAYS:
        print(d, "; ".join(f"{r.term} ({r.channels} channels, {r.days} days, titles {r.title_share:.2f}, "
                           f"view rank {r.view_rank:.2f}, median views {r.median_views:,.0f})"
                           for r in terms(d).itertuples()) or "-")
    print("\nDays each format is found, per setting")
    for name, over in [("as configured", {})] + [(f"{k}={v}", {k: v}) for k, vs in LOOSER_TIGHTER.items() for v in vs]:
        n: dict[str, int] = {}
        for d in DAYS:
            for t in terms(d, **over)["term"]:
                n[t] = n.get(t, 0) + 1
        print(f"{name:26}", dict(sorted(n.items(), key=lambda kv: -kv[1])))


if __name__ == "__main__":
    main()
