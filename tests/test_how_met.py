"""How you met someone: where and when (with or without someone introducing you), making
an event of it, the timeline, merging, the API and `crm connect met`."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, connections, db, events, export, manage, merge, timeline
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
TODAY = date(2026, 12, 15)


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
    """Jo, Sam, Maya, and you."""
    ids = [manage.add_contact(conn, name, f"+120655501{n:02d}")
           for n, name in enumerate(["Jo Park", "Sam Lee", "Maya Ortiz"])]
    me = manage.add_contact(conn, "Me", "+12065550199")
    manage.set_me(conn, me)
    return (*ids, me)


@pytest.mark.parametrize(("text", "stored"), [
    ("2019", "2019"), ("2019-06", "2019-06"), ("2019-6", "2019-06"), ("2019-06-14", "2019-06-14"),
    ("2019-6-4", "2019-06-04"), (" 2019 ", "2019"), ("", None), (None, None), ("2026-12-15", "2026-12-15"),
])
def test_when_you_met_as_precise_as_you_remember(text, stored):
    assert connections.parse_met_on(text, TODAY) == stored


@pytest.mark.parametrize(("text", "says"), [
    ("June 2019", "a year"), ("19", "a year"), ("2019-13", "isn't a real date"), ("2019-02-30", "isn't a real date"),
    ("2027", "future"), ("2026-12-16", "future"), ("1850", "too long ago"),
])
def test_when_you_met_refuses_nonsense(text, says):
    with pytest.raises(UserError, match=says):
        connections.parse_met_on(text, TODAY)


def test_where_and_when_with_nobody_introducing_you(env):
    _, conn = env
    jo, sam, maya, me = _people(conn)
    assert connections.how_met(conn, sam) is None
    connections.set_how_met(conn, sam, TODAY, place="  UW ", on="2019", note="Bio 101 lab partners")
    assert connections.how_met(conn, sam) == {"place": "UW", "on": "2019", "note": "Bio 101 lab partners",
                                              "through": None, "event": None}
    assert connections.for_contact(conn, sam)["met_through"] is None      # no one on the graph
    connections.set_how_met(conn, sam, TODAY, place="UW", on="2019", through_id=jo)
    assert connections.how_met(conn, sam)["through"] == {"id": jo, "name": "Jo Park"}
    assert connections.how_met(conn, sam)["note"] is None                  # everything at once: left out is cleared
    connections.set_how_met(conn, sam, TODAY)                              # nothing: forgotten
    assert connections.how_met(conn, sam) is None


def test_the_same_rules_for_who_introduced_you(env):
    _, conn = env
    jo, sam, maya, me = _people(conn)
    connections.set_how_met(conn, sam, TODAY, through_id=jo)
    with pytest.raises(UserError, match="circle"):
        connections.set_how_met(conn, jo, TODAY, through_id=sam)
    with pytest.raises(UserError, match="themselves"):
        connections.set_how_met(conn, jo, TODAY, through_id=jo)
    with pytest.raises(UserError, match="That's you"):
        connections.set_how_met(conn, jo, TODAY, through_id=me)
    with pytest.raises(UserError, match="No event #99"):
        connections.set_how_met(conn, jo, TODAY, event_id=99)
    with pytest.raises(UserError, match="under 120"):
        connections.set_how_met(conn, jo, TODAY, place="x" * 121)
    group = manage.add_contact(conn, "Book club", "chat1", kind="group")
    with pytest.raises(UserError, match="not group chats"):
        connections.set_how_met(conn, group, TODAY, place="UW")


def test_met_through_on_connections_leaves_where_and_when_alone(env):
    _, conn = env
    jo, sam, maya, me = _people(conn)
    connections.set_how_met(conn, sam, TODAY, place="UW", on="2019-09")
    connections.set_met_through(conn, sam, jo, note="his roommate")
    h = connections.how_met(conn, sam)
    assert (h["place"], h["on"], h["through"]["name"], h["note"]) == ("UW", "2019-09", "Jo Park", "his roommate")
    connections.set_met_through(conn, sam, None)                         # Connections → Clear
    h = connections.how_met(conn, sam)
    assert (h["place"], h["on"], h["through"], h["note"]) == ("UW", "2019-09", None, None)


def test_make_it_an_event(env):
    _, conn = env
    jo, sam, maya, me = _people(conn)
    connections.set_how_met(conn, sam, TODAY, place="UW", on="2019", through_id=jo, note="Bio lab")
    with pytest.raises(UserError, match="Add the day you met"):
        connections.make_met_event(conn, sam, TODAY, "Orientation")
    connections.set_how_met(conn, sam, TODAY, place="UW", on="2019-09-23", through_id=jo, note="Bio lab")
    for blank in ("", "   "):
        with pytest.raises(UserError, match="Give the event a name"):
            connections.make_met_event(conn, sam, TODAY, blank)
    with pytest.raises(UserError, match="200"):
        connections.make_met_event(conn, sam, TODAY, "x" * 201)
    eid = connections.make_met_event(conn, sam, TODAY, " Orientation week ", "Same dorm floor.\nJo knew him.")
    e = events.get(conn, eid)
    assert (e["name"], e["day"], e["place"], e["notes"]) == \
        ("Orientation week", "2019-09-23", "UW", "Same dorm floor.\nJo knew him.")      # your name, your description
    assert sorted((p["name"], bool(p["met"])) for p in e["people"]) == [("Jo Park", False), ("Sam Lee", True)]
    assert connections.how_met(conn, sam)["event"] == {"id": eid, "name": "Orientation week", "day": "2019-09-23",
                                                       "place": "UW"}
    assert connections.how_met(conn, sam)["note"] == "Bio lab"                       # the card's note stays its own
    with pytest.raises(UserError, match="already linked"):
        connections.make_met_event(conn, sam, TODAY, "Again")
    events.remove(conn, eid)                                              # the event goes: the link goes
    assert connections.how_met(conn, sam)["event"] is None


def test_make_it_an_event_never_lists_you(env):
    _, conn = env
    jo, sam, maya, me = _people(conn)
    conn.execute("UPDATE contacts SET met_on = '2020-01-02', met_through = ? WHERE id = ?", (me, maya))
    eid = connections.make_met_event(conn, maya, TODAY, "New Year's party")
    e = events.get(conn, eid)
    assert [p["name"] for p in e["people"]] == ["Maya Ortiz"] and e["notes"] is None     # no description: none
    assert connections.how_met(conn, maya)["through"] == {"id": me, "name": "You"}


def test_make_it_an_event_with_who_else_was_there(env):
    _, conn = env
    jo, sam, maya, me = _people(conn)
    dan = manage.add_contact(conn, "Dan Kim", "+12065550188")
    group = manage.add_contact(conn, "Book club", "chat1", kind="group")
    connections.set_how_met(conn, sam, TODAY, on="2019-09-23", through_id=jo)
    with pytest.raises(UserError, match="not group chats"):
        connections.make_met_event(conn, sam, TODAY, "Party", others=[group])
    with pytest.raises(UserError, match="No contact #999"):
        connections.make_met_event(conn, sam, TODAY, "Party", others=[999])
    assert connections.how_met(conn, sam)["event"] is None                 # nothing half made
    eid = connections.make_met_event(conn, sam, TODAY, "Party", others=[maya, dan, jo, sam, me, maya])
    people = {p["name"]: bool(p["met"]) for p in events.get(conn, eid)["people"]}
    assert people == {"Sam Lee": True, "Jo Park": False, "Maya Ortiz": False, "Dan Kim": False}   # once each, not you


def test_on_the_timeline(env):
    _, conn = env
    jo, sam, maya, me = _people(conn)
    met = lambda cid: [x for x in timeline.build(conn, cid, TODAY)["items"] if x.get("kind") == "met"]  # noqa: E731
    assert met(sam) == []
    connections.set_how_met(conn, sam, TODAY, place="UW", on="2019", note="Bio lab")
    assert met(sam) == [{"type": "milestone", "id": None, "day": "2019-01-01", "kind": "met", "precision": "year",
                         "title": "Met", "body": "UW, Bio lab"}]
    connections.set_how_met(conn, sam, TODAY, on="2019-09", through_id=jo)
    assert [(x["day"], x["precision"], x["title"], x["body"]) for x in met(sam)] == \
        [("2019-09-01", "month", "Met through Jo Park", None)]
    connections.set_how_met(conn, sam, TODAY, place="UW", on="2019-09-23")
    connections.make_met_event(conn, sam, TODAY, "Orientation week", "Same dorm floor")
    items = timeline.build(conn, sam, TODAY)["items"]
    assert met(sam) == []                                                 # the event says it instead
    assert [(x["title"], x["body"]) for x in items if x["type"] == "event"] == \
        [("Met at Orientation week", "UW")]
    connections.set_how_met(conn, maya, TODAY, on="2020-01-02")
    connections.make_met_event(conn, maya, TODAY, "Met Maya")             # named that way anyway
    assert [x["title"] for x in timeline.build(conn, maya, TODAY)["items"] if x["type"] == "event"] == ["Met Maya"]
    connections.set_how_met(conn, maya, TODAY, place="UW")                # no date: nowhere to put it
    assert met(maya) == []


def test_merging_keeps_what_either_knew(env):
    _, conn = env
    jo, sam, maya, me = _people(conn)
    dup = manage.add_contact(conn, "Sam L.", "+12065550177")
    connections.set_how_met(conn, sam, TODAY, place="UW")
    connections.set_how_met(conn, dup, TODAY, place="Seattle", on="2019-09")
    merge.merge(conn, sam, dup)
    h = connections.how_met(conn, sam)
    assert (h["place"], h["on"]) == ("UW", "2019-09")


def test_never_exported(env, tmp_path):
    _, conn = env
    jo, sam, maya, me = _people(conn)
    connections.set_how_met(conn, sam, TODAY, place="secret place", note="secret note", on="2019")
    export.export_all(conn, tmp_path / "out")
    for f in (tmp_path / "out").iterdir():
        assert "secret" not in f.read_text()


def test_api(env):
    settings, conn = env
    jo, sam, maya, me = _people(conn)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.put(f"/contacts/{sam}/how-met", json={"place": "UW"}).status_code == 401
    assert client.get(f"/contacts/{sam}", headers=H).json()["how_met"] is None
    r = client.put(f"/contacts/{sam}/how-met", headers=H,
                   json={"place": "UW", "on": "2019-9-23", "through_id": jo, "note": None})
    assert r.status_code == 200 and r.json()["on"] == "2019-09-23" and r.json()["through"]["name"] == "Jo Park"
    assert client.get(f"/contacts/{sam}", headers=H).json()["how_met"]["place"] == "UW"
    assert client.post(f"/contacts/{sam}/how-met/event", headers=H, json={}).status_code == 422     # needs a name
    assert client.post(f"/contacts/{sam}/how-met/event", headers=H, json={"name": " "}).status_code == 400
    r = client.post(f"/contacts/{sam}/how-met/event", headers=H,
                    json={"name": "Orientation week", "description": "Same dorm floor"})
    assert r.status_code == 201 and r.json()["how_met"]["event"]["name"] == "Orientation week"
    ev = client.get(f"/events/{r.json()['id']}", headers=H).json()
    assert (ev["place"], ev["notes"]) == ("UW", "Same dorm floor")
    assert client.post(f"/contacts/{sam}/how-met/event", headers=H, json={"name": "Again"}).status_code == 400
    connections.set_how_met(conn, maya, TODAY, on="2020-01-02")
    r = client.post(f"/contacts/{maya}/how-met/event", headers=H, json={"name": "Party", "people": [jo, sam]})
    assert sorted(p["name"] for p in client.get(f"/events/{r.json()['id']}", headers=H).json()["people"]) == \
        ["Jo Park", "Maya Ortiz", "Sam Lee"]
    bad = client.put(f"/contacts/{maya}/how-met", headers=H, json={"on": "next year"})
    assert bad.status_code == 400 and "a year (2019)" in bad.json()["detail"]
    group = manage.add_contact(conn, "Book club", "chat1", kind="group")
    assert client.get(f"/contacts/{group}", headers=H).json()["how_met"] is None


def test_cli(env, capsys):
    _, conn = env
    jo, sam, maya, me = _people(conn)
    run = lambda *a: cli.main(["--today", TODAY.isoformat(), "connect", *map(str, a)])  # noqa: E731
    assert run("met", sam, "--where", "UW", "--when", "2019") == 0 and "Saved" in capsys.readouterr().out
    assert run("met", sam, "--through", jo) == 0                       # adds to it: where and when stay
    assert run("list", sam) == 0
    out = capsys.readouterr().out
    assert "Met through Jo Park (#1)" in out and "Met at UW in 2019" in out
    assert run("met", sam, "--make-event", "Orientation") == 1 and "Add the day you met" in capsys.readouterr().err
    assert run("met", sam, "--about", "x") == 1 and "use them with --make-event" in capsys.readouterr().err
    assert run("met", sam, "--with", maya) == 1 and "use them with --make-event" in capsys.readouterr().err
    assert run("met", sam, "--when", "2019-09-23", "--make-event", "Orientation week", "--about", "Same floor",
               "--with", maya) == 0
    assert sorted(p["name"] for p in events.get(conn, 1)["people"]) == ["Jo Park", "Maya Ortiz", "Sam Lee"]
    assert "made event #1: crm event show 1" in capsys.readouterr().out
    assert events.get(conn, 1)["notes"] == "Same floor"
    assert run("list", sam) == 0 and "event: Orientation week (#1)" in capsys.readouterr().out
    assert run("met", sam, "--where", "") == 0                         # "" clears one part
    assert connections.how_met(conn, sam)["place"] is None
    assert run("met", sam) == 1 and "--where, --when" in capsys.readouterr().err
    assert run("met", sam, "--clear", "--where", "x") == 1 and "alone" in capsys.readouterr().err
    assert run("met", sam, "--clear") == 0 and "Cleared" in capsys.readouterr().out
    assert connections.how_met(conn, sam) is None
