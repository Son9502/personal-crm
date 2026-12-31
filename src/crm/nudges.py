"""WhatsApp nudges: a text to you (CRM_MY_HANDLE) when an approved WhatsApp message is due,
at its time in their time zone, so a New Year's message reaches Lagos at midnight there
rather than in your next morning's digest.

Carmen can't send on WhatsApp (onetap.py), so the nudge carries the same link as the
digest: tap it, WhatsApp opens with the message filled in, press send.

When a nudge goes:
- a message with its own send time, or its holiday's (New Year's at 00:00): that time on
  its day, in their time zone if they have one;
- else, for someone with a time zone: your daily run time, their time;
- else nothing: it's in the daily digest, at your daily run time, as before (also for
  someone whose time zone runs on your time just now).
Late at night for you (22:00 to 07:00 your time), the nudge_night setting says whether it
goes anyway ("send", the default) or the evening before, at 21:00 ("before").

All nudges due at once go in one text. One missed by more than GRACE (the Mac was asleep)
isn't sent: the next digest lists the message, as before. Sending paused, no
CRM_MY_HANDLE, or the whatsapp_nudges setting off: no nudges.

Marked sent by itself: after a nudge, once WhatsApp (whatsapp.py, counts only) shows you
messaged them within CONFIRM_WITHIN of it, the message is marked sent. "sent 12" by reply,
or Sent on WhatsApp in the web app, still works; Not sent after all undoes either.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

from . import onetap, prefs

GRACE = timedelta(hours=6)
CONFIRM_WITHIN = timedelta(hours=12)
NIGHT_FROM, NIGHT_UNTIL, EVENING = time(22, 0), time(7, 0), time(21, 0)
HEADER = "📱 Carmen"

_SQL = """SELECT x.id, x.body, x.send_on, x.nudged_at, c.id AS contact_id, c.name, c.handle, c.timezone,
                 COALESCE(o.label, x.label) AS label, COALESCE(x.send_at, h.send_at) AS timed_at
          FROM outbox x JOIN contacts c ON c.id = x.contact_id
          LEFT JOIN occasions o ON o.id = x.occasion_id
          LEFT JOIN holidays h ON h.id = o.holiday_id
          WHERE x.status = 'approved' AND c.send_via = 'whatsapp'"""


def _stamp(moment: datetime) -> str:
    """UTC, the way SQLite's datetime('now') and whatsapp_stats write it."""
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


def their_moment(conn, send_on: str, timed_at: str | None, timezone: str | None) -> datetime | None:
    """When the message is due where they are (aware), or None: no time zone and no send
    time of its own, so the daily digest covers it."""
    from .service import _zone, run_time, timed_target
    if timed_at:
        return timed_target(send_on, timed_at, timezone)
    tz = _zone(timezone)
    if tz is None:
        return None
    return datetime.combine(date.fromisoformat(send_on), run_time(conn), tzinfo=tz)


def nudge_at(conn, send_on: str, timed_at: str | None, timezone: str | None,
             here=None) -> datetime | None:
    """When its nudge goes (aware; `here` is your time zone, default this Mac's), with
    nudge_night applied. None: no nudge (the digest covers it)."""
    due = their_moment(conn, send_on, timed_at, timezone)
    if due is None:
        return None
    if prefs.load(conn)["nudge_night"] != "before":
        return due
    mine = due.astimezone(here) if here else due.astimezone()
    if mine.time() >= NIGHT_FROM:
        return mine.replace(hour=EVENING.hour, minute=0, second=0, microsecond=0)
    if mine.time() < NIGHT_UNTIL:
        return (mine - timedelta(days=1)).replace(hour=EVENING.hour, minute=0, second=0, microsecond=0)
    return due


def place(zone: str | None) -> str:
    """ "Lagos" for Africa/Lagos, "Buenos Aires" for America/Argentina/Buenos_Aires."""
    return (zone or "").rsplit("/", 1)[-1].replace("_", " ")


def _line(conn, r, due: datetime | None) -> list[str]:
    what = r["label"] or "message"
    when = ""
    if due is not None:
        clock = prefs.clock(conn, due.strftime("%H:%M"))
        when = f" ({clock} in {place(r['timezone'])})" if r["timezone"] else f" ({clock})"
    return [f"#{r['id']} {r['name']} · {what}{when}", onetap.web_link(r["handle"], r["body"]) or ""]


def compose(conn, rows) -> str:
    """The nudge text: each message with its link, then what to do."""
    lines = [f"{HEADER}: time to send on WhatsApp"]
    for r in rows:
        lines += ["", *_line(conn, r, their_moment(conn, r["send_on"], r["timed_at"], r["timezone"]))]
    ids = " ".join(str(r["id"]) for r in rows)
    lines += ["", f"Tap a link and press send. Reply “sent {ids}” after, or Carmen marks it sent once "
                  "WhatsApp shows you messaged them."]
    return "\n".join(lines)


def due_now(conn, now: datetime) -> list:
    """Approved WhatsApp messages whose nudge has come and wasn't sent yet."""
    out = []
    for r in conn.execute(_SQL + " AND x.nudged_at IS NULL AND x.send_on <= ? ORDER BY x.send_on, x.id",
                          ((now.date() + timedelta(days=1)).isoformat(),)):
        at = nudge_at(conn, r["send_on"], r["timed_at"], r["timezone"], here=now.tzinfo)
        if at is None or (not r["timed_at"] and at.utcoffset() == now.utcoffset()):
            continue    # the digest covers it: no time of its own, and their time is yours
        if at <= now <= at + GRACE:
            out.append(r)
    return out


def send_due(conn, settings, now: datetime, text_me) -> list[int]:
    """Text you the nudges due now, in one message; text_me(message) -> True if it went.
    Returns the ids nudged."""
    if not settings.my_handle or settings.paused or prefs.load(conn)["whatsapp_nudges"] != "on":
        return []
    rows = due_now(conn, now)
    if not rows or not text_me(compose(conn, rows)):
        return []
    ids = [r["id"] for r in rows]
    conn.executemany("UPDATE outbox SET nudged_at = ? WHERE id = ? AND nudged_at IS NULL",
                     [(_stamp(now), i) for i in ids])
    conn.commit()
    return ids


def waiting(conn) -> int:
    """Nudged but not sent yet: worth reading WhatsApp for (confirm)."""
    return conn.execute(f"SELECT COUNT(*) FROM ({_SQL} AND x.nudged_at IS NOT NULL)").fetchone()[0]


def confirm(conn) -> list[str]:
    """Mark sent the nudged messages WhatsApp shows you sent something on, to that person,
    within CONFIRM_WITHIN after the nudge. Returns their names."""
    done = []
    rows = conn.execute(f"""SELECT n.id, n.name, n.nudged_at, w.last_sent_at
                            FROM ({_SQL} AND x.nudged_at IS NOT NULL) n
                            JOIN whatsapp_stats w ON w.contact_id = n.contact_id
                            WHERE w.last_sent_at >= n.nudged_at""").fetchall()
    for r in rows:
        nudged = datetime.strptime(r["nudged_at"], "%Y-%m-%d %H:%M:%S")
        sent = datetime.strptime(r["last_sent_at"], "%Y-%m-%d %H:%M:%S")
        if sent - nudged > CONFIRM_WITHIN:
            continue
        conn.execute("""UPDATE outbox SET status = 'sent', sent_via = 'whatsapp', error = NULL,
                          sent_at = ?, updated_at = datetime('now')
                        WHERE id = ? AND status = 'approved'""", (r["last_sent_at"], r["id"]))
        done.append(r["name"])
    conn.commit()
    return done
