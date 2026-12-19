"""crm chats: Messages' chat ids joined with names, members and last activity from its
database, filtered by name. Messages (AppleScript) is faked; chat.db is a fake file."""

import sqlite3
from dataclasses import replace
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from crm import api, chats, cli, config, db, manage

APPLE_EPOCH = datetime(2001, 1, 1, tzinfo=UTC)
TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}


def _ns(day):
    when = datetime.strptime(day, "%Y-%m-%d").replace(hour=12, tzinfo=UTC)
    return int((when - APPLE_EPOCH).total_seconds() * 1e9)


def _fake_chatdb(path):
    c = sqlite3.connect(path)
    c.executescript("""
        CREATE TABLE handle (ROWID INTEGER PRIMARY KEY, id TEXT, service TEXT);
        CREATE TABLE chat (ROWID INTEGER PRIMARY KEY, guid TEXT, chat_identifier TEXT,
                           display_name TEXT);
        CREATE TABLE chat_handle_join (chat_id INTEGER, handle_id INTEGER);
        CREATE TABLE message (ROWID INTEGER PRIMARY KEY, date INTEGER, is_from_me INTEGER,
                              handle_id INTEGER, text TEXT);
        CREATE TABLE chat_message_join (chat_id INTEGER, message_id INTEGER);
    """)

    def chat(guid, ident, name, handles, last):
        cid = c.execute("INSERT INTO chat (guid, chat_identifier, display_name) VALUES (?, ?, ?)",
                        (guid, ident, name)).lastrowid
        for h in handles:
            hid = c.execute("INSERT INTO handle (id) VALUES (?)", (h,)).lastrowid
            c.execute("INSERT INTO chat_handle_join VALUES (?, ?)", (cid, hid))
        mid = c.execute("INSERT INTO message (date, is_from_me, text) VALUES (?, 1, 'secret')",
                        (_ns(last),)).lastrowid
        c.execute("INSERT INTO chat_message_join VALUES (?, ?)", (cid, mid))

    chat("iMessage;+;chat111", "chat111", "Family", ["+12065550101", "+12065550102",
                                                     "mom@example.com"], "2026-11-28")
    chat("iMessage;+;chat222", "chat222", "", ["+12065550103", "+12065550104"], "2026-10-01")
    chat("iMessage;+;chat333", "chat333", "Book Club", ["+12065550105"], "2026-11-20")
    chat("iMessage;-;+12065550101", "+12065550101", "", ["+12065550101"], "2026-11-29")
    c.commit()
    c.close()


MESSAGES = [  # what AppleScript reports: newer macOS uses "any;" ids
    ("any;+;chat111", "Family"), ("any;+;chat222", ""), ("any;+;chat333", "Book Club"),
    ("any;-;+12065550101", ""),
]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_CHAT_DB", str(tmp_path / "chat.db"))
    _fake_chatdb(tmp_path / "chat.db")
    monkeypatch.setattr(chats, "_from_messages", lambda: (list(MESSAGES), None))
    settings = config.load()
    conn = db.connect(settings)
    manage.add_contact(conn, "Ada Lovelace", "+1 206 555 0101")
    manage.add_contact(conn, "Bo", "+12065550102")
    manage.add_contact(conn, "The Fam", "iMessage;+;chat111", kind="group")
    yield settings, conn, monkeypatch
    conn.close()


def test_groups_most_recent_first_with_members_and_ids(env):
    settings, conn, _ = env
    found = chats.find(conn, settings)
    assert [c["name"] for c in found["chats"]] == ["Family", "Book Club",
                                                   "+12065550103, +12065550104"]
    fam = found["chats"][0]
    assert fam["id"] == "any;+;chat111"  # the id sending uses, from Messages
    assert fam["members"] == ["Ada Lovelace", "Bo", "mom@example.com"]
    assert (fam["last"][:10], fam["named"]) == ("2026-11-28", True)
    assert fam["contact"]["name"] == "The Fam"  # matched although the prefix differs
    assert found["chats"][2]["named"] is False and found["problems"] == []


def test_one_to_one_chats_only_with_all(env):
    settings, conn, _ = env
    direct = [c for c in chats.find(conn, settings, include_direct=True)["chats"] if not c["group"]]
    assert [(c["name"], c["members"]) for c in direct] == [("Ada Lovelace", ["Ada Lovelace"])]


@pytest.mark.parametrize("needle,names", [
    ("fam", ["Family"]),             # chat name, any case
    ("ada", ["Family"]),             # a member's contact name
    ("550104", ["+12065550103, +12065550104"]),  # a member's number
    ("chat333", ["Book Club"]),      # the id
    ("nobody", []),
])
def test_filter_by_name_or_substring(env, needle, names):
    settings, conn, _ = env
    assert [c["name"] for c in chats.find(conn, settings, name=needle)["chats"]] == names


