"""Messages written ahead of time for holidays, and which one each person gets.

For a holiday, the first match wins:
1. personal - a message written for this contact (or the occasion's own --template)
2. tag      - a message for one of their tags. If several of their tags have one: the
              tag picked with `crm message choose`, else the alphabetically first, and
              the draft is flagged so you can pick. A tag can have several messages for
              a holiday (its own pool): one is picked per person, as for the pool
3. pool     - one of the holiday's general messages: the one this person has gone
              longest without (never-received first), then one their tagmates
              aren't getting this year, then random (see pick_from_pool)
4. default  - the built-in template (the only text the optional AI rewording touches)

At each level a message for that specific year wins over an every-year one. Messages
are reused every year; editing one changes future drafts, not existing ones (`crm
redraft` updates those).
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date

from . import drafts, manage, prefs, tags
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


def _this_year(rows, year: int) -> list:
    """A tag's messages for this year if it has any, else its every-year ones."""
    return [r for r in rows if r["year"] == year] or [r for r in rows if r["year"] is None]


def _join(*notes) -> str | None:
    return "; ".join(n for n in notes if n) or None


def _cant(what: str, needs: list[str]) -> str:
    return (f"{what} needs " + " and ".join(f"{{{n}}}" for n in needs)
            + ", which isn't known for them: used the default. Add it (family, birthday year or how you met), "
            f"then crm redraft {ID_HINT}")


def resolve(conn, occasion, year: int, rng=random, *, outbox_id: int | None = None,
            after: int | None = None, tag: str | None = None, needs=lambda template: []) -> Choice:
    """Which text a holiday occasion gets in `year`. `occasion` needs contact_id,
    holiday_id and template. When re-picking for an existing message, pass its
    `outbox_id` (so it doesn't count as history). `after`: rerolling away from that pool or
    tag message, so take the next one that fits (by id, wrapping round): rerolling again and
    again goes through every one, rather than the usual best pick, which can bounce between two.
    `tag`: stay in this tag's messages (a reroll of a tag draft), whichever tag would win now.
    `needs(template)`: the placeholders it uses that this person has no value for. A pool
    message that needs any isn't picked for them; a personal or tag one falls back to the
    default, with a note saying why."""
    if occasion["holiday_id"] is None:  # birthdays etc.: own template, else default
        default = Choice("default", drafts.DEFAULT_TEMPLATES[occasion["kind"]])
        if occasion["template"]:
            if missing := needs(occasion["template"]):
                default.note = _cant(f"The {occasion['label']} template", missing)
                return default
            return Choice("personal", occasion["template"])
        return default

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

    fallback = Choice("default", drafts.DEFAULT_TEMPLATES["holiday"])
    personal = _best([r for r in rows if r["scope"] == "personal"], year)
    if personal:
        if missing := needs(personal["body"]):
            fallback.note = _cant(f"Their message #{personal['id']}", missing)
            return fallback
        return Choice("personal", personal["body"], personal["id"])
    if occasion["template"]:
        if missing := needs(occasion["template"]):
            fallback.note = _cant(f"The {occasion['label']} template", missing)
            return fallback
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
        if tag in by_tag:
            pick = tag
        elif chosen and chosen[0] in by_tag:
            pick = chosen[0]
        else:
            pick = names[0]
            if len(names) > 1:
                tie = (f"several tags have a message ({', '.join(names)}); used {pick}. "
                       f"To switch: crm message choose {ID_HINT} <tag>")
        mine = _this_year(by_tag[pick], year)
        options = [r for r in mine if r["id"] != after]
        fits = [r for r in options if not needs(r["body"])]
        if fits:
            m = (_next(fits, after) if after is not None else fits[0] if len(fits) == 1
                 else pick_from_pool(conn, fits, cid, hid, year, rng, outbox_id))
            return Choice("tag", m["body"], m["id"], _join(missing, tie))
        if options:
            lacking = list(dict.fromkeys(n for r in options for n in needs(r["body"])))
            what = f"The {pick} message #{options[0]['id']}" if len(options) == 1 else f"Every {pick} message"
            fallback.note = _join(missing, _cant(what, lacking), tie)
            return fallback

    pool = [r for r in rows if r["scope"] == "pool" and r["id"] != after]
    fits = [r for r in pool if not needs(r["body"])]
    if fits:
        m = _next(fits, after) if after is not None else pick_from_pool(conn, fits, cid, hid, year, rng, outbox_id)
        return Choice("pool", m["body"], m["id"], missing)
    if pool:      # every pool message needs something they don't have
        lacking = list(dict.fromkeys(n for r in pool for n in needs(r["body"])))
        fallback.note = _join(missing, _cant(f"Every {occasion['label']} pool message", lacking))
        return fallback
    fallback.note = missing
    return fallback


