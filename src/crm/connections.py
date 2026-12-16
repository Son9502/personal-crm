"""Connections: who you met through whom, and who knows whom, for the connections graph.

- Met through: someone introduced you to them (another contact), with where or when
  ("2021, Jo's birthday") and optionally the event. One per person; no loops.
- Links: two people who know each other: family, friends, close friends, work,
  acquaintances or other, with a note.
  One per pair. You can be one of the two ("you and Sam: friends, best friends").
  Partners, parents and children linked under Family count as family links too, yours
  included (they're shown, not copied).
- Named circles: groups you make and name yourself ("Uni friends"), with whoever you put
  in them. Their people show on the graph even with no link yet.
- Suggestions: two people in the same group chat (from its members, never its messages),
  at the same small event, or with the same (not too big) tag, not linked yet. "Not related" hides a pair for good.

You are the middle of the graph: nobody introduces you, and people you haven't linked to
yourself or met through someone hang off you with a faint line. Group chats and events
aren't linked; they show as their own nodes, joined to their people. All of it stays in
this database: never in texts, the digest, the menu bar or exports.
"""

from __future__ import annotations

import re
from datetime import date

from . import family, manage, patterns, tags
from .errors import UserError

KINDS = ("family", "friends", "close", "work", "acquaintances", "other")
WORDS = {"family": "family", "friends": "friends", "close": "close friends", "work": "work together",
         "acquaintances": "acquaintances", "other": "know each other"}
EVENT_LIMIT = 15          # bigger events don't suggest everyone to everyone
TAG_LIMIT = 25            # nor do big tags ("Friends" on 100 people)
# A tag's name hints how its people know each other ("Coworkers": work); otherwise friends.
_TAG_HINTS = (("work", ("work", "colleague", "office", "team", "job")), ("family", ("family", "cousin", "relative")),
              ("close", ("close", "best", "bff")))


def _person(conn, contact_id: int, *, me_ok: bool = False):
    c = manage.get_contact(conn, contact_id)
    if c["kind"] != "person":
        raise UserError("Connections are for people, not group chats")
    if c["is_me"] and not me_ok:
        raise UserError("That's you: nobody introduces you to yourself")
    return c


def _note(text: str | None) -> str | None:
    note = " ".join((text or "").split())
    if len(note) > 200:
        raise UserError("Keep the note under 200 characters")
    return note or None


def _pair(a: int, b: int) -> tuple[int, int]:
    if a == b:
        raise UserError("Pick two different people")
    return (a, b) if a < b else (b, a)


# ---------- met through ----------

def set_met_through(conn, contact_id: int, through_id: int | None, *, note: str | None = None,
                    event_id: int | None = None) -> None:
    """You met contact_id through through_id (None: clears it). No loops: Jo can't have
    met you through Sam if Sam met you through Jo, however far back."""
    _person(conn, contact_id)
    if through_id is None:
        conn.execute("UPDATE contacts SET met_through = NULL, met_note = NULL, met_event_id = NULL WHERE id = ?",
                     (contact_id,))
        conn.commit()
        return
    _check_through(conn, contact_id, through_id)
    _check_event(conn, event_id)
    conn.execute("UPDATE contacts SET met_through = ?, met_note = ?, met_event_id = ? WHERE id = ?",
                 (through_id, _note(note), event_id, contact_id))
    conn.commit()


def _check_through(conn, contact_id: int, through_id: int) -> None:
    _person(conn, through_id)
    if through_id == contact_id:
        raise UserError("Someone can't introduce you to themselves")
    seen, at = set(), through_id
    while at is not None and at not in seen:
        if at == contact_id:
            raise UserError("That would go round in a circle: they met you through this person already")
        seen.add(at)
        row = conn.execute("SELECT met_through FROM contacts WHERE id = ?", (at,)).fetchone()
        at = row[0] if row else None


def _check_event(conn, event_id: int | None) -> None:
    if event_id is not None and not conn.execute("SELECT 1 FROM events WHERE id = ?", (event_id,)).fetchone():
        raise UserError(f"No event #{event_id}")


# ---------- how you met ----------