def test_without_messages_permission_uses_database_ids(env):
    settings, conn, monkeypatch = env
    monkeypatch.setattr(chats, "_from_messages", lambda: ([], "couldn't ask Messages: allow"))
    found = chats.find(conn, settings)
    assert [c["id"] for c in found["chats"]][0] == "iMessage;+;chat111"
    assert any("allow" in p for p in found["problems"])


def test_without_full_disk_access_still_lists_from_messages(env, tmp_path):
    settings, conn, _ = env
    found = chats.find(conn, replace(settings, chat_db=tmp_path / "missing.db"))
    # no dates without the database: Messages' own order
    assert [c["name"] for c in found["chats"]] == ["Family", "(unnamed chat)", "Book Club"]
    assert any("Full Disk Access" in p for p in found["problems"])


def test_never_reads_message_text():
    for sql in (chats._CHATS_SQL, chats._MEMBERS_SQL):
        assert "text" not in sql.lower() and "attributedbody" not in sql.lower()


def test_cli_output(env, capsys):
    assert cli.main(["chats"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("3 group chats, most recent first")
    assert "  Family\n    last 2026-11-28   3 people\n    with Ada Lovelace, Bo, mom@example.com\n" \
           "    id: chat111\n    already contact #3 The Fam\n" in out
    assert "(unnamed)" in out
    assert 'Add one: crm contact add "Book Club" --chat "Book Club"' in out
    assert "crm chats --full shows them whole" in out
    cli.main(["chats", "--full"])
    assert "    id: any;+;chat111\n" in capsys.readouterr().out
    assert cli.main(["chats", "--name", "zzz"]) == 0
    assert 'No group chats matching "zzz".' in capsys.readouterr().out


def test_api_lists_chats(env):
    settings, conn, _ = env
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get("/chats").status_code == 401
    r = client.get("/chats", params={"name": "book"}, headers=H).json()
    assert [c["id"] for c in r["chats"]] == ["any;+;chat333"]


# ---------- filter by number(s) and timeframe ----------

@pytest.mark.parametrize("numbers,names", [
    (["+1 (206) 555-0101"], ["Family"]),                  # any format
    (["2065550101", "+12065550102"], ["Family"]),         # all of them
    (["MOM@example.com"], ["Family"]),                    # emails, any case
    (["+12065550101", "+12065550105"], []),               # nobody's in a chat with both
    (["+12065550103"], ["+12065550103, +12065550104"]),
])
def test_filter_by_numbers(env, numbers, names):
    settings, conn, _ = env
    assert [c["name"] for c in chats.find(conn, settings, numbers=numbers)["chats"]] == names


def test_number_filter_includes_one_to_one_with_all(env):
    settings, conn, _ = env
    found = chats.find(conn, settings, numbers=["206-555-0101"], include_direct=True)["chats"]
    assert [(c["name"], c["group"]) for c in found] == [("Ada Lovelace", False), ("Family", True)]


def test_name_filter_matches_a_members_number_even_when_named(env):
    settings, conn, _ = env
    assert [c["name"] for c in chats.find(conn, settings, name="5550101")["chats"]] == ["Family"]


def test_blank_number_is_refused(env):
    settings, conn, _ = env
    with pytest.raises(manage.UserError, match="phone number or email"):
        chats.find(conn, settings, numbers=["  "])


def test_since_months_counts_this_month_as_one():
    assert chats.since_months(date(2026, 11, 29), 1) == date(2026, 11, 1)
    assert chats.since_months(date(2026, 2, 10), 3) == date(2025, 12, 1)
    with pytest.raises(manage.UserError, match="between 1 and 120"):
        chats.since_months(date(2026, 11, 29), 0)


@pytest.mark.parametrize("since,names", [
    (date(2026, 11, 1), ["Family", "Book Club"]),
    (date(2026, 11, 21), ["Family"]),
    (date(2026, 9, 1), ["Family", "Book Club", "+12065550103, +12065550104"]),
    (date(2026, 12, 1), []),
])
def test_filter_by_timeframe(env, since, names):
    settings, conn, _ = env
    assert [c["name"] for c in chats.find(conn, settings, since=since)["chats"]] == names


def test_filters_combine(env):
    settings, conn, _ = env
    found = chats.find(conn, settings, numbers=["+12065550101"], name="fam",
                       since=date(2026, 11, 1))["chats"]
    assert [c["name"] for c in found] == ["Family"]
    assert chats.find(conn, settings, numbers=["+12065550103"], since=date(2026, 11, 1))["chats"] == []


def test_timeframe_needs_the_database(env, tmp_path):
    settings, conn, _ = env
    found = chats.find(conn, replace(settings, chat_db=tmp_path / "missing.db"),
                       since=date(2026, 1, 1))
    assert found["chats"] == []
    assert any("can't filter by date" in p for p in found["problems"])


def test_cli_number_and_timeframe(env, capsys):
    assert cli.main(["--today", "2026-11-29", "chats", "--number", "+1 206 555 0102",
                     "--months", "1"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("1 group chats with +1 206 555 0102 active since 2026-11-01, most recent first")
    assert "  Family\n" in out
    assert cli.main(["chats", "--since", "2026-11-21"]) == 0
    assert "1 group chats active since 2026-11-21" in capsys.readouterr().out
    assert cli.main(["chats", "--since", "11/21"]) == 1
    assert "Bad date '11/21'" in capsys.readouterr().err
    assert cli.main(["chats", "--months", "0"]) == 1
    assert "between 1 and 120" in capsys.readouterr().err


def test_api_number_and_timeframe(env):
    settings, conn, _ = env
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    r = client.get("/chats", params=[("number", "2065550101"), ("number", "2065550102")], headers=H)
    assert [c["name"] for c in r.json()["chats"]] == ["Family"]
    r = client.get("/chats", params={"months": 1, "today": "2026-11-29"}, headers=H)
    assert [c["name"] for c in r.json()["chats"]] == ["Family", "Book Club"]
    r = client.get("/chats", params={"since": "2026-11-21"}, headers=H)
    assert [c["name"] for c in r.json()["chats"]] == ["Family"]
    assert client.get("/chats", params={"months": 1, "since": "2026-11-21"},
                      headers=H).status_code == 400


# ---------- short ids and adding by name ----------

def test_short_ids_are_the_shortest_unique_ending():
    ids = ["any;+;chat123456789012", "any;+;chat999999789012", "iMessage;+;chat555", "any;+;chat000000111111"]
    assert chats.short_ids(ids) == {
        "any;+;chat123456789012": "…6789012", "any;+;chat999999789012": "…9789012",
        "iMessage;+;chat555": "chat555", "any;+;chat000000111111": "…111111"}


def test_resolve_short_chat_ids(env):
    settings, conn, _ = env
    assert chats.resolve_id(conn, settings, "iMessage;+;chat999") == "iMessage;+;chat999"  # no lookup
    assert chats.resolve_id(conn, settings, "chat333") == "any;+;chat333"
    assert chats.resolve_id(conn, settings, "…t333") == "any;+;chat333"
    with pytest.raises(manage.UserError, match="No group chat matches"):
        chats.resolve_id(conn, settings, "9999")
    with pytest.raises(manage.UserError, match="at least the last 4"):
        chats.resolve_id(conn, settings, "333")


def test_find_a_group_by_name(env):
    settings, conn, _ = env
    assert chats.by_name(conn, settings, "book club")["id"] == "any;+;chat333"
    assert chats.by_name(conn, settings, "mom@")["id"] == "any;+;chat111"     # by member
    with pytest.raises(manage.UserError, match="3 group chats match '\\+1206'"):
        chats.by_name(conn, settings, "+1206")
    with pytest.raises(manage.UserError, match="No group chat"):
        chats.by_name(conn, settings, "zzz")


def test_cli_add_a_group_by_name_or_short_id(env, capsys):
    settings, conn, _ = env
    assert cli.main(["contact", "add", "Books", "--chat", "book club"]) == 0
    assert "Group chat: Book Club (chat333)" in capsys.readouterr().out
    row = conn.execute("SELECT kind, handle FROM contacts WHERE name = 'Books'").fetchone()
    assert (row["kind"], row["handle"]) == ("group", "any;+;chat333")
    assert cli.main(["contact", "add", "Pair", "chat222", "--group"]) == 0
    assert conn.execute("SELECT handle FROM contacts WHERE name = 'Pair'").fetchone()[0] == "any;+;chat222"
    assert cli.main(["contact", "add", "X", "chat222", "--chat", "book"]) == 1
    assert "not both" in capsys.readouterr().err
    assert cli.main(["contact", "add", "Nobody"]) == 1


# ---------- a group chat for a circle ----------

def _circle_env(conn):
    from crm import connections
    cy = manage.add_contact(conn, "Cy", "+12065550103")
    di = manage.add_contact(conn, "Di", "di@example.com", other_handles=["(206) 555-0104"])
    ada, bo = (conn.execute("SELECT id FROM contacts WHERE name = ?", (n,)).fetchone()[0]
               for n in ("Ada Lovelace", "Bo"))
    return connections, cy, di, ada, bo


def test_a_circle_finds_its_group_chat_by_any_of_their_numbers(env):
    settings, conn, _ = env
    connections, cy, di, *_ = _circle_env(conn)
    circle = connections.new_circle(conn, "Gym", [cy, di])
    r = chats.for_circle(conn, settings, circle)
    assert r["circle"] == {"id": circle, "name": "Gym"}
    assert [p["name"] for p in r["people"]] == ["Cy", "Di"]
    assert r["link"] == "sms://open?addresses=+12065550103,di@example.com"   # their main handles
    assert [c["id"] for c in r["chats"]] == ["any;+;chat222"]                # Di is in it by her other number
    assert r["chats"][0]["contact"] is None and r["problems"] == []


def test_a_circle_only_matches_a_chat_with_exactly_them(env):
    settings, conn, _ = env
    connections, cy, di, ada, bo = _circle_env(conn)
    two = connections.new_circle(conn, "Ada and Bo", [ada, bo])
    r = chats.for_circle(conn, settings, two)
    assert r["chats"] == []                                       # Family has mom too
    assert r["link"] == "sms://open?addresses=+12065550101,+12065550102"   # tidied: no spaces
    three = connections.new_circle(conn, "Three", [ada, bo, cy])
    assert chats.for_circle(conn, settings, three)["chats"] == []  # nobody has that chat


def test_a_circle_needs_two_people_not_archived(env):
    settings, conn, _ = env
    connections, cy, di, *_ = _circle_env(conn)
    circle = connections.new_circle(conn, "Gym", [cy, di])
    from crm import tidy
    tidy.archive(conn, di)
    with pytest.raises(chats.UserError, match="at least two people: Gym has 1"):
        chats.for_circle(conn, settings, circle)
    with pytest.raises(chats.UserError, match="No circle #999"):
        chats.for_circle(conn, settings, 999)


def test_the_start_link_tidies_and_escapes():
    assert chats.start_link(["(206) 555-0101", "Jo+Work@Example.com", "a&b@x.com"]) == \
        "sms://open?addresses=+12065550101,jo+work@example.com,a%26b@x.com"


def test_api_group_chat_for_a_circle(env):
    settings, conn, _ = env
    connections, cy, di, *_ = _circle_env(conn)
    circle = connections.new_circle(conn, "Gym", [cy, di])
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get(f"/circles/{circle}/group-chat").status_code == 401
    r = client.get(f"/circles/{circle}/group-chat", headers=H).json()
    assert r["link"].startswith("sms://open?addresses=") and [c["id"] for c in r["chats"]] == ["any;+;chat222"]
    assert client.get("/circles/999/group-chat", headers=H).status_code == 400


def test_the_demo_never_asks_messages(monkeypatch):
    monkeypatch.setenv("CRM_DEMO", "1")
    monkeypatch.setattr(chats.subprocess, "run", lambda *a, **k: pytest.fail("asked Messages"))
    assert chats._from_messages() == ([], "the demo doesn't look in Messages")


def test_the_demo_says_so_in_one_line(env, tmp_path):
    settings, conn, monkeypatch = env
    monkeypatch.setenv("CRM_DEMO", "1")
    monkeypatch.setattr(chats, "_from_messages", lambda: ([], "the demo doesn't look in Messages"))
    found = chats.find(conn, replace(settings, chat_db=tmp_path / "none" / "chat.db"))
    assert found == {"chats": [], "problems": ["the demo doesn't look in Messages"]}


def test_cli_circle_chat(env, capsys):
    settings, conn, _ = env
    connections, cy, di, ada, bo = _circle_env(conn)
    gym = connections.new_circle(conn, "Gym", [cy, di])
    assert cli.main(["circle", "chat", str(gym)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Gym: Cy, Di\n")
    assert "  You have Cy, Di (add it: crm contact add NAME any;+;chat222 --group)\n" in out
    assert "Or start a new one in Messages (you send the first message):\n" \
           "  open 'sms://open?addresses=+12065550103,di@example.com'\n" in out
    assert cli.main(["circle", "chat", str(gym), "--link"]) == 0
    assert capsys.readouterr().out == "sms://open?addresses=+12065550103,di@example.com\n"
    two = connections.new_circle(conn, "Ada and Bo", [ada, bo])
    cli.main(["circle", "chat", str(two)])
    assert "Start one in Messages" in capsys.readouterr().out
