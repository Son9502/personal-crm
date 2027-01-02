"""Add, edit and remove contacts and occasions without re-importing the CSV.

Errors a user can cause (unknown id, duplicate handle, bad date) raise UserError with a
message meant to be printed as-is.
"""

from __future__ import annotations

import re
from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import drafts, holidays, occasions
from .errors import UserError
from .sender import SERVICES

DEFAULT_LABELS = {"birthday": "Birthday", "anniversary": "Anniversary"}
OCCASION_KINDS = ("birthday", "anniversary", "holiday", "custom")
PENDING = ("draft", "approved", "failed")  # outbox states that could still be sent


def _is_integrity_error(exc: Exception) -> bool:
    # sqlite3 and sqlcipher3 each have their own IntegrityError class, unrelated by type
    return type(exc).__name__ == "IntegrityError"


# ---------- contacts ----------

def list_contacts(conn, *, archived: bool = False):
    """Everyone, by name. Archived people (tidy.py) are left out unless archived=True."""
    return conn.execute(
        """SELECT c.id, c.name, c.nickname, c.kind, c.handle, c.notes, c.service, c.timezone,
                  c.wants_personal, c.llm_private, c.terms, c.first_name, c.last_name, c.send_via, c.archived_at,
                  c.photo_id, c.photo_source, COALESCE(c.is_me, 0) = 1 AS is_me,
                  s.service AS detected_service, COUNT(o.id) AS occasions,
                  MAX(COALESCE(a.last_sent_at, ''), COALESCE(a.last_received_at, ''),
                      COALESCE(k.last_call_at, '')) AS last_contact
           FROM contacts c
           LEFT JOIN occasions o ON o.contact_id = c.id
           LEFT JOIN contact_stats s ON s.contact_id = c.id
           LEFT JOIN all_stats a ON a.contact_id = c.id  -- Messages or WhatsApp, the latest
           LEFT JOIN call_stats k ON k.contact_id = c.id  -- or a call that connected
           """ + ("" if archived else "WHERE c.archived_at IS NULL ") + "GROUP BY c.id ORDER BY c.name"
    ).fetchall()


# ---------- you ----------
#
# One contact can be you (contacts.is_me = 1): normally the one with your own number
# (CRM_MY_HANDLE), found when the database opens; or the one you marked. You get no
# drafts, reach-out reminders, tidy-up or merge suggestions and aren't in the Report,
# but you can still write to yourself (test sends).

def me_id(conn) -> int | None:
    row = conn.execute("SELECT id FROM contacts WHERE is_me = 1").fetchone()
    return row[0] if row else None


def claim_me(conn, my_handle: str) -> int | None:
    """If nobody is you yet, the one person with your own number (unless you said that
    one isn't you). Returns your id, or None."""
    if (mine := me_id(conn)) is not None:
        return mine
    from .chatdb import normalize_handle
    want = normalize_handle(my_handle)
    undecided = {r[0] for r in conn.execute(
        "SELECT id FROM contacts WHERE kind = 'person' AND is_me IS NULL")}
    found = [cid for cid, hs in all_handles(conn).items()
             if cid in undecided and any(normalize_handle(h) == want for h in hs)]
    if len(found) != 1:
        return None
    conn.execute("UPDATE contacts SET is_me = 1 WHERE id = ?", (found[0],))
    conn.commit()
    return found[0]


def set_me(conn, contact_id: int, me: bool = True) -> None:
    """Mark this person as you (whoever was before isn't any more), or as not you."""
    c = get_contact(conn, contact_id)
    if me:
        if c["kind"] != "person":
            raise UserError("A group chat can't be you")
        conn.execute("UPDATE contacts SET is_me = 0 WHERE is_me = 1 AND id != ?", (contact_id,))
        conn.execute("UPDATE contacts SET is_me = 1 WHERE id = ?", (contact_id,))
    else:
        conn.execute("UPDATE contacts SET is_me = 0 WHERE id = ?", (contact_id,))
    conn.commit()


def get_contact(conn, contact_id: int):
    row = conn.execute("SELECT * FROM contacts WHERE id = ?", (contact_id,)).fetchone()
    if row is None:
        raise UserError(f"No contact #{contact_id}")
    return row


def _check_handle_free(conn, kind: str, handle: str, except_id: int | None = None) -> None:
    row = conn.execute(
        "SELECT id, name FROM contacts WHERE kind = ? AND handle = ? AND id IS NOT ?",
        (kind, handle, except_id),
    ).fetchone()
    if row:
        raise UserError(f"{handle} already belongs to {row['name']} (#{row['id']})")


