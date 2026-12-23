"""Turn an occasion into a message draft: template first, optional local-LLM polish."""

from __future__ import annotations

import json
import string
import urllib.parse
import urllib.request
from datetime import date

from .config import Settings

DEFAULT_TEMPLATES = {
    "birthday": "Happy birthday, {first}! Hope it's a great one 🎉",
    "anniversary": "Happy anniversary, {first}! Wishing you both the best.",
    "holiday": "{greeting}, {first}! Hope you're doing well.",
    "custom": "Thinking of you, {first}. Happy {label}!",
}


PLACEHOLDERS = ("first", "last", "name", "label", "greeting", "years",
                "partner", "kids", "age", "nth", "years_known", "met_at", "term")
# Placeholders that some people have no value for. A message that needs one they don't
# have isn't used for them (see messages.compose): never "Merry Christmas, Kofi,  and !".
MAY_BE_EMPTY = ("years", "partner", "kids", "age", "nth", "years_known", "met_at", "term")
MAX_TERMS = 5
MAX_TERM_LENGTH = 30


def split_terms(text: str | None) -> list[str]:
    """What you call them, from "bro, king": the words in order, no repeats or blanks."""
    return list(dict.fromkeys(t for t in (" ".join(x.split()) for x in (text or "").split(",")) if t))


def check_terms(text: str) -> str | None:
    """The terms as stored ("bro, king"), or None for none; ValueError if they won't do."""
    terms = split_terms(text)
    if len(terms) > MAX_TERMS:
        raise ValueError(f"At most {MAX_TERMS} words for what you call them")
    for t in terms:
        if len(t) > MAX_TERM_LENGTH:
            raise ValueError(f"{t[:20]}… is too long: a word or two each")
        if "{" in t or "}" in t:
            raise ValueError("What you call them can't have { or }")
    return ", ".join(terms) or None


def check_terms_or_error(text: str) -> str | None:
    """check_terms, as a UserError."""
    from .errors import UserError
    try:
        return check_terms(text)
    except ValueError as exc:
        raise UserError(str(exc)) from None


def pick_term(terms: list[str], occ_date: date) -> str:
    """One of them for this date: a different one on different dates, the same on redraft."""
    return terms[occ_date.toordinal() % len(terms)] if terms else ""


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:  # unknown {placeholders} stay as-is
        return "{" + key + "}"


def check_template(text: str) -> None:
    """Raise ValueError if `text` has an unknown {placeholder} or a stray brace."""
    try:
        fields = [f for _, f, _, _ in string.Formatter().parse(text) if f is not None]
    except ValueError:
        raise ValueError("Unmatched { or } in the message: write {{ or }} for a literal "
                         "brace") from None
    unknown = sorted({f for f in fields if f not in PLACEHOLDERS})
    if unknown:
        raise ValueError(f"Unknown placeholder {{{unknown[0]}}}. Available: "
                         + " ".join(f"{{{p}}}" for p in PLACEHOLDERS))


def first_name(contact) -> str:
    """What {first} becomes: the nickname if set, else their first name (set, or the
    first word of the name); "everyone" for a group chat without a nickname."""
    from . import names
    nickname = contact.get("nickname") if hasattr(contact, "get") else contact["nickname"]
    if nickname:
        return nickname
    return "everyone" if contact["kind"] == "group" else names.first(contact) or contact["name"]


def _last(contact) -> str:
    """What {last} becomes: their last name (set, or the last word of a name of two words
    or more); empty for a one-word name or a group chat."""
    from . import names
    return names.last(contact) or ""


def ordinal(n: int) -> str:
    """1 -> "1st", 2 -> "2nd", 11 -> "11th", 21 -> "21st", 112 -> "112th"."""
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _and(words: list[str]) -> str:
    """"Ava", "Ava and Leo", "Ava, Leo and Mia"; "" for none."""
    return words[0] if len(words) == 1 else (", ".join(words[:-1]) + " and " + words[-1] if words else "")


def _whole_years(since: date, on: date) -> int:
    return on.year - since.year - ((on.month, on.day) < (since.month, since.day))


