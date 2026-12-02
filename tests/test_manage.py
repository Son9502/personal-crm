"""Contact and occasion management. Unencrypted temp DB, dry-run."""

from datetime import date
from pathlib import Path

import pytest

from crm import cli, config, db, manage, service
from crm.manage import UserError

EXAMPLE_CSV = Path(__file__).parent.parent / "contacts.example.csv"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_OLLAMA_MODEL", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _outbox(conn, outbox_id):
    return conn.execute("SELECT * FROM outbox WHERE id = ?", (outbox_id,)).fetchone()


# ---------- contacts ----------

def test_add_contact_and_birthday_gets_drafted(env):
    settings, conn = env
    cid = manage.add_contact(conn, "Sam Rivera", "+12065550199", notes="Gym buddy")
    manage.add_occasion(conn, cid, "birthday", "1990-06-02")
    [draft] = service.plan_drafts(conn, settings, date(2027, 5, 31))
    assert _outbox(conn, draft)["body"] == "Happy birthday, Sam! Hope it's a great one 🎉"


def test_duplicate_handle_is_refused(env):
    _, conn = env
    manage.add_contact(conn, "Sam Rivera", "+12065550199")
    with pytest.raises(UserError, match="already belongs to Sam Rivera"):
        manage.add_contact(conn, "Someone Else", "+12065550199")


def test_changing_handle_keeps_the_same_contact(env):
    # Re-importing a CSV with a new number would create a second contact; edit doesn't
    settings, conn = env
    service.import_csv(conn, EXAMPLE_CSV)
    alex = conn.execute("SELECT id FROM contacts WHERE name = 'Alex Kim'").fetchone()[0]
    manage.edit_contact(conn, alex, handle="+12065550111")
    assert conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0] == 3
    assert manage.get_contact(conn, alex)["handle"] == "+12065550111"
    # occasions stay attached
    assert len(manage.list_occasions(conn, alex)) == 3


def test_edit_contact_cant_take_another_contacts_handle(env):
    _, conn = env
    a = manage.add_contact(conn, "A", "+1001")
    manage.add_contact(conn, "B", "+1002")
    with pytest.raises(UserError, match="already belongs to B"):
        manage.edit_contact(conn, a, handle="+1002")


def test_clear_notes_with_empty_string(env):
    _, conn = env
    cid = manage.add_contact(conn, "A", "+1001", notes="old")
    manage.edit_contact(conn, cid, notes="")
    assert manage.get_contact(conn, cid)["notes"] is None


def test_remove_contact_cascades(env):
    settings, conn = env
    service.import_csv(conn, EXAMPLE_CSV)
    service.plan_drafts(conn, settings, date(2026, 12, 22))
    alex = conn.execute("SELECT id FROM contacts WHERE name = 'Alex Kim'").fetchone()[0]
    counts = manage.remove_contact(conn, alex)
    assert counts == {"name": "Alex Kim", "occasions": 3, "messages": 1}
    assert conn.execute("SELECT COUNT(*) FROM occasions WHERE contact_id = ?", (alex,)).fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM outbox WHERE contact_id = ?", (alex,)).fetchone()[0] == 0


def test_unknown_contact(env):
    _, conn = env
    with pytest.raises(UserError, match="No contact #99"):
        manage.edit_contact(conn, 99, name="X")


# ---------- occasions ----------

def test_add_holiday_by_name(env):
    _, conn = env
    cid = manage.add_contact(conn, "A", "+1001")
    oid = manage.add_occasion(conn, cid, "holiday", "Christmas")
    occ = manage.get_occasion(conn, oid)
    assert (occ["label"], occ["month"], occ["day"]) == ("Christmas", 12, 25)


@pytest.mark.parametrize(
    "kind,when,label,error",
    [
        ("holiday", "Festivus", None, "No holiday"),
        ("birthday", None, None, "needs a date"),
        ("birthday", "04-31", None, "Bad date"),
        ("custom", "06-01", None, "needs a --label"),
    ],
)
def test_add_occasion_validation(env, kind, when, label, error):
    _, conn = env
    cid = manage.add_contact(conn, "A", "+1001")
    with pytest.raises(UserError, match=error):
        manage.add_occasion(conn, cid, kind, when, label=label)


