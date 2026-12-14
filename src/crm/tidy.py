"""Monthly tidy-up: suggest archiving people you've fallen out of touch with, and adding
people you talk to who aren't contacts.

Archiving keeps everything (messages, notes, family, gifts) but stops drafts and reach-out
reminders and takes them out of lists and reports; one click brings them back. Nothing is
ever removed by a suggestion.

Archive suggestions: no message (either way), call or logged catch-up for longer than your
cutoff (Settings, default 12 months). People with a birthday or anniversary you keep, or a
protected tag (e.g. family), have their own, longer cutoff (default 3 years, or never).
Someone with an open follow-up reminder or a message waiting isn't suggested. Answering
"keep" starts the clock again from that day.

Add suggestions come from Messages: dates and counts only (never text), one-to-one chats
with numbers and emails that aren't contacts, two-way (you sent and they replied, at least
twice each in the last 3 months), and over a minimum (default 10 messages) or clearly
rising. Hints: messages on a holiday, or on about the same date two years running (maybe a
birthday). "Not this one" is never asked again. Names only if you look them up in the
Contacts app.
"""

from __future__ import annotations

import json
from datetime import date, timedelta

from . import chatdb, holidays, manage, notes, prefs
from .config import Settings
from .errors import UserError

ADD_WINDOW = 90           # days counted for "you talk to them"


def _months_ago(today: date, months: int) -> date:
    y, m = divmod(today.year * 12 + today.month - 1 - months, 12)
    return date(y, m + 1, min(today.day, 28))


def _setting(conn, key: str) -> int:
    return int(prefs.load(conn)[key])


# ---------- archive ----------

def archive(conn, contact_id: int) -> int:
    """Archive someone. Their unsent messages are skipped (returns how many)."""
    c = manage.get_contact(conn, contact_id)
    if c["archived_at"]:
        raise UserError(f"{c['name']} is already archived")
    conn.execute("UPDATE contacts SET archived_at = datetime('now') WHERE id = ?", (contact_id,))
    skipped = conn.execute(
        """UPDATE outbox SET status = 'skipped', error = 'contact archived', updated_at = datetime('now')
           WHERE contact_id = ? AND status IN ('draft', 'approved', 'failed')""", (contact_id,)).rowcount
    conn.execute("DELETE FROM tidy_suggestions WHERE kind = 'archive' AND key = ?", (str(contact_id),))
    conn.commit()
    return skipped


def unarchive(conn, contact_id: int) -> None:
    c = manage.get_contact(conn, contact_id)
    if not c["archived_at"]:
        raise UserError(f"{c['name']} isn't archived")
    conn.execute("UPDATE contacts SET archived_at = NULL WHERE id = ?", (contact_id,))
    # back on the clock from today, so they aren't suggested again straight away
    _decide(conn, "archive", str(contact_id), "keep", date.today())


def archived(conn) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT id, name, handle, archived_at FROM contacts WHERE archived_at IS NOT NULL ORDER BY name")]


def _protected(conn) -> set[int]:
    with_dates = {r[0] for r in conn.execute(
        "SELECT DISTINCT contact_id FROM occasions WHERE kind IN ('birthday', 'anniversary') AND shared_from IS NULL")}
    tagged = {r[0] for r in conn.execute(
        "SELECT ct.contact_id FROM contact_tags ct JOIN tags t ON t.id = ct.tag_id WHERE t.protected = 1")}
    return with_dates | tagged


def archive_candidates(conn, today: date) -> list[dict]:
    """People past their cutoff, longest silence first."""
    normal, longer = _setting(conn, "tidy_archive_months"), _setting(conn, "tidy_protected_months")
    protected = _protected(conn)
    touched = notes.last_touches(conn, today)
    kept = {r["key"]: r["decided_on"] for r in conn.execute(
        "SELECT key, decided_on FROM tidy_decisions WHERE kind = 'archive' AND decision = 'keep'")}
    busy = {r[0] for r in conn.execute(
        """SELECT contact_id FROM reminders WHERE done_at IS NULL
           UNION SELECT contact_id FROM outbox WHERE status IN ('draft', 'approved')""")}
    added = {r[0]: r[1][:10] for r in conn.execute("SELECT id, created_at FROM contacts")}
    out = []
    for c in manage.list_contacts(conn):
        if c["kind"] != "person" or c["id"] in busy or c["is_me"]:
            continue
        is_protected = c["id"] in protected
        # protected people never wait less than everyone else (a shorter "longer" cutoff is raised)
        months = (longer and max(longer, normal)) if is_protected else normal
        if not months:
            continue
        last = max(filter(None, [(c["last_contact"] or "")[:10], touched.get(c["id"]) or ""]), default="")
        clock = max(last, added.get(c["id"], ""), kept.get(str(c["id"]), ""))
        if clock and clock >= _months_ago(today, months).isoformat():
            continue
        out.append({"contact_id": c["id"], "name": c["name"], "last_contact": last or None,
                    "protected": is_protected, "months": months})
    out.sort(key=lambda r: r["last_contact"] or "")
    return out


