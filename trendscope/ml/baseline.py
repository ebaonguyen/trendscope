"""Frozen evaluation baselines: one daily run's inputs and outputs, kept unchanged, so scoring changes can be
compared against the same day forever, whatever later collections append to data/raw.

A baseline directory (experiments/baselines/<run date>/) holds:

    inputs/signals.parquet     fct_term_signals as the run could see it (Google Trends: the fetch known that day),
                               from `as_of - INPUT_DAYS` to as_of
    inputs/wiki_top.parquet    fct_wiki_top_daily up to as_of (top-1000 breakouts)
    inputs/posts.parquet       Hacker News posts of the last week (generic-word check)
    original/*.parquet         the marts the run itself wrote, copied from its git commit
    manifest.json              as_of, source commit, sha256 of every file above

`evaluate` re-scores the frozen inputs with a detection config (default: production now) and compares with the
original marts: board size, brand-new, rejected generic terms, confirmations, score and Wikipedia distributions,
and which terms entered or left the board. `verify` checks no frozen file changed.

    python -m trendscope.ml.baseline                       # compare production now vs the Dec 20 run
    python -m trendscope.ml.baseline --out report.md
    python -m trendscope.ml.baseline --freeze --as-of 2026-12-19 --ref <commit> --name 2026-12-20   # new baseline

Freezing refuses to overwrite an existing baseline. See docs/evaluation-guide.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path

import pandas as pd

from ..config import REPO_DIR, detection
from . import backtest, score, scoring

BASELINES_DIR = REPO_DIR / "experiments" / "baselines"
DEFAULT = "2026-12-20"
INPUT_DAYS = 45  # 28 baseline + 7 (Google Trends' window) + slack; scoring never looks further back
ORIGINAL_MARTS = ("leaderboard", "trend_scores", "wiki_breakouts", "source_status")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze(as_of: date, ref: str, name: str, root: Path = BASELINES_DIR) -> Path:
    """Snapshot the inputs a run scoring `as_of` saw (from the current warehouse) and the marts commit `ref` wrote."""
    out = root / name
    ref = subprocess.run(["git", "rev-parse", ref], cwd=REPO_DIR, capture_output=True, text=True,
                         check=True).stdout.strip()
    if out.exists():
        raise FileExistsError(f"{out} exists; baselines are never overwritten")
    sig = backtest._known_on(score.load_signals(), as_of, backtest.gtrends_fetches())
    sig = sig[sig["date"] >= as_of - timedelta(days=INPUT_DAYS)]
    top = score._read("select signal_date as date, source, category, term, value from fct_wiki_top_daily "
                      "where signal_date <= ?", [as_of])
    posts = score.load_posts(as_of - timedelta(days=7))
    posts = posts[(posts["source"] == "hackernews") & (posts["date"] <= as_of)]
    (out / "inputs").mkdir(parents=True)
    (out / "original").mkdir()
    sort = ["date", "source", "category", "term"]
    sig.sort_values(sort).to_parquet(out / "inputs" / "signals.parquet", index=False)
    top.assign(date=pd.to_datetime(top["date"]).dt.date).sort_values(sort).to_parquet(
        out / "inputs" / "wiki_top.parquet", index=False)
    posts.sort_values("id").to_parquet(out / "inputs" / "posts.parquet", index=False)
    for mart in ORIGINAL_MARTS:
        blob = subprocess.run(["git", "show", f"{ref}:data/marts/{mart}.parquet"], cwd=REPO_DIR,
                              capture_output=True, check=True).stdout
        pd.read_parquet(BytesIO(blob))  # must parse
        (out / "original" / f"{mart}.parquet").write_bytes(blob)
    files = sorted(str(p.relative_to(out)) for p in out.rglob("*.parquet"))
    manifest = {"name": name, "as_of": str(as_of), "source_commit": ref, "input_days": INPUT_DAYS,
                "files": {f: _sha(out / f) for f in files}}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return out


def load_manifest(name: str = DEFAULT, root: Path = BASELINES_DIR) -> dict:
    return json.loads((root / name / "manifest.json").read_text())


def verify(name: str = DEFAULT, root: Path = BASELINES_DIR) -> list[str]:
    """Frozen files that are missing or changed since freezing (empty = intact)."""
    m = load_manifest(name, root)
    bad = []
    for f, sha in m["files"].items():
        p = root / name / f
        if not p.exists() or _sha(p) != sha:
            bad.append(f)
    return bad


def replay(name: str = DEFAULT, cfg: dict | None = None, root: Path = BASELINES_DIR) -> dict[str, pd.DataFrame]:
    """Score the frozen inputs with `cfg` (default production now): scores, board, wiki breakouts (all rows)."""
    cfg = cfg or detection()
    d, as_of = root / name, date.fromisoformat(load_manifest(name, root)["as_of"])
    sig = pd.read_parquet(d / "inputs" / "signals.parquet")
    sig["date"] = pd.to_datetime(sig["date"]).dt.date
    posts = pd.read_parquet(d / "inputs" / "posts.parquet")
    posts["date"] = pd.to_datetime(posts["date"]).dt.date
    scores, _ = score.compute_scores(sig, as_of, cfg, posts)
    board = scoring.leaderboard(scores, top_k=cfg["top_k"], **cfg.get("leaderboard", {})) \
        if not scores.empty else pd.DataFrame()
    wiki = score.score_wiki_top(pd.read_parquet(d / "inputs" / "wiki_top.parquet"), as_of, cfg, top_k=None)
    return {"scores": scores, "board": board, "wiki": wiki}


def original(name: str = DEFAULT, root: Path = BASELINES_DIR) -> dict[str, pd.DataFrame]:
    return {m: pd.read_parquet(root / name / "original" / f"{m}.parquet") for m in ORIGINAL_MARTS}


def _dist(x) -> dict:
    x = pd.to_numeric(pd.Series(x), errors="coerce").dropna()
    if x.empty:
        return {}
    return {"n": int(len(x)), "min": round(float(x.min()), 2), "median": round(float(x.median()), 2),
            "p90": round(float(x.quantile(0.9)), 2), "max": round(float(x.max()), 2)}


def summarize(board: pd.DataFrame, scores: pd.DataFrame, wiki: pd.DataFrame) -> dict:
    rejected = scores[scores["rejected_reason"].notna()] if "rejected_reason" in scores else scores.iloc[:0]
    kept = scores.drop(rejected.index)
    wl = kept[kept["source"] == "wikipedia"] if not kept.empty else kept
    agree = board["n_sources_agree"] if "n_sources_agree" in board else pd.Series(dtype=int)
    return {"rising": len(board), "brand_new": int(board["is_new"].sum()) if len(board) else 0,
            "generic_rejected": len(rejected), "confirmed_2plus": int((agree >= 2).sum()),
            "board_terms": list(board["term"]) if len(board) else [],
            "trend_score": _dist(board.get("trend_score")), "emergence_score": _dist(kept.get("emergence_score")),
            "wiki_watchlist_z": _dist(wl.get("zscore")),
            "wiki_breakouts_z": _dist(wiki.get("zscore")),
            "wiki_breakouts_z_over_1000": int((wiki["zscore"] > 1000).sum()) if len(wiki) else 0}


def evaluate(name: str = DEFAULT, cfg: dict | None = None, root: Path = BASELINES_DIR) -> dict:
    """Original run vs `cfg` on the frozen inputs. Breakout z counts use the original mart's top 30 and the
    replay's top 30 (what the dashboard shows) plus all scored breakouts of the replay."""
    orig, new = original(name, root), replay(name, cfg, root)
    before = summarize(orig["leaderboard"], orig["trend_scores"], orig["wiki_breakouts"])
    after = summarize(new["board"], new["scores"], new["wiki"].head(len(orig["wiki_breakouts"])))
    after["wiki_breakouts_all_z"] = _dist(new["wiki"]["zscore"])
    b, a = set(before["board_terms"]), set(after["board_terms"])
    rej = new["scores"]
    rej = rej[rej["rejected_reason"].notna()] if "rejected_reason" in rej else rej.iloc[:0]
    return {"baseline": name, "as_of": load_manifest(name, root)["as_of"], "original": before, "current": after,
            "entered": sorted(a - b), "left": sorted(b - a),
            "rejected": rej[["term", "source", "rejected_reason"]].to_dict("records"),
            "tampered": verify(name, root)}


