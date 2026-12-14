"""What's on today (birthdays, anniversaries, occasions, holidays) and what's happening
about each: the digest's "🎂 Today" section, the daily run, and GET /today."""

from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, family, manage, reminders, replies, sender, tags, textdigest, tidy, today

DAY = date(2026, 12, 10)
TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
ME = "+19995550000"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_MY_HANDLE", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn, monkeypatch
    conn.close()


def _occasion(conn, name, handle, kind="birthday", when="1990-12-10", label=None):
    cid = manage.add_contact(conn, name, handle)
    oid = manage.add_occasion(conn, cid, kind, when, label=label)
    return cid, oid


def _message(conn, cid, oid, status, send_on="2026-12-10"):
    mid = conn.execute("INSERT INTO outbox (contact_id, occasion_id, send_on, body, status) "
                       "VALUES (?, ?, ?, 'Happy birthday!', ?)", (cid, oid, send_on, status)).lastrowid
    conn.commit()
    return mid


def test_each_occasion_says_whats_happening(env):
    _, conn, _ = env
    ada, o1 = _occasion(conn, "Ada", "+15550000001")
    bo, o2 = _occasion(conn, "Bo", "+15550000002", "anniversary", "2020-12-10")
    cy, o3 = _occasion(conn, "Cy", "+15550000003", "custom", "12-10", label="Graduation")
    di, o4 = _occasion(conn, "Di", "+15550000004", when="12-10")
    ed, o5 = _occasion(conn, "Ed", "+15550000005", when="12-10")
    _occasion(conn, "Fay", "+15550000006", when="12-11")                 # not today
    _message(conn, ada, o1, "sent")
    _message(conn, bo, o2, "approved")
    waiting = _message(conn, cy, o3, "draft")
    _message(conn, di, o4, "skipped")
    _message(conn, ed, o5, "draft", send_on="2026-12-09")                # not today's: nothing planned
    found = {o["name"]: o for o in today.occasions(conn, DAY)}
    assert list(found) == ["Ada", "Di", "Ed", "Bo", "Cy"]     # birthdays, anniversaries, the rest
    assert [(o["plan"], o["act"]) for o in found.values()] == [
        ("sent", False), ("skipped", True), ("none", True), ("sending", False), ("waiting", True)]
    assert found["Ada"]["detail"] == "turns 36" and found["Bo"]["detail"] == "6 years"
    assert found["Cy"]["outbox_id"] == waiting
    assert textdigest.today_section(conn, DAY).split("\n") == [
        "🎂 Today",
        "• Ada · Birthday (turns 36) · texted ✓",
        f"• Di · Birthday · you skipped the text · call or text? called {di}",
        f"• Ed · Birthday · nothing planned · call or text? called {ed}",
        "• Bo · Anniversary (6 years) · text sends today",
        f"• Cy · Graduation · draft waiting for you: y {waiting}",
    ]
    assert textdigest.today_section(conn, date(2026, 12, 12)) == ""


def test_holidays_are_one_line_and_relatives_are_listed(env):
    _, conn, _ = env
    ada, _ = _occasion(conn, "Ada", "+15550000001", when="01-01")
    bo, _ = _occasion(conn, "Bo", "+15550000002", when="01-01")
    tags.tag_contacts(conn, "family", [ada, bo])
    tags.assign(conn, "Christmas", ["family"])
    xmas = date(2026, 12, 25)
    rows = conn.execute("SELECT id, contact_id FROM occasions WHERE holiday_id IS NOT NULL").fetchall()
    _message(conn, rows[0]["contact_id"], rows[0]["id"], "sent", "2026-12-25")
    _message(conn, rows[1]["contact_id"], rows[1]["id"], "draft", "2026-12-25")
    family.add(conn, ada, "mother", name="Grace", birthday="1960-12-25")
    lines = textdigest.today_section(conn, xmas).split("\n")
    assert lines == ["🎂 Today",
                     "• Ada’s mother Grace · Birthday (turns 66) · nothing planned · call or text?",
                     "• Christmas · 1 sent, 1 waiting for you"]
    # Christmas Eve: a holiday nobody gets isn't worth a line
    assert textdigest.today_section(conn, date(2026, 12, 24)) == ""


def test_the_digest_leads_with_today_and_y_approves_a_waiting_draft(env):
    settings, conn, mp = env
    mp.setenv("CRM_MY_HANDLE", ME)
    cy, o3 = _occasion(conn, "Cy", "+15550000003", when="12-10")
    waiting = _message(conn, cy, o3, "draft")
    texts = []
    mp.setattr(sender, "send", lambda kind, handle, body, **kw: texts.append(body))
    cli.main(["--today", "2026-12-10", "run-daily"])
    [digest] = texts
    blocks = digest.split("\n\n")
    assert blocks[1] == f"🎂 Today\n• Cy · Birthday · draft waiting for you: y {waiting}"
    assert "y # to approve" in blocks[-1] and "called #" in blocks[-1]
    shown = replies.recent_digests(conn, datetime.now(UTC))
    assert str(waiting) in shown[-1]["drafts"]


def test_api_today(env):
    settings, conn, _ = env
    ada, o1 = _occasion(conn, "Ada", "+15550000001")
    _message(conn, ada, o1, "sent")
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get("/today").status_code == 401
    body = client.get("/today", params={"today": "2026-12-10"}, headers=H).json()
    assert body["day"] == "2026-12-10"
    assert [(o["name"], o["plan"]) for o in body["occasions"]] == [("Ada", "sent")]
    assert set(body) >= {"drafts_waiting", "reminders", "reach_out", "reach_out_total", "coming_up"}


def test_counts_for_the_menu(env):
    settings, conn, _ = env
    ada, o1 = _occasion(conn, "Ada", "+15550000001")
    bo, o2 = _occasion(conn, "Bo", "+15550000002")
    _message(conn, ada, o1, "draft")
    _message(conn, bo, o2, "draft")
    _message(conn, bo, o2, "sent", send_on="2025-12-10")
    assert today.counts(conn, DAY) == {"drafts": 2, "reach_out": 0}
    tidy.archive(conn, bo)                                 # skips Bo's draft
    reminders.add(conn, ada, "Ask about the trip", DAY, DAY)
    reminders.add(conn, ada, "Later", date(2026, 12, 20), DAY)
    assert today.counts(conn, DAY) == {"drafts": 1, "reach_out": 1}
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get("/counts").status_code == 401
    assert client.get("/counts", params={"today": "2026-12-10"}, headers=H).json() == {"drafts": 1, "reach_out": 1}
