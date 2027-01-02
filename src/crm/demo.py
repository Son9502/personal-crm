"""Demo mode: the whole app on made-up people, safe to show and to try things in.

`crm demo` serves the web app at http://127.0.0.1:8767 (next to the real one on 8765)
and opens it logged in. `crm --demo <command>` runs any command against the same data.

It never touches your real setup:
- its own folder (~/.personal-crm-demo, or CRM_DEMO_HOME) with a plain, unencrypted
  database of made-up people: no Keychain item is read or made
- its own API token, kept in that folder (not your Keychain token)
- always dry run: nothing is ever sent, and the digest isn't texted to anyone
- never reads Messages, WhatsApp, call history or the Contacts app, and never runs
  Tailscale (the counts you see are made up too)

`crm demo --reset` starts it over with fresh made-up people.
"""

from __future__ import annotations

import os
import secrets
import shutil
from datetime import date, timedelta
from pathlib import Path

PORT = 8767
_HOME_ENV = "CRM_DEMO_HOME"


def home() -> Path:
    return Path(os.environ.get(_HOME_ENV) or Path.home() / ".personal-crm-demo").expanduser()


def active() -> bool:
    return os.environ.get("CRM_DEMO") == "1"


def refuse(what: str) -> None:
    """Called before anything that would reach the real world."""
    from .errors import UserError
    if active():
        raise UserError(f"Demo mode doesn't {what}: it only uses made-up data")


def use_environment(reset: bool = False) -> Path:
    """Point everything at the demo folder. Call before config.load()."""
    where = home()
    if reset and where.exists():
        shutil.rmtree(where)
    where.mkdir(parents=True, exist_ok=True)
    os.chmod(where, 0o700)
    token_file = where / "demo-token"
    if not token_file.exists():
        token_file.write_text(secrets.token_urlsafe(24))
        os.chmod(token_file, 0o600)
    for name in ("CRM_MY_HANDLE", "CRM_OLLAMA_MODEL", "CRM_OLLAMA_URL", "CRM_OLLAMA_ALLOW_REMOTE",
                 "CRM_TAILSCALE", "CRM_PAUSE", "CRM_WHATSAPP_DIRS", "CRM_CALL_DB"):
        os.environ.pop(name, None)
    os.environ.update({
        "CRM_DEMO": "1", "CRM_HOME": str(where), "CRM_INSECURE_DEV": "1", "CRM_DRY_RUN": "1",
        "CRM_API_TOKEN": token_file.read_text().strip(),
        "CRM_CHAT_DB": str(where / "no-messages" / "chat.db"),   # doesn't exist: nothing to read
        "CRM_WHATSAPP": "0", "CRM_CALLS": "0",
    })
    return where


# ---------- made-up people ----------

def _md(today: date, days: int) -> str:
    d = today + timedelta(days=days)
    return f"{d.month:02d}-{d.day:02d}"


PEOPLE = [
    # name, handle, birthday (days from today, or None), year, tags, notes
    ("Maya Chen", "+12065550111", 3, 1994, ["close-friends"], "Ran her first marathon this year."),
    ("Jordan Okafor", "+12065550112", 12, 1990, ["coworkers"], "Moved to the platform team."),
    ("Priya Raman", "+12065550113", 25, None, ["close-friends"], "Loves bouldering and sci-fi."),
    ("Sam Rivera", "+12065550114", 47, 1988, ["family"], "Cousin; lives in Austin."),
    ("Alex Kim", "+12065550115", 80, 1996, ["college"], "Roommate sophomore year."),
    ("Grace Liu", "+12065550116", 130, 1962, ["family"], "Mom."),
    ("Diego Alvarez", "+12065550117", 200, None, ["coworkers"], None),
    ("Noor Haddad", "+447700900118", 2, 1993, ["college"], "Lives in London now."),
    ("Ben Carter", "ben@example.com", None, None, ["college"], None),
    ("Tomi Adeyemi", "+2348035550119", 6, 1995, ["close-friends"], "Prefers WhatsApp."),
    ("Ellis Park", "+12065550120", None, None, [], "Met at a conference in 2022."),
    ("Rosa Martinez", "+12065550121", 300, 1985, ["coworkers"], None),
    ("Kofi Mensah", "+12065550122", None, None, [], "Old neighbour. Texts every holiday, and only then."),
]


