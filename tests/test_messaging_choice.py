"""How each person is reached: iMessage or SMS from your history with them (counts only),
RCS sent as SMS, and a suggestion to send on WhatsApp to people you mostly talk to there."""

import sqlite3
from dataclasses import replace
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from crm import api, chatdb, cli, config, db, manage, onetap, service
from test_reliability import FakeChatDB, sent_calls  # noqa: F401  (a fixture)

NOW = datetime(2027, 6, 2, 12, 0, tzinfo=UTC)
TODAY = date(2027, 6, 2)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_PAUSE", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    fake = FakeChatDB(tmp_path / "chat.db")
    yield replace(settings, chat_db=fake.path), conn, fake
    conn.close()


def _talk(fake, number, service, when, n=1, from_me=0):
    """n messages with number on service (iMessage, SMS or RCS) at when."""
    chat = fake.chat(number, guid=f"{service};-;{number}")
    h = fake.handle(number, service)
    for _ in range(n):
        fake.message(chat, when, from_me=from_me, handle_id=h)


def _stats(conn, cid):
    return conn.execute("SELECT service, imessage_year, sms_year FROM contact_stats WHERE contact_id = ?",
                        (cid,)).fetchone()


# ---------- choosing iMessage or SMS ----------

def test_choose_service_rules():
    s = lambda recent, year, last: {"recent": recent, "year": year, "last": last}  # noqa: E731
    assert chatdb.choose_service({}) is None
    # lately decides once there are 3 messages in the last 90 days
    assert chatdb.choose_service({"imessage": s(1, 200, 5), "sms": s(3, 3, 9)}) == "sms"
    # under 3 lately: the year decides
    assert chatdb.choose_service({"imessage": s(1, 40, 5), "sms": s(1, 2, 9)}) == "imessage"
    # nothing this year: the most recent, as before
    assert chatdb.choose_service({"imessage": s(0, 0, 5), "sms": s(0, 0, 9)}) == "sms"
    # a tie goes to the most recent
    assert chatdb.choose_service({"imessage": s(2, 2, 5), "sms": s(2, 2, 9)}) == "sms"


def test_one_sms_fallback_doesnt_switch_someone_you_imessage(env):
    settings, conn, fake = env
    cid = manage.add_contact(conn, "Maya", "+12065550101")
    _talk(fake, "+12065550101", "iMessage", "2027-05-20 10:00:00", n=6)
    _talk(fake, "+12065550101", "SMS", "2027-06-01 10:00:00", n=1, from_me=1)   # iMessage was down once
    chatdb.sync_stats(conn, settings, NOW)
    assert tuple(_stats(conn, cid)) == ("imessage", 6, 1)


def test_a_new_android_phone_switches_within_a_few_messages(env):
    settings, conn, fake = env
    cid = manage.add_contact(conn, "Sam", "+12065550102")
    _talk(fake, "+12065550102", "iMessage", "2026-09-01 10:00:00", n=50)   # this year, not lately
    _talk(fake, "+12065550102", "SMS", "2027-05-25 10:00:00", n=3)
    chatdb.sync_stats(conn, settings, NOW)
    assert tuple(_stats(conn, cid)) == ("sms", 50, 3)


def test_rcs_counts_as_sms(env):
    settings, conn, fake = env
    cid = manage.add_contact(conn, "Ade", "+2348035550119")
    _talk(fake, "+2348035550119", "RCS", "2027-05-30 10:00:00", n=4)
    chatdb.sync_stats(conn, settings, NOW)
    assert tuple(_stats(conn, cid)) == ("sms", 0, 4)


def test_every_number_they_use_is_added_up(env):
    settings, conn, fake = env
    cid = manage.add_contact(conn, "Noor", "+447700900118")
    manage.edit_contact(conn, cid, other_handles=["noor@example.com"])
    _talk(fake, "+447700900118", "SMS", "2027-03-01 10:00:00", n=2)
    _talk(fake, "noor@example.com", "iMessage", "2027-03-02 10:00:00", n=2)
    _talk(fake, "noor@example.com", "iMessage", "2027-05-30 10:00:00", n=1)
    chatdb.sync_stats(conn, settings, NOW)
    assert tuple(_stats(conn, cid)) == ("imessage", 3, 2)


