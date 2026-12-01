"""Conversation patterns: who starts, reply speed, when you talk, kinds of messages and
balance, from a fake Messages database with reactions, attachments and links (never
message text), plus the plain summary and the optional Ollama wording."""

import sqlite3
import urllib.request
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from crm import api, chatdb, cli, config, db, manage, patterns

APPLE_EPOCH = datetime(2001, 1, 1, tzinfo=timezone.utc)
TODAY = date(2026, 11, 29)
TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}


class FullChatDB:
    """A chat.db with the columns that tell message kinds apart."""

    def __init__(self, path):
        self.path = path
        self.c = sqlite3.connect(path)
        self.c.executescript("""
            CREATE TABLE handle (ROWID INTEGER PRIMARY KEY, id TEXT, service TEXT);
            CREATE TABLE chat (ROWID INTEGER PRIMARY KEY, guid TEXT, chat_identifier TEXT);
            CREATE TABLE message (ROWID INTEGER PRIMARY KEY, date INTEGER, is_from_me INTEGER,
                handle_id INTEGER, text TEXT, associated_message_type INTEGER DEFAULT 0,
                is_audio_message INTEGER DEFAULT 0, item_type INTEGER DEFAULT 0,
                balloon_bundle_id TEXT, cache_has_attachments INTEGER DEFAULT 0,
                error INTEGER DEFAULT 0, is_sent INTEGER DEFAULT 1, is_delivered INTEGER DEFAULT 1);
            CREATE TABLE chat_message_join (chat_id INTEGER, message_id INTEGER);
            CREATE TABLE chat_handle_join (chat_id INTEGER, handle_id INTEGER);
            CREATE TABLE attachment (ROWID INTEGER PRIMARY KEY, mime_type TEXT, is_sticker INTEGER);
            CREATE TABLE message_attachment_join (message_id INTEGER, attachment_id INTEGER);
        """)

    def chat(self, ident, guid=None):
        return self.c.execute("INSERT INTO chat (guid, chat_identifier) VALUES (?, ?)",
                              (guid or f"iMessage;-;{ident}", ident)).lastrowid

    def handle(self, ident):
        row = self.c.execute("SELECT ROWID FROM handle WHERE id = ?", (ident,)).fetchone()
        return row[0] if row else self.c.execute(
            "INSERT INTO handle (id, service) VALUES (?, 'iMessage')", (ident,)).lastrowid

    def member(self, chat_id, ident):
        self.c.execute("INSERT INTO chat_handle_join VALUES (?, ?)", (chat_id, self.handle(ident)))

    def msg(self, chat_id, when, from_me, *, assoc=0, audio=0, item=0, bundle=None,
            mime=None, sticker=0, sender=None):
        ns = int((when.replace(tzinfo=timezone.utc) - APPLE_EPOCH).total_seconds() * 1e9)
        mid = self.c.execute(
            """INSERT INTO message (date, is_from_me, handle_id, text, associated_message_type,
               is_audio_message, item_type, balloon_bundle_id, cache_has_attachments)
               VALUES (?, ?, ?, 'secret words', ?, ?, ?, ?, ?)""",
            (ns, int(from_me), self.handle(sender) if sender else None, assoc, audio, item,
             bundle, int(mime is not None))).lastrowid
        self.c.execute("INSERT INTO chat_message_join VALUES (?, ?)", (chat_id, mid))
        if mime:
            aid = self.c.execute("INSERT INTO attachment (mime_type, is_sticker) VALUES (?, ?)",
                                 (mime, sticker)).lastrowid
            self.c.execute("INSERT INTO message_attachment_join VALUES (?, ?)", (mid, aid))
        self.c.commit()


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.setenv("TZ", "UTC")
    monkeypatch.delenv("CRM_OLLAMA_MODEL", raising=False)
    fake = FullChatDB(tmp_path / "chat.db")
    monkeypatch.setenv("CRM_CHAT_DB", str(fake.path))
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn, fake
    conn.close()


def at(day, hour, minute=0):
    return datetime(2026, 11, day, hour, minute)


