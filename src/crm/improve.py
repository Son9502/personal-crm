"""Improve a message with the local model (Ollama): fix typos, suggest versions, make it
shorter or warmer, or personalize it with what Carmen knows about them.

Nothing changes until you pick a suggestion (it's then an ordinary edit). Same privacy as
rewording: only to Ollama on this Mac (drafts.llm_problem), never a cloud model, and never
anything from your messages. What each mode sends:
- fix, versions, shorter, warmer: the message and their first name.
- personal: also a few facts (facts_for): family, what you call them, how you met, an age
  on a birthday, and,
  unless they're marked private (contacts.llm_private) or Settings says "basic", their
  about line, a reminder about them and a recent call or event. Never gift ideas, never
  dated notes, never message history.
- with "Match my style" on in Settings (versions, shorter, warmer, personal): a few messages
  you sent through Carmen yourself (style_examples), with every contact's and family member's name masked. Not
  Carmen's default greetings, not messages to private contacts, never anything from Messages.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from datetime import date, timedelta

from . import drafts, prefs
from .config import Settings
from .errors import UserError

MODES = ("fix", "versions", "shorter", "warmer", "personal")
TIMEOUT = 60
MAX_TEXT = 1000
VERSIONS = 3

_RULES = ("You edit short personal text messages someone is about to send to a friend or family member. "
          "Keep the language, the person's name, any emoji and the casual tone. "
          "Never add a greeting line, a sign-off, hashtags or quotation marks. ")
_ONLY = "Return only the message, nothing else."

_PROMPTS = {
    "fix": ("Fix only spelling mistakes, typos, grammar and punctuation that are clearly wrong. Keep every other "
            "word exactly as it is: do not reword, shorten, or add anything, and keep deliberate casual writing "
            "(lowercase, slang, abbreviations like 'u', 'fri' or 'lol': don't expand them). "
            "If nothing needs fixing, return it exactly as it is. "),
    "shorter": "Make it shorter: keep what it says, in fewer words. ",
    "warmer": "Make it warmer and more personal, in at most two sentences. ",
    "versions": (f"Write {VERSIONS} different versions of it: each says the same thing in its own words, "
                 "each about as long as the original. "),
    "personal": ("Write 2 versions. In each, keep the message as it is and add ONE short sentence (under 15 words) "
                 "that uses ONE of the facts below, a different fact in each version, the way a friend would. "
                 "Only say what the fact says: don't invent details, plans, people or feelings. "),
}
_SCHEMA = {"type": "object", "properties": {"versions": {"type": "array", "items": {"type": "string"}}},
           "required": ["versions"]}
_TEMPERATURE = {"fix": 0.0, "shorter": 0.6, "warmer": 0.7, "versions": 0.9, "personal": 0.8}


# ---------- what Carmen knows (personal) ----------

def facts_for(conn, contact_id: int, today: date, *, birthday: bool = False) -> list[dict]:
    """The facts Personalize may use, each {key, label (shown as "Used: …"), text (told to the
    model), markers (words that show it was used)}. See the module docstring for what's in."""
    c = conn.execute("SELECT * FROM contacts WHERE id = ?", (contact_id,)).fetchone()
    if c is None or c["kind"] != "person":
        return []
    level = prefs.load(conn)["personalize"]
    if level == "off":
        return []
    known = drafts.facts(conn, contact_id, today)
    who = drafts.first_name(c)
    partner_word = conn.execute("""SELECT COALESCE(label, relation) FROM relations WHERE contact_id = ?
                                   AND relation = 'partner' ORDER BY id LIMIT 1""", (contact_id,)).fetchone()
    out: list[dict] = []

    def add(key, label, text, markers):
        markers = [m for m in markers if m]
        if text:
            out.append({"key": key, "label": label, "text": text, "markers": markers})

    if known["partner"]:
        add("partner", f"partner {known['partner']}",
            f"{who}'s {partner_word[0] if partner_word else 'partner'} is {known['partner']} (not you)",
            re.split(r" and ", known["partner"]))
    if known["kids"]:
        add("kids", "kids' names", f"{who}'s kids: {known['kids']}", re.split(r", | and ", known["kids"]))
    if terms := drafts.split_terms(c["terms"]):
        add("term", f"calling them {terms[0] if len(terms) == 1 else ' or '.join(terms)}",
            f"You call {who} " + " or ".join(f"'{t}'" for t in terms) + " (use it instead of a new nickname)",
            terms)
    if birthday and known["age"]:
        add("age", f"turning {known['age']}", f"It's {who}'s birthday: they turn {known['age']}", [known["age"]])
    how = []
    if known["met_at"]:
        how.append(f"at {known['met_at']}")
    if known["years_known"]:
        how.append(f"{known['years_known']} years ago")
    if how:
        add("met", "how you met", f"You met {who} " + ", ".join(how),
            [known["met_at"], known["years_known"] and f"{known['years_known']} year"])
    if level == "all" and not c["llm_private"]:
        if c["notes"]:
            add("about", "about line", f"About {who}: {c['notes']}", _keywords(c["notes"]))
        r = conn.execute("""SELECT body FROM reminders WHERE contact_id = ? AND done_at IS NULL
                            AND due_on <= ? ORDER BY due_on DESC LIMIT 1""",
                         (contact_id, (today + timedelta(days=14)).isoformat())).fetchone()
        if r:
            add("reminder", "a reminder", f"You wanted to: {r['body']} (if you use it, ask; don't answer it)",
                _keywords(r["body"]))
        t = conn.execute("""SELECT day, kind FROM contact_touches WHERE contact_id = ? AND day >= ?
                            ORDER BY day DESC LIMIT 1""",
                         (contact_id, (today - timedelta(days=14)).isoformat())).fetchone()
        if t:
            ago = (today - date.fromisoformat(t["day"])).days
            how = {"call": "had a call", "in-person": "caught up in person"}.get(t["kind"], "were in touch")
            when = "today" if ago == 0 else "yesterday" if ago == 1 else f"{ago} days ago"
            add("touch", "your recent catch-up", f"You {how} {when}",
                ["call", "catch", "chat", "talk", "today", "yesterday", "earlier"])
        e = conn.execute("""SELECT e.name, e.day FROM events e JOIN event_people p ON p.event_id = e.id
                            WHERE p.contact_id = ? AND e.day BETWEEN ? AND ? ORDER BY e.day DESC LIMIT 1""",
                         (contact_id, (today - timedelta(days=60)).isoformat(), today.isoformat())).fetchone()
        if e:
            add("event", e["name"], f"You and {who} were both at {e['name']} on {e['day']}", _keywords(e["name"]))
    return out


