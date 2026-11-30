import sqlite3

import pytest

from src.cleaner import clean_dataframe
from src.loader import load_dataframe
from tests.conftest import make_raw


def _db_count(path):
    with sqlite3.connect(path) as c:
        return c.execute("SELECT COUNT(*) FROM events").fetchone()[0]


def test_table_created_and_rows_inserted(tmp_path):
    df, _ = clean_dataframe(make_raw(8))
    db = tmp_path / "t.db"
    res = load_dataframe(df, db, min_total=8)
    assert res["inserted"] == 8 and _db_count(db) == 8
    with sqlite3.connect(db) as c:
        pk = [r[1] for r in c.execute("PRAGMA table_info(events)") if r[5]]
    assert pk == ["event_id"]


def test_repeated_load_does_not_duplicate(tmp_path):
    df, _ = clean_dataframe(make_raw(8))
    db = tmp_path / "t.db"
    load_dataframe(df, db, min_total=8)
    res = load_dataframe(df, db, min_total=8)
    assert res["inserted"] == 0 and res["updated"] == 8 and _db_count(db) == 8


def test_upsert_updates_changed_values_and_keeps_first_loaded(tmp_path):
    df, _ = clean_dataframe(make_raw(3))
    db = tmp_path / "t.db"
    load_dataframe(df, db, min_total=3)
    df.loc[0, "price"] = 9999.0
    load_dataframe(df, db, min_total=3)
    with sqlite3.connect(db) as c:
        price = c.execute("SELECT price FROM events WHERE event_id=?", (df.loc[0, "event_id"],)).fetchone()[0]
    assert price == 9999.0


def test_failed_load_rolls_back(tmp_path):
    df, _ = clean_dataframe(make_raw(5))
    db = tmp_path / "t.db"
    load_dataframe(df, db, min_total=5)
    bad, _ = clean_dataframe(make_raw(8))
    with pytest.raises(ValueError):          # table would have 8 rows < required 50
        load_dataframe(bad, db, min_total=50)
    assert _db_count(db) == 5                # database unchanged after the failure