def _tag_of(conn, message_id: int | None) -> str | None:
    row = conn.execute("SELECT t.name FROM messages m JOIN tags t ON t.id = m.tag_id WHERE m.id = ?",
                       (message_id,)).fetchone()
    return row[0] if row else None


def _next(rows, after: int):
    """The first of `rows` (in id order) after message `after`, else the first: a reroll's pick."""
    return next((r for r in rows if r["id"] > after), rows[0])


_COUNTS = "x.status NOT IN ('skipped', 'failed')"  # messages that went (or will go) out


def pick_from_pool(conn, pool, contact_id: int, holiday_id: int, year: int, rng=random,
                   outbox_id: int | None = None):
    """The pool message this person has gone longest without (never-received first);
    among equals, the one fewest people sharing a tag with them get this year; then
    random. Skipped and failed messages don't count as received."""
    ids = [m["id"] for m in pool]
    marks = ",".join("?" * len(ids))
    last_got = dict(conn.execute(
        f"""SELECT x.message_id, MAX(x.send_on) FROM outbox x
            WHERE x.contact_id = ? AND x.message_id IN ({marks}) AND {_COUNTS}
              AND x.id IS NOT ?
            GROUP BY x.message_id""",
        (contact_id, *ids, outbox_id),
    ).fetchall())
    tagmates_got = dict(conn.execute(
        f"""SELECT x.message_id, COUNT(*) FROM outbox x
            JOIN occasions o ON o.id = x.occasion_id
            WHERE o.holiday_id = ? AND substr(x.send_on, 1, 4) = ? AND {_COUNTS}
              AND x.message_id IN ({marks}) AND x.id IS NOT ? AND x.contact_id != ?
              AND x.contact_id IN (SELECT b.contact_id FROM contact_tags a
                                   JOIN contact_tags b ON b.tag_id = a.tag_id
                                   WHERE a.contact_id = ?)
            GROUP BY x.message_id""",
        (holiday_id, str(year), *ids, outbox_id, contact_id, contact_id),
    ).fetchall())
    return min(pool, key=lambda m: (last_got.get(m["id"], ""), tagmates_got.get(m["id"], 0),
                                    rng.random()))


def compose(conn, occasion, when, settings: Settings, rng=random, *,
            outbox_id: int | None = None, after: int | None = None,
            tag: str | None = None) -> tuple[Choice, str]:
    """The Choice and the finished text for an occasion on date `when`."""
    contact = {"name": occasion["name"], "kind": occasion["contact_kind"],
               "notes": occasion["notes"], "nickname": occasion["nickname"],
               "first_name": occasion["first_name"], "last_name": occasion["last_name"]}
    known = drafts.facts(conn, occasion["contact_id"], when)
    vals = drafts.values(contact, occasion, when, known)
    choice = resolve(conn, occasion, when.year, rng, outbox_id=outbox_id, after=after, tag=tag,
                     needs=lambda template: drafts.needs(template, vals))
    body = drafts.fill(choice.template, contact, occasion, when, known)
    if choice.source == "default" and settings.ollama_model and prefs.load(conn)["reword_drafts"] == "on":
        private = conn.execute("SELECT llm_private FROM contacts WHERE id = ?", (occasion["contact_id"],)).fetchone()
        if private and private[0]:
            contact = {**contact, "notes": None}      # their about line stays out
        body = drafts.polish_with_llm(body, contact, occasion, settings)
    return choice, body


OCCASION_SQL = """SELECT o.*, c.name, c.nickname, c.first_name, c.last_name, c.kind AS contact_kind, c.notes, h.greeting
                  FROM occasions o JOIN contacts c ON c.id = o.contact_id
                  LEFT JOIN holidays h ON h.id = o.holiday_id"""