def test_no_history_has_no_counts_and_old_history_still_counts_as_last(env):
    settings, conn, fake = env
    old = manage.add_contact(conn, "Old", "+12065550103")
    new = manage.add_contact(conn, "New", "+12065550104")
    _talk(fake, "+12065550103", "SMS", "2024-01-01 10:00:00")
    chatdb.sync_stats(conn, settings, NOW)
    assert tuple(_stats(conn, old)) == ("sms", 0, 0)     # two years ago: no counts this year
    assert _stats(conn, new) is None                          # never messaged: iMessage when sending


def test_sending_uses_sms_for_rcs_and_imessage_for_an_email(env, sent_calls):  # noqa: F811
    settings, conn, _ = env
    rcs = manage.add_contact(conn, "Ade", "+2348035550119")
    email = manage.add_contact(conn, "Noor", "noor@example.com")
    for cid in (rcs, email):
        conn.execute("INSERT INTO contact_stats (contact_id, service) VALUES (?, ?)",
                     (cid, "rcs" if cid == rcs else "sms"))   # rcs: as stored before migration 0038
        conn.execute("INSERT INTO outbox (contact_id, send_on, body, status) VALUES (?, ?, 'Hi', 'approved')",
                     (cid, TODAY.isoformat()))
    conn.commit()
    service.send_due(conn, replace(settings, dry_run=False), TODAY)
    assert {c["handle"]: c["service"] for c in sent_calls} == {"+2348035550119": "sms", "noor@example.com": "imessage"}


