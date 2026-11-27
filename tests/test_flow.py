"""End-to-end flow on an unencrypted temp DB with sending in dry-run mode."""

from datetime import date
from pathlib import Path

import pytest

from crm import config, db, service

EXAMPLE_CSV = Path(__file__).parent.parent / "contacts.example.csv"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_OLLAMA_MODEL", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def test_import_plan_approve_send(env, capsys):
    settings, conn = env
    assert service.import_csv(conn, EXAMPLE_CSV) == 3

    today = date(2026, 12, 22)
    ids = service.plan_drafts(conn, settings, today)
    # Christmas for all three contacts falls inside the 3-day window
    assert len(ids) == 3
    # Planning again is idempotent
    assert service.plan_drafts(conn, settings, today) == []

    drafts = service.list_outbox(conn, "draft")
    alex = next(r for r in drafts if r["name"] == "Alex Kim")
    assert alex["body"] == "Merry Christmas, Alex! Hope you're doing well."

    # Nothing goes out without approval
    assert service.send_due(conn, settings, date(2026, 12, 25))[:2] == (0, 0)

    assert service.set_status(conn, alex["id"], "approved")
    sent, failed, *_ = service.send_due(conn, settings, date(2026, 12, 25))
    assert (sent, failed) == (1, 0)
    assert "[dry-run] -> person:+12065550101 via imessage" in capsys.readouterr().out


def test_editing_approved_message_requires_reapproval(env):
    settings, conn = env
    service.import_csv(conn, EXAMPLE_CSV)
    [first, *_] = service.plan_drafts(conn, settings, date(2026, 12, 22))
    service.set_status(conn, first, "approved")
    service.edit_body(conn, first, "Merry Christmas!!")
    row = conn.execute("SELECT status, body FROM outbox WHERE id = ?", (first,)).fetchone()
    assert (row["status"], row["body"]) == ("draft", "Merry Christmas!!")


def test_birthday_template_uses_first_name(env):
    settings, conn = env
    service.import_csv(conn, EXAMPLE_CSV)
    service.plan_drafts(conn, settings, date(2027, 3, 12))
    bodies = [r["body"] for r in service.list_outbox(conn)]
    assert "Happy birthday, Alex! Hope it's a great one 🎉" in bodies


def test_late_approval_is_not_sent(env, capsys):
    settings, conn = env
    service.import_csv(conn, EXAMPLE_CSV)
    [first, *_] = service.plan_drafts(conn, settings, date(2026, 12, 22))
    service.set_status(conn, first, "approved")
    # Christmas message approved and run on Jan 20: too late, so it is not sent
    assert service.send_due(conn, settings, date(2027, 1, 20))[:2] == (0, 1)
    assert "[dry-run]" not in capsys.readouterr().out
    row = conn.execute("SELECT status, error FROM outbox WHERE id = ?", (first,)).fetchone()
    assert row["status"] == "failed" and row["error"].startswith("missed")


def test_day_after_is_still_sent(env):
    settings, conn = env
    service.import_csv(conn, EXAMPLE_CSV)
    [first, *_] = service.plan_drafts(conn, settings, date(2026, 12, 22))
    service.set_status(conn, first, "approved")
    assert service.send_due(conn, settings, date(2026, 12, 26))[:2] == (1, 0)
