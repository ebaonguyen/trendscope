from datetime import date, timedelta

import numpy as np
import pandas as pd

from trendscope.ml import backtest

START = date(2026, 6, 1)
CFG = {"recent_days": 3, "baseline_days": 28, "min_recent_docs": 0, "top_k": 50,
       "leaderboard": {"min_score": 0}}


def _series(term, values):
    return pd.DataFrame({"date": [START + timedelta(days=i) for i in range(len(values))],
                         "source": "wikipedia", "category": "c", "term": term,
                         "value": np.asarray(values, float), "docs": np.nan})


def test_replay_marks_sustained_rise_held_and_one_day_blip_not():
    rng = np.random.default_rng(0)
    flat = list(100 + rng.normal(0, 5, 40))
    sig = pd.concat([
        _series("zorbleriser", flat[:30] + [300] * 10),          # rises on day 30 and stays up
        _series("quxblip", flat[:31] + [400] + flat[32:40]),      # one big day, then back to normal
        _series("steadyflorp", flat),
    ])
    day = START + timedelta(days=31)
    flags = backtest.replay(sig, [day], CFG, horizon=7)
    held = flags.set_index("term")["held"]
    assert held.notna().all()
    assert held["zorbleriser"] and not held["quxblip"]
    assert "steadyflorp" not in held


def test_replay_leaves_held_empty_when_the_future_is_not_in_the_data_yet():
    sig = pd.concat([_series("zorbleriser", [100] * 30 + [300] * 3), _series("steadyflorp", [100] * 33)])
    flags = backtest.replay(sig, [START + timedelta(days=32)], CFG, horizon=7)
    assert flags["held"].isna().all() and len(flags) == 1


def test_summarize_reports_hold_rate_and_labelled_precision():
    flags = pd.DataFrame({"as_of": [START, START, START + timedelta(days=1)], "term": ["a", "b", "a"],
                          "held": [True, False, pd.NA]})
    labels = pd.DataFrame({"term": ["a", "b"], "verdict": ["real", "noise"]})
    out = backtest.summarize(flags, labels)
    assert out["hold_rate"] == 0.5 and out["flags"] == 3 and out["unique_terms"] == 2
    assert out["labelled"] == 2 and out["precision"] == 0.5
