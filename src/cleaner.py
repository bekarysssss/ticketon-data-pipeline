"""Cleaning and preprocessing of the raw Ticketon dataset."""
from __future__ import annotations

import json
import logging
import re
import unicodedata
from datetime import datetime
from typing import Any

import pandas as pd

from src import config

log = logging.getLogger(__name__)

CATEGORY_LABELS = {
    "concerts": "Concerts", "theatres": "Theatre", "children": "Children",
    "sports": "Sports", "entertainment": "Entertainment", "stand-up": "Stand-up",
    "shows": "Shows", "museums": "Museums", "new-year": "New Year",
    "knowledge-skills": "Knowledge & Skills",
}
CITY_ALIASES = {"алма-ата": "Алматы", "нур-султан": "Астана", "нурсултан": "Астана",
                "астана қаласы": "Астана", "алматы қаласы": "Алматы"}
_INVISIBLE = re.compile(r"[​-‏⁠﻿]")


def normalize_text(value: Any) -> str | None:
    """NFKC-normalise, strip invisible chars, collapse whitespace; empty -> None."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = unicodedata.normalize("NFKC", str(value))
    text = _INVISIBLE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def normalize_city(value: Any) -> str | None:
    text = normalize_text(value)
    if not text:
        return None
    text = re.sub(r"^(г\.|город)\s*", "", text, flags=re.I).strip()
    alias = CITY_ALIASES.get(text.lower())
    return alias or text.lower().title()


def normalize_category(value: Any) -> str | None:
    text = normalize_text(value)
    if not text:
        return None
    key = text.lower()
    return CATEGORY_LABELS.get(key, text.title())


def split_datetime(value: Any) -> tuple[str | None, str | None]:
    """ISO-8601 string -> (YYYY-MM-DD, HH:MM) keeping the local clock of the string."""
    text = normalize_text(value)
    if not text:
        return None, None
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None, None
    return dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M")


def normalize_availability(value: Any) -> str | None:
    text = normalize_text(value)
    return text.rsplit("/", 1)[-1] if text else None


def completeness(df: pd.DataFrame) -> float:
    """Percentage of non-empty cells."""
    if df.empty:
        return 0.0
    empty = df.isna() | (df.astype(str).apply(lambda s: s.str.strip()) == "")
    return round(100 * (1 - empty.to_numpy().sum() / empty.size), 2)


def missing_counts(df: pd.DataFrame) -> dict[str, int]:
    empty = df.isna() | (df.astype(str).apply(lambda s: s.str.strip()) == "")
    return {c: int(v) for c, v in empty.sum().items()}


def clean_dataframe(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Clean ``raw`` and return ``(cleaned_df, statistics)``."""
    stats: dict[str, Any] = {"raw_records": len(raw)}
    stats["missing_values_raw"] = missing_counts(raw)
    stats["completeness_pct_raw"] = completeness(raw)

    df = pd.DataFrame(index=raw.index)
    for col in ("event_id", "title", "event_type", "venue", "street_address", "currency",
                "performer", "organizer", "description", "event_url", "image_url", "scraped_at"):
        df[col] = raw[col].map(normalize_text) if col in raw else None
    df["category"] = raw["category"].map(normalize_category)
    df["city"] = raw["city"].map(normalize_city)
    df["currency"] = df["currency"].str.upper()
    df["availability"] = raw["availability"].map(normalize_availability)

    start = raw["start_datetime"].map(split_datetime)
    end = raw["end_datetime"].map(split_datetime)
    df["start_date"] = start.map(lambda t: t[0])
    df["start_time"] = start.map(lambda t: t[1])
    df["end_date"] = end.map(lambda t: t[0])
    df["end_time"] = end.map(lambda t: t[1])

    # Missing price stays NULL - it is NOT the same as a free event (0).
    price = pd.to_numeric(raw["price"], errors="coerce")
    df["price"] = price.where(price >= 0)

    # 1) duplicates (same event_id, keep the most recently scraped one)
    before = len(df)
    df = df.sort_values("scraped_at", na_position="first")
    df = df.drop_duplicates(subset="event_id", keep="last")
    df = df.drop_duplicates(subset="event_url", keep="last")
    stats["duplicate_records_removed"] = before - len(df)

    # 2) records missing required fields are unusable
    removed_missing: dict[str, int] = {}
    keep = pd.Series(True, index=df.index)
    for col in config.REQUIRED_COLUMNS:
        bad = df[col].isna() & keep
        removed_missing[col] = int(bad.sum())
        keep &= ~bad
    stats["removed_missing_required_fields"] = removed_missing
    df = df[keep]

    df = df.reindex(columns=config.CLEAN_COLUMNS).sort_values("event_id").reset_index(drop=True)
    df["price"] = df["price"].astype("float64")

    stats["cleaned_records"] = len(df)
    stats["total_records_removed"] = stats["raw_records"] - len(df)
    stats["missing_values_cleaned"] = missing_counts(df)
    stats["completeness_pct_cleaned"] = completeness(df)
    stats["records_with_unknown_price"] = int(df["price"].isna().sum())
    stats["transformations"] = [
        "Unicode NFKC normalisation, invisible characters removed, whitespace collapsed",
        "City names normalised (prefixes removed, aliases mapped, title case)",
        "Category slugs mapped to readable labels",
        "ISO-8601 datetimes split into start/end date (YYYY-MM-DD) and time (HH:MM)",
        "Price converted to REAL; missing/negative prices kept as NULL (never 0)",
        "Availability schema.org URL reduced to its last segment",
        "Duplicates removed by event_id and event_url (latest scrape kept)",
        f"Records without required fields removed: {', '.join(config.REQUIRED_COLUMNS)}",
    ]
    return df, stats


def run_cleaner(raw_path=config.RAW_CSV, clean_path=config.CLEAN_CSV,
                report_path=config.QUALITY_REPORT) -> dict[str, Any]:
    """Read raw CSV, clean, validate (>= MIN_VALID_RECORDS) and write outputs."""
    from src.validator import validate_dataframe

    raw = pd.read_csv(raw_path, dtype=str, encoding="utf-8-sig")
    raw["price"] = pd.to_numeric(raw["price"], errors="coerce")
    df, stats = clean_dataframe(raw)
    log.info("CLEAN: raw=%d duplicates=%d removed_total=%d cleaned=%d",
             stats["raw_records"], stats["duplicate_records_removed"],
             stats["total_records_removed"], stats["cleaned_records"])
    log.info("CLEAN stats: %s", json.dumps(stats, ensure_ascii=False))

    clean_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(clean_path, index=False, encoding="utf-8-sig")
    stats["by_city"] = df["city"].value_counts().head(15).to_dict()
    stats["by_category"] = df["category"].value_counts().to_dict()
    report_path.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")

    validate_dataframe(df)  # raises ValidationError (e.g. fewer than 200 rows)
    log.info("VALIDATION PASSED: %d valid unique records", len(df))
    return {"clean_path": str(clean_path), "cleaned_records": len(df),
            "raw_records": stats["raw_records"],
            "duplicates_removed": stats["duplicate_records_removed"]}
