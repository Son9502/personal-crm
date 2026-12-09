"""Setting time zones for people abroad in one go (crm contact zones, GET/POST
/time-zones/fill): only people with no time zone whose main number is from another
country with one time zone; several-zone countries are listed for you to pick."""

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, manage, tidy, zones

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
    assert "Several time zones" in capsys.readouterr().out                # only Brazil is left
