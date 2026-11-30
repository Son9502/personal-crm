"""API endpoints for holidays, tags, written messages, redraft/reroll/choose and bulk."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, config, db, manage, service

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_OLLAMA_MODEL", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    yield client, conn, settings
    conn.close()


def _ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def test_every_new_route_needs_the_token(env):
    client, _, _ = env
    for method, path in [("get", "/holidays"), ("get", "/tags"), ("get", "/messages"),
                         ("post", "/outbox/bulk"), ("delete", "/tags/x")]:
        assert getattr(client, method)(path).status_code == 401, path


def test_holidays_crud(env):
    client, _, _ = env
    listed = _ok(client.get("/holidays", params={"today": "2026-11-01"}, headers=H))
    thanks = next(h for h in listed if h["name"] == "Thanksgiving")
    assert (thanks["when"], thanks["next"], thanks["contacts"]) == (
        "4th Thursday of November", "2026-11-26", 0)

    made = _ok(client.post("/holidays", json={"name": "Diwali", "listed": ["2026-11-08"]},
                           headers=H), 201)
    assert made["listed_dates"] == ["2026-11-08"]
    edited = _ok(client.patch("/holidays/diwali", json={"add_dates": ["2027-10-29"],
                                                        "lead_days": 7}, headers=H))
    assert (edited["listed_dates"][-1], edited["lead_days"]) == ("2027-10-29", 7)
    renamed = _ok(client.patch(f"/holidays/{made['id']}", json={"name": "Deepavali"}, headers=H))
    assert renamed["name"] == "Deepavali"
    assert _ok(client.delete("/holidays/Deepavali", headers=H))["name"] == "Deepavali"


def test_holiday_errors_use_cli_messages(env):
    client, _, _ = env
    r = client.get("/holidays/Festivus", headers=H)
    assert (r.status_code, r.json()["detail"]) == (
        404, "No holiday 'Festivus'. See `crm holiday list`, or add it with `crm holiday add`.")
    r = client.post("/holidays", json={"name": "X", "rule": "5th mon may"}, headers=H)
    assert r.status_code == 400 and "Can't read rule" in r.json()["detail"]


def test_tags_assign_exclude_and_show(env):
    client, conn, _ = env
    a = manage.add_contact(conn, "Ann", "+1001")
    b = manage.add_contact(conn, "Bo", "+1002")
    assert _ok(client.post("/tags/family/contacts", json={"contact_ids": [a, b]},
                           headers=H))["tagged"] == 2
    assert _ok(client.post("/holidays/Christmas/tags", json={"tags": ["family"]},
                           headers=H))["added"] == 2
    assert _ok(client.post("/holidays/Christmas/exclusions", json={"contact_id": b},
                           headers=H))["removed"] == 1
    show = _ok(client.get("/holidays/Christmas", headers=H))
    assert show["tags"] == ["family"]
    assert [c["name"] for c in show["contacts"]] == ["Ann"]
    assert [e["name"] for e in show["excluded"]] == ["Bo"]

    _ok(client.delete(f"/holidays/Christmas/exclusions/{b}", headers=H))
    assert [t["name"] for t in _ok(client.get("/tags", headers=H))] == ["family"]
    assert _ok(client.get("/tags", headers=H))[0]["holidays"] == ["Christmas"]
    assert [c["name"] for c in _ok(client.get("/tags/family/contacts", headers=H))] == [
        "Ann", "Bo"]
    contacts = _ok(client.get("/contacts", headers=H))
    assert contacts[0]["tags"] == ["family"]

    _ok(client.delete(f"/tags/family/contacts/{a}", headers=H))
    _ok(client.patch("/tags/family", json={"name": "fam"}, headers=H))
    _ok(client.delete("/holidays/Christmas/tags/fam", headers=H))
    assert _ok(client.delete("/tags/fam", headers=H))["members"] == 1
    assert client.delete("/tags/fam", headers=H).status_code == 404


def test_messages_and_redraft(env):
    client, conn, settings = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    manage.add_occasion(conn, cid, "holiday", "Christmas")
    [draft] = service.plan_drafts(conn, settings, date(2026, 12, 22))

    made = _ok(client.post("/messages", json={"holiday": "Christmas", "body": "For {first}",
                                              "contact_id": cid}, headers=H), 201)
    assert made["stale_drafts"] == [draft]
    assert _ok(client.post(f"/outbox/{draft}/redraft", headers=H))["body"] == "For Sam"

    edited = _ok(client.patch(f"/messages/{made['id']}", json={"body": "Hi {first}"}, headers=H))
    assert edited["body"] == "Hi {first}" and edited["stale_drafts"] == [draft]  # old wording
    assert _ok(client.post(f"/outbox/{draft}/redraft", headers=H))["body"] == "Hi Sam"
    assert [m["scope"] for m in _ok(client.get("/messages", params={"holiday": "Christmas"},
                                               headers=H))] == ["personal"]
    bad = client.post("/messages", json={"holiday": "Christmas", "body": "{frist}", "pool": True},
                      headers=H)
    assert bad.status_code == 400 and "Unknown placeholder" in bad.json()["detail"]
    assert _ok(client.delete(f"/messages/{made['id']}", headers=H))["stale_drafts"] == [draft]


def test_pool_import_reroll_and_choose(env):
    client, conn, settings = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    imported = _ok(client.post("/messages/import", json={
        "holiday": "Christmas", "text": "# pool\nA {first}\nB {first}\n"}, headers=H))
    assert [m["body"] for m in imported["added"]] == ["A {first}", "B {first}"]
    manage.add_occasion(conn, cid, "holiday", "Christmas")
    [draft] = service.plan_drafts(conn, settings, date(2026, 12, 22))
    before = service.get_message(conn, draft)["body"]
    after = _ok(client.post(f"/outbox/{draft}/reroll", headers=H))["body"]
    assert {before, after} == {"A Sam", "B Sam"}

    r = client.post(f"/outbox/{draft}/choose", json={"tag": "nope"}, headers=H)
    assert r.status_code == 404


def test_bulk_preview_then_apply(env):
    client, conn, settings = env
    for i, name in enumerate(("Ann", "Bo")):
        cid = manage.add_contact(conn, name, f"+100{i}")
        manage.add_occasion(conn, cid, "holiday", "Christmas")
    manage.edit_contact(conn, 2, wants_personal=True)
    service.plan_drafts(conn, settings, date(2026, 12, 22))

    preview = _ok(client.post("/outbox/bulk", json={"action": "approve", "holiday": "Christmas",
                                                    "preview": True}, headers=H))
    assert ([m["name"] for m in preview["matched"]], [m["name"] for m in preview["left_out"]],
            preview["changed"]) == (["Ann"], ["Bo"], 0)
    assert service.get_message(conn, 1)["status"] == "draft"

    done = _ok(client.post("/outbox/bulk", json={"action": "approve", "holiday": "Christmas"},
                           headers=H))
    assert done["changed"] == 1 and service.get_message(conn, 1)["status"] == "approved"
    r = client.post("/outbox/bulk", json={"action": "approve"}, headers=H)
    assert r.status_code == 400 and "Say which messages" in r.json()["detail"]
