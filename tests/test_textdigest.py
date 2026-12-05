"""The texted digest (spaced out, your date format, the reply commands once at the bottom)
and the lists you can ask for by reply: drafts, reminders, due, help."""

from datetime import UTC, date, datetime

import pytest

from crm import config, db, manage, prefs, reminders, replies, service, textdigest

TODAY = date(2026, 12, 4)
ME = "+19995550000"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


@pytest.mark.parametrize("fmt,this_year,next_year", [
    ("mdy_text", "Sun, Dec 6", "Fri, Jan 1, 2027"),
    ("dmy_text", "Sun, 6 Dec", "Fri, 1 Jan 2027"),
    ("iso", "Sun 2026-12-06", "Fri 2027-01-01"),
    ("mdy", "Sun 12/06", "Fri 01/01/2027"),
    ("dmy", "Sun 06/12", "Fri 01/01/2027"),
])
def test_dates_follow_your_setting(env, fmt, this_year, next_year):
    _, conn = env
    prefs.save(conn, {"date_format": fmt})
    day = textdigest.day_formatter(conn)
    assert day("2026-12-06", TODAY) == this_year and day(date(2027, 1, 1), TODAY) == next_year


def _draft(conn, name, handle, send_on="2026-12-06", body="Happy birthday!", label="Birthday"):
    cid = manage.add_contact(conn, name, handle)
    return conn.execute("INSERT INTO outbox (contact_id, send_on, body, status, label) VALUES (?, ?, ?, 'draft', ?)",
                        (cid, send_on, body, label)).lastrowid, cid


def test_the_digest_is_spaced_out_with_one_footer(env):
    _, conn = env
    a, maya = _draft(conn, "Maya Chen", "+12065550111")
    b, _ = _draft(conn, "Jordan Lee", "+12065550112", body="Merry Christmas!", label="Christmas")
    reminders.add(conn, maya, "ask about the job", TODAY, TODAY)
    text = textdigest.compose(conn, TODAY, [a, b], warnings=["Some messages failed"])
    blocks = text.split("\n\n")
    assert blocks[0] == "📬 Daily digest · Fri, Dec 4"
    assert blocks[1] == "✏️ New drafts to review (2)"
    assert blocks[2] == f"#{a} Maya Chen · Birthday · Sun, Dec 6\n“Happy birthday!”"
    assert f"#{b} Jordan Lee · Christmas · Sun, Dec 6\n“Merry Christmas!”" in blocks
    assert any(b.startswith("⏰ Reminders\n• Maya Chen: ask about the job (today)") for b in blocks)
    assert any(b.startswith("⚠️ Needs a look\n• Some messages failed") for b in blocks)
    foot = blocks[-1]
    assert foot.startswith("Reply in this chat:") and "y # to approve" in foot and "done # when" in foot
    assert "sent # once" not in foot and "archive #" not in foot          # only what's in this digest
    assert "For lists, text: drafts · reminders · due · help" in foot
    assert text.count("Reply") == 1                                         # the hints once, not per section


def test_the_app_never_reads_its_own_texts_as_commands(env):
    _, conn = env
    a, _ = _draft(conn, "Maya Chen", "+12065550111")
    assert replies.parse(textdigest.compose(conn, TODAY, [a])) is None
    text, _ = textdigest.list_reply(conn, "drafts", TODAY)
    assert replies.parse(replies.confirmation([text])) is None


def test_nothing_to_say_is_empty(env):
    _, conn = env
    assert textdigest.compose(conn, TODAY, []) == ""


@pytest.mark.parametrize("text,parsed", [
    ("drafts", [("drafts", [])]), ("Drafts?", [("drafts", [])]), ("help", [("help", [])]),
    ("reminders", [("reminders", [])]), ("due", [("due", [])]),
    ("due tomorrow", [("?", ["due tomorrow"])]),                  # a list word with more is not a list
    ("y 4\ndrafts", [("approve", ["4"]), ("drafts", [])]),
])
def test_parse_list_words(text, parsed):
    assert replies.parse(text) == parsed


def test_drafts_list_then_approve_by_reply(env):
    _, conn = env
    a, _ = _draft(conn, "Maya Chen", "+12065550111")
    [out] = replies._run(conn, "drafts", [], [], TODAY, ME)
    assert out.startswith("✏️ Drafts waiting (1)") and f"#{a} Maya Chen" in out and "y # to approve" in out
    digests = replies.recent_digests(conn, datetime.now(UTC))
    assert replies._run(conn, "approve", [str(a)], digests, TODAY) == [f"approved #{a} Maya Chen (Birthday)"]
    assert service.get_message(conn, a)["status"] == "approved"
    assert replies._run(conn, "drafts", [], [], TODAY, ME) == ["no drafts waiting"]


def test_other_lists(env):
    _, conn = env
    maya = manage.add_contact(conn, "Maya Chen", "+12065550111")
    assert replies._run(conn, "reminders", [], [], TODAY) == ["no open reminders"]
    assert replies._run(conn, "due", [], [], TODAY) == ["nobody's due a message"]
    reminders.add(conn, maya, "ask about the job", TODAY, TODAY)
    reminders.add(conn, maya, "send photos", date(2026, 12, 20), TODAY)
    [out] = replies._run(conn, "reminders", [], [], TODAY)
    assert out.startswith("⏰ Reminders (2)") and "send photos (in 16 days)" in out and "done #" in out
    [helped] = replies._run(conn, "help", [], [], TODAY)
    assert "edit 4 <new text>" in helped and "Lists: drafts · reminders · due" in helped


def test_due_and_reminders_list_everyone(env):
    _, conn = env
    for i in range(14):
        cid = manage.add_contact(conn, f"Person {i:02d}", f"+1206555{1000 + i:04d}")
        conn.execute("INSERT INTO contact_stats (contact_id, last_sent_at) VALUES (?, '2026-01-01 10:00:00')", (cid,))
        reminders.set_contact_every(conn, cid, 30)
        reminders.add(conn, cid, f"thing {i}", TODAY, TODAY)
    conn.commit()
    [due] = replies._run(conn, "due", [], [], TODAY)
    assert due.startswith("👋 Reach out (14)") and due.count("• ") == 14 and "more" not in due
    assert "latest note" not in due
    [rem] = replies._run(conn, "reminders", [], [], TODAY)
    assert rem.count("• ") == 14 and "more" not in rem
    # the digest itself still keeps it short
    text = textdigest.compose(conn, TODAY, [])
    assert "…and 8 more: text “due”" in text and "…and 4 more: text “reminders”" in text
