"""Connections: who you met through whom, who knows whom, suggestions from group chats and
events, the graph, merging, the API and `crm connect`."""

import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, connections, db, events, export, family, manage, merge, tags, tidy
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
    """Jo, Sam, Maya, Dan, Tom, Nia, and you."""
    ids = [manage.add_contact(conn, name, f"+120655501{n:02d}")
           for n, name in enumerate(["Jo Park", "Sam Lee", "Maya Ortiz", "Dan Kim", "Tom Reyes", "Nia Brooks"])]
    me = manage.add_contact(conn, "Me", "+12065550199")
    manage.set_me(conn, me)
    return (*ids, me)


def _group(conn, name, member_ids, current=True):
    """A group chat whose members (from its patterns) are these contacts."""
    gid = manage.add_contact(conn, name, f"chat{name}", kind="group")
    handles = {r["id"]: r["handle"] for r in conn.execute("SELECT id, handle FROM contacts")}
    data = {"group": True, "members": [{"key": handles[i], "handle": handles[i], "starts": 0, "messages": 1,
                                         "current": current} for i in member_ids]}
    conn.execute("INSERT INTO contact_patterns (contact_id, since, data) VALUES (?, '2026-01-01', ?)",
                 (gid, json.dumps(data)))
    conn.commit()
    return gid


# ---------- met through ----------

def test_met_through(env):
    _, conn = env
    jo, sam, maya, dan, tom, nia, me = _people(conn)
    eid = events.add(conn, "Jo's birthday", "2021-05-01", TODAY, people=[jo, sam], met=[sam])
    connections.set_met_through(conn, sam, jo, note="  2021,  Jo's birthday ", event_id=eid)
    connections.set_met_through(conn, maya, jo)
    info = connections.for_contact(conn, sam)
    assert info["met_through"] == {"id": jo, "name": "Jo Park", "note": "2021, Jo's birthday",
                                   "event": {"id": eid, "name": "Jo's birthday", "day": "2021-05-01"}}
    assert [p["name"] for p in connections.for_contact(conn, jo)["introduced"]] == ["Maya Ortiz", "Sam Lee"]
    with pytest.raises(UserError, match="circle"):
        connections.set_met_through(conn, jo, sam)                   # Sam met you through Jo already
    connections.set_met_through(conn, dan, maya)
    with pytest.raises(UserError, match="circle"):
        connections.set_met_through(conn, jo, dan)                   # Dan ← Maya ← Jo: still a loop
    with pytest.raises(UserError, match="themselves"):
        connections.set_met_through(conn, jo, jo)
    with pytest.raises(UserError, match="That's you"):
        connections.set_met_through(conn, jo, me)
    with pytest.raises(UserError, match="No event"):
        connections.set_met_through(conn, tom, jo, event_id=999)
    connections.set_met_through(conn, sam, None)
    assert connections.for_contact(conn, sam)["met_through"] is None
    assert tuple(conn.execute("SELECT met_note, met_event_id FROM contacts WHERE id = ?", (sam,)).fetchone()) == \
        (None, None)
    manage.remove_contact(conn, jo)                                     # their introductions just end
    assert connections.for_contact(conn, maya)["met_through"] is None


# ---------- links ----------

def test_links(env):
    _, conn = env
    jo, sam, maya, dan, tom, nia, me = _people(conn)
    group = _group(conn, "Book club", [tom, nia])
    lid = connections.link(conn, sam, jo, "friends", "climbing")
    assert connections.link(conn, jo, sam, "work") == lid               # one per pair; the new kind wins
    row = connections.get(conn, lid)
    assert (row["a_id"], row["b_id"], row["kind"], row["note"]) == (jo, sam, "work", None)
    connections.edit(conn, lid, note="same team")
    assert connections.get(conn, lid)["note"] == "same team"
    bad_ones = ((jo, jo, "friends"), (me, me, "friends"), (jo, group, "friends"), (jo, sam, "enemies"),
                (jo, 999, "work"))
    for bad in bad_ones:
        with pytest.raises(UserError):
            connections.link(conn, *bad)
    with pytest.raises(UserError, match="Nothing to change"):
        connections.edit(conn, lid)
    links = connections.for_contact(conn, sam)["links"]
    assert [(x["id"], x["other"]["name"], x["kind"], x["word"], x["note"]) for x in links] == \
        [(lid, "Jo Park", "work", "work together", "same team")]
    connections.unlink(conn, lid)
    assert connections.for_contact(conn, sam)["links"] == []
    with pytest.raises(UserError, match="No connection"):
        connections.unlink(conn, lid)


