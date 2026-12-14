"""Import events from the Calendar app on this Mac: preview first, nothing added until you
pick, and never the same one twice.

Asks Calendar (over Apple events, so macOS asks you once to allow it) for the events that
start between two days, and only these fields: title, start, end, all day or not,
location, which calendar, its id, and the attendees' names and emails. Never the event's
notes or description, its alarms or anything else. Nothing is saved until you import.

Attendees are matched to your contacts by email (any of their emails), else by exactly
the same name when only one person has it. You aren't added. Recurring events come in as
their first time within the days asked (Calendar's own limit over Apple events).
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import date

from . import events, manage
from .chatdb import normalize_handle
from .errors import UserError

_run = subprocess.run   # tests replace this (and conftest.py blocks it for every test)
TIMEOUT = 300            # seconds; about 20 s to search every calendar, then ~0.2 s an event
MAX_DAYS = 366

# JavaScript for Automation. Calendar's date search ("whose") is the slow part and runs
# again for every field asked of its result, so it runs once per calendar, and each event
# it found is then asked for its fields directly (fast, by id).
_SCRIPT = r"""
function stamp(d, allDay) {
  if (!d) return null;
  const p = (n) => String(n).padStart(2, '0');
  const day = d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate());
  return allDay ? day : day + 'T' + p(d.getHours()) + ':' + p(d.getMinutes());
}
function run(argv) {
  const from = new Date(argv[0] + 'T00:00:00'), to = new Date(argv[1] + 'T23:59:59');
  const out = [];
  Application('Calendar').calendars().forEach((cal) => {
    const found = cal.events.whose({_and: [{startDate: {'>=': from}}, {startDate: {'<=': to}}]})();
    if (!found.length) return;
    const calName = cal.name();
    found.forEach((e) => {
      const allDay = !!e.alldayEvent();
      const emails = e.attendees.email(), names = e.attendees.displayName();
      out.push({
        uid: e.uid(), title: e.summary(), all_day: allDay,
        start: stamp(e.startDate(), allDay), end: stamp(e.endDate(), allDay),
        location: e.location() || null, calendar: calName,
        attendees: emails.map((m, j) => ({email: m || null, name: names[j] || null})),
      });
    });
  });
  return JSON.stringify(out);
}
"""


def _explain(stderr: str) -> str:
    if "-1743" in stderr or "Not authorized" in stderr:
        return ("macOS didn't allow reading Calendar. In System Settings → Privacy & Security → "
                "Automation, let the app running crm (Terminal, or Python for the web app) "
                "control Calendar, then try again")
    if "-600" in stderr or "isn't running" in stderr:
        return "Calendar didn't start; open the Calendar app once, then try again"
    return f"Calendar didn't answer: {stderr.strip() or 'no reason given'}"


def _check_range(start: date, end: date) -> None:
    if end < start:
        raise UserError("The end is before the start")
    if (end - start).days + 1 > MAX_DAYS:
        raise UserError(f"Ask for at most {MAX_DAYS} days at a time")


def read(start: date, end: date, runner=None) -> list[dict]:
    """Calendar events starting from start to end (both included), as the app gave them."""
    from .demo import refuse
    refuse("read the Calendar app")
    _check_range(start, end)
    if runner is None:
        if sys.platform != "darwin":
            raise UserError("Reading the Calendar app needs a Mac")
        runner = _run
    try:
        result = runner(["osascript", "-l", "JavaScript", "-e", _SCRIPT, start.isoformat(), end.isoformat()],
                        capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise UserError(f"Calendar took longer than {TIMEOUT // 60} minutes; try fewer days") from None
    except FileNotFoundError:
        raise UserError("osascript isn't available on this Mac") from None
    if result.returncode != 0:
        raise UserError(_explain(result.stderr or ""))
    try:
        found = json.loads(result.stdout or "[]")
    except json.JSONDecodeError:
        raise UserError("Calendar sent back something unexpected") from None
    if not isinstance(found, list):
        raise UserError("Calendar sent back something unexpected")
    return found


# ---------- matching and importing ----------

def _key(item: dict) -> str:
    """One id per event and day, so each time a repeating event comes in is its own."""
    return f"{item['uid']}@{item['start'][:10]}"


def _people_index(conn) -> tuple[dict[str, int], dict[str, list[int]], int | None]:
    """(email -> contact, lower-case name -> contacts, you): people only, not archived."""
    by_email: dict[str, int] = {}
    by_name: dict[str, list[int]] = {}
    rows = conn.execute("""SELECT id, name, handle FROM contacts
                           WHERE kind = 'person' AND archived_at IS NULL""").fetchall()
    ids = {r["id"] for r in rows}
    for r in rows:
        if "@" in r["handle"]:
            by_email.setdefault(normalize_handle(r["handle"]), r["id"])
        by_name.setdefault(" ".join(r["name"].lower().split()), []).append(r["id"])
    for cid, handle in conn.execute("SELECT contact_id, handle FROM contact_handles"):
        if cid in ids and "@" in handle:
            by_email.setdefault(normalize_handle(handle), cid)
    return by_email, by_name, manage.me_id(conn)


def _match(attendees, index) -> tuple[list[dict], list[str]]:
    """[{id, how}] for attendees that are your contacts (not you), and the names (or
    emails) of those who aren't."""
    by_email, by_name, me = index
    found: dict[int, str] = {}
    unknown: list[str] = []
    for a in attendees or []:
        email = (a.get("email") or "").strip()
        email = email[7:] if email.lower().startswith("mailto:") else email
        cid = by_email.get(normalize_handle(email)) if "@" in email else None
        how = "email"
        if cid is None:
            same = by_name.get(" ".join((a.get("name") or "").lower().split()), [])
            cid, how = (same[0], "name") if len(same) == 1 else (None, "")
        if cid is None:
            unknown.append(" ".join((a.get("name") or "").split()) or email or "someone")
        elif cid != me:
            found.setdefault(cid, how)
    return [{"id": cid, "how": how} for cid, how in found.items()], unknown


