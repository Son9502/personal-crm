"""Turning reach-out reminders ("it's been a while with …") off: for everyone (a setting),
for a tag's people, or for one person (never). A person's own interval beats a tag's off."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, manage, menubar, prefs, reminders, tags

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
TODAY = date(2026, 12, 4)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _quiet(conn, name, handle, tag=None):
    """Someone you haven't been in touch with since June."""
    cid = manage.add_contact(conn, name, handle)
    conn.execute("INSERT INTO contact_stats (contact_id, last_sent_at) VALUES (?, '2026-06-01 10:00:00')", (cid,))
    conn.commit()
    if tag:
        tags.tag_contacts(conn, tag, [cid])
    return cid


def _due(conn):
    return sorted(r["name"] for r in reminders.due(conn, TODAY))


def test_on_by_default(env):
    _, conn = env
    _quiet(conn, "Co Worker", "+12065550101", tag="coworkers")
    reminders.set_tag_every(conn, "coworkers", 30)
    assert prefs.load(conn)["reach_out"] == "on"
    assert tags.get(conn, "coworkers")["reach_out"] == 1
    assert _due(conn) == ["Co Worker"]


def test_a_tag_turned_off(env):
    _, conn = env
    _quiet(conn, "Co Worker", "+12065550101", tag="coworkers")
    friend = _quiet(conn, "Close Friend", "+12065550102", tag="coworkers")
    _quiet(conn, "Family Member", "+12065550103", tag="family")
    both = _quiet(conn, "Both Tags", "+12065550104", tag="coworkers")
    tags.tag_contacts(conn, "family", [both])
    reminders.set_tag_every(conn, "coworkers", 30)
    reminders.set_tag_every(conn, "family", 30)
    reminders.set_contact_every(conn, friend, 21)            # you care about this one yourself
    tags.set_reach_out(conn, "coworkers", False)
    # off for coworkers, even someone who also has an "on" tag; their own interval still counts
    assert _due(conn) == ["Close Friend", "Family Member"]
    tags.set_reach_out(conn, "coworkers", True)
    assert _due(conn) == ["Both Tags", "Close Friend", "Co Worker", "Family Member"]


def test_off_for_everyone_but_follow_ups_stay(env):
    settings, conn = env
    cid = _quiet(conn, "Co Worker", "+12065550101", tag="coworkers")
    reminders.set_tag_every(conn, "coworkers", 30)
    reminders.add(conn, cid, "ask about the move", TODAY, TODAY)
    prefs.save(conn, {"reach_out": "off"})
    assert reminders.due(conn, TODAY) == [] and reminders.due(conn, TODAY, everyone=True) == []
    assert menubar.read_status(conn, settings, TODAY).reach_out == 0
    assert "ask about the move" in reminders.digest(conn, TODAY)          # your own reminders still show
    assert len(reminders.list_reminders(conn, TODAY, due_only=True)) == 1


def test_one_person_off(env):
    _, conn = env
    cid = _quiet(conn, "Co Worker", "+12065550101", tag="coworkers")
    reminders.set_tag_every(conn, "coworkers", 30)
    reminders.set_contact_every(conn, cid, 0)
    assert _due(conn) == []


def test_api_and_cli(env, capsys):
    settings, conn = env
    _quiet(conn, "Co Worker", "+12065550101", tag="coworkers")
    reminders.set_tag_every(conn, "coworkers", 30)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.patch("/tags/coworkers", json={"reach_out": False}, headers=H).json()["reach_out"] is False
    assert [t["reach_out"] for t in client.get("/tags", headers=H).json()] == [0]
    assert cli.main(["tag", "edit", "coworkers", "--reach-out"]) == 0
    assert "reach-out reminders on" in capsys.readouterr().out
    assert cli.main(["tag", "edit", "coworkers", "--no-reach-out"]) == 0
    assert "off (people with their own interval" in capsys.readouterr().out
    assert cli.main(["settings", "set", "reach_out", "off"]) == 0
    assert prefs.load(conn)["reach_out"] == "off"
