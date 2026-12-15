"""Prefect orchestration. Run locally with `python -m trendscope.flows`.

Each source is an independent task with retries, so one flaky API (looking at
you, Google Trends) doesn't take down the whole run. GitHub Actions runs this
on a daily cron and commits the new data back to the repo.
"""
from __future__ import annotations

import argparse
import logging

from prefect import flow, get_run_logger, task

from . import pipeline

SOURCES = {
    "reddit": pipeline.ingest_reddit,
    "hackernews": pipeline.ingest_hackernews,
    "wikipedia": pipeline.ingest_wikipedia,
    "google_trends": pipeline.ingest_google_trends,
}


@task(retries=2, retry_delay_seconds=60)
def ingest(source: str) -> int:
    return SOURCES[source]()


@task
def detect(confirm: bool) -> dict:
    return pipeline.detect(confirm=confirm)


@flow(name="trendscope-daily", log_prints=True)
def daily(sources: list[str] | None = None, confirm: bool = True) -> dict:
    logger = get_run_logger()
    sources = sources or list(SOURCES)
    futures = {s: ingest.submit(s) for s in sources}
    results = {}
    for name, fut in futures.items():
        try:
            results[name] = fut.result()
        except Exception as e:  # noqa: BLE001  one source failing shouldn't stop detection
            logger.warning("source %s failed: %s", name, e)
            results[name] = f"failed: {e}"
    logger.info("ingest results: %s", results)
    if all(isinstance(v, str) for v in results.values()):
        raise RuntimeError("every source failed, not updating the dashboard")
    summary = detect(confirm)
    logger.info("detect summary: %s", summary)
    return {"ingest": results, "detect": summary}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    p = argparse.ArgumentParser()
    p.add_argument("--sources", nargs="*", choices=list(SOURCES))
    p.add_argument("--no-confirm", action="store_true", help="skip Google Trends confirmation")
    p.add_argument("--detect-only", action="store_true", help="re-score existing data, no API calls")
    a = p.parse_args()
    if a.detect_only:
        print(pipeline.detect(confirm=False))
    else:
        daily(a.sources, confirm=not a.no_confirm)
