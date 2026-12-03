"""The web app: login sessions, serving the built files, and the outbox fields and
actions its drafts screen uses."""

import time
from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, config, db, manage, messages, service, tags

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_OLLAMA_MODEL", raising=False)
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>app</title>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("not for the browser")
    monkeypatch.setattr(api, "WEB_DIST", dist)
    settings = config.load()
    conn = db.connect(settings)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    yield client, conn, settings, tmp_path
    conn.close()


def _login(client):
    r = client.post("/session", json={"token": TOKEN})
    assert r.status_code == 200, r.text
    return r


# ---------- sessions ----------

def test_login_sets_a_locked_down_cookie(env):
    client, *_ = env
    assert client.get("/session").json() == {"logged_in": False}
    cookie = _login(client).headers["set-cookie"].lower()
    assert "crm_session=" in cookie
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/" in cookie
    assert TOKEN not in cookie  # a random session id, not the API token
    assert client.get("/session").json() == {"logged_in": True}


def test_wrong_token_doesnt_log_in(env):
    client, *_ = env
    r = client.post("/session", json={"token": "nope"})
    assert r.status_code == 401 and "crm api-token" in r.json()["detail"]
    assert "set-cookie" not in r.headers
    assert client.get("/outbox").status_code == 401


def test_session_cookie_works_like_the_token(env):
    client, *_ = env
    assert client.get("/outbox").status_code == 401
    _login(client)
    assert client.get("/outbox").status_code == 200
    assert client.post("/plan").status_code == 200


def test_a_wrong_header_isnt_rescued_by_the_cookie(env):
    client, *_ = env
    _login(client)
    assert client.get("/outbox", headers={"X-CRM-Token": "bad"}).status_code == 401


def test_made_up_session_id_is_refused(env):
    client, *_ = env
    client.cookies.set("crm_session", "made-up")
    assert client.get("/outbox").status_code == 401
    assert client.get("/session").json() == {"logged_in": False}


def test_logout_ends_the_session(env):
    client, *_ = env
    _login(client)
    sid = client.cookies.get("crm_session")
    assert client.delete("/session").json() == {"logged_in": False}
    client.cookies.set("crm_session", sid)  # even if the browser kept it
    assert client.get("/outbox").status_code == 401


def test_session_expires(env, monkeypatch):
    client, *_ = env
    _login(client)
    later = time.time() + api.SESSION_SECONDS + 1
    monkeypatch.setattr(api.time, "time", lambda: later)
    assert client.get("/outbox").status_code == 401


def test_sessions_survive_a_restart(env):
    client, conn, settings, _ = env
    _login(client)
    sid = client.cookies.get("crm_session")
    fresh = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    fresh.cookies.set("crm_session", sid)
    assert fresh.get("/outbox").status_code == 200
    fresh.cookies.set("crm_session", sid[:-2] + "xx")
    assert fresh.get("/outbox").status_code == 401


def test_login_from_another_site_is_rejected(env):
    client, *_ = env
    r = client.post("/session", json={"token": TOKEN}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and "set-cookie" not in r.headers


# ---------- serving the app ----------

def test_root_goes_to_the_app(env):
    client, *_ = env
    r = client.get("/", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/app/"


def test_app_pages_get_index_with_security_headers(env):
    client, *_ = env
    for path in ("/app", "/app/", "/app/drafts", "/app/contacts/4", "/app/help", "/app/calendar"):
        r = client.get(path)
        assert r.status_code == 200 and "<title>app</title>" in r.text, path
        csp = r.headers["content-security-policy"]
        assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp
        assert r.headers["cache-control"] == "no-store"
        assert r.headers["x-content-type-options"] == "nosniff"


def test_app_files_are_served(env):
    client, *_ = env
    r = client.get("/app/assets/app.js")
    assert r.status_code == 200 and r.text == "console.log(1)"
    assert "no-store" not in r.headers.get("cache-control", "")


def test_files_outside_the_build_are_never_served(env):
    client, *_ = env
    for path in ("/app/../secret.txt", "/app/%2e%2e/secret.txt", "/app/..%2fsecret.txt"):
        r = client.get(path)
        assert "not for the browser" not in r.text, path


def test_app_needs_no_token_but_data_does(env):
    client, *_ = env
    assert client.get("/app/").status_code == 200  # the login screen has to load
    assert client.get("/outbox").status_code == 401


def test_unbuilt_app_says_how_to_build(env, monkeypatch, tmp_path):
    client, *_ = env
    monkeypatch.setattr(api, "WEB_DIST", tmp_path / "missing")
    r = client.get("/app/")
    assert r.status_code == 404 and "npm run build" in r.json()["detail"]


def test_app_routes_stay_out_of_the_api_docs(env):
    client, *_ = env
    paths = client.get("/openapi.json").json()["paths"]
    assert not any(p.startswith("/app") for p in paths) and "/" not in paths


# ---------- outbox for the drafts screen ----------

def test_outbox_has_contact_note_and_tag_choices(env):
    client, conn, settings, _ = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    tags.tag_contacts(conn, "family", [cid])
    tags.tag_contacts(conn, "college", [cid])
    messages.add(conn, "Christmas", "Fam {first}", tag="family")
    messages.add(conn, "Christmas", "College {first}", tag="college")
    manage.add_occasion(conn, cid, "holiday", "Christmas")
    [draft] = service.plan_drafts(conn, settings, date(2026, 12, 22))

    [item] = client.get("/outbox", headers=H).json()
    assert (item["contact_id"], item["source"], item["body"]) == (cid, "tag", "College Sam")
    assert item["tag_choices"] == ["college", "family"]
    assert f"crm message choose {draft} <tag>" in item["note"]  # <id> filled in

    client.post(f"/outbox/{draft}/choose", json={"tag": "family"}, headers=H)
    client.post(f"/outbox/{draft}/skip", headers=H)
    [skipped] = client.get("/outbox", headers=H).json()
    assert skipped["tag_choices"] == []  # nothing to choose once it's skipped


def test_unskip_and_resolve(env):
    client, conn, settings, _ = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    manage.add_occasion(conn, cid, "birthday", "12-24")
    [draft] = service.plan_drafts(conn, settings, date(2026, 12, 22))

    assert client.post(f"/outbox/{draft}/unskip", headers=H).status_code == 409
    client.post(f"/outbox/{draft}/skip", headers=H)
    assert client.post(f"/outbox/{draft}/unskip", headers=H).json() == {"ok": True}
    assert service.get_message(conn, draft)["status"] == "draft"

    r = client.post(f"/outbox/{draft}/resolve", json={"outcome": "sent"}, headers=H)
    assert r.status_code == 409  # only 'unknown' can be resolved
    conn.execute("UPDATE outbox SET status = 'unknown' WHERE id = ?", (draft,))
    conn.commit()
    assert client.post(f"/outbox/{draft}/resolve", json={"outcome": "maybe"},
                       headers=H).status_code == 422
    assert client.post(f"/outbox/{draft}/resolve", json={"outcome": "failed"},
                       headers=H).json() == {"ok": True}
    assert service.get_message(conn, draft)["status"] == "failed"
