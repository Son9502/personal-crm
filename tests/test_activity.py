"""Monthly activity from Messages (counts only) and the reports built on it."""

import sqlite3
import urllib.request
from dataclasses import replace
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from crm import activity, api, chatdb, cli, config, db, drafts, manage, tags

APPLE_EPOCH = datetime(2001, 1, 1, tzinfo=UTC)
TODAY = date(2026, 11, 29)
TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}


def _apple_ns(iso):
    when = datetime.strptime(iso, "%Y-%m-%d").replace(hour=12, tzinfo=UTC)
    return int((when - APPLE_EPOCH).total_seconds() * 1e9)


class FakeChatDB:
    def __init__(self, path):
        self.path = path
        self.conn = sqlite3.connect(path)
        self.conn.executescript("""
            CREATE TABLE handle (ROWID INTEGER PRIMARY KEY, id TEXT, service TEXT);
            CREATE TABLE chat (ROWID INTEGER PRIMARY KEY, guid TEXT, chat_identifier TEXT);
            CREATE TABLE message (ROWID INTEGER PRIMARY KEY, date INTEGER, is_from_me INTEGER,
                                  error INTEGER DEFAULT 0, is_sent INTEGER DEFAULT 1,
                                  is_delivered INTEGER DEFAULT 1, handle_id INTEGER, text TEXT);
            CREATE TABLE chat_message_join (chat_id INTEGER, message_id INTEGER);
        """)

    def chat(self, identifier, guid=None):
        chat_id = self.conn.execute("INSERT INTO chat (guid, chat_identifier) VALUES (?, ?)",
                                    (guid or f"iMessage;-;{identifier}", identifier)).lastrowid
        if not identifier.startswith("chat"):  # one-to-one: messages carry the other person's handle
            self.handles = getattr(self, "handles", {})
            self.handles[chat_id] = self.handle(identifier)
        return chat_id

    def handle(self, ident, service="iMessage"):
        return self.conn.execute("INSERT INTO handle (id, service) VALUES (?, ?)",
                                 (ident, service)).lastrowid

    def messages(self, chat_id, day, sent=0, received=0, handle_id=None):
        for from_me, n in ((1, sent), (0, received)):
            for _ in range(n):
                mid = self.conn.execute(
                    "INSERT INTO message (date, is_from_me, handle_id, text) VALUES (?, ?, ?, 'secret')",
                    (_apple_ns(day), from_me,
                     handle_id or getattr(self, "handles", {}).get(chat_id))).lastrowid
                self.conn.execute("INSERT INTO chat_message_join VALUES (?, ?)", (chat_id, mid))
        self.conn.commit()


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.setenv("TZ", "UTC")
    monkeypatch.delenv("CRM_OLLAMA_MODEL", raising=False)
    monkeypatch.delenv("CRM_OLLAMA_URL", raising=False)
    monkeypatch.delenv("CRM_OLLAMA_ALLOW_REMOTE", raising=False)
    fake = FakeChatDB(tmp_path / "chat.db")
    settings = replace(config.load(), chat_db=fake.path)
    conn = db.connect(settings)
    yield settings, conn, fake
    conn.close()


def _people(conn, fake):
    """Ada: busy every month. Bo: one message long ago. Cy: nothing. Plus a group chat."""
    ada = manage.add_contact(conn, "Ada Lovelace", "+1 (206) 555-0101")
    bo = manage.add_contact(conn, "Bo", "+12065550102")
    cy = manage.add_contact(conn, "Cy", "+12065550103")
    group = manage.add_contact(conn, "Book club", "iMessage;+;chat99", kind="group")
    tags.tag_contacts(conn, "family", [ada, bo])
    tags.tag_contacts(conn, "college", [cy])
    a = fake.chat("+12065550101")
    fake.messages(a, "2026-09-15", sent=2, received=3)
    fake.messages(a, "2026-10-15", sent=1)
    fake.messages(a, "2026-11-15", sent=4, received=4)
    a_sms = fake.chat("+12065550101", guid="SMS;-;+12065550101")  # same person over SMS
    fake.messages(a_sms, "2026-11-16", received=1)
    fake.messages(fake.chat("+12065550102"), "2026-03-15", received=1)  # 9 months ago
    g = fake.chat("chat99", guid="iMessage;+;chat99")
    fake.messages(g, "2026-11-10", sent=1, received=5, handle_id=fake.handle("+12065550101"))
    fake.messages(fake.chat("+19995550000"), "2026-11-10", sent=7)  # not a contact
    return ada, bo, cy, group


