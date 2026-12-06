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
    ("Carmen: approved #4", None),
    ("due", [("due", [])]),
    ("Drafts?", [("drafts", [])]),
    ("y 4\nreminders", [("approve", ["4"]), ("reminders", [])]),
    ("Reminders:\n- Sam: call (reminder 4)", None),           # a digest heading, not a request
    ("y 4\nReach out:", [("approve", ["4"]), ("?", ["Reach out:"])]),
    ("y 4\nDue:", [("approve", ["4"]), ("?", ["Due:"])]),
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


def test_a_second_copy_of_a_reply_is_not_acted_on_again(env):
    """Messages to yourself can be stored twice (sent and received, different guids)."""
    settings, conn, fake, _ = env
    sam, *_, sent = _setup(conn)
    me = fake.chat(ME)
    t = sent + timedelta(minutes=1)
    fake.say(me, "note Sam: loves hiking", t)
    assert replies.check(conn, settings, today=TODAY, now=t) == ["noted for Sam: loves hiking"]
    fake.say(me, "note Sam: loves hiking", t)            # the copy, synced in later
    assert replies.check(conn, settings, today=TODAY, now=t + timedelta(days=1)) == []
    assert conn.execute("SELECT COUNT(*) FROM contact_notes WHERE contact_id = ?", (sam,)).fetchone()[0] == 1
    fake.say(me, "note Sam: loves hiking", t + timedelta(minutes=1))   # said again: acted on
    assert replies.check(conn, settings, today=TODAY, now=t) == ["noted for Sam: loves hiking"]


def test_a_pasted_digest_is_not_read_as_commands(env):
    settings, conn, fake, _ = env
    *_, sent = _setup(conn)
    old_digest = ("Reminders:\n- Ebube: Ask about the role (yesterday) (reminder 4)\n"
                  "Reply done 3 when it's done.\n\nReach out:\n- Bunmi (#31): 332 days")
    fake.say(fake.chat(ME), old_digest, sent + timedelta(minutes=1))
    assert replies.check(conn, settings, today=TODAY, now=sent + timedelta(minutes=1)) == []


def test_list_requests_answered_only_while_fresh(env):
    settings, conn, fake, _ = env
    sam, *_, sent = _setup(conn)
    me = fake.chat(ME)
    t = sent + timedelta(minutes=1)
    fake.say(me, "help\nnote Sam: moved", t)
    [result] = replies.check(conn, settings, today=TODAY, now=t + timedelta(hours=10))
    assert result == ("“help” was asked a while ago: text help again for an up-to-date list; "
                      "noted for Sam: moved")     # the rest of the reply still counts
    fake.say(me, "help", t + timedelta(minutes=1))
    [fresh] = replies.check(conn, settings, today=TODAY, now=t + timedelta(minutes=2))
    assert fresh.startswith("Commands (one per line")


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
    assert texts == [(ME, f"Carmen: approved #{a} Sam (Birthday)")]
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
    assert digest.startswith("📬 Carmen · Tue, Dec 1")
    assert "y # to approve · edit # <text> to change · skip # to skip" in digest
    [row] = conn.execute("SELECT drafts FROM digests").fetchall()
    [oid] = [int(k) for k in __import__("json").loads(row[0])]
    fake.say(fake.chat(ME), f"y {oid}", datetime.now(UTC) + timedelta(seconds=1))
    cli.main(["--today", "2026-12-01", "run-daily"])
    assert f"✅ From your replies\n• approved #{oid} Sam Rivera (Birthday)" in texts[-1]
    assert _status(conn, oid) == "approved"


# ---------- replies that carry text: edit, note, remind ----------

@pytest.mark.parametrize("text,parsed", [
    ("edit 4 Happy birthday, Maya!! 🎉", [("edit", ["4 Happy birthday, Maya!! 🎉"])]),
    ("Edit #4: Hi; see you soon", [("edit", ["#4: Hi; see you soon"])]),       # ; kept in the text
    ("note Maya: started a new job, loves it", [("note", ["Maya: started a new job, loves it"])]),
    ("remind Maya: 2w ask about the job", [("remind", ["Maya: 2w ask about the job"])]),
    ("y 4\nnote 7 met for coffee", [("approve", ["4"]), ("note", ["7 met for coffee"])]),
    ("edit", [("?", ["edit"])]),
])
def test_parse_keeps_the_text_whole(text, parsed):
    assert replies.parse(text) == parsed


