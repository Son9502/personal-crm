"""Events: a party, a dinner, a wedding. Where and when, who's going or who was there,
and who you met there.

An event has a name, a day, and optionally a start and end time, a place and notes. The
people at it are contacts (people, not group chats), each marked "met there" when that's
where you met them (for a future one: you'll be meeting them there), with an optional
line about them ("talked about her new job"). Being at a past event with someone counts
as being in touch (reach-out reminders, tidy-up); events show on their timeline and the
calendar.

A message after: an event can have a message for everyone there ("So good to see you at
{event}, {first}!"). The day after it, planning (the daily run) drafts it for each person
there who doesn't have one yet; drafts are approved like any other. Taking someone off,
or the message away, drops their drafts that haven't gone out.
"""

from __future__ import annotations

import re
import string
from datetime import date, timedelta

from . import drafts, manage, notes
from .errors import UserError

PLACEHOLDERS = ("first", "last", "name", "event")
DEFAULT_FOLLOW_UP = "So good to see you at {event}, {first}!"
_UNSENT = ("draft", "approved", "failed")


def _text(value: str | None, what: str, most: int, required: bool = False, keep_lines: bool = False) -> str | None:
    text = (value or "").strip() if keep_lines else " ".join((value or "").split())
    if not text:
        if required:
            raise UserError(f"{what} can't be empty")
        return None
    if len(text) > most:
        raise UserError(f"{what} is too long ({most} characters at most)")
    return text


def parse_time(text: str | None) -> str | None:
    """"7pm", "7:30 PM", "19:30", "noon", "midnight" -> "HH:MM"; "" or None -> None."""
    t = (text or "").strip().lower().replace(".", "")
    if not t:
        return None
    if t in ("midnight", "noon"):
        return "00:00" if t == "midnight" else "12:00"
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", t)
    if not m:
        raise UserError(f"A time looks like 7pm, 7:30 PM or 19:30, not {text!r}")
    hour, minute = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3):
        if not 1 <= hour <= 12:
            raise UserError(f"{text!r} isn't a time")
        hour = hour % 12 + (12 if m.group(3) == "pm" else 0)
    if hour > 23 or minute > 59:
        raise UserError(f"{text!r} isn't a time")
    return f"{hour:02d}:{minute:02d}"


def check_follow_up(text: str) -> None:
    try:
        fields = [f for _, f, _, _ in string.Formatter().parse(text) if f is not None]
    except ValueError:
        raise UserError("Unmatched { or } in the message: write {{ or }} for a literal brace") from None
    unknown = sorted({f for f in fields if f not in PLACEHOLDERS})
    if unknown:
        raise UserError(f"Unknown placeholder {{{unknown[0]}}}. Available: "
                        + " ".join(f"{{{p}}}" for p in PLACEHOLDERS))


def fill_follow_up(template: str, contact, event) -> str:
    return template.format(first=drafts.first_name(contact), last=drafts._last(contact),
                           name=contact["name"], event=event["name"])


def _follow_up(text: str | None) -> str | None:
    body = _text(text, "The message", 1000, keep_lines=True)
    if body:
        check_follow_up(body)
    return body


def _row(conn, event_id: int):
    row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    if row is None:
        raise UserError(f"No event #{event_id}")
    return row


def _people_ids(conn, contact_ids) -> list[int]:
    ids = list(dict.fromkeys(int(i) for i in contact_ids))
    for cid in ids:
        if manage.get_contact(conn, cid)["kind"] != "person":
            raise UserError("Events are for people, not group chats")
    return ids


def _times(starts: str | None, ends: str | None) -> tuple[str | None, str | None]:
    if ends and not starts:
        raise UserError("Give a start time with the end time")
    return starts, ends


