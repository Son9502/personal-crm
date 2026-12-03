"""Calls from macOS's call history (a fake CallHistory.storedata, never the real one):
what's read and what's refused, counts per day, and calls counting as being in touch
(last contact, rhythm, Reach out, the report, stale)."""

import sqlite3
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from crm import activity, api, calls, cli, config, db, manage, reminders, service, tags

TODAY = date(2026, 12, 1)
TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
APPLE_EPOCH = datetime(2001, 1, 1, tzinfo=UTC)


def _apple(day: str, hour: int = 12) -> float:
    when = datetime.fromisoformat(f"{day}T{hour:02d}:00:00").astimezone(UTC)
    return (when - APPLE_EPOCH).total_seconds()


def _make_history(path, rows, groups=()):
    """rows: (address, day, outgoing, seconds). groups: Z_PKs that were group calls."""
    path.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(path)
    src.executescript("""
        CREATE TABLE ZCALLRECORD (Z_PK INTEGER PRIMARY KEY, ZANSWERED INTEGER, ZCALLTYPE INTEGER,
            ZORIGINATED INTEGER, ZDATE TIMESTAMP, ZDURATION FLOAT, ZADDRESS VARCHAR, ZNAME VARCHAR,
            ZLOCATION VARCHAR, ZSERVICE_PROVIDER VARCHAR);
        CREATE TABLE ZHANDLE (Z_PK INTEGER PRIMARY KEY, ZVALUE VARCHAR, ZNORMALIZEDVALUE VARCHAR);
        CREATE TABLE Z_2REMOTEPARTICIPANTHANDLES (Z_2REMOTEPARTICIPANTCALLS INTEGER,
            Z_4REMOTEPARTICIPANTHANDLES INTEGER);
    """)
    for pk, (address, day, outgoing, seconds) in enumerate(rows, start=1):
        src.execute("INSERT INTO ZCALLRECORD VALUES (?, ?, 1, ?, ?, ?, ?, 'Secret Name', 'Secret Town', "
                    "'com.apple.Telephony')",
                    (pk, int(seconds > 0 and not outgoing), int(outgoing), _apple(day), seconds, address))
        participants = 3 if pk in groups else 1
        src.executemany("INSERT INTO Z_2REMOTEPARTICIPANTHANDLES VALUES (?, ?)",
                        [(pk, n) for n in range(participants)])
    src.commit()
    src.close()


