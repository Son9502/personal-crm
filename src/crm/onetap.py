"""One-tap send on WhatsApp: no automation, just a link that opens WhatsApp with the message
filled in, to the right person. You press send; then the message is marked sent.

WhatsApp has no way for another app to send for you (no AppleScript; its business API is a
separate business number), and automating the app breaks its terms. So for contacts set to
"send on WhatsApp", the daily run doesn't send: approved messages wait in a list from their
send day until you tap and send them (or skip them). Nothing about it leaves the Mac until
you open a link.

Links:
- whatsapp://send?phone=…&text=…  opens the WhatsApp app directly (web app).
- https://wa.me/<number>?text=…    for the texted digest (Messages only makes http links
  tappable). On a phone with WhatsApp it opens the app; elsewhere WhatsApp's web page.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from urllib.parse import quote

from .chatdb import normalize_handle
from .errors import UserError

VIA = ("messages", "whatsapp")


def number(handle: str | None) -> str | None:
    """The digits WhatsApp wants (country code first, no +), or None for an email, a group
    chat id or a short code."""
    key = normalize_handle(handle or "")
    if not key.startswith("+") or not key[1:].isdigit() or len(key) < 9:
        return None
    return key[1:]


def app_link(handle: str, body: str) -> str | None:
    digits = number(handle)
    return f"whatsapp://send?phone={digits}&text={quote(body, safe='')}" if digits else None


def web_link(handle: str, body: str) -> str | None:
    digits = number(handle)
    return f"https://wa.me/{digits}?text={quote(body, safe='')}" if digits else None


def check_via(kind: str, handle: str, via: str) -> str:
    if via not in VIA:
        raise UserError(f"Send via must be one of: {', '.join(VIA)}")
    if via == "whatsapp":
        if kind == "group":
            raise UserError("Group chats can't use WhatsApp one-tap send: WhatsApp has no link for groups")
        if number(handle) is None:
            raise UserError("WhatsApp needs a phone number as the main handle (not an email)")
    return via


# ---------- who mostly talks to you on WhatsApp ----------

SUGGEST_MIN = 5   # WhatsApp messages this year before it's worth asking

_SUGGEST_SQL = """
SELECT c.id, c.name, c.handle,
       COALESCE((SELECT SUM(sent + received) FROM whatsapp_activity w
                 WHERE w.contact_id = c.id AND w.month >= :since), 0) AS whatsapp,
       COALESCE((SELECT SUM(sent + received) FROM contact_activity a
                 WHERE a.contact_id = c.id AND a.month >= :since), 0) AS messages
FROM contacts c
WHERE c.kind = 'person' AND c.send_via = 'messages' AND c.archived_at IS NULL
  AND c.is_me IS NOT 1 AND c.whatsapp_kept_at IS NULL
