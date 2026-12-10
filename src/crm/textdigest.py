"""The digest as it's texted to you, and the lists you can ask for by reply.

Made for reading on a phone: a header, sections with a blank line between them, one item
per line, the message itself on its own line, dates in your date format (Settings), and
all the reply commands once, at the bottom. The Terminal's output (crm run-daily) keeps
its own, denser form.

Safety: everything texted starts with a word that isn't a reply command ("📬 Carmen",
"Carmen:"), so the app never reads its own messages as commands.
"""

from __future__ import annotations

from datetime import date

from . import family, gifts, onetap, prefs, reminders, tidy
from . import today as today_mod

HEADER = "📬 Carmen"
LIST_LIMIT = 10
REACH_OUT_LIMIT = 6


def day_formatter(conn):
    """A function that writes a date the way Settings says: "Sun, Dec 6", "Sun, 6 Dec",
    "Sun 2026-12-06", "Sun 12/06", "Sun 06/12" (the year only when it isn't this year)."""
    fmt = prefs.load(conn)["date_format"]

    def day(value, today: date | None = None) -> str:
        d = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
        this_year = (today or date.today()).year == d.year
        wd = f"{d:%a}"
        if fmt == "iso":
            return f"{wd} {d.isoformat()}"
        if fmt == "mdy":
            return f"{wd} {d:%m/%d}" + ("" if this_year else f"/{d.year}")
        if fmt == "dmy":
            return f"{wd} {d:%d/%m}" + ("" if this_year else f"/{d.year}")
        if fmt == "dmy_text":
            return f"{wd}, {d.day} {d:%b}" + ("" if this_year else f" {d.year}")
        return f"{wd}, {d:%b} {d.day}" + ("" if this_year else f", {d.year}")   # mdy_text
    return day


# ---------- sections ----------

def _drafts(conn, rows, day, today, title: str) -> str:
    if not rows:
        return ""
    lines = [f"✏️ {title} ({len(rows)})"]
    for r in rows:
        label = f" · {r['label']}" if r["label"] else ""
        from .service import timed_slot
        slot = timed_slot(conn, r["send_at"], r["holiday_at"], r["send_exact"]) if r["timed_at"] else None
        at = f" {slot}" if slot else ""
        from .media import WORDS
        pic = f" · 📎 {WORDS[r['attachment_kind'] or 'photo']}" if r["photo_id"] else ""
        text = f"“{r['body']}”" if r["body"] else "(just the attachment)"
        lines += ["", f"#{r['id']} {r['name']}{label} · {day(r['send_on'], today)}{at}{pic}", text]
        if r["note"]:
            from .service import show_note
            lines.append(f"(⚑ {show_note(r['note'], r['id'])})")
    return "\n".join(lines)


_DRAFT_SQL = """SELECT x.id, x.send_on, x.body, x.note, c.name, COALESCE(o.label, x.label) AS label,
                       x.send_at, h.send_exact, x.photo_id, x.attachment_kind,
                       CASE WHEN c.send_via = 'whatsapp' THEN NULL ELSE h.send_at END AS holiday_at,
                       CASE WHEN c.send_via = 'whatsapp' THEN NULL
                            ELSE COALESCE(x.send_at, h.send_at) END AS timed_at
                FROM outbox x JOIN contacts c ON c.id = x.contact_id
                LEFT JOIN occasions o ON o.id = x.occasion_id
                LEFT JOIN holidays h ON h.id = o.holiday_id"""


def drafts_section(conn, ids, day, today, title="New drafts to review") -> str:
    if not ids:
        return ""
    marks = ",".join("?" * len(ids))
    rows = conn.execute(_DRAFT_SQL + f" WHERE x.id IN ({marks}) ORDER BY x.send_on, x.id", list(ids)).fetchall()
    return _drafts(conn, rows, day, today, title)


def whatsapp_section(conn, today, day) -> str:
    rows = onetap.due(conn, today)
    if not rows:
        return ""
    lines = [f"📱 To send on WhatsApp ({len(rows)})"]
    for r in rows:
        late = f" · {r['late_days']} day(s) late" if r["late_days"] else ""
        lines += ["", f"#{r['id']} {r['name']} · {r['label'] or 'message'}{late}", r["web_link"]]
    return "\n".join(lines)


def reminders_section(conn, today, day, *, due_only=True, limit: int | None = LIST_LIMIT) -> str:
    rows = reminders.list_reminders(conn, today, due_only=due_only)
    if not rows:
        return ""
    lines = ["⏰ Reminders" + ("" if due_only else f" ({len(rows)})")]
    for r in rows[:limit]:     # limit None: all of them
        when = "today" if r["days_left"] == 0 else reminders.when_text(r["days_left"])
        lines.append(f"• {r['name']}: {r['body']} ({when}) · reminder {r['id']}")
    if limit is not None and len(rows) > limit:
        lines.append(f"…and {len(rows) - limit} more: text “reminders”")
    return "\n".join(lines)


def reach_out_section(conn, today, day, *, limit: int | None = REACH_OUT_LIMIT, notes: bool = True) -> str:
    """Who's due a message, most overdue first. limit None: everyone (the "due" reply);
    notes=False leaves out each person's latest note, to keep a long list short."""
    people = reminders.due(conn, today)
    if not people:
        return ""
    lines = [f"👋 Reach out ({len(people)})"]
    for r in people[:limit]:
        hint = reminders.who_starts(r["you_start"])
        lines.append(f"• {r['name']} (#{r['id']}): {reminders.describe_due(r)}" + (f"; {hint}" if hint else ""))
        if notes and r["latest_note"]:
            lines.append(f"   latest note, {day(r['latest_note']['day'], today)}: {r['latest_note']['body']}")
    if limit is not None and len(people) > limit:
        lines.append(f"…and {len(people) - limit} more: text “due”")
    return "\n".join(lines)


