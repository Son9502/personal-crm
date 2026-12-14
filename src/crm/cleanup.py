"""Deleting in bulk, deleting every contact, and starting over.

Bulk clean-up only offers things that are safe to delete: old messages that can no longer
go out, finished reminders, and holidays and tags nobody uses. A skipped or draft message
whose day is still to come is kept on purpose: deleted, the next plan would draft it again
(skipping is how you say "not this one").

Deleting every contact and starting over are separate, deliberate steps. Both copy the
database first (still encrypted, owner-only), so a mistake can be undone by hand.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import db, phone
from .config import Settings
from .errors import UserError

CONFIRM_WORD = "DELETE"


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    help: str
    where: str          # SQL selecting the ids to delete
    table: str


CATEGORIES = [
    Category("skipped", "Skipped messages whose day has passed",
             "Skipped messages still to come are kept: they remember you skipped them.",
             "SELECT id FROM outbox WHERE status = 'skipped' AND send_on < date('now', 'localtime')", "outbox"),
    Category("old_drafts", "Drafts whose day has passed",
             "Never approved, and too late to send now.",
             "SELECT id FROM outbox WHERE status = 'draft' AND send_on < date('now', 'localtime', '-1 day')",
             "outbox"),
    Category("failed", "Failed messages whose day has passed",
             "Too late to retry. Failures still in time stay, so you can retry them.",
             "SELECT id FROM outbox WHERE status = 'failed' AND send_on < date('now', 'localtime', '-1 day')",
             "outbox"),
    Category("sent_old", "Sent messages older than a year",
             "Only this app's record of them; your Messages history isn't touched.",
             "SELECT id FROM outbox WHERE status = 'sent' AND send_on < date('now', 'localtime', '-1 year')",
             "outbox"),
    Category("done_reminders", "Finished reminders", "Reminders you marked done.",
             "SELECT id FROM reminders WHERE done_at IS NOT NULL", "reminders"),
    Category("unused_holidays", "Holidays nobody gets",
             "No contact has them and no tag gives them, built-in ones included (add one back any time).",
             """SELECT h.id FROM holidays h
                WHERE NOT EXISTS (SELECT 1 FROM occasions o WHERE o.holiday_id = h.id)
                  AND NOT EXISTS (SELECT 1 FROM holiday_tags t WHERE t.holiday_id = h.id)""", "holidays"),
    Category("empty_tags", "Tags with no one in them",
             "Holidays given to them go too (nobody gets those through the tag anyway).",
             "SELECT t.id FROM tags t WHERE NOT EXISTS (SELECT 1 FROM contact_tags c WHERE c.tag_id = t.id)",
             "tags"),
]
_BY_KEY = {c.key: c for c in CATEGORIES}


def counts(conn) -> list[dict]:
    """Each category with how many there are now."""
    return [{"key": c.key, "label": c.label, "help": c.help,
             "count": conn.execute(f"SELECT COUNT(*) FROM ({c.where})").fetchone()[0]}
            for c in CATEGORIES]


def delete(conn, keys: list[str]) -> dict[str, int]:
    """Delete these categories. Returns how many went from each."""
    unknown = [k for k in keys if k not in _BY_KEY]
    if unknown or not keys:
        raise UserError(f"Pick from: {', '.join(_BY_KEY)}")
    out = {}
    for key in dict.fromkeys(keys):
        c = _BY_KEY[key]
        out[key] = conn.execute(f"DELETE FROM {c.table} WHERE id IN ({c.where})").rowcount
    conn.commit()
    return out


def erase_old_skipped(conn, days: int, today) -> int:
    """Skipped messages more than `days` days after their day (the daily run, per the
    erase_skipped_days setting; 0 = never). Never one still to come: deleted, the next plan
    would draft it again. Their attachments go with media.prune. Returns how many."""
    if days <= 0:
        return 0
    n = conn.execute("DELETE FROM outbox WHERE status = 'skipped' AND send_on < date(?, ?)",
                     (today.isoformat(), f"-{days} days")).rowcount
    conn.commit()
    return n


# ---------- everything at once ----------

def _check(confirm: str | None) -> None:
    if (confirm or "").strip() != CONFIRM_WORD:
        raise UserError(f"Type {CONFIRM_WORD} to confirm")


def _backup(settings: Settings, why: str) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = settings.db_path.with_name(f"{settings.db_path.name}.before-{why}-{stamp}")
    shutil.copy2(settings.db_path, path)
    os.chmod(path, 0o600)
    return path


def delete_all_contacts(conn, settings: Settings, confirm: str | None) -> dict:
    """Every contact, with their occasions, messages (sent history too), notes, reminders,
    family and gift ideas. Holidays, written messages, tags and events (now empty) and settings stay.
    A copy of the database is made first."""
    _check(confirm)
    n = conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]
    if n == 0:
        raise UserError("There are no contacts to delete")
    backup = _backup(settings, "deleting-contacts")
    conn.execute("DELETE FROM contacts")    # cascades to everything that's theirs
    conn.commit()
    return {"contacts": n, "backup": str(backup)}


def factory_reset(settings: Settings, confirm: str | None) -> dict:
    """Start over: an empty database, as on the first day (default holidays, default
    settings). The old one is moved aside first, not deleted. Phone access is turned off
    and everyone is logged out. The database key and API token in the Keychain stay."""
    _check(confirm)
    conn = db.connect(settings)
    try:
        if phone.load(conn) is not None:
            phone.disable(conn)      # stop `tailscale serve` before its record goes
        contacts = conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]
    finally:
        conn.close()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    moved = settings.db_path.with_name(f"{settings.db_path.name}.before-reset-{stamp}")
    os.replace(settings.db_path, moved)
    os.chmod(moved, 0o600)
    photos = settings.home / ("media-dev.db" if settings.insecure_dev else "media.db")
    if photos.exists():              # the photos belong with the old database (still encrypted)
        os.replace(photos, photos.with_name(f"{photos.name}.before-reset-{stamp}"))
    db.connect(settings).close()     # a fresh one, migrated and seeded
    return {"contacts": contacts, "backup": str(moved)}
