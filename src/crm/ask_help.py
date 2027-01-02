"""Ask's look-ups about Carmen itself: how-tos and FAQs, the terminal commands, the Report.

Answers come only from here, never from the model's memory: the how-tos are written below
(each pointing to its Help section or page), the commands come from the CLI's own parser
(so a flag that doesn't exist can't be offered), and the Report from the Report's own
functions. Read-only, like the rest of Ask; nothing here is private (no notes, no message text).
"""

from __future__ import annotations

import argparse
import re
from datetime import date
from functools import cache
from urllib.parse import quote

from . import activity

# Where an answer can point. Only these, so the page never gets a link the app doesn't have.
HELP_SECTIONS = {
    "how": "How it works", "pages": "The pages", "reply": "Approving by reply", "whatsapp": "Sending on WhatsApp",
    "improve": "Improve (suggestions)", "ask": "Ask", "tidy": "Tidying up", "phone": "On your phone",
    "menubar": "The menu bar icon", "privacy": "Privacy", "trouble": "When something goes wrong",
    "commands": "Commands",
}
PAGES = {
    "/today": "Today", "/drafts": "Drafts", "/reach-out": "Reach out", "/contacts": "Contacts",
    "/contacts/import": "Import contacts", "/contacts/duplicates": "Find duplicates", "/connections": "Connections",
    "/tags": "Tags", "/calendar": "Calendar", "/events": "Events", "/events/import": "Import from Calendar",
    "/holidays": "Holidays", "/report": "Report", "/suggestions": "Suggestions", "/settings": "Settings",
    "/settings?section=daily-run": "Settings → Daily run", "/settings?section=suggestions": "Settings → Suggestions",
    "/settings?section=phone": "Settings → Phone", "/settings?section=export": "Settings → Export",
    "/settings?section=tidy-up": "Settings → Tidy-up", "/settings?section=reach-out": "Settings → Reach-out reminders",
    "/help": "Help",
}


def link(to: str) -> dict:
    """{"label", "to"} for a Help section ("help:trouble") or a page ("/report")."""
    if to.startswith("help:"):
        key = to[5:]
        return {"label": f"Help → {HELP_SECTIONS[key]}", "to": f"/help?section={key}"}
    return {"label": PAGES[to], "to": to}


# ---------- how-tos and FAQs ----------

