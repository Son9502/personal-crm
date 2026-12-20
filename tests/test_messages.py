"""Written messages and which one each person gets: personal > tag > pool > default."""

import random
from datetime import date

import pytest

from crm import cli, config, db, manage, messages, service, tags
from crm.errors import UserError

XMAS_EVE_EVE = date(2026, 12, 22)  # Christmas inside the default 3-day lead window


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


def _person(conn, name, handle, *tag_names, holiday="Christmas"):
    cid = manage.add_contact(conn, name, handle)
    for t in tag_names:
        tags.tag_contacts(conn, t, [cid])
    if holiday:
        manage.add_occasion(conn, cid, "holiday", holiday)
    return cid


def _draft(conn, settings, contact_id, today=XMAS_EVE_EVE):
    service.plan_drafts(conn, settings, today)
    return conn.execute(
        "SELECT * FROM outbox WHERE contact_id = ? ORDER BY id DESC", (contact_id,)
    ).fetchone()


# ---------- priority ----------

def test_default_when_nothing_is_written(env):
    settings, conn = env
    cid = _person(conn, "Sam Rivera", "+1001")
    row = _draft(conn, settings, cid)
    assert (row["source"], row["body"], row["note"]) == (
        "default", "Merry Christmas, Sam! Hope you're doing well.", None)


def test_priority_personal_then_tag_then_pool(env):
    settings, conn = env
    mom = _person(conn, "Mom Smith", "+1001", "family")
    alex = _person(conn, "Alex Kim", "+1002", "family")
    pat = _person(conn, "Pat Lee", "+1003", "coworkers")
    messages.add(conn, "Christmas", "Love you Mom!", contact_id=mom)
    messages.add(conn, "Christmas", "Merry Christmas, {first}! Dinner soon?", tag="family")
    messages.add(conn, "Christmas", "Happy holidays, {first}!", pool=True)

    assert (_draft(conn, settings, mom)["source"], _draft(conn, settings, mom)["body"]) == (
        "personal", "Love you Mom!")
    row = _draft(conn, settings, alex)
    assert (row["source"], row["body"]) == ("tag", "Merry Christmas, Alex! Dinner soon?")
    row = _draft(conn, settings, pat)
    assert (row["source"], row["body"]) == ("pool", "Happy holidays, Pat!")


def test_occasion_template_counts_as_personal_and_beats_tags(env):
    settings, conn = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    tags.tag_contacts(conn, "family", [cid])
    manage.add_occasion(conn, cid, "holiday", "Christmas", template="Custom for {first}")
    messages.add(conn, "Christmas", "Tag text", tag="family")
    row = _draft(conn, settings, cid)
    assert (row["source"], row["body"]) == ("personal", "Custom for Sam")


def test_year_specific_message_wins_that_year_only(env):
    settings, conn = env
    cid = _person(conn, "Sam", "+1001")
    messages.add(conn, "Christmas", "Every year", contact_id=cid)
    messages.add(conn, "Christmas", "Just 2026", contact_id=cid, year=2026)
    assert _draft(conn, settings, cid)["body"] == "Just 2026"
    assert _draft(conn, settings, cid, date(2027, 12, 22))["body"] == "Every year"


def test_message_for_another_year_is_ignored(env):
    settings, conn = env
    cid = _person(conn, "Sam", "+1001", "family")
    messages.add(conn, "Christmas", "2025 only", tag="family", year=2025)
    assert _draft(conn, settings, cid)["source"] == "default"


def test_messages_are_reused_every_year_and_edits_apply_to_new_drafts(env):
    settings, conn = env
    cid = _person(conn, "Sam", "+1001")
    mid = messages.add(conn, "Christmas", "Merry Christmas, {first}!", contact_id=cid)
    first = _draft(conn, settings, cid)
    messages.edit(conn, mid, "Merry Christmas again, {first}!")
    assert service.get_message(conn, first["id"])["body"] == "Merry Christmas, Sam!"  # kept
    # Same message, new text: the draft isn't changed, but it's offered for redraft
    assert messages.stale_drafts(conn, manage.get_holiday(conn, "Christmas").id) == [first["id"]]
    assert _draft(conn, settings, cid, date(2027, 12, 22))["body"] == "Merry Christmas again, Sam!"


