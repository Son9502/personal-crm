"""Names for a person's numbers and emails (Mobile, Home, Work, or your own words): set,
cleared, kept through edits, switching which one messages go to and merges, and brought
in from Contacts and vCards."""

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, lookup, maccontacts, manage, merge, vcard
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _sam(conn):
    return manage.add_contact(conn, "Sam Lee", "+12065550101", other_handles=["(206) 555-0199", "Sam@Example.com"])


def _names(conn, cid):
    return [manage.number_text(n) for n in manage.numbers(conn, cid)]


def test_clean_label():
    assert [manage.clean_label(x) for x in ("mobile", " IPHONE ", "cell", "home", "work", "_$!<Main>!$_",
                                           "Lagos   line", "", None)] == [
        "Mobile", "iPhone", "Mobile", "Home", "Work", "Main", "Lagos line", None, None]
    with pytest.raises(UserError, match="30 characters"):
        manage.clean_label("x" * 31)


def test_name_them_in_any_format(env):
    _, conn = env
    sam = _sam(conn)
    assert _names(conn, sam) == ["+12065550101", "(206) 555-0199", "Sam@Example.com"]
    manage.set_handle_labels(conn, sam, {"206-555-0101": "mobile", "sam@example.com": "Work email",
                                         "+1 206 555 0199": "home"})
    assert _names(conn, sam) == ["Mobile: +12065550101", "Home: (206) 555-0199", "Work email: Sam@Example.com"]
    n = manage.numbers(conn, sam)
    assert [(x["main"], x["kind"]) for x in n] == [(True, "phone"), (False, "phone"), (False, "email")]
    manage.set_handle_labels(conn, sam, {"+12065550199": ""})                # empty takes it off
    assert _names(conn, sam)[1] == "(206) 555-0199"
    with pytest.raises(UserError, match="isn't one of Sam Lee's"):
        manage.set_handle_labels(conn, sam, {"+19995550000": "Mobile"})
    chat = manage.add_contact(conn, "Book club", "chat123456", kind="group")
    with pytest.raises(UserError, match="Group chats"):
        manage.set_handle_labels(conn, chat, {"chat123456": "Main"})
    assert manage.numbers(conn, chat) == []


def test_only_missing_leaves_names_alone(env):
    _, conn = env
    sam = _sam(conn)
    manage.set_handle_labels(conn, sam, {"+12065550101": "iPhone"})
    manage.set_handle_labels(conn, sam, {"+12065550101": "Mobile", "+12065550199": "Home", "sam@example.com": ""},
                             only_missing=True)
    assert _names(conn, sam)[:2] == ["iPhone: +12065550101", "Home: (206) 555-0199"]


def test_names_stay_with_their_number(env):
    _, conn = env
    sam = _sam(conn)
    manage.set_handle_labels(conn, sam, {"+12065550101": "Mobile", "+12065550199": "Home"})
    manage.set_send_to(conn, sam, "+1 206 555 0199")                        # the home one becomes main
    assert _names(conn, sam) == ["Home: (206) 555-0199", "Mobile: +12065550101", "Sam@Example.com"]
    manage.edit_contact(conn, sam, other_handles=["+12065550101"])          # the email is dropped
    assert _names(conn, sam) == ["Home: (206) 555-0199", "Mobile: +12065550101"]
    manage.edit_contact(conn, sam, other_handles=[])                        # the mobile too: its name goes
    manage.edit_contact(conn, sam, other_handles=["+12065550101"])          # back, but unnamed
    assert _names(conn, sam) == ["Home: (206) 555-0199", "+12065550101"]
    manage.edit_contact(conn, sam, handle="+12065550142")                   # a new main number: unnamed
    assert _names(conn, sam) == ["+12065550142", "+12065550101"]


def test_a_merge_brings_their_names(env):
    _, conn = env
    keep = manage.add_contact(conn, "Sam Lee", "+12065550101", labels={"+12065550101": "Mobile"})
    other = manage.add_contact(conn, "Sammy", "+12065550199", other_handles=["sam@example.com"],
                               labels={"+12065550199": "Work", "sam@example.com": "Home"})
    merge.merge(conn, keep, other)
    assert _names(conn, keep) == ["Mobile: +12065550101", "Work: +12065550199", "Home: sam@example.com"]
    assert conn.execute("SELECT COUNT(*) FROM handle_labels WHERE contact_id = ?", (other,)).fetchone()[0] == 0


def test_removing_a_contact_removes_their_names(env):
    _, conn = env
    sam = manage.add_contact(conn, "Sam Lee", "+12065550101", labels={"+12065550101": "Mobile"})
    manage.remove_contact(conn, sam)
    assert conn.execute("SELECT COUNT(*) FROM handle_labels").fetchone()[0] == 0


def test_a_bad_name_adds_nobody(env):
    _, conn = env
    with pytest.raises(UserError):
        manage.add_contact(conn, "Sam Lee", "+12065550101", labels={"+19995550000": "Mobile"})
    assert manage.list_contacts(conn) == []


# ---------- imports ----------

CARD = ("BEGIN:VCARD\r\nVERSION:3.0\r\nN:Lee;Sam;;;\r\nFN:Sam Lee\r\n"
        "item1.TEL;type=CELL;type=VOICE;type=pref:+1 (206) 555-0101\r\nitem1.X-ABLabel:_$!<Mobile>!$_\r\n"
        "item2.TEL;type=HOME:(206) 555-0199\r\nitem2.X-ABLabel:Lagos line\r\n"
        "TEL;type=WORK;type=VOICE:(206) 555-0150\r\n"
        "TEL;type=VOICE:(206) 555-0177\r\n"
        "item3.EMAIL;type=INTERNET:sam@example.com\r\nitem3.X-ABLabel:_$!<Home>!$_\r\n"
        "EMAIL;type=INTERNET;type=WORK;type=pref:SAM@work.com\r\nEND:VCARD\r\n")