# (title, words it's found by, the answer, where to go). Written from Help and the Guide: keep them in step.
TOPICS: list[tuple[str, str, str, list[str]]] = [
    ("Approving drafts", "approve approving draft drafts review skip bulk edit redraft reroll",
     "Drafts → To review: Approve, Edit, Redraft, Reroll or Skip each one, or Bulk approve / skip for many. On a "
     "wide window: ↑↓ or J K to move, A to approve, S to skip. Nothing is sent without approval, and editing an "
     "approved message sends it back to draft. In Terminal: crm approve 4 5, crm skip 6.",
     ["/drafts", "help:how"]),
    ("Approving from your phone", "approve approving phone iphone mobile away out drafts digest reply",
     "Two ways. Reply to the digest text Carmen sends you: y 4 5 approves drafts #4 and #5, y all approves "
     "everything it listed, skip 6 skips one. Or open Carmen on your phone over Tailscale (crm phone on, then pair "
     "it in Settings → Phone) and use Drafts there. The Mac still does the sending.",
     ["help:reply", "help:phone"]),
    ("Approving by replying to the digest", "reply replies digest text phone y yes approve sms",
     "Reply to the digest text in the same conversation, one command a line: y 4 5 approves #4 and #5, y all "
     "approves everything the digest listed, skip 6, edit 4 new text, note Maya: …, remind Maya: 2w …, done 3, "
     "snooze 4, called 4, sent 7. Checked every 15 minutes (or crm replies); crm replies --list shows what was done.",
     ["help:reply"]),
    ("How drafts are written", "how drafts made written when plan lead days template pool placeholder first "
     "greeting partner kids age term",
     "A few days before each birthday, anniversary, holiday or custom date (3 by default, changeable per occasion "
     "or holiday) the daily run writes a draft: your personal message, else a tag's, else the holiday's pool, else "
     "the default. Messages can use {first}, {greeting}, {partner}, {kids}, {age}, {nth}, {years_known}, {met_at} "
     "and {term}. crm plan makes any drafts due now.",
     ["help:how"]),
    ("When messages are sent", "send sent sending when time daily run schedule morning spread time zone late "
     "missed send now",
     "The daily run (every morning at the time in Settings → Daily run, 9:05 unless changed) sends what's approved "
     "and due, at most 25 a run, from your own number through Messages. Someone with a time zone gets theirs at "
     "that time where they live, never after 9 PM there. A greeting more than a day late isn't sent (missed). "
     "Approved messages due today also have Send now.",
     ["help:how", "/settings?section=daily-run"]),
    ("A send says “unknown”", "unknown send status not sure maybe sent resolve",
     "Messages didn't answer in time, so it may or may not have gone. It's never retried on its own (so nobody "
     "gets it twice). Check Messages, then mark it in Drafts → Needs attention, or crm resolve 12 sent / crm "
     "resolve 12 failed. The daily run also settles it when it finds the message.",
     ["help:trouble", "/drafts"]),
    ("A send failed", "failed fail error not delivered retry sms service",
     "The error is on the draft in Drafts → Needs attention. \"Not Delivered\": try SMS (crm contact edit 4 "
     "--service sms). A missed day: it was more than a day late, so it wasn't sent. Retry with crm retry 12.",
     ["help:trouble", "/drafts"]),
    ("No activity, or last in touch is out of date", "activity last in touch out of date full disk access "
     "sync stats messages counts wrong zero",
     "Reading Messages needs Full Disk Access. Run crm sync-stats in Terminal: if it can't read Messages, give "
     "Terminal (or VS Code) Full Disk Access in System Settings → Privacy & Security. For the daily run it's the "
     "job's own Python that needs it: ~/.personal-crm/runtime/bin/python.",
     ["help:trouble"]),
    ("The daily run didn't run", "daily run didn't run not running job launchctl log late",
     "Check tail -40 ~/.personal-crm/daily.log and launchctl list | grep personal-crm. It runs once a day at or "
     "after the time in Settings; crm settings shows when it last ran. Run it now with crm run-daily, or reinstall "
     "the job with ops/install-daily.sh.",
     ["help:trouble", "/settings?section=daily-run"]),
    ("The web app won't start, or shows old pages", "web app won't start old pages restart make status logs "
     "update pull",
     "make status and make logs say why. After pulling changes, make restart rebuilds it. If the menu bar icon "
     "couldn't start it, the reason is in ~/.personal-crm/menubar.log.",
     ["help:trouble"]),
    ("A reply to the digest did nothing", "reply did nothing digest ignored not working",
     "crm replies --list shows what was read and done. Nothing listed: the reply wasn't a command, or came more "
     "than a week after the digest. Acted on but no text back: Messages was slow to send it; the command still "
     "happened.",
     ["help:trouble", "help:reply"]),
    ("Someone isn't getting a holiday message", "holiday not getting message who gets it excluded tag date",
     "On the holiday's page, \"Who gets it\" lists everyone and why (direct, a tag, or excluded). A holiday whose "
     "date changes each year needs this year's date listed, or no draft is made.",
     ["help:trouble", "/holidays"]),
    ("Pausing all sending", "pause stop sending all while vacation crm_pause dry run",
     "Put CRM_PAUSE=1 in .env (remove it to resume), then restart the web app and the menu bar icon. Drafts are "
     "still made; nothing is sent. CRM_DRY_RUN=1 instead only prints what would be sent.",
     ["help:trouble"]),
    ("Sending on WhatsApp", "whatsapp one tap send with nudge nudges text remind notification",
     "WhatsApp can't be sent to automatically, so it's one tap: on a contact, Edit → Send with → WhatsApp. On "
     "their day the message waits in Drafts → WhatsApp; Send on WhatsApp opens it filled in, press send there, "
     "then say it sent. For someone with a time zone, or a message with its own time (New Year's at midnight), "
     "Carmen texts you the link when it's due there, so a midnight message to Lagos reaches you at midnight "
     "Lagos time; once WhatsApp shows you messaged them it's marked sent. Settings → Daily run turns the texts "
     "off, or moves late-night ones to 9 PM the evening before. Needs a number with its country code. Group "
     "chats can't. Marked sent by mistake: Sent → Not sent after all, or crm whatsapp undo 7.",
     ["help:whatsapp", "/settings?section=daily-run"]),
    ("Improve (suggestions from Ollama)", "improve suggestions fix typos versions shorter warmer personalize "
     "ollama model llama",
     "Improve on a draft asks the model on this Mac for Fix typos, 3 versions, Shorter, Warmer or Personalize; "
     "nothing changes until you press Use this. Set up once: install Ollama, ollama pull llama3.2:3b, add "
     "CRM_OLLAMA_MODEL=llama3.2:3b to .env, then make restart. Settings → Suggestions chooses what it may use. "
     "In Terminal: crm improve 12 --mode personal.",
     ["help:improve", "/settings?section=suggestions"]),
    ("Setting up Ask", "ask setup qwen model ollama ask carmen tools",
     "Ask needs a model that can use tools: ollama pull qwen3:8b, add CRM_OLLAMA_ASK_MODEL=qwen3:8b to .env, then "
     "make restart. It only reads: it can't send, write or change anything, and never sees what messages say.",
     ["help:ask"]),
    ("Reach out and how often", "reach out due how often interval rhythm snooze called saw keep in touch "
     "reminders off",
     "Reach out lists who's due a message (past their tag's or their own interval, or well past their usual "
     "rhythm). Write to them, mark that you called or saw them, or snooze for a week. Set how often on their page "
     "(Keep in touch) or for a tag; turn reach-out reminders off in Settings, on a tag's page, or per person.",
     ["/reach-out", "/settings?section=reach-out"]),
    ("Tags", "tag tags group groups members pool term terms call nickname nicknames whole holiday rhythm",
     "Tags are groups of people. A tag's page has Members (how often to reach out, who's due), Holidays (give it a "
     "holiday and its messages; several messages make a pool, one each) and Report. Set what you call them "
     "({term}) for a whole tag, or Add to theirs. In Terminal: crm tag add, crm tag call family fam --add.",
     ["/tags"]),
    ("Holidays", "holiday holidays date rule who gets it pool exclude",
     "Holidays shows the next two months' holidays as cards, then the rest of the year. A holiday's page has its "
     "date rule, who gets it (tags, people, exclusions) and its messages (personal, tag, pool).",
     ["/holidays"]),
    ("Importing contacts", "import contacts vcard vcf csv contacts app photos birthdays duplicates merge",
     "Contacts → Import brings people in from the Contacts app or a vCard file (it only fills gaps; choose "
     "everyone, only new people, or only people you have), with what each number is (Mobile, Home, Work). "
     "Import → Photos brings their pictures. Find duplicates suggests people who look the same and merges "
     "two after showing what moves.",
     ["/contacts/import", "/contacts/duplicates"]),
    ("Numbers and emails", "numbers emails mobile iphone label labels",
     "Someone's page → Edit: Other numbers / emails adds more (their activity counts all of them), and What "
     "each one is names them (Mobile, iPhone, Home, Work, or your own words). Messages go to picks the one "
     "texts go to; names stay with their number. crm contact numbers 4 lists them.",
     ["/contacts"]),
    ("Time zones", "time zone zones abroad utc country city",
     "Set someone's time zone on their page (it suggests one from a foreign number), or type their city in the "
     "time zone box: Carmen looks it up on this Mac (\"Portland, Maine\" when there's more than one). They get "
     "messages at the send time where they live, never after 9 PM there. Contacts can set one zone for everyone "
     "ticked, and a tag's page for everyone in it; crm contact zone Lagos 4 works with a city too.",
     ["/contacts"]),
    ("Photos and attachments", "photo photos picture attach attachment file video pdf",
     "Click the photo on someone's page (or drop a picture on it) to add or change it. A draft can carry a photo, "
     "video, audio file or PDF: Attach a file on the draft (crm write --attach). SMS refuses PDFs and audio or "
     "video over about 1 MB. Kept encrypted on this Mac.",
     ["/contacts"]),
    ("Events", "event events party dinner wedding met here calendar import message after label labels "
     "conference",
     "Events are parties, dinners and weddings: when, where, who's going or was there. Being at a past event "
     "counts as being in touch; Message after drafts a note to everyone there. Import from Calendar brings events "
     "from this Mac's Calendar app. Labels (Work, Family) are the event's own, to find it by; to add everyone "
     "with a tag, pick the tag in Add people and Select all; Tag everyone gives everyone there (or only who you "
     "met) a tag.",
     ["/events", "/events/import"]),
    ("Connections and circles", "connections graph circle circles introduced met through whom group chat map",
     "Connections shows who you met through whom and who knows whom. Make circles with New circle; Message on a "
     "circle drafts the same note to each person; Group chat finds or opens your Messages group with them.",
     ["/connections"]),
    ("Tidying up and archiving", "tidy archive unarchive lost touch suggestions clean up cutoff",
     "Once a month Suggestions lists people you've lost touch with (archive them?) and people you message who "
     "aren't contacts (add them?). Archive keeps everything but stops drafts and reminders; Unarchive brings them "
     "back. Cutoffs are in Settings → Tidy-up. Nothing is deleted.",
     ["/suggestions", "help:tidy", "/settings?section=tidy-up"]),
    ("Using Carmen on your phone", "phone iphone mobile tailscale pair pairing remote",
     "Over Tailscale (only your own devices): install it on the Mac and phone, turn on MagicDNS and HTTPS in its "
     "admin console, run crm phone on, open the address it prints on the phone, and enter a pairing code from "
     "Settings → Phone. crm phone off stops it.",
     ["help:phone", "/settings?section=phone"]),
    ("The menu bar icon", "menu bar icon menubar status",
     "Turn it on with make menubar (off: make menubar-off). It shows counts only: ✉ 3 drafts waiting, ! a send "
     "needs checking, ⏸ paused.",
     ["help:menubar"]),
    ("Privacy and what Carmen reads", "privacy private encrypted keychain read messages text whatsapp calls "
     "backup key export",
     "Everything stays on this Mac in an encrypted database whose key is in your Keychain. From Messages, "
     "WhatsApp and calls it reads only when and with whom, never message text. Exports are not encrypted. Losing "
     "the Keychain key means losing the database: back it up (docs/GUIDE.md → Backups and key loss).",
     ["help:privacy"]),
    ("Exporting and backups", "export backup backups back csv vcf download save copy",
     "crm export writes everything to CSV and a .vcf (not encrypted: keep it safe); Settings → Export downloads "
     "your contacts as a .vcf. For the database itself, see docs/GUIDE.md → Backups and key loss.",
     ["/settings?section=export", "help:privacy"]),
    ("Settings", "settings theme dark font accent week start daily run time results per page",
     "Settings has Appearance (theme, accent, font, text size), Dates and times (format, first day of the week), "
     "Lists, Reach-out reminders, Daily run (its time), Suggestions, Phone, Export, Tidy-up. In Terminal: crm "
     "settings, crm settings set daily_run_time 8:30.",
     ["/settings"]),
    ("The Report", "report numbers stats chart in touch slipping who starts compare by tag months messages a month",
     "Report has People (who you're in touch with, who's slipping, how often you start, messages a month, the "
     "month-by-month chart, then everyone, longest silence first), By tag (tags ranked by messages) and Compare "
     "(up to 3 people side by side). Calls count as being in touch. In Terminal: crm report.",
     ["/report"]),
]

