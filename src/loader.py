"""Load the cleaned dataset into SQLite using an idempotent UPSERT."""
from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timezone
from typing import Any

import pandas as pd

from src import config
from src.validator import validate_dataframe

log = logging.getLogger(__name__)

UPSERT_SQL = """
INSERT INTO events (
    event_id, title, category, event_type, city, venue, street_address,
    start_date, start_time, end_date, end_time, price, currency, availability,
    performer, organizer, description, event_url, image_url, scraped_at,
    first_loaded_at, last_updated_at
) VALUES (
    :event_id, :title, :category, :event_type, :city, :venue, :street_address,
    :start_date, :start_time, :end_date, :end_time, :price, :currency, :availability,
    :performer, :organizer, :description, :event_url, :image_url, :scraped_at,
    :now, :now
)
ON CONFLICT(event_id) DO UPDATE SET
    title=excluded.title, category=excluded.category, event_type=excluded.event_type,
    city=excluded.city, venue=excluded.venue, street_address=excluded.street_address,
    start_date=excluded.start_date, start_time=excluded.start_time,
    end_date=excluded.end_date, end_time=excluded.end_time, price=excluded.price,
    currency=excluded.currency, availability=excluded.availability,
    performer=excluded.performer, organizer=excluded.organizer,
    description=excluded.description, event_url=excluded.event_url,
    image_url=excluded.image_url, scraped_at=excluded.scraped_at,
    last_updated_at=excluded.last_updated_at
"""


def create_schema(conn: sqlite3.Connection, schema_path=config.SCHEMA_SQL) -> None:
    """Create tables/indexes from ``sql/schema.sql`` (idempotent)."""
    conn.executescript(schema_path.read_text(encoding="utf-8"))


def load_dataframe(df: pd.DataFrame, db_path=config.DB_PATH,
                   min_total: int = config.MIN_VALID_RECORDS) -> dict[str, Any]:
    """UPSERT ``df`` into ``events`` inside one transaction.

    On any error the transaction is rolled back, so an existing database is
    never left half-written.
    """
    validate_dataframe(df, min_records=0)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    records = df.astype(object).where(df.notna(), None).to_dict("records")
    for rec in records:
        rec["now"] = now

    conn = sqlite3.connect(db_path, isolation_level=None)  # manual transactions
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        create_schema(conn)
        existing = {r[0] for r in conn.execute("SELECT event_id FROM events")}
        updates = sum(1 for r in records if r["event_id"] in existing)
        conn.execute("BEGIN")
        try:
            conn.executemany(UPSERT_SQL, records)
            total, unique = conn.execute(
                "SELECT COUNT(*), COUNT(DISTINCT event_id) FROM events").fetchone()
            if total != unique:
                raise sqlite3.IntegrityError("Duplicate event_id in events table")
            if total < min_total:
                raise ValueError(f"events table has {total} rows, expected >= {min_total}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()

    result = {"rows_in_file": len(records), "inserted": len(records) - updates,
              "updated": updates, "total_rows_in_table": total, "db_path": str(db_path)}
    log.info("LOAD DONE: %s", result)
    return result


def run_loader(clean_path=config.CLEAN_CSV, db_path=config.DB_PATH) -> dict[str, Any]:
    df = pd.read_csv(clean_path, dtype=str, encoding="utf-8-sig")
    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    return load_dataframe(df, db_path)
