"""One-off messages you write yourself (crm write / "Write a message") and sending one
approved message right away (crm send-now / "Send now")."""

from dataclasses import replace
from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, export, manage, messages, sender, service

TODAY = date(2026, 11, 29)
TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_PAUSE", raising=False)
    monkeypatch.delenv("CRM_OLLAMA_MODEL", raising=False)
    monkeypatch.delenv("CRM_OLLAMA_ASK_MODEL", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


@pytest.fixture
def calls(monkeypatch):
    sent = []
    monkeypatch.setattr(sender, "send", lambda kind, handle, body, *, dry_run, service="imessage":
                        sent.append((handle, body, dry_run)))
    return sent


def _live(settings):
    return replace(settings, dry_run=False)


def _written(conn, approve=True, send_on=TODAY):
    cid = manage.add_contact(conn, "Sam Rivera", "+12065550199")
    mid = service.write_message(conn, cid, "  Congrats on the job!  ", send_on, TODAY)
    if approve:
        assert service.set_status(conn, mid, "approved")
    return cid, mid


# ---------- writing ----------

def test_write_makes_a_draft_without_an_occasion(env):
    _, conn = env
    cid, mid = _written(conn, approve=False)
    [row] = service.list_outbox(conn)
    assert (row["id"], row["contact_id"], row["occasion_id"]) == (mid, cid, None)
    assert (row["status"], row["source"], row["label"]) == ("draft", "personal", "Message")
    assert (row["body"], row["send_on"]) == ("Congrats on the job!", "2026-11-29")


def test_write_with_label_and_later_date(env):
    _, conn = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    mid = service.write_message(conn, cid, "Good luck", date(2026, 12, 3), TODAY, "  Interview ")
    row = next(r for r in service.list_outbox(conn) if r["id"] == mid)
    assert (row["label"], row["send_on"]) == ("Interview", "2026-12-03")


@pytest.mark.parametrize("body,when,error", [
    ("   ", TODAY, "empty"),
    ("Hi", date(2026, 11, 28), "past"),
])
def test_write_refuses_bad_input(env, body, when, error):
    _, conn = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    with pytest.raises(manage.UserError, match=error):
        service.write_message(conn, cid, body, when, TODAY)
    assert service.list_outbox(conn) == []


def test_write_to_unknown_contact(env):
    _, conn = env
    with pytest.raises(manage.UserError, match="No contact #9"):
        service.write_message(conn, 9, "Hi", TODAY, TODAY)


def test_written_messages_cant_be_redrafted_but_can_be_edited(env):
    settings, conn = env
    _, mid = _written(conn, approve=False)
    with pytest.raises(manage.UserError, match="message you wrote: change it with crm edit"):
        messages.redraft(conn, mid, settings)
    assert service.edit_body(conn, mid, "Congrats!")


def test_plan_leaves_written_messages_alone(env):
    settings, conn = env
    _written(conn, approve=False)
    assert service.plan_drafts(conn, settings, TODAY) == []
    assert len(service.list_outbox(conn)) == 1


def test_daily_send_sends_approved_written_messages(env, calls):
    settings, conn = env
    _, mid = _written(conn)
    report = service.send_due(conn, _live(settings), TODAY)
    assert report.sent == 1 and calls == [("+12065550199", "Congrats on the job!", False)]
    assert service.get_message(conn, mid)["status"] == "sent"


def test_export_shows_the_label(env, tmp_path):
    _, conn = env
    _written(conn)
    export.export_all(conn, tmp_path / "out")
    assert ",Message,2026-11-29,approved," in (tmp_path / "out" / "outbox.csv").read_text()


# ---------- sending now ----------

def test_send_now_sends_one_message(env, calls):
    settings, conn = env
    _, mid = _written(conn)
    assert service.send_now(conn, _live(settings), mid, TODAY) == "sent"
    row = service.get_message(conn, mid)
    assert (row["status"], row["error"]) == ("sent", None) and row["sent_at"]
    assert len(calls) == 1


def test_send_now_never_sends_twice(env, calls):
    settings, conn = env
    _, mid = _written(conn)
    service.send_now(conn, _live(settings), mid, TODAY)
    with pytest.raises(manage.UserError, match="is sent: only approved"):
        service.send_now(conn, _live(settings), mid, TODAY)
    assert service.send_due(conn, _live(settings), TODAY).sent == 0
    assert len(calls) == 1


def test_send_now_needs_approval(env, calls):
    settings, conn = env
    _, mid = _written(conn, approve=False)
    with pytest.raises(manage.UserError, match="is draft: only approved"):
        service.send_now(conn, _live(settings), mid, TODAY)
    assert calls == []


def test_send_now_respects_pause(env, calls):
    settings, conn = env
    _, mid = _written(conn)
    with pytest.raises(manage.UserError, match="paused"):
        service.send_now(conn, replace(_live(settings), paused=True), mid, TODAY)
    assert calls == [] and service.get_message(conn, mid)["status"] == "approved"


def test_send_now_dry_run_only_prints(env, calls):
    settings, conn = env
    _, mid = _written(conn)
    assert service.send_now(conn, settings, mid, TODAY) == "dry run"
    assert calls == [("+12065550199", "Congrats on the job!", True)]
    assert service.get_message(conn, mid)["status"] == "approved"


def test_send_now_wont_send_early_or_late(env, calls):
    settings, conn = env
    _, mid = _written(conn, send_on=date(2026, 12, 3))
    with pytest.raises(manage.UserError, match="scheduled for 2026-12-03"):
        service.send_now(conn, _live(settings), mid, TODAY)
    with pytest.raises(manage.UserError, match="too late"):
        service.send_now(conn, _live(settings), mid, date(2026, 12, 5))
    assert service.send_now(conn, _live(settings), mid, date(2026, 12, 4)) == "sent"  # 1 day late is ok


def test_send_now_records_failure_and_timeout(env, monkeypatch):
    settings, conn = env
    _, mid = _written(conn)

    def fails(*a, **k):
        raise RuntimeError("Messages said no")
    monkeypatch.setattr(sender, "send", fails)
    assert service.send_now(conn, _live(settings), mid, TODAY) == "failed"
    assert service.get_message(conn, mid)["error"] == "Messages said no"

    assert service.set_status(conn, mid, "approved")  # retry

    def times_out(*a, **k):
        raise sender.SendTimeout("Messages didn't respond")
    monkeypatch.setattr(sender, "send", times_out)
    assert service.send_now(conn, _live(settings), mid, TODAY) == "unknown"
    assert service.get_message(conn, mid)["status"] == "unknown"  # never retried on its own


def test_send_claims_the_message_before_sending(env, monkeypatch):
    """While Messages is busy with it, the message is 'unknown', so a second sender
    (the daily run, another click) finds nothing to send."""
    settings, conn = env
    _, mid = _written(conn)
    seen = []

    def check(*a, **k):
        seen.append(service.get_message(conn, mid)["status"])
        seen.append(service.send_due(conn, _live(settings), TODAY).sent)
    monkeypatch.setattr(sender, "send", check)
    service.send_now(conn, _live(settings), mid, TODAY)
    assert seen == ["unknown", 0]


# ---------- API and CLI ----------

def test_api_write_send_and_status(env, calls, monkeypatch):
    settings, conn = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get("/status", headers=H).json() == {"paused": False, "dry_run": True, "demo": False, "llm": False,
                                                       "ask": False, "ask_model": None}

    made = client.post(f"/contacts/{cid}/messages", json={"body": "Hey!"}, headers=H)
    assert made.status_code == 201
    item = made.json()
    assert (item["label"], item["status"], item["occasion_id"], item["send_on"]) == (
        "Message", "draft", None, date.today().isoformat())

    r = client.post(f"/outbox/{item['id']}/send", headers=H)
    assert r.status_code == 400 and "only approved" in r.json()["detail"]
    client.post(f"/outbox/{item['id']}/approve", headers=H)
    assert client.post(f"/outbox/{item['id']}/send", headers=H).json() == {
        "outcome": "dry run", "status": "approved", "error": None}

    assert client.post(f"/contacts/{cid}/messages", json={"body": " "},
                       headers=H).status_code == 400
    assert client.post("/contacts/99/messages", json={"body": "x"}, headers=H).status_code == 404
    assert client.post(f"/contacts/{cid}/messages", json={"body": "x"}).status_code == 401
    detail = client.get(f"/contacts/{cid}", headers=H).json()
    assert [(x["label"], x["occasion_id"]) for x in detail["outbox"]] == [("Message", None)]


def test_cli_write_and_send_now(env, calls, capsys):
    _, conn = env
    manage.add_contact(conn, "Sam Rivera", "+12065550199")
    assert cli.main(["--today", "2026-11-29", "write", "1", "Congrats!", "--label", "Job"]) == 0
    out = capsys.readouterr().out
    assert "Draft #1 for Sam Rivera on 2026-11-29" in out and "crm approve 1" in out
    assert cli.main(["approve", "1"]) == 0
    assert cli.main(["--today", "2026-11-29", "send-now", "1"]) == 0
    assert "dry run" in capsys.readouterr().out
    assert cli.main(["write", "1", "Hi", "--on", "12/03"]) == 1
    assert "Bad date '12/03'" in capsys.readouterr().err
