"""Read-only, counts-only calls, from macOS's call history on this Mac: phone calls made
or taken through your iPhone (with "Calls on other devices" on) and FaceTime audio and
video.

What's read, and only this: per call, the other person's number or email, when, which
way, and how long. Never the name or location columns. A SQLite authorizer refuses any
other column, so a mistake here fails instead of reading more. Group FaceTime calls are
left out (they'd credit one person for a group).

A call that connected (lasted more than 0 seconds) counts as being in touch: last
contact, usual rhythm and Reach out. Calls to you that didn't connect are counted as
missed and don't. Needs Full Disk Access, like Messages.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .chatdb import ACTIVITY_MONTHS, _month_start, apple_time_to_iso, normalize_handle
from .config import Settings

_CALLS = "ZCALLRECORD"
_GROUP = "Z_2REMOTEPARTICIPANTHANDLES"
_ALLOWED = {
    _CALLS: {"Z_PK", "ZADDRESS", "ZDATE", "ZDURATION", "ZORIGINATED"},
    _GROUP: {"Z_2REMOTEPARTICIPANTCALLS"},
}
_PRIVATE_TABLES = {"ZHANDLE"}   # participants' numbers and names: not needed, never read


class CallsError(RuntimeError):
    """The call history is there but couldn't be read as expected."""


@dataclass(frozen=True)
class Result:
    found: bool = False
    calls: int = 0        # one-to-one calls read in the window
    contacts: int = 0     # contacts with a connected call in the window


def _authorize(action, table, column, _db, _trigger):
    if action == sqlite3.SQLITE_READ:
        if table in _PRIVATE_TABLES:
            return sqlite3.SQLITE_DENY
        if table in _ALLOWED and column and column not in _ALLOWED[table]:
            return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def _open(path: Path) -> sqlite3.Connection:
    src = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    src.set_authorizer(_authorize)
    return src


def _columns(src, table: str) -> set[str]:
    return {r[1] for r in src.execute(f"PRAGMA table_info({table})")}


def _read(path: Path) -> list[tuple]:
    """(address, local day, apple time, outgoing, seconds) for every one-to-one call."""
    try:
        src = _open(path)
        try:
            missing = _ALLOWED[_CALLS] - _columns(src, _CALLS)
            if missing:
                raise CallsError(f"{path.name}: {_CALLS} has no {', '.join(sorted(missing))} "
                                 "(a macOS update changed its layout)")
            solo = ""
            if "Z_2REMOTEPARTICIPANTCALLS" in _columns(src, _GROUP):
                solo = (f" AND (SELECT COUNT(*) FROM {_GROUP} p WHERE p.Z_2REMOTEPARTICIPANTCALLS = r.Z_PK) <= 1")
            return src.execute(f"""
                SELECT r.ZADDRESS,
                       strftime('%Y-%m-%d', r.ZDATE + 978307200, 'unixepoch', 'localtime'),
                       r.ZDATE, r.ZORIGINATED, COALESCE(r.ZDURATION, 0)
                FROM {_CALLS} r
                WHERE r.ZADDRESS IS NOT NULL AND r.ZDATE IS NOT NULL{solo}""").fetchall()
        finally:
            src.close()
    except sqlite3.Error as exc:
        raise CallsError(f"couldn't read {path.name}: {exc}") from exc