def _months(conn, cid):
    return {r["month"]: (r["sent"], r["received"]) for r in conn.execute(
        "SELECT month, sent, received FROM contact_activity WHERE contact_id = ?", (cid,))}


# ---------- syncing ----------

def test_sync_counts_each_month(env):
    settings, conn, fake = env
    ada, bo, cy, group = _people(conn, fake)
    assert chatdb.sync_activity(conn, settings, TODAY) == 3
    assert _months(conn, ada) == {"2026-09": (2, 3), "2026-10": (1, 0), "2026-11": (4, 5)}
    assert _months(conn, bo) == {"2026-03": (0, 1)}
    assert _months(conn, cy) == {}


def test_last_contact_keeps_groups_and_people_apart(env):
    """A message someone posts in a group chat dates the group, not them."""
    settings, conn, fake = env
    ada, bo, _, group = _people(conn, fake)
    g = fake.chat("chat77", guid="any;+;chat77")
    manage.add_contact(conn, "Bo and Ada", "iMessage;+;chat77", kind="group")
    fake.messages(g, "2026-11-20", received=2, handle_id=fake.handle("+12065550102"))
    chatdb.sync_stats(conn, settings)
    stats = {r["contact_id"]: r for r in conn.execute("SELECT * FROM contact_stats")}
    assert stats[bo]["last_received_at"].startswith("2026-03-15")   # not the group's Nov 20
    assert stats[ada]["last_received_at"].startswith("2026-11-16")
    assert stats[group]["last_received_at"].startswith("2026-11-10")
    assert stats[group]["service"] is None
    assert chatdb.last_seen_by_handle(settings)[chatdb.normalize_handle("+12065550102")].startswith("2026-03-15")


def test_group_chats_count_for_the_group_not_the_person(env):
    settings, conn, fake = env
    ada, _, _, group = _people(conn, fake)
    chatdb.sync_activity(conn, settings, TODAY)
    assert _months(conn, group) == {"2026-11": (1, 5)}
    assert _months(conn, ada)["2026-11"] == (4, 5)  # 4+4 one-to-one, +1 SMS; not the group's 5


def test_sync_only_refills_its_window_and_is_repeatable(env):
    settings, conn, fake = env
    ada, bo, *_ = _people(conn, fake)
    chatdb.sync_activity(conn, settings, TODAY, months=3)
    assert _months(conn, bo) == {}  # March is outside Sep-Nov
    conn.execute("INSERT INTO contact_activity VALUES (?, '2020-01', 9, 9)", (bo,))
    chatdb.sync_activity(conn, settings, TODAY, months=3)
    chatdb.sync_activity(conn, settings, TODAY, months=3)
    assert _months(conn, bo) == {"2020-01": (9, 9)}  # older months kept
    assert _months(conn, ada)["2026-11"] == (4, 5)  # not doubled


def test_sync_never_reads_message_text():
    sql = chatdb._ACTIVITY_SQL.lower()
    assert "text" not in sql and "attributedbody" not in sql


def test_removing_a_contact_removes_their_activity(env):
    settings, conn, fake = env
    ada, *_ = _people(conn, fake)
    chatdb.sync_activity(conn, settings, TODAY)
    manage.remove_contact(conn, ada)
    assert _months(conn, ada) == {}


# ---------- reports ----------

def test_months_back_crosses_years():
    assert activity.months_back(date(2026, 2, 10), 4) == ["2025-11", "2025-12", "2026-01", "2026-02"]
    with pytest.raises(manage.UserError, match="between 1 and 120"):
        activity.months_back(TODAY, 0)


