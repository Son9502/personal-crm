"""Your settings: how the web app looks, how dates read, results per page, and when the
daily run happens. Stored in the database (preferences), so they're the same in every
browser; a setting you never changed uses its default.

Each setting has a fixed list of choices (or, for the daily run, a time range), checked
here for both the web app and `crm settings`.
"""

from __future__ import annotations

import re
from datetime import datetime, time

from .errors import UserError

EARLIEST_RUN, LATEST_RUN = time(6, 0), time(12, 0)
EARLY_RUN = time(8, 0)   # before this the web app asks you to confirm: messages go out then too

# key -> (default, [(value, label), ...]); daily_run_time is a time, checked separately.
CHOICES: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "font": ("system", [("system", "System (San Francisco)"), ("serif", "Serif (New York)"),
                        ("rounded", "Rounded"), ("mono", "Monospace")]),
    "text_size": ("medium", [("small", "Small"), ("medium", "Medium"), ("large", "Large"),
                             ("larger", "Larger")]),
    "theme": ("system", [("system", "Follow the Mac"), ("light", "Light"), ("dark", "Dark")]),
    "accent": ("green", [("green", "Green"), ("blue", "Blue"), ("purple", "Purple"),
                         ("orange", "Orange"), ("pink", "Pink"), ("gray", "Gray")]),
    "date_format": ("mdy_text", [("mdy_text", "Dec 2, 2026"), ("dmy_text", "2 Dec 2026"),
                                 ("iso", "2026-12-02"), ("mdy", "12/02/2026"), ("dmy", "02/12/2026")]),
    "time_format": ("12h", [("12h", "9:05 AM"), ("24h", "09:05")]),
    "week_start": ("sunday", [("sunday", "Sunday"), ("monday", "Monday")]),
    "send_spread": ("0", [("0", "Off: all at once"), ("15", "15 minutes"), ("30", "30 minutes"),
                          ("60", "1 hour"), ("120", "2 hours")]),
    "page_size": ("25", [("10", "10"), ("25", "25"), ("50", "50"), ("100", "100"), ("0", "All")]),
    "import_ticked": ("all", [("all", "Everyone ticked"), ("none", "No one ticked")]),
    # Reach-out reminders ("it's been a while with …"): off turns them off for everyone.
    # Tags can turn them off for their people; a person's own interval keeps theirs on.
    "reach_out": ("on", [("on", "On"), ("off", "Off")]),
    # Monthly tidy-up (tidy.py): months without contact before suggesting to archive someone;
    # the longer one for people with a birthday/anniversary or a protected tag; and the
    # messages in 3 months before suggesting to add someone. "0" = off / never.
    "tidy_archive_months": ("12", [("0", "Off"), ("3", "3 months"), ("6", "6 months"), ("9", "9 months"),
                                   ("12", "1 year"), ("18", "18 months"), ("24", "2 years"), ("36", "3 years")]),
    "tidy_protected_months": ("36", [("0", "Never"), ("12", "1 year"), ("18", "18 months"), ("24", "2 years"),
                                     ("36", "3 years"), ("48", "4 years"), ("60", "5 years"), ("120", "10 years")]),
    "tidy_add_min": ("10", [("0", "Off"), ("3", "3 messages"), ("5", "5 messages"), ("10", "10 messages"),
                            ("15", "15 messages"), ("20", "20 messages"), ("30", "30 messages"),
                            ("50", "50 messages")]),
    # The daily run erases skipped messages this many days after their day ("0": never).
    # Only past ones: a skipped message still to come remembers you skipped it.
    # Suggestions from the local model (improve.py). What Personalize may tell it: "all" (family,
    # how you met, their about line, a reminder, a recent call or event), "basic" (family and how
    # you met only) or "off". match_style: show it a few messages you've sent (improve.style_examples).
    # reword_drafts: also reword default drafts as they're made (before,
    # always on with CRM_OLLAMA_MODEL set).
    "personalize": ("all", [("all", "Everything it may use"), ("basic", "Only family and how you met"),
                            ("off", "Off")]),
    "match_style": ("off", [("off", "Off"), ("on", "On: show it a few messages you've sent")]),
    "reword_drafts": ("off", [("off", "Off: ask with Improve"), ("on", "On: reword default drafts as they're made")]),
    # WhatsApp nudges (nudges.py): a text to you when a WhatsApp message is due, at its time
    # in their time zone; late at night for you, then anyway or the evening before (21:00).
    "whatsapp_nudges": ("on", [("on", "On: text me when it's time"), ("off", "Off: only in the daily digest")]),
    "nudge_night": ("send", [("send", "Text me anyway"), ("before", "Text me the evening before, at 9 PM")]),
    "erase_skipped_days": ("30", [("0", "Never"), ("7", "1 week"), ("30", "30 days"), ("90", "90 days"),
                                  ("365", "1 year")]),
}
TIME_KEY, TIME_DEFAULT = "daily_run_time", "09:05"
KEYS = (*CHOICES, TIME_KEY)


