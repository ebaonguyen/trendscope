"""Persistent task state: contract, state, notes and a change receipt per substantial task.

    python scripts/harness/task.py new ID --kind experiment --goal "Does a 2-of-3-days gate cut spikes?"
    python scripts/harness/task.py log ID --phase implement --next "run spec X" --decision "..." --failure "..."
    python scripts/harness/task.py status [ID]
    python scripts/harness/task.py close ID [--unverified "why verification could not run"]

Lives in .claude/tasks/active/<ID>/ (task.yaml, state.json, notes.md); close writes receipt.json and moves
the folder to .claude/tasks/completed/. Close refuses when the last verification failed or is older than
the newest changed file, unless --unverified explains why, and when notes.md has no completion report.
Small tasks don't need any of this: the contract is the user's request and the receipt is the final reply.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TASKS = ROOT / ".claude" / "tasks"
TEMPLATES = ROOT / ".claude" / "templates"
STAMP = ROOT / ".cache" / "harness" / "last_verify.json"
PROTECTED = ("trendscope/ml/scoring.py", "trendscope/ml/score.py", "trendscope/ml/quality.py", "config/sources.yaml",
             "config/blocklist.txt", "requirements.txt", "app/requirements.txt", ".github/workflows/")
LIST_FIELDS = {"decision": "decisions", "failure": "failures", "issue": "outstanding_issues",
               "experiment": "experiments", "agent": "agents_used", "artifact": "artifacts"}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _dir(task_id: str) -> Path:
    return TASKS / "active" / task_id


def _load(task_id: str) -> dict:
    p = _dir(task_id) / "state.json"
    if not p.exists():
        sys.exit(f"no active task {task_id} (see .claude/tasks/active/)")
    return json.loads(p.read_text())


def _save(task_id: str, state: dict) -> None:
    state["updated"] = _now()
    (_dir(task_id) / "state.json").write_text(json.dumps(state, indent=1) + "\n")


def new(a) -> None:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_\-]{2,60}", a.id):
        sys.exit("task id: 3-60 chars, lowercase letters, digits, - or _")
    d = _dir(a.id)
    if d.exists() or (TASKS / "completed" / a.id).exists():
        sys.exit(f"task {a.id} already exists")
    d.mkdir(parents=True)
    fill = {"TASK_ID": a.id, "KIND": a.kind, "DATE": str(date.today()), "GOAL": a.goal}
    for name in ("task.yaml", "notes.md"):
        text = (TEMPLATES / name).read_text()
        for k, v in fill.items():
            text = text.replace(k, v)
        (d / name).write_text(text)
    base = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    _save(a.id, {"task_id": a.id, "kind": a.kind, "goal": a.goal, "created": _now(), "base_commit": base,
                 "phase": "contract", "status": "active", "assigned_agent": "primary", "retries": 0,
                 "next_action": "fill in task.yaml (inputs, allowed changes, completion criteria)",
                 **{f: [] for f in LIST_FIELDS.values()}, "files_modified": [], "verification": []})
    print(f"created {d.relative_to(ROOT)}/ (task.yaml, state.json, notes.md)")


def log(a) -> None:
    s = _load(a.id)
    for flag, field in LIST_FIELDS.items():
        for v in getattr(a, flag) or []:
            s[field].append({"at": _now(), "text": v} if field != "agents_used" else v)
    if a.failure:
        s["retries"] += len(a.failure)
    for field in ("phase", "status", "next", "assign"):
        if (v := getattr(a, field)) is not None:
            s[{"next": "next_action", "assign": "assigned_agent"}.get(field, field)] = v
    _save(a.id, s)
    same = [f["text"] for f in s["failures"]]
    if a.failure and same.count(a.failure[-1]) >= 2:
        print("STOP: this failure was already recorded. Budget says escalate to a human, not retry.")
    print(f"{a.id}: phase={s['phase']} status={s['status']} next={s['next_action']}")


def status(a) -> None:
    ids = [a.id] if a.id else sorted(p.name for p in (TASKS / "active").glob("*") if p.is_dir())
    if not ids:
        print("no active tasks")
    for i in ids:
        s = _load(i)
        v = (s["verification"] or [{}])[-1]
        print(f"{i} [{s['phase']}/{s['status']}] next: {s['next_action']} | last verify: {v.get('result', 'never')} "
              f"| decisions {len(s['decisions'])}, failures {len(s['failures'])}, issues {len(s['outstanding_issues'])}")


def _changed_since(base: str) -> list[str]:
    out = set()
    for cmd in (["git", "diff", "--name-only", base], ["git", "ls-files", "--others", "--exclude-standard"]):
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        out |= {ln for ln in r.stdout.splitlines() if ln and not ln.startswith(".claude/tasks/")}
    return sorted(out)


def close(a) -> None:
    s, d = _load(a.id), _dir(a.id)
    files = _changed_since(s["base_commit"])
    last = s["verification"][-1] if s["verification"] else None
    stamp = json.loads(STAMP.read_text()) if STAMP.exists() else {}
    newest = max(((ROOT / f).stat().st_mtime for f in files if (ROOT / f).is_file()), default=0)
    stale = not last or last["result"] == "fail" or newest > stamp.get("finished_at_epoch", 0)
    if stale and not a.unverified:
        sys.exit("refusing to close: last verification failed, is missing, or is older than the latest change. "
                 f"Run `python scripts/harness/verify.py --task {a.id}`, or pass --unverified 'why'.")
    report = (d / "notes.md").read_text().split("## Completion report", 1)[-1]
    fields = dict(re.findall(r"^- ([^:(]+)[^:]*:[ \t]*(.*)$", report, re.M))
    if not fields.get("Tested ", "").strip() or not fields.get("Not tested ", "").strip() \
            or sum(not v.strip() for v in fields.values()) > 1:
        sys.exit("refusing to close: fill in the Completion report in notes.md (changed, tested, failed, "
                 "not tested, risks, approval)")
    receipt = {
        "task_id": a.id, "kind": s["kind"], "closed": _now(), "base_commit": s["base_commit"],
        "agents_used": sorted(set(s["agents_used"])) or ["primary"],
        "files_changed": files,
        "tests_passed": last["tests_passed"] if last else None, "tests_failed": last["tests_failed"] if last else None,
        "verification": last["result"] if last else "not run", "unverified_reason": a.unverified,
        "backtest_completed": bool(s["experiments"]) or any("regress" in str(v.get("tiers")) for v in s["verification"]),
        "experiments": [e["text"] for e in s["experiments"]],
        "retries": s["retries"], "decisions": [x["text"] for x in s["decisions"]],
        "unresolved_issues": [x["text"] for x in s["outstanding_issues"]],
        "human_approval_required": any(f.startswith(PROTECTED) for f in files) or bool(s["outstanding_issues"]),
        "artifacts": [x["text"] for x in s["artifacts"]] + [f".claude/tasks/completed/{a.id}/notes.md"],
    }
    (d / "receipt.json").write_text(json.dumps(receipt, indent=1) + "\n")
    s.update(status="completed", phase="done", next_action=None)
    _save(a.id, s)
    dest = TASKS / "completed" / a.id
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(d), dest)
    print(json.dumps(receipt, indent=1))


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Persistent task state for Claude Code sessions.")
    sub = p.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new")
    n.add_argument("id")
    n.add_argument("--goal", required=True)
    n.add_argument("--kind", default="feature", choices=["feature", "experiment", "audit", "source", "debug", "small"])
    lg = sub.add_parser("log")
    lg.add_argument("id")
    for flag in LIST_FIELDS:
        lg.add_argument(f"--{flag}", action="append")
    lg.add_argument("--phase")
    lg.add_argument("--status", choices=["active", "blocked", "awaiting_approval"])
    lg.add_argument("--next")
    lg.add_argument("--assign")
    st = sub.add_parser("status")
    st.add_argument("id", nargs="?")
    c = sub.add_parser("close")
    c.add_argument("id")
    c.add_argument("--unverified")
    a = p.parse_args(argv)
    {"new": new, "log": log, "status": status, "close": close}[a.cmd](a)


if __name__ == "__main__":
    main()