def _bo(conn, fake):
    """Bo: you start 3 of 4 conversations; Bo replies in ~10 min, you in ~60."""
    bo = manage.add_contact(conn, "Bo Chen", "+12065550102")
    c = fake.chat("+12065550102")
    for day in (2, 9, 16):                       # Mondays: you start, Bo replies in 10 min
        fake.msg(c, at(day, 19), True)
        fake.msg(c, at(day, 19, 10), False)
        fake.msg(c, at(day, 20, 10), True)       # you reply an hour later
    fake.msg(c, at(21, 14), False, mime="image/jpeg")   # Saturday: Bo starts with a photo
    fake.msg(c, at(21, 14, 1), True, assoc=2000)        # your ❤️ (not a reply)
    fake.msg(c, at(21, 14, 5), True, bundle="com.apple.messages.URLBalloonProvider")
    fake.msg(c, at(21, 15), False, audio=1)
    fake.msg(c, at(21, 15, 1), False, assoc=3000)       # a reaction taken back: ignored
    fake.msg(c, at(21, 15, 2), True, item=1)            # system event: ignored
    fake.msg(c, at(22, 9), True, mime="image/png", sticker=1)  # next morning, 18 h later
    return bo


# ---------- kinds ----------

def test_message_kinds():
    k = lambda **r: chatdb.message_kind({"item_type": 0, "associated_message_type": 0,  # noqa: E731
                                         "is_audio_message": 0, "attachment": None,
                                         "balloon_bundle_id": None, **r})
    assert k() == "text"
    assert k(associated_message_type=2001) == "reaction"
    assert k(associated_message_type=3001) is None
    assert k(item_type=2) is None
    assert k(is_audio_message=1) == "voice"
    assert k(attachment="image/heic|0") == "photo"
    assert k(attachment="image/png|1") == "sticker"
    assert k(attachment="video/quicktime|0") == "video"
    assert k(attachment="application/pdf|0") == "file"
    assert k(balloon_bundle_id="com.apple.messages.URLBalloonProvider") == "link"
    assert k(balloon_bundle_id="com.apple.messages.MSMessageExtensionBalloonPlugin:x") == "app"


def test_never_selects_message_text(env):
    settings, conn, fake = env
    sql = chatdb._pattern_sql(sqlite3.connect(fake.path)).lower()
    assert " text" not in sql.replace("is_audio_message", "") and "attributedbody" not in sql


# ---------- computing ----------

def test_sync_patterns_for_a_person(env):
    settings, conn, fake = env
    bo = _bo(conn, fake)
    assert chatdb.sync_patterns(conn, settings, TODAY) == 1
    p = patterns.load(conn, bo)
    assert p["starts"] == {"you": 4, "them": 1}          # 3 Mondays + the next-morning sticker
    assert p["reply_minutes"] == {"you": 60.0, "them": 10.0}
    assert (p["sent"], p["received"]) == (9, 5)   # 6 + link + reaction + sticker; photo + voice + 3
    assert p["kinds"]["photo"] == {"sent": 0, "received": 1}
    assert p["kinds"]["reaction"] == {"sent": 1, "received": 0}
    assert (p["kinds"]["link"]["sent"], p["kinds"]["voice"]["received"], p["kinds"]["sticker"]["sent"]) == (1, 1, 1)
    assert p["weekdays"][0] == 9 and p["weekdays"][5] == 3 and p["weekdays"][6] == 1  # reactions not timed
    assert p["hours"][19] == 6 and p["hours"][9] == 1
    assert patterns.start_share(p) == 80


def test_group_chats_have_no_reply_speed(env):
    settings, conn, fake = env
    g = manage.add_contact(conn, "Book club", "any;+;chat9", kind="group")
    c = fake.chat("chat9", guid="iMessage;+;chat9")
    fake.msg(c, at(5, 18), False)
    fake.msg(c, at(5, 18, 2), True)
    chatdb.sync_patterns(conn, settings, TODAY)
    p = patterns.load(conn, g)
    assert p["group"] and p["reply_minutes"] == {"you": None, "them": None}
    assert p["starts"] == {"you": 0, "them": 1}


def test_counts_every_handle_and_skips_old_messages(env):
    settings, conn, fake = env
    sam = manage.add_contact(conn, "Sam", "+12065550101", other_handles=["sam@example.com"])
    fake.msg(fake.chat("+12065550101"), at(3, 12), True)
    fake.msg(fake.chat("sam@example.com"), at(3, 13), False)
    fake.msg(fake.chat("+12065550101"), datetime(2025, 1, 1, 12), True)   # older than a year
    chatdb.sync_patterns(conn, settings, TODAY)
    p = patterns.load(conn, sam)
    assert (p["sent"], p["received"]) == (1, 1)