def parse_run_time(text: str) -> str:
    """"9:05", "09:05", "8:30am", "7 AM" -> "HH:MM", between 6:00 and 12:00."""
    m = re.fullmatch(r"\s*(\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)?\s*", str(text), re.IGNORECASE)
    if not m:
        raise UserError(f"Daily run time must look like 9:05 or 8:30 AM, not {text!r}")
    hour, minute = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3):
        if not 1 <= hour <= 12:
            raise UserError(f"{text!r} isn't a time")
        hour = hour % 12 + (12 if m.group(3).lower().startswith("p") else 0)
    if hour > 23 or minute > 59:
        raise UserError(f"{text!r} isn't a time")
    if not EARLIEST_RUN <= time(hour, minute) <= LATEST_RUN:
        raise UserError("The daily run can be from 6:00 AM to 12:00 noon: it's also when the day's "
                        "messages go out")
    return f"{hour:02d}:{minute:02d}"


def check(key: str, value) -> str:
    """The value to store for `key`, or a UserError saying what's allowed."""
    if key == TIME_KEY:
        return parse_run_time(value)
    if key not in CHOICES:
        raise UserError(f"No setting {key!r}. Settings: {', '.join(KEYS)}")
    value = str(value).strip().lower()
    allowed = [v for v, _ in CHOICES[key][1]]
    if key == "page_size" and value == "all":
        value = "0"
    if value not in allowed:
        raise UserError(f"{key} must be one of: {', '.join(allowed)}")
    return value


def defaults() -> dict[str, str]:
    return {**{k: d for k, (d, _) in CHOICES.items()}, TIME_KEY: TIME_DEFAULT}


def load(conn) -> dict[str, str]:
    """Every setting: what you chose, else the default. A stored value that's no longer
    allowed (an older version's choice) falls back to the default."""
    out = defaults()
    for key, value in conn.execute("SELECT key, value FROM preferences"):
        try:
            out[key] = check(key, value)
        except UserError:
            pass
    return out


def save(conn, changes: dict) -> dict[str, str]:
    """Check every change first (nothing is saved if one is wrong), then store them."""
    clean = {key: check(key, value) for key, value in changes.items()}
    for key, value in clean.items():
        conn.execute("""INSERT INTO preferences (key, value) VALUES (?, ?)
                        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = datetime('now')""",
                     (key, value))
    conn.commit()
    return load(conn)


def reset(conn, keys=None) -> dict[str, str]:
    """Back to the default: the given settings, or all of them."""
    for key in keys or KEYS:
        if key not in KEYS:
            raise UserError(f"No setting {key!r}. Settings: {', '.join(KEYS)}")
        conn.execute("DELETE FROM preferences WHERE key = ?", (key,))
    conn.commit()
    return load(conn)


def describe_time(hhmm: str) -> str:
    """"07:30" -> "7:30 AM"."""
    hour, minute = map(int, hhmm.split(":"))
    return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"


# ---------- the scheduled daily run ----------

def run_due(conn, now: datetime) -> bool:
    """Whether the scheduled daily run should start now: it's at or past your daily run
    time and it hasn't started today. If so, today is claimed first (so two checks at once
    can't both run it)."""
    at = load(conn)[TIME_KEY]
    if now.strftime("%H:%M") < at:
        return False
    claimed = conn.execute("INSERT OR IGNORE INTO daily_runs (day) VALUES (?)",
                           (now.date().isoformat(),)).rowcount
    conn.commit()
    return bool(claimed)


def last_scheduled_run(conn) -> str | None:
    row = conn.execute("SELECT MAX(started_at) FROM daily_runs").fetchone()
    return row[0] if row else None


def clock(conn, hhmm: str) -> str:
    """ "18:00" the way Settings says: "6:00 PM" or "18:00"."""
    h, m = map(int, hhmm.split(":"))
    if load(conn)["time_format"] == "24h":
        return f"{h:02d}:{m:02d}"
    return f"{h % 12 or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"
