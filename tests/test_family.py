"""Family links, partners sharing an anniversary, gift ideas, and what the digest and the
calendar say about them; through the modules, the API and the CLI."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import agenda, api, cli, config, db, family, gifts, manage, merge, service
from crm.errors import UserError

TODAY = date(2026, 12, 1)   # a Tuesday
TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_MY_HANDLE", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _couple(conn):
    sam = manage.add_contact(conn, "Sam Lee", "+12065550001")
    ana = manage.add_contact(conn, "Ana Lee", "+12065550002")
    return sam, ana


@pytest.mark.parametrize("word,expected", [
    ("Wife", ("partner", "wife")), ("partner", ("partner", None)), ("son", ("child", "son")),
    ("Mom", ("parent", "mom")), ("sister", ("sibling", "sister")), ("best  friend", ("other", "best friend")),
    ("other", ("other", None)),
])
def test_words(word, expected):
    assert family.parse_word(word) == expected


def test_linking_contacts_both_ways(env):
    _, conn = env
    sam, ana = _couple(conn)
    kid = manage.add_contact(conn, "Mia Lee", "+12065550003")
    manage.add_occasion(conn, kid, "birthday", "2010-12-04")
    family.add(conn, sam, "wife", other_id=ana)
    family.add(conn, sam, "daughter", other_id=kid)
    assert [(r["word"], r["name"]) for r in family.list_for(conn, sam, TODAY)] == [
        ("wife", "Ana Lee"), ("daughter", "Mia Lee")]
    assert [(r["relation"], r["name"]) for r in family.list_for(conn, ana, TODAY)] == [("partner", "Sam Lee")]
    [mia] = [r for r in family.list_for(conn, sam, TODAY) if r["name"] == "Mia Lee"]
    assert (mia["birthday"], mia["next_birthday"], mia["turns"]) == ("2010-12-04", "2026-12-04", 16)
    assert [r["relation"] for r in family.list_for(conn, kid, TODAY)] == ["parent"]
    # changing the relation changes the reverse; removing removes both
    family.edit(conn, mia["id"], relation_word="sibling")
    assert [r["relation"] for r in family.list_for(conn, kid, TODAY)] == ["sibling"]
    family.remove(conn, mia["id"])
    assert family.list_for(conn, kid, TODAY) == []


def test_relatives_who_arent_contacts(env):
    _, conn = env
    sam, _ = _couple(conn)
    rid = family.add(conn, sam, "son", name="  Leo ", birthday="2021-12-04")
    [leo] = family.list_for(conn, sam, TODAY)
    assert (leo["name"], leo["word"], leo["turns"], leo["other_id"]) == ("Leo", "son", 5, None)
    family.edit(conn, rid, name="Leo Lee", birthday="")
    [leo] = family.list_for(conn, sam, TODAY)
    assert (leo["name"], leo["birthday"]) == ("Leo Lee", None)


@pytest.mark.parametrize("kwargs,msg", [
    ({}, "Give another contact"),
    ({"name": "Leo", "other_id": 2}, "Give another contact"),
    ({"other_id": 1}, "own relative"),
    ({"other_id": 2, "birthday": "01-01"}, "their own page"),
    ({"name": "Leo", "birthday": "2021-02-30"}, "Bad date"),
])
def test_bad_links(env, kwargs, msg):
    _, conn = env
    _couple(conn)
    with pytest.raises(UserError, match=msg):
        family.add(conn, 1, "son", **kwargs)


def test_no_double_links_or_groups(env):
    _, conn = env
    sam, ana = _couple(conn)
    family.add(conn, sam, "partner", other_id=ana)
    with pytest.raises(UserError, match="already linked"):
        family.add(conn, ana, "partner", other_id=sam)
    group = manage.add_contact(conn, "Book club", "chat1", kind="group")
    with pytest.raises(UserError, match="people, not group chats"):
        family.add(conn, sam, "other", other_id=group)


# ---------- partners sharing an anniversary ----------

def _anniversaries(conn, cid):
    return [(o["month"], o["day"], o["year"], o["shared_from"] is not None)
            for o in manage.list_occasions(conn, cid) if o["kind"] == "anniversary"]


def test_the_partner_without_one_gets_it_and_it_follows(env):
    settings, conn = env
    sam, ana = _couple(conn)
    occ = manage.add_occasion(conn, sam, "anniversary", "2015-12-05")
    family.add(conn, sam, "wife", other_id=ana)
    assert _anniversaries(conn, ana) == [(12, 5, 2015, True)]
    ids = service.plan_drafts(conn, settings, date(2026, 12, 3))
    assert sorted(r["name"] for r in service.list_outbox(conn) if r["id"] in ids) == ["Ana Lee", "Sam Lee"]
    # the date moves: the copy follows, and its old draft is skipped
    manage.edit_occasion(conn, occ, when="2015-12-06")
    assert _anniversaries(conn, ana) == [(12, 6, 2015, True)]
    assert {r["status"] for r in service.list_outbox(conn) if r["name"] == "Ana Lee"} == {"skipped"}
    with pytest.raises(UserError, match="shared from Sam Lee"):
        copy = next(o for o in manage.list_occasions(conn, ana) if o["kind"] == "anniversary")
        manage.edit_occasion(conn, copy["id"], when="01-01")
    manage.edit_occasion(conn, copy["id"], lead_days=5)   # other fields are fine


def test_turning_sharing_off_and_removing_the_copy(env):
    _, conn = env
    sam, ana = _couple(conn)
    manage.add_occasion(conn, sam, "anniversary", "12-05")
    rid = family.add(conn, sam, "partner", other_id=ana)
    family.edit(conn, rid, share_anniversary=False)
    assert _anniversaries(conn, ana) == []
    family.edit(conn, rid, share_anniversary=True)
    copy = next(o for o in manage.list_occasions(conn, ana) if o["kind"] == "anniversary")
    manage.remove_occasion(conn, copy["id"])        # removing it turns sharing off for both
    assert _anniversaries(conn, ana) == []
    assert [r["share_anniversary"] for r in family.list_for(conn, ana, TODAY)] == [False]


def test_their_own_anniversary_wins_and_unlinking_takes_the_copy_away(env):
    _, conn = env
    sam, ana = _couple(conn)
    manage.add_occasion(conn, sam, "anniversary", "12-05")
    rid = family.add(conn, sam, "partner", other_id=ana)
    manage.add_occasion(conn, ana, "anniversary", "12-07")
    assert _anniversaries(conn, ana) == [(12, 7, None, False)]
    manage.remove_occasion(conn, next(o["id"] for o in manage.list_occasions(conn, ana)))
    assert _anniversaries(conn, ana) == [(12, 5, None, True)]   # back to sharing Sam's
    family.remove(conn, rid)
    assert _anniversaries(conn, ana) == []


def test_removing_the_original_removes_the_copy_and_skips_its_drafts(env):
    settings, conn = env
    sam, ana = _couple(conn)
    occ = manage.add_occasion(conn, sam, "anniversary", "12-05")
    family.add(conn, sam, "partner", other_id=ana)
    service.plan_drafts(conn, settings, date(2026, 12, 3))
    manage.remove_occasion(conn, occ)
    assert _anniversaries(conn, ana) == []
    assert {r["status"] for r in service.list_outbox(conn)} == {"skipped"}


# ---------- gift ideas ----------

def test_gift_ideas(env):
    _, conn = env
    sam, _ = _couple(conn)
    a = gifts.add(conn, sam, " the new  Le Guin book ")
    b = gifts.add(conn, sam, "a green scarf")
    gifts.edit(conn, a, given=True, given_on=date(2026, 11, 2))
    assert [(r["body"], r["given_on"]) for r in gifts.list_for(conn, sam)] == [
        ("a green scarf", None), ("the new Le Guin book", "2026-11-02")]
    gifts.edit(conn, a, given=False)
    gifts.edit(conn, b, text="a blue scarf")
    assert [r["body"] for r in gifts.list_for(conn, sam)] == ["the new Le Guin book", "a blue scarf"]
    gifts.remove(conn, a)
    with pytest.raises(UserError, match="empty"):
        gifts.add(conn, sam, "  ")
    with pytest.raises(UserError, match="No gift idea"):
        gifts.remove(conn, a)


def test_gift_nudges_two_weeks_then_one_week_once_each(env):
    _, conn = env
    sam, ana = _couple(conn)
    manage.add_occasion(conn, sam, "birthday", "12-15")
    manage.add_occasion(conn, ana, "birthday", "12-16")          # no ideas: no nudge
    gifts.add(conn, sam, "a scarf")
    gifts.add(conn, sam, "concert tickets")
    assert gifts.digest(conn, date(2026, 11, 30)) == ""           # 15 days out
    first = gifts.digest(conn, TODAY)                              # 14 days out
    assert first == "Gift ideas:\n- Sam Lee's birthday is in 14 days (Tue Dec 15): a scarf; concert tickets"
    assert gifts.digest(conn, date(2026, 12, 2)) == ""            # shown once
    assert "in 7 days" in gifts.digest(conn, date(2026, 12, 8))
    assert gifts.digest(conn, date(2026, 12, 9)) == ""
    assert gifts.digest(conn, date(2026, 12, 15)) == ""           # both stages done


def test_a_late_first_nudge_covers_both_and_given_ideas_drop_out(env):
    _, conn = env
    sam, _ = _couple(conn)
    manage.add_occasion(conn, sam, "birthday", "12-05")
    idea = gifts.add(conn, sam, "a scarf")
    assert "is in 4 days" in gifts.digest(conn, TODAY)
    assert gifts.digest(conn, date(2026, 12, 2)) == ""
    gifts.edit(conn, idea, given=True)
    assert gifts.coming_up(conn, TODAY) == []
    assert gifts.digest(conn, TODAY, record=False) == ""


# ---------- digest and calendar ----------

def test_family_digest(env):
    _, conn = env
    sam, ana = _couple(conn)
    family.add(conn, sam, "son", name="Leo", birthday="2021-12-04")
    family.add(conn, ana, "niece", name="Ivy", birthday="12-02")
    family.add(conn, sam, "dad", name="Bob", birthday="12-20")     # too far
    assert family.digest(conn, TODAY) == ("Family:\n- Ana Lee's niece Ivy has a birthday tomorrow\n"
                                          "- Sam Lee's son Leo turns 5 on Fri Dec 4")
    assert family.digest(conn, date(2026, 12, 4)) == "Family:\n- Sam Lee's son Leo turns 5 today"


def test_run_daily_includes_family_and_gifts(env, capsys):
    _, conn = env
    sam, _ = _couple(conn)
    family.add(conn, sam, "son", name="Leo", birthday="2021-12-04")
    manage.add_occasion(conn, sam, "birthday", "12-10")
    gifts.add(conn, sam, "a scarf")
    cli.main(["--today", "2026-12-01", "run-daily"])
    out = capsys.readouterr().out
    assert "Family:\n- Sam Lee's son Leo turns 5 on Fri Dec 4" in out
    assert "Gift ideas:\n- Sam Lee's birthday is in 9 days (Thu Dec 10): a scarf" in out


def test_calendar_shows_relatives_and_gift_counts(env):
    _, conn = env
    sam, _ = _couple(conn)
    family.add(conn, sam, "son", name="Leo", birthday="2021-12-04")
    manage.add_occasion(conn, sam, "birthday", "12-10")
    gifts.add(conn, sam, "a scarf")
    found = [e for e in agenda.events(conn, TODAY, date(2026, 12, 31), TODAY) if e["kind"] == "birthday"]
    assert [(e["day"], e["name"], e.get("detail"), e.get("gift_ideas")) for e in found] == [
        ("2026-12-04", "Sam Lee’s son Leo", "turns 5", None), ("2026-12-10", "Sam Lee", None, 1)]
    assert agenda.describe(found[1]) == "Sam Lee: Birthday (1 gift idea)"


def test_merge_moves_family_and_gifts(env):
    _, conn = env
    sam, ana = _couple(conn)
    dupe = manage.add_contact(conn, "Sam L", "+12065550009")
    family.add(conn, dupe, "wife", other_id=ana)
    family.add(conn, dupe, "son", name="Leo")
    gifts.add(conn, dupe, "a scarf")
    assert "1 gift idea(s)" in merge.plan(conn, sam, dupe)["moves"]
    merge.merge(conn, sam, dupe)
    assert [(r["word"], r["name"]) for r in family.list_for(conn, sam, TODAY)] == [("wife", "Ana Lee"), ("son", "Leo")]
    assert [(r["word"], r["name"]) for r in family.list_for(conn, ana, TODAY)] == [("partner", "Sam Lee")]
    assert [r["body"] for r in gifts.list_for(conn, sam)] == ["a scarf"]


def test_merging_two_linked_people_drops_the_link_to_yourself(env):
    _, conn = env
    sam, ana = _couple(conn)
    family.add(conn, sam, "partner", other_id=ana)
    merge.merge(conn, sam, ana)
    assert family.list_for(conn, sam, TODAY) == []


# ---------- API and CLI ----------

def test_api(env):
    settings, conn = env
    sam, ana = _couple(conn)
    manage.add_occasion(conn, sam, "anniversary", "2015-12-05")
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    for method, path in [("get", f"/contacts/{sam}/family"), ("post", f"/contacts/{sam}/family"),
                         ("patch", "/family/1"), ("delete", "/family/1"), ("get", f"/contacts/{sam}/gifts"),
                         ("post", f"/contacts/{sam}/gifts"), ("patch", "/gifts/1"), ("delete", "/gifts/1")]:
        assert getattr(client, method)(path).status_code == 401, path
    made = client.post(f"/contacts/{sam}/family", json={"relation": "wife", "other_id": ana}, headers=H).json()
    assert (made["word"], made["name"], made["share_anniversary"]) == ("wife", "Ana Lee", True)
    detail = client.get(f"/contacts/{ana}", headers=H).json()
    [ann] = [o for o in detail["occasions"] if o["kind"] == "anniversary"]
    assert ann["shared_from_contact"] == {"id": sam, "name": "Sam Lee"}
    r = client.patch(f"/family/{made['id']}", json={"share_anniversary": False}, headers=H).json()
    assert r["share_anniversary"] is False
    assert client.patch(f"/family/{made['id']}", json={}, headers=H).status_code == 400
    assert client.delete("/family/999", headers=H).status_code == 404
    gift = client.post(f"/contacts/{sam}/gifts", json={"body": "a scarf"}, headers=H).json()
    assert client.patch(f"/gifts/{gift['id']}", json={"given": True, "given_on": "2026-11-30"},
                        headers=H).json()["given_on"] == "2026-11-30"
    assert client.get(f"/contacts/{sam}/gifts", headers=H).json()["ideas"][0]["body"] == "a scarf"
    assert client.delete(f"/gifts/{gift['id']}", headers=H).json() == {"removed": gift["id"]}


def test_cli(env, capsys):
    _, conn = env
    sam, ana = _couple(conn)
    run = lambda *a: (cli.main(["--today", "2026-12-01", *a]), capsys.readouterr().out)  # noqa: E731
    assert run("family", "add", str(sam), "wife", "--contact", str(ana))[1] == "Added family link 1\n"
    run("family", "add", str(sam), "son", "--name", "Leo", "--birthday", "2021-12-04")
    out = run("family", "list", str(sam))[1]
    assert "[1] wife: Ana Lee (#2)   shares an anniversary" in out
    assert "[3] son: Leo   birthday 2021-12-04, turns 5" in out
    run("family", "edit", "1", "--no-share")
    assert "anniversary not shared" in run("family", "list", str(sam))[1]
    run("gift", "add", str(sam), "a scarf")
    manage.add_occasion(conn, sam, "birthday", "12-10")
    assert "Sam Lee (#1): birthday in 9 day(s)" in run("gift", "list")[1]
    run("gift", "given", "1")
    assert "[1] a scarf   (given 2026-12-01)" in run("gift", "list", str(sam))[1]
    run("family", "remove", "3")
    assert "Leo" not in run("family", "list", str(sam))[1]
