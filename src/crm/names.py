"""First and last names. A contact has a full name, and optionally its parts set by hand
or from a vCard; without them, the first name is the first word of the full name and the
last name is its last word (two words or more). Group chats have neither."""

from __future__ import annotations


def _col(contact, key: str):
    try:
        return contact[key]
    except (KeyError, IndexError):
        return None


def first(contact) -> str | None:
    if _col(contact, "kind") == "group":
        return None
    words = (_col(contact, "name") or "").split()
    return _col(contact, "first_name") or (words[0] if words else None)


def last(contact) -> str | None:
    if _col(contact, "kind") == "group":
        return None
    words = (_col(contact, "name") or "").split()
    return _col(contact, "last_name") or (words[-1] if len(words) >= 2 else None)


def unclear(contact) -> bool:
    """A person whose full name has three or more words and neither part set: worth
    checking how it splits ("Mary Ann Lee" -> Mary / Lee)."""
    return (_col(contact, "kind") != "group" and len((_col(contact, "name") or "").split()) >= 3
            and not (_col(contact, "first_name") or _col(contact, "last_name")))
