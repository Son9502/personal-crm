"""Export everything to plain CSV files: a readable copy that doesn't need the key.

The files are NOT encrypted. They're written owner-only (folder 700, files 600), by
default under ~/.personal-crm/exports/, which is outside the repo.

- contacts.csv  - same columns as `crm import`, so it can be imported again: contacts,
                  birthdays, anniversaries, holidays given directly, tags, nicknames
- occasions.csv - every occasion, with lead days, templates and where it came from
- holidays.csv  - each holiday's rule, listed dates, greeting, lead days, tags, exclusions
- messages.csv  - written messages (personal, tag, pool)
- outbox.csv    - every draft and sent message, with status and errors
- contacts.vcf  - people as vCards (names, nickname, every number and email, birthday,
                  anniversary, tags as groups) for Apple Contacts, Google or a phone.
                  Group chats aren't included. `crm import-vcard` reads it back.
"""

from __future__ import annotations

import csv
import os
from datetime import datetime
from pathlib import Path

from . import holidays as holidays_mod
from . import tags
from .errors import UserError

FILES = ("contacts.csv", "occasions.csv", "holidays.csv", "messages.csv", "outbox.csv", "events.csv",
         "contacts.vcf")
APPLE_NO_YEAR = 1604  # how Apple Contacts writes a date without a year


def default_dir(home: Path) -> Path:
    return home / "exports" / datetime.now().strftime("%Y-%m-%d_%H%M%S")


def _date(month: int, day: int, year: int | None) -> str:
    return f"{year:04d}-{month:02d}-{day:02d}" if year else f"{month:02d}-{day:02d}"


def _write(path: Path, header: list[str], rows) -> int:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    count = 0
    with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        for row in rows:
            writer.writerow(["" if v is None else v for v in row])
            count += 1
    return count


