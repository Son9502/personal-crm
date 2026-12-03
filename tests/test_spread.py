"""Spreading sends over a window after the daily run time, so everyone doesn't get their
message at the same moment."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, manage, prefs, service

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
DAY = date(2026, 12, 10)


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


def _here(hh, mm=0, day=DAY):
    return datetime(day.year, day.month, day.day, hh, mm).astimezone()


def _approved(conn, n, send_on=DAY, zone=None):
    ids = []
    for i in range(n):
        cid = manage.add_contact(conn, f"P{len(ids)}-{send_on}-{zone}-{i}", f"+1206555{1000 + i + n * 7:04d}"
                                 if not zone else f"+44770090{1000 + i:04d}")
        if zone:
            manage.edit_contact(conn, cid, timezone=zone)
        mid = service.write_message(conn, cid, "Hi", send_on, date(2026, 12, 1))
        service.set_status(conn, mid, "approved")
        ids.append(mid)
    return ids


def test_each_message_has_its_own_steady_minute():
    minutes = [service.offset(i, "2026-12-10", 60) for i in range(1, 200)]
    assert all(0 <= m < 60 for m in minutes)
    assert len(set(minutes)) > 30                                  # spread, not bunched
    assert minutes == [service.offset(i, "2026-12-10", 60) for i in range(1, 200)]   # never moves
    assert service.offset(5, "2026-12-10", 0) == 0


def test_off_sends_everyone_at_the_daily_run(env):
    settings, conn = env
    _approved(conn, 5)
    r = service.send_due(conn, settings, DAY, _here(9, 5))
    assert (r.sent, r.later) == (5, 0)
    assert service.send_due(conn, settings, DAY, _here(9, 30), only_local=True).sent == 0   # unchanged when off


def test_spread_over_an_hour(env):
    settings, conn = env
    prefs.save(conn, {"send_spread": "60"})
    ids = _approved(conn, 12)
    due_at = {i: service.offset(i, DAY.isoformat(), 60) for i in ids}
    r = service.send_due(conn, settings, DAY, _here(9, 5))
    assert r.sent == sum(1 for m in due_at.values() if m == 0) and r.later == 12 - r.sent
    # each one goes at its own minute, not before
    for mid, m in due_at.items():
        if m == 0:
            continue
        before = _here(9, 5) + timedelta(minutes=m - 1)
        assert mid not in _sent(conn, settings, before)
        assert mid in _sent(conn, settings, before + timedelta(minutes=1))
    # by the end of the hour, everyone
    r = service.send_due(conn, settings, DAY, _here(10, 5), only_local=True)
    assert (r.sent, r.later) == (12, 0)


def _sent(conn, settings, now):
    """Which messages a 5-minute check at `now` would send (dry run: nothing changes)."""
    out = []
    real = service._send_one

    def spy(c, s, row):
        out.append(row["id"])
        return real(c, s, row)
    service._send_one = spy
    try:
        service.send_due(conn, settings, DAY, now, only_local=True)
    finally:
        service._send_one = real
    return out


def test_your_daily_run_time_moves_the_window(env):
    settings, conn = env
    prefs.save(conn, {"send_spread": "30", "daily_run_time": "11:00"})
    _approved(conn, 6)
    assert service.send_due(conn, settings, DAY, _here(10, 59), only_local=True).sent == 0
    assert service.send_due(conn, settings, DAY, _here(11, 30), only_local=True).sent == 6


def test_late_ones_dont_wait_and_never_late_in_the_evening(env):
    settings, conn = env
    prefs.save(conn, {"send_spread": "120"})
    _approved(conn, 3, send_on=DAY - timedelta(days=1))
    r = service.send_due(conn, settings, DAY, _here(9, 5))
    assert (r.sent, r.later) == (3, 0)
    # approved today after the evening: the 5-minute check waits for tomorrow's run
    _approved(conn, 2, send_on=DAY)
    assert service.send_due(conn, settings, DAY, _here(21, 30), only_local=True).sent == 0


def test_their_time_zone_gets_the_same_window_there(env):
    settings, conn = env
    prefs.save(conn, {"send_spread": "60"})
    london = ZoneInfo("Europe/London")
    ids = _approved(conn, 8, zone="Europe/London")
    r = service.send_due(conn, settings, DAY, datetime(2026, 12, 10, 9, 4, tzinfo=london), only_local=True)
    assert r.sent == 0 and r.later == 8
    r = service.send_due(conn, settings, DAY, datetime(2026, 12, 10, 10, 5, tzinfo=london), only_local=True)
    assert r.sent == 8
    first = min(ids, key=lambda i: service.offset(i, DAY.isoformat(), 60))
    m = service.offset(first, DAY.isoformat(), 60)
    at = datetime(2026, 12, 10, 9, 5, tzinfo=london) + timedelta(minutes=m)
    assert first in _sent(conn, settings, at)


def test_drafts_show_the_window(env):
    settings, conn = env
    prefs.save(conn, {"send_spread": "60"})
    _approved(conn, 1)
    _approved(conn, 1, zone="Europe/London")
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    rows = client.get("/outbox", headers=H).json()
    here, there = (next(r for r in rows if not r["local_send"]), next(r for r in rows if r["local_send"]))
    assert here["send_window"] == {"from": "09:05", "until": "10:05"}
    assert (there["send_window"], there["local_send"]["their_until"]) == (None, "10:05")
    prefs.save(conn, {"send_spread": "0"})
    rows = client.get("/outbox", headers=H).json()
    assert all(r["send_window"] is None for r in rows)
    assert all(r["local_send"] is None or r["local_send"]["their_until"] is None for r in rows)


def test_setting_from_the_cli(env, capsys):
    assert cli.main(["settings", "set", "send_spread", "60"]) == 0
    assert "send_spread = 60" in capsys.readouterr().out
    assert cli.main(["settings", "set", "send_spread", "45"]) != 0