def test_works_with_an_older_messages_database(env, tmp_path):
    """Older macOS lacks some columns and the attachment tables: everything is text."""
    settings, conn, _ = env
    old = sqlite3.connect(tmp_path / "old.db")
    old.executescript("""
        CREATE TABLE handle (ROWID INTEGER PRIMARY KEY, id TEXT, service TEXT);
        CREATE TABLE chat (ROWID INTEGER PRIMARY KEY, guid TEXT, chat_identifier TEXT);
        CREATE TABLE message (ROWID INTEGER PRIMARY KEY, date INTEGER, is_from_me INTEGER,
                              handle_id INTEGER, text TEXT);
        CREATE TABLE chat_message_join (chat_id INTEGER, message_id INTEGER);
        INSERT INTO chat VALUES (1, 'iMessage;-;+12065550102', '+12065550102');
        INSERT INTO message VALUES (1, 817300000000000000, 1, NULL, 'hi');
        INSERT INTO chat_message_join VALUES (1, 1);
    """)
    old.commit()
    bo = manage.add_contact(conn, "Bo", "+12065550102")
    chatdb.sync_patterns(conn, replace(settings, chat_db=tmp_path / "old.db"), TODAY)
    assert patterns.load(conn, bo)["kinds"]["text"]["sent"] == 1


# ---------- describing ----------

def test_describe(env):
    settings, conn, fake = env
    bo = _bo(conn, fake)
    chatdb.sync_patterns(conn, settings, TODAY)
    text = patterns.describe("Bo", patterns.load(conn, bo))
    assert text.startswith("You start most conversations with Bo (80%, 4 of 5).")
    assert "Bo usually replies in about 10 min; you in about an hour." in text
    assert "Mostly evenings, 31% at weekends." in text   # 4 of 13
    assert "Mostly texts and" in text
    assert "You send 1.8× as many messages as you get." in text


@pytest.mark.parametrize("starts,line", [
    ({"you": 1, "them": 1}, "Too few conversations to say who usually starts (2)."),
    ({"you": 2, "them": 8}, "Bo starts most conversations (80%, 8 of 10)."),
    ({"you": 5, "them": 5}, "You and Bo start conversations about equally (50% you)."),
])
def test_describe_who_starts(starts, line):
    p = patterns.compute([])
    p.update(sent=3, received=3, starts=starts)
    assert patterns.describe("Bo", p).startswith(line)


def test_describe_nothing_and_durations():
    assert patterns.describe("Bo", None) == "No messages with Bo in the last year."
    assert patterns.duration(0.5) == "under a minute"
    assert patterns.duration(90) == "about 2 h"
    assert patterns.duration(60 * 30) == "about 1 day(s)"
    assert patterns.duration(None) == "–"


def test_ollama_summary_only_locally_and_only_numbers(env, monkeypatch):
    settings, conn, fake = env
    bo = _bo(conn, fake)
    chatdb.sync_patterns(conn, settings, TODAY)
    p = patterns.load(conn, bo)
    assert patterns.describe_with_llm("Bo", p, settings) is None            # off by default
    cloud = replace(settings, ollama_model="gpt-oss:120b-cloud")
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: pytest.fail("called"))
    assert patterns.describe_with_llm("Bo", p, cloud) is None               # refused
    sent = {}

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"response": "You usually reach out to Bo first."}'

    def fake_urlopen(req, timeout):
        sent["body"] = req.data.decode()
        return Resp()
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    local = replace(settings, ollama_model="llama3.2:3b")
    assert patterns.describe_with_llm("Bo", p, local) == "You usually reach out to Bo first."
    assert "secret words" not in sent["body"] and "Bo" in sent["body"]


# ---------- CLI and API ----------

def test_cli_patterns_and_report_column(env, capsys):
    settings, conn, fake = env
    bo = _bo(conn, fake)
    assert cli.main(["patterns", str(bo)]) == 0
    assert "Nothing yet: run crm sync-stats" in capsys.readouterr().out
    assert cli.main(["--today", "2026-11-29", "sync-stats"]) == 0
    assert "Conversation patterns: 1 contact(s)" in capsys.readouterr().out
    cli.main(["patterns", str(bo)])
    out = capsys.readouterr().out
    assert "You start most conversations with Bo" in out
    assert "Started by:   you 4, Bo 1" in out and "Replies:      Bo about 10 min, you about an hour" in out
    assert "photo 0/1" in out and "reaction 1/0" in out
    cli.main(["patterns", str(bo), "--ai"])
    assert "No summary from Ollama" in capsys.readouterr().out
    cli.main(["--today", "2026-11-29", "report", "--months", "1"])
    assert "80%" in capsys.readouterr().out