_WHEN = re.compile(r"^(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?$")


def parse_met_on(text: str | None, today: date) -> str | None:
    """When you met, as precise as you remember: "2019", "2019-06" or "2019-06-14" (also
    "2019-6-4"). Not in the future, not before 1900."""
    text = (text or "").strip()
    if not text:
        return None
    m = _WHEN.match(text)
    if not m:
        raise UserError("When you met: a year (2019), a month (2019-06) or a day (2019-06-14)")
    y, mo, d = int(m[1]), m[2] and int(m[2]), m[3] and int(m[3])
    try:
        first = date(y, mo or 1, d or 1)
    except ValueError:
        raise UserError(f"{text} isn't a real date") from None
    if y < 1900 or first > today:
        raise UserError("When you met can't be in the future" if first > today else "That's too long ago")
    return f"{y:04d}" + (f"-{mo:02d}" if mo else "") + (f"-{d:02d}" if d else "")


def how_met(conn, contact_id: int) -> dict | None:
    """Where, when and through whom you met them: {place, on ("2019", "2019-06" or a day),
    note, through: {id, name} | None, event: {id, name, day, place} | None}; None if nothing's
    known."""
    c = manage.get_contact(conn, contact_id)
    if not any(c[k] for k in ("met_place", "met_on", "met_through", "met_note", "met_event_id")):
        return None
    through = None
    if c["met_through"]:
        r = conn.execute("SELECT id, name, is_me FROM contacts WHERE id = ?", (c["met_through"],)).fetchone()
        through = {"id": r["id"], "name": "You" if r["is_me"] else r["name"]} if r else None
    event = None
    if c["met_event_id"]:
        e = conn.execute("SELECT id, name, day, place FROM events WHERE id = ?", (c["met_event_id"],)).fetchone()
        event = dict(e) if e else None
    return {"place": c["met_place"], "on": c["met_on"], "note": c["met_note"], "through": through, "event": event}


def set_how_met(conn, contact_id: int, today: date, *, place: str | None = None, on: str | None = None,
                through_id: int | None = None, note: str | None = None, event_id: int | None = None) -> None:
    """Everything about how you met them at once (None or blank clears that part; all of them
    clears it all). Who introduced you follows the same rules as set_met_through."""
    _person(conn, contact_id)
    if through_id is not None:
        _check_through(conn, contact_id, through_id)
    _check_event(conn, event_id)
    where = _note(place)
    if where and len(where) > 120:
        raise UserError("Keep where you met under 120 characters")
    conn.execute("""UPDATE contacts SET met_place = ?, met_on = ?, met_through = ?, met_note = ?, met_event_id = ?
                    WHERE id = ?""",
                 (where, parse_met_on(on, today), through_id, _note(note), event_id, contact_id))
    conn.commit()


def make_met_event(conn, contact_id: int, today: date, name: str, description: str | None = None,
                   others=()) -> int:
    """Turn how you met into an event you name ("Georgia Tech orientation"), with a
    description if you like: on that day, at that place, with them marked "met there", and
    whoever introduced you and `others` (who else was there) on it too. Never you. Linked as
    where you met. Needs the whole date, and no event linked yet. Returns the event's id."""
    from . import events
    c = _person(conn, contact_id)
    if c["met_event_id"]:
        raise UserError("How you met is already linked to an event")
    on = c["met_on"] or ""
    if len(on) != 10:
        raise UserError("Add the day you met (e.g. 2019-06-14) to make it an event")
    if not (name or "").strip():
        raise UserError("Give the event a name")
    me = manage.me_id(conn)
    people = [contact_id]
    if c["met_through"]:
        t = conn.execute("SELECT kind FROM contacts WHERE id = ?", (c["met_through"],)).fetchone()
        if t and t["kind"] == "person":
            people.append(c["met_through"])
    people += [int(i) for i in others]
    people = [i for i in dict.fromkeys(people) if i != me]
    eid = events.add(conn, name, on, today, place=c["met_place"], notes_text=description,
                     people=people, met=[contact_id])
    conn.execute("UPDATE contacts SET met_event_id = ? WHERE id = ?", (eid, contact_id))
    conn.commit()
    return eid


