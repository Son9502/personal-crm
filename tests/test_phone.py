"""Phone access over Tailscale, against a fake `tailscale` command (never the real one):
turning it on and off, who the app answers through Tailscale, pairing codes, and logging
other devices out."""

import json
import sys
import textwrap

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, phone
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
HOST = "my-mac.tail1234.ts.net"
ME = "me@example.com"


@pytest.fixture
def fake_ts(tmp_path, monkeypatch):
    """A stand-in tailscale command. Its answers come from state.json; every call is logged."""
    state = tmp_path / "ts-state.json"
    log = tmp_path / "ts-calls.log"
    body = tmp_path / "fake_tailscale.py"
    script = tmp_path / "tailscale"
    script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{body}" "$@"\n')   # paths with spaces
    body.write_text(textwrap.dedent(f"""\
        import json, sys
        state = json.load(open({str(state)!r}))
        open({str(log)!r}, "a").write(" ".join(sys.argv[1:]) + "\\n")
        args = sys.argv[1:]
        if args[:1] == ["status"]:
            print(json.dumps({{"BackendState": state["backend"],
                              "Self": {{"DNSName": state["dns"], "UserID": 7}},
                              "User": {{"7": {{"LoginName": state["login"]}}}}}}))
        elif args[:2] == ["funnel", "status"]:
            print(json.dumps({{"AllowFunnel": {{state["dns"].rstrip(".") + ":443": True}}
                              if state["funnel"] else {{}}}}))
        elif args[:1] == ["serve"] and "off" not in args and state["serve_error"]:
            print(state["serve_error"], file=sys.stderr)
            sys.exit(1)
    """))
    script.chmod(0o755)

    def set_state(**changes):
        current = json.loads(state.read_text()) if state.exists() else {
            "backend": "Running", "dns": HOST + ".", "login": ME, "funnel": False, "serve_error": ""}
        current.update(changes)
        state.write_text(json.dumps(current))
    set_state()
    monkeypatch.setenv("CRM_TAILSCALE", str(script))
    calls = lambda: log.read_text().splitlines() if log.exists() else []  # noqa: E731
    return set_state, calls


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _clients(settings):
    app = api.create_app(settings, TOKEN)
    local = TestClient(app, base_url="http://127.0.0.1:8765")
    phone_client = TestClient(app, base_url=f"https://{HOST}", headers={"Tailscale-User-Login": ME})
    return local, phone_client


# ---------- the tailscale command ----------

def test_not_installed_says_where_to_get_it(monkeypatch):
    monkeypatch.delenv("CRM_TAILSCALE", raising=False)
    monkeypatch.setenv("PATH", "/nonexistent")
    monkeypatch.setattr(phone, "_APP_CLI", "/nonexistent/Tailscale")
    with pytest.raises(UserError, match="tailscale.com/download"):
        phone.cli()


def test_on_serves_https_to_the_local_app_and_remembers_who(env, fake_ts):
    _, conn = env
    _, calls = fake_ts
    access = phone.enable(conn)
    assert (access.host, access.login, access.url) == (HOST, ME, f"https://{HOST}/app/")
    assert "serve --bg --https=443 http://127.0.0.1:8765" in calls()
    assert not any(c.startswith("funnel ") and "off" not in c and "status" not in c for c in calls())
    assert phone.load(conn) == access


@pytest.mark.parametrize("state,msg", [
    ({"backend": "NeedsLogin"}, "NeedsLogin: open it and sign in"),
    ({"dns": ""}, "MagicDNS"),
    ({"serve_error": "error: HTTPS cert not enabled"}, "Turn on HTTPS certificates"),
])
def test_on_explains_what_to_fix(env, fake_ts, state, msg):
    _, conn = env
    set_state, _ = fake_ts
    set_state(**state)
    with pytest.raises(UserError, match=msg):
        phone.enable(conn)
    assert phone.load(conn) is None


def test_never_public_funnel_means_no(env, fake_ts):
    _, conn = env
    set_state, calls = fake_ts
    set_state(funnel=True)
    with pytest.raises(UserError, match="Funnel"):
        phone.enable(conn)
    assert "serve --https=443 off" in calls()      # undone
    assert phone.load(conn) is None


def test_off_stops_serving_and_forgets(env, fake_ts):
    _, conn = env
    _, calls = fake_ts
    phone.enable(conn)
    phone.new_code(conn)
    assert phone.disable(conn) is True
    assert "serve --https=443 off" in calls()
    assert phone.load(conn) is None
    assert conn.execute("SELECT COUNT(*) FROM pairing_codes").fetchone()[0] == 0
    assert phone.disable(conn) is False


# ---------- pairing codes ----------

def test_codes_work_once_and_only_the_latest(env):
    _, conn = env
    first, minutes = phone.new_code(conn)
    assert minutes == 10 and len(first) == 9 and first[4] == "-"
    second, _ = phone.new_code(conn)
    assert not phone.use_code(conn, first)                 # replaced
    assert phone.use_code(conn, second.lower().replace("-", " "))   # any case, any spacing
    assert not phone.use_code(conn, second)                # used up


def test_codes_expire(env):
    _, conn = env
    code, _ = phone.new_code(conn)
    conn.execute("UPDATE pairing_codes SET expires_at = datetime('now', '-1 minute')")
    assert not phone.use_code(conn, code)


def test_only_a_hash_is_kept(env):
    _, conn = env
    code, _ = phone.new_code(conn)
    stored = conn.execute("SELECT code_hash FROM pairing_codes").fetchone()[0]
    assert code.replace("-", "") not in stored and len(stored) == 64


# ---------- who the app answers through Tailscale ----------

