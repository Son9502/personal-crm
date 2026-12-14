"""How often you're in touch: monthly message counts per contact (from `crm sync-stats`)
turned into reports per person and per tag. Counts only; message text is never read.

Messages and WhatsApp are added together (the all_* views) for everything about being in
touch; `whatsapp` fields say how much of it was WhatsApp.
"""

from __future__ import annotations

from datetime import date, timedelta
from statistics import median

from . import manage, tags
from .errors import UserError


def months_back(today: date, count: int) -> list[str]:
    """The last `count` months as YYYY-MM, oldest first, this month included."""
    if not 1 <= count <= 120:
        raise UserError("Months must be between 1 and 120")
    index = today.year * 12 + today.month - 1
    return [f"{(i // 12):04d}-{(i % 12) + 1:02d}" for i in range(index - count + 1, index + 1)]


def last_synced(conn) -> str | None:
    return conn.execute("SELECT MAX(synced_at) FROM contact_stats").fetchone()[0]


def added_since_sync(conn) -> int:
    """Contacts added after the last Messages sync: their activity isn't counted yet."""
    synced = last_synced(conn)
    if not synced:
        return 0
    return conn.execute("SELECT COUNT(*) FROM contacts WHERE created_at > ?", (synced,)).fetchone()[0]


def _counts(conn, months: list[str], table: str = "all_activity") -> dict[int, dict[str, tuple[int, int]]]:
    """contact -> month -> (sent, received). all_activity: Messages and WhatsApp together;
    whatsapp_activity: WhatsApp only."""
    assert table in ("all_activity", "whatsapp_activity", "contact_activity")
    out: dict[int, dict[str, tuple[int, int]]] = {}
    for r in conn.execute(
        f"SELECT contact_id, month, sent, received FROM {table} WHERE month BETWEEN ? AND ?",
        (months[0], months[-1]),
    ):
        out.setdefault(r["contact_id"], {})[r["month"]] = (r["sent"], r["received"])
    return out


def contact_months(conn, contact_id: int, today: date, count: int = 12) -> list[dict]:
    """One contact's sent/received per month (Messages and WhatsApp together), oldest
    first, zeros for quiet months. `whatsapp`: how many of that month's were WhatsApp."""
    manage.get_contact(conn, contact_id)
    months = months_back(today, count)
    mine = _counts(conn, months).get(contact_id, {})
    wa = _counts(conn, months, "whatsapp_activity").get(contact_id, {})
    return [{"month": m, "sent": mine.get(m, (0, 0))[0], "received": mine.get(m, (0, 0))[1],
             "whatsapp": sum(wa.get(m, (0, 0)))}
            for m in months]


def _days_since(last_contact: str | None, today: date) -> int | None:
    return (today - date.fromisoformat(last_contact[:10])).days if last_contact else None


# ---------- usual rhythm ----------

RHYTHM_DAYS = 365       # look back this far for someone's rhythm
MIN_ACTIVE_DAYS = 4     # fewer days in touch than this: not enough to call it a rhythm
SLIPPING_FLOOR = 7      # never "slipping" after less than a week, however often you talk


def rhythms(conn, today: date, lookback: int = RHYTHM_DAYS) -> dict[int, dict]:
    """Per contact with daily activity in the last `lookback` days:
    - usual_gap: the median number of days between days you were in touch (None if
      there are fewer than MIN_ACTIVE_DAYS such days)
    - silence: days since the last of them
    - slipping: it's been at least twice the usual gap, and at least a week
    - overdue_by: days past the usual gap, when slipping
    Counts only: days with a message either way (Messages or WhatsApp) or a call that
    connected; no scores."""
    start = (today - timedelta(days=lookback - 1)).isoformat()
    days: dict[int, list[date]] = {}
    for r in conn.execute(
        """SELECT contact_id, day FROM in_touch_days
           WHERE day BETWEEN ? AND ? ORDER BY contact_id, day""",
        (start, today.isoformat()),
    ):
        days.setdefault(r["contact_id"], []).append(date.fromisoformat(r["day"]))
    out = {}
    for cid, active in days.items():
        gaps = [(b - a).days for a, b in zip(active, active[1:], strict=False)]
        usual = max(1, round(median(gaps))) if len(active) >= MIN_ACTIVE_DAYS else None
        silence = (today - active[-1]).days
        slipping = usual is not None and silence >= max(2 * usual, SLIPPING_FLOOR)
        out[cid] = {"usual_gap": usual, "active_days": len(active), "silence": silence,
                    "slipping": slipping, "overdue_by": silence - usual if slipping else None}
    return out


def describe_rhythm(r: dict | None) -> str:
    """"usually every 9 days; it's been 30", or why there's no rhythm yet."""
    if not r:
        return "not in touch in the last year"
    if r["usual_gap"] is None:
        return f"not enough history yet ({r['active_days']} day(s) in touch this year)"
    every = "every day" if r["usual_gap"] == 1 else f"every {r['usual_gap']} days"
    since = {0: "you were in touch today", 1: "it's been a day"}.get(
        r["silence"], f"it's been {r['silence']} days")
    return f"usually {every}; {since}"


