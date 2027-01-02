"""First and last names ({first}, {last}, overrides, vCard N), and looking people up with
`crm contact show` and `crm contact list --json`."""

import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, drafts, lookup, manage, names, tags, vcard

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


def _people(conn):
    sam = manage.add_contact(conn, "Sam Rivera", "+12065550101", nickname="Sammy",
                             other_handles=["sam@example.com"])
    mary = manage.add_contact(conn, "Mary Ann Lee", "+12065550102")
    cher = manage.add_contact(conn, "Cher", "+12065550103")
    fam = manage.add_contact(conn, "The Fam", "iMessage;+;chat1", kind="group")
    tags.tag_contacts(conn, "family", [sam, mary])
    manage.add_occasion(conn, sam, "birthday", "1990-03-14")
    manage.add_occasion(conn, mary, "birthday", "07-04")
    return sam, mary, cher, fam


# ---------- names ----------

def test_names_split_unless_set(env):
    _, conn = env
    sam, mary, cher, fam = _people(conn)
    c = lambda i: manage.get_contact(conn, i)  # noqa: E731
    assert (names.first(c(sam)), names.last(c(sam))) == ("Sam", "Rivera")
    assert (names.first(c(mary)), names.last(c(mary)), names.unclear(c(mary))) == ("Mary", "Lee", True)
    assert (names.first(c(cher)), names.last(c(cher))) == ("Cher", None)
    assert (names.first(c(fam)), names.last(c(fam))) == (None, None)
    manage.edit_contact(conn, mary, first_name="Mary Ann", last_name="Lee")
    assert (names.first(c(mary)), names.unclear(c(mary))) == ("Mary Ann", False)
    manage.edit_contact(conn, mary, first_name="")
    assert names.first(c(mary)) == "Mary"
    with pytest.raises(manage.UserError, match="Group chats don't have"):
        manage.edit_contact(conn, fam, last_name="Fam")


def test_first_and_last_placeholders(env):
    _, conn = env
    sam, mary, cher, fam = _people(conn)
    occ = {"year": None, "label": "Birthday", "greeting": None}
    fill = lambda i: drafts.fill("{first} {last}|", manage.get_contact(conn, i), occ, date(2026, 3, 14))  # noqa: E731
    assert fill(sam) == "Sammy Rivera|"                 # {first} prefers the nickname
    manage.edit_contact(conn, mary, first_name="Mary Ann", last_name="Lee-Park")
    assert fill(mary) == "Mary Ann Lee-Park|"
    assert fill(cher) == "Cher |"                       # one word: no last name
    assert fill(fam) == "everyone |"
    drafts.check_template("Dear {first} {last}")        # {last} is a known placeholder


def test_vcard_n_field_fills_first_and_last(env):
    _, conn = env
    text = ("BEGIN:VCARD\nVERSION:3.0\nN:van der Berg;Ana Sofia;;;\nFN:Ana Sofia van der Berg\n"
            "TEL;type=CELL:+1 206 555 0199\nEND:VCARD\n")
    card = vcard.parse(text)[0]
    assert (card.first_name, card.last_name) == ("Ana Sofia", "van der Berg")
    added = vcard.apply(conn, text, [0])["added"][0]["id"]
    c = manage.get_contact(conn, added)
    assert (names.first(c), names.last(c)) == ("Ana Sofia", "van der Berg")


def test_cli_names_and_edit(env, capsys):
    _, conn = env
    sam, mary, *_ = _people(conn)
    cli.main(["contact", "names", "--unclear"])
    out = capsys.readouterr().out
    assert "Mary Ann Lee" in out and "<- check" in out and "Sam Rivera" not in out
    assert cli.main(["contact", "edit", str(mary), "--first", "Mary Ann"]) == 0
    capsys.readouterr()
    cli.main(["contact", "names"])
    out = capsys.readouterr().out
    assert "first Mary Ann" in out and "(set)" in out and "<- check" not in out


# ---------- looking people up ----------

