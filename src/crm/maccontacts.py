"""Read people straight from the Contacts app on this Mac, for the same import as a vCard
file (vcard.py): preview first, nothing added until you confirm, gaps filled, nothing
overwritten.

Asks Contacts (over Apple events, so macOS asks you once to allow it) for only these
fields: name, first and last name, nickname, whether the card is a company, phone numbers,
emails, birthday, other dates (for anniversaries) and which groups each person is in.
Never notes, addresses, photos or anything else. What comes back is turned into vCard
text, so it goes through the same checks as a file, and is never saved.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys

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
    return re.sub(r"[^a-z]", "", low) or "other"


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
        for value, label in p.get("phones") or []:
            if value:
                lines.append(f"TEL;type={_phone_type(_label(label))}:{value}")
        for value, _ in p.get("emails") or []:
            if value:
                lines.append(f"EMAIL;type=INTERNET:{value}")
        if p.get("birthday"):
            lines.append(f"BDAY:{p['birthday']}")
        for n, (label, when) in enumerate(p.get("dates") or [], start=1):
            if when:
                lines += [f"item{n}.X-ABDATE:{when}", f"item{n}.X-ABLabel:{_vtext(_label(label))}"]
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


def read_vcard(runner=None) -> tuple[str, int]:
    """Everyone in the Contacts app as vCard text, and how many cards."""
    people = read(runner)
    return to_vcard(people), len(people)