SORTS = ("silence", "most", "least", "name")


def _sort(rows: list[dict], sort: str) -> None:
    """silence (default): longest silence first, never in touch at the top. most / least:
    by messages in the period (ties: longest silence first). name: alphabetical."""
    if sort not in SORTS:
        raise UserError(f"Sort must be one of {', '.join(SORTS)}")
    silence = lambda r: -(r["days_since"] if r["days_since"] is not None else 10**9)  # noqa: E731
    if sort == "name":
        rows.sort(key=lambda r: r["name"].lower())
    elif sort == "most":
        rows.sort(key=lambda r: (-r["total"], silence(r), r["name"].lower()))
    elif sort == "least":
        rows.sort(key=lambda r: (r["total"], silence(r), r["name"].lower()))
    else:
        rows.sort(key=lambda r: (silence(r), r["name"].lower()))


def report(conn, today: date, count: int = 6, tag: str | None = None,
           sort: str = "silence", slipping_only: bool = False) -> dict:
    """Everyone (or one tag's members) with their totals over the last `count` months.
    Longest silence first by default (it points out drift); `sort` can also be most /
    least messages or name. No scores. `trend` is the monthly total, oldest first.
    slipping_only: just the people who are slipping, most overdue first."""
    from . import notes, patterns
    months = months_back(today, count)
    rhythm = rhythms(conn, today)
    latest = notes.latest_notes(conn)
    convo = patterns.load_all(conn)
    counts = _counts(conn, months)
    wa_counts = _counts(conn, months, "whatsapp_activity")
    call_counts = {r[0]: r[1] for r in conn.execute(
        "SELECT contact_id, SUM(outgoing + incoming) FROM call_days WHERE substr(day, 1, 7) BETWEEN ? AND ? "
        "GROUP BY contact_id", (months[0], months[-1]))}
    calls_by_month: dict[int, dict[str, int]] = {}
    for cid, month, n in conn.execute(
            "SELECT contact_id, substr(day, 1, 7), SUM(outgoing + incoming) FROM call_days "
            "WHERE substr(day, 1, 7) BETWEEN ? AND ? GROUP BY contact_id, substr(day, 1, 7)", (months[0], months[-1])):
        calls_by_month.setdefault(cid, {})[month] = n
    by_contact = tags.tags_by_contact(conn)
    only = {r["id"] for r in tags.members(conn, tag)} if tag else None
    rows = []
    for c in manage.list_contacts(conn):
        if (only is not None and c["id"] not in only) or c["is_me"]:     # you aren't in your own report
            continue
        mine = counts.get(c["id"], {})
        sent = sum(s for s, _ in mine.values())
        received = sum(r for _, r in mine.values())
        rows.append({
            "id": c["id"], "name": c["name"], "kind": c["kind"],
            "tags": by_contact.get(c["id"], []),
            "sent": sent, "received": received, "total": sent + received,
            "whatsapp": sum(s + r for s, r in wa_counts.get(c["id"], {}).values()),
            "calls": call_counts.get(c["id"], 0),
            "active_months": sum(1 for s, r in mine.values() if s or r),
            "trend": [sum(mine.get(m, (0, 0))) for m in months],
            "last_contact": c["last_contact"] or None,
            "days_since": _days_since(c["last_contact"] or None, today),
            "usual_gap": (rhythm.get(c["id"]) or {}).get("usual_gap"),
            "slipping": bool((rhythm.get(c["id"]) or {}).get("slipping")),
            "overdue_by": (rhythm.get(c["id"]) or {}).get("overdue_by"),
            "rhythm": describe_rhythm(rhythm.get(c["id"])),
            "you_start": patterns.start_share(convo.get(c["id"])),
            "latest_note": latest.get(c["id"]),
        })
    _sort(rows, sort)
    if slipping_only:
        rows = [r for r in rows if r["slipping"]]
        if sort == "silence":
            rows.sort(key=lambda r: (-r["overdue_by"], r["name"].lower()))
    in_touch = [r for r in rows if r["total"] or r["calls"]]
    ids = {r["id"] for r in rows}
    monthly = [{"month": m,
                "sent": sum(counts.get(i, {}).get(m, (0, 0))[0] for i in ids),
                "received": sum(counts.get(i, {}).get(m, (0, 0))[1] for i in ids),
                "calls": sum(calls_by_month.get(i, {}).get(m, 0) for i in ids)} for m in months]
    starts = [r["you_start"] for r in in_touch if r["you_start"] is not None]
    per = len(in_touch) * len(months)
    return {
        # month by month, for the report's graph (the people shown: everyone, or the tag's)
        "monthly": monthly,
        # averages over the people you were in touch with in the period
        "averages": {
            "you_start": round(sum(starts) / len(starts)) if starts else None,
            "sent_per_month": round(sum(r["sent"] for r in in_touch) / per, 1) if per else None,
            "received_per_month": round(sum(r["received"] for r in in_touch) / per, 1) if per else None,
            "calls_per_month": round(sum(r["calls"] for r in in_touch) / per, 1) if per else None,
        },
        "months": months,
        "tag": tags.get(conn, tag)["name"] if tag else None,
        "last_synced": last_synced(conn),
        "added_since_sync": added_since_sync(conn),
        "people": rows,
        "totals": {
            "contacts": len(rows), "in_touch": len(in_touch), "quiet": len(rows) - len(in_touch),
            "slipping": sum(1 for r in rows if r["slipping"]),
            "sent": sum(r["sent"] for r in rows), "received": sum(r["received"] for r in rows),
            "whatsapp": sum(r["whatsapp"] for r in rows),
            "calls": sum(r["calls"] for r in rows),
        },
    }


