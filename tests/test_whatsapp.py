"""WhatsApp counts, against fake WhatsApp databases (ChatStorage, LID, ContactsV2): what's
counted and what isn't, matching by number and by private id, Messages and WhatsApp added
together for being in touch, and that no text or name column is ever read."""

import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from crm import activity, api, cli, config, db, manage, reminders, service, tags, whatsapp

TODAY = date(2026, 12, 2)
TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
SAM, BO, CY = "+12065550101", "+12065550102", "+12065550103"


def _apple(day: str, hour: int = 12) -> float:
    when = datetime.fromisoformat(day).replace(hour=hour, tzinfo=UTC)
    return (when - datetime(2001, 1, 1, tzinfo=UTC)).total_seconds()


class FakeWhatsApp:
    """A WhatsApp data folder: ChatStorage.sqlite with the columns the app reads (and the
    text ones it must never read), plus optional LID.sqlite and ContactsV2.sqlite."""

    def __init__(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        self.folder = folder
        self.db = sqlite3.connect(folder / "ChatStorage.sqlite")
        self.db.executescript("""
            CREATE TABLE ZWACHATSESSION (Z_PK INTEGER PRIMARY KEY, ZCONTACTJID TEXT, ZSESSIONTYPE INTEGER,
                                         ZPARTNERNAME TEXT, ZLASTMESSAGETEXT TEXT);
            CREATE TABLE ZWAMESSAGE (Z_PK INTEGER PRIMARY KEY, ZCHATSESSION INTEGER, ZISFROMME INTEGER,
                                     ZMESSAGEDATE REAL, ZMESSAGETYPE INTEGER, ZTEXT TEXT);
        """)

    def chat(self, jid: str, kind: int = 0) -> int:
        pk = self.db.execute("INSERT INTO ZWACHATSESSION (ZCONTACTJID, ZSESSIONTYPE, ZPARTNERNAME, "
                             "ZLASTMESSAGETEXT) VALUES (?, ?, 'Secret Name', 'secret text')",
                             (jid, kind)).lastrowid
        self.db.commit()
        return pk

    def say(self, chat: int, day: str, *, mine: bool = False, n: int = 1, kind: int = 0, hour: int = 12):
        self.db.executemany("INSERT INTO ZWAMESSAGE (ZCHATSESSION, ZISFROMME, ZMESSAGEDATE, ZMESSAGETYPE, ZTEXT) "
                            "VALUES (?, ?, ?, ?, 'secret text')",
                            [(chat, int(mine), _apple(day, hour), kind)] * n)
        self.db.commit()

    def lid_pairs(self, pairs: dict[str, str]):
        c = sqlite3.connect(self.folder / "LID.sqlite")
        c.execute("CREATE TABLE ZWAPHONENUMBERLIDPAIR (ZLID TEXT, ZPHONENUMBER TEXT)")
        c.executemany("INSERT INTO ZWAPHONENUMBERLIDPAIR VALUES (?, ?)", pairs.items())
        c.commit()
        c.close()

    def address_book(self, rows: list[tuple[str, str]]):
        c = sqlite3.connect(self.folder / "ContactsV2.sqlite")
        c.execute("CREATE TABLE ZWAADDRESSBOOKCONTACT (ZLID TEXT, ZWHATSAPPID TEXT, ZPHONENUMBER TEXT, "
                  "ZFULLNAME TEXT, ZABOUTTEXT TEXT, ZNOTES TEXT)")
        c.executemany("INSERT INTO ZWAADDRESSBOOKCONTACT VALUES (?, ?, NULL, 'Secret Name', 'about', 'notes')",
                      rows)
        c.commit()
        c.close()


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_WHATSAPP", raising=False)
    monkeypatch.setenv("CRM_WHATSAPP_DIRS", f"{tmp_path / 'wa'}:{tmp_path / 'wa-business'}")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn, FakeWhatsApp(tmp_path / "wa"), tmp_path
    conn.close()


def _people(conn):
    sam = manage.add_contact(conn, "Sam", SAM)
    bo = manage.add_contact(conn, "Bo", BO)
    cy = manage.add_contact(conn, "Cy", CY)
    return sam, bo, cy


def _days(conn, cid):
    return [tuple(r) for r in conn.execute(
        "SELECT day, sent, received FROM whatsapp_activity_days WHERE contact_id = ? ORDER BY day", (cid,))]


# ---------- what's counted ----------

def test_counts_one_to_one_chats_by_day_month_and_last(env):
    settings, conn, wa, _ = env
    sam, bo, cy = _people(conn)
    chat = wa.chat("12065550101@s.whatsapp.net")
    wa.say(chat, "2026-11-30", mine=True, n=2)
    wa.say(chat, "2026-11-30", n=3, hour=18)
    wa.say(chat, "2026-10-05", n=1)
    wa.say(chat, "2026-11-30", kind=6)          # system notice: not a message
    wa.say(chat, "2026-12-01", kind=10)         # "security code changed": not a message
    wa.say(chat, "2026-11-28", kind=1, mine=True)  # a photo counts
    group = wa.chat("120363000000@g.us", kind=1)
    wa.say(group, "2026-12-01", n=5)            # group chats are never credited to a person
    other = wa.chat("447700900123@s.whatsapp.net")
    wa.say(other, "2026-12-01")                 # not a contact

    result = whatsapp.sync(conn, settings, TODAY)
    assert (result.databases, result.chats, result.contacts, result.no_number) == (1, 2, 1, 0)
    assert _days(conn, sam) == [("2026-10-05", 0, 1), ("2026-11-28", 1, 0), ("2026-11-30", 2, 3)]
    assert [tuple(r) for r in conn.execute(
        "SELECT month, sent, received FROM whatsapp_activity WHERE contact_id = ? ORDER BY month", (sam,))] == [
        ("2026-10", 0, 1), ("2026-11", 3, 3)]
    stats = conn.execute("SELECT * FROM whatsapp_stats WHERE contact_id = ?", (sam,)).fetchone()
    assert (stats["last_sent_at"], stats["last_received_at"]) == ("2026-11-30 12:00:00", "2026-11-30 18:00:00")
    assert _days(conn, bo) == [] and _days(conn, cy) == []


def test_numbers_in_any_format_and_every_handle(env):
    settings, conn, wa, _ = env
    sam = manage.add_contact(conn, "Sam", "(206) 555-0101")
    manage.set_other_handles(conn, sam, ["+12065550199"])
    wa.say(wa.chat("12065550101@s.whatsapp.net"), "2026-11-30")
    wa.say(wa.chat("12065550199@s.whatsapp.net"), "2026-11-30", mine=True)
    whatsapp.sync(conn, settings, TODAY)
    assert _days(conn, sam) == [("2026-11-30", 1, 1)]


def test_whatsapp_business_is_added(env):
    settings, conn, wa, tmp = env
    sam, _, _ = _people(conn)
    wa.say(wa.chat("12065550101@s.whatsapp.net"), "2026-11-30")
    biz = FakeWhatsApp(tmp / "wa-business")
    biz.say(biz.chat("12065550101@s.whatsapp.net"), "2026-11-30", n=2)
    assert whatsapp.sync(conn, settings, TODAY).databases == 2
    assert _days(conn, sam) == [("2026-11-30", 0, 3)]


def test_private_ids_matched_through_whatsapps_own_tables(env):
    settings, conn, wa, _ = env
    sam, bo, cy = _people(conn)
    wa.lid_pairs({"111@lid": "+12065550101"})
    wa.address_book([("222@lid", "12065550102@s.whatsapp.net")])
    wa.say(wa.chat("111@lid"), "2026-11-30")
    wa.say(wa.chat("222@lid"), "2026-11-30", mine=True)
    wa.say(wa.chat("333@lid"), "2026-11-30")    # no number anywhere: can't be matched
    result = whatsapp.sync(conn, settings, TODAY)
    assert (result.contacts, result.no_number) == (2, 1)
    assert _days(conn, sam) == [("2026-11-30", 0, 1)] and _days(conn, bo) == [("2026-11-30", 1, 0)]
    assert "1 chat(s) use a private id" in whatsapp.describe(result)


@pytest.mark.parametrize("jid,key", [
    ("12065550101@s.whatsapp.net", "+12065550101"), ("12065550101@c.us", "+12065550101"),
    ("120363000000@g.us", None), ("status@broadcast", None), ("1@s.whatsapp.net", None),
    ("111@lid", "+12065550101"), ("999@lid", None), (None, None), ("garbage", None)])
def test_chat_key(jid, key):
    assert whatsapp.chat_key(jid, {"111@lid": "+12065550101"}) == key


def test_older_months_kept_and_window_refilled(env):
    settings, conn, wa, _ = env
    sam, _, _ = _people(conn)
    conn.execute("INSERT INTO whatsapp_activity_days VALUES (?, '2020-01-01', 4, 4)", (sam,))
    conn.execute("INSERT INTO whatsapp_activity_days VALUES (?, '2026-11-01', 9, 9)", (sam,))  # stale
    conn.commit()
    wa.say(wa.chat("12065550101@s.whatsapp.net"), "2026-11-30")
    whatsapp.sync(conn, settings, TODAY)
    whatsapp.sync(conn, settings, TODAY)  # twice: no doubling
    assert _days(conn, sam) == [("2020-01-01", 4, 4), ("2026-11-30", 0, 1)]


def test_group_contacts_get_nothing(env):
    settings, conn, wa, _ = env
    group = manage.add_contact(conn, "Book club", "chat123456789", kind="group")
    wa.say(wa.chat("120363000000@g.us", kind=1), "2026-11-30")
    whatsapp.sync(conn, settings, TODAY)
    assert _days(conn, group) == []


# ---------- never text, never names ----------

def test_never_reads_text_or_names(env, monkeypatch):
    """SQLite itself refuses any read of a text or name column: the sync still works."""
    settings, conn, wa, _ = env
    _people(conn)
    wa.lid_pairs({"111@lid": "+12065550102"})
    wa.address_book([("222@lid", "12065550103@s.whatsapp.net")])
    wa.say(wa.chat("12065550101@s.whatsapp.net"), "2026-11-30")
    wa.say(wa.chat("111@lid"), "2026-11-30")
    wa.say(wa.chat("222@lid"), "2026-11-30")
    forbidden = {"ZTEXT", "ZLASTMESSAGETEXT", "ZPARTNERNAME", "ZFULLNAME", "ZABOUTTEXT", "ZNOTES"}
    real_open = whatsapp._open

    def guarded(path):
        src = real_open(path)

        def deny(action, table, column, *_):
            if action == sqlite3.SQLITE_READ and column in forbidden:
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK
        src.set_authorizer(deny)
        return src
    monkeypatch.setattr(whatsapp, "_open", guarded)
    assert whatsapp.sync(conn, settings, TODAY).contacts == 3
    with pytest.raises(sqlite3.DatabaseError):  # the guard really works
        guarded(wa.folder / "ChatStorage.sqlite").execute("SELECT ZTEXT FROM ZWAMESSAGE").fetchall()


def test_opened_read_only(env):
    settings, conn, wa, _ = env
    src = whatsapp._open(wa.folder / "ChatStorage.sqlite")
    with pytest.raises(sqlite3.OperationalError):
        src.execute("DELETE FROM ZWAMESSAGE")


# ---------- not there, turned off, layout changed ----------

def test_not_installed_changes_nothing(env, tmp_path, monkeypatch):
    _, conn, _, _ = env
    monkeypatch.setenv("CRM_WHATSAPP_DIRS", str(tmp_path / "nowhere"))
    sam, _, _ = _people(conn)
    conn.execute("INSERT INTO whatsapp_activity_days VALUES (?, '2026-11-30', 1, 1)", (sam,))
    conn.commit()
    assert whatsapp.sync(conn, config.load(), TODAY) == whatsapp.Result()
    assert _days(conn, sam) == [("2026-11-30", 1, 1)]
    assert "not found" in whatsapp.describe(whatsapp.Result())


def test_turned_off(monkeypatch):
    monkeypatch.setenv("CRM_WHATSAPP", "0")
    assert config.load().whatsapp_dirs == ()
    monkeypatch.delenv("CRM_WHATSAPP")
    monkeypatch.delenv("CRM_WHATSAPP_DIRS")
    dirs = config.load().whatsapp_dirs
    assert [d.name for d in dirs] == ["group.net.whatsapp.WhatsApp.shared", "group.net.whatsapp.WhatsAppSMB.shared"]


def test_changed_layout_stops_only_whatsapp(env):
    settings, conn, wa, _ = env
    wa.db.execute("ALTER TABLE ZWAMESSAGE RENAME COLUMN ZISFROMME TO ZFROMME")
    wa.db.commit()
    with pytest.raises(whatsapp.WhatsAppError, match="ZISFROMME"):
        whatsapp.sync(conn, settings, TODAY)
    assert "WhatsApp counting skipped" in whatsapp.sync_quietly(conn, settings, TODAY)


def test_sync_stats_command(env, capsys):
    settings, conn, wa, _ = env
    _people(conn)
    wa.say(wa.chat("12065550101@s.whatsapp.net"), "2026-11-30")
    code = cli.main(["--today", TODAY.isoformat(), "sync-stats"])
    out = capsys.readouterr()
    assert code == 1 and "Messages: couldn't read it" in out.err   # no chat.db in tests
    assert "WhatsApp: 1 contact(s) in touch" in out.out             # WhatsApp still ran


def test_run_daily_counts_whatsapp_and_carries_on(env, capsys):
    settings, conn, wa, _ = env
    sam, _, _ = _people(conn)
    wa.say(wa.chat("12065550101@s.whatsapp.net"), "2026-11-30")
    assert cli.main(["--today", TODAY.isoformat(), "run-daily"]) == 0
    assert _days(conn, sam) == [("2026-11-30", 0, 1)]
    wa.db.execute("DROP TABLE ZWAMESSAGE")
    wa.db.commit()
    assert cli.main(["--today", TODAY.isoformat(), "run-daily"]) == 0
    assert "WhatsApp counting skipped" in capsys.readouterr().err


def test_adding_someone_counts_their_whatsapp(env):
    settings, conn, wa, _ = env
    wa.say(wa.chat("12065550101@s.whatsapp.net"), "2026-11-30")
    sam = manage.add_contact(conn, "Sam", SAM)
    service.refresh_messages(conn, settings, TODAY)
    assert _days(conn, sam) == [("2026-11-30", 0, 1)]


# ---------- added to Messages for being in touch ----------

def _messages(conn, cid, day, sent, received, last=None):
    conn.execute("INSERT INTO contact_activity_days VALUES (?, ?, ?, ?)", (cid, day, sent, received))
    conn.execute("INSERT INTO contact_activity VALUES (?, ?, ?, ?) ON CONFLICT DO UPDATE SET "
                 "sent = sent + excluded.sent, received = received + excluded.received",
                 (cid, day[:7], sent, received))
    if last:
        conn.execute("INSERT INTO contact_stats (contact_id, last_sent_at, last_received_at) VALUES (?, ?, NULL)",
                     (cid, last))
    conn.commit()


def test_report_adds_whatsapp_and_says_how_much(env):
    settings, conn, wa, _ = env
    sam, bo, cy = _people(conn)
    _messages(conn, sam, "2026-10-10", 3, 2, last="2026-10-10 12:00:00")
    wa.say(wa.chat("12065550101@s.whatsapp.net"), "2026-11-30", n=4)
    _messages(conn, bo, "2026-11-01", 1, 1, last="2026-11-01 12:00:00")
    whatsapp.sync(conn, settings, TODAY)
    data = activity.report(conn, TODAY, 3)
    by = {p["name"]: p for p in data["people"]}
    assert (by["Sam"]["total"], by["Sam"]["whatsapp"], by["Sam"]["received"]) == (9, 4, 6)
    assert by["Sam"]["last_contact"] == "2026-11-30 12:00:00"      # WhatsApp was more recent
    assert by["Bo"]["last_contact"] == "2026-11-01 12:00:00" and by["Bo"]["whatsapp"] == 0
    assert [p["name"] for p in data["people"]] == ["Cy", "Bo", "Sam"]  # longest silence first
    assert data["totals"]["whatsapp"] == 4
    months = activity.contact_months(conn, sam, TODAY, 3)
    assert [(m["month"], m["sent"] + m["received"], m["whatsapp"]) for m in months] == [
        ("2026-10", 5, 0), ("2026-11", 4, 4), ("2026-12", 0, 0)]


def test_rhythm_window_and_reach_out_count_whatsapp(env):
    settings, conn, wa, _ = env
    sam, bo, _ = _people(conn)
    chat = wa.chat("12065550101@s.whatsapp.net")
    for day in ("2026-11-02", "2026-11-09", "2026-11-16", "2026-11-23", "2026-11-30"):
        wa.say(chat, day)
    whatsapp.sync(conn, settings, TODAY)
    assert activity.rhythms(conn, TODAY)[sam]["usual_gap"] == 7
    assert activity.window_totals(conn, TODAY, days=7)[sam] == 1
    tags.tag_contacts(conn, "close friends", [sam, bo])
    reminders.set_tag_every(conn, "close friends", 30)
    due = {r["name"] for r in reminders.due(conn, TODAY) if r["due"]}
    assert "Sam" not in due        # in touch on WhatsApp two days ago


def test_stale_uses_whatsapp(env):
    settings, conn, wa, _ = env
    _people(conn)
    wa.say(wa.chat("12065550101@s.whatsapp.net"), "2026-11-30")
    whatsapp.sync(conn, settings, TODAY)
    stale = {r["name"] for r in service.stale_contacts(conn, 3650)}
    assert "Sam" not in stale and {"Bo", "Cy"} <= stale


def test_api_contact_shows_whatsapp(env):
    settings, conn, wa, _ = env
    sam, _, _ = _people(conn)
    wa.say(wa.chat("12065550101@s.whatsapp.net"), "2026-11-30", mine=True)
    whatsapp.sync(conn, settings, TODAY)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    c = client.get(f"/contacts/{sam}", params={"today": TODAY.isoformat()}, headers=H).json()
    assert c["whatsapp_last_sent_at"] == "2026-11-30 12:00:00" and c["whatsapp_last_received_at"] is None
    assert c["last_sent_at"] == "2026-11-30 12:00:00"
    report = client.get("/report", params={"today": TODAY.isoformat(), "months": 3}, headers=H).json()
    assert {p["name"]: p["whatsapp"] for p in report["people"]}["Sam"] == 1


def test_removing_a_contact_removes_their_whatsapp_counts(env):
    settings, conn, wa, _ = env
    sam, _, _ = _people(conn)
    wa.say(wa.chat("12065550101@s.whatsapp.net"), "2026-11-30")
    whatsapp.sync(conn, settings, TODAY)
    manage.remove_contact(conn, sam)
    for table in ("whatsapp_activity_days", "whatsapp_activity", "whatsapp_stats"):
        assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def test_cli_report_shows_the_split(env, capsys):
    settings, conn, wa, _ = env
    sam, bo, _ = _people(conn)
    _messages(conn, sam, "2026-11-10", 3, 2, last="2026-11-10 12:00:00")
    _messages(conn, bo, "2026-11-10", 1, 0, last="2026-11-10 12:00:00")
    wa.say(wa.chat("12065550101@s.whatsapp.net"), "2026-11-30", n=4)
    whatsapp.sync(conn, settings, TODAY)
    assert cli.main(["--today", TODAY.isoformat(), "report", "--months", "3"]) == 0
    out = capsys.readouterr().out
    sam_line = next(line for line in out.splitlines() if line.strip().startswith("Sam"))
    bo_line = next(line for line in out.splitlines() if line.strip().startswith("Bo"))
    assert sam_line.endswith("Messages 5 · WhatsApp 4") and "WhatsApp" not in bo_line
    assert "Messages 6 · WhatsApp 4" in out          # the totals line
    assert cli.main(["--today", TODAY.isoformat(), "report", "--contact", str(sam), "--months", "2"]) == 0
    assert "(Messages 5 · WhatsApp 4)" in capsys.readouterr().out
