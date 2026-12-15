"""Every name the dashboard imports from the trendscope package must exist."""
import ast
import importlib
import importlib.util
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"
IMPORTS = [
    (node.module, alias.name)
    for f in ("streamlit_app.py", "glance.py")
    for node in ast.walk(ast.parse((APP / f).read_text()))
    if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("trendscope")
    for alias in node.names
]


def test_app_imports_something():
    assert ("trendscope.config", "CHART_SOURCES") in IMPORTS


@pytest.mark.parametrize("module,name", IMPORTS)
def test_app_import_exists(module, name):
    mod = importlib.import_module(module)
    assert hasattr(mod, name) or importlib.util.find_spec(f"{module}.{name}")
