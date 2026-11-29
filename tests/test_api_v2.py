"""API endpoints for contacts, occasions and planning (what the web app needs)."""

import pytest
from fastapi.testclient import TestClient

from crm import api, config, db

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
    yield client, conn
    conn.close()


def _ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def _add(client, **extra):
    return _ok(client.post("/contacts", json={"name": "Ada Lovelace", "handle": "+15550001111",
                                             **extra}, headers=H), 201)


def test_new_routes_need_the_token(env):
    client, _ = env
    for method, path in [("get", "/contacts/1"), ("post", "/contacts"),
                         ("patch", "/contacts/1"), ("delete", "/contacts/1"),
                         ("get", "/occasions"), ("post", "/contacts/1/occasions"),
                         ("patch", "/occasions/1"), ("delete", "/occasions/1"),
                         ("post", "/plan")]:
        assert getattr(client, method)(path).status_code == 401, path


def test_add_contact_with_tags_gives_tag_holidays(env):
    client, _ = env
    _ok(client.post("/holidays/Christmas/tags", json={"tags": ["family"]}, headers=H))
    made = _add(client, nickname="Ada", wants_personal=True, tags=["family", "close"])
    assert (made["nickname"], made["wants_personal"]) == ("Ada", 1)
    assert made["tags"] == ["close", "family"]
    assert [(o["label"], o["source"], o["date"]) for o in made["occasions"]] == [
        ("Christmas", "tag", None)]
    assert made["occasions"][0]["next"].endswith("-12-25")


def test_bad_tag_adds_nobody(env):
    client, _ = env
    r = client.post("/contacts", json={"name": "X", "handle": "+1555", "tags": ["a,b"]},
                    headers=H)
    assert r.status_code == 400
    assert _ok(client.get("/contacts", headers=H)) == []


def test_duplicate_handle_is_400(env):
    client, _ = env
    _add(client)
    r = client.post("/contacts", json={"name": "Other", "handle": "+15550001111"}, headers=H)
    assert r.status_code == 400 and "already belongs to Ada Lovelace" in r.json()["detail"]


def test_edit_contact_fields_and_replace_tags(env):
    client, _ = env
    cid = _add(client, nickname="Ada", tags=["family"])["id"]
    edited = _ok(client.patch(f"/contacts/{cid}", json={"name": "Ada King", "nickname": "",
                                                        "tags": ["work"]}, headers=H))
    assert (edited["name"], edited["nickname"], edited["tags"]) == ("Ada King", None, ["work"])
    only_tags = _ok(client.patch(f"/contacts/{cid}", json={"tags": []}, headers=H))
    assert only_tags["tags"] == []
    r = client.patch(f"/contacts/{cid}", json={}, headers=H)
    assert (r.status_code, r.json()["detail"]) == (400, "Nothing to change")


def test_missing_contact_is_404(env):
    client, _ = env
    for method, path in [("get", "/contacts/99"), ("patch", "/contacts/99"),
                         ("delete", "/contacts/99"), ("post", "/contacts/99/occasions")]:
        body = {"kind": "birthday", "date": "03-04"} if "occasions" in path else {"name": "x"}
        r = (getattr(client, method)(path, headers=H) if method in ("get", "delete")
             else getattr(client, method)(path, json=body, headers=H))
        assert r.status_code == 404, (path, r.text)


def test_remove_contact_needs_confirm(env):
    client, _ = env
    cid = _add(client)["id"]
    r = client.delete(f"/contacts/{cid}", headers=H)
    assert r.status_code == 400 and "confirm=true" in r.json()["detail"]
    assert _ok(client.delete(f"/contacts/{cid}", params={"confirm": "true"},
                             headers=H))["name"] == "Ada Lovelace"
    assert client.get(f"/contacts/{cid}", headers=H).status_code == 404


def test_occasions_crud(env):
    client, _ = env
    cid = _add(client)["id"]
    bday = _ok(client.post(f"/contacts/{cid}/occasions",
                           json={"kind": "birthday", "date": "1990-12-10"}, headers=H), 201)
    assert (bday["label"], bday["date"], bday["lead_days"]) == ("Birthday", "1990-12-10", 3)
    hol = _ok(client.post(f"/contacts/{cid}/occasions",
                          json={"kind": "holiday", "holiday": "thanksgiving"}, headers=H), 201)
    assert (hol["label"], hol["date"], hol["month"]) == ("Thanksgiving", None, None)

    listed = _ok(client.get("/occasions", params={"contact_id": cid, "today": "2026-11-01"},
                            headers=H))
    assert {o["label"]: o["next"] for o in listed} == {
        "Birthday": "2026-12-10", "Thanksgiving": "2026-11-26"}

    edited = _ok(client.patch(f"/occasions/{bday['id']}",
                              json={"date": "12-11", "lead_days": 5}, headers=H))
    assert (edited["date"], edited["lead_days"], edited["skipped_messages"]) == ("12-11", 5, 0)
    r = client.patch(f"/occasions/{hol['id']}", json={"date": "11-20"}, headers=H)
    assert r.status_code == 400 and "crm holiday edit" in r.json()["detail"]

    gone = _ok(client.delete(f"/occasions/{hol['id']}", headers=H))
    assert gone == {"removed": hol["id"], "skipped_messages": 0, "excluded_from_tag": False}
    assert client.get(f"/occasions/{hol['id']}", headers=H).status_code == 404


def test_occasion_add_rejects_mixed_fields(env):
    client, _ = env
    cid = _add(client)["id"]
    for body in ({"kind": "holiday", "holiday": "Christmas", "date": "12-25"},
                 {"kind": "birthday", "date": "03-04", "holiday": "Christmas"},
                 {"kind": "custom", "date": "03-04"},
                 {"kind": "birthday", "date": "13-40"}):
        assert client.post(f"/contacts/{cid}/occasions", json=body,
                           headers=H).status_code == 400, body


def test_removing_tag_given_occasion_excludes(env):
    client, _ = env
    _ok(client.post("/holidays/Christmas/tags", json={"tags": ["family"]}, headers=H))
    made = _add(client, tags=["family"])
    occ_id = made["occasions"][0]["id"]
    assert _ok(client.delete(f"/occasions/{occ_id}", headers=H))["excluded_from_tag"] is True
    assert _ok(client.get(f"/contacts/{made['id']}", headers=H))["occasions"] == []
    excluded = _ok(client.get("/holidays/Christmas", headers=H))["excluded"]
    assert [e["id"] for e in excluded] == [made["id"]]


def test_plan_creates_drafts_and_contact_shows_them(env):
    client, _ = env
    cid = _add(client)["id"]
    _ok(client.post(f"/contacts/{cid}/occasions", json={"kind": "birthday", "date": "12-10"},
                    headers=H), 201)
    first = _ok(client.post("/plan", json={"today": "2026-12-08"}, headers=H))
    assert [(d["name"], d["status"], d["send_on"]) for d in first["created"]] == [
        ("Ada Lovelace", "draft", "2026-12-10")]
    assert _ok(client.post("/plan", json={"today": "2026-12-08"}, headers=H))["created"] == []
    detail = _ok(client.get(f"/contacts/{cid}", headers=H))
    assert [(x["label"], x["status"]) for x in detail["outbox"]] == [("Birthday", "draft")]
    assert isinstance(_ok(client.post("/plan", headers=H))["warnings"], list)  # no body is fine
