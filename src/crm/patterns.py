"""Conversation patterns per contact, from Messages metadata only (never text):

- who starts conversations: a conversation starts after CONVERSATION_GAP of quiet
- how quickly replies come back, each way: the time from one side's last message to the
  other side's next one, within a conversation (median)
- when you talk: messages by hour of day and by weekday (local time)
- what kinds of messages: photos, videos, voice notes, links, reactions, stickers / app
  messages, files and plain text, sent and received
- balance: messages sent and received

Computed by chatdb.sync_patterns over the last PATTERN_DAYS days and stored per contact as
totals only. Group chats get everything except reply speed (one person vs a whole group
isn't a reply), plus each member's share: who's in it, how many conversations each one
started and how many messages each sent. A group's numbers come only from that group and
a person's only from your one-to-one chats with them; they're never added together.
"""

from __future__ import annotations

import json
from datetime import datetime
from statistics import median

PATTERN_DAYS = 365
CONVERSATION_GAP = 12 * 3600     # seconds of quiet before a new conversation starts
MIN_CONVERSATIONS = 3            # fewer than this: too few to say who usually starts
KINDS = ("text", "photo", "video", "voice", "link", "reaction", "sticker", "app", "file")
PERIODS = (("night", range(0, 5)), ("morning", range(5, 12)), ("afternoon", range(12, 17)),
           ("evening", range(17, 22)), ("night", range(22, 24)))


def compute(messages, *, group: bool = False, members=()) -> dict:
    """messages: (unix seconds, from_me, kind[, sender handle]) sorted by time. members:
    a group chat's current members' handles. Returns the totals."""
    kinds = {k: [0, 0] for k in KINDS}
    hours, weekdays = [0] * 24, [0] * 7
    starts = [0, 0]                    # [mine, theirs]
    replies: list[list[float]] = [[], []]   # [my reply times, their reply times], seconds
    by_member: dict[str, dict] = {}    # normalized handle -> {handle, starts, messages, current}

    def member(handle: str | None) -> dict:
        from .chatdb import normalize_handle
        key = normalize_handle(handle) if handle else ""
        return by_member.setdefault(key, {"handle": handle or "unknown", "starts": 0,
                                          "messages": 0, "current": False})

    if group:
        for h in members:
            member(h)["current"] = True
    prev = None                        # (time, from_me) of the previous non-reaction message
    for when, from_me, kind, *rest in messages:
        sender = rest[0] if rest else None
        kinds.setdefault(kind, [0, 0])[0 if from_me else 1] += 1
        if group and not from_me:
            member(sender)["messages"] += 1
        if kind == "reaction":         # a tapback isn't a start or a reply
            continue
        local = datetime.fromtimestamp(when)
        hours[local.hour] += 1
        weekdays[local.weekday()] += 1
        if prev is None or when - prev[0] >= CONVERSATION_GAP:
            starts[0 if from_me else 1] += 1
            if group and not from_me:
                member(sender)["starts"] += 1
        elif from_me != prev[1] and not group:
            replies[0 if from_me else 1].append(when - prev[0])
        prev = (when, from_me)
    sent = sum(v[0] for v in kinds.values())
    received = sum(v[1] for v in kinds.values())
    out = {
        "sent": sent, "received": received,
        "starts": {"you": starts[0], "them": starts[1]},
        "reply_minutes": {
            "you": round(median(replies[0]) / 60, 1) if replies[0] and not group else None,
            "them": round(median(replies[1]) / 60, 1) if replies[1] and not group else None,
        },
        "hours": hours, "weekdays": weekdays,
        "kinds": {k: {"sent": s, "received": r} for k, (s, r) in kinds.items()},
        "group": group,
    }
    if group:  # most conversations started first, then most messages
        out["members"] = sorted(({"key": k, **v} for k, v in by_member.items()),
                                key=lambda m: (-m["starts"], -m["messages"], m["handle"]))
    return out


def member_rows(conn, p: dict | None) -> list[dict]:
    """A group's members with the contact each one is (if any), looked up now so people
    added since the last sync are linked: [{handle, contact, starts, messages, current}]."""
    if not p or not p.get("group"):
        return []
    from .chatdb import normalize_handle
    from .manage import all_handles
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM contacts")}
    known = {normalize_handle(h): cid for cid, hs in all_handles(conn).items() for h in hs}
    return [{**{k: m[k] for k in ("handle", "starts", "messages", "current")},
             "contact": ({"id": known[m["key"]], "name": names[known[m["key"]]]}
                         if m["key"] in known else None)}
            for m in p.get("members", [])]


def load(conn, contact_id: int) -> dict | None:
    row = conn.execute("SELECT since, computed_at, data FROM contact_patterns WHERE contact_id = ?",
                       (contact_id,)).fetchone()
    if row is None:
        return None
    return {**json.loads(row["data"]), "since": row["since"], "computed_at": row["computed_at"]}


def load_all(conn) -> dict[int, dict]:
    return {r["contact_id"]: json.loads(r["data"])
            for r in conn.execute("SELECT contact_id, data FROM contact_patterns")}


# ---------- reading the numbers ----------