def add(conn, name: str, day, today: date, *, place: str | None = None, notes_text: str | None = None,
        people=(), met=(), starts_at: str | None = None, ends_at: str | None = None,
        follow_up: str | None = None, calendar_uid: str | None = None) -> int:
    """A new event. day: YYYY-MM-DD, today or yesterday (later days are fine: a party
    coming up). people: who's going or was there; met: those of them you met there.
    starts_at / ends_at: "7pm", "19:30"…; follow_up: the message after it."""
    on = notes.parse_day(day, today)
    seen, new = _people_ids(conn, people), _people_ids(conn, met)
    starts, ends = _times(parse_time(starts_at), parse_time(ends_at))
    eid = conn.execute(
        """INSERT INTO events (name, day, place, notes, starts_at, ends_at, follow_up, calendar_uid)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (_text(name, "The name", 200, True), on.isoformat(), _text(place, "The place", 200),
         _text(notes_text, "Notes", 4000, keep_lines=True), starts, ends, _follow_up(follow_up),
         calendar_uid)).lastrowid
    for cid in dict.fromkeys(seen + new):
        conn.execute("INSERT INTO event_people (event_id, contact_id, met) VALUES (?, ?, ?)",
                     (eid, cid, 1 if cid in new else 0))
    conn.commit()
    return eid


def get(conn, event_id: int, today: date | None = None) -> dict:
    """The event with its people ([{id, name, met, note, is_me, outbox_id, status}] by
    name; outbox_id / status: their message after it, if drafted). upcoming: it's after
    today."""
    out = dict(_row(conn, event_id))
    out["upcoming"] = out["day"] > (today or date.today()).isoformat()
    out["people"] = [dict(r) for r in conn.execute(
        """SELECT c.id, c.name, ep.met, ep.note, COALESCE(c.is_me, 0) AS is_me,
                  x.id AS outbox_id, x.status
           FROM event_people ep JOIN contacts c ON c.id = ep.contact_id
           LEFT JOIN outbox x ON x.id = (SELECT MAX(id) FROM outbox
                                         WHERE event_id = ep.event_id AND contact_id = c.id)
           WHERE ep.event_id = ? ORDER BY c.name COLLATE NOCASE""", (event_id,))]
    out["follow_up_on"] = follow_up_day(out["day"], today or date.today())
    return out


_KEEP = object()


def edit(conn, event_id: int, today: date, *, name: str | None = None, day=None,
         place: str | None = None, notes_text: str | None = None, starts_at=_KEEP, ends_at=_KEEP,
         follow_up: str | None = None) -> None:
    """Change what's given. An empty place, notes, time or message clears it; clearing
    the message drops its drafts that haven't gone out."""
    row = _row(conn, event_id)
    times_given = starts_at is not _KEEP or ends_at is not _KEEP
    if all(v is None for v in (name, day, place, notes_text, follow_up)) and not times_given:
        raise UserError("Nothing to change")
    if name is not None:
        conn.execute("UPDATE events SET name = ? WHERE id = ?", (_text(name, "The name", 200, True), event_id))
    if day is not None:
        conn.execute("UPDATE events SET day = ? WHERE id = ?", (notes.parse_day(day, today).isoformat(), event_id))
    if place is not None:
        conn.execute("UPDATE events SET place = ? WHERE id = ?", (_text(place, "The place", 200), event_id))
    if notes_text is not None:
        conn.execute("UPDATE events SET notes = ? WHERE id = ?",
                     (_text(notes_text, "Notes", 4000, keep_lines=True), event_id))
    if times_given:
        starts = parse_time(starts_at) if starts_at is not _KEEP else row["starts_at"]
        ends = parse_time(ends_at) if ends_at is not _KEEP else row["ends_at"]
        if starts_at is not _KEEP and not starts and ends_at is _KEEP:
            ends = None                    # clearing the start clears the end
        starts, ends = _times(starts, ends)
        conn.execute("UPDATE events SET starts_at = ?, ends_at = ? WHERE id = ?", (starts, ends, event_id))
    if follow_up is not None:
        body = _follow_up(follow_up)
        conn.execute("UPDATE events SET follow_up = ? WHERE id = ?", (body, event_id))
        if body is None:
            _drop_unsent(conn, event_id)
    conn.commit()


def _drop_unsent(conn, event_id: int, contact_ids=None) -> int:
    sql = f"DELETE FROM outbox WHERE event_id = ? AND status IN ({','.join('?' * len(_UNSENT))})"
    params: list = [event_id, *_UNSENT]
    if contact_ids is not None:
        sql += f" AND contact_id IN ({','.join('?' * len(contact_ids))})"
        params += list(contact_ids)
    return conn.execute(sql, params).rowcount


def remove(conn, event_id: int) -> None:
    """Delete it, and its messages after that haven't gone out (sent ones stay)."""
    _row(conn, event_id)
    _drop_unsent(conn, event_id)
    conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
    conn.commit()


FACES = 4   # a few faces on each event in the list


def list_events(conn, search: str | None = None, today: date | None = None) -> list[dict]:
    """Every event, newest first, with how many were there and how many you met, and faces:
    a few of them ({id, name, photo_id}; people you met there and with photos first).
    search: words in the name, place, notes or a person's name."""
    today_s = (today or date.today()).isoformat()
    rows = [dict(r) for r in conn.execute(
        """SELECT e.id, e.name, e.day, e.starts_at, e.ends_at, e.place, e.notes, e.calendar_uid,
                  e.follow_up IS NOT NULL AS has_follow_up,
                  COUNT(ep.contact_id) AS people, COALESCE(SUM(ep.met), 0) AS met,
                  GROUP_CONCAT(c.name, '|') AS names
           FROM events e LEFT JOIN event_people ep ON ep.event_id = e.id
           LEFT JOIN contacts c ON c.id = ep.contact_id
           GROUP BY e.id ORDER BY e.day DESC, COALESCE(e.starts_at, '') DESC, e.id DESC""")]
    faces: dict[int, list[dict]] = {}
    for p in conn.execute(
            """SELECT ep.event_id, c.id, c.name, c.photo_id FROM event_people ep JOIN contacts c ON c.id = ep.contact_id
               ORDER BY ep.met DESC, c.photo_id IS NULL, c.name COLLATE NOCASE"""):
        faces.setdefault(p["event_id"], []).append({"id": p["id"], "name": p["name"], "photo_id": p["photo_id"]})
    for r in rows:
        r["faces"] = faces.get(r["id"], [])[:FACES]
        r["names"] = sorted((r["names"] or "").split("|") if r["names"] else [], key=str.lower)
        r["upcoming"] = r["day"] > today_s
        r["has_follow_up"] = bool(r["has_follow_up"])
    words = (search or "").lower().split()
    if words:
        rows = [r for r in rows if all(
            w in " ".join([r["name"], r["place"] or "", r["notes"] or "", *r["names"]]).lower() for w in words)]
    return rows


def add_people(conn, event_id: int, contact_ids, *, met: bool = False) -> int:
    """Add people (those already there stay as they are); returns how many were new."""
    _row(conn, event_id)
    added = 0
    for cid in _people_ids(conn, contact_ids):
        added += conn.execute("INSERT OR IGNORE INTO event_people (event_id, contact_id, met) VALUES (?, ?, ?)",
                              (event_id, cid, 1 if met else 0)).rowcount
    conn.commit()
    return added


def remove_people(conn, event_id: int, contact_ids) -> int:
    """Take people off; their messages after it that haven't gone out are dropped."""
    _row(conn, event_id)
    ids = list(dict.fromkeys(int(i) for i in contact_ids))
    gone = 0
    for cid in ids:
        gone += conn.execute("DELETE FROM event_people WHERE event_id = ? AND contact_id = ?",
                             (event_id, cid)).rowcount
    if ids:
        _drop_unsent(conn, event_id, ids)
    conn.commit()
    return gone


def set_person(conn, event_id: int, contact_id: int, *, met: bool | None = None,
               note: str | None = None) -> None:
    """Met there or not, and the line about them (empty clears it)."""
    _row(conn, event_id)
    if not conn.execute("SELECT 1 FROM event_people WHERE event_id = ? AND contact_id = ?",
                        (event_id, contact_id)).fetchone():
        raise UserError(f"Contact #{contact_id} isn't at event #{event_id}")
    if met is None and note is None:
        raise UserError("Nothing to change")
    if met is not None:
        conn.execute("UPDATE event_people SET met = ? WHERE event_id = ? AND contact_id = ?",
                     (1 if met else 0, event_id, contact_id))
    if note is not None:
        conn.execute("UPDATE event_people SET note = ? WHERE event_id = ? AND contact_id = ?",
                     (_text(note, "The note", 500), event_id, contact_id))
    conn.commit()


def for_contact(conn, contact_id: int) -> list[dict]:
    """The events someone was at (or is going to), newest first."""
    manage.get_contact(conn, contact_id)
    return [dict(r) for r in conn.execute(
        """SELECT e.id, e.name, e.day, e.starts_at, e.place, ep.met, ep.note,
                  (SELECT COUNT(*) FROM event_people o WHERE o.event_id = e.id) - 1 AS others
           FROM event_people ep JOIN events e ON e.id = ep.event_id
           WHERE ep.contact_id = ? ORDER BY e.day DESC, e.id DESC""", (contact_id,))]


def between(conn, start: date, end: date) -> list[dict]:
    """Events from start to end, for the calendar."""
    return [dict(r) for r in conn.execute(
        """SELECT e.id, e.name, e.day, e.starts_at, e.ends_at, e.place, COUNT(ep.contact_id) AS people
           FROM events e LEFT JOIN event_people ep ON ep.event_id = e.id
           WHERE e.day BETWEEN ? AND ? GROUP BY e.id""", (start.isoformat(), end.isoformat()))]


# ---------- the message after ----------

def follow_up_day(day: str, today: date) -> str:
    """When the message after an event on `day` goes: the day after, or today if that's passed."""
    return max(date.fromisoformat(day) + timedelta(days=1), today).isoformat()


def plan_follow_ups(conn, today: date, event_id: int | None = None) -> list[int]:
    """Draft the message after each event that's over (or just this one), for everyone
    there who doesn't have one yet (not you, not archived). Returns the new outbox ids."""
    created = []
    only = "" if event_id is None else f" AND e.id = {int(event_id)}"
    rows = conn.execute(
        """SELECT e.id AS event_id, e.name AS event_name, e.day, e.follow_up, c.*
           FROM events e JOIN event_people ep ON ep.event_id = e.id
           JOIN contacts c ON c.id = ep.contact_id
           WHERE e.follow_up IS NOT NULL AND e.day < ? AND c.archived_at IS NULL AND c.is_me IS NOT 1
             AND NOT EXISTS (SELECT 1 FROM outbox x WHERE x.event_id = e.id AND x.contact_id = c.id)"""
        + only + " ORDER BY e.day, c.name", (today.isoformat(),)).fetchall()
    for r in rows:
        body = fill_follow_up(r["follow_up"], r, {"name": r["event_name"]})
        cur = conn.execute(
            "INSERT INTO outbox (contact_id, send_on, body, label, event_id) VALUES (?, ?, ?, ?, ?)",
            (r["id"], follow_up_day(r["day"], today), body, f"After {r['event_name']}", r["event_id"]))
        created.append(cur.lastrowid)
    conn.commit()
    return created
