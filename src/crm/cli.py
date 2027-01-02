"""Command line entry point: `crm <command>`."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import textwrap
from datetime import date, datetime, timedelta
from pathlib import Path

from . import (
    __version__,
    activity,
    agenda,
    ask,
    calls,
    chatdb,
    chats,
    config,
    connections,
    db,
    drafts,
    events,
    family,
    gifts,
    holidays,
    improve,
    lookup,
    maccalendar,
    maccontacts,
    manage,
    media,
    merge,
    messages,
    names,
    notes,
    nudges,
    occasions,
    onetap,
    patterns,
    phone,
    prefs,
    reminders,
    replies,
    sender,
    service,
    tags,
    textdigest,
    tidy,
    timeline,
    vcard,
    whatsapp,
    zones,
)
from . import today as today_mod

_RAW = argparse.RawDescriptionHelpFormatter

# Top-level help, grouped by task. Each command's own --help has details and examples.
_GROUPS = [
    ("Setup", ["init", "import", "import-vcard", "export", "chats", "cleanup", "reset"]),
    ("People and dates", ["contact", "connect", "circle", "family", "gift", "tag", "occasion", "holiday", "report",
                          "patterns", "stale", "sync-stats"]),
    ("Keeping in touch", ["ask", "due", "calendar", "note", "event", "timeline", "remind", "touched", "snooze",
                          "tidy"]),
    ("Messages", ["message", "plan", "write", "outbox", "edit", "improve", "send-at", "attach", "redraft", "reroll",
                  "approve",
                  "skip", "unskip", "send-due", "send-now", "whatsapp"]),
    ("When sending goes wrong", ["verify", "resolve", "retry", "send-test"]),
    ("Automation and API", ["demo", "run-daily", "replies", "serve", "open", "api-token", "menubar", "phone",
                            "settings"]),
]


def _ask(args, conn, settings, today) -> int:
    if args.clear_feedback:
        print(f"Removed {ask.remove_feedback(conn)} saved answer(s)")
        return 0
    if args.feedback:
        rows = ask.list_feedback(conn)
        for r in rows:
            note = f"\n    what was wrong: {r['note']}" if r["note"] else ""
            print(f"#{r['id']}  {r['created_at'][:10]}  {r['model'] or ''}\n    Q: {r['question']}\n"
                  f"    A: {r['answer'].replace(chr(10), ' / ')}{note}")
        print(f"{len(rows)} saved" if rows else 'Nothing saved: "Not right?" on the Ask page keeps an answer here')
        return 0
    if not args.question:
        raise manage.UserError('Ask a question: crm ask "who should I reach out to?"')
    about = {"contact_id": args.about} if args.about is not None else {"tag": args.tag} if args.tag else None
    result = None
    for event in ask.steps(conn, settings, " ".join(args.question), today, about=about):
        if event["type"] == "answer":
            result = event
        elif args.show and event["done"]:
            print(f"  · {event['label']}", file=sys.stderr)
    print(result["answer"])
    if result.get("links"):     # a question about Carmen: where to read more, in the web app
        print("More: " + " · ".join(f"{x['label']} ({x['to']})" for x in result["links"]))
    if args.show:
        looked = ", ".join(f"{x['tool']}({', '.join(f'{k}={v}' for k, v in x['args'].items())})"
                           for x in result["looked_up"]) or "nothing"
        print(f"(looked up: {looked}; {result['model']})")
        if result["follow_ups"]:
            print("Next: " + " · ".join(result["follow_ups"]))
    return 0


def _command(sub, name, summary, details="", examples=(), listed=True):
    """Add a subcommand whose --help shows the summary, details and examples."""
    epilog = "examples:\n" + "\n".join(f"  {e}" for e in examples) if examples else None
    kwargs = {"help": summary} if listed else {}  # unlisted: shown in the grouped epilog instead
    return sub.add_parser(
        name,
        description=_wrap(summary, details),
        epilog=epilog,
        formatter_class=_RAW,
        **kwargs,
    )


def _wrap(*paragraphs: str) -> str:
    """Wrap each paragraph to the terminal width (the raw formatter keeps line breaks)."""
    width = min(shutil.get_terminal_size().columns, 90) - 2
    return "\n\n".join(
        textwrap.fill(" ".join(line.split()), width) if line.strip() else ""
        for para in paragraphs if para
        for line in para.strip().split("\n\n")
    )


def build_parser() -> argparse.ArgumentParser:
    summaries: dict[str, str] = {}

    def top(name, summary, details="", examples=()):
        summaries[name] = summary
        return _command(sub, name, summary, details, examples, listed=False)

    p = argparse.ArgumentParser(
        prog="crm",
        usage="crm [--today YYYY-MM-DD] <command> [options]",
        description=_wrap("Carmen, a local-first personal CRM: drafts birthday, anniversary and holiday "
                          "messages ahead of time and sends them through Messages only after "
                          "you approve them."),
        formatter_class=_RAW,
    )
    p.add_argument("--version", action="version", version=f"Carmen {__version__}",
                   help="show the version and stop")
    p.add_argument("--demo", action="store_true",
                   help="use the demo's made-up data (~/.personal-crm-demo) instead of yours")
    p.add_argument("--today", metavar="YYYY-MM-DD",
                   help="pretend today is this date (to try out plan/send-due)")
    sub = p.add_subparsers(dest="cmd", metavar="<command>", required=True, prog="crm",
                           title="commands", help="one of the commands listed below")

    # ----- setup -----
    top("init", "create the database, or upgrade it to the latest schema",
        "Safe to run any time. Existing databases are backed up before upgrading.",
        ["crm init"])
    imp = top("import", "add or update contacts from a CSV file",
              "Columns: name,nickname,kind,handle,birthday,anniversary,holidays,tags,notes "
              "(nickname, tags and holidays optional). Rows are matched "
              "on handle, so re-importing updates names, notes and dates. See docs/COMMANDS.md > CSV "
              "format and contacts.example.csv.",
              ["crm import data/contacts.csv"])
    imp.add_argument("csv", type=Path, help="path to the CSV file")
    ti = top("tidy", "monthly suggestions: archive people you've lost touch with, add people you talk to",
             "Made by the first daily run of each month (or crm tidy refresh). Archiving keeps "
             "everything but stops drafts and reminders; unarchive brings them back. Cutoffs: "
             "crm settings set tidy_archive_months 12 / tidy_protected_months 36 / tidy_add_min 10; "
             "protect a tag with crm tag edit family --protected.",
             ["crm tidy", "crm tidy archive 4", "crm tidy keep 7", "crm tidy add +12065550101 \"Sam Lee\"",
              "crm tidy not +12065550101", "crm tidy archived", "crm tidy unarchive 4"])
    ti_sub = ti.add_subparsers(dest="tidy_cmd")
    _command(ti_sub, "refresh", "make this month's suggestions now", examples=["crm tidy refresh"])
    _command(ti_sub, "archived", "who's archived", examples=["crm tidy archived"])
    for verb, summary in (("archive", "archive these people"), ("keep", "don't archive them (asked again later)"),
                          ("unarchive", "bring them back")):
        sp = _command(ti_sub, verb, summary, examples=[f"crm tidy {verb} 4"])
        sp.add_argument("ids", type=int, nargs="+")
    ta = _command(ti_sub, "add", "add a suggested number or email as a contact",
                  examples=['crm tidy add +12065550101 "Sam Lee"'])
    ta.add_argument("handle")
    ta.add_argument("name")
    tn = _command(ti_sub, "not", "never suggest adding this number or email", examples=["crm tidy not +12065550101"])
    tn.add_argument("handle")
    cu = top("cleanup", "delete in bulk: old skipped, draft and failed messages, finished reminders, unused "
             "holidays and tags",
             "Without names, lists each kind with how many there are. Skipped and draft messages "
             "still to come are kept: deleted, the next plan would draft them again.",
             ["crm cleanup", "crm cleanup skipped done_reminders"])
    cu.add_argument("kinds", nargs="*", help="which to delete (names from crm cleanup)")
    rs = top("reset", "delete every contact, or start over with an empty database",
             "contacts: every contact with their occasions, messages, notes, reminders, family and "
             "gift ideas (holidays, written messages, tags and settings stay). everything: a fresh, "
             "empty database, as on the first day; phone access off, everyone logged out. Either "
             "way a copy of the database is made first (still encrypted, next to it in "
             "~/.personal-crm), and you type DELETE to confirm. The Keychain key stays.",
             ["crm reset contacts", "crm reset everything"])
    rs.add_argument("what", choices=["contacts", "everything"])
    exp = top("export", "copy everything to plain CSV files (a readable backup)",
              "Writes contacts.csv (same columns as crm import, so it can be imported again), "
              "occasions.csv, holidays.csv, messages.csv, outbox.csv, and contacts.vcf (people "
              "as vCards for Apple Contacts, Google or a phone). The files are NOT "
              "encrypted: they're owner-only and go to ~/.personal-crm/exports/<date-time>/ "
              "unless you give a folder. Keep them somewhere safe, never in the repo.",
              ["crm export", "crm export ~/Documents/crm-backup-2026-12"])
    exp.add_argument("folder", nargs="?", type=Path,
                     help="new or empty folder (default ~/.personal-crm/exports/<date-time>)")
    iv = top("import-vcard", "import people from a vCard file, or straight from the Contacts app",
             "--from-contacts reads this Mac's Contacts app directly (macOS asks once to allow "
             "it; only names, nickname, numbers, emails, birthday, other dates and groups are "
             "read). Or export a file from Contacts: select the people (or All Contacts), then "
             "File > Export > Export vCard. Google Contacts: Export > vCard. Shows what it would "
             "do first: new "
             "contacts, gaps it would fill in ones you have (birthday, anniversary, nickname; "
             "nothing is overwritten), and cards it skips. Filters narrow it to people you "
             "care about; --months / --since use your Messages history (needs Full Disk "
             "Access). Asks before importing unless --yes.",
             ["crm import-vcard --from-contacts --new-only",
              "crm import-vcard --from-contacts --existing-only --with-birthday",
              "crm import-vcard --from-contacts --months 6",
              "crm import-vcard ~/Desktop/Contacts.vcf",
              "crm import-vcard Contacts.vcf --months 6",
              "crm import-vcard Contacts.vcf --with-birthday --tag imported",
              "crm import-vcard Contacts.vcf --name Rivera --yes",
              "crm import-vcard Family.vcf --groups-as-tags"])
    iv.add_argument("file", type=Path, nargs="?", help="the .vcf file (or use --from-contacts)")
    iv.add_argument("--from-contacts", action="store_true",
                    help="read this Mac's Contacts app instead of a file")
    iwho = iv.add_mutually_exclusive_group()
    iwho.add_argument("--new-only", action="store_true", help="only people you don't have yet")
    iwho.add_argument("--existing-only", action="store_true",
                      help="only fill in people you already have (birthdays and the rest); add nobody")
    iv.add_argument("--name", metavar="TEXT", help="only people whose name or nickname contains this")
    iv.add_argument("--with-birthday", action="store_true", help="only people with a birthday")
    iwhen = iv.add_mutually_exclusive_group()
    iwhen.add_argument("--months", type=int, metavar="N",
                       help="only people you've messaged in the last N months (1 = this month)")
    iwhen.add_argument("--since", metavar="YYYY-MM-DD",
                       help="only people you've messaged on or after this day")
    iv.add_argument("--tag", action="append", default=[], metavar="TAG",
                    help="tag everyone imported (repeat for more)")
    iv.add_argument("--groups-as-tags", action="store_true",
                    help="turn the cards' groups (CATEGORIES) into tags")
    iv.add_argument("--yes", action="store_true", help="import without asking")

    ch = top("chats", "find your Messages group chats and their ids",
             "One chat per entry, most recently active first: its name (or who's in it, for "
             "unnamed groups), the people in it (your contacts' names where known), when it "
             "was last active, its id, and whether it's already a contact. Use the id to add "
             "it: crm contact add \"Name\" \"<id>\" --group. Reads chat names, members and "
             "dates only, never message text.",
             ["crm chats", "crm chats --name family", "crm chats --name Sam",
              "crm chats --number +12065550101 --number 2065550102",
              "crm chats --months 3", "crm chats --since 2026-06-01 --name trip",
              "crm chats --all --name +1206"])
    ch.add_argument("--name", metavar="TEXT",
                    help="only chats whose name, members (names or numbers) or id contain this "
                         "(any case)")
    ch.add_argument("--number", action="append", default=[], metavar="PHONE",
                    help="only chats that include this phone number or email, in any format; "
                         "repeat for chats with all of them")
    when = ch.add_mutually_exclusive_group()
    when.add_argument("--months", type=int, metavar="N",
                      help="only chats with a message in the last N months (1 = this month)")
    when.add_argument("--since", metavar="YYYY-MM-DD",
                      help="only chats with a message on or after this day")
    ch.add_argument("--all", action="store_true", help="include one-to-one chats too")
    ch.add_argument("--full", action="store_true",
                    help="show whole chat ids (they're shortened to their last digits otherwise)")

    # ----- people and dates -----
    contact = top("contact", "list, add, edit or remove contacts",
                  "Run `crm contact <action> --help` for each action.",
                  ["crm contact list", 'crm contact add "Sam Rivera" +12065550199',
                   "crm contact edit 4 --handle +12065550100", "crm contact remove 4"])
    csub = contact.add_subparsers(dest="action", metavar="<action>", required=True)
    cl = _command(csub, "list", "show all contacts with their ids and tags",
                  examples=["crm contact list", "crm contact list --tag family",
                            "crm contact list --sort recent",
                            "crm contact list --sort frequent --tag family",
                            "crm contact list --sort frequent --days 30",
                            "crm contact list --months 12"])
    cl.add_argument("--tag", help="only contacts with this tag")
    cl.add_argument("--json", action="store_true",
                    help="everyone's details as JSON (id, name, first, last, nickname, handles, "
                         "kind, tags, birthday, last contact), for scripts")
    cl.add_argument("--sort", choices=["name", "id", "recent", "frequent"], default=None,
                    help="name (default), id, recent = last in touch first, or frequent = "
                         "most messages first, over --days / --months (default the last 3 "
                         "months). Both use crm sync-stats")
    window = cl.add_mutually_exclusive_group()
    window.add_argument("--days", type=int, metavar="N",
                        help="count messages over the last N days (today included); "
                             "implies --sort frequent unless you pick another sort")
    window.add_argument("--months", type=int, metavar="N",
                        help="count messages over the last N months (this month included); "
                             "implies --sort frequent unless you pick another sort")
    cs = _command(csub, "show", "look someone up: the details you want, by what you know",
                  "Give the fields you want (any of: " + ", ".join(lookup.FIELDS) + ") and "
                  "how to find them. With no fields, everything is shown. With fields, each "
                  "match is one tab-separated line (lists joined by commas), for scripts. No "
                  "match is an error (exit 1). --json prints a list of objects instead.",
                  ["crm contact show 4", "crm contact show id nickname --name Sam",
                   "crm contact show first last --handle +12065550199",
                   "crm contact show id handle --tag family", "crm contact show --name Sam --json"])
    cs.add_argument("items", nargs="*", metavar="field|id",
                    help="fields to show, and/or a contact id")
    cs.add_argument("--id", type=int, dest="find_id", metavar="ID")
    cs.add_argument("--name", help="their name contains this (any case)")
    cs.add_argument("--nickname", help="their nickname contains this")
    cs.add_argument("--handle", metavar="PHONE|EMAIL", help="one of their numbers or emails, any format")
    cs.add_argument("--tag", help="they have this tag")
    cs.add_argument("--json", action="store_true", help="a JSON list of objects")
    cn = _command(csub, "names", "how each person's name splits into first and last",
                  "First = the first word of the full name, last = the last word, unless you "
                  "set them (crm contact edit --first / --last) or a vCard import did. Names "
                  "of three words or more are marked: check those. {first} uses the nickname "
                  "first; {last} the last name.",
                  ["crm contact names", "crm contact names --unclear"])
    cn.add_argument("--unclear", action="store_true", help="only names worth checking")
    ca = _command(csub, "add", "add a person or a group chat",
                  "Prints the new contact's id; use it to add occasions.",
                  ['crm contact add "Sam Rivera" +12065550199 --notes "Gym buddy"',
                   'crm contact add "Sam Rivera" +12065550199 --tag friends --tag gym',
                   'crm contact add "Robert Smith" +12065550123 --nickname Rob',
                   'crm contact add "Family Chat" "iMessage;+;chat123" --group'])
    ca.add_argument("name", help="full name; messages use the first word")
    ca.add_argument("handle", nargs="?",
                    help="phone number, email, or a group chat's id: the whole id, or its last "
                         "digits as crm chats shows them")
    ca.add_argument("--group", action="store_true", help="the handle is a group chat")
    ca.add_argument("--chat", metavar="NAME",
                    help="add a group chat by its name or members instead of its id "
                         "(as crm chats --name finds it); implies --group")
    ca.add_argument("--first", metavar="NAME", help="first name, if it isn't the first word")
    ca.add_argument("--last", metavar="NAME", help="last name, if it isn't the last word")
    ca.add_argument("--notes", help="private notes (encrypted)")
    ca.add_argument("--nickname", help="what you call them; {first} in messages uses it")
    ca.add_argument("--also", action="append", default=[], metavar="HANDLE",
                    help="another number or email they use (repeat for more); their activity "
                         "counts all of them, messages go to the main one")
    ca.add_argument("--label", metavar="NAME",
                    help="what their number or email is: Mobile, Home, Work… (crm contact numbers names the rest)")
    ca.add_argument("--service", choices=["imessage", "sms"],
                    help="how to text this person (default: detected by sync-stats, else iMessage)")
    ca.add_argument("--tag", action="append", default=[], metavar="TAG",
                    help="give them a tag (repeat for more); they get that tag's holidays")
    ce = _command(csub, "edit", "change a contact's name, handle or notes",
                  "Same contact afterwards: occasions and message history are kept. "
                  "Pending messages go to the new handle.",
                  ["crm contact edit 4 --handle +12065550100", 'crm contact edit 4 --notes ""',
                   "crm contact edit 4 --service sms", "crm contact edit 4 --timezone Asia/Tokyo",
                   "crm contact edit 4 --wants-personal", "crm contact edit 4 --nickname Rob",
                   "crm contact edit 4 --every 3w", "crm contact edit 4 --every never",
                   'crm contact edit 4 --first "Mary Ann" --last Lee'])
    ce.add_argument("id", type=int, help="contact id (from crm contact list)")
    ce.add_argument("--name")
    ce.add_argument("--handle")
    ce.add_argument("--notes", help='new notes; "" clears them')
    ce.add_argument("--nickname", help='what you call them, used for {first}; "" clears it')
    ce.add_argument("--also", action="append", default=[], metavar="HANDLE",
                    help="add another number or email they use (repeat for more)")
    ce.add_argument("--drop", action="append", default=[], metavar="HANDLE",
                    help="remove one of their other numbers or emails")
    ce.add_argument("--service", choices=["imessage", "sms", "auto"],
                    help="sms for Android; auto = use what sync-stats detected")
    ce.add_argument("--send-to", metavar="HANDLE",
                    help="which of their numbers or emails messages go to (one they already have); "
                         "it becomes the main one, the old one stays as another")
    ce.add_argument("--send-via", choices=["messages", "whatsapp"],
                    help="whatsapp = one-tap send: their approved messages wait in crm whatsapp "
                         "with a link that opens WhatsApp, instead of going through Messages")
    ce.add_argument("--wants-personal", action=argparse.BooleanOptionalAction, default=None,
                    help="flag their holiday drafts when no personal message is written")
    ce.add_argument("--private", action=argparse.BooleanOptionalAction, default=None, dest="llm_private",
                    help="keep their about line, reminders and recent catch-ups out of what the local model "
                         "is told (crm improve --mode personal)")
    ce.add_argument("--call", metavar="WORDS", dest="terms",
                    help='what you call them, for {term}: "bro" or "sis, queen" (one is picked each time); '
                         '"" clears it')
    ce.add_argument("--first", metavar="NAME",
                    help='their first name, when the full name doesn\'t start with it; "" = the first word again')
    ce.add_argument("--last", metavar="NAME",
                    help='their last name (used by {last}), e.g. "van der Berg"; "" = the last word again')
    ce.add_argument("--every", metavar="INTERVAL",
                    help="how often to reach out to them: e.g. 21d, 3w, 2m; never = no reach-out "
                         "reminders; tags = go by their tags again")
    ce.add_argument("--timezone", metavar="ZONE",
                    help='e.g. Europe/London, or a city (Lagos): their messages go out at your daily '
                         'run time there; "" clears it')
    cr = _command(csub, "remove", "delete a contact",
                  "Also deletes their occasions and all their messages, including sent "
                  "history. Asks for confirmation unless --yes is given.",
                  ["crm contact remove 4"])
    cr.add_argument("id", type=int, help="contact id (from crm contact list)")
    cr.add_argument("--yes", action="store_true", help="don't ask for confirmation")

    cme = _command(csub, "me", "mark which contact is you",
                   "Normally the contact with your own number (CRM_MY_HANDLE) is you. You get no "
                   "drafts, reach-out reminders, tidy-up or merge suggestions, and aren't in the "
                   "Report; you can still write to yourself. Without an id, says who's you.",
                   ["crm contact me", "crm contact me 4", "crm contact me 4 --not"])
    cme.add_argument("id", type=int, nargs="?", help="contact id (from crm contact list)")
    cme.add_argument("--not", dest="is_not", action="store_true", help="this contact isn't you")

    cph = _command(csub, "photo", "a contact's photo: set it from a file, save it, or remove it",
                   "A JPEG, PNG, HEIC, GIF or TIFF, kept as a small JPEG, encrypted with the rest. "
                   "--from-contacts brings in pictures from this Mac's Contacts app for everyone "
                   "(by their numbers and emails): it fills gaps and refreshes earlier ones from "
                   "Contacts, never one you chose. Never in texts, the digest or exports.",
                   ["crm contact photo 4 ~/Pictures/jo.jpg", "crm contact photo 4 --save jo.jpg",
                    "crm contact photo 4 --remove", "crm contact photo --from-contacts --dry-run"])
    cph.add_argument("id", type=int, nargs="?", help="contact id (not with --from-contacts)")
    cph.add_argument("file", type=Path, nargs="?", help="the picture to use")
    cph.add_argument("--save", type=Path, metavar="FILE", help="write their photo to this file")
    cph.add_argument("--remove", action="store_true", help="take their photo away")
    cph.add_argument("--from-contacts", action="store_true", help="pictures from the Contacts app, for everyone")
    cph.add_argument("--dry-run", action="store_true", help="with --from-contacts: say what would change")

    _command(csub, "duplicates", "people who look like the same person, likeliest first",
                   "Compares names (same name, words in another order, a typo, a nickname, an "
                   "initial) and birthdays. Merge a pair with crm contact merge, or stop seeing "
                   "it with crm contact not-duplicates.",
                   ["crm contact duplicates"])
    cm = _command(csub, "merge", "merge two people into one",
                  "Keeps the first and moves everything from the second into it: numbers and "
                  "emails, dates, notes, calls, reminders, tags, written messages and message "
                  "history; then deletes the second. Where both have something, the first one "
                  "wins. Shows what it will do and asks first, unless --yes.",
                  ["crm contact merge 4 9", "crm contact merge 4 9 --yes"])
    cm.add_argument("keep", type=int, help="the contact to keep")
    cm.add_argument("other", type=int, help="the contact to merge into it (deleted after)")
    cm.add_argument("--yes", action="store_true", help="don't ask for confirmation")
    cz = _command(csub, "zones", "set time zones for people abroad, from their number's country",
                  "For people with no time zone whose main number is from another country with "
                  "one time zone (Nigeria: Lagos, UK: London, ...). Without a time zone they get "
                  "messages at your time, which can be the middle of the night there. Shows who "
                  "and asks first, unless --yes. Countries with several time zones (Australia, "
                  "Brazil, Mexico, ...) are listed by country, with their zones and a crm contact "
                  "zone command to set one for all of them.",
                  ["crm contact zones", "crm contact zones --yes"])
    cz.add_argument("--yes", action="store_true", help="don't ask for confirmation")
    czs = _command(csub, "zone", "set one time zone for several people at once",
                   "Replaces any time zone they had. A city works too, looked up on this Mac "
                   "(\"Portland, Maine\" when there's more than one). \"\" (or none) clears it: "
                   "their messages go at your daily run time. For everyone in a tag: crm tag zone.",
                   ["crm contact zone America/Chicago 4 9 12", "crm contact zone Lagos 7",
                    "crm contact zone \"Portland, Maine\" 4", "crm contact zone none 4"])
    czs.add_argument("zone", help='a city (Lisbon, "Portland, Maine") or a zone name like America/Chicago; '
                                  '"none" clears it')
    czs.add_argument("ids", type=int, nargs="+", metavar="ID", help="contact ids")
    cw = _command(csub, "whatsapp", "people you mostly talk to on WhatsApp: send to them there",
                  "Lists people most of whose messages with you in the last 12 months were on "
                  "WhatsApp (at least 5) but who are still sent to through Messages, with the "
                  "counts. Asks before switching them to WhatsApp one-tap sends, unless --yes. "
                  "--keep leaves someone on Messages and stops suggesting it for them.",
                  ["crm contact whatsapp", "crm contact whatsapp --yes", "crm contact whatsapp --keep 4 9"])
    cw.add_argument("--yes", action="store_true", help="switch everyone listed without asking")
    cw.add_argument("--keep", type=int, nargs="+", metavar="ID",
                    help="keep these people on Messages and stop suggesting WhatsApp for them")
    cnum = _command(csub, "numbers", "their numbers and emails, and what each one is: Mobile, Home, Work…",
                    "With just an id, lists them (the one messages go to first). With a number or email "
                    "of theirs (any format) and a name, names it: Mobile, iPhone, Home, Work, Main, "
                    "School, Other, or your own words. --clear takes the name off. Importing from "
                    "Contacts or a vCard brings the names in too.",
                    ["crm contact numbers 4", "crm contact numbers 4 +12065550101 Mobile",
                     'crm contact numbers 4 sam@work.com "Work email"', "crm contact numbers 4 +12065550101 --clear"])
    cnum.add_argument("id", type=int, help="contact id (from crm contact list)")
    cnum.add_argument("handle", nargs="?", metavar="PHONE|EMAIL", help="one of their numbers or emails")
    cnum.add_argument("label", nargs="?", metavar="NAME", help="what it is: Mobile, Home, Work…")
    cnum.add_argument("--clear", action="store_true", help="take the name off")
    cnd = _command(csub, "not-duplicates", "two people aren't the same: stop suggesting them",
                   examples=["crm contact not-duplicates 4 9", "crm contact not-duplicates 4 9 --undo"])
    cnd.add_argument("a", type=int)
    cnd.add_argument("b", type=int)
    cnd.add_argument("--undo", action="store_true", help="suggest them again")

    fm = top("family", "who's related to whom: partners, children, parents, siblings",
             "Link someone to another contact (kept both ways), or add a relative who isn't a "
             "contact by name, with a birthday if you know it. The relation can be partner, "
             "child, parent, sibling, or your own word (wife, son, stepdad, best friend). "
             "Partners share an anniversary: if only one has one, the other gets it too, so "
             "both get a message (--no-share turns that off). The daily digest mentions "
             "relatives' birthdays in the coming week.",
             ["crm family list 4", "crm family add 4 wife --contact 9",
              "crm family add 4 son --name Leo --birthday 2021-12-04",
              "crm family edit 12 --no-share", "crm family remove 12"])
    fsub = fm.add_subparsers(dest="action", metavar="<action>", required=True)
    fl = _command(fsub, "list", "someone's family, with link ids and birthdays", examples=["crm family list 4"])
    fl.add_argument("id", type=int, help="contact id")
    fa = _command(fsub, "add", "link a relative",
                  examples=["crm family add 4 partner --contact 9", "crm family add 4 daughter --name Mia"])
    fa.add_argument("id", type=int, help="contact id")
    fa.add_argument("relation", help="partner, child, parent, sibling, or a word like wife or son")
    fwho = fa.add_mutually_exclusive_group(required=True)
    fwho.add_argument("--contact", type=int, metavar="ID", help="the relative is this contact")
    fwho.add_argument("--name", help="the relative's name, if they aren't a contact")
    fa.add_argument("--birthday", metavar="DATE", help="YYYY-MM-DD or MM-DD (with --name)")
    fe = _command(fsub, "edit", "change a family link (id from crm family list)",
                  examples=["crm family edit 12 --relation husband", "crm family edit 13 --birthday 2021-12-04",
                            "crm family edit 12 --no-share"])
    fe.add_argument("link", type=int, help="link id")
    fe.add_argument("--relation")
    fe.add_argument("--name")
    fe.add_argument("--birthday", metavar="DATE", help='YYYY-MM-DD or MM-DD; "" clears it')
    fshare = fe.add_mutually_exclusive_group()
    fshare.add_argument("--share", dest="share", action="store_true", default=None,
                        help="partners: share an anniversary (the default)")
    fshare.add_argument("--no-share", dest="share", action="store_false",
                        help="partners: each keeps their own anniversary, or none")
    fr = _command(fsub, "remove", "remove a family link (both ways)", examples=["crm family remove 12"])
    fr.add_argument("link", type=int, help="link id")

    cn = top("connect", "who you met through whom, and who knows whom (the connections graph)",
             "Say who introduced you to someone, and link people who know each other (family, "
             "friends, close friends, work, acquaintances or other). Partners and family linked "
             "under Family count too. "
             "Suggestions come from people in the same group chat (its members, never its "
             "messages), at the same small event, or with the same tag. Stays on this Mac: never in texts, the "
             "digest, the menu bar or exports. The web app's Connections page draws it.",
             ["crm connect met 7 --through 4 --note \"2021, Jo's birthday\"", "crm connect link 7 9 --as work",
              "crm connect link me 7 --note \"best friends\"",
              "crm connect list 7", "crm connect suggest"])
    csub = cn.add_subparsers(dest="action", metavar="<action>", required=True)
    cl = _command(csub, "list", "someone's connections (or, with no id, the whole picture)",
                  examples=["crm connect list 7", "crm connect list"])
    cl.add_argument("id", type=int, nargs="?", help="contact id")
    cm = _command(csub, "met", "how you met someone: where, when, through whom (--clear: forget it)",
                  examples=["crm connect met 7 --where \"UW\" --when 2019", "crm connect met 7 --through 4",
                            "crm connect met 7 --when 2019-06-14 --make-event \"Orientation\" --about \"Same floor\"",
                            "crm connect met 7 --make-event \"Jo's party\" --with 4 9",
                            "crm connect met 7 --through 4 --event 3", "crm connect met 7 --clear"])
    cm.add_argument("id", type=int, help="the person you met")
    cm.add_argument("--where", metavar="PLACE", help="where you met (\"\" clears it)")
    cm.add_argument("--when", metavar="DATE", help="2019, 2019-06 or 2019-06-14 (\"\" clears it)")
    cm.add_argument("--through", type=int, metavar="ID", help="who introduced you")
    cm.add_argument("--note", help="anything else about it")
    cm.add_argument("--event", type=int, metavar="ID", help="the event it was at")
    cm.add_argument("--make-event", metavar="NAME",
                    help="make an event of it, with this name (that day, there); needs the whole date")
    cm.add_argument("--about", metavar="TEXT", help="with --make-event: the event's description")
    cm.add_argument("--with", dest="with_ids", type=int, nargs="+", default=[], metavar="ID",
                    help="with --make-event: who else was there")
    cm.add_argument("--clear", action="store_true", help="forget how you met")
    ck = _command(csub, "link", "two people know each other (\"me\" for you)",
                  examples=["crm connect link 7 9 --as work", "crm connect link me 7 --note \"best friends\""])
    ck.add_argument("a", help="contact id, or me")
    ck.add_argument("b", help="contact id, or me")
    ck.add_argument("--as", dest="kind", default="friends", choices=connections.KINDS)
    ck.add_argument("--note")
    cu = _command(csub, "unlink", "remove a link (its id from crm connect list)", examples=["crm connect unlink 12"])
    cu.add_argument("link", type=int)
    cs = _command(csub, "suggest", "pairs who might know each other",
                  examples=["crm connect suggest", "crm connect suggest 7"])
    cs.add_argument("id", type=int, nargs="?", help="only suggestions with this person")
    cnot = _command(csub, "not", "a suggested pair isn't related: don't suggest it again",
                    examples=["crm connect not 7 9"])
    cnot.add_argument("a", type=int)
    cnot.add_argument("b", type=int)

    ci = top("circle", "circles you name yourself (\"Uni friends\") on the connections graph",
             "Make a circle, name it and put people in it. It shows on the Connections page beside "
             "the circles found on their own (families, group chats, events, tags), and its people "
             "show on the graph even with no link yet. Stays on this Mac, like connections.",
             ["crm circle new \"Uni friends\" 4 7 9", "crm circle add 1 12", "crm circle list",
              "crm circle message 1 \"Dinner on Friday, {first}?\""])
    cisub = ci.add_subparsers(dest="action", metavar="<action>", required=True)
    _command(cisub, "list", "your circles and who's in them", examples=["crm circle list"])
    cin = _command(cisub, "new", "make a circle (with people, if you like)",
                   examples=["crm circle new \"Uni friends\"", "crm circle new \"Book club\" 4 7"])
    cin.add_argument("name")
    cin.add_argument("ids", type=int, nargs="*", help="contact ids")
    cirn = _command(cisub, "rename", "rename a circle", examples=["crm circle rename 1 \"College friends\""])
    cirn.add_argument("circle", type=int, help="circle id")
    cirn.add_argument("name")
    cid = _command(cisub, "delete", "delete a circle (its people stay)", examples=["crm circle delete 1"])
    cid.add_argument("circle", type=int, help="circle id")
    for action, what in (("add", "put people in a circle"), ("remove", "take people out of a circle")):
        cia = _command(cisub, action, what, examples=[f"crm circle {action} 1 12 14"])
        cia.add_argument("circle", type=int, help="circle id")
        cia.add_argument("ids", type=int, nargs="+", help="contact ids")
    cim = _command(cisub, "message", "the same note to everyone in a circle: a draft each, to approve",
                   "Each person gets their own draft, with {first}, {last}, {name} and {circle} filled in "
                   "for them; approve them in Drafts or with crm approve. Archived people are left out.",
                   examples=["crm circle message 1 \"Dinner on Friday, {first}?\"",
                             "crm circle message 1 \"Happy new term!\" --on 2027-01-10 --at 9am"])
    cim.add_argument("circle", type=int, help="circle id")
    cim.add_argument("text")
    cim.add_argument("--on", metavar="YYYY-MM-DD", help="send date (default today)")
    cim.add_argument("--label", help="what it's for, shown in the outbox (default: the circle's name)")
    cim.add_argument("--at", metavar="TIME", help="send time on the day, e.g. 5pm (default: the daily run time)")
    cic = _command(cisub, "chat", "a group chat with everyone in a circle: the one you have, or a link to start it",
                   "Lists the group chats you already have with exactly them (add one with crm contact add "
                   "NAME --chat ...), and a link that opens Messages with them filled in. Carmen never makes "
                   "the group: you send its first message in Messages.",
                   examples=["crm circle chat 1", "open \"$(crm circle chat 1 --link)\""])
    cic.add_argument("circle", type=int, help="circle id")
    cic.add_argument("--link", action="store_true", help="print only the link")

    gf = top("gift", "gift ideas per person, shown in the digest before their birthday",
             "Two weeks before someone's birthday, and again one week before, the daily digest "
             "lists their ideas that aren't given yet. Mark one given when you've given it.",
             ['crm gift add 4 "the new Le Guin book"', "crm gift list 4", "crm gift given 7",
              "crm gift remove 7"])
    gsub = gf.add_subparsers(dest="action", metavar="<action>", required=True)
    gl = _command(gsub, "list", "someone's gift ideas (or everyone's with a birthday soon)",
                  examples=["crm gift list 4", "crm gift list"])
    gl.add_argument("id", type=int, nargs="?", help="contact id (none: birthdays in the next two weeks)")
    ga = _command(gsub, "add", "add a gift idea", examples=['crm gift add 4 "a scarf, green"'])
    ga.add_argument("id", type=int, help="contact id")
    ga.add_argument("text")
    gg = _command(gsub, "given", "mark a gift idea given (or --undo)", examples=["crm gift given 7"])
    gg.add_argument("gift", type=int, help="gift idea id")
    gg.add_argument("--on", metavar="YYYY-MM-DD", type=date.fromisoformat, help="when (default today)")
    gg.add_argument("--undo", action="store_true", help="not given after all")
    gr = _command(gsub, "remove", "delete a gift idea", examples=["crm gift remove 7"])
    gr.add_argument("gift", type=int, help="gift idea id")

    tg = top("tag", "group contacts with tags, e.g. family or coworkers",
             "A holiday given to a tag (crm holiday assign) reaches everyone with it, "
             "including people tagged later. Tags are made the first time you use them.",
             ["crm tag list", "crm tag add family 4 7 9", "crm contact list --tag family",
              "crm holiday assign Christmas --tag family"])
    tsub = tg.add_subparsers(dest="action", metavar="<action>", required=True)
    _command(tsub, "list", "show tags with how many contacts have each and the holidays they give",
             examples=["crm tag list"])
    ta = _command(tsub, "add", "give contacts a tag",
                  "They also get every holiday given to that tag.",
                  ["crm tag add family 4", "crm tag add coworkers 4 7 9"])
    ta.add_argument("tag", help="tag name (made if new)")
    ta.add_argument("ids", type=int, nargs="+", metavar="id", help="contact ids")
    tr = _command(tsub, "remove", "take a tag off contacts",
                  "Holidays they only had through that tag are taken back; unsent messages "
                  "for them are skipped.",
                  ["crm tag remove family 4", "crm tag remove coworkers 4 7"])
    tr.add_argument("tag")
    tr.add_argument("ids", type=int, nargs="+", metavar="id", help="contact ids")
    tn = _command(tsub, "rename", "rename a tag", examples=['crm tag rename work coworkers'])
    tn.add_argument("tag")
    tn.add_argument("new_name")
    tev = _command(tsub, "edit", "how often to reach out to everyone with a tag, or protect it from tidy-up",
                   "Anyone with the tag shows up in crm due (and the daily digest) once it's "
                   "been longer than this since you were in touch. With several tags, the most "
                   "frequent wins; a person's own setting (crm contact edit --every) beats both.",
                   ["crm tag edit close-friends --every 30d", "crm tag edit family --every 2w",
                    "crm tag edit coworkers --every off", "crm tag edit family --protected"])
    tev.add_argument("tag")
    tev.add_argument("--every", metavar="INTERVAL", help="e.g. 30d, 2w, 3m (90 days), or off")
    tev.add_argument("--protected", action=argparse.BooleanOptionalAction, default=None,
                     help="the monthly tidy-up waits longer before suggesting to archive its people")
    tev.add_argument("--reach-out", action=argparse.BooleanOptionalAction, default=None,
                     help="--no-reach-out: no 'it's been a while' reminders for its people (unless they "
                          "have their own interval); --reach-out turns them back on")
    tcall = _command(tsub, "call", "set what you call everyone with a tag, for {term}",
                     "Only people with nothing set yet, unless --replace (theirs swapped for these) "
                     "or --add (these added after theirs, no repeats); --only for some of them "
                     "(always set, or added to with --add). Several words, comma-"
                     "separated: one is picked for each message. Each person's own (crm contact "
                     "edit --call) can be changed after.",
                     ['crm tag call brothers bro', 'crm tag call girls "queen, sis"',
                      'crm tag call family fam --replace', 'crm tag call family fam --add',
                      'crm tag call family sis --only 4 9'])
    tcall.add_argument("tag")
    tcall.add_argument("words", help='"bro", or several: "sis, queen"')
    tcall_how = tcall.add_mutually_exclusive_group()
    tcall_how.add_argument("--replace", action="store_true",
                           help="swap theirs for these, for people who have their own")
    tcall_how.add_argument("--add", action="store_true", help="add these after theirs (no repeats, up to 5 in all)")
    tcall.add_argument("--only", type=int, nargs="+", metavar="ID", help="only these people in it (contact ids)")
    tz = _command(tsub, "zone", "set one time zone for everyone with a tag",
                  "Only people with no time zone yet, unless --replace; --only for some of them "
                  "(always set). \"none\" clears it (with --replace or --only).",
                  ["crm tag zone uk-friends Europe/London", "crm tag zone lagos-crew Lagos",
                   "crm tag zone family America/Chicago --replace",
                   "crm tag zone family America/Denver --only 4 9"])
    tz.add_argument("tag")
    tz.add_argument("zone", help='a city (Lagos) or a zone name like Europe/London; "none" clears it')
    tz.add_argument("--replace", action="store_true", help="also change people who already have one")
    tz.add_argument("--only", type=int, nargs="+", metavar="ID", help="only these people in it (contact ids)")
    td = _command(tsub, "delete", "delete a tag from every contact",
                  "Holidays it gave are taken back; unsent messages for them are skipped.",
                  ["crm tag delete gym"])
    td.add_argument("tag")

    du = top("due", "who's due a message: past how often you want to talk, or well past your usual",
             "Someone is due when it's been longer than their interval (crm tag edit --every, "
             "or crm contact edit --every) or at least twice their usual gap (and a week). A "
             "message either way, or a call or catch-up you logged with crm touched, counts as "
             "being in touch. Snoozed people are left out. Each comes with their latest note "
             "and who usually starts. Run crm sync-stats first if the counts look old.",
             ["crm due", "crm due --tag close-friends", "crm due --all"])
    du.add_argument("--tag", help="only people with this tag")
    du.add_argument("--all", action="store_true",
                    help="also people who aren't due yet (when they will be) and who's snoozed")

    ca = top("calendar", "what's coming up, day by day: dates, holidays, messages, reminders",
             "Birthdays, anniversaries and other dates; holidays (with how many people get "
             "them); messages going out and their status; follow-up reminders; and who's due a "
             "message (today for anyone due now, else the day they will be). The web app's "
             "Calendar page shows the same by month or week.",
             ["crm calendar", "crm calendar --days 30", "crm calendar --from 2026-12-20 --days 14",
              "crm calendar --only birthday --only holiday"])
    ca.add_argument("--from", dest="start", metavar="YYYY-MM-DD", type=date.fromisoformat,
                    help="the first day (default today)")
    ca.add_argument("--days", type=int, default=14, help="how many days (default 14, at most 100)")
    ca.add_argument("--only", action="append", choices=agenda.KINDS, metavar="KIND",
                    help="only this kind (repeat for more): " + ", ".join(agenda.KINDS))

    nt = top("note", "dated notes about people: what's new with them",
             "Notes show on their page with your calls and catch-ups, newest first; the latest "
             "one comes with their reach-out reminder, so a nudge has something to ask about. "
             "Kept in the encrypted database.",
             ['crm note add 4 "Started a new job at the library"', "crm note list 4"])
    nsub = nt.add_subparsers(dest="action", metavar="<action>", required=True)
    na = _command(nsub, "add", "add a note",
                  examples=['crm note add 4 "Moving to Denver in March"',
                            'crm note add 4 "Met her new dog" --on 2026-11-20'])
    na.add_argument("id", type=int, help="contact id (from crm contact list)")
    na.add_argument("text")
    na.add_argument("--on", metavar="YYYY-MM-DD", help="the day it's about (default today)")
    nl = _command(nsub, "list", "someone's notes, calls and catch-ups, newest first",
                  examples=["crm note list 4"])
    nl.add_argument("id", type=int, help="contact id")
    ned = _command(nsub, "edit", "change a note's text or day",
                   examples=['crm note edit 7 --text "Started at the library"', "crm note edit 7 --on yesterday"])
    ned.add_argument("note_id", type=int, help="note id (from crm note list)")
    ned.add_argument("--text")
    ned.add_argument("--on", metavar="YYYY-MM-DD")
    nr = _command(nsub, "remove", "delete a note, or a call or catch-up (t + its id)",
                  examples=["crm note remove 7", "crm note remove t3"])
    nr.add_argument("note_id", help="note id, or t<id> for a call or catch-up (from crm note list)")

    ev = top("event", "events: a party, a dinner, a wedding, and who you saw or met there",
             "Being at a past event with someone counts as being in touch. Events show on the "
             "calendar and on each person's timeline; mark who you met there. With a message after "
             "(--message), the day after it a draft is made for everyone there, to approve as usual. "
             "Labels (Work, Family) are the event's own, to find it by; tags are your contacts': add "
             "everyone with one (with --tag), or give everyone there one (tag).",
             ['crm event add "Jo\'s birthday party" --on 2026-12-05 --time 7pm --at "Jo\'s place" --with 4 5 --met 9',
              'crm event edit 3 --message "So good to see you at {event}, {first}!"',
              'crm event with 3 --tag "Book club"', 'crm event tag 3 "Tech Conf 2026" --met',
              "crm event label 3 Work", "crm event list --label Work", "crm event show 3"])
    esub = ev.add_subparsers(dest="action", metavar="<action>", required=True)
    ea = _command(esub, "add", "add an event",
                  examples=['crm event add "Team dinner" --on yesterday --with 4 5',
                            'crm event add "Ana\'s wedding" --on 2027-06-12 --at Savannah'])
    ea.add_argument("name")
    ea.add_argument("--on", metavar="YYYY-MM-DD", help="the day (default today; later days are fine)")
    ea.add_argument("--at", dest="place", help="where")
    ea.add_argument("--notes")
    ea.add_argument("--time", help="when it starts: 7pm, 19:30")
    ea.add_argument("--until", help="when it ends")
    ea.add_argument("--message", help="a message drafted for everyone there the day after: "
                    "{first} {last} {name} {event}, e.g. \"So good to see you at {event}, {first}!\"")
    ea.add_argument("--with", dest="people", type=int, nargs="+", default=[], metavar="ID",
                    help="contact ids of who's going or was there")
    ea.add_argument("--met", type=int, nargs="+", default=[], metavar="ID",
                    help="contact ids of people you met there")
    ea.add_argument("--tag", action="append", default=[], metavar="TAG",
                    help="add everyone with this contact tag too (repeat for more)")
    ea.add_argument("--label", action="append", default=[], metavar="LABEL",
                    help="a label for the event: Work, Family (repeat for more)")
    el = _command(esub, "list", "every event, newest first",
                  examples=["crm event list", "crm event list --search jo", "crm event list --label Work"])
    el.add_argument("--search", help="words in the name, place, notes, a label or a person's name")
    el.add_argument("--label", help="only events with this label")
    _command(esub, "labels", "every event label, with how many events have it", examples=["crm event labels"])
    elab = _command(esub, "label", "put labels on an event (its own, to find it by; not contact tags)",
                    examples=["crm event label 3 Work", 'crm event label 3 Family "Birthday party"'])
    elab.add_argument("event", type=int)
    elab.add_argument("labels", nargs="+", metavar="LABEL")
    eunl = _command(esub, "unlabel", "take labels off an event", examples=["crm event unlabel 3 Work"])
    eunl.add_argument("event", type=int)
    eunl.add_argument("labels", nargs="+", metavar="LABEL")
    etag = _command(esub, "tag", "give everyone at an event a contact tag (made if new), e.g. to keep up with "
                    "the people from a conference", "Not you. Holidays the tag gives reach them too.",
                    examples=['crm event tag 3 "Tech Conf 2026"', 'crm event tag 3 "Tech Conf 2026" --met'])
    etag.add_argument("event", type=int)
    etag.add_argument("tag")
    etag.add_argument("--met", action="store_true", help="only the people you met there")
    es = _command(esub, "show", "an event and who was there", examples=["crm event show 3"])
    es.add_argument("event", type=int, help="event id (from crm event list)")
    ee = _command(esub, "edit", "change an event (an empty --at or --notes clears it)",
                  examples=['crm event edit 3 --on 2026-12-06', 'crm event edit 3 --at ""'])
    ee.add_argument("event", type=int)
    ee.add_argument("--name")
    ee.add_argument("--on", metavar="YYYY-MM-DD")
    ee.add_argument("--at", dest="place")
    ee.add_argument("--notes")
    ee.add_argument("--time", help='start time ("" clears it and the end)')
    ee.add_argument("--until", help='end time ("" clears it)')
    ee.add_argument("--message", help='the message after it ("" removes it and its unsent drafts)')
    eim = _command(esub, "import", "bring in events from this Mac's Calendar app",
                   "Shows what it found first (with the contacts among each one's attendees) and asks "
                   "before adding; one already imported is never added again. Reads only the title, "
                   "times, location, calendar and attendees, never notes. macOS asks once to allow it.",
                   examples=["crm event import", "crm event import --from 2026-11-01 --to 2026-12-31",
                             'crm event import --calendar "Partiful" --yes'])
    eim.add_argument("--from", dest="start", metavar="YYYY-MM-DD", type=date.fromisoformat,
                     help="the first day (default 30 days ago)")
    eim.add_argument("--to", dest="end", metavar="YYYY-MM-DD", type=date.fromisoformat,
                     help="the last day (default 30 days from now)")
    eim.add_argument("--calendar", action="append", metavar="NAME",
                     help="only this calendar (repeat for more)")
    eim.add_argument("--yes", action="store_true", help="import without asking")
    efu = _command(esub, "follow-up", "draft the message after it now (it's over) for anyone without one",
                   examples=["crm event follow-up 3"])
    efu.add_argument("event", type=int)
    er = _command(esub, "remove", "delete an event", examples=["crm event remove 3"])
    er.add_argument("event", type=int)
    ew = _command(esub, "with", "add people who were there (--met: you met them there; --tag: everyone with a tag)",
                  examples=["crm event with 3 4 5", "crm event with 3 9 --met", 'crm event with 3 --tag "Book club"'])
    ew.add_argument("event", type=int)
    ew.add_argument("ids", type=int, nargs="*", metavar="ID")
    ew.add_argument("--met", action="store_true")
    ew.add_argument("--tag", action="append", default=[], metavar="TAG",
                    help="everyone with this contact tag (people, not you or archived ones; repeat for more)")
    ewo = _command(esub, "without", "take people off an event", examples=["crm event without 3 5"])
    ewo.add_argument("event", type=int)
    ewo.add_argument("ids", type=int, nargs="+", metavar="ID")
    em = _command(esub, "met", "mark that you met someone there (or --not)", examples=["crm event met 3 9"])
    em.add_argument("event", type=int)
    em.add_argument("id", type=int)
    em.add_argument("--not", dest="undo", action="store_true")
    en = _command(esub, "note", "a line about someone at the event (\"\" clears it)",
                  examples=['crm event note 3 4 "talked about her new job"'])
    en.add_argument("event", type=int)
    en.add_argument("id", type=int)
    en.add_argument("text")

    tl = top("timeline", "someone's story: everything about them by date, newest first",
             "Messages Carmen sent or skipped, your notes, logged catch-ups, calls from this Mac, "
             "texting per month (counts only), gifts given, reminders done, dated milestones and "
             "when they were added or archived. Their page's Overview shows the same, under Timeline.",
             ["crm timeline 4", "crm timeline 4 --only note --only call", "crm timeline 4 --limit 0"])
    tl.add_argument("id", type=int, help="contact id (from crm contact list)")
    tl.add_argument("--only", action="append", choices=timeline.TYPES, metavar="TYPE",
                    help="only this type (repeat for more): " + ", ".join(timeline.TYPES))
    tl.add_argument("--limit", type=int, default=30, help="how many lines (default 30; 0 = all)")

    rm_ = top("remind", "follow-up reminders: ask about something on a given day",
              "Due reminders are in the daily digest and on the Reach out page until you mark "
              "them done.",
              ['crm remind add 4 "ask how the interview went" --in 2w', "crm remind list",
               "crm remind done 3"])
    rsub = rm_.add_subparsers(dest="action", metavar="<action>", required=True)
    ra = _command(rsub, "add", "add a reminder",
                  examples=['crm remind add 4 "ask how the interview went" --in 14d',
                            'crm remind add 4 "wish luck for the marathon" --on 2027-04-18'])
    ra.add_argument("id", type=int, help="contact id")
    ra.add_argument("text")
    when = ra.add_mutually_exclusive_group(required=True)
    when.add_argument("--in", dest="in_", metavar="SPAN", help="from today: 3d, 2w, 1m (calendar month)")
    when.add_argument("--on", metavar="YYYY-MM-DD", help="a day (today or later)")
    rl = _command(rsub, "list", "open reminders, soonest first",
                  examples=["crm remind list", "crm remind list --contact 4", "crm remind list --all"])
    rl.add_argument("--contact", type=int, metavar="ID", help="only this person's")
    rl.add_argument("--all", action="store_true", help="also the ones you've done")
    rd = _command(rsub, "done", "mark reminders done (--undo to open them again)",
                  examples=["crm remind done 3", "crm remind done 3 5", "crm remind done 3 --undo"])
    rd.add_argument("ids", type=int, nargs="+", metavar="id")
    rd.add_argument("--undo", action="store_true")
    re_ = _command(rsub, "edit", "change a reminder's text or day",
                   examples=['crm remind edit 3 --in 1w', 'crm remind edit 3 --text "ask about the move"'])
    re_.add_argument("reminder_id", type=int)
    re_.add_argument("--text")
    when = re_.add_mutually_exclusive_group()
    when.add_argument("--in", dest="in_", metavar="SPAN")
    when.add_argument("--on", metavar="YYYY-MM-DD")
    rr = _command(rsub, "remove", "delete a reminder", examples=["crm remind remove 3"])
    rr.add_argument("reminder_id", type=int)

    tc = top("touched", "log a call or catch-up that Messages can't see",
             "Counts as being in touch for crm due, and shows in their notes.",
             ["crm touched 4", "crm touched 4 --call", "crm touched 4 --in-person --on yesterday",
              'crm touched 4 --call --note "Talked about the new job"'])
    tc.add_argument("id", type=int, help="contact id")
    kind = tc.add_mutually_exclusive_group()
    kind.add_argument("--call", dest="kind", action="store_const", const="call")
    kind.add_argument("--in-person", dest="kind", action="store_const", const="in-person")
    tc.add_argument("--on", metavar="YYYY-MM-DD", help="the day (default today)")
    tc.add_argument("--note", help="what it was about (optional)")

    sn = top("snooze", "no reach-out reminder for someone for a while",
             "Follow-up reminders aren't affected.",
             ["crm snooze 4 --days 14", "crm snooze 4 --until 2027-01-10", "crm snooze 4 --off"])
    sn.add_argument("id", type=int, help="contact id")
    howlong = sn.add_mutually_exclusive_group(required=True)
    howlong.add_argument("--days", type=int, metavar="N")
    howlong.add_argument("--until", metavar="YYYY-MM-DD")
    howlong.add_argument("--off", action="store_true", help="remind me again")

    occ = top("occasion", "list, add, edit or remove birthdays, anniversaries and holidays",
              "Run `crm occasion <action> --help` for each action.",
              ["crm occasion list --contact 4", "crm occasion add 4 birthday 1995-03-14",
               "crm occasion add 4 holiday Christmas", "crm occasion edit 7 --lead-days 7"])
    osub = occ.add_subparsers(dest="action", metavar="<action>", required=True)
    ol = _command(osub, "list", "show occasions with their ids, dates and lead days",
                  examples=["crm occasion list", "crm occasion list --contact 4",
                            "crm occasion list --sort date"])
    ol.add_argument("--contact", type=int, metavar="ID", help="only this contact")
    ol.add_argument("--sort", choices=["name", "date", "id"], default="name",
                    help="name (default), date = next one first, or id")
    oa = _command(
        osub, "add", "give a contact a birthday, anniversary, holiday or custom occasion",
        "A birth or wedding year enables {years} in templates. A holiday takes its date "
        "from the holiday itself: see crm holiday list, or add your own with crm holiday "
        "add.\n\n"
        "Template placeholders: {first} {last} {name} {label} {greeting} {years}, and from what "
        "Carmen knows about them: {partner} {kids} {age} {nth} (\"30th\") {years_known} {met_at}. "
        "If they have no value for one, the default is used and the draft says why.",
        ["crm occasion add 4 birthday 1995-03-14",
         "crm occasion add 4 anniversary 09-18 --lead-days 7",
         "crm occasion add 4 holiday Christmas",
         'crm occasion add 4 holiday "Mother\'s Day"',
         'crm occasion add 4 custom 06-01 --label Graduation --template "Congrats, {first}!"'],
    )
    oa.add_argument("contact_id", type=int, help="contact id (from crm contact list)")
    oa.add_argument("kind", choices=manage.OCCASION_KINDS, help="type of occasion")
    oa.add_argument("date", nargs="?",
                    help="YYYY-MM-DD or MM-DD; for a holiday, the holiday's name instead")
    oa.add_argument("--label", help="name of a custom occasion, e.g. Graduation")
    oa.add_argument("--lead-days", type=int, metavar="N",
                    help="draft the message N days ahead (default: the holiday's, else 3)")
    oa.add_argument("--template", help="custom message instead of the default")
    oe = _command(osub, "edit", "change an occasion's date, label, lead days or template",
                  "Changing the date skips messages already drafted or approved for the old "
                  "date; run crm plan to draft for the new one. A holiday's date is changed "
                  "for everyone with crm holiday edit.",
                  ["crm occasion edit 7 --date 06-03", "crm occasion edit 7 --lead-days 7",
                   'crm occasion edit 7 --template ""'])
    oe.add_argument("id", type=int, help="occasion id (from crm occasion list)")
    oe.add_argument("--date", help="YYYY-MM-DD or MM-DD")
    oe.add_argument("--label")
    oe.add_argument("--lead-days", type=int, metavar="N")
    oe.add_argument("--template", help='new template; "" goes back to the default')
    orm = _command(osub, "remove", "delete an occasion",
                   "Unsent messages for it are skipped; sent history is kept.",
                   ["crm occasion remove 7"])
    orm.add_argument("id", type=int, help="occasion id (from crm occasion list)")

    hol = top("holiday", "list, add, edit or remove holidays",
              "A holiday's date is one of: the same day every year (--date 12-25), a weekday "
              "rule (--rule \"4th thu nov\"), or a date listed for each year (--listed "
              "2027-03-28 ...) for holidays like Easter or Diwali. Give a contact a holiday "
              "with crm occasion add <id> holiday <name>.",
              ["crm holiday list", 'crm holiday add "Labor Day" --rule "1st mon sep"',
               'crm holiday edit Easter --add-date 2036-04-13', "crm holiday remove Halloween"])
    hsub = hol.add_subparsers(dest="action", metavar="<action>", required=True)
    hl = _command(hsub, "list",
                  "show holidays with their rule, next date and how many contacts have them",
                  examples=["crm holiday list", "crm holiday list --sort name"])
    hl.add_argument("--sort", choices=["date", "name", "id"], default="date",
                    help="date = next one first (default), name, or id")
    ha = _command(
        hsub, "add", "add a holiday",
        "Give exactly one of --date, --rule or --listed. Rules are the 1st-4th or last "
        "weekday of a month. Listed holidays need a date for each year; when they run out, "
        "crm plan warns you.",
        ['crm holiday add "Pi Day" --date 03-14',
         'crm holiday add "Labor Day" --rule "1st mon sep"',
         'crm holiday add "Memorial Day" --rule "last monday of may"',
         "crm holiday add Diwali --listed 2026-11-08 2027-10-29",
         'crm holiday add Hanukkah --listed 2026-12-04 --greeting "Happy Hanukkah"'],
    )
    ha.add_argument("name", help="holiday name, in quotes if it has spaces")
    hwhen = ha.add_mutually_exclusive_group(required=True)
    hwhen.add_argument("--date", metavar="MM-DD", help="same date every year")
    hwhen.add_argument("--rule", metavar='"4th thu nov"', help="nth weekday of a month")
    hwhen.add_argument("--listed", nargs="*", metavar="YYYY-MM-DD",
                       help="a date for each year (more can be added later)")
    ha.add_argument("--greeting",
                    help='how holiday messages open, e.g. "Merry Christmas" (default "Happy <name>")')
    ha.add_argument("--lead-days", type=int, default=3, metavar="N",
                    help="draft messages N days ahead (default 3)")
    he = _command(
        hsub, "edit", "change a holiday's name, greeting or dates for everyone who has it",
        "Messages already drafted or approved for a date that's no longer the holiday's "
        "are skipped; run crm plan to draft for the new date.",
        ['crm holiday edit Thanksgiving --greeting "Happy Turkey Day"',
         "crm holiday edit Easter --add-date 2036-04-13 2037-04-05",
         "crm holiday edit Diwali --remove-year 2027",
         'crm holiday edit "Pi Day" --name "Pi(e) Day"',
         'crm holiday edit "Pi Day" --rule "2nd sat mar"'],
    )
    he.add_argument("holiday", help="holiday name or id (from crm holiday list)")
    he.add_argument("--name", help="new name; contacts who have it keep it")
    he.add_argument("--greeting", help='new greeting; "" goes back to "Happy <name>"')
    he.add_argument("--lead-days", type=int, metavar="N",
                    help="new default; applies to everyone still on the old one")
    he.add_argument("--send-at", metavar="TIME",
                    help='send its messages at this time on the day, e.g. midnight, 00:00, "8:30 AM" '
                         '(in their time zone if they have one); "default" = the daily run time')
    hexact = he.add_mutually_exclusive_group()
    hexact.add_argument("--exact", dest="send_exact", action="store_true", default=None,
                        help="send everyone's at exactly --send-at (e.g. New Year's at midnight)")
    hexact.add_argument("--spread", dest="send_exact", action="store_false",
                        help="spread them out after --send-at, like the daily run (the default)")
    hwhen = he.add_mutually_exclusive_group()
    hwhen.add_argument("--date", metavar="MM-DD", help="switch to the same date every year")
    hwhen.add_argument("--rule", metavar='"4th thu nov"', help="switch to a weekday rule")
    hwhen.add_argument("--listed", action="store_true", help="switch to a date per year")
    he.add_argument("--add-date", nargs="+", default=[], metavar="YYYY-MM-DD",
                    help="add (or replace) the date for those years")
    he.add_argument("--remove-year", nargs="+", default=[], type=int, metavar="YYYY",
                    help="remove the listed date for those years")
    hs = _command(hsub, "show", "show one holiday: dates, tags, who gets it and who's excluded",
                  examples=["crm holiday show Christmas"])
    hs.add_argument("holiday", help="holiday name or id")
    has = _command(hsub, "assign", "give a holiday to everyone with a tag",
                   "People tagged later get it too. Lead days start at the holiday's "
                   "default; change one person's with crm occasion edit.",
                   ["crm holiday assign Christmas --tag family",
                    "crm holiday assign Thanksgiving --tag family --tag close-friends"])
    has.add_argument("holiday", help="holiday name or id")
    has.add_argument("--tag", action="append", required=True, metavar="TAG",
                     help="tag to give it to (repeat for more; made if new)")
    hun = _command(hsub, "unassign", "stop giving a holiday to a tag",
                   "People who only had it through that tag lose it; unsent messages are "
                   "skipped. People who have it directly keep it.",
                   ["crm holiday unassign Christmas --tag coworkers"])
    hun.add_argument("holiday", help="holiday name or id")
    hun.add_argument("--tag", action="append", required=True, metavar="TAG")
    hex_ = _command(hsub, "exclude", "stop a tag from giving one person a holiday",
                    "For example Christmas for everyone tagged family except one person. "
                    "crm occasion remove on a tag-given holiday does the same.",
                    ["crm holiday exclude Christmas 4"])
    hex_.add_argument("holiday", help="holiday name or id")
    hex_.add_argument("contact_id", type=int)
    hin = _command(hsub, "include", "undo exclude: let the tag give them the holiday again",
                   examples=["crm holiday include Christmas 4"])
    hin.add_argument("holiday", help="holiday name or id")
    hin.add_argument("contact_id", type=int)
    hr = _command(hsub, "remove", "delete a holiday",
                  "Refused if contacts have it, unless --force, which removes it from them "
                  "too: their unsent messages for it are skipped and sent history is kept.",
                  ["crm holiday remove Halloween", "crm holiday remove Halloween --force"])
    hr.add_argument("holiday", help="holiday name or id (from crm holiday list)")
    hr.add_argument("--force", action="store_true", help="also remove it from contacts")

    st = top("stale", "list people you haven't messaged or heard from in N days",
             "Uses the dates from crm sync-stats.", ["crm stale", "crm stale --days 30"])
    st.add_argument("--days", type=int, default=90, metavar="N", help="default 90")
    top("sync-stats", "update last-contacted dates and monthly activity from Messages and WhatsApp",
        "Reads only timestamps, never message text, and opens Messages' database read-only. "
        "Also refills how many messages you sent and received per contact per month (the "
        "last 36 months) for crm report. The daily run does this too. Needs Full Disk "
        "Access for the app running it (Terminal or VS Code). WhatsApp: if the WhatsApp "
        "desktop app is on this Mac, its one-to-one chats are counted the same way (times and "
        "direction only), matched by phone number, and added to Messages for last contact, "
        "rhythm and reach-out; reports show how much was WhatsApp. CRM_WHATSAPP=0 turns it off.",
        ["crm sync-stats"])
    pt = top("patterns", "who starts conversations with someone, reply speed, when you talk",
             "From your Messages history over the last year (never message text): who starts "
             "conversations (one starts after 12 hours of quiet), how quickly replies come "
             "back each way, messages by time of day and weekday, the kinds of messages "
             "(photos, links, reactions, ...), and sent vs received. Updated by crm "
             "sync-stats and the daily run. --ai asks your local Ollama model to put it in "
             "plain words (it sees only these numbers and their first name).",
             ["crm patterns 4", "crm patterns 4 --ai"])
    pt.add_argument("id", type=int, help="contact id (from crm contact list)")
    pt.add_argument("--ai", action="store_true",
                    help="also a plain-words summary from your local Ollama model")

    rp = top("report", "how often you're in touch with each person and each tag",
             "Messages sent and received per month, from your Messages history (counts only, "
             "never text; run crm sync-stats first, the daily run keeps it current). People "
             "are counted on their one-to-one conversation; group chats count for the group "
             "contact. Longest silence first by default, since it shows drift; --sort most or "
             "least orders by messages instead. Usually: the typical gap between days you're "
             "in touch (from the last year; needs 4+ such days). Slipping: it's been at least "
             "twice that, and at least a week. Trend: one bar per month, oldest first.",
             ["crm report", "crm report --months 12", "crm report --tag family",
              "crm report --sort most", "crm report --sort least --tag family",
              "crm report --by-tag", "crm report --contact 4", "crm report --quiet",
              "crm report --slipping", "crm report --slipping --tag family"])
    rp.add_argument("--months", type=int, default=6, metavar="N",
                    help="how many months back, this month included (default 6; 12 for --contact)")
    rp.add_argument("--tag", help="only people with this tag")
    rp.add_argument("--sort", choices=activity.SORTS, default="silence",
                    help="silence = longest silence first (default), most / least = by "
                         "messages in the period, or name")
    view = rp.add_mutually_exclusive_group()
    view.add_argument("--by-tag", action="store_true", help="one line per tag instead of per person")
    view.add_argument("--contact", type=int, metavar="ID", help="one person, month by month")
    view.add_argument("--quiet", action="store_true",
                      help="only people you weren't in touch with at all in that time")
    view.add_argument("--slipping", action="store_true",
                      help="only people it's been at least twice their usual gap with (and at "
                           "least a week), most overdue first")

    # ----- messages -----
    msg = top("message", "write holiday messages: personal, for a tag, or a pool to pick from",
              "Which text a holiday draft gets, first match wins: a personal message for "
              "that contact, then a message for one of their tags, then a pick from the "
              "holiday's pool, then the default template. Pool picks go to the message the "
              "person has gone longest without, and people sharing a tag get different ones "
              "where the pool is big enough. A message is reused every "
              "year unless given --year. Placeholders: {first} {last} {name} {label} {greeting} "
              "{years}, and from what Carmen knows about them: {partner} {kids} (\"Ava, Leo and Mia\") "
              "{age} {nth} (\"30th\") {years_known} (since you met) {met_at} (where). A message is only "
              "used for people with a value for each one it uses: a pool picks another, and otherwise "
              "the default is used, with a note on the draft.",
              ['crm message add Christmas "Merry Christmas Mom, love you!" --contact 4',
               'crm message add Christmas "Happy holidays, {first}!" --tag coworkers',
               'crm message add Christmas "Merry Christmas, {first}! 🎄" --pool',
               "crm message list --holiday Christmas"])
    msub = msg.add_subparsers(dest="action", metavar="<action>", required=True)
    mlist = _command(msub, "list", "show written messages with their ids",
                     examples=["crm message list", "crm message list --holiday Christmas",
                               "crm message list --contact 4", "crm message list --pool"])
    mlist.add_argument("--holiday", help="only this holiday")
    mlist.add_argument("--contact", type=int, metavar="ID", help="only personal ones for them")
    mlist.add_argument("--tag", help="only this tag's")
    mlist.add_argument("--pool", action="store_true", help="only pool messages")
    madd = _command(
        msub, "add", "write a message for a holiday",
        "Say who it's for with exactly one of --contact, --tag or --pool. A tag can have "
        "several messages for a holiday: each person with it gets one (the one they've gone "
        "longest without), like the pool. Drafts that already exist keep their text; the "
        "command lists any that would change, for crm redraft.",
        ['crm message add Christmas "Merry Christmas Mom!" --contact 4',
         'crm message add Thanksgiving "Happy Thanksgiving, {first}!" --tag family',
         'crm message add Thanksgiving "Happy Turkey Day, {first} {last}!" --tag family   # a second one',
         'crm message add "New Year" "Happy New Year, {first}! 🥂" --pool',
         'crm message add Christmas "Merry Christmas, congrats on the baby!" --contact 4 '
         '--year 2026'],
    )
    madd.add_argument("holiday", help="holiday name or id")
    madd.add_argument("text", help="the message, in quotes")
    mwho = madd.add_mutually_exclusive_group(required=True)
    mwho.add_argument("--contact", type=int, metavar="ID", help="personal message for this contact")
    mwho.add_argument("--tag", help="for everyone with this tag")
    mwho.add_argument("--pool", action="store_true", help="one of the general messages")
    madd.add_argument("--year", type=int, help="only this year (default: every year)")
    medit = _command(msub, "edit", "change a written message's text",
                     "Applies to drafts made from now on; existing ones are listed for "
                     "crm redraft.",
                     ['crm message edit 3 "Merry Christmas, {first}! Miss you"'])
    medit.add_argument("id", type=int, help="message id (from crm message list)")
    medit.add_argument("text")
    mrm = _command(msub, "remove", "delete a written message",
                   "Existing drafts keep their text; the command lists any that would change.",
                   ["crm message remove 3"])
    mrm.add_argument("id", type=int, help="message id (from crm message list)")
    mimp = _command(
        msub, "import", "add pool messages (or a tag's) from a text file, one per line",
        "Blank lines and lines starting with # are skipped, as are messages already in the "
        "pool. Every line is checked first, so one bad line adds nothing. Use - to type or "
        "paste them instead (end with Ctrl+D); no shell quoting needed. --tag: they become "
        "that tag's messages for the holiday (each person in it gets one).",
        ["crm message import Christmas christmas.txt",
         "crm message import Christmas family-xmas.txt --tag family",
         "crm message import \"New Year\" - < new-year.txt"],
    )
    mimp.add_argument("holiday", help="holiday name or id")
    mimp.add_argument("file", help="text file, or - to read what you type or paste")
    mimp.add_argument("--tag", help="add them as this tag's messages instead of the holiday's pool")
    mch = _command(
        msub, "choose", "pick which tag's message a draft uses",
        "For someone with several tags that each have a message for the holiday. The "
        "choice is remembered for this person and holiday in future years.",
        ["crm message choose 12 friends"],
    )
    mch.add_argument("outbox_id", type=int, help="message id from crm outbox")
    mch.add_argument("tag")

    top("plan", "draft messages for occasions coming up within their lead days",
        "Safe to run repeatedly: an occasion is drafted only once per date. Nothing is sent.",
        ["crm plan", "crm --today 2026-12-22 plan"])
    ls = top("outbox", "list drafts and messages with their ids and status",
             "Statuses: draft -> approved -> sent, or skipped / failed. 'unknown' means a send "
             "timed out and may have gone out: see crm verify and crm resolve. Errors are shown "
             "under each message.",
             ["crm outbox", "crm outbox --status draft"])
    ls.add_argument("--status",
                    choices=["draft", "approved", "sent", "skipped", "failed", "unknown"])
    rd = top("redraft", "re-pick and re-write unsent messages",
             "Uses the current written messages (personal, tag, pool) for each one. Hand "
             "edits are replaced. The message goes back to draft.",
             ["crm redraft 12", "crm redraft 12 13 14"])
    rd.add_argument("id", type=int, help="message id (from crm outbox)")
    rd.add_argument("more_ids", type=int, nargs="*", metavar="id", help="more ids")
    im = top("improve", "suggestions from the local model (Ollama) for an unsent message",
             "fix: typos and grammar only, keeping your style. versions: 3 ways to say it. shorter, warmer. "
             "personal: 2 versions using one or two things Carmen knows about them (family, how you met, "
             "their about line, a reminder, a recent catch-up), with what each used. Only to Ollama on this "
             "Mac (CRM_OLLAMA_MODEL), never your messages. Nothing changes: use one with crm edit.",
             ["crm improve 12", "crm improve 12 --mode versions", "crm improve 12 --mode personal"])
    im.add_argument("id", type=int, help="message id (from crm outbox)")
    im.add_argument("--mode", choices=["fix", "versions", "shorter", "warmer", "personal"], default="fix",
                    help="what to do (default: fix)")
    ak = top("ask", "ask a question about your people or Carmen, answered by the local model (Ollama)",
             "It looks things up with read-only tools (who's due, what's coming up, one person, a tag, "
             "who you've lost touch with, the Report, how to do something in Carmen, a crm command) and "
             "answers in a sentence or two, saying where to read more. Only to Ollama on this Mac "
             "(CRM_OLLAMA_ASK_MODEL, else CRM_OLLAMA_MODEL; it needs a model with tools, like qwen3:8b), "
             "never anything your messages say. It can't send or change anything.",
             ["crm ask \"who should I reach out to?\"", "crm ask \"what's coming up next week?\"",
              "crm ask \"how do I pause sending?\"", "crm ask \"which command sets a tag's time zone?\"",
              "crm ask \"what should I get her?\" --about 4", "crm ask \"who's due?\" --tag family --show",
              "crm ask --feedback", "crm ask --clear-feedback"])
    ak.add_argument("question", nargs="*", help="your question (quotes optional)")
    ak.add_argument("--show", action="store_true", help="also say what it looks up, as it goes")
    about = ak.add_mutually_exclusive_group()
    about.add_argument("--about", type=int, metavar="ID", help="ask about one person (their id)")
    about.add_argument("--tag", help="ask about one tag")
    ak.add_argument("--feedback", action="store_true", help='list the answers saved as "Not right?" on the Ask page')
    ak.add_argument("--clear-feedback", action="store_true", help='remove every saved "Not right?" answer')
    rr = top("reroll", "swap a pool or tag draft for a different message from the same pool",
             "Picks the next message in order (again: the one after, wrapping round, so you see "
             "every one that fits them): from the holiday's pool, or for a tag draft from that "
             "tag's messages. Only for drafts from a pool or a tag with several messages.",
             ["crm reroll 12", "crm reroll 12 13"])
    rr.add_argument("id", type=int, help="message id (from crm outbox)")
    rr.add_argument("more_ids", type=int, nargs="*", metavar="id", help="more ids")
    ed = top("edit", "replace a message's text",
             "An approved message goes back to draft, so you always approve the final text.",
             ['crm edit 4 "Merry Christmas, Alex! Miss you"'])
    ed.add_argument("id", type=int, help="message id (from crm outbox)")
    ed.add_argument("body", help="the new text, in quotes")
    attach_help = ("The file goes first, then the text, like a caption: a photo (JPEG, PNG, GIF, "
                   "HEIC; 20 MB), video (MP4, MOV; 100 MB), audio (M4A, MP3, WAV, AAC; 25 MB; a "
                   "recording arrives as an audio file, not a voice note) or PDF (25 MB). Kept "
                   "encrypted. An approved message goes back to draft, so you approve what's sent. "
                   "For SMS a big photo is shrunk; other files must be under about 1 MB, and PDFs "
                   "can't go. Not for group chats or WhatsApp (there you add it yourself).")
    ph = top("attach", "put a photo, video, audio file or PDF on a message, or take it off", attach_help,
             ["crm attach 12 ~/Desktop/card.jpg", "crm attach 12 ~/Desktop/invite.pdf",
              "crm attach 12 --remove"])
    ph.add_argument("id", type=int, help="message id (from crm outbox)")
    ph.add_argument("file", nargs="?", help="the file")
    ph.add_argument("--remove", action="store_true", help="take its attachment off")
    sa = top("send-at", "give a message its own send time on its day",
             "Instead of the daily run time it goes at this time (in their time zone if they "
             "have one), even after 9 PM. If the Mac is asleep then, it goes when it wakes, or "
             "the normal way if that's more than 3 hours late. It stays approved. "
             "\"default\" goes back to the holiday's time or the daily run time.",
             ["crm send-at 12 6pm", "crm send-at 12 midnight", "crm send-at 12 default"])
    sa.add_argument("id", type=int, help="message id (from crm outbox)")
    sa.add_argument("time", help="5pm, 18:30, midnight, noon, or default")
    for name, summary, details, examples in (
        ("approve", "approve messages so they send on their date",
         "Only approved messages are ever sent. By id: works on drafts and failed messages. "
         "In bulk (--holiday, --tag, --source, combined with AND): drafts only, shown first "
         "and confirmed. Flagged drafts (a tag tie, or a missing personal message) are left "
         "out of bulk approval unless --include-flagged.",
         ["crm approve 4", "crm approve 4 5 6", "crm approve --holiday Christmas",
          "crm approve --holiday Christmas --source pool",
          "crm approve --holiday Christmas --tag coworkers --yes"]),
        ("skip", "skip messages so they are never sent",
         "Works on drafts, approved and failed messages. Use it before the daily run to "
         "stop an approved message. In bulk (--holiday, --tag, --source), the messages are "
         "shown first and confirmed.",
         ["crm skip 4", "crm skip 4 5 6", "crm skip --holiday Halloween --tag crmpool"]),
    ):
        sp = top(name, summary, details, examples)
        sp.add_argument("ids", type=int, nargs="*", metavar="id",
                        help="message ids (from crm outbox)")
        sp.add_argument("--holiday", help="all of this holiday's messages")
        sp.add_argument("--tag", help="messages to anyone with this tag")
        sp.add_argument("--source", choices=["personal", "tag", "pool", "default"],
                        help="where the text came from")
        sp.add_argument("--yes", action="store_true", help="don't ask for confirmation")
        if name == "approve":
            sp.add_argument("--include-flagged", action="store_true",
                            help="also approve drafts with a * note")
    us = top("unskip", "bring skipped messages back as drafts",
             "Approve them again to send.", ["crm unskip 4", "crm unskip 4 5"])
    us.add_argument("id", type=int, help="message id (from crm outbox)")
    us.add_argument("more_ids", type=int, nargs="*", metavar="id", help="more ids")
    wr = top("write", "write a one-off message to someone (not for an occasion)",
             "It starts as a draft like any other: approve it, and it goes out on its date "
             "with the next send (the daily run, crm send-due, or crm send-now). The text is "
             "sent as written; placeholders like {first} aren't filled in.",
             ["crm write 4 \"Congrats on the new job!\"",
              "crm write 4 \"Good luck tomorrow\" --on 2026-12-03 --label \"Interview\"",
              "crm write 4 \"Break a leg tonight!\" --at 5pm",
              "crm write 4 --attach ~/Desktop/card.jpg"])
    wr.add_argument("contact_id", type=int, help="contact id (from crm contact list)")
    wr.add_argument("text", nargs="?", default="",
                    help="the message (can be left out with --attach: then the file is the message)")
    wr.add_argument("--on", metavar="YYYY-MM-DD", help="send date (default today)")
    wr.add_argument("--label", help='what it\'s for, shown in the outbox (default "Message")')
    wr.add_argument("--attach", "--photo", dest="attach", metavar="FILE",
                    help="a photo, video, audio file or PDF to send before the text")
    wr.add_argument("--at", metavar="TIME", help='send time on the day, e.g. 5pm, 18:30 or midnight '
                    '(default: the daily run time)')
    sn = top("send-now", "send one approved message now instead of at the next run",
             "Only for messages due today (or yesterday). Follows CRM_PAUSE and CRM_DRY_RUN "
             "like every send, and never sends a message twice.",
             ["crm send-now 12"])
    sn.add_argument("id", type=int, help="message id (from crm outbox)")
    wa = top("whatsapp", "messages to send on WhatsApp yourself, one tap each (one-tap send)",
             "For contacts set to send on WhatsApp (crm contact edit 4 --send-via whatsapp), "
             "approved messages aren't sent by the daily run. From their day they're listed "
             "here with a link that opens WhatsApp with the message filled in; press send, then "
             "mark it sent. The digest lists them too (reply sent 4 to mark one).",
             ["crm whatsapp", "crm whatsapp sent 12", "crm whatsapp undo 12"])
    wa_sub = wa.add_subparsers(dest="wa_cmd")
    wa_sent = _command(wa_sub, "sent", "you sent these on WhatsApp", examples=["crm whatsapp sent 12 13"])
    wa_sent.add_argument("ids", type=int, nargs="+")
    wa_undo = _command(wa_sub, "undo", "not sent after all: back to approved", examples=["crm whatsapp undo 12"])
    wa_undo.add_argument("id", type=int)
    top("send-due", "send approved messages whose date is today (or yesterday)",
        "Messages more than a day late are marked failed instead of sent. At most "
        "CRM_MAX_SENDS (default 25) go out per run; the rest wait for the next run. "
        "CRM_PAUSE=1 sends nothing. While CRM_DRY_RUN=1 (the default), messages are only "
        "printed.",
        ["crm send-due", "CRM_PAUSE=1 crm send-due"])

    # ----- when sending goes wrong -----
    top("verify", "check Messages for what really happened to recent sends",
        "Finds each sent message in your Messages history (timestamps and status only, never "
        "text). 'unknown' messages become sent or failed, and sent messages that show "
        "\"Not Delivered\" become failed. Messages it can't find are left alone. Runs as part "
        "of run-daily; needs Full Disk Access.",
        ["crm verify"])
    rs = top("resolve", "settle an 'unknown' message yourself after checking Messages",
             "Use when crm verify can't tell. 'failed' makes it retryable; 'sent' closes it.",
             ["crm resolve 4 sent", "crm resolve 4 failed"])
    rs.add_argument("id", type=int, help="message id (from crm outbox --status unknown)")
    rs.add_argument("outcome", choices=["sent", "failed"], help="what Messages shows")
    rt = top("retry", "approve failed messages again so the next send tries them",
             "Still limited to one day after the message's date.",
             ["crm retry 4", "crm retry 4 5"])
    rt.add_argument("id", type=int, help="message id (from crm outbox --status failed)")
    rt.add_argument("more_ids", type=int, nargs="*", metavar="id", help="more ids")
    stt = top("send-test", "really send a test message, to check Messages works",
              "Always sends for real, even with CRM_DRY_RUN=1 or CRM_PAUSE=1. Goes to "
              "CRM_MY_HANDLE unless --to is given. Use --service sms to check Text Message "
              "Forwarding (needed for Android contacts).",
              ["crm send-test", "crm send-test --service sms", "crm send-test --to +12065550100"])
    stt.add_argument("--to", metavar="HANDLE", help="phone or email (default CRM_MY_HANDLE)")
    stt.add_argument("--service", choices=["imessage", "sms"], default="imessage")
    stt.add_argument("--message", default="Carmen test message ✅",
                     help="text to send")

    # ----- automation and API -----
    rd = top("run-daily", "sync-stats, verify, plan, send-due, then print (and text you) a digest",
             "What the daily launchd job runs (see ops/com.personal-crm.daily.plist). Texts the "
             "digest to CRM_MY_HANDLE if set. The job checks every 5 minutes with --if-due, which "
             "runs only once a day, at or after your daily run time (crm settings; 9:05 by default); "
             "the other checks send messages to people with a time zone when it's that time where "
             "they are.",
             ["crm run-daily", "crm run-daily --if-due"])
    rd.add_argument("--if-due", action="store_true",
                    help="run only if it's past your daily run time and it hasn't run today; "
                         "otherwise only send what's due in other time zones, quietly")
    rp_ = top("replies", "act on your replies to the digest text (y 4 5, skip 6, done 3, ...)",
              "Reads only the chat with your own number (CRM_MY_HANDLE), only messages after a "
              "digest from the last week, and only replies that are commands; anything else "
              "is ignored. Approving needs the draft to have been in a recent digest, with its "
              "text unchanged. Texts you a short confirmation. The 15-minute job installed by "
              "ops/install-daily.sh runs this; run it yourself to apply replies now. Commands: "
              "y/yes/ok 4 5 (approve), y all, skip/n 6, done 3 (reminder), snooze 4 [2w], "
              "called 4, saw 4.",
              ["crm replies", "crm replies --list"])
    rp_.add_argument("--list", action="store_true", help="show the last replies acted on")
    top("serve", "run the local API at http://127.0.0.1:8765/docs",
        "Every request needs the X-CRM-Token header (crm api-token prints it).",
        ["crm serve"])
    dm = top("demo", "try the app on made-up people, without touching your data",
             "Serves the web app at http://127.0.0.1:8767 (next to the real one) and opens it logged "
             "in. Its own folder (~/.personal-crm-demo), database and token; always dry run; never "
             "reads Messages, WhatsApp, calls or the Contacts app. crm --demo <command> runs any "
             "command on the same data. Ctrl-C stops it.",
             ["crm demo", "crm demo --reset", "crm --demo outbox", "crm --demo report"])
    dm.add_argument("--reset", action="store_true", help="start over with fresh made-up people")
    dm.add_argument("--no-open", action="store_true", help="don't open the browser")
    op = top("open", "open the web app in your browser, already logged in",
             "Uses a one-time link that works once, for a minute, and only on this Mac; the token "
             "never goes in the URL. Already logged in? It just opens the page. The web app must be "
             "running (make restart, or the menu bar).",
             ["crm open", "crm open settings", "crm open calendar"])
    op.add_argument("page", nargs="?", default="", help="a page: drafts, calendar, contacts, settings, …")
    top("api-token", "print the token the local API requires (scripts, /docs; crm open logs the "
        "browser in without it)", examples=["crm api-token"])
    ph = top("phone", "use the web app from your phone, over Tailscale (your devices only)",
             "Needs Tailscale on this Mac and your phone, signed in to the same account, with "
             "MagicDNS and HTTPS certificates on (Tailscale admin console, DNS page). `on` asks "
             "Tailscale to serve https://<this-mac>.<tailnet>.ts.net to the app; only your devices "
             "can reach it, never the public internet. Then make a pairing code (here or in "
             "Settings → Phone) and enter it on the phone. The Mac still does all the sending.",
             ["crm phone on", "crm phone pair", "crm phone status", "crm phone off"])
    ph_sub = ph.add_subparsers(dest="action", metavar="<action>", required=True)
    _command(ph_sub, "on", "serve the app on this Mac's Tailscale address", examples=["crm phone on"])
    _command(ph_sub, "off", "stop serving it over Tailscale", examples=["crm phone off"])
    _command(ph_sub, "status", "the address, and whether Tailscale is serving it", examples=["crm phone status"])
    _command(ph_sub, "pair", "a one-time code to log your phone in (10 minutes)", examples=["crm phone pair"])

    se = top("settings", "show or change your settings (also on the web app's Settings page)",
             "Settings: font, text_size, theme, accent, date_format, time_format, week_start and page_size "
             "change how the web app looks; daily_run_time is when the daily run happens and the "
             "day's messages go out (6:00 AM to 12:00 noon; 9:05 by default). whatsapp_nudges "
             "(on/off) texts you when a WhatsApp message is due where they are; nudge_night (send/before) "
             "says whether a late-night one comes anyway or at 9 PM the evening before.",
             ["crm settings", "crm settings set daily_run_time 8:30", "crm settings set theme dark",
              "crm settings reset daily_run_time", "crm settings reset"])
    se_sub = se.add_subparsers(dest="action")
    se_set = _command(se_sub, "set", "change one setting",
                      "The value must be one of the setting's choices (crm settings lists them all "
                      "with their current values); daily_run_time takes 9:05, 08:30 or 7:45 AM.",
                      ["crm settings set daily_run_time 8:30", "crm settings set date_format iso",
                       "crm settings set page_size all"])
    se_set.add_argument("key")
    se_set.add_argument("value")
    se_reset = _command(se_sub, "reset", "back to the default (one setting, or all of them)",
                        examples=["crm settings reset theme", "crm settings reset"])
    se_reset.add_argument("key", nargs="?")
    top("menubar", "show a menu bar icon with the drafts waiting (opens the web app)",
        "Counts only, no names: drafts waiting, sends to check, reminders due, people to "
        "reach out to, paused or dry run, and when the daily job last ran. Click an item to "
        "open its page (the web app is started if needed). Needs rumps: "
        "uv pip install -e '.[menubar]'. To start it at login: make menubar.",
        ["crm menubar"])

    lines = []
    for group, commands in _GROUPS:
        lines.append(f"{group}:")
        lines += [f"  {n:<12} {summaries[n]}" for n in commands]
        lines.append("")
    lines.append("Run `crm help <command>` or `crm <command> --help` for details and examples.")
    p.epilog = "\n".join(lines)
    assert set(summaries) == {n for _, names in _GROUPS for n in names}, "update _GROUPS"
    return p


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        argv = ["--help"]
    elif argv[0] == "help":  # `crm help`, `crm help occasion add`
        argv = [*argv[1:], "--help"]
    p = build_parser()
    args = p.parse_args(argv)
    if args.demo or args.cmd == "demo":
        from . import demo
        demo.use_environment(reset=getattr(args, "reset", False))
    settings = config.load()
    today = date.fromisoformat(args.today) if args.today else date.today()

    if args.cmd == "chats":
        try:
            return _chats(args, settings, today)
        except manage.UserError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
    if args.cmd == "send-test":
        return _send_test(args, settings)
    if args.cmd == "api-token":
        from .api import api_token

        print(api_token(settings))
        return 0
    if args.cmd == "demo":
        return _demo(settings, today, open_browser=not args.no_open)
    if args.cmd == "serve":
        from .api import serve

        serve()
        return 0
    if args.cmd == "menubar":
        return _menubar()
    if args.cmd == "reset":
        return _reset(settings, args.what)
    if args.cmd == "open":
        return _open_app(settings, args.page)

    conn = db.connect(settings)
    try:
        return _dispatch(args, conn, settings, today)
    except manage.UserError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


def _dispatch(args, conn, settings, today) -> int:
    if args.cmd == "init":
        # connect() already applied any pending migrations
        mode = "UNENCRYPTED dev" if settings.insecure_dev else "encrypted"
        print(f"{mode} database at {settings.db_path}, schema v{db.schema_version(conn)}")
    elif args.cmd == "cleanup":
        return _cleanup(conn, args.kinds)
    elif args.cmd == "tidy":
        return _tidy(args, conn, settings, today)
    elif args.cmd == "export":
        from . import export
        folder = args.folder or export.default_dir(settings.home)
        counts = export.export_all(conn, folder)
        print(f"Exported to {folder.expanduser()}:")
        for name, n in counts.items():
            print(f"  {name:<15} {n} {'card(s)' if name.endswith('.vcf') else 'row(s)'}")
        print("These files are NOT encrypted. Keep them somewhere private (not in the repo, "
              "not a shared folder), and delete old ones you don't need.")
    elif args.cmd == "import":
        print(f"Imported {service.import_csv(conn, args.csv)} contacts")
        if note := service.refresh_messages(conn, settings, today):
            print(f"Note: {note}", file=sys.stderr)
    elif args.cmd == "import-vcard":
        return _import_vcard(args, conn, settings, today)
    elif args.cmd == "plan":
        ids = service.plan_drafts(conn, settings, today)
        print(service.digest(conn, ids) or "No new drafts.")
        for warning in manage.holiday_warnings(conn, today):
            print(f"! {warning}")
    elif args.cmd == "outbox":
        rows = service.list_outbox(conn, args.status)
        names = media.names(settings, [r["photo_id"] for r in rows])
        for r in rows:
            source = f" ({r['source']})" if r["source"] else ""
            at = f" {r['timed_at']}" if r["timed_at"] else ""
            pic = (f" 📎 {media.WORDS[r['attachment_kind'] or 'photo']}"
                   + (f" ({names[r['photo_id']]})" if names.get(r["photo_id"]) else "")
                   + (" sent" if r["photo_sent_at"] else "")
                   if r["photo_id"] else "")
            print(f"#{r['id']:<4} {r['send_on']}{at}  {r['status']:<8} {r['name']} [{r['label']}]{pic}"
                  f"{source}\n      {r['body'] or '(just the attachment)'}")
            if r["note"] and r["status"] in ("draft", "approved", "failed"):
                print(f"      * {service.show_note(r['note'], r['id'])}")
            if r["error"] and r["status"] in ("failed", "unknown", "skipped"):
                print(f"      ! {r['error']}")
    elif args.cmd in ("approve", "skip") and (args.holiday or args.tag or args.source):
        return _bulk(args, conn)
    elif args.cmd in ("approve", "skip", "unskip", "retry"):
        status = {"approve": "approved", "skip": "skipped", "unskip": "draft",
                  "retry": "approved"}[args.cmd]
        ids = args.ids if args.cmd in ("approve", "skip") else (args.id, *args.more_ids)
        if not ids:
            raise manage.UserError(f"Which messages? Give ids, or --holiday, --tag or --source "
                                   f"(see crm help {args.cmd})")
        for i in ids:
            ok = service.set_status(conn, i, status)
            print(f"#{i}: {status if ok else _why_unchanged(conn, i, args.cmd)}")
    elif args.cmd == "resolve":
        ok = service.resolve_unknown(conn, args.id, args.outcome)
        print(f"#{args.id}: {args.outcome}" if ok else f"#{args.id}: unchanged (not 'unknown')")
    elif args.cmd == "verify":
        c = chatdb.verify_outbox(conn, settings)
        print(f"Confirmed sent {c['sent']}, marked failed {c['failed']}, delivery verified "
              f"{c['verified']}, still unknown {c['still_unknown']}")
    elif args.cmd == "attach":
        if args.remove == bool(args.file):
            raise manage.UserError("Give a file, or --remove")
        if args.remove:
            gone = service.remove_file(conn, settings, args.id)
            print(f"#{args.id}: attachment removed, re-approve to send" if gone
                  else f"#{args.id} has no attachment")
        else:
            kind = service.attach_file(conn, settings, args.id, _read_file(args.file), Path(args.file).name)
            print(f"#{args.id}: {media.WORDS[kind]} added (it goes before the text); re-approve to send")
    elif args.cmd == "edit":
        ok = service.edit_body(conn, args.id, args.body)
        print(f"#{args.id}: {'updated, re-approve to send' if ok else 'not editable'}")
    elif args.cmd == "send-at":
        at = service.set_send_time(conn, args.id, args.time)
        print(f"#{args.id}: goes at {at} on its day (their time, if they have a time zone)" if at
              else f"#{args.id}: back to the holiday's time or the daily run time")
    elif args.cmd == "write":
        try:
            when = date.fromisoformat(args.on) if args.on else today
        except ValueError:
            raise manage.UserError(f"Bad date {args.on!r}: use YYYY-MM-DD") from None
        photo = _read_file(args.attach) if args.attach else None
        new_id = service.write_message(conn, args.contact_id, args.text, when, today, args.label,
                                       args.at, attachment_follows=photo is not None)
        if photo is not None:
            try:
                service.attach_file(conn, settings, new_id, photo, Path(args.attach).name)
            except manage.UserError:
                conn.execute("DELETE FROM outbox WHERE id = ?", (new_id,))   # all or nothing
                conn.commit()
                raise
        name = manage.get_contact(conn, args.contact_id)["name"]
        at = service.get_message(conn, new_id)["send_at"]
        print(f"Draft #{new_id} for {name} on {when}{f' at {at}' if at else ''}. Approve it with crm approve {new_id}; "
              f"it goes out with the next send, or now with crm send-now {new_id}")
    elif args.cmd == "send-now":
        outcome = service.send_now(conn, settings, args.id, today)
        print({"sent": f"#{args.id}: sent",
               "dry run": f"#{args.id}: dry run (CRM_DRY_RUN=1), only printed; still approved",
               "unknown": f"#{args.id}: unknown, the send timed out. Check Messages, then "
                          f"crm resolve {args.id} sent|failed",
               "failed": f"#{args.id}: failed: {service.get_message(conn, args.id)['error']}",
               }[outcome])
        return 0 if outcome in ("sent", "dry run") else 1
    elif args.cmd == "whatsapp":
        return _whatsapp(args, conn, today)
    elif args.cmd == "send-due":
        print(service.send_due(conn, settings, today).summary(settings.dry_run))
    elif args.cmd == "sync-stats":
        return _sync_stats(conn, settings, today)
    elif args.cmd == "report":
        return _report(args, conn, today)
    elif args.cmd == "patterns":
        return _patterns(args, conn, settings)
    elif args.cmd == "stale":
        for r in service.stale_contacts(conn, args.days):
            print(f"{r['name']}: last sent {r['last_sent_at'] or 'never'}, "
                  f"last heard {r['last_received_at'] or 'never'}")
    elif args.cmd == "run-daily":
        if args.if_due and not prefs.run_due(conn, datetime.now()):
            return _send_local(conn, settings, today)  # quiet unless a message went out
        return _run_daily(conn, settings, today)
    elif args.cmd == "settings":
        return _settings(args, conn)
    elif args.cmd == "phone":
        return _phone(args, conn)
    elif args.cmd == "calendar":
        return _calendar(args, conn, today)
    elif args.cmd == "family":
        return _family(args, conn, today)
    elif args.cmd == "gift":
        return _gift(args, conn, today)
    elif args.cmd == "replies":
        return _replies(args, conn, settings, today)
    elif args.cmd == "contact":
        return _contact(args, conn, settings, today)
    elif args.cmd == "occasion":
        return _occasion(args, conn, today)
    elif args.cmd == "holiday":
        return _holiday(args, conn, today)
    elif args.cmd == "tag":
        return _tag(args, conn)
    elif args.cmd in ("due", "note", "remind", "touched", "snooze"):
        return _keep_in_touch(args, conn, today)
    elif args.cmd == "timeline":
        return _timeline(args, conn, today)
    elif args.cmd == "event":
        return _event(args, conn, today)
    elif args.cmd == "connect":
        return _connect(args, conn, today)
    elif args.cmd == "circle":
        return _circle(args, conn, settings)
    elif args.cmd == "message":
        return _message(args, conn, settings)
    elif args.cmd == "improve":
        r = improve.for_message(conn, settings, args.id, args.mode, today)
        if r["unchanged"]:
            print(f"#{args.id}: nothing to fix ({r['model']})")
        elif not r["suggestions"]:
            print(f"#{args.id}: no usable suggestion from {r['model']} this time: try again")
        for n, s in enumerate(r["suggestions"], 1):
            used = f"  (used: {', '.join(u['label'] for u in s['used'])})" if s["used"] else ""
            print(f"{n}. {s['text']}{used}")
        if r["suggestions"]:
            print(f"Use one: crm edit {args.id} \"...\"")
            if r.get("style"):
                print(f"(matching your style from {r['style']} of your sent messages)")
    elif args.cmd == "ask":
        return _ask(args, conn, settings, today)
    elif args.cmd in ("redraft", "reroll"):
        for i in (args.id, *args.more_ids):
            text = messages.redraft(conn, i, settings, reroll=args.cmd == "reroll")
            print(f"#{i}: {text}")
    return 0


def _contact_show(args, conn) -> int:
    import json
    ids = [int(i) for i in args.items if i.isdigit()]
    wanted = lookup.check_fields([i for i in args.items if not i.isdigit()])
    if len(ids) > 1 or (ids and args.find_id is not None and ids[0] != args.find_id):
        raise manage.UserError("Give one contact id")
    rows = lookup.find(conn, id=ids[0] if ids else args.find_id, name=args.name,
                       nickname=args.nickname, handle=args.handle, tag=args.tag)
    if not rows:
        print("Nobody matches.", file=sys.stderr)
        return 1
    fields = wanted or list(lookup.FIELDS)
    if args.json:
        print(json.dumps([{f: r[f] for f in fields} for r in rows], indent=2, ensure_ascii=False))
    elif wanted:
        for r in rows:
            print("\t".join(lookup.as_text(r[f]) for f in fields))
    else:
        for n, r in enumerate(rows):
            if n:
                print()
            for f in fields:
                print(f"{f + ':':<15}{lookup.as_text(r[f]) or '-'}")
    return 0


def _photo(args, conn, settings) -> int:
    from . import photos
    if args.from_contacts:
        if args.id is not None or args.file or args.save or args.remove:
            raise manage.UserError("--from-contacts is for everyone: give no id, file, --save or --remove")
        print("Asking Contacts for pictures (card by card, about 15 seconds per 300 cards)…")
        r = photos.from_contacts(conn, settings, dry_run=args.dry_run)
        verb = "Would add" if r["dry_run"] else "Added"
        print(f"{r['cards']} card(s) with a picture: {verb} {r['added']}, "
              f"{'would update' if r['dry_run'] else 'updated'} {r['updated']}, {r['same']} unchanged, "
              f"{r['kept']} kept (you chose theirs), {r['unmatched']} not anyone here"
              + (f", {r['failed']} unreadable" if r["failed"] else ""))
        for name in r["names"]:
            print(f"  {name}")
        return 0
    if args.id is None:
        raise manage.UserError("Give a contact id (or --from-contacts)")
    name = manage.get_contact(conn, args.id)["name"]
    if sum(bool(x) for x in (args.file, args.save, args.remove)) > 1:
        raise manage.UserError("One at a time: a file, --save or --remove")
    if args.remove:
        print(f"Removed {name}'s photo" if photos.remove(conn, settings, args.id) else f"{name} has no photo")
    elif args.file:
        try:
            data = args.file.expanduser().read_bytes()
        except OSError as exc:
            raise manage.UserError(f"Couldn't read {args.file}: {exc.strerror}") from None
        photos.set_photo(conn, settings, args.id, data)
        print(f"Set {name}'s photo")
    elif args.save:
        got = photos.get(conn, settings, args.id)
        if got is None:
            raise manage.UserError(f"{name} has no photo")
        args.save.expanduser().write_bytes(got[1])
        print(f"Saved {name}'s photo to {args.save}")
    else:
        c = manage.get_contact(conn, args.id)
        print(f"{name}: " + ({"upload": "a photo you chose", "contacts": "a photo from Contacts"}[c["photo_source"]]
                              if c["photo_id"] else "no photo"))
    return 0


def _contact(args, conn, settings, today) -> int:
    if args.action == "show":
        return _contact_show(args, conn)
    if args.action == "names":
        rows = [r for r in manage.list_contacts(conn) if r["kind"] == "person"
                and (not args.unclear or names.unclear(r))]
        if not rows:
            print("No names to check." if args.unclear else "No people yet.")
        for r in rows:
            how = "set" if (r["first_name"] or r["last_name"]) else "split"
            mark = "  <- check" if names.unclear(r) else ""
            print(f"#{r['id']:<4} {r['name']:<28} first {names.first(r) or '-':<14} "
                  f"last {names.last(r) or '-':<16} ({how}){mark}")
        if any(names.unclear(r) for r in rows):
            print('\nFix one with: crm contact edit <id> --first "Mary Ann" --last Lee')
        return 0
    if args.action == "list" and args.json:
        import json
        only = {c["id"] for c in tags.members(conn, args.tag)} if args.tag else None
        rows = [r for r in lookup.records(conn) if only is None or r["id"] in only]
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return 0
    if args.action == "list":
        if args.sort is None:  # a timeframe on its own means "most in touch over it"
            args.sort = "frequent" if (args.days or args.months) else "name"
        by_contact = tags.tags_by_contact(conn)
        only = {c["id"] for c in tags.members(conn, args.tag)} if args.tag else None
        rows = manage.list_contacts(conn)  # by name
        if args.sort == "id":
            rows.sort(key=lambda r: r["id"])
        elif args.sort == "recent":  # stable sort: ties stay alphabetical
            rows.sort(key=lambda r: r["last_contact"] or "", reverse=True)
        elif args.sort == "frequent":
            counts = activity.window_totals(conn, today, days=args.days, months=args.months)
            span = activity.window_label(args.days, args.months)
            rows.sort(key=lambda r: counts.get(r["id"], 0), reverse=True)
            if args.days and not activity.has_daily(conn):
                print("Note: daily counts fill in at the next crm sync-stats (or morning run)",
                      file=sys.stderr)
        extras = manage.all_handles(conn)
        for r in rows:
            if only is not None and r["id"] not in only:
                continue
            tag_text = f"  [{', '.join(by_contact[r['id']])}]" if r["id"] in by_contact else ""
            notes = f"  ({r['notes']})" if r["notes"] else ""
            if r["kind"] == "group":
                via = "-"
            else:
                found = {"rcs": "sms"}.get(r["detected_service"], r["detected_service"])
                via = r["service"] or f"auto:{found or 'imessage'}"
            tz = f"  {r['timezone']}" if r["timezone"] else ""
            tz += "  wants personal" if r["wants_personal"] else ""
            if args.sort == "recent":
                tz += f"  last {r['last_contact'][:10] if r['last_contact'] else 'never'}"
            elif args.sort == "frequent":
                tz += f"  {counts.get(r['id'], 0)} message(s) in {span}"
            shown = f"{r['name']} ({r['nickname']})" if r["nickname"] else r["name"]
            shown += " (you)" if r["is_me"] else ""
            more = len(extras.get(r["id"], [])) - 1
            handle = r["handle"] + (f" +{more}" if more > 0 else "")
            print(f"#{r['id']:<4} {shown:<24} {r['kind']:<6} {handle:<28} {via:<14} "
                  f"{r['occasions']} occasion(s){tag_text}{tz}{notes}")
    elif args.action == "add":
        kind = "group" if (args.group or args.chat) else "person"
        handle = args.handle
        if args.chat:
            if handle:
                raise manage.UserError("Give a chat id or --chat, not both")
            chat = chats.by_name(conn, settings, args.chat)
            handle = chat["id"]
            print(f"Group chat: {chat['name']} ({chats.short_ids([handle])[handle]})")
        elif not handle:
            raise manage.UserError("Give their phone number or email (or --chat NAME for a group chat)")
        elif kind == "group":
            handle = chats.resolve_id(conn, settings, handle)
        new_id = manage.add_contact(conn, args.name, handle, kind, args.notes, args.service,
                                    args.nickname, other_handles=args.also,
                                    first_name=args.first, last_name=args.last,
                                    labels={handle: args.label} if args.label and kind == "person" else None)
        given = sum(tags.tag_contacts(conn, t, [new_id])["added"] for t in args.tag)
        extra = f" Tags gave them {given} holiday(s)." if given else ""
        hint = (f"crm occasion add {new_id} holiday Christmas" if kind == "group"
                else f"crm occasion add {new_id} birthday MM-DD")
        print(f"Added #{new_id} {args.name}.{extra} Next: {hint}")
        if note := service.refresh_messages(conn, settings, today):
            print(f"Note: {note}", file=sys.stderr)
    elif args.action == "edit":
        others = None
        if args.also or args.drop:
            drop = {manage._norm(h) for h in args.drop}
            current = manage.extra_handles(conn, args.id)
            missing = [h for h in args.drop if manage._norm(h) not in {manage._norm(c) for c in current}]
            if missing:
                raise manage.UserError(f"{missing[0]} isn't one of their other numbers or emails")
            others = [h for h in current if manage._norm(h) not in drop] + args.also
        if args.send_to:
            used = manage.set_send_to(conn, args.id, args.send_to)
            print(f"#{args.id}: messages go to {used}")
        if args.handle and manage.get_contact(conn, args.id)["kind"] == "group":
            args.handle = chats.resolve_id(conn, settings, args.handle)
        every = args.every.strip().lower() if args.every is not None else None
        fields = dict(name=args.name, handle=args.handle, notes=args.notes,
                      service=args.service, timezone=_zone_arg(args.timezone),
                      wants_personal=args.wants_personal, nickname=args.nickname,
                      first_name=args.first, last_name=args.last, send_via=args.send_via,
                      llm_private=args.llm_private, terms=args.terms)
        if any(v is not None for v in fields.values()) or others is not None or (every is None and not args.send_to):
            manage.edit_contact(conn, args.id, **fields, other_handles=others)
        if every is not None:
            reminders.set_contact_every(conn, args.id, None if every in ("tags", "tag", "default")
                                        else 0 if every in ("never", "off") else reminders.parse_every(every))
        print(f"#{args.id}: updated")
        if args.handle or args.also:
            if note := service.refresh_messages(conn, settings, today):
                print(f"Note: {note}", file=sys.stderr)
    elif args.action == "remove":
        c = manage.get_contact(conn, args.id)
        if not args.yes:
            if not sys.stdin.isatty():
                raise manage.UserError("Not a terminal: add --yes to confirm the removal")
            answer = input(f"Remove {c['name']} with all their occasions and messages, "
                           "including sent history? [y/N] ")
            if answer.strip().lower() not in ("y", "yes"):
                print("Cancelled")
                return 1
        counts = manage.remove_contact(conn, args.id)
        print(f"Removed {counts['name']}: {counts['occasions']} occasion(s), "
              f"{counts['messages']} message(s)")
    elif args.action == "me":
        if args.id is None:
            mine = manage.me_id(conn)
            print(f"You are #{mine} {manage.get_contact(conn, mine)['name']}" if mine
                  else "No contact is you yet: crm contact me <id>")
            return 0
        manage.set_me(conn, args.id, not args.is_not)
        name = manage.get_contact(conn, args.id)["name"]
        print(f"#{args.id} {name} isn't you" if args.is_not else f"#{args.id} {name} is you")
    elif args.action == "photo":
        return _photo(args, conn, settings)
    elif args.action == "duplicates":
        found = merge.suggest(conn)
        if not found:
            print("No likely duplicates.")
            return 0
        for d in found:
            a, b = d["a"], d["b"]
            keep, other = (a, b) if d["keep"] == a["id"] else (b, a)
            print(f"#{a['id']} {a['name']}  ·  #{b['id']} {b['name']}   ({'; '.join(d['reasons'])})")
            print(f"    merge: crm contact merge {keep['id']} {other['id']}   "
                  f"not the same: crm contact not-duplicates {a['id']} {b['id']}")
    elif args.action == "merge":
        p = merge.plan(conn, args.keep, args.other)
        print(f"Keep #{args.keep} {p['keep']['name']}; merge in #{args.other} {p['other']['name']} "
              "(deleted after)")
        for m in p["moves"]:
            print(f"  + {m}")
        for k in p["kept"]:
            print(f"  = {k}")
        if not args.yes:
            if not sys.stdin.isatty():
                raise manage.UserError("Not a terminal: add --yes to merge")
            if input("Merge them? [y/N] ").strip().lower() not in ("y", "yes"):
                print("Cancelled")
                return 1
        merge.merge(conn, args.keep, args.other)
        print(f"Merged into #{args.keep} {p['keep']['name']}")
        if note := service.refresh_messages(conn, settings, today):
            print(f"Note: {note}", file=sys.stderr)
    elif args.action == "zone":
        zone, city = zones.resolve(args.zone)
        if city:
            print(f"{city}: {zone}")
        r = zones.set_zone(conn, args.ids, zone)
        print(f"{r['set']} now on {zones.describe(r['zone']) if r['zone'] else 'your daily run time (no time zone)'}"
              + (f"; {len(args.ids) - r['set']} already were" if len(args.ids) > r["set"] else ""))
    elif args.action == "zones":
        plan = zones.fill_plan(conn)
        for r in plan["fill"]:
            print(f"#{r['id']:<4} {r['name']:<28} {r['handle']:<16} {r['country']} -> {zones.describe(r['zone'])}")
        for g in plan["countries"]:
            print(f"\n{g['country']} has several time zones: pick one for them, e.g. "
                  f"crm contact zone {g['zones'][0]['zone']} {' '.join(str(p['id']) for p in g['people'])}")
            print("  zones: " + "; ".join(f"{z['label']}: {zones.describe(z['zone'])}" for z in g["zones"]))
            for p in g["people"]:
                print(f"  #{p['id']:<4} {p['name']:<28} {p['handle']}")
        if not plan["fill"]:
            if not plan["choose"]:
                print("Everyone abroad has a time zone.")
            return 0
        if not args.yes:
            if not sys.stdin.isatty():
                raise manage.UserError("Not a terminal: add --yes to set these")
            if input(f"Set these {len(plan['fill'])} time zone(s)? [y/N] ").strip().lower() not in ("y", "yes"):
                print("Cancelled")
                return 1
        print(f"Set {zones.fill(conn, [r['id'] for r in plan['fill']])} time zone(s)")
    elif args.action == "whatsapp":
        if args.keep:
            print(f"Kept {onetap.keep_on_messages(conn, args.keep)} on Messages; WhatsApp won't be "
                  "suggested for them again.")
            return 0
        rows = onetap.suggestions(conn, today)
        if not rows:
            print("Nobody to switch: no one you mostly talk to on WhatsApp is still sent to through Messages.")
            return 0
        for r in rows:
            print(f"#{r['id']:<4} {r['name']:<28} WhatsApp {r['whatsapp']:>4} · Messages {r['messages']:>4}"
                  " (last 12 months)")
        if not args.yes:
            if not sys.stdin.isatty():
                raise manage.UserError("Not a terminal: add --yes to switch them")
            if input(f"Send to these {len(rows)} on WhatsApp from now on? [y/N] ").strip().lower() not in ("y", "yes"):
                print("Cancelled (crm contact whatsapp --keep <id> stops suggesting someone)")
                return 1
        print(f"Switched {onetap.switch(conn, [r['id'] for r in rows], today)} to WhatsApp one-tap sends")
    elif args.action == "numbers":
        if args.handle and (args.label is None) == (not args.clear):
            raise manage.UserError("Give a name for it (Mobile, Home, Work…), or --clear")
        if args.handle:
            manage.set_handle_labels(conn, args.id, {args.handle: "" if args.clear else args.label})
        rows = manage.numbers(conn, args.id)
        if not rows:
            raise manage.UserError("Group chats have one id; numbers and emails are for people")
        for n in rows:
            where = "  (messages go here)" if n["main"] and len(rows) > 1 else ""
            print(f"{(n['label'] or '-'):<12} {n['handle']}{where}")
    elif args.action == "not-duplicates":
        merge.not_duplicates(conn, args.a, args.b, undo=args.undo)
        print("They'll be suggested again." if args.undo else "Won't suggest them again.")
    return 0


def _occasion(args, conn, today) -> int:
    if args.action == "list":
        by_id = {h.id: h for h in holidays.load(conn)}
        rows = []
        for r in manage.list_occasions(conn, args.contact):
            if r["holiday_id"] is not None:
                nxt = by_id[r["holiday_id"]].next_on(today)
                when = f"next {nxt}" if nxt else "no date listed"
            else:
                nxt = occasions.next_occurrence(r["month"], r["day"], today)
                when = f"{r['month']:02d}-{r['day']:02d}" + (f" ({r['year']})" if r["year"] else "")
            rows.append((r, nxt, when))
        if args.sort == "date":  # undated (listed, none left) go last
            rows.sort(key=lambda x: (x[1] or date.max, x[0]["name"]))
        elif args.sort == "id":
            rows.sort(key=lambda x: x[0]["id"])
        for r, _, when in rows:
            template = "  custom template" if r["template"] else ""
            template += "  (via tag)" if r["source"] == "tag" else ""
            print(f"#{r['id']:<4} {r['name']:<24} {r['kind']:<11} {r['label']:<18} "
                  f"{when}  lead {r['lead_days']}d{template}")
    elif args.action == "add":
        new_id = manage.add_occasion(
            conn, args.contact_id, args.kind, args.date,
            label=args.label, lead_days=args.lead_days, template=args.template,
        )
        print(f"Added occasion #{new_id}")
    elif args.action == "edit":
        retired = manage.edit_occasion(
            conn, args.id, when=args.date, label=args.label,
            lead_days=args.lead_days, template=args.template,
        )
        extra = f"; {retired} pending message(s) skipped, run `crm plan` to redraft" if retired else ""
        print(f"Occasion #{args.id}: updated{extra}")
    elif args.action == "remove":
        occ = manage.get_occasion(conn, args.id)
        retired = manage.remove_occasion(conn, args.id)
        extra = f"; {retired} pending message(s) skipped" if retired else ""
        if occ["source"] == "tag":
            extra += (f". It came from a tag, so they're now excluded from {occ['label']} "
                      f"(undo: crm holiday include \"{occ['label']}\" {occ['contact_id']})")
        print(f"Occasion #{args.id}: removed{extra}")
    return 0


def _holiday(args, conn, today) -> int:
    if args.action == "list":
        items = manage.list_holidays(conn)  # by name
        if args.sort == "date":  # undated (listed, none left) go last
            items.sort(key=lambda item: item[0].next_on(today) or date.max)
        elif args.sort == "id":
            items.sort(key=lambda item: item[0].id)
        by_holiday = tags.tags_by_holiday(conn)
        for h, count in items:
            when = h.next_on(today)
            when = f"next {when}" if when else "no upcoming date listed"
            greeting = f'  "{h.greeting}"' if h.greeting else ""
            via = f"  [{', '.join(by_holiday[h.id])}]" if h.id in by_holiday else ""
            print(f"#{h.id:<4} {h.name:<20} {h.describe():<28} {when:<24} "
                  f"{count} contact(s){via}{greeting}")
        for warning in manage.holiday_warnings(conn, today):
            print(f"! {warning}")
    elif args.action == "add":
        new_id = manage.add_holiday(conn, args.name, date_value=args.date, rule=args.rule,
                                    listed=args.listed, greeting=args.greeting,
                                    lead_days=args.lead_days)
        h = manage.get_holiday(conn, str(new_id))
        when = h.next_on(today)
        print(f"Added holiday #{new_id} {h.name}: {h.describe()}"
              + (f", next {when}" if when else ", no upcoming date yet")
              + f'. Next: crm occasion add <contact id> holiday "{h.name}"')
    elif args.action == "edit":
        retired = manage.edit_holiday(
            conn, args.holiday, name=args.name, greeting=args.greeting, date_value=args.date,
            rule=args.rule, listed=args.listed, add_dates=args.add_date,
            remove_years=args.remove_year, lead_days=args.lead_days, send_at=args.send_at,
            send_exact=args.send_exact,
        )
        h = manage.get_holiday(conn, args.name or args.holiday)
        extra = f"; {retired} pending message(s) skipped, run `crm plan` to redraft" if retired else ""
        at = f", sent {service.timed_slot(conn, None, h.send_at, h.send_exact)}" if h.send_at else ""
        print(f"{h.name}: updated ({h.describe()}{at}){extra}")
    elif args.action == "show":
        h = manage.get_holiday(conn, args.holiday)
        when = h.next_on(today)
        print(f"#{h.id} {h.name}: {h.describe()}, next {when or 'none listed'}")
        print(f"  greeting: {h.greeting or 'Happy ' + h.name}   lead days: {h.lead_days}")
        if h.send_at:
            how = "all at exactly that time" if h.send_exact or not service.spread(conn) else "spread out"
            print(f"  sent {service.timed_slot(conn, None, h.send_at, h.send_exact)} on the day ({how}; "
                  "in their time zone if they have one), not at the daily run")
            if wake := service.wake_command(h, today):
                print(f"  to have the Mac awake then (asks your password once): {wake}")
        if h.rule == "listed" and h.dates:
            print(f"  dates: {', '.join(str(d) for _, d in sorted(h.dates.items()))}")
        print(f"  tags: {', '.join(tags.tags_by_holiday(conn).get(h.id, [])) or 'none'}")
        for r in conn.execute(
            """SELECT o.id, o.source, o.lead_days, c.id AS cid, c.name FROM occasions o
               JOIN contacts c ON c.id = o.contact_id WHERE o.holiday_id = ? ORDER BY c.name""",
            (h.id,),
        ):
            via = "via tag" if r["source"] == "tag" else "direct"
            print(f"  #{r['cid']:<4} {r['name']:<24} {via:<8} lead {r['lead_days']}d  "
                  f"(occasion #{r['id']})")
        for r in tags.excluded(conn, h.id):
            print(f"  #{r['id']:<4} {r['name']:<24} excluded")
    elif args.action in ("assign", "unassign"):
        fn = tags.assign if args.action == "assign" else tags.unassign
        result = fn(conn, args.holiday, args.tag)
        print(f"{result['holiday']}: {_changes(result)}")
    elif args.action in ("exclude", "include"):
        fn = tags.exclude if args.action == "exclude" else tags.include
        result = fn(conn, args.holiday, args.contact_id)
        print(f"{result['name']} {args.action}d for {result['holiday']}: {_changes(result)}")
    elif args.action == "remove":
        result = manage.remove_holiday(conn, args.holiday, force=args.force)
        extra = (f"; removed from {result['occasions']} contact(s), "
                 f"{result['retired']} pending message(s) skipped") if result["occasions"] else ""
        print(f"Removed {result['name']}{extra}")
    return 0


def _changes(result: dict) -> str:
    """'given to 3 contact(s), taken from 1 (1 pending message skipped)' or 'no change'."""
    parts = []
    if result["added"]:
        parts.append(f"given to {result['added']} contact(s)")
    if result["removed"]:
        skipped = f" ({result['retired']} pending message(s) skipped)" if result["retired"] else ""
        parts.append(f"taken from {result['removed']}{skipped}")
    return ", ".join(parts) or "no change"


def _bulk(args, conn) -> int:
    """approve/skip by --holiday / --tag / --source: show, confirm, apply."""
    if args.ids:
        raise manage.UserError("Give message ids or filters (--holiday, --tag, --source), not both")
    approve = args.cmd == "approve"
    rows, flagged = service.bulk_targets(
        conn, args.cmd, holiday=args.holiday, tag=args.tag, source=args.source,
        include_flagged=getattr(args, "include_flagged", False),
    )
    if not rows:
        print(f"No {'drafts' if approve else 'unsent messages'} match.")
    else:
        for r in rows:
            source = f" ({r['source']})" if r["source"] else ""
            print(f"#{r['id']:<4} {r['send_on']}  {r['status']:<8} {r['name']} "
                  f"[{r['label']}]{source}\n      {r['body']}")
            if r["note"]:
                print(f"      * {service.show_note(r['note'], r['id'])}")
    if flagged:
        print(f"Left out {len(flagged)} flagged draft(s) to look at first: "
              f"{' '.join(f'#{r[0]}' for r in flagged)} (crm outbox shows why; approve them by "
              "id, or add --include-flagged)")
    if not rows:
        return 0
    verb = "Approve" if approve else "Skip"
    if not args.yes:
        if not sys.stdin.isatty():
            raise manage.UserError(f"Not a terminal: add --yes to {verb.lower()} these")
        if input(f"{verb} these {len(rows)} message(s)? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Cancelled")
            return 1
    status = "approved" if approve else "skipped"
    done = sum(service.set_status(conn, r["id"], status) for r in rows)
    print(f"{status.capitalize()} {done} message(s)")
    return 0


def _stale_hint(conn, holiday_id: int) -> None:
    ids = messages.stale_drafts(conn, holiday_id)
    if ids:
        print(f"{len(ids)} unsent message(s) were drafted before this change and keep their "
              f"old text. To update them: crm redraft {' '.join(map(str, ids))}")


def _message(args, conn, settings) -> int:
    if args.action == "list":
        rows = messages.list_messages(conn, holiday=args.holiday, contact_id=args.contact,
                                      tag=args.tag, scope="pool" if args.pool else None)
        for r in rows:
            who = {"personal": f"#{r['contact_id']} {r['contact']}", "tag": f"tag {r['tag']}",
                   "pool": "pool"}[r["scope"]]
            year = r["year"] or "every year"
            print(f"#{r['id']:<4} {r['holiday']:<16} {who:<24} {year!s:<10}  {r['body']}")
    elif args.action == "add":
        new_id = messages.add(conn, args.holiday, args.text, contact_id=args.contact,
                              tag=args.tag, pool=args.pool, year=args.year)
        row = messages.get(conn, new_id)
        print(f"Added message #{new_id}")
        if args.contact is not None and not conn.execute(
            "SELECT 1 FROM occasions WHERE contact_id = ? AND holiday_id = ?",
            (args.contact, row["holiday_id"]),
        ).fetchone():
            print(f"Note: contact #{args.contact} doesn't get this holiday yet: "
                  f"crm occasion add {args.contact} holiday <name>")
        _stale_hint(conn, row["holiday_id"])
    elif args.action == "edit":
        messages.edit(conn, args.id, args.text)
        print(f"Message #{args.id}: updated")
        _stale_hint(conn, messages.get(conn, args.id)["holiday_id"])
    elif args.action == "remove":
        row = messages.remove(conn, args.id)
        print(f"Message #{args.id}: removed")
        _stale_hint(conn, row["holiday_id"])
    elif args.action == "import":
        if args.file == "-":
            if sys.stdin.isatty():
                print("Type or paste one message per line, then press Ctrl+D:", file=sys.stderr)
            text = sys.stdin.read()
        else:
            try:
                text = Path(args.file).read_text(encoding="utf-8")
            except OSError as exc:
                raise manage.UserError(f"Can't read {args.file}: {exc.strerror}") from None
        result = messages.import_pool(conn, args.holiday, text, tag=args.tag)
        where = f"{result['tag']} message(s) for" if result["tag"] else "pool message(s) to"
        skipped = f" ({result['skipped']} already there)" if result["skipped"] else ""
        added = result["added"]
        print(f"Added {len(added)} {where} {result['holiday']}{skipped}"
              + (":" if added else ""))
        for message_id, body in added:
            print(f"  #{message_id}  {body}")
        _stale_hint(conn, result["holiday_id"])
    elif args.action == "choose":
        print(f"#{args.outbox_id}: {messages.choose(conn, args.outbox_id, args.tag, settings)}")
    return 0




def _circle(args, conn, settings) -> int:
    a = args.action
    if a == "list":
        circles = connections.list_circles(conn)
        if not circles:
            print("No circles yet: crm circle new \"Uni friends\" <ids>")
        for c in circles:
            who = ", ".join(m["name"] + (" (archived)" if m["archived"] else "") for m in c["members"])
            print(f"#{c['id']:<4} {c['name']}: " + (who or "nobody yet"))
    elif a == "new":
        cid = connections.new_circle(conn, args.name, args.ids)
        print(f"Made circle #{cid}" + (f" with {len(set(args.ids))} people" if args.ids else ""))
    elif a == "rename":
        connections.rename_circle(conn, args.circle, args.name)
        print("Renamed")
    elif a == "delete":
        name = connections.get_circle(conn, args.circle)["name"]
        connections.delete_circle(conn, args.circle)
        print(f"Deleted {name}")
    elif a == "add":
        print(f"Added {connections.add_to_circle(conn, args.circle, args.ids)}")
    elif a == "remove":
        print(f"Removed {connections.remove_from_circle(conn, args.circle, args.ids)}")
    elif a == "message":
        today = date.fromisoformat(args.today) if getattr(args, "today", None) else date.today()
        try:
            when = date.fromisoformat(args.on) if args.on else today
        except ValueError:
            raise manage.UserError(f"Bad date {args.on!r}: use YYYY-MM-DD") from None
        ids = connections.message_circle(conn, args.circle, args.text, when, today, args.label, args.at)
        name = connections.get_circle(conn, args.circle)["name"]
        print(f"Drafted {len(ids)} message(s) for {name}: "
              + ", ".join(f"#{i}" for i in ids) + ". Approve them in Drafts or with crm approve <id>.")
    elif a == "chat":
        info = chats.for_circle(conn, settings, args.circle)
        if args.link:
            print(info["link"])
            return 0
        print(f"{info['circle']['name']}: " + ", ".join(p["name"] for p in info["people"]))
        for c in info["chats"]:
            have = (f"added as #{c['contact']['id']}" if c["contact"]
                    else f"add it: crm contact add NAME {c['id']} --group")
            print(f"  You have {c['name']} ({have})")
        print(("Or start a new one" if info["chats"] else "Start one") + " in Messages (you send the first message):")
        print(f"  open '{info['link']}'")
        for p in info["problems"]:
            print(f"  note: {p}")
    return 0


def _how_met_line(h: dict | None) -> str | None:
    """ "at UW, in 2019 (sat next to each other); event: Met Jo (#3)", or None."""
    if not h or not (h["place"] or h["on"] or h["event"]):
        return None
    when = h["on"] and f"{'on' if len(h['on']) == 10 else 'in'} {h['on']}"
    words = " ".join(x for x in (h["place"] and f"at {h['place']}", when) if x)
    if h["note"] and not h["through"]:
        words += f" ({h['note']})"
    if h["event"]:
        words += ("; " if words else "") + f"event: {h['event']['name']} (#{h['event']['id']})"
    return words


def _connect(args, conn, today) -> int:
    a = args.action
    if a == "list" and args.id is not None:
        c = manage.get_contact(conn, args.id)
        info = connections.for_contact(conn, args.id)
        print(c["name"])
        m = info["met_through"]
        if m:
            where = ", ".join(x for x in (m["note"], m["event"] and m["event"]["name"]) if x)
            print(f"  Met through {m['name']} (#{m['id']})" + (f": {where}" if where else ""))
        if line := _how_met_line(connections.how_met(conn, args.id)):
            print(f"  Met {line}")
        if info["introduced"]:
            print("  Introduced you to " + ", ".join(f"{p['name']} (#{p['id']})" for p in info["introduced"]))
        if info["circles"]:
            print("  In circles: " + ", ".join(f"{x['name']} (#{x['id']})" for x in info["circles"]))
        for x in info["links"]:
            lid = f"#{x['id']:<4}" if x["id"] else "     "
            note = f", {x['note']}" if x["note"] else ""
            print(f"  {lid} {x['other']['name']} (#{x['other']['id']}): {x['word']}{note}")
        if not (m or info["introduced"] or info["links"]):
            print(f"  No connections yet: crm connect met {args.id} --through <id>, or crm connect link {args.id} <id>")
        for sug in info["suggestions"]:
            other = sug["b"] if sug["a"]["id"] == args.id else sug["a"]
            print(f"  Maybe: {other['name']} (#{other['id']}), {'; '.join(sug['reasons'])}")
    elif a == "list":
        g = connections.graph(conn)
        print(f"{g['people']} people, {g['links']} links")
        if g["most_connected"]:
            print(f"Most connected: {g['most_connected']['name']} ({g['most_connected']['links']})")
        if g["connector"]:
            print(f"Connector: {g['connector']['name']}, who introduced you to {g['connector']['introduced']}")
        for c in g["circles"]:
            print(f"  {c['name']}: {len(c['members'])} people")
        if g["suggestions"]:
            print(f"{len(connections.suggestions(conn, limit=100_000))} suggestion(s): crm connect suggest")
    elif a == "met":
        given = {k: getattr(args, k) for k in ("where", "when", "through", "note", "event")}
        if args.clear:
            if any(v is not None for v in given.values()) or args.make_event is not None:
                raise manage.UserError("--clear forgets it all: give it alone")
            connections.set_how_met(conn, args.id, today)
            print("Cleared")
            return 0
        if (args.about is not None or args.with_ids) and args.make_event is None:
            raise manage.UserError("--about and --with are for the event: use them with --make-event NAME")
        if all(v is None for v in given.values()) and args.make_event is None:
            raise manage.UserError("Give --where, --when, --through, --note or --event (or --clear)")
        c = manage.get_contact(conn, args.id)
        pick = lambda key, col: c[col] if given[key] is None else given[key]   # noqa: E731
        connections.set_how_met(conn, args.id, today, place=pick("where", "met_place"), on=pick("when", "met_on"),
                                through_id=pick("through", "met_through"), note=pick("note", "met_note"),
                                event_id=pick("event", "met_event_id"))
        if args.make_event is not None:
            eid = connections.make_met_event(conn, args.id, today, args.make_event, args.about, args.with_ids)
            print(f"Saved, and made event #{eid}: crm event show {eid}")
        else:
            print("Saved")
    elif a == "link":
        ends = []
        for x in (args.a, args.b):
            if x.lower() == "me":
                if (mine := manage.me_id(conn)) is None:
                    raise manage.UserError("No contact is you yet: crm contact me <id>")
                ends.append(mine)
            elif x.isdigit():
                ends.append(int(x))
            else:
                raise manage.UserError(f"Give a contact id or me, not {x!r}")
        lid = connections.link(conn, ends[0], ends[1], args.kind, args.note)
        print(f"Linked (#{lid}): {connections.WORDS[args.kind]}")
    elif a == "unlink":
        connections.unlink(conn, args.link)
        print(f"Removed link #{args.link}")
    elif a == "suggest":
        rows = connections.suggestions(conn, args.id)
        if not rows:
            print("No suggestions")
        for sug in rows:
            likely = f" (likely {connections.WORDS[sug['kind']]})" if sug["kind"] != "friends" else ""
            print(f"  {sug['a']['name']} (#{sug['a']['id']}) and {sug['b']['name']} (#{sug['b']['id']}): "
                  + "; ".join(sug["reasons"]) + likely)
    elif a == "not":
        connections.dismiss(conn, args.a, args.b)
        print("Won't suggest them again")
    return 0

def _event_when(e) -> str:
    if not e["starts_at"]:
        return e["day"]
    return f"{e['day']} {e['starts_at']}" + (f"–{e['ends_at']}" if e["ends_at"] else "")


def _event_line(e) -> str:
    where = f" at {e['place']}" if e["place"] else ""
    if e["upcoming"]:
        who = f"{e['people']} going" + (f", meeting {e['met']}" if e["met"] else "")
    else:
        who = (f"{e['people']} people" if e["people"] != 1 else "1 person") + (f", met {e['met']}" if e["met"] else "")
    after = ", message after" if e["has_follow_up"] else ""
    labels = f"  [{', '.join(e['labels'])}]" if e.get("labels") else ""
    return f"#{e['id']:<4} {_event_when(e)}  {e['name']}{where}  ({who}{after}){labels}"


def _event(args, conn, today) -> int:
    a = args.action
    if a == "add":
        people = [*args.people, *(events.tagged_people(conn, args.tag) if args.tag else [])]
        eid = events.add(conn, args.name, args.on, today, place=args.place, notes_text=args.notes,
                         people=people, met=args.met, starts_at=args.time, ends_at=args.until,
                         follow_up=args.message, labels=args.label)
        n = len(set(people) | set(args.met))
        print(f"Event #{eid} added" + (f" with {n} {'person' if n == 1 else 'people'}" if n else ""))
    elif a == "list":
        rows = events.list_events(conn, args.search, today, args.label)
        if not rows:
            print("No events" + (" match" if args.search or args.label else " yet: crm event add \"...\" --with 4"))
        for e in rows:
            print(_event_line(e))
    elif a == "show":
        e = events.get(conn, args.event, today)
        print(f"#{e['id']} {e['name']}, {_event_when(e)}" + (f", at {e['place']}" if e["place"] else ""))
        if e["labels"]:
            print(f"  Labels: {', '.join(e['labels'])}")
        if e["notes"]:
            print(f"  {e['notes']}")
        if e["follow_up"]:
            print(f"  Message after (goes {e['follow_up_on']}, once approved): {e['follow_up']}")
        print("  Who's going:" if e["upcoming"] else "  Who was there:")
        if not e["people"]:
            print(f"    Nobody yet: crm event with {e['id']} <contact ids>")
        met_word = "  (meeting them there)" if e["upcoming"] else "  (met here)"
        for p in e["people"]:
            msg = f"  [message #{p['outbox_id']}: {p['status']}]" if p["outbox_id"] else ""
            print(f"    #{p['id']:<5} {p['name']}" + (met_word if p["met"] else "")
                  + (f"  {p['note']}" if p["note"] else "") + msg)
    elif a == "edit":
        times = {k: v for k, v in (("starts_at", args.time), ("ends_at", args.until)) if v is not None}
        events.edit(conn, args.event, today, name=args.name, day=args.on, place=args.place,
                    notes_text=args.notes, follow_up=args.message, **times)
        print(f"Event #{args.event} updated")
    elif a == "remove":
        events.remove(conn, args.event)
        print(f"Removed event #{args.event}")
    elif a == "with":
        if not args.ids and not args.tag:
            raise manage.UserError("Say who: contact ids, or --tag NAME")
        n = events.add_people(conn, args.event, args.ids, met=args.met) if args.ids else 0
        already = len(set(args.ids)) - n
        if args.tag:
            r = events.add_tagged(conn, args.event, args.tag, met=args.met)
            n, already = n + r["added"], already + r["already"]
        print(f"Added {n}" + (f" ({already} already there)" if already else ""))
    elif a == "tag":
        r = events.tag_people(conn, args.event, args.tag, met_only=args.met)
        extra = f"; holidays {_changes(r)}" if r["added"] else ""
        print(f"Tagged {r['tagged']} {args.tag}" + (f" ({r['already']} had it already)" if r["already"] else "")
              + extra)
    elif a == "label":
        print(f"Labels: {', '.join(events.add_labels(conn, args.event, args.labels))}")
    elif a == "unlabel":
        left = events.remove_labels(conn, args.event, args.labels)
        print(f"Labels: {', '.join(left)}" if left else "No labels left")
    elif a == "labels":
        rows = events.all_labels(conn)
        if not rows:
            print("No event labels yet: crm event label <event id> Work")
        for r in rows:
            print(f"{r['name']:<24} {r['events']} event(s)")
    elif a == "without":
        print(f"Took {events.remove_people(conn, args.event, args.ids)} off")
    elif a == "met":
        events.set_person(conn, args.event, args.id, met=not args.undo)
        print("Not met there" if args.undo else "Met there")
    elif a == "note":
        events.set_person(conn, args.event, args.id, note=args.text)
        print("Note saved" if args.text.strip() else "Note cleared")
    elif a == "import":
        start = args.start or today - timedelta(days=30)
        end = args.end or today + timedelta(days=30)
        items = maccalendar.preview(conn, maccalendar.read(start, end))
        if args.calendar:
            wanted = {c.lower() for c in args.calendar}
            items = [x for x in items if (x["calendar"] or "").lower() in wanted]
        new = [x for x in items if not x["event_id"]]
        print(f"Calendar, {start} to {end}: {len(items)} event(s), {len(new)} not imported yet")
        for x in items:
            when = x["day"] + (f" {x['starts_at']}" if x["starts_at"] else "")
            who = ", ".join(p["name"] for p in x["people"])
            more = f"{' + ' if who else ''}{x['others']} not in contacts" if x["others"] else ""
            state = f"  (in already: #{x['event_id']})" if x["event_id"] else ""
            print(f"  {when:<16} {x['title']}" + (f" at {x['place']}" if x["place"] else "")
                  + (f"  [{x['calendar']}]" if x["calendar"] else "") + state)
            if who or more:
                print(f"      with {who}{more}")
        if not new:
            return 0
        if not args.yes:
            if input(f"Import these {len(new)}? [y/N] ").strip().lower() not in ("y", "yes"):
                print("Nothing imported")
                return 0
        r = maccalendar.import_items(conn, new, today)
        print(f"Imported {len(r['added'])} event(s): crm event list")
    elif a == "follow-up":
        e = events.get(conn, args.event, today)
        if e["upcoming"] or e["day"] == today.isoformat():
            raise manage.UserError(f"It isn't over yet: its message after is drafted on {e['follow_up_on']}")
        if not e["follow_up"]:
            raise manage.UserError(f'No message after it yet: crm event edit {args.event} --message "..."')
        n = len(events.plan_follow_ups(conn, today, args.event))
        print(f"Drafted {n}: review with crm outbox" if n else "Everyone there already has one")
    return 0


_TIMELINE_MARKS = {"event": "🎉", "message": "✉", "note": "✎", "touch": "☕", "call": "☎", "texts": "💬",
                   "gift": "🎁", "reminder": "✓", "milestone": "★", "contact": "•"}


def _timeline(args, conn, today) -> int:
    c = manage.get_contact(conn, args.id)
    if args.limit < 0:
        raise manage.UserError("--limit can't be negative")
    found = timeline.build(conn, args.id, today, args.only)
    items = found["items"]
    if not items:
        print(f"Nothing on {c['name']}'s timeline yet" + (" of that type" if args.only else ""))
        return 0
    shown = items if args.limit == 0 else items[:args.limit]
    print(f"{c['name']}: {len(items)} thing(s)" + (f", newest {len(shown)} shown" if len(shown) < len(items) else ""))
    year = None
    for x in shown:
        if x["day"][:4] != year:
            year = x["day"][:4]
            print(f"  {year}")
        when = x["month"] if x["type"] == "texts" else x["day"]
        title = x["title"] + (f" ({x['status']})" if x["type"] == "message" and x["status"] != "sent" else "")
        extra = f": {x['body']}" if x.get("body") else ""
        if x.get("attachment"):
            extra += f" 📎 {x['attachment']}"
        print(f"    {_TIMELINE_MARKS[x['type']]} {when:<10}  {title}{extra}")
    if len(shown) < len(items):
        print(f"  … {len(items) - len(shown)} more: crm timeline {args.id} --limit 0")
    return 0


def _keep_in_touch(args, conn, today) -> int:
    if args.cmd == "due":
        rows = reminders.due(conn, today, everyone=args.all, tag=args.tag)
        if not rows:
            print("Nobody's due." if not args.all else
                  "Nobody has an interval or a usual rhythm yet: crm tag edit <tag> --every 30d")
            return 0
        for r in rows:
            if r["due"]:
                state = reminders.describe_due(r)
            elif r["snoozed_until"]:
                state = f"snoozed until {r['snoozed_until']}"
            else:
                state = f"due {reminders.when_text(r['due_in'])}" if r["due_in"] is not None else ""
            hint = reminders.who_starts(r["you_start"])
            extra = "".join([f"; {hint}" if hint else "",
                             f"; {r['open_reminders']} reminder(s)" if r["open_reminders"] else ""])
            print(f"#{r['id']:<4} {r['name']:<24} {state}{extra}")
            if r["latest_note"]:
                print(f"      latest note ({r['latest_note']['day']}): {r['latest_note']['body']}")
        if any(r["due"] for r in rows):
            print("\nSnooze: crm snooze <id> --days 7 · log a call: crm touched <id> --call")
    elif args.cmd == "touched":
        notes.add_touch(conn, args.id, today, args.kind or "other", args.on, args.note)
        c = manage.get_contact(conn, args.id)
        print(f"Logged: {notes.TOUCH_WORDS[args.kind or 'other'].lower()} with {c['name']} "
              f"on {notes.parse_day(args.on, today)}")
    elif args.cmd == "snooze":
        c = manage.get_contact(conn, args.id)
        if args.off:
            reminders.snooze(conn, args.id, None)
            print(f"{c['name']}: snooze off")
        else:
            if args.days is not None and args.days < 1:
                raise manage.UserError("Snooze for at least 1 day")
            until = (notes.parse_day(args.until, today) if args.until
                     else today + timedelta(days=args.days))
            if until <= today:
                raise manage.UserError("Pick a day after today")
            reminders.snooze(conn, args.id, until)
            print(f"{c['name']}: no reach-out reminder until {until}")
    elif args.cmd == "note":
        if args.action == "add":
            nid = notes.add_note(conn, args.id, args.text, today, args.on)
            print(f"Note #{nid} added")
        elif args.action == "list":
            c = manage.get_contact(conn, args.id)
            rows = notes.timeline(conn, args.id)
            print(f"{c['name']}: {len(rows)} note(s), call(s) and catch-up(s)" if rows
                  else f"No notes for {c['name']} yet: crm note add {args.id} \"...\"")
            for r in rows:
                if r["type"] == "note":
                    print(f"  #{r['id']:<5} {r['day']}  {r['body']}")
                else:
                    label = notes.TOUCH_WORDS[r["kind"]]
                    print(f"  t{r['id']:<5} {r['day']}  [{label}]" + (f" {r['body']}" if r["body"] else ""))
        elif args.action == "edit":
            notes.edit_note(conn, args.note_id, today, body=args.text, day=args.on)
            print(f"Note #{args.note_id} updated")
        elif args.action == "remove":
            key = args.note_id.strip().lower()
            if key.startswith("t") and key[1:].isdigit():
                notes.remove_touch(conn, int(key[1:]))
                print(f"Removed t{key[1:]}")
            elif key.lstrip("#").isdigit():
                notes.remove_note(conn, int(key.lstrip("#")))
                print(f"Removed note #{key.lstrip('#')}")
            else:
                raise manage.UserError("Give a note id (7) or t and a call or catch-up id (t3)")
    elif args.cmd == "remind":
        if args.action == "add":
            on = (reminders.date_in(today, args.in_) if args.in_ else notes.parse_day(args.on, today))
            rid = reminders.add(conn, args.id, args.text, on, today)
            print(f"Reminder {rid}: {manage.get_contact(conn, args.id)['name']}, {on} "
                  f"({reminders.when_text((on - today).days)})")
        elif args.action == "list":
            rows = reminders.list_reminders(conn, today, contact_id=args.contact, include_done=args.all)
            if not rows:
                print("No reminders.")
            for r in rows:
                when = f"done {r['done_at'][:10]}" if r["done_at"] else \
                    f"{r['due_on']} ({reminders.when_text(r['days_left'])})"
                print(f"{r['id']:<4} {r['name']:<20} {when:<28} {r['body']}")
        elif args.action == "done":
            n = reminders.mark_done(conn, args.ids, undo=args.undo)
            print(f"{'Opened' if args.undo else 'Done'}: {n} reminder(s)")
        elif args.action == "edit":
            on = (reminders.date_in(today, args.in_) if args.in_ else
                  notes.parse_day(args.on, today) if args.on else None)
            reminders.edit(conn, args.reminder_id, body=args.text, due_on=on)
            print(f"Reminder {args.reminder_id} updated")
        elif args.action == "remove":
            reminders.remove(conn, args.reminder_id)
            print(f"Reminder {args.reminder_id} removed")
    return 0


def _tag(args, conn) -> int:
    if args.action == "list":
        for r in tags.list_tags(conn):
            holidays_text = f"  holidays: {r['holidays']}" if r["holidays"] else ""
            print(f"{r['name']:<20} {r['members']} contact(s){holidays_text}")
    elif args.action == "add":
        result = tags.tag_contacts(conn, args.tag, args.ids)
        extra = f"; holidays {_changes(result)}" if result["added"] else ""
        print(f"Tagged {result['tagged']} contact(s) {args.tag}{extra}")
    elif args.action == "remove":
        result = tags.untag_contacts(conn, args.tag, args.ids)
        extra = f"; holidays {_changes(result)}" if result["removed"] else ""
        print(f"Removed {args.tag} from {result['untagged']} contact(s){extra}")
    elif args.action == "rename":
        tags.rename(conn, args.tag, args.new_name)
        print(f"Renamed {args.tag} to {args.new_name}")
    elif args.action == "edit":
        if args.every is None and args.protected is None and args.reach_out is None:
            raise manage.UserError("Give --every, --protected / --no-protected or --reach-out / --no-reach-out")
        if args.reach_out is not None:
            tags.set_reach_out(conn, args.tag, args.reach_out)
            print(f"{tags.get(conn, args.tag)['name']}: reach-out reminders "
                  + ("on" if args.reach_out else "off (people with their own interval still get theirs)"))
        if args.protected is not None:
            tags.set_protected(conn, args.tag, args.protected)
            print(f"{tags.get(conn, args.tag)['name']}: " + ("protected (tidy-up waits longer)" if args.protected
                                                            else "not protected"))
        if args.every is not None:
            days = reminders.parse_every(args.every)
            reminders.set_tag_every(conn, args.tag, days)
            print(f"{tags.get(conn, args.tag)['name']}: reach out {reminders.describe_every(days)}"
                  if days else f"{args.tag}: no reach-out interval")
    elif args.action == "call":
        r = tags.set_terms(conn, args.tag, args.words, replace=args.replace, add=args.add, contact_ids=args.only)
        kept = f"; {r['kept']} kept their own (--add or --replace to change them)" if r["kept"] else ""
        over = (f"; over 5 words with these, so left as they are: {', '.join(r['too_many'])}"
                if r["too_many"] else "")
        verb = "now also called" if args.add else "now called"
        print(f"{args.tag}: {r['set']} {verb} {r['terms'] or 'nothing'}{kept}{over}")
    elif args.action == "zone":
        zone, city = zones.resolve(args.zone)
        if city:
            print(f"{city}: {zone}")
        r = zones.set_zone_for_tag(conn, args.tag, zone, replace=args.replace, contact_ids=args.only)
        kept = f"; {r['kept']} kept their own (--replace to change them)" if r["kept"] else ""
        print(f"{args.tag}: {r['set']} now on {r['zone'] or 'no time zone'}{kept}")
    elif args.action == "delete":
        result = tags.delete(conn, args.tag)
        extra = f"; holidays {_changes(result)}" if result["removed"] else ""
        print(f"Deleted {result['name']} from {result['members']} contact(s){extra}")
    return 0


def _why_unchanged(conn, outbox_id: int, cmd: str) -> str:
    msg = service.get_message(conn, outbox_id)
    if msg is None:
        return "unchanged (not found)"
    if msg["status"] == "unknown":
        return "unchanged: it may already have been sent; check Messages, then crm resolve"
    return f"unchanged (it's {msg['status']}; {cmd} doesn't apply)"


def _send_test(args, settings) -> int:
    to = args.to or settings.my_handle
    if not to:
        print("Error: set CRM_MY_HANDLE in .env or pass --to", file=sys.stderr)
        return 1
    print(f"Sending a real test message to {to} via {args.service}...")
    try:
        sender.send("person", to, args.message, dry_run=False, service=args.service)
    except sender.SendTimeout as exc:
        print(f"Unclear: {exc}. Check Messages on your phone.", file=sys.stderr)
        return 1
    except sender.SendError as exc:
        print(f"Failed: {exc}", file=sys.stderr)
        if args.service == "sms":
            print("For SMS, turn on iPhone > Settings > Messages > Text Message Forwarding "
                  "for this Mac.", file=sys.stderr)
        return 1
    print("Handed to Messages. Check that it arrived; `crm verify` can't track test messages.")
    return 0


def _chats(args, settings, today) -> int:
    if args.since:
        try:
            since = date.fromisoformat(args.since)
        except ValueError:
            raise manage.UserError(f"Bad date {args.since!r}: use YYYY-MM-DD") from None
    else:
        since = chats.since_months(today, args.months) if args.months is not None else None
    conn = db.connect(settings)
    try:
        found = chats.find(conn, settings, name=args.name, include_direct=args.all,
                           numbers=args.number, since=since)
    finally:
        conn.close()
    rows = found["chats"]
    shown_id = ({c["id"]: c["id"] for c in rows} if args.full
                else chats.short_ids([c["id"] for c in rows]))
    what = "chats" if args.all else "group chats"
    filters = [f"with {' and '.join(args.number)}" if args.number else "",
               f'matching "{args.name}"' if args.name else "",
               f"active since {since}" if since else ""]
    match = "".join(f" {f}" for f in filters if f)
    print(f"{len(rows)} {what}{match}, most recent first" if rows else f"No {what}{match}.")
    for c in rows:
        last = f"last {c['last'][:10]}" if c["last"] else "no messages"
        n = len(c["members"])
        people = f"   {n} {'person' if n == 1 else 'people'}" if c["group"] and n else ""
        print(f"\n  {c['name']}" + ("" if c["named"] else "   (unnamed)"))
        print(f"    {last}{people}")
        if c["group"] and c["members"] and c["named"]:
            shown = ", ".join(c["members"][:6]) + (" …" if len(c["members"]) > 6 else "")
            print(f"    with {shown}")
        print(f"    id: {shown_id[c['id']]}")
        if c["contact"]:
            print(f"    already contact #{c['contact']['id']} {c['contact']['name']}")
    new = next((c for c in rows if c["group"] and not c["contact"]), None)
    if new:
        if new["named"]:
            print(f'\nAdd one: crm contact add "{new["name"]}" --chat "{new["name"]}"')
        else:
            print(f'\nAdd one: crm contact add "Group name" {shown_id[new["id"]].lstrip("…")} --group')
        if not args.full:
            print("(ids are shortened: crm chats --full shows them whole)")
    for problem in found["problems"]:
        print(f"Note: {problem}", file=sys.stderr)
    return 0


def _import_vcard(args, conn, settings, today) -> int:
    if bool(args.file) == bool(args.from_contacts):
        raise manage.UserError("Give a .vcf file, or --from-contacts to read the Contacts app")
    if args.from_contacts:
        print("Reading the Contacts app (macOS may ask you to allow it)…", file=sys.stderr)
        text, _ = maccontacts.read_vcard()
        source = "Contacts app"
    else:
        try:
            text = args.file.expanduser().read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise manage.UserError(f"Can't read {args.file}: {exc.strerror}") from None
        source = args.file.name
    since = None
    if args.since:
        try:
            since = date.fromisoformat(args.since)
        except ValueError:
            raise manage.UserError(f"Bad date {args.since!r}: use YYYY-MM-DD") from None
    elif args.months is not None:
        since = chats.since_months(today, args.months)
    last_seen = None
    if since:
        try:
            last_seen = chatdb.last_seen_by_handle(settings)
        except Exception as exc:
            raise manage.UserError(f"--months / --since need your Messages history ({exc}); "
                                   "give Terminal Full Disk Access, or drop the filter") from None
    plan = vcard.preview(conn, text, name=args.name, with_birthday=args.with_birthday,
                         last_seen=last_seen, since=since,
                         who="new" if args.new_only else "existing" if args.existing_only else "all")
    rows = plan["cards"]
    filters = [f'name contains "{args.name}"' if args.name else "",
               "with a birthday" if args.with_birthday else "",
               f"messaged since {since}" if since else "",
               "people you already have" if args.existing_only else "",
               "people you don't have yet" if args.new_only else ""]
    which = ", ".join(f for f in filters if f)
    print(f"{source}: {plan['total']} card(s)"
          + (f"; {plan['shown']} match ({which})" if which else ""))
    marks = {"new": "+", "update": "~", "same": "=", "skip": "-"}
    for r in rows:
        who = r["name"] + (f" (#{r['contact']['id']})" if r["contact"] else "")
        if r["status"] == "new":
            extra = ", ".join(filter(None, [f"birthday {r['birthday']}" if r["birthday"] else "",
                                            f"anniversary {r['anniversary']}" if r["anniversary"] else "",
                                            f"nickname {r['nickname']}" if r["nickname"] else ""]))
            what = f"{r['handle']}" + (f"   {extra}" if extra else "")
        elif r["status"] == "update":
            what = "adds " + ", ".join(r["changes"])
        else:
            what = r["reason"]
        print(f"  {marks[r['status']]} {who[:30]:<30} {what}")
    c = plan["counts"]
    todo = [r["index"] for r in rows if r["status"] in ("new", "update")]
    print(f"{c['new']} new, {c['update']} to update, {c['same']} already here, {c['skip']} skipped")
    if not todo:
        print("Nothing to import.")
        return 0
    if not args.yes:
        if not sys.stdin.isatty():
            raise manage.UserError("Not a terminal: add --yes to import")
        answer = input(f"Import {c['new']} new and update {c['update']}? [y/N] ")
        if answer.strip().lower() not in ("y", "yes"):
            print("Cancelled")
            return 1
    done = vcard.apply(conn, text, todo, tag_names=args.tag, groups_as_tags=args.groups_as_tags)
    print(f"Added {len(done['added'])}, updated {len(done['updated'])}"
          + (f", skipped {len(done['skipped'])}" if done["skipped"] else ""))
    if done["added"] or done["updated"]:
        if note := service.refresh_messages(conn, settings, today):
            print(f"Note: {note}", file=sys.stderr)
    for e in done["errors"]:
        print(f"  ! {e}", file=sys.stderr)
    if done["added"]:
        print("Next: crm contact list, or crm plan to draft anything coming up")
    return 1 if done["errors"] else 0


def _patterns(args, conn, settings) -> int:
    contact = manage.get_contact(conn, args.id)
    first = drafts.first_name(contact)
    p = patterns.load(conn, args.id)
    print(f"{contact['name']}, conversation patterns")
    if not p:
        print("  Nothing yet: run crm sync-stats (needs Full Disk Access), or there are no "
              "messages in the last year.")
        return 0
    members = patterns.member_rows(conn, p)
    print(f"  {patterns.describe(first, p, members)}")
    if args.ai:
        text = patterns.describe_with_llm(first, p, settings)
        print(f"  In plain words: {text}" if text else
              "  (No summary from Ollama: set CRM_OLLAMA_MODEL to a local model and make sure "
              "Ollama is running.)")
    s_, t_ = p["starts"]["you"], p["starts"]["them"]
    print(f"\n  Started by:   you {s_}, {'them' if p['group'] else first} {t_}")
    if p["group"]:
        _print_members(p, members)
    else:
        r = p["reply_minutes"]
        print(f"  Replies:      {first} {patterns.duration(r['them'])}, you {patterns.duration(r['you'])}")
    print(f"  Messages:     sent {p['sent']}, received {p['received']}")
    print("  By hour:      " + _spark(p["hours"]) + "   (midnight to 11pm)")
    print("  By weekday:   " + "  ".join(f"{d} {n}" for d, n in
                                       zip(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
                                           p["weekdays"], strict=True)))
    kinds = [(k, v) for k, v in p["kinds"].items() if v["sent"] or v["received"]]
    print("  Kinds:        " + ", ".join(f"{k} {v['sent']}/{v['received']}" for k, v in kinds)
          + "   (sent/received)")
    print(f"  Since {p['since']}; updated {p['computed_at']} UTC")
    return 0


def _print_members(p: dict, members: list[dict]) -> None:
    """Who in a group chat starts conversations and sends messages there (only there:
    your one-to-one chats with them are counted on their own pages)."""
    total = p["starts"]["you"] + p["starts"]["them"]
    pct = lambda n: f"{round(100 * n / total)}%" if total else "–"  # noqa: E731
    rows = [("You", p["starts"]["you"], p["sent"], "")] + [
        (m["contact"]["name"] if m["contact"] else m["handle"], m["starts"], m["messages"],
         ("" if m["current"] else "  (left)") + (f"  #{m['contact']['id']}" if m["contact"] else ""))
        for m in members]
    width = max(len(r[0]) for r in rows)
    print(f"  Members ({len([m for m in members if m['current']])} besides you):")
    print(f"    {'':<{width}}  {'started':>11}  {'messages':>8}")
    for name, starts, msgs, extra in rows:
        print(f"    {name:<{width}}  {starts:>4} {pct(starts):>6}  {msgs:>8}{extra}")
    print(f"    {'Overall':<{width}}  {total:>4} {'':>6}  {p['sent'] + p['received']:>8}")


_BARS = " ▁▂▃▄▅▆▇█"


def _spark(values: list[int]) -> str:
    """One character per month, scaled to this row's busiest month (blank = none)."""
    top = max(values, default=0)
    if not top:
        return "·" * len(values)
    return "".join(_BARS[0] if not v else _BARS[max(1, round(v / top * 8))] for v in values)