def facts(conn, contact_id: int, occ_date: date) -> dict[str, str]:
    """What {partner}, {kids}, {age}, {years_known}, {met_at} and {term} become for this
    person on this day, from what Carmen already knows (family, their birthday, how you met,
    what you call them). Empty when it isn't known. Never anything from messages."""
    c = conn.execute("SELECT * FROM contacts WHERE id = ?", (contact_id,)).fetchone()
    out = dict.fromkeys(("partner", "kids", "age", "years_known", "met_at", "term"), "")
    if c is None:
        return out
    out["term"] = pick_term(split_terms(c["terms"]), occ_date)      # a group chat can have one too ("fam")
    if c["kind"] != "person":
        return out
    people: dict[str, list[str]] = {"partner": [], "child": []}
    for r in conn.execute("""SELECT r.relation, r.name, o.name AS o_name, o.nickname, o.first_name, o.kind
                             FROM relations r LEFT JOIN contacts o ON o.id = r.other_id
                             WHERE r.contact_id = ? AND r.relation IN ('partner', 'child') ORDER BY r.id""",
                          (contact_id,)):
        if r["o_name"]:
            who = first_name({"name": r["o_name"], "nickname": r["nickname"], "first_name": r["first_name"],
                              "kind": r["kind"]})
        else:
            who = ((r["name"] or "").split() or [""])[0]
        if who:
            people[r["relation"]].append(who)
    out["partner"], out["kids"] = _and(people["partner"]), _and(people["child"])

    born = conn.execute("""SELECT month, day, year FROM occasions WHERE contact_id = ? AND kind = 'birthday'
                           AND year IS NOT NULL ORDER BY id DESC LIMIT 1""", (contact_id,)).fetchone()
    if born:
        leap_day = (born["month"], born["day"]) == (2, 29)       # counts from Feb 28 in other years
        try:
            age = _whole_years(date(born["year"], born["month"], 28 if leap_day else born["day"]), occ_date)
        except ValueError:
            age = -1
        out["age"] = str(age) if age >= 0 else ""

    met_on = c["met_on"] or ""
    if met_on[:4].isdigit():
        parts = [int(p) for p in met_on.split("-")]
        since = date(parts[0], parts[1] if len(parts) > 1 else 1, parts[2] if len(parts) > 2 else 1)
        known = _whole_years(since, occ_date) if len(parts) > 1 else occ_date.year - parts[0]
        out["years_known"] = str(known) if known >= 1 else ""
    place = c["met_place"]
    if not place and c["met_event_id"]:
        e = conn.execute("SELECT place FROM events WHERE id = ?", (c["met_event_id"],)).fetchone()
        place = e["place"] if e else None
    out["met_at"] = place or ""
    return out


def values(contact, occasion, occ_date: date, known: dict[str, str] | None = None) -> dict[str, object]:
    """Every placeholder's value for this contact and occasion (`known`: from facts())."""
    years = occ_date.year - occasion["year"] if occasion["year"] else ""
    # A holiday's own greeting ("Merry Christmas"), else "Happy <label>"
    greeting = occasion["greeting"] if "greeting" in occasion.keys() else None
    return {
        "first": first_name(contact),
        "last": _last(contact),
        "name": contact["name"],
        "label": occasion["label"],
        "greeting": greeting or f"Happy {occasion['label']}",
        "years": years,
        "nth": ordinal(years) if isinstance(years, int) and years > 0 else "",
        **dict.fromkeys(("partner", "kids", "age", "years_known", "met_at", "term"), ""),
        **(known or {}),
    }


def needs(template: str, vals: dict[str, object]) -> list[str]:
    """The placeholders this template uses that have no value here, in order: why it can't
    be used for this person. A template that won't parse needs nothing (it's left as is)."""
    try:
        fields = [f for _, f, _, _ in string.Formatter().parse(template) if f]
    except ValueError:
        return []
    return list(dict.fromkeys(f for f in fields if f in MAY_BE_EMPTY and vals.get(f, "") == ""))


def fill(template: str, contact, occasion, occ_date: date, known: dict[str, str] | None = None) -> str:
    """Fill a template's placeholders for this contact and occasion."""
    return template.format_map(_SafeDict(values(contact, occasion, occ_date, known)))


def render(contact, occasion, occ_date: date) -> str:
    """The occasion's own template, else the default for its kind."""
    template = occasion["template"] or DEFAULT_TEMPLATES[occasion["kind"]]
    return fill(template, contact, occasion, occ_date)


def llm_problem(settings: Settings) -> str | None:
    """Why the configured model won't be used, or None. Rewording sends names and notes,
    so it only goes to Ollama on this Mac, and never to an Ollama cloud model, unless
    CRM_OLLAMA_ALLOW_REMOTE=1."""
    if not settings.ollama_model or settings.ollama_allow_remote:
        return None
    host = urllib.parse.urlparse(settings.ollama_url).hostname or ""
    if host not in ("127.0.0.1", "localhost", "::1"):
        return (f"CRM_OLLAMA_URL points away from this Mac ({host}); drafts aren't reworded. "
                "Set CRM_OLLAMA_ALLOW_REMOTE=1 if that's really what you want")
    name = settings.ollama_model.lower()
    if name.endswith("-cloud") or name.endswith(":cloud") or ":cloud" in name:
        return (f"{settings.ollama_model} is an Ollama cloud model (runs on Ollama's servers); "
                "drafts aren't reworded. Use a local model, or set CRM_OLLAMA_ALLOW_REMOTE=1")
    return None


def polish_with_llm(draft: str, contact, occasion, settings: Settings) -> str:
    """Optionally rewrite the draft with a local Ollama model. Falls back to the template.

    Privacy: only first name, occasion label and your notes are sent, and only to
    localhost. Never message history.
    """
    if not settings.ollama_model or llm_problem(settings):
        return draft
    prompt = (
        "Rewrite this short text message so it sounds warm, casual and personal. "
        "Keep it under 40 words, no hashtags, return only the message.\n"
        f"Occasion: {occasion['label']}\n"
        f"Recipient: {first_name(contact) if contact['kind'] == 'person' else 'a group chat'}\n"
        f"My notes about them: {contact['notes'] or 'none'}\n"
        f"Draft: {draft}"
    )
    payload = json.dumps(
        {"model": settings.ollama_model, "prompt": prompt, "stream": False}
    ).encode()
    req = urllib.request.Request(
        f"{settings.ollama_url}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            text = json.loads(resp.read())["response"].strip().strip('"')
            return text or draft
    except Exception:
        return draft