_WORD = re.compile(r"[a-z0-9_]+")
_STOP = {"a", "an", "the", "i", "do", "does", "how", "my", "to", "is", "it", "in", "on", "of", "for", "can", "what",
         "why", "and", "or", "me", "with", "get", "set", "up", "carmen", "where", "when", "should", "you", "be",
         "who", "whose", "see", "make", "use", "there", "this", "that", "from", "at", "all", "about", "want",
         "are", "was", "were", "which", "any", "some", "list", "show", "tell", "give", "have", "has", "am", "your",
         "its", "they", "them", "these", "those", "other", "more", "every", "much", "many", "will", "would",
         "could", "need", "know", "way", "thing", "things", "only", "also", "just", "please", "us", "we", "our"}


def _words(text: str) -> set[str]:
    out = set()
    for w in _WORD.findall(text.lower()):
        if w in _STOP:
            continue
        out.add(w)
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            out.add(w[:-1])                                  # "drafts" finds "draft"
    return out


@cache
def _ONLY_ONE() -> frozenset[str]:  # noqa: N802
    """Words only one topic is found by ("slipping", "pause"): telling, so they count double."""
    seen: dict[str, int] = {}
    for title, words, *_ in TOPICS:
        for w in _words(f"{title} {words}"):
            seen[w] = seen.get(w, 0) + 1
    return frozenset(w for w, n in seen.items() if n == 1)


