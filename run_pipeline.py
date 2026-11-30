"""Run the whole pipeline without Airflow (development / diagnostics).

Usage:
    python run_pipeline.py                 # scrape -> clean -> load
    python run_pipeline.py --skip-scrape   # reuse data/raw/events_raw.csv
    python run_pipeline.py --max-urls 30   # small smoke test
"""
from __future__ import annotations

import argparse
import logging
import sys

from src import config
from src.cleaner import run_cleaner
from src.loader import run_loader


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-scrape", action="store_true", help="reuse existing raw CSV")
    parser.add_argument("--max-urls", type=int, default=config.MAX_EVENT_URLS)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not args.skip_scrape:
        from src.scraper import run_scraper
        run_scraper(max_urls=args.max_urls)
    run_cleaner()
    run_loader()
    return 0


if __name__ == "__main__":
    sys.exit(main())