def seed(conn, settings, today: date) -> None:
    """Fill an empty demo database: people, dates, tags, notes, reminders, family, gift
    ideas, connections, events and circles, made-up activity counts, a few messages in each
    state, and the first drafts."""
    from . import connections, events, family, gifts, manage, notes, onetap, reminders, service, tags, tidy

    if conn.execute("SELECT 1 FROM contacts").fetchone():
        return
    ids = {}
    for name, handle, bday, year, tag_names, note in PEOPLE:
        cid = manage.add_contact(conn, name, handle, notes=note)
        ids[name] = cid
        if bday is not None:
            manage.add_occasion(conn, cid, "birthday", (f"{year}-" if year else "") + _md(today, bday))
        for t in tag_names:
            tags.tag_contacts(conn, t, [cid])
    conn.execute("UPDATE contacts SET created_at = datetime('now', '-2 years')")
    manage.edit_contact(conn, ids["Noor Haddad"], timezone="Europe/London")
    manage.edit_contact(conn, ids["Tomi Adeyemi"], timezone="Africa/Lagos", send_via="whatsapp")
    manage.add_occasion(conn, ids["Sam Rivera"], "anniversary", f"2019-{_md(today, 20)}")
    tags.assign(conn, "Christmas", ["family", "close-friends"])
    tags.assign(conn, "New Year", ["close-friends"])
    tags.set_protected(conn, "family", True)
    reminders.set_tag_every(conn, "close-friends", 21)
    reminders.set_tag_every(conn, "family", 30)

    family.add(conn, ids["Sam Rivera"], "wife", name="Ana", birthday=f"1989-{_md(today, 9)}")
    family.add(conn, ids["Sam Rivera"], "son", name="Leo", birthday=f"2021-{_md(today, 33)}")
    gifts.add(conn, ids["Maya Chen"], "a running vest")
    gifts.add(conn, ids["Maya Chen"], "the new Murakami")
    notes.add_note(conn, ids["Jordan Okafor"], "Started on the platform team", today - timedelta(days=20))
    notes.add_touch(conn, ids["Grace Liu"], today, "call", day=today - timedelta(days=4))
    reminders.add(conn, ids["Priya Raman"], "Ask how the climbing trip went", today + timedelta(days=2), today)
    reminders.add(conn, ids["Alex Kim"], "Send the photos from the reunion", today + timedelta(days=8), today)

    # who knows whom, two events and two circles, so Connections has something to draw
    for a, b, kind in (("Grace Liu", "Sam Rivera", "family"), ("Maya Chen", "Priya Raman", "close"),
                       ("Maya Chen", "Tomi Adeyemi", "friends"), ("Alex Kim", "Noor Haddad", "friends"),
                       ("Jordan Okafor", "Diego Alvarez", "work"), ("Diego Alvarez", "Rosa Martinez", "work")):
        connections.link(conn, ids[a], ids[b], kind)
    connections.set_met_through(conn, ids["Priya Raman"], ids["Maya Chen"], note="her birthday, 2019")
    connections.set_met_through(conn, ids["Ben Carter"], ids["Alex Kim"])
    connections.set_how_met(conn, ids["Alex Kim"], today, place="UW", on="2014-09",
                            note="next-door rooms in the dorms, then roommates")
    offsite = events.add(conn, "Team offsite", (today - timedelta(days=40)).isoformat(), today,
                         place="Cabin on the lake", labels=["Work"],
                         people=[ids["Jordan Okafor"], ids["Diego Alvarez"], ids["Rosa Martinez"]])
    events.add_people(conn, offsite, [ids["Ellis Park"]], met=True)
    events.add(conn, "Book club dinner", (today + timedelta(days=5)).isoformat(), today, place="Ramen place",
               starts_at="7pm", labels=["Friends", "Dinner"],
               people=[ids["Maya Chen"], ids["Priya Raman"], ids["Tomi Adeyemi"]])
    connections.new_circle(conn, "Book club", [ids["Maya Chen"], ids["Priya Raman"], ids["Tomi Adeyemi"]])
    connections.new_circle(conn, "Uni friends", [ids["Alex Kim"], ids["Noor Haddad"], ids["Ben Carter"]])

    _activity(conn, ids, today)

    # messages in each state
    sent = service.write_message(conn, ids["Alex Kim"], "Congrats on the new job!",
                                 today - timedelta(days=10), today - timedelta(days=12), "New job")
    conn.execute("UPDATE outbox SET status = 'sent', sent_at = datetime('now', '-10 days') WHERE id = ?", (sent,))
    later = service.write_message(conn, ids["Diego Alvarez"], "Good luck with the launch tomorrow!",
                                  today + timedelta(days=1), today, "Launch")
    service.set_status(conn, later, "approved")
    wa = service.write_message(conn, ids["Tomi Adeyemi"], "Hey Tomi! Coffee this weekend?", today, today, "Catch-up")
    service.set_status(conn, wa, "approved")
    conn.commit()
    service.plan_drafts(conn, settings, today)
    tidy.refresh(conn, settings, today)
    tidy.mark_ran(conn, today)
    # the demo never reads Messages, so its "add?" suggestions are made up too
    import json
    for handle, detail in (("+12065550177", {"sent": 14, "received": 12, "rising": False,
                                             "hints": ["messages on Thanksgiving"]}),
                           ("riley@example.com", {"sent": 5, "received": 6, "rising": True, "hints": []})):
        conn.execute("INSERT INTO tidy_suggestions (kind, key, detail, made_on) VALUES ('add', ?, ?, ?)",
                     (handle, json.dumps(detail), today.isoformat()))
    conn.commit()
    _ = onetap  # (the WhatsApp message above shows under Drafts → WhatsApp)


