"""The calendar: what's on each day between two dates.

- birthday / anniversary / occasion: someone's dates, every year they fall in the range
  (with the age or the number of years when the year is known, and the day their draft
  is made)
- holiday: each holiday's date, with how many people get it
- message: a message going out (or that went out) that day, with its status. Skipped
  ones are left out.
- reminder: a follow-up reminder due that day (open or done)
- event: an event you were at or are going to, with how many people
- reach_out: who's due a message: today for anyone due now, otherwise the day they will
  be (or the day their snooze ends). Only from today on: past days have no guesses.

Read-only: nothing here changes anything.
"""

from __future__ import annotations

from datetime import date, timedelta

from . import events as events_mod
from . import family, gifts, manage, occasions, reminders
from .errors import UserError

MAX_DAYS = 100   # a month view shows 6 weeks; this leaves room
KINDS = ("birthday", "anniversary", "occasion", "holiday", "event", "message", "reminder", "reach_out")
_ORDER = {k: i for i, k in enumerate(KINDS)}


def _years(n: int) -> str:
    return "1 year" if n == 1 else f"{n} years"


def _occasion_events(conn, start: date, end: date) -> list[dict]:
    out = []
    rows = conn.execute(
        """SELECT o.id, o.contact_id, o.kind, o.label, o.month, o.day, o.year, o.lead_days,
                  c.name, COALESCE(c.is_me, 0) AS me FROM occasions o JOIN contacts c ON c.id = o.contact_id
           WHERE o.holiday_id IS NULL AND c.archived_at IS NULL""").fetchall()
    for r in rows:
        for year in range(start.year, end.year + 1):
            when = occasions.safe_date(year, r["month"], r["day"])
            if not start <= when <= end or (r["year"] and year < r["year"]):
                continue
            kind = r["kind"] if r["kind"] in ("birthday", "anniversary") else "occasion"
            detail = None
            if r["year"] and year > r["year"]:
                n = year - r["year"]
                detail = f"turns {n}" if kind == "birthday" else _years(n)
            out.append({"day": when.isoformat(), "kind": kind, "title": r["label"],
                        "contact_id": r["contact_id"], "name": "You" if r["me"] else r["name"],
                        "detail": detail, "occasion_id": r["id"],
                        "draft_on": (when - timedelta(days=r["lead_days"])).isoformat(),
                        **({"me": True} if r["me"] else {})})
    return out


def _relative_events(conn, start: date, end: date) -> list[dict]:
    """Birthdays of relatives who aren't contacts, under the contact they're linked to."""
    return [{"day": e["day"].isoformat(), "kind": "birthday", "title": "Birthday",
             "contact_id": e["contact_id"], "name": f"{e['contact_name']}’s {e['word']} {e['name']}",
             "detail": f"turns {e['turns']}" if e["turns"] else None, "relation_id": e["relation_id"]}
            for e in family.birthdays_between(conn, start, end)]


def _holiday_events(conn, start: date, end: date) -> list[dict]:
    out = []
    for h, count in manage.list_holidays(conn):
        for year in range(start.year, end.year + 1):
            when = h.on(year)
            if when and start <= when <= end:
                out.append({"day": when.isoformat(), "kind": "holiday", "title": h.name,
                            "holiday_id": h.id, "people": count,
                            "draft_on": (when - timedelta(days=h.lead_days)).isoformat()})
    return out


def _message_events(conn, start: date, end: date) -> list[dict]:
    rows = conn.execute(
        """SELECT x.id, x.send_on, x.status, x.contact_id, c.name,
                  COALESCE(o.label, x.label, 'Message') AS label
           FROM outbox x JOIN contacts c ON c.id = x.contact_id
           LEFT JOIN occasions o ON o.id = x.occasion_id
           WHERE x.send_on BETWEEN ? AND ? AND x.status != 'skipped' AND c.archived_at IS NULL""",
        (start.isoformat(), end.isoformat())).fetchall()
    return [{"day": r["send_on"], "kind": "message", "title": r["label"], "outbox_id": r["id"],
             "contact_id": r["contact_id"], "name": r["name"], "status": r["status"]}
            for r in rows]


def _reminder_events(conn, start: date, end: date, today: date) -> list[dict]:
    rows = conn.execute(
        """SELECT r.id, r.contact_id, r.body, r.due_on, r.done_at, c.name
           FROM reminders r JOIN contacts c ON c.id = r.contact_id
           WHERE r.due_on BETWEEN ? AND ? AND c.archived_at IS NULL""",
        (start.isoformat(), end.isoformat())).fetchall()
    return [{"day": r["due_on"], "kind": "reminder", "title": r["body"], "reminder_id": r["id"],
             "contact_id": r["contact_id"], "name": r["name"], "done": r["done_at"] is not None,
             "overdue": r["done_at"] is None and r["due_on"] < today.isoformat()}
            for r in rows]


