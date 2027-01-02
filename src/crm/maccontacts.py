"""Read people straight from the Contacts app on this Mac, for the same import as a vCard
file (vcard.py): preview first, nothing added until you confirm, gaps filled, nothing
overwritten.

Asks Contacts (over Apple events, so macOS asks you once to allow it) for only these
fields: name, first and last name, nickname, whether the card is a company, phone numbers,
emails, birthday, other dates (for anniversaries) and which groups each person is in.
Never notes, addresses or anything else. What comes back is turned into vCard text, so it
goes through the same checks as a file, and is never saved.

Photos are separate and only when asked (read_photos, for photos.from_contacts): each
card's picture with its phone numbers and emails, to match it to your contacts. Contacts
can't hand over every picture in one Apple event, so it's asked card by card (about 15
seconds for 300 cards). The pictures go to a private temporary folder, deleted after.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time

from .errors import UserError
from .export import _vtext

_run = subprocess.run   # tests replace this (and conftest.py blocks it for every test)
TIMEOUT = 180   # seconds; a few thousand cards take a while the first time Contacts opens

# JavaScript for Automation. Each `people.x()` call fetches that one field for everyone in
# a single Apple event, which is far faster than asking person by person.
_SCRIPT = r"""
function day(d) {
  if (!d) return null;
  const p = (n) => String(n).padStart(2, '0');
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate());
}
function run() {
  const app = Application('Contacts');
  const people = app.people;
  const ids = people.id();
  const names = people.name(), first = people.firstName(), last = people.lastName();
  const nick = people.nickname(), company = people.company(), bday = people.birthDate();
  const phones = people.phones.value(), phoneLabels = people.phones.label();
  const emails = people.emails.value(), emailLabels = people.emails.label();
  const dateValues = people.customDates.value(), dateLabels = people.customDates.label();
  const groupsOf = {};
  const groupNames = app.groups.name(), groupPeople = app.groups.people.id();
  groupNames.forEach((g, i) => groupPeople[i].forEach((id) => (groupsOf[id] = groupsOf[id] || []).push(g)));
  return JSON.stringify(ids.map((id, i) => ({
    name: names[i], first: first[i], last: last[i], nickname: nick[i], company: !!company[i],
    birthday: day(bday[i]),
    phones: phones[i].map((v, j) => [v, phoneLabels[i][j] || '']),
    emails: emails[i].map((v, j) => [v, emailLabels[i][j] || '']),
    dates: dateValues[i].map((v, j) => [dateLabels[i][j] || '', day(v)]),
    groups: groupsOf[id] || [],
  })));
}
"""


def _label(raw: str | None) -> str:
    """Apple's built-in labels look like _$!<Mobile>!$_; custom ones are plain text."""
    m = re.fullmatch(r"_\$!<(.*)>!\$_", raw or "")
    return (m.group(1) if m else raw or "").strip()


def _phone_type(label: str) -> str:
    low = label.lower()
    if any(w in low for w in ("mobile", "iphone", "cell")):
        return "cell"
    return re.sub(r"[^a-z]", "", low) or "voice"     # no label: no name on it either


def to_vcard(people: list[dict]) -> str:
    """What Contacts returned, as vCard 3.0 text for vcard.preview / vcard.apply."""
    out: list[str] = []
    for p in people:
        lines = ["BEGIN:VCARD", "VERSION:3.0",
                 f"N:{_vtext(p.get('last') or '')};{_vtext(p.get('first') or '')};;;",
                 f"FN:{_vtext(p.get('name') or '')}"]
        if p.get("nickname"):
            lines.append(f"NICKNAME:{_vtext(p['nickname'])}")
        if p.get("company"):
            lines.append("X-ABShowAs:COMPANY")
        item = 0          # Apple's item groups: each number's or email's own name rides along
        for value, label in p.get("phones") or []:
            if value:
                item += 1
                lines.append(f"item{item}.TEL;type={_phone_type(_label(label))}:{value}")
                if _label(label):
                    lines.append(f"item{item}.X-ABLabel:{_vtext(_label(label))}")
        for value, label in p.get("emails") or []:
            if value:
                item += 1
                lines.append(f"item{item}.EMAIL;type=INTERNET:{value}")
                if _label(label):
                    lines.append(f"item{item}.X-ABLabel:{_vtext(_label(label))}")
        if p.get("birthday"):
            lines.append(f"BDAY:{p['birthday']}")
        for label, when in p.get("dates") or []:
            if when:
                item += 1
                lines += [f"item{item}.X-ABDATE:{when}", f"item{item}.X-ABLabel:{_vtext(_label(label))}"]
        if p.get("groups"):
            lines.append("CATEGORIES:" + ",".join(_vtext(g) for g in p["groups"]))
        lines.append("END:VCARD")
        out.append("\r\n".join(lines))
    return "\r\n".join(out) + ("\r\n" if out else "")