def _month_name(month: str) -> str:
    return datetime.strptime(month, "%Y-%m").strftime("%b %Y")


def _split(total: int, whatsapp: int) -> str:
    """"Messages 40 · WhatsApp 12": how a total splits between the two apps."""
    return f"Messages {total - whatsapp} · WhatsApp {whatsapp}"


def _report(args, conn, today) -> int:
    synced = activity.last_synced(conn)
    if args.contact is not None:
        months = 12 if args.months == 6 else args.months
        rows = activity.contact_months(conn, args.contact, today, months)
        name = manage.get_contact(conn, args.contact)["name"]
        top = max((r["sent"] + r["received"] for r in rows), default=0) or 1
        print(f"{name}, last {months} months (sent / received)")
        rhythm = activity.rhythms(conn, today).get(args.contact)
        slipping = "  (slipping)" if rhythm and rhythm["slipping"] else ""
        print(f"  {activity.describe_rhythm(rhythm).capitalize()}{slipping}")
        for r in rows:
            total = r["sent"] + r["received"]
            bar = "█" * max(1, round(total / top * 30)) if total else ""
            wa = f"  ({_split(total, r['whatsapp'])})" if r["whatsapp"] else ""
            print(f"  {r['month']}  {bar:<30}  {r['sent']} / {r['received']}{wa}")
    elif args.by_tag:
        data = activity.tag_report(conn, today, args.months)
        print(f"Tags, {_month_name(data['months'][0])} to {_month_name(data['months'][-1])}")
        if not data["tags"]:
            print("No tags yet: crm tag add <tag> <contact ids>")
        for t in data["tags"]:
            quiet = f"   quiet: {', '.join(t['quiet'])}" if t["quiet"] else ""
            gap = f"every {t['median_gap']}d" if t["median_gap"] else "–"
            slipping = f"   slipping: {', '.join(t['slipping'])}" if t["slipping"] else ""
            print(f"  {t['name']:<20} in touch {t['in_touch']}/{t['members']}   "
                  f"last 30 days {t['reached_30d']}/{t['members']}   median gap {gap:<10} "
                  f"sent {t['sent']:<5} received {t['received']:<5}{slipping}{quiet}")
    else:
        data = activity.report(conn, today, args.months, args.tag, args.sort,
                               slipping_only=args.slipping)
        who = f"{data['tag']}, " if data["tag"] else ""
        print(f"{who}{_month_name(data['months'][0])} to {_month_name(data['months'][-1])}")
        rows = [r for r in data["people"] if not r["total"]] if args.quiet else data["people"]
        if args.slipping and not rows:
            print("  Nobody's slipping.")
        if rows and not (args.quiet or args.slipping):
            print(f"  {'':<24} {'last in touch':<15} {'usually':<12} {'you start':<10} {'sent':>5}"
                  f" {'recv':>5}  months  trend")
        for r in rows:
            if args.quiet:
                last = r["last_contact"][:10] if r["last_contact"] else "never"
                print(f"  #{r['id']:<4} {r['name']:<24} last in touch {last}")
            elif args.slipping:
                print(f"  #{r['id']:<4} {r['name']:<24} {r['rhythm']} ({r['overdue_by']} days past)")
            else:
                ago = (f"{r['days_since']} days ago" if r["days_since"] is not None else "never")
                usual = (("every day" if r["usual_gap"] == 1 else f"every {r['usual_gap']}d")
                         if r["usual_gap"] else "–")
                flag = "  slipping" if r["slipping"] else ""
                starts = f"{r['you_start']}%" if r["you_start"] is not None else "–"
                wa = f"  {_split(r['total'], r['whatsapp'])}" if r["whatsapp"] else ""
                print(f"  {r['name'][:24]:<24} {ago:<15} {usual:<12} {starts:<10} {r['sent']:>5} "
                      f"{r['received']:>5}  {r['active_months']:>2}/{len(data['months']):<2}   "
                      f"{_spark(r['trend'])}{flag}{wa}")
        t = data["totals"]
        if not args.slipping:
            print(f"In touch with {t['in_touch']} of {t['contacts']}"
                  + (f"; {t['quiet']} quiet (crm report --quiet)"
                     if t["quiet"] and not args.quiet else "")
                  + (f"; {t['slipping']} slipping (crm report --slipping)"
                     if t["slipping"] and not args.quiet else "")
                  + (f". {_split(t['sent'] + t['received'], t['whatsapp'])}" if t["whatsapp"] else ""))
    if synced and (fresh := activity.added_since_sync(conn)):
        print(f"Note: {fresh} contact(s) added since the last sync show no activity yet: "
              "run crm sync-stats")
    if not synced:
        print("No Messages history synced yet: run crm sync-stats (needs Full Disk Access)")
    else:
        print(f"From Messages as of {synced} UTC")
    return 0