def _activity(conn, ids: dict[str, int], today: date) -> None:
    """Made-up message counts per day, so the reports, charts and rhythms have something."""
    import random
    rng = random.Random(7)
    plan = {   # name: (days between conversations, messages per conversation, days since last)
        "Maya Chen": (4, 12, 2), "Jordan Okafor": (9, 6, 5), "Priya Raman": (14, 8, 30),
        "Sam Rivera": (20, 5, 12), "Alex Kim": (30, 4, 10), "Grace Liu": (6, 7, 4),
        "Diego Alvarez": (12, 3, 40), "Noor Haddad": (18, 9, 26), "Tomi Adeyemi": (7, 10, 3),
        "Rosa Martinez": (40, 3, 95),
    }
    yearly: dict[str, int] = {}
    for name, (every, size, last) in plan.items():
        cid = ids[name]
        day = today - timedelta(days=last)
        start = today - timedelta(days=365)
        rows = []
        while day >= start:
            sent = rng.randint(1, size)
            got = rng.randint(1, size)
            rows.append((cid, day.isoformat(), sent, got))
            day -= timedelta(days=max(1, every + rng.randint(-2, 3)))
        conn.executemany("INSERT INTO contact_activity_days (contact_id, day, sent, received) VALUES (?, ?, ?, ?)",
                         rows)
        months: dict[str, list[int]] = {}
        for _, d, s, r in rows:
            m = months.setdefault(d[:7], [0, 0])
            m[0] += s
            m[1] += r
        conn.executemany("INSERT INTO contact_activity (contact_id, month, sent, received) VALUES (?, ?, ?, ?)",
                         [(cid, m, s, r) for m, (s, r) in months.items()])
        yearly[name] = sum(s + r for _, _, s, r in rows)
        latest = rows[0][1] + " 18:30:00"
        conn.execute("""INSERT INTO contact_stats (contact_id, last_sent_at, last_received_at, service)
                        VALUES (?, ?, ?, 'imessage')""", (cid, latest, latest))
    # this year's counts per service, for "auto: iMessage (x of y)": mostly iMessage, Mom some SMS
    for name, total in yearly.items():
        sms = 10 if name == "Grace Liu" else 0
        conn.execute("UPDATE contact_stats SET imessage_year = ?, sms_year = ? WHERE contact_id = ?",
                     (total - sms, sms, ids[name]))
    _whatsapp(conn, ids["Noor Haddad"], today, rng)
    _holidays_only(conn, ids["Kofi Mensah"], today)
    # someone you haven't talked to in years, for the tidy-up
    conn.execute("INSERT INTO contact_stats (contact_id, last_sent_at, service) "
                 "VALUES (?, '2023-03-02 10:00:00', 'sms')", (ids["Ellis Park"],))


