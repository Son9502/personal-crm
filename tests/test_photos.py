"""Photos on messages: kept encrypted in media.db, sent before the text by putting them
where Messages can read them (~/Pictures/Carmen), and only counted as sent once Messages'
database shows they went. A photo that fails sends nothing; a photo that went but whose
text failed makes a retry send only the text; nothing is ever sent twice."""

import os
import sqlite3
import struct
import zlib
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from crm import api, chatdb, cli, config, db, manage, media, sender, service, textdigest
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
TODAY = date(2026, 12, 10)
NOW = datetime(2026, 12, 10, 10, 0).astimezone()


def png(w=8, h=8, noise=False) -> bytes:
    rows = b"".join(b"\x00" + (os.urandom(w * 3) if noise else
                                b"".join(bytes((x * 9 % 256, y * 9 % 256, 90)) for x in range(w)))
                    for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 0 if noise else 6)) + chunk(b"IEND", b""))


PNG = png()
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 100


class FakeMessages:
    """Messages' database, with the attachment tables photos need."""

    def __init__(self, path):
        self.path = path
        self.c = sqlite3.connect(path)
        self.c.executescript("""
            CREATE TABLE handle (ROWID INTEGER PRIMARY KEY, id TEXT, service TEXT);
            CREATE TABLE chat (ROWID INTEGER PRIMARY KEY, guid TEXT, chat_identifier TEXT);
            CREATE TABLE message (ROWID INTEGER PRIMARY KEY, date INTEGER, is_from_me INTEGER,
                                  error INTEGER DEFAULT 0, is_sent INTEGER DEFAULT 1,
                                  is_delivered INTEGER DEFAULT 1, handle_id INTEGER, text TEXT);
            CREATE TABLE chat_message_join (chat_id INTEGER, message_id INTEGER);
            CREATE TABLE attachment (ROWID INTEGER PRIMARY KEY, transfer_name TEXT,
                                     transfer_state INTEGER, mime_type TEXT);
            CREATE TABLE message_attachment_join (message_id INTEGER, attachment_id INTEGER);
        """)
        self.chats = {}

    def _chat(self, handle):
        if handle not in self.chats:
            self.chats[handle] = self.c.execute("INSERT INTO chat (guid, chat_identifier) VALUES (?, ?)",
                                                (f"iMessage;-;{handle}", handle)).lastrowid
        return self.chats[handle]

    def message(self, handle, *, error=0, sent=1, name=None, state=5, when=None):
        when = when or datetime.now(UTC)
        mid = self.c.execute("INSERT INTO message (date, is_from_me, error, is_sent) VALUES (?, 1, ?, ?)",
                             (int((when - chatdb.APPLE_EPOCH).total_seconds() * 1e9), error, sent)).lastrowid
        self.c.execute("INSERT INTO chat_message_join VALUES (?, ?)", (self._chat(handle), mid))
        if name:
            aid = self.c.execute("INSERT INTO attachment (transfer_name, transfer_state, mime_type) "
                                 "VALUES (?, ?, 'image/png')", (name, state)).lastrowid
            self.c.execute("INSERT INTO message_attachment_join VALUES (?, ?)", (mid, aid))
        self.c.commit()
        return mid


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.setenv("CRM_PHOTO_STAGING", str(tmp_path / "Pictures" / "Carmen"))
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


@pytest.fixture
def live(env, tmp_path, monkeypatch):
    """Really sending (to fakes): Messages' database, and sender calls recorded in order.
    photo_result: what Messages does with the photo ("sent", "failed", or None: nothing yet)."""
    settings, conn = env
    fake = FakeMessages(tmp_path / "chat.db")
    settings = replace(settings, chat_db=fake.path, dry_run=False)
    calls, state = [], {"photo": "sent", "text": None}

    def send_file(handle, path, *, dry_run, service="imessage", kind="person"):
        assert Path(path).parent.parent == media.stage_dir() and Path(path).read_bytes()
        calls.append(("photo", handle, Path(path).name))
        state.setdefault("kinds", []).append((kind, service))
        if state["photo"] == "sent":
            fake.message(handle, name=Path(path).name)
        elif state["photo"] == "failed":
            fake.message(handle, name=Path(path).name, error=25, sent=0, state=6)

    def send(kind, handle, body, *, dry_run, service="imessage"):
        calls.append(("text", handle, body))
        if state["text"]:
            raise sender.SendError(state["text"])
    monkeypatch.setattr(sender, "send_file", send_file)
    monkeypatch.setattr(sender, "send", send)
    monkeypatch.setattr(service, "PHOTO_WAIT", 0)
    yield settings, conn, fake, calls, state