def test_report_totals_trend_and_order(env):
    settings, conn, fake = env
    ada, bo, cy, group = _people(conn, fake)
    chatdb.sync_activity(conn, settings, TODAY)
    chatdb.sync_stats(conn, settings)
    data = activity.report(conn, TODAY, 3)
    assert data["months"] == ["2026-09", "2026-10", "2026-11"]
    by = {p["name"]: p for p in data["people"]}
    assert (by["Ada Lovelace"]["sent"], by["Ada Lovelace"]["received"],
            by["Ada Lovelace"]["active_months"], by["Ada Lovelace"]["trend"]) == (7, 8, 3, [5, 1, 9])
    # Longest silence first, never-in-touch at the top; not ordered by how much you talk
    assert [(p["name"], p["days_since"]) for p in data["people"]] == [
        ("Cy", None), ("Bo", 259), ("Book club", 19), ("Ada Lovelace", 13)]
    assert data["totals"] == {"contacts": 4, "in_touch": 2, "quiet": 2, "slipping": 0,
                              "sent": 8, "received": 13, "whatsapp": 0, "calls": 0}


def test_report_for_one_tag(env):
    settings, conn, fake = env
    _people(conn, fake)
    chatdb.sync_activity(conn, settings, TODAY)
    data = activity.report(conn, TODAY, 12, "family")
    assert data["tag"] == "family"
    assert {p["name"]: p["total"] for p in data["people"]} == {"Ada Lovelace": 15, "Bo": 1}
    with pytest.raises(manage.UserError, match="No tag 'nope'"):
        activity.report(conn, TODAY, 6, "nope")


def test_tag_report(env):
    settings, conn, fake = env
    _people(conn, fake)
    chatdb.sync_activity(conn, settings, TODAY)
    chatdb.sync_stats(conn, settings)
    by_name = {t["name"]: t for t in activity.tag_report(conn, TODAY, 3)["tags"]}
    assert by_name["family"] == {"name": "family", "members": 2, "in_touch": 1, "quiet": ["Bo"],
                                 "reached_30d": 1, "sent": 7, "received": 8,
                                 "median_gap": 30, "slipping": []}
    assert by_name["college"]["quiet"] == ["Cy"]


def test_compare(env):
    settings, conn, fake = env
    ada, bo, cy, group = _people(conn, fake)
    chatdb.sync_activity(conn, settings, TODAY)
    conn.execute("INSERT INTO call_days (contact_id, day, outgoing, incoming) VALUES (?, '2026-10-02', 1, 2)", (cy,))
    conn.commit()
    r = activity.compare(conn, [cy, ada, ada, group], TODAY, 3)            # the order given, once each
    assert r["months"] == ["2026-09", "2026-10", "2026-11"]
    assert [(p["name"], p["total"], p["calls"]) for p in r["people"]] == \
        [("Cy", 0, 3), ("Ada Lovelace", 15, 0), ("Book club", 6, 0)]
    assert [(m["sent"], m["received"], m["total"]) for m in r["people"][1]["monthly"]] == \
        [(2, 3, 5), (1, 0, 1), (4, 5, 9)]
    assert [m["calls"] for m in r["people"][0]["monthly"]] == [0, 3, 0]
    assert r["people"][1]["kind"] == "person" and r["people"][1]["photo_id"] is None
    for bad in ([], [ada, bo, cy, group]):
        with pytest.raises(manage.UserError, match="Compare 1 to 3"):
            activity.compare(conn, bad, TODAY)
    with pytest.raises(manage.UserError, match="No contact"):
        activity.compare(conn, [999], TODAY)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get("/report/compare", params={"ids": f"{ada}"}).status_code == 401
    got = client.get("/report/compare", params={"ids": f"{ada},{cy}", "months": 3, "today": "2026-11-29"},
                     headers=H).json()
    assert [p["id"] for p in got["people"]] == [ada, cy] and got["months"][-1] == "2026-11"
    assert client.get("/report/compare", params={"ids": "a,b"}, headers=H).status_code == 400


