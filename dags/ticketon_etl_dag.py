"""Airflow DAG: Ticketon events ETL (scrape -> clean/validate -> load to SQLite).

Runs once a day at 06:00 Asia/Almaty. Large datasets are passed between tasks
as files (data/raw, data/processed); only small metadata goes through XCom.
"""
from __future__ import annotations

import logging
import sys
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.decorators import dag, task

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

log = logging.getLogger("airflow.task")

DEFAULT_ARGS = {
    "owner": "kbtu-team",
    "retries": 2,                          # retry failed tasks twice
    "retry_delay": timedelta(minutes=2),
    "retry_exponential_backoff": True,
    "execution_timeout": timedelta(minutes=45),
}


@dag(
    dag_id="ticketon_etl_pipeline",
    description="Scrape Ticketon.kz events, clean them and load into SQLite",
    schedule="0 6 * * *",                  # once per 24 hours
    start_date=pendulum.datetime(2026, 11, 29, tz="Asia/Almaty"),
    catchup=False,
    max_active_runs=1,                     # no conflicting parallel runs
    default_args=DEFAULT_ARGS,
    tags=["kbtu", "etl", "ticketon"],
)
def ticketon_etl_pipeline():
    @task(task_id="scrape_events")
    def scrape_events() -> dict:
        from src.scraper import run_scraper
        stats = run_scraper()
        log.info("scrape_events finished: %s", stats)
        return stats

    @task(task_id="clean_events")
    def clean_events(scrape_stats: dict) -> dict:
        from src.cleaner import run_cleaner
        log.info("Cleaning raw file %s", scrape_stats["raw_path"])
        stats = run_cleaner()
        log.info("clean_events finished: %s", stats)
        return stats

    @task(task_id="load_to_sqlite")
    def load_to_sqlite(clean_stats: dict) -> dict:
        from src.loader import run_loader
        log.info("Loading %s into SQLite", clean_stats["clean_path"])
        stats = run_loader()
        log.info("load_to_sqlite finished: %s", stats)
        return stats

    load_to_sqlite(clean_events(scrape_events()))


ticketon_etl_pipeline()