# ---------- links ----------

def link(conn, a: int, b: int, kind: str = "friends", note: str | None = None) -> int:
    """a and b know each other (a link already there takes the new kind and note). Either
    can be you. Returns its id."""
    if kind not in KINDS:
        raise UserError(f"How they know each other: {', '.join(KINDS)}")
    lo, hi = _pair(a, b)
    _person(conn, lo, me_ok=True)
    _person(conn, hi, me_ok=True)
    conn.execute("""INSERT INTO connections (a_id, b_id, kind, note) VALUES (?, ?, ?, ?)
                    ON CONFLICT (a_id, b_id) DO UPDATE SET kind = excluded.kind, note = excluded.note""",
                 (lo, hi, kind, _note(note)))
    conn.execute("DELETE FROM connection_dismissals WHERE a_id = ? AND b_id = ?", (lo, hi))
    conn.commit()
    return conn.execute("SELECT id FROM connections WHERE a_id = ? AND b_id = ?", (lo, hi)).fetchone()[0]


def get(conn, link_id: int):
    row = conn.execute("SELECT * FROM connections WHERE id = ?", (link_id,)).fetchone()
    if row is None:
        raise UserError(f"No connection #{link_id}")
    return row


def edit(conn, link_id: int, *, kind: str | None = None, note: str | None = None) -> None:
    get(conn, link_id)
    if kind is None and note is None:
        raise UserError("Nothing to change")
    if kind is not None:
        if kind not in KINDS:
            raise UserError(f"How they know each other: {', '.join(KINDS)}")
        conn.execute("UPDATE connections SET kind = ? WHERE id = ?", (kind, link_id))
    if note is not None:
        conn.execute("UPDATE connections SET note = ? WHERE id = ?", (_note(note), link_id))
    conn.commit()


def unlink(conn, link_id: int) -> None:
    get(conn, link_id)
    conn.execute("DELETE FROM connections WHERE id = ?", (link_id,))
    conn.commit()


def dismiss(conn, a: int, b: int) -> None:
    """"Not related": this pair isn't suggested again."""
    lo, hi = _pair(a, b)
    manage.get_contact(conn, lo)
    manage.get_contact(conn, hi)
    conn.execute("INSERT OR IGNORE INTO connection_dismissals (a_id, b_id) VALUES (?, ?)", (lo, hi))
    conn.commit()


# ---------- named circles ----------

def _circle_name(conn, name: str, circle_id: int | None = None) -> str:
    name = " ".join((name or "").split())
    if not name:
        raise UserError("Give the circle a name")
    if len(name) > 60:
        raise UserError("Keep the name under 60 characters")
    clash = conn.execute("SELECT id FROM named_circles WHERE name = ? AND id IS NOT ?", (name, circle_id)).fetchone()
    if clash:
        raise UserError(f"There's a circle called {name!r} already")
    return name


def get_circle(conn, circle_id: int):
    row = conn.execute("SELECT * FROM named_circles WHERE id = ?", (circle_id,)).fetchone()
    if row is None:
        raise UserError(f"No circle #{circle_id}")
    return row


def _members_ok(conn, contact_ids) -> list[int]:
    ids = list(dict.fromkeys(contact_ids))
    for i in ids:
        c = manage.get_contact(conn, i)
        if c["kind"] != "person":
            raise UserError("Circles are for people, not group chats")
        if c["is_me"]:
            raise UserError("That's you: you're in all your circles already")
    return ids


def new_circle(conn, name: str, contact_ids=()) -> int:
    """A circle you name yourself ("Uni friends"), with whoever's in it."""
    name = _circle_name(conn, name)
    ids = _members_ok(conn, contact_ids)
    circle_id = conn.execute("INSERT INTO named_circles (name) VALUES (?)", (name,)).lastrowid
    conn.executemany("INSERT INTO named_circle_members (circle_id, contact_id) VALUES (?, ?)",
                     [(circle_id, i) for i in ids])
    conn.commit()
    return circle_id


