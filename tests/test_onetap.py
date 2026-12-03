"""One-tap send on WhatsApp: contacts set to WhatsApp are never sent by the daily run; their
approved messages wait with links that open WhatsApp, until you mark them sent."""

from datetime import date, datetime, timedelta
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, manage, menubar, onetap, replies, service
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
DAY = date(2026, 12, 10)
BODY = "Happy birthday Sam! 🎂 Coffee & cake soon?"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_MY_HANDLE", raising=False)
    monkeypatch.setenv("CRM_DEFAULT_COUNTRY", "1")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _person(conn, handle="(206) 555-0101", name="Sam Lee", via="whatsapp"):
    cid = manage.add_contact(conn, name, handle)
    if via:
        manage.edit_contact(conn, cid, send_via=via)
    return cid


def _approved(conn, cid, send_on=DAY, body=BODY):
    mid = service.write_message(conn, cid, body, send_on, date(2026, 12, 1), "Birthday")
    service.set_status(conn, mid, "approved")
    return mid


# ---------- links ----------

def test_links_use_the_full_international_number_and_the_text():
    app = onetap.app_link("(206) 555-0101", BODY)
    assert app.startswith("whatsapp://send?phone=12065550101&text=")
    assert unquote(parse_qs(urlsplit(app).query, keep_blank_values=True)["text"][0]) == BODY
    web = onetap.web_link("+44 7700 900123", "Hi & bye?")
    assert web == "https://wa.me/447700900123?text=Hi%20%26%20bye%3F"
    for bad in ("sam@example.com", "any;-;chat123", "12345", ""):
        assert onetap.number(bad) is None and onetap.app_link(bad, "x") is None


def test_only_people_with_a_number_can_use_it(env):
    _, conn = env
    email = manage.add_contact(conn, "Em", "em@example.com")
    with pytest.raises(UserError, match="phone number"):
        manage.edit_contact(conn, email, send_via="whatsapp")
    group = manage.add_contact(conn, "Fam", "any;+;chat123", kind="group")
    with pytest.raises(UserError, match="Group chats"):
        manage.edit_contact(conn, group, send_via="whatsapp")
    cid = _person(conn)
    with pytest.raises(UserError, match="phone number"):
        manage.edit_contact(conn, cid, handle="sam@example.com")   # would break the link
    manage.edit_contact(conn, cid, send_via="messages")
    manage.edit_contact(conn, cid, handle="sam@example.com")
    assert manage.get_contact(conn, cid)["send_via"] == "messages"


# ---------- the daily run leaves them alone ----------

def test_never_sent_by_the_daily_run_or_send_now(env):
    settings, conn = env
    wa = _approved(conn, _person(conn))
    msg = _approved(conn, _person(conn, "+12065550102", "Bo", via=None))
    sent = []
    real = service._send_one
    service._send_one = lambda c, s, row: sent.append(row["id"]) or real(c, s, row)
    try:
        on_the_day = service.send_due(conn, settings, DAY, datetime(2026, 12, 10, 12, 0).astimezone())
        days_later = service.send_due(conn, settings, DAY + timedelta(days=3))
    finally:
        service._send_one = real
    assert sent == [msg] and on_the_day.sent == 1
    assert days_later.sent == 0
    # dry run left the Messages one approved, so 3 days on it's too late; WhatsApp ones never are
    assert service.get_message(conn, msg)["status"] == "failed"
    assert service.get_message(conn, wa)["status"] == "approved"
    with pytest.raises(UserError, match="WhatsApp"):
        service.send_now(conn, settings, wa, DAY)


def test_waits_until_its_day_then_stays_until_done(env):
    _, conn = env
    mid = _approved(conn, _person(conn))
    assert onetap.due(conn, DAY - timedelta(days=1)) == []
    [row] = onetap.due(conn, DAY)
    assert (row["id"], row["name"], row["label"], row["late_days"]) == (mid, "Sam Lee", "Birthday", 0)
    assert row["web_link"].startswith("https://wa.me/12065550101?text=")
    assert onetap.due(conn, DAY + timedelta(days=5))[0]["late_days"] == 5
    with pytest.raises(UserError, match="for 2026-12-10"):
        onetap.mark_sent(conn, mid, DAY - timedelta(days=1))
    onetap.mark_sent(conn, mid, DAY)
    m = service.get_message(conn, mid)
    assert (m["status"], m["sent_via"]) == ("sent", "whatsapp") and m["sent_at"]
    assert onetap.due(conn, DAY) == []
    with pytest.raises(UserError, match="is sent"):
        onetap.mark_sent(conn, mid, DAY)
    onetap.undo(conn, mid)
    m = service.get_message(conn, mid)
    assert (m["status"], m["sent_via"], m["sent_at"]) == ("approved", None, None)
    with pytest.raises(UserError, match="wasn't marked"):
        onetap.undo(conn, mid)


def test_drafts_and_messages_contacts_cant_be_marked(env):
    _, conn = env
    draft = service.write_message(conn, _person(conn), "Hi", DAY, date(2026, 12, 1))
    with pytest.raises(UserError, match="approve it first"):
        onetap.mark_sent(conn, draft, DAY)
    other = _approved(conn, _person(conn, "+12065550102", "Bo", via=None))
    with pytest.raises(UserError, match="through Messages"):
        onetap.mark_sent(conn, other, DAY)


