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


def recent_notes(conn, search: str | None = None, limit: int = 20) -> dict:
    """Notes across everyone, newest first: {total, rows: [{id, contact_id, name, day,
    body}]}. search keeps notes whose text or person's name has every word in it."""
    where, params = [], []
    for word in (search or "").split():
        like = "%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where.append("(n.body LIKE ? ESCAPE '\\' OR c.name LIKE ? ESCAPE '\\' "
                     "OR COALESCE(c.nickname, '') LIKE ? ESCAPE '\\')")
        params += [like, like, like]
    sql = ("FROM contact_notes n JOIN contacts c ON c.id = n.contact_id"
           + (" WHERE " + " AND ".join(where) if where else ""))
    total = conn.execute(f"SELECT COUNT(*) {sql}", params).fetchone()[0]
    rows = conn.execute(f"SELECT n.id, n.contact_id, c.name, n.day, n.body {sql} "
                        "ORDER BY n.day DESC, n.id DESC LIMIT ?", (*params, max(1, limit))).fetchall()
    return {"total": total, "rows": [dict(r) for r in rows]}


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


def last_touches(conn, today: date | None = None) -> dict[int, str]:
    """{contact_id: YYYY-MM-DD of the latest touch}. With today: being at an event together
    (up to today) counts too."""
    out = {r[0]: r[1] for r in conn.execute(
        "SELECT contact_id, MAX(day) FROM contact_touches GROUP BY contact_id")}
    if today is not None:
        for cid, day in conn.execute(
                """SELECT ep.contact_id, MAX(e.day) FROM event_people ep JOIN events e ON e.id = ep.event_id
                   WHERE e.day <= ? GROUP BY ep.contact_id""", (today.isoformat(),)):
            if day > out.get(cid, ""):
                out[cid] = day
    return out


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