def start_share(p: dict | None) -> int | None:
    """Percent of conversations you started, or None with too few to tell."""
    if not p:
        return None
    total = p["starts"]["you"] + p["starts"]["them"]
    return round(100 * p["starts"]["you"] / total) if total >= MIN_CONVERSATIONS else None


def duration(minutes: float | None) -> str:
    if minutes is None:
        return "–"
    if minutes < 1:
        return "under a minute"
    if minutes < 60:
        return f"about {round(minutes)} min"
    hours = minutes / 60
    if hours < 24:
        return f"about {round(hours)} h" if hours >= 1.5 else "about an hour"
    return f"about {round(hours / 24)} day(s)"


def busiest_period(p: dict) -> str | None:
    totals: dict[str, int] = {}
    for name, hours in PERIODS:
        totals[name] = totals.get(name, 0) + sum(p["hours"][h] for h in hours)
    if not sum(totals.values()):
        return None
    return max(totals, key=totals.get)


def weekend_share(p: dict) -> int | None:
    total = sum(p["weekdays"])
    return round(100 * (p["weekdays"][5] + p["weekdays"][6]) / total) if total else None


def top_kinds(p: dict, n: int = 2) -> list[str]:
    ranked = sorted(((v["sent"] + v["received"], k) for k, v in p["kinds"].items()), reverse=True)
    return [k for count, k in ranked[:n] if count]


_KIND_WORDS = {"text": "texts", "photo": "photos", "video": "videos", "voice": "voice notes",
               "link": "links", "reaction": "reactions", "sticker": "stickers",
               "app": "app messages", "file": "files"}


def describe(name: str, p: dict | None, members: list[dict] | None = None) -> str:
    """A plain summary from the numbers, e.g. 'You start most conversations with Bo (85%,
    17 of 20). Bo usually replies in about 20 min; you in about 2 h. Mostly evenings,
    30% at weekends. Mostly texts and links. You send 1.4× as many messages as you get.'"""
    if not p or not (p["sent"] or p["received"]):
        return f"No messages with {name} in the last year."
    parts = []
    share = start_share(p)
    starts = p["starts"]
    total = starts["you"] + starts["them"]
    if share is None:
        parts.append(f"Too few conversations to say who usually starts ({total}).")
    elif share >= 65:
        parts.append(f"You start most conversations with {name} ({share}%, {starts['you']} of {total}).")
    elif share <= 35:
        who = "They" if p["group"] else name
        parts.append(f"{who} start{'' if p['group'] else 's'} most conversations ({100 - share}%, "
                     f"{starts['them']} of {total}).")
    else:
        parts.append(f"You and {name} start conversations about equally ({share}% you).")
    top = next((m for m in members or [] if m["starts"]), None)
    if p["group"] and top and share is not None:
        who = top["contact"]["name"] if top["contact"] else top["handle"]
        parts.append(f"Of the others, {who} starts most often ({top['starts']} of {total}).")
    r = p["reply_minutes"]
    if r["them"] is not None or r["you"] is not None:
        bits = []
        if r["them"] is not None:
            bits.append(f"{name} usually replies in {duration(r['them'])}")
        if r["you"] is not None:
            bits.append(f"you in {duration(r['you'])}" if bits else f"you usually reply in {duration(r['you'])}")
        parts.append("; ".join(bits).capitalize() + ".")
    period, weekend = busiest_period(p), weekend_share(p)
    if period:
        parts.append(f"Mostly {'at night' if period == 'night' else period + 's'}, "
                     f"{weekend}% at weekends.")
    kinds = top_kinds(p)
    if kinds:
        parts.append("Mostly " + " and ".join(_KIND_WORDS[k] for k in kinds) + ".")
    sent, received = p["sent"], p["received"]
    if sent and received:
        ratio = sent / received
        if ratio >= 1.5:
            parts.append(f"You send {ratio:.1f}× as many messages as you get.")
        elif ratio <= 1 / 1.5:
            parts.append(f"You get {1 / ratio:.1f}× as many messages as you send.")
        else:
            parts.append("Sent and received are about even.")
    elif sent:
        parts.append("You've sent messages but had none back.")
    return " ".join(parts)


def describe_with_llm(first_name: str, p: dict, settings) -> str | None:
    """Ask the local Ollama model for a warmer one- or two-sentence summary of the same
    numbers. It's given only these numbers and a first name, never message text, and
    only on this Mac (drafts.llm_problem). None if it's off or doesn't answer."""
    import urllib.request

    from .drafts import llm_problem
    if not settings.ollama_model or llm_problem(settings):
        return None
    facts = describe(first_name, p)
    prompt = (
        "Here are facts about how I text a friend (counts only, no message content). "
        "Summarise them in one or two warm, plain sentences for me, without judging "
        "anyone and without adding facts. Return only the summary.\n"
        f"Friend's first name: {first_name}\nFacts: {facts}"
    )
    req = urllib.request.Request(
        f"{settings.ollama_url}/api/generate",
        data=json.dumps({"model": settings.ollama_model, "prompt": prompt, "stream": False}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())["response"].strip().strip('"') or None
    except Exception:
        return None