def _message(conn, settings, status="approved", photo=PNG, handle="+12065550101", **contact):
    cid = manage.add_contact(conn, "Sam Lee", handle, **contact)
    mid = service.write_message(conn, cid, "Merry Christmas!", TODAY, TODAY)
    if photo:
        service.attach_file(conn, settings, mid, photo, "card.png")
    if status != "draft":
        service.set_status(conn, mid, status)
    return mid


def _row(conn, mid):
    return conn.execute("SELECT * FROM outbox WHERE id = ?", (mid,)).fetchone()


# ---------- the photo itself ----------

@pytest.mark.parametrize("data,mime", [
    (PNG, "image/png"), (JPEG, "image/jpeg"), (b"GIF89a" + b"\0" * 20, "image/gif"),
    (b"\0\0\0\x18ftypheic" + b"\0" * 20, "image/heic"), (b"%PDF-1.4", "application/pdf"),
    (b"hello", None),
])
def test_photos_are_known_by_their_bytes(data, mime):
    assert media.sniff(data) == mime


def test_what_cant_be_used(env):
    settings, _ = env
    for bad, why in ((b"", "empty"), (b"hello there", "Carmen can send"),
                     (b"\xff\xd8\xff" + b"\0" * media.MAX_BYTES["photo"], "the most is 20 MB")):
        with pytest.raises(UserError, match=why):
            media.add(settings, bad)


def test_kept_in_its_own_database_owner_only(env):
    settings, conn = env
    pid = media.add(settings, PNG, "/Users/someone/Desktop/card.png")
    assert media.get(settings, pid) == ("image/png", PNG)
    assert media.info(settings, pid) == {"kind": "photo", "mime": "image/png", "name": "card.png", "bytes": len(PNG)}
    path = settings.home / "media-dev.db"
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    assert PNG not in settings.db_path.read_bytes()            # not in crm.db


def test_encrypted_with_the_database_key(tmp_path, monkeypatch):
    sqlcipher = pytest.importorskip("sqlcipher3.dbapi2")
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CRM_INSECURE_DEV", raising=False)
    monkeypatch.setattr(db, "_get_or_create_key", lambda: "ab" * 32)
    settings = config.load()
    marker = PNG + b"VERY-PRIVATE-PHOTO-BYTES"
    pid = media.add(settings, marker)
    raw = (settings.home / "media.db").read_bytes()
    assert b"VERY-PRIVATE" not in raw and b"SQLite format 3" not in raw and b"photos" not in raw
    assert media.get(settings, pid)[1] == marker
    monkeypatch.setattr(db, "_get_or_create_key", lambda: "cd" * 32)       # the wrong key
    with pytest.raises(sqlcipher.DatabaseError):
        media.get(settings, pid)


# ---------- putting one on a message ----------

def test_attach_replace_and_remove(env):
    settings, conn = env
    mid = _message(conn, settings, status="approved")
    assert _row(conn, mid)["status"] == "approved"
    first = _row(conn, mid)["photo_id"]
    service.attach_file(conn, settings, mid, JPEG)             # replacing: back to draft, old one gone
    row = _row(conn, mid)
    assert row["status"] == "draft" and row["photo_id"] != first and media.get(settings, first) is None
    assert service.remove_file(conn, settings, mid) is True
    assert _row(conn, mid)["photo_id"] is None and media.get(settings, row["photo_id"]) is None
    assert service.remove_file(conn, settings, mid) is False


def test_where_photos_cant_go(env):
    settings, conn = env
    wa = _message(conn, settings, photo=None, handle="+12065550102")
    manage.edit_contact(conn, _row(conn, wa)["contact_id"], send_via="whatsapp")
    with pytest.raises(UserError, match="WhatsApp"):
        service.attach_file(conn, settings, wa, PNG)
    done = _message(conn, settings, photo=None, handle="+12065550103", status="skipped")
    with pytest.raises(UserError, match="already been sent or skipped"):
        service.attach_file(conn, settings, done, PNG)
    with pytest.raises(UserError, match="No message #999"):
        service.attach_file(conn, settings, 999, PNG)


# ---------- sending ----------

def _group_message(conn, settings, handle="iMessage;+;chat123", photo=PNG):
    gid = manage.add_contact(conn, "Book club", handle, kind="group")
    mid = service.write_message(conn, gid, "Pictures from Friday!", TODAY, TODAY)
    if photo:
        service.attach_file(conn, settings, mid, photo, "friday.png")
    return mid


def test_a_group_chat_takes_an_attachment(env):
    settings, conn = env
    mid = _group_message(conn, settings)
    assert _row(conn, mid)["photo_id"] and _row(conn, mid)["attachment_kind"] == "photo"
    assert service.attach_file(conn, settings, mid, PDF, "menu.pdf") == "pdf"    # an iMessage group takes a PDF


