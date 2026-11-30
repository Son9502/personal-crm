"""How often you're in touch: monthly message counts per contact (from `crm sync-stats`)
turned into reports per person and per tag. Counts only; message text is never read.
"""

from __future__ import annotations

from datetime import date, timedelta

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


def _counts(conn, months: list[str]) -> dict[int, dict[str, tuple[int, int]]]:
    out: dict[int, dict[str, tuple[int, int]]] = {}
    for r in conn.execute(
        "SELECT contact_id, month, sent, received FROM contact_activity WHERE month BETWEEN ? AND ?",
        (months[0], months[-1]),
    ):
        out.setdefault(r["contact_id"], {})[r["month"]] = (r["sent"], r["received"])
    return out


def contact_months(conn, contact_id: int, today: date, count: int = 12) -> list[dict]:
    """One contact's sent/received per month, oldest first, zeros for quiet months."""
    manage.get_contact(conn, contact_id)
    months = months_back(today, count)
    mine = _counts(conn, months).get(contact_id, {})
    return [{"month": m, "sent": mine.get(m, (0, 0))[0], "received": mine.get(m, (0, 0))[1]}
            for m in months]


def _days_since(last_contact: str | None, today: date) -> int | None:
    return (today - date.fromisoformat(last_contact[:10])).days if last_contact else None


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
           sort: str = "silence") -> dict:
    """Everyone (or one tag's members) with their totals over the last `count` months.
    Longest silence first by default (it points out drift); `sort` can also be most /
    least messages or name. No scores. `trend` is the monthly total, oldest first."""
    months = months_back(today, count)
    counts = _counts(conn, months)
    by_contact = tags.tags_by_contact(conn)
    only = {r["id"] for r in tags.members(conn, tag)} if tag else None
    rows = []
    for c in manage.list_contacts(conn):
        if only is not None and c["id"] not in only:
            continue
        mine = counts.get(c["id"], {})
        sent = sum(s for s, _ in mine.values())
        received = sum(r for _, r in mine.values())
        rows.append({
            "id": c["id"], "name": c["name"], "kind": c["kind"],
            "tags": by_contact.get(c["id"], []),
            "sent": sent, "received": received, "total": sent + received,
            "active_months": sum(1 for s, r in mine.values() if s or r),
            "trend": [sum(mine.get(m, (0, 0))) for m in months],
            "last_contact": c["last_contact"] or None,
            "days_since": _days_since(c["last_contact"] or None, today),
        })
    _sort(rows, sort)
    in_touch = [r for r in rows if r["total"]]
    return {
        "months": months,
        "tag": tags.get(conn, tag)["name"] if tag else None,
        "last_synced": last_synced(conn),
        "people": rows,
        "totals": {
            "contacts": len(rows), "in_touch": len(in_touch), "quiet": len(rows) - len(in_touch),
            "sent": sum(r["sent"] for r in rows), "received": sum(r["received"] for r in rows),
        },
    }


def tag_report(conn, today: date, count: int = 6) -> dict:
    """Per tag: members you were in touch with in the period and in the last 30 days,
    total messages, and the members you weren't in touch with at all."""
    people = {r["id"]: r for r in report(conn, today, count)["people"]}
    out = []
    for t in tags.list_tags(conn):
        members = [people[c["id"]] for c in tags.members(conn, t["name"]) if c["id"] in people]
        quiet = sorted((m["name"] for m in members if not m["total"]), key=str.lower)
        out.append({
            "name": t["name"], "members": len(members),
            "in_touch": len(members) - len(quiet), "quiet": quiet,
            "reached_30d": sum(1 for m in members
                               if m["days_since"] is not None and m["days_since"] <= 30),
            "sent": sum(m["sent"] for m in members),
            "received": sum(m["received"] for m in members),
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
        sql = """SELECT contact_id, SUM(sent + received) FROM contact_activity_days
                 WHERE day BETWEEN ? AND ? GROUP BY contact_id"""
        params = (start, today.isoformat())
    else:
        span = months_back(today, months or 3)
        sql = """SELECT contact_id, SUM(sent + received) FROM contact_activity
                 WHERE month BETWEEN ? AND ? GROUP BY contact_id"""
        params = (span[0], span[-1])
    return {r[0]: r[1] for r in conn.execute(sql, params)}