def test_family_counts_as_a_link(env):
    _, conn = env
    jo, sam, *_ = _people(conn)
    family.add(conn, jo, "sister", other_id=sam)
    links = connections.for_contact(conn, jo)["links"]
    assert [(x["id"], x["other"]["id"], x["kind"], x["word"]) for x in links] == [(None, sam, "family", "sister")]


# ---------- suggestions ----------

def test_suggestions(env):
    _, conn = env
    jo, sam, maya, dan, tom, nia, me = _people(conn)
    _group(conn, "Book club", [tom, nia, me, jo])
    _group(conn, "Old chat", [dan, maya], current=False)                # left the chat: not counted
    events.add(conn, "Game night", "2026-11-01", TODAY, people=[tom, nia, sam])
    events.add(conn, "Big wedding", "2026-10-01", TODAY, people=[jo, sam, maya, dan, tom, nia]
               + [manage.add_contact(conn, f"Guest {i}", f"+1206555{i:04d}") for i in range(10)])  # too big
    found = connections.suggestions(conn)
    pairs = [(s["a"]["name"], s["b"]["name"], s["reasons"]) for s in found]
    assert pairs[0] == ("Tom Reyes", "Nia Brooks", ["both in Book club", "both at Game night"])  # most shared first
    assert ("Jo Park", "Tom Reyes", ["both in Book club"]) in pairs
    assert not any("Me" in (a, b) for a, b, _ in pairs)                  # never you
    assert not any("Big wedding" in " ".join(r) for *_, r in pairs)
    assert not any({a, b} == {"Dan Kim", "Maya Ortiz"} for a, b, _ in pairs)
    connections.link(conn, tom, nia)                                    # linked: gone
    connections.dismiss(conn, sam, tom)                                 # not related: gone
    connections.set_met_through(conn, jo, nia)                          # introduced: gone
    pairs = {(s["a"]["id"], s["b"]["id"]) for s in connections.suggestions(conn)}
    assert pairs == {(sam, nia), (jo, tom)}
    assert [s["b"]["name"] if s["a"]["id"] == sam else s["a"]["name"]
            for s in connections.for_contact(conn, sam)["suggestions"]] == ["Nia Brooks"]
    connections.link(conn, sam, tom)                                    # linking a dismissed pair un-dismisses it
    assert conn.execute("SELECT COUNT(*) FROM connection_dismissals").fetchone()[0] == 0


def test_tag_suggestions_and_kinds(env):
    _, conn = env
    jo, sam, maya, dan, tom, nia, me = _people(conn)
    tags.tag_contacts(conn, "Coworkers", [jo, sam, me])                # a work tag: suggested as work
    tags.tag_contacts(conn, "Climbing", [maya, dan])
    tags.tag_contacts(conn, "Everyone", [manage.add_contact(conn, f"Pal {i}", f"+1206556{i:04d}") for i in range(30)]
                      + [tom, nia])                                     # too big a tag: nothing
    found = {(s["a"]["name"], s["b"]["name"]): (s["reasons"], s["kind"]) for s in connections.suggestions(conn)}
    assert found == {("Jo Park", "Sam Lee"): (["both tagged Coworkers"], "work"),
                     ("Maya Ortiz", "Dan Kim"): (["both tagged Climbing"], "friends")}
    assert [connections._tag_kind(t) for t in ("Family (Non-blood)", "Best mates", "Book club")] == \
        ["family", "close", None]
    for kind in connections.KINDS:                                       # every kind is allowed by the table
        lid = connections.link(conn, jo, maya, kind)
        assert connections.get(conn, lid)["kind"] == kind
    assert connections.WORDS["close"] == "close friends" and connections.WORDS["acquaintances"] == "acquaintances"
    with pytest.raises(UserError):
        connections.link(conn, jo, maya, "enemies")


# ---------- the graph ----------

