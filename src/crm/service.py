"""Core logic: import, plan drafts, approve, send. Everything else is an adapter around this."""

from __future__ import annotations

import csv
import hashlib
import random
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import NamedTuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import family, holidays, media, messages, occasions, sender, tags
from .config import Settings
from .errors import UserError

# ---------- import ----------

def import_csv(conn, path: Path) -> int:
    """CSV columns: name,nickname,kind,handle,birthday,anniversary,holidays,tags,notes
    nickname: optional; a blank cell clears it, a missing column leaves it alone.
    birthday/anniversary: YYYY-MM-DD or MM-DD. holidays: ';'-separated holiday names
    (any case; see `crm holiday list`). tags: ';'-separated, made if new. Re-importing
    adds tags and holidays but never removes them.
    """
    all_holidays = holidays.load(conn)
    count = 0
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            kind = (row.get("kind") or "person").strip()
            cur = conn.execute(
                """INSERT INTO contacts (name, kind, handle, notes, nickname) VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(kind, handle) DO UPDATE SET name = excluded.name,
                     notes = excluded.notes,
                     nickname = CASE WHEN ? THEN excluded.nickname ELSE nickname END
                   RETURNING id""",
                (row["name"].strip(), kind, row["handle"].strip(),
                 (row.get("notes") or "").strip() or None,
                 " ".join((row.get("nickname") or "").split()) or None,
                 "nickname" in row),
            )
            contact_id = cur.fetchone()[0]

            for kind_name, label in (("birthday", "Birthday"), ("anniversary", "Anniversary")):
                if (row.get(kind_name) or "").strip():
                    m, d, y = occasions.parse_month_day(row[kind_name])
                    _upsert_occasion(conn, contact_id, kind_name, label, m, d, y)

            for name in filter(None, (h.strip() for h in (row.get("holidays") or "").split(";"))):
                try:
                    holiday = holidays.find(all_holidays, name)
                except UserError:
                    raise UserError(f"Unknown holiday {name!r} for {row['name']}: see "
                                    "`crm holiday list`, or add it with `crm holiday add`") from None
                m, d = holiday.placeholder()
                _upsert_occasion(conn, contact_id, "holiday", holiday.name, m, d, None, holiday.id)

            names = [t.strip() for t in (row.get("tags") or "").split(";") if t.strip()]
            for name in names:
                tags.tag_contacts(conn, name, [contact_id], commit=False)
            count += 1
    conn.commit()
    return count


def _upsert_occasion(conn, contact_id, kind, label, month, day, year, holiday_id=None) -> None:
    conn.execute(
        """INSERT INTO occasions (contact_id, kind, label, month, day, year, holiday_id)
           VALUES (?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(contact_id, kind, label) DO UPDATE SET
             month = excluded.month, day = excluded.day, year = excluded.year,
             holiday_id = excluded.holiday_id, source = 'direct'""",
        (contact_id, kind, label, month, day, year, holiday_id),
    )


# ---------- plan ----------

def refresh_messages(conn, settings: Settings, today: date) -> str | None:
    """Re-read Messages history (last-contacted dates and activity, counts only) so people
    just added show up in reports right away. Returns why it couldn't, or None."""
    from . import calls, chatdb, whatsapp
    whatsapp.sync_quietly(conn, settings, today)  # best-effort; never blocks adding someone
    calls.sync_quietly(conn, settings, today)
    try:
        chatdb.sync_stats(conn, settings)
        chatdb.sync_activity(conn, settings, today)
        chatdb.sync_patterns(conn, settings, today)
    except Exception as exc:  # no Full Disk Access, not on a Mac, ...
        return (f"couldn't read your Messages history yet ({exc}); their activity shows after "
                "crm sync-stats or the morning run")
    return None


def plan_drafts(conn, settings: Settings, today: date, rng=random) -> list[int]:
    """Create a draft for every occasion inside its lead window, and the message after
    each event whose next day has come (events.py). Idempotent.
    Which text each holiday draft gets: see messages.py."""
    tags.sync(conn)  # holidays given by tags reach contacts added since the last change
    family.sync(conn)  # partners' shared anniversaries follow any change
    created: list[int] = []
    by_id = {h.id: h for h in holidays.load(conn)}
    # not archived, and not you (your birthday is on Today, with nothing to send)
    rows = conn.execute(messages.OCCASION_SQL + " WHERE c.archived_at IS NULL AND c.is_me IS NOT 1").fetchall()
    for row in rows:
        if row["holiday_id"] is not None:
            when = by_id[row["holiday_id"]].next_on(today)  # None: no date listed (warned)
            if when is None or (when - today).days > row["lead_days"]:
                continue
        else:
            when = occasions.is_due_for_draft(row["month"], row["day"], row["lead_days"], today)
            if when is None:
                continue
        exists = conn.execute(
            "SELECT 1 FROM outbox WHERE occasion_id = ? AND send_on = ?",
            (row["id"], when.isoformat()),
        ).fetchone()
        if exists:
            continue
        choice, body = messages.compose(conn, row, when, settings, rng)
        cur = conn.execute(
            """INSERT INTO outbox (contact_id, occasion_id, send_on, body, source, message_id, note,
                                  message_version)
               VALUES (?, ?, ?, ?, ?, ?, ?, (SELECT version FROM messages WHERE id = ?))""",
            (row["contact_id"], row["id"], when.isoformat(), body, choice.source,
             choice.message_id, choice.note, choice.message_id),
        )
        created.append(cur.lastrowid)
    conn.commit()
    from . import events
    created += events.plan_follow_ups(conn, today)   # messages after events
    return created


