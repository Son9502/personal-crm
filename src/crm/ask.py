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

from . import agenda, connections, drafts, family, gifts, manage, notes, prefs, reminders, tags, zones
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
    "soon → coming_up. Who you've lost touch with → not_in_touch. A group → people_in_tag.\n"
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
}


def _tool_specs() -> list[dict]:
    return [{"type": "function", "function": {"name": name, "description": desc,
             "parameters": {"type": "object", "properties": props, "required": []}}}
            for name, (_, desc, props) in TOOLS.items()]


def run_tool(conn, today: date, name: str, args) -> str:
    """One tool's answer for the model: text, or why it couldn't."""
    if name not in TOOLS:
        return f"There's no tool {name!r}: use one of {', '.join(TOOLS)}."
    fn, _, props = TOOLS[name]
    args = args if isinstance(args, dict) else {}
    try:
        return fn(conn, today, **{k: v for k, v in args.items() if k in props})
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
_ACTION = re.compile(r"^(?:please\s+|can you\s+|could you\s+)?(?:text|send|message|msg|wish|draft|write|add|set|"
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


def _people(conn, answer: str, seen: set[int]) -> list[dict]:
    """The people the tools brought up that the answer names: for links to their pages."""
    out = []
    for cid in sorted(seen):
        row = conn.execute("SELECT id, name, nickname FROM contacts WHERE id = ?", (cid,)).fetchone()
        if row and any(n and n.lower() in answer.lower() for n in (row["name"], row["nickname"],
                                                                   row["name"].split()[0])):
            out.append({"id": row["id"], "name": row["name"]})
    return out[:12]


def ask(conn, settings: Settings, question: str, today: date, history=()) -> dict:
    """The model's answer to a question, after looking things up. history: earlier
    [{"question", "answer"}] in this conversation (only the last few are sent).
    Returns {answer, looked_up: [{tool, args}], people: [{id, name}], model}."""
    ready(settings)
    question = " ".join((question or "").split())
    if not question:
        raise UserError("Ask a question")
    if len(question) > MAX_QUESTION:
        raise UserError(f"Ask in at most {MAX_QUESTION} characters")
    if _ACTION.match(question):
        return {"answer": _CANT, "looked_up": [], "people": _named(conn, question), "model": model(settings)}
    msgs = [{"role": "system", "content": _SYSTEM.format(today=f"{today:%A} {today.isoformat()}")}]
    for h in list(history)[-HISTORY:]:
        if h.get("question") and h.get("answer"):
            msgs += [{"role": "user", "content": str(h["question"])[:MAX_QUESTION]},
                     {"role": "assistant", "content": str(h["answer"])[:2000]}]
    msgs.append({"role": "user", "content": question})
    looked_up: list[dict] = []
    seen: set[int] = set()
    for _ in range(ROUNDS):
        reply = _chat(settings, msgs)
        calls = _calls(reply)
        if not calls:
            break
        msgs.append({"role": "assistant", "content": reply.get("content") or "",
                     "tool_calls": [{"function": {"name": n, "arguments": a}} for n, a in calls]})
        for name, args in calls:
            result = run_tool(conn, today, name, args)
            looked_up.append({"tool": name, "args": args})
            seen.update(int(x) for x in re.findall(r"\(id (\d+)\)", result))
            msgs.append({"role": "tool", "content": result, "tool_name": name})
    else:   # still looking after ROUNDS: answer with what it has
        reply = _chat(settings, [*msgs, {"role": "user", "content": "Answer now with what you found."}],
                      tools=False)
    answer = _tidy(reply.get("content") or "")
    if not answer or _CALL_SHAPED.fullmatch(answer):
        answer = "I couldn't work that out: try asking another way."
    return {"answer": answer, "looked_up": looked_up, "people": _people(conn, answer, seen),
            "model": model(settings)}
