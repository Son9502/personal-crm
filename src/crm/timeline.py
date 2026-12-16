"""A contact's whole story in one dated list, newest first: messages Carmen sent (or
skipped), your notes, logged calls and catch-ups, calls from this Mac's call history,
how much you texted each month, events you were at together, gifts given, reminders done, dated milestones (a
birthday or anniversary with a year, and when you met) and when they were added or archived.

Read-only: it gathers what other tables already hold. Message text from Messages and
WhatsApp is never read; texting shows as monthly counts only.
"""

from __future__ import annotations

import calendar
from datetime import UTC, date, datetime

from . import events, manage, notes

TYPES = ("event", "message", "note", "touch", "call", "texts", "gift", "reminder", "milestone", "contact")
WORDS = {"event": "Events", "message": "Messages from Carmen", "note": "Notes", "touch": "Logged catch-ups",
         "call": "Calls", "texts": "Texting", "gift": "Gifts", "reminder": "Reminders done",
         "milestone": "Milestones", "contact": "Added & archived"}
_UNSENT = ("draft", "approved")


def local_day(stamp: str | None) -> str | None:
    """A UTC 'YYYY-MM-DD HH:MM:SS' as this Mac's local day; a bare day stays as it is."""
    if not stamp:
        return None
    if len(stamp) <= 10:
        return stamp
    try:
        moment = datetime.fromisoformat(stamp.replace(" ", "T"))
    except ValueError:
        return stamp[:10]
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone().date().isoformat()


def _month_end(month: str, today: date) -> str:
    """Where a month's texting sits: its last day, or today for this month."""
    y, m = int(month[:4]), int(month[5:7])
    end = date(y, m, calendar.monthrange(y, m)[1])
    return min(end, today).isoformat()


def _minutes(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} s" if seconds else ""
    return f"{round(seconds / 60)} min"


def _calls_title(out: int, inc: int, missed: int) -> str:
    parts = []
    if out:
        parts.append(f"you called{f' {out}×' if out > 1 else ''}")
    if inc:
        parts.append(f"they called{f' {inc}×' if inc > 1 else ''}")
    if missed:
        parts.append(f"{missed} missed")
    text = ", ".join(parts) or "a call"
    return text[0].upper() + text[1:]


def _messages(conn, cid: int) -> list[dict]:
    rows = conn.execute(
        f"""SELECT x.id, x.status, x.body, x.send_on, x.sent_at, x.attachment_kind, x.photo_id,
                   x.created_at, COALESCE(o.label, x.label, 'Message') AS label
            FROM outbox x LEFT JOIN occasions o ON o.id = x.occasion_id
            WHERE x.contact_id = ? AND x.status NOT IN ({",".join("?" * len(_UNSENT))})""",
        (cid, *_UNSENT))
    return [{"type": "message", "id": r["id"], "day": local_day(r["sent_at"]) or r["send_on"],
             "title": r["label"], "body": r["body"] or None, "status": r["status"],
             "attachment": (r["attachment_kind"] or "photo") if r["photo_id"] else None,
             "order": r["sent_at"] or r["created_at"]}
            for r in rows]


def _notes_and_touches(conn, cid: int) -> list[dict]:
    out = []
    for r in notes.timeline(conn, cid, limit=100_000):
        if r["type"] == "note":
            out.append({"type": "note", "id": r["id"], "day": r["day"], "title": "Note",
                        "body": r["body"], "order": r["created_at"]})
        else:
            out.append({"type": "touch", "id": r["id"], "day": r["day"],
                        "title": notes.TOUCH_WORDS.get(r["kind"], "In touch"), "body": r["body"],
                        "kind": r["kind"], "order": r["created_at"]})
    return out


def _event_title(r, today: date) -> str:
    if r["day"] > today.isoformat():
        return f"Going to {r['name']}" + (" (meeting them there)" if r["met"] else "")
    if r["met"] and r["name"].startswith("Met "):     # made from how you met: "Met Jo", not "Met at Met Jo"
        return r["name"]
    return f"{'Met at' if r['met'] else 'At'} {r['name']}"


def _events(conn, cid: int, today: date) -> list[dict]:
    return [{"type": "event", "id": r["id"], "day": r["day"], "title": _event_title(r, today),
             "body": r["note"] or r["place"], "met": bool(r["met"]),
             "upcoming": r["day"] > today.isoformat(), "time": r["starts_at"], "order": r["starts_at"] or ""}
            for r in events.for_contact(conn, cid)]