# ---------- review ----------

def list_outbox(conn, status: str | None = None):
    sql = """SELECT x.id, x.send_on, x.status, x.body, x.error, x.attempted_at, x.sent_at,
                    x.source, x.note, x.contact_id, x.occasion_id, c.name, c.kind, c.timezone,
                    COALESCE(o.label, x.label) AS label, o.holiday_id, c.handle, c.send_via, x.sent_via,
                    x.send_at, h.send_at AS holiday_send_at, h.send_exact,
                    x.photo_id, x.photo_sent_at, x.attachment_kind, x.nudged_at,
                    COALESCE(x.send_at, h.send_at) AS timed_at
             FROM outbox x
             JOIN contacts c ON c.id = x.contact_id
             LEFT JOIN occasions o ON o.id = x.occasion_id
             LEFT JOIN holidays h ON h.id = o.holiday_id"""
    params: tuple = ()
    if status:
        sql += " WHERE x.status = ?"
        params = (status,)
    return conn.execute(sql + " ORDER BY x.send_on, x.id", params).fetchall()


# Which states each manual action may move a message from. 'unknown' (a send that may
# have gone out) is deliberately absent: only `resolve` or `crm verify` can change it.
_ALLOWED_FROM = {
    "approved": ("draft", "failed"),            # approve, retry
    "skipped": ("draft", "approved", "failed"),  # skip
    "draft": ("skipped",),                       # unskip
}


def set_status(conn, outbox_id: int, status: str) -> bool:
    """False if it isn't in a status this can change from, or (approving) it has neither
    text nor an attachment."""
    allowed = _ALLOWED_FROM[status]
    something = " AND (TRIM(body) != '' OR photo_id IS NOT NULL)" if status == "approved" else ""
    cur = conn.execute(
        f"""UPDATE outbox SET status = ?, error = NULL, updated_at = datetime('now')
            WHERE id = ? AND status IN ({",".join("?" * len(allowed))}){something}""",
        (status, outbox_id, *allowed),
    )
    conn.commit()
    return cur.rowcount == 1


def select_messages(conn, statuses, *, holiday_id: int | None = None,
                    tag_id: int | None = None, source: str | None = None):
    """Outbox messages in these statuses, narrowed by holiday, by tag (messages to
    anyone with it) and by source (personal / tag / pool / default). Oldest first."""
    sql = f"""SELECT x.id, x.send_on, x.status, x.body, x.source, x.note, c.name,
                     COALESCE(o.label, x.label) AS label
              FROM outbox x JOIN contacts c ON c.id = x.contact_id
              LEFT JOIN occasions o ON o.id = x.occasion_id
              WHERE x.status IN ({",".join("?" * len(statuses))})"""
    params: list = list(statuses)
    if holiday_id is not None:
        sql += " AND o.holiday_id = ?"
        params.append(holiday_id)
    if tag_id is not None:
        sql += " AND x.contact_id IN (SELECT contact_id FROM contact_tags WHERE tag_id = ?)"
        params.append(tag_id)
    if source is not None:
        sql += " AND x.source = ?"
        params.append(source)
    return conn.execute(sql + " ORDER BY x.send_on, x.id", params).fetchall()


BULK_STATUSES = {"approve": ("draft",), "skip": ("draft", "approved", "failed")}


def bulk_targets(conn, action: str, *, holiday=None, tag=None, source=None,
                 include_flagged: bool = False):
    """What bulk approve/skip would change: (rows, flagged_left_out). Approve takes drafts
    only and leaves out flagged ones (a * note) unless include_flagged."""
    from . import manage
    from . import tags as tags_mod
    if not (holiday or tag or source):
        raise UserError("Say which messages: a holiday, a tag or a source")
    rows = select_messages(
        conn, BULK_STATUSES[action],
        holiday_id=manage.get_holiday(conn, holiday).id if holiday else None,
        tag_id=tags_mod.get(conn, tag)["id"] if tag else None,
        source=source,
    )
    if action != "approve" or include_flagged:
        return rows, []
    return [r for r in rows if not r["note"]], [r for r in rows if r["note"]]


