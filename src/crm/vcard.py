"""Import contacts from a vCard file (.vcf): Apple Contacts, Google Contacts, Outlook and
Android all export to it.

Nothing is added until you confirm. `preview` lists every card as new, an update to a
contact you already have, or skipped (and why), with optional filters, so you can bring
in only the people you care about. An update only fills gaps (a missing birthday,
anniversary, nickname, or another of their numbers / emails); it never overwrites anything.
Every number and email on a card is kept, so their activity counts whichever one they use.

Read: names, nickname, phone numbers and emails with their names (Mobile, Home, Work, or
Apple's own words), birthday, anniversary and groups (CATEGORIES). Ignored: photos,
addresses, notes and everything else.
"""

from __future__ import annotations

import quopri
import re
from dataclasses import dataclass, field
from datetime import date

from . import manage, tags
from .chatdb import normalize_handle
from .errors import UserError

APPLE_NO_YEAR = 1604        # Apple Contacts' year for a birthday without one
MOBILE_TYPES = {"cell", "mobile", "iphone"}
# a vCard TYPE -> the name it gives a number or email, first match wins
TYPE_LABELS = (("iphone", "iPhone"), ("cell", "Mobile"), ("mobile", "Mobile"), ("main", "Main"),
               ("home", "Home"), ("work", "Work"), ("school", "School"), ("other", "Other"))
WHO = ("all", "new", "existing")   # preview filter: everyone, only new people, only people you have


@dataclass
class Card:
    name: str = ""
    first_name: str = ""             # N: given name
    last_name: str = ""              # N: family name
    nickname: str = ""
    company: bool = False
    phones: list[tuple[str, set[str]]] = field(default_factory=list)
    emails: list[tuple[str, set[str]]] = field(default_factory=list)
    birthday: str | None = None      # MM-DD or YYYY-MM-DD
    anniversary: str | None = None
    groups: list[str] = field(default_factory=list)
    labels: dict[str, str] = field(default_factory=dict)   # normalized handle -> its name


def _type_label(types: set[str]) -> str | None:
    return next((label for t, label in TYPE_LABELS if t in types), None)


def _name_of(value: str, types: set[str], group: str, labels: dict[str, str]) -> str | None:
    """An X-ABLabel on the same item wins over the TYPE ("item1.X-ABLabel:Lagos line")."""
    try:
        return manage.clean_label(labels.get(group)) if group and labels.get(group) else _type_label(types)
    except UserError:                  # too long: fall back to the type
        return _type_label(types)


# ---------- parsing ----------

def _unfold(text: str) -> list[str]:
    """Join folded lines (a continuation starts with a space or tab) and quoted-printable
    soft breaks (a line ending in '=')."""
    lines: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        elif lines and lines[-1].endswith("=") and "QUOTED-PRINTABLE" in lines[-1].upper():
            lines[-1] = lines[-1][:-1] + raw
        else:
            lines.append(raw)
    return lines


def _unescape(value: str) -> str:
    return re.sub(r"\\(.)", lambda m: "\n" if m.group(1) in "nN" else m.group(1), value)


def _split_line(line: str) -> tuple[str, str, dict[str, set[str]], str] | None:
    """'item1.TEL;type=CELL;type=pref:+1 206' -> ('item1', 'TEL', {'type': {...}}, value)."""
    if ":" not in line:
        return None
    head, value = line.split(":", 1)
    parts = head.split(";")
    group, _, prop = parts[0].rpartition(".")
    params: dict[str, set[str]] = {}
    for p in parts[1:]:
        key, eq, val = p.partition("=")
        if not eq:  # vCard 2.1: "TEL;CELL:..."
            key, val = "type", key
        for v in val.strip('"').split(","):
            params.setdefault(key.lower(), set()).add(v.strip().lower())
    if "quoted-printable" in params.get("encoding", set()):
        charset = next(iter(params.get("charset", {"utf-8"})))
        value = quopri.decodestring(value.encode()).decode(charset, "replace")
    return group.lower(), prop.upper(), params, value


def _date(value: str) -> str | None:
    """1990-06-02, 19900602, --0602, --06-02, 1604-06-02 (no year), with or without a
    time -> YYYY-MM-DD or MM-DD."""
    value = value.strip().split("T")[0]
    m = re.fullmatch(r"(\d{4}|--)-?(\d{2})-?(\d{2})", value)
    if not m:
        return None
    year, month, day = m.groups()
    try:
        date(2000 if year == "--" else int(year), int(month), int(day))
    except ValueError:
        return None
    if year == "--" or int(year) <= APPLE_NO_YEAR:
        return f"{month}-{day}"
    return f"{year}-{month}-{day}"


