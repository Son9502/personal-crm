"""Read-only, counts-only WhatsApp activity, from the WhatsApp desktop app on this Mac.

What's read, and only this:
- ChatStorage.sqlite: per one-to-one chat, its id (the other person's number, or a
  private "LID" id) and, per message, when it was sent and whether it was yours. Never
  the text (ZTEXT and the last-message preview are never selected), never group chats.
- To turn a LID chat into a phone number: LID.sqlite's number/LID pairs and
  ContactsV2.sqlite's LID and WhatsApp-id columns (not names or anything else).

Matched to contacts by phone number, like Messages. Stored apart from the Messages counts
(whatsapp_* tables) and added to them by the all_* views, so "in touch" covers both and
reports can show each. WhatsApp Business is read too if its folder is there.

Best-effort: WhatsApp's layout is undocumented. If it changes, sync raises WhatsAppError
and only WhatsApp counting stops; Messages counting and everything else carry on.
Needs Full Disk Access (or the "access data from other apps" permission) to read.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from .chatdb import ACTIVITY_MONTHS, _month_start, _to_apple, apple_time_to_iso, normalize_handle
from .config import Settings

CHATS = "ChatStorage.sqlite"
# Not messages: system notices ("security code changed", "messages are end-to-end
# encrypted", group events). Everything else counts, like Messages: text, photos, voice,
# stickers, calls in the chat, ...
SYSTEM_TYPES = (6, 10)
PERSON = 0  # ZSESSIONTYPE of a one-to-one chat (1 = group, 2 = broadcast, 3 = status)

_NEEDED = {
    "ZWACHATSESSION": {"Z_PK", "ZCONTACTJID", "ZSESSIONTYPE"},
    "ZWAMESSAGE": {"ZCHATSESSION", "ZISFROMME", "ZMESSAGEDATE", "ZMESSAGETYPE"},
}
_ONE_TO_ONE = f"""
FROM ZWAMESSAGE m JOIN ZWACHATSESSION s ON s.Z_PK = m.ZCHATSESSION
WHERE s.ZSESSIONTYPE = {PERSON} AND COALESCE(m.ZMESSAGETYPE, 0) NOT IN ({", ".join(map(str, SYSTEM_TYPES))})
  AND m.ZMESSAGEDATE IS NOT NULL"""
# Per chat per local day. ZMESSAGEDATE is seconds since 2001-01-01 UTC.
_DAYS_SQL = f"""
SELECT s.ZCONTACTJID AS jid,
       strftime('%Y-%m-%d', m.ZMESSAGEDATE + 978307200, 'unixepoch', 'localtime') AS day,
       SUM(m.ZISFROMME = 1) AS sent, SUM(m.ZISFROMME = 0) AS received
{_ONE_TO_ONE} AND m.ZMESSAGEDATE >= ?
GROUP BY jid, day"""
_LAST_SQL = f"""
SELECT s.ZCONTACTJID AS jid,
       MAX(CASE WHEN m.ZISFROMME = 1 THEN m.ZMESSAGEDATE END) AS last_sent,
       MAX(CASE WHEN m.ZISFROMME = 0 THEN m.ZMESSAGEDATE END) AS last_received
{_ONE_TO_ONE}
GROUP BY jid"""


class WhatsAppError(RuntimeError):
    """WhatsApp's database is there but couldn't be read as expected."""


@dataclass(frozen=True)
class Result:
    databases: int = 0   # WhatsApp databases found (WhatsApp, WhatsApp Business)
    chats: int = 0       # one-to-one chats with messages in the window
    contacts: int = 0    # contacts with WhatsApp activity in the window
    no_number: int = 0   # chats with a private id (LID) that couldn't be turned into a number


def databases(settings: Settings) -> list[Path]:
    return [d / CHATS for d in settings.whatsapp_dirs if (d / CHATS).is_file()]


def _open(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def _columns(src, table: str) -> set[str]:
    return {r[1] for r in src.execute(f"PRAGMA table_info({table})")}


def _check_layout(src, path: Path) -> None:
    for table, needed in _NEEDED.items():
        missing = needed - _columns(src, table)
        if missing:
            raise WhatsAppError(f"{path.name}: {table} has no {', '.join(sorted(missing))} "
                                "(a WhatsApp update changed its layout)")


def lid_numbers(folder: Path) -> dict[str, str]:
    """Private id (LID, "123@lid" and "123") -> phone number, from WhatsApp's own pairs and
    its copy of your address book. Only the id and number columns are read."""
    out: dict[str, str] = {}
    sources = (("LID.sqlite", "ZWAPHONENUMBERLIDPAIR", "ZLID", ("ZPHONENUMBER",)),
               ("ContactsV2.sqlite", "ZWAADDRESSBOOKCONTACT", "ZLID", ("ZWHATSAPPID", "ZPHONENUMBER")))
    for name, table, lid_col, number_cols in sources:
        path = folder / name
        if not path.is_file():
            continue
        try:
            src = _open(path)
            try:
                have = _columns(src, table)
                numbers = [c for c in number_cols if c in have]
                if lid_col not in have or not numbers:
                    continue
                pick = numbers[0] if len(numbers) == 1 else f"COALESCE({', '.join(numbers)})"
                for lid, number in src.execute(
                        f"SELECT {lid_col}, {pick} FROM {table} WHERE {lid_col} IS NOT NULL AND {pick} IS NOT NULL"):
                    lid = str(lid)
                    out.setdefault(lid, str(number))
                    out.setdefault(lid.split("@")[0], str(number))
            finally:
                src.close()
        except sqlite3.Error:
            continue  # only a nicety: LID chats stay unmatched
    return out


def chat_key(jid: str | None, lids: dict[str, str]) -> str | None:
    """A chat id as a normalized phone number, or None if it has none we can find."""
    if not jid or "@" not in jid:
        return None
    user, domain = jid.split("@", 1)
    if domain == "lid":
        number = lids.get(jid) or lids.get(user)
        if not number:
            return None
        return chat_key(number if "@" in number else f"{number}@s.whatsapp.net", {})
    if domain in ("s.whatsapp.net", "c.us"):
        digits = "".join(ch for ch in user if ch.isdigit())
        return normalize_handle("+" + digits) if len(digits) >= 7 else None   # always international
    return None


def _read(path: Path, since: int) -> tuple[list, list, dict[str, str]]:
    try:
        src = _open(path)
        try:
            _check_layout(src, path)
            days = src.execute(_DAYS_SQL, (since,)).fetchall()
            last = src.execute(_LAST_SQL).fetchall()
        finally:
            src.close()
    except sqlite3.Error as exc:
        raise WhatsAppError(f"couldn't read {path.name}: {exc}") from exc
    return days, last, lid_numbers(path.parent)


def sync(conn, settings: Settings, today: date | None = None, months: int = ACTIVITY_MONTHS) -> Result:
    """Refill WhatsApp's daily and monthly counts for the last `months` months, and each
    contact's last WhatsApp message each way. Nothing changes when no WhatsApp database
    is found (WhatsApp not installed, or counting turned off)."""
    paths = databases(settings)
    if not paths:
        return Result()
    today = today or date.today()
    start = _month_start(today, months - 1)
    first_day = start.isoformat()
    since = _to_apple(datetime(start.year, start.month, 1, tzinfo=UTC) - timedelta(days=1), False)

    per_day: dict[str, dict[str, list[int]]] = {}    # number -> day -> [sent, received]
    last: dict[str, list] = {}                         # number -> [last sent, last received]
    chats, no_number = set(), set()
    for path in paths:
        days, lasts, lids = _read(path, since)
        for jid, day, sent, received in days:
            if not day or day < first_day:
                continue
            chats.add((path, jid))
            key = chat_key(jid, lids)
            if key is None:
                no_number.add((path, jid))
                continue
            counts = per_day.setdefault(key, {}).setdefault(day, [0, 0])
            counts[0] += sent or 0
            counts[1] += received or 0
        for jid, last_sent, last_received in lasts:
            key = chat_key(jid, lids)
            if key is None:
                continue
            entry = last.setdefault(key, [None, None])
            entry[0] = max(filter(None, (entry[0], last_sent)), default=None)
            entry[1] = max(filter(None, (entry[1], last_received)), default=None)

    from .manage import all_handles
    handles = all_handles(conn)
    active = 0
    for contact in conn.execute("SELECT id, handle FROM contacts WHERE kind = 'person'").fetchall():
        keys = {normalize_handle(h) for h in handles.get(contact["id"], [contact["handle"]])}
        days: dict[str, list[int]] = {}
        sent_at = received_at = None
        for key in keys:
            for day, (s, r) in per_day.get(key, {}).items():
                d = days.setdefault(day, [0, 0])
                d[0] += s
                d[1] += r
            if key in last:
                sent_at = max(filter(None, (sent_at, last[key][0])), default=None)
                received_at = max(filter(None, (received_at, last[key][1])), default=None)
        by_month: dict[str, list[int]] = {}
        for day, (s, r) in days.items():
            m = by_month.setdefault(day[:7], [0, 0])
            m[0] += s
            m[1] += r
        conn.execute("DELETE FROM whatsapp_activity_days WHERE contact_id = ? AND day >= ?",
                     (contact["id"], first_day))
        conn.execute("DELETE FROM whatsapp_activity WHERE contact_id = ? AND month >= ?",
                     (contact["id"], first_day[:7]))
        conn.executemany("INSERT INTO whatsapp_activity_days (contact_id, day, sent, received) VALUES (?, ?, ?, ?)",
                         [(contact["id"], day, s, r) for day, (s, r) in days.items() if s or r])
        conn.executemany("INSERT INTO whatsapp_activity (contact_id, month, sent, received) VALUES (?, ?, ?, ?)",
                         [(contact["id"], month, s, r) for month, (s, r) in by_month.items() if s or r])
        if sent_at or received_at:
            conn.execute(
                """INSERT INTO whatsapp_stats (contact_id, last_sent_at, last_received_at, synced_at)
                   VALUES (?, ?, ?, datetime('now'))
                   ON CONFLICT(contact_id) DO UPDATE SET last_sent_at = excluded.last_sent_at,
                     last_received_at = excluded.last_received_at, synced_at = excluded.synced_at""",
                (contact["id"], apple_time_to_iso(sent_at), apple_time_to_iso(received_at)))
        active += bool(days)
    conn.commit()
    return Result(databases=len(paths), chats=len(chats), contacts=active, no_number=len(no_number))


def describe(result: Result) -> str:
    """One line for `crm sync-stats` and the daily log."""
    if not result.databases:
        return "WhatsApp: not found on this Mac (or CRM_WHATSAPP=0)"
    line = (f"WhatsApp: {result.contacts} contact(s) in touch in the last {ACTIVITY_MONTHS} months "
            f"({result.chats} one-to-one chat(s) read)")
    if result.no_number:
        line += (f"; {result.no_number} chat(s) use a private id without a phone number "
                 "(people not in your phone's contacts), so they can't be matched")
    return line


def sync_quietly(conn, settings: Settings, today: date, months: int = ACTIVITY_MONTHS) -> str | None:
    """sync, for the daily run and `make up` (and this month only, for WhatsApp nudges
    waiting to be confirmed): returns why it couldn't, never raises."""
    try:
        sync(conn, settings, today, months)
    except Exception as exc:  # layout changed, no Full Disk Access, ...
        return f"WhatsApp counting skipped: {exc}"
    return None
