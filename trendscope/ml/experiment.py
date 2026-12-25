"""Scoring experiments: replay production and one or more variants over the same history, side by side.

A spec (YAML) names the hypothesis, the date range and the variants. Each variant is the production
`detection` config with an overlay, plus optionally a `scores_transform` ("module:function") that
rewrites the per-day scores before the leaderboard is built. Research code lives in experiments/,
never in trendscope/ml/scoring.py, so production stays the comparison baseline.

    python -m trendscope.ml.experiment experiments/specs/example_g2_gate.yaml
    python -m trendscope.ml.experiment SPEC --no-cache --mlflow

Writes experiments/runs/<spec id>/: metrics.json, report.md and flags_<variant>.csv.
Per-day scores are cached under .cache/experiments (keyed by data, scoring code and the config keys
that change scores), so variants that only change leaderboard settings re-run in seconds.

Metrics come from trendscope.ml.backtest (same `held` definition), plus stability and per-group views.
See docs/evaluation-guide.md for what each metric means and what it can't tell you.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib
import json
import os
import subprocess
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from .. import review
from ..config import REPO_DIR, ROOT, detection
from . import backtest, quality, score, scoring

RUNS_DIR = REPO_DIR / "experiments" / "runs"
CACHE_DIR = Path(os.environ.get("TRENDSCOPE_CACHE", ROOT / ".cache")) / "experiments"
# Config keys that change the cached scores. Everything else (copied-post check, leaderboard gates, top_k) is
# applied after the cache, so variants of it re-run in seconds.
SCORE_KEYS = ("recent_days", "baseline_days", "min_recent_docs", "source_overrides", "generic_terms", "level_scoring",
              "list_sources")
# Code that decides the scores; a change to any of these invalidates the cache.
SCORE_CODE = ("ml/scoring.py", "ml/score.py", "ml/quality.py", "features.py")
SPIKE_SHARE = 2 / 3  # a flag whose largest recent day carries over this share of the window is a spike


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_spec(path: str | Path) -> dict:
    spec = yaml.safe_load(Path(path).read_text())
    missing = {"id", "hypothesis", "variants"} - set(spec)
    if missing:
        raise ValueError(f"spec is missing {sorted(missing)}")
    names = [v["name"] for v in spec["variants"]]
    if names[0] != "baseline" or spec["variants"][0].get("detection") or spec["variants"][0].get("scores_transform"):
        raise ValueError("the first variant must be `baseline` with no overrides (production as it is)")
    if len(set(names)) != len(names):
        raise ValueError("variant names must be unique")
    return spec


def _fingerprint(sig: pd.DataFrame) -> str:
    """Content hash of the signals. Row order and float noise from DuckDB's parallel sums (~1e-12) vary
    between identical dbt builds, so sort and round first, or every rebuild would miss the cache."""
    keys = [c for c in ("date", "source", "category", "term") if c in sig]
    s = sig.sort_values(keys).reset_index(drop=True)
    s = s.assign(**{c: s[c].round(9) for c in s.select_dtypes("float").columns})
    return hashlib.sha256(pd.util.hash_pandas_object(s, index=False).values.tobytes()).hexdigest()[:16]


def _code_fingerprint() -> str:
    h = hashlib.sha256()
    for rel in SCORE_CODE:
        h.update((REPO_DIR / "trendscope" / rel).read_bytes())
    for rel in ("blocklist.txt", "phrases.txt", "sources.yaml"):  # quality filters read these (seed terms too)
        p = ROOT / "config" / rel
        h.update(p.read_bytes() if p.exists() else b"")
    return h.hexdigest()[:16]


def _transform(path: str | None):
    if not path:
        return None
    mod, fn = path.split(":")
    return getattr(importlib.import_module(mod), fn)


def _fetches_key(fetches: dict | None) -> str:
    if not fetches:
        return "nogt"
    h = hashlib.sha256()
    for run in sorted(fetches):
        h.update(str(run).encode() + _fingerprint(fetches[run]).encode())
    return h.hexdigest()[:12]


def replay(sig: pd.DataFrame, days: list[date], cfg: dict, horizon: int = 7, transform=None,
           cache: bool = True, data_key: str | None = None, fetches: dict | None = None) -> pd.DataFrame:
    """backtest.replay with a score cache, an optional scores transform and a spike measure per flag.

    fetches: Google Trends fetches by run day (backtest.gtrends_fetches()), so each day sees only the fetch
    that existed then. With no transform it returns the same rows as backtest.replay
    (tests/test_experiment.py checks this).
    """
    sig = sig.assign(date=pd.to_datetime(sig["date"]).dt.date)
    last = sig["date"].max()
    covered = scoring._covered(sig, sorted(sig["date"].unique()))
    series = sig.groupby(["source", "category", "term", "date"])["value"].sum().sort_index()
    overrides = cfg.get("source_overrides", {})
    score_cfg = json.dumps({k: cfg.get(k) for k in SCORE_KEYS}, sort_keys=True, default=str)
    key_base = (f"{data_key or _fingerprint(sig)}-{_fetches_key(fetches)}-{_code_fingerprint()}-"
                f"{hashlib.sha256(score_cfg.encode()).hexdigest()[:12]}")
    row_days = scoring.WATCHLIST_SOURCES | scoring.list_args(cfg).get("observed_only", frozenset())
    rows = []
    posts = None
    for as_of in days:
        path = CACHE_DIR / key_base / f"{as_of}.parquet"
        known = None
        if cache and path.exists():
            scores = pd.read_parquet(path)
        else:
            known = backtest._known_on(sig, as_of, fetches)
            if posts is None and (cfg.get("generic_terms") or {}).get("enabled"):
                posts = score.filter_posts(cfg, min(days) - timedelta(days=cfg["recent_days"]))
            scores, _ = score.compute_scores(known, as_of, {**cfg, "copied_posts": None}, posts)
            if cache and not scores.empty:
                path.parent.mkdir(parents=True, exist_ok=True)
                scores.to_parquet(path, index=False)
        scores = quality.flag_copied_posts(scores, cfg.get("copied_posts"))
        if transform is not None and not scores.empty:
            known = backtest._known_on(sig, as_of, fetches) if known is None else known
            scores = transform(scores, known, as_of, cfg)
        if scores.empty:
            continue
        board = scoring.leaderboard(scores, top_k=cfg["top_k"], **cfg.get("leaderboard", {}))
        if board.empty:
            continue
        top = (scores[scores["term"].isin(board["term"])].sort_values("emergence_score", ascending=False)
               .drop_duplicates("term").set_index("term"))
        complete = as_of + timedelta(days=horizon) <= last
        for b in board.itertuples():
            t = top.loc[b.term]
            recent = overrides.get(t["source"], {}).get("recent_days", cfg["recent_days"])
            try:
                s = series.loc[(t["source"], t["category"], b.term)]
            except KeyError:  # a series only an older Google Trends fetch had
                s = pd.Series(dtype=float)
            window = s[(s.index > as_of - timedelta(days=recent)) & (s.index <= as_of)]
            spike = float(window.max() / window.sum()) if window.sum() > 0 else None
            held = pd.NA
            if complete and len(s):
                cdays = s.index if t["source"] in row_days else covered.index[covered[t["source"]]]
                held = backtest._held(s, cdays, as_of - timedelta(days=recent - 1), as_of, horizon,
                                      cfg["baseline_days"])
            after = s[s.index >= as_of - timedelta(days=cfg["baseline_days"])]
            peak = (after.idxmax() - as_of).days if len(after) else pd.NA
            rows.append({"as_of": as_of, "term": b.term, "category": b.category, "source": t["source"],
                         "trend_score": b.trend_score, "zscore": t["zscore"], "velocity": t["velocity"],
                         "is_new": t["is_new"], "cooling": t["cooling"], "held": held, "days_to_peak": peak,
                         "spike_share": spike})
    return pd.DataFrame(rows, columns=["as_of", "term", "category", "source", "trend_score", "zscore", "velocity",
                                       "is_new", "cooling", "held", "days_to_peak", "spike_share"])


def ranking(flags: pd.DataFrame, labels: pd.DataFrame, reps: int = 2000) -> dict:
    """Are real trends ranked above noise? Labelled terms only.

    rank_auc       chance that a random real term's best score beats a random noise term's (0.5 = coin flip),
                   with a 95% bootstrap interval over terms: a term flagged on ten days is one observation
    top3_precision real / (real + noise) among each day's three highest-ranked flags
    top1_noise     days whose highest-ranked flag is labelled noise
    """
    verdict = labels[labels["verdict"].isin(["real", "noise"])].set_index("term")["verdict"]
    f = flags.assign(verdict=flags["term"].map(verdict)).sort_values("trend_score", ascending=False)
    top3 = f.groupby("as_of").head(3)["verdict"].dropna()
    best = f.dropna(subset=["verdict"]).drop_duplicates("term")
    out = {"rank_auc": None, "rank_auc_low": None, "rank_auc_high": None,
           "top3_precision": round(float((top3 == "real").mean()), 3) if len(top3) else None,
           "top1_noise": int((f.groupby("as_of").head(1)["verdict"] == "noise").sum())}
    real, noise = (best.loc[best["verdict"] == v, "trend_score"].to_numpy() for v in ("real", "noise"))
    if len(real) and len(noise):
        wins = (real[:, None] > noise) + 0.5 * (real[:, None] == noise)
        rng = np.random.default_rng(0)
        boot = [wins[np.ix_(rng.integers(0, len(real), len(real)), rng.integers(0, len(noise), len(noise)))].mean()
                for _ in range(reps)]
        low, high = np.percentile(boot, [2.5, 97.5])
        out.update(rank_auc=round(float(wins.mean()), 3), rank_auc_low=round(float(low), 3),
                   rank_auc_high=round(float(high), 3))
    return out


def _rate(held: pd.Series) -> dict:
    h = held.dropna().astype(bool)
    return {"n": int(len(h)), "hold_rate": round(float(h.mean()), 3) if len(h) else None}


def metrics(flags: pd.DataFrame, labels: pd.DataFrame | None = None) -> dict:
    """backtest.summarize (board, overlap, hold, precision, real found, noise, lead days) plus spikes, labelled
    recall, half-split stability and per-category / per-source hold and label precision."""
    out = backtest.summarize(flags, labels)
    if flags.empty:
        return out
    days_on = flags.groupby("term")["as_of"].nunique()
    out["held_judged"] = int(flags["held"].notna().sum())
    out["one_day_terms"] = round(float((days_on == 1).mean()), 3)
    out["spike_flags"] = round(float((pd.to_numeric(flags["spike_share"], errors="coerce").dropna() > SPIKE_SHARE)
                                     .mean()), 3)
    if labels is not None and not labels.empty:
        real = set(labels.loc[labels["verdict"] == "real", "term"])
        out["labelled_real"] = len(real)
        out["recall_labelled"] = round(len(real & set(flags["term"])) / len(real), 3) if real else None
        out.update(ranking(flags, labels))
    days = sorted(flags["as_of"].unique())
    mid = days[len(days) // 2]
    out["hold_first_half"] = _rate(flags.loc[flags["as_of"] < mid, "held"])["hold_rate"]
    out["hold_second_half"] = _rate(flags.loc[flags["as_of"] >= mid, "held"])["hold_rate"]
    out["by_category"] = {c: _rate(g["held"]) for c, g in flags.groupby("category")}
    out["by_source"] = {s: _rate(g["held"]) for s, g in flags.groupby("source")}
    if labels is not None and not labels.empty:
        for by in ("category", "source"):
            b = backtest.breakdown(flags, labels, by)
            for k, r in b.iterrows():
                out[f"by_{by}"].setdefault(k, {"n": 0, "hold_rate": None})
                out[f"by_{by}"][k].update(labelled=int(r["labelled"]), precision=float(r["precision"]))
    return out


def compare(flags: dict[str, pd.DataFrame], labels: pd.DataFrame | None = None) -> dict:
    """Terms each variant adds or drops vs baseline: whether they held (unique terms) and their hand label.

    `missed_real` = dropped terms labelled real (lost trends); `added_noise` = added terms labelled noise.
    """
    base = flags["baseline"]
    verdict = {} if labels is None or labels.empty else \
        labels[labels["verdict"].isin(review.VERDICTS)].set_index("term")["verdict"].to_dict()
    out = {}
    for name, f in flags.items():
        if name == "baseline":
            continue

        def held_of(df, terms):
            h = df[df["term"].isin(terms)].groupby("term")["held"].apply(lambda x: x.dropna().astype(bool).any()
                                                                         if x.notna().any() else None)
            return {t: (None if pd.isna(v) else bool(v)) for t, v in h.items()}

        added, dropped = set(f["term"]) - set(base["term"]), set(base["term"]) - set(f["term"])
        out[name] = {"added": held_of(f, added), "dropped": held_of(base, dropped),
                     "missed_real": sorted(t for t in dropped if verdict.get(t) == "real"),
                     "added_real": sorted(t for t in added if verdict.get(t) == "real"),
                     "added_noise": sorted(t for t in added if verdict.get(t) == "noise")}
    return out


def _git_rev() -> str:
    try:
        rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_DIR, capture_output=True, text=True)
        dirty = subprocess.run(["git", "status", "--porcelain", "trendscope", "config"], cwd=REPO_DIR,
                               capture_output=True, text=True).stdout.strip()
        return rev.stdout.strip() + ("+dirty" if dirty else "")
    except OSError:
        return "unknown"


METRIC_ROWS = ["flags", "unique_terms", "avg_board", "held_judged", "hold_rate", "hold_first_half",
               "hold_second_half", "board_overlap", "one_day_terms", "spike_flags", "labelled", "precision",
               "real_found", "noise_flagged", "rank_auc", "rank_auc_low",
               "rank_auc_high", "top3_precision", "top1_noise", "labelled_real", "recall_labelled", "lead_days_real"]


def report(spec: dict, results: dict, diffs: dict, meta: dict) -> str:
    names = list(results)
    lines = [f"# Experiment {spec['id']}", "", f"**Hypothesis:** {spec['hypothesis'].strip()}", "",
             f"Range {meta['start']} to {meta['end']}, horizon {meta['horizon']} days, code {meta['git']}, "
             f"data {meta['data_key']}.", "", "| metric | " + " | ".join(names) + " |",
             "|---|" + "---:|" * len(names)]
    for m in METRIC_ROWS:
        lines.append(f"| {m} | " + " | ".join(str(results[n].get(m)) for n in names) + " |")
    lines += ["", "## By category: hold rate (judged flags), label precision (labelled terms)", "", "| category | " + " | ".join(names) + " |",
              "|---|" + "---:|" * len(names)]
    cats = sorted({c for n in names for c in results[n].get("by_category", {})})
    for c in cats:
        cells = []
        for n in names:
            r = results[n].get("by_category", {}).get(c)
            cells.append((f"{r['hold_rate']} (n={r['n']})" + (f", prec {r['precision']} (n={r['labelled']})"
                                                               if "precision" in r else "")) if r else "-")
        lines.append(f"| {c} | " + " | ".join(cells) + " |")
    for name, d in diffs.items():
        lines += ["", f"## {name} vs baseline", ""]
        for kind in ("added", "dropped"):
            terms = d[kind]
            held = sum(v is True for v in terms.values())
            judged = sum(v is not None for v in terms.values())
            lines.append(f"- **{kind}** {len(terms)} terms ({held} of {judged} judged held): "
                         + ", ".join(sorted(terms)[:25]) + (" ..." if len(terms) > 25 else ""))
        lines.append(f"- labelled real but dropped (missed): {', '.join(d['missed_real']) or 'none'}")
        lines.append(f"- added and labelled real: {', '.join(d['added_real']) or 'none'}; "
                     f"labelled noise: {', '.join(d['added_noise']) or 'none'}")
    lines += ["", "Small samples: treat differences under ~5 points of hold rate on n < 100 as noise, and a change "
              "whose sign differs between the first and second half as unproven. "
              "`held` is a persistence proxy, not ground truth (docs/evaluation-guide.md)."]
    return "\n".join(lines) + "\n"


def run(spec: dict, sig: pd.DataFrame | None = None, cache: bool = True, mlflow: bool = False,
        out_dir: Path | None = None, fetches: dict | None = None) -> dict:
    """Signals default to the warehouse, with Google Trends replayed from the fetch known each day."""
    if sig is None:
        sig, fetches = score.load_signals(), backtest.gtrends_fetches()
    end = date.fromisoformat(str(spec["end"])) if spec.get("end") else score.default_as_of()
    start = date.fromisoformat(str(spec["start"])) if spec.get("start") else end - timedelta(days=spec.get("days", 14) - 1)
    horizon = spec.get("horizon", 7)
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    data_key = _fingerprint(sig)
    labels = review.load()
    base_cfg = detection()
    flags, results = {}, {}
    for v in spec["variants"]:
        cfg = deep_merge(base_cfg, v.get("detection", {}))
        flags[v["name"]] = replay(sig, days, cfg, horizon, _transform(v.get("scores_transform")), cache, data_key,
                                  fetches)
        results[v["name"]] = metrics(flags[v["name"]], labels)
    diffs = compare(flags, labels)
    meta = {"start": str(start), "end": str(end), "horizon": horizon, "git": _git_rev(), "data_key": data_key,
            "labels_marked": int(labels["verdict"].isin(review.VERDICTS).sum()) if not labels.empty else 0}
    out_dir = out_dir or RUNS_DIR / spec["id"]
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, f in flags.items():
        f.to_csv(out_dir / f"flags_{name}.csv", index=False)
    (out_dir / "metrics.json").write_text(json.dumps({"spec": spec, "meta": meta, "results": results,
                                                      "diffs": diffs}, indent=2, default=str))
    (out_dir / "report.md").write_text(report(spec, results, diffs, meta))
    if mlflow:
        _log_mlflow(spec, results, meta)
    return {"results": results, "diffs": diffs, "meta": meta, "out_dir": str(out_dir)}


def _log_mlflow(spec: dict, results: dict, meta: dict) -> None:
    """One MLflow run per variant in the `trendscope-experiments` experiment (separate from daily runs)."""
    import mlflow

    uri = os.environ.get("TRENDSCOPE_EXPERIMENT_MLFLOW", f"sqlite:///{(CACHE_DIR / 'mlflow.db').resolve()}")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment("trendscope-experiments")
    for v in spec["variants"]:
        with mlflow.start_run(run_name=f"{spec['id']}/{v['name']}"):
            mlflow.set_tags({"spec": spec["id"], "variant": v["name"], "git": meta["git"], "data": meta["data_key"]})
            mlflow.log_params({"start": meta["start"], "end": meta["end"], "horizon": meta["horizon"],
                               "overlay": json.dumps(v.get("detection", {}), sort_keys=True)[:500],
                               "transform": v.get("scores_transform", "")})
            mlflow.log_metrics({k: float(x) for k, x in results[v["name"]].items() if isinstance(x, int | float)})


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Replay production and variants side by side.")
    p.add_argument("spec")
    p.add_argument("--no-cache", action="store_true", help="recompute scores even if cached")
    p.add_argument("--mlflow", action="store_true", help="also log each variant to MLflow (.cache/experiments)")
    a = p.parse_args(argv)
    out = run(load_spec(a.spec), cache=not a.no_cache, mlflow=a.mlflow)
    print((Path(out["out_dir"]) / "report.md").read_text())
    print(f"wrote {out['out_dir']}")


if __name__ == "__main__":
    main()
