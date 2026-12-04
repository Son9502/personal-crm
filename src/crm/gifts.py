"""Gift ideas per person, and a nudge in the daily digest before their birthday.

Jot an idea down whenever it comes up ("the new Le Guin book"); mark it given when you've
given it (it stays, so you don't give it twice). Two weeks before someone's birthday, and
again one week before, the digest lists their ideas that aren't given yet. Each nudge
shows once; people with no ideas get none.
"""

from __future__ import annotations

from datetime import date

from . import manage, occasions
from .errors import UserError

STAGES = (14, 7)   # days before the birthday


def _body(text: str) -> str:
    body = " ".join((text or "").split())
    if not body:
        raise UserError("The gift idea is empty")
    if len(body) > 500:
        raise UserError("Keep a gift idea under 500 characters")
    return body


def get(conn, gift_id: int):
    row = conn.execute("SELECT g.*, c.name FROM gift_ideas g JOIN contacts c ON c.id = g.contact_id "
                       "WHERE g.id = ?", (gift_id,)).fetchone()
    if row is None:
        raise UserError(f"No gift idea #{gift_id}")
    return row


def add(conn, contact_id: int, text: str) -> int:
    c = manage.get_contact(conn, contact_id)
    if c["kind"] != "person":
        raise UserError("Gift ideas are for people, not group chats")
    new_id = conn.execute("INSERT INTO gift_ideas (contact_id, body) VALUES (?, ?)",
                          (contact_id, _body(text))).lastrowid
    conn.commit()
    return new_id


def edit(conn, gift_id: int, *, text: str | None = None, given_on: date | None = None,
         given: bool | None = None) -> None:
    """Change the text, or mark it given (on given_on, default today) / not given."""
    get(conn, gift_id)
    if text is None and given is None:
        raise UserError("Nothing to change")
    if text is not None:
        conn.execute("UPDATE gift_ideas SET body = ? WHERE id = ?", (_body(text), gift_id))
    if given is not None:
        conn.execute("UPDATE gift_ideas SET given_on = ? WHERE id = ?",
                     ((given_on or date.today()).isoformat() if given else None, gift_id))
    conn.commit()


def remove(conn, gift_id: int) -> None:
    get(conn, gift_id)
    conn.execute("DELETE FROM gift_ideas WHERE id = ?", (gift_id,))
    conn.commit()


def list_for(conn, contact_id: int) -> list[dict]:
    """Ideas not given yet (oldest first), then given ones (most recent first)."""
    manage.get_contact(conn, contact_id)
    rows = [dict(r) for r in conn.execute("SELECT * FROM gift_ideas WHERE contact_id = ?", (contact_id,))]
    open_ = sorted((r for r in rows if not r["given_on"]), key=lambda r: r["id"])
    given = sorted((r for r in rows if r["given_on"]), key=lambda r: (r["given_on"], r["id"]), reverse=True)
    return open_ + given


def open_counts(conn) -> dict[int, int]:
    return dict(conn.execute("SELECT contact_id, COUNT(*) FROM gift_ideas WHERE given_on IS NULL "
                             "GROUP BY contact_id").fetchall())


def coming_up(conn, today: date) -> list[dict]:
    """People with ideas not given yet whose birthday is within two weeks, soonest first:
    {contact_id, name, birthday_on, days, ideas, stage}. stage is the nudge due now (14 or
    7) or None if it already went out."""
    ideas: dict[int, list[str]] = {}
    for r in conn.execute("SELECT contact_id, body FROM gift_ideas WHERE given_on IS NULL ORDER BY id"):
        ideas.setdefault(r["contact_id"], []).append(r["body"])
    if not ideas:
        return []
    sent = set(conn.execute("SELECT contact_id, birthday_on, stage FROM gift_nudges").fetchall())
    sent = {(a, b, c) for a, b, c in sent}
    out = []
    for r in conn.execute("""SELECT o.contact_id, o.month, o.day, c.name FROM occasions o
                             JOIN contacts c ON c.id = o.contact_id
                             WHERE o.kind = 'birthday' AND c.archived_at IS NULL"""):
        if r["contact_id"] not in ideas:
            continue
        when = occasions.next_occurrence(r["month"], r["day"], today)
        days = (when - today).days
        if days > STAGES[0]:
            continue
        due = [s for s in STAGES if days <= s and (r["contact_id"], when.isoformat(), s) not in sent]
        out.append({"contact_id": r["contact_id"], "name": r["name"], "birthday_on": when.isoformat(),
                    "days": days, "ideas": ideas[r["contact_id"]], "stage": min(due) if due else None})
    return sorted(out, key=lambda e: (e["days"], e["name"].lower()))


def _when(days: int, on: date) -> str:
    if days == 0:
        return "is today"
    if days == 1:
        return "is tomorrow"
    return f"is in {days} days ({on:%a} {on:%b} {on.day})"


def digest(conn, today: date, *, record: bool = True) -> str:
    """The digest's Gift ideas section ("" when no nudge is due). record: remember the
    nudges shown so each goes out once."""
    due = [e for e in coming_up(conn, today) if e["stage"] is not None]
    if not due:
        return ""
    lines = ["Gift ideas:"]
    for e in due:
        on = date.fromisoformat(e["birthday_on"])
        lines.append(f"- {e['name']}'s birthday {_when(e['days'], on)}: " + "; ".join(e["ideas"]))
        if record:   # this stage and any earlier one it covers
            conn.executemany("INSERT OR IGNORE INTO gift_nudges (contact_id, birthday_on, stage) VALUES (?, ?, ?)",
                             [(e["contact_id"], e["birthday_on"], s) for s in STAGES if s >= e["stage"]])
    if record:
        conn.commit()
    return "\n".join(lines)