def test_pool_pick_is_random_among_the_holidays_messages(env):
    settings, conn = env
    for i in range(6):
        _person(conn, f"P{i}", f"+100{i}")
    messages.add(conn, "Christmas", "A {first}", pool=True)
    messages.add(conn, "Christmas", "B {first}", pool=True)
    messages.add(conn, "New Year", "Not this holiday", pool=True)
    service.plan_drafts(conn, settings, XMAS_EVE_EVE, rng=random.Random(1))
    bodies = {r["body"][0] for r in conn.execute("SELECT body FROM outbox")}
    assert bodies == {"A", "B"}  # seeded: both get used, never the New Year one


def test_default_drafts_only_are_reworded(env, monkeypatch):
    settings, conn = env
    from dataclasses import replace

    from crm import prefs
    settings = replace(settings, ollama_model="llama3.2:3b")
    prefs.save(conn, {"reword_drafts": "on"})            # off by default: see test_improve.py
    calls = []
    monkeypatch.setattr("crm.drafts.polish_with_llm",
                        lambda body, *a: calls.append(body) or body + " (polished)")
    sam = _person(conn, "Sam", "+1001")
    pat = _person(conn, "Pat", "+1002")
    messages.add(conn, "Christmas", "Written for Pat", contact_id=pat)
    service.plan_drafts(conn, settings, XMAS_EVE_EVE)
    assert _draft(conn, settings, sam)["body"].endswith("(polished)")
    assert _draft(conn, settings, pat)["body"] == "Written for Pat"
    assert len(calls) == 1


def test_birthdays_are_unchanged(env):
    settings, conn = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    manage.add_occasion(conn, cid, "birthday", "12-24")
    row = _draft(conn, settings, cid)
    assert (row["source"], row["body"]) == ("default", "Happy birthday, Sam! Hope it's a great one 🎉")


# ---------- tag ties ----------

def test_tag_tie_uses_alphabetical_first_and_flags_it(env):
    settings, conn = env
    cid = _person(conn, "Alex", "+1001", "friends", "Family")
    messages.add(conn, "Christmas", "From friends", tag="friends")
    messages.add(conn, "Christmas", "From family", tag="Family")
    row = _draft(conn, settings, cid)
    assert row["body"] == "From family"
    assert "several tags have a message (Family, friends); used Family" in row["note"]
    assert f"crm message choose {row['id']} <tag>" in service.show_note(row["note"], row["id"])


def test_choose_switches_the_draft_and_is_remembered(env):
    settings, conn = env
    cid = _person(conn, "Alex", "+1001", "family", "friends")
    messages.add(conn, "Christmas", "From family", tag="family")
    messages.add(conn, "Christmas", "From friends", tag="friends")
    row = _draft(conn, settings, cid)
    service.set_status(conn, row["id"], "approved")

    assert messages.choose(conn, row["id"], "friends", settings) == "From friends"
    after = service.get_message(conn, row["id"])
    assert (after["status"], after["note"], after["source"]) == ("draft", None, "tag")
    assert _draft(conn, settings, cid, date(2027, 12, 22))["body"] == "From friends"  # remembered


@pytest.mark.parametrize("tag, error", [
    ("coworkers", "isn't tagged coworkers"),
    ("friends", "friends has no message"),
    ("nope", "No tag"),
])
def test_choose_validation(env, tag, error):
    settings, conn = env
    cid = _person(conn, "Alex", "+1001", "family", "friends")
    tags.tag_contacts(conn, "coworkers", [manage.add_contact(conn, "Other", "+1009")])
    messages.add(conn, "Christmas", "From family", tag="family")
    row = _draft(conn, settings, cid)
    with pytest.raises(UserError, match=error):
        messages.choose(conn, row["id"], tag, settings)


# ---------- wants a personal message ----------

