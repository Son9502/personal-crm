"""The placeholders filled from what Carmen knows ({partner} {kids} {age} {nth} {years_known}
{met_at}), and messages that need one someone doesn't have: never used for them."""

from datetime import date

import pytest

from crm import config, connections, db, drafts, events, family, manage, messages, service, tags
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


def _draft(conn, settings, cid, today=XMAS_EVE_EVE):
    service.plan_drafts(conn, settings, today)
    return conn.execute("SELECT * FROM outbox WHERE contact_id = ? ORDER BY id DESC", (cid,)).fetchone()


def _family(conn, cid):
    """Maya: partner Sam (a contact, nickname Sammy), kids Ava, Leo and Mia (names only)."""
    sam = manage.add_contact(conn, "Samuel Rivera", "+1009", nickname="Sammy")
    family.add(conn, cid, "wife", other_id=sam)
    for kid in ("Ava Chen", "Leo", "Mia Chen"):
        family.add(conn, cid, "daughter" if kid != "Leo" else "son", name=kid)


# ---------- the values ----------

@pytest.mark.parametrize("n,want", [(1, "1st"), (2, "2nd"), (3, "3rd"), (4, "4th"), (11, "11th"), (12, "12th"),
                                    (13, "13th"), (21, "21st"), (22, "22nd"), (30, "30th"), (101, "101st"),
                                    (111, "111th"), (112, "112th")])
def test_ordinals(n, want):
    assert drafts.ordinal(n) == want


def test_facts_from_family_birthday_and_how_you_met(env):
    _, conn = env
    maya = manage.add_contact(conn, "Maya Chen", "+1001")
    _family(conn, maya)
    manage.add_occasion(conn, maya, "birthday", "1996-12-30")
    connections.set_how_met(conn, maya, XMAS_EVE_EVE, place="UW", on="2019-09-23")
    assert drafts.facts(conn, maya, date(2026, 12, 25)) == {
        "partner": "Sammy",                  # a contact: their nickname, like {first}
        "kids": "Ava, Leo and Mia",          # first names, in the order you added them
        "age": "29",                         # turns 30 on the 30th
        "years_known": "7", "met_at": "UW", "term": ""}
    assert drafts.facts(conn, maya, date(2026, 12, 30))["age"] == "30"
    assert drafts.facts(conn, maya, date(2026, 9, 22))["years_known"] == "6"   # the day before
    assert drafts.facts(conn, maya, date(2026, 9, 23))["years_known"] == "7"


def test_what_isnt_known_is_empty(env):
    _, conn = env
    kofi = manage.add_contact(conn, "Kofi Mensah", "+1002")
    manage.add_occasion(conn, kofi, "birthday", "12-30")              # no year: no age
    assert drafts.facts(conn, kofi, XMAS_EVE_EVE) == dict.fromkeys(
        ("partner", "kids", "age", "years_known", "met_at", "term"), "")
    group = manage.add_contact(conn, "Book club", "iMessage;+;chat1", kind="group")
    assert set(drafts.facts(conn, group, XMAS_EVE_EVE).values()) == {""}
    assert drafts.facts(conn, 999, XMAS_EVE_EVE)["partner"] == ""


def test_one_kid_two_kids_two_partners_and_a_leap_day(env):
    _, conn = env
    jo = manage.add_contact(conn, "Jo", "+1003")
    family.add(conn, jo, "son", name="Leo")
    assert drafts.facts(conn, jo, XMAS_EVE_EVE)["kids"] == "Leo"
    family.add(conn, jo, "daughter", name="Ava")
    family.add(conn, jo, "partner", name="Kim Park")
    family.add(conn, jo, "partner", name="Lee")
    got = drafts.facts(conn, jo, XMAS_EVE_EVE)
    assert (got["kids"], got["partner"]) == ("Leo and Ava", "Kim and Lee")
    manage.add_occasion(conn, jo, "birthday", "2000-02-29")
    assert drafts.facts(conn, jo, date(2027, 2, 27))["age"] == "26"
    assert drafts.facts(conn, jo, date(2027, 2, 28))["age"] == "27"     # counted from Feb 28 in other years


def test_how_you_met_by_year_month_or_event(env):
    _, conn = env
    a = manage.add_contact(conn, "A", "+1004")
    connections.set_how_met(conn, a, XMAS_EVE_EVE, on="2019")
    assert drafts.facts(conn, a, XMAS_EVE_EVE)["years_known"] == "7"     # by the year alone
    connections.set_how_met(conn, a, XMAS_EVE_EVE, on="2026-03")
    assert drafts.facts(conn, a, XMAS_EVE_EVE)["years_known"] == ""      # under a year: nothing to say
    ev = events.add(conn, "Orientation", "2019-09-23", XMAS_EVE_EVE, place="Red Square")
    connections.set_how_met(conn, a, XMAS_EVE_EVE, event_id=ev)
    assert drafts.facts(conn, a, XMAS_EVE_EVE)["met_at"] == "Red Square"   # the event's place
    connections.set_how_met(conn, a, XMAS_EVE_EVE, place="UW", event_id=ev)
    assert drafts.facts(conn, a, XMAS_EVE_EVE)["met_at"] == "UW"           # yours wins


def test_needs_lists_whats_missing_once():
    vals = {"partner": "", "kids": "Ava", "nth": "", "first": "Jo"}
    assert drafts.needs("Hi {first}, {partner} and {kids}! {partner} {nth}", vals) == ["partner", "nth"]
    assert drafts.needs("Hi {first}", vals) == []
    assert drafts.needs("Unmatched {", vals) == []


