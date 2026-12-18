#!/usr/bin/env python3
"""PostToolUse(Edit|Write|MultiEdit): ruff the edited Python file and feed errors back right away.

Exit 2 shows stderr to Claude (the edit already happened; this asks for a fix). Silent when ruff is
missing or the file isn't Python, so it never blocks work on other files."""
import json
import shutil
import subprocess
import sys

try:
    data = json.load(sys.stdin)
except ValueError:
    sys.exit(0)
path = (data.get("tool_input") or {}).get("file_path", "")
ruff = shutil.which("ruff")
if not path.endswith(".py") or not ruff:
    sys.exit(0)
r = subprocess.run([ruff, "check", "--quiet", path], capture_output=True, text=True)
if r.returncode:
    print(f"ruff found problems in {path} (fix them, or `ruff check --fix {path}`):\n{r.stdout[-2000:]}",
          file=sys.stderr)
    sys.exit(2)
