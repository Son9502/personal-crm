"""Duplicate contacts: suggesting likely pairs, and merging two people into one.

Suggestions compare names (same name, words in another order, a typo, a nickname, an
initial for the last name) and birthdays (the same one makes a match likelier; two
different ones make it unlikely). Two people can't share a number or email already, so
it's names that give duplicates away. Pairs you mark "not the same person" stop showing.

Merging keeps one contact and moves everything from the other into it, then deletes the
other: every number and email, dates, notes, calls, reminders, tags, written messages
and message history. Where both have something (a birthday, a nickname), the one you keep
wins and the plan says what's dropped. Message counts are re-read afterwards from
Messages and WhatsApp with all the numbers together.
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from itertools import combinations

from . import manage, tags
from .chatdb import normalize_handle
from .errors import UserError

THRESHOLD = 0.8
_FIELDS = ("nickname", "first_name", "last_name", "service", "timezone", "every_days", "snoozed_until")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _norm(text: str | None) -> str:
    """'  José O'Brien-Smith ' -> 'jose obrien smith'."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()
    text = re.sub(r"['’`.]", "", text)
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def _people(conn) -> list[dict]:
    births = {r["contact_id"]: (r["month"], r["day"]) for r in conn.execute(
        "SELECT contact_id, month, day FROM occasions WHERE kind = 'birthday'")}
    out = []
    for r in conn.execute("SELECT * FROM contacts WHERE kind = 'person' AND is_me IS NOT 1 ORDER BY id"):
        words = _norm(r["name"]).split()
        first = _norm(r["first_name"]) or (words[0] if words else "")
        last = _norm(r["last_name"]) or (words[-1] if len(words) >= 2 else "")
        out.append({"id": r["id"], "name": r["name"], "norm": " ".join(words), "words": words,
                    "first": first, "last": last, "nick": _norm(r["nickname"]),
                    "birthday": births.get(r["id"])})
    return out


def _score(a: dict, b: dict) -> tuple[float, list[str]]:
    reasons: list[str] = []
    score = 0.0
    if a["norm"] and a["norm"] == b["norm"]:
        score, reasons = 1.0, ["same name"]
    elif len(a["words"]) > 1 and sorted(a["words"]) == sorted(b["words"]):
        score, reasons = 0.95, ["same name, words in another order"]
    elif a["first"] and a["first"] == b["first"] and a["last"] and b["last"] and \
            (a["last"][0] == b["last"][0]) and (len(a["last"]) == 1 or len(b["last"]) == 1):
        score, reasons = 0.85, ["same first name, and an initial for the last name"]
    elif (a["nick"] and a["nick"] in (b["first"], b["nick"])) or (b["nick"] and b["nick"] == a["first"]):
        same_last = bool(a["last"]) and a["last"] == b["last"]
        score = 0.9 if same_last or not (a["last"] and b["last"]) else 0.65
        reasons = ["a nickname matches the other's name"]
    else:
        ratio = SequenceMatcher(None, a["norm"], b["norm"]).ratio()
        if ratio >= 0.85 and min(len(a["norm"]), len(b["norm"])) >= 5:
            score, reasons = ratio, ["names nearly the same"]
        elif a["first"] and a["first"] == b["first"] and (not a["last"] or not b["last"]):
            score, reasons = 0.7, ["same first name, one has no last name"]
    if not score:
        return 0.0, []
    if a["birthday"] and b["birthday"]:
        if a["birthday"] == b["birthday"]:
            score, reasons = score + 0.15, [*reasons, "same birthday"]
        else:
            score -= 0.3   # different birthdays: probably two people
    return min(score, 1.0), reasons


