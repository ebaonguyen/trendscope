import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: replays a frozen baseline (~15 s); runs with TRENDSCOPE_SLOW_TESTS=1 "
                                       "(verify.py --tier regress sets it)")
