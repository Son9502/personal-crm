"""Family: who's related to whom.

A relative is another contact (partner, child, parent, sibling or other), kept in step
both ways (a child's parent row appears on their page), or just a name with an optional
birthday, for someone who isn't a contact (a child without a phone).

- Partners share an anniversary: if only one of them has one, the other gets a copy that
  follows it (occasions.shared_from), so each gets their own anniversary message. Turn it
  off per couple. Removing the copy turns it off too.
- The daily digest mentions relatives' birthdays in the coming week ("Sam's son Leo turns
  5 on Friday"), for relatives who aren't contacts (contacts get their own drafts).
"""

from __future__ import annotations

from datetime import date, timedelta

from . import manage, occasions
from .errors import UserError

RELATIONS = ("partner", "child", "parent", "sibling", "other")
INVERSE = {"partner": "partner", "child": "parent", "parent": "child", "sibling": "sibling", "other": "other"}
DIGEST_DAYS = 7
# Words you might type -> the relation (the word itself is kept as the label).
_WORDS = {
    "partner": ("partner", "wife", "husband", "spouse", "girlfriend", "boyfriend", "fiance", "fiancé",
                "fiancee", "fiancée"),
    "child": ("child", "son", "daughter", "kid", "stepson", "stepdaughter"),
    "parent": ("parent", "mom", "mum", "mother", "dad", "father", "stepmom", "stepdad"),
    "sibling": ("sibling", "brother", "sister"),
}


def parse_word(word: str) -> tuple[str, str | None]:
    """"wife" -> ("partner", "wife"); "partner" -> ("partner", None); "best friend" ->
    ("other", "best friend")."""
    w = " ".join((word or "").split()).lower()
    if not w:
        raise UserError("Say how they're related: partner, child, parent, sibling or another word")
    if len(w) > 40:
        raise UserError("Keep the relation to a word or two")
    for relation, words in _WORDS.items():
        if w in words:
            return relation, None if w == relation else w
    return ("other", None) if w == "other" else ("other", w)


def word(row) -> str:
    """How to say it: the label if you gave one, else the relation."""
    return row["label"] or ("relative" if row["relation"] == "other" else row["relation"])


def _person(conn, contact_id: int):
    c = manage.get_contact(conn, contact_id)
    if c["kind"] != "person":
        raise UserError("Family is for people, not group chats")
    return c


def _birthday(value: str | None) -> tuple[int | None, int | None, int | None]:
    if not value:
        return None, None, None
    try:
        return occasions.parse_month_day(value)
    except ValueError as exc:
        raise UserError(str(exc)) from None


def get(conn, relation_id: int):
    row = conn.execute("SELECT * FROM relations WHERE id = ?", (relation_id,)).fetchone()
    if row is None:
        raise UserError(f"No family link #{relation_id}")
    return row


def _reverse(conn, row):
    if row["other_id"] is None:
        return None
    return conn.execute("SELECT * FROM relations WHERE contact_id = ? AND other_id = ?",
                        (row["other_id"], row["contact_id"])).fetchone()


