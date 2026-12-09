"""A holiday's send time, spread out like the daily run: each person gets theirs at their
own minute in the send_spread window after it (their time, if they have a time zone),
unless the holiday is set to exact. A message's own time stays exact. While a window is
under way, the Mac is kept awake."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, manage, prefs, service, textdigest

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
XMAS = date(2026, 12, 25)
SPREAD = 30


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    settings = config.load()
    conn = db.connect(settings)
    prefs.save(conn, {"send_spread": str(SPREAD)})
    manage.edit_holiday(conn, "Christmas", send_at="18:00")
    sent = []

    def fake_send(conn, settings, row):     # a dry run leaves it approved: mark it sent here
        conn.execute("UPDATE outbox SET status = 'sent' WHERE id = ?", (row["id"],))
        conn.commit()
        sent.append(row["id"])
        return "sent"
    monkeypatch.setattr(service, "_send_one", fake_send)
    yield settings, conn, sent
    conn.close()


def _approved(conn, n=6, zone=None, status="approved", first=0):
    ids = []
    for i in range(first, first + n):
        cid = manage.add_contact(conn, f"Person {i}", f"+1206555{i:04d}")
        if zone:
            manage.edit_contact(conn, cid, timezone=zone)
        oid = manage.add_occasion(conn, cid, "holiday", label="Christmas")
        ids.append(conn.execute("INSERT INTO outbox (contact_id, occasion_id, send_on, body, status) "
                                "VALUES (?, ?, ?, 'Merry Christmas!', ?)",
                                (cid, oid, XMAS.isoformat(), status)).lastrowid)
    conn.commit()
    return ids


def _run_minutes(conn, settings, sent, start, minutes):
    """The 5-minute check, run every minute from start: {outbox id: minute it went}."""
    went = {}
    for m in range(minutes):
        now = start + timedelta(minutes=m)
        before = len(sent)
        service.send_due(conn, settings, now.date(), now, only_local=True)
        went.update({i: m for i in sent[before:]})
    return went


def _six_pm():
    return datetime(2026, 12, 25, 18, 0).astimezone()


def test_each_person_at_their_own_minute(env):
    settings, conn, sent = env
    ids = _approved(conn)
    went = _run_minutes(conn, settings, sent, _six_pm() - timedelta(minutes=2), SPREAD + 4)
    assert went == {i: service.offset(i, XMAS.isoformat(), SPREAD) + 2 for i in ids}
    assert len(set(went.values())) > 1                       # not all at once
    assert all(2 <= m < SPREAD + 2 for m in went.values())   # none before 6:00, all by 6:30


def test_exact_sends_them_all_at_once(env):
    settings, conn, sent = env
    manage.edit_holiday(conn, "Christmas", send_exact=True)
    ids = _approved(conn)
    went = _run_minutes(conn, settings, sent, _six_pm() - timedelta(minutes=2), 6)
    assert went == {i: 2 for i in ids}


def test_a_messages_own_time_stays_exact(env):
    settings, conn, sent = env
    [mid] = _approved(conn, 1)
    service.set_send_time(conn, mid, "17:00")
    went = _run_minutes(conn, settings, sent, datetime(2026, 12, 25, 16, 59).astimezone(), 3)
    assert went == {mid: 1}


def test_their_time_zone(env):
    settings, conn, sent = env
    ids = _approved(conn, 3, zone="Europe/London")
    their_six = datetime(2026, 12, 25, 18, 0, tzinfo=ZoneInfo("Europe/London")).astimezone()
    went = _run_minutes(conn, settings, sent, their_six, SPREAD)
    assert went == {i: service.offset(i, XMAS.isoformat(), SPREAD) for i in ids}


def test_missed_by_hours_it_goes_the_normal_way(env):
    settings, conn, sent = env
    manage.edit_holiday(conn, "Christmas", send_at="06:00")    # the Mac slept through it
    _approved(conn, 2)
    late = datetime(2026, 12, 25, 11, 0).astimezone()
    service.send_due(conn, settings, XMAS, late)                # the daily-run path takes them
    assert len(sent) == 2


def test_the_mac_is_kept_awake_while_the_window_is_under_way(env):
    settings, conn, _ = env
    ids = _approved(conn)
    last = max(_six_pm() + timedelta(minutes=service.offset(i, XMAS.isoformat(), SPREAD)) for i in ids)
    check = lambda m: service.send_due(conn, settings, XMAS, _six_pm() + timedelta(minutes=m),   # noqa: E731
                                       only_local=True)
    assert service.send_due(conn, settings, XMAS, _six_pm() - timedelta(minutes=1), only_local=True).awake_until is None
    first = check(0)
    assert first.awake_until == last if first.later else first.awake_until is None
    assert check(SPREAD).awake_until is None                    # all sent
    manage.edit_holiday(conn, "Christmas", send_exact=True)
    _approved(conn, 2, first=10)
    assert check(-1).awake_until is None                        # exact: nothing to stay up for


def test_stay_awake_runs_caffeinate_until_the_next_check(env, monkeypatch):
    from types import SimpleNamespace
    calls = []
    monkeypatch.setattr(cli.shutil, "which", lambda name: "/usr/bin/caffeinate")
    monkeypatch.setattr("subprocess.Popen", lambda args, **kw: calls.append(args))
    soon = datetime.now().astimezone()
    cli._stay_awake(SimpleNamespace(awake_until=None))
    cli._stay_awake(SimpleNamespace(awake_until=soon + timedelta(minutes=2)))
    cli._stay_awake(SimpleNamespace(awake_until=soon + timedelta(hours=1)))
    assert [a[:3] for a in calls] == [["caffeinate", "-i", "-t"]] * 2
    assert 170 <= int(calls[0][3]) <= 180 and int(calls[1][3]) == 360   # 2 min + 1, then capped at 6
    monkeypatch.setattr(cli.shutil, "which", lambda name: None)       # not a Mac: nothing
    cli._stay_awake(SimpleNamespace(awake_until=soon + timedelta(hours=1)))
    assert len(calls) == 2


def test_the_window_is_shown(env):
    settings, conn, _ = env
    [mid] = _approved(conn, 1, status="draft")
    assert f"#{mid} Person 0 · Christmas · Fri, Dec 25 6:00 PM–6:30 PM" in textdigest.drafts_section(
        conn, [mid], textdigest.day_formatter(conn), XMAS)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    [row] = client.get("/outbox", headers=H).json()
    assert (row["send_time"]["at"], row["send_time"]["until"], row["send_time"]["own"]) == ("18:00", "18:30", False)
    assert "send_exact" not in row
    manage.edit_holiday(conn, "Christmas", send_exact=True)
    [row] = client.get("/outbox", headers=H).json()
    assert row["send_time"]["until"] is None


def test_holiday_api_and_cli(env, capsys):
    settings, conn, _ = env
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    h = client.get("/holidays/Christmas", headers=H).json()
    assert (h["send_at"], h["send_exact"]) == ("18:00", False)
    assert client.patch("/holidays/Christmas", json={"send_exact": True}, headers=H).json()["send_exact"] is True
    assert cli.main(["holiday", "edit", "Christmas", "--spread"]) == 0
    assert "sent 6:00 PM–6:30 PM" in capsys.readouterr().out
    assert cli.main(["holiday", "show", "Christmas"]) == 0
    assert "(spread out;" in capsys.readouterr().out
    assert cli.main(["holiday", "edit", "Christmas", "--exact"]) == 0
    assert "sent at 6:00 PM" in capsys.readouterr().out
    assert manage.get_holiday(conn, "Christmas").send_exact is True