def test_wants_personal_flags_the_draft_until_one_is_written(env):
    settings, conn = env
    cid = _person(conn, "Jo Park", "+1001", "family")
    manage.edit_contact(conn, cid, wants_personal=True)
    messages.add(conn, "Christmas", "Family text", tag="family")
    row = _draft(conn, settings, cid)
    assert row["source"] == "tag" and "wants a personal message" in row["note"]
    assert f'crm message add "Christmas" "..." --contact {cid}' in row["note"]

    messages.add(conn, "Christmas", "Just for Jo", contact_id=cid)
    holiday_id = manage.get_holiday(conn, "Christmas").id
    assert messages.stale_drafts(conn, holiday_id) == [row["id"]]
    assert messages.redraft(conn, row["id"], settings) == "Just for Jo"
    assert service.get_message(conn, row["id"])["note"] is None


# ---------- redraft and stale drafts ----------

def test_redraft_rules(env):
    settings, conn = env
    cid = _person(conn, "Sam", "+1001")
    row = _draft(conn, settings, cid)
    conn.execute("UPDATE outbox SET status = 'sent' WHERE id = ?", (row["id"],))
    with pytest.raises(UserError, match="only unsent"):
        messages.redraft(conn, row["id"], settings)
    with pytest.raises(UserError, match="No message #99"):
        messages.redraft(conn, 99, settings)


def test_stale_drafts_ignore_a_pool_pick_still_in_the_pool(env):
    settings, conn = env
    cid = _person(conn, "Sam", "+1001")
    messages.add(conn, "Christmas", "Pool one", pool=True)
    row = _draft(conn, settings, cid)
    hid = manage.get_holiday(conn, "Christmas").id
    messages.add(conn, "Christmas", "Pool two", pool=True)
    assert messages.stale_drafts(conn, hid) == []
    messages.remove(conn, row["message_id"])
    assert messages.stale_drafts(conn, hid) == [row["id"]]


def test_editing_a_message_flags_drafts_that_used_it(env):
    """Same message, new wording: drafts made before the edit are offered for redraft;
    redrafting or editing the draft by hand settles it; approving doesn't."""
    settings, conn = env
    cid = _person(conn, "Sam", "+1001", "family")
    mid = messages.add(conn, "Christmas", "Old {first}", tag="family")
    row = _draft(conn, settings, cid)
    hid = manage.get_holiday(conn, "Christmas").id
    assert messages.stale_drafts(conn, hid) == []

    messages.edit(conn, mid, "New {first}")
    assert messages.stale_drafts(conn, hid) == [row["id"]]
    assert service.set_status(conn, row["id"], "approved")
    assert messages.stale_drafts(conn, hid) == [row["id"]]  # approving old text doesn't settle it
    assert messages.redraft(conn, row["id"], settings) == "New Sam"
    assert messages.stale_drafts(conn, hid) == []

    messages.edit(conn, mid, "Newer {first}")
    assert service.edit_body(conn, row["id"], "My own words")
    assert messages.stale_drafts(conn, hid) == []  # you wrote it after the edit: left alone


def test_editing_a_pool_message_flags_drafts_that_picked_it(env):
    settings, conn = env
    cid = _person(conn, "Sam", "+1001")
    mid = messages.add(conn, "Christmas", "Pool one", pool=True)
    row = _draft(conn, settings, cid)
    hid = manage.get_holiday(conn, "Christmas").id
    messages.edit(conn, mid, "Pool one, reworded")
    assert messages.stale_drafts(conn, hid) == [row["id"]]


def test_drafts_remember_the_message_version(env):
    settings, conn = env
    cid = _person(conn, "Sam", "+1001", "family")
    mid = messages.add(conn, "Christmas", "Old {first}", tag="family")
    messages.edit(conn, mid, "Newer {first}")
    row = _draft(conn, settings, cid)
    assert (row["body"], row["message_version"]) == ("Newer Sam", 2)
    assert messages.stale_drafts(conn, manage.get_holiday(conn, "Christmas").id) == []


# ---------- writing messages ----------