def test_family_and_tag_circles(env):
    _, conn = env
    jo, sam, maya, dan, tom, nia, me = _people(conn)
    mum = manage.add_contact(conn, "Ada Obi", "+12065550301")
    aunt = manage.add_contact(conn, "Ngozi Obi", "+12065550302")
    a, b, c = (manage.add_contact(conn, f"{n} Okafor", f"+1206555040{i}") for i, n in enumerate(["Ike", "Chi", "Ola"]))
    family.add(conn, me, "mum", other_id=mum)
    connections.link(conn, mum, aunt, "family")                 # two steps from you: still your family
    family.add(conn, a, "wife", other_id=b)
    connections.link(conn, b, c, "family")
    family.add(conn, jo, "brother", other_id=maya)              # no shared surname, two people
    tags.tag_contacts(conn, "Climbing", [sam, dan, nia])
    tags.tag_contacts(conn, "Solo", [tom])                      # one person: no circle
    connections.link(conn, sam, dan)
    connections.link(conn, tom, nia)
    circles = connections.graph(conn)["circles"]
    fam = [(x["name"], sorted(x["members"]), x["id"]) for x in circles if x["kind"] == "family"]
    assert fam == [("Your family", sorted([mum, aunt]), me), ("The Okafor family", sorted([a, b, c]), b),
                   ("Jo and Maya", sorted([jo, maya]), jo)]
    assert [(x["name"], x["members"]) for x in circles if x["kind"] == "tag"] == [("Climbing", sorted([sam, dan, nia]))]
    assert circles[0]["key"] == "family-you" and circles[-1]["key"] == "tag-Climbing"


def test_graph(env):
    _, conn = env
    jo, sam, maya, dan, tom, nia, me = _people(conn)
    group = _group(conn, "Book club", [tom, nia, sam])
    connections.set_met_through(conn, sam, jo, note="2021")
    connections.set_met_through(conn, maya, jo)
    connections.link(conn, sam, maya, "friends")
    connections.link(conn, sam, dan, "work")
    connections.link(conn, tom, nia, "other")
    family.add(conn, dan, "brother", other_id=tom)
    archived = manage.add_contact(conn, "Old Friend", "+12065559999")
    connections.link(conn, archived, jo)
    tidy.archive(conn, archived)
    g = connections.graph(conn)
    names = {n["id"]: n["name"] for n in g["nodes"]}
    assert names[me] == "You" and "Old Friend" not in names.values()
    assert {n["name"] for n in g["nodes"] if n["kind"] == "person"} == \
        {"Jo Park", "Sam Lee", "Maya Ortiz", "Dan Kim", "Tom Reyes", "Nia Brooks"}
    assert [n["name"] for n in g["nodes"] if n["kind"] == "group"] == ["Book club"]
    kinds = sorted((names[e["a"]], names[e["b"]], e["kind"]) for e in g["edges"] if e["kind"] not in ("you", "member"))
    assert kinds == [("Dan Kim", "Tom Reyes", "family"), ("Jo Park", "Maya Ortiz", "met"),
                     ("Jo Park", "Sam Lee", "met"), ("Sam Lee", "Dan Kim", "work"),
                     ("Sam Lee", "Maya Ortiz", "friends"), ("Tom Reyes", "Nia Brooks", "other")]
    you = sorted(names[e["b"]] for e in g["edges"] if e["kind"] == "you")
    assert you == ["Dan Kim", "Jo Park", "Nia Brooks", "Tom Reyes"]      # known directly: no introduction
    assert sorted(names[e["b"]] for e in g["edges"] if e["kind"] == "member") == ["Nia Brooks", "Sam Lee", "Tom Reyes"]
    assert g["most_connected"] == {"id": sam, "name": "Sam Lee", "links": 3}
    assert g["connector"] == {"id": jo, "name": "Jo Park", "introduced": 2}
    assert [(c["name"], len(c["members"])) for c in g["circles"]] == \
        [("Dan and Tom", 2), ("Through Jo Park", 2), ("Book club", 3)]
    assert (g["people"], g["links"]) == (6, 6)
    assert {(s["a"]["id"], s["b"]["id"]) for s in g["suggestions"]} == {(sam, tom), (sam, nia)}   # Tom–Nia are linked
    jo_node = next(n for n in g["nodes"] if n["id"] == jo)
    assert (jo_node["links"], jo_node["introduced"]) == (2, 2)
    assert group in names


