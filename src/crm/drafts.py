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


PLACEHOLDERS = ("first", "last", "name", "label", "greeting", "years")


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


def fill(template: str, contact, occasion, occ_date: date) -> str:
    """Fill a template's placeholders for this contact and occasion."""
    name = contact["name"]
    first = first_name(contact)
    years = occ_date.year - occasion["year"] if occasion["year"] else ""
    # A holiday's own greeting ("Merry Christmas"), else "Happy <label>"
    greeting = occasion["greeting"] if "greeting" in occasion.keys() else None
    return template.format_map(
        _SafeDict(
            first=first,
            last=_last(contact),
            name=name,
            label=occasion["label"],
            greeting=greeting or f"Happy {occasion['label']}",
            years=years,
        )
    )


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