_STOP = set("about after again also always been being from have just like more most much only really some "
            "still that their them then there these they this very what when where which while with would your "
            "ask how went the and for was year years first last time today week month day".split())


def _keywords(text: str) -> list[str]:
    """Words that show a fact was used: 4+ letters, not everyday ones."""
    return [w for w in dict.fromkeys(re.findall(r"[A-Za-zÀ-ÿ']{4,}", text.lower())) if w not in _STOP]


def used(facts: list[dict], original: str, suggestion: str) -> list[dict]:
    """The facts a suggestion brought in: one of their words is in it, and wasn't before."""
    before, after = original.lower(), suggestion.lower()
    return [{"key": f["key"], "label": f["label"]} for f in facts
            if any(m.lower() in after and m.lower() not in before for m in f["markers"])]


# ---------- your style ----------

STYLE_EXAMPLES = 5
STYLE_DAYS = 730
_MASK = "[name]"


def _names(c) -> list[str]:
    """A contact's name, nickname, first and last name and each word of them (3+ letters)."""
    words: set[str] = set()
    for v in (c["name"], c["nickname"], c["first_name"], c["last_name"]):
        if v:
            words.add(v.strip())
            words.update(re.findall(r"[^\W\d_][\w'-]*", v))
    return [w for w in words if len(w) >= 3]


def mask(text: str, names: list[str], *, any_case: list[str] = ()) -> str:
    """The text with known names replaced by [name]: `any_case` (who it was to: "maya" too)
    in any case, the rest only capitalised (so a friend called Hope doesn't hide "hope")."""
    every = [(n, re.IGNORECASE) for n in any_case] + [(n, 0) for n in names]
    for n, flags in sorted(every, key=lambda x: len(x[0]), reverse=True):
        n = n if flags else n[:1].upper() + n[1:]
        text = re.sub(rf"(?<!\w){re.escape(n)}(?!\w)", _MASK, text, flags=flags)
    return re.sub(r"\[name\](?:\s+\[name\])+", _MASK, text)


