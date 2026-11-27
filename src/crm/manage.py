"""Add, edit and remove contacts and occasions without re-importing the CSV.

Errors a user can cause (unknown id, duplicate handle, bad date) raise UserError with a
message meant to be printed as-is.
"""

from __future__ import annotations

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import occasions
from .sender import SERVICES

DEFAULT_LABELS = {"birthday": "Birthday", "anniversary": "Anniversary"}
OCCASION_KINDS = ("birthday", "anniversary", "holiday", "custom")
PENDING = ("draft", "approved", "failed")  # outbox states that could still be sent


class UserError(ValueError):
    pass


def _is_integrity_error(exc: Exception) -> bool:
    # sqlite3 and sqlcipher3 each have their own IntegrityError class, unrelated by type
    return type(exc).__name__ == "IntegrityError"


# ---------- contacts ----------

def list_contacts(conn):
    return conn.execute(
        """SELECT c.id, c.name, c.kind, c.handle, c.notes, c.service, c.timezone,
                  s.service AS detected_service, COUNT(o.id) AS occasions
           FROM contacts c
           LEFT JOIN occasions o ON o.contact_id = c.id
           LEFT JOIN contact_stats s ON s.contact_id = c.id
           GROUP BY c.id ORDER BY c.name"""
    ).fetchall()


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
                service: str | None = None) -> int:
    name, handle = name.strip(), handle.strip()
    if not name or not handle:
        raise UserError("Name and handle can't be empty")
    if kind not in ("person", "group"):
        raise UserError("Kind must be person or group")
    service = _check_service(service)
    if service and kind == "group":
        raise UserError("Group chats don't take a service: the chat id already includes it")
    _check_handle_free(conn, kind, handle)
    cur = conn.execute(
        "INSERT INTO contacts (name, kind, handle, notes, service) VALUES (?, ?, ?, ?, ?)",
        (name, kind, handle, (notes or "").strip() or None, service),
    )
    conn.commit()
    return cur.lastrowid


def edit_contact(conn, contact_id: int, *, name=None, handle=None, notes=None,
                 service=None, timezone=None) -> None:
    """Change fields in place. Changing the handle keeps the same contact (and history).

    Pass notes="" to clear the notes, service="auto" to go back to the detected service,
    timezone="" to clear the time zone. Pending messages pick up a new handle or service
    automatically, since both are looked up at send time.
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
        updates["handle"] = handle.strip()
    if notes is not None:
        updates["notes"] = notes.strip() or None
    if service is not None:
        if contact["kind"] == "group" and service != "auto":
            raise UserError("Group chats don't take a service: the chat id already includes it")
        updates["service"] = _check_service(service)
    if timezone is not None:
        updates["timezone"] = _check_timezone(timezone)
    if not updates:
        raise UserError("Nothing to change")
    sets = ", ".join(f"{col} = ?" for col in updates)
    conn.execute(f"UPDATE contacts SET {sets} WHERE id = ?", (*updates.values(), contact_id))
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
    lead_days: int = 3,
    template: str | None = None,
) -> int:
    """Holidays take their date from the holiday list: `add_occasion(conn, 4, "holiday",
    label="Christmas")`. Everything else needs a date (YYYY-MM-DD or MM-DD)."""
    get_contact(conn, contact_id)
    if kind not in OCCASION_KINDS:
        raise UserError(f"Kind must be one of {', '.join(OCCASION_KINDS)}")
    _check_lead_days(lead_days)

    if kind == "holiday":
        label = label or when  # allow `occasion add 4 holiday Christmas`
        if label not in occasions.FIXED_HOLIDAYS:
            raise UserError(f"Unknown holiday {label!r}. Known: {', '.join(occasions.FIXED_HOLIDAYS)}")
        (month, day), year = occasions.FIXED_HOLIDAYS[label], None
    else:
        if not when:
            raise UserError(f"A {kind} needs a date (YYYY-MM-DD or MM-DD)")
        month, day, year = _parse_date(when)
        label = (label or DEFAULT_LABELS.get(kind) or "").strip()
        if not label:
            raise UserError("A custom occasion needs a --label")

    try:
        cur = conn.execute(
            """INSERT INTO occasions (contact_id, kind, label, month, day, year, lead_days, template)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (contact_id, kind, label, month, day, year, lead_days, template or None),
        )
    except Exception as exc:
        if _is_integrity_error(exc):
            raise UserError(f"This contact already has a {kind} occasion called {label!r}") from None
        raise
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
    updates: dict = {}
    if when is not None:
        if occ["kind"] == "holiday":
            raise UserError("A holiday's date comes from the holiday list and can't be changed here")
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
    conn.commit()
    return retired


def remove_occasion(conn, occasion_id: int) -> int:
    """Delete an occasion. Returns how many pending messages were skipped. Sent history
    stays in the outbox."""
    get_occasion(conn, occasion_id)
    retired = _retire_pending(conn, occasion_id, "occasion removed")
    conn.execute("DELETE FROM occasions WHERE id = ?", (occasion_id,))
    conn.commit()
    return retired