# ---------- add ----------

def _holiday_days(conn, years: set[int]) -> dict[str, str]:
    out = {}
    for h in holidays.load(conn):
        for y in years:
            if (d := h.on(y)) is not None:
                out[d.isoformat()] = h.name
    return out


def add_candidates(conn, settings: Settings, today: date) -> list[dict]:
    """Numbers and emails you talk to that aren't contacts, most messages first."""
    minimum = _setting(conn, "tidy_add_min")
    if not minimum:
        return []
    never = {r[0] for r in conn.execute("SELECT key FROM tidy_decisions WHERE kind = 'add' AND decision = 'not'")}
    activity = chatdb.unknown_activity(conn, settings, today)
    start = (today - timedelta(days=ADD_WINDOW)).isoformat()
    before = (today - timedelta(days=2 * ADD_WINDOW)).isoformat()
    years = {today.year - 2, today.year - 1, today.year}
    holiday_on = _holiday_days(conn, years)
    out = []
    for handle, days in activity.items():
        if handle in never or not (handle.startswith("+") or "@" in handle):
            continue      # short codes (banks, deliveries, 2FA) are digits only
        sent = sum(s for d, (s, _) in days.items() if d >= start)
        got = sum(r for d, (_, r) in days.items() if d >= start)
        earlier = sum(s + r for d, (s, r) in days.items() if before <= d < start)
        if sent < 2 or got < 2:
            continue      # two-way only
        rising = sent + got >= minimum / 2 and sent + got > 2 * earlier
        if sent + got < minimum and not rising:
            continue
        hints = sorted({f"messages on {holiday_on[d]}" for d, (s, _) in days.items() if s and d in holiday_on})
        out.append({"handle": handle, "sent": sent, "received": got, "rising": rising and earlier > 0,
                    "hints": hints + _same_date_hint(days)})
    out.sort(key=lambda r: -(r["sent"] + r["received"]))
    return out


def _same_date_hint(days: dict[str, tuple[int, int]]) -> list[str]:
    """You messaged them on about the same date two years running, in a year when you
    didn't talk often (otherwise every date repeats)."""
    by_year: dict[int, set[date]] = {}
    for d, (s, _) in days.items():
        if s:
            by_year.setdefault(int(d[:4]), set()).add(date.fromisoformat(d))
    years = sorted(y for y, ds in by_year.items() if len(ds) <= 40)
    for a, b in zip(years, years[1:], strict=False):
        if b != a + 1:
            continue
        for d in sorted(by_year[a]):
            try:
                near = {d.replace(year=b) + timedelta(days=k) for k in (-1, 0, 1)}
            except ValueError:     # Feb 29
                continue
            if near & by_year[b]:
                return [f"messages around {d:%b} {d.day} two years running (a birthday?)"]
    return []


# ---------- this month's list ----------

def refresh(conn, settings: Settings, today: date) -> dict:
    """Make this month's suggestions (replacing last month's). Add suggestions need Full
    Disk Access to read Messages; without it, only archive ones are made."""
    conn.execute("DELETE FROM tidy_suggestions")
    made = today.isoformat()
    for r in archive_candidates(conn, today):
        conn.execute("INSERT INTO tidy_suggestions (kind, key, detail, made_on) VALUES ('archive', ?, ?, ?)",
                     (str(r["contact_id"]), json.dumps({k: r[k] for k in ("last_contact", "protected", "months")}),
                      made))
    problem = None
    try:
        for r in add_candidates(conn, settings, today):
            conn.execute("INSERT INTO tidy_suggestions (kind, key, detail, made_on) VALUES ('add', ?, ?, ?)",
                         (r["handle"], json.dumps({k: r[k] for k in ("sent", "received", "rising", "hints")}), made))
    except Exception as exc:          # no Full Disk Access, or no Messages history
        problem = f"couldn't read Messages for people to add ({type(exc).__name__})"
    conn.commit()
    return {"made_on": made, "problem": problem}


