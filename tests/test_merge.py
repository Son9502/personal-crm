"""Importing from the Contacts app (faked: no Apple events in tests), suggesting likely
duplicates, and merging two people into one, through the modules, the API and the CLI."""

import json
import subprocess
from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, maccontacts, manage, merge, notes, reminders, service, tags, vcard
from crm.errors import UserError

TODAY = date(2026, 12, 1)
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


# ---------- the Contacts app ----------

PEOPLE = [
    {"name": "Ada Lovelace", "first": "Ada", "last": "Lovelace", "nickname": "Addie", "company": False,
     "birthday": "1990-12-10", "phones": [["+1 (206) 555-0101", "_$!<Mobile>!$_"], ["206 555 0199", "work"]],
     "emails": [["ada@example.com", "_$!<Home>!$_"]],
     "dates": [["_$!<Anniversary>!$_", "2015-06-20"], ["Met", "2010-01-01"]], "groups": ["Family", "Book; club"]},
    {"name": "Bo Diddley", "first": "Bo", "last": "Diddley", "nickname": None, "company": False,
     "birthday": "1604-03-05", "phones": [["2065550202", ""]], "emails": [], "dates": [], "groups": []},
    {"name": "Acme Corp", "first": None, "last": None, "nickname": None, "company": True,
     "birthday": None, "phones": [["2065550303", "work"]], "emails": [], "dates": [], "groups": []},
]


def _runner(stdout="", returncode=0, stderr=""):
    calls = []

    def run(cmd, **kw):
        calls.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, returncode, stdout, stderr)
    run.calls = calls
    return run


def test_contacts_app_becomes_vcard_the_importer_reads():
    run = _runner(json.dumps(PEOPLE))
    text, count = maccontacts.read_vcard(run)
    assert count == 3
    cmd, kw = run.calls[0]
    assert cmd[:3] == ["osascript", "-l", "JavaScript"] and kw["timeout"] == maccontacts.TIMEOUT
    ada, bo, acme = vcard.parse(text)
    assert (ada.name, ada.first_name, ada.last_name, ada.nickname) == ("Ada Lovelace", "Ada", "Lovelace", "Addie")
    assert (ada.birthday, ada.anniversary) == ("1990-12-10", "2015-06-20")
    assert ada.groups == ["Family", "Book; club"]
    assert vcard._handles(ada) == ["+12065550101", "+12065550199", "ada@example.com"]
    assert bo.birthday == "03-05"           # Apple's 1604 = no year
    assert acme.company


def test_tests_can_never_reach_the_real_contacts_app(monkeypatch):
    monkeypatch.setattr(maccontacts.sys, "platform", "darwin")
    with pytest.raises(RuntimeError, match="real Contacts app"):
        maccontacts.read()   # conftest.py's block, not osascript


def test_the_script_asks_only_for_these_fields():
    script = maccontacts._SCRIPT
    for never in ("note", "address", "image", "jobTitle", "socialProfile", "instantMessage"):
        assert never not in script
    for wanted in ("name()", "birthDate()", "phones.value()", "emails.value()", "customDates.value()"):
        assert wanted in script


@pytest.mark.parametrize("stderr,expected", [
    ("execution error: Not authorized to send Apple events to Contacts. (-1743)", "Automation"),
    ("Contacts got an error: Application isn't running. (-600)", "open the Contacts app"),
    ("something odd", "something odd"),
])
def test_contacts_app_errors_say_what_to_do(stderr, expected):
    with pytest.raises(UserError, match=expected):
        maccontacts.read(_runner(returncode=1, stderr=stderr))


def test_contacts_app_timeout_and_garbage():
    def slow(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])
    with pytest.raises(UserError, match="longer than"):
        maccontacts.read(slow)
    with pytest.raises(UserError, match="unexpected"):
        maccontacts.read(_runner("not json"))


def test_only_new_people_or_only_people_you_have(env):
    _, conn = env
    manage.add_contact(conn, "Ada L", "+12065550101")
    text, _ = maccontacts.read_vcard(_runner(json.dumps(PEOPLE)))
    new = vcard.preview(conn, text, who="new")
    assert [(r["name"], r["status"]) for r in new["cards"]] == [("Bo Diddley", "new"), ("Acme Corp", "skip")]
    assert vcard.preview(conn, text)["shown"] == 3
    with pytest.raises(UserError, match="who must be"):
        vcard.preview(conn, text, who="some")
    plan = vcard.preview(conn, text, who="existing")
    assert plan["total"] == 3
    assert [(r["name"], r["status"]) for r in plan["cards"]] == [("Ada Lovelace", "update")]
    assert "birthday 1990-12-10" in plan["cards"][0]["changes"]
    vcard.apply(conn, text, [plan["cards"][0]["index"]])
    assert [o["kind"] for o in manage.list_occasions(conn)] == ["anniversary", "birthday"]
    assert len(manage.list_contacts(conn)) == 1