def style_examples(conn, today: date, *, limit: int = STYLE_EXAMPLES) -> list[str]:
    """Up to `limit` messages you wrote and sent through Carmen (newest first, last two years),
    with names masked: not default greetings, not to private contacts, no repeats, 10–300
    characters; contacts' and family names masked. Empty unless Settings → Suggestions → Match my style is on."""
    if prefs.load(conn)["match_style"] != "on":
        return []
    rows = conn.execute("""SELECT x.body, c.name, c.nickname, c.first_name, c.last_name
                           FROM outbox x JOIN contacts c ON c.id = x.contact_id
                           WHERE x.status = 'sent' AND (x.source IS NULL OR x.source != 'default')
                             AND NOT c.llm_private AND x.send_on >= ?
                           ORDER BY x.send_on DESC, x.id DESC LIMIT 200""",
                        ((today - timedelta(days=STYLE_DAYS)).isoformat(),)).fetchall()
    names = sorted({n for c in conn.execute("""SELECT name, nickname, first_name, last_name FROM contacts
                                               UNION ALL SELECT name, NULL, NULL, NULL FROM relations
                                               WHERE name IS NOT NULL""")
                    for n in _names(c)})                 # contacts and family not in Carmen
    out: list[str] = []
    for r in rows:
        body = " ".join((r["body"] or "").split())
        if 10 <= len(body) <= 300:
            m = mask(body, names, any_case=_names(r))
            if m.lower() not in (x.lower() for x in out):
                out.append(m)
        if len(out) == limit:
            break
    return out


def _proper_words(examples: list[str]) -> set[str]:
    """Capitalised words inside the examples' sentences (likely names and places)."""
    found = set()
    for e in examples:
        for m in re.finditer(r"(?<![.!?]\s)(?<!^)\b([A-Z][a-zà-ÿ'-]{2,})", e):
            found.add(m.group(1).lower())
    return found


def copied(examples: list[str], allowed: str, suggestion: str) -> bool:
    """Whether a suggestion took something from an example: the [name] mask, or a
    capitalised word from one that isn't in the message or the facts."""
    if _MASK in suggestion:
        return True
    low = suggestion.lower()
    return any(re.search(rf"\b{re.escape(w)}\b", low) and w not in allowed.lower() for w in _proper_words(examples))


# ---------- asking the model ----------

def _ask(settings: Settings, prompt: str, *, temperature: float, schema: dict | None = None) -> str:
    body = {"model": settings.ollama_model, "prompt": prompt, "stream": False,
            "options": {"temperature": temperature}}
    if schema:
        body["format"] = schema
    req = urllib.request.Request(f"{settings.ollama_url}/api/generate", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read())["response"]
    except TimeoutError:
        raise UserError(f"{settings.ollama_model} took over {TIMEOUT}s: try again, or a smaller model") from None
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UserError(f"Ollama doesn't have {settings.ollama_model}: ollama pull {settings.ollama_model}") \
                from None
        raise UserError(f"Ollama answered {exc.code}: try again") from None
    except (urllib.error.URLError, OSError):
        raise UserError(f"Couldn't reach Ollama at {settings.ollama_url}: is it running? "
                        "(open the Ollama app, or ollama serve)") from None
    except (KeyError, ValueError):
        raise UserError("Ollama's answer couldn't be read: try again") from None


def ready(settings: Settings) -> None:
    """Raise a UserError saying how to set it up, if Improve can't be used."""
    from . import demo
    if demo.active():
        raise UserError("The demo has no Ollama: Improve works in your own Carmen once Ollama is set up")
    if not settings.ollama_model:
        raise UserError("Improve needs Ollama on this Mac: install it from ollama.com, run ollama pull "
                        "llama3.2:3b, set CRM_OLLAMA_MODEL=llama3.2:3b in .env, then make restart")
    if problem := drafts.llm_problem(settings):
        raise UserError(problem.replace("drafts aren't reworded", "Improve is off"))


_PREFIX = re.compile(r"^\s*(here(?:'s| is)[^:\n]*:|sure[^:\n]*:|(?:new |fixed |rewritten )?message:)\s*",
                     re.IGNORECASE)


def tidy(text: str) -> str:
    """What the model wrote, without a "Here's your message:" or wrapping quotes."""
    t = _PREFIX.sub("", (text or "").strip()).strip()
    for a, b in (('"', '"'), ("“", "”")):     # not ' : "'cause it's" starts and ends with one
        inner = t[1:-1]
        if len(t) > 1 and t.startswith(a) and t.endswith(b) and a not in inner and b not in inner:
            t = inner.strip()
    return t


def keep(original: str, suggestion: str, first: str | None, mode: str) -> bool:
    """Whether a suggestion is worth showing: not empty, not the same, not far longer than
    the message (shorter: not longer at all), and still has their name if the message did."""
    if not suggestion or suggestion == original.strip():
        return False
    longest = len(original) * (1.0 if mode == "shorter" else 1.3 if mode == "fix" else 2.5) + 40 * (mode != "shorter")
    if len(suggestion) > longest:
        return False
    if first and first.lower() in original.lower() and first.lower() not in suggestion.lower():
        return False
    return True


