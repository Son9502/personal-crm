"""A tag's own pool: several messages for one tag and holiday, one picked per person (the
one they've gone longest without, then one their tagmates aren't getting), placeholders
filled for each, reroll within the tag, and what still wins over it."""

import random
from datetime import date

import pytest

from crm import cli, config, db, family, manage, messages, service, tags
from crm.errors import UserError


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_OLLAMA_MODEL", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    for t in ("family", "coworkers"):
        tags._get_or_create(conn, t)
    conn.commit()
    yield settings, conn
    conn.close()


def _person(conn, name, handle, *tag_names, nickname=None):
    cid = manage.add_contact(conn, name, handle)
    if nickname:
        manage.edit_contact(conn, cid, nickname=nickname)
    for t in tag_names:
        tags.tag_contacts(conn, t, [cid])
    manage.add_occasion(conn, cid, "holiday", "Christmas")
    return cid


def _plan(conn, settings, year, seed=0):
    return service.plan_drafts(conn, settings, date(year, 12, 22), rng=random.Random(seed))


def _drafts(conn, year):
    """{contact_id: (source, message_id, body)} for that year's Christmas drafts."""
    return {r[0]: (r[1], r[2], r[3]) for r in conn.execute(
        "SELECT contact_id, source, message_id, body FROM outbox WHERE send_on = ?", (f"{year}-12-25",))}


def _send_all(conn, year):
    conn.execute("UPDATE outbox SET status = 'sent' WHERE send_on = ?", (f"{year}-12-25",))
    conn.commit()


def test_a_tag_can_have_several_messages_but_not_the_same_one_twice(env):
    _, conn = env
    a = messages.add(conn, "Christmas", "Happy holidays, {first}!", tag="coworkers")
    b = messages.add(conn, "Christmas", "Merry Christmas, {first} {last}!", tag="coworkers")
    assert a != b
    with pytest.raises(UserError, match=f"coworkers already has that Christmas message for every year \\(#{a}\\)"):
        messages.add(conn, "Christmas", "Happy holidays, {first}!", tag="coworkers")
    messages.add(conn, "Christmas", "Happy holidays, {first}!", tag="coworkers", year=2026)   # another year: ok
    assert [m["id"] for m in messages.list_messages(conn, tag="coworkers")][:2] == [a, b]


def test_everyone_in_the_tag_gets_one_filled_in_for_them_and_tagmates_get_different_ones(env):
    settings, conn = env
    ids = [messages.add(conn, "Christmas", body, tag="family") for body in
           ("Merry Christmas, {first}!", "Happy holidays, {first} {last} 🎄", "Love you, {name}! ({partner})")]
    mom = _person(conn, "Ada Obi", "+1001", "family", nickname="Mom")
    bro = _person(conn, "Chidi Obi", "+1002", "family")
    sis = _person(conn, "Ngozi Obi", "+1003", "family")
    family.add(conn, sis, "husband", name="Emeka")
    _plan(conn, settings, 2026)
    got = _drafts(conn, 2026)
    assert {s for s, _, _ in got.values()} == {"tag"}
    assert len({m for _, m, _ in got.values()}) == 3                  # three people, three different messages
    bodies = {cid: body for cid, (_, _, body) in got.items()}
    assert all("{" not in b for b in bodies.values())                 # placeholders filled, per person
    if got[mom][1] == ids[0]:
        assert bodies[mom] == "Merry Christmas, Mom!"                 # {first} is the nickname
    # {partner}: only Ngozi has one, so only she can get the third message
    assert got[sis][1] == ids[2] and bodies[sis] == "Love you, Ngozi Obi! (Emeka)"
    assert got[bro][1] != ids[2] and got[mom][1] != ids[2]


def test_each_year_brings_one_of_the_tags_messages_they_havent_had(env):
    settings, conn = env
    ids = [messages.add(conn, "Christmas", f"{x}, {{first}}!", tag="family") for x in ("A", "B", "C")]
    cid = _person(conn, "Sam Lee", "+1001", "family")
    seen = []
    for year in (2026, 2027, 2028):
        _plan(conn, settings, year, seed=year)
        seen.append(_drafts(conn, year)[cid][1])
        _send_all(conn, year)
    assert sorted(seen) == ids                                        # all three before any repeats


def test_a_year_specific_tag_message_set_wins_that_year(env):
    settings, conn = env
    messages.add(conn, "Christmas", "Every year, {first}", tag="family")
    y1 = messages.add(conn, "Christmas", "2026 one, {first}", tag="family", year=2026)
    y2 = messages.add(conn, "Christmas", "2026 two, {first}", tag="family", year=2026)
    cid = _person(conn, "Sam Lee", "+1001", "family")
    _plan(conn, settings, 2026)
    assert _drafts(conn, 2026)[cid][1] in (y1, y2)


