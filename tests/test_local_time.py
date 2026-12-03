"""International numbers (compared in full, +country) and sending at each contact's local
time (your daily run time where they live, not late in their evening)."""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, lookup, manage, service, whatsapp
from crm.chatdb import normalize_handle
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
LONDON, TOKYO, HONOLULU, SEATTLE = (ZoneInfo(z) for z in
                                    ("Europe/London", "Asia/Tokyo", "Pacific/Honolulu", "America/Los_Angeles"))


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_MY_HANDLE", raising=False)
    monkeypatch.delenv("CRM_DEFAULT_COUNTRY", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


# ---------- numbers ----------

@pytest.mark.parametrize("raw,key", [
    ("(206) 555-0101", "+12065550101"), ("1-206-555-0101", "+12065550101"), ("+1 206 555 0101", "+12065550101"),
    ("+44 20 7946 0958", "+442079460958"), ("0044 20 7946 0958", "+442079460958"),
    ("447700900123", "+447700900123"),      # already has its country code (WhatsApp style)
    ("07700 900123", "07700900123"),        # someone else's national form: can't tell the country
    ("262966", "262966"), ("Sam@Example.com", "sam@example.com"),
])
def test_numbers_in_north_america(raw, key):
    assert normalize_handle(raw) == key


@pytest.mark.parametrize("raw,key", [
    ("07700 900123", "+447700900123"), ("7700 900123", "+447700900123"), ("447700900123", "+447700900123"),
    ("+1 206 555 0101", "+12065550101"), ("00 1 206 555 0101", "+12065550101"),
])
def test_numbers_with_another_home_country(monkeypatch, raw, key):
    monkeypatch.setenv("CRM_DEFAULT_COUNTRY", "+44")
    assert normalize_handle(raw) == key


def test_same_last_ten_digits_in_two_countries_are_two_people(env):
    _, conn = env
    us = manage.add_contact(conn, "Sam (US)", "+1 206 555 0101")
    uk = manage.add_contact(conn, "Sam (UK)", "+44 206 555 0101")    # used to be refused as the same
    assert [r["id"] for r in lookup.find(conn, handle="+442065550101")] == [uk]
    assert [r["id"] for r in lookup.find(conn, handle="(206) 555-0101")] == [us]
    with pytest.raises(UserError):
        manage.add_contact(conn, "Sam again", "206-555-0101")          # still the same as the US one


def test_a_national_number_matches_its_international_form(env, monkeypatch):
    _, conn = env
    monkeypatch.setenv("CRM_DEFAULT_COUNTRY", "44")
    ana = manage.add_contact(conn, "Ana", "07700 900123")
    assert [r["id"] for r in lookup.find(conn, handle="+447700900123")] == [ana]
    assert whatsapp.chat_key("447700900123@s.whatsapp.net", {}) == "+447700900123"


# ---------- sending at their local time ----------

def _approved(conn, name, handle, zone, send_on):
    cid = manage.add_contact(conn, name, handle)
    if zone:
        manage.edit_contact(conn, cid, timezone=zone)
    mid = service.write_message(conn, cid, f"Hi {name}", send_on, date(2026, 12, 1))
    service.set_status(conn, mid, "approved")
    return mid


def _status(conn, mid):
    return service.get_message(conn, mid)["status"]


def _at(zone, y, m, d, hh, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=zone)


def test_their_morning_not_yours(env):
    settings, conn = env
    ldn = _approved(conn, "Lon", "+447700900001", "Europe/London", date(2026, 12, 10))
    here = _approved(conn, "Here", "+12065550001", None, date(2026, 12, 10))
    # 8:00 in London: not yet. Nothing for people without a time zone between daily runs.
    r = service.send_due(conn, settings, date(2026, 12, 10), _at(LONDON, 2026, 12, 10, 8), only_local=True)
    assert (r.sent, r.later) == (0, 1) and _status(conn, ldn) == "approved"
    r = service.send_due(conn, settings, date(2026, 12, 10), _at(LONDON, 2026, 12, 10, 9, 10), only_local=True)
    assert r.sent == 1 and _status(conn, here) == "approved"
    # dry run: still approved, but it was "sent" (printed)
    r = service.send_due(conn, settings, date(2026, 12, 10), _at(SEATTLE, 2026, 12, 10, 9, 10))
    assert r.sent >= 1


def test_already_tomorrow_where_they_are(env):
    settings, conn = env
    _approved(conn, "Tok", "+81312345678", "Asia/Tokyo", date(2026, 12, 10))
    # Dec 9, 4:30 PM in Seattle is Dec 10, 9:30 AM in Tokyo
    now = _at(SEATTLE, 2026, 12, 9, 16, 30)
    assert now.astimezone(TOKYO).hour == 9
    r = service.send_due(conn, settings, date(2026, 12, 9), now, only_local=True)
    assert (r.sent, r.later) == (1, 0)


def test_later_in_the_day_where_they_are(env):
    settings, conn = env
    _approved(conn, "Hon", "+18085550001", "Pacific/Honolulu", date(2026, 12, 10))
    daily = _at(SEATTLE, 2026, 12, 10, 9, 5)                 # 7:05 AM in Honolulu
    r = service.send_due(conn, settings, date(2026, 12, 10), daily)
    assert (r.sent, r.later) == (0, 1)
    assert "1 later today (spread out, or at their local time)" in r.summary(True)
    r = service.send_due(conn, settings, date(2026, 12, 10), _at(HONOLULU, 2026, 12, 10, 9, 10), only_local=True)
    assert r.sent == 1


def test_not_late_in_their_evening_then_next_morning_then_too_late(env):
    settings, conn = env
    mid = _approved(conn, "Lon", "+447700900001", "Europe/London", date(2026, 12, 10))
    r = service.send_due(conn, settings, date(2026, 12, 10), _at(LONDON, 2026, 12, 10, 21, 30), only_local=True)
    assert (r.sent, r.later) == (0, 1)
    r = service.send_due(conn, settings, date(2026, 12, 11), _at(LONDON, 2026, 12, 11, 6), only_local=True)
    assert r.later == 1                                      # before their run time
    mid2 = _approved(conn, "Lon2", "+447700900002", "Europe/London", date(2026, 12, 9))
    r = service.send_due(conn, settings, date(2026, 12, 11), _at(LONDON, 2026, 12, 11, 9, 30), only_local=True)
    assert (r.sent, r.failed) == (1, 1)                      # a day late still goes; two days doesn't
    assert _status(conn, mid2) == "failed" and "missed" in service.get_message(conn, mid2)["error"]
    assert _status(conn, mid) == "approved"                  # dry run: sends don't change status


def test_your_daily_run_time_is_their_time(env):
    settings, conn = env
    from crm import prefs
    prefs.save(conn, {"daily_run_time": "11:00"})
    _approved(conn, "Lon", "+447700900001", "Europe/London", date(2026, 12, 10))
    r = service.send_due(conn, settings, date(2026, 12, 10), _at(LONDON, 2026, 12, 10, 10, 30), only_local=True)
    assert r.later == 1
    info = service.local_send("2026-12-10", "Europe/London", service.run_time(conn))
    assert info["their_time"] == "11:00" and info["timezone"] == "Europe/London"
    assert datetime.fromisoformat(info["your_time"]) == _at(LONDON, 2026, 12, 10, 11)
    assert service.local_send("2026-12-10", None, service.run_time(conn)) is None


def test_paused_sends_nothing_anywhere(env, monkeypatch):
    monkeypatch.setenv("CRM_PAUSE", "1")
    settings = config.load()
    _, conn = env
    _approved(conn, "Lon", "+447700900001", "Europe/London", date(2026, 12, 10))
    r = service.send_due(conn, settings, date(2026, 12, 10), _at(LONDON, 2026, 12, 10, 10), only_local=True)
    assert (r.sent, r.paused, r.deferred) == (0, True, 1)


def test_the_five_minute_check_is_quiet_unless_something_goes(env, capsys):
    _, conn = env
    conn.execute("INSERT INTO daily_runs (day) VALUES (?)", (date.today().isoformat(),))   # already ran today
    conn.commit()
    assert cli.main(["run-daily", "--if-due"]) == 0
    assert capsys.readouterr().out == ""
    # somewhere it's daytime right now (zones from UTC-10 to UTC+14 cover every hour)
    zones = ["Pacific/Honolulu", "America/Los_Angeles", "America/New_York", "America/Sao_Paulo",
             "Atlantic/Azores", "Europe/London", "Europe/Berlin", "Europe/Moscow", "Asia/Dubai",
             "Asia/Kolkata", "Asia/Bangkok", "Asia/Shanghai", "Asia/Tokyo", "Australia/Sydney",
             "Pacific/Auckland", "Pacific/Kiritimati"]
    zone = next(z for z in zones if time(10) <= datetime.now(ZoneInfo(z)).time() < time(20))
    _approved(conn, "Far", "+68612345678", zone, datetime.now(ZoneInfo(zone)).date())
    cli.main(["run-daily", "--if-due"])
    assert "=== scheduled send" in capsys.readouterr().out


def test_api_says_when_it_goes_out_there(env):
    settings, conn = env
    _approved(conn, "Lon", "+447700900001", "Europe/London", date(2026, 12, 10))
    _approved(conn, "Here", "+12065550001", None, date(2026, 12, 10))
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    rows = {r["name"]: r for r in client.get("/outbox", headers=H).json()}
    assert rows["Lon"]["local_send"]["their_time"] == "09:05"
    assert rows["Here"]["local_send"] is None


# ---------- which time zones to offer ----------

@pytest.mark.parametrize("handle,code,first", [
    ("+44 7700 900123", "44", "Europe/London"), ("+353 87 123 4567", "353", "Europe/Dublin"),
    ("+81 90 1234 5678", "81", "Asia/Tokyo"), ("+61 412 345 678", "61", "Australia/Sydney"),
])
def test_suggested_from_their_number(handle, code, first):
    from crm import zones
    s = zones.suggest([handle])
    assert (s["code"], s["zones"][0]["zone"]) == (code, first)


@pytest.mark.parametrize("handles", [
    ["+1 206 555 0101"], ["(206) 555-0101"], ["sam@example.com"], ["+999 1234567"], []])
def test_no_suggestion_for_your_country_emails_or_unknown_codes(handles):
    from crm import zones
    assert zones.suggest(handles) is None


def test_suggestions_follow_your_home_country(monkeypatch):
    from crm import zones
    monkeypatch.setenv("CRM_DEFAULT_COUNTRY", "44")
    assert zones.suggest(["07700 900123"]) is None
    assert zones.suggest(["+1 206 555 0101"])["zones"][0]["zone"] == "America/New_York"


def test_any_other_number_of_theirs_counts(env):
    from crm import zones
    assert zones.suggest(["+1 206 555 0101", "+44 7700 900123"])["country"] == "UK"


def test_every_offered_zone_is_real():
    from zoneinfo import available_timezones

    from crm import zones
    known = available_timezones()
    offered = [z for _, (_, zs) in zones.COUNTRY_ZONES.items() for z, _ in zs] + [z for z, _ in zones.COMMON]
    assert [z for z in offered if z not in known] == []
    assert 20 <= len(zones.COMMON) <= 45     # short, not the full list


def test_contact_page_offers_their_zones(env):
    settings, conn = env
    uk = manage.add_contact(conn, "Ana", "+44 7700 900123")
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    choices = client.get(f"/contacts/{uk}", headers=H).json()["timezone_choices"]
    assert choices["suggested"]["zones"] == [{"zone": "Europe/London", "label": "London"}]
    assert {"zone": "Asia/Tokyo", "label": "Tokyo"} in choices["common"]
    group = manage.add_contact(conn, "Club", "chat1", kind="group")
    assert client.get(f"/contacts/{group}", headers=H).json()["timezone_choices"] is None