def _versions(raw: str) -> list[str]:
    try:
        got = json.loads(raw)
        items = got.get("versions") if isinstance(got, dict) else got
        if isinstance(items, list):
            return [str(x) for x in items]
    except ValueError:
        pass
    return [line for line in (re.sub(r"^\s*(?:\d+[.)]|[-*•])\s*", "", x) for x in raw.splitlines()) if line.strip()]


def suggest(conn, settings: Settings, text: str, contact_id: int, mode: str, today: date, *,
            occasion: str | None = None, birthday: bool = False, on: date | None = None) -> dict:
    """Suggestions for this message to this person: {mode, model, suggestions: [{text, used:
    [{key, label}]}], unchanged (fix only: nothing to fix), style (how many of your messages
    it was shown)}. Nothing is saved. `on`: the day it
    goes (a birthday's age is the one they turn that day)."""
    if mode not in MODES:
        raise UserError(f"Mode must be one of: {', '.join(MODES)}")
    text = (text or "").strip()
    if not text:
        raise UserError("Write something first")
    if len(text) > MAX_TEXT:
        raise UserError(f"That's over {MAX_TEXT} characters: Improve is for short messages")
    ready(settings)
    c = conn.execute("SELECT * FROM contacts WHERE id = ?", (contact_id,)).fetchone()
    if c is None:
        raise UserError(f"No contact #{contact_id}")
    first = drafts.first_name(c) if c["kind"] == "person" else None
    facts = facts_for(conn, contact_id, on or today, birthday=birthday) if mode == "personal" else []
    if mode == "personal" and not facts:
        raise UserError(f"Carmen doesn't know enough about {first or c['name']} to personalize it yet: add family, "
                        "how you met or an about line" if prefs.load(conn)["personalize"] != "off"
                        else "Personalize is off in Settings → Suggestions")

    examples = style_examples(conn, today) if mode != "fix" else []
    prompt = _RULES + _PROMPTS[mode]
    if examples:
        prompt += ("Write it the way I write. Messages I've sent before (match their length, capitals, "
                   "punctuation, emoji and words; never copy what they say or who they're to):\n"
                   + "\n".join(f"- {e}" for e in examples) + "\n")
    if mode == "personal":
        prompt += "Facts:\n" + "\n".join(f"- {f['text']}" for f in facts) + "\n"
    prompt += f"They are: {first or 'a group chat'}.\n"
    if first and first.lower() in text.lower():
        prompt += f"Keep their name, {first}, in the message.\n"
    if occasion:
        prompt += f"It's for: {occasion}.\n"
    many = mode in ("versions", "personal")
    prompt += ("Reply as JSON: {\"versions\": [\"...\", \"...\"]}." if many else _ONLY) + f"\n\nMessage:\n{text}"
    raw = _ask(settings, prompt, temperature=_TEMPERATURE[mode], schema=_SCHEMA if many else None)
    found = [tidy(x) for x in (_versions(raw) if many else [raw])]
    out = []
    allowed = " ".join([text, first or "", occasion or ""] + [f["text"] for f in facts])
    for s in dict.fromkeys(found):
        if keep(text, s, first, mode) and not (examples and copied(examples, allowed, s)):
            out.append({"text": s, "used": used(facts, text, s) if facts else []})
    return {"mode": mode, "model": settings.ollama_model, "suggestions": out[:VERSIONS],
            "unchanged": mode == "fix" and any(s == text for s in found), "style": len(examples)}


def for_message(conn, settings: Settings, outbox_id: int, mode: str, today: date) -> dict:
    """suggest() for an unsent message: its text, who it's for, and its occasion."""
    m = conn.execute("""SELECT x.body, x.status, x.contact_id, x.label, x.send_on, o.kind, o.label AS o_label
                        FROM outbox x LEFT JOIN occasions o ON o.id = x.occasion_id WHERE x.id = ?""",
                     (outbox_id,)).fetchone()
    if m is None:
        raise UserError(f"No message #{outbox_id}")
    if m["status"] not in ("draft", "approved", "failed"):
        raise UserError(f"#{outbox_id} is {m['status']}: only unsent messages can change")
    return suggest(conn, settings, m["body"], m["contact_id"], mode, today,
                   occasion=m["o_label"] or m["label"], birthday=m["kind"] == "birthday",
                   on=max(today, date.fromisoformat(m["send_on"])))
