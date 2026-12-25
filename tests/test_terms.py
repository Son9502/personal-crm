"""What you call someone ("bro", "sis, queen"): set by you (one contact, or everyone with a
tag), checked, and {term} in a message becomes one of them; a message needing it isn't used
for someone without one. Personalize is told it. Never guessed from a name."""

import random
from datetime import date

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, drafts, improve, manage, messages, service, tags
from crm.errors import UserError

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
    yield settings, conn
    conn.close()


def _terms(conn, cid):
    return conn.execute("SELECT terms FROM contacts WHERE id = ?", (cid,)).fetchone()[0]


@pytest.mark.parametrize("text,stored", [
    ("bro", "bro"),
    (" sis ,  queen ,sis,, ", "sis, queen"),          # trimmed, no repeats or blanks
    ("big  bro", "big bro"),
    ("", None), ("  , ", None),                       # cleared
])
def test_terms_are_tidied(text, stored):
    assert drafts.check_terms(text) == stored


@pytest.mark.parametrize("text,error", [
    ("a, b, c, d, e, f", "At most 5"),
    ("x" * 31, "too long"),
    ("{first}", "can't have {"),
])
def test_bad_terms_are_refused(text, error):
    with pytest.raises(ValueError, match=error):
        drafts.check_terms(text)


def test_pick_term_varies_by_date_and_is_steady_on_redraft():
    terms = ["sis", "queen"]
    days = [date(2026, 12, 25), date(2026, 12, 26)]
    assert {drafts.pick_term(terms, d) for d in days} == {"sis", "queen"}
    assert drafts.pick_term(terms, days[0]) == drafts.pick_term(terms, days[0])
    assert drafts.pick_term([], days[0]) == ""


def test_set_and_clear_on_a_contact(env):
    _, conn = env
    cid = manage.add_contact(conn, "Chidi Obi", "+1001")
    manage.edit_contact(conn, cid, terms="bro, king")
    assert _terms(conn, cid) == "bro, king"
    assert manage.list_contacts(conn)[0]["terms"] == "bro, king"
    with pytest.raises(UserError, match="At most 5"):
        manage.edit_contact(conn, cid, terms="a, b, c, d, e, f")
    assert _terms(conn, cid) == "bro, king"                      # a bad change saves nothing
    manage.edit_contact(conn, cid, terms="")
    assert _terms(conn, cid) is None


def test_term_in_drafts_and_nobody_gets_a_blank(env):
    settings, conn = env
    tags._get_or_create(conn, "siblings")
    bro = manage.add_contact(conn, "Chidi Obi", "+1001")
    sis = manage.add_contact(conn, "Ngozi Obi", "+1002")
    cousin = manage.add_contact(conn, "Ada Obi", "+1003")
    for cid in (bro, sis, cousin):
        tags.tag_contacts(conn, "siblings", [cid])
        manage.add_occasion(conn, cid, "holiday", "Christmas")
    manage.edit_contact(conn, bro, terms="bro")
    manage.edit_contact(conn, sis, terms="sis, queen")
    messages.add(conn, "Christmas", "Merry Christmas, {term}! 🎄", tag="siblings")
    messages.add(conn, "Christmas", "Merry Christmas, {first}!", tag="siblings")
    service.plan_drafts(conn, settings, date(2026, 12, 22), rng=random.Random(0))
    body = {r[0]: r[1] for r in conn.execute("SELECT contact_id, body FROM outbox")}
    assert body[cousin] == "Merry Christmas, Ada!"                # no term: never "Merry Christmas, !"
    assert body[bro] in ("Merry Christmas, bro! 🎄", "Merry Christmas, Chidi!")
    assert body[sis] in ("Merry Christmas, sis! 🎄", "Merry Christmas, queen! 🎄", "Merry Christmas, Ngozi!")
    assert "term" in drafts.PLACEHOLDERS and "term" in drafts.MAY_BE_EMPTY


