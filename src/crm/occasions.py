"""Date math for recurring occasions."""

from __future__ import annotations

from datetime import date

# Fixed-date holidays the CSV importer understands. Floating ones (Thanksgiving,
# Mother's Day, Lunar New Year...) are a TODO: add a rule type to `occasions`.
FIXED_HOLIDAYS: dict[str, tuple[int, int]] = {
    "New Year": (1, 1),
    "Valentine's Day": (2, 14),
    "Independence Day": (7, 4),
    "Halloween": (10, 31),
    "Christmas Eve": (12, 24),
    "Christmas": (12, 25),
    "New Year's Eve": (12, 31),
}


def _safe_date(year: int, month: int, day: int) -> date:
    if (month, day) == (2, 29):
        try:
            return date(year, 2, 29)
        except ValueError:  # non-leap year -> Feb 28
            return date(year, 2, 28)
    return date(year, month, day)


def next_occurrence(month: int, day: int, today: date) -> date:
    """The next date (today or later) this month/day falls on."""
    this_year = _safe_date(today.year, month, day)
    return this_year if this_year >= today else _safe_date(today.year + 1, month, day)


def is_due_for_draft(month: int, day: int, lead_days: int, today: date) -> date | None:
    """Return the occasion date if it's within `lead_days` of today, else None."""
    when = next_occurrence(month, day, today)
    return when if (when - today).days <= lead_days else None


def parse_month_day(value: str) -> tuple[int, int, int | None]:
    """Accept 'YYYY-MM-DD' or 'MM-DD'. Returns (month, day, year_or_None)."""
    parts = value.strip().split("-")
    try:
        if len(parts) == 3:
            y, m, d = (int(p) for p in parts)
            date(y, m, d)  # validates, e.g. rejects 1995-04-31
            return m, d, y
        if len(parts) == 2:
            m, d = (int(p) for p in parts)
            date(2000, m, d)  # leap year, so 02-29 is allowed
            return m, d, None
    except ValueError:
        pass
    raise ValueError(f"Bad date {value!r}: use YYYY-MM-DD or MM-DD")