def due_this_month(conn, today: date) -> bool:
    """The first daily run of a month makes the list."""
    return conn.execute("SELECT 1 FROM tidy_runs WHERE month = ?", (today.isoformat()[:7],)).fetchone() is None


def mark_ran(conn, today: date) -> None:
    conn.execute("INSERT OR IGNORE INTO tidy_runs (month) VALUES (?)", (today.isoformat()[:7],))
    conn.commit()


def suggestions(conn) -> dict:
    """This month's list, without the ones you've answered or acted on since."""
    archive_rows, add_rows = [], []
    known = {chatdb.normalize_handle(h) for hs in manage.all_handles(conn).values() for h in hs}
    decided = {(r[0], r[1]) for r in conn.execute("SELECT kind, key FROM tidy_decisions")}
    made_on = None
    for r in conn.execute("SELECT * FROM tidy_suggestions ORDER BY rowid"):
        made_on = r["made_on"]
        detail = json.loads(r["detail"])
        if r["kind"] == "archive":
            c = conn.execute("SELECT id, name, archived_at FROM contacts WHERE id = ?", (int(r["key"]),)).fetchone()
            kept_since = conn.execute("SELECT 1 FROM tidy_decisions WHERE kind = 'archive' AND key = ? "
                                      "AND decided_on >= ?", (r["key"], r["made_on"])).fetchone()
            if c and not c["archived_at"] and not kept_since:
                archive_rows.append({"contact_id": c["id"], "name": c["name"], **detail})
        elif ("add", r["key"]) not in decided and r["key"] not in known:
            add_rows.append({"handle": r["key"], **detail})
    return {"made_on": made_on, "archive": archive_rows, "add": add_rows}


def _decide(conn, kind: str, key: str, decision: str, today: date) -> None:
    conn.execute("""INSERT INTO tidy_decisions (kind, key, decision, decided_on) VALUES (?, ?, ?, ?)
                    ON CONFLICT (kind, key) DO UPDATE SET decision = excluded.decision,
                                                          decided_on = excluded.decided_on""",
                 (kind, key, decision, today.isoformat()))
    conn.commit()


def keep(conn, contact_id: int, today: date) -> None:
    """Not archiving them: not suggested again until the cutoff passes again from today."""
    manage.get_contact(conn, contact_id)
    _decide(conn, "archive", str(contact_id), "keep", today)


def not_this_one(conn, handle: str, today: date) -> None:
    """Never suggest adding this number or email."""
    key = chatdb.normalize_handle(handle)
    if not key:
        raise UserError("No number or email given")
    _decide(conn, "add", key, "not", today)


def add(conn, settings: Settings, handle: str, name: str) -> int:
    """Add a suggested number or email as a contact."""
    return manage.add_contact(conn, name, handle)


def names_from_contacts(handles) -> dict[str, str]:
    """Names for suggested numbers from the Contacts app on this Mac. Only when you ask
    (it reads the Contacts app); nothing is stored."""
    from . import maccontacts
    wanted = {chatdb.normalize_handle(h) for h in handles}
    out = {}
    for p in maccontacts.read():
        name = p.get("name") or " ".join(filter(None, [p.get("first"), p.get("last")]))
        for value, _ in (p.get("phones") or []) + (p.get("emails") or []):
            key = chatdb.normalize_handle(value or "")
            if key in wanted and name:
                out.setdefault(key, name)
    return out


def digest(conn, *, reply: bool = False) -> str:
    """The monthly "Tidy up" section (only when there's something to say)."""
    s = suggestions(conn)
    if not s["archive"] and not s["add"]:
        return ""
    lines = ["Tidy up (monthly):"]
    for r in s["archive"][:8]:
        when = f"last in touch {r['last_contact']}" if r.get("last_contact") else "never in touch"
        lines.append(f"  archive? #{r['contact_id']} {r['name']} ({when})")
    if len(s["archive"]) > 8:
        lines.append(f"  … and {len(s['archive']) - 8} more to archive")
    for r in s["add"][:5]:
        extra = f"; {', '.join(r['hints'])}" if r.get("hints") else ""
        lines.append(f"  add? {r['handle']} ({r['sent']} sent, {r['received']} received in 3 months{extra})")
    if len(s["add"]) > 5:
        lines.append(f"  … and {len(s['add']) - 5} more to add")
    lines.append("Reply archive 4 or keep 4, or see Suggestions in the app." if reply
                 else "crm tidy archive 4 / keep 4, or Suggestions in the app.")
    return "\n".join(lines)
