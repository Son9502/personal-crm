"""Demo mode: its own folder, data and token; always dry run; never reaches anything real."""

import os
import stat
from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, connections, db, demo, maccontacts, onetap, phone, reminders, sender
from crm.errors import UserError

TODAY = date(2026, 12, 4)


@pytest.fixture
def demo_env(tmp_path, monkeypatch):
    saved = dict(os.environ)
    monkeypatch.setenv("CRM_DEMO_HOME", str(tmp_path / "demo"))
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "real"))          # "your" setup
    monkeypatch.setenv("CRM_MY_HANDLE", "+12065550100")
    monkeypatch.setenv("CRM_DRY_RUN", "0")
    monkeypatch.setenv("CRM_API_TOKEN", "my-personal-token")
    yield tmp_path
    os.environ.clear()
    os.environ.update(saved)


def test_its_own_folder_token_and_always_dry_run(demo_env):
    where = demo.use_environment()
    s = config.load()
    assert s.home == demo_env / "demo" and s.insecure_dev and s.dry_run
    assert s.my_handle is None and s.whatsapp_dirs == () and s.call_db is None
    assert not s.chat_db.exists()
    assert s.api_token != "my-personal-token" and len(s.api_token) >= 24
    token_file = where / "demo-token"
    assert stat.S_IMODE(token_file.stat().st_mode) == 0o600 and stat.S_IMODE(where.stat().st_mode) == 0o700
    assert not (demo_env / "real").exists()                         # your folder untouched
    assert demo.use_environment() == where and config.load().api_token == s.api_token   # same token next time
    (where / "marker").write_text("x")
    demo.use_environment(reset=True)
    assert not (where / "marker").exists() and config.load().api_token != s.api_token


def test_made_up_people(demo_env):
    demo.use_environment()
    s = config.load()
    conn = db.connect(s)
    try:
        demo.seed(conn, s, TODAY)
        n = conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]
        statuses = dict(conn.execute("SELECT status, COUNT(*) FROM outbox GROUP BY status").fetchall())
        assert n == len(demo.PEOPLE)
        assert statuses.get("draft") and statuses.get("approved") and statuses.get("sent")
        assert conn.execute("SELECT COUNT(*) FROM contact_activity_days").fetchone()[0] > 100
        assert conn.execute("SELECT COUNT(*) FROM tidy_suggestions").fetchone()[0] >= 1
        assert conn.execute("SELECT COUNT(*) FROM connections").fetchone()[0] >= 5        # Connections isn't empty
        assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 2
        assert conn.execute("SELECT COUNT(*) FROM named_circles").fetchone()[0] == 2
        handles = [r[0] for r in conn.execute("SELECT handle FROM contacts")]
        assert all("555" in h or "example.com" in h or "77009001" in h for h in handles)   # fake numbers only
        # one example each for the Messages / WhatsApp choice and holiday-only (smoke tests use them)
        ids = dict(conn.execute("SELECT name, id FROM contacts").fetchall())
        assert [r["name"] for r in onetap.suggestions(conn, TODAY)] == ["Noor Haddad"]
        assert list(reminders.holiday_only(conn, TODAY)) == [ids["Kofi Mensah"]]
        assert connections.how_met(conn, ids["Alex Kim"])["place"] == "UW"           # and how you met
        assert conn.execute("SELECT COUNT(*) FROM contact_stats WHERE imessage_year > 0").fetchone()[0] >= 10
        demo.seed(conn, s, TODAY)                                   # only once
        assert conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0] == n
    finally:
        conn.close()


def test_never_reaches_anything_real(demo_env, monkeypatch):
    demo.use_environment()
    with pytest.raises(UserError, match="Demo mode doesn't send"):
        sender.send("person", "+12065550111", "Hi", dry_run=False)
    sender.send("person", "+12065550111", "Hi", dry_run=True)      # printing is fine
    with pytest.raises(UserError, match="Contacts app"):
        maccontacts.read(runner=lambda *a, **k: None)
    with pytest.raises(UserError, match="Tailscale"):
        phone._run("status")


def test_cli_demo_flag_uses_the_demo_data(demo_env, capsys):
    assert cli.main(["--demo", "contact", "list"]) == 0
    out = capsys.readouterr().out
    assert "No contacts" in out or "Maya Chen" not in out               # empty until crm demo seeds it
    demo.use_environment()
    s = config.load()
    conn = db.connect(s)
    demo.seed(conn, s, TODAY)
    conn.close()
    assert cli.main(["--demo", "contact", "list"]) == 0
    assert "Maya Chen" in capsys.readouterr().out
    assert not (demo_env / "real" / "crm.db").exists()


def test_the_demo_port_and_badge(demo_env):
    demo.use_environment()
    s = config.load()
    token = api.api_token(s)
    client = TestClient(api.create_app(s, token, port=demo.PORT), base_url=f"http://127.0.0.1:{demo.PORT}")
    assert client.get("/status", headers={"X-CRM-Token": token}).json()["demo"] is True
    assert client.post("/session", json={"token": token},
                       headers={"Origin": f"http://127.0.0.1:{demo.PORT}"}).status_code == 200
    assert client.post("/session", json={"token": token},
                       headers={"Origin": "http://127.0.0.1:8765"}).status_code == 403   # not the real app's page