def _vtext(value) -> str:
    """A vCard text value: backslash, comma, semicolon and newlines escaped."""
    return (str(value).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def _vdate(prop: str, o) -> str:
    if o["year"]:
        return f"{prop}:{o['year']:04d}-{o['month']:02d}-{o['day']:02d}"
    return f"{prop};X-APPLE-OMIT-YEAR={APPLE_NO_YEAR}:{APPLE_NO_YEAR}-{o['month']:02d}-{o['day']:02d}"


def contacts_vcf(conn) -> tuple[str, int]:
    """Everyone (people, not group chats) as vCard 3.0, the version Apple Contacts and
    Google read. Returns the text and how many cards."""
    from . import manage, names
    by_contact = tags.tags_by_contact(conn)
    handles = manage.all_handles(conn)
    dates: dict[int, dict] = {}
    for o in conn.execute("""SELECT * FROM occasions WHERE kind IN ('birthday', 'anniversary')
                             ORDER BY id DESC"""):
        dates.setdefault(o["contact_id"], {})[o["kind"]] = o   # the first one of each kind wins
    cards = []
    for c in conn.execute("SELECT * FROM contacts WHERE kind = 'person' ORDER BY name, id"):
        lines = ["BEGIN:VCARD", "VERSION:3.0",
                 f"N:{_vtext(names.last(c) or '')};{_vtext(names.first(c) or '')};;;",
                 f"FN:{_vtext(c['name'])}"]
        if c["nickname"]:
            lines.append(f"NICKNAME:{_vtext(c['nickname'])}")
        for i, h in enumerate(handles.get(c["id"], [c["handle"]])):
            pref = ";type=pref" if i == 0 else ""
            lines.append(f"EMAIL;type=INTERNET{pref}:{h}" if "@" in h else f"TEL;type=CELL{pref}:{h}")
        mine = dates.get(c["id"], {})
        if "birthday" in mine:
            lines.append(_vdate("BDAY", mine["birthday"]))
        if "anniversary" in mine:
            lines += [_vdate("item1.X-ABDATE", mine["anniversary"]), "item1.X-ABLabel:_$!<Anniversary>!$_"]
        if by_contact.get(c["id"]):
            lines.append("CATEGORIES:" + ",".join(_vtext(t) for t in by_contact[c["id"]]))
        lines.append("END:VCARD")
        cards.append("\r\n".join(lines))
    return ("\r\n".join(cards) + "\r\n") if cards else "", len(cards)


def write_private(path: Path, text: str) -> None:
    """A new owner-only file (never overwrites)."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
        f.write(text)


def export_all(conn, out_dir: Path) -> dict[str, int]:
    """Write the CSV files and contacts.vcf into a new or empty folder. Returns rows
    (cards, for the .vcf) per file."""
    out_dir = out_dir.expanduser()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise UserError(f"{out_dir} isn't empty: pick a new folder so nothing is overwritten")
    out_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(out_dir, 0o700)
    counts = {}

    by_contact = tags.tags_by_contact(conn)
    occ = {}
    for r in conn.execute("SELECT * FROM occasions ORDER BY id"):
        occ.setdefault(r["contact_id"], []).append(r)

    def contact_rows():
        for c in conn.execute("SELECT * FROM contacts ORDER BY name, id"):
            mine = occ.get(c["id"], [])
            first = {o["kind"]: o for o in reversed(mine) if o["kind"] in ("birthday", "anniversary")}
            direct = [o["label"] for o in mine if o["kind"] == "holiday" and o["source"] == "direct"]
            yield [c["name"], c["nickname"], c["kind"], c["handle"],
                   *(_date(o["month"], o["day"], o["year"]) if (o := first.get(k)) else ""
                     for k in ("birthday", "anniversary")),
                   ";".join(direct), ";".join(by_contact.get(c["id"], [])), c["notes"],
                   c["service"], c["timezone"], c["wants_personal"], c["send_via"]]

    counts["contacts.csv"] = _write(
        out_dir / "contacts.csv",
        ["name", "nickname", "kind", "handle", "birthday", "anniversary", "holidays", "tags",
         "notes", "service", "timezone", "wants_personal", "send_via"],
        contact_rows(),
    )

    counts["occasions.csv"] = _write(
        out_dir / "occasions.csv",
        ["id", "contact", "handle", "kind", "label", "date", "lead_days", "template", "source"],
        ([o["id"], o["name"], o["handle"], o["kind"], o["label"],
          "" if o["holiday_id"] else _date(o["month"], o["day"], o["year"]),
          o["lead_days"], o["template"], o["source"]]
         for o in conn.execute(
             """SELECT o.*, c.name, c.handle FROM occasions o
                JOIN contacts c ON c.id = o.contact_id ORDER BY c.name, o.id""")),
    )

    by_holiday = tags.tags_by_holiday(conn)

    def holiday_rows():
        for h in holidays_mod.load(conn):
            excluded = [f"{r['name']}" for r in tags.excluded(conn, h.id)]
            yield [h.name, h.rule, h.describe(),
                   ";".join(str(d) for _, d in sorted(h.dates.items())),
                   h.greeting, h.lead_days, ";".join(by_holiday.get(h.id, [])),
                   ";".join(excluded)]

    counts["holidays.csv"] = _write(
        out_dir / "holidays.csv",
        ["name", "rule", "when", "listed_dates", "greeting", "lead_days", "tags", "excluded"],
        holiday_rows(),
    )

    counts["messages.csv"] = _write(
        out_dir / "messages.csv",
        ["id", "holiday", "scope", "contact", "handle", "tag", "year", "body"],
        ([m["id"], m["holiday"], m["scope"], m["contact"], m["handle"], m["tag"], m["year"],
          m["body"]]
         for m in conn.execute(
             """SELECT m.*, h.name AS holiday, c.name AS contact, c.handle, t.name AS tag
                FROM messages m JOIN holidays h ON h.id = m.holiday_id
                LEFT JOIN contacts c ON c.id = m.contact_id
                LEFT JOIN tags t ON t.id = m.tag_id ORDER BY h.name, m.scope, m.id""")),
    )

    counts["outbox.csv"] = _write(
        out_dir / "outbox.csv",
        ["id", "contact", "handle", "occasion", "send_on", "status", "source", "body",
         "error", "sent_at"],
        ([x["id"], x["name"], x["handle"], x["label"], x["send_on"], x["status"], x["source"],
          x["body"], x["error"], x["sent_at"]]
         for x in conn.execute(
             """SELECT x.*, c.name, c.handle, COALESCE(o.label, x.label) AS label FROM outbox x
                JOIN contacts c ON c.id = x.contact_id
                LEFT JOIN occasions o ON o.id = x.occasion_id ORDER BY x.send_on, x.id""")),
    )
    people: dict[int, list[str]] = {}
    for r in conn.execute("""SELECT ep.event_id, c.name, ep.met, ep.note FROM event_people ep
                             JOIN contacts c ON c.id = ep.contact_id ORDER BY c.name COLLATE NOCASE"""):
        people.setdefault(r["event_id"], []).append(
            r["name"] + (" (met there)" if r["met"] else "") + (f": {r['note']}" if r["note"] else ""))
    labels: dict[int, list[str]] = {}
    for r in conn.execute("SELECT event_id, label FROM event_labels ORDER BY label COLLATE NOCASE"):
        labels.setdefault(r["event_id"], []).append(r["label"])
    counts["events.csv"] = _write(
        out_dir / "events.csv",
        ["id", "name", "day", "starts", "ends", "place", "notes", "message_after", "people", "labels"],
        ([e["id"], e["name"], e["day"], e["starts_at"], e["ends_at"], e["place"], e["notes"], e["follow_up"],
          "; ".join(people.get(e["id"], [])), "; ".join(labels.get(e["id"], []))]
         for e in conn.execute("SELECT * FROM events ORDER BY day, id")),
    )
    text, counts["contacts.vcf"] = contacts_vcf(conn)
    write_private(out_dir / "contacts.vcf", text)
    return counts