def test_edit_then_approve_by_reply(env):
    settings, conn, fake, _ = env
    sam, bo, a, b, c, sent = _setup(conn)
    me = fake.chat(ME)
    t1 = sent + timedelta(minutes=1)
    fake.say(me, f"edit {a} Happy birthday Sam!! 🎂 Drinks on me", t1)
    [result] = replies.check(conn, settings, today=TODAY, now=t1)
    assert result == f"edited #{a} Sam: “Happy birthday Sam!! 🎂 Drinks on me”. Reply y {a} to approve it"
    row = conn.execute("SELECT body, status FROM outbox WHERE id = ?", (a,)).fetchone()
    assert (row["body"], row["status"]) == ("Happy birthday Sam!! 🎂 Drinks on me", "draft")
    # the new text counts as shown, so a later "y" approves exactly it
    t2 = t1 + timedelta(minutes=5)
    fake.say(me, f"y {a}", t2)
    assert replies.check(conn, settings, today=TODAY, now=t2) == [f"approved #{a} Sam (Birthday)"]
    assert _status(conn, a) == "approved"


def test_editing_an_approved_draft_needs_approving_again(env):
    settings, conn, fake, _ = env
    sam, bo, a, b, c, sent = _setup(conn)
    conn.execute("UPDATE outbox SET status = 'approved' WHERE id = ?", (a,))
    conn.execute("UPDATE outbox SET status = 'sent' WHERE id = ?", (b,))
    conn.commit()
    out = replies._run(conn, "edit", [f"{a} New text"], [], TODAY, ME)
    assert "Reply y" in out[0] and _status(conn, a) == "draft"
    assert replies._run(conn, "edit", [f"{b} Too late"], [], TODAY, ME) == [f"#{b} is sent: it can't be edited"]
    assert replies._run(conn, "edit", ["999 Hi"], [], TODAY, ME) == ["no draft #999"]
    assert "draft number" in replies._run(conn, "edit", ["hello there"], [], TODAY, ME)[0]


def test_notes_by_name_nickname_or_number(env):
    _, conn, _, _ = env
    maya = manage.add_contact(conn, "Maya Chen", "+12065550111", nickname="May")
    jo = manage.add_contact(conn, "Jordan Lee", "+12065550112")
    manage.add_contact(conn, "Jordan Okafor", "+12065550113")
    assert replies._run(conn, "note", ["Maya: started a new job"], [], TODAY) == [
        "noted for Maya Chen: started a new job"]
    assert replies._run(conn, "note", ["may: loves climbing"], [], TODAY) == ["noted for Maya Chen: loves climbing"]
    assert replies._run(conn, "note", [f"{jo} moved to Austin"], [], TODAY) == ["noted for Jordan Lee: moved to Austin"]
    out = replies._run(conn, "note", ["Jordan: hi"], [], TODAY)[0]
    assert out.startswith("note: more than one Jordan: use the number (#") and "Jordan Okafor" in out
    assert replies._run(conn, "note", ["Zed: hi"], [], TODAY) == ["note: no contact called Zed"]
    assert "a name and a colon" in replies._run(conn, "note", ["Maya started"], [], TODAY)[0]
    bodies = [r[0] for r in conn.execute("SELECT body FROM contact_notes WHERE contact_id = ? ORDER BY id", (maya,))]
    assert bodies == ["started a new job", "loves climbing"]


def test_reminders_with_all_the_ways_of_saying_when(env):
    _, conn, _, _ = env
    maya = manage.add_contact(conn, "Maya Chen", "+12065550111")
    today = date(2026, 12, 3)                     # a Thursday
    cases = {
        "2w ask about the job": date(2026, 12, 17), "3d call": date(2026, 12, 6),
        "tomorrow ring her": date(2026, 12, 4), "fri drinks": date(2026, 12, 4),
        "thursday next week": date(2026, 12, 10), "jan 15 visa": date(2027, 1, 15),
        "12/20 party": date(2026, 12, 20), "2027-02-01 lease": date(2027, 2, 1),
        "today now": date(2026, 12, 3),
    }
    for text, want in cases.items():
        out = replies._run(conn, "remind", [f"Maya: {text}"], [], today)[0]
        assert out.startswith(f"reminder for Maya Chen on {want:%a %b} {want.day}:"), (text, out)
    assert len(reminders.list_reminders(conn, today, contact_id=maya)) == len(cases)
    assert "when is “someday”" in replies._run(conn, "remind", ["Maya: someday ask"], [], today)[0]
    assert "needs some text" in replies._run(conn, "remind", ["Maya: 2w"], [], today)[0]


def test_help_line_mentions_them():
    line = replies.help_line(True)
    assert "edit 4" in line and "note Maya" in line and "remind Maya" in line
