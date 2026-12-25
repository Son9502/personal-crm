"""Tags on contacts, and holidays given to everyone with a tag.

A holiday reaches a contact either directly (`crm occasion add 4 holiday Christmas`) or
through a tag (`crm holiday assign Christmas --tag family`). Tag-given holidays are real
rows in `occasions` with source = 'tag', so drafting, lead days and the outbox work the
same for both. `sync` keeps those rows in line with tags, assignments and exclusions:
it runs after every change here and before planning.
"""

from __future__ import annotations

from . import drafts, holidays, manage
from .errors import UserError

# ---------- tags ----------

def _check_name(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise UserError("Tag name can't be empty")
    if ";" in name or "," in name:
        raise UserError("Tag names can't contain ; or , (they separate tags in the CSV)")
    return name


def get(conn, name: str):
    row = conn.execute("SELECT * FROM tags WHERE name = ?", (" ".join(name.split()),)).fetchone()
    if row is None:
        raise UserError(f"No tag {name!r}. See `crm tag list`.")
    return row


def _get_or_create(conn, name: str) -> int:
    name = _check_name(name)
    row = conn.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()
    if row:
        return row["id"]
    return conn.execute("INSERT INTO tags (name) VALUES (?)", (name,)).lastrowid


def set_protected(conn, name: str, protected: bool) -> None:
    """Protected tags (e.g. family): their people get the longer cutoff before the monthly
    tidy-up suggests archiving them."""
    tag = get(conn, name)
    conn.execute("UPDATE tags SET protected = ? WHERE id = ?", (int(protected), tag["id"]))
    conn.commit()


def set_reach_out(conn, name: str, on: bool) -> None:
    """Reach-out reminders for people with this tag (on by default). Off: none for them,
    unless a person has their own interval."""
    tag = get(conn, name)
    conn.execute("UPDATE tags SET reach_out = ? WHERE id = ?", (int(on), tag["id"]))
    conn.commit()


def list_tags(conn):
    """Each tag with its member count and the holidays it gives."""
    return conn.execute(
        """SELECT t.id, t.name, t.protected, t.reach_out,
                  (SELECT COUNT(*) FROM contact_tags ct WHERE ct.tag_id = t.id) AS members,
                  (SELECT GROUP_CONCAT(h.name, ', ') FROM holiday_tags ht
                     JOIN holidays h ON h.id = ht.holiday_id WHERE ht.tag_id = t.id) AS holidays
           FROM tags t ORDER BY t.name"""
    ).fetchall()


def members(conn, name: str):
    tag = get(conn, name)
    return conn.execute(
        """SELECT c.* FROM contacts c JOIN contact_tags ct ON ct.contact_id = c.id
           WHERE ct.tag_id = ? ORDER BY c.name""",
        (tag["id"],),
    ).fetchall()


def set_terms(conn, name: str, terms: str, *, replace: bool = False, add: bool = False,
              contact_ids=None) -> dict:
    """Set what you call everyone with this tag ("bro, king"). People who already have
    their own keep them, unless `replace` (theirs are swapped for these) or `add` (these are
    added after theirs, no repeats). `contact_ids`: only these members, and theirs are
    always replaced (or added to, with `add`). Someone `add` would take past the limit is
    left as they are and named in too_many. Returns {set, kept, too_many, terms}."""
    stored = drafts.check_terms_or_error(terms)
    if replace and add:
        raise UserError("Replace theirs or add to theirs: not both")
    if add and stored is None:
        raise UserError("Write the words to add")
    people = members(conn, name)
    if contact_ids is not None:
        ids = set(contact_ids)
        if not ids:
            raise UserError("Tick who to call it first")
        if missing := ids - {c["id"] for c in people}:
            raise UserError(f"#{min(missing)} isn't in {get(conn, name)['name']}")
        people, replace = [c for c in people if c["id"] in ids], not add
    changed = kept = 0
    too_many: list[str] = []
    for c in people:
        new = stored
        if c["terms"] and add:
            merged = drafts.split_terms(f"{c['terms']}, {stored}")
            if len(merged) > drafts.MAX_TERMS:
                too_many.append(c["name"])
                continue
            new = ", ".join(merged)
        elif c["terms"] and not replace:
            kept += 1
            continue
        if c["terms"] != new:
            conn.execute("UPDATE contacts SET terms = ? WHERE id = ?", (new, c["id"]))
            changed += 1
    conn.commit()
    return {"set": changed, "kept": kept, "too_many": too_many, "terms": stored}


def tags_by_contact(conn) -> dict[int, list[str]]:
    result: dict[int, list[str]] = {}
    for contact_id, name in conn.execute(
        "SELECT ct.contact_id, t.name FROM contact_tags ct JOIN tags t ON t.id = ct.tag_id "
        "ORDER BY t.name"
    ):
        result.setdefault(contact_id, []).append(name)
    return result


def tags_by_holiday(conn) -> dict[int, list[str]]:
    result: dict[int, list[str]] = {}
    for holiday_id, name in conn.execute(
        "SELECT ht.holiday_id, t.name FROM holiday_tags ht JOIN tags t ON t.id = ht.tag_id "
        "ORDER BY t.name"
    ):
        result.setdefault(holiday_id, []).append(name)
    return result


def tag_contacts(conn, name: str, contact_ids, *, commit: bool = True) -> dict:
    """Give contacts a tag (made if new). Returns how many were newly tagged, and the
    holidays the tag gave them."""
    for cid in contact_ids:
        manage.get_contact(conn, cid)
    tag_id = _get_or_create(conn, name)
    tagged = 0
    for cid in contact_ids:
        tagged += conn.execute(
            "INSERT OR IGNORE INTO contact_tags (contact_id, tag_id) VALUES (?, ?)", (cid, tag_id)
        ).rowcount
    changes = sync(conn)
    if commit:
        conn.commit()
    return {"tagged": tagged, **changes}


def untag_contacts(conn, name: str, contact_ids) -> dict:
    tag = get(conn, name)
    untagged = 0
    for cid in contact_ids:
        untagged += conn.execute(
            "DELETE FROM contact_tags WHERE contact_id = ? AND tag_id = ?", (cid, tag["id"])
        ).rowcount
    changes = sync(conn)
    conn.commit()
    return {"untagged": untagged, **changes}


def set_contact_tags(conn, contact_id: int, names) -> dict:
    """Make a contact's tags exactly `names` (new tags are made). Returns what changed."""
    manage.get_contact(conn, contact_id)
    wanted = {_check_name(n).casefold(): _check_name(n) for n in names}
    current = {r["name"].casefold(): r for r in conn.execute(
        "SELECT t.id, t.name FROM contact_tags ct JOIN tags t ON t.id = ct.tag_id "
        "WHERE ct.contact_id = ?", (contact_id,))}
    for key in current.keys() - wanted.keys():
        conn.execute("DELETE FROM contact_tags WHERE contact_id = ? AND tag_id = ?",
                     (contact_id, current[key]["id"]))
    for key in wanted.keys() - current.keys():
        conn.execute("INSERT OR IGNORE INTO contact_tags (contact_id, tag_id) VALUES (?, ?)",
                     (contact_id, _get_or_create(conn, wanted[key])))
    changes = sync(conn)
    conn.commit()
    return {"tagged": len(wanted.keys() - current.keys()),
            "untagged": len(current.keys() - wanted.keys()), **changes}


def rename(conn, old: str, new: str) -> None:
    tag = get(conn, old)
    new = _check_name(new)
    clash = conn.execute("SELECT name FROM tags WHERE name = ? AND id != ?",
                         (new, tag["id"])).fetchone()
    if clash:
        raise UserError(f"There's already a tag called {clash['name']!r}")
    conn.execute("UPDATE tags SET name = ? WHERE id = ?", (new, tag["id"]))
    conn.commit()


def delete(conn, name: str) -> dict:
    """Delete a tag: it comes off every contact, and holidays it gave are taken back."""
    tag = get(conn, name)
    count = conn.execute("SELECT COUNT(*) FROM contact_tags WHERE tag_id = ?",
                         (tag["id"],)).fetchone()[0]
    conn.execute("DELETE FROM tags WHERE id = ?", (tag["id"],))
    changes = sync(conn)
    conn.commit()
    return {"name": tag["name"], "members": count, **changes}


# ---------- holidays given by tags ----------

def assign(conn, holiday_key: str, tag_names) -> dict:
    """Give a holiday to everyone with these tags (tags are made if new)."""
    holiday = manage.get_holiday(conn, holiday_key)
    for name in tag_names:
        conn.execute("INSERT OR IGNORE INTO holiday_tags (holiday_id, tag_id) VALUES (?, ?)",
                     (holiday.id, _get_or_create(conn, name)))
    changes = sync(conn)
    conn.commit()
    return {"holiday": holiday.name, **changes}


def unassign(conn, holiday_key: str, tag_names) -> dict:
    holiday = manage.get_holiday(conn, holiday_key)
    for name in tag_names:
        tag = get(conn, name)
        if not conn.execute("DELETE FROM holiday_tags WHERE holiday_id = ? AND tag_id = ?",
                            (holiday.id, tag["id"])).rowcount:
            raise UserError(f"{holiday.name} isn't given to {tag['name']}")
    changes = sync(conn)
    conn.commit()
    return {"holiday": holiday.name, **changes}


def exclude(conn, holiday_key: str, contact_id: int) -> dict:
    """Stop a tag from giving this person the holiday."""
    holiday = manage.get_holiday(conn, holiday_key)
    contact = manage.get_contact(conn, contact_id)
    direct = conn.execute(
        "SELECT id FROM occasions WHERE contact_id = ? AND holiday_id = ? AND source = 'direct'",
        (contact_id, holiday.id),
    ).fetchone()
    if direct:
        raise UserError(f"{contact['name']} has {holiday.name} directly, not through a tag: "
                        f"crm occasion remove {direct['id']}")
    conn.execute("INSERT OR IGNORE INTO holiday_exclusions (holiday_id, contact_id) VALUES (?, ?)",
                 (holiday.id, contact_id))
    changes = sync(conn)
    conn.commit()
    return {"holiday": holiday.name, "name": contact["name"], **changes}


def include(conn, holiday_key: str, contact_id: int) -> dict:
    """Undo `exclude`."""
    holiday = manage.get_holiday(conn, holiday_key)
    contact = manage.get_contact(conn, contact_id)
    if not conn.execute("DELETE FROM holiday_exclusions WHERE holiday_id = ? AND contact_id = ?",
                        (holiday.id, contact_id)).rowcount:
        raise UserError(f"{contact['name']} isn't excluded from {holiday.name}")
    changes = sync(conn)
    conn.commit()
    return {"holiday": holiday.name, "name": contact["name"], **changes}


def excluded(conn, holiday_id: int):
    return conn.execute(
        """SELECT c.id, c.name FROM holiday_exclusions e JOIN contacts c ON c.id = e.contact_id
           WHERE e.holiday_id = ? ORDER BY c.name""",
        (holiday_id,),
    ).fetchall()


def sync(conn) -> dict:
    """Create or remove tag-given holiday occasions so they match tags, assignments and
    exclusions. Direct occasions are never touched. Doesn't commit."""
    wanted = set(conn.execute(
        """SELECT DISTINCT ct.contact_id, ht.holiday_id
           FROM contact_tags ct JOIN holiday_tags ht ON ht.tag_id = ct.tag_id
           WHERE NOT EXISTS (SELECT 1 FROM holiday_exclusions e
                             WHERE e.holiday_id = ht.holiday_id AND e.contact_id = ct.contact_id)"""
    ).fetchall())
    wanted = {(c, h) for c, h in wanted}
    have = {
        (r["contact_id"], r["holiday_id"]): r
        for r in conn.execute(
            "SELECT id, contact_id, holiday_id, source FROM occasions WHERE holiday_id IS NOT NULL"
        )
    }
    by_id = {h.id: h for h in holidays.load(conn)}

    added = removed = retired = 0
    for contact_id, holiday_id in sorted(wanted - set(have)):
        h = by_id[holiday_id]
        month, day = h.placeholder()
        conn.execute(
            """INSERT INTO occasions (contact_id, kind, label, month, day, lead_days,
                                      holiday_id, source)
               VALUES (?, 'holiday', ?, ?, ?, ?, ?, 'tag')""",
            (contact_id, h.name, month, day, h.lead_days, holiday_id),
        )
        added += 1
    for pair, row in have.items():
        if row["source"] == "tag" and pair not in wanted:
            retired += manage._retire_pending(conn, row["id"], "holiday no longer given by a tag")
            conn.execute("DELETE FROM occasions WHERE id = ?", (row["id"],))
            removed += 1
    return {"added": added, "removed": removed, "retired": retired}
