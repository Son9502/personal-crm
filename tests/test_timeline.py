"""A contact's timeline: messages, notes, catch-ups, calls, texting per month, gifts,
reminders done, milestones and when they were added or archived, newest first."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, gifts, manage, notes, reminders, service, tidy, timeline
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
TODAY = date(2026, 12, 13)
EARLY = date(2026, 1, 1)   # when the messages were written


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _story(conn, settings):
    """Sam with one of everything; noon timestamps so any zone gives the same day."""
    sam = manage.add_contact(conn, "Sam Lee", "+12065550101")
    conn.execute("UPDATE contacts SET created_at = '2024-03-01 12:00:00' WHERE id = ?", (sam,))
    manage.add_occasion(conn, sam, "birthday", "1990-05-04")
    manage.add_occasion(conn, sam, "anniversary", "2018-06-20", label="Wedding anniversary")
    manage.add_occasion(conn, sam, "custom", "2030-01-01", label="Future thing")      # not yet: left out
    notes.add_note(conn, sam, "Started a new job", TODAY, "2026-11-02")
    notes.add_touch(conn, sam, TODAY, "in-person", "2026-11-20", "Coffee downtown")
    sent = service.write_message(conn, sam, "Happy Friday!", date(2026, 10, 9), EARLY)
    conn.execute("UPDATE outbox SET status = 'sent', sent_at = '2026-10-09 12:00:00' WHERE id = ?", (sent,))
    skipped = service.write_message(conn, sam, "Skip me", date(2026, 9, 1), EARLY)
    conn.execute("UPDATE outbox SET status = 'skipped' WHERE id = ?", (skipped,))
    service.write_message(conn, sam, "Still a draft", date(2026, 12, 20), EARLY)    # unsent: left out
    conn.execute("INSERT INTO call_days (contact_id, day, outgoing, incoming, missed, seconds) "
                 "VALUES (?, '2026-12-01', 1, 1, 0, 600)", (sam,))
    conn.execute("INSERT INTO contact_activity (contact_id, month, sent, received) "
                 "VALUES (?, '2026-08', 12, 15)", (sam,))
    conn.execute("INSERT INTO contact_activity (contact_id, month, sent, received) "
                 "VALUES (?, '2026-12', 3, 0)", (sam,))
    g = gifts.add(conn, sam, "Hiking boots")
    gifts.edit(conn, g, given=True, given_on=date(2026, 5, 4))
    gifts.add(conn, sam, "A book")                                                  # not given: left out
    r = reminders.add(conn, sam, "Ask about the move", date(2026, 7, 1), EARLY)
    reminders.mark_done(conn, [r])
    conn.execute("UPDATE reminders SET done_at = '2026-07-01 12:00:00' WHERE id = ?", (r,))
    reminders.add(conn, sam, "Not done yet", date(2026, 12, 30), TODAY)            # open: left out
    conn.commit()
    return sam, sent, skipped


def test_everything_newest_first(env):
    settings, conn = env
    sam, sent, skipped = _story(conn, settings)
    found = timeline.build(conn, sam, TODAY)
    got = [(x["type"], x["day"], x["title"]) for x in found["items"]]
    assert got == [
        ("texts", "2026-12-13", "Texting"),                  # this month sits at today
        ("call", "2026-12-01", "You called, they called"),
        ("touch", "2026-11-20", "In person"),
        ("note", "2026-11-02", "Note"),
        ("message", "2026-10-09", "Message"),
        ("message", "2026-09-01", "Message"),
        ("texts", "2026-08-31", "Texting"),                  # a past month sits at its last day
        ("reminder", "2026-07-01", "Reminder done"),
        ("gift", "2026-05-04", "Gave a gift"),
        ("contact", "2024-03-01", "Added to Carmen"),
        ("milestone", "2018-06-20", "Wedding anniversary"),
        ("milestone", "1990-05-04", "Born"),
    ]
    by = {(x["type"], x["day"]): x for x in found["items"]}
    assert by[("message", "2026-10-09")]["status"] == "sent"
    assert by[("message", "2026-09-01")]["status"] == "skipped"
    assert by[("call", "2026-12-01")]["body"] == "10 min"
    assert by[("texts", "2026-08-31")]["body"] == "12 sent, 15 received"
    assert by[("texts", "2026-08-31")]["month"] == "2026-08"
    assert by[("touch", "2026-11-20")]["body"] == "Coffee downtown"
    assert by[("gift", "2026-05-04")]["body"] == "Hiking boots"
    assert all("order" not in x for x in found["items"])
    assert found["counts"] == {"event": 0, "message": 2, "note": 1, "touch": 1, "call": 1, "texts": 2, "gift": 1,
                               "reminder": 1, "milestone": 2, "contact": 1}


def test_only_some_types(env):
    settings, conn = env
    sam, *_ = _story(conn, settings)
    found = timeline.build(conn, sam, TODAY, ["note", "gift", "nonsense"])
    assert [x["type"] for x in found["items"]] == ["note", "gift"]
    assert found["types"] == ["note", "gift"]
    assert found["counts"]["message"] == 2                  # counts cover every type


def test_archived_and_attachment_only(env):
    settings, conn = env
    sam = manage.add_contact(conn, "Sam Lee", "+12065550101")
    m = service.write_message(conn, sam, "", date(2026, 12, 1), EARLY, attachment_follows=True)
    conn.execute("UPDATE outbox SET status = 'sent', sent_at = '2026-12-01 12:00:00', photo_id = 1, "
                 "attachment_kind = 'video' WHERE id = ?", (m,))
    conn.commit()
    tidy.archive(conn, sam)
    conn.execute("UPDATE contacts SET archived_at = '2026-12-05 12:00:00', "
                 "created_at = '2026-01-01 12:00:00' WHERE id = ?", (sam,))
    conn.commit()
    items = timeline.build(conn, sam, TODAY)["items"]
    assert [(x["type"], x["title"]) for x in items][:2] == [("contact", "Archived"), ("message", "Message")]
    assert items[1]["body"] is None and items[1]["attachment"] == "video"


def test_shared_anniversary_once_and_holidays_left_out(env):
    settings, conn = env
    a = manage.add_contact(conn, "Sam Lee", "+12065550101")
    b = manage.add_contact(conn, "Jo Lee", "+12065550102")
    occ = manage.add_occasion(conn, a, "anniversary", "2018-06-20", label="Wedding anniversary")
    conn.execute("INSERT INTO occasions (contact_id, kind, label, month, day, year, shared_from) "
                 "VALUES (?, 'anniversary', 'Wedding anniversary', 6, 20, 2018, ?)", (b, occ))
    conn.commit()
    assert [x["title"] for x in timeline.build(conn, a, TODAY, ["milestone"])["items"]] == ["Wedding anniversary"]
    assert timeline.build(conn, b, TODAY, ["milestone"])["items"] == []


def test_unknown_contact(env):
    _, conn = env
    with pytest.raises(UserError):
        timeline.build(conn, 999, TODAY)


def test_local_day():
    assert timeline.local_day(None) is None
    assert timeline.local_day("2026-12-01") == "2026-12-01"
    assert timeline.local_day("2026-12-01 12:00:00") == "2026-12-01"
    assert timeline.local_day("not a time at all") == "not a time"


def test_api(env):
    settings, conn = env
    sam, *_ = _story(conn, settings)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    r = client.get(f"/contacts/{sam}/timeline?today=2026-12-13", headers=H)
    assert r.status_code == 200
    assert len(r.json()["items"]) == 12
    r = client.get(f"/contacts/{sam}/timeline?today=2026-12-13&types=call,milestone", headers=H)
    assert [x["type"] for x in r.json()["items"]] == ["call", "milestone", "milestone"]
    assert client.get("/contacts/999/timeline", headers=H).status_code in (400, 404)
    assert client.get(f"/contacts/{sam}/timeline").status_code == 401


def test_cli(env, capsys):
    settings, conn = env
    sam, *_ = _story(conn, settings)
    assert cli.main(["--today", "2026-12-13", "timeline", str(sam), "--limit", "3"]) == 0
    out = capsys.readouterr().out
    assert "Sam Lee: 12 thing(s), newest 3 shown" in out
    assert "  2026\n" in out and "Texting: 3 sent, 0 received" in out and "2026-12" in out
    assert "… 9 more: crm timeline" in out
    assert cli.main(["--today", "2026-12-13", "timeline", str(sam), "--only", "message", "--limit", "0"]) == 0
    out = capsys.readouterr().out
    assert "Message (skipped)" in out and "Message: Happy Friday!" in out
    other = manage.add_contact(conn, "Kim Park", "+12065550103")
    assert cli.main(["timeline", str(other), "--only", "gift"]) == 0
    assert "Nothing on Kim Park's timeline yet of that type" in capsys.readouterr().out