def _whatsapp(conn, cid: int, today: date, rng) -> None:
    """Noor (in London) talks to you mostly on WhatsApp: more there than in Messages, so the
    app suggests sending to her on WhatsApp."""
    rows, day = [], today - timedelta(days=1)
    while day >= today - timedelta(days=365):
        rows.append((cid, day.isoformat(), rng.randint(3, 12), rng.randint(3, 12)))
        day -= timedelta(days=rng.randint(2, 5))
    conn.executemany("INSERT INTO whatsapp_activity_days (contact_id, day, sent, received) VALUES (?, ?, ?, ?)", rows)
    months: dict[str, list[int]] = {}
    for _, d, s, r in rows:
        m = months.setdefault(d[:7], [0, 0])
        m[0] += s
        m[1] += r
    conn.executemany("INSERT INTO whatsapp_activity (contact_id, month, sent, received) VALUES (?, ?, ?, ?)",
                     [(cid, m, s, r) for m, (s, r) in months.items()])
    last = rows[0][1] + " 21:10:00"
    conn.execute("INSERT INTO whatsapp_stats (contact_id, last_sent_at, last_received_at) VALUES (?, ?, ?)",
                 (cid, last, last))


def _holidays_only(conn, cid: int, today: date) -> None:
    """Kofi: a few messages on the last three holidays that are over 3 months back, and
    nothing in between, so Reach out flags him as holiday-only (due, unless a holiday is
    under 2 weeks away)."""
    from . import holidays
    days = sorted({d for h in holidays.load(conn) for y in (today.year - 1, today.year)
                   if (d := h.on(y)) and today - timedelta(days=365) < d <= today - timedelta(days=90)},
                  reverse=True)
    picked: list[date] = []
    for d in days:                       # a week apart, so it reads as three holidays
        if all(abs((p - d).days) >= 7 for p in picked):
            picked.append(d)
        if len(picked) == 3:
            break
    conn.executemany("INSERT INTO contact_activity_days (contact_id, day, sent, received) VALUES (?, ?, 2, 3)",
                     [(cid, d.isoformat()) for d in picked])
    months: dict[str, int] = {}
    for d in picked:
        months[d.isoformat()[:7]] = months.get(d.isoformat()[:7], 0) + 1
    conn.executemany("INSERT INTO contact_activity (contact_id, month, sent, received) VALUES (?, ?, ?, ?)",
                     [(cid, m, 2 * n, 3 * n) for m, n in months.items()])
    last = picked[0].isoformat() + " 10:00:00"
    conn.execute("""INSERT INTO contact_stats (contact_id, last_sent_at, last_received_at, service,
                    imessage_year, sms_year) VALUES (?, ?, ?, 'imessage', ?, 0)""",
                 (cid, last, last, 5 * len(picked)))
