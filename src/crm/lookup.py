"""Look people up: `crm contact show <fields> --<what you know>`, and the same records as
JSON for scripts (`--json`)."""

from __future__ import annotations

from . import manage, names, tags
from .chatdb import normalize_handle
from .errors import UserError

FIELDS = ("id", "name", "first", "last", "nickname", "handle", "other_handles", "kind",
          "tags", "birthday", "last_contact", "numbers")


def _birthdays(conn) -> dict[int, str]:
    out = {}
    for r in conn.execute("SELECT contact_id, month, day, year FROM occasions WHERE kind = 'birthday'"):
        md = f"{r['month']:02d}-{r['day']:02d}"
        out[r["contact_id"]] = f"{r['year']:04d}-{md}" if r["year"] else md
    return out


def records(conn) -> list[dict]:
    """Every contact with every field in FIELDS, by name."""
    by_tag = tags.tags_by_contact(conn)
    handles = manage.all_handles(conn)
    named = manage.labels_by_contact(conn)
    birthdays = _birthdays(conn)
    out = []
    for c in manage.list_contacts(conn, archived=True):
        out.append({
            "id": c["id"], "name": c["name"], "first": names.first(c), "last": names.last(c),
            "nickname": c["nickname"], "handle": c["handle"],
            "other_handles": handles.get(c["id"], [c["handle"]])[1:],
            "kind": c["kind"], "tags": by_tag.get(c["id"], []),
            "birthday": birthdays.get(c["id"]),
            "last_contact": (c["last_contact"] or None) and c["last_contact"][:10],
            # every number and email with its name, the one messages go to first: "Mobile: +1206…"
            "numbers": [manage.number_text({"handle": h, "label": named.get(c["id"], {}).get(normalize_handle(h))})
                        for h in handles.get(c["id"], [])] if c["kind"] == "person" else [],
        })
    return out


def find(conn, *, id: int | None = None, name: str | None = None, nickname: str | None = None,
         handle: str | None = None, tag: str | None = None) -> list[dict]:
    """Contacts matching everything given: id; name or nickname containing the text (any
    case); one of their numbers or emails, in any format; a tag."""
    if all(v is None for v in (id, name, nickname, handle, tag)):
        raise UserError("Say who: an id, or --name, --nickname, --handle or --tag")
    rows = records(conn)
    if id is not None:
        rows = [r for r in rows if r["id"] == id]
    if name is not None:
        needle = name.casefold().strip()
        rows = [r for r in rows if needle in r["name"].casefold()]
    if nickname is not None:
        needle = nickname.casefold().strip()
        rows = [r for r in rows if needle in (r["nickname"] or "").casefold()]
    if handle is not None:
        key = normalize_handle(handle)
        if not key:
            raise UserError("Give a phone number or email")
        rows = [r for r in rows if key in {normalize_handle(h) for h in [r["handle"], *r["other_handles"]]}]
    if tag is not None:
        members = {m["id"] for m in tags.members(conn, tag)}
        rows = [r for r in rows if r["id"] in members]
    return rows


def check_fields(wanted) -> list[str]:
    bad = [f for f in wanted if f not in FIELDS]
    if bad:
        raise UserError(f"No field {bad[0]!r}. Fields: {', '.join(FIELDS)}")
    return list(wanted)


def as_text(value) -> str:
    """One value in a tab-separated line: lists joined by commas, nothing as empty."""
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(value)
    return str(value)