def test_personal_still_wins_and_the_holiday_pool_is_for_everyone_else(env):
    settings, conn = env
    tag_ids = {messages.add(conn, "Christmas", b, tag="family") for b in ("Fam 1, {first}", "Fam 2, {first}")}
    pool = messages.add(conn, "Christmas", "Pool, {first}", pool=True)
    mom = _person(conn, "Ada Obi", "+1001", "family")
    bro = _person(conn, "Chidi Obi", "+1002", "family")
    pal = _person(conn, "Tomi Ade", "+1003")
    mine = messages.add(conn, "Christmas", "Just for you, Mom", contact_id=mom)
    _plan(conn, settings, 2026)
    got = _drafts(conn, 2026)
    assert got[mom][:2] == ("personal", mine)
    assert got[bro][0] == "tag" and got[bro][1] in tag_ids
    assert got[pal][:2] == ("pool", pool)


def test_when_none_of_the_tags_messages_fit_the_default_says_why(env):
    settings, conn = env
    messages.add(conn, "Christmas", "Hi {first} and {partner}", tag="family")
    messages.add(conn, "Christmas", "Hugs to {kids}, {first}", tag="family")
    cid = _person(conn, "Sam Lee", "+1001", "family")
    _plan(conn, settings, 2026)
    [row] = conn.execute("SELECT source, note FROM outbox WHERE contact_id = ?", (cid,)).fetchall()
    assert row["source"] == "default"
    assert "Every family message needs {partner} and {kids}" in row["note"]


def test_reroll_swaps_within_the_tag(env):
    settings, conn = env
    a = messages.add(conn, "Christmas", "A, {first}", tag="family")
    b = messages.add(conn, "Christmas", "B, {first}", tag="family")
    messages.add(conn, "Christmas", "Pool, {first}", pool=True)
    cid = _person(conn, "Sam Lee", "+1001", "family")
    [i] = _plan(conn, settings, 2026)
    first = _drafts(conn, 2026)[cid][1]
    assert messages.redraft(conn, i, settings, reroll=True) == ("B, Sam" if first == a else "A, Sam")
    assert _drafts(conn, 2026)[cid][:2] == ("tag", b if first == a else a)   # never the pool


def test_rerolling_again_and_again_goes_through_every_tag_message(env):
    # It used to bounce between the two tagmates weren't getting: 4, 3, 4, 3 and never 1 or 2
    settings, conn = env
    ids = [messages.add(conn, "Christmas", f"M{n}, {{first}}", tag="family") for n in range(4)]
    needs_partner = messages.add(conn, "Christmas", "M4, {first} and {partner}", tag="family")
    ada = _person(conn, "Ada Obi", "+1001", "family")
    _person(conn, "Chidi Obi", "+1002", "family")
    _person(conn, "Ngozi Obi", "+1003", "family")
    _plan(conn, settings, 2026)
    draft = conn.execute("SELECT id FROM outbox WHERE contact_id = ?", (ada,)).fetchone()[0]
    seen = [_drafts(conn, 2026)[ada][1]]
    for _ in range(4):
        messages.redraft(conn, draft, settings, reroll=True)
        seen.append(_drafts(conn, 2026)[ada][1])
    start = ids.index(seen[0])
    assert seen == [ids[(start + n) % 4] for n in range(5)]      # in order, wrapping round, back to the first
    assert needs_partner not in seen                               # still only ones that fit them


def test_reroll_stays_in_the_drafts_holiday_year_and_tag(env):
    settings, conn = env
    fam = [messages.add(conn, "Christmas", f"F{n}, {{first}}", tag="family") for n in range(3)]
    messages.add(conn, "Thanksgiving", "Thanks, {first}", tag="family")            # another holiday
    messages.add(conn, "Christmas", "F2027, {first}", tag="family", year=2027)     # another year
    messages.add(conn, "Christmas", "Pool, {first}", pool=True)                    # the holiday's pool
    cid = _person(conn, "Ada Obi", "+1001", "family")
    _plan(conn, settings, 2026)
    draft = conn.execute("SELECT id FROM outbox WHERE contact_id = ?", (cid,)).fetchone()[0]
    seen = {_drafts(conn, 2026)[cid][1]}
    for _ in range(6):
        messages.redraft(conn, draft, settings, reroll=True)
        seen.add(_drafts(conn, 2026)[cid][1])
    assert seen == set(fam)                       # only family's Christmas messages for 2026

    # Now also in coworkers (which would win: first by name): the family draft stays family
    messages.add(conn, "Christmas", "Co, {first}", tag="coworkers")
    tags.tag_contacts(conn, "coworkers", [cid])
    for _ in range(3):
        messages.redraft(conn, draft, settings, reroll=True)
        assert _drafts(conn, 2026)[cid][1] in fam
    # No longer in family: refused, not switched to coworkers (crm redraft or choose does that)
    tags.untag_contacts(conn, "family", [cid])
    before = _drafts(conn, 2026)[cid]
    with pytest.raises(UserError, match="They're no longer in family: use Redraft \\(crm redraft \\d+\\)"):
        messages.redraft(conn, draft, settings, reroll=True)
    assert _drafts(conn, 2026)[cid] == before
    assert messages.redraft(conn, draft, settings) == "Co, Ada"


