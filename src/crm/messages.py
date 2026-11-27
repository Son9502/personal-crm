"""Messages written ahead of time for holidays, and which one each person gets.

For a holiday, the first match wins:
1. personal - a message written for this contact (or the occasion's own --template)
2. tag      - a message for one of their tags. If several of their tags have one: the
              tag picked with `crm message choose`, else the alphabetically first, and
              the draft is flagged so you can pick
3. pool     - picked at random from the holiday's general messages
4. default  - the built-in template (the only text the optional AI rewording touches)

At each level a message for that specific year wins over an every-year one. Messages
are reused every year; editing one changes future drafts, not existing ones (`crm
redraft` updates those).
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date

from . import drafts, manage, tags
from .config import Settings
from .errors import UserError

SCOPES = ("personal", "tag", "pool")
PENDING = ("draft", "approved", "failed")
ID_HINT = "<id>"  # replaced with the outbox id when a note is shown


@dataclass
class Choice:
    source: str             # personal / tag / pool / default
    template: str
    message_id: int | None = None
    note: str | None = None


def _best(rows, year: int):
    """A message for this year if there is one, else the every-year one."""
    return next((r for r in rows if r["year"] == year), None) or next(
        (r for r in rows if r["year"] is None), None)


def _join(*notes) -> str | None:
    return "; ".join(n for n in notes if n) or None


def resolve(conn, occasion, year: int, rng=random) -> Choice:
    """Which text a holiday occasion gets in `year`. `occasion` needs contact_id,
    holiday_id and template."""
    if occasion["holiday_id"] is None:  # birthdays etc.: own template, else default
        if occasion["template"]:
            return Choice("personal", occasion["template"])
        return Choice("default", drafts.DEFAULT_TEMPLATES[occasion["kind"]])

    cid, hid = occasion["contact_id"], occasion["holiday_id"]
    rows = conn.execute(
        """SELECT m.*, t.name AS tag FROM messages m LEFT JOIN tags t ON t.id = m.tag_id
           WHERE m.holiday_id = ? AND (m.year IS NULL OR m.year = ?)
             AND (m.scope = 'pool'
                  OR (m.scope = 'personal' AND m.contact_id = ?)
                  OR (m.scope = 'tag' AND m.tag_id IN
                        (SELECT tag_id FROM contact_tags WHERE contact_id = ?)))
           ORDER BY m.id""",
        (hid, year, cid, cid),
    ).fetchall()

    personal = _best([r for r in rows if r["scope"] == "personal"], year)
    if personal:
        return Choice("personal", personal["body"], personal["id"])
    if occasion["template"]:
        return Choice("personal", occasion["template"])

    wants = conn.execute("SELECT wants_personal FROM contacts WHERE id = ?", (cid,)).fetchone()[0]
    missing = ("wants a personal message, but none is written: crm message add "
               f"\"{occasion['label']}\" \"...\" --contact {cid}, then crm redraft {ID_HINT}"
               ) if wants else None

    by_tag: dict[str, list] = {}
    for r in rows:
        if r["scope"] == "tag":
            by_tag.setdefault(r["tag"], []).append(r)
    if by_tag:
        names = sorted(by_tag, key=str.lower)
        chosen = conn.execute(
            """SELECT t.name FROM tag_choices c JOIN tags t ON t.id = c.tag_id
               WHERE c.contact_id = ? AND c.holiday_id = ?""",
            (cid, hid),
        ).fetchone()
        tie = None
        if chosen and chosen[0] in by_tag:
            pick = chosen[0]
        else:
            pick = names[0]
            if len(names) > 1:
                tie = (f"several tags have a message ({', '.join(names)}); used {pick}. "
                       f"To switch: crm message choose {ID_HINT} <tag>")
        m = _best(by_tag[pick], year)
        return Choice("tag", m["body"], m["id"], _join(missing, tie))

    pool = [r for r in rows if r["scope"] == "pool"]
    if pool:
        m = rng.choice(pool)
        return Choice("pool", m["body"], m["id"], missing)
    return Choice("default", drafts.DEFAULT_TEMPLATES["holiday"], None, missing)


def compose(conn, occasion, when, settings: Settings, rng=random) -> tuple[Choice, str]:
    """The Choice and the finished text for an occasion on date `when`."""
    choice = resolve(conn, occasion, when.year, rng)
    contact = {"name": occasion["name"], "kind": occasion["contact_kind"],
               "notes": occasion["notes"], "nickname": occasion["nickname"]}
    body = drafts.fill(choice.template, contact, occasion, when)
    if choice.source == "default":
        body = drafts.polish_with_llm(body, contact, occasion, settings)
    return choice, body


OCCASION_SQL = """SELECT o.*, c.name, c.nickname, c.kind AS contact_kind, c.notes, h.greeting
                  FROM occasions o JOIN contacts c ON c.id = o.contact_id
                  LEFT JOIN holidays h ON h.id = o.holiday_id"""


# ---------- redraft ----------

def redraft(conn, outbox_id: int, settings: Settings, rng=random) -> str:
    """Re-pick and re-write an unsent message (back to draft). Returns the new text."""
    msg = conn.execute("SELECT * FROM outbox WHERE id = ?", (outbox_id,)).fetchone()
    if msg is None:
        raise UserError(f"No message #{outbox_id}")
    if msg["status"] not in PENDING:
        raise UserError(f"#{outbox_id} is {msg['status']}; only unsent messages can be redrafted")
    occasion = conn.execute(OCCASION_SQL + " WHERE o.id = ?", (msg["occasion_id"],)).fetchone()
    if occasion is None:
        raise UserError(f"#{outbox_id}'s occasion was removed")
    choice, body = compose(conn, occasion, date.fromisoformat(msg["send_on"]), settings, rng)
    conn.execute(
        """UPDATE outbox SET body = ?, source = ?, message_id = ?, note = ?, status = 'draft',
             error = NULL, updated_at = datetime('now') WHERE id = ?""",
        (body, choice.source, choice.message_id, choice.note, outbox_id),
    )
    conn.commit()
    return body


def stale_drafts(conn, holiday_id: int) -> list[int]:
    """Unsent messages for a holiday that would get different text if redrafted now
    (a pool message only counts if it's no longer in the pool)."""
    rows = conn.execute(
        f"""SELECT x.id, x.send_on, x.source, x.message_id, o.contact_id, o.holiday_id,
                   o.template, o.kind, o.label
            FROM outbox x JOIN occasions o ON o.id = x.occasion_id
            WHERE o.holiday_id = ? AND x.status IN ({",".join("?" * len(PENDING))})
            ORDER BY x.id""",
        (holiday_id, *PENDING),
    ).fetchall()
    stale = []
    for r in rows:
        year = date.fromisoformat(r["send_on"]).year
        if r["source"] == "pool":
            still = conn.execute("SELECT 1 FROM messages WHERE id = ?", (r["message_id"],)).fetchone()
            new = resolve(conn, r, year, random.Random(0))
            if new.source != "pool" or not still:
                stale.append(r["id"])
            continue
        new = resolve(conn, r, year)
        if (new.source, new.message_id) != (r["source"], r["message_id"]):
            stale.append(r["id"])
    return stale


# ---------- writing messages ----------

def _check_body(body: str) -> str:
    body = body.strip()
    if not body:
        raise UserError("The message can't be empty")
    try:
        drafts.check_template(body)
    except ValueError as exc:
        raise UserError(str(exc)) from None
    return body


def _check_year(year: int | None) -> None:
    if year is not None and not 2000 <= year <= 2100:
        raise UserError("Year must be between 2000 and 2100")


def add(conn, holiday_key: str, body: str, *, contact_id: int | None = None,
        tag: str | None = None, pool: bool = False, year: int | None = None) -> int:
    """Write a message for a holiday: for one contact, for a tag, or for the pool."""
    if (contact_id is not None) + (tag is not None) + bool(pool) != 1:
        raise UserError("Say who it's for: --contact ID, --tag NAME or --pool")
    holiday = manage.get_holiday(conn, holiday_key)
    body = _check_body(body)
    _check_year(year)
    tag_id = None
    if contact_id is not None:
        manage.get_contact(conn, contact_id)
        scope = "personal"
    elif tag is not None:
        tag_id, scope = tags.get(conn, tag)["id"], "tag"
    else:
        scope = "pool"
    try:
        cur = conn.execute(
            """INSERT INTO messages (holiday_id, scope, contact_id, tag_id, year, body)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (holiday.id, scope, contact_id, tag_id, year, body),
        )
    except Exception as exc:
        if not manage._is_integrity_error(exc):
            raise
        who = f"contact #{contact_id}" if contact_id is not None else f"tag {tag}"
        existing = conn.execute(
            """SELECT id FROM messages WHERE holiday_id = ? AND scope = ?
               AND IFNULL(contact_id, 0) = IFNULL(?, 0) AND IFNULL(tag_id, 0) = IFNULL(?, 0)
               AND IFNULL(year, 0) = IFNULL(?, 0)""",
            (holiday.id, scope, contact_id, tag_id, year),
        ).fetchone()
        when = f"for {year}" if year else "for every year"
        raise UserError(f"{who} already has a {holiday.name} message {when} (#{existing[0]}): "
                        f"change it with crm message edit {existing[0]}") from None
    conn.commit()
    return cur.lastrowid


def get(conn, message_id: int):
    row = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    if row is None:
        raise UserError(f"No written message #{message_id} (see crm message list)")
    return row


def edit(conn, message_id: int, body: str) -> None:
    get(conn, message_id)
    conn.execute("UPDATE messages SET body = ?, updated_at = datetime('now') WHERE id = ?",
                 (_check_body(body), message_id))
    conn.commit()


def remove(conn, message_id: int):
    row = get(conn, message_id)
    conn.execute("DELETE FROM messages WHERE id = ?", (message_id,))
    conn.commit()
    return row


def list_messages(conn, *, holiday: str | None = None, contact_id: int | None = None,
                  tag: str | None = None, scope: str | None = None):
    sql = """SELECT m.*, h.name AS holiday, c.name AS contact, t.name AS tag
             FROM messages m JOIN holidays h ON h.id = m.holiday_id
             LEFT JOIN contacts c ON c.id = m.contact_id
             LEFT JOIN tags t ON t.id = m.tag_id WHERE 1 = 1"""
    params: list = []
    if holiday is not None:
        sql += " AND m.holiday_id = ?"
        params.append(manage.get_holiday(conn, holiday).id)
    if contact_id is not None:
        sql += " AND m.contact_id = ?"
        params.append(contact_id)
    if tag is not None:
        sql += " AND m.tag_id = ?"
        params.append(tags.get(conn, tag)["id"])
    if scope is not None:
        sql += " AND m.scope = ?"
        params.append(scope)
    order = " ORDER BY h.name, CASE m.scope WHEN 'personal' THEN 0 WHEN 'tag' THEN 1 ELSE 2 END, "
    return conn.execute(sql + order + "c.name, t.name, m.year, m.id", params).fetchall()


def choose(conn, outbox_id: int, tag_name: str, settings: Settings) -> str:
    """Use this tag's message for an unsent draft, and remember the choice for this
    person and holiday in future years. Returns the new text."""
    msg = conn.execute(
        """SELECT x.*, o.holiday_id FROM outbox x JOIN occasions o ON o.id = x.occasion_id
           WHERE x.id = ?""",
        (outbox_id,),
    ).fetchone()
    if msg is None or msg["holiday_id"] is None:
        raise UserError(f"#{outbox_id} isn't a holiday message")
    tag = tags.get(conn, tag_name)
    if not conn.execute("SELECT 1 FROM contact_tags WHERE contact_id = ? AND tag_id = ?",
                        (msg["contact_id"], tag["id"])).fetchone():
        raise UserError(f"This contact isn't tagged {tag['name']}")
    year = int(msg["send_on"][:4])
    if not conn.execute(
        """SELECT 1 FROM messages WHERE scope = 'tag' AND tag_id = ? AND holiday_id = ?
           AND (year IS NULL OR year = ?)""",
        (tag["id"], msg["holiday_id"], year),
    ).fetchone():
        raise UserError(f"{tag['name']} has no message for this holiday")
    conn.execute(
        """INSERT INTO tag_choices (contact_id, holiday_id, tag_id) VALUES (?, ?, ?)
           ON CONFLICT(contact_id, holiday_id) DO UPDATE SET tag_id = excluded.tag_id""",
        (msg["contact_id"], msg["holiday_id"], tag["id"]),
    )
    return redraft(conn, outbox_id, settings)
