import pytest

from src.cleaner import clean_dataframe
from src.validator import ValidationError, find_problems, validate_dataframe
from tests.conftest import make_raw


def test_valid_dataset_passes():
    df, _ = clean_dataframe(make_raw(10))
    validate_dataframe(df, min_records=10)


def test_minimum_record_rule_fails():
    df, _ = clean_dataframe(make_raw(10))
    with pytest.raises(ValidationError, match="at least 200"):
        validate_dataframe(df, min_records=200)


def test_detects_bad_values():
    df, _ = clean_dataframe(make_raw(5))
    df.loc[0, "price"] = -1
    df.loc[1, "start_date"] = "13/12/2026"
    df.loc[2, "event_url"] = "http://evil.example/x"
    problems = " ".join(find_problems(df, min_records=0))
    assert "Negative prices" in problems
    assert "invalid start_date" in problems
    assert "invalid event_url" in problems


def test_detects_duplicate_ids():
    df, _ = clean_dataframe(make_raw(5))
    df.loc[1, "event_id"] = df.loc[0, "event_id"]
    assert any("Duplicate event_id" in p for p in find_problems(df, min_records=0))
