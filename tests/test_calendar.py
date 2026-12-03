"""The calendar: dates, holidays, messages, reminders and who's due, day by day, through
agenda.events, GET /calendar and `crm calendar`."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from crm import agenda, api, cli, config, db, manage, reminders, service, tags
from crm.errors import UserError

TODAY = date(2026, 12, 1)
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


def _of(found, kind):
    return [e for e in found if e["kind"] == kind]


def _people(conn):
    ada = manage.add_contact(conn, "Ada Lovelace", "+15550001111")
    bo = manage.add_contact(conn, "Bo Diddley", "+15550002222")
    manage.add_occasion(conn, ada, "birthday", "1990-12-10", lead_days=3)
    manage.add_occasion(conn, bo, "birthday", "02-29")
    manage.add_occasion(conn, bo, "anniversary", "2020-12-20")
    manage.add_occasion(conn, ada, "custom", "12-15", label="Graduation")
    return ada, bo


def test_birthdays_anniversaries_and_other_dates(env):
    _, conn = env
    ada, bo = _people(conn)
    found = agenda.events(conn, date(2026, 12, 1), date(2026, 12, 31), TODAY)
    assert [(e["day"], e["name"], e["detail"], e["draft_on"]) for e in _of(found, "birthday")] == [
        ("2026-12-10", "Ada Lovelace", "turns 36", "2026-12-07")]
    assert [(e["day"], e["detail"]) for e in _of(found, "anniversary")] == [("2026-12-20", "6 years")]
    assert [(e["day"], e["title"], e["contact_id"]) for e in _of(found, "occasion")] == [
        ("2026-12-15", "Graduation", ada)]


def test_a_leap_day_birthday_falls_on_feb_28_and_ranges_cross_years(env):
    _, conn = env
    _people(conn)
    found = agenda.events(conn, date(2026, 12, 25), date(2027, 3, 1), TODAY)
    assert [e["day"] for e in _of(found, "birthday")] == ["2027-02-28"]
    assert "2027-01-01" in [e["day"] for e in _of(found, "holiday")]


def test_nothing_before_the_year_they_were_born(env):
    _, conn = env
    kid = manage.add_contact(conn, "Kid", "+15550003333")
    manage.add_occasion(conn, kid, "birthday", "2027-01-05")
    assert _of(agenda.events(conn, date(2026, 1, 1), date(2026, 3, 31), TODAY), "birthday") == []
    born = _of(agenda.events(conn, date(2026, 12, 1), date(2027, 1, 31), TODAY), "birthday")
    assert [(e["day"], e["detail"]) for e in born] == [("2027-01-05", None)]


def test_holidays_with_how_many_get_them(env):
    _, conn = env
    ada, bo = _people(conn)
    tags.tag_contacts(conn, "family", [ada, bo])
    tags.assign(conn, "Christmas", ["family"])
    found = agenda.events(conn, date(2026, 12, 1), date(2026, 12, 31), TODAY)
    xmas = next(e for e in _of(found, "holiday") if e["title"] == "Christmas")
    assert (xmas["day"], xmas["people"], xmas["draft_on"]) == ("2026-12-25", 2, "2026-12-22")
    eve = next(e for e in _of(found, "holiday") if e["title"] == "Christmas Eve")
    assert eve["people"] == 0
    # holiday occasions aren't listed again per person
    assert not [e for e in found if e["kind"] == "occasion" and e["title"] == "Christmas"]


def test_messages_with_status_and_no_skipped(env):
    settings, conn = env
    ada, _ = _people(conn)
    service.plan_drafts(conn, settings, date(2026, 12, 8))        # Ada's birthday draft
    one = service.write_message(conn, ada, "See you Friday", date(2026, 12, 4), TODAY, "Plans")
    gone = service.write_message(conn, ada, "Never mind", date(2026, 12, 5), TODAY)
    service.set_status(conn, one, "approved")
    service.set_status(conn, gone, "skipped")
    found = _of(agenda.events(conn, date(2026, 12, 1), date(2026, 12, 31), TODAY), "message")
    assert [(e["day"], e["title"], e["status"]) for e in found] == [
        ("2026-12-04", "Plans", "approved"), ("2026-12-10", "Birthday", "draft")]


def test_reminders_open_done_and_overdue(env):
    _, conn = env
    ada, bo = _people(conn)
    old = reminders.add(conn, ada, "Ask about the move", date(2026, 11, 28), date(2026, 11, 1))
    done = reminders.add(conn, bo, "Send the photos", date(2026, 12, 3), TODAY)
    reminders.add(conn, bo, "Interview?", date(2026, 12, 14), TODAY)
    reminders.mark_done(conn, [done])
    found = _of(agenda.events(conn, date(2026, 11, 22), date(2026, 12, 31), TODAY), "reminder")
    assert [(e["day"], e["title"], e["done"], e["overdue"]) for e in found] == [
        ("2026-11-28", "Ask about the move", False, True),
        ("2026-12-03", "Send the photos", True, False),
        ("2026-12-14", "Interview?", False, False)]
    assert found[0]["reminder_id"] == old


def test_who_is_due_now_later_and_after_a_snooze(env):
    _, conn = env
    ada, bo = _people(conn)
    cy = manage.add_contact(conn, "Cy Young", "+15550004444")
    tags.tag_contacts(conn, "close friends", [ada, bo, cy])
    reminders.set_tag_every(conn, "close friends", 30)
    for cid, day in ((ada, "2026-10-01"), (bo, "2026-11-21")):
        conn.execute("INSERT INTO contact_stats (contact_id, last_sent_at, synced_at) VALUES (?, ?, ?)",
                     (cid, f"{day} 12:00:00", f"{TODAY} 08:00:00"))
    conn.commit()
    reminders.snooze(conn, cy, TODAY + timedelta(days=9))
    found = _of(agenda.events(conn, date(2026, 11, 1), date(2026, 12, 31), TODAY), "reach_out")
    assert [(e["day"], e["name"], e["due_now"]) for e in found] == [
        ("2026-12-01", "Ada Lovelace", True), ("2026-12-10", "Cy Young", False),
        ("2026-12-21", "Bo Diddley", False)]
    assert found[1]["detail"] == "snooze ends"
    assert found[2]["detail"] == "due in 20 days"
    # past days get no guesses
    assert _of(agenda.events(conn, date(2026, 11, 1), date(2026, 11, 30), TODAY), "reach_out") == []


def test_sorted_by_day_then_kind(env):
    _, conn = env
    _people(conn)
    found = agenda.events(conn, date(2026, 12, 1), date(2026, 12, 31), TODAY)
    keys = [(e["day"], agenda.KINDS.index(e["kind"])) for e in found]
    assert keys == sorted(keys)


@pytest.mark.parametrize("start,end,msg", [
    (date(2026, 12, 2), date(2026, 12, 1), "before the start"),
    (date(2026, 1, 1), date(2026, 12, 31), "at most 100 days"),
])
def test_bad_ranges(env, start, end, msg):
    _, conn = env
    with pytest.raises(UserError, match=msg):
        agenda.events(conn, start, end, TODAY)


def test_api(env):
    settings, conn = env
    _people(conn)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get("/calendar?start=2026-12-01&end=2026-12-31").status_code == 401
    r = client.get("/calendar?start=2026-12-01&end=2026-12-31&today=2026-12-01", headers=H)
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["start"], body["end"], body["today"]) == ("2026-12-01", "2026-12-31", "2026-12-01")
    assert {"birthday", "anniversary", "occasion", "holiday"} <= {e["kind"] for e in body["events"]}
    r = client.get("/calendar?start=2026-01-01&end=2026-12-31", headers=H)
    assert r.status_code == 400 and "100 days" in r.json()["detail"]


def test_cli(env, capsys):
    _, conn = env
    ada, _ = _people(conn)
    reminders.add(conn, ada, "Ask about the move", date(2026, 12, 2), TODAY)
    cli.main(["--today", "2026-12-01", "calendar", "--days", "10", "--only", "birthday",
              "--only", "reminder"])
    out = capsys.readouterr().out
    assert out.splitlines() == [
        "Wed Dec 2", "  Ada Lovelace: Ask about the move (reminder 1)", "",
        "Thu Dec 10", "  Ada Lovelace: Birthday, turns 36"]
    cli.main(["--today", "2026-12-01", "calendar", "--days", "3", "--only", "anniversary"])
    assert capsys.readouterr().out.strip() == "Nothing on those days."