COMPARE_MAX = 3   # lines on one chart: more can't be told apart by colour (dataviz)


def compare(conn, contact_ids, today: date, count: int = 12) -> dict:
    """Two or three people (or group chats) side by side, month by month, for the compare
    chart: messages (sent, received, how many on WhatsApp) and calls, zeros for quiet
    months. In the order given (that's each one's colour)."""
    ids = list(dict.fromkeys(int(i) for i in contact_ids))
    if not 1 <= len(ids) <= COMPARE_MAX:
        raise UserError(f"Compare 1 to {COMPARE_MAX} people")
    months = months_back(today, count)
    counts = _counts(conn, months)
    wa = _counts(conn, months, "whatsapp_activity")
    calls: dict[int, dict[str, int]] = {}
    marks = ",".join("?" * len(ids))
    for cid, month, n in conn.execute(
            f"SELECT contact_id, substr(day, 1, 7), SUM(outgoing + incoming) FROM call_days "
            f"WHERE contact_id IN ({marks}) AND substr(day, 1, 7) BETWEEN ? AND ? "
            f"GROUP BY contact_id, substr(day, 1, 7)", (*ids, months[0], months[-1])):
        calls.setdefault(cid, {})[month] = n
    people = []
    for cid in ids:
        c = manage.get_contact(conn, cid)
        mine = counts.get(cid, {})
        monthly = [{"month": m, "sent": mine.get(m, (0, 0))[0], "received": mine.get(m, (0, 0))[1],
                    "total": sum(mine.get(m, (0, 0))), "whatsapp": sum(wa.get(cid, {}).get(m, (0, 0))),
                    "calls": calls.get(cid, {}).get(m, 0)} for m in months]
        people.append({"id": cid, "name": c["name"], "kind": c["kind"], "photo_id": c["photo_id"],
                       "total": sum(x["total"] for x in monthly), "calls": sum(x["calls"] for x in monthly),
                       "monthly": monthly})
    return {"months": months, "last_synced": last_synced(conn), "people": people}


def tag_report(conn, today: date, count: int = 6) -> dict:
    """Per tag: members you were in touch with in the period and in the last 30 days,
    total messages, the members you weren't in touch with at all, the median of the
    members' usual gaps, and who's slipping."""
    people = {r["id"]: r for r in report(conn, today, count)["people"]}
    out = []
    for t in tags.list_tags(conn):
        members = [people[c["id"]] for c in tags.members(conn, t["name"]) if c["id"] in people]
        quiet = sorted((m["name"] for m in members if not (m["total"] or m["calls"])), key=str.lower)
        out.append({
            "name": t["name"], "members": len(members),
            "in_touch": len(members) - len(quiet), "quiet": quiet,
            "reached_30d": sum(1 for m in members
                               if m["days_since"] is not None and m["days_since"] <= 30),
            "sent": sum(m["sent"] for m in members),
            "received": sum(m["received"] for m in members),
            "median_gap": (round(median(gaps)) if (gaps := [m["usual_gap"] for m in members
                                                           if m["usual_gap"]]) else None),
            "slipping": sorted((m["name"] for m in members if m["slipping"]), key=str.lower),
        })
    return {"months": months_back(today, count), "last_synced": last_synced(conn), "tags": out}


def window_label(days: int | None = None, months: int | None = None) -> str:
    if days:
        return "today" if days == 1 else f"the last {days} days"
    months = months or 3
    return "this month" if months == 1 else f"the last {months} months"


def has_daily(conn) -> bool:
    return conn.execute("SELECT 1 FROM contact_activity_days LIMIT 1").fetchone() is not None


def window_totals(conn, today: date, *, days: int | None = None,
                  months: int | None = None) -> dict[int, int]:
    """Messages sent + received per contact over the last `days` days (today included)
    or the last `months` months (this month included; default 3)."""
    if days is not None and months is not None:
        raise UserError("Give days or months, not both")
    if days is not None:
        if not 1 <= days <= 3650:
            raise UserError("Days must be between 1 and 3650")
        start = (today - timedelta(days=days - 1)).isoformat()
        sql = """SELECT contact_id, SUM(sent + received) FROM all_activity_days
                 WHERE day BETWEEN ? AND ? GROUP BY contact_id"""
        params = (start, today.isoformat())
    else:
        span = months_back(today, months or 3)
        sql = """SELECT contact_id, SUM(sent + received) FROM all_activity
                 WHERE month BETWEEN ? AND ? GROUP BY contact_id"""
        params = (span[0], span[-1])
    return {r[0]: r[1] for r in conn.execute(sql, params)}
