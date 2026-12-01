"""Dated notes per contact ("Started a new job"), and touches: a call, a catch-up in
person, or anything else Messages can't see. Together they're the contact's timeline.
A touch counts as being in touch for reach-out reminders (reminders.due).
"""

from __future__ import annotations

from datetime import date, timedelta

from . import manage
from .errors import UserError

TOUCH_KINDS = ("call", "in-person", "other")
TOUCH_WORDS = {"call": "Call", "in-person": "In person", "other": "In touch"}


def parse_day(value: str | date | None, today: date) -> date:
    """A day: YYYY-MM-DD, today, yesterday or tomorrow; None means today."""
    if value is None or value == "":
        return today
    if isinstance(value, date):
        return value
    word = value.strip().lower()
    if word in ("today", "yesterday", "tomorrow"):
        return today + timedelta(days={"today": 0, "yesterday": -1, "tomorrow": 1}[word])
    try:
        return date.fromisoformat(word)
    except ValueError:
        raise UserError(f"Not a date: {value!r} (use YYYY-MM-DD, today or yesterday)") from None


def _body(text: str | None, what: str = "Note") -> str:
    text = (text or "").strip()
    if not text:
        raise UserError(f"{what} can't be empty")
    if len(text) > 2000:
        raise UserError(f"{what} is too long (2000 characters at most)")
    return text


# ---------- notes ----------

def add_note(conn, contact_id: int, body: str, today: date, day=None) -> int:
    manage.get_contact(conn, contact_id)
    when = parse_day(day, today)
    if when > today:
        raise UserError("A note can't be dated in the future: use a reminder for that")
    new_id = conn.execute("INSERT INTO contact_notes (contact_id, day, body) VALUES (?, ?, ?)",
                          (contact_id, when.isoformat(), _body(body))).lastrowid
    conn.commit()
    return new_id


def get_note(conn, note_id: int):
    row = conn.execute("SELECT * FROM contact_notes WHERE id = ?", (note_id,)).fetchone()
    if row is None:
        raise UserError(f"No note #{note_id}")
    return row


def edit_note(conn, note_id: int, today: date, *, body: str | None = None, day=None) -> None:
    get_note(conn, note_id)
    updates = {}
    if body is not None:
        updates["body"] = _body(body)
    if day is not None:
        when = parse_day(day, today)
        if when > today:
            raise UserError("A note can't be dated in the future: use a reminder for that")
        updates["day"] = when.isoformat()
    if not updates:
        raise UserError("Nothing to change")
    sets = ", ".join(f"{k} = ?" for k in updates)
    conn.execute(f"UPDATE contact_notes SET {sets} WHERE id = ?", (*updates.values(), note_id))
    conn.commit()


def remove_note(conn, note_id: int) -> None:
    get_note(conn, note_id)
    conn.execute("DELETE FROM contact_notes WHERE id = ?", (note_id,))
    conn.commit()


def latest_notes(conn) -> dict[int, dict]:
    """Each contact's most recent note: {contact_id: {id, day, body}}."""
    out: dict[int, dict] = {}
    for r in conn.execute("SELECT id, contact_id, day, body FROM contact_notes "
                          "ORDER BY day DESC, id DESC"):
        out.setdefault(r["contact_id"], {"id": r["id"], "day": r["day"], "body": r["body"]})
    return out


# ---------- touches ----------

def add_touch(conn, contact_id: int, today: date, kind: str = "other", day=None,
              note: str | None = None) -> int:
    manage.get_contact(conn, contact_id)
    if kind not in TOUCH_KINDS:
        raise UserError(f"Kind must be one of {', '.join(TOUCH_KINDS)}")
    when = parse_day(day, today)
    if when > today:
        raise UserError("That day hasn't happened yet")
    note = note.strip() if note and note.strip() else None
    new_id = conn.execute(
        "INSERT INTO contact_touches (contact_id, day, kind, note) VALUES (?, ?, ?, ?)",
        (contact_id, when.isoformat(), kind, _body(note, "Note") if note else None)).lastrowid
    conn.commit()
    return new_id


def remove_touch(conn, touch_id: int) -> None:
    if conn.execute("DELETE FROM contact_touches WHERE id = ?", (touch_id,)).rowcount == 0:
        raise UserError(f"No call or catch-up #{touch_id}")
    conn.commit()


def last_touches(conn) -> dict[int, str]:
    """{contact_id: YYYY-MM-DD of the latest touch}."""
    return {r[0]: r[1] for r in conn.execute(
        "SELECT contact_id, MAX(day) FROM contact_touches GROUP BY contact_id")}


# ---------- timeline ----------

def timeline(conn, contact_id: int, limit: int = 100) -> list[dict]:
    """Notes and touches, newest first: {type: note|touch, id, day, body, kind}."""
    manage.get_contact(conn, contact_id)
    rows = [{"type": "note", "id": r["id"], "day": r["day"], "body": r["body"], "kind": None,
             "created_at": r["created_at"]}
            for r in conn.execute("SELECT * FROM contact_notes WHERE contact_id = ?", (contact_id,))]
    rows += [{"type": "touch", "id": r["id"], "day": r["day"], "body": r["note"], "kind": r["kind"],
              "created_at": r["created_at"]}
             for r in conn.execute("SELECT * FROM contact_touches WHERE contact_id = ?", (contact_id,))]
    rows.sort(key=lambda r: (r["day"], r["created_at"]), reverse=True)
    return rows[:limit]