def test_records(env):
    _, conn = env
    sam, *_ = _people(conn)
    manage.set_handle_labels(conn, sam, {"(206) 555-0101": "mobile"})
    r = next(x for x in lookup.records(conn) if x["id"] == sam)
    assert r == {"id": sam, "name": "Sam Rivera", "first": "Sam", "last": "Rivera",
                 "nickname": "Sammy", "handle": "+12065550101", "other_handles": ["sam@example.com"],
                 "kind": "person", "tags": ["family"], "birthday": "1990-03-14", "last_contact": None,
                 "numbers": ["Mobile: +12065550101", "sam@example.com"]}


@pytest.mark.parametrize("kwargs,found", [
    ({"name": "lee"}, ["Mary Ann Lee"]),
    ({"nickname": "samm"}, ["Sam Rivera"]),
    ({"handle": "SAM@example.com"}, ["Sam Rivera"]),             # any of their handles
    ({"handle": "(206) 555-0102"}, ["Mary Ann Lee"]),            # any format
    ({"tag": "family"}, ["Mary Ann Lee", "Sam Rivera"]),
    ({"tag": "family", "name": "sam"}, ["Sam Rivera"]),          # all of them
    ({"name": "zzz"}, []),
])
def test_find(env, kwargs, found):
    _, conn = env
    _people(conn)
    assert [r["name"] for r in lookup.find(conn, **kwargs)] == found


def test_find_needs_something(env):
    _, conn = env
    with pytest.raises(manage.UserError, match="Say who"):
        lookup.find(conn)


def test_cli_show(env, capsys):
    _, conn = env
    sam, mary, *_ = _people(conn)
    assert cli.main(["contact", "show", str(sam)]) == 0
    out = capsys.readouterr().out
    assert "name:          Sam Rivera\n" in out and "other_handles: sam@example.com\n" in out
    assert "last_contact:  -\n" in out
    cli.main(["contact", "show", "id", "nickname", "--name", "Sam"])
    assert capsys.readouterr().out == f"{sam}\tSammy\n"
    cli.main(["contact", "show", "first", "last", "--handle", "+1 206 555 0102"])
    assert capsys.readouterr().out == "Mary\tLee\n"
    cli.main(["contact", "show", "name", "tags", "--tag", "family"])
    assert capsys.readouterr().out == "Mary Ann Lee\tfamily\nSam Rivera\tfamily\n"
    cli.main(["contact", "show", "--name", "sam", "--json"])
    data = json.loads(capsys.readouterr().out)
    assert data[0]["birthday"] == "1990-03-14" and len(data) == 1
    cli.main(["contact", "show", "id", "--name", "lee", "--json"])
    assert json.loads(capsys.readouterr().out) == [{"id": mary}]
    assert cli.main(["contact", "show", "--name", "zzz"]) == 1
    assert "Nobody matches." in capsys.readouterr().err
    assert cli.main(["contact", "show", "shoe", "--name", "sam"]) == 1
    assert "No field 'shoe'" in capsys.readouterr().err
    assert cli.main(["contact", "show", "name"]) == 1
    assert "Say who" in capsys.readouterr().err


def test_cli_list_json(env, capsys):
    _, conn = env
    _people(conn)
    cli.main(["contact", "list", "--json"])
    assert [r["name"] for r in json.loads(capsys.readouterr().out)] == [
        "Cher", "Mary Ann Lee", "Sam Rivera", "The Fam"]
    cli.main(["contact", "list", "--json", "--tag", "family"])
    assert len(json.loads(capsys.readouterr().out)) == 2


def test_api_first_and_last(env):
    settings, conn = env
    _, mary, *_ = _people(conn)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    r = client.patch(f"/contacts/{mary}", json={"first_name": "Mary Ann"}, headers=H).json()
    assert (r["first_name"], r["first"], r["last"]) == ("Mary Ann", "Mary Ann", "Lee")
    row = next(c for c in client.get("/contacts", headers=H).json() if c["id"] == mary)
    assert (row["first"], row["last"]) == ("Mary Ann", "Lee")
