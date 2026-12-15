"""Follow-up reminders ("ask how the interview went" in 14 days) and reach-out reminders:
who's due a message, either because it's been longer than you want between catch-ups
(every N days, set per tag or per person) or because it's well past your usual rhythm
with them (activity.rhythms). Snoozing pushes someone back; a call or catch-up in person
(notes.add_touch) counts as being in touch. No scores or streaks: just who and why.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

from . import activity, manage, notes, tags
from .errors import UserError

DIGEST_REACH_OUT = 5     # people listed in the daily digest; the rest are in `crm due`
_SPAN = re.compile(r"^\s*(\d+)\s*([dwmy]?)\s*$", re.IGNORECASE)
_UNIT_DAYS = {"d": 1, "w": 7, "m": 30, "y": 365}


# ---------- intervals ----------

def parse_every(text: str | int | None) -> int | None:
    """"30d", "3w", "2m" (60 days), "1y" or a plain number of days -> days. None, "",
    "off" -> None."""
    if text is None or (isinstance(text, str) and text.strip().lower() in ("", "off", "none")):
        return None
    if isinstance(text, int):
        days = text
    else:
        m = _SPAN.match(text)
        if not m:
            raise UserError(f"Not an interval: {text!r} (e.g. 30d, 3w, 2m)")
        days = int(m.group(1)) * _UNIT_DAYS[(m.group(2) or "d").lower()]
    if not 1 <= days <= 3650:
        raise UserError("The interval must be between 1 day and 10 years")
    return days


def date_in(today: date, text: str) -> date:
    """"14d", "2w", "1m" (calendar months), "1y" from today."""
    m = _SPAN.match(text or "")
    if not m or int(m.group(1)) < 0:
        raise UserError(f"Not a time from now: {text!r} (e.g. 3d, 2w, 1m)")
    n, unit = int(m.group(1)), (m.group(2) or "d").lower()
    if unit in "dw":
        return today + timedelta(days=n * _UNIT_DAYS[unit])
    months = n * (12 if unit == "y" else 1)
    index = today.year * 12 + today.month - 1 + months
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(today.day, calendar.monthrange(year, month)[1]))


def describe_every(days: int | None) -> str:
    if days is None:
        return "not set"
    if days == 0:
        return "never"
    for size, word in ((365, "year"), (30, "month"), (7, "week")):
        if days % size == 0:
            n = days // size
            return f"every {word}" if n == 1 else f"every {n} {word}s"
    return "every day" if days == 1 else f"every {days} days"


def set_tag_every(conn, tag: str, days: int | None) -> None:
    row = tags.get(conn, tag)
    conn.execute("UPDATE tags SET every_days = ? WHERE id = ?", (days, row["id"]))
    conn.commit()


def set_contact_every(conn, contact_id: int, days: int | None) -> None:
    """days: their own interval; 0 = never remind me; None = go by their tags."""
    manage.get_contact(conn, contact_id)
    if days is not None and not 0 <= days <= 3650:
        raise UserError("The interval must be between 1 day and 10 years (or never)")
    conn.execute("UPDATE contacts SET every_days = ? WHERE id = ?", (days, contact_id))
    conn.commit()


def snooze(conn, contact_id: int, until: date | None) -> None:
    """No reach-out reminder for them before `until` (None: snooze off)."""
    manage.get_contact(conn, contact_id)
    conn.execute("UPDATE contacts SET snoozed_until = ? WHERE id = ?",
                 (until.isoformat() if until else None, contact_id))
    conn.commit()


def intervals(conn) -> dict[int, tuple[int, str]]:
    """{contact_id: (days, where it comes from)}: their own setting ("their own", 0 for
    never), else the most frequent of their tags' (the tag's name)."""
    out: dict[int, tuple[int, str]] = {}
    for r in conn.execute(
        """SELECT ct.contact_id, t.every_days, t.name FROM contact_tags ct
           JOIN tags t ON t.id = ct.tag_id WHERE t.every_days IS NOT NULL
           ORDER BY t.every_days, t.name"""
    ):
        out.setdefault(r["contact_id"], (r["every_days"], r["name"]))
    for r in conn.execute("SELECT id, every_days FROM contacts WHERE every_days IS NOT NULL"):
        out[r["id"]] = (r["every_days"], "their own")
    return out


# ---------- only around holidays ----------

HOLIDAY_WINDOW = 2     # days either side of a holiday, birthday or anniversary that count as "around" it
HOLIDAY_SHARE = 0.8    # at least this share of their days in touch were around one
HOLIDAY_NUDGE = 90     # then nudge once it's been this long since you were last in touch...
HOLIDAY_QUIET = 14     # ...unless one of their occasions is this close (you'll be in touch then anyway)


def _their_occasions(conn) -> dict[int, list[tuple[int, int, str]]]:
    """{contact_id: [(month, day, "their birthday"), ...]}: birthdays and anniversaries."""
    out: dict[int, list[tuple[int, int, str]]] = {}
    for r in conn.execute("SELECT contact_id, kind, month, day FROM occasions "
                          "WHERE kind IN ('birthday', 'anniversary')"):
        out.setdefault(r["contact_id"], []).append((r["month"], r["day"], f"their {r['kind']}"))
    return out


def holiday_only(conn, today: date) -> dict[int, dict]:
    """People you're in touch with only around holidays (any in Holidays) and their own
    birthday or anniversary. Over the last year: at least 2 days in touch, around at least 2
    different occasions, and at least 80% of those days within 2 days of one.
    {contact_id: {"days", "around", "labels" (in date order), "next_in" (days to their
    next occasion, or None)}}. People only; counts and dates only."""
    from . import holidays as holidays_mod
    from . import occasions
    years = (today.year - 1, today.year, today.year + 1)
    shared = [(d, h.name) for h in holidays_mod.load(conn) for y in years if (d := h.on(y))]
    own = _their_occasions(conn)
    start = (today - timedelta(days=activity.RHYTHM_DAYS - 1)).isoformat()
    days: dict[int, list[date]] = {}
    for r in conn.execute(
        """SELECT d.contact_id, d.day FROM in_touch_days d JOIN contacts c ON c.id = d.contact_id
           WHERE c.kind = 'person' AND d.day BETWEEN ? AND ? ORDER BY d.contact_id, d.day""",
        (start, today.isoformat()),
    ):
        days.setdefault(r["contact_id"], []).append(date.fromisoformat(r["day"]))
    out = {}
    for cid, active in days.items():
        if len(active) < 2:
            continue
        dated = shared + [(occasions.safe_date(y, m, d), label)
                          for m, d, label in own.get(cid, []) for y in years]
        hits: dict[tuple[date, str], None] = {}
        around = 0
        for day in active:
            near = min(((abs((when - day).days), when, label) for when, label in dated
                        if abs((when - day).days) <= HOLIDAY_WINDOW), default=None)
            if near:
                around += 1
                hits[(near[1], near[2])] = None
        if len(hits) < 2 or around < HOLIDAY_SHARE * len(active):
            continue
        labels = list(dict.fromkeys(label for _, label in sorted(hits)))
        upcoming = [(when - today).days for when, _ in dated if when >= today]
        out[cid] = {"days": len(active), "around": around, "labels": labels,
                    "next_in": min(upcoming) if upcoming else None}
    return out


def describe_holiday_only(h: dict) -> str:
    """"only in touch around Christmas, New Year and their birthday: 5 of 5 days this year"."""
    names = h["labels"][:3] + ([f"{len(h['labels']) - 3} more"] if len(h["labels"]) > 3 else [])
    listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return f"only in touch around {listed}: {h['around']} of {h['days']} days this year"


# ---------- who's due ----------

def _since(day: str | None, today: date) -> int | None:
    return (today - date.fromisoformat(day[:10])).days if day else None


def due(conn, today: date, *, everyone: bool = False, tag: str | None = None) -> list[dict]:
    """People due a message, most overdue first (never in touch at the top):
    - every: it's been at least their interval (their own, or their tags')
    - rhythm: it's been at least twice their usual gap, and at least a week
    - holidays: you're only in touch around holidays and their birthday or anniversary
      (holiday_only), it's been 90 days, and none of those is in the next 2 weeks; this
      replaces their rhythm
    Being in touch is the latest of a message either way (crm sync-stats) and a logged
    call or catch-up. Snoozed people and anyone set to never are left out.
    everyone=True: everyone with an interval or a rhythm, due or not (with due_in and
    snoozed_until), soonest first.

    Who's left out: everyone, if reach-out reminders are off (Settings); people with a tag
    whose reach-out reminders are off, unless they have their own interval."""
    from . import patterns, prefs
    if prefs.load(conn)["reach_out"] == "off":
        return []
    quiet_tags = {r[0] for r in conn.execute(
        "SELECT ct.contact_id FROM contact_tags ct JOIN tags t ON t.id = ct.tag_id WHERE t.reach_out = 0")}
    every = intervals(conn)
    rhythm = activity.rhythms(conn, today)
    seasonal = holiday_only(conn, today)
    touched = notes.last_touches(conn, today)
    latest = notes.latest_notes(conn)
    convo = patterns.load_all(conn)
    by_contact = tags.tags_by_contact(conn)
    only = {r["id"] for r in tags.members(conn, tag)} if tag else None
    extra = {r["id"]: r for r in conn.execute("SELECT id, every_days, snoozed_until FROM contacts")}
    open_reminders = {r[0]: r[1] for r in conn.execute(
        "SELECT contact_id, COUNT(*) FROM reminders WHERE done_at IS NULL GROUP BY contact_id")}

    rows = []
    for c in manage.list_contacts(conn):
        cid = c["id"]
        if (only is not None and cid not in only) or c["is_me"]:   # never "reach out" to yourself
            continue
        days, source = every.get(cid, (None, None))
        if days == 0:                                    # never remind me about them
            continue
        if cid in quiet_tags and source != "their own":  # a tag says no; their own interval says yes
            continue
        hol = seasonal.get(cid)
        # Holiday-only days make a misleading rhythm (Christmas, the day after and New Year:
        # "usually every 3 days"), so for them the holiday rule replaces it.
        gap = None if hol else (rhythm.get(cid) or {}).get("usual_gap")
        if days is None and gap is None and hol is None:
            continue
        last_message = c["last_contact"] or None
        last_touch = touched.get(cid)
        last = max(filter(None, ((last_message or "")[:10], last_touch)), default=None) or None
        since = _since(last, today)
        reasons, overdue, due_in = [], [], []
        if days is not None:
            if since is None or since >= days:
                reasons.append(describe_every(days) + ("" if source == "their own" else f", from {source}"))
                overdue.append(None if since is None else since - days)
            else:
                due_in.append(days - since)
        if gap is not None and since is not None:
            threshold = max(2 * gap, activity.SLIPPING_FLOOR)
            if since >= threshold:
                reasons.append("usually every day" if gap == 1 else f"usually every {gap} days")
                overdue.append(since - gap)
            else:
                due_in.append(threshold - since)
        if hol is not None and since is not None:
            soon = hol["next_in"] is not None and hol["next_in"] <= HOLIDAY_QUIET
            if since >= HOLIDAY_NUDGE and not soon:
                reasons.append(describe_holiday_only(hol))
                overdue.append(since - HOLIDAY_NUDGE)
            else:   # not yet, or an occasion is close: due after it if you're not in touch then
                due_in.append(HOLIDAY_NUDGE - since if since < HOLIDAY_NUDGE else hol["next_in"] + 1)
        snoozed = extra[cid]["snoozed_until"]
        is_snoozed = bool(snoozed and snoozed > today.isoformat())
        is_due = bool(reasons) and not is_snoozed
        if not is_due and not everyone:
            continue
        known = [o for o in overdue if o is not None]
        rows.append({
            "id": cid, "name": c["name"], "kind": c["kind"], "tags": by_contact.get(cid, []),
            "photo_id": c["photo_id"], "due": is_due, "reasons": reasons,
            "never_in_touch": since is None,
            "days_since": since, "last_in_touch": last,
            "last_message": last_message[:10] if last_message else None, "last_touch": last_touch,
            "overdue_by": max(known) if known else None,
            "due_in": None if reasons else (min(due_in) if due_in else None),
            "every_days": days, "every_from": source, "usual_gap": gap,
            "holiday_only": describe_holiday_only(hol) if hol else None,
            "snoozed_until": snoozed if is_snoozed else None,
            "latest_note": latest.get(cid),
            "you_start": patterns.start_share(convo.get(cid)),
            "open_reminders": open_reminders.get(cid, 0),
        })
    if everyone:
        rows.sort(key=lambda r: (not r["due"], r["snoozed_until"] is not None,
                                 -(r["overdue_by"] if r["overdue_by"] is not None else 10**9) if r["due"]
                                 else (r["due_in"] if r["due_in"] is not None else 10**9),
                                 r["name"].lower()))
    else:
        rows.sort(key=lambda r: (-(r["overdue_by"] if r["overdue_by"] is not None else 10**9),
                                 r["name"].lower()))
    return rows


def who_starts(share: int | None) -> str | None:
    if share is None:
        return None
    if share >= 65:
        return "you usually start"
    if share <= 35:
        return "they usually start"
    return None


def describe_due(r: dict) -> str:
    """"34 days since you were in touch (every month, close friends)" and so on."""
    if r["never_in_touch"]:
        when = "never in touch"
    else:
        when = {0: "in touch today", 1: "1 day since you were in touch"}.get(
            r["days_since"], f"{r['days_since']} days since you were in touch")
    why = "; ".join(r["reasons"])
    return f"{when} ({why})" if why else when


# ---------- follow-ups ----------

def add(conn, contact_id: int, body: str, due_on: date, today: date) -> int:
    manage.get_contact(conn, contact_id)
    if due_on < today:
        raise UserError("That day has passed: pick today or later")
    new_id = conn.execute("INSERT INTO reminders (contact_id, body, due_on) VALUES (?, ?, ?)",
                          (contact_id, notes._body(body, "Reminder"), due_on.isoformat())).lastrowid
    conn.commit()
    return new_id


def get(conn, reminder_id: int):
    row = conn.execute(
        """SELECT r.*, c.name FROM reminders r JOIN contacts c ON c.id = r.contact_id
           WHERE r.id = ?""", (reminder_id,)).fetchone()
    if row is None:
        raise UserError(f"No reminder #{reminder_id}")
    return row


def edit(conn, reminder_id: int, *, body: str | None = None, due_on: date | None = None) -> None:
    get(conn, reminder_id)
    updates = {}
    if body is not None:
        updates["body"] = notes._body(body, "Reminder")
    if due_on is not None:
        updates["due_on"] = due_on.isoformat()
    if not updates:
        raise UserError("Nothing to change")
    sets = ", ".join(f"{k} = ?" for k in updates)
    conn.execute(f"UPDATE reminders SET {sets} WHERE id = ?", (*updates.values(), reminder_id))
    conn.commit()


def mark_done(conn, ids, *, undo: bool = False) -> int:
    """Mark reminders done (or open again). Returns how many changed."""
    changed = 0
    for rid in ids:
        get(conn, rid)
        changed += conn.execute(
            "UPDATE reminders SET done_at = NULL WHERE id = ? AND done_at IS NOT NULL" if undo else
            "UPDATE reminders SET done_at = datetime('now') WHERE id = ? AND done_at IS NULL",
            (rid,)).rowcount
    conn.commit()
    return changed


def remove(conn, reminder_id: int) -> None:
    get(conn, reminder_id)
    conn.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
    conn.commit()


def list_reminders(conn, today: date, *, contact_id: int | None = None,
                   include_done: bool = False, due_only: bool = False) -> list[dict]:
    """Open reminders soonest first (done ones last, newest first), each with
    days_left (negative: overdue)."""
    where, args = [], []
    if contact_id is not None:
        manage.get_contact(conn, contact_id)
        where.append("r.contact_id = ?")
        args.append(contact_id)
    else:
        where.append("c.archived_at IS NULL")      # archived people's reminders wait on their page
    if not include_done:
        where.append("r.done_at IS NULL")
    if due_only:
        where.append("r.due_on <= ?")
        args.append(today.isoformat())
    sql = ("SELECT r.*, c.name FROM reminders r JOIN contacts c ON c.id = r.contact_id"
           + (" WHERE " + " AND ".join(where) if where else ""))
    rows = [{**dict(r), "days_left": (date.fromisoformat(r["due_on"]) - today).days}
            for r in conn.execute(sql, args)]
    still_open = sorted((r for r in rows if not r["done_at"]), key=lambda r: (r["due_on"], r["id"]))
    done = sorted((r for r in rows if r["done_at"]), key=lambda r: (r["done_at"], r["id"]), reverse=True)
    return still_open + done


def when_text(days_left: int) -> str:
    if days_left == 0:
        return "today"
    if days_left == 1:
        return "tomorrow"
    if days_left > 1:
        return f"in {days_left} days"
    return "yesterday" if days_left == -1 else f"{-days_left} days overdue"


# ---------- the daily digest ----------

def digest(conn, today: date, *, reply: bool = False) -> str:
    """The digest's reminders and reach-out sections ("" when there's nothing). reply:
    you'll get it by text, so the hints are what to reply."""
    lines = []
    follow = list_reminders(conn, today, due_only=True)
    if follow:
        lines.append("Reminders:")
        for r in follow:
            late = "" if r["days_left"] == 0 else f" ({when_text(r['days_left'])})"
            lines.append(f"- {r['name']}: {r['body']}{late} (reminder {r['id']})")
        lines.append("Reply done 3 when it's done." if reply else "Done with: crm remind done <id>")
    people = due(conn, today)
    if people:
        if lines:
            lines.append("")
        lines.append("Reach out:")
        for r in people[:DIGEST_REACH_OUT]:
            hint = who_starts(r["you_start"])
            lines.append(f"- {r['name']} (#{r['id']}): {describe_due(r)}" + (f"; {hint}" if hint else ""))
            if r["latest_note"]:
                lines.append(f"  latest note ({r['latest_note']['day']}): {r['latest_note']['body']}")
        if len(people) > DIGEST_REACH_OUT:
            lines.append(f"…and {len(people) - DIGEST_REACH_OUT} more: crm due")
        lines.append("Reply snooze 4 (a week) or called 4." if reply else
                     "Snooze with: crm snooze <id> --days 7 · log a call: crm touched <id>")
    return "\n".join(lines)