def _norm(handle: str) -> str:
    from .chatdb import normalize_handle  # same matching as Messages history
    return normalize_handle(handle)


def _check_person_handle_free(conn, handle: str, except_id: int | None = None) -> None:
    """A person's number or email may not belong to anyone else, as their main handle or
    an extra one, in any format ("+1 (206) 555-0101" is "+12065550101")."""
    key = _norm(handle)
    for row in conn.execute(
        """SELECT c.id, c.name, c.handle AS h FROM contacts c
           WHERE c.kind = 'person' AND c.id IS NOT ?
           UNION ALL
           SELECT c.id, c.name, x.handle FROM contact_handles x JOIN contacts c ON c.id = x.contact_id
           WHERE c.id IS NOT ?""",
        (except_id, except_id),
    ):
        if _norm(row["h"]) == key:
            raise UserError(f"{handle} already belongs to {row['name']} (#{row['id']})")


def extra_handles(conn, contact_id: int) -> list[str]:
    return [r[0] for r in conn.execute(
        "SELECT handle FROM contact_handles WHERE contact_id = ? ORDER BY rowid", (contact_id,))]


def set_send_to(conn, contact_id: int, handle: str) -> str:
    """Which of a person's numbers or emails their messages go to: it becomes their main
    handle, and the old main one joins their other numbers (both still count as being in
    touch). An email can't take SMS, so a hand-set SMS goes back to the detected service.
    Returns the handle now used."""
    contact = get_contact(conn, contact_id)
    if contact["kind"] != "person":
        raise UserError("Group chats have one id; there's nothing to choose")
    extras = extra_handles(conn, contact_id)
    match = next((h for h in [contact["handle"], *extras] if _norm(h) == _norm(handle or "")), None)
    if match is None:
        raise UserError("That isn't one of their numbers or emails: add it to them first")
    if match == contact["handle"]:
        return match
    others = [contact["handle"], *(h for h in extras if h != match)]
    edit_contact(conn, contact_id, handle=match, other_handles=others)
    if "@" in match and contact["service"] == "sms":
        conn.execute("UPDATE contacts SET service = NULL WHERE id = ?", (contact_id,))
        conn.commit()
    return match


# ---------- names for numbers and emails (Mobile, Home, Work) ----------

HANDLE_LABELS = ("Mobile", "iPhone", "Home", "Work", "Main", "School", "Other")
LABEL_LEN = 30
_ALIASES = {"cell": "Mobile", "cell phone": "Mobile", "mobile phone": "Mobile"}


def clean_label(text: str | None) -> str | None:
    """A name for a number or email: spaces tidied; the usual ones in their usual spelling
    ("mobile" -> "Mobile", "iphone" -> "iPhone", "cell" -> "Mobile"); Apple's built-in
    form (_$!<Home>!$_) unwrapped. Empty -> None (no name)."""
    raw = (text or "").strip()
    m = re.fullmatch(r"_\$!<(.*)>!\$_", raw)
    name = " ".join((m.group(1) if m else raw).split())
    if not name:
        return None
    low = name.casefold()
    known = next((k for k in HANDLE_LABELS if k.casefold() == low), None) or _ALIASES.get(low)
    if known:
        return known
    if len(name) > LABEL_LEN:
        raise UserError(f"A name for a number or email is {LABEL_LEN} characters at most")
    return name


def handle_labels(conn, contact_id: int) -> dict[str, str]:
    """Their numbers' and emails' names, by the number or email (normalized)."""
    return {r["handle"]: r["label"] for r in conn.execute(
        "SELECT handle, label FROM handle_labels WHERE contact_id = ?", (contact_id,))}


def labels_by_contact(conn) -> dict[int, dict[str, str]]:
    out: dict[int, dict[str, str]] = {}
    for r in conn.execute("SELECT contact_id, handle, label FROM handle_labels"):
        out.setdefault(r["contact_id"], {})[r["handle"]] = r["label"]
    return out


def numbers(conn, contact_id: int) -> list[dict]:
    """A person's numbers and emails, the one messages go to first: {handle, label (or
    None), main, kind: phone | email}. [] for a group chat."""
    contact = get_contact(conn, contact_id)
    if contact["kind"] != "person":
        return []
    names = handle_labels(conn, contact_id)
    return [{"handle": h, "label": names.get(_norm(h)), "main": i == 0, "kind": "email" if "@" in h else "phone"}
            for i, h in enumerate([contact["handle"], *extra_handles(conn, contact_id)])]