def test_an_sms_group_has_the_sms_limits(env):
    settings, conn = env
    mid = _group_message(conn, settings, handle="SMS;+;chat456", photo=None)
    with pytest.raises(UserError, match="PDF can't go by SMS"):
        service.attach_file(conn, settings, mid, PDF, "menu.pdf")
    assert service.attach_file(conn, settings, mid, PNG, "friday.png") == "photo"


def test_a_group_gets_the_photo_by_its_chat_id_then_the_text(live):
    settings, conn, fake, calls, state = live
    handle = "any;+;chat123"                     # what Messages reports today: the same chat as iMessage;+;chat123
    fake.chats[handle] = fake.c.execute("INSERT INTO chat (guid, chat_identifier) VALUES (?, ?)",
                                        ("iMessage;+;chat123", "chat123")).lastrowid
    mid = _group_message(conn, settings, handle=handle)
    service.set_status(conn, mid, "approved")
    assert service.send_due(conn, settings, TODAY, NOW).sent == 1
    assert [c[:2] for c in calls] == [("photo", handle), ("text", handle)]
    assert state["kinds"] == [("group", "imessage")]
    assert _row(conn, mid)["status"] == "sent" and _row(conn, mid)["photo_sent_at"]


def test_a_groups_photo_isnt_confirmed_by_a_members_own_chat(live):
    """The same file name in a one-to-one chat with someone in the group doesn't count."""
    settings, conn, fake, calls, state = live
    state["photo"] = None                         # Messages shows nothing in the group
    mid = _group_message(conn, settings)
    service.set_status(conn, mid, "approved")
    service.send_due(conn, settings, TODAY, NOW)
    fake.message("+12065550101", name=calls[0][2])
    assert chatdb.photo_outcome(settings, "group", "iMessage;+;chat123", calls[0][2])[0] is None
    assert _row(conn, mid)["status"] == "unknown" and [c[0] for c in calls] == ["photo"]

def test_photo_then_text_once_messages_shows_it_went(live):
    settings, conn, _, calls, _ = live
    mid = _message(conn, settings)
    assert service.send_due(conn, settings, TODAY, NOW).sent == 1
    assert [c[0] for c in calls] == ["photo", "text"]
    row = _row(conn, mid)
    assert row["status"] == "sent" and row["photo_sent_at"] and row["photo_name"].startswith(f"carmen-{mid}-")
    assert list(media.stage_dir().iterdir()) == []              # Messages has its own copy


def test_a_photo_that_fails_sends_nothing_and_a_retry_sends_both(live):
    settings, conn, _, calls, state = live
    mid = _message(conn, settings)
    state["photo"] = "failed"
    assert service.send_due(conn, settings, TODAY, NOW).failed == 1
    row = _row(conn, mid)
    assert [c[0] for c in calls] == ["photo"] and row["status"] == "failed" and not row["photo_sent_at"]
    assert "attachment didn't send (Messages error 25)" in row["error"] and "text wasn't sent" in row["error"]
    assert list(media.stage_dir().iterdir()) == []
    state["photo"] = "sent"
    service.set_status(conn, mid, "approved")
    assert service.send_due(conn, settings, TODAY, NOW).sent == 1
    assert [c[0] for c in calls] == ["photo", "photo", "text"]
    assert calls[0][2] == calls[1][2] == "card.png"             # under its own name, each time


def test_photo_went_but_text_failed_a_retry_sends_only_the_text(live):
    settings, conn, _, calls, state = live
    mid = _message(conn, settings)
    state["text"] = "Messages is closed"
    assert service.send_due(conn, settings, TODAY, NOW).failed == 1
    assert _row(conn, mid)["photo_sent_at"] and _row(conn, mid)["status"] == "failed"
    with pytest.raises(UserError, match="attachment has already gone"):
        service.remove_file(conn, settings, mid)
    state["text"] = None
    service.set_status(conn, mid, "approved")
    assert service.send_due(conn, settings, TODAY, NOW).sent == 1
    assert [c[0] for c in calls] == ["photo", "text", "text"]


def test_not_confirmed_waits_then_verify_settles_it(live):
    settings, conn, fake, calls, state = live
    mid = _message(conn, settings)
    state["photo"] = None                                       # Messages took it, nothing yet
    assert service.send_due(conn, settings, TODAY, NOW).unknown == 1
    row = _row(conn, mid)
    assert row["status"] == "unknown" and row["error"].startswith(service.PHOTO_PENDING)
    assert [c[0] for c in calls] == ["photo"]                   # the text waits
    assert (media.stage_dir() / row["photo_name"]).exists()     # kept: it may still be uploading
    assert service.send_due(conn, settings, TODAY, NOW).sent == 0      # never again on its own
    assert chatdb.verify_outbox(conn, settings)["still_unknown"] == 1
    fake.message("+12065550101", name=Path(row["photo_name"]).name)   # now it shows as sent
    assert chatdb.verify_outbox(conn, settings)["photo_sent"] == 1
    assert (_row(conn, mid)["status"], bool(_row(conn, mid)["photo_sent_at"])) == ("approved", True)
    assert service.send_due(conn, settings, TODAY, NOW).sent == 1
    assert [c[0] for c in calls] == ["photo", "text"]           # only the text this time