def _event_events(conn, start: date, end: date) -> list[dict]:
    return [{"day": e["day"], "kind": "event", "title": e["name"], "event_id": e["id"],
             "people": e["people"], "detail": e["place"], "time": e["starts_at"], "ends": e["ends_at"],
             "labels": e["labels"]}
            for e in events_mod.between(conn, start, end)]


def _reach_out_events(conn, start: date, end: date, today: date) -> list[dict]:
    out = []
    for r in reminders.due(conn, today, everyone=True):
        if r["due"]:
            when, detail = today, reminders.describe_due(r)
        elif r["due_in"] is not None:
            when, detail = today + timedelta(days=r["due_in"]), "due " + reminders.when_text(r["due_in"])
        elif r["snoozed_until"]:
            when, detail = date.fromisoformat(r["snoozed_until"]), "snooze ends"
        else:
            continue
        if start <= when <= end:
            out.append({"day": when.isoformat(), "kind": "reach_out", "title": r["name"],
                        "contact_id": r["id"], "name": r["name"], "detail": detail,
                        "due_now": r["due"]})
    return out


def events(conn, start: date, end: date, today: date) -> list[dict]:
    """Everything on the calendar from start to end (both included), by day."""
    if end < start:
        raise UserError("The end is before the start")
    if (end - start).days + 1 > MAX_DAYS:
        raise UserError(f"Ask for at most {MAX_DAYS} days at a time")
    found = (_occasion_events(conn, start, end) + _relative_events(conn, start, end)
             + _holiday_events(conn, start, end) + _event_events(conn, start, end)
             + _message_events(conn, start, end) + _reminder_events(conn, start, end, today))
    if end >= today:
        found += _reach_out_events(conn, max(start, today), end, today)
    ideas = gifts.open_counts(conn)
    for e in found:
        if e["kind"] == "birthday" and "occasion_id" in e and ideas.get(e["contact_id"]):
            e["gift_ideas"] = ideas[e["contact_id"]]
    found.sort(key=lambda e: (e["day"], _ORDER[e["kind"]], e.get("time") or "", (e.get("name") or e["title"]).lower()))
    return found


def combine_shared(conn, found: list[dict]) -> list[dict]:
    """A couple's shared anniversary is one date with a copy for each partner (so each
    gets a message): show it once, as theirs together. The kept event gets "with" (the
    other partner); you, if you're one of them, come first."""
    source_of = dict(conn.execute("SELECT id, shared_from FROM occasions WHERE shared_from IS NOT NULL"))
    by_occasion = {(e["day"], e["occasion_id"]): e for e in found
                   if e["kind"] == "anniversary" and "occasion_id" in e}
    merged: dict[int, dict] = {}       # id() of the source event -> the combined one
    drop = set()
    for e in found:
        source = by_occasion.get((e["day"], source_of.get(e.get("occasion_id"))))
        if e["kind"] != "anniversary" or source is None:
            continue
        first, second = (e, source) if e.get("me") else (source, e)
        merged[id(source)] = {**first, "with": {"contact_id": second["contact_id"], "name": second["name"]}}
        drop.add(id(e))
    return [merged.get(id(e), e) for e in found if id(e) not in drop]


def describe(e: dict) -> str:
    """One line for `crm calendar`."""
    who = f"{e['name']}: " if e.get("name") and e["kind"] != "reach_out" else ""
    if e.get("with"):
        who = f"{e['name']} & {e['with']['name']}: "
    if e["kind"] == "holiday":
        people = e["people"]
        return f"{e['title']} (holiday, {people} {'person' if people == 1 else 'people'})"
    if e["kind"] == "event":
        people = e["people"]
        where = f" at {e['detail']}" if e.get("detail") else ""
        if e.get("time"):
            where = f", {e['time']}" + (f"–{e['ends']}" if e.get("ends") else "") + where
        return f"{e['title']}{where} (event #{e['event_id']}, {people} {'person' if people == 1 else 'people'})"
    if e["kind"] == "message":
        return f"{who}{e['title']} message, {e['status']} (#{e['outbox_id']})"
    if e["kind"] == "reminder":
        state = "done, " if e["done"] else "overdue, " if e["overdue"] else ""
        return f"{who}{e['title']} ({state}reminder {e['reminder_id']})"
    if e["kind"] == "reach_out":
        return f"Reach out to {e['name']} (#{e['contact_id']}): {e['detail']}"
    extra = f", {e['detail']}" if e.get("detail") else ""
    if e.get("gift_ideas"):
        extra += f" ({e['gift_ideas']} gift idea{'s' if e['gift_ideas'] > 1 else ''})"
    return f"{who}{e['title']}{extra}"
