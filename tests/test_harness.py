"""The task CLI and hooks: contract -> state -> verification gate -> receipt."""
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def task(tmp_path, monkeypatch):
    t = _load("harness_task", REPO / "scripts" / "harness" / "task.py")
    shutil.copytree(REPO / ".claude" / "templates", tmp_path / ".claude" / "templates")
    (tmp_path / ".gitignore").write_text(".cache/\n")
    subprocess.run("git init -q && git add -A && git -c user.email=t@t -c user.name=t commit -q -m init",
                   shell=True, cwd=tmp_path, check=True)
    monkeypatch.setattr(t, "ROOT", tmp_path)
    monkeypatch.setattr(t, "TASKS", tmp_path / ".claude" / "tasks")
    monkeypatch.setattr(t, "TEMPLATES", tmp_path / ".claude" / "templates")
    monkeypatch.setattr(t, "STAMP", tmp_path / ".cache" / "last_verify.json")
    return t, tmp_path


def _fill_report(d):
    notes = d / "notes.md"
    text = notes.read_text().split("## Completion report")[0] + (
        "## Completion report\n- Changed: x.py\n- Tested (command -> result): pytest -> 3 passed\n- Failed: none\n"
        "- Not tested (and why): dbt, no change\n- Risks: none\n- Human approval needed: no\n")
    notes.write_text(text)


def test_task_lifecycle_and_close_gate(task, capsys):
    t, root = task
    t.main(["new", "exp-001", "--kind", "experiment", "--goal", "test the gate"])
    d = root / ".claude" / "tasks" / "active" / "exp-001"
    assert {p.name for p in d.iterdir()} == {"task.yaml", "state.json", "notes.md"}
    assert "exp-001" in (d / "task.yaml").read_text()
    t.main(["log", "exp-001", "--phase", "run", "--decision", "use 14 days", "--failure", "oom", "--failure", "oom"])
    assert "STOP" in capsys.readouterr().out  # the same failure twice -> escalate
    (root / "x.py").write_text("x = 1\n")
    with pytest.raises(SystemExit, match="verification"):  # nothing verified yet
        t.main(["close", "exp-001"])
    state = json.loads((d / "state.json").read_text())
    state["verification"].append({"result": "pass", "tests_passed": 3, "tests_failed": 0, "tiers": ["quick"]})
    (d / "state.json").write_text(json.dumps(state))
    t.STAMP.parent.mkdir(parents=True)
    t.STAMP.write_text(json.dumps({"finished_at_epoch": 1e12}))
    with pytest.raises(SystemExit, match="Completion report"):  # report still empty
        t.main(["close", "exp-001"])
    _fill_report(d)
    t.main(["close", "exp-001"])
    receipt = json.loads((root / ".claude" / "tasks" / "completed" / "exp-001" / "receipt.json").read_text())
    assert receipt["files_changed"] == ["x.py"] and receipt["retries"] == 2 and receipt["tests_passed"] == 3
    assert receipt["decisions"] == ["use 14 days"] and receipt["human_approval_required"] is False


def test_receipt_flags_protected_files(task):
    t, root = task
    t.main(["new", "feat-1", "--goal", "g"])
    (root / "config").mkdir()
    (root / "config" / "sources.yaml").write_text("detection: {}\n")
    _fill_report(root / ".claude" / "tasks" / "active" / "feat-1")
    t.main(["close", "feat-1", "--unverified", "no environment"])
    receipt = json.loads((root / ".claude" / "tasks" / "completed" / "feat-1" / "receipt.json").read_text())
    assert receipt["human_approval_required"] is True and receipt["unverified_reason"] == "no environment"


def test_stop_hook_blocks_once_when_code_is_unverified(tmp_path):
    hook = REPO / ".claude" / "hooks" / "verify_gate.py"
    subprocess.run("git init -q", shell=True, cwd=tmp_path, check=True)
    (tmp_path / "a.py").write_text("x = 1\n")
    env = {"CLAUDE_PROJECT_DIR": str(tmp_path), "PATH": "/usr/bin:/bin"}

    def run(payload):
        return subprocess.run([sys.executable, str(hook)], input=json.dumps(payload), capture_output=True,
                              text=True, env=env).stdout

    assert json.loads(run({}))["decision"] == "block"
    assert run({"stop_hook_active": True}) == ""  # never loops
    (tmp_path / ".cache" / "harness").mkdir(parents=True)
    (tmp_path / ".cache" / "harness" / "last_verify.json").write_text(json.dumps({"finished_at_epoch": 1e12}))
    assert run({}) == ""  # verified after the change