LOG_RUNS_KEPT = 30
_RUN_HEADER = "=== run-daily "


def trim_log(path: Path, keep_runs: int = LOG_RUNS_KEPT, header: str = _RUN_HEADER) -> None:
    """Keep only the last `keep_runs` runs in the daily log and make it owner-only: it
    holds names and message text. Trimmed in place, so launchd's open handle (which
    appends) keeps working."""
    if not path.exists():
        return
    os.chmod(path, 0o600)
    with open(path, "r+", encoding="utf-8", errors="replace") as f:
        text = f.read()
        starts = [m.start() for m in re.finditer(rf"(?m)^{re.escape(header)}", text)]
        if len(starts) <= keep_runs:
            return
        f.seek(0)
        f.write(text[starts[-keep_runs]:])
        f.truncate()


def _replies(args, conn, settings, today) -> int:
    if args.list:
        rows = replies.recent(conn)
        if not rows:
            print("No replies acted on yet.")
        for r in rows:
            print(f"{r['received_at']} UTC  {r['command']}\n    -> {r['result']}")
        return 0
    if not settings.my_handle:
        print("CRM_MY_HANDLE isn't set: the digest isn't texted to you, so there's nothing to reply to.")
        return 0
    try:
        results = replies.check(conn, settings, today=today)
    except Exception as exc:  # no Full Disk Access, not on a Mac, ...
        print(f"Couldn't read replies: {exc}", file=sys.stderr)
        return 1
    if not results:
        return 0          # quiet: this runs every 15 minutes
    try:
        trim_log(settings.home / "replies.log", keep_runs=200, header="=== replies ")
    except OSError:
        pass
    # Flushed before texting, so a send error (stderr) lands under this run's header in the log.
    print(f"=== replies {datetime.now():%Y-%m-%d %H:%M} ===")
    for r in results:
        print(f"  {r}")
    sys.stdout.flush()
    _text_me(settings, replies.confirmation(results))
    return 0


