"""Holidays and their date rules.

- fixed:   the same month and day every year (Christmas, 12-25)
- weekday: the nth weekday of a month (Thanksgiving, 4th Thursday of November)
- listed:  a date listed per year, for holidays on a lunar or church calendar (Easter,
           Lunar New Year, Diwali). No date listed for a year means no message that
           year; `crm plan` warns when a holiday someone has runs out of dates.

Adding, editing and removing holidays is in manage.py; this module is the date logic.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import occasions
from .errors import UserError

WEEKDAYS = tuple(calendar.day_name)  # Monday first, matching date.weekday()
MONTHS = tuple(calendar.month_name)[1:]
_ORDINALS = {"1st": 1, "first": 1, "2nd": 2, "second": 2, "3rd": 3, "third": 3,
             "4th": 4, "fourth": 4, "last": -1}
_ORDINAL_NAMES = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th", -1: "last"}
RULE_HELP = 'Write a rule like "4th thu nov" or "last mon may" (1st-4th or last)'


@dataclass
class Holiday:
    id: int
    name: str
    rule: str
    month: int | None = None
    day: int | None = None
    weekday: int | None = None
    nth: int | None = None
    greeting: str | None = None
    lead_days: int = 3  # default for contacts who get this holiday
    dates: dict[int, date] = field(default_factory=dict)  # listed rule: year -> date
    send_at: str | None = None   # "HH:MM": its messages go at this time, not the daily run
    send_exact: bool = False     # all at exactly send_at, not spread out (send_spread)

    def on(self, year: int) -> date | None:
        """The holiday's date in `year`, or None if no date is listed for that year."""
        if self.rule == "fixed":
            return occasions.safe_date(year, self.month, self.day)
        if self.rule == "weekday":
            return nth_weekday(year, self.month, self.weekday, self.nth)
        return self.dates.get(year)

    def next_on(self, today: date) -> date | None:
        """The next date (today or later), or None if none is listed."""
        for year in (today.year, today.year + 1):
            when = self.on(year)
            if when and when >= today:
                return when
        return None

    def describe(self) -> str:
        if self.rule == "fixed":
            return f"every {MONTHS[self.month - 1][:3]} {self.day}"
        if self.rule == "weekday":
            return f"{_ORDINAL_NAMES[self.nth]} {WEEKDAYS[self.weekday]} of {MONTHS[self.month - 1]}"
        if not self.dates:
            return "listed, no dates yet"
        years = sorted(self.dates)
        span = str(years[0]) if len(years) == 1 else f"{years[0]}-{years[-1]}"
        return f"listed for {span}"

    def placeholder(self) -> tuple[int, int]:
        """month/day stored on occasions that follow this holiday (only used for sorting)."""
        if self.rule == "fixed":
            return self.month, self.day
        if self.rule == "weekday":
            return self.month, 1
        return 1, 1


def nth_weekday(year: int, month: int, weekday: int, nth: int) -> date:
    """nth (1-4, or -1 for last) `weekday` (0 = Monday) of the month."""
    if nth > 0:
        first = date(year, month, 1)
        return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (nth - 1))
    last = date(year, month, calendar.monthrange(year, month)[1])
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _by_prefix(word: str, names: tuple[str, ...]) -> int | None:
    hits = [i for i, name in enumerate(names) if len(word) >= 3 and name.lower().startswith(word)]
    return hits[0] if len(hits) == 1 else None


def parse_rule(text: str) -> tuple[int, int, int]:
    """'4th thu nov', '4th Thursday of November', 'last mon may' -> (nth, weekday, month)."""
    words = [w for w in text.lower().replace(",", " ").split() if w != "of"]
    if len(words) == 3:
        nth = _ORDINALS.get(words[0])
        weekday = _by_prefix(words[1], WEEKDAYS)
        month = _by_prefix(words[2], MONTHS)
        if None not in (nth, weekday, month):
            return nth, weekday, month + 1
    raise UserError(f"Can't read rule {text!r}. {RULE_HELP}")


def parse_listed_date(value: str) -> date:
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise UserError(f"Bad date {value!r}: listed dates need the year, YYYY-MM-DD") from None


def normalize(name: str) -> str:
    """For matching names: case, spacing and curly apostrophes don't matter."""
    return " ".join(name.replace("’", "'").lower().split())


def load(conn) -> list[Holiday]:
    dates: dict[int, dict[int, date]] = {}
    for hid, year, month, day in conn.execute(
        "SELECT holiday_id, year, month, day FROM holiday_dates"
    ):
        dates.setdefault(hid, {})[year] = date(year, month, day)
    return [
        Holiday(r["id"], r["name"], r["rule"], r["month"], r["day"], r["weekday"], r["nth"],
                r["greeting"], r["lead_days"], dates.get(r["id"], {}), r["send_at"],
                bool(r["send_exact"]))
        for r in conn.execute("SELECT * FROM holidays ORDER BY name")
    ]


def parse_send_at(text: str) -> str | None:
    """"00:00", "0:00", "midnight", "12am", "8:30 AM", "noon", "20:15" -> "HH:MM". "" or
    "default" -> None (the daily run time)."""
    t = (text or "").strip().lower().replace(".", "")
    if t in ("", "default", "none", "off"):
        return None
    if t == "midnight":
        return "00:00"
    if t == "noon":
        return "12:00"
    import re
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", t)
    if not m:
        raise UserError(f"Send time must look like 00:00, 8:30 AM or midnight, not {text!r}")
    hour, minute = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3):
        if not 1 <= hour <= 12:
            raise UserError(f"{text!r} isn't a time")
        hour = hour % 12 + (12 if m.group(3) == "pm" else 0)
    elif m.group(2) is None:
        raise UserError(f"Give minutes or AM/PM: {text!r} could be morning or evening")
    if hour > 23 or minute > 59:
        raise UserError(f"{text!r} isn't a time")
    return f"{hour:02d}:{minute:02d}"


def find(all_holidays: list[Holiday], key: str) -> Holiday:
    """Look a holiday up by name (any case) or by id."""
    key = str(key).strip()
    for h in all_holidays:
        if (key.isdigit() and h.id == int(key)) or normalize(h.name) == normalize(key):
            return h
    raise UserError(f"No holiday {key!r}. See `crm holiday list`, or add it with "
                    "`crm holiday add`.")
