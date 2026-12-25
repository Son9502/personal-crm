"""Smarter pool picks: least recently received, spread across tagmates, reroll, import."""

import random
from datetime import date

import pytest

from crm import cli, config, db, manage, messages, service, tags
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


def _xmas(year):
    return date(year, 12, 22)


def _pool(conn, *bodies, holiday="Christmas"):
    return [messages.add(conn, holiday, b, pool=True) for b in bodies]


def _person(conn, name, handle, *tag_names):
    cid = manage.add_contact(conn, name, handle)
    for t in tag_names:
        tags.tag_contacts(conn, t, [cid])
    manage.add_occasion(conn, cid, "holiday", "Christmas")
    return cid


def _picks(conn, year):
    """{contact_id: message_id} for that year's Christmas drafts."""
    return {r[0]: r[1] for r in conn.execute(
        "SELECT contact_id, message_id FROM outbox WHERE send_on = ?", (f"{year}-12-25",))}


def _plan(conn, settings, year, seed=0):
    return service.plan_drafts(conn, settings, _xmas(year), rng=random.Random(seed))


# ---------- least recently received ----------

def test_each_year_brings_a_message_they_havent_had(env):
    settings, conn = env
    ids = _pool(conn, "A {first}", "B {first}", "C {first}")
    cid = _person(conn, "Sam", "+1001")
    got = []
    for year in (2026, 2027, 2028):
        _plan(conn, settings, year, seed=year)
        conn.execute("UPDATE outbox SET status = 'sent'")
        got.append(_picks(conn, year)[cid])
    assert sorted(got) == sorted(ids)  # no repeats until the pool runs out

    _plan(conn, settings, 2029)
    assert _picks(conn, 2029)[cid] == got[0]  # then the oldest comes back


def test_skipped_and_failed_messages_dont_count_as_received(env):
    settings, conn = env
    a, b = _pool(conn, "A", "B")
    cid = _person(conn, "Sam", "+1001")
    conn.execute(
        """INSERT INTO outbox (contact_id, occasion_id, send_on, body, status, source, message_id)
           VALUES (?, 1, '2025-12-25', 'A', 'skipped', 'pool', ?),
                  (?, 1, '2024-12-25', 'B', 'sent', 'pool', ?)""",
        (cid, a, cid, b),
    )
    _plan(conn, settings, 2026)
    assert _picks(conn, 2026)[cid] == a  # A was skipped: never received


def test_new_pool_messages_go_first(env):
    settings, conn = env
    [old] = _pool(conn, "Old")
    cid = _person(conn, "Sam", "+1001")
    _plan(conn, settings, 2026)
    conn.execute("UPDATE outbox SET status = 'sent'")
    [new] = _pool(conn, "New")
    _plan(conn, settings, 2027)
    assert _picks(conn, 2027)[cid] == new != old


# ---------- spread across tags ----------

def test_people_sharing_a_tag_get_different_messages(env):
    settings, conn = env
    ids = _pool(conn, "A", "B", "C")
    family = [_person(conn, f"F{i}", f"+100{i}", "family") for i in range(3)]
    for seed in range(5):  # whatever the random tie-break
        conn.execute("DELETE FROM outbox")
        _plan(conn, settings, 2026, seed=seed)
        picks = _picks(conn, 2026)
        assert sorted(picks[c] for c in family) == sorted(ids)


def test_bigger_tag_than_pool_shares_evenly(env):
    settings, conn = env
    _pool(conn, "A", "B")
    family = [_person(conn, f"F{i}", f"+100{i}", "family") for i in range(4)]
    _plan(conn, settings, 2026)
    picks = list(_picks(conn, 2026).values())
    assert sorted(picks.count(m) for m in set(picks)) == [2, 2] and len(family) == 4


def test_spread_only_counts_shared_tags_and_this_holiday_and_year(env):
    settings, conn = env
    _pool(conn, "A")
    _pool(conn, "Z", holiday="New Year")
    a = _person(conn, "A", "+1001", "family")
    b = _person(conn, "B", "+1002", "coworkers")
    _plan(conn, settings, 2026)
    picks = _picks(conn, 2026)
    assert picks[a] == picks[b]  # one message, different tags: both get it


# ---------- reroll ----------