# ---------- redraft ----------

def redraft(conn, outbox_id: int, settings: Settings, rng=random, *, reroll: bool = False) -> str:
    """Re-pick and re-write an unsent message (back to draft). Returns the new text.
    reroll=True: only for pool and tag messages, and always a different one: the next in the
    same pool (a tag draft stays in its tag), for the same holiday and year."""
    msg = conn.execute("SELECT * FROM outbox WHERE id = ?", (outbox_id,)).fetchone()
    if msg is None:
        raise UserError(f"No message #{outbox_id}")
    if msg["status"] not in PENDING:
        raise UserError(f"#{outbox_id} is {msg['status']}; only unsent messages can be redrafted")
    occasion = conn.execute(OCCASION_SQL + " WHERE o.id = ?", (msg["occasion_id"],)).fetchone()
    if occasion is None:
        if msg["occasion_id"] is None and msg["label"]:
            raise UserError(f"#{outbox_id} is a message you wrote: change it with crm edit")
        raise UserError(f"#{outbox_id}'s occasion was removed")
    after = tag = None
    if reroll:
        if msg["source"] not in ("pool", "tag"):
            raise UserError(f"#{outbox_id} isn't from a pool (it's {msg['source'] or 'old'}); "
                            "reroll only swaps pool and tag messages. Use crm redraft or crm edit")
        after = msg["message_id"]
        if msg["source"] == "tag":     # stay in the draft's own tag, even if another would win now
            tag = _tag_of(conn, after)
            if tag and not conn.execute(
                    """SELECT 1 FROM contact_tags ct JOIN tags t ON t.id = ct.tag_id
                       WHERE ct.contact_id = ? AND t.name = ?""", (msg["contact_id"], tag)).fetchone():
                raise UserError(f"They're no longer in {tag}: use Redraft (crm redraft {outbox_id}) for "
                                "a message from the tag that wins now, or Choose to pick one")
    choice, body = compose(conn, occasion, date.fromisoformat(msg["send_on"]), settings, rng,
                           outbox_id=outbox_id, after=after, tag=tag)
    if reroll and (choice.source != msg["source"] or (tag and _tag_of(conn, choice.message_id) != tag)):
        if msg["source"] == "tag":
            raise UserError(f"No other {tag or 'tag'} message for #{outbox_id}: add more with "
                            f"crm message add \"{occasion['label']}\" \"...\" --tag {tag or 'NAME'}")
        raise UserError(f"No other pool message for #{outbox_id}: add more with crm message "
                        "add ... --pool or crm message import")
    conn.execute(
        """UPDATE outbox SET body = ?, source = ?, message_id = ?, note = ?, status = 'draft',
             error = NULL, updated_at = datetime('now'),
             message_version = (SELECT version FROM messages WHERE id = ?)
           WHERE id = ?""",
        (body, choice.source, choice.message_id, choice.note, choice.message_id, outbox_id),
    )
    conn.commit()
    return body