def _book_club(conn, fake):
    """Book club with Ana (a contact) and +12065550177 (not one), who's in it now, and
    +12065550188, who posted then left. Ana also texts you one-to-one."""
    ana = manage.add_contact(conn, "Ana Silva", "+12065550111")
    g = manage.add_contact(conn, "Book club", "any;+;chat9", kind="group")
    c = fake.chat("chat9", guid="iMessage;+;chat9")
    fake.member(c, "+12065550111")
    fake.member(c, "+12065550177")
    for day in (2, 4, 6):                                  # Ana starts 3
        fake.msg(c, at(day, 18), False, sender="+12065550111")
        fake.msg(c, at(day, 18, 5), False, sender="+12065550177")
    fake.msg(c, at(8, 9), True)                            # you start 1
    fake.msg(c, at(8, 9, 1), False, sender="+12065550111", assoc=2000)  # Ana's ❤️: counted, not a start
    fake.msg(c, at(10, 9), False, sender="+12065550188")   # someone who left starts 1
    dm = fake.chat("+12065550111")
    for day in (3, 5):
        fake.msg(dm, at(day, 12), False, sender="+12065550111")
        fake.msg(dm, at(day, 12, 1), True)
    return ana, g


def test_group_members_starts_and_messages(env):
    settings, conn, fake = env
    ana, g = _book_club(conn, fake)
    chatdb.sync_patterns(conn, settings, TODAY)
    p = patterns.load(conn, g)
    assert p["starts"] == {"you": 1, "them": 4} and (p["sent"], p["received"]) == (1, 8)
    rows = patterns.member_rows(conn, p)
    assert [(m["handle"], m["starts"], m["messages"], m["current"]) for m in rows] == [
        ("+12065550111", 3, 4, True), ("+12065550188", 1, 1, False), ("+12065550177", 0, 3, True)]
    assert rows[0]["contact"] == {"id": ana, "name": "Ana Silva"} and rows[1]["contact"] is None
    assert "Of the others, Ana Silva starts most often (3 of 5)." in patterns.describe("everyone", p, rows)
    assert "Ana" not in patterns.describe("everyone", p)   # what Ollama would get: no member names


def test_group_and_one_to_one_numbers_stay_apart(env):
    settings, conn, fake = env
    ana, g = _book_club(conn, fake)
    chatdb.sync_patterns(conn, settings, TODAY)
    mine = patterns.load(conn, ana)
    assert (mine["sent"], mine["received"], mine["starts"]) == (2, 2, {"you": 0, "them": 2})
    assert "members" not in mine
    assert patterns.load(conn, g)["received"] == 8          # the one-to-one 2 aren't in it


def test_members_in_cli_and_api(env, capsys):
    settings, conn, fake = env
    ana, g = _book_club(conn, fake)
    chatdb.sync_patterns(conn, settings, TODAY)
    cli.main(["patterns", str(g)])
    out = capsys.readouterr().out
    assert "Members (2 besides you):" in out
    assert f"Ana Silva        3    60%         4  #{ana}" in out
    assert "+12065550188     1    20%         1  (left)" in out
    assert "Overall          5                9" in out
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    r = client.get(f"/contacts/{g}/patterns", headers=H).json()
    assert r["members"][0]["contact"]["name"] == "Ana Silva"
    assert client.get(f"/contacts/{ana}/patterns", headers=H).json()["members"] == []


def test_api_patterns(env):
    settings, conn, fake = env
    bo = _bo(conn, fake)
    chatdb.sync_patterns(conn, settings, TODAY)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get(f"/contacts/{bo}/patterns").status_code == 401
    r = client.get(f"/contacts/{bo}/patterns", headers=H).json()
    assert (r["you_start"], r["busiest_period"], r["ai_summary"]) == (80, "evening", None)
    assert r["summary"].startswith("You start most conversations with Bo")
    assert r["patterns"]["reply_minutes"]["them"] == 10.0
    assert client.get("/report", params={"months": 1, "today": "2026-11-29"},
                      headers=H).json()["people"][0]["you_start"] == 80
    assert client.get("/status", headers=H).json()["llm"] is False