def test_verify_a_photo_that_failed_later(live):
    settings, conn, fake, _, state = live
    mid = _message(conn, settings)
    state["photo"] = None
    service.send_due(conn, settings, TODAY, NOW)
    fake.message("+12065550101", name=Path(_row(conn, mid)["photo_name"]).name, error=25, sent=0, state=6)
    assert chatdb.verify_outbox(conn, settings)["failed"] == 1
    assert _row(conn, mid)["status"] == "failed"


def test_a_photo_is_never_taken_for_the_text_when_verifying(live):
    settings, conn, fake, _, _ = live
    mid = _message(conn, settings)
    service.send_due(conn, settings, TODAY, NOW)
    # Messages' photo row was added by the fake send; a failed photo-ish row right after
    # mustn't count against the text, which went fine
    fake.message("+12065550101", name="someone-else.png", error=25, sent=0, state=6)
    fake.message("+12065550101")                                # the text
    counts = chatdb.verify_outbox(conn, settings)
    assert counts["failed"] == 0 and _row(conn, mid)["status"] == "sent"


def test_dry_run_prints_and_changes_nothing(env, capsys):
    settings, conn = env
    mid = _message(conn, settings)
    service.send_due(conn, settings, TODAY, NOW)
    assert "(attachment for #" in capsys.readouterr().out
    assert _row(conn, mid)["photo_name"] is None and list(media.stage_dir().glob("*")) == []


def test_big_photos_are_shrunk_for_sms(env):
    import shutil
    if not shutil.which("sips"):
        pytest.skip("sips is macOS-only")
    settings, conn = env
    big = png(700, 700, noise=True)
    assert len(big) > media.SMS_MAX_BYTES
    mid = _message(conn, settings, photo=big)
    path = media.stage(settings, _row(conn, mid)["photo_id"], mid, sms=True)
    assert path.suffix == ".jpg" and path.stat().st_size <= media.SMS_MAX_BYTES
    small = media.stage(settings, _row(conn, mid)["photo_id"], mid)       # iMessage: as it is
    assert small.suffix == ".png" and small.read_bytes() == big


def test_prune_photos_of_deleted_messages_and_old_staged_copies(env):
    settings, conn = env
    keep = _message(conn, settings)
    gone = _message(conn, settings, handle="+12065550102")
    gone_photo = _row(conn, gone)["photo_id"]
    manage.remove_contact(conn, _row(conn, gone)["contact_id"])
    old = media.stage(settings, _row(conn, keep)["photo_id"], keep)
    os.utime(old.parent, (0, 0))
    fresh = media.stage(settings, _row(conn, keep)["photo_id"], keep)
    assert media.prune(settings, conn) == 1
    assert media.get(settings, gone_photo) is None and media.get(settings, _row(conn, keep)["photo_id"])
    assert not old.exists() and fresh.exists()


# ---------- where you see it ----------

def test_digest_marks_a_photo(env):
    settings, conn = env
    mid = _message(conn, settings, status="draft")
    text = textdigest.drafts_section(conn, [mid], textdigest.day_formatter(conn), TODAY)
    assert f"#{mid} Sam Lee · Message · Thu, Dec 10 · 📎 photo" in text


def test_api(env):
    settings, conn = env
    mid = _message(conn, settings, photo=None, status="approved")
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.put(f"/outbox/{mid}/attachment", content=PNG).status_code == 401
    r = client.put(f"/outbox/{mid}/attachment", params={"name": "card.png"}, content=PNG,
                   headers={**H, "Content-Type": "image/png"})
    assert r.json() == {"ok": True, "kind": "photo", "mime": "image/png", "name": "card.png", "bytes": len(PNG)}
    [row] = client.get("/outbox", headers=H).json()
    assert (row["attachment"], row["attachment_sent"], row["status"]) == ("photo", False, "draft")
    assert "photo_id" not in row and "photo_name" not in row
    got = client.get(f"/outbox/{mid}/attachment", headers=H)
    assert got.content == PNG and got.headers["content-type"] == "image/png"
    assert "no-store" in got.headers["cache-control"]
    assert client.put(f"/outbox/{mid}/attachment", content=b"hello", headers=H).status_code == 400
    assert client.delete(f"/outbox/{mid}/attachment", headers=H).json() == {"removed": True}
    assert client.get(f"/outbox/{mid}/attachment", headers=H).status_code == 404


