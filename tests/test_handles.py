"""People with more than one number or email, and new contacts showing up in reports
right away: activity counts every handle, imports keep them all, and adding someone
syncs their Messages history (counts only)."""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from crm import activity, api, chatdb, cli, config, db, manage, service, vcard
from test_activity import TODAY, FakeChatDB

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.setenv("TZ", "UTC")
    fake = FakeChatDB(tmp_path / "chat.db")
    monkeypatch.setenv("CRM_CHAT_DB", str(fake.path))
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn, fake
    conn.close()


def _sam_messages(fake):
    """Sam texts from his number and iMessages from his email."""
    fake.messages(fake.chat("+12065550101"), "2026-11-10", sent=2, received=1)
    fake.messages(fake.chat("sam@example.com"), "2026-11-12", sent=1, received=3)


# ---------- extra numbers and emails ----------

def test_add_and_edit_other_handles(env):
    settings, conn, _ = env
    sam = manage.add_contact(conn, "Sam", "+12065550101",
                             other_handles=["Sam@Example.com", " ", "+1 (206) 555-0101"])
    assert manage.extra_handles(conn, sam) == ["Sam@Example.com"]  # blank and main dropped
    manage.edit_contact(conn, sam, other_handles=["+12065550199"])
    assert manage.extra_handles(conn, sam) == ["+12065550199"]
    manage.edit_contact(conn, sam, handle="+12065550199")       # promoted to main
    assert manage.extra_handles(conn, sam) == []


def test_a_handle_belongs_to_one_person(env):
    settings, conn, _ = env
    manage.add_contact(conn, "Sam", "+12065550101", other_handles=["sam@example.com"])
    with pytest.raises(manage.UserError, match="already belongs to Sam"):
        manage.add_contact(conn, "Other", "(206) 555-0101")          # any format
    with pytest.raises(manage.UserError, match="already belongs to Sam"):
        manage.add_contact(conn, "Other", "+12065550102", other_handles=["SAM@example.com"])
    assert len(manage.list_contacts(conn)) == 1                      # nothing half-added
    bo = manage.add_contact(conn, "Bo", "+12065550102")
    with pytest.raises(manage.UserError, match="already belongs to Sam"):
        manage.edit_contact(conn, bo, other_handles=["sam@example.com"])


def test_groups_have_no_extra_handles(env):
    settings, conn, _ = env
    g = manage.add_contact(conn, "Fam", "iMessage;+;chat1", kind="group")
    with pytest.raises(manage.UserError, match="extra numbers are for people"):
        manage.set_other_handles(conn, g, ["+12065550101"])


def test_activity_and_last_contact_count_every_handle(env):
    settings, conn, fake = env
    _sam_messages(fake)
    sam = manage.add_contact(conn, "Sam", "+12065550101", other_handles=["sam@example.com"])
    chatdb.sync_activity(conn, settings, TODAY)
    chatdb.sync_stats(conn, settings)
    assert activity.contact_months(conn, sam, TODAY, 1) == [
        {"month": "2026-11", "sent": 3, "received": 4, "whatsapp": 0}]
    last = next(c for c in manage.list_contacts(conn) if c["id"] == sam)["last_contact"]
    assert last.startswith("2026-11-12")                   # the email conversation was later


def test_without_the_email_only_the_number_counts(env):
    settings, conn, fake = env
    _sam_messages(fake)
    sam = manage.add_contact(conn, "Sam", "+12065550101")
    chatdb.sync_activity(conn, settings, TODAY)
    assert activity.contact_months(conn, sam, TODAY, 1)[0]["received"] == 1


# ---------- new people show up right away ----------

def test_refresh_messages_and_its_note(env, tmp_path):
    settings, conn, fake = env
    _sam_messages(fake)
    manage.add_contact(conn, "Sam", "+12065550101")
    assert service.refresh_messages(conn, settings, TODAY) is None
    assert activity.report(conn, TODAY, 1)["people"][0]["total"] == 3
    gone = replace(settings, chat_db=tmp_path / "missing.db")
    assert "crm sync-stats" in service.refresh_messages(conn, gone, TODAY)