def test_contact_months_fills_quiet_months(env):
    settings, conn, fake = env
    ada, *_ = _people(conn, fake)
    chatdb.sync_activity(conn, settings, TODAY)
    rows = activity.contact_months(conn, ada, TODAY, 4)
    assert [(r["month"], r["sent"], r["received"]) for r in rows] == [
        ("2026-08", 0, 0), ("2026-09", 2, 3), ("2026-10", 1, 0), ("2026-11", 4, 5)]


# ---------- CLI and API ----------

def test_cli_report_views(env, capsys, monkeypatch):
    settings, conn, fake = env
    ada, *_ = _people(conn, fake)
    monkeypatch.setenv("CRM_CHAT_DB", str(fake.path))
    assert cli.main(["--today", "2026-11-29", "report"]) == 0
    assert "No Messages history synced yet" in capsys.readouterr().out
    assert cli.main(["--today", "2026-11-29", "sync-stats"]) == 0
    assert "Monthly activity: 3 contact(s)" in capsys.readouterr().out

    cli.main(["--today", "2026-11-29", "report", "--months", "3"])
    out = capsys.readouterr().out
    assert "Sep 2026 to Nov 2026" in out and "In touch with 2 of 4; 2 quiet" in out
    assert "Ada Lovelace             13 days ago     every 30d    75%            7     8   3/3    ▄▁█" in out
    order = [line.split()[0] for line in out.splitlines()[2:6]]
    assert order == ["Cy", "Bo", "Book", "Ada"]  # longest silence first

    cli.main(["--today", "2026-11-29", "report", "--quiet", "--months", "3"])
    out = capsys.readouterr().out
    assert "Bo" in out and "Cy" in out and "Ada" not in out

    cli.main(["--today", "2026-11-29", "report", "--by-tag", "--months", "3"])
    assert "family               in touch 1/2   last 30 days 1/2" in capsys.readouterr().out

    cli.main(["--today", "2026-11-29", "report", "--contact", str(ada), "--months", "3"])
    out = capsys.readouterr().out
    assert "Ada Lovelace, last 3 months" in out and "2026-11" in out and "4 / 5" in out


def test_api_report_endpoints(env):
    settings, conn, fake = env
    ada, *_ = _people(conn, fake)
    chatdb.sync_activity(conn, settings, TODAY)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    for path in ("/report", "/report/tags", f"/contacts/{ada}/activity"):
        assert client.get(path).status_code == 401, path
    r = client.get("/report", params={"months": 3, "today": "2026-11-29"}, headers=H).json()
    assert next(p for p in r["people"] if p["id"] == ada)["trend"] == [5, 1, 9]
    t = client.get("/report/tags", params={"months": 3, "today": "2026-11-29"}, headers=H).json()
    assert {x["name"] for x in t["tags"]} == {"family", "college"}
    a = client.get(f"/contacts/{ada}/activity", params={"months": 2, "today": "2026-11-29"},
                   headers=H).json()
    assert a["months"] == [{"month": "2026-10", "sent": 1, "received": 0, "whatsapp": 0},
                           {"month": "2026-11", "sent": 4, "received": 5, "whatsapp": 0}]
    assert client.get("/report", params={"tag": "nope"}, headers=H).status_code == 404
    assert client.get("/report", params={"months": 0}, headers=H).status_code == 400


# ---------- Ollama stays on this Mac ----------

@pytest.mark.parametrize("model,url,allowed,problem", [
    ("llama3.2:3b", "http://127.0.0.1:11434", False, None),
    ("llama3.2:3b", "http://localhost:11434", False, None),
    ("gpt-oss:120b-cloud", "http://127.0.0.1:11434", False, "cloud model"),
    ("qwen3-coder:480b-cloud", "http://127.0.0.1:11434", False, "cloud model"),
    ("llama3.2:3b", "https://ollama.example.com", False, "away from this Mac"),
    ("gpt-oss:120b-cloud", "http://127.0.0.1:11434", True, None),
])
def test_llm_only_used_locally(env, model, url, allowed, problem):
    settings, *_ = env
    s = replace(settings, ollama_model=model, ollama_url=url, ollama_allow_remote=allowed)
    found = drafts.llm_problem(s)
    assert (found is None) if problem is None else (problem in found)