def get_message(conn, outbox_id: int):
    return conn.execute("SELECT * FROM outbox WHERE id = ?", (outbox_id,)).fetchone()


def resolve_unknown(conn, outbox_id: int, outcome: str) -> bool:
    """You checked Messages yourself: mark an 'unknown' message as sent or failed.
    'failed' makes it retryable with `crm retry`."""
    if outcome == "sent":
        cur = conn.execute(
            """UPDATE outbox SET status = 'sent', error = NULL,
                 sent_at = COALESCE(attempted_at, datetime('now')), updated_at = datetime('now')
               WHERE id = ? AND status = 'unknown'""",
            (outbox_id,),
        )
    elif outcome == "failed":
        cur = conn.execute(
            """UPDATE outbox SET status = 'failed', error = 'marked not sent by you',
                 updated_at = datetime('now')
               WHERE id = ? AND status = 'unknown'""",
            (outbox_id,),
        )
    else:
        raise ValueError(outcome)
    conn.commit()
    return cur.rowcount == 1


def set_send_time(conn, outbox_id: int, text: str) -> str | None:
    """Give a message its own send time ("6pm", "00:00", "midnight"), or "" / "default" to
    go back to the holiday's time or the daily run time. Only before it's sent; it doesn't
    need approving again (the text hasn't changed). Returns the stored "HH:MM" or None."""
    at = holidays.parse_send_at(text)
    cur = conn.execute(
        """UPDATE outbox SET send_at = ?, updated_at = datetime('now')
           WHERE id = ? AND status IN ('draft', 'approved', 'failed')""", (at, outbox_id))
    conn.commit()
    if cur.rowcount != 1:
        if not get_message(conn, outbox_id):
            raise UserError(f"No message #{outbox_id}")
        raise UserError(f"#{outbox_id} has already been sent or skipped: its time can't change")
    return at


def _attachment_target(conn, outbox_id: int):
    row = conn.execute("""SELECT x.status, x.photo_id, x.photo_sent_at, c.kind, c.handle, c.send_via, c.service,
                                 s.service AS detected_service
                          FROM outbox x JOIN contacts c ON c.id = x.contact_id
                          LEFT JOIN contact_stats s ON s.contact_id = c.id WHERE x.id = ?""",
                       (outbox_id,)).fetchone()
    if row is None:
        raise UserError(f"No message #{outbox_id}")
    if row["status"] not in ("draft", "approved", "failed"):
        raise UserError(f"#{outbox_id} has already been sent or skipped: its attachment can't change")
    if row["photo_sent_at"]:
        raise UserError(f"#{outbox_id}'s attachment has already gone: only the text is left to send")
    return row


def attach_file(conn, settings: Settings, outbox_id: int, data: bytes, name: str | None = None) -> str:
    """Put a photo, video, audio file or PDF on a message (replacing any it had). Like
    editing the text, an approved message goes back to draft so you approve what's
    actually sent. Returns its kind."""
    row = _attachment_target(conn, outbox_id)
    if row["send_via"] == "whatsapp":
        raise UserError("On WhatsApp, add it yourself when you send: Carmen can only fill in the text")
    kind = media.kind_of(media.check(data))
    if _service_for(row) == "sms" and (problem := media.sms_problem(kind, len(data))):
        raise UserError(problem)
    new = media.add(settings, data, name)
    conn.execute("""UPDATE outbox SET photo_id = ?, attachment_kind = ?, photo_name = NULL, status = 'draft',
                      error = NULL, updated_at = datetime('now') WHERE id = ?""", (new, kind, outbox_id))
    conn.commit()
    if row["photo_id"]:
        media.remove(settings, row["photo_id"])
    return kind


def remove_file(conn, settings: Settings, outbox_id: int) -> bool:
    """Take the attachment off a message (back to draft, like an edit). False if it had none."""
    row = _attachment_target(conn, outbox_id)
    if not row["photo_id"]:
        return False
    if not conn.execute("SELECT TRIM(body) FROM outbox WHERE id = ?", (outbox_id,)).fetchone()[0]:
        raise UserError("The attachment is all this message has: write some text first, or skip the message")
    conn.execute("""UPDATE outbox SET photo_id = NULL, attachment_kind = NULL, photo_name = NULL,
                      status = 'draft', error = NULL, updated_at = datetime('now') WHERE id = ?""",
                 (outbox_id,))
    conn.commit()
    media.remove(settings, row["photo_id"])
    return True


