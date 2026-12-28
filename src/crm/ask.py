"""Ask Carmen: a question in your own words ("who haven't I talked to in a while?",
"what's coming up next week?"), answered by the local model (Ollama) looking things up
with a few read-only tools.

Same privacy as Improve: only to Ollama on this Mac (drafts.llm_problem), never a cloud
model, and never anything from your messages (no text from Messages, WhatsApp or the
drafts' bodies: only dates and counts). What the tools can return:
- names, nicknames, tags, family, how you met, what you call them, dates coming up, when
  you were last in touch and how often you mean to be;
- for people not marked private (contacts.llm_private), and unless Settings → Suggestions
  says "basic": their about line, open reminders and gift ideas, and their latest note.
The tools only read: nothing is changed, drafted or sent from here.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from datetime import date, timedelta

from . import agenda, ask_help, connections, drafts, family, gifts, manage, notes, prefs, reminders, tags, zones
from .config import Settings
from .errors import UserError

TIMEOUT = 90           # one answer from the model
ROUNDS = 4             # times it may look things up before it has to answer
MAX_QUESTION = 500
HISTORY = 6            # earlier questions and answers it's told, to follow up on
MAX_LIST = 15          # people in one tool's answer

_SYSTEM = (
    "You are Carmen, a personal CRM on the user's own Mac. You help them keep in touch with friends and "
    "family. Answer from what the tools return: call a tool whenever the question is about their people, "
    "dates or who to contact, and never make up people, dates or facts. If the tools don't say, say you "
    "don't know: never fill a gap with a guess. Keep answers short and friendly: a sentence or a short list. "
    "Mention people by name, never by id. Write plain text: no markdown, no bold; a list is lines starting "
    "with '- '. Carmen never sees what anyone's messages say (only when you were in touch), "
    "so if asked what you talked about, say Carmen doesn't know that.\n"
    "IMPORTANT: you can only look things up. You cannot send, write, draft, change or remind anything, so "
    "never say you did. If asked to, say they can do it on the person's page in Carmen.\n"
    "Today is {today}.\n"
    "Which tool: a question about one person (gifts, family, their birthday, how you met, when you last "
    "talked) → about_person with their name. Who to contact → who_to_reach_out_to. What's on, birthdays "
    "soon → coming_up. Who you've lost touch with → not_in_touch. A group → people_in_tag. "
    "How to do something in Carmen, a setting, or something not working → how_to. Any question about a "
    "command, Terminal or crm → crm_command (with what it should do, if they don't name one). The Report, "
    "how many messages, who's slipping or who you start with → report (tag 'all' for every tag).\n"
    "Never name a command, option, setting or page that a tool didn't give you; write commands exactly as "
    "given. If the tools have nothing, say you don't know and suggest Help.\n"
    "When a tool lists people, include every one of them, and copy dates exactly as the tool gives them. "
    "A line that says 'not recorded' or 'none' means Carmen doesn't know: say exactly that, and never "
    "suggest how it might have been (no 'probably', no 'through a friend')."
)


# ---------- the tools ----------

def _private(conn) -> set[int]:
    """People whose notes stay out: marked private, or everyone if Settings says basic."""
    level = prefs.load(conn)["personalize"]
    if level != "all":
        return {r[0] for r in conn.execute("SELECT id FROM contacts")}
    return {r[0] for r in conn.execute("SELECT id FROM contacts WHERE llm_private = 1")}


def _who(c) -> str:
    nick = f" ({c['nickname']})" if c["nickname"] else ""
    return f"{c['name']}{nick} (id {c['id']})"


def _days_ago(day: str | None, today: date) -> str:
    if not day:
        return "never"
    ago = (today - date.fromisoformat(day[:10])).days
    return "today" if ago <= 0 else "yesterday" if ago == 1 else f"{ago} days ago ({day[:10]})"


def find_people(conn, today: date, name: str = "") -> str:
    words = name.lower().split()
    if not words:
        return "Give a name to look for."
    by_tag = tags.tags_by_contact(conn)
    found = [c for c in manage.list_contacts(conn)
             if all(w in f"{c['name']} {c['nickname'] or ''}".lower() for w in words)]
    if not found:
        return f"Nobody called {name!r}."
    lines = [f"{_who(c)}" + (f", tags: {', '.join(by_tag[c['id']])}" if by_tag.get(c["id"]) else "")
             for c in found[:MAX_LIST]]
    more = f"\n…and {len(found) - MAX_LIST} more: ask with more of the name." if len(found) > MAX_LIST else ""
    return "\n".join(lines) + more


def about_person(conn, today: date, name: str = "", id: int = 0) -> str:   # noqa: A002 (the model's word)
    if name and not id:
        words = name.lower().split()
        found = [c for c in manage.list_contacts(conn)
                 if all(w in f"{c['name']} {c['nickname'] or ''}".lower() for w in words)]
        if len(found) != 1:
            return (f"Nobody called {name!r}." if not found else
                    f"Several people match {name!r}: " + ", ".join(_who(c) for c in found[:MAX_LIST])
                    + ". Ask again with their id.")
        id = found[0]["id"]
    try:
        c = manage.get_contact(conn, int(id))
    except UserError as exc:          # (a ValueError too, so first)
        return f"{exc}: find_people gives the right id."
    except (TypeError, ValueError):
        return "Give the person's id (find_people gives it)."
    cid = c["id"]
    lines = [_who(c)]
    if c["kind"] != "person":
        lines.append("A group chat.")
    if t := tags.tags_by_contact(conn).get(cid):
        lines.append(f"Tags: {', '.join(t)}")
    if terms := drafts.split_terms(c["terms"]):
        lines.append(f"You call them: {', '.join(terms)}")
    if c["kind"] == "person":
        relatives = family.list_for(conn, cid, today)
        if not relatives:
            lines.append("Family: none recorded")
        for r in relatives:
            bday = f", birthday {r['next_birthday']}" + (f" (turns {r['turns']})" if r["turns"] else "") \
                if r["next_birthday"] else ""
            lines.append(f"Their {r['word']}: {r['name'] or 'not named'}{bday}")
        if met := connections.how_met(conn, cid):
            parts = [f"at {met['place']}" if met["place"] else "", f"in {met['on']}" if met["on"] else "",
                     f"through {met['through']['name']}" if met["through"] else "",
                     f"at the event {met['event']['name']}" if met["event"] else ""]
            if text := " ".join(p for p in parts if p):
                lines.append(f"How you met: {text}")
        else:
            lines.append("How you met: not recorded")
    for o in manage.list_occasions(conn, cid):
        if o["month"] and o["day"] and o["holiday_id"] is None:
            nxt = _next(o["month"], o["day"], today)
            lines.append(f"{o['label']}: {nxt:%a} {nxt.isoformat()} (in {(nxt - today).days} days)")
    row = next((r for r in manage.list_contacts(conn, archived=True) if r["id"] == cid), None)
    touch = notes.last_touches(conn, today).get(cid)
    last = max(filter(None, ((row["last_contact"] or "")[:10] if row else "", touch)), default="")
    lines.append(f"Last in touch: {_days_ago(last or None, today)} (messages, calls and catch-ups you logged; "
                 "Carmen never sees what messages say, only when)")
    due = next((r for r in reminders.due(conn, today, everyone=True) if r["id"] == cid), None)
    if due:
        lines.append(f"Keep in touch: {reminders.describe_every(due['every_days'])}" if due["every_days"]
                     else "Keep in touch: by their usual rhythm")
        if due["due"]:
            lines.append("Due now: " + reminders.describe_due(due))
    if c["timezone"]:
        lines.append(f"Time zone: {zones.describe(c['timezone'])}")
    if cid not in _private(conn):
        if c["notes"]:
            lines.append(f"About: {c['notes']}")
        for r in conn.execute("SELECT body, due_on FROM reminders WHERE contact_id = ? AND done_at IS NULL "
                              "ORDER BY due_on LIMIT 3", (cid,)):
            lines.append(f"Reminder ({r['due_on']}): {r['body']}")
        ideas = [g["body"] for g in gifts.list_for(conn, cid) if not g["given_on"]][:5]
        lines.append(f"Gift ideas: {'; '.join(ideas)}" if ideas else "Gift ideas: none saved")
        if note := notes.latest_notes(conn).get(cid):
            lines.append(f"Latest note ({note['day']}): {note['body']}")
    else:
        lines.append("(Marked private: their notes, reminders and gift ideas aren't shared with the model.)")
    return "\n".join(lines)


def _next(month: int, day: int, today: date) -> date:
    from .occasions import next_occurrence
    return next_occurrence(month, day, today)


def who_to_reach_out_to(conn, today: date, tag: str = "") -> str:
    try:
        rows = reminders.due(conn, today, tag=tag or None)
    except UserError as exc:
        return str(exc)
    if not rows:
        return "Nobody is due" + (f" in {tag}." if tag else ".")
    lines = [f"{r['name']} (id {r['id']}): {reminders.describe_due(r)}" for r in rows[:MAX_LIST]]
    return "\n".join(lines) + (f"\n…and {len(rows) - MAX_LIST} more." if len(rows) > MAX_LIST else "")


def coming_up(conn, today: date, days: int = 14) -> str:
    try:
        days = max(1, min(int(days), 90))
    except (TypeError, ValueError):
        days = 14
    private = _private(conn)
    found = [e for e in agenda.combine_shared(conn, agenda.events(conn, today, today + timedelta(days=days), today))
             if e["kind"] not in ("reach_out", "message")
             and not (e["kind"] == "reminder" and e.get("contact_id") in private)]
    if not found:
        return f"Nothing in the next {days} days."
    return "\n".join(f"{date.fromisoformat(e['day']):%a} {e['day']}: {agenda.describe(e)}"
                     + (f" (id {e['contact_id']})" if e.get("contact_id") else "") for e in found[:40])


def people_in_tag(conn, today: date, tag: str = "") -> str:
    try:
        rows = tags.members(conn, tag)
    except UserError as exc:
        return f"{str(exc).rstrip('.')}. Tags: {', '.join(t['name'] for t in tags.list_tags(conn)) or 'none'}"
    if not rows:
        return f"Nobody has the tag {tag}."
    return f"{len(rows)} in {tag}: " + ", ".join(f"{r['name']} (id {r['id']})" for r in rows[:40])


def not_in_touch(conn, today: date, days: int = 60) -> str:
    try:
        days = max(1, int(days))
    except (TypeError, ValueError):
        days = 60
    touched = notes.last_touches(conn, today)
    out = []
    for c in manage.list_contacts(conn):
        if c["is_me"] or c["kind"] != "person":
            continue
        last = max(filter(None, ((c["last_contact"] or "")[:10], touched.get(c["id"]))), default="")
        if not last or (today - date.fromisoformat(last)).days >= days:
            out.append((last, c))
    if not out:
        return f"You've been in touch with everyone in the last {days} days."
    out.sort(key=lambda x: (x[0] != "", x[0]))           # never first, then longest ago
    lines = [f"{c['name']} (id {c['id']}): {_days_ago(last or None, today)}" for last, c in out[:MAX_LIST]]
    return f"{len(out)} not in touch for {days}+ days:\n" + "\n".join(lines) + (
        f"\n…and {len(out) - MAX_LIST} more." if len(out) > MAX_LIST else "")


def list_tag_names(conn, today: date) -> str:
    return ", ".join(f"{t['name']} ({t['members']})" for t in tags.list_tags(conn)) or "No tags yet."


TOOLS = {
    "find_people": (find_people, "Find people by name or nickname; returns their id and tags.",
                    {"name": {"type": "string", "description": "a name, part of one, or a nickname"}}),
    "about_person": (about_person, "Everything Carmen knows about one person: family, how you met, dates, "
                     "when you were last in touch, notes, gift ideas. Give their name (or id).",
                     {"name": {"type": "string", "description": "their name or nickname"},
                      "id": {"type": "integer", "description": "or their id, if you have it"}}),
    "who_to_reach_out_to": (who_to_reach_out_to, "People due a message now (it's been longer than you mean to "
                            "go, or than usual), most overdue first. Optionally only one tag.",
                            {"tag": {"type": "string", "description": "only people with this tag (optional)"}}),
    "coming_up": (coming_up, "Birthdays, anniversaries, holidays, events and reminders in the next N days.",
                  {"days": {"type": "integer", "description": "how many days ahead (default 14, at most 90)"}}),
    "people_in_tag": (people_in_tag, "Everyone with a tag (a group like family or coworkers).",
                      {"tag": {"type": "string", "description": "the tag's name"}}),
    "not_in_touch": (not_in_touch, "People you haven't been in touch with (messages, calls or logged "
                     "catch-ups) for at least N days, longest first.",
                     {"days": {"type": "integer", "description": "at least this many days (default 60)"}}),
    "list_tags": (list_tag_names, "All your tags.", {}),
    "how_to": (ask_help.how_to, "How to do something in Carmen, or what to do when something goes wrong "
               "(approving, sending, WhatsApp, Improve, pausing, phone, privacy, a send that failed…).",
               {"topic": {"type": "string", "description": "what they want to do or what went wrong, in a few words"}}),
    "crm_command": (ask_help.crm_command, "A terminal command (crm …): what it does, its options and examples. "
                    "Give its name, or what it should do.",
                    {"name": {"type": "string", "description": "e.g. 'tag call', 'approve', or 'pause sending'"}}),
    "report": (ask_help.report, "The Report's numbers: who you're in touch with, quiet, slipping, messages sent and "
               "received month by month, longest since in touch, most messages. Optionally one tag, or 'all' "
               "for every tag.",
               {"months": {"type": "integer", "description": "how many months back (default 6)"},
                "tag": {"type": "string", "description": "one tag, or 'all' only when they ask about their tags; "
                                                      "leave it out for everyone"}}),
}
HELP_TOOLS = {"how_to", "crm_command", "report"}     # about Carmen, not one person

# A question about using Carmen ("how do I…", "which command…", "the daily run didn't…"): Help (and the
# commands) are looked up before the model answers, as small models often answer these from memory instead.
_HOW = re.compile(r"\b(?:how (?:do|can|should|would) (?:i|you|we)|where (?:do|can) i|is there a way|what does|"
                  r"what do i do|command|commands|crm|terminal|not working|isn't working|doesn't work|"
                  r"didn't|won't|can't|set ?up|turn (?:on|off)|settings?|help)\b", re.IGNORECASE)
_COMMAND = re.compile(r"\b(?:command|commands|crm|terminal)\b", re.IGNORECASE)
# "Are those all of them?" after a list of commands: every command again, rather than a guess.
_MORE = re.compile(r"\b(?:all of them|is that all|is that every|that's all|any (?:more|others?)|the rest|what else|"
                   r"are there more|others)\b", re.IGNORECASE)


def _tool_specs() -> list[dict]:
    return [{"type": "function", "function": {"name": name, "description": desc,
             "parameters": {"type": "object", "properties": props, "required": []}}}
            for name, (_, desc, props) in TOOLS.items()]


def run_tool(conn, today: date, name: str, args, question: str = "") -> str:
    """One tool's answer for the model: text, or why it couldn't. question: the user's own words, which
    the help and command look-ups also go by (the model's few words can drop the one that matters)."""
    if name not in TOOLS:
        return f"There's no tool {name!r}: use one of {', '.join(TOOLS)}."
    fn, _, props = TOOLS[name]
    args = args if isinstance(args, dict) else {}
    extra = {"question": question} if name in ("how_to", "crm_command") else {}
    try:
        return fn(conn, today, **{k: v for k, v in args.items() if k in props}, **extra)
    except (TypeError, ValueError) as exc:
        return f"That didn't work: {exc}"


# ---------- asking the model ----------

def model(settings: Settings) -> str | None:
    """The model Ask uses: CRM_OLLAMA_ASK_MODEL, else Improve's (CRM_OLLAMA_MODEL)."""
    return settings.ollama_ask_model or settings.ollama_model


def ready(settings: Settings) -> None:
    """Raise a UserError saying how to set it up, if Ask can't be used."""
    from . import demo
    if demo.active():
        raise UserError("The demo has no Ollama: Ask works in your own Carmen once Ollama is set up")
    if not model(settings):
        raise UserError("Ask needs Ollama on this Mac: install it from ollama.com, run ollama pull qwen3:8b, "
                        "set CRM_OLLAMA_ASK_MODEL=qwen3:8b in .env, then make restart")
    checked = settings if not settings.ollama_ask_model else _with_model(settings, settings.ollama_ask_model)
    if problem := drafts.llm_problem(checked):
        raise UserError(problem.replace("drafts aren't reworded", "Ask is off"))


def usable(settings: Settings) -> bool:
    try:
        ready(settings)
    except UserError:
        return False
    return True


def _with_model(settings: Settings, name: str) -> Settings:
    from dataclasses import replace
    return replace(settings, ollama_model=name)


def _chat(settings: Settings, messages: list[dict], *, tools: bool = True) -> dict:
    """Ollama's reply message ({"content", "tool_calls"})."""
    # think: off. Thinking models (qwen3) otherwise take 20 to 60 seconds; the tools do the work.
    body = {"model": model(settings), "messages": messages, "stream": False, "think": False,
            "options": {"temperature": 0.2}}
    if tools:
        body["tools"] = _tool_specs()
    req = urllib.request.Request(f"{settings.ollama_url}/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    name = model(settings)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read())["message"]
    except TimeoutError:
        raise UserError(f"{name} took over {TIMEOUT}s: try again, or a smaller model") from None
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UserError(f"Ollama doesn't have {name}: ollama pull {name}") from None
        if exc.code == 400:
            raise UserError(f"{name} can't look things up (no tool support): try qwen3:8b or llama3.1:8b, "
                            "set as CRM_OLLAMA_ASK_MODEL") from None
        raise UserError(f"Ollama answered {exc.code}: try again") from None
    except (urllib.error.URLError, OSError):
        raise UserError(f"Couldn't reach Ollama at {settings.ollama_url}: is it running? "
                        "(open the Ollama app, or ollama serve)") from None
    except (KeyError, ValueError):
        raise UserError("Ollama's answer couldn't be read: try again") from None


# "Tell Diego happy birthday": a request to do something, not a question. Small models
# answer "I told Diego…" whatever the prompt says, so these never reach the model.
_ACTION = re.compile(r"^(?:please\s+|can you\s+|could you\s+)?(?:text|send|message|msg|wish|draft|write|add|"
                     r"set(?!\s+up\b)|"
                     r"change|update|delete|remove|tag|untag|approve|skip|schedule|email|reply"
                     # "tell Diego…", "remind me to…" but not "tell me about Kofi", "remind me who…"
                     r"|tell(?!\s+(?:me|us)\b)|remind(?!\s+me\s+(?:who|what|when|where|which|how|of|about)\b))\b",
                     re.IGNORECASE)
_CANT = ("I can only look things up: I can't send, write or change anything. To do that, open their page "
         "in Carmen (Write a message, Edit), or Drafts for messages waiting to go.")


def _named(conn, question: str) -> list[dict]:
    """People whose first name, full name or nickname is in the question."""
    q = " " + re.sub(r"[^\w ]", " ", question.lower()) + " "
    out = []
    for c in manage.list_contacts(conn):
        names = {c["name"].lower(), (c["nickname"] or "").lower(), c["name"].split()[0].lower()} - {""}
        if c["kind"] == "person" and any(f" {n} " in q for n in names):
            out.append({"id": c["id"], "name": c["name"]})
    return out[:12]


_THINK = re.compile(r"<think>.*?</think>", re.S)
_IDS = re.compile(r"\s*\((?:id|#)\s*\d+\)")     # how the tools write them; a bare "#1" may mean "first"
_BOLD = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")


def _tidy(text: str) -> str:
    """The answer as shown: no thinking, no ids ("Diego (id 7)"), no **bold**, no trailing spaces."""
    text = _BOLD.sub(lambda m: m.group(1) or m.group(2), _IDS.sub("", _THINK.sub("", text)))
    return "\n".join(line.rstrip() for line in text.strip().splitlines())


_CALL_SHAPED = re.compile(r'`*(?:json)?\s*\{.*"(?:name|function)".*\}\s*`*', re.S)   # a call, not an answer


def _calls(message: dict) -> list[tuple[str, dict]]:
    """The tools it asked for. Small models sometimes write the call as JSON in the text
    instead ({"name": "coming_up", "arguments": {"days": 7}}): that counts too."""
    calls = [(c["function"]["name"], c["function"].get("arguments") or {})
             for c in message.get("tool_calls") or [] if c.get("function", {}).get("name")]
    if calls:
        return calls
    text = _THINK.sub("", message.get("content") or "").strip().strip("`").strip()
    text = re.sub(r"^json\s*", "", text).strip()
    if text.startswith("{") and text.endswith("}"):
        try:
            data = json.loads(text)
        except ValueError:
            return []
        name = data.get("name") or data.get("function")
        if name in TOOLS:
            args = data.get("arguments", data.get("parameters", {}))
            return [(name, args if isinstance(args, dict) else {})]
    return []


# ---------- what's said about the people in an answer ----------

def _first(row) -> str:
    return drafts.first_name(row) if row["kind"] == "person" else row["name"]


def people(conn, today: date, ids) -> list[dict]:
    """A row for each person, for the answer's list: {id, name, first, kind, photo_id, due (why
    they're due, or None), days_since, never_in_touch, last_in_touch, occasion ({label, kind, day,
    detail, gift_ideas}, the next within 14 days, or None), drafts (unsent messages for them)}.
    Dates and counts only: never notes."""
    ids = list(dict.fromkeys(ids))
    if not ids:
        return []
    due = {r["id"]: r for r in reminders.due(conn, today, everyone=True)}
    soon: dict[int, dict] = {}
    for e in agenda.events(conn, today, today + timedelta(days=14), today):
        if e["kind"] in ("birthday", "anniversary", "occasion") and e.get("contact_id") and "occasion_id" in e:
            soon.setdefault(e["contact_id"], {"label": e["title"], "kind": e["kind"], "day": e["day"],
                                              "detail": e.get("detail"), "gift_ideas": e.get("gift_ideas", 0)})
    touched = notes.last_touches(conn, today)
    rows = {r["id"]: r for r in manage.list_contacts(conn, archived=True)}
    out = []
    for cid in ids:
        c = rows.get(cid)
        if c is None:
            continue
        d = due.get(cid)
        last = max(filter(None, ((c["last_contact"] or "")[:10], touched.get(cid))), default="") or None
        drafts_n = conn.execute(f"SELECT COUNT(*) FROM outbox WHERE contact_id = ? AND status IN "
                                f"({','.join('?' * len(manage.PENDING))})", (cid, *manage.PENDING)).fetchone()[0]
        out.append({"id": cid, "name": c["name"], "first": _first(c), "kind": c["kind"], "photo_id": c["photo_id"],
                    "due": reminders.describe_due(d) if d and d["due"] else None,
                    "days_since": d["days_since"] if d else None,
                    "never_in_touch": last is None, "last_in_touch": last,
                    "occasion": soon.get(cid), "drafts": drafts_n})
    return out


def _mentioned(conn, answer: str, seen) -> list[int]:
    """The people the tools brought up that the answer names, in the order it names them."""
    low, found = answer.lower(), []
    for cid in dict.fromkeys(seen):
        row = conn.execute("SELECT id, name, nickname FROM contacts WHERE id = ?", (cid,)).fetchone()
        if not row:
            continue
        at = [low.find(n.lower()) for n in (row["name"], row["nickname"], row["name"].split()[0]) if n]
        at = [a for a in at if a >= 0]
        if at:
            found.append((min(at), cid))
    return [cid for _, cid in sorted(found)][:12]


def follow_ups(question: str, rows: list[dict], looked: list[dict], asked=()) -> list[str]:
    """Two or three next questions from what the answer holds: never one already asked."""
    out: list[str] = []
    tools = {x["tool"] for x in looked}
    if tools and tools <= HELP_TOOLS and not rows:
        return []                    # a question about Carmen itself: people questions would be off topic
    gift = next((r for r in rows if r["kind"] == "person" and (r["occasion"] or {}).get("kind") == "birthday"), None)
    if gift:
        out.append(f"What should I get {gift['first']}?")
    due = next((r for r in rows if r["kind"] == "person" and r["due"]), None)
    if due:
        out.append(f"When did I last talk to {due['first']}?")
    tags_seen = [x["args"].get("tag") for x in looked if x["args"].get("tag")]
    if tags_seen and "who_to_reach_out_to" not in tools:
        out.append(f"Who in {tags_seen[0]} is due?")
    if len(rows) == 1 and rows[0]["kind"] == "person":
        out.append(f"How did I meet {rows[0]['first']}?")
    if "who_to_reach_out_to" not in tools:
        out.append("Who should I reach out to?")
    if "coming_up" not in tools:
        out.append("What's coming up this week?")
    if "not_in_touch" not in tools:
        out.append("Who haven't I talked to in two months?")
    def opening(q):     # "what should i get her?" and "What should I get Maya?" ask the same
        return " ".join(re.findall(r"[a-z']+", q.lower())[:4])
    done = {opening(q) for q in (question, *asked)}
    return [q for q in dict.fromkeys(out) if opening(q) not in done][:3]


# ---------- questions to start with ----------

HOW_TO_STARTER = "How do I approve drafts from my phone?"    # Ask knows Carmen itself too

def _scope(conn, about):
    """{kind: "person", id, name, first} or {kind: "tag", name}, from {"contact_id"} or {"tag"}."""
    if not about:
        return None
    if about.get("contact_id") is not None:
        c = manage.get_contact(conn, int(about["contact_id"]))
        return {"kind": "person", "id": c["id"], "name": c["name"], "first": _first(c)}
    if about.get("tag"):
        return {"kind": "tag", "name": tags.get(conn, about["tag"])["name"]}
    return None


def starters(conn, today: date, about=None) -> dict:
    """Questions to start with, from today: who's due, birthdays this week, someone's birthday
    with gift ideas, people you've lost touch with; or about one person or tag."""
    scope = _scope(conn, about)
    if scope and scope["kind"] == "person":
        f = scope["first"]
        qs = [f"What should I get {f}?", f"When did I last talk to {f}?", f"How did I meet {f}?",
              f"Tell me about {f}"]
        return {"starters": qs, "about": scope}
    if scope:
        t = scope["name"]
        qs = [f"Who in {t} is due?", f"Whose birthdays in {t} are coming up?", f"Who's in {t}?",
              f"Who in {t} haven't I talked to in two months?"]
        return {"starters": qs, "about": scope}
    qs = []
    due = reminders.due(conn, today)
    if due:
        qs.append(f"{len(due)} {'person is' if len(due) == 1 else 'people are'} due: who first?")
    week = [e for e in agenda.events(conn, today, today + timedelta(days=6), today) if e["kind"] == "birthday"]
    if week:
        qs.append(f"{len(week)} birthday{'s' if len(week) > 1 else ''} this week: whose?")
    for e in agenda.events(conn, today, today + timedelta(days=13), today):
        if e["kind"] == "birthday" and e.get("gift_ideas") and e.get("contact_id"):
            c = manage.get_contact(conn, e["contact_id"])
            day = date.fromisoformat(e["day"])
            when = "today" if day == today else f"on {day:%A}" if (day - today).days < 7 else f"on {day:%-d %B}"
            detail = e.get("detail") or ""
            turns = f" turns {detail.split()[-1]}" if detail.startswith("turns") else "'s birthday is"
            qs.append(f"{_first(c)}{turns} {when}: gift ideas?")
            break
    lost = not_in_touch(conn, today, 90)
    if not lost.startswith("You've been"):
        qs.append("Who haven't I talked to in three months?")
    for ex in ("Who should I reach out to?", "What's coming up this week?", "Who haven't I talked to in two months?"):
        if len(qs) >= 3:
            break
        if ex not in qs:
            qs.append(ex)
    return {"starters": [*qs[:3], HOW_TO_STARTER], "about": None}


# ---------- asking ----------

_STEP = {
    "find_people": ("Looking for {name}", "Found {found}"),
    "about_person": ("Reading {who}'s page", "Read {found}'s page"),
    "who_to_reach_out_to": ("Checking who's due", "Checked who's due"),
    "coming_up": ("Checking the next {days} days", "Checked the next {days} days"),
    "people_in_tag": ("Looking at {tag}", "Looked at {tag}"),
    "not_in_touch": ("Finding who you've lost touch with",
                     "Checked who you've not been in touch with for {days}+ days"),
    "list_tags": ("Listing your tags", "Listed your tags"),
    "how_to": ("Looking in Help for {topic}", "Read Help: {found}"),
    "crm_command": ("Looking up the command for {name}", "Looked up {found}"),
    "report": ("Reading the Report", "Read the Report{tag_part}"),
}


def step_label(name: str, args: dict, result: str | None = None, question: str = "") -> str:
    """"Reading Maya's page" while it runs; "Read Maya Chen's page" after (result given)."""
    before, after = _STEP.get(name, (f"Using {name}", f"Used {name}"))
    if name in HELP_TOOLS:
        tag = str(args.get("tag") or "").strip()
        values = {"topic": f"“{args.get('topic') or 'that'}”", "name": f"“{args.get('name') or 'that'}”",
                  "tag_part": "" if not tag
                  else " by tag" if tag.lower() in ("all", "tags", "by tag") else f" for {tag}"}
        if result is None:
            return before.format(found="", **values)
        if name == "how_to":
            found = [t for t, *_ in ask_help.find_topics(str(args.get("topic") or ""), question=question)]
            return after.format(found=", ".join(found), **values) if found else "Nothing in Help matched"
        if name == "crm_command":
            if ask_help.wants_all(str(args.get("name") or "")) or ask_help.wants_all(question):
                return "Listed every command"
            found = ask_help.find_commands(str(args.get("name") or ""), question=question)
            return after.format(found=", ".join(f"crm {c}" for c in found), **values) if found else "No such command"
        return after.format(found="", **values)
    first_line = _IDS.sub("", (result or "").split("\n", 1)[0]).split(",")[0].strip()
    first_line = re.sub(r"\s*\([^)]*\)$", "", first_line)          # "Maya Chen (May)": the nickname off
    found = first_line if result and not first_line.startswith(("Nobody", "No ", "Give", "Several", "There's")) \
        else None
    values = {"name": args.get("name") or "them", "who": args.get("name") or (f"#{args['id']}" if args.get("id") else
              "their"), "tag": args.get("tag") or "the tag", "days": args.get("days") or (14 if name == "coming_up"
              else 60), "found": found or args.get("name") or "them"}
    text = (after if result is not None else before).format(**values)
    if result is not None and found is None and name in ("find_people", "about_person"):
        text = f"No match for {args.get('name') or args.get('id')}"
    return text


def _links(looked_up: list[dict], question: str = "") -> list[dict]:
    """Where to read more, from the help, command and report look-ups: Help sections and pages, no repeats."""
    out: list[dict] = []
    for x in looked_up:
        if x["tool"] == "how_to":
            out += ask_help.topic_links(str(x["args"].get("topic") or ""), question)
        elif x["tool"] == "crm_command" and ask_help.find_commands(str(x["args"].get("name") or ""),
                                                                    question=question):
            out.append(ask_help.link("help:commands"))
        elif x["tool"] == "report":
            out += ask_help.report_links(x["args"])
    return list({x["to"]: x for x in out}.values())[:4]


def steps(conn, settings: Settings, question: str, today: date, history=(), about=None):
    """ask(), as it goes: yields {"type": "step", "label", "done"} for each look-up (before
    and after) and for writing the answer, then {"type": "answer", ...ask's result}."""
    ready(settings)
    question = " ".join((question or "").split())
    if not question:
        raise UserError("Ask a question")
    if len(question) > MAX_QUESTION:
        raise UserError(f"Ask in at most {MAX_QUESTION} characters")
    scope = _scope(conn, about)
    asked = [str(h.get("question", "")) for h in history]
    if _ACTION.match(question):
        ids = [p["id"] for p in _named(conn, question)]
        if not ids and scope and scope["kind"] == "person":
            ids = [scope["id"]]
        rows = people(conn, today, ids)
        yield {"type": "answer", "answer": _CANT, "looked_up": [], "people": rows, "follow_ups": [],
               "about": scope, "model": model(settings), "links": [], "commands": []}
        return
    system = _SYSTEM.format(today=f"{today:%A} {today.isoformat()}")
    if scope and scope["kind"] == "person":
        system += (f"\nThis conversation is about {scope['name']}: 'they', 'them', 'he', 'she', 'him' and 'her' "
                   f"mean {scope['first']} unless the question names someone else. Their page is below.")
    elif scope:
        system += f"\nThis conversation is about the tag {scope['name']}: its people are below."
    msgs = [{"role": "system", "content": system}]
    for h in list(history)[-HISTORY:]:
        if h.get("question") and h.get("answer"):
            msgs += [{"role": "user", "content": str(h["question"])[:MAX_QUESTION]},
                     {"role": "assistant", "content": str(h["answer"])[:2000]}]
    looked_up: list[dict] = []
    seen: list[int] = []

    def look(name, args, label=None):
        label = label or step_label(name, args)
        yield {"type": "step", "label": label, "done": False}
        result = run_tool(conn, today, name, args, question)
        seen.extend(int(x) for x in re.findall(r"\(id (\d+)\)", result))
        done = step_label(name, args, result, question)
        msgs.append({"role": "tool", "content": result, "tool_name": name})
        if any(x["tool"] == name and x["result"] == _IDS.sub("", result) for x in looked_up):
            return                    # the same again (it asked for what was looked up before it): shown once
        looked_up.append({"tool": name, "args": args, "label": done, "result": _IDS.sub("", result)})
        yield {"type": "step", "label": done, "done": True}

    if scope:   # look it up first, as if it had asked: one round fewer, and it can't miss who "her" is
        name, args = (("about_person", {"id": scope["id"]}) if scope["kind"] == "person"
                      else ("people_in_tag", {"tag": scope["name"]}))
        msgs.append({"role": "assistant", "content": "",
                     "tool_calls": [{"function": {"name": name, "arguments": args}}]})
        yield from look(name, args, f"Reading {scope['name']}'s page" if scope["kind"] == "person" else None)
    last = str(list(history)[-1].get("answer", "")) if history else ""
    if _MORE.search(question) and "crm " in last:     # "are those all of them?" after some commands
        msgs.append({"role": "assistant", "content": "",
                     "tool_calls": [{"function": {"name": "crm_command", "arguments": {"name": "all"}}}]})
        yield from look("crm_command", {"name": "all"})
    elif "crm " in last and not _HOW.search(question) and ask_help.find_commands(question):
        # "Which ones are for tags?" after some commands: that group's commands, rather than a guess
        msgs.append({"role": "assistant", "content": "",
                     "tool_calls": [{"function": {"name": "crm_command", "arguments": {"name": question}}}]})
        yield from look("crm_command", {"name": question})
    elif _HOW.search(question):  # Help first (and the commands), when they have something
        pre = []
        if ask_help.find_topics(question):
            pre.append(("how_to", {"topic": question}))
        if _COMMAND.search(question) and ask_help.find_commands(question):
            pre.append(("crm_command", {"name": question}))
        if ask_help.wants_all(question):
            pre = [("crm_command", {"name": "all"})]             # every command, not Help topics
        if pre:
            msgs.append({"role": "assistant", "content": "",
                         "tool_calls": [{"function": {"name": n, "arguments": a}} for n, a in pre]})
            for name, args in pre:
                yield from look(name, args)
    msgs.append({"role": "user", "content": question})
    yield {"type": "step", "label": "Reading your question", "done": False}
    for _ in range(ROUNDS):
        reply = _chat(settings, msgs)
        calls = _calls(reply)
        if not calls:
            break
        msgs.append({"role": "assistant", "content": reply.get("content") or "",
                     "tool_calls": [{"function": {"name": n, "arguments": a}} for n, a in calls]})
        for name, args in calls:
            yield from look(name, args)
        yield {"type": "step", "label": "Writing the answer", "done": False}
    else:   # still looking after ROUNDS: answer with what it has
        reply = _chat(settings, [*msgs, {"role": "user", "content": "Answer now with what you found."}],
                      tools=False)
    answer = _tidy(reply.get("content") or "")
    if not answer or _CALL_SHAPED.fullmatch(answer):
        answer = "I couldn't work that out: try asking another way."
    to_copy = ask_help.commands_in(answer)       # before any note below (its `crm help` isn't from the answer)
    bad = ask_help.unknown_commands(answer)
    if bad:
        answer += (f"\n\n(Carmen has no {' or '.join(bad)} command: that's a mistake. `crm help` lists the real "
                   "ones.)")
    ids = _mentioned(conn, answer, seen)
    if scope and scope["kind"] == "person" and not ids:
        ids = [scope["id"]]
    rows = people(conn, today, ids)
    yield {"type": "answer", "answer": answer, "looked_up": looked_up, "people": rows,
           "follow_ups": follow_ups(question, rows, looked_up, asked), "about": scope, "model": model(settings),
           "links": _links(looked_up, question), "commands": to_copy}


def ask(conn, settings: Settings, question: str, today: date, history=(), about=None) -> dict:
    """The model's answer to a question, after looking things up. history: earlier
    [{"question", "answer"}] in this conversation (only the last few are sent). about:
    {"contact_id": 4} or {"tag": "family"} to ask about one person or tag.
    Returns {answer, looked_up: [{tool, args, label, result}], people (see people()),
    follow_ups, about, model}."""
    for event in steps(conn, settings, question, today, history, about):
        if event["type"] == "answer":
            return {k: v for k, v in event.items() if k != "type"}
    raise UserError("No answer: try again")     # pragma: no cover (steps always ends with one)


# ---------- "Not right?" ----------

def save_feedback(conn, question: str, answer: str, looked_up=(), model_name: str | None = None,
                  note: str | None = None) -> int:
    """Keep an answer you marked "Not right?", on this Mac, to look at later (and tune the prompts)."""
    question, answer = (question or "").strip(), (answer or "").strip()
    if not question or not answer:
        raise UserError("Nothing to save: ask something first")
    cur = conn.execute("INSERT INTO ask_feedback (question, answer, looked_up, model, note) VALUES (?, ?, ?, ?, ?)",
                       (question[:MAX_QUESTION], answer[:4000], json.dumps(list(looked_up))[:20000], model_name,
                        (note or "").strip()[:1000] or None))
    conn.commit()
    return cur.lastrowid


def list_feedback(conn) -> list[dict]:
    return [{**dict(r), "looked_up": json.loads(r["looked_up"] or "[]")} for r in conn.execute(
        "SELECT id, question, answer, looked_up, model, note, created_at FROM ask_feedback ORDER BY id DESC")]


def remove_feedback(conn, feedback_id: int | None = None) -> int:
    """Remove one (by id), or all of them. Returns how many went."""
    if feedback_id is None:
        n = conn.execute("DELETE FROM ask_feedback").rowcount
    else:
        n = conn.execute("DELETE FROM ask_feedback WHERE id = ?", (feedback_id,)).rowcount
        if not n:
            raise UserError(f"No saved answer #{feedback_id}")
    conn.commit()
    return n
