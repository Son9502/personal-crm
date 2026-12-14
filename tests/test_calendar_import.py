"""Importing events from the Calendar app: a fake stands in for it (conftest.py blocks
the real one). Preview first, attendees matched to contacts, never imported twice."""

import json
import subprocess
from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, events, maccalendar, manage, tidy
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
TODAY = date(2026, 12, 13)

FOUND = [
    {"uid": "AAA", "title": "Jo's  party", "all_day": False, "start": "2026-12-05T19:00", "end": "2026-12-05T23:00",
     "location": "Jo's place", "calendar": "Partiful",
     "attendees": [{"email": "mailto:SAM@example.com", "name": "Sam"},          # by email (any case, mailto:)
                   {"email": "ana.work@example.com", "name": "Ana D"},          # by one of her other emails
                   {"email": "stranger@example.com", "name": "Someone Else"},   # not a contact
                   {"email": "me@example.com", "name": "Me"}]},                 # you: left out
    {"uid": "BBB", "title": "", "all_day": True, "start": "2026-12-20", "end": "2026-12-21",
     "location": None, "calendar": "Home",
     "attendees": [{"email": None, "name": "kim  park"},                          # by the only one with that name
                   {"email": None, "name": "Lee Wu"}]},                         # two Lee Wus: not matched
    {"uid": "CCC", "title": "Overnight trip", "all_day": False, "start": "2026-12-10T20:00",
     "end": "2026-12-11T09:00", "location": "  Lake   house ", "calendar": "Home", "attendees": []},
]


class Fake:
    def __init__(self, out="", code=0, err=""):
        self.out, self.code, self.err, self.calls = out, code, err, []

    def __call__(self, cmd, **kwargs):
        self.calls.append(cmd)
        return subprocess.CompletedProcess(cmd, self.code, self.out, self.err)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _people(conn):
    sam = manage.add_contact(conn, "Sam Lee", "sam@example.com")
    ana = manage.add_contact(conn, "Ana Diaz", "+12065550102", other_handles=["ana.work@example.com"])
    kim = manage.add_contact(conn, "Kim Park", "+12065550103")
    manage.add_contact(conn, "Lee Wu", "+12065550104")
    manage.add_contact(conn, "Lee Wu", "+12065550105")
    me = manage.add_contact(conn, "Me", "me@example.com")
    manage.set_me(conn, me)
    return sam, ana, kim


# ---------- reading Calendar ----------

def test_read_asks_for_the_days(env):
    fake = Fake(json.dumps(FOUND))
    assert maccalendar.read(date(2026, 12, 1), date(2026, 12, 31), runner=fake) == FOUND
    cmd = fake.calls[0]
    assert cmd[:3] == ["osascript", "-l", "JavaScript"] and cmd[-2:] == ["2026-12-01", "2026-12-31"]
    script = cmd[4]
    assert "description" not in script and "notes" not in script.lower()   # never the event's notes


def test_read_errors(env):
    day = date(2026, 12, 1)
    with pytest.raises(UserError, match="Automation"):
        maccalendar.read(day, day, runner=Fake(code=1, err="Not authorized to send Apple events (-1743)"))
    with pytest.raises(UserError, match="open the Calendar app"):
        maccalendar.read(day, day, runner=Fake(code=1, err="Application isn't running. (-600)"))
    with pytest.raises(UserError, match="didn't answer: boom"):
        maccalendar.read(day, day, runner=Fake(code=1, err="boom"))
    with pytest.raises(UserError, match="unexpected"):
        maccalendar.read(day, day, runner=Fake("not json"))
    with pytest.raises(UserError, match="unexpected"):
        maccalendar.read(day, day, runner=Fake('{"a": 1}'))
    with pytest.raises(UserError, match="end is before"):
        maccalendar.read(day, date(2026, 11, 1), runner=Fake("[]"))
    with pytest.raises(UserError, match="at most 366"):
        maccalendar.read(date(2026, 1, 1), date(2027, 6, 1), runner=Fake("[]"))

    def slow(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, 1)
    with pytest.raises(UserError, match="longer than"):
        maccalendar.read(day, day, runner=slow)


def test_demo_mode_never_reads_calendar(env, monkeypatch):
    from crm import demo
    monkeypatch.setattr(demo, "active", lambda: True)
    fake = Fake("[]")
    with pytest.raises(UserError, match="Demo mode"):
        maccalendar.read(date(2026, 12, 1), date(2026, 12, 2), runner=fake)
    assert fake.calls == []


def test_tests_never_reach_the_real_calendar(env):
    with pytest.raises((RuntimeError, UserError)):
        maccalendar.read(date(2026, 12, 1), date(2026, 12, 2))


# ---------- preview and import ----------

def test_preview(env):
    _, conn = env
    sam, ana, kim = _people(conn)
    items = maccalendar.preview(conn, FOUND)
    assert [x["key"] for x in items] == ["AAA@2026-12-05", "CCC@2026-12-10", "BBB@2026-12-20"]   # soonest first
    party, trip, home = items
    assert (party["title"], party["starts_at"], party["ends_at"], party["place"], party["calendar"]) == \
        ("Jo's party", "19:00", "23:00", "Jo's place", "Partiful")
    assert [(p["id"], p["name"], p["how"]) for p in party["people"]] == \
        [(sam, "Sam Lee", "email"), (ana, "Ana Diaz", "email")]
    assert party["others"] == 1 and party["other_names"] == ["Someone Else"] and party["event_id"] is None
    assert (trip["starts_at"], trip["ends_at"], trip["place"]) == ("20:00", None, "Lake house")   # ends another day
    assert (home["title"], home["all_day"], home["starts_at"]) == ("(no title)", True, None)
    assert [(p["id"], p["how"]) for p in home["people"]] == [(kim, "name")] and home["others"] == 1


