"""Scraper smoke test: 12 events, writes data/raw/events_raw.csv (overwritten by the full run)."""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
from src.scraper import run_scraper  # noqa: E402

print(run_scraper(output_path=Path("/tmp/smoke_raw.csv"), max_urls=12))  # temp file: never touches data/raw