def _family(args, conn, today) -> int:
    if args.action == "list":
        c = manage.get_contact(conn, args.id)
        rows = family.list_for(conn, args.id, today)
        if not rows:
            print(f"No family for {c['name']} yet: crm family add {args.id} partner --contact <id>")
            return 0
        for r in rows:
            who = f"{r['name']} (#{r['other_id']})" if r["other_id"] else r["name"]
            bits = []
            if r["birthday"]:
                bits.append(f"birthday {r['birthday']}" + (f", turns {r['turns']}" if r["turns"] else ""))
            if r["share_anniversary"] is not None:
                bits.append("shares an anniversary" if r["share_anniversary"] else "anniversary not shared")
            print(f"[{r['id']}] {r['word']}: {who}" + (f"   {'; '.join(bits)}" if bits else ""))
    elif args.action == "add":
        if args.birthday and args.contact:
            raise manage.UserError("A contact's birthday is on their own page: crm occasion add")
        rid = family.add(conn, args.id, args.relation, other_id=args.contact, name=args.name,
                         birthday=args.birthday)
        print(f"Added family link {rid}")
    elif args.action == "edit":
        if args.relation is None and args.name is None and args.birthday is None and args.share is None:
            raise manage.UserError("Nothing to change")
        family.edit(conn, args.link, relation_word=args.relation, name=args.name, birthday=args.birthday,
                    share_anniversary=args.share)
        print(f"Family link {args.link}: updated")
    elif args.action == "remove":
        family.remove(conn, args.link)
        print(f"Removed family link {args.link}")
    return 0