def _topic_hits(asked: set[str], title: str, words: str) -> int:
    mine = _words(words) - _words(title)
    return (len(asked & _words(title)) * 2 + len(asked & mine)
            + len(asked & mine & _ONLY_ONE()))                     # a word only this topic has counts double


def find_topics(text: str, limit: int = 2, question: str = "") -> list[tuple[str, str, list[str]]]:
    """The how-tos that best match, best first: (title, answer, links). text is the model's few words;
    question, the user's own (it counts half: the model may have dropped or swapped a word, like
    "unknown" for "failed")."""
    asked, theirs = _words(text), _words(question)
    scored = []
    for i, (title, words, answer, links) in enumerate(TOPICS):
        hits = 2 * _topic_hits(asked, title, words) + _topic_hits(theirs, title, words)
        if hits >= 4:                                      # a title word, or two others: one loose word isn't enough
            scored.append((-hits, i, title, answer, links))
    scored.sort()
    best = scored[0][0] if scored else 0
    return [(t, a, ls) for s, _, t, a, ls in scored[:limit] if s <= best * 0.75]   # a second only if it's close


def how_to(conn, today: date, topic: str = "", question: str = "") -> str:
    """For the model: the best how-to or FAQ answers, with where to read more."""
    found = find_topics(topic, question=question)
    if not found:
        return (f"Nothing in Carmen's help matches {topic!r}. Say you don't know and suggest Help (the sidebar) or "
                "`crm help`. Topics: " + "; ".join(t for t, *_ in TOPICS) + ".")
    return "\n\n".join(f"{title}: {answer}\n(Carmen shows links to " + ", ".join(link(x)["label"] for x in links)
                       + " under your answer: don't repeat them.)" for title, answer, links in found)