def _summary(conn, contact_id: int) -> dict:
    c = manage.get_contact(conn, contact_id)
    count = lambda sql: conn.execute(sql, (contact_id,)).fetchone()[0]  # noqa: E731
    birthday = conn.execute("SELECT month, day, year FROM occasions WHERE contact_id = ? AND kind = 'birthday'",
                            (contact_id,)).fetchone()
    last = conn.execute("SELECT last_contact FROM (SELECT c.id, MAX(COALESCE(a.last_sent_at, ''), "
                        "COALESCE(a.last_received_at, ''), COALESCE(k.last_call_at, '')) AS last_contact "
                        "FROM contacts c LEFT JOIN all_stats a ON a.contact_id = c.id "
                        "LEFT JOIN call_stats k ON k.contact_id = c.id WHERE c.id = ?)", (contact_id,)).fetchone()
    return {
        "id": c["id"], "name": c["name"], "nickname": c["nickname"], "kind": c["kind"],
        "handles": [c["handle"], *manage.extra_handles(conn, contact_id)],
        "birthday": None if not birthday else (f"{birthday['year']:04d}-" if birthday["year"] else "")
        + f"{birthday['month']:02d}-{birthday['day']:02d}",
        "tags": tags.tags_by_contact(conn).get(contact_id, []),
        "occasions": count("SELECT COUNT(*) FROM occasions WHERE contact_id = ? AND source = 'direct'"),
        "messages": count("SELECT COUNT(*) FROM outbox WHERE contact_id = ?"),
        "notes": count("SELECT COUNT(*) FROM contact_notes WHERE contact_id = ?")
        + count("SELECT COUNT(*) FROM contact_touches WHERE contact_id = ?"),
        "reminders": count("SELECT COUNT(*) FROM reminders WHERE contact_id = ? AND done_at IS NULL"),
        "last_contact": (last[0] or None) if last else None,
        "created_at": c["created_at"],
    }


def _weight(s: dict) -> tuple:
    """Which of two to keep by default: more history, then in touch more recently, then older."""
    return (s["messages"] + s["notes"] + s["occasions"] + s["reminders"], s["last_contact"] or "",
            -s["id"])


def suggest(conn) -> list[dict]:
    """Likely duplicates, likeliest first: {a, b, score, reasons, keep}. `keep` is the id
    to keep by default (the one with more history)."""
    people = _people(conn)
    dismissed = {(r[0], r[1]) for r in conn.execute("SELECT a, b FROM not_duplicates")}
    blocks: dict[str, list[dict]] = {}   # only compare people who share something
    for p in people:
        keys = {f"w:{w[:3]}" for w in p["words"] if len(w) >= 2}
        if p["nick"]:
            keys.add(f"w:{p['nick'][:3]}")
        if p["birthday"]:
            keys.add(f"b:{p['birthday']}")
        for k in keys:
            blocks.setdefault(k, []).append(p)
    seen, found = set(), []
    for group in blocks.values():
        for a, b in combinations(group, 2):
            pair = (min(a["id"], b["id"]), max(a["id"], b["id"]))
            if pair in seen or pair in dismissed:
                continue
            seen.add(pair)
            score, reasons = _score(a, b)
            if score >= THRESHOLD:
                found.append((pair, score, reasons))
    out = []
    for (x, y), score, reasons in sorted(found, key=lambda f: (-f[1], f[0])):
        sx, sy = _summary(conn, x), _summary(conn, y)
        out.append({"a": sx, "b": sy, "score": round(score, 2), "reasons": reasons,
                    "keep": max((sx, sy), key=_weight)["id"]})
    return out


def not_duplicates(conn, a: int, b: int, *, undo: bool = False) -> None:
    """Stop suggesting this pair (undo: suggest it again)."""
    if a == b:
        raise UserError("That's the same contact twice")
    manage.get_contact(conn, a)
    manage.get_contact(conn, b)
    pair = (min(a, b), max(a, b))
    if undo:
        conn.execute("DELETE FROM not_duplicates WHERE a = ? AND b = ?", pair)
    else:
        conn.execute("INSERT OR IGNORE INTO not_duplicates (a, b) VALUES (?, ?)", pair)
    conn.commit()


# ---------- merging ----------

def _when(o) -> str:
    text = f"{_MONTHS[o['month'] - 1]} {o['day']}"
    return f"{text}, {o['year']}" if o["year"] else text


def _check(conn, keep_id: int, other_id: int):
    if keep_id == other_id:
        raise UserError("That's the same contact twice")
    keep, other = manage.get_contact(conn, keep_id), manage.get_contact(conn, other_id)
    if keep["kind"] != "person" or other["kind"] != "person":
        raise UserError("Only people can be merged, not group chats")
    return keep, other


def _occasion_plan(conn, keep_id: int, other_id: int):
    """[(other's occasion, keep's matching one or None)]."""
    mine = conn.execute("SELECT * FROM occasions WHERE contact_id = ?", (keep_id,)).fetchall()
    out = []
    for o in conn.execute("SELECT * FROM occasions WHERE contact_id = ? ORDER BY id", (other_id,)):
        match = next((m for m in mine if (m["holiday_id"] is not None and m["holiday_id"] == o["holiday_id"])
                      or (m["holiday_id"] is None and o["holiday_id"] is None
                          and m["kind"] == o["kind"] and m["label"] == o["label"])), None)
        out.append((o, match))
    return out


