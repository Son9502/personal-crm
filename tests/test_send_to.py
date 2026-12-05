"""Choosing which of someone's numbers or emails their messages go to."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, manage, service
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def test_switching_to_their_email_for_imessage(env):
    settings, conn = env
    cid = manage.add_contact(conn, "Maya Chen", "+12065550111", other_handles=["maya@example.com"])
    assert manage.set_send_to(conn, cid, "MAYA@example.com") == "maya@example.com"
    c = manage.get_contact(conn, cid)
    assert c["handle"] == "maya@example.com"
    assert manage.extra_handles(conn, cid) == ["+12065550111"]          # the old one is kept
    # messages now go there
    mid = service.write_message(conn, cid, "Hi", date(2026, 12, 4), date(2026, 12, 4))
    row = conn.execute(service._SEND_SQL + " WHERE x.id = ?", (mid,)).fetchone()
    assert row["handle"] == "maya@example.com"
    # and back
    assert manage.set_send_to(conn, cid, "(206) 555-0111") == "+12065550111"
    assert manage.extra_handles(conn, cid) == ["maya@example.com"]


def test_sms_doesnt_go_to_an_email(env):
    _, conn = env
    cid = manage.add_contact(conn, "Bo", "+12065550112", service="sms", other_handles=["bo@example.com"])
    manage.set_send_to(conn, cid, "bo@example.com")
    assert manage.get_contact(conn, cid)["service"] is None                # back to detected (iMessage)


def test_only_their_own_handles(env):
    _, conn = env
    cid = manage.add_contact(conn, "Maya Chen", "+12065550111")
    with pytest.raises(UserError, match="isn't one of their"):
        manage.set_send_to(conn, cid, "someone@example.com")
    group = manage.add_contact(conn, "Fam", "any;+;chat123", kind="group")
    with pytest.raises(UserError, match="Group chats"):
        manage.set_send_to(conn, group, "x")
    assert manage.set_send_to(conn, cid, "+1 206 555 0111") == "+12065550111"   # already it: no change


def test_whatsapp_contacts_need_a_number(env):
    _, conn = env
    cid = manage.add_contact(conn, "Tomi", "+2348035550119", other_handles=["tomi@example.com"])
    manage.edit_contact(conn, cid, send_via="whatsapp")
    with pytest.raises(UserError, match="phone number"):
        manage.set_send_to(conn, cid, "tomi@example.com")
    assert manage.get_contact(conn, cid)["handle"] == "+2348035550119"


def test_api_and_cli(env, capsys):
    settings, conn = env
    cid = manage.add_contact(conn, "Maya Chen", "+12065550111", other_handles=["maya@example.com"])
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    body = client.post(f"/contacts/{cid}/send-to", json={"handle": "maya@example.com"}, headers=H).json()
    assert body["handle"] == "maya@example.com" and body["other_handles"] == ["+12065550111"]
    assert client.post(f"/contacts/{cid}/send-to", json={"handle": "x@y.com"}, headers=H).status_code == 400
    assert cli.main(["contact", "edit", str(cid), "--send-to", "+12065550111"]) == 0
    assert "messages go to +12065550111" in capsys.readouterr().out
