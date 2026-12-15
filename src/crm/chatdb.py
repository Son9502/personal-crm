"""Read-only, metadata-only access to the Messages database (~/Library/Messages/chat.db).

Needs Full Disk Access for the process running it (Terminal / VS Code / python).
Only timestamps, status flags and chat ids are read. The `text` / `attributedBody`
columns are never selected, except by self_messages for your chat with yourself.

- sync_stats: last-sent / last-received dates per contact, and which service
  (iMessage / SMS / RCS) each conversation uses.
- sync_activity: how many messages you sent and received per contact per day and month.
- verify_outbox: after sending, find the outgoing message in chat.db to settle
  'unknown' sends and catch "Not Delivered" errors.
- self_messages: the one exception to "never read text": the text of messages in the
  chat with your own number (CRM_MY_HANDLE) since a given time, so you can approve by
  replying to the digest (replies.py). The chat is picked from metadata first; the text
  query is limited to that chat's id, so no other conversation's text is ever read.
"""

from __future__ import annotations

import os
import re
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from .config import Settings

APPLE_EPOCH = datetime(2001, 1, 1, tzinfo=UTC)

# A message counts as "ours" if Messages recorded it within this window after the send.
MATCH_WINDOW = timedelta(minutes=2)
# Sent messages are checked for delivery errors for this long, then left alone.
VERIFY_FOR = timedelta(days=7)

# Per conversation, so a person's dates come only from your one-to-one chats with them:
# what they post in a group chat counts for that group, not for them. Per service too,
# with how many messages went each way lately and this year (counts, never text), to
# choose iMessage or SMS. m.date is seconds on old macOS and nanoseconds on new.
_SECONDS = "(CASE WHEN m.date > 1000000000000 THEN m.date / 1000000000 ELSE m.date END)"
_STATS_SQL = f"""
SELECT c.chat_identifier AS identifier, c.guid AS guid, h.service AS service,
       MAX(CASE WHEN m.is_from_me = 1 THEN m.date END) AS last_sent,
       MAX(CASE WHEN m.is_from_me = 0 THEN m.date END) AS last_received,
       MAX(m.date) AS last_any,
       SUM({_SECONDS} >= :recent) AS n_recent,
       SUM({_SECONDS} >= :year) AS n_year
FROM message m
JOIN chat_message_join cmj ON cmj.message_id = m.ROWID
JOIN chat c ON c.ROWID = cmj.chat_id
LEFT JOIN handle h ON h.ROWID = m.handle_id
GROUP BY c.chat_identifier, c.guid, h.service
"""

_OUTGOING_SQL = """
SELECT m.ROWID AS rowid, m.date AS date, m.error AS error,
       m.is_sent AS is_sent, m.is_delivered AS is_delivered,
       c.guid AS guid, c.chat_identifier AS chat_identifier
FROM message m
JOIN chat_message_join cmj ON cmj.message_id = m.ROWID
JOIN chat c ON c.ROWID = cmj.chat_id
WHERE m.is_from_me = 1 AND m.date >= ?
ORDER BY m.date
"""


# Months of activity refilled on each sync; older months are kept as they were.
ACTIVITY_MONTHS = 36

# Messages per conversation per day, in local time. Never selects message text.
_ACTIVITY_SQL = """
SELECT c.chat_identifier AS identifier, c.guid AS guid,
       strftime('%Y-%m-%d', (CASE WHEN m.date > 1000000000000 THEN m.date / 1000000000
                                  ELSE m.date END) + 978307200, 'unixepoch', 'localtime') AS day,
       SUM(m.is_from_me = 1) AS sent, SUM(m.is_from_me = 0) AS received
FROM message m
JOIN chat_message_join cmj ON cmj.message_id = m.ROWID
JOIN chat c ON c.ROWID = cmj.chat_id
WHERE m.date >= ?
GROUP BY c.chat_identifier, c.guid, day
"""


def apple_time_to_iso(value: int | None) -> str | None:
    if not value:
        return None
    seconds = value / 1e9 if value > 1e12 else value  # newer macOS stores nanoseconds
    # Same UTC format as SQLite's datetime('now') so comparisons in SQL line up.
    return (APPLE_EPOCH + timedelta(seconds=seconds)).strftime("%Y-%m-%d %H:%M:%S")


def _parse_iso(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)


def _to_apple(when: datetime, nanoseconds: bool) -> int:
    seconds = (when - APPLE_EPOCH).total_seconds()
    return int(seconds * 1e9) if nanoseconds else int(seconds)