def rename_circle(conn, circle_id: int, name: str) -> None:
    get_circle(conn, circle_id)
    conn.execute("UPDATE named_circles SET name = ? WHERE id = ?", (_circle_name(conn, name, circle_id), circle_id))
    conn.commit()


def delete_circle(conn, circle_id: int) -> None:
    """The circle goes; its people stay as they are."""
    get_circle(conn, circle_id)
    conn.execute("DELETE FROM named_circles WHERE id = ?", (circle_id,))
    conn.commit()


def add_to_circle(conn, circle_id: int, contact_ids) -> int:
    """Put people in a circle; returns how many weren't in it already."""
    get_circle(conn, circle_id)
    added = sum(conn.execute("INSERT OR IGNORE INTO named_circle_members (circle_id, contact_id) VALUES (?, ?)",
                             (circle_id, i)).rowcount for i in _members_ok(conn, contact_ids))
    conn.commit()
    return added


def remove_from_circle(conn, circle_id: int, contact_ids) -> int:
    get_circle(conn, circle_id)
    removed = sum(conn.execute("DELETE FROM named_circle_members WHERE circle_id = ? AND contact_id = ?",
                               (circle_id, i)).rowcount for i in dict.fromkeys(contact_ids))
    conn.commit()
    return removed


def list_circles(conn) -> list[dict]:
    """Your named circles by name, each with its people ({id, name, archived}) by name."""
    circles = {r["id"]: {"id": r["id"], "name": r["name"], "members": []}
               for r in conn.execute("SELECT id, name FROM named_circles ORDER BY name COLLATE NOCASE")}
    for r in conn.execute("""SELECT m.circle_id, c.id, c.name, c.archived_at FROM named_circle_members m
                             JOIN contacts c ON c.id = m.contact_id ORDER BY c.name COLLATE NOCASE"""):
        circles[r["circle_id"]]["members"].append({"id": r["id"], "name": r["name"],
                                                   "archived": r["archived_at"] is not None})
    return list(circles.values())


CIRCLE_PLACEHOLDERS = ("first", "last", "name", "circle")


def _check_circle_text(text: str) -> None:
    import string
    try:
        fields = [f for _, f, _, _ in string.Formatter().parse(text) if f is not None]
    except ValueError:
        raise UserError("Unmatched { or } in the message: write {{ or }} for a literal brace") from None
    unknown = sorted({f for f in fields if f not in CIRCLE_PLACEHOLDERS})
    if unknown:
        raise UserError(f"Unknown placeholder {{{unknown[0]}}}. Available: "
                        + " ".join(f"{{{p}}}" for p in CIRCLE_PLACEHOLDERS))


def message_circle(conn, circle_id: int, body: str, send_on, today, label: str | None = None,
                   send_at: str | None = None) -> list[int]:
    """The same note to everyone in a circle: a draft each, with {first}, {last}, {name}
    and {circle} filled in for them, to approve one by one like any other draft. Archived
    people are left out. Returns the new drafts' ids."""
    from . import drafts, service
    circle = get_circle(conn, circle_id)
    body = (body or "").strip()
    if not body:
        raise UserError("The message is empty")
    _check_circle_text(body)
    people = conn.execute(
        """SELECT c.* FROM named_circle_members m JOIN contacts c ON c.id = m.contact_id
           WHERE m.circle_id = ? AND c.archived_at IS NULL AND c.is_me IS NOT 1
           ORDER BY c.name COLLATE NOCASE""", (circle_id,)).fetchall()
    if not people:
        raise UserError(f"Nobody in {circle['name']} to message")
    label = " ".join((label or "").split()) or circle["name"]
    return [service.write_message(conn, p["id"],
                                  body.format(first=drafts.first_name(p), last=drafts._last(p),
                                              name=p["name"], circle=circle["name"]),
                                  send_on, today, label, send_at)
            for p in people]


def circles_for(conn, contact_id: int) -> list[dict]:
    """The named circles someone is in ({id, name}), by name."""
    return [dict(r) for r in conn.execute(
        """SELECT n.id, n.name FROM named_circles n JOIN named_circle_members m ON m.circle_id = n.id
           WHERE m.contact_id = ? ORDER BY n.name COLLATE NOCASE""", (contact_id,))]