def parse(text: str) -> list[Card]:
    cards: list[Card] = []
    card: Card | None = None
    labels: dict[str, str] = {}       # Apple: item2.X-ABLabel:_$!<Anniversary>!$_
    dates: dict[str, str] = {}        # item2.X-ABDATE:2015-06-20
    items: list[tuple[str, set[str], str]] = []   # each TEL / EMAIL with its item group
    for line in _unfold(text):
        parsed = _split_line(line)
        if not parsed:
            continue
        group, prop, params, value = parsed
        if prop == "BEGIN" and value.strip().upper() == "VCARD":
            card, labels, dates, items = Card(), {}, {}, []
            continue
        if card is None:
            continue
        if prop == "END" and value.strip().upper() == "VCARD":
            for g, when in dates.items():
                if "anniversary" in labels.get(g, "").lower() and not card.anniversary:
                    card.anniversary = _date(when)
            for value, types, g in items:
                name = _name_of(value, types, g, labels)
                key = normalize_handle(value)
                if name and key:
                    card.labels.setdefault(key, name)
            cards.append(card)
            card = None
            continue
        value = value.strip()
        if prop == "FN":
            card.name = " ".join(_unescape(value).split())
        elif prop == "N":
            family, given, *rest = (_unescape(v) for v in re.split(r"(?<!\\);", value) + ["", ""])
            card.first_name = " ".join(given.split())
            card.last_name = " ".join(family.split())
            if not card.name:
                card.name = " ".join(filter(None, [card.first_name, card.last_name]))
        elif prop == "NICKNAME":
            card.nickname = " ".join(_unescape(value).split(",")[0].split())
        elif prop == "X-ABSHOWAS" and value.upper() == "COMPANY":
            card.company = True
        elif prop == "TEL" and value:
            card.phones.append((value, params.get("type", set())))
            items.append((value, params.get("type", set()), group))
        elif prop == "EMAIL" and value:
            card.emails.append((value, params.get("type", set())))
            items.append((value, params.get("type", set()) - {"internet", "pref"}, group))
        elif prop == "BDAY":
            card.birthday = _date(value)
        elif prop == "ANNIVERSARY":
            card.anniversary = _date(value)
        elif prop == "X-ABDATE":
            dates[group] = value
        elif prop == "X-ABLABEL":
            labels[group] = value
        elif prop == "CATEGORIES":
            card.groups += [g.strip() for g in _unescape(value).split(",") if g.strip()]
    return cards


# ---------- turning cards into contacts ----------

def clean_phone(value: str) -> str:
    """'+1 (206) 555-0101' -> '+12065550101': the international form (see
    chatdb.normalize_handle; a number without a country code gets yours)."""
    return normalize_handle(value)


def _handles(card: Card) -> list[str]:
    """Every phone number and email, the one to text first: mobile, then preferred, then
    the first phone, then emails."""
    rank = lambda types: (not types & MOBILE_TYPES, "pref" not in types)  # noqa: E731
    phones = [clean_phone(v) for v, t in sorted(card.phones, key=lambda p: rank(p[1]))]
    emails = [v.strip().lower() for v, t in sorted(card.emails, key=lambda e: "pref" not in e[1])]
    seen, out = set(), []
    for h in [p for p in phones if len(re.sub(r"\D", "", p)) >= 7] + emails:
        if normalize_handle(h) not in seen:
            seen.add(normalize_handle(h))
            out.append(h)
    return out