def test_report_warns_about_contacts_added_since_the_sync(env, capsys):
    settings, conn, fake = env
    manage.add_contact(conn, "Ada", "+12065550109")
    chatdb.sync_stats(conn, settings)
    conn.execute("UPDATE contact_stats SET synced_at = '2026-01-01 00:00:00'")
    conn.execute("INSERT INTO contact_stats (contact_id, synced_at) SELECT id, '2026-01-01 00:00:00' "
                 "FROM contacts WHERE id NOT IN (SELECT contact_id FROM contact_stats)")
    conn.commit()
    manage.add_contact(conn, "Bo", "+12065550102")       # created now, after that sync
    assert activity.added_since_sync(conn) == 2
    assert activity.report(conn, TODAY, 1)["added_since_sync"] == 2
    cli.main(["--today", "2026-11-29", "report"])
    assert "2 contact(s) added since the last sync show no activity yet" in capsys.readouterr().out


def test_cli_contact_add_syncs_and_also(env, capsys):
    settings, conn, fake = env
    _sam_messages(fake)
    assert cli.main(["--today", "2026-11-29", "contact", "add", "Sam", "+12065550101",
                     "--also", "sam@example.com"]) == 0
    assert activity.contact_months(conn, 1, TODAY, 1)[0]["sent"] == 3   # synced on add
    assert cli.main(["contact", "edit", "1", "--drop", "sam@example.com", "--also", "+12065550188"]) == 0
    assert manage.extra_handles(conn, 1) == ["+12065550188"]
    assert cli.main(["contact", "edit", "1", "--drop", "nope@example.com"]) == 1
    assert "isn't one of their other numbers" in capsys.readouterr().err
    cli.main(["contact", "list"])
    assert "+12065550101 +1" in capsys.readouterr().out


def test_vcard_import_keeps_every_handle_and_syncs(env, tmp_path):
    settings, conn, fake = env
    _sam_messages(fake)
    card = ("BEGIN:VCARD\nVERSION:3.0\nFN:Sam Rivera\nTEL;type=CELL:206-555-0101\n"
            "EMAIL:sam@example.com\nEND:VCARD\n")
    done = vcard.apply(conn, card, [0])
    sam = done["added"][0]["id"]
    assert manage.extra_handles(conn, sam) == ["sam@example.com"]
    f = tmp_path / "c.vcf"
    f.write_text(card.replace("Sam Rivera", "Sam R"))
    conn.execute("DELETE FROM contacts")
    conn.commit()
    assert cli.main(["--today", "2026-11-29", "import-vcard", str(f), "--yes"]) == 0
    sam = manage.list_contacts(conn)[0]["id"]
    assert activity.contact_months(conn, sam, TODAY, 1)[0] == {
        "month": "2026-11", "sent": 3, "received": 4, "whatsapp": 0}


def test_vcard_preview_matches_on_extra_handles(env):
    settings, conn, _ = env
    manage.add_contact(conn, "Sam", "+12065550101", other_handles=["sam@example.com"])
    card = "BEGIN:VCARD\nVERSION:3.0\nFN:Sam Rivera\nEMAIL:SAM@example.com\nEND:VCARD\n"
    [row] = vcard.preview(conn, card)["cards"]
    assert (row["status"], row["contact"]["name"]) == ("same", "Sam")


def test_api_other_handles_and_sync_note(env):
    settings, conn, fake = env
    _sam_messages(fake)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    made = client.post("/contacts", json={"name": "Sam", "handle": "+12065550101",
                                          "other_handles": ["sam@example.com"]}, headers=H).json()
    assert (made["other_handles"], made["sync_note"]) == (["sam@example.com"], None)
    listed = client.get("/contacts", headers=H).json()
    assert listed[0]["other_handles"] == ["sam@example.com"]
    edited = client.patch(f"/contacts/{made['id']}", json={"other_handles": []}, headers=H).json()
    assert edited["other_handles"] == []
    r = client.post("/contacts", json={"name": "X", "handle": "(206) 555-0101"}, headers=H)
    assert r.status_code == 400
