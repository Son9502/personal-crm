"""Find Messages chats (mainly group chats) to add as contacts.

Two sources, joined on the chat's identifier ("chat123..." for groups):
- Messages itself (AppleScript): the chat ids that sending uses, and the names you gave
  your group chats. Needs permission for the app running crm to control Messages.
- Messages' database, read-only (needs Full Disk Access): who's in each chat and when
  it was last active. Only metadata is read: chat names, participants' handles, dates.
  Message text is never selected.
Either source alone still works, with less detail.
"""

from __future__ import annotations

import sqlite3
import subprocess
from datetime import date
from urllib.parse import quote

from .chatdb import _open, apple_time_to_iso, normalize_handle
from .config import Settings
from .errors import UserError

# One chat per line: id <tab> name. Built in AppleScript so names with commas stay intact.
_LIST_SCRIPT = """
tell application "Messages"
    set out to ""
    repeat with c in chats
        set n to name of c
        if n is missing value then set n to ""
        set out to out & (id of c) & tab & n & linefeed
    end repeat
    return out
end tell
"""

_CHATS_SQL = """
SELECT c.ROWID AS rowid, c.guid AS guid, c.chat_identifier AS identifier,
       c.display_name AS display_name,
       (SELECT MAX(m.date) FROM chat_message_join j JOIN message m ON m.ROWID = j.message_id
        WHERE j.chat_id = c.ROWID) AS last
FROM chat c
"""
_MEMBERS_SQL = """
SELECT chj.chat_id AS chat_id, h.id AS handle
FROM chat_handle_join chj JOIN handle h ON h.ROWID = chj.handle_id
"""


def _key(chat_id: str) -> str:
    """The part both sources share: "iMessage;+;chat123" and "any;+;chat123" -> "chat123"."""
    return chat_id.rsplit(";", 1)[-1]