def test_verify_never_looks_for_them_in_messages(env, monkeypatch):
    settings, conn = env
    mid = _approved(conn, _person(conn))
    onetap.mark_sent(conn, mid, DAY)
    from crm import chatdb
    opened = []
    monkeypatch.setattr(chatdb, "_open", lambda s: opened.append(1) or (_ for _ in ()).throw(AssertionError))
    assert chatdb.verify_outbox(conn, settings)["verified"] == 0
    assert opened == []      # nothing to look for: Messages isn't even opened


# ---------- digest and replies ----------

def test_digest_lists_them_with_links(env):
    _, conn = env
    mid = _approved(conn, _person(conn))
    assert onetap.digest(conn, DAY - timedelta(days=1)) == ""
    text = onetap.digest(conn, DAY + timedelta(days=1), reply=True)
    assert text.startswith("To send on WhatsApp")
    assert f"#{mid} Sam Lee (Birthday, 1 day(s) late): https://wa.me/12065550101?text=" in text
    assert "reply sent" in text
    assert "crm whatsapp sent" in onetap.digest(conn, DAY)


def test_reply_sent_marks_them(env):
    _, conn = env
    mid = _approved(conn, _person(conn))
    other = _approved(conn, _person(conn, "+12065550102", "Bo", via=None))
    assert replies.parse("sent 4 5") == [("sent", ["4", "5"])]
    out = replies._run(conn, "sent", [str(mid), str(other), "999"], [], DAY)
    assert out[0] == f"marked #{mid} Sam Lee sent on WhatsApp"
    assert "through Messages" in out[1] and "No message #999" in out[2]
    assert service.get_message(conn, mid)["status"] == "sent"


def test_run_daily_puts_them_in_the_digest(env, capsys):
    _, conn = env
    _approved(conn, _person(conn), send_on=date.today())
    assert cli.main(["run-daily"]) in (0, 1)
    assert "To send on WhatsApp" in capsys.readouterr().out


def test_menu_bar_counts_them(env):
    settings, conn = env
    _approved(conn, _person(conn))
    s = menubar.read_status(conn, settings, DAY)
    assert s.whatsapp == 1
    assert any(i and i.label == "1 message to send on WhatsApp" and i.page == "/drafts?tab=whatsapp"
               for i in menubar.items(s, datetime(2026, 12, 10, 12, 0)))


# ---------- API and CLI ----------

def test_api(env):
    settings, conn = env
    cid = _person(conn, via=None)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get(f"/contacts/{cid}", headers=H).json()["whatsapp_ok"] is True
    assert client.patch(f"/contacts/{cid}", json={"send_via": "whatsapp"}, headers=H).status_code == 200
    assert client.get(f"/contacts/{cid}", headers=H).json()["send_via"] == "whatsapp"
    assert client.patch(f"/contacts/{cid}", json={"send_via": "sms"}, headers=H).status_code == 422
    mid = _approved(conn, cid, send_on=date.today())
    [row] = client.get("/outbox", headers=H).json()
    assert row["whatsapp"]["due"] is True and row["whatsapp"]["app_link"].startswith("whatsapp://send?phone=1206")
    assert (row["local_send"], row["send_window"], row["send_via"]) == (None, None, "whatsapp")
    assert "handle" not in row
    assert [r["id"] for r in client.get("/whatsapp", headers=H).json()] == [mid]
    assert client.post(f"/outbox/{mid}/send", headers=H).status_code == 400
    assert client.post(f"/outbox/{mid}/whatsapp-sent", headers=H).json() == {"ok": True}
    [row] = client.get("/outbox", headers=H).json()
    assert (row["status"], row["sent_via"], row["whatsapp"]) == ("sent", "whatsapp", None)
    assert client.post(f"/outbox/{mid}/whatsapp-sent", headers=H).status_code == 400
    assert client.post(f"/outbox/{mid}/whatsapp-undo", headers=H).json() == {"ok": True}
    assert client.get("/whatsapp").status_code == 401


def test_cli(env, capsys):
    _, conn = env
    cid = _person(conn, via=None)
    assert cli.main(["contact", "edit", str(cid), "--send-via", "whatsapp"]) == 0
    assert cli.main(["whatsapp"]) == 0 and "Nothing to send" in capsys.readouterr().out
    mid = _approved(conn, cid, send_on=date.today())
    assert cli.main(["whatsapp"]) == 0
    out = capsys.readouterr().out
    assert f"#{mid} Sam Lee (Birthday): {BODY}" in out and "https://wa.me/12065550101?text=" in out
    assert cli.main(["whatsapp", "sent", str(mid)]) == 0 and "marked sent" in capsys.readouterr().out
    assert cli.main(["whatsapp", "undo", str(mid)]) == 0 and "back to approved" in capsys.readouterr().out
    assert cli.main(["send-now", str(mid)]) == 1 and "WhatsApp" in capsys.readouterr().err


def test_export_has_the_column(env, tmp_path):
    _, conn = env
    _person(conn)
    from crm import export
    out = tmp_path / "out"
    export.export_all(conn, out)
    header, row = (out / "contacts.csv").read_text().splitlines()[:2]
    assert header.endswith(",send_via") and row.endswith(",whatsapp")
