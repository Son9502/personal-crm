"""Approving by replying to the digest text: reading only your chat with yourself, only
after a recent digest, only commands, each reply once, and only drafts a digest showed
you with unchanged text."""

import sqlite3
from datetime import UTC, date, datetime, timedelta

import pytest

from crm import chatdb, cli, config, db, manage, notes, reminders, replies, sender

APPLE_EPOCH = datetime(2001, 1, 1, tzinfo=UTC)
ME = "+19995550000"
TODAY = date(2026, 12, 1)


def _blob(text: str) -> bytes:
    """A minimal attributedBody the way newer macOS stores text."""
    raw = text.encode()
    size = bytes([len(raw)]) if len(raw) < 0x80 else b"\x81" + len(raw).to_bytes(2, "little")
    head = (b"\x04\x0bstreamtyped\x81\xe8\x03\x84\x01@\x84\x84\x84\x12NSAttributedString\x00"
            b"\x84\x84\x08NSObject\x00\x85\x92\x84\x84\x84\x08NSString\x01\x94\x84\x01+")
    return head + size + raw + b"\x86\x84"


class FakeMessages:
    def __init__(self, path):
        self.c = sqlite3.connect(path)
        self.c.executescript("""
            CREATE TABLE handle (ROWID INTEGER PRIMARY KEY, id TEXT, service TEXT);
            CREATE TABLE chat (ROWID INTEGER PRIMARY KEY, guid TEXT, chat_identifier TEXT);
            CREATE TABLE message (ROWID INTEGER PRIMARY KEY, guid TEXT, date INTEGER,
                is_from_me INTEGER, handle_id INTEGER, text TEXT, attributedBody BLOB,
                associated_message_type INTEGER DEFAULT 0);
            CREATE TABLE chat_message_join (chat_id INTEGER, message_id INTEGER);
        """)
        self.n = 0

    def chat(self, ident, guid=None):
        return self.c.execute("INSERT INTO chat (guid, chat_identifier) VALUES (?, ?)",
                              (guid or f"iMessage;-;{ident}", ident)).lastrowid

    def say(self, chat_id, text, at, *, blob=False, from_me=1, assoc=0):
        self.n += 1
        ns = int((at - APPLE_EPOCH).total_seconds() * 1e9)
        mid = self.c.execute(
            "INSERT INTO message (guid, date, is_from_me, text, attributedBody, associated_message_type) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (f"G{self.n}", ns, from_me, None if blob else text, _blob(text) if blob else None, assoc)).lastrowid
        self.c.execute("INSERT INTO chat_message_join VALUES (?, ?)", (chat_id, mid))
        self.c.commit()


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.setenv("CRM_MY_HANDLE", ME)
    monkeypatch.setenv("CRM_CHAT_DB", str(tmp_path / "chat.db"))
    fake = FakeMessages(tmp_path / "chat.db")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn, fake, monkeypatch
    conn.close()


def _draft(conn, contact, body="Happy birthday!"):
    oid = conn.execute("INSERT INTO outbox (contact_id, send_on, body, status, label) "
                       "VALUES (?, '2026-12-03', ?, 'draft', 'Birthday')", (contact, body)).lastrowid
    conn.commit()
    return oid


def _setup(conn):
    sam = manage.add_contact(conn, "Sam", "+12065550101")
    bo = manage.add_contact(conn, "Bo", "+12065550102")
    a, b, c = _draft(conn, sam), _draft(conn, bo), _draft(conn, bo, "Merry Christmas!")
    replies.record_digest(conn, ME, [a, b])           # c was never in a digest
    sent = datetime.strptime(conn.execute("SELECT sent_at FROM digests").fetchone()[0],
                             "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
    return sam, bo, a, b, c, sent


def _status(conn, oid):
    return conn.execute("SELECT status FROM outbox WHERE id = ?", (oid,)).fetchone()[0]


# ---------- parsing ----------

@pytest.mark.parametrize("text,parsed", [
    ("y 4 5", [("approve", ["4", "5"])]),
    ("Yes #4, #5", [("approve", ["#4", "#5"])]),
    ("ok 4\nskip 6", [("approve", ["4"]), ("skip", ["6"])]),
    ("y all", [("approve", ["all"])]),
    ("done r3; snooze 4 2w", [("done", ["r3"]), ("snooze", ["4", "2w"])]),
    ("called 4", [("called", ["4"])]),
    ("y", [("?", ["y"])]),
    ("y 4\nthanks!", [("approve", ["4"]), ("?", ["thanks!"])]),
    ("Yes, call me later", [("approve", ["call", "me", "later"])]),
    ("Thanks, see you soon", None),
    ("New drafts to review:\n#4 Sam", None),
    ("crm: approved #4", None),
    ("", None),
])
def test_parse(text, parsed):
    assert replies.parse(text) == parsed


def test_text_from_attributed_body():
    assert chatdb.text_from_attributed_body(_blob("y 4 5")) == "y 4 5"
    long = "skip " + " ".join(str(i) for i in range(60))
    assert chatdb.text_from_attributed_body(_blob(long)) == long
    assert chatdb.text_from_attributed_body(b"nothing here") is None
    assert chatdb.text_from_attributed_body(None) is None


# ---------- reading only your own chat ----------

def test_only_your_own_chat_is_read(env):
    settings, conn, fake, _ = env
    sam, bo, a, b, c, sent = _setup(conn)
    me = fake.chat(ME)
    sam_chat = fake.chat("+12065550101")
    group = fake.chat("chat9", guid="iMessage;+;chat9")
    later = sent + timedelta(minutes=5)
    fake.say(sam_chat, f"y {a}", later, from_me=0)     # Sam can't approve
    fake.say(group, f"y {b}", later, from_me=0)        # nor a group
    assert replies.check(conn, settings, today=TODAY, now=later) == []
    assert _status(conn, a) == _status(conn, b) == "draft"
    fake.say(me, f"y {a}", later, blob=True)          # you can (text kept in attributedBody)
    assert replies.check(conn, settings, today=TODAY, now=later) == [f"approved #{a} Sam (Birthday)"]


def test_the_reply_query_only_takes_text_from_given_chats(env):
    settings, _, fake, _ = env
    sql = chatdb._reply_sql(fake.c, 1)
    assert "cmj.chat_id IN (?)" in sql and "text" in sql
    for name in ("_STATS_SQL", "_OUTGOING_SQL", "_ACTIVITY_SQL", "_CHAT_IDS_SQL"):
        q = getattr(chatdb, name).lower()
        assert "text" not in q and "attributedbody" not in q, name


def test_messages_before_the_digest_are_ignored(env):
    settings, conn, fake, _ = env
    _, _, a, _, _, sent = _setup(conn)
    fake.say(fake.chat(ME), f"y {a}", sent - timedelta(minutes=5))
    assert replies.check(conn, settings, today=TODAY, now=sent) == []
    assert _status(conn, a) == "draft"


def test_no_digest_or_no_handle_reads_nothing(env, monkeypatch):
    settings, conn, fake, mp = env
    manage.add_contact(conn, "Sam", "+12065550101")
    monkeypatch.setattr(chatdb, "self_messages", lambda *a, **k: pytest.fail("read Messages"))
    assert replies.check(conn, settings, today=TODAY) == []          # no digest yet
    mp.delenv("CRM_MY_HANDLE")
    assert replies.check(conn, config.load(), today=TODAY) == []      # no handle


def test_old_digests_dont_count(env):
    settings, conn, fake, _ = env
    _, _, a, _, _, sent = _setup(conn)
    fake.say(fake.chat(ME), f"y {a}", sent + timedelta(minutes=1))
    week_later = sent + timedelta(days=replies.DIGEST_DAYS, minutes=5)
    assert replies.check(conn, settings, today=TODAY, now=week_later) == []


# ---------- what replies do ----------

def test_approve_only_what_a_digest_showed_unchanged(env):
    settings, conn, fake, _ = env
    sam, bo, a, b, c, sent = _setup(conn)
    conn.execute("UPDATE outbox SET body = 'Edited after the digest' WHERE id = ?", (b,))
    conn.commit()
    fake.say(fake.chat(ME), f"y {a} {b} {c} 999", sent + timedelta(minutes=1))
    [result] = replies.check(conn, settings, today=TODAY, now=sent + timedelta(minutes=2))
    assert result == (f"approved #{a} Sam (Birthday); #{b} changed since the digest: approve it in "
                      f"the app; #{c} wasn't in a recent digest; #999 wasn't in a recent digest")
    assert [_status(conn, i) for i in (a, b, c)] == ["approved", "draft", "draft"]


def test_y_all_skip_done_snooze_called(env):
    settings, conn, fake, _ = env
    sam, bo, a, b, c, sent = _setup(conn)
    rid = reminders.add(conn, sam, "ask about the move", TODAY, TODAY)
    me = fake.chat(ME)
    t = sent + timedelta(minutes=1)
    fake.say(me, f"y all\nskip {c}\ndone {rid}\nsnooze {bo} 2w\ncalled {sam}\nbanana", t)
    [result] = replies.check(conn, settings, today=TODAY, now=t)
    assert result.split("; ") == [
        f"approved #{a} Sam (Birthday)", f"approved #{b} Bo (Birthday)", f"skipped #{c} Bo (Birthday)",
        f"reminder {rid} done (Sam)", "snoozed Bo until 2026-12-15", "logged a call with Sam",
        "didn't understand “banana”"]
    assert manage.get_contact(conn, bo)["snoozed_until"] == "2026-12-15"
    assert notes.timeline(conn, sam)[0]["kind"] == "call"


def test_skip_all_is_refused(env):
    settings, conn, fake, _ = env
    *_, a, b, c, sent = _setup(conn)
    fake.say(fake.chat(ME), "skip all", sent + timedelta(minutes=1))
    assert replies.check(conn, settings, today=TODAY, now=sent + timedelta(minutes=1)) == [
        "skip all isn't allowed: skip them by number"]


def test_each_reply_once_and_chat_text_not_stored(env):
    settings, conn, fake, _ = env
    *_, a, b, c, sent = _setup(conn)
    me = fake.chat(ME)
    t = sent + timedelta(minutes=1)
    fake.say(me, "Dinner at 7 with the secret friend", t)
    fake.say(me, f"y {a}", t + timedelta(seconds=5))
    assert len(replies.check(conn, settings, today=TODAY, now=t)) == 1
    assert replies.check(conn, settings, today=TODAY, now=t) == []       # nothing twice
    stored = conn.execute("SELECT command, result FROM replies ORDER BY id").fetchall()
    assert [tuple(r) for r in stored] == [("", "not a command"), (f"approve {a}", stored[1][1])]
    assert "secret" not in str([tuple(r) for r in stored])


def test_reactions_are_not_read_as_replies(env):
    settings, conn, fake, _ = env
    *_, a, b, c, sent = _setup(conn)
    fake.say(fake.chat(ME), f"y {a}", sent + timedelta(minutes=1), assoc=2000)
    assert replies.check(conn, settings, today=TODAY, now=sent + timedelta(minutes=1)) == []


# ---------- CLI and the daily run ----------

def test_cli_replies_confirms_by_text(env, capsys):
    settings, conn, fake, mp = env
    *_, a, b, c, sent = _setup(conn)
    fake.say(fake.chat(ME), f"y {a}", datetime.now(UTC) + timedelta(seconds=1))
    texts = []
    mp.setattr(sender, "send", lambda kind, handle, body, **kw: texts.append((handle, body)))
    assert cli.main(["replies"]) == 0
    assert texts == [(ME, f"crm: approved #{a} Sam (Birthday)")]
    assert "=== replies " in capsys.readouterr().out
    assert cli.main(["replies"]) == 0 and len(texts) == 1                 # quiet when nothing new
    cli.main(["replies", "--list"])
    assert f"approve {a}" in capsys.readouterr().out


def test_paused_reads_but_doesnt_text(env):
    settings, conn, fake, mp = env
    *_, a, b, c, sent = _setup(conn)
    mp.setenv("CRM_PAUSE", "1")
    fake.say(fake.chat(ME), f"y {a}", datetime.now(UTC) + timedelta(seconds=1))
    mp.setattr(sender, "send", lambda *a, **k: pytest.fail("texted while paused"))
    assert cli.main(["replies"]) == 0
    assert _status(conn, a) == "approved"


def test_run_daily_records_the_digest_and_reports_replies(env, capsys):
    settings, conn, fake, mp = env
    sam = manage.add_contact(conn, "Sam Rivera", "+12065550101")
    manage.add_occasion(conn, sam, "birthday", "12-03")
    texts = []
    mp.setattr(sender, "send", lambda kind, handle, body, **kw: texts.append(body))
    cli.main(["--today", "2026-12-01", "run-daily"])
    [digest] = texts
    assert "Reply y and the numbers to approve (y 4 5), or skip 6." in digest
    [row] = conn.execute("SELECT drafts FROM digests").fetchall()
    [oid] = [int(k) for k in __import__("json").loads(row[0])]
    fake.say(fake.chat(ME), f"y {oid}", datetime.now(UTC) + timedelta(seconds=1))
    cli.main(["--today", "2026-12-01", "run-daily"])
    assert f"From your replies: approved #{oid} Sam Rivera (Birthday)" in texts[-1]
    assert _status(conn, oid) == "approved"