def _from_apple(value: int) -> datetime:
    seconds = value / 1e9 if value > 1e12 else value
    return APPLE_EPOCH + timedelta(seconds=seconds)


def default_country() -> str:
    """Your country calling code, for numbers written without one (CRM_DEFAULT_COUNTRY,
    1 = US and Canada by default)."""
    return re.sub(r"\D", "", os.environ.get("CRM_DEFAULT_COUNTRY", "")) or "1"


def normalize_handle(handle: str) -> str:
    """What identifies a number or email when comparing: emails in lower case; numbers as
    +<country><number> ("+447700900123"), so numbers from different countries never match
    by accident. A number without a country code gets yours (default_country): "(206)
    555-0101" -> "+12065550101", or with 44, "07700 900123" -> "+447700900123". 00 at the
    start means an international number. Short codes (under 7 digits) stay as digits."""
    handle = handle.strip().lower()
    if "@" in handle:
        return handle
    digits = re.sub(r"\D", "", handle)
    if handle.startswith("+"):
        return "+" + digits
    if digits.startswith("00") and len(digits) > 9:
        return "+" + digits[2:]
    if len(digits) < 7:
        return digits
    cc = default_country()
    if cc == "1":   # North America: 10 digits, or 11 starting with 1
        if len(digits) == 10:
            return "+1" + digits
        if digits.startswith("0"):
            return digits     # a national number from elsewhere: can't tell the country
        return "+" + digits   # 1 + 10 digits, or already has its country code
    if digits.startswith("0"):   # national form: drop the trunk 0, add your country
        return "+" + cc + digits[1:]
    if digits.startswith(cc) and len(digits) > 10:
        return "+" + digits
    return "+" + cc + digits


def _service_name(value: str | None) -> str | None:
    """Messages' service as one we can send with. RCS is texting through your iPhone, so
    it's sent as SMS (the iPhone upgrades it to RCS itself)."""
    return {"imessage": "imessage", "sms": "sms", "rcs": "sms"}.get((value or "").lower())


# Choosing iMessage or SMS for someone: what you've used lately, else this year, else last.
RECENT_DAYS = 90
RECENT_ENOUGH = 3      # messages in RECENT_DAYS before "lately" decides on its own


def choose_service(by_service: dict[str, dict]) -> str | None:
    """iMessage or SMS from a person's one-to-one history ({service: {"recent", "year",
    "last"}}, every number and email they use, added up): the one used most in the last
    90 days if there are at least 3 messages then, else the one used most this year, else
    the most recent one. Ties go to the most recent. One text sent as SMS when iMessage
    was down doesn't switch someone you mostly iMessage; a new Android phone does, within
    a few messages. None with no history (sending then uses iMessage)."""
    if not by_service:
        return None
    def most(key: str) -> str:
        return max(by_service, key=lambda s: (by_service[s][key], by_service[s]["last"]))
    if sum(v["recent"] for v in by_service.values()) >= RECENT_ENOUGH:
        return most("recent")
    if sum(v["year"] for v in by_service.values()):
        return most("year")
    return most("last")


def _open(settings: Settings) -> sqlite3.Connection:
    if not settings.chat_db.exists():
        raise FileNotFoundError(f"{settings.chat_db} not found (macOS only)")
    return sqlite3.connect(f"file:{settings.chat_db}?mode=ro", uri=True)


# ---------- last contacted + service ----------

def is_group_chat(identifier: str | None, guid: str | None) -> bool:
    """Group chats' identifiers look like "chat1234..." (and their ids have ";+;"); a
    one-to-one chat's identifier is the other person's number or email."""
    return not identifier or identifier.startswith("chat") or ";+;" in (guid or "")


def _conversation_dates(settings: Settings, now: datetime | None = None) -> tuple[dict[str, dict], dict[str, dict]]:
    """Last sent / received / any per person (normalized handle, one-to-one chats only)
    and per group chat (chat key), plus how much each person's chats used each service
    ("by_service": {service: {"recent", "year", "last"}})."""
    now = now or datetime.now(UTC)
    cut = lambda days: (now - timedelta(days=days) - APPLE_EPOCH).total_seconds()   # noqa: E731
    src = _open(settings)
    try:
        rows = src.execute(_STATS_SQL, {"recent": cut(RECENT_DAYS), "year": cut(365)}).fetchall()
    finally:
        src.close()
    people: dict[str, dict] = {}
    groups: dict[str, dict] = {}
    for identifier, guid, service, last_sent, last_received, last_any, n_recent, n_year in rows:
        if is_group_chat(identifier, guid):
            bucket, key = groups, chat_key(guid or identifier)
        else:
            bucket, key = people, normalize_handle(identifier)
        entry = bucket.setdefault(key, {"sent": None, "received": None, "by_service": {}})
        entry["sent"] = max(filter(None, (entry["sent"], last_sent)), default=None)
        entry["received"] = max(filter(None, (entry["received"], last_received)), default=None)
        if name := _service_name(service):
            _add_service(entry["by_service"], name, n_recent or 0, n_year or 0, last_any or 0)
    return people, groups