def test_cli(env, tmp_path, capsys):
    settings, conn = env
    cid = manage.add_contact(conn, "Sam Lee", "+12065550101")
    card = tmp_path / "card.png"
    card.write_bytes(PNG)
    assert cli.main(["--today", "2026-12-10", "write", str(cid), "Merry Christmas!", "--photo", str(card)]) == 0
    mid = conn.execute("SELECT MAX(id) FROM outbox").fetchone()[0]
    assert _row(conn, mid)["photo_id"]
    capsys.readouterr()
    cli.main(["outbox"])
    assert "📎" in capsys.readouterr().out
    assert cli.main(["attach", str(mid), "--remove"]) == 0
    assert "attachment removed" in capsys.readouterr().out
    assert cli.main(["attach", str(mid), str(card)]) == 0
    assert "photo added" in capsys.readouterr().out
    bad = tmp_path / "notes.txt"
    bad.write_text("hello")
    before = conn.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]
    assert cli.main(["--today", "2026-12-10", "write", str(cid), "Hi", "--photo", str(bad)]) != 0
    assert "Carmen can send" in capsys.readouterr().err
    assert conn.execute("SELECT COUNT(*) FROM outbox").fetchone()[0] == before    # all or nothing


def test_starting_over_sets_the_photos_aside_with_the_old_database(env):
    from crm import cleanup
    settings, conn = env
    _message(conn, settings)
    conn.close()
    done = cleanup.factory_reset(settings, "DELETE")
    stamp = done["backup"].rsplit("before-reset-", 1)[1]
    assert (settings.home / f"media-dev.db.before-reset-{stamp}").exists()
    assert not (settings.home / "media-dev.db").exists()


# ---------- a photo that takes a while (fixes after the first real sends) ----------

def test_the_5_minute_check_sends_the_text_once_the_photo_is_confirmed(live):
    settings, conn, fake, calls, state = live
    mid = _message(conn, settings)
    state["photo"] = None                                       # not confirmed within the wait
    service.send_due(conn, settings, TODAY, NOW)
    assert [c[0] for c in calls] == ["photo"]
    cli._send_local(conn, settings, TODAY)                     # still nothing in Messages: waits
    assert [c[0] for c in calls] == ["photo"] and _row(conn, mid)["status"] == "unknown"
    fake.message("+12065550101", name=Path(_row(conn, mid)["photo_name"]).name)
    cli._send_local(conn, settings, TODAY)                     # confirmed: the text goes right away
    assert [c[0] for c in calls] == ["photo", "text"] and _row(conn, mid)["status"] == "sent"


def test_the_daily_run_sends_the_text_of_photos_its_verify_confirmed(live):
    settings, conn, fake, calls, state = live
    mid = _message(conn, settings)
    state["photo"] = None
    service.send_due(conn, settings, TODAY, NOW)
    fake.message("+12065550101", name=Path(_row(conn, mid)["photo_name"]).name)
    ids = chatdb.verify_outbox(conn, settings)["photo_sent_ids"]
    assert ids == [mid]
    assert cli._finish_photos(conn, settings, TODAY, ids).sent == 1
    assert [c[0] for c in calls] == ["photo", "text"]


def test_paused_the_text_waits(live):
    settings, conn, fake, calls, state = live
    mid = _message(conn, settings)
    state["photo"] = None
    service.send_due(conn, settings, TODAY, NOW)
    fake.message("+12065550101", name=Path(_row(conn, mid)["photo_name"]).name)
    ids = chatdb.settle_photos(conn, settings)["photo_sent_ids"]
    report = service.finish_photo_sends(conn, replace(settings, paused=True), ids, TODAY)
    assert (report.sent, report.deferred, report.paused) == (0, 1, True)
    assert _row(conn, mid)["status"] == "approved"              # goes with the next send


def test_a_slow_pass_goes_round_again_for_what_came_due_meanwhile(env, monkeypatch):
    settings, conn = env
    clock = [datetime(2026, 12, 10, 10, 0, 30).astimezone()]
    order = []

    def slow_send(conn, settings, row):                         # each send takes 70 seconds
        clock[0] = clock[0] + timedelta(seconds=70)
        conn.execute("UPDATE outbox SET status = 'sent' WHERE id = ?", (row["id"],))
        conn.commit()
        order.append(row["id"])
        return "sent"
    monkeypatch.setattr(service, "_send_one", slow_send)
    a = _message(conn, settings, photo=None)
    b = _message(conn, settings, photo=None, handle="+12065550102")
    service.set_send_time(conn, a, "10:00")
    service.set_send_time(conn, b, "10:01")                     # due while a was being sent
    report = service.send_all_due(conn, settings, TODAY, only_local=True, clock=lambda: clock[0])
    assert order == [a, b] and report.sent == 2


