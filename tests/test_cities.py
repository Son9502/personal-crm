"""Type a city, get its time zone: the city list built into Carmen (cities.py), looked up on
this Mac, and everywhere a time zone can be typed (zones.resolve, the CLI, the API)."""

import pytest
from fastapi.testclient import TestClient

from crm import api, cities, cli, config, db, manage, zones
from crm.errors import UserError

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


def _labels(text):
    return [(c["label"], c["zone"]) for c in cities.search(text)]


def test_the_list_ships_with_carmen_and_is_big():
    every = cities._cities()
    assert len(every) > 30000
    assert every[0]["population"] >= every[-1]["population"]      # biggest first


def test_same_name_in_two_zones_shows_both_biggest_first():
    found = _labels("Portland")
    assert found[:2] == [("Portland, Oregon, US", "America/Los_Angeles"), ("Portland, Maine, US", "America/New_York")]


def test_a_region_state_code_or_country_narrows_it():
    assert _labels("Portland, Maine") == [("Portland, Maine, US", "America/New_York")]
    assert _labels("portland me") == [("Portland, Maine, US", "America/New_York")]
    assert _labels("London, Ontario")[0] == ("London, Ontario, Canada", "America/Toronto")
    assert _labels("Lagos Nigeria") == [("Lagos, Nigeria", "Africa/Lagos")]


def test_accents_and_case_dont_matter_and_the_start_of_a_name_is_enough():
    assert _labels("sao paulo")[0] == ("São Paulo, Brazil", "America/Sao_Paulo")
    assert ("Port Harcourt, Rivers State, Nigeria", "Africa/Lagos") in _labels("port h")
    assert len(cities.search("Port", limit=3)) == 3


def test_too_short_or_unknown_finds_nothing():
    assert cities.search("") == [] and cities.search("L") == [] and cities.search("Zzyzzq") == []


def test_one_city_meant_a_far_bigger_namesake_wins_but_close_ones_need_saying_which():
    assert cities.zone_for("Lagos")["zone"] == "Africa/Lagos"          # not Lagos, Portugal
    assert cities.zone_for("London")["zone"] == "Europe/London"        # not London, Ontario
    assert cities.zone_for("Portland, Maine")["zone"] == "America/New_York"
    with pytest.raises(UserError, match=r'More than one Portland.*"Portland, Maine, US" \(America/New_York\)'):
        cities.zone_for("Portland")
    with pytest.raises(UserError, match="Did you mean"):
        cities.zone_for("Port")                                        # only the start of a name
    with pytest.raises(UserError, match="No city called"):
        cities.zone_for("Zzyzzq")


def test_resolve_takes_a_zone_name_a_city_or_none():
    assert zones.resolve("Europe/Lisbon") == ("Europe/Lisbon", None)
    assert zones.resolve("Accra") == ("Africa/Accra", "Accra, Greater Accra, Ghana")
    assert zones.resolve("none") == ("", None) and zones.resolve("") == ("", None)
    with pytest.raises(UserError, match="Unknown time zone"):
        zones.resolve("Mars/Olympus")


def test_cli_sets_a_zone_from_a_city(env, capsys):
    _, conn = env
    a = manage.add_contact(conn, "Ade Okafor", "+234 803 555 0101")
    b = manage.add_contact(conn, "Maya Chen", "+1 207 555 0102")
    assert cli.main(["contact", "zone", "Lagos", str(a)]) == 0
    assert "Lagos, Nigeria: Africa/Lagos" in capsys.readouterr().out
    assert manage.get_contact(conn, a)["timezone"] == "Africa/Lagos"
    assert cli.main(["contact", "edit", str(b), "--timezone", "Portland, Maine"]) == 0
    assert manage.get_contact(conn, b)["timezone"] == "America/New_York"
    assert cli.main(["contact", "zone", "Portland", str(b)]) == 1        # which Portland?
    assert "More than one Portland" in capsys.readouterr().err
    assert manage.get_contact(conn, b)["timezone"] == "America/New_York"


def test_cli_tag_zone_takes_a_city(env, capsys):
    _, conn = env
    a = manage.add_contact(conn, "Ade Okafor", "+234 803 555 0101")
    from crm import tags
    tags.tag_contacts(conn, "lagos crew", [a])
    assert cli.main(["tag", "zone", "lagos crew", "Lagos"]) == 0
    assert manage.get_contact(conn, a)["timezone"] == "Africa/Lagos"


def test_api_lists_cities_with_their_zones(env):
    settings, _ = env
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    rows = client.get("/time-zones/cities", params={"q": "lisbon"}, headers=H).json()
    assert rows[0] == {"city": "Lisbon", "region": "Lisbon", "country": "Portugal", "zone": "Europe/Lisbon",
                       "label": "Lisbon, Portugal", "population": rows[0]["population"]}
    assert client.get("/time-zones/cities", params={"q": "x"}, headers=H).json() == []
    assert client.get("/time-zones/cities", params={"q": "lisbon"}).status_code == 401   # token needed
