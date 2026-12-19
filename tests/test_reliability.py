"""Sending safety and reliability: cap, pause, unknown on timeout/crash, retry/unskip/
resolve, iMessage vs SMS, migration 0002, and chat.db verification (on a fake chat.db)."""

import sqlite3
import subprocess
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest

from crm import chatdb, cli, config, db, manage, sender, service

APPLE_EPOCH = datetime(2001, 1, 1, tzinfo=UTC)
SEND_DAY = date(2027, 6, 2)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_PAUSE", raising=False)
    monkeypatch.delenv("CRM_MAX_SENDS", raising=False)
    monkeypatch.delenv("CRM_OLLAMA_MODEL", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


@pytest.fixture
def sent_calls(monkeypatch):
    """Replace the real sender; record calls instead."""
    calls = []
    monkeypatch.setattr(sender, "send", lambda kind, handle, body, *, dry_run, service="imessage":
                        calls.append({"kind": kind, "handle": handle, "service": service}))
    return calls


def _approved(conn, n=1, handle_prefix="+1206555010", **contact):
    """n contacts, each with an approved message due on SEND_DAY. Returns outbox ids."""
    ids = []
    for i in range(n):
        cid = manage.add_contact(conn, f"Person {i}", f"{handle_prefix}{i}", **contact)
        ids.append(conn.execute(
            "INSERT INTO outbox (contact_id, send_on, body, status) VALUES (?, ?, 'Hi', 'approved')",
            (cid, SEND_DAY.isoformat()),
        ).lastrowid)
    conn.commit()
    return ids


def _row(conn, outbox_id):
    return conn.execute("SELECT * FROM outbox WHERE id = ?", (outbox_id,)).fetchone()


def _real(settings, **changes):
    return replace(settings, dry_run=False, **changes)


# ---------- cap and pause ----------

def test_send_cap_defers_the_rest_to_next_run(env, sent_calls):
    settings, conn = env
    ids = _approved(conn, 3)
    report = service.send_due(conn, _real(settings, max_sends=2), SEND_DAY)
    assert (report.sent, report.deferred) == (2, 1)
    assert [_row(conn, i)["status"] for i in ids] == ["sent", "sent", "approved"]
    # next day (still inside the grace window) the last one goes out
    report = service.send_due(conn, _real(settings, max_sends=2), SEND_DAY + timedelta(days=1))
    assert (report.sent, report.deferred) == (1, 0)


def test_pause_sends_nothing_and_changes_nothing(env, sent_calls):
    settings, conn = env
    [oid] = _approved(conn)
    report = service.send_due(conn, _real(settings, paused=True), SEND_DAY)
    assert report.paused and report.deferred == 1 and sent_calls == []
    assert _row(conn, oid)["status"] == "approved"


def test_pause_and_cap_come_from_env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_PAUSE", "1")
    monkeypatch.setenv("CRM_MAX_SENDS", "5")
    settings = config.load()
    assert settings.paused and settings.max_sends == 5
    monkeypatch.setenv("CRM_MAX_SENDS", "lots")
    with pytest.raises(SystemExit, match="whole number"):
        config.load()


# ---------- unknown: timeouts and crashes ----------

def test_timeout_marks_unknown_and_is_never_resent(env, monkeypatch):
    settings, conn = env
    [oid] = _approved(conn)

    def times_out(*args, **kwargs):
        raise sender.SendTimeout("Messages didn't respond")
    monkeypatch.setattr(sender, "send", times_out)

    report = service.send_due(conn, _real(settings), SEND_DAY)
    assert report.unknown == 1
    row = _row(conn, oid)
    assert row["status"] == "unknown" and row["attempted_at"] and "didn't respond" in row["error"]

    calls = []
    monkeypatch.setattr(sender, "send", lambda *a, **k: calls.append(a))
    service.send_due(conn, _real(settings), SEND_DAY)
    assert calls == []  # not retried automatically
    assert not service.set_status(conn, oid, "approved")  # approve/retry refuse unknown


def test_crash_mid_send_leaves_unknown(env, monkeypatch):
    settings, conn = env
    [oid] = _approved(conn)

    def crash(*args, **kwargs):
        raise KeyboardInterrupt
    monkeypatch.setattr(sender, "send", crash)
    with pytest.raises(KeyboardInterrupt):
        service.send_due(conn, _real(settings), SEND_DAY)
    assert _row(conn, oid)["status"] == "unknown"


def test_resolve_unknown(env, monkeypatch):
    settings, conn = env
    a, b = _approved(conn, 2)
    conn.execute("UPDATE outbox SET status = 'unknown', attempted_at = '2027-06-02 16:05:00'")
    conn.commit()
    assert service.resolve_unknown(conn, a, "sent")
    assert (_row(conn, a)["status"], _row(conn, a)["sent_at"]) == ("sent", "2027-06-02 16:05:00")
    assert service.resolve_unknown(conn, b, "failed")
    assert _row(conn, b)["status"] == "failed"
    assert service.set_status(conn, b, "approved")  # now retryable
    assert not service.resolve_unknown(conn, a, "failed")  # only unknown can be resolved


# ---------- failed, retry, unskip ----------

def test_error_is_recorded_and_retry_clears_it(env, monkeypatch):
    settings, conn = env
    [oid] = _approved(conn)

    def fails(*args, **kwargs):
        raise sender.SendError("buddy not found")
    monkeypatch.setattr(sender, "send", fails)
    service.send_due(conn, _real(settings), SEND_DAY)
    assert (_row(conn, oid)["status"], _row(conn, oid)["error"]) == ("failed", "buddy not found")

    assert service.set_status(conn, oid, "approved")  # crm retry
    assert (_row(conn, oid)["status"], _row(conn, oid)["error"]) == ("approved", None)


def test_unskip(env):
    _, conn = env
    [oid] = _approved(conn)
    assert service.set_status(conn, oid, "skipped")
    assert service.set_status(conn, oid, "draft")      # unskip
    assert not service.set_status(conn, oid, "draft")  # only skipped can be unskipped


def test_successful_real_send_records_times(env, sent_calls):
    settings, conn = env
    [oid] = _approved(conn)
    service.send_due(conn, _real(settings), SEND_DAY)
    row = _row(conn, oid)
    assert row["status"] == "sent" and row["attempted_at"] and row["sent_at"] and row["error"] is None


# ---------- iMessage vs SMS ----------

def test_service_choice(env, sent_calls):
    settings, conn = env
    default, manual, detected, override = _approved(conn, 4)
    contacts = {r["id"]: r["contact_id"] for r in conn.execute("SELECT id, contact_id FROM outbox")}
    manage.edit_contact(conn, contacts[manual], service="sms")
    for oid, found in ((detected, "sms"), (override, "sms")):
        conn.execute("INSERT INTO contact_stats (contact_id, service) VALUES (?, ?)",
                     (contacts[oid], found))
    manage.edit_contact(conn, contacts[override], service="imessage")
    conn.commit()

    service.send_due(conn, settings, SEND_DAY)
    assert [c["service"] for c in sent_calls] == ["imessage", "sms", "sms", "imessage"]


def test_group_chats_take_no_service(env):
    _, conn = env
    with pytest.raises(manage.UserError, match="Group chats"):
        manage.add_contact(conn, "Fam", "iMessage;+;chat1", kind="group", service="sms")


def test_bad_timezone_is_refused(env):
    _, conn = env
    cid = manage.add_contact(conn, "A", "+1001")
    manage.edit_contact(conn, cid, timezone="Asia/Tokyo")
    assert manage.get_contact(conn, cid)["timezone"] == "Asia/Tokyo"
    with pytest.raises(manage.UserError, match="Unknown time zone"):
        manage.edit_contact(conn, cid, timezone="Mars/Olympus")


def test_sender_uses_sms_account_and_passes_text_as_argument(monkeypatch):
    monkeypatch.setattr(sender.sys, "platform", "darwin")
    seen = {}

    def fake_run(argv, input, **kwargs):
        seen["argv"], seen["script"] = argv, input
        return subprocess.CompletedProcess(argv, 0, "", "")
    monkeypatch.setattr(sender.subprocess, "run", fake_run)

    sender.send("person", "+1001", 'Hi "there"', dry_run=False, service="sms")
    assert "service type = SMS" in seen["script"]
    assert seen["argv"] == ["osascript", "-", 'Hi "there"', "+1001"]
    assert 'Hi "there"' not in seen["script"]


def test_a_file_goes_to_a_person_by_service_and_to_a_group_by_its_chat_id(monkeypatch):
    monkeypatch.setattr(sender.sys, "platform", "darwin")
    seen = []

    def fake_run(argv, input, **kwargs):
        seen.append((argv, input))
        return subprocess.CompletedProcess(argv, 0, "", "")
    monkeypatch.setattr(sender.subprocess, "run", fake_run)

    sender.send_file("+1001", "/tmp/a b.png", dry_run=False, service="sms")
    sender.send_file("any;+;chat123", "/tmp/a b.png", dry_run=False, service="rcs", kind="group")
    (person, person_script), (group, group_script) = seen
    assert person == ["osascript", "-", "/tmp/a b.png", "+1001"] and "service type = SMS" in person_script
    assert group == ["osascript", "-", "/tmp/a b.png", "any;+;chat123"]      # the service doesn't matter for a group
    assert "send f to chat id target" in group_script and "participant" not in group_script
    assert "chat123" not in group_script and "a b.png" not in group_script   # passed as arguments, never in the script


def test_a_file_in_a_dry_run(capsys):
    sender.send_file("iMessage;+;chat123", "/tmp/a.png", dry_run=True, kind="group")
    assert capsys.readouterr().out.strip() == "[dry-run] -> group:iMessage;+;chat123: (photo /tmp/a.png)"


def test_sender_timeout_and_rcs(monkeypatch):
    monkeypatch.setattr(sender.sys, "platform", "darwin")

    def slow(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, 30)
    monkeypatch.setattr(sender.subprocess, "run", slow)
    with pytest.raises(sender.SendTimeout):
        sender.send("person", "+1001", "Hi", dry_run=False)
    with pytest.raises(sender.SendError, match="rcs"):
        sender.send("person", "+1001", "Hi", dry_run=False, service="rcs")


# ---------- migration 0002 ----------

def test_migration_0002_keeps_existing_messages(settings_v1):
    settings, path = settings_v1
    conn = db.connect(settings)
    assert db.schema_version(conn) == len(db.migrations())
    row = conn.execute("SELECT * FROM outbox").fetchone()
    assert (row["status"], row["body"], row["attempted_at"]) == ("sent", "Old message", None)
    conn.execute("UPDATE outbox SET status = 'unknown'")  # newly allowed
    assert path.with_name(path.name + ".backup-v1").exists()


@pytest.fixture
def settings_v1(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    settings = config.load()
    legacy = sqlite3.connect(settings.db_path)
    legacy.executescript(db.migrations()[0][2] + "\nPRAGMA user_version = 1;")
    legacy.execute("INSERT INTO contacts (name, handle) VALUES ('A', '+1001')")
    legacy.execute("INSERT INTO outbox (contact_id, send_on, body, status, sent_at) "
                   "VALUES (1, '2026-12-25', 'Old message', 'sent', '2026-12-25 17:05:00')")
    legacy.commit()
    legacy.close()
    return settings, settings.db_path


# ---------- chat.db: fake Messages database ----------

def _apple_ns(iso):
    when = datetime.strptime(iso, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
    return int((when - APPLE_EPOCH).total_seconds() * 1e9)


class FakeChatDB:
    def __init__(self, path):
        self.path = path
        self.conn = sqlite3.connect(path)
        self.conn.executescript("""
            CREATE TABLE handle (ROWID INTEGER PRIMARY KEY, id TEXT, service TEXT);
            CREATE TABLE chat (ROWID INTEGER PRIMARY KEY, guid TEXT, chat_identifier TEXT);
            CREATE TABLE message (ROWID INTEGER PRIMARY KEY, date INTEGER, is_from_me INTEGER,
                                  error INTEGER DEFAULT 0, is_sent INTEGER DEFAULT 1,
                                  is_delivered INTEGER DEFAULT 1, handle_id INTEGER,
                                  text TEXT);
            CREATE TABLE chat_message_join (chat_id INTEGER, message_id INTEGER);
        """)

    def chat(self, identifier, guid=None):
        return self.conn.execute(
            "INSERT INTO chat (guid, chat_identifier) VALUES (?, ?)",
            (guid or f"iMessage;-;{identifier}", identifier),
        ).lastrowid

    def handle(self, ident, service="iMessage"):
        return self.conn.execute("INSERT INTO handle (id, service) VALUES (?, ?)",
                                 (ident, service)).lastrowid

    def message(self, chat_id, iso, from_me=1, error=0, handle_id=None, delivered=1):
        mid = self.conn.execute(
            "INSERT INTO message (date, is_from_me, error, is_delivered, handle_id, text) "
            "VALUES (?, ?, ?, ?, ?, 'private text')",
            (_apple_ns(iso), from_me, error, delivered, handle_id),
        ).lastrowid
        if chat_id:
            self.conn.execute("INSERT INTO chat_message_join VALUES (?, ?)", (chat_id, mid))
        self.conn.commit()
        return mid


@pytest.fixture
def chat(env, tmp_path):
    settings, conn = env
    fake = FakeChatDB(tmp_path / "chat.db")
    return replace(settings, chat_db=fake.path), conn, fake


def _message_at(conn, handle, status, attempted, kind="person"):
    cid = manage.add_contact(conn, handle, handle, kind=kind)
    oid = conn.execute(
        "INSERT INTO outbox (contact_id, send_on, body, status, attempted_at, sent_at) "
        "VALUES (?, '2027-06-02', 'Hi', ?, ?, ?)",
        (cid, status, attempted, attempted if status == "sent" else None),
    ).lastrowid
    conn.commit()
    return oid


NOW = datetime(2027, 6, 2, 18, 0, tzinfo=UTC)


def test_verify_settles_unknown_as_sent(chat):
    settings, conn, fake = chat
    oid = _message_at(conn, "+12065550101", "unknown", "2027-06-02 16:05:00")
    fake.message(fake.chat("+12065550101"), "2027-06-02 16:05:20")
    assert chatdb.verify_outbox(conn, settings, NOW)["sent"] == 1
    row = _row(conn, oid)
    assert (row["status"], row["sent_at"]) == ("sent", "2027-06-02 16:05:20")


def test_verify_marks_not_delivered_as_failed(chat):
    settings, conn, fake = chat
    unknown = _message_at(conn, "+12065550101", "unknown", "2027-06-02 16:05:00")
    sent = _message_at(conn, "sam@example.com", "sent", "2027-06-02 16:06:00")
    fake.message(fake.chat("+12065550101"), "2027-06-02 16:05:10", error=22)
    fake.message(fake.chat("sam@example.com"), "2027-06-02 16:06:05", error=4)
    assert chatdb.verify_outbox(conn, settings, NOW)["failed"] == 2
    for oid in (unknown, sent):
        assert _row(conn, oid)["status"] == "failed"
        assert "Not Delivered" in _row(conn, oid)["error"]


def test_verify_confirms_delivery_once(chat):
    settings, conn, fake = chat
    oid = _message_at(conn, "+12065550101", "sent", "2027-06-02 16:05:00")
    fake.message(fake.chat("+12065550101"), "2027-06-02 16:05:03")
    assert chatdb.verify_outbox(conn, settings, NOW)["verified"] == 1
    assert _row(conn, oid)["verified_at"]
    assert chatdb.verify_outbox(conn, settings, NOW)["verified"] == 0  # not checked again


def test_verify_leaves_unknown_alone_without_evidence(chat):
    settings, conn, fake = chat
    oid = _message_at(conn, "+12065550101", "unknown", "2027-06-02 16:05:00")
    c = fake.chat("+12065550101")
    fake.message(c, "2027-06-02 16:30:00")              # too late to be ours
    fake.message(c, "2027-06-02 16:05:10", from_me=0)  # incoming, not ours
    assert chatdb.verify_outbox(conn, settings, NOW)["still_unknown"] == 1
    assert _row(conn, oid)["status"] == "unknown"


def test_verify_matches_groups_by_chat_id_and_never_people_to_groups(chat):
    settings, conn, fake = chat
    group = _message_at(conn, "iMessage;+;chat2065550101", "unknown", "2027-06-02 16:05:00",
                        kind="group")
    person = _message_at(conn, "+12065550101", "unknown", "2027-06-02 16:05:00")
    # Group chat whose identifier ends in the person's digits: must not count for the person
    fake.message(fake.chat("chat2065550101", guid="iMessage;+;chat2065550101"),
                 "2027-06-02 16:05:05")
    chatdb.verify_outbox(conn, settings, NOW)
    assert _row(conn, group)["status"] == "sent"
    assert _row(conn, person)["status"] == "unknown"


def test_verify_two_messages_to_same_person_claim_different_rows(chat):
    settings, conn, fake = chat
    cid = manage.add_contact(conn, "Sam", "+12065550101")
    for body in ("Birthday", "Holiday"):
        conn.execute(
            "INSERT INTO outbox (contact_id, send_on, body, status, attempted_at) "
            "VALUES (?, '2027-06-02', ?, 'unknown', '2027-06-02 16:05:00')", (cid, body))
    conn.commit()
    fake.message(fake.chat("+12065550101"), "2027-06-02 16:05:02")  # only one actually sent
    assert chatdb.verify_outbox(conn, settings, NOW) == {
        "sent": 1, "failed": 0, "verified": 0, "still_unknown": 1}


def test_sync_stats_detects_most_recent_service(chat):
    settings, conn, fake = chat
    cid = manage.add_contact(conn, "Sam", "+1 (206) 555-0101")
    imsg = fake.handle("+12065550101", "iMessage")
    sms = fake.handle("+12065550101", "SMS")
    fake.message(fake.chat("+12065550101"), "2027-01-01 10:00:00", from_me=0, handle_id=imsg)
    fake.message(fake.chat("+12065550101", guid="SMS;-;+12065550101"), "2027-05-01 10:00:00",
                 from_me=1, handle_id=sms)  # switched to Android
    assert chatdb.sync_stats(conn, settings) == 1
    stats = conn.execute("SELECT * FROM contact_stats WHERE contact_id = ?", (cid,)).fetchone()
    assert stats["service"] == "sms"
    assert (stats["last_sent_at"], stats["last_received_at"]) == (
        "2027-05-01 10:00:00", "2027-01-01 10:00:00")


# ---------- CLI ----------

def test_cli_send_test_needs_a_handle(env, capsys, monkeypatch):
    monkeypatch.delenv("CRM_MY_HANDLE", raising=False)
    assert cli.main(["send-test"]) == 1
    assert "CRM_MY_HANDLE" in capsys.readouterr().err


def test_cli_outbox_shows_errors_and_explains_unknown(env, capsys):
    _, conn = env
    a, b = _approved(conn, 2)
    conn.execute("UPDATE outbox SET status = 'failed', error = 'buddy not found' WHERE id = ?", (a,))
    conn.execute("UPDATE outbox SET status = 'unknown', error = 'timed out' WHERE id = ?", (b,))
    conn.commit()
    cli.main(["outbox"])
    out = capsys.readouterr().out
    assert "! buddy not found" in out and "! timed out" in out
    cli.main(["retry", str(b)])
    assert "may already have been sent" in capsys.readouterr().out