def test_reroll_with_one_tag_message_says_to_add_more(env):
    settings, conn = env
    messages.add(conn, "Christmas", "Only one, {first}", tag="family")
    messages.add(conn, "Christmas", "Pool, {first}", pool=True)
    cid = _person(conn, "Sam Lee", "+1001", "family")
    [i] = _plan(conn, settings, 2026)
    with pytest.raises(UserError, match=r'No other family message for #\d+: add more with crm message add '
                                        r'"Christmas" "\.\.\." --tag family'):
        messages.redraft(conn, i, settings, reroll=True)
    assert _drafts(conn, 2026)[cid] == ("tag", _drafts(conn, 2026)[cid][1], "Only one, Sam")   # unchanged


def test_a_new_tag_message_doesnt_make_drafts_stale_but_an_edit_does(env):
    settings, conn = env
    a = messages.add(conn, "Christmas", "A, {first}", tag="family")
    _person(conn, "Sam Lee", "+1001", "family")
    [i] = _plan(conn, settings, 2026)
    hid = manage.get_holiday(conn, "Christmas").id
    messages.add(conn, "Christmas", "B, {first}", tag="family")
    assert messages.stale_drafts(conn, hid) == []                     # its message is still one of the tag's
    messages.edit(conn, a, "A again, {first}")
    assert messages.stale_drafts(conn, hid) == [i]
    messages.redraft(conn, i, settings)
    assert messages.stale_drafts(conn, hid) == []
    messages.add(conn, "Christmas", "2026 only, {first}", tag="family", year=2026)
    assert messages.stale_drafts(conn, hid) == [i]                    # this year's set replaces it


def test_cli_adds_a_second_and_rerolls(env, capsys):
    settings, conn = env
    cid = _person(conn, "Sam Lee", "+1001", "family")
    cli.main(["message", "add", "Christmas", "One, {first}", "--tag", "family"])
    cli.main(["message", "add", "Christmas", "Two, {first}", "--tag", "family"])
    assert len(messages.list_messages(conn, tag="family")) == 2
    [i] = _plan(conn, settings, 2026)
    before = _drafts(conn, 2026)[cid][2]
    cli.main(["reroll", str(i)])
    after = conn.execute("SELECT body FROM outbox WHERE id = ?", (i,)).fetchone()[0]
    assert {before, after} == {"One, Sam", "Two, Sam"}


def test_import_a_tags_messages_in_bulk(env, tmp_path, capsys):
    settings, conn = env
    existing = messages.add(conn, "Christmas", "Merry Christmas, {first}!", tag="family")
    pool = messages.add(conn, "Christmas", "Happy holidays, {first}!", pool=True)
    text = """# family, one per line
Merry Christmas, {first}!

Happy holidays, {first}!
Love you, {term}! 🎄
Love you, {term}! 🎄"""
    r = messages.import_pool(conn, "Christmas", text, tag="family")
    assert r["tag"] == "family" and r["skipped"] == 2          # already the tag's; a repeat in the paste
    assert [b for _, b in r["added"]] == ["Happy holidays, {first}!", "Love you, {term}! 🎄"]
    rows = messages.list_messages(conn, tag="family")
    assert {m["scope"] for m in rows} == {"tag"} and len(rows) == 3 and existing in [m["id"] for m in rows]
    assert [m["id"] for m in messages.list_messages(conn, scope="pool")] == [pool]   # the pool untouched
    with pytest.raises(UserError, match="Line 2"):
        messages.import_pool(conn, "Christmas", "fine\n{nope}", tag="family")
    assert len(messages.list_messages(conn, tag="family")) == 3                     # all or nothing
    with pytest.raises(UserError, match="No tag 'nobody'"):
        messages.import_pool(conn, "Christmas", "hi", tag="nobody")

    f = tmp_path / "coworkers.txt"
    f.write_text("Happy holidays, {first}!\nEnjoy the break, {first}!\n", encoding="utf-8")
    cli.main(["message", "import", "Christmas", str(f), "--tag", "coworkers"])
    out = capsys.readouterr().out
    assert "Added 2 coworkers message(s) for Christmas:" in out
    assert len(messages.list_messages(conn, tag="coworkers")) == 2


def test_import_api_with_a_tag(env):
    from fastapi.testclient import TestClient

    from crm import api
    settings, conn = env
    client = TestClient(api.create_app(settings, "t"), base_url="http://127.0.0.1:8765")
    r = client.post("/messages/import", json={"holiday": "Christmas", "text": "One, {first}\nTwo, {first}",
                                              "tag": "family"}, headers={"X-CRM-Token": "t"})
    assert r.status_code == 200 and r.json()["tag"] == "family" and len(r.json()["added"]) == 2
    assert {m["scope"] for m in messages.list_messages(conn, tag="family")} == {"tag"}
    r = client.post("/messages/import", json={"holiday": "Christmas", "text": "Pool one"}, headers={"X-CRM-Token": "t"})
    assert r.json()["tag"] is None and messages.list_messages(conn, scope="pool")[0]["body"] == "Pool one"