def _from_messages() -> tuple[list[tuple[str, str]], str | None]:
    from . import demo
    if demo.active():     # made-up people only: never your real chats
        return [], "the demo doesn't look in Messages"
    try:
        result = subprocess.run(["osascript", "-e", _LIST_SCRIPT], capture_output=True,
                                text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [], f"couldn't ask Messages ({exc})"
    if result.returncode != 0:
        return [], ("couldn't ask Messages: allow the app running crm to control Messages "
                    "(System Settings > Privacy & Security > Automation)")
    rows = []
    for line in result.stdout.splitlines():
        if "\t" in line:
            chat_id, name = line.split("\t", 1)
            rows.append((chat_id.strip(), name.strip()))
    return rows, None


def _from_chatdb(settings: Settings) -> tuple[dict[str, dict], str | None]:
    try:
        src = _open(settings)
    except Exception as exc:
        return {}, f"no participants or dates ({exc}); needs Full Disk Access"
    try:
        src.row_factory = sqlite3.Row
        chats = src.execute(_CHATS_SQL).fetchall()
        members: dict[int, list[str]] = {}
        for r in src.execute(_MEMBERS_SQL):
            members.setdefault(r["chat_id"], []).append(r["handle"])
    except sqlite3.Error as exc:
        return {}, f"couldn't read Messages' database ({exc})"
    finally:
        src.close()
    out: dict[str, dict] = {}
    for c in chats:
        key = c["identifier"] or _key(c["guid"] or "")
        entry = out.setdefault(key, {"guid": c["guid"], "display_name": c["display_name"] or "",
                                     "handles": [], "last": None})
        entry["handles"] = sorted(set(entry["handles"]) | set(members.get(c["rowid"], [])))
        entry["last"] = max(filter(None, (entry["last"], c["last"])), default=None)
    return out, None


def since_months(today: date, months: int) -> date:
    """The first day of the month `months - 1` months ago: --months 1 is this month."""
    if not 1 <= months <= 120:
        raise UserError("Months must be between 1 and 120")
    index = today.year * 12 + today.month - 1 - (months - 1)
    return date(index // 12, index % 12 + 1, 1)


def find(conn, settings: Settings, *, name: str | None = None,
         include_direct: bool = False, numbers=(), since: date | None = None) -> dict:
    """Chats, most recently active first: id (for `crm contact add --group`), name, who's
    in it (your contacts' names where known), last activity, and the contact it already
    is. Filters, all optional and combined:
    - name: the chat's name, a member's name or number, or the id contains it (any case)
    - numbers: the chat includes every one of these phone numbers or emails (any format)
    - since: the chat had a message on or after this day (needs Messages' database)"""
    from_messages, messages_problem = _from_messages()
    details, db_problem = _from_chatdb(settings)

    from . import manage
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM contacts WHERE kind = 'person'")}
    people = {normalize_handle(h): names[i] for i, hs in manage.all_handles(conn).items() if i in names
              for h in reversed(hs)}     # by any of their numbers or emails (the main one wins a clash)
    groups = {_key(r["handle"]): (r["id"], r["name"])
              for r in conn.execute("SELECT id, handle, name FROM contacts WHERE kind = 'group'")}

    # Sending uses the ids Messages reports; fall back to the database's ids without it.
    listed = from_messages or [(d["guid"], d["display_name"]) for d in details.values() if d["guid"]]
    chats = []
    for chat_id, given_name in listed:
        key = _key(chat_id)
        is_group = ";+;" in chat_id or key.startswith("chat")
        if not is_group and not include_direct:
            continue
        d = details.get(key, {})
        handles = d.get("handles", []) if is_group else [key]
        members = [people.get(normalize_handle(h), h) for h in handles]
        title = given_name or d.get("display_name") or ""
        contact = groups.get(key)
        chats.append({
            "id": chat_id, "group": is_group, "handles": list(handles),
            "name": title or (", ".join(members[:4]) + ("…" if len(members) > 4 else "")
                              if members else "(unnamed chat)"),
            "named": bool(title), "members": members,
            "last": apple_time_to_iso(d.get("last")),
            "contact": {"id": contact[0], "name": contact[1]} if contact else None,
        })

    if name:
        needle = name.casefold()
        chats = [c for c in chats if needle in c["name"].casefold() or needle in c["id"].casefold()
                 or any(needle in m.casefold() for m in c["members"])
                 or any(needle in h.casefold() for h in c["handles"])]
    wanted = {normalize_handle(n) for n in numbers if n.strip()}
    if numbers and not wanted - {""}:
        raise UserError("Give a phone number or email to filter by")
    if wanted:
        chats = [c for c in chats if wanted <= {normalize_handle(h) for h in c["handles"]}]
    timeframe_problem = None
    if since:
        cutoff = since.isoformat()
        if not details:
            timeframe_problem = ("can't filter by date without Messages' database "
                                 "(needs Full Disk Access): nothing listed")
        chats = [c for c in chats if c["last"] and c["last"][:10] >= cutoff]
    chats.sort(key=lambda c: c["last"] or "", reverse=True)
    problems = [p for p in (messages_problem if not from_messages else None, db_problem,
                            timeframe_problem) if p]
    from . import demo
    if demo.active():     # it has no Messages at all: one line says so
        problems = [messages_problem] if messages_problem else []
    if not from_messages and details:
        problems.append("ids come from Messages' database; if sending to one fails, allow "
                        "Automation and run crm chats again")
    return {"chats": chats, "problems": problems}


# ---------- a group chat for a circle ----------

def start_link(addresses) -> str:
    """A link that opens Messages with a new message to all of these people filled in. Nothing
    is sent: you write the first message and press send, and that makes the group."""
    return "sms://open?addresses=" + ",".join(quote(normalize_handle(a), safe="+@") for a in addresses)


def for_circle(conn, settings: Settings, circle_id: int) -> dict:
    """Starting a group chat with a circle: who'd be in it (not archived, not you), the link
    that opens Messages with them filled in, and the group chats you already have with
    exactly them (any of each person's numbers or emails), to add or use instead. Carmen
    never makes the group itself: you send its first message in Messages."""
    from . import connections, manage
    circle = connections.get_circle(conn, circle_id)
    people = conn.execute(
        """SELECT c.id, c.name, c.handle FROM named_circle_members m JOIN contacts c ON c.id = m.contact_id
           WHERE m.circle_id = ? AND c.archived_at IS NULL AND c.is_me IS NOT 1
           ORDER BY c.name COLLATE NOCASE""", (circle_id,)).fetchall()
    if len(people) < 2:
        raise UserError(f"A group chat needs at least two people: {circle['name']} has {len(people)}")
    handles = manage.all_handles(conn)
    keys = [{normalize_handle(h) for h in handles.get(p["id"], [p["handle"]])} for p in people]

    def exactly_them(chat) -> bool:
        theirs = {normalize_handle(h) for h in chat["handles"]}
        return len(theirs) == len(people) and all(k & theirs for k in keys)

    found = find(conn, settings)
    return {
        "circle": {"id": circle["id"], "name": circle["name"]},
        "people": [{"id": p["id"], "name": p["name"], "handle": p["handle"]} for p in people],
        "link": start_link(p["handle"] for p in people),
        "chats": [c for c in found["chats"] if c["group"] and exactly_them(c)],
        "problems": found["problems"],
    }


# ---------- short ids ----------

SHORT = 6   # characters of the chat id shown by default


def short_ids(chat_ids) -> dict[str, str]:
    """Each id -> its shortest unique ending among these, at least SHORT characters:
    "iMessage;+;chat123456789" -> "…456789". Ids that are already short stay whole."""
    keys = {cid: _key(cid) for cid in chat_ids}
    out = {}
    for cid, key in keys.items():
        n = SHORT
        while n < len(key) and sum(1 for k in keys.values() if k.endswith(key[-n:])) > 1:
            n += 1
        out[cid] = key if n + 4 >= len(key) else "…" + key[-n:]   # short already: keep it
    return out


def _one(matches: list[dict], what: str) -> dict:
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise UserError(f"No group chat matches {what}: see crm chats")
    shown = short_ids([c["id"] for c in matches])
    listing = "; ".join(f"{c['name']} ({shown[c['id']]})" for c in matches[:5])
    more = f" and {len(matches) - 5} more" if len(matches) > 5 else ""
    raise UserError(f"{len(matches)} group chats match {what}: {listing}{more}. "
                    "Be more specific, or give the id")


def resolve_id(conn, settings: Settings, text: str) -> str:
    """A group chat's full id from what you typed: the full id as is (no lookup), or
    "chat123456789", or its last digits ("456789", at least 4 characters)."""
    text = text.strip().lstrip("…")
    if ";+;" in text:
        return text
    if len(text) < 4:
        raise UserError("Give at least the last 4 characters of the chat id")
    found = find(conn, settings)
    if not found["chats"] and found["problems"]:
        raise UserError(f"Couldn't look up chats: {found['problems'][0]}")
    needle = text.casefold()
    return _one([c for c in found["chats"] if c["group"] and _key(c["id"]).casefold().endswith(needle)],
                repr(text))["id"]


def by_name(conn, settings: Settings, text: str) -> dict:
    """The one group chat whose name or members match `text` (as crm chats --name does);
    an exact name match wins over partial ones."""
    found = find(conn, settings, name=text)
    groups = [c for c in found["chats"] if c["group"]]
    if not groups and found["problems"]:
        raise UserError(f"Couldn't look up chats: {found['problems'][0]}")
    exact = [c for c in groups if c["named"] and c["name"].casefold() == text.strip().casefold()]
    return _one(exact if len(exact) == 1 else groups, repr(text))