def test_you_and_events(env):
    _, conn = env
    jo, sam, maya, dan, tom, nia, me = _people(conn)
    connections.set_met_through(conn, sam, jo)                         # you met Sam through Jo...
    mine = connections.link(conn, me, sam, "friends", "best friends")  # ...and you're best friends
    family.add(conn, me, "mum", other_id=maya)                          # your own family counts too
    party = events.add(conn, "Jo's party", "2021-05-01", TODAY, people=[jo, sam, dan])
    connections.set_met_through(conn, tom, jo, event_id=party)        # met at it, though not on its list
    events.add(conn, "Lunch", "2026-11-01", TODAY, people=[nia, sam])  # only one shown person: no node
    info = connections.for_contact(conn, sam)
    assert [(x["id"], x["other"], x["kind"], x["note"]) for x in info["links"]] == \
        [(mine, {"id": me, "name": "You", "me": True}, "friends", "best friends")]
    assert info["met_through"]["id"] == jo
    assert [(x["other"]["name"], x["word"]) for x in connections.for_contact(conn, me)["links"]] == \
        [("Maya Ortiz", "mum"), ("Sam Lee", "friends")]
    g = connections.graph(conn)
    names = {n["id"]: n["name"] for n in g["nodes"]}
    edges = sorted((names[e["a"]], names[e["b"]], e["kind"]) for e in g["edges"])
    assert ("Sam Lee", "You", "friends") in edges and ("Maya Ortiz", "You", "family") in edges
    assert not any(e["kind"] == "you" and e["b"] in (sam, maya) for e in g["edges"])   # linked to you already
    assert sorted(names[e["b"]] for e in g["edges"] if e["kind"] == "you") == ["Jo Park"]
    assert [(n["id"], n["name"], n["day"]) for n in g["nodes"] if n["kind"] == "event"] == \
        [(f"e{party}", "Jo's party", "2021-05-01")]
    assert sorted(names[e["b"]] for e in g["edges"] if e["kind"] == "at") == ["Jo Park", "Sam Lee", "Tom Reyes"]
    tom_met = next(e for e in g["edges"] if e["kind"] == "met" and e["b"] == tom)
    assert tom_met["event"] == {"id": party, "name": "Jo's party", "day": "2021-05-01"}
    assert (f"event-{party}", 3) in [(c["key"], len(c["members"])) for c in g["circles"]]
    assert next(n for n in g["nodes"] if n["kind"] == "me")["links"] == 2
    assert g["people"] == 4                                             # Jo, Sam, Tom, Maya
    with pytest.raises(UserError, match="That's you"):
        connections.set_met_through(conn, me, jo)


def test_named_circles(env):
    _, conn = env
    jo, sam, maya, dan, tom, nia, me = _people(conn)
    uni = connections.new_circle(conn, "  Uni   friends ", [sam, maya, sam])
    assert connections.get_circle(conn, uni)["name"] == "Uni friends"
    for bad, err in (("", "a name"), ("uni FRIENDS", "already"), ("x" * 61, "60")):
        with pytest.raises(UserError, match=err):
            connections.new_circle(conn, bad)
    with pytest.raises(UserError, match="you're in all"):
        connections.new_circle(conn, "Mine", [me])
    with pytest.raises(UserError, match="group chats"):
        connections.add_to_circle(conn, uni, [manage.add_contact(conn, "Chat", "chat1", kind="group")])
    club = connections.new_circle(conn, "Book club")
    assert connections.add_to_circle(conn, club, [jo, dan, jo]) == 2
    assert connections.add_to_circle(conn, club, [jo, tom]) == 1           # Jo is in it already
    assert connections.remove_from_circle(conn, club, [tom, nia]) == 1
    connections.rename_circle(conn, club, "Readers")
    connections.rename_circle(conn, club, "readers")                     # its own name, other case
    with pytest.raises(UserError, match="already"):
        connections.rename_circle(conn, club, "Uni Friends")
    tidy.archive(conn, dan)
    assert [(c["name"], [m["name"] for m in c["members"]]) for c in connections.list_circles(conn)] == [
        ("readers", ["Dan Kim", "Jo Park"]), ("Uni friends", ["Maya Ortiz", "Sam Lee"])]
    assert connections.for_contact(conn, sam)["circles"] == [{"id": uni, "name": "Uni friends"}]

    g = connections.graph(conn)                                         # no links: circles still put them there
    assert sorted(n["name"] for n in g["nodes"] if n["kind"] == "person") == ["Jo Park", "Maya Ortiz", "Sam Lee"]
    assert [(c["key"], c["kind"], c["name"], c["id"], c["members"]) for c in g["circles"]] == [
        (f"circle-{club}", "custom", "readers", me, [jo]),               # Dan is archived
        (f"circle-{uni}", "custom", "Uni friends", me, [sam, maya])]
    assert {(e["a"], e["b"]) for e in g["edges"]} == {(me, jo), (me, sam), (me, maya)}

    connections.delete_circle(conn, uni)
    with pytest.raises(UserError, match="No circle"):
        connections.get_circle(conn, uni)
    assert connections.for_contact(conn, sam)["circles"] == []
    manage.remove_contact(conn, jo)
    assert connections.list_circles(conn)[0]["members"] == [{"id": dan, "name": "Dan Kim", "archived": True}]