def topic_links(topic: str, question: str = "") -> list[dict]:
    return [link(x) for _, _, links in find_topics(topic, question=question) for x in links]


# ---------- the commands, from the CLI itself ----------

@cache
def commands() -> dict[str, dict]:
    """Every `crm` command: {"tag call": {"summary", "options": [(flags, help)], "examples": [...]}}."""
    from . import cli  # here, not at the top: cli imports Ask

    out: dict[str, dict] = {}

    def walk(parser, prefix):
        for action in parser._actions:
            if not isinstance(action, argparse._SubParsersAction):
                continue
            for name, child in action.choices.items():
                path = " ".join([*prefix, name])
                if path in out:          # an alias
                    continue
                desc = " ".join((child.description or "").split())
                options = [(", ".join(a.option_strings) or a.dest, " ".join((a.help or "").split()))
                           for a in child._actions if a.help != argparse.SUPPRESS
                           and not isinstance(a, (argparse._HelpAction, argparse._SubParsersAction))]
                examples = [line.strip() for line in (child.epilog or "").splitlines()[1:] if line.strip()]
                short = " ".join((child.description or "").split("\n\n")[0].split())
                needs = any(isinstance(a, argparse._SubParsersAction) and a.required for a in child._actions)
                out[path] = {"summary": desc, "short": short, "options": options, "examples": examples,
                             "needs_sub": needs}
                walk(child, [*prefix, name])

    walk(cli.build_parser(), [])
    out["help"] = {"summary": "list every command, or crm help <command> for one command's options and examples "
                              "(crm <command> --help does the same)",
                   "short": "list every command, or one's details", "needs_sub": False,
                   "options": [("command", "a command, e.g. tag call")], "examples": ["crm help", "crm help tag call"]}
    return out