def edit_body(conn, outbox_id: int, body: str) -> bool:
    """Editing an approved message sends it back to draft so you re-approve what's actually
    sent. The text can be empty only if it has an attachment (then that's the message)."""
    body = body.strip()
    if not body:
        row = conn.execute("SELECT photo_id FROM outbox WHERE id = ?", (outbox_id,)).fetchone()
        if row is None or not row["photo_id"]:
            raise UserError("The message is empty: write something or attach a file")
    cur = conn.execute(
        """UPDATE outbox SET body = ?, status = 'draft', error = NULL, updated_at = datetime('now'),
             message_version = (SELECT version FROM messages WHERE id = outbox.message_id)
           WHERE id = ? AND status IN ('draft', 'approved', 'failed')""",
        (body, outbox_id),
    )
    conn.commit()
    return cur.rowcount == 1


def digest(conn, ids: list[int], *, reply: bool = False) -> str:
    """New drafts for the digest. reply: you'll get it by text and can reply to approve."""
    if not ids:
        return ""
    marks = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT x.id, x.send_on, x.body, x.source, x.note, c.name FROM outbox x
            JOIN contacts c ON c.id = x.contact_id WHERE x.id IN ({marks})""",
        ids,
    ).fetchall()
    lines = ["New drafts to review:"]
    for r in rows:
        source = f" [{r['source']}]" if r["source"] else ""
        lines.append(f"#{r['id']} {r['name']} ({r['send_on']}){source}: {r['body']}")
        if r["note"]:
            lines.append(f"  * {show_note(r['note'], r['id'])}")
    lines.append("Reply y and the numbers to approve (y 4 5), or skip 6."
                 if reply else "Approve with: crm approve <id>")
    return "\n".join(lines)


def show_note(note: str, outbox_id: int) -> str:
    return note.replace(messages.ID_HINT, str(outbox_id))


def stale_contacts(conn, days: int):
    return conn.execute(
        """SELECT c.id, c.name, s.last_sent_at, s.last_received_at, k.last_call_at
           FROM contacts c LEFT JOIN all_stats s ON s.contact_id = c.id
           LEFT JOIN call_stats k ON k.contact_id = c.id
           WHERE c.kind = 'person' AND c.archived_at IS NULL AND c.is_me IS NOT 1
             AND MAX(COALESCE(s.last_sent_at, ''), COALESCE(s.last_received_at, ''),
                     COALESCE(k.last_call_at, '')) < datetime('now', ?)
           ORDER BY c.name""",
        (f"-{days} days",),
    ).fetchall()


# ---------- send ----------

# A greeting that is more than this late is not sent (no "Merry Christmas" in January).
# 1 = the day after still goes out, e.g. if the Mac was asleep for the morning run.
SEND_GRACE_DAYS = 1


class SendReport(NamedTuple):
    sent: int = 0
    failed: int = 0
    unknown: int = 0    # timed out or interrupted; may have gone out, never auto-retried
    deferred: int = 0   # over the per-run cap; they go out on the next run
    paused: bool = False
    later: int = 0      # waiting for the daily run time where the contact lives
    awake_until: datetime | None = None   # a holiday's spread-out sends are under way: keep the Mac up

    def plus(self, other: SendReport) -> SendReport:
        """Two passes together: counts added; what's still waiting is the later pass's."""
        return SendReport(self.sent + other.sent, self.failed + other.failed,
                          self.unknown + other.unknown, other.deferred, self.paused or other.paused,
                          other.later, other.awake_until)

    def summary(self, dry_run: bool) -> str:
        if self.paused:
            return f"Paused (CRM_PAUSE=1): {self.deferred} due message(s) not sent"
        parts = [f"Sent {self.sent}", f"failed {self.failed}"]
        if self.unknown:
            parts.append(f"unknown {self.unknown} (check Messages, then crm resolve)")
        if self.deferred:
            parts.append(f"waiting {self.deferred} (over CRM_MAX_SENDS, next run)")
        if self.later:
            parts.append(f"{self.later} later today (spread out, or at their local time)")
        return ", ".join(parts) + (" (dry run)" if dry_run else "")


def _service_for(row) -> str:
    """Hand-set service, else what sync-stats detected, else iMessage. A detected RCS (from
    before migration 0038) goes as SMS; an email can only take iMessage, so detected SMS
    history on their number doesn't apply when their messages go to their email. A group
    chat's id says which it is ("SMS;+;chat…" is a green-bubble group)."""
    if "kind" in row.keys() and row["kind"] == "group":
        return "sms" if (row["handle"] or "").lower().startswith(("sms;", "rcs;")) else "imessage"
    detected = {"rcs": "sms"}.get(row["detected_service"], row["detected_service"])
    if not row["service"] and detected == "sms" and "handle" in row.keys() and "@" in (row["handle"] or ""):
        detected = "imessage"
    return row["service"] or detected or "imessage"


_SEND_SQL = """SELECT x.id, x.body, x.send_on, x.status, c.name, c.kind, c.handle, c.service, c.timezone,
                     c.send_via, s.service AS detected_service, x.send_at, hs.send_exact,
                     x.photo_id, x.photo_sent_at,
                     COALESCE(x.send_at, hs.send_at) AS timed_at
              FROM outbox x
              JOIN contacts c ON c.id = x.contact_id
              LEFT JOIN contact_stats s ON s.contact_id = c.id
              LEFT JOIN occasions os ON os.id = x.occasion_id
              LEFT JOIN holidays hs ON hs.id = os.holiday_id"""