def number_text(n: dict) -> str:
    """"Mobile: +12065550101" (or just the number without a name)."""
    return f"{n['label']}: {n['handle']}" if n["label"] else n["handle"]


def set_handle_labels(conn, contact_id: int, labels: dict, *, only_missing: bool = False,
                      commit: bool = True) -> dict[str, str]:
    """Name some of their numbers or emails ({handle: label}, any format; an empty label
    removes the name). only_missing: leave ones that have a name alone (imports). Returns
    their names by normalized handle."""
    contact = get_contact(conn, contact_id)
    if contact["kind"] != "person":
        raise UserError("Group chats have one id; names are for a person's numbers and emails")
    theirs = {_norm(h) for h in [contact["handle"], *extra_handles(conn, contact_id)]}
    for handle, label in labels.items():
        key = _norm(handle or "")
        if key not in theirs:
            raise UserError(f"{handle} isn't one of {contact['name']}'s numbers or emails")
        name = clean_label(label)
        if name is None:
            if not only_missing:
                conn.execute("DELETE FROM handle_labels WHERE contact_id = ? AND handle = ?", (contact_id, key))
        else:
            verb = "INSERT OR IGNORE" if only_missing else "INSERT OR REPLACE"
            conn.execute(f"{verb} INTO handle_labels (contact_id, handle, label) VALUES (?, ?, ?)",
                         (contact_id, key, name))
    if commit:
        conn.commit()
    return handle_labels(conn, contact_id)


def all_handles(conn) -> dict[int, list[str]]:
    """Every person's numbers and emails, main one first."""
    out: dict[int, list[str]] = {}
    for r in conn.execute("SELECT id, handle FROM contacts WHERE kind = 'person' ORDER BY id"):
        out[r["id"]] = [r["handle"]]
    for r in conn.execute("SELECT contact_id, handle FROM contact_handles ORDER BY rowid"):
        out.setdefault(r["contact_id"], []).append(r["handle"])
    return out


def set_other_handles(conn, contact_id: int, handles, *, commit: bool = True) -> list[str]:
    """Replace a person's extra numbers / emails. Blank, repeated and main-handle entries
    are dropped; one that belongs to someone else is refused."""
    contact = get_contact(conn, contact_id)
    if contact["kind"] != "person":
        raise UserError("Group chats have one id; extra numbers are for people")
    keep, seen = [], {_norm(contact["handle"])}
    for h in (h.strip() for h in handles):
        if not h or _norm(h) in seen:
            continue
        _check_person_handle_free(conn, h, except_id=contact_id)
        seen.add(_norm(h))
        keep.append(h)
    conn.execute("DELETE FROM contact_handles WHERE contact_id = ?", (contact_id,))
    conn.executemany("INSERT INTO contact_handles (contact_id, handle) VALUES (?, ?)",
                     [(contact_id, h) for h in keep])
    # names of numbers they no longer have go too
    kept = seen
    for gone in set(handle_labels(conn, contact_id)) - kept:
        conn.execute("DELETE FROM handle_labels WHERE contact_id = ? AND handle = ?", (contact_id, gone))
    if commit:
        conn.commit()
    return keep


def _clean(text: str | None) -> str | None:
    """Collapse spaces; empty -> None."""
    return " ".join((text or "").split()) or None


def _check_service(service: str | None) -> str | None:
    """'imessage' / 'sms' as given; 'auto' or None -> None (use what sync-stats detects)."""
    if service in (None, "auto"):
        return None
    if service not in SERVICES:
        raise UserError(f"Service must be one of {', '.join(SERVICES)} or auto")
    return service


def _check_timezone(name: str) -> str | None:
    name = name.strip()
    if not name:
        return None
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise UserError(f"Unknown time zone {name!r}: use a name like America/New_York") from None
    return name