def today_section(conn, today) -> str:
    """Today's birthdays, anniversaries, occasions and holidays, and what's happening about
    each (texted, sends later, waiting, skipped, nothing planned)."""
    found = today_mod.occasions(conn, today)
    if not found:
        return ""
    return "\n".join(["🎂 Today", *(today_mod.line(o) for o in found)])


def tidy_section(conn, today, day) -> str:
    s = tidy.suggestions(conn)
    if not s["archive"] and not s["add"]:
        return ""
    lines = ["🧹 Tidy up (monthly)"]
    for r in s["archive"][:8]:
        when = f"last in touch {day(r['last_contact'], today)}" if r.get("last_contact") else "never in touch"
        lines.append(f"• archive? #{r['contact_id']} {r['name']} ({when})")
    for r in s["add"][:5]:
        extra = f"; {', '.join(r['hints'])}" if r.get("hints") else ""
        lines.append(f"• add? {r['handle']} ({r['sent']} sent, {r['received']} received in 3 months{extra})")
    more = max(0, len(s["archive"]) - 8) + max(0, len(s["add"]) - 5)
    if more:
        lines.append(f"…and {more} more under Suggestions in the app")
    return "\n".join(lines)


def _retitle(text: str, title: str) -> str:
    """family/gifts digests start with "Family:" / "Gift ideas:": give them a heading."""
    if not text:
        return ""
    rest = text.split("\n", 1)
    return title + ("\n" + rest[1] if len(rest) > 1 else "")


# ---------- the whole digest ----------

def footer(kinds: set[str]) -> str:
    """The reply commands that fit what's in the digest, once, at the bottom."""
    lines = ["Reply in this chat:"]
    if "drafts" in kinds or "today" in kinds:
        lines.append("y # to approve · edit # <text> to change · skip # to skip")
    if kinds & {"reminders", "reach_out", "today"}:
        lines.append("done # when a reminder's done · snooze # to push it back a week · called #")
    if "whatsapp" in kinds:
        lines.append("sent # once you've sent it on WhatsApp")
    if "tidy" in kinds:
        lines.append("archive # or keep # for the tidy-up")
    lines.append("note Name: … · remind Name: 2w …")
    lines.append("For lists, text: drafts · reminders · due · help")
    return "\n".join(lines)


def compose(conn, today: date, new_ids, *, reply_results=(), warnings=(), with_tidy=False) -> str:
    """The texted digest, or "" when there's nothing to say."""
    day = day_formatter(conn)
    parts, kinds = [], set()
    for kind, text in (
        ("today", today_section(conn, today)),
        ("drafts", drafts_section(conn, new_ids, day, today)),
        ("whatsapp", whatsapp_section(conn, today, day)),
        ("tidy", tidy_section(conn, today, day) if with_tidy else ""),
        ("reminders", reminders_section(conn, today, day)),
        ("reach_out", reach_out_section(conn, today, day)),
        ("family", _retitle(family.digest(conn, today), "👪 Family")),
        ("gifts", _retitle(gifts.digest(conn, today), "🎁 Gift ideas")),
    ):
        if text:
            parts.append(text)
            kinds.add(kind)
    if reply_results:
        parts.insert(0, "✅ From your replies\n" + "\n".join(f"• {r}" for r in reply_results))
    if warnings:
        parts.append("⚠️ Needs a look\n" + "\n".join(f"• {w}" for w in warnings))
    if not parts:
        return ""
    return "\n\n".join([f"{HEADER} · {day(today, today)}", *parts, footer(kinds)])


# ---------- lists you can ask for by reply ----------

LISTS = ("drafts", "reminders", "due", "help")


def list_reply(conn, what: str, today: date) -> tuple[str, list[int]]:
    """The text for a "drafts" / "reminders" / "due" / "help" reply, and the draft ids it
    showed (so "y #" can approve them)."""
    day = day_formatter(conn)
    if what == "drafts":
        rows = conn.execute(_DRAFT_SQL + " WHERE x.status = 'draft' ORDER BY x.send_on, x.id").fetchall()
        if not rows:
            return "no drafts waiting", []
        shown = rows[:LIST_LIMIT]
        text = _drafts(conn, shown, day, today, "Drafts waiting")
        if len(rows) > LIST_LIMIT:
            text += f"\n\n…and {len(rows) - len(shown)} more in the app"
        return text + "\n\ny # to approve · edit # <text> · skip #", [r["id"] for r in shown]
    if what == "reminders":
        text = reminders_section(conn, today, day, due_only=False, limit=None)
        return (text + "\n\ndone # when it's done") if text else "no open reminders", []
    if what == "due":
        text = reach_out_section(conn, today, day, limit=None, notes=False)
        return (text + "\n\nsnooze # (a week) · called # · saw #") if text else "nobody's due a message", []
    return ("Commands (one per line, in this chat):\n"
            "y 4 5 · approve\nedit 4 <new text> · change a draft\nskip 6 · skip\n"
            "done 3 · reminder done\nsnooze 4 [2w] · not now\ncalled 4 / saw 4 · log it\n"
            "note Maya: … · a note\nremind Maya: 2w … · a reminder\nsent 7 · sent on WhatsApp\n"
            "archive 4 / keep 4 · tidy-up\nLists: drafts · reminders · due"), []