def wake_command(holiday, today: date) -> str | None:
    """For a holiday with its own send time: the one-off command that wakes the Mac 5
    minutes before its next date. You run it yourself, with your password; Carmen
    never runs sudo. None if there's no send time or no next date."""
    if not holiday.send_at:
        return None
    when = holiday.next_on(today)
    if when is None:
        return None
    wake = datetime.combine(when, time.fromisoformat(holiday.send_at)) - timedelta(minutes=5)
    return f'sudo pmset schedule wake "{wake:%m/%d/%Y %H:%M:%S}"'


# A holiday's own send time (holidays.send_at) missed by more than this (the Mac was
# asleep) falls back to the normal daily-run rule.
TIMED_GRACE = timedelta(hours=3)


def timed_target(send_on: str, send_at: str | None, timezone: str | None) -> datetime | None:
    """When a message with its own send time (or its holiday's) goes: that time on its day,
    in the person's time zone if they have one, else here. None: no send time of its own."""
    if not send_at:
        return None
    naive = datetime.combine(date.fromisoformat(send_on), time.fromisoformat(send_at))
    tz = _zone(timezone)
    return naive.replace(tzinfo=tz) if tz else naive.astimezone()


def timed_spread(own_at: str | None, holiday_at: str | None, exact, minutes: int) -> int:
    """How many minutes a timed message's sends are spread over: a holiday's send time
    uses the send_spread setting unless the holiday is set to exact; a message's own time
    is always exact (0)."""
    return minutes if holiday_at and not own_at and not exact else 0


def timed_slot(conn, own_at: str | None, holiday_at: str | None, exact) -> str | None:
    """ "at 6:00 PM" or "6:00 PM–6:30 PM" (spread), in your time format; None without a
    send time of its own or its holiday's."""
    from . import prefs
    at = own_at or holiday_at
    if not at:
        return None
    span = timed_spread(own_at, holiday_at, exact, spread(conn))
    if not span:
        return f"at {prefs.clock(conn, at)}"
    return f"{prefs.clock(conn, at)}–{prefs.clock(conn, _plus(time.fromisoformat(at), span).strftime('%H:%M'))}"


# How long to wait for Messages to confirm a photo went, checking every PHOTO_POLL seconds.
# Seen on macOS 26: 29 and 44 seconds for a photo from an iPhone.
PHOTO_WAIT = 90
PHOTO_POLL = 2
PHOTO_PENDING = "The attachment was handed to Messages but not confirmed yet; the text goes once it is"


# A send still under way after this long is treated as one that really timed out.
SENDING_FOR = timedelta(minutes=10)


