"""Setting time zones for people abroad in one go (crm contact zones, GET/POST
/time-zones/fill): only people with no time zone whose main number is from another
country with one time zone; several-zone countries are listed for you to pick."""

import re
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, manage, tags, tidy, zones
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_DEFAULT_COUNTRY", raising=False)     # you're in the US (+1)
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _people(conn):
    ids = {
        "ada": manage.add_contact(conn, "Ada Obi", "+2348031234567"),        # Nigeria: one zone
        "ben": manage.add_contact(conn, "Ben Hart", "+447700900123"),        # UK: one zone
        "cy": manage.add_contact(conn, "Cy Silva", "+5511912345678"),        # Brazil: several
        "di": manage.add_contact(conn, "Di Park", "+12065550101"),           # your country
        "ed": manage.add_contact(conn, "Ed Moss", "ed@example.com"),         # an email
        "fay": manage.add_contact(conn, "Fay Ude", "+2348039876543"),        # already has one
        "gus": manage.add_contact(conn, "Gus Ani", "+2348030000000"),        # archived
        "hal": manage.add_contact(conn, "Hal Lee", "+12065550102"),          # US number, UK extra
    }
    manage.edit_contact(conn, ids["fay"], timezone="Europe/London")
    tidy.archive(conn, ids["gus"])
    manage.edit_contact(conn, ids["hal"], other_handles=["+447700900999"])
    return ids


def test_who_gets_one_and_who_needs_you(env):
    _, conn = env
    ids = _people(conn)
    plan = zones.fill_plan(conn)
    assert [(r["name"], r["country"], r["zone"]) for r in plan["fill"]] == [
        ("Ada Obi", "Nigeria", "Africa/Lagos"), ("Ben Hart", "UK", "Europe/London")]
    assert [(r["id"], r["country"]) for r in plan["choose"]] == [(ids["cy"], "Brazil")]


def test_fill_sets_only_whos_picked_and_still_in_the_plan(env):
    _, conn = env
    ids = _people(conn)
    tz = lambda who: manage.get_contact(conn, ids[who])["timezone"]   # noqa: E731
    assert zones.fill(conn, [ids["ada"], ids["cy"], ids["fay"], ids["di"]]) == 1
    assert (tz("ada"), tz("ben"), tz("cy"), tz("fay"), tz("di")) == (
        "Africa/Lagos", None, None, "Europe/London", None)
    assert zones.fill(conn) == 1 and tz("ben") == "Europe/London"
    assert zones.fill_plan(conn)["fill"] == [] and zones.fill(conn) == 0


def test_somewhere_else_is_home(env, monkeypatch):
    _, conn = env
    monkeypatch.setenv("CRM_DEFAULT_COUNTRY", "+44")
    _people(conn)
    names = [r["name"] for r in zones.fill_plan(conn)["fill"]]
    assert "Ben Hart" not in names and "Ada Obi" in names


def test_api(env):
    settings, conn = env
    ids = _people(conn)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get("/time-zones/fill").status_code == 401
    plan = client.get("/time-zones/fill", headers=H).json()
    assert [r["label"] for r in plan["fill"]] == ["Lagos", "London"] and len(plan["choose"]) == 1
    assert client.post("/time-zones/fill", json={"ids": [ids["ben"]]}, headers=H).json() == {"set": 1}
    assert [r["name"] for r in client.get("/time-zones/fill", headers=H).json()["fill"]] == ["Ada Obi"]


def test_cli(env, capsys, monkeypatch):
    _, conn = env
    _people(conn)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "n")
    assert cli.main(["contact", "zones"]) == 1
    out = capsys.readouterr().out
    assert "Ada Obi" in out and "Nigeria -> Africa/Lagos" in out and "Cy Silva" in out and "Cancelled" in out
    assert zones.fill_plan(conn)["fill"]                                   # nothing changed
    assert cli.main(["contact", "zones", "--yes"]) == 0
    assert "Set 2 time zone(s)" in capsys.readouterr().out
    assert cli.main(["contact", "zones"]) == 0
    out = capsys.readouterr().out                                          # only Brazil is left
    assert "Brazil has several time zones: pick one for them, e.g. crm contact zone America/Sao_Paulo" in out
    assert re.search(r"Manaus: America/Manaus UTC-4 \(\d\d:\d\d there\)", out)


# ---------- one zone for many ----------

def test_several_zone_countries_are_grouped_with_their_zones(env):
    _, conn = env
    ids = _people(conn)
    cy2 = manage.add_contact(conn, "Rui Lima", "+5521998765432")          # Brazil too
    au = manage.add_contact(conn, "Mia Ross", "+61412345678")             # Australia
    [brazil, australia] = zones.fill_plan(conn)["countries"]               # most people first
    assert (brazil["country"], [p["id"] for p in brazil["people"]]) == ("Brazil", [ids["cy"], cy2])
    assert [z["zone"] for z in brazil["zones"]] == ["America/Sao_Paulo", "America/Manaus"]
    assert (australia["code"], [p["id"] for p in australia["people"]]) == ("61", [au])


