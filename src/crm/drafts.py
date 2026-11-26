"""Turn an occasion into a message draft: template first, optional local-LLM polish."""

from __future__ import annotations

import json
import urllib.request
from datetime import date

from .config import Settings

DEFAULT_TEMPLATES = {
    "birthday": "Happy birthday, {first}! Hope it's a great one 🎉",
    "anniversary": "Happy anniversary, {first}! Wishing you both the best.",
    "holiday": "{greeting}, {first}! Hope you're doing well.",
    "custom": "Thinking of you, {first}. Happy {label}!",
}


GREETINGS = {
    "Christmas": "Merry Christmas",
    "Christmas Eve": "Merry Christmas Eve",
    "New Year": "Happy New Year",
    "New Year's Eve": "Happy New Year's Eve",
}


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:  # unknown {placeholders} stay as-is
        return "{" + key + "}"


def render(contact, occasion, occ_date: date) -> str:
    name = contact["name"]
    first = "everyone" if contact["kind"] == "group" else name.split()[0]
    years = occ_date.year - occasion["year"] if occasion["year"] else ""
    template = occasion["template"] or DEFAULT_TEMPLATES[occasion["kind"]]
    return template.format_map(
        _SafeDict(
            first=first,
            name=name,
            label=occasion["label"],
            greeting=GREETINGS.get(occasion["label"], f"Happy {occasion['label']}"),
            years=years,
        )
    )


def polish_with_llm(draft: str, contact, occasion, settings: Settings) -> str:
    """Optionally rewrite the draft with a local Ollama model. Falls back to the template.

    Privacy: only first name, occasion label and your notes are sent, and only to
    localhost. Never message history.
    """
    if not settings.ollama_model:
        return draft
    prompt = (
        "Rewrite this short text message so it sounds warm, casual and personal. "
        "Keep it under 40 words, no hashtags, return only the message.\n"
        f"Occasion: {occasion['label']}\n"
        f"Recipient: {contact['name'].split()[0] if contact['kind'] == 'person' else 'a group chat'}\n"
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