def _clean(item: dict) -> dict:
    """What we use of one Calendar event, checked."""
    try:
        start = str(item["start"])
        date.fromisoformat(start[:10])
        uid = str(item["uid"]).strip()
    except (KeyError, TypeError, ValueError):
        raise UserError("A Calendar event came back without its id or start") from None
    if not uid:
        raise UserError("A Calendar event came back without its id")
    end = str(item.get("end") or "") or None
    all_day = bool(item.get("all_day")) or len(start) == 10
    title = " ".join(str(item.get("title") or "").split())[:200] or "(no title)"
    return {"uid": uid, "title": title,
            "start": start, "end": end, "all_day": all_day,
            "location": " ".join(str(item.get("location") or "").split())[:200] or None,
            "calendar": item.get("calendar") or None,
            "attendees": [a for a in (item.get("attendees") or []) if isinstance(a, dict)]}


def preview(conn, found: list[dict]) -> list[dict]:
    """Each Calendar event as it would come in, soonest first: day, times, place, calendar,
    the contacts among its attendees (people: [{id, name, how}]), how many attendees
    aren't contacts (others, other_names), and event_id when it's already imported."""
    index = _people_index(conn)
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM contacts")}
    have = {r[0]: r[1] for r in conn.execute("SELECT calendar_uid, id FROM events WHERE calendar_uid IS NOT NULL")}
    out = []
    for raw in found:
        item = _clean(raw)
        people, unknown = _match(item["attendees"], index)
        key = _key(item)
        starts = None if item["all_day"] else item["start"][11:16] or None
        ends = None
        if starts and item["end"] and len(item["end"]) > 10 and item["end"][:10] == item["start"][:10]:
            ends = item["end"][11:16]
        out.append({"key": key, "title": item["title"], "day": item["start"][:10],
                    "starts_at": starts, "ends_at": ends, "all_day": item["all_day"],
                    "place": item["location"], "calendar": item["calendar"],
                    "people": [{**p, "name": names[p["id"]]} for p in people],
                    "others": len(unknown), "other_names": unknown[:20], "event_id": have.get(key)})
    out.sort(key=lambda x: (x["day"], x["starts_at"] or "", x["title"].lower()))
    return out


def import_items(conn, items: list[dict], today: date) -> dict:
    """Add the previewed items (from preview) that aren't in yet, each with the contacts
    found among its attendees. Returns {added: [event ids], skipped: how many were in,
    by_key: {key: event id} for each one added}."""
    added, skipped, by_key = [], 0, {}
    for x in items:
        key = str(x.get("key") or "")
        if "@" not in key:
            raise UserError("Pick events from the Calendar preview")
        if conn.execute("SELECT 1 FROM events WHERE calendar_uid = ?", (key,)).fetchone():
            skipped += 1
            continue
        people = []
        for p in x.get("people") or []:
            pid = int(p["id"] if isinstance(p, dict) else p)
            row = conn.execute("SELECT kind, is_me FROM contacts WHERE id = ?", (pid,)).fetchone()
            if row and row["kind"] == "person" and not row["is_me"]:
                people.append(pid)
        added.append(events.add(conn, x.get("title") or "(no title)", x.get("day"), today,
                                place=x.get("place"), starts_at=x.get("starts_at"),
                                ends_at=x.get("ends_at") if x.get("starts_at") else None,
                                people=people, calendar_uid=key))
        by_key[key] = added[-1]
    return {"added": added, "skipped": skipped, "by_key": by_key}
