"""Web app logins kept in the database (they survive a restart) and one-click login links
from the Mac (`crm open`, the menu bar)."""

from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, menubar, phone, sessions

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
HOST = "my-mac.tail1234.ts.net"
ME = "me@example.com"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _client(settings, **kw):
    return TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765", **kw)


def _phone_on(conn):
    conn.execute("INSERT INTO phone_access (id, host, login) VALUES (1, ?, ?)", (HOST, ME))
    conn.commit()


def _rows(conn):
    return conn.execute("SELECT id_hash, via_phone FROM web_sessions").fetchall()


# ---------- logins in the database ----------

def test_only_a_hash_is_kept_and_it_lasts_30_days(env):
    settings, conn = env
    client = _client(settings)
    r = client.post("/session", json={"token": TOKEN})
    assert "max-age=2592000" in r.headers["set-cookie"].lower()
    sid = client.cookies.get("crm_session")
    [(stored, via_phone)] = _rows(conn)
    assert stored != sid and sid not in stored and len(stored) == 64 and via_phone == 0
    days = conn.execute("SELECT julianday(expires_at) - julianday('now') FROM web_sessions").fetchone()[0]
    assert 29.9 < days <= 30


def test_expired_logins_stop_working(env):
    settings, conn = env
    client = _client(settings)
    client.post("/session", json={"token": TOKEN})
    assert client.get("/contacts").status_code == 200
    conn.execute("UPDATE web_sessions SET expires_at = datetime('now', '-1 minute')")
    conn.commit()
    assert client.get("/contacts").status_code == 401
    assert client.get("/session").json() == {"logged_in": False}


def test_log_out_ends_it_for_good(env):
    settings, conn = env
    client = _client(settings)
    client.post("/session", json={"token": TOKEN})
    sid = client.cookies.get("crm_session")
    client.delete("/session")
    assert _rows(conn) == []
    again = _client(settings)
    again.cookies.set("crm_session", sid)
    assert again.get("/contacts").status_code == 401


def test_phone_off_logs_phones_out_not_the_mac(env, monkeypatch):
    settings, conn = env
    _phone_on(conn)
    mac = _client(settings)
    mac.post("/session", json={"token": TOKEN})
    via_phone = TestClient(api.create_app(settings, TOKEN), base_url=f"https://{HOST}",
                           headers={"Tailscale-User-Login": ME})
    code, _ = phone.new_code(conn)
    assert via_phone.post("/session", json={"code": code}).status_code == 200
    assert sorted(v for _, v in _rows(conn)) == [0, 1]
    assert mac.get("/phone", headers=H).json()["sessions"] == 2
    monkeypatch.setattr(phone, "_run", lambda *a: "")
    phone.disable(conn)
    assert [v for _, v in _rows(conn)] == [0]
    assert mac.get("/contacts").status_code == 200


# ---------- one-time login links ----------

def _link(conn, page="/"):
    url = sessions.link_url(conn, "http://127.0.0.1:8765", page)
    parts = urlsplit(url)
    return parts.path + "?" + parts.query, parse_qs(parts.query)


def test_a_link_logs_in_once(env):
    settings, conn = env
    path, query = _link(conn, "settings")
    assert query["next"] == ["/app/settings"] and len(query["code"][0]) >= 32
    assert TOKEN not in path
    client = _client(settings, follow_redirects=False)
    r = client.get(path)
    assert r.status_code == 303 and r.headers["location"] == "/app/settings"
    assert "httponly" in r.headers["set-cookie"].lower()
    assert client.get("/contacts").status_code == 200
    # used up: a second browser gets the login page, no cookie
    other = _client(settings, follow_redirects=False)
    r = other.get(path)
    assert r.headers["location"] == "/app/" and "set-cookie" not in r.headers
    assert conn.execute("SELECT COUNT(*) FROM login_links").fetchone()[0] == 0


def test_links_expire_and_are_hashed(env):
    settings, conn = env
    path, query = _link(conn)
    stored = conn.execute("SELECT code_hash FROM login_links").fetchone()[0]
    assert query["code"][0] not in stored
    conn.execute("UPDATE login_links SET expires_at = datetime('now', '-1 second')")
    conn.commit()
    r = _client(settings, follow_redirects=False).get(path)
    assert r.headers["location"] == "/app/" and "set-cookie" not in r.headers


def test_already_logged_in_just_opens_the_page(env):
    settings, conn = env
    client = _client(settings, follow_redirects=False)
    client.post("/session", json={"token": TOKEN})
    path, _ = _link(conn, "/calendar")
    r = client.get(path)
    assert r.headers["location"] == "/app/calendar" and "set-cookie" not in r.headers
    assert len(_rows(conn)) == 1
    # even a used-up link: you're in, so it opens the page
    assert client.get(path).headers["location"] == "/app/calendar"


@pytest.mark.parametrize("nxt", ["//evil.example/app", "https://evil.example/", "/docs", "/app/\\\\evil"])
def test_a_link_only_goes_to_the_app(env, nxt):
    settings, conn = env
    code = sessions.new_link(conn)
    r = _client(settings, follow_redirects=False).get(sessions.LINK_PATH, params={"code": code, "next": nxt})
    assert r.headers["location"] == "/app/"


def test_a_link_never_works_through_tailscale(env):
    settings, conn = env
    _phone_on(conn)
    path, _ = _link(conn)
    via_phone = TestClient(api.create_app(settings, TOKEN), base_url=f"https://{HOST}",
                           headers={"Tailscale-User-Login": ME}, follow_redirects=False)
    r = via_phone.get(path)
    assert r.headers["location"] == "/app/" and "set-cookie" not in r.headers
    assert _rows(conn) == []


# ---------- crm open ----------

def test_crm_open(env, monkeypatch, capsys):
    settings, conn = env
    opened = []
    monkeypatch.setattr(cli, "_browse", opened.append)
    monkeypatch.setattr(menubar, "server_running", lambda *a, **k: False)
    assert cli.main(["open"]) == 1 and "make restart" in capsys.readouterr().err
    assert opened == []
    monkeypatch.setattr(menubar, "server_running", lambda *a, **k: True)
    assert cli.main(["open", "settings"]) == 0
    assert "Opened http://127.0.0.1:8765/app/settings" in capsys.readouterr().out
    [url] = opened
    parts = urlsplit(url)
    assert (parts.scheme, parts.netloc, parts.path) == ("http", "127.0.0.1:8765", sessions.LINK_PATH)
    client = _client(settings, follow_redirects=False)
    assert client.get(parts.path + "?" + parts.query).headers["location"] == "/app/settings"
    assert client.get("/contacts").status_code == 200
    assert cli.main(["open"]) == 0
    assert parse_qs(urlsplit(opened[-1]).query)["next"] == ["/app/"]