def _add_service(into: dict, name: str, recent: int, year: int, last: int) -> None:
    s = into.setdefault(name, {"recent": 0, "year": 0, "last": 0})
    s["recent"] += recent
    s["year"] += year
    s["last"] = max(s["last"], last)


def _save_stats(conn, contact_id: int, hit: dict) -> None:
    by = hit.get("by_service") or {}
    year = lambda s: by[s]["year"] if s in by else (0 if by else None)   # noqa: E731
    conn.execute(
        """INSERT INTO contact_stats (contact_id, last_sent_at, last_received_at, service,
                                      imessage_year, sms_year, synced_at)
           VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
           ON CONFLICT(contact_id) DO UPDATE SET
             last_sent_at = excluded.last_sent_at,
             last_received_at = excluded.last_received_at,
             service = excluded.service,
             imessage_year = excluded.imessage_year,
             sms_year = excluded.sms_year,
             synced_at = excluded.synced_at""",
        (contact_id, apple_time_to_iso(hit["sent"]), apple_time_to_iso(hit["received"]),
         choose_service(by), year("imessage"), year("sms")),
    )


def sync_stats(conn, settings: Settings, now: datetime | None = None) -> int:
    """Last sent / received per contact, and iMessage or SMS (choose_service). People: their
    one-to-one chats, on every number and email they use. Group chats: that chat. Never mixed."""
    people, groups = _conversation_dates(settings, now)

    from .manage import all_handles
    updated = 0
    for contact_id, handles in all_handles(conn).items():
        hits = [people[k] for k in {normalize_handle(h) for h in handles} if k in people]
        if not hits:
            continue
        by_service: dict = {}
        for h in hits:   # every number and email they use, added up
            for name, s in h["by_service"].items():
                _add_service(by_service, name, s["recent"], s["year"], s["last"])
        _save_stats(conn, contact_id, {
            "sent": max(filter(None, (h["sent"] for h in hits)), default=None),
            "received": max(filter(None, (h["received"] for h in hits)), default=None),
            "by_service": by_service,
        })
        updated += 1
    for r in conn.execute("SELECT id, handle FROM contacts WHERE kind = 'group'").fetchall():
        hit = groups.get(chat_key(r["handle"]))
        if hit:
            _save_stats(conn, r["id"], {**hit, "by_service": {}})   # a group's id says its service
            updated += 1
    conn.commit()
    return updated


def last_seen_by_handle(settings: Settings) -> dict[str, str]:
    """Normalized phone/email -> when you last messaged with them one-to-one (either
    way), from Messages' database. For filtering people to import; timestamps only."""
    people, _ = _conversation_dates(settings)
    out: dict[str, str] = {}
    for key, e in people.items():
        when = apple_time_to_iso(max(filter(None, (e["sent"], e["received"])), default=None))
        if when:
            out[key] = when
    return out


# ---------- monthly activity ----------

