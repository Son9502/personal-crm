"""Tags on contacts, holidays given to tags, exclusions and per-holiday lead days."""

from datetime import date

import pytest

from crm import cli, config, db, manage, service, tags
from crm.errors import UserError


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


def _people(conn, *names):
    return [manage.add_contact(conn, n, f"+100{i}") for i, n in enumerate(names)]


def _holiday_occasions(conn, holiday="Christmas"):
    """{contact name: source} for everyone who gets the holiday."""
    return {r["name"]: r["source"] for r in conn.execute(
        "SELECT c.name, o.source FROM occasions o JOIN contacts c ON c.id = o.contact_id "
        "WHERE o.label = ?", (holiday,))}


# ---------- tags ----------

def test_tag_and_untag_contacts(env):
    _, conn = env
    a, b = _people(conn, "Alex", "Blair")
    assert tags.tag_contacts(conn, "family", [a, b])["tagged"] == 2
    assert tags.tag_contacts(conn, "Family", [a])["tagged"] == 0  # case-insensitive, no dupes
    assert [r["name"] for r in tags.members(conn, "FAMILY")] == ["Alex", "Blair"]
    assert tags.tags_by_contact(conn) == {a: ["family"], b: ["family"]}
    assert tags.untag_contacts(conn, "family", [b])["untagged"] == 1
    assert [r["name"] for r in tags.members(conn, "family")] == ["Alex"]


@pytest.mark.parametrize("name, error", [
    ("  ", "can't be empty"),
    ("a;b", "can't contain"),
    ("a,b", "can't contain"),
])
def test_tag_name_validation(env, name, error):
    _, conn = env
    [a] = _people(conn, "Alex")
    with pytest.raises(UserError, match=error):
        tags.tag_contacts(conn, name, [a])


def test_tagging_unknown_contact_is_refused_and_creates_nothing(env):
    _, conn = env
    with pytest.raises(UserError, match="No contact #99"):
        tags.tag_contacts(conn, "family", [99])
    assert tags.list_tags(conn) == []


def test_rename_and_delete_tag(env):
    _, conn = env
    a, b = _people(conn, "Alex", "Blair")
    tags.tag_contacts(conn, "work", [a])
    tags.tag_contacts(conn, "family", [b])
    with pytest.raises(UserError, match="already a tag"):
        tags.rename(conn, "work", "FAMILY")
    tags.rename(conn, "work", "coworkers")
    assert [r["name"] for r in tags.list_tags(conn)] == ["coworkers", "family"]
    tags.assign(conn, "Christmas", ["coworkers"])
    result = tags.delete(conn, "coworkers")
    assert (result["members"], result["removed"]) == (1, 1)
    assert _holiday_occasions(conn) == {}
    with pytest.raises(UserError, match="No tag"):
        tags.get(conn, "coworkers")


# ---------- holidays given to tags ----------

def test_assigned_holiday_reaches_everyone_with_the_tag_and_later_members(env):
    settings, conn = env
    a, b, c = _people(conn, "Alex Kim", "Blair", "Casey")
    tags.tag_contacts(conn, "family", [a, b])
    assert tags.assign(conn, "christmas", ["family"])["added"] == 2
    assert _holiday_occasions(conn) == {"Alex Kim": "tag", "Blair": "tag"}

    tags.tag_contacts(conn, "family", [c])  # tagged later: gets it too
    assert set(_holiday_occasions(conn)) == {"Alex Kim", "Blair", "Casey"}

    drafts = service.plan_drafts(conn, settings, date(2026, 12, 22))
    assert len(drafts) == 3
    body = conn.execute("SELECT body FROM outbox WHERE contact_id = ?", (a,)).fetchone()[0]
    assert body == "Merry Christmas, Alex! Hope you're doing well."


def test_contact_in_two_tags_gets_the_holiday_once(env):
    _, conn = env
    [a] = _people(conn, "Alex")
    tags.tag_contacts(conn, "family", [a])
    tags.tag_contacts(conn, "friends", [a])
    tags.assign(conn, "Christmas", ["family", "friends"])
    assert conn.execute("SELECT COUNT(*) FROM occasions").fetchone()[0] == 1
    tags.unassign(conn, "Christmas", ["family"])  # still given by friends
    assert _holiday_occasions(conn) == {"Alex": "tag"}


