"""Shared synthetic fixtures. They are used ONLY by unit tests, never in the real dataset."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import config  # noqa: E402


def make_raw(n: int = 5) -> pd.DataFrame:
    rows = []
    for i in range(n):
        rows.append({
            "event_id": f"test-event-{i}", "event_url": f"https://ticketon.kz/concerts/event/test-event-{i}",
            "category": "concerts", "event_type": "MusicEvent", "title": f"  Test   Event {i}  ",
            "description": "Line1\n\n  Line2", "start_datetime": f"2026-12-{i + 1:02d}T19:30:00+05:00",
            "end_datetime": f"2026-12-{i + 1:02d}T21:30:00+05:00", "city": " г. алматы ",
            "venue": "Test Hall", "street_address": "Street 1", "price": 5000.0 + i, "currency": "kzt",
            "availability": "https://schema.org/InStock", "performer": "Artist", "organizer": "Org",
            "image_url": "https://api-gw.ticketon.kz/img.png", "source": "jsonld",
            "scraped_at": "2026-11-30T10:00:00+00:00",
        })
    return pd.DataFrame(rows).reindex(columns=config.RAW_COLUMNS)


@pytest.fixture
def raw_df():
    return make_raw()