def _month_start(today: date, months_back: int) -> date:
    index = today.year * 12 + today.month - 1 - months_back
    return date(index // 12, index % 12 + 1, 1)


def chat_key(chat_id: str) -> str:
    """What identifies a chat across Messages' two id styles: "iMessage;+;chat123",
    "any;+;chat123" and "chat123" all -> "chat123"."""
    return (chat_id or "").rsplit(";", 1)[-1]


def sync_activity(conn, settings: Settings, today: date | None = None,
                  months: int = ACTIVITY_MONTHS) -> int:
    """Refill daily and monthly sent/received counts for the last `months` months (this
    month included). People get their one-to-one conversation; group-chat contacts get
    their chat. Returns how many contacts have activity in that window."""
    today = today or date.today()
    start = _month_start(today, months - 1)
    src = _open(settings)
    try:
        newest = src.execute("SELECT MAX(date) FROM message").fetchone()[0] or 0
        since = _to_apple(datetime(start.year, start.month, 1, tzinfo=UTC)
                          - timedelta(days=1), newest > 1e12)  # a day early: local time
        rows = src.execute(_ACTIVITY_SQL, (since,)).fetchall()
    finally:
        src.close()

    first_day = start.isoformat()
    people: dict[str, dict[str, list[int]]] = {}   # normalized handle -> day -> [sent, received]
    groups: dict[str, dict[str, list[int]]] = {}   # chat key -> day -> [sent, received]
    for identifier, guid, day, sent, received in rows:
        if not day or day < first_day:
            continue
        if not is_group_chat(identifier, guid):
            bucket = people.setdefault(normalize_handle(identifier), {})
        else:
            bucket = groups.setdefault(chat_key(guid or identifier), {})
        counts = bucket.setdefault(day, [0, 0])  # one person can have an SMS and an iMessage chat
        counts[0] += sent or 0
        counts[1] += received or 0

    from .manage import all_handles
    extra = all_handles(conn)
    active = 0
    for contact in conn.execute("SELECT id, kind, handle FROM contacts"):
        if contact["kind"] == "group":
            days = groups.get(chat_key(contact["handle"])) or {}
        else:  # every number and email they use, added up
            days = {}
            for key in {normalize_handle(h) for h in extra.get(contact["id"], [contact["handle"]])}:
                for day, (s_, r_) in people.get(key, {}).items():
                    d = days.setdefault(day, [0, 0])
                    d[0] += s_
                    d[1] += r_
        by_month: dict[str, list[int]] = {}
        for day, (s, r) in days.items():
            m = by_month.setdefault(day[:7], [0, 0])
            m[0] += s
            m[1] += r
        conn.execute("DELETE FROM contact_activity_days WHERE contact_id = ? AND day >= ?",
                     (contact["id"], first_day))
        conn.execute("DELETE FROM contact_activity WHERE contact_id = ? AND month >= ?",
                     (contact["id"], first_day[:7]))
        conn.executemany(
            "INSERT INTO contact_activity_days (contact_id, day, sent, received) VALUES (?, ?, ?, ?)",
            [(contact["id"], day, s, r) for day, (s, r) in days.items() if s or r],
        )
        conn.executemany(
            "INSERT INTO contact_activity (contact_id, month, sent, received) VALUES (?, ?, ?, ?)",
            [(contact["id"], month, s, r) for month, (s, r) in by_month.items() if s or r],
        )
        active += bool(days)
    conn.commit()
    return active


def unknown_activity(conn, settings: Settings, today: date | None = None,
                     months: int = 25) -> dict[str, dict[str, tuple[int, int]]]:
    """Messages per day with numbers and emails that aren't any contact's (one-to-one chats
    only; never text): {normalized handle: {YYYY-MM-DD: (sent, received)}}. For the monthly
    "add them?" suggestions; nothing is stored but the suggestions themselves."""
    today = today or date.today()
    start = _month_start(today, months - 1)
    src = _open(settings)
    try:
        newest = src.execute("SELECT MAX(date) FROM message").fetchone()[0] or 0
        since = _to_apple(datetime(start.year, start.month, 1, tzinfo=UTC) - timedelta(days=1), newest > 1e12)
        rows = src.execute(_ACTIVITY_SQL, (since,)).fetchall()
    finally:
        src.close()
    from .manage import all_handles
    known = {normalize_handle(h) for hs in all_handles(conn).values() for h in hs}
    if settings.my_handle:
        known.add(normalize_handle(settings.my_handle))
    out: dict[str, dict[str, list[int]]] = {}
    for identifier, guid, day, sent, received in rows:
        if not day or day < start.isoformat() or is_group_chat(identifier, guid):
            continue
        key = normalize_handle(identifier)
        if not key or key in known:
            continue
        counts = out.setdefault(key, {}).setdefault(day, [0, 0])
        counts[0] += sent or 0
        counts[1] += received or 0
    return {k: {d: (s, r) for d, (s, r) in days.items()} for k, days in out.items()}


# ---------- conversation patterns ----------

# Optional message columns (newer macOS); missing ones read as 0 / NULL.
_PATTERN_COLUMNS = ("associated_message_type", "is_audio_message", "item_type",
                    "balloon_bundle_id", "cache_has_attachments")


def _pattern_sql(src) -> str:
    have = {r[1] for r in src.execute("PRAGMA table_info(message)")}
    col = lambda name, default: f"m.{name}" if name in have else f"{default} AS {name}"  # noqa: E731
    att = {r[1] for r in src.execute("PRAGMA table_info(attachment)")} if src.execute(
        "SELECT 1 FROM sqlite_master WHERE name = 'attachment'").fetchone() else set()
    if {"mime_type", "is_sticker"} <= att and src.execute(
            "SELECT 1 FROM sqlite_master WHERE name = 'message_attachment_join'").fetchone():
        attachment = """(SELECT a.mime_type || '|' || IFNULL(a.is_sticker, 0)
                          FROM message_attachment_join j JOIN attachment a ON a.ROWID = j.attachment_id
                          WHERE j.message_id = m.ROWID LIMIT 1)"""
    else:
        attachment = "NULL"
    # Message text is never selected: only time, direction, chat and what kind it is.
    return f"""
SELECT c.chat_identifier AS identifier, c.guid AS guid, m.date AS date, m.is_from_me AS from_me,
       h.id AS sender,
       {col("associated_message_type", 0)}, {col("is_audio_message", 0)},
       {col("item_type", 0)}, {col("balloon_bundle_id", "NULL")},
       {attachment} AS attachment
FROM message m
JOIN chat_message_join cmj ON cmj.message_id = m.ROWID
JOIN chat c ON c.ROWID = cmj.chat_id
LEFT JOIN handle h ON h.ROWID = m.handle_id
WHERE m.date >= ?
ORDER BY m.date
"""

# Who's in each group chat now (handles only).
_GROUP_MEMBERS_SQL = """
SELECT c.guid AS guid, c.chat_identifier AS identifier, h.id AS handle
FROM chat_handle_join chj
JOIN chat c ON c.ROWID = chj.chat_id
JOIN handle h ON h.ROWID = chj.handle_id
"""


def message_kind(row) -> str | None:
    """What kind of message a chat.db row is, or None for system events and removed
    reactions (left out of every count)."""
    if row["item_type"]:
        return None                                   # renamed group, someone left, ...
    assoc = row["associated_message_type"] or 0
    if 2000 <= assoc < 3000:
        return "reaction"
    if assoc:
        return None                                   # a reaction taken back, ...
    if row["is_audio_message"]:
        return "voice"
    if row["attachment"]:
        mime, _, sticker = row["attachment"].partition("|")
        if sticker == "1":
            return "sticker"
        return ("photo" if mime.startswith("image/") else "video" if mime.startswith("video/")
                else "voice" if mime.startswith("audio/") else "file")
    bundle = row["balloon_bundle_id"] or ""
    if "URLBalloonProvider" in bundle:
        return "link"
    if bundle:
        return "app"                                  # games, payments, Fitness, ...
    return "text"


def sync_patterns(conn, settings: Settings, today: date | None = None,
                  days: int | None = None) -> int:
    """Recompute each contact's conversation patterns over the last `days` days (see
    patterns.py). Returns how many contacts have any."""
    import json

    from . import patterns
    from .manage import all_handles
    today = today or date.today()
    days = days or patterns.PATTERN_DAYS
    first = today - timedelta(days=days - 1)
    src = _open(settings)
    try:
        src.row_factory = sqlite3.Row
        newest = src.execute("SELECT MAX(date) FROM message").fetchone()[0] or 0
        since = _to_apple(datetime(first.year, first.month, first.day, tzinfo=UTC)
                          - timedelta(days=1), newest > 1e12)
        rows = src.execute(_pattern_sql(src), (since,)).fetchall()
        members: dict[str, list[str]] = {}   # chat key -> current members' handles
        if src.execute("SELECT 1 FROM sqlite_master WHERE name = 'chat_handle_join'").fetchone():
            for r in src.execute(_GROUP_MEMBERS_SQL):
                if is_group_chat(r["identifier"], r["guid"]):
                    members.setdefault(chat_key(r["guid"] or r["identifier"]), []).append(r["handle"])
    finally:
        src.close()

    people: dict[str, list] = {}     # normalized handle -> [(unix, from_me, kind, sender)]
    groups: dict[str, list] = {}     # chat key -> [...]
    for r in rows:
        kind = message_kind(r)
        if kind is None:
            continue
        when = _from_apple(r["date"]).timestamp()
        if datetime.fromtimestamp(when).date() < first:
            continue
        ident = r["identifier"]
        bucket = (groups.setdefault(chat_key(r["guid"] or ident), [])
                  if is_group_chat(ident, r["guid"]) else people.setdefault(normalize_handle(ident), []))
        bucket.append((when, bool(r["from_me"]), kind, r["sender"]))

    handles = all_handles(conn)
    found = 0
    conn.execute("DELETE FROM contact_patterns")
    for contact in conn.execute("SELECT id, kind, handle FROM contacts"):
        group = contact["kind"] == "group"
        if group:
            msgs = groups.get(chat_key(contact["handle"]), [])
            current = members.get(chat_key(contact["handle"]), [])
        else:
            msgs = [m for key in {normalize_handle(h) for h in handles.get(contact["id"], [contact["handle"]])}
                    for m in people.get(key, [])]
            current = []
        if not msgs and not current:
            continue
        msgs.sort(key=lambda m: m[0])
        data = patterns.compute(msgs, group=group, members=current)
        conn.execute("INSERT INTO contact_patterns (contact_id, since, data) VALUES (?, ?, ?)",
                     (contact["id"], first.isoformat(), json.dumps(data)))
        found += 1
    conn.commit()
    return found


# ---------- verify sends ----------

def _matches(kind: str, handle: str, guid: str, chat_identifier: str) -> bool:
    if kind == "group":  # "any;+;chat1" (what Messages reports today) is "iMessage;+;chat1"
        return chat_key(guid) == chat_key(handle)
    # Group chats' identifiers look like "chat1234...": never match them to a person.
    if not chat_identifier or chat_identifier.startswith("chat"):
        return False
    return normalize_handle(chat_identifier) == normalize_handle(handle)


_PHOTO_SQL = """
SELECT m.is_sent, m.error, a.transfer_state, c.guid, c.chat_identifier
FROM attachment a
JOIN message_attachment_join j ON j.attachment_id = a.ROWID
JOIN message m ON m.ROWID = j.message_id
JOIN chat_message_join cmj ON cmj.message_id = m.ROWID
JOIN chat c ON c.ROWID = cmj.chat_id
WHERE m.is_from_me = 1 AND a.transfer_name = ? AND m.date >= ?
ORDER BY m.date DESC
"""
# The attempt is recorded (to the second, rounded down) before the file is handed to
# Messages, on the same Mac's clock, so its row is never older. Kept tight: a retry goes
# under the same name, and the failed try before it mustn't be taken for it.
_ATTEMPT_SLACK = timedelta(seconds=1)
# attachment.transfer_state: 5 = done, 6 = failed (others: still going).
_PHOTO_DONE, _PHOTO_FAILED = 5, 6


def photo_outcome(settings: Settings, kind: str, handle: str, name: str,
                  since: str | None = None) -> tuple[str | None, int]:
    """Whether the attachment sent under this file name in this attempt (since: when it
    started, UTC "YYYY-MM-DD HH:MM:SS") went to them: ("sent", 0), ("failed", Messages'
    error code), or (None, 0) if it isn't there yet or chat.db can't be read. The newest
    one in their chat with that name since then counts. Metadata only."""
    name = Path(name).name        # older sends stored just the name; newer ones its folder too
    try:
        src = _open(settings)
    except (FileNotFoundError, sqlite3.Error):
        return None, 0
    try:
        after = 0
        if since:
            newest = src.execute("SELECT MAX(date) FROM message").fetchone()[0] or 0
            after = _to_apple(_parse_iso(since) - _ATTEMPT_SLACK, newest > 1e12)
        rows = src.execute(_PHOTO_SQL, (name, after)).fetchall()
    except sqlite3.Error:
        return None, 0
    finally:
        src.close()
    for is_sent, error, state, guid, identifier in rows:
        if not _matches(kind, handle, guid, identifier):
            continue
        if error or state == _PHOTO_FAILED:
            return "failed", error or 0
        if is_sent and state == _PHOTO_DONE:
            return "sent", 0
        return None, 0
    return None, 0


def settle_photos(conn, settings: Settings) -> dict:
    """Messages whose photo went to Messages but wasn't confirmed yet (still 'unknown',
    text not sent): the photo sent -> approved again, so its text can go now (it was
    never sent, so this can't send it twice; photo_sent_ids says which); failed -> failed
    (a retry sends both). Run by the 5-minute check and the daily run."""
    rows = conn.execute(
        """SELECT x.id, x.photo_name, x.attempted_at, x.body, c.kind, c.handle FROM outbox x
           JOIN contacts c ON c.id = x.contact_id
           WHERE x.status = 'unknown' AND x.photo_name IS NOT NULL AND x.photo_sent_at IS NULL"""
    ).fetchall()
    counts = {"photo_sent": 0, "sent": 0, "failed": 0, "still_unknown": 0, "photo_sent_ids": []}
    for r in rows:
        outcome, code = photo_outcome(settings, r["kind"], r["handle"], r["photo_name"], r["attempted_at"])
        if outcome == "sent" and not r["body"].strip():
            # nothing but the attachment: that's the whole message
            conn.execute("""UPDATE outbox SET status = 'sent', photo_sent_at = datetime('now'),
                              sent_at = datetime('now'), verified_at = datetime('now'), error = NULL,
                              updated_at = datetime('now') WHERE id = ?""", (r["id"],))
            counts["sent"] += 1
        elif outcome == "sent":
            conn.execute("""UPDATE outbox SET status = 'approved', photo_sent_at = datetime('now'),
                              error = NULL, updated_at = datetime('now') WHERE id = ?""", (r["id"],))
            counts["photo_sent"] += 1
            counts["photo_sent_ids"].append(r["id"])
        elif outcome == "failed":
            conn.execute("""UPDATE outbox SET status = 'failed', updated_at = datetime('now'),
                              error = ? WHERE id = ?""",
                         (f"The attachment didn't send (Messages error {code}); the text wasn't sent "
                          "either. Retry sends both.", r["id"]))
            counts["failed"] += 1
        else:
            counts["still_unknown"] += 1
    conn.commit()
    return counts


def verify_outbox(conn, settings: Settings, now: datetime | None = None) -> dict:
    """Settle 'unknown' sends and check recent 'sent' ones for delivery errors.

    Only positive evidence changes anything: a matching outgoing message in chat.db.
    - unknown + found without error -> sent; found with an error -> failed
    - sent + found with an error ("Not Delivered") -> failed; without error -> verified
    Nothing found leaves the message as it is, since a missing match could mean the
    message didn't send *or* that it couldn't be matched; never guess and resend.
    """
    now = now or datetime.now(UTC)
    candidates = conn.execute(
        """SELECT x.id, x.status, COALESCE(x.attempted_at, x.sent_at) AS anchor,
                  c.kind, c.handle, x.photo_id, x.photo_name, x.photo_sent_at, x.body
           FROM outbox x JOIN contacts c ON c.id = x.contact_id
           WHERE COALESCE(x.attempted_at, x.sent_at) IS NOT NULL
             AND x.sent_via IS NULL                -- not ones you sent on WhatsApp
             AND (x.status = 'unknown'
                  OR (x.status = 'sent' AND x.verified_at IS NULL
                      AND COALESCE(x.attempted_at, x.sent_at) >= ?))
           ORDER BY anchor, x.id""",
        ((now - VERIFY_FOR).strftime("%Y-%m-%d %H:%M:%S"),),
    ).fetchall()
    counts = {"sent": 0, "failed": 0, "verified": 0, "still_unknown": 0}
    # Photo handed over, text not sent yet: settled by the photo, never matched to a text.
    done = settle_photos(conn, settings)
    counts["sent"] += done["sent"]
    counts["failed"] += done["failed"]
    counts["still_unknown"] += done["still_unknown"]
    if done["photo_sent"] or done["sent"] or done["failed"] or done["still_unknown"]:
        counts["photo_sent"], counts["photo_sent_ids"] = done["photo_sent"], done["photo_sent_ids"]
    waiting = {r["id"] for r in candidates if r["status"] == "unknown" and r["photo_name"]
               and not r["photo_sent_at"]}
    # nothing but an attachment: settled by the attachment, there's no text to find
    candidates = [r for r in candidates if r["id"] not in waiting
                  and not (r["photo_id"] and not r["body"].strip())]
    if not candidates:
        return counts

    src = _open(settings)
    try:
        newest = src.execute("SELECT MAX(date) FROM message").fetchone()[0] or 0
        nanoseconds = newest > 1e12
        earliest = min(_parse_iso(r["anchor"]) for r in candidates) - timedelta(seconds=5)
        src.row_factory = sqlite3.Row
        sql = _OUTGOING_SQL
        if src.execute("SELECT 1 FROM sqlite_master WHERE name = 'message_attachment_join'").fetchone():
            # a photo sent just before a text is its own message: never take it for the text
            sql = sql.replace("ORDER BY m.date", "AND m.ROWID NOT IN (SELECT message_id FROM "
                              "message_attachment_join)\nORDER BY m.date")
        outgoing = src.execute(sql, (_to_apple(earliest, nanoseconds),)).fetchall()
    finally:
        src.close()

    claimed: set[int] = set()
    for row in candidates:
        start = _parse_iso(row["anchor"]) - timedelta(seconds=5)
        end = start + MATCH_WINDOW
        match = next(
            (
                m for m in outgoing
                if m["rowid"] not in claimed
                and start <= _from_apple(m["date"]) <= end
                and _matches(row["kind"], row["handle"], m["guid"], m["chat_identifier"])
            ),
            None,
        )
        if match is None:
            if row["status"] == "unknown":
                counts["still_unknown"] += 1
            continue
        claimed.add(match["rowid"])
        error_code, is_sent, is_delivered = match["error"], match["is_sent"], match["is_delivered"]
        seen_at = _from_apple(match["date"]).strftime("%Y-%m-%d %H:%M:%S")

        if error_code:
            conn.execute(
                """UPDATE outbox SET status = 'failed', verified_at = datetime('now'),
                     error = ?, updated_at = datetime('now') WHERE id = ?""",
                (f"Not Delivered (Messages error {error_code}); crm retry to send again", row["id"]),
            )
            counts["failed"] += 1
        elif row["status"] == "unknown":
            conn.execute(
                """UPDATE outbox SET status = 'sent', sent_at = ?, error = NULL,
                     verified_at = datetime('now'), updated_at = datetime('now') WHERE id = ?""",
                (seen_at, row["id"]),
            )
            counts["sent"] += 1
        elif is_sent or is_delivered:
            conn.execute(
                "UPDATE outbox SET verified_at = datetime('now') WHERE id = ?", (row["id"],)
            )
            counts["verified"] += 1
    conn.commit()
    return counts


# ---------- your replies to the digest (the one place text is read) ----------

_CHAT_IDS_SQL = "SELECT ROWID AS rowid, chat_identifier AS identifier, guid FROM chat"


def self_chat_ids(src, my_handle: str) -> list[int]:
    """Messages' ids for the one-to-one chat(s) with your own number or email (iMessage
    and SMS can each have one). Metadata only."""
    mine = normalize_handle(my_handle)
    return [r[0] for r in src.execute(_CHAT_IDS_SQL)
            if not is_group_chat(r[1], r[2]) and r[1] and normalize_handle(r[1]) == mine]


def _reply_sql(src, chat_count: int) -> str:
    have = {r[1] for r in src.execute("PRAGMA table_info(message)")}
    body = "m.attributedBody" if "attributedBody" in have else "NULL"
    plain = "COALESCE(m.associated_message_type, 0) = 0" if "associated_message_type" in have else "1"
    marks = ",".join("?" * chat_count)
    # Text only from the chats given by id (your own chat), never from anywhere else.
    return f"""
SELECT m.guid AS guid, m.date AS date, m.text AS text, {body} AS body
FROM message m
JOIN chat_message_join cmj ON cmj.message_id = m.ROWID
WHERE cmj.chat_id IN ({marks}) AND m.date > ? AND {plain}
ORDER BY m.date
"""


def text_from_attributed_body(blob: bytes | None) -> str | None:
    """Newer macOS keeps a message's text in attributedBody (a typedstream) and leaves
    text empty. Pull the NSString out of it."""
    if not blob:
        return None
    try:
        content = bytes(blob).split(b"NSString", 1)[1][5:]
        if content[0] == 0x81:
            length, start = int.from_bytes(content[1:3], "little"), 3
        elif content[0] == 0x82:
            length, start = int.from_bytes(content[1:4], "little"), 4
        else:
            length, start = content[0], 1
        return content[start:start + length].decode("utf-8", errors="replace")
    except (IndexError, ValueError):
        return None


def self_messages(settings: Settings, my_handle: str, since: datetime) -> list[dict]:
    """Messages in the chat with yourself after `since` (UTC), oldest first:
    [{guid, at (UTC datetime), text}]. Reactions are left out."""
    src = _open(settings)
    try:
        chat_ids = self_chat_ids(src, my_handle)
        if not chat_ids:
            return []
        newest = src.execute("SELECT MAX(date) FROM message").fetchone()[0] or 0
        rows = src.execute(_reply_sql(src, len(chat_ids)),
                           (*chat_ids, _to_apple(since, newest > 1e12))).fetchall()
    finally:
        src.close()
    out = []
    for guid, when, text, body in rows:
        text = text or text_from_attributed_body(body)
        if guid and text:
            out.append({"guid": guid, "at": _from_apple(when), "text": text})
    return out