# ---------- reading ----------

def _family_pairs(conn) -> dict[tuple[int, int], str]:
    """Family links between two contacts (from relations), as pair -> word ("sister"). Each
    pair has a row from both sides ("mum" and "child"): the one with the word you typed
    wins, then the first one made."""
    out: dict[tuple[int, int], str] = {}
    for r in conn.execute("""SELECT * FROM relations WHERE other_id IS NOT NULL AND other_id != contact_id
                             ORDER BY label IS NULL, id"""):
        out.setdefault(tuple(sorted((r["contact_id"], r["other_id"]))), family.word(r))
    return out


def _groups(conn, people: dict[int, dict]) -> list[dict]:
    """Group chats with at least two of your people in them now: [{id, name, members}]."""
    out = []
    for g in conn.execute("SELECT id, name FROM contacts WHERE kind = 'group' AND archived_at IS NULL"):
        members = sorted({m["contact"]["id"] for m in patterns.member_rows(conn, patterns.load(conn, g["id"]))
                          if m["contact"] and m.get("current", True) and m["contact"]["id"] in people})
        if len(members) >= 2:
            out.append({"id": g["id"], "name": g["name"], "members": members})
    return out


def _events(conn, people: dict[int, dict], limit: int | None = EVENT_LIMIT) -> list[dict]:
    """Past and coming events with 2 (to limit) of your people: [{id, name, day, members}]."""
    by_event: dict[int, dict] = {}
    for r in conn.execute("""SELECT e.id, e.name, e.day, ep.contact_id FROM events e
                             JOIN event_people ep ON ep.event_id = e.id"""):
        if r["contact_id"] in people:
            by_event.setdefault(r["id"], {"id": r["id"], "name": r["name"], "day": r["day"], "members": []}
                                )["members"].append(r["contact_id"])
    return [e for e in by_event.values() if 2 <= len(e["members"]) and (limit is None or len(e["members"]) <= limit)]


def _tag_kind(name: str) -> str | None:
    low = name.lower()
    return next((kind for kind, words in _TAG_HINTS if any(w in low for w in words)), None)


def _tagged(conn, people: dict[int, dict]) -> list[dict]:
    """Tags on 2 to TAG_LIMIT of your people: [{id, name, kind (a hint, or None), members}]."""
    by_tag: dict[int, dict] = {}
    for r in conn.execute("SELECT t.id, t.name, ct.contact_id FROM tags t JOIN contact_tags ct ON ct.tag_id = t.id"):
        if r["contact_id"] in people:
            by_tag.setdefault(r["id"], {"id": r["id"], "name": r["name"], "kind": _tag_kind(r["name"]),
                                        "members": []})["members"].append(r["contact_id"])
    return [t for t in by_tag.values() if 2 <= len(t["members"]) <= TAG_LIMIT]


def _people(conn) -> dict[int, dict]:
    """Everyone who can be linked: people, not archived, not you."""
    return {r["id"]: dict(r) for r in conn.execute(
        """SELECT id, name, notes AS about, met_through, met_note, met_event_id, photo_id FROM contacts
           WHERE kind = 'person' AND archived_at IS NULL AND is_me IS NOT 1""")}


def _taken(conn, people: dict[int, dict]) -> set[tuple[int, int]]:
    """Pairs that aren't suggested: linked, introduced either way, family, or "not related"."""
    taken = {(r[0], r[1]) for r in conn.execute("SELECT a_id, b_id FROM connections")}
    taken |= {(r[0], r[1]) for r in conn.execute("SELECT a_id, b_id FROM connection_dismissals")}
    taken |= set(_family_pairs(conn))
    taken |= {tuple(sorted((p["id"], p["met_through"]))) for p in people.values() if p["met_through"]}
    return taken


