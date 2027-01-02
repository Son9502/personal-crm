"""Labels on events (their own: Work, Family) and contact tags with events: add everyone
with a tag, or give everyone there (or only those you met there) a tag."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, events, manage, tags, tidy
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


def _book_club(conn):
    """Sam and Ana tagged Book club, plus a group chat, you and an archived person with it."""
    sam, ana, kim = _people(conn)
    chat = manage.add_contact(conn, "Book club chat", "chat123456", kind="group")
    me = manage.add_contact(conn, "Me Myself", "+12065550199")
    manage.set_me(conn, me)
    gone = manage.add_contact(conn, "Old Friend", "+12065550198")
    tags.tag_contacts(conn, "Book club", [sam, ana, chat, me, gone])
    tidy.archive(conn, gone)
    return sam, ana, kim, me


# ---------- labels ----------

def test_labels_are_tidied_and_kept_in_one_spelling(env):
    _, conn = env
    a = events.add(conn, "Offsite", "2026-12-05", TODAY, labels=["  work ", "Team  trip", "WORK", ""])
    assert events.get(conn, a)["labels"] == ["Team trip", "work"]
    b = events.add(conn, "Standup party", "2026-12-06", TODAY, labels=["Work"])
    assert events.get(conn, b)["labels"] == ["work"]           # joins the one already used
    events.edit(conn, a, TODAY, labels=["Work"])               # still used elsewhere: one spelling
    assert events.get(conn, a)["labels"] == ["work"]
    events.remove(conn, b)
    events.edit(conn, a, TODAY, labels=["Work"])               # only here: it can change
    assert events.get(conn, a)["labels"] == ["Work"]
    events.edit(conn, a, TODAY, labels=[])
    assert events.get(conn, a)["labels"] == []


def test_label_checks(env):
    _, conn = env
    eid = events.add(conn, "Dinner", "2026-12-05", TODAY)
    with pytest.raises(UserError, match="comma"):
        events.add_labels(conn, eid, ["Work, Family"])
    with pytest.raises(UserError, match="40 characters"):
        events.add_labels(conn, eid, ["x" * 41])
    with pytest.raises(UserError, match="10 labels"):
        events.add_labels(conn, eid, [f"L{i}" for i in range(11)])
    with pytest.raises(UserError, match="no label 'nope'"):
        events.remove_labels(conn, eid, ["nope"])
    with pytest.raises(UserError):
        events.add_labels(conn, 999, ["Work"])
    assert events.split_labels(" Work, ,Family dinner ") == [" Work", "Family dinner "]


def test_add_and_remove_labels(env):
    _, conn = env
    eid = events.add(conn, "Dinner", "2026-12-05", TODAY, labels=["Work"])
    assert events.add_labels(conn, eid, ["family", "work"]) == ["family", "Work"]
    assert events.remove_labels(conn, eid, ["WORK"]) == ["family"]


def test_list_by_label_and_search(env):
    _, conn = env
    a = events.add(conn, "Offsite", "2026-12-05", TODAY, labels=["Work"])
    b = events.add(conn, "Wedding", "2026-12-06", TODAY, labels=["Family", "Work"])
    events.add(conn, "Brunch", "2026-12-07", TODAY)
    assert [e["id"] for e in events.list_events(conn, today=TODAY, label="work")] == [b, a]
    assert [e["id"] for e in events.list_events(conn, "family", TODAY)] == [b]
    assert events.list_events(conn, today=TODAY, label="Nope") == []
    assert {e["id"]: e["labels"] for e in events.list_events(conn, today=TODAY)}[b] == ["Family", "Work"]
    assert events.all_labels(conn) == [{"name": "Work", "events": 2}, {"name": "Family", "events": 1}]
    events.remove(conn, b)                                     # labels go with it
    assert events.all_labels(conn) == [{"name": "Work", "events": 1}]


# ---------- adding everyone with a tag ----------

def test_add_everyone_with_a_tag(env):
    _, conn = env
    sam, ana, kim, _ = _book_club(conn)
    eid = events.add(conn, "Book club dinner", "2026-12-20", TODAY, people=[sam])
    assert events.add_tagged(conn, eid, ["book club"], met=True) == {"added": 1, "already": 1}
    people = {p["name"]: p["met"] for p in events.get(conn, eid)["people"]}
    assert people == {"Ana Diaz": 1, "Sam Lee": 0}            # not the chat, you or archived
    tags.tag_contacts(conn, "Work", [kim])
    assert events.add_tagged(conn, eid, ["Book club", "Work"]) == {"added": 1, "already": 2}
    with pytest.raises(UserError, match="No tag"):
        events.add_tagged(conn, eid, ["Nope"])
    with pytest.raises(UserError, match="Say which tag"):
        events.add_tagged(conn, eid, ["  "])
    tags.tag_contacts(conn, "Empty", [manage.add_contact(conn, "Chat two", "chat999999", kind="group")])
    with pytest.raises(UserError, match="Nobody tagged Empty"):
        events.add_tagged(conn, eid, ["Empty"])


# ---------- giving everyone there a tag ----------

def test_tag_everyone_there(env):
    _, conn = env
    sam, ana, kim = _people(conn)
    me = manage.add_contact(conn, "Me Myself", "+12065550199")
    manage.set_me(conn, me)
    tags.tag_contacts(conn, "Tech Conf", [sam])
    tags.assign(conn, "Christmas", ["Tech Conf"])
    eid = events.add(conn, "Tech Conf", "2026-12-05", TODAY, people=[sam, me], met=[ana, kim])
    r = events.tag_people(conn, eid, "tech conf")
    assert (r["tagged"], r["already"], r["added"]) == (2, 1, 2)   # Christmas reaches Ana and Kim
    assert sorted(c["name"] for c in tags.members(conn, "Tech Conf")) == ["Ana Diaz", "Kim Park", "Sam Lee"]

    r = events.tag_people(conn, eid, "Met at Tech Conf", met_only=True)
    assert (r["tagged"], r["already"]) == (2, 0)
    assert sorted(c["name"] for c in tags.members(conn, "Met at Tech Conf")) == ["Ana Diaz", "Kim Park"]

    empty = events.add(conn, "Quiet night", "2026-12-06", TODAY, people=[me])
    with pytest.raises(UserError, match="Nobody at this event"):
        events.tag_people(conn, empty, "X")
    with pytest.raises(UserError, match="Nobody you met there"):
        events.tag_people(conn, events.add(conn, "Lunch", "2026-12-07", TODAY, people=[sam]), "X", met_only=True)
    with pytest.raises(UserError, match="can't contain"):
        events.tag_people(conn, eid, "a, b")


# ---------- API and CLI ----------

def test_api(env):
    settings, conn = env
    sam, ana, kim, _ = _book_club(conn)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    r = client.post("/events?today=2026-12-13", headers=H, json={
        "name": "Book club", "day": "2026-12-20", "contact_ids": [kim], "tags": ["Book club"],
        "labels": ["Friends", "Dinner"]})
    assert r.status_code == 201
    eid = r.json()["id"]
    e = client.get(f"/events/{eid}", headers=H).json()
    assert (len(e["people"]), e["labels"]) == (3, ["Dinner", "Friends"])
    assert client.get("/events/labels", headers=H).json() == [
        {"name": "Dinner", "events": 1}, {"name": "Friends", "events": 1}]
    assert [x["id"] for x in client.get("/events?label=friends", headers=H).json()] == [eid]
    assert client.get("/events?label=Work", headers=H).json() == []
    e = client.patch(f"/events/{eid}?today=2026-12-13", headers=H, json={"labels": ["Work"]}).json()
    assert e["labels"] == ["Work"]
    e = client.patch(f"/events/{eid}?today=2026-12-13", headers=H, json={"name": "Club"}).json()
    assert e["labels"] == ["Work"]                              # not given: kept

    other = client.post("/events?today=2026-12-13", headers=H, json={"name": "Lunch", "day": "2026-12-21"}).json()["id"]
    assert client.post(f"/events/{other}/people", headers=H, json={"tags": ["Book club"]}).json() == {
        "added": 2, "already": 0}
    assert client.post(f"/events/{other}/people", headers=H, json={"contact_ids": [kim], "tags": ["Book club"]}
                       ).json() == {"added": 1, "already": 2}
    assert client.post(f"/events/{other}/people", headers=H, json={}).status_code == 400
    assert client.post(f"/events/{other}/people", headers=H, json={"tags": ["Nope"]}).status_code in (400, 404)

    client.patch(f"/events/{other}/people/{ana}", headers=H, json={"met": True})
    r = client.post(f"/events/{other}/tag", headers=H, json={"tag": "Lunch crew", "met_only": True}).json()
    assert (r["tagged"], r["already"]) == (1, 0)
    r = client.post(f"/events/{other}/tag", headers=H, json={"tag": "Lunch crew"}).json()
    assert (r["tagged"], r["already"]) == (2, 1)
    assert client.post(f"/events/{other}/tag", headers=H, json={"tag": ""}).status_code == 400
    assert client.post("/events/999/tag", headers=H, json={"tag": "X"}).status_code in (400, 404)
    assert client.post(f"/events/{other}/tag", json={"tag": "X"}).status_code == 401


def test_cli(env, capsys):
    _, conn = env
    sam, ana, kim, _ = _book_club(conn)
    run = lambda *a: cli.main(["--today", "2026-12-13", "event", *map(str, a)])  # noqa: E731
    assert run("labels") == 0 and "No event labels yet" in capsys.readouterr().out
    assert run("add", "Club night", "--on", "2026-12-20", "--tag", "Book club", "--label", "Friends") == 0
    assert "Event #1 added with 2 people" in capsys.readouterr().out
    assert run("list") == 0 and "(2 going)  [Friends]" in capsys.readouterr().out
    assert run("label", 1, "Dinner", "friends") == 0 and "Labels: Dinner, Friends" in capsys.readouterr().out
    assert run("show", 1) == 0 and "Labels: Dinner, Friends" in capsys.readouterr().out
    assert run("list", "--label", "dinner") == 0 and "Club night" in capsys.readouterr().out
    assert run("list", "--label", "Work") == 0 and "No events match" in capsys.readouterr().out
    assert run("labels") == 0
    assert "Dinner                   1 event(s)" in capsys.readouterr().out
    assert run("unlabel", 1, "Dinner") == 0 and "Labels: Friends" in capsys.readouterr().out
    assert run("unlabel", 1, "Friends") == 0 and "No labels left" in capsys.readouterr().out

    assert run("with", 1, kim, "--tag", "Book club") == 0
    assert "Added 1 (2 already there)" in capsys.readouterr().out
    assert run("with", 1) == 1 and "Say who" in capsys.readouterr().err
    assert run("met", 1, kim) == 0
    capsys.readouterr()
    assert run("tag", 1, "Club 2026", "--met") == 0 and "Tagged 1 Club 2026" in capsys.readouterr().out
    assert run("tag", 1, "Club 2026") == 0
    assert "Tagged 2 Club 2026 (1 had it already)" in capsys.readouterr().out