@pytest.mark.parametrize("status,error,ago,want", [
    ("unknown", "send in progress", 1, "sending"),
    ("unknown", "send in progress", 30, None),                  # stuck that long: really unknown
    ("unknown", service.PHOTO_PENDING, 60, "photo_pending"),
    ("unknown", "Messages didn't respond within 30s; it may still have sent", 1, None),
    ("sent", None, 1, None),
])
def test_what_unknown_really_means(status, error, ago, want):
    now = datetime(2026, 12, 10, 18, 0, tzinfo=UTC)
    started = (now - timedelta(minutes=ago)).strftime("%Y-%m-%d %H:%M:%S")
    assert service.progress(status, error, started, now) == want


def test_api_says_its_sending(env):
    settings, conn = env
    mid = _message(conn, settings)
    conn.execute("UPDATE outbox SET status = 'unknown', error = 'send in progress', "
                 "attempted_at = datetime('now') WHERE id = ?", (mid,))
    conn.commit()
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get("/outbox", headers=H).json()[0]["progress"] == "sending"


# ---------- videos, audio files and PDFs ----------

MP4 = b"\0\0\0\x18ftypisom" + b"\0" * 40
MOV = b"\0\0\0\x14ftypqt  " + b"\0" * 40
M4A = b"\0\0\0\x1cftypM4A " + b"\0" * 40
MP3 = b"ID3\x04\0" + b"\0" * 40
WAV = b"RIFF\x24\0\0\0WAVEfmt " + b"\0" * 40
PDF = b"%PDF-1.7\n" + b"\0" * 40


@pytest.mark.parametrize("data,mime,kind", [
    (MP4, "video/mp4", "video"), (MOV, "video/quicktime", "video"),
    (b"\0\0\0\x08wide" + b"\0" * 20, "video/quicktime", "video"),
    (b"\0\0\0\x18ftypM4V " + b"\0" * 20, "video/x-m4v", "video"),
    (M4A, "audio/mp4", "audio"), (MP3, "audio/mpeg", "audio"), (WAV, "audio/wav", "audio"),
    (b"\xff\xf1\x50\x80" + b"\0" * 20, "audio/aac", "audio"),
    (b"\xff\xfb\x90\x00" + b"\0" * 20, "audio/mpeg", "audio"),
    (b"caff\0\x01" + b"\0" * 20, "audio/x-caf", "audio"),
    (b"#!AMR\n" + b"\0" * 20, "audio/amr", "audio"),
    (PDF, "application/pdf", "pdf"),
])
def test_other_files_are_known_by_their_bytes(data, mime, kind):
    assert media.sniff(data) == mime and media.kind_of(mime) == kind


def test_each_kind_has_its_own_size_limit(env):
    settings, _ = env
    assert media.check(b"\0\0\0\x18ftypisom" + b"\0" * (30 * media.MB)) == "video/mp4"   # 30 MB video: fine
    with pytest.raises(UserError, match="the most is 25 MB"):
        media.check(b"ID3" + b"\0" * (30 * media.MB))                                   # 30 MB audio: not
    with pytest.raises(UserError, match="the most is 100 MB"):
        media.check(MP4 + b"\0" * (media.MAX_BYTES["video"]))


@pytest.mark.parametrize("data,kind,name", [
    (MP4, "video", "clip.mp4"), (M4A, "audio", "voice.m4a"), (PDF, "pdf", "invite.pdf"),
])
def test_attaching_other_kinds(env, data, kind, name):
    settings, conn = env
    mid = _message(conn, settings, photo=None)
    assert service.attach_file(conn, settings, mid, data, name) == kind
    assert _row(conn, mid)["attachment_kind"] == kind
    assert media.info(settings, _row(conn, mid)["photo_id"])["kind"] == kind
    path = media.stage(settings, _row(conn, mid)["photo_id"], mid)
    assert path.suffix == "." + media.TYPES[media.sniff(data)][1] and path.read_bytes() == data
    text = textdigest.drafts_section(conn, [mid], textdigest.day_formatter(conn), TODAY)
    assert f"📎 {media.WORDS[kind]}" in text
    service.remove_file(conn, settings, mid)
    assert _row(conn, mid)["attachment_kind"] is None


def test_sms_takes_small_audio_and_video_but_not_pdfs_or_big_files(env):
    settings, conn = env
    mid = _message(conn, settings, photo=None, service="sms")
    with pytest.raises(UserError, match="PDF can't go by SMS"):
        service.attach_file(conn, settings, mid, PDF, "invite.pdf")
    with pytest.raises(UserError, match="too big for SMS"):
        service.attach_file(conn, settings, mid, M4A + b"\0" * media.SMS_MAX_BYTES, "voice.m4a")
    assert service.attach_file(conn, settings, mid, M4A, "voice.m4a") == "audio"   # small is fine
    assert service.attach_file(conn, settings, mid, png(700, 700, noise=True), "card.png") == "photo"
    with pytest.raises(UserError, match="PDF can't go by SMS"):                    # and at send time
        media.stage(settings, media.add(settings, PDF), mid, sms=True)
    assert list(media.stage_dir().glob("*.pdf")) == []