def test_cloud_model_is_never_called(env, monkeypatch):
    settings, *_ = env
    s = replace(settings, ollama_model="gpt-oss:120b-cloud")
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: pytest.fail("called Ollama"))
    contact = {"kind": "person", "name": "Sam", "nickname": None, "notes": "secret notes"}
    assert drafts.polish_with_llm("Happy birthday, Sam!", contact, {"label": "Birthday"}, s) == \
        "Happy birthday, Sam!"


# ---------- sorting by how often you're in touch ----------

@pytest.mark.parametrize("sort,order", [
    ("silence", ["Cy", "Bo", "Book club", "Ada Lovelace"]),   # default: longest silence first
    ("most", ["Ada Lovelace", "Book club", "Bo", "Cy"]),      # 15, 6, 1, 0
    ("least", ["Cy", "Bo", "Book club", "Ada Lovelace"]),
    ("name", ["Ada Lovelace", "Bo", "Book club", "Cy"]),
])
def test_report_sorts(env, sort, order):
    settings, conn, fake = env
    _people(conn, fake)
    chatdb.sync_activity(conn, settings, TODAY)
    chatdb.sync_stats(conn, settings)
    assert [p["name"] for p in activity.report(conn, TODAY, 12, sort=sort)["people"]] == order


def test_report_refuses_unknown_sort(env):
    settings, conn, fake = env
    with pytest.raises(manage.UserError, match="Sort must be one of"):
        activity.report(conn, TODAY, 6, sort="loudest")


def test_cli_report_and_contact_list_by_frequency(env, capsys):
    settings, conn, fake = env
    _people(conn, fake)
    chatdb.sync_activity(conn, settings, TODAY)
    cli.main(["--today", "2026-11-29", "report", "--sort", "most", "--months", "12"])
    order = [line.split()[0] for line in capsys.readouterr().out.splitlines()[2:6]]
    assert order == ["Ada", "Book", "Bo", "Cy"]
    cli.main(["--today", "2026-11-29", "contact", "list", "--sort", "frequent"])
    lines = capsys.readouterr().out.splitlines()
    assert "Ada Lovelace" in lines[0] and "15 message(s) in the last 3 months" in lines[0]
    assert "Book club" in lines[1] and "6 message(s) in the last 3 months" in lines[1]
    assert "0 message(s) in the last 3 months" in lines[-1]


def test_api_sort_and_recent_messages(env):
    settings, conn, fake = env
    ada, *_ = _people(conn, fake)
    chatdb.sync_activity(conn, settings, date.today())
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    r = client.get("/report", params={"months": 12, "sort": "most", "today": "2026-11-29"}, headers=H)
    assert r.json()["people"][0]["name"] == "Ada Lovelace"
    assert client.get("/report", params={"sort": "loudest"}, headers=H).status_code == 422
    contacts = {c["name"]: c for c in client.get("/contacts", headers=H).json()}
    assert "recent_messages" in contacts["Ada Lovelace"] and contacts["Cy"]["recent_messages"] == 0


# ---------- daily counts and timeframes ----------

def _days(conn, cid):
    return {r["day"]: (r["sent"], r["received"]) for r in conn.execute(
        "SELECT day, sent, received FROM contact_activity_days WHERE contact_id = ?", (cid,))}


def test_sync_fills_daily_counts_and_months_match(env):
    settings, conn, fake = env
    ada, *_ = _people(conn, fake)
    chatdb.sync_activity(conn, settings, TODAY)
    assert _days(conn, ada) == {"2026-09-15": (2, 3), "2026-10-15": (1, 0),
                                "2026-11-15": (4, 4), "2026-11-16": (0, 1)}
    assert _months(conn, ada)["2026-11"] == (4, 5)  # the two November days summed


def test_group_contacts_match_either_id_style(env):
    """crm chats gives "any;+;chat99"; Messages' database says "iMessage;+;chat99"."""
    settings, conn, fake = env
    _people(conn, fake)
    newer = manage.add_contact(conn, "Book club (new id)", "any;+;chat99", kind="group")
    chatdb.sync_activity(conn, settings, TODAY)
    assert _months(conn, newer) == {"2026-11": (1, 5)}
    assert chatdb._matches("group", "any;+;chat99", "iMessage;+;chat99", "chat99")
    assert not chatdb._matches("group", "any;+;chat99", "iMessage;+;chat98", "chat98")


