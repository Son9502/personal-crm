from datetime import date

import pytest

from crm.occasions import is_due_for_draft, next_occurrence, parse_month_day


def test_next_occurrence_later_this_year():
    assert next_occurrence(12, 25, date(2026, 11, 26)) == date(2026, 12, 25)


def test_next_occurrence_wraps_to_next_year():
    assert next_occurrence(3, 14, date(2026, 11, 26)) == date(2027, 3, 14)


def test_next_occurrence_today_counts():
    assert next_occurrence(11, 26, date(2026, 11, 26)) == date(2026, 11, 26)


def test_leap_day_birthday_in_non_leap_year():
    assert next_occurrence(2, 29, date(2027, 1, 1)) == date(2027, 2, 28)


def test_due_window():
    today = date(2026, 12, 22)
    assert is_due_for_draft(12, 25, 3, today) == date(2026, 12, 25)
    assert is_due_for_draft(12, 25, 2, today) is None


@pytest.mark.parametrize(
    "value,expected",
    [("1995-03-14", (3, 14, 1995)), ("07-22", (7, 22, None))],
)
def test_parse_month_day(value, expected):
    assert parse_month_day(value) == expected


@pytest.mark.parametrize("value", ["04-31", "1995-02-30", "13-01", "2023-02-29", "march 3"])
def test_parse_month_day_rejects_impossible_dates(value):
    with pytest.raises(ValueError):
        parse_month_day(value)


def test_parse_month_day_allows_leap_day_without_year():
    assert parse_month_day("02-29") == (2, 29, None)
