from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("TRENDSCOPE_ROOT", Path(__file__).resolve().parents[1]))
CONFIG_PATH = ROOT / "config" / "sources.yaml"
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
MARTS_DIR = DATA_DIR / "marts"

# Reddit and Wikimedia both ask API clients to send a descriptive User-Agent.
USER_AGENT = os.environ.get(
    "TRENDSCOPE_USER_AGENT", "trendscope/0.1 (open-source trend detection pipeline)"
)


@lru_cache
def load_config() -> dict:
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)


def categories() -> dict[str, dict]:
    return load_config()["categories"]


def detection() -> dict:
    return load_config()["detection"]