@pytest.fixture
def env(tmp_path, monkeypatch):
    history = tmp_path / "calls" / "CallHistory.storedata"
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.setenv("CRM_CALL_DB", str(history))
    monkeypatch.delenv("CRM_MY_HANDLE", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn, history
    conn.close()


def _people(conn):
    sam = manage.add_contact(conn, "Sam Lee", "+12065550001", other_handles=["sam@example.com"])
    bo = manage.add_contact(conn, "Bo Diddley", "+12065550002")
    return sam, bo


ROWS = [
    ("(206) 555-0001", "2026-11-20", True, 300),     # Sam: you called, 5 min
    ("+12065550001", "2026-11-20", False, 60),       # Sam called you
    ("2065550001", "2026-11-25", False, 0),          # Sam: missed
    ("sam@example.com", "2026-11-28", True, 600),    # Sam on FaceTime
    ("+12065550001", "2026-11-29", True, 0),         # you called, no answer: nothing
    ("+12065550002", "2026-11-10", False, 120),      # Bo called you
    ("+12065550002", "2026-11-12", True, 900),       # a group call with Bo in it: left out
    ("+19995550000", "2026-11-15", True, 100),       # not a contact
]


def test_counts_per_day_each_way_and_last_calls(env):
    settings, conn, history = env
    sam, bo = _people(conn)
    _make_history(history, ROWS, groups={7})
    result = calls.sync(conn, settings, TODAY)
    assert (result.found, result.calls, result.contacts) == (True, 7, 2)
    days = conn.execute("SELECT contact_id, day, outgoing, incoming, missed, seconds FROM call_days "
                        "ORDER BY contact_id, day").fetchall()
    assert [tuple(r) for r in days] == [
        (sam, "2026-11-20", 1, 1, 0, 360), (sam, "2026-11-25", 0, 0, 1, 0), (sam, "2026-11-28", 1, 0, 0, 600),
        (bo, "2026-11-10", 0, 1, 0, 120)]
    s = calls.summary(conn, sam, TODAY)
    assert s["last_call_at"].startswith("2026-11-28") and s["last_outgoing_at"].startswith("2026-11-28")
    assert s["last_incoming_at"].startswith("2026-11-20")
    assert (s["outgoing"], s["incoming"], s["missed"], s["minutes"]) == (2, 1, 1, 16)


def test_never_reads_names_locations_or_participants(env):
    _, _, history = env
    _make_history(history, ROWS, groups={7})
    src = calls._open(history)
    for sql in ("SELECT ZNAME FROM ZCALLRECORD", "SELECT ZLOCATION FROM ZCALLRECORD",
                "SELECT ZVALUE FROM ZHANDLE", "SELECT * FROM ZCALLRECORD"):
        with pytest.raises(sqlite3.DatabaseError, match="not authorized|prohibited"):
            src.execute(sql).fetchall()
    src.close()


def test_opened_read_only(env):
    _, _, history = env
    _make_history(history, ROWS, groups={7})
    src = calls._open(history)
    with pytest.raises(sqlite3.DatabaseError):
        src.execute("DELETE FROM ZCALLRECORD")
    src.close()


def test_no_history_or_turned_off_changes_nothing(env, monkeypatch):
    settings, conn, _ = env
    _people(conn)
    assert calls.sync(conn, settings, TODAY) == calls.Result()
    assert "no call history" in calls.describe(calls.Result())
    monkeypatch.setenv("CRM_CALLS", "0")
    assert config.load().call_db is None


def test_a_changed_layout_stops_only_calls(env, capsys):
    settings, conn, history = env
    history.parent.mkdir(parents=True)
    src = sqlite3.connect(history)
    src.execute("CREATE TABLE ZCALLRECORD (Z_PK INTEGER PRIMARY KEY, ZADDRESS VARCHAR)")
    src.close()
    with pytest.raises(calls.CallsError, match="no ZDATE"):
        calls.sync(conn, settings, TODAY)
    assert "Call counting skipped" in calls.sync_quietly(conn, settings, TODAY)
    assert cli.main(["--today", "2026-12-01", "run-daily"]) == 0
    assert "Call counting skipped" in capsys.readouterr().err


def test_resync_refills_the_window_without_doubling(env):
    settings, conn, history = env
    sam, _ = _people(conn)
    conn.execute("INSERT INTO call_days (contact_id, day, outgoing) VALUES (?, '2020-01-05', 3)", (sam,))
    _make_history(history, ROWS, groups={7})
    calls.sync(conn, settings, TODAY)
    calls.sync(conn, settings, TODAY)
    assert conn.execute("SELECT SUM(outgoing) FROM call_days WHERE contact_id = ?", (sam,)).fetchone()[0] == 5


def test_a_call_counts_as_last_contact_reach_out_and_stale(env):
    settings, conn, history = env
    sam, bo = _people(conn)
    tags.tag_contacts(conn, "close", [sam, bo])
    reminders.set_tag_every(conn, "close", 14)
    assert {r["name"] for r in reminders.due(conn, TODAY)} == {"Sam Lee", "Bo Diddley"}   # never in touch
    _make_history(history, ROWS, groups={7})
    calls.sync(conn, settings, TODAY)
    last = {r["name"]: r["last_contact"][:10] for r in manage.list_contacts(conn)}
    assert last == {"Sam Lee": "2026-11-28", "Bo Diddley": "2026-11-10"}
    assert [r["name"] for r in reminders.due(conn, TODAY)] == ["Bo Diddley"]   # 21 days; Sam 3
    assert [r["name"] for r in service.stale_contacts(conn, 0)] == ["Bo Diddley", "Sam Lee"]
    assert service.stale_contacts(conn, 10**4) == []


def test_missed_and_unanswered_calls_dont_count(env):
    settings, conn, history = env
    sam, _ = _people(conn)
    _make_history(history, [("+12065550001", "2026-11-30", False, 0), ("+12065550001", "2026-11-30", True, 0)])
    calls.sync(conn, settings, TODAY)
    assert next(r for r in manage.list_contacts(conn) if r["id"] == sam)["last_contact"] == ""
    assert conn.execute("SELECT missed FROM call_days").fetchone()[0] == 1


def test_call_days_join_message_days_for_the_rhythm(env):
    settings, conn, history = env
    sam, _ = _people(conn)
    conn.executemany("INSERT INTO contact_activity_days (contact_id, day, sent, received) VALUES (?, ?, 1, 0)",
                     [(sam, d) for d in ("2026-10-01", "2026-10-11", "2026-10-21")])
    _make_history(history, [("+12065550001", "2026-10-31", True, 60), ("+12065550001", "2026-10-21", False, 30)])
    calls.sync(conn, settings, TODAY)
    r = activity.rhythms(conn, TODAY)[sam]
    assert (r["active_days"], r["usual_gap"], r["silence"]) == (4, 10, 31)


def test_report_has_calls_and_someone_only_called_is_in_touch(env):
    settings, conn, history = env
    sam, bo = _people(conn)
    _make_history(history, ROWS, groups={7})
    calls.sync(conn, settings, TODAY)
    rep = activity.report(conn, TODAY, 3)
    by = {p["name"]: p for p in rep["people"]}
    assert (by["Sam Lee"]["calls"], by["Bo Diddley"]["calls"], by["Sam Lee"]["total"]) == (3, 1, 0)
    assert (rep["totals"]["calls"], rep["totals"]["in_touch"]) == (4, 2)


def test_adding_someone_counts_their_calls(env):
    settings, conn, history = env
    _make_history(history, ROWS, groups={7})
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    made = client.post("/contacts", json={"name": "Bo Diddley", "handle": "+12065550002"}, headers=H).json()
    assert made["calls"]["last_incoming_at"].startswith("2026-11-10")
    assert made["calls"]["incoming"] == 1


def test_sync_stats_line(env, capsys):
    _, conn, history = env
    _people(conn)
    _make_history(history, ROWS, groups={7})
    cli.main(["--today", "2026-12-01", "sync-stats"])
    assert "Calls: 2 contact(s) you talked to in the last 36 months (7 one-to-one call(s) read)" in \
        capsys.readouterr().out
