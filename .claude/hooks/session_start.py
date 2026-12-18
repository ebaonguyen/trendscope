#!/usr/bin/env python3
"""SessionStart: show active harness tasks (id, phase, next action) so a new session resumes from state,
not from memory. Prints nothing when there are none. Stdout becomes session context."""
import json
import os
from pathlib import Path

root = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path(__file__).resolve().parents[2]))
lines = []
for state in sorted((root / ".claude" / "tasks" / "active").glob("*/state.json")):
    try:
        s = json.loads(state.read_text())
    except (OSError, ValueError):
        lines.append(f"- {state.parent.name}: state.json unreadable")
        continue
    v = (s.get("verification") or [{}])[-1]
    lines.append(f"- {s.get('task_id', state.parent.name)} [{s.get('phase', '?')}/{s.get('status', '?')}] "
                 f"next: {s.get('next_action') or 'not set'}; last verify: {v.get('result', 'never')}")
if lines:
    print("Active Trendscope tasks (.claude/tasks/active/<id>/: task.yaml contract, state.json, notes.md handoff):")
    print("\n".join(lines))