def sync(conn, settings: Settings, today: date | None = None, months: int = ACTIVITY_MONTHS) -> Result:
    """Refill each contact's calls per day for the last `months` months, and their last
    connected call (each way). Nothing changes when there's no call history (not a Mac,
    or CRM_CALLS=0)."""
    path = settings.call_db
    if path is None or not path.is_file():
        return Result()
    today = today or date.today()
    first_day = _month_start(today, months - 1).isoformat()

    per_day: dict[str, dict[str, list[int]]] = {}   # key -> day -> [out, in, missed, seconds]
    last: dict[str, list] = {}                        # key -> [any, out, in] (apple time)
    calls = 0
    for address, day, at, outgoing, seconds in _read(path):
        key = normalize_handle(str(address))
        if not key:
            continue
        connected = (seconds or 0) > 0
        if connected:
            entry = last.setdefault(key, [None, None, None])
            entry[0] = max(filter(None, (entry[0], at)), default=None)
            i = 1 if outgoing == 1 else 2
            entry[i] = max(filter(None, (entry[i], at)), default=None)
        if not day or day < first_day:
            continue
        calls += 1
        counts = per_day.setdefault(key, {}).setdefault(day, [0, 0, 0, 0])
        if connected:
            counts[0 if outgoing == 1 else 1] += 1
            counts[3] += int(round(seconds))
        elif outgoing != 1:
            counts[2] += 1

    from .manage import all_handles
    handles = all_handles(conn)
    active = 0
    for contact in conn.execute("SELECT id, handle FROM contacts WHERE kind = 'person'").fetchall():
        keys = {normalize_handle(h) for h in handles.get(contact["id"], [contact["handle"]])}
        days: dict[str, list[int]] = {}
        latest = [None, None, None]
        for key in keys:
            for day, counts in per_day.get(key, {}).items():
                d = days.setdefault(day, [0, 0, 0, 0])
                for i in range(4):
                    d[i] += counts[i]
            for i, when in enumerate(last.get(key, [None, None, None])):
                latest[i] = max(filter(None, (latest[i], when)), default=None)
        conn.execute("DELETE FROM call_days WHERE contact_id = ? AND day >= ?", (contact["id"], first_day))
        conn.executemany(
            "INSERT INTO call_days (contact_id, day, outgoing, incoming, missed, seconds) VALUES (?, ?, ?, ?, ?, ?)",
            [(contact["id"], day, *c) for day, c in days.items() if any(c[:3])])
        if latest[0]:
            conn.execute(
                """INSERT INTO call_stats (contact_id, last_call_at, last_outgoing_at, last_incoming_at, synced_at)
                   VALUES (?, ?, ?, ?, datetime('now'))
                   ON CONFLICT(contact_id) DO UPDATE SET last_call_at = excluded.last_call_at,
                     last_outgoing_at = excluded.last_outgoing_at, last_incoming_at = excluded.last_incoming_at,
                     synced_at = excluded.synced_at""",
                (contact["id"], *(apple_time_to_iso(w) for w in latest)))
        active += any(d[0] or d[1] for d in days.values())
    conn.commit()
    return Result(found=True, calls=calls, contacts=active)


def describe(result: Result) -> str:
    """One line for `crm sync-stats` and the daily log."""
    if not result.found:
        return "Calls: no call history on this Mac (or CRM_CALLS=0)"
    return (f"Calls: {result.contacts} contact(s) you talked to in the last {ACTIVITY_MONTHS} months "
            f"({result.calls} one-to-one call(s) read)")


def sync_quietly(conn, settings: Settings, today: date) -> str | None:
    """sync, for the daily run and adding people: returns why it couldn't, never raises."""
    try:
        sync(conn, settings, today)
    except Exception as exc:  # layout changed, no Full Disk Access, ...
        return f"Call counting skipped: {exc}"
    return None


def summary(conn, contact_id: int, today: date, months: int = 3) -> dict:
    """For a contact's page: their last call each way and the last `months` months' counts."""
    start = _month_start(today, months - 1).isoformat()
    stats = conn.execute("SELECT * FROM call_stats WHERE contact_id = ?", (contact_id,)).fetchone()
    row = conn.execute("""SELECT COALESCE(SUM(outgoing), 0), COALESCE(SUM(incoming), 0), COALESCE(SUM(missed), 0),
                                 COALESCE(SUM(seconds), 0)
                          FROM call_days WHERE contact_id = ? AND day >= ?""", (contact_id, start)).fetchone()
    return {"last_call_at": stats["last_call_at"] if stats else None,
            "last_outgoing_at": stats["last_outgoing_at"] if stats else None,
            "last_incoming_at": stats["last_incoming_at"] if stats else None,
            "months": months, "outgoing": row[0], "incoming": row[1], "missed": row[2], "minutes": round(row[3] / 60)}