def add(conn, contact_id: int, relation_word: str, *, other_id: int | None = None,
        name: str | None = None, birthday: str | None = None) -> int:
    """Link someone: another contact (other_id), or a name with an optional birthday."""
    _person(conn, contact_id)
    relation, label = parse_word(relation_word)
    name = " ".join((name or "").split()) or None
    if (other_id is None) == (name is None):
        raise UserError("Give another contact, or the name of someone who isn't one")
    if other_id is not None:
        if other_id == contact_id:
            raise UserError("Someone can't be their own relative")
        _person(conn, other_id)
        if birthday:
            raise UserError("A contact's birthday is on their own page")
        if conn.execute("SELECT 1 FROM relations WHERE contact_id = ? AND other_id = ?",
                        (contact_id, other_id)).fetchone():
            raise UserError("They're already linked: change or remove that link instead")
        new_id = conn.execute("INSERT INTO relations (contact_id, relation, label, other_id) VALUES (?, ?, ?, ?)",
                              (contact_id, relation, label, other_id)).lastrowid
        conn.execute("INSERT INTO relations (contact_id, relation, other_id) VALUES (?, ?, ?)",
                     (other_id, INVERSE[relation], contact_id))
    else:
        month, day, year = _birthday(birthday)
        new_id = conn.execute(
            "INSERT INTO relations (contact_id, relation, label, name, month, day, year) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (contact_id, relation, label, name, month, day, year)).lastrowid
    sync(conn)
    conn.commit()
    return new_id


def edit(conn, relation_id: int, *, relation_word: str | None = None, name: str | None = None,
         birthday: str | None = None, share_anniversary: bool | None = None) -> None:
    """Change a link. birthday "" clears it. The reverse link follows a new relation and the
    anniversary-sharing switch."""
    row = get(conn, relation_id)
    back = _reverse(conn, row)
    if relation_word is not None:
        relation, label = parse_word(relation_word)
        conn.execute("UPDATE relations SET relation = ?, label = ? WHERE id = ?", (relation, label, relation_id))
        if back is not None and back["relation"] != INVERSE[relation]:
            conn.execute("UPDATE relations SET relation = ?, label = NULL WHERE id = ?",
                         (INVERSE[relation], back["id"]))
    if name is not None or birthday is not None:
        if row["other_id"] is not None:
            raise UserError("Change a contact's name and birthday on their own page")
        if name is not None:
            name = " ".join(name.split())
            if not name:
                raise UserError("The name can't be empty")
            conn.execute("UPDATE relations SET name = ? WHERE id = ?", (name, relation_id))
        if birthday is not None:
            conn.execute("UPDATE relations SET month = ?, day = ?, year = ? WHERE id = ?",
                         (*_birthday(birthday), relation_id))
    if share_anniversary is not None:
        ids = [relation_id] + ([back["id"]] if back is not None else [])
        conn.executemany("UPDATE relations SET share_anniversary = ? WHERE id = ?",
                         [(int(share_anniversary), i) for i in ids])
    sync(conn)
    conn.commit()


def remove(conn, relation_id: int) -> None:
    row = get(conn, relation_id)
    back = _reverse(conn, row)
    conn.execute("DELETE FROM relations WHERE id IN (?, ?)", (relation_id, back["id"] if back else -1))
    sync(conn)
    conn.commit()


def _birthdays(conn) -> dict[int, tuple[int, int, int | None]]:
    return {r["contact_id"]: (r["month"], r["day"], r["year"]) for r in conn.execute(
        "SELECT contact_id, month, day, year FROM occasions WHERE kind = 'birthday' ORDER BY id DESC")}


def _shape(row, names: dict[int, str], births: dict, today: date) -> dict:
    linked = row["other_id"] is not None
    m, d, y = births.get(row["other_id"], (None, None, None)) if linked else (row["month"], row["day"], row["year"])
    nxt = occasions.next_occurrence(m, d, today) if m else None
    return {
        "id": row["id"], "contact_id": row["contact_id"], "relation": row["relation"], "label": row["label"],
        "word": word(row), "other_id": row["other_id"],
        "name": names.get(row["other_id"]) if linked else row["name"],
        "birthday": None if not m else (f"{y:04d}-" if y else "") + f"{m:02d}-{d:02d}",
        "next_birthday": nxt.isoformat() if nxt else None,
        "turns": nxt.year - y if nxt and y and nxt.year > y else None,
        "share_anniversary": bool(row["share_anniversary"]) if row["relation"] == "partner" and linked else None,
    }


_ORDER = {r: i for i, r in enumerate(RELATIONS)}


def list_for(conn, contact_id: int, today: date) -> list[dict]:
    """Someone's family: partners, then children, parents, siblings and others."""
    _person(conn, contact_id)
    names = {r[0]: r[1] for r in conn.execute("SELECT id, name FROM contacts")}
    births = _birthdays(conn)
    rows = [_shape(r, names, births, today) for r in conn.execute(
        "SELECT * FROM relations WHERE contact_id = ? ORDER BY id", (contact_id,))]
    return sorted(rows, key=lambda r: (_ORDER[r["relation"]], (r["name"] or "").lower()))


def birthdays_between(conn, start: date, end: date) -> list[dict]:
    """Birthdays of relatives who aren't contacts, from start to end: for the calendar."""
    names = {r[0]: r[1] for r in conn.execute("SELECT id, name FROM contacts WHERE archived_at IS NULL")}
    out = []
    for r in conn.execute("SELECT * FROM relations WHERE other_id IS NULL AND month IS NOT NULL"):
        if r["contact_id"] not in names:      # archived
            continue
        for year in range(start.year, end.year + 1):
            when = occasions.safe_date(year, r["month"], r["day"])
            if start <= when <= end and not (r["year"] and year < r["year"]):
                out.append({"day": when, "relation_id": r["id"], "contact_id": r["contact_id"],
                            "contact_name": names[r["contact_id"]], "word": word(r), "name": r["name"],
                            "turns": year - r["year"] if r["year"] and year > r["year"] else None})
    return sorted(out, key=lambda e: (e["day"], e["contact_name"].lower()))


def _when(day: date, today: date) -> str:
    n = (day - today).days
    if n == 0:
        return "today"
    if n == 1:
        return "tomorrow"
    return f"on {day:%a} {day:%b} {day.day}"


def digest(conn, today: date) -> str:
    """The digest's Family section: relatives' birthdays in the coming week ("" if none)."""
    found = birthdays_between(conn, today, today + timedelta(days=DIGEST_DAYS - 1))
    if not found:
        return ""
    lines = ["Family:"]
    for e in found:
        who = f"{e['contact_name']}'s {e['word']} {e['name']}"
        what = f"turns {e['turns']}" if e["turns"] else "has a birthday"
        lines.append(f"- {who} {what} {_when(e['day'], today)}")
    return "\n".join(lines)


# ---------- partners sharing an anniversary ----------

def sync(conn) -> dict:
    """Give each partner the other's anniversary when only one has one (and sharing is
    on); keep those copies following the original; remove copies no longer wanted (their
    unsent messages are skipped). Doesn't commit."""
    own: dict[int, object] = {}
    for r in conn.execute("SELECT * FROM occasions WHERE kind = 'anniversary' AND shared_from IS NULL ORDER BY id"):
        own.setdefault(r["contact_id"], r)
    wanted: dict[int, object] = {}
    for a, b in conn.execute("""SELECT contact_id, other_id FROM relations WHERE relation = 'partner'
                                AND other_id IS NOT NULL AND share_anniversary = 1 ORDER BY id"""):
        if a in own and b not in own:
            wanted.setdefault(b, own[a])
    added = removed = 0
    for copy in conn.execute("SELECT * FROM occasions WHERE shared_from IS NOT NULL").fetchall():
        src = wanted.get(copy["contact_id"])
        if src is None or src["id"] != copy["shared_from"]:
            manage._retire_pending(conn, copy["id"], "anniversary no longer shared")
            conn.execute("DELETE FROM occasions WHERE id = ?", (copy["id"],))
            removed += 1
            continue
        if (copy["month"], copy["day"]) != (src["month"], src["day"]):
            manage._retire_pending(conn, copy["id"], "anniversary date changed")
        if (copy["month"], copy["day"], copy["year"], copy["label"]) != (src["month"], src["day"], src["year"],
                                                                          src["label"]):
            conn.execute("UPDATE occasions SET month = ?, day = ?, year = ?, label = ? WHERE id = ?",
                         (src["month"], src["day"], src["year"], src["label"], copy["id"]))
        del wanted[copy["contact_id"]]
    for target, src in wanted.items():
        conn.execute("""INSERT INTO occasions (contact_id, kind, label, month, day, year, lead_days, shared_from)
                        VALUES (?, 'anniversary', ?, ?, ?, ?, ?, ?)""",
                     (target, src["label"], src["month"], src["day"], src["year"], src["lead_days"], src["id"]))
        added += 1
    return {"added": added, "removed": removed}


def stop_sharing(conn, copy) -> None:
    """You removed a shared anniversary: stop sharing for that couple."""
    src_contact = conn.execute("SELECT contact_id FROM occasions WHERE id = ?", (copy["shared_from"],)).fetchone()
    if src_contact:
        conn.execute("""UPDATE relations SET share_anniversary = 0 WHERE relation = 'partner'
                        AND ((contact_id = ? AND other_id = ?) OR (contact_id = ? AND other_id = ?))""",
                     (copy["contact_id"], src_contact[0], src_contact[0], copy["contact_id"]))
