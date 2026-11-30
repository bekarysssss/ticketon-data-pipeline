"""Data validation rules for the cleaned dataset."""
from __future__ import annotations

import re

import pandas as pd

from src import config

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
URL_RE = re.compile(r"^https://ticketon\.kz/\S+$")


class ValidationError(ValueError):
    """Raised when the cleaned dataset violates the schema or quality rules."""


def find_problems(df: pd.DataFrame, min_records: int = config.MIN_VALID_RECORDS) -> list[str]:
    """Return a list of human-readable problems (empty list = dataset is valid)."""
    problems: list[str] = []
    missing_cols = [c for c in config.CLEAN_COLUMNS if c not in df.columns]
    if missing_cols:
        return [f"Missing columns: {missing_cols}"]

    if len(df) < min_records:
        problems.append(f"Only {len(df)} valid records, at least {min_records} required")
    for col in config.REQUIRED_COLUMNS:
        n = int(df[col].isna().sum())
        if n:
            problems.append(f"{n} null values in required column '{col}'")
    if df["event_id"].duplicated().any():
        problems.append("Duplicate event_id values")
    if df["event_url"].duplicated().any():
        problems.append("Duplicate event_url values")

    price = pd.to_numeric(df["price"], errors="coerce")
    if (price < 0).any():
        problems.append("Negative prices found")
    if (df["price"].notna() & df["currency"].isna()).any():
        problems.append("Price present without currency")

    bad_dates = df["start_date"].dropna().map(lambda v: not DATE_RE.match(str(v))).sum()
    if bad_dates:
        problems.append(f"{int(bad_dates)} invalid start_date formats")
    bad_times = df["start_time"].dropna().map(lambda v: not TIME_RE.match(str(v))).sum()
    if bad_times:
        problems.append(f"{int(bad_times)} invalid start_time formats")
    bad_urls = df["event_url"].dropna().map(lambda v: not URL_RE.match(str(v))).sum()
    if bad_urls:
        problems.append(f"{int(bad_urls)} invalid event_url values")
    return problems


def validate_dataframe(df: pd.DataFrame, min_records: int = config.MIN_VALID_RECORDS) -> None:
    """Raise ``ValidationError`` listing every problem found."""
    problems = find_problems(df, min_records)
    if problems:
        raise ValidationError("; ".join(problems))