def test_reroll_swaps_for_a_different_pool_message(env):
    settings, conn = env
    a, b, c = _pool(conn, "A {first}", "B {first}", "C {first}")
    _person(conn, "Sam", "+1001")
    [draft] = _plan(conn, settings, 2026)
    service.set_status(conn, draft, "approved")
    first = service.get_message(conn, draft)["message_id"]

    messages.redraft(conn, draft, settings, reroll=True)
    row = service.get_message(conn, draft)
    assert row["message_id"] != first and row["status"] == "draft"
    assert row["body"].endswith("Sam") and row["source"] == "pool"
    assert {first, row["message_id"]} <= {a, b, c}


def test_rerolling_again_and_again_goes_through_every_pool_message(env):
    settings, conn = env
    ids = _pool(conn, "A {first}", "B {first}", "C {first}")
    _person(conn, "Sam", "+1001")
    [draft] = _plan(conn, settings, 2026)
    seen = [service.get_message(conn, draft)["message_id"]]
    for _ in range(3):
        messages.redraft(conn, draft, settings, reroll=True)
        seen.append(service.get_message(conn, draft)["message_id"])
    assert sorted(seen[:3]) == sorted(ids) and seen[3] == seen[0]


def test_reroll_refusals(env):
    settings, conn = env
    cid = _person(conn, "Sam", "+1001")
    [default_draft] = _plan(conn, settings, 2026)
    with pytest.raises(UserError, match="isn't from a pool \\(it's default\\)"):
        messages.redraft(conn, default_draft, settings, reroll=True)

    conn.execute("DELETE FROM outbox")
    _pool(conn, "Only one")
    [pool_draft] = _plan(conn, settings, 2026)
    with pytest.raises(UserError, match="No other pool message"):
        messages.redraft(conn, pool_draft, settings, reroll=True)
    assert service.get_message(conn, pool_draft)["body"] == "Only one"  # unchanged
    assert cid


# ---------- import ----------

def test_import_pool_from_text(env):
    _, conn = env
    [existing] = _pool(conn, "Merry Christmas, {first}!")
    result = messages.import_pool(conn, "christmas", "\n".join([
        "# Christmas pool",
        "Merry Christmas, {first}!",       # already there
        "",
        "  Happy holidays, {first}! 🎄  ",
        "Wishing you a cozy Christmas, {first}",
        "Wishing you a cozy Christmas, {first}",  # repeated in the file
    ]))
    assert (len(result["added"]), result["skipped"]) == (2, 2)
    assert [body for _, body in result["added"]] == [
        "Happy holidays, {first}! 🎄", "Wishing you a cozy Christmas, {first}"]
    bodies = [r["body"] for r in messages.list_messages(conn, scope="pool")]
    assert bodies == ["Merry Christmas, {first}!", "Happy holidays, {first}! 🎄",
                      "Wishing you a cozy Christmas, {first}"]
    assert existing


@pytest.mark.parametrize("text, error", [
    ("Good {first}\nBad {frist}", "Line 2: Unknown placeholder"),
    ("# only comments\n\n", "No messages found"),
])
def test_import_is_all_or_nothing(env, text, error):
    _, conn = env
    with pytest.raises(UserError, match=error):
        messages.import_pool(conn, "Christmas", text)
    assert messages.list_messages(conn) == []


def test_cli_import_and_reroll(env, tmp_path, capsys, monkeypatch):
    _, conn = env
    _person(conn, "Sam", "+1001")
    f = tmp_path / "pool.txt"
    f.write_text("Merry Christmas, {first}!\nHappy holidays, {first}!\n", encoding="utf-8")
    assert cli.main(["message", "import", "Christmas", str(f)]) == 0
    out = capsys.readouterr().out
    assert "Added 2 pool message(s) to Christmas:" in out
    assert "  #1  Merry Christmas, {first}!" in out and "  #2  Happy holidays" in out

    monkeypatch.setattr("sys.stdin", __import__("io").StringIO("Season's greetings, {first}!\n"))
    assert cli.main(["message", "import", "Christmas", "-"]) == 0
    assert "Added 1 pool message(s)" in capsys.readouterr().out

    assert cli.main(["--today", "2026-12-22", "plan"]) == 0
    capsys.readouterr()
    assert cli.main(["reroll", "1"]) == 0
    assert "#1: " in capsys.readouterr().out
    assert cli.main(["message", "import", "Christmas", str(tmp_path / "missing.txt")]) == 1
    assert "Can't read" in capsys.readouterr().err
