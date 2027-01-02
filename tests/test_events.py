"""Events: a party, a dinner, a wedding, and who you saw or met there. They count as being
in touch, show on the calendar and on each person's timeline, and follow a merge."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import agenda, api, cli, config, db, events, manage, merge, notes, reminders, service, tidy, timeline
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
TODAY = date(2026, 12, 13)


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
    return (manage.add_contact(conn, "Sam Lee", "+12065550101"),
            manage.add_contact(conn, "Ana Diaz", "+12065550102"),
            manage.add_contact(conn, "Kim Park", "+12065550103"))


# ---------- events and who was there ----------

def test_add_show_edit_remove(env):
    _, conn = env
    sam, ana, kim = _people(conn)
    eid = events.add(conn, "  Jo's   party ", "2026-12-05", TODAY, place="Jo's place", notes_text="Fun\nnight",
                     people=[sam, ana, sam], met=[kim])
    e = events.get(conn, eid)
    assert (e["name"], e["day"], e["place"], e["notes"]) == ("Jo's party", "2026-12-05", "Jo's place", "Fun\nnight")
    assert [(p["name"], p["met"]) for p in e["people"]] == [("Ana Diaz", 0), ("Kim Park", 1), ("Sam Lee", 0)]
    events.edit(conn, eid, TODAY, name="Jo's 30th", day="yesterday", place="")
    e = events.get(conn, eid)
    assert (e["name"], e["day"], e["place"]) == ("Jo's 30th", "2026-12-12", None)
    events.remove(conn, eid)
    with pytest.raises(UserError):
        events.get(conn, eid)


def test_validation(env):
    _, conn = env
    sam, *_ = _people(conn)
    group = manage.add_contact(conn, "Book club", "chat123", kind="group")
    with pytest.raises(UserError, match="empty"):
        events.add(conn, "  ", None, TODAY)
    with pytest.raises(UserError, match="Not a date"):
        events.add(conn, "Party", "someday", TODAY)
    with pytest.raises(UserError, match="group chats"):
        events.add(conn, "Party", None, TODAY, people=[group])
    with pytest.raises(UserError, match="No contact"):
        events.add(conn, "Party", None, TODAY, people=[999])
    eid = events.add(conn, "Party", None, TODAY)
    assert events.get(conn, eid)["day"] == TODAY.isoformat()          # today by default
    with pytest.raises(UserError, match="Nothing to change"):
        events.edit(conn, eid, TODAY)
    with pytest.raises(UserError, match="isn't at event"):
        events.set_person(conn, eid, sam, met=True)
    with pytest.raises(UserError, match="No event"):
        events.add_people(conn, 999, [sam])


def test_people_met_and_notes(env):
    _, conn = env
    sam, ana, kim = _people(conn)
    eid = events.add(conn, "Dinner", "2026-12-01", TODAY, people=[sam])
    assert events.add_people(conn, eid, [sam, ana]) == 1                # Sam was already there
    assert events.add_people(conn, eid, [kim], met=True) == 1
    events.set_person(conn, eid, ana, met=True, note="talked about her new job")
    events.set_person(conn, eid, kim, met=False)
    by = {p["id"]: p for p in events.get(conn, eid)["people"]}
    assert (by[ana]["met"], by[ana]["note"], by[kim]["met"]) == (1, "talked about her new job", 0)
    events.set_person(conn, eid, ana, note="")
    assert {p["id"]: p for p in events.get(conn, eid)["people"]}[ana]["note"] is None
    assert events.remove_people(conn, eid, [sam, sam, 999]) == 1
    assert [p["id"] for p in events.get(conn, eid)["people"]] == [ana, kim]


def test_list_and_search(env):
    _, conn = env
    sam, ana, _ = _people(conn)
    old = events.add(conn, "Team dinner", "2026-11-01", TODAY, place="Downtown", people=[sam, ana], met=[ana])
    new = events.add(conn, "Wedding", "2027-06-12", TODAY, notes_text="Bring a gift")
    rows = events.list_events(conn)
    assert [r["id"] for r in rows] == [new, old]                         # newest first
    assert (rows[1]["people"], rows[1]["met"], rows[1]["names"]) == (2, 1, ["Ana Diaz", "Sam Lee"])
    assert (rows[0]["people"], rows[0]["names"]) == (0, [])
    assert [f["name"] for f in rows[1]["faces"]] == ["Ana Diaz", "Sam Lee"] and rows[0]["faces"] == []   # met first
    assert [r["id"] for r in events.list_events(conn, "ana downtown")] == [old]   # a person's name, the place
    assert [r["id"] for r in events.list_events(conn, "GIFT")] == [new]          # notes, any case
    assert events.list_events(conn, "nothing like it") == []


def test_for_contact(env):
    _, conn = env
    sam, ana, _ = _people(conn)
    a = events.add(conn, "Dinner", "2026-11-01", TODAY, people=[sam, ana])
    b = events.add(conn, "Party", "2026-12-01", TODAY, met=[sam])
    rows = events.for_contact(conn, sam)
    assert [(r["id"], r["met"], r["others"]) for r in rows] == [(b, 1, 0), (a, 0, 1)]


# ---------- in touch, calendar, timeline, merge ----------

def test_a_past_event_counts_as_in_touch(env):
    _, conn = env
    sam, ana, _ = _people(conn)
    notes.add_touch(conn, sam, TODAY, "call", "2026-11-01")
    events.add(conn, "Dinner", "2026-12-01", TODAY, people=[sam, ana])
    events.add(conn, "Wedding", "2027-06-12", TODAY, people=[ana])       # still to come: not yet
    assert notes.last_touches(conn) == {sam: "2026-11-01"}                # without today: touches only
    assert notes.last_touches(conn, TODAY) == {sam: "2026-12-01", ana: "2026-12-01"}
    conn.execute("UPDATE contacts SET every_days = 30")
    conn.commit()
    due = {r["id"]: r for r in reminders.due(conn, TODAY, everyone=True)}
    assert not due[sam]["due"] and not due[ana]["due"]                    # seen 12 days ago


def test_on_the_calendar(env):
    _, conn = env
    sam, ana, _ = _people(conn)
    eid = events.add(conn, "Dinner", "2026-12-05", TODAY, place="Downtown", people=[sam, ana], labels=["Work"])
    events.add(conn, "Later", "2027-02-01", TODAY)
    found = [e for e in agenda.events(conn, date(2026, 12, 1), date(2026, 12, 31), TODAY) if e["kind"] == "event"]
    assert found == [{"day": "2026-12-05", "kind": "event", "title": "Dinner", "event_id": eid,
                      "people": 2, "detail": "Downtown", "time": None, "ends": None, "labels": ["Work"]}]
    assert agenda.describe(found[0]) == f"Dinner at Downtown (event #{eid}, 2 people)"


def test_on_the_timeline(env):
    _, conn = env
    sam, ana, _ = _people(conn)
    eid = events.add(conn, "Dinner", "2026-12-05", TODAY, place="Downtown", people=[sam], met=[ana])
    events.set_person(conn, eid, sam, note="new job")
    sams = timeline.build(conn, sam, TODAY, ["event"])["items"]
    anas = timeline.build(conn, ana, TODAY, ["event"])["items"]
    assert [(x["title"], x["body"], x["met"]) for x in sams] == [("At Dinner", "new job", False)]
    assert [(x["title"], x["body"], x["met"]) for x in anas] == [("Met at Dinner", "Downtown", True)]


def test_merge_moves_events(env):
    _, conn = env
    sam, ana, _ = _people(conn)
    dup = manage.add_contact(conn, "Sam L", "+12065550109")
    both = events.add(conn, "Dinner", "2026-12-01", TODAY, people=[sam], met=[dup])
    only = events.add(conn, "Party", "2026-12-02", TODAY, people=[dup, ana])
    plan = merge.plan(conn, sam, dup)
    assert any("2 event(s)" in m for m in plan["moves"])
    merge.merge(conn, sam, dup)
    assert [(p["id"], p["met"]) for p in events.get(conn, both)["people"]] == [(sam, 1)]   # met wins
    assert sorted(p["id"] for p in events.get(conn, only)["people"]) == sorted([sam, ana])


def test_removing_a_contact_takes_them_off(env):
    _, conn = env
    sam, ana, _ = _people(conn)
    eid = events.add(conn, "Dinner", "2026-12-01", TODAY, people=[sam, ana])
    manage.remove_contact(conn, sam)
    assert [p["id"] for p in events.get(conn, eid)["people"]] == [ana]


# ---------- API and CLI ----------

def test_api(env):
    settings, conn = env
    sam, ana, kim = _people(conn)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get("/events").status_code == 401
    r = client.post("/events?today=2026-12-13", headers=H, json={
        "name": "Dinner", "day": "2026-12-05", "place": "Downtown", "contact_ids": [sam], "met_ids": [ana]})
    assert r.status_code == 201
    eid = r.json()["id"]
    assert client.get("/events", headers=H).json()[0]["people"] == 2
    assert client.get("/events?q=nope", headers=H).json() == []
    r = client.post(f"/events/{eid}/people", headers=H, json={"contact_ids": [kim], "met": True})
    assert r.json() == {"added": 1}
    e = client.patch(f"/events/{eid}/people/{sam}", headers=H, json={"note": "new job"}).json()
    assert {p["id"]: p["note"] for p in e["people"]}[sam] == "new job"
    e = client.patch(f"/events/{eid}?today=2026-12-13", headers=H, json={"name": "Big dinner", "place": ""}).json()
    assert (e["name"], e["place"]) == ("Big dinner", None)
    assert client.post(f"/events/{eid}/people/remove", headers=H, json={"contact_ids": [kim]}).json() == {"removed": 1}
    assert [x["id"] for x in client.get(f"/contacts/{ana}/events", headers=H).json()] == [eid]
    assert client.post("/events", headers=H, json={"name": ""}).status_code == 400
    assert client.get("/events/999", headers=H).status_code in (400, 404)
    assert client.delete(f"/events/{eid}", headers=H).json() == {"removed": eid}
    assert client.get("/events", headers=H).json() == []


def test_cli(env, capsys):
    _, conn = env
    sam, ana, kim = _people(conn)
    run = lambda *a: cli.main(["--today", "2026-12-13", "event", *map(str, a)])  # noqa: E731
    assert run("list") == 0
    assert "No events yet" in capsys.readouterr().out
    assert run("add", "Dinner", "--on", "2026-12-05", "--at", "Downtown", "--with", sam, ana, "--met", kim) == 0
    assert "Event #1 added with 3 people" in capsys.readouterr().out
    assert run("list") == 0
    assert "#1    2026-12-05  Dinner at Downtown  (3 people, met 1)" in capsys.readouterr().out
    assert run("with", 1, sam) == 0 and "Added 0 (1 already there)" in capsys.readouterr().out
    assert run("met", 1, ana) == 0 and "Met there" in capsys.readouterr().out
    assert run("note", 1, sam, "new job") == 0 and "Note saved" in capsys.readouterr().out
    assert run("show", 1) == 0
    out = capsys.readouterr().out
    assert "#1 Dinner, 2026-12-05, at Downtown" in out and "Sam Lee  new job" in out and "Ana Diaz  (met here)" in out
    assert run("without", 1, kim) == 0 and "Took 1 off" in capsys.readouterr().out
    assert run("edit", 1, "--at", "") == 0
    assert run("list", "--search", "zzz") == 0 and "No events match" in capsys.readouterr().out
    assert run("remove", 1) == 0 and "Removed event #1" in capsys.readouterr().out


def test_export(env, tmp_path):
    from crm import export
    _, conn = env
    sam, ana, _ = _people(conn)
    eid = events.add(conn, "Dinner", "2026-12-05", TODAY, place="Downtown", people=[sam], met=[ana],
                     labels=["Work", "Dinner"])
    events.set_person(conn, eid, sam, note="new job")
    counts = export.export_all(conn, tmp_path / "out")
    assert counts["events.csv"] == 1
    text = (tmp_path / "out" / "events.csv").read_text()
    assert "id,name,day,starts,ends,place,notes,message_after,people,labels" in text
    assert "Dinner,2026-12-05,,,Downtown,,,Ana Diaz (met there); Sam Lee: new job,Dinner; Work" in text



# ---------- times, before and after, the message after ----------

def test_times(env):
    _, conn = env
    eid = events.add(conn, "Dinner", "2026-12-05", TODAY, starts_at="7pm", ends_at="10:30 PM")
    e = events.get(conn, eid, TODAY)
    assert (e["starts_at"], e["ends_at"]) == ("19:00", "22:30")
    assert events.parse_time("noon") == "12:00" and events.parse_time("midnight") == "00:00"
    assert events.parse_time("19:30") == "19:30" and events.parse_time("") is None
    for bad in ("25:00", "13pm", "soon"):
        with pytest.raises(UserError):
            events.parse_time(bad)
    with pytest.raises(UserError, match="start time"):
        events.add(conn, "Party", None, TODAY, ends_at="9pm")
    events.edit(conn, eid, TODAY, ends_at="")                             # just the end
    assert events.get(conn, eid)["ends_at"] is None
    events.edit(conn, eid, TODAY, ends_at="11pm")
    events.edit(conn, eid, TODAY, starts_at="")                           # the start takes the end with it
    e = events.get(conn, eid)
    assert (e["starts_at"], e["ends_at"]) == (None, None)
    events.edit(conn, eid, TODAY, starts_at="6pm", ends_at="1am")          # past midnight is fine
    a = [x for x in agenda.events(conn, date(2026, 12, 5), date(2026, 12, 5), TODAY) if x["kind"] == "event"][0]
    assert (a["time"], a["ends"]) == ("18:00", "01:00")
    assert agenda.describe(a) == f"Dinner, 18:00–01:00 (event #{eid}, 0 people)"


def test_before_and_after(env):
    _, conn = env
    sam, ana, _ = _people(conn)
    soon = events.add(conn, "Wedding", "2027-01-10", TODAY, people=[sam], met=[ana])
    done = events.add(conn, "Dinner", "2026-12-01", TODAY, people=[sam])
    assert events.get(conn, soon, TODAY)["upcoming"] and not events.get(conn, done, TODAY)["upcoming"]
    assert {r["id"]: r["upcoming"] for r in events.list_events(conn, today=TODAY)} == {soon: True, done: False}
    titles = [x["title"] for x in timeline.build(conn, sam, TODAY, ["event"])["items"]]
    assert titles == ["Going to Wedding", "At Dinner"]
    assert [x["title"] for x in timeline.build(conn, ana, TODAY, ["event"])["items"]] == \
        ["Going to Wedding (meeting them there)"]


def test_message_after(env):
    settings, conn = env
    sam, ana, kim = _people(conn)
    me = manage.add_contact(conn, "Me", "+12065550100")
    manage.set_me(conn, me)
    eid = events.add(conn, "Jo's party", "2026-12-12", TODAY, people=[sam, ana, kim, me],
                     follow_up="So good to see you at {event}, {first}!")
    tidy.archive(conn, kim)
    assert events.plan_follow_ups(conn, date(2026, 12, 12)) == []          # not on the day itself
    made = service.plan_drafts(conn, settings, TODAY)                     # the day after: planning drafts it
    rows = conn.execute("SELECT * FROM outbox WHERE event_id = ? ORDER BY contact_id", (eid,)).fetchall()
    assert sorted(r["id"] for r in rows) == sorted(made)
    assert [(r["contact_id"], r["body"], r["send_on"], r["status"], r["label"]) for r in rows] == [
        (sam, "So good to see you at Jo's party, Sam!", "2026-12-13", "draft", "After Jo's party"),
        (ana, "So good to see you at Jo's party, Ana!", "2026-12-13", "draft", "After Jo's party")]
    assert service.plan_drafts(conn, settings, TODAY) == []                # once each
    by = {p["id"]: p for p in events.get(conn, eid, TODAY)["people"]}
    assert by[sam]["status"] == "draft" and by[me]["outbox_id"] is None and by[kim]["outbox_id"] is None
    lee = manage.add_contact(conn, "Lee Wu", "+12065550104")
    events.add_people(conn, eid, [lee])
    assert len(events.plan_follow_ups(conn, date(2026, 12, 20))) == 1      # added later: theirs is today
    assert conn.execute("SELECT send_on FROM outbox WHERE event_id = ? AND contact_id = ?",
                        (eid, lee)).fetchone()[0] == "2026-12-20"
    conn.execute("UPDATE outbox SET status = 'sent', sent_at = '2026-12-13 12:00:00' WHERE contact_id = ?", (sam,))
    conn.commit()
    events.remove_people(conn, eid, [ana])                                  # off the event: draft dropped
    assert conn.execute("SELECT COUNT(*) FROM outbox WHERE contact_id = ?", (ana,)).fetchone()[0] == 0
    events.edit(conn, eid, TODAY, follow_up="")                             # no message: unsent drafts go
    assert [r[0] for r in conn.execute("SELECT contact_id FROM outbox WHERE event_id = ?", (eid,))] == [sam]
    events.remove(conn, eid)                                                # sent history stays
    assert conn.execute("SELECT event_id FROM outbox WHERE contact_id = ?", (sam,)).fetchone()[0] is None


def test_message_after_checks(env):
    _, conn = env
    with pytest.raises(UserError, match="Unknown placeholder"):
        events.add(conn, "Party", None, TODAY, follow_up="Hi {nickname}")
    with pytest.raises(UserError, match="Unmatched"):
        events.add(conn, "Party", None, TODAY, follow_up="Hi {first")
    eid = events.add(conn, "Party", "2027-01-10", TODAY, follow_up="Braces {{ok}} {last}")
    assert events.get(conn, eid, TODAY)["follow_up_on"] == "2027-01-11"
    assert events.plan_follow_ups(conn, TODAY) == []                        # not over yet


def test_message_after_api_and_cli(env, capsys):
    settings, conn = env
    sam, ana, _ = _people(conn)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    eid = client.post("/events?today=2026-12-13", headers=H, json={
        "name": "Dinner", "day": "2026-12-10", "starts_at": "7pm", "contact_ids": [sam, ana]}).json()["id"]
    e = client.patch(f"/events/{eid}?today=2026-12-13", headers=H,
                     json={"follow_up": "Great seeing you, {first}!"}).json()
    assert (e["starts_at"], e["follow_up"], e["upcoming"]) == ("19:00", "Great seeing you, {first}!", False)
    assert client.patch(f"/events/{eid}", headers=H, json={"name": "Dinner"}).json()["starts_at"] == "19:00"
    assert client.patch(f"/events/{eid}", headers=H, json={"starts_at": None}).json()["starts_at"] is None
    assert client.post(f"/events/{eid}/follow-ups?today=2026-12-13", headers=H).json() == {"drafted": 2}
    assert client.post(f"/events/{eid}/follow-ups?today=2026-12-13", headers=H).json() == {"drafted": 0}
    run = lambda *a: cli.main(["--today", "2026-12-13", "event", *map(str, a)])  # noqa: E731
    assert run("show", eid) == 0
    out = capsys.readouterr().out
    assert "Message after (goes 2026-12-13, once approved): Great seeing you, {first}!" in out
    assert "Who was there:" in out and "[message #" in out and ": draft]" in out
    assert run("add", "Brunch", "--on", "2027-01-03", "--time", "11am", "--until", "1pm", "--with", sam,
               "--met", ana, "--message", "Hi {first}") == 0
    capsys.readouterr()
    assert run("list") == 0
    out = capsys.readouterr().out
    assert "2027-01-03 11:00–13:00  Brunch  (2 going, meeting 1, message after)" in out
    assert run("show", 2) == 0 and "Who's going:" in capsys.readouterr().out
    assert run("follow-up", 2) == 1 and "isn't over yet" in capsys.readouterr().err
    assert run("edit", 2, "--on", "2026-12-01", "--time", "") == 0
    assert run("follow-up", 2) == 0 and "Drafted 2" in capsys.readouterr().out