"""


def suggestions(conn, today: date) -> list[dict]:
    """People most of whose messages with you in the last 12 months were on WhatsApp (at
    least SUGGEST_MIN there, more than in Messages), still sent through Messages: offer
    to switch them to one-tap WhatsApp sends. Not people you chose to keep on Messages, or
    whose main handle is an email. Most WhatsApp first. Counts only."""
    month = today.month - 11
    since = f"{today.year + (month - 1) // 12:04d}-{(month - 1) % 12 + 1:02d}"
    rows = conn.execute(_SUGGEST_SQL, {"since": since}).fetchall()
    out = [{"id": r["id"], "name": r["name"], "whatsapp": r["whatsapp"], "messages": r["messages"]}
           for r in rows
           if r["whatsapp"] >= SUGGEST_MIN and r["whatsapp"] > r["messages"] and number(r["handle"])]
    return sorted(out, key=lambda r: (-r["whatsapp"], r["name"].lower()))


def switch(conn, ids, today: date) -> int:
    """Send on WhatsApp from now on, for these people (only those still suggested)."""
    wanted = set(ids)
    done = 0
    for r in suggestions(conn, today):
        if r["id"] in wanted:
            done += conn.execute("UPDATE contacts SET send_via = 'whatsapp' WHERE id = ?", (r["id"],)).rowcount
    conn.commit()
    return done


def keep_on_messages(conn, ids) -> int:
    """Don't suggest WhatsApp for these people again (setting them to WhatsApp yourself
    still works). Returns how many."""
    done = sum(conn.execute("""UPDATE contacts SET whatsapp_kept_at = datetime('now')
                               WHERE id = ? AND whatsapp_kept_at IS NULL""", (i,)).rowcount
               for i in set(ids))
    conn.commit()
    return done


_DUE_SQL = """SELECT x.id, x.body, x.send_on, x.nudged_at, c.id AS contact_id, c.name, c.handle, c.timezone,
                     COALESCE(o.label, x.label) AS label
              FROM outbox x JOIN contacts c ON c.id = x.contact_id
              LEFT JOIN occasions o ON o.id = x.occasion_id
              WHERE x.status = 'approved' AND c.send_via = 'whatsapp' AND x.send_on <= ?
              ORDER BY x.send_on, x.id"""


def arrived(send_on: str, timezone: str | None, today: date, nudged_at: str | None = None,
            now: datetime | None = None) -> bool:
    """Its day has come: here, or where they are (midnight in Lagos is still the evening
    before in Chicago), or Carmen has already nudged you about it."""
    if send_on <= today.isoformat() or nudged_at:
        return True
    from .service import _zone
    tz = _zone(timezone)
    if tz is None:
        return False
    return (now or datetime.now().astimezone()).astimezone(tz).date().isoformat() >= send_on


def due(conn, today: date, now: datetime | None = None) -> list[dict]:
    """Approved messages to WhatsApp contacts whose day has come (theirs counts: arrived):
    what to tap and send."""
    rows = conn.execute(_DUE_SQL, ((today + timedelta(days=1)).isoformat(),))
    return [{**dict(r), "late_days": max(0, (today - date.fromisoformat(r["send_on"])).days),
             "app_link": app_link(r["handle"], r["body"]), "web_link": web_link(r["handle"], r["body"])}
            for r in rows if arrived(r["send_on"], r["timezone"], today, r["nudged_at"], now)]


def count_due(conn, today: date) -> int:
    return len(due(conn, today))


def _row(conn, outbox_id: int):
    row = conn.execute("""SELECT x.id, x.status, x.sent_via, x.send_on, x.nudged_at, c.send_via AS contact_via,
                                 c.name, c.timezone
                          FROM outbox x JOIN contacts c ON c.id = x.contact_id WHERE x.id = ?""",
                       (outbox_id,)).fetchone()
    if row is None:
        raise UserError(f"No message #{outbox_id}")
    return row


def mark_sent(conn, outbox_id: int, today: date, now: datetime | None = None) -> None:
    """You sent it on WhatsApp. now: the moment (default: now), for its day where they are."""
    row = _row(conn, outbox_id)
    if row["contact_via"] != "whatsapp":
        raise UserError(f"#{outbox_id} goes through Messages, not WhatsApp")
    if row["status"] != "approved":
        raise UserError(f"#{outbox_id} is {row['status']}: approve it first")
    if not arrived(row["send_on"], row["timezone"], today, row["nudged_at"], now):
        raise UserError(f"#{outbox_id} is for {row['send_on']}: send it then")
    conn.execute("""UPDATE outbox SET status = 'sent', sent_via = 'whatsapp', error = NULL,
                      sent_at = datetime('now'), updated_at = datetime('now')
                    WHERE id = ? AND status = 'approved'""", (outbox_id,))
    conn.commit()


def undo(conn, outbox_id: int) -> None:
    """Not sent after all (the link was tapped but you didn't press send): back to approved."""
    row = _row(conn, outbox_id)
    if row["status"] != "sent" or row["sent_via"] != "whatsapp":
        raise UserError(f"#{outbox_id} wasn't marked sent on WhatsApp")
    conn.execute("""UPDATE outbox SET status = 'approved', sent_via = NULL, sent_at = NULL,
                      updated_at = datetime('now') WHERE id = ?""", (outbox_id,))
    conn.commit()


def digest(conn, today: date, *, reply: bool = False) -> str:
    """For the daily digest: each message to send on WhatsApp, with its link."""
    rows = due(conn, today)
    if not rows:
        return ""
    lines = ["To send on WhatsApp (tap the link, then send):"]
    for r in rows:
        late = f", {r['late_days']} day(s) late" if r["late_days"] else ""
        lines.append(f"#{r['id']} {r['name']} ({r['label'] or 'message'}{late}): {r['web_link']}")
    lines.append("Then reply sent and the numbers (sent 4 5)." if reply
                 else "Then mark them sent: crm whatsapp sent <id>")
    return "\n".join(lines)
