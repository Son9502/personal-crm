"""A holiday with its own send time (e.g. New Year's at midnight): its messages go then,
in the person's time zone if they have one, even late at night; missed by more than 3
hours, they go the normal way."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, holidays, manage, service
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
NYD = date(2027, 1, 1)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.setenv("TZ", "America/Los_Angeles")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _here(y, m, d, hh, mm=0):
    return datetime(y, m, d, hh, mm).astimezone()


def _approved_new_year(conn, name="Sam Lee", handle="+12065550101", zone=None):
    cid = manage.add_contact(conn, name, handle)
    if zone:
        manage.edit_contact(conn, cid, timezone=zone)
    oid = manage.add_occasion(conn, cid, "holiday", label="New Year")
    mid = conn.execute("INSERT INTO outbox (contact_id, occasion_id, send_on, body, status) "
                       "VALUES (?, ?, ?, 'Happy New Year!', 'approved')", (cid, oid, NYD.isoformat())).lastrowid
    conn.commit()
    return mid


@pytest.mark.parametrize("text,want", [
    ("00:00", "00:00"), ("0:00", "00:00"), ("midnight", "00:00"), ("12am", "00:00"), ("12 AM", "00:00"),
    ("8:30 AM", "08:30"), ("8:30pm", "20:30"), ("noon", "12:00"), ("20:15", "20:15"), ("default", None), ("", None),
])
def test_parsing_send_times(text, want):
    assert holidays.parse_send_at(text) == want


@pytest.mark.parametrize("bad", ["8", "25:00", "13pm", "soon", "7:61"])
def test_bad_send_times(bad):
    with pytest.raises(UserError):
        holidays.parse_send_at(bad)


def test_midnight_new_year(env):
    settings, conn = env
    manage.edit_holiday(conn, "New Year", send_at="midnight")
    mid = _approved_new_year(conn)
    # the daily run on Dec 31 doesn't send it early
    r = service.send_due(conn, settings, date(2026, 12, 31), _here(2026, 12, 31, 9, 5))
    assert (r.sent, r.later) == (0, 1)
    assert service.send_due(conn, settings, date(2026, 12, 31), _here(2026, 12, 31, 23, 55), only_local=True).sent == 0
    # the 5-minute check right after midnight sends it, despite the 9 PM cutoff
    r = service.send_due(conn, settings, NYD, _here(2027, 1, 1, 0, 1), only_local=True)
    assert r.sent == 1
    assert service.get_message(conn, mid)["status"] == "approved"     # dry run leaves it


def test_their_midnight_in_their_time_zone(env):
    settings, conn = env
    manage.edit_holiday(conn, "New Year", send_at="00:00")
    _approved_new_year(conn, zone="Europe/London")
    london = ZoneInfo("Europe/London")
    # 3:55 PM Dec 31 here = 11:55 PM in London: not yet
    assert service.send_due(conn, settings, date(2026, 12, 31), datetime(2026, 12, 31, 23, 55, tzinfo=london),
                            only_local=True).sent == 0
    assert service.send_due(conn, settings, date(2026, 12, 31), datetime(2027, 1, 1, 0, 2, tzinfo=london),
                            only_local=True).sent == 1


def test_missed_by_more_than_three_hours_goes_the_normal_way(env):
    settings, conn = env
    manage.edit_holiday(conn, "New Year", send_at="00:00")
    _approved_new_year(conn)
    # the Mac slept through midnight; at 4 AM the 5-minute check waits for the daily run
    assert service.send_due(conn, settings, NYD, _here(2027, 1, 1, 4, 0), only_local=True).sent == 0
    # within 3 hours it still goes
    assert service.send_due(conn, settings, NYD, _here(2027, 1, 1, 2, 59), only_local=True).sent == 1
    # and the daily run sends a missed one as usual
    assert service.send_due(conn, settings, NYD, _here(2027, 1, 1, 9, 5)).sent == 1


def test_no_send_time_is_unchanged(env):
    settings, conn = env
    _approved_new_year(conn)
    assert service.send_due(conn, settings, NYD, _here(2027, 1, 1, 0, 1), only_local=True).sent == 0
    assert service.send_due(conn, settings, NYD, _here(2027, 1, 1, 9, 5)).sent == 1


def test_wake_command_and_api(env):
    settings, conn = env
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    h = client.patch("/holidays/New Year", json={"send_at": "midnight"}, headers=H).json()
    assert h["send_at"] == "00:00"
    assert h["wake_command"].startswith('sudo pmset schedule wake "12/31/') and h["wake_command"].endswith('23:55:00"')
    assert client.patch("/holidays/New Year", json={"send_at": "soon"}, headers=H).status_code == 400
    _approved_new_year(conn)
    [row] = client.get("/outbox", headers=H).json()
    assert row["send_time"]["at"] == "00:00" and row["send_window"] is None and row["local_send"] is None
    assert "holiday_send_at" not in row
    h = client.patch("/holidays/New Year", json={"send_at": "default"}, headers=H).json()
    assert (h["send_at"], h["wake_command"]) == (None, None)
    assert client.get("/outbox", headers=H).json()[0]["send_time"] is None


def test_cli(env, capsys):
    assert cli.main(["holiday", "edit", "New Year", "--send-at", "midnight"]) == 0
    assert "sent at 12:00 AM" in capsys.readouterr().out          # in your time format
    assert cli.main(["holiday", "show", "New Year"]) == 0
    out = capsys.readouterr().out
    assert "sent at 12:00 AM on the day (all at exactly that time" in out and "sudo pmset schedule wake" in out
    assert cli.main(["holiday", "edit", "New Year", "--send-at", "default"]) == 0
    assert "sent at" not in capsys.readouterr().out