def _gift(args, conn, today) -> int:
    if args.action == "list":
        if args.id is None:
            soon = gifts.coming_up(conn, today)
            if not soon:
                print("Nobody with gift ideas has a birthday in the next two weeks.")
            for e in soon:
                print(f"{e['name']} (#{e['contact_id']}): birthday in {e['days']} day(s), {e['birthday_on']}")
                for idea in e["ideas"]:
                    print(f"  - {idea}")
            return 0
        rows = gifts.list_for(conn, args.id)
        if not rows:
            print(f'No gift ideas yet: crm gift add {args.id} "..."')
        for r in rows:
            print(f"[{r['id']}] {r['body']}" + (f"   (given {r['given_on']})" if r["given_on"] else ""))
    elif args.action == "add":
        print(f"Added gift idea {gifts.add(conn, args.id, args.text)}")
    elif args.action == "given":
        gifts.edit(conn, args.gift, given=not args.undo, given_on=args.on or today)
        print(f"Gift idea {args.gift}: " + ("not given" if args.undo else "given"))
    elif args.action == "remove":
        gifts.remove(conn, args.gift)
        print(f"Removed gift idea {args.gift}")
    return 0


def _calendar(args, conn, today) -> int:
    start = args.start or today
    if args.days < 1:
        raise manage.UserError("--days must be at least 1")
    found = agenda.combine_shared(conn, agenda.events(conn, start, start + timedelta(days=args.days - 1), today))
    if args.only:
        found = [e for e in found if e["kind"] in args.only]
    if not found:
        print("Nothing on those days.")
        return 0
    day = None
    for e in found:
        if e["day"] != day:
            day = e["day"]
            when = date.fromisoformat(day)
            print(f"{'' if day == found[0]['day'] else chr(10)}{when:%a %b} {when.day}"
                  + (" (today)" if when == today else ""))
        print(f"  {agenda.describe(e)}")
    return 0