def test_a_term_only_message_falls_back_to_the_default_with_a_note(env):
    settings, conn = env
    cid = manage.add_contact(conn, "Ada Obi", "+1003")
    manage.add_occasion(conn, cid, "holiday", "Christmas")
    messages.add(conn, "Christmas", "Merry Christmas, {term}!", contact_id=cid)
    service.plan_drafts(conn, settings, date(2026, 12, 22))
    row = conn.execute("SELECT source, body, note FROM outbox").fetchone()
    assert row["source"] == "default" and "{term}" in row["note"]
    manage.edit_contact(conn, cid, terms="cuz")
    i = conn.execute("SELECT id FROM outbox").fetchone()[0]
    assert messages.redraft(conn, i, settings) == "Merry Christmas, cuz!"


def test_a_group_chat_can_have_one_too(env):
    settings, conn = env
    group = manage.add_contact(conn, "Fam chat", "iMessage;+;chat1", kind="group")
    manage.edit_contact(conn, group, terms="fam")
    assert drafts.facts(conn, group, date(2026, 12, 25))["term"] == "fam"


def test_everyone_with_a_tag_at_once(env, capsys):
    settings, conn = env
    a = manage.add_contact(conn, "Chidi Obi", "+1001")
    b = manage.add_contact(conn, "Emeka Obi", "+1002")
    c = manage.add_contact(conn, "Tunde Obi", "+1003")
    tags.tag_contacts(conn, "brothers", [a, b, c])
    manage.edit_contact(conn, c, terms="big bro")
    assert tags.set_terms(conn, "brothers", "bro") == {"set": 2, "kept": 1, "too_many": [], "terms": "bro"}
    assert [_terms(conn, x) for x in (a, b, c)] == ["bro", "bro", "big bro"]   # their own kept
    assert tags.set_terms(conn, "brothers", "bro, king", replace=True)["set"] == 3
    with pytest.raises(UserError, match="At most 5"):
        tags.set_terms(conn, "brothers", "a, b, c, d, e, f")
    cli.main(["tag", "call", "brothers", "fam", "--replace"])
    assert "brothers: 3 now called fam" in capsys.readouterr().out
    cli.main(["tag", "call", "brothers", "bro"])
    assert "0 now called bro; 3 kept their own (--add or --replace to change them)" in capsys.readouterr().out
    cli.main(["contact", "edit", str(a), "--call", "lil bro"])
    assert _terms(conn, a) == "lil bro"


def test_api(env):
    settings, conn = env
    cid = manage.add_contact(conn, "Ngozi Obi", "+1002")
    tags.tag_contacts(conn, "sisters", [cid])
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    r = client.patch(f"/contacts/{cid}", json={"terms": "sis, queen"}, headers=H)
    assert r.status_code == 200 and _terms(conn, cid) == "sis, queen"
    assert client.patch(f"/contacts/{cid}", json={"terms": "{x}"}, headers=H).status_code == 400
    r = client.post("/tags/sisters/terms", json={"terms": "sis"}, headers=H)
    assert r.json() == {"set": 0, "kept": 1, "too_many": [], "terms": "sis"}
    r = client.post("/tags/sisters/terms", json={"terms": "sis", "replace": True}, headers=H)
    assert r.json()["set"] == 1 and _terms(conn, cid) == "sis"
    assert client.post("/tags/sisters/terms", json={"terms": "sis"}).status_code == 401


def test_personalize_is_told_what_you_call_them(env, monkeypatch):
    settings, conn = env
    cid = manage.add_contact(conn, "Ngozi Obi", "+1002")
    manage.edit_contact(conn, cid, terms="sis, queen")
    facts = improve.facts_for(conn, cid, date(2026, 12, 18))
    assert facts == [{"key": "term", "label": "calling them sis or queen",
                      "text": "You call Ngozi 'sis' or 'queen' (use it instead of a new nickname)",
                      "markers": ["sis", "queen"]}]
    assert improve.used(facts, "Merry Christmas, Ngozi!", "Merry Christmas, queen Ngozi!") == [
        {"key": "term", "label": "calling them sis or queen"}]