def test_empty_graph(env):
    _, conn = env
    g = connections.graph(conn)
    assert [n["name"] for n in g["nodes"]] == ["You"] and g["edges"] == []
    assert g["nodes"][0]["id"] == "you"                                 # no contact is you yet
    assert (g["most_connected"], g["connector"], g["people"]) == (None, None, 0)


# ---------- merging, privacy ----------

def test_merge_moves_connections(env):
    _, conn = env
    jo, sam, maya, dan, tom, nia, me = _people(conn)
    dup = manage.add_contact(conn, "Sam L", "+12065550188")
    connections.link(conn, dup, maya, "work", "office")
    connections.link(conn, dup, jo, "friends")
    connections.link(conn, sam, jo, "work")                             # both linked to Jo: Sam's own stays
    connections.link(conn, dup, sam)                                     # each other: dropped
    connections.dismiss(conn, dup, tom)
    connections.set_met_through(conn, dup, dan, note="at work")
    connections.set_met_through(conn, nia, dup)
    both = connections.new_circle(conn, "Both", [sam, dup])
    theirs = connections.new_circle(conn, "Theirs", [dup])
    plan = merge.plan(conn, sam, dup)
    assert any("3 connection(s)" in m for m in plan["moves"]) and "2 circle(s)" in plan["moves"]
    merge.merge(conn, sam, dup)
    info = connections.for_contact(conn, sam)
    assert [(x["other"]["name"], x["kind"]) for x in info["links"]] == [("Jo Park", "work"), ("Maya Ortiz", "work")]
    assert info["met_through"]["id"] == dan and info["met_through"]["note"] == "at work"
    assert [p["name"] for p in info["introduced"]] == ["Nia Brooks"]
    assert [tuple(r) for r in conn.execute("SELECT a_id, b_id FROM connection_dismissals")] == [(sam, tom)]
    assert [tuple(r) for r in conn.execute("SELECT circle_id, contact_id FROM named_circle_members "
                                           "ORDER BY circle_id")] == [(both, sam), (theirs, sam)]


def test_not_in_exports(env, tmp_path):
    _, conn = env
    jo, sam, *_ = _people(conn)
    connections.link(conn, jo, sam, "friends", "secret note")
    connections.set_met_through(conn, sam, jo, note="another secret")
    connections.new_circle(conn, "secret circle", [jo])
    export.export_all(conn, tmp_path / "out")
    for f in (tmp_path / "out").iterdir():
        text = f.read_text()
        assert "secret" not in text


# ---------- API and CLI ----------

def test_api(env):
    settings, conn = env
    jo, sam, maya, dan, tom, nia, me = _people(conn)
    _group(conn, "Book club", [tom, nia])
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get("/connections").status_code == 401
    r = client.put(f"/contacts/{sam}/met-through", headers=H, json={"through_id": jo, "note": "2021"})
    assert r.json()["met_through"]["name"] == "Jo Park"
    lid = client.post("/connections", headers=H, json={"a": sam, "b": maya, "kind": "work"}).json()["id"]
    assert client.patch(f"/connections/{lid}", headers=H, json={"kind": "friends"}).json()["kind"] == "friends"
    assert client.post("/connections", headers=H, json={"a": sam, "b": sam}).status_code == 400
    g = client.get("/connections", headers=H).json()
    assert g["people"] == 3
    assert [(s["a"]["name"], s["b"]["name"]) for s in g["suggestions"]] == [("Tom Reyes", "Nia Brooks")]
    assert client.post("/connections/dismiss", headers=H, json={"a": tom, "b": nia}).status_code == 200
    assert client.get("/connections", headers=H).json()["suggestions"] == []
    assert len(client.get(f"/contacts/{sam}/connections", headers=H).json()["links"]) == 1
    assert client.delete(f"/connections/{lid}", headers=H).json() == {"removed": lid}
    r = client.put(f"/contacts/{sam}/met-through", headers=H, json={"through_id": None})
    assert r.json()["met_through"] is None