def test_messages_from_before_other_kinds_are_marked_as_photos(env):
    settings, conn = env
    mid = _message(conn, settings)
    conn.execute("UPDATE outbox SET attachment_kind = NULL")
    sql = (Path(db.__file__).parent / "migrations" / "0030_attachment_kind.sql").read_text()
    conn.execute(sql[sql.index("UPDATE outbox"):].split(";")[0])   # its backfill
    assert _row(conn, mid)["attachment_kind"] == "photo"
    assert _row(conn, _message(conn, settings, photo=None, handle="+12065550102"))["attachment_kind"] is None


def test_api_other_kinds_and_byte_ranges(env):
    settings, conn = env
    mid = _message(conn, settings, photo=None)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    r = client.put(f"/outbox/{mid}/attachment", params={"name": "clip.mp4"}, content=MP4, headers=H)
    assert r.json()["kind"] == "video"
    [row] = client.get("/outbox", headers=H).json()
    assert row["attachment"] == "video"
    full = client.get(f"/outbox/{mid}/attachment", headers=H)
    assert full.headers["accept-ranges"] == "bytes" and 'filename="clip.mp4"' in full.headers["content-disposition"]
    part = client.get(f"/outbox/{mid}/attachment", headers={**H, "Range": "bytes=0-3"})
    assert part.status_code == 206 and part.content == MP4[:4]
    assert part.headers["content-range"] == f"bytes 0-3/{len(MP4)}"
    tail = client.get(f"/outbox/{mid}/attachment", headers={**H, "Range": "bytes=-5"})
    assert tail.status_code == 206 and tail.content == MP4[-5:]
    assert client.get(f"/outbox/{mid}/attachment",
                      headers={**H, "Range": f"bytes={len(MP4)}-"}).status_code == 416
    assert client.get(f"/outbox/{mid}/photo", headers=H).content == MP4          # the old path still works
    huge = client.put(f"/outbox/{mid}/attachment", content=b"x",
                      headers={**H, "Content-Length": str(media.LARGEST + 1)})
    assert huge.status_code == 400


def test_cli_attach_a_pdf(env, tmp_path, capsys):
    settings, conn = env
    cid = manage.add_contact(conn, "Sam Lee", "+12065550101")
    invite = tmp_path / "invite.pdf"
    invite.write_bytes(PDF)
    assert cli.main(["--today", "2026-12-10", "write", str(cid), "See you there", "--attach", str(invite)]) == 0
    mid = conn.execute("SELECT MAX(id) FROM outbox").fetchone()[0]
    assert _row(conn, mid)["attachment_kind"] == "pdf"
    capsys.readouterr()
    cli.main(["outbox"])
    assert "📎 PDF" in capsys.readouterr().out


# ---------- its own name, and nothing but the attachment ----------

@pytest.mark.parametrize("name,mime,sent_as", [
    ("Invite.pdf", "application/pdf", "Invite.pdf"),
    ("/Users/someone/Desktop/Party invite.PDF", "application/pdf", "Party invite.PDF"),
    ("IMG_1234.jpeg", "image/jpeg", "IMG_1234.jpeg"),
    ("IMG_1234.HEIF", "image/heic", "IMG_1234.HEIF"),
    ("voice memo", "audio/mp4", "voice memo.m4a"),                 # no extension: the right one added
    ("card.png", "image/jpeg", "card.png.jpg"),                    # the wrong one: kept in the name
    (None, "video/quicktime", "Video.mov"), ("", "application/pdf", "Document.pdf"),
    (".hidden", "image/png", "hidden.png"), ("a:b\x00c.png", "image/png", "abc.png"),
    ("x" * 200 + ".png", "image/png", "x" * 80 + ".png"),
])
def test_the_name_they_see(name, mime, sent_as):
    assert media.send_name(name, mime) == sent_as


def test_sent_under_its_own_name_in_a_folder_of_its_own(live):
    settings, conn, _, calls, _ = live
    mid = _message(conn, settings, photo=None)
    service.attach_file(conn, settings, mid, PDF, "Party invite.pdf")
    service.set_status(conn, mid, "approved")
    assert service.send_due(conn, settings, TODAY, NOW).sent == 1
    assert calls[0][2] == "Party invite.pdf"
    stored = _row(conn, mid)["photo_name"]
    assert stored.startswith(f"carmen-{mid}-") and stored.endswith("/Party invite.pdf")
    assert list(media.stage_dir().iterdir()) == []              # the folder went too


