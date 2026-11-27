"""Local API lockdown: token, Host and Origin checks. Unencrypted temp DB, dry-run."""

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from crm import api, config, db, service

EXAMPLE_CSV = Path(__file__).parent.parent / "contacts.example.csv"
TOKEN = "test-token"
BASE = "http://127.0.0.1:8765"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_OLLAMA_MODEL", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    service.import_csv(conn, EXAMPLE_CSV)
    [draft_id, *_] = service.plan_drafts(conn, settings, date(2026, 12, 22))
    client = TestClient(api.create_app(settings, TOKEN), base_url=BASE)
    yield client, conn, draft_id
    conn.close()


def _status(conn, outbox_id):
    return conn.execute("SELECT status FROM outbox WHERE id = ?", (outbox_id,)).fetchone()[0]


@pytest.mark.parametrize("headers", [{}, {"X-CRM-Token": "wrong"}])
def test_token_is_required(setup, headers):
    client, _, _ = setup
    assert client.get("/contacts", headers=headers).status_code == 401


def test_right_token_works(setup):
    client, _, _ = setup
    r = client.get("/contacts", headers={"X-CRM-Token": TOKEN})
    assert r.status_code == 200
    assert {c["name"] for c in r.json()} == {"Alex Kim", "Jordan Lee", "Family Chat"}


def test_approve_through_api(setup):
    client, conn, draft_id = setup
    r = client.post(f"/outbox/{draft_id}/approve", headers={"X-CRM-Token": TOKEN})
    assert r.status_code == 200
    assert _status(conn, draft_id) == "approved"


def test_dns_rebinding_host_is_rejected(setup):
    # A malicious site resolving evil.example to 127.0.0.1 sends Host: evil.example
    client, _, _ = setup
    r = client.get("/contacts", headers={"X-CRM-Token": TOKEN, "Host": "evil.example:8765"})
    assert r.status_code == 403


def test_cross_origin_request_is_rejected_before_doing_anything(setup):
    client, conn, draft_id = setup
    r = client.post(
        f"/outbox/{draft_id}/approve",
        headers={"X-CRM-Token": TOKEN, "Origin": "https://evil.example"},
    )
    assert r.status_code == 403
    assert _status(conn, draft_id) == "draft"


def test_same_origin_request_is_allowed(setup):
    # e.g. the /docs page, or a future local web UI served by this API
    client, _, _ = setup
    r = client.get("/outbox", headers={"X-CRM-Token": TOKEN, "Origin": BASE})
    assert r.status_code == 200


def test_token_from_env_overrides_keychain(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_API_TOKEN", "from-env")
    monkeypatch.setattr(db, "get_or_create_secret", lambda name: pytest.fail("Keychain used"))
    assert api.api_token(config.load()) == "from-env"


def test_token_defaults_to_keychain(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.delenv("CRM_API_TOKEN", raising=False)
    monkeypatch.setattr(db, "get_or_create_secret", lambda name: f"keychain:{name}")
    assert api.api_token(config.load()) == "keychain:api-token"
