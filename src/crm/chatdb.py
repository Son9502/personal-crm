"""Read-only, metadata-only sync from the Messages database (~/Library/Messages/chat.db).

Needs Full Disk Access for the process running it (Terminal / VS Code / python).
Only timestamps are read. The `text` / `attributedBody` columns are never selected.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timedelta, timezone

from .config import Settings

APPLE_EPOCH = datetime(2001, 1, 1, tzinfo=timezone.utc)

_LAST_CONTACT_SQL = """
SELECT h.id AS handle,
       MAX(CASE WHEN m.is_from_me = 1 THEN m.date END) AS last_sent,
       MAX(CASE WHEN m.is_from_me = 0 THEN m.date END) AS last_received
FROM message m
JOIN handle h ON h.ROWID = m.handle_id
GROUP BY h.id
"""


def apple_time_to_iso(value: int | None) -> str | None:
    if not value:
        return None
    seconds = value / 1e9 if value > 1e12 else value  # newer macOS stores nanoseconds
    # Same UTC format as SQLite's datetime('now') so comparisons in SQL line up.
    return (APPLE_EPOCH + timedelta(seconds=seconds)).strftime("%Y-%m-%d %H:%M:%S")


def normalize_handle(handle: str) -> str:
    handle = handle.strip().lower()
    if "@" in handle:
        return handle
    digits = re.sub(r"\D", "", handle)
    return digits[-10:]  # compare US numbers on last 10 digits; adjust if international


def sync_stats(conn, settings: Settings) -> int:
    if not settings.chat_db.exists():
        raise FileNotFoundError(f"{settings.chat_db} not found (macOS only)")

    src = sqlite3.connect(f"file:{settings.chat_db}?mode=ro", uri=True)
    try:
        rows = src.execute(_LAST_CONTACT_SQL).fetchall()
    finally:
        src.close()

    by_handle = {normalize_handle(h): (s, r) for h, s, r in rows}
    updated = 0
    for contact in conn.execute("SELECT id, handle FROM contacts WHERE kind = 'person'"):
        hit = by_handle.get(normalize_handle(contact["handle"]))
        if not hit:
            continue
        conn.execute(
            """INSERT INTO contact_stats (contact_id, last_sent_at, last_received_at, synced_at)
               VALUES (?, ?, ?, datetime('now'))
               ON CONFLICT(contact_id) DO UPDATE SET
                 last_sent_at = excluded.last_sent_at,
                 last_received_at = excluded.last_received_at,
                 synced_at = excluded.synced_at""",
            (contact["id"], apple_time_to_iso(hit[0]), apple_time_to_iso(hit[1])),
        )
        updated += 1
    conn.commit()
    return updated