def test_a_vcard_brings_names(env):
    _, conn = env
    card = vcard.parse(CARD)[0]
    assert card.labels == {"+12065550101": "Mobile", "+12065550199": "Lagos line", "+12065550150": "Work",
                           "sam@example.com": "Home", "sam@work.com": "Work"}       # no TYPE, no name
    vcard.apply(conn, CARD, [0])
    sam = manage.list_contacts(conn)[0]["id"]
    assert _names(conn, sam) == ["Mobile: +12065550101", "Lagos line: +12065550199", "Work: +12065550150",
                                 "+12065550177", "Work: sam@work.com", "Home: sam@example.com"]   # pref email first


def test_importing_again_names_numbers_that_have_none(env):
    _, conn = env
    sam = manage.add_contact(conn, "Sam Lee", "+12065550101", other_handles=["+12065550199"],
                             labels={"+12065550101": "iPhone"})
    row = vcard.preview(conn, CARD)["cards"][0]
    assert row["status"] == "update"
    assert [c for c in row["changes"] if c.startswith("name ")] == [
        "name +12065550199: Lagos line", "name +12065550150: Work", "name sam@work.com: Work",
        "name sam@example.com: Home"]                                # iPhone is kept
    vcard.apply(conn, CARD, [0])
    assert _names(conn, sam)[:2] == ["iPhone: +12065550101", "Lagos line: +12065550199"]
    assert vcard.preview(conn, CARD)["cards"][0]["status"] == "same"      # nothing left to fill


def test_the_contacts_app_names_come_through(env):
    text = maccontacts.to_vcard([{"name": "Sam Lee", "first": "Sam", "last": "Lee",
                                  "phones": [["+12065550101", "_$!<Mobile>!$_"], ["+12065550199", "Lagos line"],
                                             ["+12065550150", ""]],
                                  "emails": [["sam@example.com", "_$!<Work>!$_"]],
                                  "dates": [["_$!<Anniversary>!$_", "2015-06-20"]]}])
    card = vcard.parse(text)[0]
    assert card.labels == {"+12065550101": "Mobile", "+12065550199": "Lagos line", "sam@example.com": "Work"}
    assert card.anniversary == "2015-06-20"                          # dates keep their own item groups
    assert vcard._handles(card)[0] == "+12065550101"                 # mobile still first


# ---------- API, CLI, lookup ----------

def test_api(env):
    settings, conn = env
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    r = client.post("/contacts", headers=H, json={"name": "Sam Lee", "handle": "+12065550101",
                                                   "other_handles": ["sam@example.com"],
                                                   "handle_labels": {"+12065550101": "mobile"}})
    assert r.status_code == 201
    sam = r.json()["id"]
    assert r.json()["handles"] == [
        {"handle": "+12065550101", "label": "Mobile", "main": True, "kind": "phone"},
        {"handle": "sam@example.com", "label": None, "main": False, "kind": "email"}]
    # a number added and named in the same edit
    r = client.patch(f"/contacts/{sam}", headers=H, json={"other_handles": ["sam@example.com", "+12065550199"],
                                                          "handle_labels": {"+12065550199": "Home",
                                                                            "sam@example.com": "Work"}})
    assert [(h["handle"], h["label"]) for h in r.json()["handles"]] == [
        ("+12065550101", "Mobile"), ("sam@example.com", "Work"), ("+12065550199", "Home")]
    r = client.patch(f"/contacts/{sam}", headers=H, json={"handle_labels": {"+12065550101": ""}})
    assert r.json()["handles"][0]["label"] is None
    assert client.patch(f"/contacts/{sam}", headers=H, json={"handle_labels": {"+1999": "Home"}}).status_code == 400
    assert client.patch(f"/contacts/{sam}", headers=H, json={"handle_labels": {}}).status_code == 400   # nothing
    chat = client.post("/contacts", headers=H, json={"name": "Club", "handle": "chat123456", "kind": "group",
                                                     "handle_labels": {"chat123456": "Main"}}).json()
    assert chat["handles"] == []                                      # ignored for a group chat


def test_cli_and_lookup(env, capsys):
    _, conn = env
    run = lambda *a: cli.main(["contact", *map(str, a)])  # noqa: E731
    assert run("add", "Sam Lee", "+12065550101", "--also", "sam@example.com", "--label", "mobile") == 0
    capsys.readouterr()
    assert run("numbers", 1) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Mobile       +12065550101  (messages go here)", "-            sam@example.com"]
    assert run("numbers", 1, "SAM@example.com", "Work email") == 0
    assert "Work email   sam@example.com" in capsys.readouterr().out
    assert run("numbers", 1, "+12065550101", "--clear") == 0
    assert "-            +12065550101  (messages go here)" in capsys.readouterr().out
    assert run("numbers", 1, "+12065550101") == 1 and "Give a name" in capsys.readouterr().err
    assert run("numbers", 1, "+12065550101", "Home", "--clear") == 1
    capsys.readouterr()
    assert run("show", "numbers", "--name", "sam") == 0
    assert capsys.readouterr().out.strip() == "+12065550101, Work email: sam@example.com"
    assert "numbers" in lookup.FIELDS