def _phone(args, conn) -> int:
    if args.action == "on":
        access = phone.enable(conn)
        print(f"On: {access.url}")
        print(f"Only devices signed in to your Tailscale account ({access.login or 'yours'}) can open it.")
        print("Next: on your phone, open that address (Tailscale on), then enter a code from "
              "crm phone pair (or Settings → Phone). If crm serve isn't running: make up")
    elif args.action == "off":
        print("Off: the app is no longer served over Tailscale." if phone.disable(conn)
              else "It wasn't on. (Asked Tailscale to stop serving it anyway.)")
    elif args.action == "status":
        access = phone.load(conn)
        if access is None:
            print("Off. Turn it on with: crm phone on")
            return 0
        print(f"On: {access.url} (for {access.login or 'your Tailscale account'})")
        try:
            if phone.funnel_on(access.host):
                print("WARNING: Tailscale Funnel is on for this address, so it's public. Turn it off: "
                      "tailscale funnel --https=443 off", file=sys.stderr)
                return 1
        except manage.UserError as exc:
            print(f"Couldn't ask Tailscale: {exc}", file=sys.stderr)
    elif args.action == "pair":
        access = phone.load(conn)
        if access is None:
            raise manage.UserError("Phone access is off: run crm phone on first")
        code, minutes = phone.new_code(conn)
        print(f"Code: {code}   (works once, for {minutes} minutes)")
        print(f"On your phone: open {access.url} and enter it.")
    return 0


