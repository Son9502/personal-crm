"""Reach out: people you're only in touch with around holidays (any in Holidays) and their own
birthday or anniversary get nudged in between: once it's been 90 days, unless one of those
is in the next 2 weeks."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, config, db, manage, reminders, tags

TODAY = date(2026, 9, 15)          # Halloween is 46 days off: nothing close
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


def _days(conn, contact_id, days, *, table="contact_activity_days"):
    conn.executemany(f"INSERT INTO {table} (contact_id, day, sent, received) VALUES (?, ?, 1, 0)",
                     [(contact_id, d) for d in days])
    conn.execute("INSERT OR REPLACE INTO contact_stats (contact_id, last_sent_at, synced_at) VALUES (?, ?, ?)",
                 (contact_id, f"{max(days)} 12:00:00", f"{TODAY} 08:00:00"))
    conn.commit()


def _ade(conn):
    """Christmas, the day after, New Year and their birthday (May 3): nothing else."""
    ade = manage.add_contact(conn, "Ade", "+12065550101")
    manage.add_occasion(conn, ade, "birthday", "05-03")
    _days(conn, ade, ["2025-12-25", "2025-12-26", "2026-01-01", "2026-05-03"])
    return ade


def _due(conn, today=TODAY, **kw):
    return {r["name"]: r for r in reminders.due(conn, today, **kw)}


def test_only_around_holidays_and_their_birthday_is_due_after_90_days(env):
    _, conn = env
    ade = _ade(conn)
    info = reminders.holiday_only(conn, TODAY)[ade]
    assert info["labels"] == ["Christmas", "New Year", "their birthday"]
    assert (info["around"], info["days"]) == (4, 4)
    row = _due(conn)["Ade"]
    reason = "only in touch around Christmas, New Year and their birthday: 4 of 4 days this year"
    assert row["reasons"] == [reason] and row["holiday_only"] == reason
    assert row["overdue_by"] == 135 - 90                      # May 3 to Sep 15 is 135 days
    assert reminders.describe_due(row) == f"135 days since you were in touch ({reason})"


def test_not_yet_90_days(env):
    _, conn = env
    _ade(conn)
    early = date(2026, 7, 1)                                  # 59 days after their birthday
    assert "Ade" not in _due(conn, early)
    row = _due(conn, early, everyone=True)["Ade"]
    assert not row["due"] and row["due_in"] == 31 and row["holiday_only"]


def test_not_nudged_just_before_a_holiday_or_their_birthday(env):
    _, conn = env
    _ade(conn)
    before_christmas = date(2026, 12, 15)                     # Christmas Eve in 9 days
    assert "Ade" not in _due(conn, before_christmas)
    assert _due(conn, before_christmas, everyone=True)["Ade"]["due_in"] == 10


def test_someone_you_talk_to_all_year_is_not_holiday_only(env):
    _, conn = env
    bo = manage.add_contact(conn, "Bo", "+12065550102")
    _days(conn, bo, ["2025-12-25", "2026-01-01", "2026-03-09", "2026-03-20", "2026-04-28"])
    assert bo not in reminders.holiday_only(conn, TODAY)      # 2 of 5 around holidays
    assert _due(conn)["Bo"]["holiday_only"] is None          # due by their rhythm, not this


def test_most_days_around_holidays_is_enough(env):
    _, conn = env
    cy = manage.add_contact(conn, "Cy", "+12065550103")
    _days(conn, cy, ["2025-12-24", "2025-12-25", "2025-12-31", "2026-01-01", "2026-04-05",
                     "2026-02-14", "2026-02-17", "2026-03-10", "2026-06-21", "2026-07-04"])
    info = reminders.holiday_only(conn, TODAY)[cy]            # 9 of 10: one ordinary day
    assert (info["around"], info["days"]) == (9, 10)
    assert "9 of 10 days" in _due(conn, everyone=True)["Cy"]["holiday_only"]   # 73 days: not due yet
    assert reminders.describe_holiday_only(info) == (
        "only in touch around Christmas Eve, Christmas, New Year's Eve and 6 more: 9 of 10 days this year")


@pytest.mark.parametrize("days", [
    ["2025-12-25"],                                           # one day isn't a pattern
    ["2025-12-25", "2025-12-26"],                             # one occasion, however many days
    ["2025-10-20", "2026-03-03"],                             # nowhere near anything
])
def test_not_enough_to_call_it_holidays_only(env, days):
    _, conn = env
    dee = manage.add_contact(conn, "Dee", "+12065550104")
    _days(conn, dee, days)
    assert dee not in reminders.holiday_only(conn, TODAY)
    assert "Dee" not in _due(conn)


def test_a_holiday_you_added_counts(env):
    _, conn = env
    manage.add_holiday(conn, "Diwali", date_value="11-08")
    eve = manage.add_contact(conn, "Eve", "+12065550105")
    _days(conn, eve, ["2025-11-08", "2025-11-09", "2026-04-05"], table="whatsapp_activity_days")
    assert reminders.holiday_only(conn, TODAY)[eve]["labels"] == ["Diwali", "Easter"]


def test_older_history_is_ignored(env):
    _, conn = env
    fay = manage.add_contact(conn, "Fay", "+12065550106")
    _days(conn, fay, ["2024-12-25", "2025-01-01", "2026-03-10", "2026-03-11"])
    assert fay not in reminders.holiday_only(conn, TODAY)     # last year's holidays are out of range


def test_never_snooze_quiet_tags_and_group_chats_still_apply(env):
    _, conn = env
    ade = _ade(conn)
    reminders.snooze(conn, ade, date(2026, 10, 1))
    assert "Ade" not in _due(conn)
    reminders.snooze(conn, ade, None)
    reminders.set_contact_every(conn, ade, 0)                 # never remind me
    assert "Ade" not in _due(conn)
    reminders.set_contact_every(conn, ade, None)
    tags.tag_contacts(conn, "work", [ade])
    conn.execute("UPDATE tags SET reach_out = 0 WHERE name = 'work'")
    conn.commit()
    assert "Ade" not in _due(conn)

    fam = manage.add_contact(conn, "Family chat", "chat123", kind="group")
    _days(conn, fam, ["2025-12-25", "2026-01-01", "2026-04-05"])
    assert fam not in reminders.holiday_only(conn, TODAY)


def test_their_interval_still_counts_too(env):
    _, conn = env
    ade = _ade(conn)
    reminders.set_contact_every(conn, ade, 60)
    row = _due(conn)["Ade"]
    assert row["reasons"][0] == "every 2 months" and row["reasons"][1].startswith("only in touch around")
    assert row["overdue_by"] == 135 - 60


def test_api(env):
    settings, conn = env
    ade = _ade(conn)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    q = {"today": TODAY.isoformat()}
    due = client.get("/due", params=q, headers=H).json()
    assert due[0]["name"] == "Ade" and due[0]["holiday_only"].startswith("only in touch around Christmas")
    assert due[0]["summary"].startswith("135 days since you were in touch (only in touch around")
    keep = client.get(f"/contacts/{ade}", params={"today": "2026-07-01"}, headers=H).json()["keep_in_touch"]
    assert not keep["due"] and keep["due_in"] == 31 and keep["holiday_only"].startswith("only in touch around")