# "What commands are there?", "list all the crm commands": every command, not a search.
_ALL = re.compile(r"\b(?:(?:what|which)\s+(?:crm\s+|terminal\s+)?commands\s+(?:are|is|exist|do|can|does)\b|"
                  r"all\s+(?:the\s+|of\s+the\s+)?(?:crm\s+|terminal\s+)?commands|every\s+(?:crm\s+)?command|"
                  r"list\s+(?:of\s+)?(?:the\s+|all\s+)?(?:crm\s+)?commands|commands\s+(?:are\s+there|exist))",
                  re.IGNORECASE)


def wants_all(text: str) -> bool:
    """A name or question that means every command: "all", "list", or "what commands are there?"."""
    name = " ".join(_WORD.findall(text.lower()))
    return name in ("all", "list", "every", "commands", "all commands", "crm", "crm commands", "every command",
                    "list commands") or bool(_ALL.search(text))


def all_commands() -> str:
    """Every command, one line each: top-level ones with what they do, groups with their subcommands."""
    cmds = commands()
    lines = []
    for path, c in cmds.items():
        if " " in path:
            continue
        subs = [p.split(" ", 1)[1] for p in cmds if p.startswith(path + " ") and p.count(" ") == 1]
        what = c["short"][:100]
        lines.append(f"- crm {path}: {what}" + (f" (crm {path} {' | '.join(subs)})" if subs else ""))
    return (f"Every crm command ({len(lines)}, with subcommands in brackets):\n" + "\n".join(lines)
            + "\nThat's all of them. Pick out the ones that fit what they asked, or say `crm help` lists them, "
              "and `crm help <command>` gives one command's options and examples.")


def find_commands(text: str, limit: int = 3, question: str = "") -> list[str]:
    """Command paths for a name ("tag call", "crm approve") or what it's for ("pause sending"); the
    user's own question counts half, for the words the model left out. Every command ("help") when
    they asked for all of them."""
    cmds = commands()
    if wants_all(text) or wants_all(question):
        return ["help"]
    name = " ".join(_WORD.findall(re.sub(r"^\s*crm\s+", "", text.lower().replace("-", "_"))))
    for path in cmds:                                                  # an exact name, longest first
        if name == path.replace("-", "_"):
            return [path]
    exact = sorted((p for p in cmds if name.startswith(p.replace("-", "_") + " ")), key=len, reverse=True)
    if exact:
        return exact[:1]
    asked, theirs = _words(text), _words(question) - {"command", "commands", "crm", "terminal", "run"}

    def score(words, c, path):
        return (len(words & _words(path)) * 3 + len(words & _words(c["summary"]))
                + len(words & _words(" ".join(c["examples"]))))
    scored = []
    for path, c in cmds.items():
        hits = 2 * score(asked, c, path) + score(theirs, c, path)
        if hits >= 6:                                      # its name, or three words of what it does
            scored.append((-hits, len(path), path))
    scored.sort()
    return [p for _, _, p in scored[:limit]]