def add_contact(conn, name: str, handle: str, kind: str = "person", notes: str | None = None,
                service: str | None = None, nickname: str | None = None,
                other_handles=(), first_name: str | None = None,
                last_name: str | None = None, labels: dict | None = None) -> int:
    name, handle = name.strip(), handle.strip()
    if not name or not handle:
        raise UserError("Name and handle can't be empty")
    if kind not in ("person", "group"):
        raise UserError("Kind must be person or group")
    service = _check_service(service)
    if service and kind == "group":
        raise UserError("Group chats don't take a service: the chat id already includes it")
    _check_handle_free(conn, kind, handle)
    if kind == "person":
        _check_person_handle_free(conn, handle)
    if kind == "group" and (_clean(first_name) or _clean(last_name)):
        raise UserError("Group chats don't have first or last names")
    cur = conn.execute(
        "INSERT INTO contacts (name, kind, handle, notes, service, nickname, first_name, last_name)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (name, kind, handle, (notes or "").strip() or None, service, _clean(nickname),
         _clean(first_name), _clean(last_name)),
    )
    try:
        if other_handles:
            set_other_handles(conn, cur.lastrowid, other_handles, commit=False)
        if labels:
            set_handle_labels(conn, cur.lastrowid, labels, commit=False)
    except UserError:
        conn.rollback()
        raise
    conn.commit()
    return cur.lastrowid


def edit_contact(conn, contact_id: int, *, name=None, handle=None, notes=None,
                 service=None, timezone=None, wants_personal=None, nickname=None,
                 other_handles=None, first_name=None, last_name=None, send_via=None,
                 llm_private=None, terms=None) -> None:
    """Change fields in place. Changing the handle keeps the same contact (and history).

    Pass notes="" to clear the notes, nickname="" to clear the nickname, first_name="" /
    last_name="" to go back to splitting the full name, service="auto" to go back to the detected service,
    timezone="" to clear the time zone. other_handles replaces the extra numbers / emails.
    send_via: "messages" or "whatsapp" (one-tap send, see onetap.py).
    Pending messages pick up a new handle or service automatically, since both are looked
    up at send time.
    """
    contact = get_contact(conn, contact_id)
    updates = {}
    if name is not None:
        if not name.strip():
            raise UserError("Name can't be empty")
        updates["name"] = name.strip()
    if handle is not None:
        if not handle.strip():
            raise UserError("Handle can't be empty")
        _check_handle_free(conn, contact["kind"], handle.strip(), except_id=contact_id)
        if contact["kind"] == "person":
            _check_person_handle_free(conn, handle.strip(), except_id=contact_id)
        updates["handle"] = handle.strip()
    if notes is not None:
        updates["notes"] = notes.strip() or None
    if service is not None:
        if contact["kind"] == "group" and service != "auto":
            raise UserError("Group chats don't take a service: the chat id already includes it")
        updates["service"] = _check_service(service)
    if timezone is not None:
        updates["timezone"] = _check_timezone(timezone)
    if nickname is not None:
        updates["nickname"] = _clean(nickname)
    for col, value in (("first_name", first_name), ("last_name", last_name)):
        if value is not None:
            if contact["kind"] == "group" and value.strip():
                raise UserError("Group chats don't have first or last names")
            updates[col] = _clean(value)
    if wants_personal is not None:
        updates["wants_personal"] = int(bool(wants_personal))
    if llm_private is not None:
        updates["llm_private"] = int(bool(llm_private))
    if terms is not None:            # "" clears
        updates["terms"] = drafts.check_terms_or_error(terms)
    if send_via is not None or ("handle" in updates and contact["send_via"] == "whatsapp"):
        from .onetap import check_via
        updates["send_via"] = check_via(contact["kind"], updates.get("handle", contact["handle"]),
                                        send_via if send_via is not None else contact["send_via"])
    if not updates and other_handles is None:
        raise UserError("Nothing to change")
    if updates:
        sets = ", ".join(f"{col} = ?" for col in updates)
        conn.execute(f"UPDATE contacts SET {sets} WHERE id = ?", (*updates.values(), contact_id))
    if other_handles is not None or "handle" in updates:
        # re-check the extras against the (possibly new) main handle
        current = other_handles if other_handles is not None else extra_handles(conn, contact_id)
        try:
            set_other_handles(conn, contact_id, current, commit=False)
        except UserError:
            conn.rollback()
            raise
    conn.commit()


def remove_contact(conn, contact_id: int) -> dict:
    """Delete a contact with its occasions, messages (including sent history) and stats."""
    contact = get_contact(conn, contact_id)
    counts = {
        "name": contact["name"],
        "occasions": conn.execute(
            "SELECT COUNT(*) FROM occasions WHERE contact_id = ?", (contact_id,)
        ).fetchone()[0],
        "messages": conn.execute(
            "SELECT COUNT(*) FROM outbox WHERE contact_id = ?", (contact_id,)
        ).fetchone()[0],
    }
    conn.execute("DELETE FROM contacts WHERE id = ?", (contact_id,))  # cascades
    conn.commit()
    return counts