def test_migration_0038_turns_a_detected_rcs_into_sms(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    settings = config.load()
    migrations = db.migrations()
    before = [m for m in migrations if m[0] < 38]
    raw = sqlite3.connect(settings.db_path)
    for m in before:
        raw.executescript(m[2])
    raw.execute(f"PRAGMA user_version = {len(before)}")
    raw.execute("INSERT INTO contacts (name, handle) VALUES ('Ade', '+2348035550119')")
    raw.execute("INSERT INTO contact_stats (contact_id, service) VALUES (1, 'rcs')")
    raw.commit()
    raw.close()
    conn = db.connect(settings)
    row = conn.execute("SELECT service, imessage_year, sms_year FROM contact_stats").fetchone()
    assert tuple(row) == ("sms", None, None)
    assert conn.execute("SELECT whatsapp_kept_at FROM contacts").fetchone()[0] is None


# ---------- mostly on WhatsApp ----------

def _wa(conn, cid, whatsapp, messages, month="2027-04"):
    conn.execute("INSERT INTO whatsapp_activity (contact_id, month, sent, received) VALUES (?, ?, ?, 0)",
                 (cid, month, whatsapp))
    conn.execute("INSERT INTO contact_activity (contact_id, month, sent, received) VALUES (?, ?, ?, 0)",
                 (cid, month, messages))
    conn.commit()


@pytest.fixture
def people(env):
    _, conn, _ = env
    ids = {name: manage.add_contact(conn, name, handle) for name, handle in [
        ("Ade", "+2348035550119"), ("Bea", "+447700900111"), ("Cal", "+12065550105"),
        ("Dee", "dee@example.com"), ("Eve", "+12065550106"), ("Fay", "+12065550107")]}
    _wa(conn, ids["Ade"], 40, 2)        # mostly WhatsApp
    _wa(conn, ids["Bea"], 6, 5)         # just over half
    _wa(conn, ids["Cal"], 4, 0)         # under 5: too few to ask
    _wa(conn, ids["Dee"], 30, 0)        # an email: no WhatsApp link
    _wa(conn, ids["Eve"], 10, 12)       # mostly Messages
    _wa(conn, ids["Fay"], 20, 0, month="2026-05")   # 13 months ago: not this year
    return conn, ids


def test_suggests_people_mostly_on_whatsapp(people):
    conn, ids = people
    assert onetap.suggestions(conn, TODAY) == [
        {"id": ids["Ade"], "name": "Ade", "whatsapp": 40, "messages": 2},
        {"id": ids["Bea"], "name": "Bea", "whatsapp": 6, "messages": 5},
    ]


def test_not_already_on_whatsapp_archived_or_you(people):
    conn, ids = people
    manage.edit_contact(conn, ids["Ade"], send_via="whatsapp")
    conn.execute("UPDATE contacts SET archived_at = datetime('now') WHERE id = ?", (ids["Bea"],))
    conn.commit()
    assert onetap.suggestions(conn, TODAY) == []


def test_switch_only_those_suggested_and_keep_stops_asking(people):
    conn, ids = people
    assert onetap.switch(conn, [ids["Ade"], ids["Eve"]], TODAY) == 1      # Eve isn't suggested
    via = lambda name: conn.execute("SELECT send_via FROM contacts WHERE id = ?", (ids[name],)).fetchone()[0]  # noqa: E731
    assert (via("Ade"), via("Eve")) == ("whatsapp", "messages")
    assert onetap.keep_on_messages(conn, [ids["Bea"], ids["Bea"]]) == 1
    assert onetap.keep_on_messages(conn, [ids["Bea"]]) == 0              # already kept
    assert onetap.suggestions(conn, TODAY) == []
    manage.edit_contact(conn, ids["Bea"], send_via="whatsapp")           # you can still switch them yourself
    assert via("Bea") == "whatsapp"


def test_api(people, env):
    settings, conn, _ = env
    conn_ids = people[1]
    client = TestClient(api.create_app(settings, "t"), base_url="http://127.0.0.1:8765", headers={"X-CRM-Token": "t"})
    rows = client.get("/whatsapp/suggestions", params={"today": TODAY.isoformat()}).json()
    assert [r["name"] for r in rows] == ["Ade", "Bea"]
    detail = client.get(f"/contacts/{conn_ids['Ade']}", params={"today": TODAY.isoformat()}).json()
    assert detail["whatsapp_suggestion"] == rows[0]
    assert detail["service_counts"] is None                               # not synced from Messages yet
    assert client.post("/whatsapp/suggestions/keep", json={"ids": [conn_ids["Bea"]]}).json() == {"kept": 1}
    assert client.post("/whatsapp/suggestions/switch", params={"today": TODAY.isoformat()},
                       json={"ids": [conn_ids["Ade"]]}).json() == {"switched": 1}
    assert client.get("/whatsapp/suggestions", params={"today": TODAY.isoformat()}).json() == []


def test_api_service_counts(env):
    settings, conn, fake = env
    cid = manage.add_contact(conn, "Maya", "+12065550101")
    _talk(fake, "+12065550101", "iMessage", "2027-05-20 10:00:00", n=4)
    chatdb.sync_stats(conn, settings, NOW)
    client = TestClient(api.create_app(settings, "t"), base_url="http://127.0.0.1:8765", headers={"X-CRM-Token": "t"})
    detail = client.get(f"/contacts/{cid}").json()
    assert (detail["detected_service"], detail["service_counts"]) == ("imessage", {"imessage": 4, "sms": 0})


def test_cli(people, capsys, monkeypatch):
    conn, ids = people
    assert cli.main(["--today", TODAY.isoformat(), "contact", "whatsapp", "--keep", str(ids["Bea"])]) == 0
    assert "Kept 1 on Messages" in capsys.readouterr().out
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert cli.main(["--today", TODAY.isoformat(), "contact", "whatsapp"]) == 1   # asks first
    out = capsys.readouterr()
    assert "Ade" in out.out and "WhatsApp   40 · Messages    2" in out.out and "--yes" in out.err
    assert cli.main(["--today", TODAY.isoformat(), "contact", "whatsapp", "--yes"]) == 0
    assert "Switched 1 to WhatsApp" in capsys.readouterr().out
    assert cli.main(["--today", TODAY.isoformat(), "contact", "whatsapp"]) == 0
    assert "Nobody to switch" in capsys.readouterr().out