@pytest.mark.parametrize("days,months,ada", [
    (1, None, 0), (14, None, 1), (15, None, 9), (16, None, 9), (80, None, 15),
    (None, 1, 9), (None, 3, 15), (None, None, 15),
])
def test_window_totals(env, days, months, ada):
    settings, conn, fake = env
    cid, *_ = _people(conn, fake)
    chatdb.sync_activity(conn, settings, TODAY)
    assert activity.window_totals(conn, TODAY, days=days, months=months).get(cid, 0) == ada


def test_window_validation(env):
    settings, conn, fake = env
    with pytest.raises(manage.UserError, match="days or months, not both"):
        activity.window_totals(conn, TODAY, days=7, months=1)
    with pytest.raises(manage.UserError, match="between 1 and 3650"):
        activity.window_totals(conn, TODAY, days=0)
    assert activity.window_label(30) == "the last 30 days"
    assert activity.window_label(1) == "today"
    assert activity.window_label(months=1) == "this month"


def test_cli_contact_list_over_days(env, capsys):
    settings, conn, fake = env
    _people(conn, fake)
    cli.main(["--today", "2026-11-29", "contact", "list", "--days", "30"])
    captured = capsys.readouterr()
    assert "daily counts fill in at the next crm sync-stats" in captured.err  # not synced yet
    chatdb.sync_activity(conn, settings, TODAY)
    cli.main(["--today", "2026-11-29", "contact", "list", "--days", "20"])  # implies frequent
    lines = capsys.readouterr().out.splitlines()
    assert "Ada Lovelace" in lines[0] and "9 message(s) in the last 20 days" in lines[0]
    assert "Book club" in lines[1] and "6 message(s) in the last 20 days" in lines[1]
    cli.main(["--today", "2026-11-29", "contact", "list", "--months", "12", "--sort", "name"])
    assert "message(s)" not in capsys.readouterr().out  # an explicit sort wins
    with pytest.raises(SystemExit):
        cli.main(["contact", "list", "--days", "7", "--months", "1"])


def test_api_contacts_over_a_window(env):
    settings, conn, fake = env
    ada, *_ = _people(conn, fake)
    chatdb.sync_activity(conn, settings, TODAY)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    get = lambda **p: {c["name"]: c["recent_messages"] for c in client.get(  # noqa: E731
        "/contacts", params={"today": "2026-11-29", **p}, headers=H).json()}
    assert get(days=20)["Ada Lovelace"] == 9
    assert get(months=12)["Bo"] == 1
    assert get()["Ada Lovelace"] == 15
    assert client.get("/contacts", params={"days": 7, "months": 1}, headers=H).status_code == 400


# ---------- usual rhythm ----------

def _seed_days(conn, cid, days):
    conn.executemany("INSERT INTO contact_activity_days VALUES (?, ?, 1, 1)",
                     [(cid, d) for d in days])
    conn.commit()


def _every(start, step, n):
    from datetime import timedelta
    return [(date.fromisoformat(start) + timedelta(days=i * step)).isoformat() for i in range(n)]


def test_rhythm_usual_gap_and_slipping(env):
    settings, conn, fake = env
    weekly = manage.add_contact(conn, "Weekly", "+12065550201")
    daily = manage.add_contact(conn, "Daily", "+12065550202")
    sparse = manage.add_contact(conn, "Sparse", "+12065550203")
    _seed_days(conn, weekly, _every("2026-09-01", 7, 8))    # every 7 days, last Oct 20
    _seed_days(conn, daily, _every("2026-11-20", 1, 5))     # every day, last Nov 24
    _seed_days(conn, sparse, ["2026-11-01", "2026-11-20"])  # too little to call a rhythm
    r = activity.rhythms(conn, TODAY)
    assert r[weekly] == {"usual_gap": 7, "active_days": 8, "silence": 40, "slipping": True,
                         "overdue_by": 33}
    # every day, 5 days quiet: twice the gap, but under the one-week floor
    assert (r[daily]["usual_gap"], r[daily]["silence"], r[daily]["slipping"]) == (1, 5, False)
    assert (r[sparse]["usual_gap"], r[sparse]["slipping"]) == (None, False)
    assert activity.describe_rhythm(r[weekly]) == "usually every 7 days; it's been 40 days"
    assert activity.describe_rhythm(r[daily]) == "usually every day; it's been 5 days"
    assert activity.describe_rhythm(r[sparse]).startswith("not enough history yet (2 day(s)")
    assert activity.describe_rhythm(None) == "not in touch in the last year"


