"""The contact that's you: found from your own number (CRM_MY_HANDLE) or marked by hand.
You get no drafts, reach-out reminders, tidy-up or merge suggestions and aren't in the
Report, but you can still write to yourself. Also: taking a tag off several people."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import activity, agenda, api, cli, config, db, manage, merge, reminders, service, tags, tidy, today
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
TODAY = date(2026, 12, 13)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.setenv("CRM_MY_HANDLE", "(206) 555-0100")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _reopen(settings, conn):
    conn.close()
    return db.connect(settings)


# ---------- which contact is you ----------

def test_found_from_your_own_number(env):
    settings, conn = env
    sam = manage.add_contact(conn, "Sam Lee", "+12065550101")
    me = manage.add_contact(conn, "Alex Morgan", "+12065550100")         # same number, another format
    assert manage.me_id(conn) is None                                    # found when the database opens
    conn = _reopen(settings, conn)
    assert manage.me_id(conn) == me
    rows = {r["id"]: r["is_me"] for r in manage.list_contacts(conn)}
    assert rows == {sam: 0, me: 1}
    conn.close()


def test_found_from_another_of_your_numbers(env):
    settings, conn = env
    me = manage.add_contact(conn, "Alex Morgan", "alex@example.com", other_handles=["+12065550100"])
    conn = _reopen(settings, conn)
    assert manage.me_id(conn) == me
    conn.close()


def test_marking_by_hand_and_not_me(env):
    settings, conn = env
    auto = manage.add_contact(conn, "Alex Morgan", "+12065550100")
    conn = _reopen(settings, conn)
    other = manage.add_contact(conn, "Alex M.", "+12065550177")
    manage.set_me(conn, other)                                           # only one is you
    assert manage.me_id(conn) == other
    conn = _reopen(settings, conn)
    assert manage.me_id(conn) == other                                   # not taken back
    manage.set_me(conn, other, False)
    conn = _reopen(settings, conn)
    assert manage.me_id(conn) is None                                    # you said the first isn't you either
    manage.set_me(conn, auto)
    assert manage.me_id(conn) == auto
    group = manage.add_contact(conn, "Book club", "iMessage;+;chat1", kind="group")
    with pytest.raises(UserError, match="group chat"):
        manage.set_me(conn, group)
    conn.close()


# ---------- what changes for you ----------

def test_no_drafts_for_you_but_your_birthday_shows(env):
    settings, conn = env
    me = manage.add_contact(conn, "Alex Morgan", "+12065550100")
    sam = manage.add_contact(conn, "Sam Lee", "+12065550101")
    manage.add_occasion(conn, me, "birthday", "12-15")
    manage.add_occasion(conn, sam, "birthday", "12-15")
    manage.set_me(conn, me)
    made = service.plan_drafts(conn, settings, TODAY)
    assert {service.get_message(conn, i)["contact_id"] for i in made} == {sam}
    [yours] = [e for e in agenda.events(conn, date(2026, 12, 15), date(2026, 12, 15), TODAY) if e.get("me")]
    assert (yours["name"], yours["kind"]) == ("You", "birthday")
    [mine] = [o for o in today.occasions(conn, date(2026, 12, 15)) if o.get("me")]
    assert (mine["plan"], mine["act"]) == ("you", False)


def test_not_in_the_report_reach_out_tidy_or_duplicates(env):
    _, conn = env
    me = manage.add_contact(conn, "Alex Morgan", "+12065550100")
    twin = manage.add_contact(conn, "Alex Morgan", "+12065550102")       # looks like a duplicate of you
    for cid in (me, twin):
        conn.execute("INSERT INTO contact_stats (contact_id, last_sent_at) VALUES (?, '2024-01-01 10:00:00')", (cid,))
    conn.execute("UPDATE contacts SET created_at = '2020-01-01 10:00:00'")
    conn.commit()
    reminders.set_contact_every(conn, me, 7)
    reminders.set_contact_every(conn, twin, 7)
    assert {p["id"] for p in activity.report(conn, TODAY)["people"]} == {me, twin}
    assert {r["id"] for r in reminders.due(conn, TODAY)} == {me, twin}
    assert {r["contact_id"] for r in tidy.archive_candidates(conn, TODAY)} == {me, twin}
    assert merge.suggest(conn)
    manage.set_me(conn, me)
    assert {p["id"] for p in activity.report(conn, TODAY)["people"]} == {twin}
    assert {r["id"] for r in reminders.due(conn, TODAY)} == {twin}
    assert {r["contact_id"] for r in tidy.archive_candidates(conn, TODAY)} == {twin}
    assert merge.suggest(conn) == []
    assert me not in {r["id"] for r in service.stale_contacts(conn, 30)}


def test_you_can_still_write_to_yourself(env):
    settings, conn = env
    me = manage.add_contact(conn, "Alex Morgan", "+12065550100")
    manage.set_me(conn, me)
    mid = service.write_message(conn, me, "test send", TODAY, TODAY)
    assert service.set_status(conn, mid, "approved")
    assert service.send_now(conn, settings, mid, TODAY) == "dry run"


# ---------- the web app and the CLI ----------

def test_api(env):
    settings, conn = env
    me = manage.add_contact(conn, "Alex Morgan", "+12065550100")
    sam = manage.add_contact(conn, "Sam Lee", "+12065550101", notes="climbing buddy")
    manage.add_occasion(conn, sam, "birthday", "03-04")
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    rows = {c["id"]: c for c in client.get("/contacts", headers=H).json()}
    assert (rows[me]["is_me"], rows[sam]["is_me"]) == (True, False)   # found when the app opened
    assert (rows[me]["has_birthday"], rows[sam]["has_birthday"]) == (False, True)
    assert rows[sam]["notes"] == "climbing buddy"
    assert client.post(f"/contacts/{sam}/me", json={"me": True}).status_code == 401
    got = client.post(f"/contacts/{sam}/me", json={"me": True}, headers=H).json()
    assert got["is_me"] is True and client.get(f"/contacts/{me}", headers=H).json()["is_me"] is False
    assert client.post(f"/contacts/{sam}/me", json={"me": False}, headers=H).json()["is_me"] is False


def test_cli(env, capsys):
    _, conn = env
    me = manage.add_contact(conn, "Alex Morgan", "+12065550177")
    assert cli.main(["contact", "me"]) == 0
    assert "No contact is you yet" in capsys.readouterr().out
    assert cli.main(["contact", "me", str(me)]) == 0
    assert f"#{me} Alex Morgan is you" in capsys.readouterr().out
    cli.main(["contact", "list"])
    assert "Alex Morgan (you)" in capsys.readouterr().out
    assert cli.main(["contact", "me", str(me), "--not"]) == 0
    assert "isn't you" in capsys.readouterr().out


def test_taking_a_tag_off_several_people(env):
    settings, conn = env
    ids = [manage.add_contact(conn, f"Person {i}", f"+1206555020{i}") for i in range(4)]
    tags.tag_contacts(conn, "work", ids)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    r = client.post("/tags/work/contacts/remove", json={"contact_ids": ids[:3]}, headers=H)
    assert r.json()["untagged"] == 3
    assert [m["id"] for m in client.get("/tags/work/contacts", headers=H).json()] == [ids[3]]
    assert client.post("/tags/work/contacts/remove", json={"contact_ids": ids}).status_code == 401


# ---------- a couple's shared anniversary, shown once ----------

def test_a_shared_anniversary_is_one_event(env, capsys):
    from crm import family
    settings, conn = env
    sam = manage.add_contact(conn, "Sam Lee", "+12065550001")
    ana = manage.add_contact(conn, "Ana Lee", "+12065550002")
    manage.add_occasion(conn, sam, "anniversary", "2015-12-20")
    family.add(conn, sam, "wife", other_id=ana)
    day = date(2026, 12, 20)
    both = [e for e in agenda.events(conn, day, day, TODAY) if e["kind"] == "anniversary"]
    assert len(both) == 2                                   # each still has their own (and a message)
    [one] = [e for e in agenda.combine_shared(conn, agenda.events(conn, day, day, TODAY))
             if e["kind"] == "anniversary"]
    assert (one["name"], one["with"]["name"], one["detail"]) == ("Sam Lee", "Ana Lee", "11 years")
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    cal = client.get("/calendar", params={"start": "2026-12-20", "end": "2026-12-20"}, headers=H).json()
    assert [e["with"]["name"] for e in cal["events"] if e["kind"] == "anniversary"] == ["Ana Lee"]
    assert [e["name"] for e in today.overview(conn, date(2026, 12, 15))["coming_up"]
            if e["kind"] == "anniversary"] == ["Sam Lee"]
    cli.main(["--today", "2026-12-20", "calendar", "--days", "1"])
    assert "Sam Lee & Ana Lee: Anniversary" in capsys.readouterr().out
    manage.set_me(conn, ana)                                # you come first: "Your anniversary with Sam"
    [mine] = [e for e in agenda.combine_shared(conn, agenda.events(conn, day, day, TODAY))
              if e["kind"] == "anniversary"]
    assert (mine["name"], mine["me"], mine["with"]["name"]) == ("You", True, "Sam Lee")