def test_the_new_placeholders_are_allowed_in_messages(env):
    _, conn = env
    every = "Merry Christmas, {first}, {partner} and {kids}! {age} {nth} {years_known} {met_at}"
    messages.add(conn, "Christmas", every, pool=True)
    with pytest.raises(UserError, match="Available: .*{partner} {kids} {age} {nth} {years_known} {met_at}"):
        messages.add(conn, "Christmas", "Hi {spouse}", pool=True)


# ---------- drafts ----------

def test_a_holiday_message_with_family(env):
    settings, conn = env
    maya = _person(conn, "Maya Chen", "+1001", "close")
    _family(conn, maya)
    messages.add(conn, "Christmas", "Merry Christmas, {first}, {partner} and {kids}!", tag="close")
    row = _draft(conn, settings, maya)
    assert (row["source"], row["body"]) == ("tag", "Merry Christmas, Maya, Sammy and Ava, Leo and Mia!")


def test_a_pool_message_is_only_picked_for_people_it_fits(env):
    settings, conn = env
    maya = _person(conn, "Maya Chen", "+1001")
    _family(conn, maya)
    kofi = _person(conn, "Kofi Mensah", "+1002")
    messages.add(conn, "Christmas", "Merry Christmas to you and {partner}, {first}!", pool=True)
    messages.add(conn, "Christmas", "Happy holidays, {first}!", pool=True)
    service.plan_drafts(conn, settings, XMAS_EVE_EVE)
    body = {r["contact_id"]: r["body"] for r in conn.execute("SELECT contact_id, body FROM outbox")}
    assert body[kofi] == "Happy holidays, Kofi!"          # every time: the other one needs a partner
    assert body[maya] in ("Merry Christmas to you and Sammy, Maya!", "Happy holidays, Maya!")


def test_when_no_pool_message_fits_the_default_says_why(env):
    settings, conn = env
    kofi = _person(conn, "Kofi Mensah", "+1002")
    messages.add(conn, "Christmas", "Merry Christmas to you and {partner}!", pool=True)
    messages.add(conn, "Christmas", "Hugs to {kids}!", pool=True)
    row = _draft(conn, settings, kofi)
    assert (row["source"], row["body"]) == ("default", "Merry Christmas, Kofi! Hope you're doing well.")
    assert row["note"].startswith("Every Christmas pool message needs {partner} and {kids}, which isn't known")


def test_a_personal_or_tag_message_that_cant_be_filled_falls_back_with_a_note(env):
    settings, conn = env
    kofi = _person(conn, "Kofi Mensah", "+1002", "close")
    mid = messages.add(conn, "Christmas", "Merry Christmas to you and {partner}!", tag="close")
    row = _draft(conn, settings, kofi)
    assert row["source"] == "default" and f"The close message #{mid} needs {{partner}}" in row["note"]
    assert "crm redraft" in row["note"]
    pid = messages.add(conn, "Christmas", "{nth} Christmas together!", contact_id=kofi)
    conn.execute("DELETE FROM outbox")
    row = _draft(conn, settings, kofi)
    assert row["source"] == "default" and f"Their message #{pid} needs {{nth}}" in row["note"]


def test_add_the_missing_fact_and_redraft(env):
    settings, conn = env
    kofi = _person(conn, "Kofi Mensah", "+1002", "close")
    messages.add(conn, "Christmas", "Merry Christmas to you and {partner}!", tag="close")
    row = _draft(conn, settings, kofi)
    family.add(conn, kofi, "husband", name="Ama Mensah")
    assert messages.redraft(conn, row["id"], settings) == "Merry Christmas to you and Ama!"


def test_a_birthday_template_with_age_and_nth(env):
    settings, conn = env
    maya = manage.add_contact(conn, "Maya Chen", "+1001")
    oid = manage.add_occasion(conn, maya, "birthday", "1996-12-24",
                              template="Happy {nth}, {first}! {age} looks good on you")
    row = _draft(conn, settings, maya)
    assert row["body"] == "Happy 30th, Maya! 30 looks good on you"
    no_year = manage.add_contact(conn, "Kofi Mensah", "+1002")
    manage.add_occasion(conn, no_year, "birthday", "12-24", template="Happy {nth}, {first}!")
    row = _draft(conn, settings, no_year)
    assert (row["source"], row["body"]) == ("default", "Happy birthday, Kofi! Hope it's a great one 🎉")
    assert "The Birthday template needs {nth}" in row["note"]
    assert oid


def test_years_known_and_met_at(env):
    settings, conn = env
    ben = _person(conn, "Ben Carter", "+1005", "uni")
    connections.set_how_met(conn, ben, XMAS_EVE_EVE, place="UW", on="2019-09-23")
    messages.add(conn, "Christmas", "{years_known} years since {met_at}, {first}. Merry Christmas!", tag="uni")
    assert _draft(conn, settings, ben)["body"] == "7 years since UW, Ben. Merry Christmas!"


def test_first_and_last_follow_the_names_you_set(env):
    """Before, a draft's {first} ignored a first name set by hand."""
    settings, conn = env
    cid = _person(conn, "Dr. Grace Liu", "+1006", "close")
    manage.edit_contact(conn, cid, first_name="Grace", last_name="Liu")
    messages.add(conn, "Christmas", "Merry Christmas, {first} {last}!", tag="close")
    assert _draft(conn, settings, cid)["body"] == "Merry Christmas, Grace Liu!"