def test_rhythm_uses_the_median_so_one_long_break_doesnt_skew_it(env):
    settings, conn, fake = env
    cid = manage.add_contact(conn, "Mostly weekly", "+12065550204")
    _seed_days(conn, cid, ["2026-06-01", "2026-09-01", "2026-09-08", "2026-09-15",
                           "2026-09-22", "2026-11-25"])   # gaps 92, 7, 7, 7, 64
    assert activity.rhythms(conn, TODAY)[cid]["usual_gap"] == 7


def test_rhythm_ignores_days_older_than_a_year(env):
    settings, conn, fake = env
    cid = manage.add_contact(conn, "Old friend", "+12065550205")
    _seed_days(conn, cid, _every("2025-01-01", 3, 20))
    assert cid not in activity.rhythms(conn, TODAY)


def test_report_slipping_and_tag_median(env, capsys):
    settings, conn, fake = env
    weekly = manage.add_contact(conn, "Weekly", "+12065550201")
    fine = manage.add_contact(conn, "Fine", "+12065550206")
    _seed_days(conn, weekly, _every("2026-09-01", 7, 8))
    _seed_days(conn, fine, _every("2026-11-01", 4, 7))     # every 4 days, last Nov 25
    tags.tag_contacts(conn, "gym", [weekly, fine])
    data = activity.report(conn, TODAY, 3, slipping_only=True)
    assert [(p["name"], p["overdue_by"]) for p in data["people"]] == [("Weekly", 33)]
    assert data["totals"]["slipping"] == 1
    gym = next(t for t in activity.tag_report(conn, TODAY, 3)["tags"] if t["name"] == "gym")
    assert (gym["median_gap"], gym["slipping"]) == (6, ["Weekly"])  # median of 7 and 4

    cli.main(["--today", "2026-11-29", "report", "--slipping"])
    out = capsys.readouterr().out
    assert "Weekly" in out and "usually every 7 days; it's been 40 days (33 days past)" in out
    assert "Fine" not in out
    cli.main(["--today", "2026-11-29", "report", "--by-tag"])
    assert "median gap every 6d" in (out := capsys.readouterr().out) and "slipping: Weekly" in out
    cli.main(["--today", "2026-11-29", "report", "--contact", str(weekly)])
    assert "Usually every 7 days; it's been 40 days  (slipping)" in capsys.readouterr().out
    cli.main(["--today", "2026-11-29", "report"])
    assert "1 slipping (crm report --slipping)" in capsys.readouterr().out


def test_nobody_slipping_says_so(env, capsys):
    settings, conn, fake = env
    cli.main(["--today", "2026-11-29", "report", "--slipping"])
    assert "Nobody's slipping." in capsys.readouterr().out


def test_api_rhythm(env):
    settings, conn, fake = env
    weekly = manage.add_contact(conn, "Weekly", "+12065550201")
    _seed_days(conn, weekly, _every("2026-09-01", 7, 8))
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    a = client.get(f"/contacts/{weekly}/activity", params={"today": "2026-11-29"}, headers=H).json()
    assert (a["rhythm"]["usual_gap"], a["rhythm"]["slipping"]) == (7, True)
    assert a["rhythm"]["text"] == "usually every 7 days; it's been 40 days"
    r = client.get("/report", params={"slipping": "true", "today": "2026-11-29"}, headers=H).json()
    assert [p["name"] for p in r["people"]] == ["Weekly"]