def stale_drafts(conn, holiday_id: int) -> list[int]:
    """Unsent messages for a holiday that would get different text if redrafted now: a
    different message would be picked, or the one they used was edited since (a pool
    pick only counts if it's no longer in the pool, or was edited)."""
    rows = conn.execute(
        f"""SELECT x.id, x.send_on, x.source, x.message_id, o.contact_id, o.holiday_id,
                   o.template, o.kind, o.label,
                   m.version > IFNULL(x.message_version, 0) AS edited_since
            FROM outbox x JOIN occasions o ON o.id = x.occasion_id
            LEFT JOIN messages m ON m.id = x.message_id
            WHERE o.holiday_id = ? AND x.status IN ({",".join("?" * len(PENDING))})
            ORDER BY x.id""",
        (holiday_id, *PENDING),
    ).fetchall()
    stale = []
    def tag_and_year(message_id):
        return tuple(conn.execute("SELECT tag_id, year FROM messages WHERE id = ?", (message_id,)).fetchone() or ())

    for r in rows:
        year = date.fromisoformat(r["send_on"]).year
        if r["source"] == "pool":
            still = conn.execute("SELECT 1 FROM messages WHERE id = ?", (r["message_id"],)).fetchone()
            new = resolve(conn, r, year, random.Random(0))
            if new.source != "pool" or not still or r["edited_since"]:
                stale.append(r["id"])
            continue
        if r["source"] == "tag":      # any of the tag's messages will do, while the same set would be used
            old, new = tag_and_year(r["message_id"]), resolve(conn, r, year, random.Random(0))
            if not old or new.source != "tag" or tag_and_year(new.message_id) != old or r["edited_since"]:
                stale.append(r["id"])
            continue
        new = resolve(conn, r, year)
        if (new.source, new.message_id) != (r["source"], r["message_id"]) or r["edited_since"]:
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
        existing = conn.execute(
            """SELECT id FROM messages WHERE holiday_id = ? AND scope = ?
               AND IFNULL(contact_id, 0) = IFNULL(?, 0) AND IFNULL(tag_id, 0) = IFNULL(?, 0)
               AND IFNULL(year, 0) = IFNULL(?, 0)""" + (" AND body = ?" if scope == "tag" else ""),
            (holiday.id, scope, contact_id, tag_id, year, *([body] if scope == "tag" else [])),
        ).fetchone()
        when = f"for {year}" if year else "for every year"
        if scope == "tag":
            raise UserError(f"{tag} already has that {holiday.name} message {when} (#{existing[0]})") from None
        raise UserError(f"contact #{contact_id} already has a {holiday.name} message {when} (#{existing[0]}): "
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
    conn.execute("""UPDATE messages SET body = ?, version = version + 1,
                      updated_at = datetime('now') WHERE id = ?""",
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


def tag_options(conn, outbox_id: int) -> list[str]:
    """The tags `choose` would accept for this draft: the contact's tags that have a
    message for its holiday and year, alphabetically."""
    return [r[0] for r in conn.execute(
        """SELECT DISTINCT t.name FROM outbox x
           JOIN occasions o ON o.id = x.occasion_id
           JOIN contact_tags ct ON ct.contact_id = x.contact_id
           JOIN tags t ON t.id = ct.tag_id
           JOIN messages m ON m.scope = 'tag' AND m.tag_id = t.id AND m.holiday_id = o.holiday_id
                          AND (m.year IS NULL OR m.year = CAST(substr(x.send_on, 1, 4) AS INTEGER))
           WHERE x.id = ? ORDER BY t.name COLLATE NOCASE""",
        (outbox_id,),
    )]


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


def import_pool(conn, holiday_key: str, text: str, *, tag: str | None = None) -> dict:
    """Add pool messages from text: one per line; blank lines and lines starting with
    # are ignored. All lines are checked first, so a bad line adds nothing. Messages
    already in the pool are skipped. With `tag`: that tag's every-year messages for the
    holiday instead (its own pool)."""
    holiday = manage.get_holiday(conn, holiday_key)
    tag_id = tags.get(conn, tag)["id"] if tag is not None else None
    bodies = []
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            bodies.append(_check_body(line))
        except UserError as exc:
            raise UserError(f"Line {number}: {exc}") from None
    if not bodies:
        raise UserError("No messages found: write one per line")
    have = {r[0] for r in conn.execute(
        "SELECT body FROM messages WHERE scope = 'pool' AND holiday_id = ?", (holiday.id,))} if tag_id is None \
        else {r[0] for r in conn.execute("""SELECT body FROM messages WHERE scope = 'tag' AND holiday_id = ?
                                            AND tag_id = ? AND year IS NULL""", (holiday.id, tag_id))}
    added: list[tuple[int, str]] = []
    skipped = 0
    for body in bodies:
        if body in have:
            skipped += 1
            continue
        cur = conn.execute("INSERT INTO messages (holiday_id, scope, tag_id, body) VALUES (?, ?, ?, ?)",
                           (holiday.id, "pool" if tag_id is None else "tag", tag_id, body))
        have.add(body)
        added.append((cur.lastrowid, body))
    conn.commit()
    return {"holiday": holiday.name, "holiday_id": holiday.id, "added": added,
            "skipped": skipped, "tag": tags.get(conn, tag)["name"] if tag is not None else None}