def test_untagging_takes_the_holiday_back_and_skips_pending_messages(env):
    settings, conn = env
    a, b = _people(conn, "Alex", "Blair")
    tags.tag_contacts(conn, "family", [a, b])
    tags.assign(conn, "Christmas", ["family"])
    old = service.plan_drafts(conn, settings, date(2025, 12, 23))
    conn.execute("UPDATE outbox SET status = 'sent'")  # last year's both went out
    pending = service.plan_drafts(conn, settings, date(2026, 12, 23))

    result = tags.untag_contacts(conn, "family", [a, b])
    assert (result["removed"], result["retired"]) == (2, 2)
    statuses = {r[0]: r[1] for r in conn.execute("SELECT id, status FROM outbox")}
    assert all(statuses[i] == "sent" for i in old)  # history kept
    assert all(statuses[i] == "skipped" for i in pending)


def test_direct_holiday_is_never_touched_by_tags(env):
    _, conn = env
    [a] = _people(conn, "Alex")
    manage.add_occasion(conn, a, "holiday", "Christmas")
    tags.tag_contacts(conn, "family", [a])
    tags.assign(conn, "Christmas", ["family"])
    tags.unassign(conn, "Christmas", ["family"])
    assert _holiday_occasions(conn) == {"Alex": "direct"}
    with pytest.raises(UserError, match="directly"):
        tags.exclude(conn, "Christmas", a)


def test_adding_a_tag_given_holiday_directly_keeps_it_after_the_tag_goes(env):
    _, conn = env
    [a] = _people(conn, "Alex")
    tags.tag_contacts(conn, "family", [a])
    tags.assign(conn, "Christmas", ["family"])
    [tag_oid] = [r[0] for r in conn.execute("SELECT id FROM occasions")]
    assert manage.add_occasion(conn, a, "holiday", "Christmas", lead_days=10) == tag_oid
    tags.untag_contacts(conn, "family", [a])
    assert _holiday_occasions(conn) == {"Alex": "direct"}
    assert manage.get_occasion(conn, tag_oid)["lead_days"] == 10


def test_unassign_a_tag_that_was_not_assigned(env):
    _, conn = env
    tags.tag_contacts(conn, "family", _people(conn, "Alex"))
    with pytest.raises(UserError, match="isn't given to family"):
        tags.unassign(conn, "Christmas", ["family"])


# ---------- exclusions ----------

def test_exclude_and_include(env):
    _, conn = env
    a, b = _people(conn, "Alex", "Blair")
    tags.tag_contacts(conn, "family", [a, b])
    tags.assign(conn, "Christmas", ["family"])
    assert tags.exclude(conn, "Christmas", b)["removed"] == 1
    assert _holiday_occasions(conn) == {"Alex": "tag"}
    tags.tag_contacts(conn, "friends", [b])
    tags.assign(conn, "Christmas", ["friends"])  # another tag still doesn't give it
    assert _holiday_occasions(conn) == {"Alex": "tag"}
    assert [r["name"] for r in tags.excluded(conn, manage.get_holiday(conn, "Christmas").id)] == [
        "Blair"]

    assert tags.include(conn, "Christmas", b)["added"] == 1
    assert set(_holiday_occasions(conn)) == {"Alex", "Blair"}
    with pytest.raises(UserError, match="isn't excluded"):
        tags.include(conn, "Christmas", b)


def test_removing_a_tag_given_occasion_excludes_instead(env):
    settings, conn = env
    [a] = _people(conn, "Alex")
    tags.tag_contacts(conn, "family", [a])
    tags.assign(conn, "Christmas", ["family"])
    [oid] = [r[0] for r in conn.execute("SELECT id FROM occasions")]
    manage.remove_occasion(conn, oid)
    assert service.plan_drafts(conn, settings, date(2026, 12, 23)) == []  # sync doesn't re-add
    assert _holiday_occasions(conn) == {}


# ---------- lead days ----------

def test_holiday_lead_days_default_and_per_person_override(env):
    settings, conn = env
    a, b, c = _people(conn, "Alex", "Blair", "Casey")
    manage.edit_holiday(conn, "Christmas", lead_days=7)
    tags.tag_contacts(conn, "family", [a, b])
    tags.assign(conn, "Christmas", ["family"])
    oid_c = manage.add_occasion(conn, c, "holiday", "Christmas")  # direct: holiday's default
    lead = {r["contact_id"]: r["lead_days"] for r in conn.execute("SELECT * FROM occasions")}
    assert lead == {a: 7, b: 7, c: 7}

    oid_b = conn.execute("SELECT id FROM occasions WHERE contact_id = ?", (b,)).fetchone()[0]
    manage.edit_occasion(conn, oid_b, lead_days=14)  # per-person override
    manage.edit_holiday(conn, "Christmas", lead_days=5)  # moves only those on the old default
    lead = {r["contact_id"]: r["lead_days"] for r in conn.execute("SELECT * FROM occasions")}
    assert lead == {a: 5, b: 14, c: 5}
    assert manage.get_occasion(conn, oid_c)["lead_days"] == 5

    assert len(service.plan_drafts(conn, settings, date(2026, 12, 11))) == 1  # Blair, 14 days
    with pytest.raises(UserError, match="between 0 and 365"):
        manage.edit_holiday(conn, "Christmas", lead_days=400)