def _explain(stderr: str) -> str:
    if "-1743" in stderr or "Not authorized" in stderr:
        return ("macOS didn't allow reading Contacts. In System Settings → Privacy & Security → "
                "Automation, let the app running crm (Terminal, or Python for the web app) "
                "control Contacts, then try again")
    if "-600" in stderr or "isn't running" in stderr:
        return "Contacts didn't start; open the Contacts app once, then try again"
    return f"Contacts didn't answer: {stderr.strip() or 'no reason given'}"


def read(runner=None) -> list[dict]:
    """Everyone in the Contacts app (only the fields above)."""
    from .demo import refuse
    refuse("read the Contacts app")
    if runner is None:
        if sys.platform != "darwin":
            raise UserError("Reading the Contacts app needs a Mac; export a .vcf file instead")
        runner = _run
    try:
        result = runner(["osascript", "-l", "JavaScript", "-e", _SCRIPT],
                        capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise UserError(f"Contacts took longer than {TIMEOUT // 60} minutes; try again, or "
                        "export a .vcf file instead") from None
    except FileNotFoundError:
        raise UserError("osascript isn't available; export a .vcf file instead") from None
    if result.returncode != 0:
        raise UserError(_explain(result.stderr or ""))
    try:
        people = json.loads(result.stdout or "[]")
    except json.JSONDecodeError:
        raise UserError("Contacts sent back something unexpected; export a .vcf file instead") from None
    if not isinstance(people, list):
        raise UserError("Contacts sent back something unexpected; export a .vcf file instead")
    return people


# AppleScript: JavaScript can't read a card's picture. Numbers and emails for everyone in
# one go, then each picture; a file is written outside the Contacts block (Contacts can't
# open files). One line per card with a picture: its number, then numbers and emails
# separated by the unit separator.
_PHOTO_SCRIPT = r"""
on saveImage(img, outPath)
	set fh to open for access (POSIX file outPath) with write permission
	set eof fh to 0
	write img to fh
	close access fh
end saveImage

on run argv
	set outDir to item 1 of argv
	set us to character id 31
	tell application "Contacts"
		set ps to every person
		set allPhones to value of phones of every person
		set allEmails to value of emails of every person
	end tell
	set out to {}
	repeat with i from 1 to count of ps
		set img to missing value
		try
			tell application "Contacts" to set img to image of (item i of ps)
		end try
		if img is not missing value then
			try
				my saveImage(img, outDir & "/" & i & ".img")
				set AppleScript's text item delimiters to us
				set line_ to (i as text) & us & ((item i of allPhones) as text) & us & ((item i of allEmails) as text)
				set AppleScript's text item delimiters to ""
				set end of out to line_
			end try
		end if
	end repeat
	set AppleScript's text item delimiters to linefeed
	set txt to out as text
	set AppleScript's text item delimiters to ""
	return txt
end run
"""


def _start_contacts(runner) -> None:
    """Open Contacts in the background if it isn't running (AppleScript won't start it
    here), and wait for it."""
    try:
        if runner(["pgrep", "-x", "Contacts"], capture_output=True, timeout=5).returncode == 0:
            return
        runner(["open", "-g", "-a", "Contacts"], capture_output=True, timeout=30)
        for _ in range(60):
            time.sleep(0.25)
            if runner(["pgrep", "-x", "Contacts"], capture_output=True, timeout=5).returncode == 0:
                time.sleep(1.5)          # running isn't quite ready to answer
                return
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return                           # the script's own error will say what's wrong


def read_photos(out_dir, runner=None) -> list[dict]:
    """Every card with a picture: [{file: Path, handles: [numbers and emails]}], the
    pictures written to out_dir (which the caller deletes)."""
    from pathlib import Path

    from .demo import refuse
    refuse("read the Contacts app")
    if runner is None:
        if sys.platform != "darwin":
            raise UserError("Reading the Contacts app needs a Mac")
        runner = _run
        _start_contacts(runner)
    try:
        result = runner(["osascript", "-e", _PHOTO_SCRIPT, str(out_dir)],
                        capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise UserError(f"Contacts took longer than {TIMEOUT // 60} minutes; try again") from None
    except FileNotFoundError:
        raise UserError("osascript isn't available") from None
    if result.returncode != 0:
        raise UserError(_explain(result.stderr or ""))
    cards = []
    for line in (result.stdout or "").splitlines():
        parts = line.split("\x1f")
        if not parts[0].strip().isdigit():
            continue
        f = Path(out_dir) / f"{parts[0].strip()}.img"
        if f.is_file():
            cards.append({"file": f, "handles": [h.strip() for h in parts[1:] if h.strip()]})
    return cards


def read_vcard(runner=None) -> tuple[str, int]:
    """Everyone in the Contacts app as vCard text, and how many cards."""
    people = read(runner)
    return to_vcard(people), len(people)