def suggestions(conn, contact_id: int | None = None, limit: int = 50) -> list[dict]:
    """Pairs who might know each other, most shared places first: [{a: {id, name}, b,
    reasons: ["both in Book club", "both at Jo's party", "both tagged Coworkers"], kind:
    the likely link (a tag like "Coworkers" says work; else friends)}]. Only pairs with no
    link, no introduction either way, no family link, and not marked "not related"."""
    people = _people(conn)
    taken = _taken(conn, people)
    reasons: dict[tuple[int, int], list[str]] = {}
    kinds: dict[tuple[int, int], str] = {}
    places = [("in", g) for g in _groups(conn, people)] + [("at", e) for e in _events(conn, people)] \
        + [("tagged", t) for t in _tagged(conn, people)]
    for word, place in places:
        ids = sorted(place["members"])
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                if (a, b) in taken or (contact_id is not None and contact_id not in (a, b)):
                    continue
                reasons.setdefault((a, b), []).append(f"both {word} {place['name']}")
                if place.get("kind"):
                    kinds.setdefault((a, b), place["kind"])
    found = sorted(reasons.items(), key=lambda kv: (-len(kv[1]), people[kv[0][0]]["name"].lower(),
                                                     people[kv[0][1]]["name"].lower()))
    return [{"a": {"id": a, "name": people[a]["name"]}, "b": {"id": b, "name": people[b]["name"]}, "reasons": why,
             "kind": kinds.get((a, b), "friends")}
            for (a, b), why in found[:limit]]


def _links(conn, people: dict[int, dict]) -> list[dict]:
    """Every link between two of the given people (you among them if you're in it): {a, b,
    kind, note, id (None for family from relations), word}."""
    out = [{"id": r["id"], "a": r["a_id"], "b": r["b_id"], "kind": r["kind"], "note": r["note"],
            "word": WORDS[r["kind"]]}
           for r in conn.execute("SELECT * FROM connections")
           if r["a_id"] in people and r["b_id"] in people]
    have = {(x["a"], x["b"]) for x in out}
    for (a, b), word in _family_pairs(conn).items():
        if (a, b) not in have and a in people and b in people:
            out.append({"id": None, "a": a, "b": b, "kind": "family", "note": None, "word": word})
    return out


def for_contact(conn, contact_id: int) -> dict:
    """One person's connections: who you met them through (met_through: {id, name, note,
    event}), who you met through them (introduced), their links ({id, other: {id, name},
    kind, word, note}), the named circles they're in ({id, name}) and suggestions for them."""
    c = manage.get_contact(conn, contact_id)
    people = _people(conn)
    me = manage.me_id(conn)
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM contacts")}
    if me is not None:
        names[me] = "You"
    through = None
    if c["met_through"]:
        event = None
        if c["met_event_id"]:
            e = conn.execute("SELECT id, name, day FROM events WHERE id = ?", (c["met_event_id"],)).fetchone()
            event = dict(e) if e else None
        through = {"id": c["met_through"], "name": names.get(c["met_through"]), "note": c["met_note"],
                   "event": event}
    introduced = [{"id": p["id"], "name": p["name"], "note": p["met_note"]}
                  for p in sorted(people.values(), key=lambda p: p["name"].lower())
                  if p["met_through"] == contact_id]
    links = []
    everyone = people | {i: {} for i in (contact_id, me) if i is not None and i not in people}
    for x in _links(conn, everyone):
        if contact_id in (x["a"], x["b"]):
            other = x["b"] if x["a"] == contact_id else x["a"]
            links.append({"id": x["id"], "other": {"id": other, "name": names[other], "me": other == me},
                          "kind": x["kind"], "word": x["word"], "note": x["note"]})
    links.sort(key=lambda x: (not x["other"]["me"], x["other"]["name"].lower()))   # you first
    return {"met_through": through, "introduced": introduced, "links": links,
            "circles": circles_for(conn, contact_id),
            "suggestions": suggestions(conn, contact_id, limit=50) if contact_id in people else []}


