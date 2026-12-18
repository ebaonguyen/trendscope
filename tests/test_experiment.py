from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from trendscope.ml import backtest, experiment

START = date(2026, 6, 1)
CFG = {"recent_days": 3, "baseline_days": 28, "min_recent_docs": 0, "top_k": 50,
       "leaderboard": {"min_score": 0}}


def _series(term, values):
    return pd.DataFrame({"date": [START + timedelta(days=i) for i in range(len(values))],
                         "source": "wikipedia", "category": "c", "term": term,
                         "value": np.asarray(values, float), "docs": np.nan})


def _sig():
    rng = np.random.default_rng(0)
    flat = list(100 + rng.normal(0, 5, 45))
    return pd.concat([
        _series("zorbleriser", flat[:30] + [300] * 15),
        _series("quxblip", flat[:31] + [400] + flat[32:45]),
        _series("steadyflorp", flat),
    ])


def test_baseline_replay_matches_production_backtest(tmp_path, monkeypatch):
    monkeypatch.setattr(experiment, "CACHE_DIR", tmp_path)
    days = [START + timedelta(days=d) for d in (30, 31, 32)]
    want = backtest.replay(_sig(), days, CFG, horizon=7)
    for cached in (False, True):  # second pass reads the cache it just wrote
        got = experiment.replay(_sig(), days, CFG, horizon=7, cache=True).drop(columns="spike_share")
        pd.testing.assert_frame_equal(got, want, check_dtype=False, obj=f"cached={cached}")
    assert list(tmp_path.rglob("*.parquet")), "scores should have been cached"


def test_transform_and_spike_share(tmp_path, monkeypatch):
    monkeypatch.setattr(experiment, "CACHE_DIR", tmp_path)
    day = [START + timedelta(days=31)]
    flags = experiment.replay(_sig(), day, CFG, horizon=7, cache=False)
    blip = flags.set_index("term").loc["quxblip", "spike_share"]
    assert blip > 0.5  # one day carries most of the 3-day window

    def drop_spikes(scores, sig, as_of, cfg):
        return scores[scores["term"] != "quxblip"]

    flags = experiment.replay(_sig(), day, CFG, horizon=7, transform=drop_spikes, cache=False)
    assert "quxblip" not in set(flags["term"])


def test_metrics_and_compare():
    flags = pd.DataFrame({"as_of": [START, START, START + timedelta(days=1)], "term": ["a", "b", "a"],
                          "category": ["x", "y", "x"], "source": ["s", "s", "s"],
                          "held": [True, False, pd.NA], "spike_share": [0.9, 0.4, 0.5],
                          "trend_score": [20.0, 10.0, 20.0], "days_to_peak": [3, 0, 2]})
    labels = pd.DataFrame({"term": ["a", "c"], "verdict": ["real", "real"]})
    m = experiment.metrics(flags, labels)
    assert m["board_overlap"] == 0.5 and m["one_day_terms"] == 0.5 and m["spike_flags"] == pytest.approx(1 / 3, 0.01)
    assert m["recall_labelled"] == 0.5 and m["by_category"]["x"] == {"n": 1, "hold_rate": 1.0, "labelled": 1, "precision": 1.0}
    d = experiment.compare({"baseline": flags, "v": flags[flags["term"] == "a"]},
                           pd.DataFrame({"term": ["b"], "verdict": ["real"]}))
    assert d["v"]["added"] == {} and d["v"]["dropped"] == {"b": False} and d["v"]["missed_real"] == ["b"]


def test_spec_requires_plain_baseline_first(tmp_path):
    p = tmp_path / "s.yaml"
    p.write_text("id: x\nhypothesis: h\nvariants:\n  - name: v\n    detection: {top_k: 5}\n")
    with pytest.raises(ValueError, match="baseline"):
        experiment.load_spec(p)
    p.write_text("id: x\nhypothesis: h\nvariants:\n  - name: baseline\n  - name: v\n    detection: {top_k: 5}\n")
    assert experiment.load_spec(p)["variants"][1]["detection"] == {"top_k": 5}


def test_deep_merge_keeps_unrelated_keys():
    base = {"leaderboard": {"min_g2": 10.83, "min_score": 10}, "top_k": 50}
    out = experiment.deep_merge(base, {"leaderboard": {"min_g2": 6.63}})
    assert out == {"leaderboard": {"min_g2": 6.63, "min_score": 10}, "top_k": 50}
    assert base["leaderboard"]["min_g2"] == 10.83