def _settings(args, conn) -> int:
    if args.action == "set":
        values = prefs.save(conn, {args.key: args.value})
        shown = prefs.describe_time(values[args.key]) if args.key == prefs.TIME_KEY else values[args.key]
        print(f"{args.key} = {shown}")
        if args.key == prefs.TIME_KEY:
            print("The daily run (and the day's messages) now happens at or soon after this time, "
                  "within 5 minutes. If ops/install-daily.sh was last run before this setting "
                  "existed, run it again once.")
        return 0
    values = prefs.reset(conn, [args.key] if args.key else None) if args.action == "reset" else prefs.load(conn)
    if args.action == "reset":
        print(f"Reset {args.key or 'every setting'} to the default.")
    defaults = prefs.defaults()
    for key in prefs.KEYS:
        value = prefs.describe_time(values[key]) if key == prefs.TIME_KEY else values[key]
        mark = "" if values[key] == defaults[key] else "   (changed)"
        print(f"  {key:<16} {value}{mark}")
    last = prefs.last_scheduled_run(conn)
    print(f"Last scheduled daily run: {last + ' UTC' if last else 'not yet'}")
    return 0


def _sync_stats(conn, settings, today) -> int:
    code = 0
    try:
        print(f"Updated stats for {chatdb.sync_stats(conn, settings)} contacts")
        print(f"Monthly activity: {chatdb.sync_activity(conn, settings, today)} contact(s) "
              f"in touch in the last {chatdb.ACTIVITY_MONTHS} months")
        print(f"Conversation patterns: {chatdb.sync_patterns(conn, settings, today)} contact(s)")
    except Exception as exc:  # WhatsApp still gets its turn
        print(f"Messages: couldn't read it ({exc})", file=sys.stderr)
        code = 1
    if settings.whatsapp_dirs:
        try:
            print(whatsapp.describe(whatsapp.sync(conn, settings, today)))
        except Exception as exc:
            print(f"WhatsApp: couldn't read it ({exc})", file=sys.stderr)
            code = 1
    if settings.call_db:
        try:
            print(calls.describe(calls.sync(conn, settings, today)))
        except Exception as exc:
            print(f"Calls: couldn't read them ({exc})", file=sys.stderr)
            code = 1
    return code