def crm_command(conn, today: date, name: str = "", question: str = "") -> str:
    """For the model: what a command does, its options and examples, exactly as `crm help` has them."""
    if wants_all(name) or wants_all(question):
        return all_commands()
    found = find_commands(name, question=question)
    if not found:
        return (f"There's no crm command for {name!r}. Say so; `crm help` lists every command. Don't make one up.")
    parts = []
    cmds = commands()
    for path in found:
        c = cmds[path]
        subs = [p for p in cmds if p.startswith(path + " ") and p.count(" ") == path.count(" ") + 1]
        opts = "; ".join(f"{flags}: {h}" if h else flags for flags, h in c["options"][:12] if flags != "command")
        parts.append(f"crm {path}: {c['summary']}"
                     + ("\nSubcommands: " + "; ".join(f"crm {p}: {cmds[p]['short'][:90]}" for p in subs)
                        if subs else "")
                     + (f"\nOptions: {opts}" if opts and not subs else "")
                     + ("\nExamples: " + " | ".join(c["examples"][:4]) if c["examples"] else ""))
    return "\n\n".join(parts) + "\nUse only these commands and options, written exactly like this."


_CRM = re.compile(r"\bcrm\s+([a-z][a-z0-9-]*)(?:\s+([a-z][a-z0-9-]*))?")
# "There are 59 crm commands", "crm is…": plain words after "crm", not a command it made up.
_PROSE = {"command", "commands", "is", "are", "has", "have", "can", "will", "and", "or", "the", "a", "to", "in", "on",
          "it", "does", "do", "was", "cli", "app", "database", "itself", "tool", "tools", "lists", "list's", "with"}


def unknown_commands(answer: str) -> list[str]:
    """`crm …` the answer names that don't exist (a made-up command): ["crm frobnicate"]."""
    cmds = commands()
    bad = []
    groups = {p for p, c in cmds.items() if c["needs_sub"]}     # "crm tag" needs one of its own; "crm settings" not
    for first, second in _CRM.findall(answer):
        if first in _PROSE:
            continue
        if first not in cmds:
            bad.append(f"crm {first}")
        elif first in groups and second and second not in _PROSE and f"{first} {second}" not in cmds:
            bad.append(f"crm {first} {second}")       # "crm tag apply": tag is real, apply isn't
    return list(dict.fromkeys(bad))


def commands_in(answer: str) -> list[str]:
    """The real commands the answer gives, to copy: whole when in backticks (`crm tag call family fam`);
    otherwise the command, its options and numbers ("crm settings shows when…" → "crm settings")."""
    cmds = commands()
    groups = {p for p, c in cmds.items() if c["needs_sub"]}

    def real(words):                  # a command that runs: "crm tag" alone doesn't, it needs one of its own
        two = " ".join(words[1:3]) if len(words) >= 3 else None
        return (len(words) >= 2 and (words[1] in cmds or two in cmds)
                and not (words[1] in groups and two not in cmds))
    out = [m.strip() for m in re.findall(r"`(crm\s[^`\n]+)`", answer) if real(m.split())]
    bare = re.sub(r"`[^`\n]*`", " ", answer)
    for m in re.finditer(r"\bcrm\s+[a-z][\w-]*(?:\s+[a-z][\w-]*)?", bare):
        words = m.group(0).split()
        path = " ".join(words[1:3]) if " ".join(words[1:3]) in cmds else words[1] if words[1] in cmds else None
        if not path or path in groups:
            continue
        rest = bare[m.start() + len("crm " + path):].split("\n")[0]
        opts = re.match(r"(?:\s+(?:--?[\w-]+(?:[= ](?!-)[\w:.@+-]+)?|\d+))*", rest).group(0)
        out.append(f"crm {path}{opts}".strip().rstrip("."))
    return [c for c in dict.fromkeys(out) if not re.search(r"[<\[]", c)][:4]   # "<command>" isn't one to paste