def test_duplicate_occasion_is_refused(env):
    _, conn = env
    cid = manage.add_contact(conn, "A", "+1001")
    manage.add_occasion(conn, cid, "birthday", "03-14")
    with pytest.raises(UserError, match="already has a birthday"):
        manage.add_occasion(conn, cid, "birthday", "03-15")


def test_lead_days_bounds(env):
    _, conn = env
    cid = manage.add_contact(conn, "A", "+1001")
    with pytest.raises(UserError, match="Lead days"):
        manage.add_occasion(conn, cid, "birthday", "03-14", lead_days=-1)


def test_custom_occasion_with_template(env):
    settings, conn = env
    cid = manage.add_contact(conn, "Sam Rivera", "+1001")
    manage.add_occasion(conn, cid, "custom", "06-01", label="Graduation",
                        lead_days=1, template="Congrats on your {label}, {first}!")
    [draft] = service.plan_drafts(conn, settings, date(2027, 5, 31))
    assert _outbox(conn, draft)["body"] == "Congrats on your Graduation, Sam!"


def test_changing_date_skips_approved_message_and_redrafts(env):
    # The key safety case: an approved birthday message must not go out on the old date
    settings, conn = env
    cid = manage.add_contact(conn, "Sam Rivera", "+1001")
    oid = manage.add_occasion(conn, cid, "birthday", "06-02")
    [old] = service.plan_drafts(conn, settings, date(2027, 5, 31))
    service.set_status(conn, old, "approved")

    assert manage.edit_occasion(conn, oid, when="06-03") == 1
    assert (_outbox(conn, old)["status"], _outbox(conn, old)["error"]) == ("skipped", "occasion date changed")
    assert service.send_due(conn, settings, date(2027, 6, 2))[:2] == (0, 0)

    [new] = service.plan_drafts(conn, settings, date(2027, 5, 31))
    assert _outbox(conn, new)["send_on"] == "2027-06-03"


def test_editing_lead_days_keeps_pending_messages(env):
    settings, conn = env
    cid = manage.add_contact(conn, "A", "+1001")
    oid = manage.add_occasion(conn, cid, "birthday", "06-02")
    [draft] = service.plan_drafts(conn, settings, date(2027, 5, 31))
    assert manage.edit_occasion(conn, oid, lead_days=7) == 0
    assert _outbox(conn, draft)["status"] == "draft"


def test_holiday_date_and_label_are_fixed(env):
    _, conn = env
    cid = manage.add_contact(conn, "A", "+1001")
    oid = manage.add_occasion(conn, cid, "holiday", "Christmas")
    with pytest.raises(UserError, match="crm holiday edit"):
        manage.edit_occasion(conn, oid, when="12-26")
    with pytest.raises(UserError, match="Remove and re-add"):
        manage.edit_occasion(conn, oid, label="New Year")


def test_remove_occasion_skips_pending_and_keeps_sent_history(env):
    settings, conn = env
    cid = manage.add_contact(conn, "A", "+1001")
    oid = manage.add_occasion(conn, cid, "birthday", "06-02")
    [draft] = service.plan_drafts(conn, settings, date(2027, 5, 31))
    sent = conn.execute(
        "INSERT INTO outbox (contact_id, occasion_id, send_on, body, status) "
        "VALUES (?, ?, '2026-06-02', 'last year', 'sent')", (cid, oid),
    ).lastrowid
    conn.commit()

    assert manage.remove_occasion(conn, oid) == 1
    assert _outbox(conn, draft)["status"] == "skipped"
    assert _outbox(conn, sent)["status"] == "sent"


# ---------- CLI ----------

