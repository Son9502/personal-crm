"""A message with its own send time (crm send-at, PATCH /outbox/{id}/send-time, or a time
on a one-off message): it goes then on its day, in the person's time zone if they have one,
even after 9 PM, and over its holiday's time; missed by more than 3 hours, it goes the
normal way. It stays approved, and the digest, Today and the outbox show the time."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, manage, prefs, service, textdigest, today
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
DAY = date(2026, 12, 10)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _here(hh, mm=0, d=10):
    return datetime(2026, 12, d, hh, mm).astimezone()


def _approved(conn, at, zone=None, name="Sam Lee", handle="+12065550101"):
    cid = manage.add_contact(conn, name, handle)
    if zone:
        manage.edit_contact(conn, cid, timezone=zone)
    mid = service.write_message(conn, cid, "Break a leg tonight!", DAY, DAY, "Show", at)
    service.set_status(conn, mid, "approved")
    return mid


def test_it_waits_for_its_time_not_the_daily_run(env):
    settings, conn = env
    _approved(conn, "6pm")
    assert service.send_due(conn, settings, DAY, _here(9, 5)).sent == 0
    assert service.send_due(conn, settings, DAY, _here(17, 55), only_local=True).sent == 0
    assert service.send_due(conn, settings, DAY, _here(18, 1), only_local=True).sent == 1


def test_late_at_night_is_fine_when_you_chose_it(env):
    settings, conn = env
    _approved(conn, "22:30")
    assert service.send_due(conn, settings, DAY, _here(22, 31), only_local=True).sent == 1


def test_their_time_zone(env):
    settings, conn = env
    _approved(conn, "midnight", zone="Europe/London")
    their_midnight = datetime(2026, 12, 10, tzinfo=ZoneInfo("Europe/London"))
    for minutes, want in ((-5, 0), (1, 1)):          # just before, then just after, on this Mac's clock
        now = (their_midnight + timedelta(minutes=minutes)).astimezone()
        assert service.send_due(conn, settings, now.date(), now, only_local=True).sent == want


def test_missed_by_hours_it_goes_the_normal_way(env):
    settings, conn = env
    _approved(conn, "7am")                       # the Mac slept through it
    assert service.send_due(conn, settings, DAY, _here(11, 0)).sent == 1


def test_its_own_time_wins_over_the_holidays(env):
    settings, conn = env
    manage.edit_holiday(conn, "New Year", send_at="midnight")
    cid = manage.add_contact(conn, "Sam Lee", "+12065550101")
    oid = manage.add_occasion(conn, cid, "holiday", label="New Year")
    mid = conn.execute("INSERT INTO outbox (contact_id, occasion_id, send_on, body, status) "
                       "VALUES (?, ?, '2027-01-01', 'Happy New Year!', 'approved')", (cid, oid)).lastrowid
    conn.commit()
    service.set_send_time(conn, mid, "10am")
    ny = date(2027, 1, 1)
    at = lambda hh: datetime(2027, 1, 1, hh, 1).astimezone()   # noqa: E731
    assert service.send_due(conn, settings, ny, at(0), only_local=True).sent == 0
    assert service.send_due(conn, settings, ny, at(10), only_local=True).sent == 1


def test_setting_and_clearing_the_time(env):
    _, conn = env
    mid = _approved(conn, None)
    assert service.get_message(conn, mid)["send_at"] is None
    assert service.set_send_time(conn, mid, "5:30 pm") == "17:30"
    row = service.get_message(conn, mid)
    assert (row["send_at"], row["status"]) == ("17:30", "approved")   # no re-approving
    assert service.set_send_time(conn, mid, "default") is None
    with pytest.raises(UserError, match="isn't|must look like"):
        service.set_send_time(conn, mid, "soon")
    service.set_status(conn, mid, "skipped")
    with pytest.raises(UserError, match="already been sent or skipped"):
        service.set_send_time(conn, mid, "6pm")
    with pytest.raises(UserError, match="No message #999"):
        service.set_send_time(conn, 999, "6pm")


def test_the_digest_today_and_outbox_show_it(env):
    _, conn = env
    cid = manage.add_contact(conn, "Ada", "+15550000001")
    oid = manage.add_occasion(conn, cid, "birthday", "1990-12-10")
    mid = conn.execute("INSERT INTO outbox (contact_id, occasion_id, send_on, body, status, send_at) "
                       "VALUES (?, ?, '2026-12-10', 'Happy birthday!', 'draft', '18:00')", (cid, oid)).lastrowid
    conn.commit()
    assert f"#{mid} Ada · Birthday · Thu, Dec 10 at 6:00 PM" in textdigest.drafts_section(
        conn, [mid], textdigest.day_formatter(conn), DAY)
    service.set_status(conn, mid, "approved")
    [o] = today.occasions(conn, DAY)
    assert o["plan_text"] == "text sends at 6:00 PM"
    prefs.save(conn, {"time_format": "24h"})
    assert today.occasions(conn, DAY)[0]["plan_text"] == "text sends at 18:00"


def test_api(env):
    settings, conn = env
    cid = manage.add_contact(conn, "Sam Lee", "+12065550101")
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    made = client.post(f"/contacts/{cid}/messages", headers=H,
                       json={"body": "Break a leg!", "send_on": "2099-01-01", "send_at": "5pm"})
    assert made.status_code == 201 and made.json()["send_at"] == "17:00"
    mid = made.json()["id"]
    [row] = client.get("/outbox", headers=H).json()
    assert row["send_time"]["at"] == "17:00" and row["send_time"]["own"] is True
    assert row["send_window"] is None and row["local_send"] is None and "timed_at" not in row
    r = client.patch(f"/outbox/{mid}/send-time", json={"send_at": ""}, headers=H)
    assert r.json() == {"send_at": None}
    assert client.get("/outbox", headers=H).json()[0]["send_time"] is None
    assert client.patch(f"/outbox/{mid}/send-time", json={"send_at": "soon"}, headers=H).status_code == 400


def test_cli(env, capsys):
    _, conn = env
    cid = manage.add_contact(conn, "Sam Lee", "+12065550101")
    cli.main(["--today", "2026-12-10", "write", str(cid), "Break a leg!", "--at", "5pm"])
    assert "on 2026-12-10 at 17:00" in capsys.readouterr().out
    mid = conn.execute("SELECT MAX(id) FROM outbox").fetchone()[0]
    cli.main(["send-at", str(mid), "midnight"])
    assert f"#{mid}: goes at 00:00" in capsys.readouterr().out
    cli.main(["outbox"])
    assert "2026-12-10 00:00" in capsys.readouterr().out
    cli.main(["send-at", str(mid), "default"])
    assert "back to the holiday's time or the daily run time" in capsys.readouterr().out