# ---------- the Report ----------

def report(conn, today: date, months: int = 6, tag: str = "") -> str:
    """For the model: the Report's numbers (counts and dates only, never notes or message text)."""
    months = max(1, min(int(months or 6), 24))
    if tag and str(tag).strip().lower() in ("all", "tags", "by tag", "every tag"):
        r = activity.tag_report(conn, today, months)
        if not r["tags"]:
            return "No tags yet."
        lines = [f"By tag, the last {months} months (most messages first):"]
        for t in sorted(r["tags"], key=lambda t: t["sent"] + t["received"], reverse=True)[:15]:
            slip = f"; slipping: {', '.join(t['slipping'][:5])}" if t["slipping"] else ""
            gap = f"; usual gap {t['median_gap']} days" if t.get("median_gap") else ""
            lines.append(f"- {t['name']}: {t['members']} people, {t['in_touch']} in touch, {t['reached_30d']} in the "
                         f"last 30 days, {t['sent']} sent and {t['received']} received{gap}{slip}")
        return "\n".join(lines)
    try:
        r = activity.report(conn, today, months, tag=tag.strip() or None)
    except Exception as exc:          # an unknown tag: say so, the model can try another
        return f"That didn't work: {exc}"
    t, a = r["totals"], r["averages"]
    head = f"Report, the last {months} months" + (f", tag {r['tag']}" if r["tag"] else "") + ":"
    lines = [head,
             f"{t['contacts']} people: {t['in_touch']} in touch, {t['quiet']} quiet, {t['slipping']} slipping.",
             f"Messages: {t['sent']} sent, {t['received']} received" + (f", {t['whatsapp']} on WhatsApp"
                                                                       if t["whatsapp"] else "")
             + (f"; {t['calls']} calls" if t["calls"] else "") + "."]
    if a.get("sent_per_month") is not None:
        lines.append(f"A month, with people you're in touch with: {a['sent_per_month']} sent, "
                     f"{a['received_per_month']} received" + (f"; you start {a['you_start']}% of conversations"
                                                              if a.get("you_start") is not None else "") + ".")
    if r["monthly"]:
        lines.append("Month by month (sent/received): " + ", ".join(
            f"{m['month']} {m['sent']}/{m['received']}" for m in r["monthly"]))
    people = [p for p in r["people"] if p["kind"] == "person"]
    longest = [p for p in people if p["days_since"] is not None][:5]
    if longest:
        lines.append("Longest since in touch: " + "; ".join(f"{p['name']} (id {p['id']}), {p['days_since']} days"
                                                           for p in longest) + ".")
    slipping = [p for p in people if p["slipping"]][:8]
    if slipping:
        lines.append("Slipping (well past their usual rhythm): " + "; ".join(
            f"{p['name']} (id {p['id']})" + (f", usually every {p['usual_gap']} days" if p["usual_gap"] else "")
            for p in slipping) + ".")
    most = sorted(people, key=lambda p: p["total"], reverse=True)[:5]
    if most and most[0]["total"]:
        lines.append("Most messages: " + "; ".join(f"{p['name']} (id {p['id']}), {p['total']}" for p in most
                                                   if p["total"]) + ".")
    if not r["last_synced"]:
        lines.append("Messages haven't been read yet (crm sync-stats), so these may all be zero.")
    return "\n".join(lines)


def report_links(args: dict) -> list[dict]:
    tag = str(args.get("tag") or "").strip()
    if tag and tag.lower() not in ("all", "tags", "by tag", "every tag"):
        return [{"label": f"Report → {tag}", "to": f"/report?tag={quote(tag)}"}]
    return [link("/report")]