def report(ev: dict) -> str:
    o, c = ev["original"], ev["current"]
    lines = [f"# Baseline {ev['baseline']} (scores as of {ev['as_of']})", ""]
    if ev["tampered"]:
        lines += [f"**WARNING: frozen files changed: {', '.join(ev['tampered'])}. Results are not comparable.**", ""]
    lines += ["| metric | original run | current scoring |", "|---|---|---|"]
    for k in ("rising", "brand_new", "generic_rejected", "confirmed_2plus", "wiki_breakouts_z_over_1000"):
        lines.append(f"| {k} | {o[k]} | {c[k]} |")
    for k in ("trend_score", "emergence_score", "wiki_watchlist_z", "wiki_breakouts_z"):
        lines.append(f"| {k} | {o[k]} | {c[k]} |")
    lines += ["", f"- Board, original: {', '.join(o['board_terms']) or '-'}",
              f"- Board, current: {', '.join(c['board_terms']) or '-'}",
              f"- Entered: {', '.join(ev['entered']) or 'none'}; left: {', '.join(ev['left']) or 'none'}",
              f"- Rejected as generic: {', '.join(r['term'] for r in ev['rejected']) or 'none'}"]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--name", default=DEFAULT)
    p.add_argument("--freeze", action="store_true", help="create a new baseline (never overwrites)")
    p.add_argument("--as-of", type=date.fromisoformat, help="with --freeze: the run's scoring day")
    p.add_argument("--ref", help="with --freeze: the commit whose marts are the original run")
    p.add_argument("--out", help="also write the report here")
    a = p.parse_args(argv)
    if a.freeze:
        if not (a.as_of and a.ref):
            p.error("--freeze needs --as-of and --ref")
        print(f"froze {freeze(a.as_of, a.ref, a.name)}")
        return
    text = report(evaluate(a.name))
    print(text)
    if a.out:
        Path(a.out).write_text(text)


if __name__ == "__main__":
    main()