def test_phone_requests_need_phone_access_on(env, fake_ts):
    settings, _ = env
    _, via_phone = _clients(settings)
    r = via_phone.get("/session")
    assert r.status_code == 403 and "crm phone on" in r.json()["detail"]


def test_your_login_on_your_address_gets_in(env, fake_ts):
    settings, conn = env
    phone.enable(conn)
    local, via_phone = _clients(settings)
    r = via_phone.get("/session")
    assert r.status_code == 200 and r.headers["strict-transport-security"].startswith("max-age")
    assert "strict-transport-security" not in local.get("/session").headers
    # tailscale serve may pass the local Host on and say the real one in X-Forwarded-Host
    fwd = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765",
                     headers={"Tailscale-User-Login": ME, "X-Forwarded-Host": HOST})
    assert fwd.get("/session").status_code == 200


def test_anyone_else_through_tailscale_is_refused(env, fake_ts):
    settings, conn = env
    phone.enable(conn)
    app = api.create_app(settings, TOKEN)
    other = TestClient(app, base_url=f"https://{HOST}", headers={"Tailscale-User-Login": "friend@example.com"})
    assert other.get("/session").status_code == 403
    nobody = TestClient(app, base_url=f"https://{HOST}")
    assert nobody.get("/session").status_code == 403
    elsewhere = TestClient(app, base_url="https://other-mac.tail1234.ts.net", headers={"Tailscale-User-Login": ME})
    assert elsewhere.get("/session").status_code == 403


def test_other_hosts_and_origins_still_refused(env, fake_ts):
    settings, conn = env
    phone.enable(conn)
    local, via_phone = _clients(settings)
    assert TestClient(api.create_app(settings, TOKEN), base_url="http://evil.example").get(
        "/session").status_code == 403
    assert via_phone.post("/session", json={"token": TOKEN}, headers={"Origin": f"https://{HOST}"}).status_code == 200
    assert via_phone.post("/session", json={"token": TOKEN},
                          headers={"Origin": "https://evil.example"}).status_code == 403
    assert local.post("/session", json={"token": TOKEN},
                      headers={"Origin": f"https://{HOST}"}).status_code == 403   # not through Tailscale


def test_pairing_a_phone(env, fake_ts):
    settings, conn = env
    local, via_phone = _clients(settings)
    assert local.post("/session/pair-code", headers=H).status_code == 400          # phone access off
    phone.enable(conn)
    local, via_phone = _clients(settings)   # the app notices within 5 seconds; a fresh one at once
    assert local.post("/session/pair-code").status_code == 401                     # needs to be logged in
    made = local.post("/session/pair-code", headers=H).json()
    assert made["url"] == f"https://{HOST}/app/" and made["minutes"] == 10
    r = via_phone.post("/session", json={"code": made["code"]})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "secure" in cookie and "httponly" in cookie and "samesite=strict" in cookie
    assert via_phone.get("/contacts").status_code == 200
    again = TestClient(api.create_app(settings, TOKEN), base_url=f"https://{HOST}",
                       headers={"Tailscale-User-Login": ME})
    assert again.post("/session", json={"code": made["code"]}).status_code == 401  # used up
    # logging in on the Mac doesn't set Secure (plain http on 127.0.0.1)
    assert "secure" not in local.post("/session", json={"token": TOKEN}).headers["set-cookie"].lower()


def test_wrong_codes_lock_out_then_cancel(env, fake_ts):
    settings, conn = env
    phone.enable(conn)
    local, via_phone = _clients(settings)
    good = local.post("/session/pair-code", headers=H).json()["code"]
    for _ in range(10):
        assert via_phone.post("/session", json={"code": "AAAA-AAAA"}).status_code == 401
    r = via_phone.post("/session", json={"code": good})
    assert r.status_code == 429 and "Too many" in r.json()["detail"]
    assert conn.execute("SELECT COUNT(*) FROM pairing_codes").fetchone()[0] == 0   # cancelled


def test_log_out_everyone_else(env, fake_ts):
    settings, conn = env
    phone.enable(conn)
    local, via_phone = _clients(settings)
    local.post("/session", json={"token": TOKEN})
    via_phone.post("/session", json={"code": local.post("/session/pair-code", headers=H).json()["code"]})
    assert via_phone.get("/contacts").status_code == 200
    assert local.post("/session/others/logout").json() == {"logged_out": 1}
    assert via_phone.get("/contacts").status_code == 401
    assert local.get("/contacts").status_code == 200


def test_phone_status_api(env, fake_ts):
    settings, conn = env
    local, _ = _clients(settings)
    assert local.get("/phone").status_code == 401
    assert local.get("/phone", headers=H).json()["enabled"] is False
    phone.enable(conn)
    body = local.get("/phone", headers=H).json()
    assert (body["enabled"], body["url"], body["login"]) == (True, f"https://{HOST}/app/", ME)


# ---------- CLI ----------

def test_cli(env, fake_ts, capsys):
    set_state, calls = fake_ts
    assert cli.main(["phone", "status"]) == 0 and "Off" in capsys.readouterr().out
    assert cli.main(["phone", "pair"]) != 0
    capsys.readouterr()
    assert cli.main(["phone", "on"]) == 0
    assert f"On: https://{HOST}/app/" in capsys.readouterr().out
    assert cli.main(["phone", "pair"]) == 0
    assert "Code: " in capsys.readouterr().out
    assert cli.main(["phone", "status"]) == 0
    set_state(funnel=True)
    assert cli.main(["phone", "status"]) == 1 and "Funnel is on" in capsys.readouterr().err
    assert cli.main(["phone", "off"]) == 0 and "Off:" in capsys.readouterr().out