def _message_clash(conn, keep_id: int, msg) -> bool:
    return conn.execute("SELECT 1 FROM messages WHERE scope = 'personal' AND contact_id = ? AND holiday_id = ? "
                        "AND year IS ?", (keep_id, msg["holiday_id"], msg["year"])).fetchone() is not None


def plan(conn, keep_id: int, other_id: int) -> dict:
    """What merging `other` into `keep` would do, without doing it."""
    keep, other = _check(conn, keep_id, other_id)
    moves, kept = [], []
    o_name, k_name = other["name"], keep["name"]
    for f in _FIELDS:
        if other[f] is not None and keep[f] is None:
            moves.append(f"{f.replace('_', ' ')}: {other[f]}")
        elif other[f] is not None and keep[f] is not None and str(other[f]) != str(keep[f]) \
                and f not in ("service", "snoozed_until"):
            kept.append(f"{f.replace('_', ' ')}: keeping {keep[f]}, not {other[f]}")
    if other["notes"] and other["notes"] != keep["notes"]:
        moves.append("their notes (added after yours)" if keep["notes"] else "their notes")
    mine = {normalize_handle(h) for h in [keep["handle"], *manage.extra_handles(conn, keep_id)]}
    handles = [h for h in [other["handle"], *manage.extra_handles(conn, other_id)]
               if normalize_handle(h) not in mine]
    if handles:
        moves.append("numbers / emails: " + ", ".join(handles))
    for o, match in _occasion_plan(conn, keep_id, other_id):
        label = o["label"] if o["kind"] in ("holiday", "custom") else o["kind"]
        if match is None:
            if o["source"] == "direct":
                moves.append(f"{label}" + ("" if o["holiday_id"] else f" ({_when(o)})"))
        elif o["holiday_id"] is None and (o["month"], o["day"]) != (match["month"], match["day"]):
            kept.append(f"{label}: keeping {_when(match)}, not {_when(o)}")
        elif o["holiday_id"] is None and o["year"] and not match["year"]:
            moves.append(f"the year for their {label} ({o['year']})")
    count = lambda sql: conn.execute(sql, (other_id,)).fetchone()[0]  # noqa: E731
    for n, what in ((count("SELECT COUNT(*) FROM outbox WHERE contact_id = ?"), "message(s), sent and waiting"),
                    (count("SELECT COUNT(*) FROM contact_notes WHERE contact_id = ?"), "note(s)"),
                    (count("SELECT COUNT(*) FROM contact_touches WHERE contact_id = ?"), "call(s) and catch-up(s)"),
                    (count("SELECT COUNT(*) FROM reminders WHERE contact_id = ?"), "reminder(s)"),
                    (count("SELECT COUNT(*) FROM gift_ideas WHERE contact_id = ?"), "gift idea(s)"),
                    (count("SELECT COUNT(*) FROM relations WHERE contact_id = ?"), "family link(s)"),
                    (count("SELECT COUNT(*) FROM event_people WHERE contact_id = ?"), "event(s)"),
                    (count("SELECT COUNT(*) FROM connections WHERE ? IN (a_id, b_id)"), "connection(s)"),
                    (count("SELECT COUNT(*) FROM named_circle_members WHERE contact_id = ?"), "circle(s)")):
        if n:
            moves.append(f"{n} {what}")
    photos = {r["id"]: r["photo_id"] for r in conn.execute(
        "SELECT id, photo_id FROM contacts WHERE id IN (?, ?)", (keep_id, other_id))}
    if photos.get(other_id) and not photos.get(keep_id):
        moves.append("their photo")
    new_tags = sorted(set(tags.tags_by_contact(conn).get(other_id, []))
                      - set(tags.tags_by_contact(conn).get(keep_id, [])))
    if new_tags:
        moves.append("tags: " + ", ".join(new_tags))
    for m in conn.execute("SELECT m.*, h.name AS holiday FROM messages m JOIN holidays h ON h.id = m.holiday_id "
                          "WHERE m.scope = 'personal' AND m.contact_id = ?", (other_id,)):
        year = f" {m['year']}" if m["year"] else ""
        if _message_clash(conn, keep_id, m):
            kept.append(f"their personal {m['holiday']}{year} message is dropped: {k_name} already has one")
        else:
            moves.append(f"their personal {m['holiday']}{year} message")
    excluded = [r[0] for r in conn.execute(
        "SELECT h.name FROM holiday_exclusions e JOIN holidays h ON h.id = e.holiday_id WHERE e.contact_id = ?",
        (other_id,))]
    if excluded:
        kept.append(f"{o_name} was left out of {', '.join(excluded)}; {k_name}'s holidays stay as they are")
    return {"keep": _summary(conn, keep_id), "other": _summary(conn, other_id),
            "moves": moves, "kept": kept}