def _calls(conn, cid: int) -> list[dict]:
    out = []
    for r in conn.execute("""SELECT day, outgoing, incoming, missed, seconds FROM call_days
                             WHERE contact_id = ? AND (outgoing + incoming + missed) > 0""", (cid,)):
        out.append({"type": "call", "id": None, "day": r["day"],
                    "title": _calls_title(r["outgoing"], r["incoming"], r["missed"]),
                    "body": _minutes(r["seconds"]) or None, "order": r["day"]})
    return out


def _texts(conn, cid: int, today: date) -> list[dict]:
    out = []
    for r in conn.execute("""SELECT month, sent, received FROM all_activity
                             WHERE contact_id = ? AND (sent + received) > 0""", (cid,)):
        out.append({"type": "texts", "id": None, "day": _month_end(r["month"], today),
                    "month": r["month"], "title": "Texting",
                    "body": f"{r['sent']} sent, {r['received']} received",
                    "sent": r["sent"], "received": r["received"], "order": ""})
    return out


def _gifts(conn, cid: int) -> list[dict]:
    return [{"type": "gift", "id": r["id"], "day": r["given_on"], "title": "Gave a gift",
             "body": r["body"], "order": r["given_on"]}
            for r in conn.execute("""SELECT id, body, given_on FROM gift_ideas
                                     WHERE contact_id = ? AND given_on IS NOT NULL""", (cid,))]


def _reminders(conn, cid: int) -> list[dict]:
    return [{"type": "reminder", "id": r["id"], "day": local_day(r["done_at"]), "title": "Reminder done",
             "body": r["body"], "order": r["done_at"]}
            for r in conn.execute("""SELECT id, body, done_at FROM reminders
                                     WHERE contact_id = ? AND done_at IS NOT NULL""", (cid,))]


def _milestones(conn, cid: int, today: date) -> list[dict]:
    out = []
    for r in conn.execute("""SELECT id, kind, label, month, day, year FROM occasions
                             WHERE contact_id = ? AND year IS NOT NULL AND kind != 'holiday'
                               AND shared_from IS NULL""", (cid,)):
        try:
            on = date(r["year"], r["month"], r["day"])
        except ValueError:
            continue
        if on > today:
            continue
        title = "Born" if r["kind"] == "birthday" else r["label"]
        out.append({"type": "milestone", "id": r["id"], "day": on.isoformat(), "title": title,
                    "body": None, "kind": r["kind"], "order": ""})
    return out


def _met(conn, row) -> list[dict]:
    """When you met (a milestone), if you know when. Not when it's linked to an event: the
    event already says "Met at …". A year or a month alone sits on its first day, with
    precision saying how much is known."""
    on = row["met_on"]
    if not on or row["met_event_id"]:
        return []
    through = None
    if row["met_through"]:
        t = conn.execute("SELECT name, is_me FROM contacts WHERE id = ?", (row["met_through"],)).fetchone()
        through = ("you" if t["is_me"] else t["name"]) if t else None
    body = ", ".join(x for x in (row["met_place"], row["met_note"]) if x) or None
    return [{"type": "milestone", "id": None, "day": (on + "-01-01")[:10], "kind": "met",
             "precision": {4: "year", 7: "month"}.get(len(on), "day"),
             "title": "Met" + (f" through {through}" if through else ""), "body": body, "order": ""}]


def _contact(row) -> list[dict]:
    out = [{"type": "contact", "id": None, "day": local_day(row["created_at"]),
            "title": "Added to Carmen", "body": None, "order": row["created_at"]}]
    if row["archived_at"]:
        out.append({"type": "contact", "id": None, "day": local_day(row["archived_at"]),
                    "title": "Archived", "body": None, "order": row["archived_at"]})
    return out


def build(conn, contact_id: int, today: date, types: list[str] | None = None) -> dict:
    """{items: newest first, counts: {type: n} over every type, types: [what's asked]}.
    types: only these (None = all); unknown names are ignored."""
    row = manage.get_contact(conn, contact_id)
    found = (_events(conn, contact_id, today) + _messages(conn, contact_id) + _notes_and_touches(conn, contact_id)
             + _calls(conn, contact_id) + _texts(conn, contact_id, today)
             + _gifts(conn, contact_id) + _reminders(conn, contact_id)
             + _milestones(conn, contact_id, today) + _met(conn, row) + _contact(row))
    found = [x for x in found if x["day"]]
    counts = {t: 0 for t in TYPES}
    for x in found:
        counts[x["type"]] += 1
    wanted = [t for t in (types or TYPES) if t in TYPES]
    items = [x for x in found if x["type"] in wanted]
    items.sort(key=lambda x: (x["day"], x.get("order") or ""), reverse=True)
    for x in items:
        x.pop("order", None)
    return {"items": items, "counts": counts, "types": wanted}