def test_circles_api(env):
    settings, conn = env
    jo, sam, maya, *_ = _people(conn)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get("/circles").status_code == 401
    r = client.post("/circles", headers=H, json={"name": "Uni friends", "contact_ids": [sam]})
    assert r.status_code == 201
    cid = r.json()["id"]
    assert client.post("/circles", headers=H, json={"name": "uni friends"}).status_code == 400
    assert client.post(f"/circles/{cid}/people", headers=H, json={"contact_ids": [jo, sam]}).json() == {"added": 1}
    assert client.patch(f"/circles/{cid}", headers=H, json={"name": "College"}).json()["name"] == "College"
    assert client.post(f"/circles/{cid}/people/remove", headers=H,
                       json={"contact_ids": [sam]}).json() == {"removed": 1}
    assert client.get("/circles", headers=H).json() == [
        {"id": cid, "name": "College", "members": [{"id": jo, "name": "Jo Park", "archived": False}]}]
    g = client.get("/connections", headers=H).json()
    assert [(c["kind"], c["name"], c["circle_id"]) for c in g["circles"]] == [("custom", "College", cid)]
    assert client.get(f"/contacts/{jo}/connections", headers=H).json()["circles"] == [{"id": cid, "name": "College"}]
    assert client.delete(f"/circles/{cid}", headers=H).json() == {"removed": cid}
    assert client.patch(f"/circles/{cid}", headers=H, json={"name": "X"}).status_code == 400


def test_cli(env, capsys):
    _, conn = env
    jo, sam, maya, dan, tom, nia, me = _people(conn)
    _group(conn, "Book club", [sam, tom])
    run = lambda *a: cli.main(["connect", *map(str, a)])  # noqa: E731
    assert run("met", sam, "--through", jo, "--note", "2021") == 0 and "Saved" in capsys.readouterr().out
    assert run("link", sam, maya, "--as", "work") == 0 and "work together" in capsys.readouterr().out
    assert run("list", sam) == 0
    out = capsys.readouterr().out
    assert "Met through Jo Park (#1): 2021" in out and "Maya Ortiz (#3): work together" in out
    assert "Maybe: Tom Reyes (#5), both in Book club" in out
    assert run("list", jo) == 0 and "Introduced you to Sam Lee (#2)" in capsys.readouterr().out
    assert run("list") == 0
    out = capsys.readouterr().out
    assert "3 people, 2 links" in out and "Connector: Jo Park" in out and "1 suggestion(s)" in out
    assert run("suggest") == 0 and "Sam Lee (#2) and Tom Reyes (#5): both in Book club" in capsys.readouterr().out
    assert run("not", sam, tom) == 0 and run("suggest") == 0 and "No suggestions" in capsys.readouterr().out
    assert run("met", sam) == 1 and "--through" in capsys.readouterr().err
    assert run("met", sam, "--clear") == 0 and "Cleared" in capsys.readouterr().out
    assert run("unlink", 1) == 0 and "Removed link #1" in capsys.readouterr().out
    assert run("list", dan) == 0 and "No connections yet" in capsys.readouterr().out
    assert run("link", "me", dan, "--note", "best friends") == 0 and "friends" in capsys.readouterr().out
    assert run("list", dan) == 0 and "You (#7): friends, best friends" in capsys.readouterr().out
    assert run("link", "you", dan) == 1 and "contact id or me" in capsys.readouterr().err


