"""Photos on messages: kept encrypted in media.db, sent before the text by putting them
where Messages can read them (~/Pictures/Carmen), and only counted as sent once Messages'
database shows they went. A photo that fails sends nothing; a photo that went but whose
text failed makes a retry send only the text; nothing is ever sent twice."""

import os
import sqlite3
import struct
import zlib
from dataclasses import replace
from datetime import UTC, date, datetime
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

    def send_file(handle, path, *, dry_run, service="imessage"):
        assert Path(path).parent == media.stage_dir() and Path(path).read_bytes()
        calls.append(("photo", handle, Path(path).name))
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
        service.attach_photo(conn, settings, mid, photo, "card.png")
    if status != "draft":
        service.set_status(conn, mid, status)
    return mid


def _row(conn, mid):
    return conn.execute("SELECT * FROM outbox WHERE id = ?", (mid,)).fetchone()


# ---------- the photo itself ----------

@pytest.mark.parametrize("data,mime", [
    (PNG, "image/png"), (JPEG, "image/jpeg"), (b"GIF89a" + b"\0" * 20, "image/gif"),
    (b"\0\0\0\x18ftypheic" + b"\0" * 20, "image/heic"), (b"%PDF-1.4", None), (b"hello", None),
])
def test_photos_are_known_by_their_bytes(data, mime):
    assert media.sniff(data) == mime


def test_what_cant_be_used(env):
    settings, _ = env
    for bad, why in ((b"", "empty"), (b"%PDF-1.4 ...", "JPEG, PNG, GIF or HEIC"),
                     (b"\xff\xd8\xff" + b"\0" * media.MAX_BYTES, "the most is 20 MB")):
        with pytest.raises(UserError, match=why):
            media.add(settings, bad)


def test_kept_in_its_own_database_owner_only(env):
    settings, conn = env
    pid = media.add(settings, PNG, "/Users/someone/Desktop/card.png")
    assert media.get(settings, pid) == ("image/png", PNG)
    assert media.info(settings, pid) == {"mime": "image/png", "name": "card.png", "bytes": len(PNG)}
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
    service.attach_photo(conn, settings, mid, JPEG)             # replacing: back to draft, old one gone
    row = _row(conn, mid)
    assert row["status"] == "draft" and row["photo_id"] != first and media.get(settings, first) is None
    assert service.remove_photo(conn, settings, mid) is True
    assert _row(conn, mid)["photo_id"] is None and media.get(settings, row["photo_id"]) is None
    assert service.remove_photo(conn, settings, mid) is False


def test_where_photos_cant_go(env):
    settings, conn = env
    group = manage.add_contact(conn, "Book club", "iMessage;+;chat123", kind="group")
    g = service.write_message(conn, group, "Hi all", TODAY, TODAY)
    with pytest.raises(UserError, match="group chats"):
        service.attach_photo(conn, settings, g, PNG)
    wa = _message(conn, settings, photo=None, handle="+12065550102")
    manage.edit_contact(conn, _row(conn, wa)["contact_id"], send_via="whatsapp")
    with pytest.raises(UserError, match="WhatsApp"):
        service.attach_photo(conn, settings, wa, PNG)
    done = _message(conn, settings, photo=None, handle="+12065550103", status="skipped")
    with pytest.raises(UserError, match="already been sent or skipped"):
        service.attach_photo(conn, settings, done, PNG)
    with pytest.raises(UserError, match="No message #999"):
        service.attach_photo(conn, settings, 999, PNG)


# ---------- sending ----------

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
    assert "photo didn't send (Messages error 25)" in row["error"] and "text wasn't sent" in row["error"]
    assert list(media.stage_dir().iterdir()) == []
    state["photo"] = "sent"
    service.set_status(conn, mid, "approved")
    assert service.send_due(conn, settings, TODAY, NOW).sent == 1
    assert [c[0] for c in calls] == ["photo", "photo", "text"]
    assert calls[0][2] != calls[1][2]                           # each attempt has its own name


def test_photo_went_but_text_failed_a_retry_sends_only_the_text(live):
    settings, conn, _, calls, state = live
    mid = _message(conn, settings)
    state["text"] = "Messages is closed"
    assert service.send_due(conn, settings, TODAY, NOW).failed == 1
    assert _row(conn, mid)["photo_sent_at"] and _row(conn, mid)["status"] == "failed"
    with pytest.raises(UserError, match="photo has already gone"):
        service.remove_photo(conn, settings, mid)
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
    fake.message("+12065550101", name=row["photo_name"])        # now it shows as sent
    assert chatdb.verify_outbox(conn, settings)["photo_sent"] == 1
    assert (_row(conn, mid)["status"], bool(_row(conn, mid)["photo_sent_at"])) == ("approved", True)
    assert service.send_due(conn, settings, TODAY, NOW).sent == 1
    assert [c[0] for c in calls] == ["photo", "text"]           # only the text this time


def test_verify_a_photo_that_failed_later(live):
    settings, conn, fake, _, state = live
    mid = _message(conn, settings)
    state["photo"] = None
    service.send_due(conn, settings, TODAY, NOW)
    fake.message("+12065550101", name=_row(conn, mid)["photo_name"], error=25, sent=0, state=6)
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
    assert "(photo for #" in capsys.readouterr().out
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
    os.utime(old, (0, 0))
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
    assert client.put(f"/outbox/{mid}/photo", content=PNG).status_code == 401
    r = client.put(f"/outbox/{mid}/photo", params={"name": "card.png"}, content=PNG,
                   headers={**H, "Content-Type": "image/png"})
    assert r.json() == {"ok": True, "mime": "image/png", "name": "card.png", "bytes": len(PNG)}
    [row] = client.get("/outbox", headers=H).json()
    assert (row["photo"], row["photo_sent"], row["status"]) == (True, False, "draft")
    assert "photo_id" not in row and "photo_name" not in row
    got = client.get(f"/outbox/{mid}/photo", headers=H)
    assert got.content == PNG and got.headers["content-type"] == "image/png"
    assert "no-store" in got.headers["cache-control"]
    assert client.put(f"/outbox/{mid}/photo", content=b"%PDF", headers=H).status_code == 400
    assert client.delete(f"/outbox/{mid}/photo", headers=H).json() == {"removed": True}
    assert client.get(f"/outbox/{mid}/photo", headers=H).status_code == 404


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
    assert cli.main(["photo", str(mid), "--remove"]) == 0
    assert "photo removed" in capsys.readouterr().out
    assert cli.main(["photo", str(mid), str(card)]) == 0
    assert "photo added" in capsys.readouterr().out
    bad = tmp_path / "notes.txt"
    bad.write_text("hello")
    before = conn.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]
    assert cli.main(["--today", "2026-12-10", "write", str(cid), "Hi", "--photo", str(bad)]) != 0
    assert "JPEG, PNG, GIF or HEIC" in capsys.readouterr().err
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