@pytest.mark.parametrize("kwargs, error", [
    ({"body": "x"}, "Say who it's for"),
    ({"body": "x", "pool": True, "tag": "family"}, "Say who it's for"),
    ({"body": "  ", "pool": True}, "can't be empty"),
    ({"body": "Hi {nmae}", "pool": True}, "Unknown placeholder {nmae}"),
    ({"body": "Hi {first", "pool": True}, "Unmatched"),
    ({"body": "x", "tag": "nope"}, "No tag 'nope'"),
    ({"body": "x", "contact_id": 99}, "No contact #99"),
    ({"body": "x", "pool": True, "year": 1999}, "between 2000 and 2100"),
])
def test_add_validation(env, kwargs, error):
    _, conn = env
    with pytest.raises(UserError, match=error):
        messages.add(conn, "Christmas", **kwargs)


def test_one_personal_message_per_contact_holiday_and_year(env):
    _, conn = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    mid = messages.add(conn, "Christmas", "One", contact_id=cid)
    with pytest.raises(UserError, match=f"already has a Christmas message for every year \\(#{mid}\\)"):
        messages.add(conn, "Christmas", "Two", contact_id=cid)
    messages.add(conn, "Christmas", "2026 one", contact_id=cid, year=2026)  # different year: ok
    messages.add(conn, "New Year", "Other holiday", contact_id=cid)
    messages.add(conn, "Christmas", "Pool can repeat", pool=True)
    messages.add(conn, "Christmas", "Pool can repeat", pool=True)


def test_literal_braces_and_list_filters(env):
    _, conn = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    tags.tag_contacts(conn, "family", [cid])
    messages.add(conn, "Christmas", "Use {{braces}}", pool=True)
    messages.add(conn, "Christmas", "Mine", contact_id=cid)
    messages.add(conn, "New Year", "Fam", tag="family")
    assert [r["scope"] for r in messages.list_messages(conn, holiday="Christmas")] == [
        "personal", "pool"]
    assert [r["body"] for r in messages.list_messages(conn, tag="family")] == ["Fam"]
    assert [r["body"] for r in messages.list_messages(conn, contact_id=cid)] == ["Mine"]


def test_removing_a_tag_or_contact_removes_their_messages(env):
    _, conn = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    tags.tag_contacts(conn, "family", [cid])
    messages.add(conn, "Christmas", "Fam", tag="family")
    messages.add(conn, "Christmas", "Mine", contact_id=cid)
    tags.delete(conn, "family")
    manage.remove_contact(conn, cid)
    assert messages.list_messages(conn) == []


# ---------- CLI ----------

def test_cli_messages_round_trip(env, capsys):
    _, conn = env
    cid = _person(conn, "Jo Park", "+1001")
    assert cli.main(["contact", "edit", str(cid), "--wants-personal"]) == 0
    assert cli.main(["contact", "list"]) == 0
    assert "wants personal" in capsys.readouterr().out

    assert cli.main(["--today", "2026-12-22", "plan"]) == 0
    out = capsys.readouterr().out
    assert "[default]" in out and "* wants a personal message" in out

    assert cli.main(["message", "add", "Christmas", "Merry Christmas Jo!", "--contact",
                     str(cid)]) == 0
    out = capsys.readouterr().out
    assert "Added message #1" in out and "crm redraft 1" in out
    assert cli.main(["redraft", "1"]) == 0
    assert "#1: Merry Christmas Jo!" in capsys.readouterr().out
    assert cli.main(["outbox"]) == 0
    out = capsys.readouterr().out
    assert "(personal)" in out and "*" not in out

    assert cli.main(["message", "list"]) == 0
    assert "#1 Jo Park" in capsys.readouterr().out
    assert cli.main(["message", "add", "Christmas", "x", "--contact", "9"]) == 1
    assert "No contact #9" in capsys.readouterr().err

    other = manage.add_contact(conn, "Pat", "+1002")
    assert cli.main(["message", "add", "Christmas", "For Pat", "--contact", str(other)]) == 0
    assert "doesn't get this holiday yet" in capsys.readouterr().out