def test_api_reads_the_contacts_app(env, monkeypatch):
    settings, conn = env
    monkeypatch.setattr(maccontacts, "_run", _runner(json.dumps(PEOPLE)))
    monkeypatch.setattr(maccontacts.sys, "platform", "darwin")
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.post("/import/mac-contacts").status_code == 401
    body = client.post("/import/mac-contacts", headers=H).json()
    assert body["count"] == 3 and body["text"].startswith("BEGIN:VCARD")
    manage.add_contact(conn, "Ada L", "+12065550101")
    r = client.post("/import/vcard/preview", json={"text": body["text"], "who": "existing"}, headers=H)
    assert [c["status"] for c in r.json()["cards"]] == ["update"]


def test_cli_from_contacts(env, monkeypatch, capsys):
    _, conn = env
    monkeypatch.setattr(maccontacts, "_run", _runner(json.dumps(PEOPLE)))
    monkeypatch.setattr(maccontacts.sys, "platform", "darwin")
    assert cli.main(["--today", "2026-12-01", "import-vcard", "--from-contacts", "--yes"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Contacts app: 3 card(s)")
    assert "Added 2" in out
    assert cli.main(["--today", "2026-12-01", "import-vcard", "--from-contacts", "--new-only",
                     "--yes"]) == 0
    out = capsys.readouterr().out
    assert "people you don't have yet" in out and "Nothing to import." in out
    assert cli.main(["import-vcard"]) != 0   # neither a file nor --from-contacts
    assert "--from-contacts" in capsys.readouterr().err


# ---------- duplicates ----------

def _add(conn, name, handle, birthday=None, nickname=None):
    cid = manage.add_contact(conn, name, handle, nickname=nickname)
    if birthday:
        manage.add_occasion(conn, cid, "birthday", birthday)
    return cid


def _pairs(conn):
    return [({d["a"]["name"], d["b"]["name"]}, d["reasons"]) for d in merge.suggest(conn)]


@pytest.mark.parametrize("one,two,reason", [
    (("Sam Lee",), ("sam  lee",), "same name"),
    (("José García",), ("Jose Garcia",), "same name"),
    (("Lee Sam",), ("Sam Lee",), "words in another order"),
    (("Sam Lee",), ("Sam L.",), "an initial"),
    (("Jonathan Smith",), ("Jonathon Smith",), "nearly the same"),
    (("Robert Brown", None, "Bob"), ("Bob Brown",), "nickname"),
])
def test_suggestions(env, one, two, reason):
    _, conn = env
    _add(conn, one[0], "+12065550001", *one[1:])
    _add(conn, two[0], "+12065550002", *two[1:])
    [(names, reasons)] = _pairs(conn)
    assert names == {one[0], two[0]}
    assert any(reason in r for r in reasons)


def test_birthdays_tip_the_balance(env):
    _, conn = env
    _add(conn, "Sam", "+12065550001", "1990-04-01")
    _add(conn, "Sam Lee", "+12065550002", "04-01")
    _add(conn, "Sam Park", "+12065550003")                    # just another Sam
    _add(conn, "Jon Smith", "+12065550004", "05-05")
    _add(conn, "John Smith", "+12065550005", "09-09")         # different birthdays
    assert _pairs(conn) == [({"Sam", "Sam Lee"}, ["same first name, one has no last name", "same birthday"])]


def test_not_duplicates_hides_a_pair(env):
    _, conn = env
    a = _add(conn, "Sam Lee", "+12065550001")
    b = _add(conn, "Sam Lee", "+12065550002")
    merge.not_duplicates(conn, b, a)
    assert merge.suggest(conn) == []
    merge.not_duplicates(conn, a, b, undo=True)
    assert len(merge.suggest(conn)) == 1
    with pytest.raises(UserError, match="same contact"):
        merge.not_duplicates(conn, a, a)


def test_suggests_keeping_the_one_with_more_history(env):
    _, conn = env
    _add(conn, "Sam Lee", "+12065550001")
    b = _add(conn, "Sam Lee", "+12065550002")
    notes.add_note(conn, b, "Moved to Denver", TODAY)
    assert merge.suggest(conn)[0]["keep"] == b


# ---------- merging ----------

def _pair(conn):
    keep = _add(conn, "Sam Lee", "+12065550001", "12-10")
    other = _add(conn, "Sam L", "sam@example.com", "1990-12-10", nickname="Sammy")
    manage.set_other_handles(conn, other, ["+12065550009"])
    manage.add_occasion(conn, other, "anniversary", "2015-06-20")
    manage.edit_contact(conn, other, notes="Likes jazz")
    notes.add_note(conn, other, "New job", TODAY)
    notes.add_touch(conn, other, TODAY, "call")
    reminders.add(conn, other, "Ask about the job", date(2026, 12, 5), TODAY)
    tags.tag_contacts(conn, "family", [other])
    tags.tag_contacts(conn, "close", [keep, other])
    return keep, other


def test_plan_says_what_moves_and_what_is_kept(env):
    _, conn = env
    keep, other = _pair(conn)
    p = merge.plan(conn, keep, other)
    assert p["keep"]["id"] == keep and p["other"]["id"] == other
    assert "nickname: Sammy" in p["moves"]
    assert "numbers / emails: sam@example.com, +12065550009" in p["moves"]
    assert "anniversary (Jun 20, 2015)" in p["moves"]
    assert "the year for their birthday (1990)" in p["moves"]
    assert "tags: family" in p["moves"]
    assert "1 note(s)" in p["moves"] and "1 reminder(s)" in p["moves"]
    assert manage.get_contact(conn, other)  # nothing changed


def test_merge_moves_everything(env):
    settings, conn = env
    keep, other = _pair(conn)
    service.write_message(conn, other, "Coffee?", date(2026, 12, 3), TODAY)
    merge.merge(conn, keep, other)
    with pytest.raises(UserError):
        manage.get_contact(conn, other)
    c = manage.get_contact(conn, keep)
    assert (c["name"], c["handle"], c["nickname"], c["notes"]) == ("Sam Lee", "+12065550001", "Sammy", "Likes jazz")
    assert manage.extra_handles(conn, keep) == ["sam@example.com", "+12065550009"]
    occ = {o["kind"]: o for o in manage.list_occasions(conn, keep)}
    assert (occ["birthday"]["month"], occ["birthday"]["day"], occ["birthday"]["year"]) == (12, 10, 1990)
    assert occ["anniversary"]["year"] == 2015
    assert tags.tags_by_contact(conn)[keep] == ["close", "family"]
    assert len(notes.timeline(conn, keep)) == 2
    assert [r["body"] for r in reminders.list_reminders(conn, TODAY, contact_id=keep)] == ["Ask about the job"]
    assert [r["body"] for r in service.list_outbox(conn) if r["contact_id"] == keep] == ["Coffee?"]


def test_yours_wins_and_their_clashing_messages_are_skipped(env):
    settings, conn = env
    keep = _add(conn, "Sam Lee", "+12065550001", "12-10")
    other = _add(conn, "Sam Lee", "+12065550002", "12-12")
    manage.edit_contact(conn, keep, nickname="Sam")
    manage.edit_contact(conn, other, nickname="Sammy")
    service.plan_drafts(conn, settings, date(2026, 12, 9))     # a draft for each birthday
    p = merge.plan(conn, keep, other)
    assert "birthday: keeping Dec 10, not Dec 12" in p["kept"]
    assert "nickname: keeping Sam, not Sammy" in p["kept"]
    merge.merge(conn, keep, other)
    assert manage.get_contact(conn, keep)["nickname"] == "Sam"
    rows = [r for r in service.list_outbox(conn) if r["contact_id"] == keep]
    assert sorted((r["send_on"], r["status"]) for r in rows) == [("2026-12-10", "draft"), ("2026-12-12", "draft")]


def test_same_day_message_kept_as_history_only(env):
    settings, conn = env
    keep = _add(conn, "Sam Lee", "+12065550001", "12-10")
    other = _add(conn, "Sam Lee", "+12065550002", "12-10")
    service.plan_drafts(conn, settings, date(2026, 12, 9))
    merge.merge(conn, keep, other)
    rows = sorted((r["status"], r["label"]) for r in service.list_outbox(conn) if r["contact_id"] == keep)
    assert rows == [("draft", "Birthday"), ("skipped", "Birthday")]
    service.plan_drafts(conn, settings, date(2026, 12, 9))     # no new duplicate
    assert len([r for r in service.list_outbox(conn) if r["contact_id"] == keep]) == 2


def test_tag_holidays_follow_the_merged_tags(env):
    settings, conn = env
    keep = _add(conn, "Sam Lee", "+12065550001")
    other = _add(conn, "Sam L", "+12065550002")
    tags.assign(conn, "Christmas", ["family"])
    tags.tag_contacts(conn, "family", [other])
    merge.merge(conn, keep, other)
    assert [(o["label"], o["source"]) for o in manage.list_occasions(conn, keep)] == [("Christmas", "tag")]


def test_personal_holiday_message_clash(env):
    _, conn = env
    from crm import messages
    keep = _add(conn, "Sam Lee", "+12065550001")
    other = _add(conn, "Sam L", "+12065550002")
    messages.add(conn, "Christmas", "Merry Christmas Sam!", contact_id=keep)
    messages.add(conn, "Christmas", "Merry Xmas Sammy!", contact_id=other)
    p = merge.plan(conn, keep, other)
    assert any("Christmas message is dropped" in k for k in p["kept"])
    merge.merge(conn, keep, other)
    bodies = [r[0] for r in conn.execute("SELECT body FROM messages WHERE contact_id = ?", (keep,))]
    assert bodies == ["Merry Christmas Sam!"]


def test_cant_merge_groups_or_the_same_person(env):
    _, conn = env
    a = _add(conn, "Sam Lee", "+12065550001")
    g = manage.add_contact(conn, "Book club", "chat123", kind="group")
    with pytest.raises(UserError, match="same contact"):
        merge.plan(conn, a, a)
    with pytest.raises(UserError, match="Only people"):
        merge.merge(conn, a, g)


def test_a_failed_merge_changes_nothing(env, monkeypatch):
    _, conn = env
    keep, other = _pair(conn)

    def boom(_conn):
        raise RuntimeError("disk full")
    monkeypatch.setattr(merge.tags, "sync", boom)
    with pytest.raises(RuntimeError):
        merge.merge(conn, keep, other)
    assert manage.get_contact(conn, other)["nickname"] == "Sammy"
    assert manage.extra_handles(conn, keep) == []
    assert len(manage.list_occasions(conn, other)) == 2


def test_api(env):
    settings, conn = env
    keep, other = _pair(conn)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    for method, path in [("get", "/contacts/duplicates"), ("post", "/contacts/duplicates/dismiss"),
                         ("get", f"/contacts/{keep}/merge/{other}"), ("post", f"/contacts/{keep}/merge")]:
        assert getattr(client, method)(path).status_code == 401, path
    [d] = client.get("/contacts/duplicates", headers=H).json()
    assert {d["a"]["id"], d["b"]["id"]} == {keep, other}
    plan = client.get(f"/contacts/{keep}/merge/{other}", headers=H).json()
    assert "nickname: Sammy" in plan["moves"]
    assert client.get(f"/contacts/{keep}/merge/999", headers=H).status_code == 404
    done = client.post(f"/contacts/{keep}/merge", json={"other_id": other}, headers=H).json()
    assert done["contact"]["nickname"] == "Sammy"
    assert done["contact"]["other_handles"] == ["sam@example.com", "+12065550009"]
    assert client.get(f"/contacts/{other}", headers=H).status_code == 404
    a = _add(conn, "Kim Ho", "+12065550021")
    b = _add(conn, "Kim Ho", "+12065550022")
    assert client.post("/contacts/duplicates/dismiss", json={"a": a, "b": b}, headers=H).status_code == 200
    assert client.get("/contacts/duplicates", headers=H).json() == []


def test_cli(env, capsys):
    _, conn = env
    keep, other = _pair(conn)
    cli.main(["contact", "duplicates"])
    out = capsys.readouterr().out
    assert "Sam Lee" in out and "Sam L" in out and "crm contact merge" in out
    assert cli.main(["contact", "merge", str(keep), str(other), "--yes"]) == 0
    out = capsys.readouterr().out
    assert "+ nickname: Sammy" in out and f"Merged into #{keep} Sam Lee" in out
    with pytest.raises(UserError):
        manage.get_contact(conn, other)
