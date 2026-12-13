"""What the menu bar icon shows. No UI here (that's menubar_app.py), so it can be tested.

The icon shows how many drafts are waiting; its menu adds sends that need a look,
reminders due, people to reach out to, whether sending is paused, and when the daily job
last ran. Counts only: no names, since the menu bar is on screen for anyone to see.
"""

from __future__ import annotations

import fcntl
import os
import re
import socket
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from . import onetap, reminders
from .config import Settings

HOST, PORT = "127.0.0.1", 8765
APP_URL = f"http://{HOST}:{PORT}/app"
ICON = "✉︎"  # text-style envelope, drawn in the menu bar's own colour
LOCK_NAME = "menubar.lock"


def claim(home: Path):
    """Be the only menu bar icon: a lock on ~/.personal-crm/menubar.lock, held while the
    icon runs (keep what this returns). None if another icon already holds it. macOS lets
    go of it when the process ends, even in a crash, so it can't get stuck."""
    home.mkdir(parents=True, exist_ok=True)
    fd = os.open(home / LOCK_NAME, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    os.ftruncate(fd, 0)
    os.write(fd, str(os.getpid()).encode())
    return fd


_RUN_LINE = re.compile(r"^=== run-daily (\d{4}-\d{2}-\d{2} \d{2}:\d{2})", re.MULTILINE)


@dataclass(frozen=True)
class Status:
    drafts: int = 0
    to_check: int = 0        # sends that may or may not have gone ('unknown')
    failed: int = 0
    reminders_due: int = 0
    reach_out: int = 0
    whatsapp: int = 0        # to send on WhatsApp yourself (one-tap send)
    tidy: int = 0            # this month's tidy-up suggestions still unanswered
    paused: bool = False
    dry_run: bool = False
    last_run: datetime | None = None
    error: str | None = None  # couldn't read the database


@dataclass(frozen=True)
class Item:
    label: str
    page: str | None = None   # path under /app to open; None: just information


def read_status(conn, settings: Settings, today: date) -> Status:
    counts = dict(conn.execute(
        "SELECT status, count(*) FROM outbox WHERE status IN ('draft', 'unknown', 'failed') GROUP BY status"
    ).fetchall())
    return Status(
        drafts=counts.get("draft", 0),
        to_check=counts.get("unknown", 0),
        failed=counts.get("failed", 0),
        reminders_due=len(reminders.list_reminders(conn, today, due_only=True)),
        reach_out=len(reminders.due(conn, today)),
        whatsapp=onetap.count_due(conn, today),
        tidy=_tidy_count(conn),
        paused=settings.paused,
        dry_run=settings.dry_run,
        last_run=last_daily_run(settings.home),
    )


def _tidy_count(conn) -> int:
    from . import tidy
    s = tidy.suggestions(conn)
    return len(s["archive"]) + len(s["add"])


def last_daily_run(home: Path) -> datetime | None:
    """When `crm run-daily` last started, from the header line it writes to daily.log."""
    try:
        text = (home / "daily.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    runs = _RUN_LINE.findall(text)
    return datetime.strptime(runs[-1], "%Y-%m-%d %H:%M") if runs else None


def title(s: Status) -> str:
    """The text in the menu bar: the icon, the drafts waiting, ! when a send needs a look,
    and a pause sign when sending is paused."""
    if s.error:
        return f"{ICON} ?"
    parts = [ICON]
    if s.drafts:
        parts.append(str(s.drafts))
    if s.to_check or s.failed:
        parts.append("!")
    if s.paused:
        parts.append("⏸")
    return " ".join(parts)


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def when_text(at: datetime, now: datetime) -> str:
    days = (now.date() - at.date()).days
    clock = f"{at.hour}:{at.minute:02d}"
    if days == 0:
        return f"today {clock}"
    if days == 1:
        return f"yesterday {clock}"
    return f"{at:%b} {at.day} {clock}"


def items(s: Status, now: datetime) -> list[Item | None]:
    """The menu above the fixed web app/refresh/quit items. None is a separator."""
    if s.error:
        return [Item(f"Couldn't read the database: {s.error}")]
    out: list[Item | None] = [
        Item(_plural(s.drafts, "draft") + " waiting" if s.drafts else "No drafts waiting", "/drafts"),
    ]
    if s.whatsapp:
        out.append(Item(_plural(s.whatsapp, "message") + " to send on WhatsApp", "/drafts?tab=whatsapp"))
    if s.to_check:
        out.append(Item(_plural(s.to_check, "send") + " to check in Messages", "/drafts?tab=attention"))
    if s.failed:
        out.append(Item(_plural(s.failed, "failed send"), "/drafts?tab=attention"))
    if s.tidy:
        out.append(Item(_plural(s.tidy, "tidy-up suggestion"), "/suggestions"))
    if s.reminders_due:
        out.append(Item(_plural(s.reminders_due, "reminder") + " due", "/reach-out"))
    if s.reach_out:
        out.append(Item(_plural(s.reach_out, "person", "people") + " to reach out to", "/reach-out"))
    out.append(None)
    if s.paused:
        out.append(Item("Sending is paused (CRM_PAUSE)"))
    elif s.dry_run:
        out.append(Item("Dry run: nothing is really sent"))
    if s.last_run is None:
        out.append(Item("Daily run: never"))
    else:
        late = " (late: check daily.log)" if (now - s.last_run).total_seconds() > 26 * 3600 else ""
        out.append(Item(f"Daily run: {when_text(s.last_run, now)}{late}"))
    return out


def server_running(host: str = HOST, port: int = PORT, timeout: float = 0.3) -> bool:
    """Is something answering on the web app's port?"""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def web_script() -> Path | None:
    """ops/web.sh in the repo this package runs from (an editable install), if there."""
    script = Path(__file__).resolve().parents[2] / "ops" / "web.sh"
    return script if script.is_file() else None