def test_new_holiday_lead_days(env):
    _, conn = env
    [a] = _people(conn, "Alex")
    manage.add_holiday(conn, "Pi Day", date_value="03-14", lead_days=1)
    oid = manage.add_occasion(conn, a, "holiday", "Pi Day")
    assert manage.get_occasion(conn, oid)["lead_days"] == 1
    assert manage.get_occasion(conn, manage.add_occasion(conn, a, "birthday", "03-14"))[
        "lead_days"] == 3


# ---------- CSV and CLI ----------

def test_csv_tags_column(env, tmp_path):
    _, conn = env
    tags.assign(conn, "Thanksgiving", ["family"])
    csv = tmp_path / "c.csv"
    csv.write_text("name,kind,handle,birthday,anniversary,holidays,tags,notes\n"
                   "Alex,person,+1001,,,,family; friends,\n"
                   "Blair,person,+1002,,,Christmas,,\n")
    service.import_csv(conn, csv)
    assert sorted(r["name"] for r in tags.members(conn, "family")) == ["Alex"]
    assert [r["name"] for r in tags.members(conn, "friends")] == ["Alex"]
    assert _holiday_occasions(conn, "Thanksgiving") == {"Alex": "tag"}

    csv.write_text("name,kind,handle,birthday,anniversary,holidays,tags,notes\n"
                   "Alex,person,+1001,,,,,\n")  # re-import without tags removes nothing
    service.import_csv(conn, csv)
    assert [r["name"] for r in tags.members(conn, "family")] == ["Alex"]


def test_cli_tag_round_trip(env, capsys):
    _, conn = env
    assert cli.main(["contact", "add", "Alex", "+1001", "--tag", "family"]) == 0
    assert cli.main(["contact", "add", "Blair", "+1002"]) == 0
    assert cli.main(["tag", "add", "family", "2"]) == 0
    capsys.readouterr()

    assert cli.main(["holiday", "assign", "Christmas", "--tag", "family"]) == 0
    assert "Christmas: given to 2 contact(s)" in capsys.readouterr().out
    assert cli.main(["tag", "list"]) == 0
    assert "family" in (out := capsys.readouterr().out) and "holidays: Christmas" in out
    assert cli.main(["contact", "list", "--tag", "family"]) == 0
    assert "[family]" in capsys.readouterr().out

    assert cli.main(["occasion", "list"]) == 0
    assert "(via tag)" in capsys.readouterr().out
    assert cli.main(["occasion", "remove", "1"]) == 0
    assert "now excluded from Christmas" in capsys.readouterr().out
    assert cli.main(["holiday", "show", "Christmas"]) == 0
    out = capsys.readouterr().out
    assert "tags: family" in out and "excluded" in out and "via tag" in out

    assert cli.main(["tag", "remove", "family", "2"]) == 0
    assert "holidays taken from 1" in capsys.readouterr().out
    assert cli.main(["tag", "remove", "nope", "1"]) == 1
    assert "No tag 'nope'" in capsys.readouterr().err


def test_cli_contact_list_sorting(env, capsys):
    _, conn = env
    a, b, c = _people(conn, "Casey", "Alex", "Blair")
    conn.execute("INSERT INTO contact_stats (contact_id, last_sent_at) VALUES (?, '2026-11-01 10:00:00')", (a,))
    conn.execute("INSERT INTO contact_stats (contact_id, last_received_at) VALUES (?, '2026-11-20 10:00:00')", (c,))
    conn.commit()

    def names(*args):
        assert cli.main(["contact", "list", *args]) == 0
        return [line.split()[1] for line in capsys.readouterr().out.splitlines()]

    assert names() == ["Alex", "Blair", "Casey"]
    assert names("--sort", "id") == ["Casey", "Alex", "Blair"]
    assert names("--sort", "recent") == ["Blair", "Casey", "Alex"]  # never-synced last