def _family_circles(people: dict, edges: list[dict], me: int | None, you) -> list[dict]:
    """People joined by family links, however many steps apart, as one circle each: yours
    ("Your family", with you lit up too) first, then the others, biggest first. A circle is
    named after a surname most of them share, else after its two people or its most linked."""
    near: dict = {}
    for e in edges:
        if e["kind"] == "family":
            near.setdefault(e["a"], set()).add(e["b"])
            near.setdefault(e["b"], set()).add(e["a"])
    seen: set = set()
    found = []
    for start in sorted(near, key=str):
        if start in seen:
            continue
        group, todo = set(), [start]
        while todo:
            x = todo.pop()
            if x not in group:
                group.add(x)
                todo.extend(near[x] - group)
        seen |= group
        members = sorted(i for i in group if i != me and i in people)
        if len(group) < 2 or not members:
            continue
        if me is not None and me in group:
            found.append((0, {"key": "family-you", "kind": "family", "name": "Your family", "id": you,
                              "members": members}))
            continue
        hub = max(members, key=lambda i: (len(near[i]), -i))
        names = [people[i]["name"].split() for i in members]
        surnames = [n[-1] for n in names if len(n) > 1]
        common = max(set(surnames), key=lambda x: (surnames.count(x), x), default=None)
        if common and surnames.count(common) * 2 > len(members):
            name = f"The {common} family"
        elif len(members) == 2:
            name = " and ".join(people[i]["name"].split()[0] for i in members)
        else:
            name = f"{people[hub]['name'].split()[0]}’s family"
        found.append((1, {"key": f"family-{hub}", "kind": "family", "name": name, "id": hub, "members": members}))
    found.sort(key=lambda x: (x[0], -len(x[1]["members"]), x[1]["name"]))
    return [c for _, c in found]


def _tag_circles(nodes: list[dict], you) -> list[dict]:
    """Each tag with two or more people on the graph, as a circle (biggest first)."""
    by_tag: dict[str, list] = {}
    for n in nodes:
        if n["kind"] == "person":
            for t in n["tags"]:
                by_tag.setdefault(t, []).append(n["id"])
    return [{"key": f"tag-{t}", "kind": "tag", "name": t, "id": you, "members": sorted(ids)}
            for t, ids in sorted(by_tag.items(), key=lambda kv: (-len(kv[1]), kv[0].lower())) if len(ids) >= 2]


