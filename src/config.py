"""Central configuration for the Ticketon ETL pipeline.

All paths are relative to the project root so the project works unchanged on
Windows, Linux, inside Docker and inside Airflow.
"""
from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(os.environ.get("PROJECT_ROOT", Path(__file__).resolve().parents[1]))

DATA_DIR = PROJECT_ROOT / "data"
RAW_CSV = DATA_DIR / "raw" / "events_raw.csv"
CLEAN_CSV = DATA_DIR / "processed" / "events_cleaned.csv"
DB_PATH = DATA_DIR / "output.db"
SCHEMA_SQL = PROJECT_ROOT / "sql" / "schema.sql"
REPORTS_DIR = PROJECT_ROOT / "reports"
QUALITY_REPORT = REPORTS_DIR / "data_quality_report.json"

# --- Scraping -----------------------------------------------------------
BASE_URL = "https://ticketon.kz"
CATEGORIES = ("concerts", "theatres", "children", "sports")
EXCLUDED_CATEGORIES = ("cinema",)  # cinema = individual film sessions, not events
MAX_LISTING_PAGES = 20             # safety limit per category
MAX_EVENT_URLS = int(os.environ.get("MAX_EVENT_URLS", "400"))
REQUEST_DELAY_SEC = float(os.environ.get("REQUEST_DELAY_SEC", "1.5"))
NAV_TIMEOUT_MS = 30_000
SELECTOR_TIMEOUT_MS = 15_000
MAX_RETRIES = 3
HEADLESS = os.environ.get("HEADLESS", "1") != "0"

# --- Data quality -------------------------------------------------------
MIN_VALID_RECORDS = int(os.environ.get("MIN_VALID_RECORDS", "200"))

RAW_COLUMNS = [
    "event_id", "event_url", "category", "event_type", "title", "description",
    "start_datetime", "end_datetime", "city", "venue", "street_address",
    "price", "currency", "availability", "performer", "organizer",
    "image_url", "source", "scraped_at",
]

CLEAN_COLUMNS = [
    "event_id", "title", "category", "event_type", "city", "venue",
    "street_address", "start_date", "start_time", "end_date", "end_time",
    "price", "currency", "availability", "performer", "organizer",
    "description", "event_url", "image_url", "scraped_at",
]

REQUIRED_COLUMNS = ["event_id", "title", "category", "city", "start_date", "event_url"]