def test_a_retry_isnt_taken_for_the_failed_try_before_it(live):
    settings, conn, fake, calls, state = live
    mid = _message(conn, settings)
    # the first try, a few minutes ago, under the same name: failed
    fake.message("+12065550101", name="card.png", error=25, sent=0, state=6,
                 when=datetime.now(UTC) - timedelta(minutes=3))
    state["photo"] = None                                       # this try: not confirmed yet
    assert service.send_due(conn, settings, TODAY, NOW).unknown == 1
    assert chatdb.verify_outbox(conn, settings)["still_unknown"] == 1
    assert _row(conn, mid)["status"] == "unknown"               # not "failed"
    fake.message("+12065550101", name="card.png")
    assert chatdb.verify_outbox(conn, settings)["photo_sent"] == 1


def test_list_shows_the_name(env, capsys):
    settings, conn = env
    mid = _message(conn, settings, status="draft")
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    [row] = client.get("/outbox", headers=H).json()
    assert row["attachment_name"] == "card.png"
    cli.main(["outbox"])
    assert "📎 photo (card.png)" in capsys.readouterr().out and mid


def test_just_the_attachment(live):
    settings, conn, fake, calls, state = live
    cid = manage.add_contact(conn, "Sam Lee", "+12065550101")
    with pytest.raises(UserError, match="empty"):
        service.write_message(conn, cid, "  ", TODAY, TODAY)
    mid = service.write_message(conn, cid, "", TODAY, TODAY, attachment_follows=True)
    assert not service.set_status(conn, mid, "approved")       # nothing to send yet
    service.attach_file(conn, settings, mid, PDF, "invite.pdf")
    assert service.set_status(conn, mid, "approved")
    assert service.send_due(conn, settings, TODAY, NOW).sent == 1
    assert [c[0] for c in calls] == ["photo"]                   # no text after it
    row = _row(conn, mid)
    assert (row["status"], bool(row["sent_at"]), bool(row["verified_at"])) == ("sent", True, True)
    fake.message("+12065550101", error=22, sent=0)              # someone else's failed text
    chatdb.verify_outbox(conn, settings)
    assert _row(conn, mid)["status"] == "sent"                  # never matched to a text


def test_just_the_attachment_confirmed_later(live):
    settings, conn, fake, calls, state = live
    cid = manage.add_contact(conn, "Sam Lee", "+12065550101")
    mid = service.write_message(conn, cid, "", TODAY, TODAY, attachment_follows=True)
    service.attach_file(conn, settings, mid, M4A, "voice.m4a")
    service.set_status(conn, mid, "approved")
    state["photo"] = None
    assert service.send_due(conn, settings, TODAY, NOW).unknown == 1
    fake.message("+12065550101", name="voice.m4a")
    counts = chatdb.verify_outbox(conn, settings)
    assert counts["sent"] == 1 and counts["photo_sent_ids"] == []
    assert _row(conn, mid)["status"] == "sent" and [c[0] for c in calls] == ["photo"]


def test_the_text_or_the_attachment_can_go_but_not_both(env):
    settings, conn = env
    mid = _message(conn, settings, status="draft")
    assert service.edit_body(conn, mid, "  ")                   # the photo is the message now
    assert _row(conn, mid)["body"] == ""
    with pytest.raises(UserError, match="all this message has"):
        service.remove_file(conn, settings, mid)
    other = _message(conn, settings, photo=None, handle="+12065550102", status="draft")
    with pytest.raises(UserError, match="empty"):
        service.edit_body(conn, other, "")


def test_api_and_cli_just_the_attachment(env, tmp_path, capsys):
    settings, conn = env
    cid = manage.add_contact(conn, "Sam Lee", "+12065550101")
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.post(f"/contacts/{cid}/messages", json={"body": ""}, headers=H).status_code == 400
    made = client.post(f"/contacts/{cid}/messages", json={"attachment_follows": True}, headers=H)
    assert made.status_code == 201
    mid = made.json()["id"]
    assert client.post(f"/outbox/{mid}/approve", headers=H).status_code == 409
    client.put(f"/outbox/{mid}/attachment", params={"name": "card.png"}, content=PNG, headers=H)
    assert client.post(f"/outbox/{mid}/approve", headers=H).status_code == 200
    card = tmp_path / "card.png"
    card.write_bytes(PNG)
    assert cli.main(["--today", "2026-12-10", "write", str(cid), "--attach", str(card)]) == 0
    assert cli.main(["--today", "2026-12-10", "write", str(cid)]) != 0
    assert "empty" in capsys.readouterr().err
    capsys.readouterr()
    cli.main(["outbox"])
    assert "(just the attachment)" in capsys.readouterr().out