def test_some_people_in_a_tag(env, capsys):
    settings, conn = env
    a = manage.add_contact(conn, "Ngozi Obi", "+1001")
    b = manage.add_contact(conn, "Ada Obi", "+1002")
    c = manage.add_contact(conn, "Chidi Obi", "+1003")
    outsider = manage.add_contact(conn, "Tomi Ade", "+1004")
    tags.tag_contacts(conn, "family", [a, b, c])
    manage.edit_contact(conn, b, terms="cuz")
    r = tags.set_terms(conn, "family", "sis, queen", contact_ids=[a, b])
    assert r == {"set": 2, "kept": 0, "too_many": [], "terms": "sis, queen"}          # picked: set even over their own
    assert [_terms(conn, x) for x in (a, b, c)] == ["sis, queen", "sis, queen", None]
    with pytest.raises(UserError, match=f"#{outsider} isn't in family"):
        tags.set_terms(conn, "family", "x", contact_ids=[a, outsider])
    assert _terms(conn, a) == "sis, queen"                              # nothing changed
    with pytest.raises(UserError, match="Tick who"):
        tags.set_terms(conn, "family", "x", contact_ids=[])
    cli.main(["tag", "call", "family", "bro", "--only", str(c)])
    assert "family: 1 now called bro" in capsys.readouterr().out
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    r = client.post("/tags/family/terms", json={"terms": "fam", "contact_ids": [b]}, headers=H)
    assert r.json()["set"] == 1 and [_terms(conn, x) for x in (a, b, c)] == ["sis, queen", "fam", "bro"]



def test_add_to_theirs(env, capsys):
    settings, conn = env
    a = manage.add_contact(conn, "Chidi Obi", "+1001")
    b = manage.add_contact(conn, "Emeka Obi", "+1002")
    c = manage.add_contact(conn, "Tunde Obi", "+1003")
    d = manage.add_contact(conn, "Ike Obi", "+1004")
    tags.tag_contacts(conn, "brothers", [a, b, c, d])
    manage.edit_contact(conn, a, terms="bro, king")
    manage.edit_contact(conn, b, terms="fam")
    manage.edit_contact(conn, c, terms="a1, a2, a3, a4")
    r = tags.set_terms(conn, "brothers", "fam, G", add=True)
    assert r == {"set": 3, "kept": 0, "too_many": ["Tunde Obi"], "terms": "fam, G"}
    assert [_terms(conn, x) for x in (a, b, c, d)] == [
        "bro, king, fam, G",      # theirs first, then the new ones
        "fam, G",                 # no repeats
        "a1, a2, a3, a4",         # would be 6: left as they are, and named
        "fam, G"]                 # had none: just these
    assert tags.set_terms(conn, "brothers", "fam", add=True)["set"] == 1     # only Tunde lacked it: 5 is fine
    assert _terms(conn, c) == "a1, a2, a3, a4, fam"
    assert tags.set_terms(conn, "brothers", "lil bro", add=True, contact_ids=[d]) == {
        "set": 1, "kept": 0, "too_many": [], "terms": "lil bro"}
    assert _terms(conn, d) == "fam, G, lil bro" and _terms(conn, b) == "fam, G"   # only the one ticked
    with pytest.raises(UserError, match="not both"):
        tags.set_terms(conn, "brothers", "x", add=True, replace=True)
    with pytest.raises(UserError, match="Write the words"):
        tags.set_terms(conn, "brothers", " , ", add=True)

    cli.main(["tag", "call", "brothers", "king", "--add"])
    out = capsys.readouterr().out
    assert "brothers: 2 now also called king; over 5 words with these, so left as they are: Tunde Obi" in out
    with pytest.raises(SystemExit):                                     # not both
        cli.main(["tag", "call", "brothers", "x", "--add", "--replace"])
    capsys.readouterr()
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    r = client.post("/tags/brothers/terms", json={"terms": "champ", "add": True, "contact_ids": [b]}, headers=H)
    assert r.json()["set"] == 1 and _terms(conn, b) == "fam, G, king, champ"
