#!/usr/bin/env python3
"""Stop: completion gate. If code, SQL or config changed since the last recorded verification, ask Claude
once to run `python scripts/harness/verify.py` (or say why it can't) before finishing.

Deterministic and cheap: compares mtimes of changed files (git status) with .cache/harness/last_verify.json,
which verify.py writes. Docs-only changes don't trigger it. stop_hook_active prevents a loop: the second
stop always goes through, so Claude can finish after explaining what wasn't verified."""
import json
import os
import subprocess
import sys
from pathlib import Path

data = json.load(sys.stdin) if not sys.stdin.isatty() else {}
if data.get("stop_hook_active"):
    sys.exit(0)
root = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path(__file__).resolve().parents[2]))
try:
    out = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True,
                         timeout=5).stdout
except (OSError, subprocess.SubprocessError):
    sys.exit(0)
CODE = (".py", ".sql", ".yml", ".yaml", ".txt", ".toml")
changed = [root / ln[3:].strip().split(" -> ")[-1] for ln in out.splitlines()]
changed = [p for p in changed if p.suffix in CODE and p.is_file() and ".claude/tasks" not in str(p)
           and "experiments/runs" not in str(p)]
if not changed:
    sys.exit(0)
newest = max(p.stat().st_mtime for p in changed)
stamp = root / ".cache" / "harness" / "last_verify.json"
last = json.loads(stamp.read_text()).get("finished_at_epoch", 0) if stamp.exists() else 0
if newest > last:
    names = ", ".join(sorted(str(p.relative_to(root)) for p in changed)[:8])
    print(json.dumps({"decision": "block", "reason":
        f"Files changed since the last verification ({names}). Run `python scripts/harness/verify.py` "
        "(add --task <id> if a task is active) and report what passed, failed and was not tested. "
        "If verification can't run here, say why instead."}))
