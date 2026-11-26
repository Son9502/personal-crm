"""Core logic: import, plan drafts, approve, send. Everything else is an adapter around this."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from . import drafts, occasions, sender
from .config import Settings


# ---------- import ----------

def import_csv(conn, path: Path) -> int:
    """CSV columns: name,kind,handle,birthday,anniversary,holidays,notes
    birthday/anniversary: YYYY-MM-DD or MM-DD. holidays: ';'-separated names from FIXED_HOLIDAYS.
    """
    count = 0
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            kind = (row.get("kind") or "person").strip()
            cur = conn.execute(
                """INSERT INTO contacts (name, kind, handle, notes) VALUES (?, ?, ?, ?)
                   ON CONFLICT(kind, handle) DO UPDATE SET name = excluded.name, notes = excluded.notes
                   RETURNING id""",
                (row["name"].strip(), kind, row["handle"].strip(), (row.get("notes") or "").strip() or None),
            )
            contact_id = cur.fetchone()[0]

            for kind_name, label in (("birthday", "Birthday"), ("anniversary", "Anniversary")):
                if (row.get(kind_name) or "").strip():
                    m, d, y = occasions.parse_month_day(row[kind_name])
                    _upsert_occasion(conn, contact_id, kind_name, label, m, d, y)

            for holiday in filter(None, (h.strip() for h in (row.get("holidays") or "").split(";"))):
                if holiday not in occasions.FIXED_HOLIDAYS:
                    raise ValueError(f"Unknown holiday {holiday!r} for {row['name']}")
                m, d = occasions.FIXED_HOLIDAYS[holiday]
                _upsert_occasion(conn, contact_id, "holiday", holiday, m, d, None)
            count += 1
    conn.commit()
    return count


def _upsert_occasion(conn, contact_id, kind, label, month, day, year) -> None:
    conn.execute(
        """INSERT INTO occasions (contact_id, kind, label, month, day, year)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(contact_id, kind, label) DO UPDATE SET
             month = excluded.month, day = excluded.day, year = excluded.year""",
        (contact_id, kind, label, month, day, year),
    )


# ---------- plan ----------

def plan_drafts(conn, settings: Settings, today: date) -> list[int]:
    """Create a draft for every occasion inside its lead window. Idempotent."""
    created: list[int] = []
    rows = conn.execute(
        """SELECT o.*, c.name, c.kind AS contact_kind, c.notes
           FROM occasions o JOIN contacts c ON c.id = o.contact_id"""
    ).fetchall()
    for row in rows:
        when = occasions.is_due_for_draft(row["month"], row["day"], row["lead_days"], today)
        if when is None:
            continue
        exists = conn.execute(
            "SELECT 1 FROM outbox WHERE occasion_id = ? AND send_on = ?",
            (row["id"], when.isoformat()),
        ).fetchone()
        if exists:
            continue
        contact = {"name": row["name"], "kind": row["contact_kind"], "notes": row["notes"]}
        body = drafts.render(contact, row, when)
        body = drafts.polish_with_llm(body, contact, row, settings)
        cur = conn.execute(
            "INSERT INTO outbox (contact_id, occasion_id, send_on, body) VALUES (?, ?, ?, ?)",
            (row["contact_id"], row["id"], when.isoformat(), body),
        )
        created.append(cur.lastrowid)
    conn.commit()
    return created


# ---------- review ----------

def list_outbox(conn, status: str | None = None):
    sql = """SELECT x.id, x.send_on, x.status, x.body, c.name, c.kind, o.label
             FROM outbox x
             JOIN contacts c ON c.id = x.contact_id
             LEFT JOIN occasions o ON o.id = x.occasion_id"""
    params: tuple = ()
    if status:
        sql += " WHERE x.status = ?"
        params = (status,)
    return conn.execute(sql + " ORDER BY x.send_on, x.id", params).fetchall()


def set_status(conn, outbox_id: int, status: str) -> bool:
    allowed_from = {"approved": ("draft", "failed"), "skipped": ("draft", "approved", "failed")}
    cur = conn.execute(
        f"""UPDATE outbox SET status = ?, updated_at = datetime('now')
            WHERE id = ? AND status IN ({",".join("?" * len(allowed_from[status]))})""",
        (status, outbox_id, *allowed_from[status]),
    )
    conn.commit()
    return cur.rowcount == 1


def edit_body(conn, outbox_id: int, body: str) -> bool:
    """Editing an approved message sends it back to draft so you re-approve what's actually sent."""
    cur = conn.execute(
        """UPDATE outbox SET body = ?, status = 'draft', updated_at = datetime('now')
           WHERE id = ? AND status IN ('draft', 'approved', 'failed')""",
        (body, outbox_id),
    )
    conn.commit()
    return cur.rowcount == 1


def digest(conn, ids: list[int]) -> str:
    if not ids:
        return ""
    marks = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT x.id, x.send_on, x.body, c.name FROM outbox x
            JOIN contacts c ON c.id = x.contact_id WHERE x.id IN ({marks})""",
        ids,
    ).fetchall()
    lines = ["New drafts to review:"]
    lines += [f"#{r['id']} {r['name']} ({r['send_on']}): {r['body']}" for r in rows]
    lines.append("Approve with: crm approve <id>")
    return "\n".join(lines)


def stale_contacts(conn, days: int):
    return conn.execute(
        """SELECT c.id, c.name, s.last_sent_at, s.last_received_at
           FROM contacts c LEFT JOIN contact_stats s ON s.contact_id = c.id
           WHERE c.kind = 'person'
             AND MAX(COALESCE(s.last_sent_at, ''), COALESCE(s.last_received_at, ''))
                 < datetime('now', ?)
           ORDER BY c.name""",
        (f"-{days} days",),
    ).fetchall()


# ---------- send ----------

# A greeting that is more than this late is not sent (no "Merry Christmas" in January).
# 1 = the day after still goes out, e.g. if the Mac was asleep for the morning run.
SEND_GRACE_DAYS = 1


def send_due(conn, settings: Settings, today: date) -> tuple[int, int]:
    """Send approved messages whose date has arrived. Returns (sent, failed).

    Messages past their grace window are marked failed instead of sent late.
    """
    rows = conn.execute(
        """SELECT x.id, x.body, x.send_on, c.kind, c.handle FROM outbox x
           JOIN contacts c ON c.id = x.contact_id
           WHERE x.status = 'approved' AND x.send_on <= ?""",
        (today.isoformat(),),
    ).fetchall()
    sent = failed = 0
    for row in rows:
        late_by = (today - date.fromisoformat(row["send_on"])).days
        if late_by > SEND_GRACE_DAYS:
            conn.execute(
                "UPDATE outbox SET status = 'failed', error = ?, updated_at = datetime('now') WHERE id = ?",
                (f"missed: {late_by} days past {row['send_on']}, not sent", row["id"]),
            )
            conn.commit()
            failed += 1
            continue
        try:
            sender.send(row["kind"], row["handle"], row["body"], dry_run=settings.dry_run)
        except Exception as exc:  # keep going; record the error for review
            conn.execute(
                "UPDATE outbox SET status = 'failed', error = ?, updated_at = datetime('now') WHERE id = ?",
                (str(exc), row["id"]),
            )
            failed += 1
        else:
            if not settings.dry_run:
                conn.execute(
                    """UPDATE outbox SET status = 'sent', sent_at = datetime('now'),
                       updated_at = datetime('now') WHERE id = ?""",
                    (row["id"],),
                )
            sent += 1
        conn.commit()
    return sent, failed
