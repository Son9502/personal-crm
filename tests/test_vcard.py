"""Importing people from a vCard file: parsing what Apple, Google and older phones
export, previewing (new / update / already here / skipped, with filters), and importing
only what you pick, never overwriting anything."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, manage, tags, vcard

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}

# What Apple Contacts exports: folded lines, item groups, an anniversary as X-ABDATE,
# a birthday without a year (1604), a company card, a photo.
APPLE = (
    "BEGIN:VCARD\r\nVERSION:3.0\r\nN:Lovelace;Ada;;;\r\nFN:Ada Lovelace\r\nNICKNAME:Ada\r\n"
    "item1.TEL;type=CELL;type=VOICE;type=pref:+1 (206) 555-0101\r\n"
    "TEL;type=HOME;type=VOICE:(206) 555-0199\r\n"
    "EMAIL;type=INTERNET;type=HOME:ADA@example.com\r\n"
    "BDAY:1990-12-10\r\n"
    "item2.X-ABDATE;type=pref:2015-06-20\r\nitem2.X-ABLabel:_$!<Anniversary>!$_\r\n"
    "CATEGORIES:Family,Close friends\r\n"
    "PHOTO;ENCODING=b;TYPE=JPEG:/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAMCAgMCAgMDAwMEAwMEBQgFBQQEBQoHBwYIDAoMDAsKCwsN\r\n"
    " DhIQDQ4RDgsLEBYQERMUFRUVDA8XGBYUGBIUFRT/\r\n"
    "END:VCARD\r\n"
    "BEGIN:VCARD\r\nVERSION:3.0\r\nN:Rivera;Sam;;;\r\nFN:Sam Rivera\r\n"
    "TEL;type=HOME:206-555-0102\r\nBDAY;X-APPLE-OMIT-YEAR=1604:1604-03-04\r\n"
    "NOTE:secret notes\\, not imported\r\nEND:VCARD\r\n"
    "BEGIN:VCARD\r\nVERSION:3.0\r\nN:;;;;\r\nFN:Acme Plumbing\r\nORG:Acme Plumbing;\r\n"
    "X-ABShowAs:COMPANY\r\nTEL;type=WORK:206-555-0150\r\nEND:VCARD\r\n"
    "BEGIN:VCARD\r\nVERSION:3.0\r\nFN:No Number\r\nBDAY:1980-01-01\r\nEND:VCARD\r\n"
    "BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Sam Again\r\nTEL:+12065550102\r\nEND:VCARD\r\n"
)
# Google / vCard 4.0 and an old phone's vCard 2.1 with quoted-printable.
GOOGLE = ("BEGIN:VCARD\nVERSION:4.0\nFN:Bo Chen\nTEL;TYPE=cell:+44 20 7946 0958\n"
          "BDAY:--0704\nANNIVERSARY:20100815\nEND:VCARD\n")
OLD = ("BEGIN:VCARD\nVERSION:2.1\nN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:M=C3=BCller;J=C3=B6rg\n"
       "TEL;CELL:2065550177\nEND:VCARD\n")


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn, tmp_path
    conn.close()


# ---------- parsing ----------

def test_parses_apple_export():
    ada, sam, acme, nonum, again = vcard.parse(APPLE)
    assert (ada.name, ada.nickname, ada.birthday, ada.anniversary) == (
        "Ada Lovelace", "Ada", "1990-12-10", "2015-06-20")
    assert ada.groups == ["Family", "Close friends"]
    assert vcard._handles(ada) == ["+12065550101", "+12065550199", "ada@example.com"]
    assert (sam.birthday, vcard._handles(sam)) == ("03-04", ["+12065550102"])  # 1604 = no year
    assert acme.company and nonum.phones == [] and again.name == "Sam Again"


def test_parses_google_and_old_phones():
    [bo] = vcard.parse(GOOGLE)
    assert (bo.birthday, bo.anniversary, vcard._handles(bo)) == ("07-04", "2010-08-15", ["+442079460958"])
    [old] = vcard.parse(OLD)
    assert (old.name, vcard._handles(old)) == ("Jörg Müller", ["+12065550177"])


@pytest.mark.parametrize("raw,out", [
    ("1990-06-02", "1990-06-02"), ("19900602", "1990-06-02"), ("--0602", "06-02"),
    ("--06-02", "06-02"), ("1604-06-02", "06-02"), ("1990-06-02T00:00:00Z", "1990-06-02"),
    ("1990-02-30", None), ("June 2", None),
])
def test_dates(raw, out):
    assert vcard._date(raw) == out


@pytest.mark.parametrize("raw,out", [
    ("+1 (206) 555-0101", "+12065550101"), ("(206) 555-0101", "+12065550101"),
    ("1-206-555-0101", "+12065550101"), ("+44 20 7946 0958", "+442079460958"),
])
def test_clean_phone(raw, out):
    assert vcard.clean_phone(raw) == out


# ---------- preview ----------

def test_preview_new_update_same_and_skips(env):
    settings, conn, _ = env
    bo = manage.add_contact(conn, "Bo (already here)", "+44 20 7946 0958")
    manage.add_occasion(conn, bo, "birthday", "07-04")
    manage.add_contact(conn, "Ada L", "ada@example.com")   # matched on her email
    plan = vcard.preview(conn, APPLE + GOOGLE)
    by = {r["name"]: r for r in plan["cards"]}
    assert (by["Ada Lovelace"]["status"], by["Ada Lovelace"]["contact"]["name"]) == ("update", "Ada L")
    assert by["Ada Lovelace"]["changes"] == ["birthday 1990-12-10", "anniversary 2015-06-20",
                                             "nickname Ada", "also +12065550101",
                                             "also +12065550199",   # her email already matched
                                             "name +12065550101: Mobile", "name +12065550199: Home",
                                             "name ada@example.com: Home"]     # from the card's TYPEs
    assert (by["Sam Rivera"]["status"], by["Sam Rivera"]["handle"]) == ("new", "+12065550102")
    assert by["Acme Plumbing"]["reason"] == "a company, not a person"
    assert by["No Number"]["reason"] == "no phone number or email"
    assert by["Sam Again"]["reason"] == "same number or email as Sam Rivera above"
    assert by["Bo Chen"]["status"] == "update" and by["Bo Chen"]["changes"] == ["anniversary 2010-08-15",
                                                                       "name +442079460958: Mobile"]
    assert plan["counts"] == {"new": 1, "update": 2, "same": 0, "skip": 3}


def test_preview_filters(env):
    settings, conn, _ = env
    assert [r["name"] for r in vcard.preview(conn, APPLE, name="rivera")["cards"]] == ["Sam Rivera"]
    assert {r["name"] for r in vcard.preview(conn, APPLE, with_birthday=True)["cards"]} == {
        "Ada Lovelace", "Sam Rivera", "No Number"}
    seen = {"+12065550101": "2026-11-20 10:00:00", "+12065550102": "2026-01-02 10:00:00"}
    recent = vcard.preview(conn, APPLE, last_seen=seen, since=date(2026, 9, 1))
    assert [(r["name"], r["last_messaged"]) for r in recent["cards"]] == [
        ("Ada Lovelace", "2026-11-20 10:00:00")]
    assert recent["total"] == 5 and recent["shown"] == 1


def test_not_a_vcard(env):
    settings, conn, _ = env
    with pytest.raises(manage.UserError, match="No contacts found"):
        vcard.preview(conn, "name,phone\nAda,+1206")


# ---------- importing ----------

def test_apply_adds_fills_gaps_and_never_overwrites(env):
    settings, conn, _ = env
    existing = manage.add_contact(conn, "Ada L", "+12065550101", nickname="Countess")
    manage.add_occasion(conn, existing, "birthday", "01-01")
    plan = vcard.preview(conn, APPLE)
    done = vcard.apply(conn, APPLE, [r["index"] for r in plan["cards"]], tag_names=["imported"],
                       groups_as_tags=True)
    assert [a["name"] for a in done["added"]] == ["Sam Rivera"]
    assert done["updated"] == [{"id": existing, "name": "Ada L", "changes": [
        "anniversary 2015-06-20", "also +12065550199", "also ada@example.com",
        "name +12065550101: Mobile", "name +12065550199: Home", "name ada@example.com: Home"]}]
    assert [manage.number_text(n) for n in manage.numbers(conn, existing)] == [
        "Mobile: +12065550101", "Home: +12065550199", "Home: ada@example.com"]
    assert manage.extra_handles(conn, existing) == ["+12065550199", "ada@example.com"]
    assert len(done["skipped"]) == 3 and done["errors"] == []
    ada = manage.get_contact(conn, existing)
    assert (ada["name"], ada["nickname"]) == ("Ada L", "Countess")       # not overwritten
    kinds = {(o["kind"], o["month"], o["day"]) for o in manage.list_occasions(conn, existing)}
    assert ("birthday", 1, 1) in kinds and ("anniversary", 6, 20) in kinds  # birthday kept
    sam = next(c for c in manage.list_contacts(conn) if c["name"] == "Sam Rivera")
    assert sam["handle"] == "+12065550102"
    assert {t["name"] for t in tags.list_tags(conn)} == {"imported", "Family", "Close friends"}
    assert manage.get_contact(conn, sam["id"])["notes"] is None          # notes never imported


def test_apply_only_the_chosen_cards_and_is_repeatable(env):
    settings, conn, _ = env
    sam = next(r for r in vcard.preview(conn, APPLE)["cards"] if r["name"] == "Sam Rivera")
    assert [a["name"] for a in vcard.apply(conn, APPLE, [sam["index"]])["added"]] == ["Sam Rivera"]
    assert len(manage.list_contacts(conn)) == 1
    again = vcard.apply(conn, APPLE, [sam["index"]])
    assert again["added"] == [] and again["skipped"] == ["Sam Rivera: already here"]


def test_bad_tag_stops_before_importing(env):
    settings, conn, _ = env
    with pytest.raises(manage.UserError, match="can't contain"):
        vcard.apply(conn, APPLE, [1], tag_names=["a,b"])
    assert manage.list_contacts(conn) == []


# ---------- CLI and API ----------

def test_cli_preview_confirm_and_yes(env, capsys, monkeypatch):
    settings, conn, tmp = env
    f = tmp / "Contacts.vcf"
    f.write_text(APPLE + GOOGLE)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "n")
    assert cli.main(["import-vcard", str(f)]) == 1
    out = capsys.readouterr().out
    assert "Contacts.vcf: 6 card(s)" in out and "+ Sam Rivera" in out and "Cancelled" in out
    assert "- Acme Plumbing" in out and "a company, not a person" in out
    assert manage.list_contacts(conn) == []
    assert cli.main(["import-vcard", str(f), "--with-birthday", "--yes", "--tag", "imported"]) == 0
    out = capsys.readouterr().out
    assert "6 card(s); 4 match (with a birthday)" in out and "Added 3" in out
    assert cli.main(["import-vcard", str(f), "--yes"]) == 0
    assert "Nothing to import." in capsys.readouterr().out


def test_cli_errors(env, capsys, tmp_path):
    assert cli.main(["import-vcard", str(tmp_path / "missing.vcf")]) == 1
    assert "Can't read" in capsys.readouterr().err
    (tmp_path / "x.vcf").write_text(APPLE)
    assert cli.main(["import-vcard", str(tmp_path / "x.vcf"), "--since", "11/21"]) == 1
    assert "Bad date" in capsys.readouterr().err


def test_api_preview_and_import(env):
    settings, conn, _ = env
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.post("/import/vcard/preview", json={"text": APPLE}).status_code == 401
    plan = client.post("/import/vcard/preview", json={"text": APPLE, "name": "sam"}, headers=H).json()
    assert [r["name"] for r in plan["cards"]] == ["Sam Rivera", "Sam Again"]
    first = plan["cards"][0]["index"]
    done = client.post("/import/vcard", json={"text": APPLE, "indexes": [first], "tags": ["new"]},
                       headers=H).json()
    assert [a["name"] for a in done["added"]] == ["Sam Rivera"]
    assert client.post("/import/vcard", json={"text": APPLE, "indexes": []}, headers=H).status_code == 422
    r = client.post("/import/vcard/preview", json={"text": APPLE, "months": 1, "since": "2026-01-01"},
                    headers=H)
    assert r.status_code == 400