def test_archived_and_groups_are_not_matched(env):
    _, conn = env
    sam, *_ = _people(conn)
    manage.add_contact(conn, "Sam's group", "group@example.com", kind="group")
    tidy.archive(conn, sam)
    party = maccalendar.preview(conn, FOUND)[0]
    assert [p["name"] for p in party["people"]] == ["Ana Diaz"] and party["others"] == 2


def test_import_once(env):
    _, conn = env
    sam, ana, kim = _people(conn)
    items = maccalendar.preview(conn, FOUND)
    r = maccalendar.import_items(conn, items, TODAY)
    assert len(r["added"]) == 3 and r["skipped"] == 0
    e = events.get(conn, r["added"][0], TODAY)
    assert (e["name"], e["day"], e["starts_at"], e["ends_at"], e["place"], e["calendar_uid"]) == \
        ("Jo's party", "2026-12-05", "19:00", "23:00", "Jo's place", "AAA@2026-12-05")
    assert [p["id"] for p in e["people"]] == [ana, sam] and not any(p["met"] for p in e["people"])
    assert events.get(conn, r["added"][2])["starts_at"] is None                        # all day
    again = maccalendar.preview(conn, FOUND)
    assert [x["event_id"] for x in again] == r["added"]                                # marked as in
    assert maccalendar.import_items(conn, again, TODAY) == {"added": [], "skipped": 3, "by_key": {}}  # never twice
    assert r["by_key"] == {"AAA@2026-12-05": r["added"][0], "CCC@2026-12-10": r["added"][1],
                           "BBB@2026-12-20": r["added"][2]}
    repeat = dict(FOUND[2], start="2026-12-17T20:00", end="2026-12-18T09:00")          # the same event, another week
    assert maccalendar.preview(conn, [repeat])[0]["event_id"] is None


def test_import_checks(env):
    _, conn = env
    sam, *_ = _people(conn)
    me = manage.me_id(conn)
    group = manage.add_contact(conn, "Book club", "chat123", kind="group")
    with pytest.raises(UserError, match="Calendar preview"):
        maccalendar.import_items(conn, [{"title": "x", "day": "2026-12-01"}], TODAY)
    r = maccalendar.import_items(conn, [{"key": "ZZZ@2026-12-01", "title": "Brunch", "day": "2026-12-01",
                                         "people": [sam, me, group, 999]}], TODAY)
    assert [p["id"] for p in events.get(conn, r["added"][0])["people"]] == [sam]       # not you, a group or nobody
    with pytest.raises(UserError, match="without its id"):
        maccalendar.preview(conn, [{"title": "x", "start": "2026-12-01"}])


# ---------- API and CLI ----------

def test_api(env, monkeypatch):
    settings, conn = env
    sam, ana, kim = _people(conn)
    monkeypatch.setattr(maccalendar, "_run", Fake(json.dumps(FOUND)))
    monkeypatch.setattr(maccalendar.sys, "platform", "darwin")
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.post("/events/calendar/preview", json={"start": "2026-12-01", "end": "2026-12-31"}).status_code == 401
    r = client.post("/events/calendar/preview", headers=H, json={"start": "2026-12-01", "end": "2026-12-31"}).json()
    assert r["calendars"] == ["Home", "Partiful"] and len(r["items"]) == 3
    picked = [r["items"][0]]
    out = client.post("/events/calendar/import?today=2026-12-13", headers=H, json={"items": picked}).json()
    assert (out["added"], out["skipped"]) == (1, 0) and list(out["by_key"]) == ["AAA@2026-12-05"]
    assert client.post("/events/calendar/import", headers=H, json={"items": picked}).json()["skipped"] == 1
    assert client.post("/events/calendar/import", headers=H, json={"items": []}).status_code == 422
    bad = client.post("/events/calendar/preview", headers=H, json={"start": "2026-12-31", "end": "2026-12-01"})
    assert bad.status_code == 400


def test_cli(env, monkeypatch, capsys):
    _, conn = env
    _people(conn)
    fake = Fake(json.dumps(FOUND))
    monkeypatch.setattr(maccalendar, "_run", fake)
    monkeypatch.setattr(maccalendar.sys, "platform", "darwin")
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    assert cli.main(["--today", "2026-12-13", "event", "import"]) == 0
    out = capsys.readouterr().out
    assert fake.calls[0][-2:] == ["2026-11-13", "2027-01-12"]                          # 30 days each way
    assert "Calendar, 2026-11-13 to 2027-01-12: 3 event(s), 3 not imported yet" in out
    assert "2026-12-05 19:00 Jo's party at Jo's place  [Partiful]" in out
    assert "with Sam Lee, Ana Diaz + 1 not in contacts" in out and "Nothing imported" in out
    assert cli.main(["--today", "2026-12-13", "event", "import", "--calendar", "partiful", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "1 event(s), 1 not imported yet" in out and "Imported 1 event(s)" in out
    assert cli.main(["--today", "2026-12-13", "event", "import", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "3 event(s), 2 not imported yet" in out and "(in already: #1)" in out and "Imported 2" in out
