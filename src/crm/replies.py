"""Approve by replying to the digest text.

Reply to the digest from your phone, one command per line:

    y 4 5          approve drafts #4 and #5 (also: yes, ok, approve)
    y all          approve every draft the latest digest listed
    skip 6         skip draft #6 (also: n, no)
    done 3         mark reminder 3 done
    snooze 4       no reach-out reminder for contact #4 for a week (snooze 4 2w)
    called 4       log a call with contact #4 (saw 4: in person)

Only the chat with your own number (CRM_MY_HANDLE) is read, only messages sent after a
digest from the last DIGEST_DAYS days, and only messages that are commands; anything else
is ignored. A draft can only be approved if a recent digest showed it to you and its
text hasn't changed since. Each message is acted on once (by its Messages guid), and
only the parsed command is stored, never the text. A short "crm: ..." confirmation goes
back to you.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, date, datetime, timedelta

from . import chatdb, manage, notes, onetap, reminders, service
from .config import Settings
from .errors import UserError

DIGEST_DAYS = 7
_VERBS = {
    "y": "approve", "yes": "approve", "ok": "approve", "approve": "approve",
    "n": "skip", "no": "skip", "skip": "skip",
    "done": "done",
    "snooze": "snooze",
    "called": "called", "call": "called", "saw": "saw",
    "sent": "sent",     # sent on WhatsApp (one-tap send)
    "archive": "archive", "keep": "keep",    # the monthly tidy-up
}
_ID = re.compile(r"^[#r]?(\d+)$", re.IGNORECASE)


def body_hash(body: str) -> str:
    return hashlib.sha256(body.encode()).hexdigest()[:16]


# ---------- digests ----------

def record_digest(conn, handle: str, draft_ids) -> int:
    """Remember a digest texted to you and the drafts it showed (with their text's hash)."""
    drafts = {}
    for i in draft_ids:
        row = conn.execute("SELECT body FROM outbox WHERE id = ?", (i,)).fetchone()
        if row:
            drafts[str(i)] = body_hash(row["body"])
    new_id = conn.execute("INSERT INTO digests (handle, drafts) VALUES (?, ?)",
                          (handle, json.dumps(drafts))).lastrowid
    conn.commit()
    return new_id


def recent_digests(conn, now: datetime) -> list[dict]:
    cutoff = (now - timedelta(days=DIGEST_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    return [{"id": r["id"], "sent_at": r["sent_at"], "drafts": json.loads(r["drafts"])}
            for r in conn.execute("SELECT * FROM digests WHERE sent_at >= ? ORDER BY sent_at",
                                  (cutoff,))]


# ---------- reading commands ----------

def parse(text: str) -> list[tuple[str, list[str]]] | None:
    """[(verb, args)] for a message of commands, one per line (or separated by ;). None
    when the message isn't meant as commands: its first word isn't one. A line that
    starts with a command word but doesn't make sense comes back as ("?", [line])."""
    lines = [part.strip() for part in re.split(r"[\n;]", text) if part.strip()]
    if not lines or lines[0].split()[0].lower().rstrip(":,.") not in _VERBS:
        return None
    out = []
    for line in lines:
        words = line.replace(",", " ").split()
        verb = _VERBS.get(words[0].lower().rstrip(":.")) if words else None
        args = words[1:]
        if verb is None or not args:
            out.append(("?", [line]))
        else:
            out.append((verb, args))
    return out


def _ids(args: list[str]) -> list[int] | None:
    ids = []
    for a in args:
        m = _ID.match(a.rstrip("."))
        if not m:
            return None
        ids.append(int(m.group(1)))
    return ids


def _draft(conn, outbox_id: int):
    return conn.execute(
        """SELECT x.id, x.status, x.body, c.name, COALESCE(o.label, x.label) AS label
           FROM outbox x JOIN contacts c ON c.id = x.contact_id
           LEFT JOIN occasions o ON o.id = x.occasion_id WHERE x.id = ?""", (outbox_id,)).fetchone()


def _run(conn, verb: str, args: list[str], digests: list[dict], today: date) -> list[str]:
    """Carry out one command; what happened, as short phrases."""
    if verb == "?":
        return [f"didn't understand “{args[0]}”"]
    if verb in ("approve", "skip") and [a.lower() for a in args] == ["all"]:
        if verb == "skip":
            return ["skip all isn't allowed: skip them by number"]
        ids = [int(i) for i in (digests[-1]["drafts"] if digests else {})]
        if not ids:
            return ["the latest digest had no drafts"]
    else:
        ids = _ids(args[:1] if verb == "snooze" else args)
        if ids is None:
            return [f"didn't understand “{verb} {' '.join(args)}”"]

    if verb == "approve":
        shown = {}
        for d in digests:
            shown.update(d["drafts"])
        out = []
        for i in ids:
            row = _draft(conn, i)
            if row is None or str(i) not in shown:
                out.append(f"#{i} wasn't in a recent digest")
            elif row["status"] != "draft":
                out.append(f"#{i} is already {row['status']}")
            elif body_hash(row["body"]) != shown[str(i)]:
                out.append(f"#{i} changed since the digest: approve it in the app")
            elif service.set_status(conn, i, "approved"):
                out.append(f"approved #{i} {row['name']} ({row['label']})")
            else:
                out.append(f"#{i} couldn't be approved")
        return out
    if verb == "skip":
        out = []
        for i in ids:
            row = _draft(conn, i)
            if row is None:
                out.append(f"no draft #{i}")
            elif service.set_status(conn, i, "skipped"):
                out.append(f"skipped #{i} {row['name']} ({row['label']})")
            else:
                out.append(f"#{i} is {row['status']}: not skipped")
        return out
    if verb == "done":
        out = []
        for i in ids:
            try:
                r = reminders.get(conn, i)
                n = reminders.mark_done(conn, [i])
                out.append(f"reminder {i} done ({r['name']})" if n else f"reminder {i} was already done")
            except UserError:
                out.append(f"no reminder {i}")
        return out
    if verb == "snooze":
        span = args[1] if len(args) > 1 else "1w"
        try:
            until = reminders.date_in(today, span)
            c = manage.get_contact(conn, ids[0])
            reminders.snooze(conn, ids[0], until)
            return [f"snoozed {c['name']} until {until}"]
        except UserError as exc:
            return [f"snooze {ids[0]}: {exc}"]
    if verb == "sent":
        out = []
        for i in ids:
            try:
                name = onetap._row(conn, i)["name"]
                onetap.mark_sent(conn, i, today)
                out.append(f"marked #{i} {name} sent on WhatsApp")
            except UserError as exc:
                out.append(str(exc))
        return out
    if verb in ("archive", "keep"):
        from . import tidy
        suggested = {r["contact_id"]: r["name"] for r in tidy.suggestions(conn)["archive"]}
        out = []
        for i in ids:
            if i not in suggested:
                out.append(f"#{i} isn't in this month's tidy-up: do it in the app")
            elif verb == "archive":
                tidy.archive(conn, i)
                out.append(f"archived #{i} {suggested[i]}")
            else:
                tidy.keep(conn, i, today)
                out.append(f"kept #{i} {suggested[i]}")
        return out
    if verb in ("called", "saw"):
        out = []
        for i in ids:
            try:
                kind = "call" if verb == "called" else "in-person"
                notes.add_touch(conn, i, today, kind)
                out.append(f"logged {'a call with' if kind == 'call' else 'seeing'} "
                           f"{manage.get_contact(conn, i)['name']}")
            except UserError:
                out.append(f"no contact #{i}")
        return out
    return [f"didn't understand “{verb}”"]


def check(conn, settings: Settings, *, today: date | None = None,
          now: datetime | None = None) -> list[str]:
    """Read new replies to recent digests and act on them. Returns what happened, one
    line per reply that had commands ([] if none). Needs Full Disk Access to read Messages."""
    if not settings.my_handle:
        return []
    now = now or datetime.now(UTC)
    today = today or date.today()
    digests = recent_digests(conn, now)
    if not digests:
        return []
    since = datetime.strptime(digests[0]["sent_at"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
    done_guids = {r[0] for r in conn.execute("SELECT message_guid FROM replies")}
    results = []
    for msg in chatdb.self_messages(settings, settings.my_handle, since):
        if msg["guid"] in done_guids:
            continue
        commands = parse(msg["text"])
        summary = "; ".join(f"{v} {' '.join(a)}" if v != "?" else "?" for v, a in commands) if commands else ""
        # Claim the message first, so a run started at the same time skips it.
        claimed = conn.execute(
            "INSERT OR IGNORE INTO replies (message_guid, received_at, command, result) VALUES (?, ?, ?, '')",
            (msg["guid"], msg["at"].strftime("%Y-%m-%d %H:%M:%S"), summary)).rowcount
        conn.commit()
        if not claimed:
            continue
        if not commands:
            conn.execute("UPDATE replies SET result = 'not a command' WHERE message_guid = ?", (msg["guid"],))
            conn.commit()
            continue
        # Only drafts in digests sent before this reply count.
        shown_before = [d for d in digests if d["sent_at"] <= msg["at"].strftime("%Y-%m-%d %H:%M:%S")]
        done = [phrase for verb, args in commands for phrase in _run(conn, verb, args, shown_before, today)]
        result = "; ".join(done)
        conn.execute("UPDATE replies SET result = ? WHERE message_guid = ?", (result, msg["guid"]))
        conn.commit()
        results.append(result)
    return results


def confirmation(results: list[str]) -> str:
    """The text sent back to you. Starts with "crm:" so it's never read as a command."""
    return "crm: " + "\n".join(results)


def recent(conn, limit: int = 20) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT received_at, command, result FROM replies WHERE command != '' "
        "ORDER BY received_at DESC LIMIT ?", (limit,))]


def help_line(has_drafts: bool) -> str:
    """How to reply, for the bottom of the digest."""
    parts = ["y 4 5 to approve", "skip 6", "y all"] if has_drafts else []
    return "Reply: " + " · ".join(parts + ["done 3 (reminder)", "snooze 4", "called 4"])