def progress(status: str, error: str | None, attempted_at: str | None, now: datetime | None = None) -> str | None:
    """For an 'unknown' message, what's actually going on: 'sending' (being sent right now:
    a photo can take a minute), 'photo_pending' (its photo is with Messages, the text
    follows once Messages confirms it), or None (it really may or may not have gone)."""
    if status != "unknown":
        return None
    if error and error.startswith(PHOTO_PENDING):
        return "photo_pending"
    if error == "send in progress" and attempted_at:
        started = datetime.strptime(attempted_at, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
        if (now or datetime.now(UTC)) - started < SENDING_FOR:
            return "sending"
    return None


def _wait_for_photo(settings: Settings, row, name: str, since: str | None) -> tuple[str | None, int]:
    import time as clock

    from . import chatdb
    waited = 0.0
    while True:
        outcome, code = chatdb.photo_outcome(settings, row["kind"], row["handle"], name, since)
        if outcome or waited >= PHOTO_WAIT:
            return outcome, code
        clock.sleep(PHOTO_POLL)
        waited += PHOTO_POLL


def _send_photo(conn, settings: Settings, row) -> str:
    """The attachment, before the text. 'sent' only once Messages' database shows it went;
    'failed' (nothing went: a retry sends both); 'unknown' (not confirmed: chatdb's verify
    settles it later, and the text waits, so neither can go twice)."""
    if settings.dry_run:
        print(f"[dry-run] -> {row['kind']}:{row['handle']}: (attachment for #{row['id']})")
        return "sent"
    path = None
    try:
        path = media.stage(settings, row["photo_id"], row["id"], sms=_service_for(row) == "sms")
        conn.execute("UPDATE outbox SET photo_name = ? WHERE id = ?",
                     (str(path.relative_to(media.stage_dir())), row["id"]))
        conn.commit()
        sender.send_file(row["handle"], str(path), dry_run=False, service=_service_for(row), kind=row["kind"])
    except sender.SendTimeout as exc:
        conn.execute("UPDATE outbox SET error = ?, updated_at = datetime('now') WHERE id = ?",
                     (f"{PHOTO_PENDING} ({exc})", row["id"]))
        return "unknown"
    except Exception as exc:
        media.unstage(path)
        conn.execute("""UPDATE outbox SET status = 'failed', photo_name = NULL, updated_at = datetime('now'),
                          error = ? WHERE id = ?""",
                     (f"The attachment couldn't be sent ({exc}); the text wasn't sent either", row["id"]))
        return "failed"
    since = conn.execute("SELECT attempted_at FROM outbox WHERE id = ?", (row["id"],)).fetchone()[0]
    outcome, code = _wait_for_photo(settings, row, path.name, since)
    if outcome == "sent":
        media.unstage(path)       # Messages has its own copy now
        conn.execute("UPDATE outbox SET photo_sent_at = datetime('now') WHERE id = ?", (row["id"],))
        return "sent"
    if outcome == "failed":
        media.unstage(path)
        conn.execute("""UPDATE outbox SET status = 'failed', updated_at = datetime('now'),
                          error = ? WHERE id = ?""",
                     (f"The attachment didn't send (Messages error {code}); the text wasn't sent either. "
                      "Retry sends both.", row["id"]))
        return "failed"
    conn.execute("UPDATE outbox SET error = ?, updated_at = datetime('now') WHERE id = ?",
                 (PHOTO_PENDING, row["id"]))
    return "unknown"


def _send_one(conn, settings: Settings, row) -> str:
    """Send one approved message. Returns 'sent', 'failed', 'unknown' or 'skipped' (someone
    else already claimed it). A real send is claimed as 'unknown' first, only if it's still
    approved, so a timeout, crash or a second sender can never send it twice. A photo goes
    first, and the text only once the photo is confirmed (a retry after the photo went
    sends only the text)."""
    if not settings.dry_run:
        claimed = conn.execute(
            """UPDATE outbox SET status = 'unknown', error = 'send in progress',
                 attempted_at = datetime('now'), updated_at = datetime('now')
               WHERE id = ? AND status = 'approved'""",
            (row["id"],),
        ).rowcount
        conn.commit()
        if not claimed:
            return "skipped"
    if row["photo_id"] and not row["photo_sent_at"]:
        photo = _send_photo(conn, settings, row)
        if photo != "sent":
            conn.commit()
            return photo
    if row["photo_id"] and not row["body"].strip():     # nothing but the attachment: done
        if not settings.dry_run:
            conn.execute("""UPDATE outbox SET status = 'sent', error = NULL, sent_at = datetime('now'),
                              verified_at = datetime('now'), updated_at = datetime('now') WHERE id = ?""",
                         (row["id"],))
        conn.commit()
        return "sent"
    try:
        sender.send(row["kind"], row["handle"], row["body"],
                    dry_run=settings.dry_run, service=_service_for(row))
    except sender.SendTimeout as exc:
        conn.execute("UPDATE outbox SET error = ?, updated_at = datetime('now') WHERE id = ?",
                     (str(exc), row["id"]))
        outcome = "unknown"
    except Exception as exc:  # keep going; record the error for review
        conn.execute(
            "UPDATE outbox SET status = 'failed', error = ?, updated_at = datetime('now') WHERE id = ?",
            (str(exc), row["id"]),
        )
        outcome = "failed"
    else:
        if not settings.dry_run:
            conn.execute(
                """UPDATE outbox SET status = 'sent', error = NULL, sent_at = datetime('now'),
                   updated_at = datetime('now') WHERE id = ?""",
                (row["id"],),
            )
        outcome = "sent"
    conn.commit()
    return outcome


def finish_photo_sends(conn, settings: Settings, ids, today: date) -> SendReport:
    """The texts of messages whose photo was just confirmed (chatdb.settle_photos): right
    away, so the text follows its photo, whatever the time (the photo already went).
    Not when paused, and not if it's past the grace days (send_due marks those failed)."""
    report = SendReport()
    for i in ids:
        row = conn.execute(_SEND_SQL + " WHERE x.id = ? AND x.status = 'approved'", (i,)).fetchone()
        if row is None or (today - date.fromisoformat(row["send_on"])).days > SEND_GRACE_DAYS:
            continue
        if settings.paused:
            report = report.plus(SendReport(deferred=1, paused=True))
            continue
        outcome = _send_one(conn, settings, row)
        report = report.plus(SendReport(sent=outcome == "sent", failed=outcome == "failed",
                                        unknown=outcome == "unknown"))
    return report


# Photos make a run slow (each waits for Messages). If a pass took this long, go round
# again so messages whose minute came meanwhile don't wait for the next check (the
# 5-minute job doesn't start again while one is still running).
CATCH_UP_AFTER = timedelta(seconds=60)
MAX_PASSES = 10


def send_all_due(conn, settings: Settings, today: date, *, only_local: bool = False,
                 clock=None) -> SendReport:
    """send_due, then again while sending took long enough for more to come due."""
    clock = clock or (lambda: datetime.combine(today, datetime.now().time()).astimezone())
    total = None
    for _ in range(MAX_PASSES):
        started = clock()
        report = send_due(conn, settings, today, started, only_local=only_local)
        total = report if total is None else total.plus(report)
        if not (report.sent or report.failed or report.unknown) or clock() - started < CATCH_UP_AFTER:
            break
    return total


def send_now(conn, settings: Settings, outbox_id: int, today: date) -> str:
    """Send one approved message right away instead of waiting for the next run. Same
    rules as send_due (pause, dry run, never twice). Returns the outcome; 'dry run' when
    CRM_DRY_RUN=1 (only printed, still approved)."""
    row = conn.execute(_SEND_SQL + " WHERE x.id = ?", (outbox_id,)).fetchone()
    if row is None:
        raise UserError(f"No message #{outbox_id}")
    if row["status"] != "approved":
        raise UserError(f"#{outbox_id} is {row['status']}: only approved messages can be sent")
    if row["send_via"] == "whatsapp":
        raise UserError(f"#{outbox_id} is for WhatsApp: send it with its link (crm whatsapp), then mark it sent")
    if settings.paused:
        raise UserError("Sending is paused (CRM_PAUSE=1 in .env): nothing was sent")
    send_on = date.fromisoformat(row["send_on"])
    if send_on > today:
        raise UserError(f"#{outbox_id} is scheduled for {row['send_on']}; it goes out then")
    if (today - send_on).days > SEND_GRACE_DAYS:
        raise UserError(f"#{outbox_id} was for {row['send_on']}, too late to send")
    outcome = _send_one(conn, settings, row)
    if outcome == "skipped":
        raise UserError(f"#{outbox_id} is already being sent")
    return "dry run" if settings.dry_run and outcome == "sent" else outcome


def write_message(conn, contact_id: int, body: str, send_on: date, today: date,
                  label: str | None = None, send_at: str | None = None, *,
                  attachment_follows: bool = False) -> int:
    """A one-off message you wrote, not tied to an occasion. Starts as a draft; once
    approved it goes out on send_on like any other message (at send_at, e.g. "6pm", if
    given; else at the daily run time). attachment_follows: the text may be empty, since
    a file is attached next (then the file is the whole message)."""
    from . import manage
    manage.get_contact(conn, contact_id)
    body = (body or "").strip()
    if not body and not attachment_follows:
        raise UserError("The message is empty: write something or attach a file")
    if send_on < today:
        raise UserError("The send date can't be in the past")
    label = " ".join((label or "").split()) or "Message"
    cur = conn.execute(
        """INSERT INTO outbox (contact_id, send_on, body, status, source, label, send_at)
           VALUES (?, ?, ?, 'draft', 'personal', ?, ?)""",
        (contact_id, send_on.isoformat(), body, label, holidays.parse_send_at(send_at or "")),
    )
    conn.commit()
    return cur.lastrowid


# Someone with a time zone gets their message at your daily run time in their time zone,
# and never this late in their evening (it waits for their next morning instead).
QUIET_FROM = time(21, 0)


def _zone(name: str | None) -> ZoneInfo | None:
    try:
        return ZoneInfo(name) if name else None
    except (ZoneInfoNotFoundError, ValueError):
        return None


def run_time(conn) -> time:
    from . import prefs
    hour, minute = map(int, prefs.load(conn)[prefs.TIME_KEY].split(":"))
    return time(hour, minute)


def spread(conn) -> int:
    """Minutes to spread sends over after the daily run time (0: all at once)."""
    from . import prefs
    return int(prefs.load(conn)["send_spread"])


def offset(outbox_id: int, send_on: str, minutes: int) -> int:
    """This message's minute within the spread window: random-looking across messages,
    but always the same for the same message, so it never moves."""
    if minutes <= 0:
        return 0
    digest = hashlib.sha256(f"{outbox_id}:{send_on}".encode()).digest()
    return int.from_bytes(digest[:4], "big") % minutes


def _plus(at: time, minutes: int) -> time:
    return (datetime.combine(date(2000, 1, 1), at) + timedelta(minutes=minutes)).time()


def local_send(send_on: str, zone: str | None, at: time, minutes: int = 0) -> dict | None:
    """When a message to someone with a time zone goes out: their date and time (and the
    end of the spread window), and the same moment in this Mac's time zone (ISO, with
    offset). None without a time zone."""
    tz = _zone(zone)
    if tz is None:
        return None
    moment = datetime.combine(date.fromisoformat(send_on), at, tzinfo=tz)
    return {"timezone": zone, "their_time": at.strftime("%H:%M"),
            "their_until": _plus(at, minutes).strftime("%H:%M") if minutes else None,
            "your_time": moment.astimezone().isoformat(timespec="minutes")}


def send_window(at: time, minutes: int) -> dict | None:
    """With sends spread out: the window here ("09:05" to "10:05"). None when off."""
    if not minutes:
        return None
    return {"from": at.strftime("%H:%M"), "until": _plus(at, minutes).strftime("%H:%M")}


def send_due(conn, settings: Settings, today: date, now: datetime | None = None, *,
             only_local: bool = False) -> SendReport:
    """Send approved messages whose time has come, oldest first.

    - Most go out on their day, at the daily run. Someone with a time zone gets theirs at
      your daily run time in their time zone (between then and 9 PM there; later than
      that, it waits for their next morning).
    - With sends spread out (the send_spread setting, in minutes), each message gets its
      own minute in that window after the daily run time (here, or theirs), so people
      don't all get theirs at once. Late ones (from earlier days) don't wait.
    - A message with its own send time goes at exactly that time; one with its holiday's
      send time gets its own minute in the spread window after it, unless the holiday is
      set to exact. Either way, in their time zone if they have one, even after 9 PM;
      missed by more than 3 hours, it goes the normal way. While a holiday's window is
      under way, awake_until says until when to keep the Mac awake.
    - The 5-minute check (only_local=True) sends what has come due between daily runs:
      messages to people with a time zone, and spread-out ones; never after 9 PM.
    - Messages more than SEND_GRACE_DAYS late (in their time zone, if they have one) are
      marked failed instead of sent late.
    - At most settings.max_sends are attempted per run; the rest wait.
    - settings.paused sends nothing.
    - A real send is marked 'unknown' before AppleScript runs and updated afterwards, so
      a timeout or crash mid-send can never lead to an automatic second send.
    """
    now = now or datetime.combine(today, datetime.now().time()).astimezone()
    at = run_time(conn)
    window = spread(conn)
    here = now.astimezone().replace(tzinfo=None)
    candidates = conn.execute(   # a day ahead too: it may already be tomorrow where they are
        _SEND_SQL + " WHERE x.status = 'approved' AND c.send_via = 'messages' AND x.send_on <= ?"
                    " ORDER BY x.send_on, x.id",   # WhatsApp ones wait for you (onetap)
        ((today + timedelta(days=1)).isoformat(),),
    ).fetchall()
    rows, later, awake_until = [], 0, None
    for row in candidates:
        target = timed_target(row["send_on"], row["timed_at"], row["timezone"])
        if target is not None:          # its own time, or the holiday's (New Year's at midnight)
            span = timed_spread(row["send_at"], row["timed_at"], row["send_exact"], window)
            start, target = target, target + timedelta(minutes=offset(row["id"], row["send_on"], span))
            if now < target:
                later += 1
                if span and now >= start:   # its holiday's window is under way
                    awake_until = max(awake_until or target, target)
                continue
            if now - target <= TIMED_GRACE:
                rows.append((row, 0))   # a time you chose: the 9 PM cutoff doesn't apply
                continue
            # missed by more than 3 hours: the normal way below (the daily run time)
        send_on = date.fromisoformat(row["send_on"])
        tz = _zone(row["timezone"])
        mine = _plus(at, offset(row["id"], row["send_on"], window))
        if tz is None:
            if send_on > today or (only_local and not window):
                continue
            late_by = (today - send_on).days
            if window and late_by == 0 and here.time() < mine:
                later += 1          # its minute in the spread hasn't come yet
                continue
            if only_local and not (at <= here.time() < QUIET_FROM):
                continue            # between daily runs: only in the day, never late in the evening
            rows.append((row, late_by))
            continue
        their = now.astimezone(tz)
        late_by = (their.date() - send_on).days
        if late_by < 0:
            later += 1
            continue
        if late_by <= SEND_GRACE_DAYS and not (mine <= their.time().replace(tzinfo=None) < QUIET_FROM):
            later += 1
            continue
        rows.append((row, late_by))
    if settings.paused:
        return SendReport(deferred=len(rows), paused=True, later=later)

    sent = failed = unknown = deferred = attempts = 0
    for row, late_by in rows:
        if late_by > SEND_GRACE_DAYS:
            conn.execute(
                "UPDATE outbox SET status = 'failed', error = ?, updated_at = datetime('now') WHERE id = ?",
                (f"missed: {late_by} days past {row['send_on']}, not sent", row["id"]),
            )
            conn.commit()
            failed += 1
            continue
        if attempts >= settings.max_sends:
            deferred += 1
            continue
        attempts += 1

        outcome = _send_one(conn, settings, row)
        sent += outcome == "sent"
        failed += outcome == "failed"
        unknown += outcome == "unknown"
    return SendReport(sent, failed, unknown, deferred, later=later, awake_until=awake_until)