def test_set_one_zone_for_the_people_picked(env):
    _, conn = env
    ids = _people(conn)
    tz = lambda i: manage.get_contact(conn, i)["timezone"]   # noqa: E731
    r = zones.set_zone(conn, [ids["cy"], ids["fay"], ids["cy"]], "America/Manaus")
    assert r == {"set": 2, "kept": 0, "zone": "America/Manaus"}           # picked: replaces Fay's too
    assert tz(ids["cy"]) == tz(ids["fay"]) == "America/Manaus"
    assert zones.set_zone(conn, [ids["di"], ids["fay"]], "Europe/Paris", replace=False) == {
        "set": 1, "kept": 1, "zone": "Europe/Paris"}
    with pytest.raises(UserError, match="Unknown time zone 'Mars/Base'"):
        zones.set_zone(conn, [ids["ada"]], "Mars/Base")
    with pytest.raises(UserError, match="No contact #999"):
        zones.set_zone(conn, [ids["ada"], 999], "Europe/London")
    assert tz(ids["ada"]) is None                                          # nothing changed
    with pytest.raises(UserError, match="Pick who"):
        zones.set_zone(conn, [], "Europe/London")
    assert zones.set_zone(conn, [ids["cy"]], "")["zone"] is None and tz(ids["cy"]) is None   # cleared


def test_everyone_in_a_tag_or_some_of_them(env, capsys):
    settings, conn = env
    ids = _people(conn)
    tags.tag_contacts(conn, "uk", [ids["ben"], ids["fay"], ids["hal"]])
    tz = lambda i: manage.get_contact(conn, i)["timezone"]   # noqa: E731
    manage.edit_contact(conn, ids["fay"], timezone="Europe/Dublin")
    assert zones.set_zone_for_tag(conn, "uk", "Europe/London") == {"set": 2, "kept": 1, "zone": "Europe/London"}
    assert tz(ids["fay"]) == "Europe/Dublin"                               # her own kept
    assert zones.set_zone_for_tag(conn, "uk", "Europe/London", replace=True)["set"] == 1
    assert zones.set_zone_for_tag(conn, "uk", "Europe/Lisbon", contact_ids=[ids["hal"]])["set"] == 1
    assert [tz(i) for i in (ids["ben"], ids["fay"], ids["hal"])] == ["Europe/London", "Europe/London", "Europe/Lisbon"]
    with pytest.raises(UserError, match=f"#{ids['ada']} isn't in uk"):
        zones.set_zone_for_tag(conn, "uk", "Europe/London", contact_ids=[ids["ada"]])
    tags._get_or_create(conn, "empty")
    conn.commit()
    with pytest.raises(UserError, match="Nobody has the tag empty"):
        zones.set_zone_for_tag(conn, "empty", "Europe/London")

    cli.main(["tag", "zone", "uk", "America/New_York", "--only", str(ids["ben"])])
    assert "uk: 1 now on America/New_York" in capsys.readouterr().out
    cli.main(["tag", "zone", "uk", "Europe/Paris"])
    assert "uk: 0 now on Europe/Paris; 3 kept their own (--replace to change them)" in capsys.readouterr().out
    cli.main(["contact", "zone", "Asia/Tokyo", str(ids["ada"]), str(ids["di"])])
    assert re.search(r"2 now on Asia/Tokyo UTC\+9 \(\d\d:\d\d there\)", capsys.readouterr().out)
    cli.main(["contact", "zone", "none", str(ids["ada"])])
    assert "1 now on your daily run time (no time zone)" in capsys.readouterr().out and tz(ids["ada"]) is None


def test_bulk_api(env):
    settings, conn = env
    ids = _people(conn)
    tags.tag_contacts(conn, "uk", [ids["ben"]])
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert [z["zone"] for z in client.get("/time-zones/common", headers=H).json()][:2] == [
        "Pacific/Honolulu", "America/Anchorage"]
    r = client.post("/contacts/time-zone", json={"ids": [ids["cy"], ids["ada"]], "zone": "America/Sao_Paulo"},
                    headers=H)
    assert r.json() == {"set": 2, "kept": 0, "zone": "America/Sao_Paulo"}
    bad = client.post("/contacts/time-zone", json={"ids": [ids["cy"]], "zone": "Nope/Nope"}, headers=H)
    assert bad.status_code == 400
    r = client.post("/tags/uk/time-zone", json={"zone": "Europe/London"}, headers=H)
    assert r.json()["set"] == 1
    assert client.post("/tags/uk/time-zone", json={"zone": "Europe/London"}).status_code == 401
    assert client.get("/time-zones/fill", headers=H).json()["countries"] == []    # Cy has one now


@pytest.mark.parametrize("zone,when,expected", [
    ("America/New_York", "2026-07-15T21:31:00", "America/New_York UTC-4 (17:31 there)"),     # summer time
    ("America/New_York", "2026-12-15T17:31:00", "America/New_York UTC-5 (12:31 there)"),
    ("Europe/London", "2026-12-15T17:31:00", "Europe/London UTC (17:31 there)"),
    ("Asia/Kolkata", "2026-12-15T17:31:00", "Asia/Kolkata UTC+5:30 (23:01 there)"),
    ("America/St_Johns", "2026-12-15T17:31:00", "America/St_Johns UTC-3:30 (14:01 there)"),
    ("Mars/Base", "2026-12-15T17:31:00", "Mars/Base"),
])
def test_describe_says_the_offset_and_the_time_there(zone, when, expected):
    now = datetime.fromisoformat(when).replace(tzinfo=UTC)
    assert zones.describe(zone, now) == expected