def _whatsapp(args, conn, today: date) -> int:
    if args.wa_cmd == "sent":
        for i in args.ids:
            onetap.mark_sent(conn, i, today)
            print(f"#{i}: marked sent on WhatsApp")
        return 0
    if args.wa_cmd == "undo":
        onetap.undo(conn, args.id)
        print(f"#{args.id}: back to approved (not sent)")
        return 0
    rows = onetap.due(conn, today)
    if not rows:
        print("Nothing to send on WhatsApp today.")
        return 0
    for r in rows:
        late = f", {r['late_days']} day(s) late" if r["late_days"] else ""
        print(f"#{r['id']} {r['name']} ({r['label'] or 'message'}{late}): {r['body']}")
        print(f"   {r['web_link']}")
    print("Open a link (or the app's Drafts → WhatsApp tab), press send, then: crm whatsapp sent <id>")
    return 0


def _tidy(args, conn, settings, today: date) -> int:
    from . import tidy

    cmd = args.tidy_cmd
    if cmd == "refresh":
        r = tidy.refresh(conn, settings, today)
        tidy.mark_ran(conn, today)
        if r["problem"]:
            print(f"Note: {r['problem']} (Full Disk Access for this terminal?)", file=sys.stderr)
    elif cmd == "archived":
        rows = tidy.archived(conn)
        for r in rows:
            print(f"#{r['id']} {r['name']} (archived {r['archived_at'][:10]})")
        print(f"{len(rows)} archived." if rows else "No one is archived.")
        return 0
    elif cmd in ("archive", "keep", "unarchive"):
        for i in args.ids:
            name = manage.get_contact(conn, i)["name"]
            if cmd == "archive":
                skipped = tidy.archive(conn, i)
                print(f"#{i} {name}: archived" + (f" ({skipped} unsent message(s) skipped)" if skipped else ""))
            elif cmd == "keep":
                tidy.keep(conn, i, today)
                print(f"#{i} {name}: kept (asked again only if the cutoff passes again)")
            else:
                tidy.unarchive(conn, i)
                print(f"#{i} {name}: back (drafts and reminders again)")
        return 0
    elif cmd == "add":
        new_id = tidy.add(conn, settings, args.handle, args.name)
        print(f"Added #{new_id} {args.name}")
        return 0
    elif cmd == "not":
        tidy.not_this_one(conn, args.handle, today)
        print(f"{args.handle}: won't be suggested again")
        return 0
    s = tidy.suggestions(conn)
    if s["made_on"] is None and cmd != "refresh":
        print("No suggestions yet: the first daily run of the month makes them (or crm tidy refresh).")
        return 0
    print(f"Suggestions from {s['made_on']}:" if s["archive"] or s["add"] else f"Nothing to tidy ({s['made_on']}).")
    for r in s["archive"]:
        when = f"last in touch {r['last_contact']}" if r.get("last_contact") else "never in touch"
        print(f"  archive? #{r['contact_id']} {r['name']} ({when}{', protected' if r.get('protected') else ''})")
    for r in s["add"]:
        hints = f"; {', '.join(r['hints'])}" if r.get("hints") else ""
        print(f"  add?     {r['handle']} ({r['sent']} sent, {r['received']} received in 3 months{hints})")
    if s["archive"] or s["add"]:
        print("crm tidy archive|keep <id> · crm tidy add <number> \"Name\" · crm tidy not <number>")
    return 0


def _cleanup(conn, kinds: list[str]) -> int:
    from . import cleanup

    rows = {r["key"]: r for r in cleanup.counts(conn)}
    if not kinds:
        for r in rows.values():
            print(f"  {r['key']:<16} {r['count']:>5}  {r['label']}. {r['help']}")
        print("Delete with: crm cleanup <name> [<name> ...]")
        return 0
    unknown = [k for k in kinds if k not in rows]
    if unknown:
        raise manage.UserError(f"No kind {unknown[0]!r}: run crm cleanup to see them")
    total = sum(rows[k]["count"] for k in kinds)
    if total == 0:
        print("Nothing to delete.")
        return 0
    for k in kinds:
        print(f"  {rows[k]['count']:>5}  {rows[k]['label']}")
    if input(f"Delete these {total}? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Cancelled.")
        return 0
    done = cleanup.delete(conn, kinds)
    print("Deleted " + ", ".join(f"{n} {k}" for k, n in done.items()))
    return 0


def _reset(settings, what: str) -> int:
    from . import cleanup

    conn = db.connect(settings)
    try:
        people = conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]
    finally:
        conn.close()
    if what == "contacts":
        print(f"This deletes all {people} contact(s) with their occasions, messages (sent history too), "
              "notes, reminders, family and gift ideas. Holidays, written messages, tags and settings stay.")
    else:
        print(f"This starts over with an empty database: all {people} contact(s), holidays you added, "
              "written messages, tags, settings and history. Phone access goes off and everyone is "
              "logged out.")
    print("A copy of the database is made first (still encrypted).")
    answer = input(f"Type {cleanup.CONFIRM_WORD} to go ahead: ")
    if answer.strip() != cleanup.CONFIRM_WORD:
        print("Cancelled.")
        return 0
    if what == "contacts":
        conn = db.connect(settings)
        try:
            done = cleanup.delete_all_contacts(conn, settings, answer)
        finally:
            conn.close()
        print(f"Deleted {done['contacts']} contact(s). The copy from before: {done['backup']}")
    else:
        done = cleanup.factory_reset(settings, answer)
        print(f"Started over with an empty database. The old one: {done['backup']}")
        print("Restart the web app (make restart) and log in again (crm open).")
    return 0


def _demo(settings, today: date, *, open_browser: bool = True) -> int:
    from . import demo, sessions
    from .api import HOST, WEB_DIST, create_app

    conn = db.connect(settings)
    try:
        demo.seed(conn, settings, today)
        url = sessions.link_url(conn, f"http://{HOST}:{demo.PORT}", "/")
    finally:
        conn.close()
    print(f"Demo: http://{HOST}:{demo.PORT}/app/ (made-up people in {settings.home}; nothing is sent)")
    if not (WEB_DIST / "index.html").exists():
        print("  The web app isn't built yet: cd web && npm install && npm run build")
    print("Ctrl-C stops it. crm demo --reset starts over; crm --demo <command> works on the same data.")
    if open_browser:
        import threading
        threading.Timer(1.0, _browse, args=(url,)).start()
    import uvicorn

    from .api import api_token
    uvicorn.run(create_app(settings, api_token(settings), port=demo.PORT), host=HOST, port=demo.PORT,
                log_level="warning")
    return 0


def _browse(url: str) -> None:
    """Open a URL in the default browser (tests replace this)."""
    import webbrowser

    webbrowser.open(url)


def _open_app(settings, page: str) -> int:
    from . import menubar, sessions

    if not menubar.server_running():
        print("The web app isn't running: start it with make restart (in the project folder) or from "
              "the menu bar icon, then run crm open again.", file=sys.stderr)
        return 1
    page = "/" + page.strip().strip("/")
    conn = db.connect(settings)
    try:
        url = sessions.link_url(conn, f"http://{menubar.HOST}:{menubar.PORT}", page)
    finally:
        conn.close()
    _browse(url)
    print(f"Opened {menubar.APP_URL}{page} (logged in)")
    return 0


def _menubar() -> int:
    if sys.platform != "darwin":
        print("The menu bar icon is for macOS.", file=sys.stderr)
        return 1
    try:
        from . import menubar_app
    except ImportError:
        print("The menu bar icon needs rumps: uv pip install -e '.[menubar]' (then make menubar "
              "to start it at login).", file=sys.stderr)
        return 1
    from . import menubar
    lock = menubar.claim(config.load().home)
    if lock is None:
        print("The menu bar icon is already running (✉ in the menu bar).")
        return 0          # not an error: launchd doesn't start it again
    try:
        menubar_app.run()
    finally:
        os.close(lock)
    return 0


def _zone_arg(text: str | None) -> str | None:
    """--timezone: a zone name or a city (zones.resolve); None when it wasn't given."""
    if text is None:
        return None
    zone, city = zones.resolve(text)
    if city:
        print(f"{city}: {zone}")
    return zone


def _read_file(path: str) -> bytes:
    p = Path(path).expanduser()
    if not p.is_file():
        raise manage.UserError(f"No file {path!r}")
    if p.stat().st_size > media.LARGEST:
        raise manage.UserError(f"{p.name} is too big: the most is {media.LARGEST // media.MB} MB (a video)")
    return p.read_bytes()


def _text_me(settings, message: str) -> bool:
    """Text yourself (CRM_MY_HANDLE), unless sending is paused. True if it went."""
    if not settings.my_handle or settings.paused:
        return False
    try:
        sender.send("person", settings.my_handle, message, dry_run=settings.dry_run)
        return True
    except Exception as exc:
        print(f"text to you failed: {exc}", file=sys.stderr)
        return False


# Each check keeps the Mac awake a little past the next one (every 5 minutes), so a
# holiday's spread-out sends finish even if the Mac was only woken for the start.
AWAKE_FOR = timedelta(minutes=6)


def _stay_awake(report) -> None:
    """While a holiday's spread-out sends are under way (report.awake_until), keep the Mac
    from sleeping until the next check, or until the last one is due if that's sooner.
    caffeinate -i: the display may still sleep. Nothing to do on a Mac without caffeinate."""
    if not report.awake_until or not shutil.which("caffeinate"):
        return
    left = report.awake_until - datetime.now().astimezone() + timedelta(minutes=1)
    seconds = int(min(left, AWAKE_FOR).total_seconds())
    if seconds > 0:
        import subprocess
        subprocess.Popen(["caffeinate", "-i", "-t", str(seconds)], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _finish_photos(conn, settings, today, ids=None):
    """Photos Messages has confirmed since: send their texts now. ids: already settled
    (the daily run's verify did it); else settle here. Nothing if chat.db can't be read."""
    if ids is None:
        try:
            ids = chatdb.settle_photos(conn, settings)["photo_sent_ids"]
        except Exception as exc:
            print(f"photo check skipped: {exc}", file=sys.stderr)
            ids = []
    return service.finish_photo_sends(conn, settings, ids, today)


def _send_local(conn, settings, today) -> int:
    """Between daily runs (the 5-minute check): send what's come due since: messages to
    people with a time zone whose time has come there, and spread-out messages whose
    minute has come. Prints (to daily.log) only when something happened."""
    report = _finish_photos(conn, settings, today).plus(
        service.send_all_due(conn, settings, today, only_local=True))
    _stay_awake(report)
    nudged, confirmed = _nudge(conn, settings, today, read_whatsapp=True)
    if report.sent or report.failed or report.unknown or nudged or confirmed:
        mode = "dry run" if settings.dry_run else "live"
        print(f"=== scheduled send {datetime.now():%Y-%m-%d %H:%M} ({mode}) ===")
        print(report.summary(settings.dry_run))
        _print_nudges(nudged, confirmed)
    return 1 if (report.failed or report.unknown) else 0


def _nudge(conn, settings, today, *, read_whatsapp: bool = False) -> tuple[list[int], list[str]]:
    """WhatsApp nudges (nudges.py): mark sent what WhatsApp shows you sent since a nudge
    (read_whatsapp: read this month's WhatsApp counts first, only while some are waiting),
    then text you the nudges due now. Never stops the rest."""
    confirmed = []
    try:
        if read_whatsapp and nudges.waiting(conn):
            if problem := whatsapp.sync_quietly(conn, settings, today, months=1):
                print(problem, file=sys.stderr)
        confirmed = nudges.confirm(conn)
        nudged = nudges.send_due(conn, settings, datetime.now().astimezone(), lambda m: _text_me(settings, m))
    except Exception as exc:
        print(f"WhatsApp nudges skipped: {exc}", file=sys.stderr)
        nudged = []
    return nudged, confirmed


def _print_nudges(nudged, confirmed) -> None:
    if nudged:
        print(f"Texted you to send on WhatsApp: {' '.join(f'#{i}' for i in nudged)}")
    if confirmed:
        print(f"Sent on WhatsApp (seen in WhatsApp): {', '.join(confirmed)}")


def _run_daily(conn, settings, today) -> int:
    try:
        trim_log(settings.home / "daily.log")
    except OSError as exc:
        print(f"couldn't tidy daily.log: {exc}", file=sys.stderr)
    # Each run starts with a dated line so ~/.personal-crm/daily.log shows when it ran.
    mode = "dry run" if settings.dry_run else "live"
    paused = ", paused" if settings.paused else ""
    print(f"=== run-daily {datetime.now():%Y-%m-%d %H:%M} ({mode}{paused}) ===", flush=True)
    try:
        chatdb.sync_stats(conn, settings)
        chatdb.sync_activity(conn, settings, today)
        chatdb.sync_patterns(conn, settings, today)
        checked = chatdb.verify_outbox(conn, settings)
    except Exception as exc:  # non-fatal: no Full Disk Access, not on a Mac, etc.
        print(f"chat.db sync/verify skipped: {exc}", file=sys.stderr)
        checked = None
    if problem := whatsapp.sync_quietly(conn, settings, today):  # on its own: never stops the rest
        print(problem, file=sys.stderr)
    if problem := calls.sync_quietly(conn, settings, today):
        print(problem, file=sys.stderr)
    reply_results = []
    if settings.my_handle:  # act on overnight replies before planning and sending
        try:
            reply_results = replies.check(conn, settings, today=today)
        except Exception as exc:
            print(f"replies skipped: {exc}", file=sys.stderr)
    new_ids = service.plan_drafts(conn, settings, today)
    try:
        from . import cleanup
        days = int(prefs.load(conn)["erase_skipped_days"])
        if erased := cleanup.erase_old_skipped(conn, days, today):
            print(f"Erased {erased} skipped message(s) more than {days} days old (setting: erase_skipped_days)")
    except Exception as exc:
        print(f"erasing old skipped messages skipped: {exc}", file=sys.stderr)
    try:
        media.prune(settings, conn)       # photos of deleted messages, stale staged copies
    except Exception as exc:
        print(f"photo clean-up skipped: {exc}", file=sys.stderr)
    report = _finish_photos(conn, settings, today, (checked or {}).get("photo_sent_ids", [])).plus(
        service.send_all_due(conn, settings, today))
    _stay_awake(report)
    _print_nudges(*_nudge(conn, settings, today))   # WhatsApp was read above

    warnings = list(manage.holiday_warnings(conn, today))
    if problem := drafts.llm_problem(settings):
        warnings.append(problem)
    if report.failed or (checked and checked["failed"]):
        warnings.append("Some messages failed: run `crm outbox --status failed`.")
    unknown = conn.execute("SELECT COUNT(*) FROM outbox WHERE status = 'unknown'").fetchone()[0]
    if unknown:
        warnings.append(f"{unknown} message(s) may or may not have sent: check Messages, then "
                     "`crm resolve <id> sent|failed` (see `crm outbox --status unknown`).")
    if report.paused:
        warnings.append(f"Sending is paused (CRM_PAUSE=1): {report.deferred} due message(s) waiting.")
    elif report.deferred:
        warnings.append(f"{report.deferred} message(s) over the send cap will go out next run.")

    texted = bool(settings.my_handle) and not settings.paused
    tidy_text = ""
    if tidy.due_this_month(conn, today):      # the first daily run of a month
        try:
            made = tidy.refresh(conn, settings, today)
            tidy.mark_ran(conn, today)
            tidy_text = tidy.digest(conn, reply=texted)
            if made["problem"]:
                warnings.append(f"Tidy-up: {made['problem']}.")
        except Exception as exc:
            print(f"tidy-up skipped: {exc}", file=sys.stderr)
    on_today = today_mod.occasions(conn, today)
    today_text = "\n".join(["Today:", *(today_mod.line(o) for o in on_today)]) if on_today else ""
    keep_up = "\n\n".join(filter(None, [today_text, onetap.digest(conn, today, reply=texted), tidy_text,
                                        reminders.digest(conn, today, reply=texted),
                                        family.digest(conn, today), gifts.digest(conn, today)]))
    done = ("From your replies: " + "; ".join(reply_results)) if reply_results else ""
    message = "\n".join(filter(None, [done, service.digest(conn, new_ids, reply=texted),
                                       keep_up and "\n" + keep_up if new_ids else keep_up, *warnings]))
    if message.strip():
        print(message)
        if texted:   # the phone-friendly version (textdigest.py): spaced out, your date format
            phone = textdigest.compose(conn, today, new_ids, reply_results=reply_results,
                                       warnings=warnings, with_tidy=bool(tidy_text))
            if phone and _text_me(settings, phone):
                # today's waiting drafts are shown too, so "y #" can approve them
                waiting = [o["outbox_id"] for o in on_today if o.get("plan") == "waiting"]
                replies.record_digest(conn, settings.my_handle, list(dict.fromkeys([*new_ids, *waiting])))
    print(report.summary(settings.dry_run))
    return 1 if (report.failed or report.unknown) else 0


if __name__ == "__main__":
    raise SystemExit(main())