def test_cli_round_trip(env, capsys):
    _, conn = env
    assert cli.main(["contact", "add", "Sam Rivera", "+12065550199", "--notes", "Gym buddy"]) == 0
    assert cli.main(["occasion", "add", "1", "birthday", "06-02"]) == 0
    assert cli.main(["occasion", "add", "1", "holiday", "Christmas"]) == 0
    assert cli.main(["contact", "edit", "1", "--handle", "+12065550100"]) == 0
    assert cli.main(["contact", "list"]) == 0
    assert cli.main(["occasion", "list", "--contact", "1"]) == 0
    out = capsys.readouterr().out
    assert "+12065550100" in out and "2 occasion(s)" in out and "Christmas" in out


def test_cli_errors_are_short_messages(env, capsys):
    assert cli.main(["occasion", "add", "99", "birthday", "06-02"]) == 1
    assert "Error: No contact #99" in capsys.readouterr().err


def test_cli_remove_needs_yes_when_not_interactive(env, capsys, monkeypatch):
    cli.main(["contact", "add", "Sam", "+1001"])
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert cli.main(["contact", "remove", "1"]) == 1
    assert "--yes" in capsys.readouterr().err
    assert cli.main(["contact", "remove", "1", "--yes"]) == 0


# ---------- nicknames ----------

def test_nickname_is_used_for_first(env):
    settings, conn = env
    rob = manage.add_contact(conn, "Robert Smith", "+1001", nickname=" Rob ")
    mary = manage.add_contact(conn, "Mary Ann Lee", "+1002")
    for cid in (rob, mary):
        manage.add_occasion(conn, cid, "birthday", "06-02")
    manage.edit_contact(conn, mary, nickname="Mary Ann")
    service.plan_drafts(conn, settings, date(2027, 5, 31))
    bodies = {r[0]: r[1] for r in conn.execute("SELECT contact_id, body FROM outbox")}
    assert bodies[rob] == "Happy birthday, Rob! Hope it's a great one 🎉"
    assert bodies[mary] == "Happy birthday, Mary Ann! Hope it's a great one 🎉"

    manage.edit_contact(conn, rob, nickname="")  # clears
    assert manage.get_contact(conn, rob)["nickname"] is None


def test_group_nickname_replaces_everyone(env):
    settings, conn = env
    gid = manage.add_contact(conn, "Family Chat", "iMessage;+;chat1", kind="group", nickname="fam")
    manage.add_occasion(conn, gid, "holiday", "Christmas")
    service.plan_drafts(conn, settings, date(2026, 12, 23))
    body = conn.execute("SELECT body FROM outbox").fetchone()[0]
    assert body == "Merry Christmas, fam! Hope you're doing well."


def test_csv_nickname_column(env, tmp_path):
    _, conn = env
    csv = tmp_path / "c.csv"
    csv.write_text("name,nickname,kind,handle\nRobert Smith,Rob,person,+1001\n")
    service.import_csv(conn, csv)
    assert manage.list_contacts(conn)[0]["nickname"] == "Rob"
    csv.write_text("name,kind,handle\nRobert Smith,person,+1001\n")  # no column: kept
    service.import_csv(conn, csv)
    assert manage.list_contacts(conn)[0]["nickname"] == "Rob"
    csv.write_text("name,nickname,kind,handle\nRobert Smith,,person,+1001\n")  # blank: cleared
    service.import_csv(conn, csv)
    assert manage.list_contacts(conn)[0]["nickname"] is None


def test_cli_nickname(env, capsys):
    assert cli.main(["contact", "add", "Robert Smith", "+1001", "--nickname", "Rob"]) == 0
    assert cli.main(["contact", "list"]) == 0
    assert "Robert Smith (Rob)" in capsys.readouterr().out
    assert cli.main(["contact", "edit", "1", "--nickname", "Bobby"]) == 0
    assert cli.main(["contact", "list"]) == 0
    assert "Robert Smith (Bobby)" in capsys.readouterr().out


def test_group_chats_get_no_birthday_or_anniversary(env):
    _, conn = env
    g = manage.add_contact(conn, "The Fam", "iMessage;+;chat1", kind="group")
    for kind in ("birthday", "anniversary"):
        with pytest.raises(manage.UserError, match="Group chats don't have"):
            manage.add_occasion(conn, g, kind, "03-14")
    assert manage.add_occasion(conn, g, "custom", "06-01", label="Reunion")
