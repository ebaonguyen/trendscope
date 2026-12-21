"""Run the checks a change needs, record what ran, and print a completion-gate summary.

    python scripts/harness/verify.py                       # auto: pick tiers from the files you changed
    python scripts/harness/verify.py --tier quick          # lint + unit tests (~10 s)
    python scripts/harness/verify.py --tier all --task ID  # everything, recorded in the task's state.json
    python scripts/harness/verify.py --tier regress        # scoring vs origin/main on the same history (~6 min)

Tiers (each reuses the project's own commands):
  quick     ruff check . ; pytest -q
  data      python -m trendscope.datacheck            (raw schemas, nulls, duplicates, timestamps, gaps, marts)
  pipeline  dbt build on the real warehouse ; Dagster definitions load
  e2e       the CI end-to-end run on synthetic data in /tmp (seed_demo -> dbt -> transform_and_score)
  regress   production backtest at --ref vs the working tree, same days and warehouse; reports metric deltas;
            then the frozen Dec 20 baseline (experiments/baselines/): intact, reproducible, compared

Auto picks: any .py -> quick; ingest/storage/dbt -> data + pipeline; scoring code or config/ -> regress.
Docs-only changes need nothing. Writes .cache/harness/last_verify.json (read by the Stop hook).
Exit code 1 if any step failed. "changed" (regress) is not a failure: it's evidence for a human to judge.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STAMP = ROOT / ".cache" / "harness" / "last_verify.json"
SCORING = ("trendscope/ml/scoring.py", "trendscope/ml/score.py", "trendscope/ml/quality.py",
           "trendscope/features.py", "config/sources.yaml", "config/blocklist.txt", "config/phrases.txt")
PIPELINE = ("trendscope/ingest/", "trendscope/storage.py", "trendscope/definitions.py", "dbt/")
REGRESS_DAYS = 14


def sh(cmd: str, cwd: Path = ROOT, env: dict | None = None, timeout: int = 1800) -> tuple[int, str, float]:
    t = time.time()
    try:
        r = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           env={**os.environ, "DO_NOT_TRACK": "1", "MLFLOW_DISABLE_TELEMETRY": "true", **(env or {})})
        return r.returncode, (r.stdout + r.stderr), round(time.time() - t, 1)
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s", round(time.time() - t, 1)


def changed_files(base: str) -> list[str]:
    out = set()
    for cmd in (f"git diff --name-only {base}...HEAD", "git diff --name-only HEAD", "git ls-files --others --exclude-standard"):
        code, text, _ = sh(cmd)
        if code == 0:
            out |= {ln.strip() for ln in text.splitlines() if ln.strip()}
    return sorted(out)


def pick_tiers(files: list[str]) -> list[str]:
    tiers = []
    if any(f.endswith(".py") for f in files):
        tiers.append("quick")
    if any(f.startswith(PIPELINE) for f in files):
        tiers += ["data", "pipeline"]
    if any(f in SCORING for f in files):
        tiers.append("regress")
    return tiers


def _tail(text: str, n: int = 12) -> str:
    return "\n".join(text.strip().splitlines()[-n:])


def step(name: str, cmd: str, **kw) -> dict:
    code, out, secs = sh(cmd, **kw)
    r = {"step": name, "cmd": cmd, "result": "pass" if code == 0 else "fail", "seconds": secs, "tail": _tail(out)}
    if m := re.search(r"(\d+) passed", out):
        r["tests_passed"] = int(m.group(1))
    if m := re.search(r"(\d+) failed", out):
        r["tests_failed"] = int(m.group(1))
    return r


def tier_quick() -> list[dict]:
    return [step("lint", "ruff check ."), step("tests", "pytest -q -p no:cacheprovider")]


def tier_data() -> list[dict]:
    return [step("datacheck", "python -m trendscope.datacheck --no-freshness")]


def tier_pipeline() -> list[dict]:
    return [step("dbt build", "dbt build --quiet", cwd=ROOT / "dbt"),
            step("dagster defs load", "python -c \"from trendscope.definitions import defs; "
                 "print(len(list(defs.resolve_all_asset_specs())), 'assets')\"")]


def tier_e2e() -> list[dict]:
    env = {"TRENDSCOPE_ROOT": "/tmp/ts-verify-e2e", "TRENDSCOPE_DATA": "/tmp/ts-verify-e2e/data"}
    steps = [step("e2e seed", "python scripts/seed_demo.py", env=env),
             step("e2e dbt parse", "dbt parse --quiet", cwd=ROOT / "dbt", env=env)]
    if steps[-1]["result"] == "pass":
        steps.append(step("e2e transform_and_score", "dagster job execute -m trendscope.definitions -j transform_and_score",
                          env=env))
    # dbt bakes TRENDSCOPE_DATA into its manifest: always re-parse against the real data afterwards.
    steps.append(step("dbt re-parse (real data)", "dbt parse --quiet", cwd=ROOT / "dbt"))
    return steps


def tier_regress(ref: str) -> list[dict]:
    """Same days, same warehouse: flags from `ref`'s production code vs the working tree's."""
    sys.path.insert(0, str(ROOT))
    import pandas as pd

    from trendscope.ml import experiment, score

    if not (ROOT / "data" / "warehouse.duckdb").exists():
        return [{"step": "regress", "result": "not run", "tail": "no warehouse: run `cd dbt && dbt build` first"}]
    end = score.default_as_of() - timedelta(days=7)  # leave a week of future so `held` can be judged
    start = end - timedelta(days=REGRESS_DAYS - 1)
    code, rev, _ = sh(f"git rev-parse --short {ref}")
    if code:
        return [{"step": "regress", "result": "not run", "tail": f"unknown ref {ref}"}]
    rev = rev.strip()
    tree = Path(f"/tmp/ts-ref-{rev}")
    if not tree.exists():
        code, out, _ = sh(f"git worktree add --detach {tree} {rev}")
        if code:
            return [{"step": "regress", "result": "fail", "tail": _tail(out)}]
    ref_csv = ROOT / ".cache" / "harness" / f"ref_{rev}_{start}_{end}.csv"
    t = time.time()
    if not ref_csv.exists():  # ref code + same warehouse never change, so the ref side is cached by name
        ref_csv.parent.mkdir(parents=True, exist_ok=True)
        code, out, _ = sh(f"python -m trendscope.ml.backtest --start {start} --end {end} --out {ref_csv}",
                          cwd=tree, env={"TRENDSCOPE_WAREHOUSE": str(ROOT / "data" / "warehouse.duckdb")})
        if code:
            return [{"step": "regress", "result": "fail", "tail": _tail(out)}]
    spec = {"id": f"regress_vs_{rev}", "hypothesis": f"working tree vs {ref} ({rev})", "start": str(start),
            "end": str(end), "variants": [{"name": "baseline"}]}
    work = experiment.run(spec, out_dir=ROOT / ".cache" / "harness" / "regress")
    ref_flags = pd.read_csv(ref_csv, parse_dates=["as_of"])
    for col in ("spike_share", "days_to_peak"):  # older refs don't write these
        if col not in ref_flags:
            ref_flags[col] = pd.NA
    ref_flags["as_of"] = ref_flags["as_of"].dt.date
    from trendscope import review

    ref_m = experiment.metrics(ref_flags, review.load())
    new_m = work["results"]["baseline"]
    keys = ["flags", "unique_terms", "hold_rate", "board_overlap", "one_day_terms", "precision"]
    rows = [f"{k:>16}: {ref_m.get(k)} -> {new_m.get(k)}" for k in keys]
    new_flags = pd.read_csv(Path(work["out_dir"]) / "flags_baseline.csv")
    added, dropped = set(new_flags["term"]) - set(ref_flags["term"]), set(ref_flags["term"]) - set(new_flags["term"])
    rows += [f"           added: {sorted(added)[:15]}", f"         dropped: {sorted(dropped)[:15]}"]
    same = not added and not dropped and len(new_flags) == len(ref_flags)
    return [{"step": f"regress vs {ref}", "result": "pass" if same else "changed", "seconds": round(time.time() - t, 1),
             "tail": f"{start}..{end}\n" + "\n".join(rows), "ref_metrics": ref_m, "new_metrics": new_m},
            # The frozen Dec 20 run: intact, reproducible with the old settings, and today's scoring against it.
            step("frozen baseline tests", "pytest -q -p no:cacheprovider tests/test_baseline.py",
                 env={"TRENDSCOPE_SLOW_TESTS": "1"}),
            step("frozen baseline report", "python -m trendscope.ml.baseline")]


def record(results: list[dict], files: list[str], tiers: list[str], task: str | None) -> dict:
    summary = {
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "finished_at_epoch": time.time(),
        "tiers": tiers,
        "result": "fail" if any(r["result"] == "fail" for r in results) else
                  ("changed" if any(r["result"] == "changed" for r in results) else "pass"),
        "tests_passed": sum(r.get("tests_passed", 0) for r in results),
        "tests_failed": sum(r.get("tests_failed", 0) for r in results),
        "steps": [{k: v for k, v in r.items() if k not in ("ref_metrics", "new_metrics")} for r in results],
        "files_checked": files,
    }
    STAMP.parent.mkdir(parents=True, exist_ok=True)
    STAMP.write_text(json.dumps(summary, indent=1))
    if task:
        state_path = ROOT / ".claude" / "tasks" / "active" / task / "state.json"
        if state_path.exists():
            state = json.loads(state_path.read_text())
            state.setdefault("verification", []).append({k: summary[k] for k in
                                                         ("finished_at", "tiers", "result", "tests_passed", "tests_failed")}
                                                        | {"steps": [(s["step"], s["result"]) for s in results]})
            state["files_modified"] = sorted(set(state.get("files_modified", [])) | set(files))
            state_path.write_text(json.dumps(state, indent=1) + "\n")
        else:
            print(f"warning: no active task {task}; not recorded in a task", file=sys.stderr)
    return summary


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--tier", action="append", choices=["auto", "quick", "data", "pipeline", "e2e", "regress", "all"])
    p.add_argument("--task", help="active task id to record the result in")
    p.add_argument("--base", default="origin/main", help="what 'changed' is measured against (default origin/main)")
    p.add_argument("--ref", help="regress: production code to compare against (default: merge-base with --base)")
    a = p.parse_args(argv)
    files = changed_files(a.base)
    if not a.ref:  # compare against what this branch started from, not commits merged since
        code, out, _ = sh(f"git merge-base HEAD {a.base}")
        a.ref = out.strip() if code == 0 else a.base
    tiers = a.tier or ["auto"]
    if "all" in tiers:
        tiers = ["quick", "data", "pipeline", "e2e", "regress"]
    elif "auto" in tiers:
        tiers = pick_tiers(files)
    runners = {"quick": tier_quick, "data": tier_data, "pipeline": tier_pipeline, "e2e": tier_e2e,
               "regress": lambda: tier_regress(a.ref)}
    results = [r for t in tiers for r in runners[t]()]
    s = record(results, files, tiers, a.task)
    print(f"verify {s['result'].upper()}  tiers={tiers or 'none (no code changes)'}  "
          f"tests {s['tests_passed']} passed / {s['tests_failed']} failed")
    for r in results:
        print(f"  [{r['result']:>7}] {r['step']} ({r.get('seconds', 0)}s)")
        if r["result"] != "pass" or r["step"].startswith("regress"):
            print("    " + r["tail"].replace("\n", "\n    "))
    not_run = [t for t in ("quick", "data", "pipeline", "e2e", "regress") if t not in tiers]
    print(f"  not run: {', '.join(not_run) or 'nothing'}  (say so in the completion report if they matter)")
    return 1 if s["result"] == "fail" else 0


if __name__ == "__main__":
    sys.exit(main())