def merge(conn, keep_id: int, other_id: int) -> dict:
    """Move everything from `other` into `keep`, then delete `other`. All or nothing.
    Returns the plan that was carried out. Re-read message counts afterwards
    (service.refresh_messages) so the numbers that moved are counted."""
    done = plan(conn, keep_id, other_id)
    keep, other = _check(conn, keep_id, other_id)
    try:
        _merge(conn, keep, other)
    except Exception:
        conn.rollback()
        raise
    conn.commit()
    return done


def _merge(conn, keep, other) -> None:
    k, o = keep["id"], other["id"]
    updates = {f: other[f] for f in _FIELDS if other[f] is not None and keep[f] is None}
    if other["notes"] and other["notes"] != keep["notes"]:
        updates["notes"] = f"{keep['notes']}\n\n{other['notes']}" if keep["notes"] else other["notes"]
    if other["wants_personal"]:
        updates["wants_personal"] = 1
    if updates:
        conn.execute(f"UPDATE contacts SET {', '.join(f'{c} = ?' for c in updates)} WHERE id = ?",
                     (*updates.values(), k))

    # dates: move theirs, or keep yours (adding a missing year) and point their messages at yours
    for occ, match in _occasion_plan(conn, k, o):
        if match is None:
            conn.execute("UPDATE occasions SET contact_id = ? WHERE id = ?", (k, occ["id"]))
            continue
        if occ["holiday_id"] is None and occ["year"] and not match["year"] \
                and (occ["month"], occ["day"]) == (match["month"], match["day"]):
            conn.execute("UPDATE occasions SET year = ? WHERE id = ?", (occ["year"], match["id"]))
        for x in conn.execute("SELECT id, send_on, status FROM outbox WHERE occasion_id = ?", (occ["id"],)).fetchall():
            clash = conn.execute("SELECT 1 FROM outbox WHERE occasion_id = ? AND send_on = ?",
                                 (match["id"], x["send_on"])).fetchone()
            if clash:   # you already have a message for that day: keep theirs only as history
                conn.execute("""UPDATE outbox SET occasion_id = NULL, label = ?,
                                  status = CASE WHEN status IN ('draft', 'approved', 'failed') THEN 'skipped'
                                                ELSE status END,
                                  updated_at = datetime('now') WHERE id = ?""", (occ["label"], x["id"]))
            else:
                conn.execute("UPDATE outbox SET occasion_id = ? WHERE id = ?", (match["id"], x["id"]))
        conn.execute("DELETE FROM occasions WHERE id = ?", (occ["id"],))

    # family: their links become yours, unless you already have that person (or it's you)
    for r in conn.execute("SELECT * FROM relations WHERE contact_id = ? OR other_id = ?", (o, o)).fetchall():
        mine_side = r["contact_id"] == o
        partner = r["other_id"] if mine_side else r["contact_id"]
        if partner == k or (partner is not None and conn.execute(
                "SELECT 1 FROM relations WHERE contact_id = ? AND other_id = ?",
                (k, partner) if mine_side else (partner, k)).fetchone()):
            conn.execute("DELETE FROM relations WHERE id = ?", (r["id"],))
        elif mine_side:
            conn.execute("UPDATE relations SET contact_id = ? WHERE id = ?", (k, r["id"]))
        else:
            conn.execute("UPDATE relations SET other_id = ? WHERE id = ?", (k, r["id"]))
    for table in ("outbox", "contact_notes", "contact_touches", "reminders", "gift_ideas"):
        conn.execute(f"UPDATE {table} SET contact_id = ? WHERE contact_id = ?", (k, o))
    # events: theirs become yours; at one you were both at, "met here" if either was
    conn.execute("""UPDATE event_people SET met = 1 WHERE contact_id = ? AND event_id IN
                    (SELECT event_id FROM event_people WHERE contact_id = ? AND met = 1)""", (k, o))
    conn.execute("UPDATE OR IGNORE event_people SET contact_id = ? WHERE contact_id = ?", (k, o))
    conn.execute("DELETE FROM event_people WHERE contact_id = ?", (o,))
    # connections: theirs become yours (one with you, or a pair you have already, is dropped)
    for table, cols in (("connections", "kind, note, created_at"), ("connection_dismissals", None)):
        for r in conn.execute(f"SELECT * FROM {table} WHERE a_id = ? OR b_id = ?", (o, o)).fetchall():
            peer = r["b_id"] if r["a_id"] == o else r["a_id"]
            conn.execute(f"DELETE FROM {table} WHERE a_id = ? AND b_id = ?", (r["a_id"], r["b_id"]))
            if peer != k:
                lo, hi = sorted((k, peer))
                if cols:
                    conn.execute(f"INSERT OR IGNORE INTO {table} (a_id, b_id, {cols}) VALUES (?, ?, ?, ?, ?)",
                                 (lo, hi, r["kind"], r["note"], r["created_at"]))
                else:
                    conn.execute(f"INSERT OR IGNORE INTO {table} (a_id, b_id) VALUES (?, ?)", (lo, hi))
    # named circles: theirs become yours
    conn.execute("INSERT OR IGNORE INTO named_circle_members (circle_id, contact_id, added_at) "
                 "SELECT circle_id, ?, added_at FROM named_circle_members WHERE contact_id = ?", (k, o))
    conn.execute("DELETE FROM named_circle_members WHERE contact_id = ?", (o,))
    # their photo comes over if the one kept has none (else it's pruned with the rest)
    conn.execute("""UPDATE contacts SET photo_id = theirs.photo_id, photo_source = theirs.photo_source
                    FROM (SELECT photo_id, photo_source FROM contacts WHERE id = ?) AS theirs
                    WHERE contacts.id = ? AND contacts.photo_id IS NULL""", (o, k))
    # who you met through them is now through you-kept; yours stays, else theirs comes over
    conn.execute("UPDATE contacts SET met_through = ? WHERE met_through = ? AND id != ?", (k, o, k))
    conn.execute("UPDATE contacts SET met_through = NULL, met_note = NULL, met_event_id = NULL "
                 "WHERE id = ? AND met_through IN (?, ?)", (k, o, k))
    conn.execute("""UPDATE contacts SET met_through = theirs.met_through, met_note = theirs.met_note,
                           met_event_id = theirs.met_event_id
                    FROM (SELECT met_through, met_note, met_event_id FROM contacts WHERE id = ?) AS theirs
                    WHERE contacts.id = ? AND contacts.met_through IS NULL
                      AND theirs.met_through IS NOT NULL AND theirs.met_through != ?""", (o, k, k))
    # where and when you met: each comes over if the one kept doesn't know it
    conn.execute("""UPDATE contacts SET met_place = COALESCE(contacts.met_place, theirs.met_place),
                           met_on = COALESCE(contacts.met_on, theirs.met_on)
                    FROM (SELECT met_place, met_on FROM contacts WHERE id = ?) AS theirs
                    WHERE contacts.id = ?""", (o, k))
    for m in conn.execute("SELECT * FROM messages WHERE scope = 'personal' AND contact_id = ?", (o,)).fetchall():
        if _message_clash(conn, k, m):
            conn.execute("DELETE FROM messages WHERE id = ?", (m["id"],))
        else:
            conn.execute("UPDATE messages SET contact_id = ? WHERE id = ?", (k, m["id"]))
    conn.execute("INSERT OR IGNORE INTO contact_tags (contact_id, tag_id) "
                 "SELECT ?, tag_id FROM contact_tags WHERE contact_id = ?", (k, o))
    conn.execute("INSERT OR IGNORE INTO tag_choices (contact_id, holiday_id, tag_id) "
                 "SELECT ?, holiday_id, tag_id FROM tag_choices WHERE contact_id = ?", (k, o))

    mine = {normalize_handle(h) for h in [keep["handle"], *manage.extra_handles(conn, k)]}
    moving = []
    for h in [other["handle"], *manage.extra_handles(conn, o)]:
        if normalize_handle(h) not in mine:
            mine.add(normalize_handle(h))
            moving.append(h)
    # names of numbers and emails: theirs move to yours, yours win where both named one
    conn.execute("UPDATE OR IGNORE handle_labels SET contact_id = ? WHERE contact_id = ?", (k, o))
    conn.execute("DELETE FROM contacts WHERE id = ?", (o,))   # their counts and stats go with it
    conn.executemany("INSERT INTO contact_handles (contact_id, handle) VALUES (?, ?)",
                     [(k, h) for h in moving])
    tags.sync(conn)
    from . import family
    family.sync(conn)
