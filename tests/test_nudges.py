"""WhatsApp nudges (nudges.py): a text to you when a WhatsApp message is due at its time in
their time zone (a New Year's message to Lagos at midnight there), marked sent once WhatsApp
shows you messaged them."""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, manage, nudges, onetap, prefs, service
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
CHICAGO = timezone(timedelta(hours=-6))          # you, on Dec 31 (US Central, winter)
NEW_YEAR = date(2027, 1, 1)
LAGOS_MIDNIGHT = datetime(2026, 12, 31, 17, 0, tzinfo=CHICAGO)   # 00:00 Jan 1 in Lagos (UTC+1)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.setenv("CRM_MY_HANDLE", "+19995550000")
    monkeypatch.delenv("CRM_PAUSE", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _ade(conn, zone="Africa/Lagos", handle="+234 803 555 0101", name="Ade Okafor"):
    cid = manage.add_contact(conn, name, handle)
    manage.edit_contact(conn, cid, send_via="whatsapp", timezone=zone)
    return cid


def _approved(conn, cid, send_on=NEW_YEAR, send_at="00:00", body="Happy New Year, Ade!"):
    mid = service.write_message(conn, cid, body, send_on, date(2026, 12, 20), "New Year", send_at)
    service.set_status(conn, mid, "approved")
    return mid


class Texts:
    def __init__(self, ok=True):
        self.sent, self.ok = [], ok

    def __call__(self, message):
        self.sent.append(message)
        return self.ok


def test_due_at_midnight_their_time_which_is_your_evening_before(env):
    settings, conn = env
    mid = _approved(conn, _ade(conn))
    assert nudges.due_now(conn, LAGOS_MIDNIGHT - timedelta(minutes=5)) == []
    texts = Texts()
    assert nudges.send_due(conn, settings, LAGOS_MIDNIGHT, texts) == [mid]
    [text] = texts.sent
    assert text.startswith("📱 Carmen: time to send on WhatsApp")
    assert f"#{mid} Ade Okafor · New Year (12:00 AM in Lagos)" in text
    assert "https://wa.me/2348035550101?text=Happy%20New%20Year%2C%20Ade%21" in text
    assert f"Reply “sent {mid}”" in text
    assert nudges.send_due(conn, settings, LAGOS_MIDNIGHT + timedelta(minutes=5), texts) == []   # once only
    assert len(texts.sent) == 1


def test_several_due_together_come_in_one_text_in_your_time_format(env):
    settings, conn = env
    prefs.save(conn, {"time_format": "24h"})
    a = _approved(conn, _ade(conn))
    b = _approved(conn, _ade(conn, handle="+234 803 555 0102", name="Bisi Ade"), body="Happy New Year, Bisi!")
    texts = Texts()
    assert nudges.send_due(conn, settings, LAGOS_MIDNIGHT, texts) == [a, b]
    assert len(texts.sent) == 1 and "(00:00 in Lagos)" in texts.sent[0] and f"sent {a} {b}" in texts.sent[0]


def test_someone_with_a_zone_and_no_time_of_their_own_gets_it_at_your_run_time_there(env):
    settings, conn = env
    mid = _approved(conn, _ade(conn, zone="Asia/Tokyo"), send_on=date(2027, 1, 5), send_at=None)
    run = datetime(2027, 1, 5, 9, 5, tzinfo=timezone(timedelta(hours=9)))     # 09:05 in Tokyo
    assert nudges.nudge_at(conn, "2027-01-05", None, "Asia/Tokyo") == run
    assert nudges.send_due(conn, settings, run.astimezone(CHICAGO), Texts()) == [mid]


def test_no_nudge_when_the_digest_covers_it(env):
    settings, conn = env
    _approved(conn, _ade(conn, zone=None), send_at=None)                      # no zone, no time
    _approved(conn, _ade(conn, zone="America/Chicago", handle="+1 312 555 0101", name="Cam"), send_at=None)
    for hour in range(24):
        now = datetime(2027, 1, 1, hour, 5, tzinfo=CHICAGO)
        assert nudges.send_due(conn, settings, now, Texts()) == []


def test_a_time_of_its_own_is_nudged_even_without_a_zone(env):
    settings, conn = env
    mid = _approved(conn, _ade(conn, zone=None), send_on=date(2027, 1, 1), send_at="18:30")
    at = nudges.nudge_at(conn, "2027-01-01", "18:30", None)
    assert at.hour == 18 and at.minute == 30
    assert nudges.send_due(conn, settings, at, Texts()) == [mid]


def test_late_at_night_for_you_it_can_come_the_evening_before(env):
    _, conn = env
    london = UTC
    at_midnight_lagos = nudges.nudge_at(conn, "2027-01-01", "00:00", "Africa/Lagos", here=london)
    assert at_midnight_lagos == datetime(2026, 12, 31, 23, 0, tzinfo=london)      # 23:00 for you: anyway
    prefs.save(conn, {"nudge_night": "before"})
    assert nudges.nudge_at(conn, "2027-01-01", "00:00", "Africa/Lagos", here=london) == datetime(
        2026, 12, 31, 21, 0, tzinfo=london)
    early = nudges.nudge_at(conn, "2027-01-01", "00:00", "Asia/Kolkata", here=london)   # 18:30 Dec 31: fine
    assert early.astimezone(london).hour == 18
    athens = timezone(timedelta(hours=2))
    daytime = nudges.nudge_at(conn, "2027-01-01", "05:00", "America/Chicago", here=athens)   # 13:00 for you
    assert daytime.astimezone(athens) == datetime(2027, 1, 1, 13, 0, tzinfo=athens)          # left as it is


def test_the_evening_before_rule_moves_a_small_hours_nudge_back_a_day(env):
    _, conn = env
    prefs.save(conn, {"nudge_night": "before"})
    mine = timezone(timedelta(hours=-8))                                    # Los Angeles
    at = nudges.nudge_at(conn, "2027-01-01", "09:00", "Africa/Lagos", here=mine)   # 00:00 Jan 1 for you
    assert at == datetime(2026, 12, 31, 21, 0, tzinfo=mine)


def test_missed_by_hours_paused_off_or_no_handle_sends_nothing(env, monkeypatch):
    settings, conn = env
    _approved(conn, _ade(conn))
    assert nudges.send_due(conn, settings, LAGOS_MIDNIGHT + nudges.GRACE + timedelta(minutes=1), Texts()) == []
    prefs.save(conn, {"whatsapp_nudges": "off"})
    assert nudges.send_due(conn, settings, LAGOS_MIDNIGHT, Texts()) == []
    prefs.save(conn, {"whatsapp_nudges": "on"})
    monkeypatch.setenv("CRM_PAUSE", "1")
    assert nudges.send_due(conn, config.load(), LAGOS_MIDNIGHT, Texts()) == []
    monkeypatch.delenv("CRM_PAUSE")
    monkeypatch.delenv("CRM_MY_HANDLE")
    assert nudges.send_due(conn, config.load(), LAGOS_MIDNIGHT, Texts()) == []


def test_a_text_that_failed_is_tried_again_next_check(env):
    settings, conn = env
    mid = _approved(conn, _ade(conn))
    assert nudges.send_due(conn, settings, LAGOS_MIDNIGHT, Texts(ok=False)) == []
    assert nudges.send_due(conn, settings, LAGOS_MIDNIGHT + timedelta(minutes=5), Texts()) == [mid]


def test_only_approved_messages_are_nudged(env):
    settings, conn = env
    cid = _ade(conn)
    mid = service.write_message(conn, cid, "Happy New Year!", NEW_YEAR, date(2026, 12, 20), "New Year", "00:00")
    assert nudges.send_due(conn, settings, LAGOS_MIDNIGHT, Texts()) == []          # still a draft
    service.set_status(conn, mid, "approved")
    assert nudges.send_due(conn, settings, LAGOS_MIDNIGHT, Texts()) == [mid]


def _whatsapp_sent(conn, cid, at: datetime):
    conn.execute("INSERT OR REPLACE INTO whatsapp_stats (contact_id, last_sent_at) VALUES (?, ?)",
                 (cid, nudges._stamp(at)))
    conn.commit()


def test_marked_sent_once_whatsapp_shows_you_messaged_them_after_the_nudge(env):
    settings, conn = env
    cid = _ade(conn)
    mid = _approved(conn, cid)
    _whatsapp_sent(conn, cid, LAGOS_MIDNIGHT - timedelta(hours=1))      # an earlier chat
    nudges.send_due(conn, settings, LAGOS_MIDNIGHT, Texts())
    assert nudges.waiting(conn) == 1 and nudges.confirm(conn) == []
    _whatsapp_sent(conn, cid, LAGOS_MIDNIGHT + timedelta(minutes=3))
    assert nudges.confirm(conn) == ["Ade Okafor"]
    row = conn.execute("SELECT status, sent_via, sent_at FROM outbox WHERE id = ?", (mid,)).fetchone()
    assert (row["status"], row["sent_via"]) == ("sent", "whatsapp")
    assert row["sent_at"] == nudges._stamp(LAGOS_MIDNIGHT + timedelta(minutes=3))
    assert nudges.waiting(conn) == 0
    onetap.undo(conn, mid)                                              # not that message after all
    assert conn.execute("SELECT status FROM outbox WHERE id = ?", (mid,)).fetchone()[0] == "approved"


def test_a_message_much_later_doesnt_count(env):
    settings, conn = env
    cid = _ade(conn)
    _approved(conn, cid)
    nudges.send_due(conn, settings, LAGOS_MIDNIGHT, Texts())
    _whatsapp_sent(conn, cid, LAGOS_MIDNIGHT + nudges.CONFIRM_WITHIN + timedelta(minutes=1))
    assert nudges.confirm(conn) == []


def test_its_day_counts_where_they_are_for_the_list_and_for_sent(env):
    settings, conn = env
    mid = _approved(conn, _ade(conn))
    today = LAGOS_MIDNIGHT.date()                                       # still Dec 31 for you
    before = LAGOS_MIDNIGHT - timedelta(hours=1)
    assert [r["id"] for r in onetap.due(conn, today, now=before)] == []
    with pytest.raises(UserError, match="send it then"):
        onetap.mark_sent(conn, mid, today, now=before)                  # Jan 1 hasn't come in Lagos yet
    nudges.send_due(conn, settings, LAGOS_MIDNIGHT, Texts())
    assert [r["id"] for r in onetap.due(conn, today, now=before)] == [mid]   # nudged: shown
    assert onetap.arrived("2027-01-01", "Africa/Lagos", today, now=LAGOS_MIDNIGHT)
    assert not onetap.arrived("2027-01-01", "America/Los_Angeles", today, now=LAGOS_MIDNIGHT)
    onetap.mark_sent(conn, mid, today, now=before)                      # nudged: fine now
    assert conn.execute("SELECT status FROM outbox WHERE id = ?", (mid,)).fetchone()[0] == "sent"


def test_the_drafts_list_says_when_carmen_will_text_you(env):
    settings, conn = env
    mid = _approved(conn, _ade(conn))
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    [item] = [o for o in client.get("/outbox", headers=H).json() if o["id"] == mid]
    when = datetime.fromisoformat(item["whatsapp"]["nudge_at"])
    assert when == datetime(2027, 1, 1, 0, 0, tzinfo=timezone(timedelta(hours=1)))
    assert item["whatsapp"]["nudged_at"] is None and "nudged_at" not in item
    prefs.save(conn, {"whatsapp_nudges": "off"})
    [item] = [o for o in client.get("/outbox", headers=H).json() if o["id"] == mid]
    assert item["whatsapp"]["nudge_at"] is None


def test_the_five_minute_check_texts_you_and_logs_it(env, monkeypatch, capsys):
    settings, conn = env
    mid = _approved(conn, _ade(conn))
    sent = []
    monkeypatch.setattr(cli.sender, "send", lambda kind, to, message, dry_run=False: sent.append((to, message)))

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return LAGOS_MIDNIGHT if tz is None else LAGOS_MIDNIGHT.astimezone(tz)
    monkeypatch.setattr(cli, "datetime", Clock)
    monkeypatch.setattr(cli.whatsapp, "sync_quietly", lambda *a, **k: None)
    assert cli._send_local(conn, settings, LAGOS_MIDNIGHT.date()) == 0
    assert [to for to, _ in sent] == ["+19995550000"] and f"#{mid} Ade Okafor" in sent[0][1]
    assert f"Texted you to send on WhatsApp: #{mid}" in capsys.readouterr().out