def preview(conn, text: str, *, name: str | None = None, with_birthday: bool = False,
            last_seen: dict[str, str] | None = None, since: date | None = None,
            who: str = "all") -> dict:
    """What importing would do, card by card. Filters (optional, combined): name contains
    `name`; has a birthday; you've messaged them since `since` (needs `last_seen`, a map
    of normalized handle -> last message date from Messages); who: "all", "new" (only
    people you don't have yet) or "existing" (only people you have: fill in their
    birthdays and the rest, add nobody)."""
    if who not in WHO:
        raise UserError(f"who must be one of: {', '.join(WHO)}")
    cards = parse(text)
    if not cards and text.strip():
        raise UserError("No contacts found: is this a vCard (.vcf) file?")
    existing: dict[str, dict] = {}   # any of a person's numbers / emails -> them
    known: dict[int, set[str]] = {}
    people = {c["id"]: dict(c) for c in conn.execute(
        "SELECT id, name, handle, nickname FROM contacts WHERE kind = 'person'")}
    for cid, handles in manage.all_handles(conn).items():
        known[cid] = {normalize_handle(h) for h in handles}
        for key in known[cid]:
            existing.setdefault(key, people[cid])
    named = manage.labels_by_contact(conn)
    kinds = {(r["contact_id"], r["kind"]) for r in conn.execute(
        "SELECT contact_id, kind FROM occasions WHERE kind IN ('birthday', 'anniversary')")}

    rows, claimed = [], {}
    for i, card in enumerate(cards):
        handles = _handles(card)
        row = {"index": i, "name": card.name or (handles[0] if handles else "(no name)"),
               "nickname": card.nickname or None,
               "first_name": card.first_name or None, "last_name": card.last_name or None,
               "handle": handles[0] if handles else None,
               "other_handles": handles[1:], "birthday": card.birthday,
               "labels": {h: card.labels[normalize_handle(h)] for h in handles if normalize_handle(h) in card.labels},
               "anniversary": card.anniversary, "groups": card.groups,
               "contact": None, "status": "new", "changes": [], "reason": None,
               "last_messaged": None}
        if last_seen is not None:
            seen = [last_seen[n] for n in map(normalize_handle, handles) if n in last_seen]
            row["last_messaged"] = max(seen) if seen else None
        match = next((existing[n] for n in map(normalize_handle, handles) if n in existing), None)
        dupe = next((claimed[n] for n in map(normalize_handle, handles) if n in claimed), None)
        if card.company:
            row.update(status="skip", reason="a company, not a person")
        elif not handles:
            row.update(status="skip", reason="no phone number or email")
        elif dupe is not None:
            row.update(status="skip", reason=f"same number or email as {dupe} above")
        elif match:
            row["contact"] = {"id": match["id"], "name": match["name"]}
            if card.birthday and (match["id"], "birthday") not in kinds:
                row["changes"].append(f"birthday {card.birthday}")
            if card.anniversary and (match["id"], "anniversary") not in kinds:
                row["changes"].append(f"anniversary {card.anniversary}")
            if card.nickname and not match["nickname"]:
                row["changes"].append(f"nickname {card.nickname}")
            theirs = set(known[match["id"]])
            for h in handles:  # their other numbers / emails, unless someone else has them
                key = normalize_handle(h)
                if key not in known[match["id"]] and existing.get(key, match) is match:
                    row["changes"].append(f"also {h}")
                    theirs.add(key)
            for h, label in row["labels"].items():   # names for numbers that have none yet
                if normalize_handle(h) in theirs and normalize_handle(h) not in named.get(match["id"], {}):
                    row["changes"].append(f"name {h}: {label}")
            row.update(status="update" if row["changes"] else "same",
                       reason=None if row["changes"] else "already here")
        if row["status"] in ("new", "update"):
            for n in map(normalize_handle, handles):
                claimed.setdefault(n, row["name"])
        rows.append(row)

    total = len(rows)
    if name:
        needle = name.casefold()
        rows = [r for r in rows if needle in r["name"].casefold()
                or needle in (r["nickname"] or "").casefold()]
    if with_birthday:
        rows = [r for r in rows if r["birthday"]]
    if who == "new":
        rows = [r for r in rows if r["contact"] is None]
    elif who == "existing":
        rows = [r for r in rows if r["contact"] is not None]
    if since is not None:
        cutoff = since.isoformat()
        rows = [r for r in rows if r["last_messaged"] and r["last_messaged"][:10] >= cutoff]
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in ("new", "update", "same", "skip")}
    return {"total": total, "shown": len(rows), "counts": counts, "cards": rows}


def apply(conn, text: str, indexes, *, tag_names=(), groups_as_tags: bool = False) -> dict:
    """Import the chosen cards (by index from `preview`): add the new ones, fill gaps in
    the ones you already have. Cards that preview would skip are skipped here too."""
    wanted = set(indexes)
    plan = {r["index"]: r for r in preview(conn, text)["cards"] if r["index"] in wanted}
    tag_names = [t for t in tag_names if t.strip()]
    for t in tag_names:
        tags._check_name(t)
    result = {"added": [], "updated": [], "skipped": [], "errors": []}
    for i in sorted(wanted):
        row = plan.get(i)
        if row is None:
            result["errors"].append(f"card {i}: not in this file")
            continue
        if row["status"] in ("skip", "same"):
            result["skipped"].append(f"{row['name']}: {row['reason']}")
            continue
        try:
            if row["status"] == "new":
                cid = manage.add_contact(conn, row["name"], row["handle"],
                                         nickname=row["nickname"],
                                         other_handles=row["other_handles"],
                                         first_name=row["first_name"], last_name=row["last_name"],
                                         labels=row["labels"])
                if row["birthday"]:
                    manage.add_occasion(conn, cid, "birthday", row["birthday"])
                if row["anniversary"]:
                    manage.add_occasion(conn, cid, "anniversary", row["anniversary"])
                result["added"].append({"id": cid, "name": row["name"]})
            else:
                cid = row["contact"]["id"]
                also, names = [], {}
                for change in row["changes"]:
                    what, value = change.split(" ", 1)
                    if what == "nickname":
                        manage.edit_contact(conn, cid, nickname=value)
                    elif what == "also":
                        also.append(value)
                    elif what == "name":
                        handle, label = value.split(": ", 1)
                        names[handle] = label
                    else:
                        manage.add_occasion(conn, cid, what, value)
                if also:
                    manage.set_other_handles(conn, cid, [*manage.extra_handles(conn, cid), *also])
                if names:
                    manage.set_handle_labels(conn, cid, names, only_missing=True)
                result["updated"].append({"id": cid, "name": row["contact"]["name"],
                                          "changes": row["changes"]})
            for t in [*tag_names, *(row["groups"] if groups_as_tags else [])]:
                try:
                    tags.tag_contacts(conn, t, [cid])
                except UserError as exc:
                    result["errors"].append(f"{row['name']}: tag {t!r}: {exc}")
        except UserError as exc:
            result["errors"].append(f"{row['name']}: {exc}")
    return result
