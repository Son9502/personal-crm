"""What's on today: birthdays, anniversaries, other occasions and holidays, each with
what's happening about it (the text went out, sends later, is waiting for you, was
skipped, or nothing's planned), so a day you'd rather call doesn't slip by.

Used by the texted digest's "🎂 Today" section and the web app's Today page.
Read-only: nothing here changes anything.
"""

from __future__ import annotations

from datetime import date, timedelta

from . import agenda, onetap, prefs, reminders

# What the text for an occasion is doing, from its outbox status. "act" marks the ones
# that may need you: nothing will go out unless you do something.
_PLAN = {
    "sent": ("sent", "texted ✓", False),
    "approved": ("sending", "text sends today", False),
    "sending": ("sending", "text sending now", False),
    "draft": ("waiting", "draft waiting for you", True),
    "failed": ("failed", "text didn't go through", True),
    "unknown": ("unknown", "text may not have sent: check Messages", True),
    "skipped": ("skipped", "you skipped the text", True),
}
_NONE = ("none", "nothing planned", True)
_YOURS = ("you", "your day: nothing to send", False)


def _message_for(conn, occasion_id: int, day: date):
    """The occasion's message for that day, if one was made (there's at most one)."""
    return conn.execute(
        """SELECT x.id, x.status, CASE WHEN c.send_via = 'whatsapp' THEN NULL
                                       ELSE COALESCE(x.send_at, h.send_at) END AS timed_at
           FROM outbox x JOIN contacts c ON c.id = x.contact_id
           JOIN occasions o ON o.id = x.occasion_id LEFT JOIN holidays h ON h.id = o.holiday_id
           WHERE x.occasion_id = ? AND x.send_on = ?""",
        (occasion_id, day.isoformat())).fetchone()


def _holiday_counts(conn, holiday_id: int, day: date) -> dict[str, int]:
    counts: dict[str, int] = {}
    for status, n in conn.execute(
            """SELECT x.status, COUNT(*) FROM outbox x JOIN occasions o ON o.id = x.occasion_id
               WHERE o.holiday_id = ? AND x.send_on = ? GROUP BY x.status""",
            (holiday_id, day.isoformat())):
        key = _PLAN.get(status, _NONE)[0]
        counts[key] = counts.get(key, 0) + n
    return counts


def _holiday_plan(counts: dict[str, int]) -> str:
    words = [("sent", "sent"), ("sending", "sending today"), ("waiting", "waiting for you"),
             ("failed", "didn't go through"), ("unknown", "may not have sent"), ("skipped", "skipped")]
    parts = [f"{counts[k]} {w}" for k, w in words if counts.get(k)]
    return ", ".join(parts) if parts else "no texts planned"


def occasions(conn, day: date) -> list[dict]:
    """Everything to mark on `day`: [{kind, title, name, contact_id, detail, plan, plan_text,
    act, outbox_id}] for people's dates (relatives' birthdays have no text: plan "none"),
    and [{kind: holiday, title, holiday_id, people, counts, plan_text, act}] for holidays.
    People first, then holidays."""
    people, hols = [], []
    for e in agenda.events(conn, day, day, day):
        if e["kind"] in ("birthday", "anniversary", "occasion"):
            msg = _message_for(conn, e["occasion_id"], day) if "occasion_id" in e else None
            plan, text, act = _PLAN.get(msg["status"], _NONE) if msg else (_YOURS if e.get("me") else _NONE)
            if plan == "sending" and msg["timed_at"] and msg["status"] == "approved":
                text = f"text sends at {prefs.clock(conn, msg['timed_at'])}"
            if plan == "waiting":
                text += f": y {msg['id']}"
            people.append({"kind": e["kind"], "title": e["title"], "name": e["name"],
                           "contact_id": e["contact_id"], "detail": e.get("detail"),
                           "relative": "relation_id" in e, "plan": plan, "plan_text": text,
                           "act": act, "outbox_id": msg["id"] if msg else None,
                           **({"me": True} if e.get("me") else {})})
        elif e["kind"] == "holiday":
            counts = _holiday_counts(conn, e["holiday_id"], day)
            if not e["people"] and not counts:      # nobody gets it: not worth a line
                continue
            hols.append({"kind": "holiday", "title": e["title"], "holiday_id": e["holiday_id"],
                         "people": e["people"], "counts": counts, "plan_text": _holiday_plan(counts),
                         "act": bool(counts.get("waiting") or counts.get("failed") or counts.get("unknown"))})
    return people + hols


COMING_UP_DAYS = 7
REACH_OUT_TOP = 5


def _drafts_waiting(conn) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM outbox x JOIN contacts c ON c.id = x.contact_id "
        "WHERE x.status = 'draft' AND c.archived_at IS NULL").fetchone()[0]


def counts(conn, day: date) -> dict:
    """The numbers beside Drafts and Reach out in the web app's menu: drafts to review
    plus WhatsApp messages to send by hand, and people due a message plus reminders due."""
    return {"drafts": _drafts_waiting(conn) + onetap.count_due(conn, day),
            "reach_out": len(reminders.due(conn, day))
            + len(reminders.list_reminders(conn, day, due_only=True))}


def overview(conn, day: date) -> dict:
    """Everything for the web app's Today page: today's occasions, how many drafts wait,
    WhatsApp messages to send, reminders due, the most overdue people to reach out to, and
    the dates of the coming week."""
    due = reminders.due(conn, day)
    upcoming = agenda.events(conn, day + timedelta(days=1), day + timedelta(days=COMING_UP_DAYS), day)
    coming = [e for e in agenda.combine_shared(conn, upcoming)
              if e["kind"] in ("birthday", "anniversary", "occasion")
              or (e["kind"] == "holiday" and e["people"])]
    return {
        "day": day.isoformat(),
        "occasions": occasions(conn, day),
        "drafts_waiting": _drafts_waiting(conn),
        "whatsapp_due": onetap.count_due(conn, day),
        "reminders": reminders.list_reminders(conn, day, due_only=True),
        "reach_out": [{"id": r["id"], "name": r["name"], "summary": reminders.describe_due(r)}
                      for r in due[:REACH_OUT_TOP]],
        "reach_out_total": len(due),
        "coming_up": coming,
    }


def line(o: dict) -> str:
    """One line of the texted Today section."""
    if o["kind"] == "holiday":
        return f"• {o['title']} · {o['plan_text']}"
    what = o["title"] + (f" ({o['detail']})" if o.get("detail") else "")
    hint = ""
    if o["act"] and o["plan"] in ("none", "skipped", "failed") and not o["relative"]:
        hint = f" · call or text? called {o['contact_id']}"
    elif o["act"] and o["plan"] == "none":
        hint = " · call or text?"
    return f"• {o['name']} · {what} · {o['plan_text']}{hint}"