def test_circle_cli(env, capsys):
    _, conn = env
    jo, sam, maya, *_ = _people(conn)
    run = lambda *a: cli.main(["circle", *map(str, a)])  # noqa: E731
    assert run("list") == 0 and "No circles yet" in capsys.readouterr().out
    assert run("new", "Uni friends", sam, maya) == 0 and "Made circle #1 with 2 people" in capsys.readouterr().out
    assert run("add", 1, jo, sam) == 0 and "Added 1" in capsys.readouterr().out
    assert run("remove", 1, maya) == 0 and "Removed 1" in capsys.readouterr().out
    assert run("rename", 1, "College") == 0 and "Renamed" in capsys.readouterr().out
    assert run("list") == 0 and "#1    College: Jo Park, Sam Lee" in capsys.readouterr().out
    assert cli.main(["connect", "list", str(sam)]) == 0 and "In circles: College (#1)" in capsys.readouterr().out
    assert run("delete", 1) == 0 and "Deleted College" in capsys.readouterr().out
    assert run("delete", 1) == 1 and "No circle #1" in capsys.readouterr().err


def test_message_a_circle(env):
    _, conn = env
    jo, sam, maya, *_ = _people(conn)
    club = connections.new_circle(conn, "Book club", [jo, sam, maya])
    conn.execute("UPDATE contacts SET archived_at = datetime('now') WHERE id = ?", (maya,))   # left out
    conn.execute("UPDATE contacts SET nickname = 'Sammy' WHERE id = ?", (sam,))
    ids = connections.message_circle(conn, club, "  Dinner Friday, {first}? ({circle}, {name} {last}) ",
                                     TODAY, TODAY, send_at="6pm")
    rows = conn.execute("SELECT contact_id, body, status, label, send_on, send_at FROM outbox ORDER BY id").fetchall()
    assert [r["id"] for r in conn.execute("SELECT id FROM outbox ORDER BY id")] == ids
    assert [(r["contact_id"], r["body"]) for r in rows] == [
        (jo, "Dinner Friday, Jo? (Book club, Jo Park Park)"),
        (sam, "Dinner Friday, Sammy? (Book club, Sam Lee Lee)")]
    assert {(r["status"], r["label"], r["send_on"], r["send_at"]) for r in rows} == {
        ("draft", "Book club", TODAY.isoformat(), "18:00")}                   # each one waits for you
    assert connections.message_circle(conn, club, "Hi", TODAY, TODAY, label="New year") and \
        conn.execute("SELECT label FROM outbox ORDER BY id DESC").fetchone()[0] == "New year"
    for bad, err in (("  ", "empty"), ("Hi {nick}", "Unknown placeholder {nick}"), ("Hi {", "Unmatched")):
        with pytest.raises(UserError, match=err):
            connections.message_circle(conn, club, bad, TODAY, TODAY)
    with pytest.raises(UserError, match="past"):
        connections.message_circle(conn, club, "Hi", date(2026, 12, 1), TODAY)
    with pytest.raises(UserError, match="Nobody in Empty"):
        connections.message_circle(conn, connections.new_circle(conn, "Empty"), "Hi", TODAY, TODAY)
    with pytest.raises(UserError, match="No circle #99"):
        connections.message_circle(conn, 99, "Hi", TODAY, TODAY)


def test_message_a_circle_api_and_cli(env, capsys):
    settings, conn = env
    jo, sam, *_ = _people(conn)
    cid = connections.new_circle(conn, "Uni friends", [jo, sam])
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.post(f"/circles/{cid}/message", json={"body": "Hi"}).status_code == 401
    r = client.post(f"/circles/{cid}/message", headers=H, json={"body": "Hi {first}!", "label": "Catch-up"})
    assert r.status_code == 201 and r.json()["drafted"] == 2
    assert client.post(f"/circles/{cid}/message", headers=H, json={"body": "{oops}"}).status_code == 400
    assert cli.main(["circle", "message", str(cid), "Reunion soon, {first}?", "--on", "2099-01-02"]) == 0
    out = capsys.readouterr().out
    assert "Drafted 2 message(s) for Uni friends" in out and "crm approve" in out
    later = "SELECT COUNT(*) FROM outbox WHERE status = 'draft' AND send_on = '2099-01-02'"
    assert conn.execute(later).fetchone()[0] == 2
    assert cli.main(["circle", "message", str(cid), "Hi", "--on", "soon"]) == 1
    assert "Bad date" in capsys.readouterr().err