def graph(conn) -> dict:
    """Everything the connections graph draws.

    nodes ({id, name, kind: me | person | group | event, tags, about, links, introduced}, and
    day for events): you; everyone with a link (to you or anyone), an introduction or a named
    circle; group
    chats and events with two or more of them, and events someone was met at. Event ids are
    "e<id>" (they aren't contacts); you are "you" when no contact is you.

    edges ({a, b, kind, word, note}, and event on "met"): met (a introduced you to b),
    friends | work | family | other (either end can be you), member (b is in group chat a),
    at (b was at event a), you (someone you know directly with no introduction and no link
    to you). Also circles ({key, kind: custom | family | through | group | event | tag, name,
    id, members}, and circle_id on custom ones: your named circles first), the most
    connected, the biggest connector and suggestions."""
    people = _people(conn)
    me = manage.me_id(conn)
    you = "you" if me is None else me
    links = _links(conn, people | ({me: {}} if me is not None else {}))
    edges = [{"a": x["a"], "b": x["b"], "kind": x["kind"], "word": x["word"], "note": x["note"]} for x in links]
    shown = ({e["a"] for e in edges} | {e["b"] for e in edges}) - {me}
    days = {r["id"]: dict(r) for r in conn.execute("SELECT id, name, day FROM events")}
    for p in people.values():
        if p["met_through"] in people:
            ev = days.get(p["met_event_id"])
            edges.append({"a": p["met_through"], "b": p["id"], "kind": "met", "word": "introduced you",
                          "note": p["met_note"], "event": ev})
            shown |= {p["met_through"], p["id"]}
    named = list_circles(conn)
    for c in named:
        c["members"] = [m["id"] for m in c["members"] if m["id"] in people]
        shown |= set(c["members"])
    mine = {e["b"] if e["a"] == me else e["a"] for e in edges if me is not None and me in (e["a"], e["b"])}
    degree = {i: 0 for i in shown}
    for e in edges:
        for end in (e["a"], e["b"]):
            if end in degree:
                degree[end] += 1
    introduced: dict[int, list[int]] = {}
    for p in people.values():
        if p["met_through"] in people:
            introduced.setdefault(p["met_through"], []).append(p["id"])
    edges += [{"a": you, "b": i, "kind": "you", "word": "you know them", "note": None}
              for i in sorted(shown) if not people[i]["met_through"] and i not in mine]

    groups = [g | {"members": [m for m in g["members"] if m in shown]} for g in _groups(conn, people)]
    groups = [g for g in groups if len(g["members"]) >= 2]
    for g in groups:
        edges += [{"a": g["id"], "b": m, "kind": "member", "word": "in the group chat", "note": None}
                  for m in g["members"]]
    met_at = {p["met_event_id"]: p["id"] for p in people.values() if p["met_event_id"] and p["id"] in shown}
    evs = {e["id"]: e | {"members": [m for m in e["members"] if m in shown]} for e in _events(conn, people, None)}
    for eid in met_at:
        if eid not in evs and eid in days:
            evs[eid] = days[eid] | {"members": []}
    for eid, who in met_at.items():
        if eid in evs and who not in evs[eid]["members"]:
            evs[eid]["members"].append(who)
    evs = {eid: e for eid, e in evs.items() if len(e["members"]) >= 2 or eid in met_at}
    for e in sorted(evs.values(), key=lambda e: e["day"]):
        edges += [{"a": f"e{e['id']}", "b": m, "kind": "at", "word": "was at", "note": None}
                  for m in sorted(e["members"])]

    by_tag = tags.tags_by_contact(conn)
    nodes = [{"id": you, "name": "You", "kind": "me", "tags": [], "about": None, "links": len(mine),
              "introduced": 0}]
    nodes += [{"id": i, "name": people[i]["name"], "kind": "person", "tags": by_tag.get(i, []),
               "about": people[i]["about"], "links": degree[i], "introduced": len(introduced.get(i, [])),
               "photo_id": people[i]["photo_id"]}
              for i in sorted(shown, key=lambda i: people[i]["name"].lower())]
    nodes += [{"id": g["id"], "name": g["name"], "kind": "group", "tags": [], "about": None,
               "links": len(g["members"]), "introduced": 0} for g in groups]
    nodes += [{"id": f"e{e['id']}", "name": e["name"], "kind": "event", "day": e["day"], "tags": [],
               "about": None, "links": len(e["members"]), "introduced": 0}
              for e in sorted(evs.values(), key=lambda e: e["day"])]
    circles = [{"key": f"through-{i}", "kind": "through", "name": f"Through {people[i]['name']}", "id": i,
                "members": sorted(ids)}
               for i, ids in sorted(introduced.items(), key=lambda kv: (-len(kv[1]), people[kv[0]]["name"]))]
    circles += [{"key": f"group-{g['id']}", "kind": "group", "name": g["name"], "id": g["id"],
                 "members": g["members"]} for g in groups]
    circles += [{"key": f"event-{e['id']}", "kind": "event", "name": e["name"], "id": f"e{e['id']}",
                 "members": sorted(e["members"])}
                for e in sorted(evs.values(), key=lambda e: e["day"], reverse=True) if len(e["members"]) >= 2]
    circles = _family_circles(people, edges, me, you) + circles
    circles += _tag_circles(nodes, you)
    circles = [{"key": f"circle-{c['id']}", "kind": "custom", "name": c["name"], "id": you,
                "circle_id": c["id"], "members": sorted(c["members"])} for c in named] + circles
    top = max(degree.items(), key=lambda kv: (kv[1], -kv[0]), default=None)
    connector = max(introduced.items(), key=lambda kv: (len(kv[1]), -kv[0]), default=None)
    return {
        "nodes": nodes, "edges": edges, "circles": circles,
        "most_connected": ({"id": top[0], "name": people[top[0]]["name"], "links": top[1]}
                           if top and top[1] else None),
        "connector": ({"id": connector[0], "name": people[connector[0]]["name"], "introduced": len(connector[1])}
                      if connector else None),
        "people": len(shown), "links": len(links) + sum(1 for e in edges if e["kind"] == "met"),
        "suggestions": suggestions(conn, limit=200),
    }
