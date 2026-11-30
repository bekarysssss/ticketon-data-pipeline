import numpy as np
import pandas as pd

from src.cleaner import clean_dataframe, normalize_city, normalize_text, split_datetime


def test_text_normalization():
    assert normalize_text("  a   b\n c ​") == "a b c"
    assert normalize_text("   ") is None
    assert normalize_text(None) is None


def test_city_normalization():
    assert normalize_city(" г. алматы ") == "Алматы"
    assert normalize_city("Нур-Султан") == "Астана"
    assert normalize_city("усть-каменогорск") == "Усть-Каменогорск"


def test_datetime_conversion():
    assert split_datetime("2026-12-13T17:00:00+05:00") == ("2026-12-13", "17:00")
    assert split_datetime("garbage") == (None, None)
    assert split_datetime(None) == (None, None)


def test_duplicates_removed(raw_df):
    raw = pd.concat([raw_df, raw_df.iloc[[0, 1]]], ignore_index=True)
    df, stats = clean_dataframe(raw)
    assert stats["duplicate_records_removed"] == 2
    assert len(df) == 5 and df["event_id"].is_unique


def test_missing_required_removed_and_price_not_zero(raw_df):
    raw = raw_df.copy()
    raw.loc[0, "city"] = None            # required -> removed
    raw.loc[1, "price"] = np.nan         # optional -> NULL, not 0
    df, stats = clean_dataframe(raw)
    assert len(df) == 4
    assert stats["removed_missing_required_fields"]["city"] == 1
    assert df.loc[df["event_id"] == "test-event-1", "price"].isna().all()
    assert (df["price"].dropna() > 0).all()


def test_types_and_formats(raw_df):
    df, _ = clean_dataframe(raw_df)
    row = df.iloc[0]
    assert row["start_date"] == "2026-12-01" and row["start_time"] == "19:30"
    assert row["currency"] == "KZT" and row["city"] == "Алматы"
    assert row["availability"] == "InStock" and row["category"] == "Concerts"
    assert row["title"] == "Test Event 0" and df["price"].dtype == "float64"