# ---------- occasions ----------

def list_occasions(conn, contact_id: int | None = None):
    sql = """SELECT o.*, c.name FROM occasions o JOIN contacts c ON c.id = o.contact_id"""
    params: tuple = ()
    if contact_id is not None:
        get_contact(conn, contact_id)
        sql += " WHERE o.contact_id = ?"
        params = (contact_id,)
    return conn.execute(sql + " ORDER BY c.name, o.month, o.day", params).fetchall()


def get_occasion(conn, occasion_id: int):
    row = conn.execute("SELECT * FROM occasions WHERE id = ?", (occasion_id,)).fetchone()
    if row is None:
        raise UserError(f"No occasion #{occasion_id}")
    return row


def _parse_date(value: str) -> tuple[int, int, int | None]:
    try:
        return occasions.parse_month_day(value)
    except ValueError as exc:
        raise UserError(str(exc)) from None


def _check_lead_days(lead_days: int) -> None:
    if not 0 <= lead_days <= 365:
        raise UserError("Lead days must be between 0 and 365")


def add_occasion(
    conn,
    contact_id: int,
    kind: str,
    when: str | None = None,
    *,
    label: str | None = None,
    lead_days: int | None = None,
    template: str | None = None,
) -> int:
    """Holidays take their date from the holiday: `add_occasion(conn, 4, "holiday",
    label="Christmas")`. Everything else needs a date (YYYY-MM-DD or MM-DD).

    lead_days defaults to the holiday's own, else 3. Adding a holiday someone already
    gets through a tag makes it theirs directly, so it stays if the tag goes.
    """
    contact = get_contact(conn, contact_id)
    if kind not in OCCASION_KINDS:
        raise UserError(f"Kind must be one of {', '.join(OCCASION_KINDS)}")
    if contact["kind"] == "group" and kind in ("birthday", "anniversary"):
        raise UserError(f"Group chats don't have a {kind}: a group has many people. Add it to "
                        "the person instead, or use a holiday or custom occasion for the group")
    if lead_days is not None:
        _check_lead_days(lead_days)

    holiday_id = None
    if kind == "holiday":
        if not (label or when):
            raise UserError("Which holiday? e.g. crm occasion add 4 holiday Christmas")
        holiday = holidays.find(holidays.load(conn), label or when)  # `occasion add 4 holiday X`
        label, holiday_id = holiday.name, holiday.id
        (month, day), year = holiday.placeholder(), None
        lead_days = holiday.lead_days if lead_days is None else lead_days
        via_tag = conn.execute(
            "SELECT id FROM occasions WHERE contact_id = ? AND holiday_id = ? AND source = 'tag'",
            (contact_id, holiday_id),
        ).fetchone()
        if via_tag:
            conn.execute(
                """UPDATE occasions SET source = 'direct', lead_days = ?,
                     template = COALESCE(?, template) WHERE id = ?""",
                (lead_days, template or None, via_tag["id"]),
            )
            conn.commit()
            return via_tag["id"]
    else:
        if not when:
            raise UserError(f"A {kind} needs a date (YYYY-MM-DD or MM-DD)")
        month, day, year = _parse_date(when)
        label = (label or DEFAULT_LABELS.get(kind) or "").strip()
        if not label:
            raise UserError("A custom occasion needs a --label")
        lead_days = 3 if lead_days is None else lead_days
        if kind == "anniversary":  # their own anniversary replaces one shared from a partner
            for copy in conn.execute("SELECT id FROM occasions WHERE contact_id = ? AND kind = 'anniversary' "
                                     "AND label = ? AND shared_from IS NOT NULL", (contact_id, label)).fetchall():
                _retire_pending(conn, copy["id"], "replaced by their own anniversary")
                conn.execute("DELETE FROM occasions WHERE id = ?", (copy["id"],))

    try:
        cur = conn.execute(
            """INSERT INTO occasions (contact_id, kind, label, month, day, year, lead_days,
                                     template, holiday_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (contact_id, kind, label, month, day, year, lead_days, template or None, holiday_id),
        )
    except Exception as exc:
        if _is_integrity_error(exc):
            raise UserError(f"This contact already has a {kind} occasion called {label!r}") from None
        raise
    if kind == "anniversary":
        from . import family
        family.sync(conn)
    conn.commit()
    return cur.lastrowid


def _retire_pending(conn, occasion_id: int, reason: str) -> int:
    """Skip unsent messages for an occasion whose date changed or that was removed, so an
    approved message can't go out on the old date or for an occasion that's gone."""
    marks = ",".join("?" * len(PENDING))
    cur = conn.execute(
        f"""UPDATE outbox SET status = 'skipped', error = ?, updated_at = datetime('now')
            WHERE occasion_id = ? AND status IN ({marks})""",
        (reason, occasion_id, *PENDING),
    )
    return cur.rowcount


def _skip_messages(conn, ids: list[int], reason: str) -> int:
    for outbox_id in ids:
        conn.execute(
            """UPDATE outbox SET status = 'skipped', error = ?, updated_at = datetime('now')
               WHERE id = ?""",
            (reason, outbox_id),
        )
    return len(ids)


def edit_occasion(
    conn,
    occasion_id: int,
    *,
    when: str | None = None,
    label: str | None = None,
    lead_days: int | None = None,
    template: str | None = None,
) -> int:
    """Change fields in place. Pass template="" to go back to the default template.

    Returns how many pending messages were skipped because the date changed; `crm plan`
    drafts them again for the new date.
    """
    occ = get_occasion(conn, occasion_id)
    if occ["shared_from"] is not None and (when is not None or label is not None):
        owner = conn.execute("SELECT c.name FROM occasions o JOIN contacts c ON c.id = o.contact_id "
                             "WHERE o.id = ?", (occ["shared_from"],)).fetchone()
        raise UserError(f"This anniversary is shared from {owner[0] if owner else 'their partner'}: "
                        "change the date there")
    updates: dict = {}
    if when is not None:
        if occ["kind"] == "holiday":
            raise UserError("A holiday's date comes from the holiday: change it for everyone "
                            "with crm holiday edit")
        updates["month"], updates["day"], updates["year"] = _parse_date(when)
    if label is not None:
        if occ["kind"] == "holiday":
            raise UserError("Remove and re-add to switch a contact to a different holiday")
        if not label.strip():
            raise UserError("Label can't be empty")
        updates["label"] = label.strip()
    if lead_days is not None:
        _check_lead_days(lead_days)
        updates["lead_days"] = lead_days
    if template is not None:
        updates["template"] = template or None
    if not updates:
        raise UserError("Nothing to change")

    sets = ", ".join(f"{col} = ?" for col in updates)
    try:
        conn.execute(f"UPDATE occasions SET {sets} WHERE id = ?", (*updates.values(), occasion_id))
    except Exception as exc:
        if _is_integrity_error(exc):
            raise UserError(f"This contact already has a {occ['kind']} called {label!r}") from None
        raise
    date_changed = (updates.get("month", occ["month"]), updates.get("day", occ["day"])) != (
        occ["month"],
        occ["day"],
    )
    retired = _retire_pending(conn, occasion_id, "occasion date changed") if date_changed else 0
    if occ["kind"] == "anniversary":
        from . import family
        family.sync(conn)   # a partner's shared copy follows
    conn.commit()
    return retired


def remove_occasion(conn, occasion_id: int) -> int:
    """Delete an occasion. Returns how many pending messages were skipped. Sent history
    stays in the outbox. A holiday someone got through a tag is excluded for them, so
    the tag doesn't give it back (`crm holiday include` undoes that)."""
    occ = get_occasion(conn, occasion_id)
    if occ["source"] == "tag":
        conn.execute(
            "INSERT OR IGNORE INTO holiday_exclusions (holiday_id, contact_id) VALUES (?, ?)",
            (occ["holiday_id"], occ["contact_id"]),
        )
    retired = _retire_pending(conn, occasion_id, "occasion removed")
    from . import family
    if occ["shared_from"] is not None:
        family.stop_sharing(conn, occ)
    for copy in conn.execute("SELECT id FROM occasions WHERE shared_from = ?", (occasion_id,)).fetchall():
        retired += _retire_pending(conn, copy["id"], "occasion removed")
    conn.execute("DELETE FROM occasions WHERE id = ?", (occasion_id,))
    if occ["kind"] == "anniversary":
        family.sync(conn)
    conn.commit()
    return retired


# ---------- holidays ----------

def list_holidays(conn) -> list[tuple[holidays.Holiday, int]]:
    """Every holiday with how many contacts have it."""
    counts = dict(conn.execute(
        "SELECT holiday_id, COUNT(*) FROM occasions WHERE holiday_id IS NOT NULL GROUP BY holiday_id"
    ).fetchall())
    return [(h, counts.get(h.id, 0)) for h in holidays.load(conn)]


def get_holiday(conn, key: str) -> holidays.Holiday:
    return holidays.find(holidays.load(conn), key)


def _check_holiday_name(conn, name: str, except_id: int | None = None) -> str:
    name = " ".join(name.split())
    if not name:
        raise UserError("Holiday name can't be empty")
    if name.isdigit():
        raise UserError("A holiday name can't be just a number (numbers are holiday ids)")
    for h in holidays.load(conn):
        if h.id != except_id and holidays.normalize(h.name) == holidays.normalize(name):
            raise UserError(f"There's already a holiday called {h.name!r} (#{h.id})")
    return name


def _rule_columns(date_value=None, rule=None, listed=False) -> dict:
    """The holidays columns for one of: a fixed MM-DD, a weekday rule, or listed."""
    if (date_value is not None) + (rule is not None) + bool(listed) > 1:
        raise UserError("Give only one of --date, --rule or --listed")
    if date_value is not None:
        month, day, year = _parse_date(date_value)
        if year is not None:
            raise UserError("A fixed holiday takes MM-DD (it repeats every year). For a date "
                            "that changes each year, use --listed YYYY-MM-DD ...")
        return {"rule": "fixed", "month": month, "day": day, "weekday": None, "nth": None}
    if rule is not None:
        nth, weekday, month = holidays.parse_rule(rule)
        return {"rule": "weekday", "month": month, "day": None, "weekday": weekday, "nth": nth}
    if listed:
        return {"rule": "listed", "month": None, "day": None, "weekday": None, "nth": None}
    return {}


def _parse_listed(values) -> dict[int, date]:
    by_year: dict[int, date] = {}
    for value in values:
        when = holidays.parse_listed_date(value)
        if when.year in by_year:
            raise UserError(f"Two dates for {when.year}: a holiday has one date per year")
        by_year[when.year] = when
    return by_year


def _store_dates(conn, holiday_id: int, by_year: dict[int, date]) -> None:
    for when in by_year.values():
        conn.execute(
            """INSERT INTO holiday_dates (holiday_id, year, month, day) VALUES (?, ?, ?, ?)
               ON CONFLICT(holiday_id, year) DO UPDATE SET month = excluded.month,
                 day = excluded.day""",
            (holiday_id, when.year, when.month, when.day),
        )


def add_holiday(conn, name: str, *, date_value: str | None = None, rule: str | None = None,
                listed: list[str] | None = None, greeting: str | None = None,
                lead_days: int = 3) -> int:
    """Exactly one of: date_value="03-14" (fixed), rule="4th thu nov" (weekday), or
    listed=["2026-11-08", ...] (dates per year; [] to add them later)."""
    name = _check_holiday_name(conn, name)
    columns = _rule_columns(date_value, rule, listed is not None)
    if not columns:
        raise UserError("Give the holiday's date: --date MM-DD, --rule \"4th thu nov\" or "
                        "--listed YYYY-MM-DD ...")
    by_year = _parse_listed(listed or [])
    _check_lead_days(lead_days)
    cur = conn.execute(
        """INSERT INTO holidays (name, rule, month, day, weekday, nth, greeting, lead_days)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (name, columns["rule"], columns["month"], columns["day"], columns["weekday"],
         columns["nth"], (greeting or "").strip() or None, lead_days),
    )
    _store_dates(conn, cur.lastrowid, by_year)
    conn.commit()
    return cur.lastrowid


def edit_holiday(conn, key: str, *, name: str | None = None, greeting: str | None = None,
                 date_value: str | None = None, rule: str | None = None, listed: bool = False,
                 add_dates=(), remove_years=(), lead_days: int | None = None,
                 send_at: str | None = None, send_exact: bool | None = None) -> int:
    """Change a holiday for everyone who has it. Pass greeting="" for the default greeting,
    send_at="" (or "default") to go back to the daily run time. send_exact: its messages
    all go at exactly send_at (True), or spread out like the daily run (False).
    A new lead_days applies to everyone still on the old default (not to people whose
    lead days were changed with `crm occasion edit`).

    Returns how many pending messages were skipped because they're no longer on one of
    the holiday's dates; `crm plan` drafts them again for the new date.
    """
    holiday = get_holiday(conn, key)
    columns = _rule_columns(date_value, rule, listed)
    new_rule = columns.get("rule", holiday.rule)
    if (add_dates or remove_years) and new_rule != "listed":
        raise UserError(f"{holiday.name} isn't a listed holiday: --add-date and --remove-year "
                        "only apply to holidays with a date per year")
    by_year = _parse_listed(add_dates)
    if not (name is not None or greeting is not None or columns or by_year or remove_years
            or lead_days is not None or send_at is not None or send_exact is not None):
        raise UserError("Nothing to change")
    if send_at is not None:
        conn.execute("UPDATE holidays SET send_at = ? WHERE id = ?",
                     (holidays.parse_send_at(send_at), holiday.id))
    if send_exact is not None:
        conn.execute("UPDATE holidays SET send_exact = ? WHERE id = ?", (int(send_exact), holiday.id))
    if lead_days is not None:
        _check_lead_days(lead_days)
        conn.execute("UPDATE holidays SET lead_days = ? WHERE id = ?", (lead_days, holiday.id))
        conn.execute("UPDATE occasions SET lead_days = ? WHERE holiday_id = ? AND lead_days = ?",
                     (lead_days, holiday.id, holiday.lead_days))

    if name is not None:
        name = _check_holiday_name(conn, name, except_id=holiday.id)
        conn.execute("UPDATE holidays SET name = ? WHERE id = ?", (name, holiday.id))
        conn.execute("UPDATE occasions SET label = ? WHERE holiday_id = ?", (name, holiday.id))
    if greeting is not None:
        conn.execute("UPDATE holidays SET greeting = ? WHERE id = ?",
                     (greeting.strip() or None, holiday.id))
    if columns:
        sets = ", ".join(f"{col} = ?" for col in columns)
        conn.execute(f"UPDATE holidays SET {sets} WHERE id = ?", (*columns.values(), holiday.id))
    _store_dates(conn, holiday.id, by_year)
    for year in remove_years:
        conn.execute("DELETE FROM holiday_dates WHERE holiday_id = ? AND year = ?",
                     (holiday.id, year))

    updated = get_holiday(conn, str(holiday.id))
    month, day = updated.placeholder()
    conn.execute("UPDATE occasions SET month = ?, day = ? WHERE holiday_id = ?",
                 (month, day, holiday.id))
    retired = _skip_messages(conn, _off_date_messages(conn, updated), "holiday date changed")
    conn.commit()
    return retired


def _off_date_messages(conn, holiday: holidays.Holiday) -> list[int]:
    """Pending messages for this holiday whose date isn't the holiday's date that year."""
    marks = ",".join("?" * len(PENDING))
    rows = conn.execute(
        f"""SELECT x.id, x.send_on FROM outbox x JOIN occasions o ON o.id = x.occasion_id
            WHERE o.holiday_id = ? AND x.status IN ({marks})""",
        (holiday.id, *PENDING),
    ).fetchall()
    stale = []
    for row in rows:
        send_on = date.fromisoformat(row["send_on"])
        if holiday.on(send_on.year) != send_on:
            stale.append(row["id"])
    return stale


def remove_holiday(conn, key: str, *, force: bool = False) -> dict:
    """Delete a holiday. If contacts have it, needs force=True, which also removes it from
    them (their unsent messages for it are skipped; sent history is kept)."""
    holiday = get_holiday(conn, key)
    occasion_ids = [r[0] for r in conn.execute(
        "SELECT id FROM occasions WHERE holiday_id = ?", (holiday.id,)
    )]
    if occasion_ids and not force:
        raise UserError(f"{len(occasion_ids)} contact(s) have {holiday.name}. Add --force to "
                        "remove it from them too (unsent messages are skipped, sent history "
                        "is kept)")
    retired = sum(_retire_pending(conn, oid, "holiday removed") for oid in occasion_ids)
    conn.execute("DELETE FROM occasions WHERE holiday_id = ?", (holiday.id,))
    conn.execute("DELETE FROM holidays WHERE id = ?", (holiday.id,))
    conn.commit()
    return {"name": holiday.name, "occasions": len(occasion_ids), "retired": retired}


def holiday_warnings(conn, today: date) -> list[str]:
    """Holidays that contacts have but that have no upcoming date listed."""
    used = {r[0] for r in conn.execute(
        "SELECT DISTINCT holiday_id FROM occasions WHERE holiday_id IS NOT NULL"
    )}
    return [
        f'{h.name} has no date listed after {today}: add one with '
        f'crm holiday edit "{h.name}" --add-date YYYY-MM-DD'
        for h in holidays.load(conn)
        if h.id in used and h.next_on(today) is None
    ]
