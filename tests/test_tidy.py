"""The monthly tidy-up: archiving (keeps everything, stops drafts and reminders), archive
suggestions with their cutoffs, add suggestions from Messages counts, decisions, digest,
replies, API and CLI."""

from dataclasses import replace
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from crm import (
    agenda,
    api,
    cli,
    config,
    db,
    maccontacts,
    manage,
    menubar,
    prefs,
    reminders,
    replies,
    service,
    tags,
    tidy,
)
from crm.errors import UserError
from test_activity import FakeChatDB

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
TODAY = date(2026, 12, 10)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.setenv("TZ", "UTC")
    monkeypatch.setenv("CRM_DEFAULT_COUNTRY", "1")
    monkeypatch.delenv("CRM_MY_HANDLE", raising=False)
    fake = FakeChatDB(tmp_path / "chat.db")
    settings = replace(config.load(), chat_db=fake.path)
    conn = db.connect(settings)
    yield settings, conn, fake
    conn.close()


def _person(conn, name, handle, added="2020-01-01", last=None):
    cid = manage.add_contact(conn, name, handle)
    conn.execute("UPDATE contacts SET created_at = ? WHERE id = ?", (added + " 10:00:00", cid))
    if last:
        conn.execute("INSERT INTO contact_stats (contact_id, last_sent_at) VALUES (?, ?)", (cid, last + " 10:00:00"))
    conn.commit()
    return cid


def _ids(rows, key="contact_id"):
    return [r[key] for r in rows]


# ---------- archiving ----------

def test_archiving_keeps_everything_but_stops_drafts_and_lists(env):
    settings, conn, _ = env
    cid = _person(conn, "Sam Lee", "+12065550101")
    manage.add_occasion(conn, cid, "birthday", "1990-12-12")
    reminders.add(conn, cid, "ask about the move", TODAY, TODAY)
    draft = service.write_message(conn, cid, "Hi", TODAY, TODAY)
    assert tidy.archive(conn, cid) == 1
    assert service.get_message(conn, draft)["status"] == "skipped"
    assert service.get_message(conn, draft)["error"] == "contact archived"
    assert cid not in _ids(manage.list_contacts(conn), "id")
    assert cid in _ids(manage.list_contacts(conn, archived=True), "id")
    assert service.plan_drafts(conn, settings, TODAY) == []                     # no birthday draft
    assert not [e for e in agenda.events(conn, TODAY, TODAY + timedelta(days=5), TODAY) if e.get("contact_id") == cid]
    assert conn.execute("SELECT COUNT(*) FROM occasions WHERE contact_id = ?", (cid,)).fetchone()[0] == 1
    with pytest.raises(UserError, match="already archived"):
        tidy.archive(conn, cid)
    tidy.unarchive(conn, cid)
    assert cid in _ids(manage.list_contacts(conn), "id")
    assert len(service.plan_drafts(conn, settings, TODAY)) == 1
    with pytest.raises(UserError, match="isn't archived"):
        tidy.unarchive(conn, cid)


# ---------- archive suggestions ----------

def test_who_is_suggested_for_archiving(env):
    _, conn, _ = env
    quiet = _person(conn, "Quiet One", "+12065550101", last="2025-06-01")
    recent = _person(conn, "Recent", "+12065550102", last="2026-11-01")
    never = _person(conn, "Never", "+12065550103")                          # added 2020, never in touch
    new = _person(conn, "Just Added", "+12065550104", added="2026-11-20")    # never, but new
    birthday = _person(conn, "Has Birthday", "+12065550105", last="2024-06-01")
    manage.add_occasion(conn, birthday, "birthday", "03-14")
    fam = _person(conn, "Family", "+12065550106", last="2023-06-01")
    tags.tag_contacts(conn, "family", [fam])
    tags.set_protected(conn, "family", True)
    nudged = _person(conn, "Has Reminder", "+12065550107", last="2024-01-01")
    reminders.add(conn, nudged, "call about the wedding", TODAY, TODAY)
    touched = _person(conn, "Called Me", "+12065550108", last="2024-01-01")
    from crm import notes
    notes.add_touch(conn, touched, TODAY, "call", day=date(2026, 10, 1))
    group = manage.add_contact(conn, "Family chat", "any;+;chat123", kind="group")
    rows = tidy.archive_candidates(conn, TODAY)
    assert _ids(rows) == [never, fam, quiet]            # longest silence first; fam is past 3 years
    assert recent not in _ids(rows) and new not in _ids(rows) and birthday not in _ids(rows)
    assert nudged not in _ids(rows) and touched not in _ids(rows) and group not in _ids(rows)
    assert next(r for r in rows if r["contact_id"] == fam)["protected"] is True
    # cutoffs are settings; 0 = off / never
    prefs.save(conn, {"tidy_protected_months": "24"})
    assert birthday in _ids(tidy.archive_candidates(conn, TODAY))
    prefs.save(conn, {"tidy_protected_months": "0", "tidy_archive_months": "0"})
    assert tidy.archive_candidates(conn, TODAY) == []


def test_more_cutoff_choices_and_protected_never_sooner(env):
    _, conn, _ = env
    quiet = _person(conn, "Quiet", "+12065550101", last="2026-08-01")          # ~4 months
    bday = _person(conn, "Has Birthday", "+12065550102", last="2026-08-01")
    manage.add_occasion(conn, bday, "birthday", "03-14")
    prefs.save(conn, {"tidy_archive_months": "3", "tidy_protected_months": "120", "tidy_add_min": "50"})
    assert _ids(tidy.archive_candidates(conn, TODAY)) == [quiet]
    prefs.save(conn, {"tidy_archive_months": "9", "tidy_protected_months": "12"})
    assert tidy.archive_candidates(conn, TODAY) == []
    # a protected cutoff shorter than everyone's is raised to everyone's
    prefs.save(conn, {"tidy_archive_months": "3", "tidy_protected_months": "12"})
    assert _ids(tidy.archive_candidates(conn, TODAY)) == [quiet]
    prefs.save(conn, {"tidy_archive_months": "36", "tidy_protected_months": "12"})
    assert tidy.archive_candidates(conn, TODAY) == []
    with pytest.raises(UserError):
        prefs.save(conn, {"tidy_archive_months": "7"})


def test_keep_starts_the_clock_again(env):
    _, conn, _ = env
    cid = _person(conn, "Quiet One", "+12065550101", last="2025-06-01")
    tidy.keep(conn, cid, TODAY)
    assert tidy.archive_candidates(conn, TODAY) == []
    assert _ids(tidy.archive_candidates(conn, TODAY + timedelta(days=370))) == [cid]


# ---------- add suggestions ----------

def _talk(fake, handle, days, sent=3, received=3):
    chat = fake.chat(handle)
    for d in days:
        fake.messages(chat, d, sent=sent, received=received)


def test_who_is_suggested_to_add(env):
    settings, conn, fake = env
    _person(conn, "Known", "+12065550101")
    _talk(fake, "+12065550101", ["2026-11-01", "2026-11-20"])                  # already a contact
    _talk(fake, "+12065550199", ["2026-11-01", "2026-11-20"])                  # 12 messages, both ways
    _talk(fake, "(206) 555-0188", ["2026-11-05"], sent=5, received=0)           # one way only
    _talk(fake, "22395", ["2026-11-05", "2026-11-06"], sent=3, received=3)      # a short code
    _talk(fake, "+12065550177", ["2026-11-05"], sent=2, received=2)             # too few, not rising? 4 < 5
    _talk(fake, "pat@example.com", ["2026-12-01", "2026-12-02"], sent=2, received=2)   # rising, from nothing
    chat = fake.chat("chat999", guid="iMessage;+;chat999")
    fake.messages(chat, "2026-11-10", sent=20, received=20, handle_id=fake.handle("+12065550166"))   # group
    rows = tidy.add_candidates(conn, settings, TODAY)
    assert _ids(rows, "handle") == ["+12065550199", "pat@example.com"]
    assert (rows[0]["sent"], rows[0]["received"]) == (6, 6)
    assert rows[1]["sent"] + rows[1]["received"] == 8          # under 10 but rising (>= 5, more than before)
    tidy.not_this_one(conn, "(206) 555-0199", TODAY)
    assert _ids(tidy.add_candidates(conn, settings, TODAY), "handle") == ["pat@example.com"]
    prefs.save(conn, {"tidy_add_min": "0"})
    assert tidy.add_candidates(conn, settings, TODAY) == []


def test_hints_holidays_and_same_date(env):
    settings, conn, fake = env
    _talk(fake, "+12065550199", ["2024-12-25", "2025-07-04", "2025-12-26", "2026-11-01", "2026-11-20"])
    [row] = tidy.add_candidates(conn, settings, TODAY)
    assert "messages on Christmas" in row["hints"]
    assert any("Dec 25 two years running" in h for h in row["hints"])


def test_your_own_number_is_never_suggested(env, monkeypatch):
    _, conn, fake = env
    monkeypatch.setenv("CRM_MY_HANDLE", "+12065550123")
    settings = replace(config.load(), chat_db=fake.path)
    _talk(fake, "+12065550123", ["2026-11-01", "2026-11-20"])
    assert tidy.add_candidates(conn, settings, TODAY) == []


# ---------- the monthly list ----------

def test_monthly_list_digest_and_answers(env):
    settings, conn, fake = env
    quiet = _person(conn, "Quiet One", "+12065550101", last="2025-06-01")
    _talk(fake, "+12065550199", ["2026-11-01", "2026-11-20"])
    assert tidy.due_this_month(conn, TODAY)
    made = tidy.refresh(conn, settings, TODAY)
    tidy.mark_ran(conn, TODAY)
    assert made["problem"] is None and not tidy.due_this_month(conn, TODAY + timedelta(days=5))
    assert tidy.due_this_month(conn, date(2027, 1, 1))
    s = tidy.suggestions(conn)
    assert (_ids(s["archive"]), _ids(s["add"], "handle")) == ([quiet], ["+12065550199"])
    text = tidy.digest(conn, reply=True)
    assert f"archive? #{quiet} Quiet One (last in touch 2025-06-01)" in text
    assert "add? +12065550199 (6 sent, 6 received in 3 months)" in text and "Reply archive 4" in text
    # answered ones drop off
    tidy.keep(conn, quiet, TODAY)
    added = tidy.add(conn, settings, "+12065550199", "New Friend")
    s = tidy.suggestions(conn)
    assert s["archive"] == [] and s["add"] == [] and tidy.digest(conn) == ""
    assert manage.get_contact(conn, added)["name"] == "New Friend"


def test_without_messages_access_only_archive_suggestions(env):
    settings, conn, _ = env
    _person(conn, "Quiet One", "+12065550101", last="2025-06-01")
    broken = replace(settings, chat_db=settings.home / "nope" / "chat.db")
    made = tidy.refresh(conn, broken, TODAY)
    assert "couldn't read Messages" in made["problem"] and len(tidy.suggestions(conn)["archive"]) == 1


def test_run_daily_makes_it_once_a_month(env, capsys, monkeypatch):
    settings, conn, _ = env
    _person(conn, "Quiet One", "+12065550101", last="2020-06-01")
    monkeypatch.setattr(config, "load", lambda: settings)
    assert cli.main(["--today", TODAY.isoformat(), "run-daily"]) in (0, 1)
    assert "Tidy up (monthly):" in capsys.readouterr().out
    assert cli.main(["--today", (TODAY + timedelta(days=1)).isoformat(), "run-daily"]) in (0, 1)
    assert "Tidy up" not in capsys.readouterr().out


def test_replies(env):
    settings, conn, _ = env
    a = _person(conn, "Quiet One", "+12065550101", last="2025-06-01")
    b = _person(conn, "Quiet Two", "+12065550102", last="2025-06-01")
    c = _person(conn, "Recent", "+12065550103", last="2026-12-01")
    tidy.refresh(conn, settings, TODAY)
    assert replies.parse("archive 4") == [("archive", ["4"])]
    assert replies._run(conn, "archive", [str(a), str(c)], [], TODAY) == [
        f"archived #{a} Quiet One", f"#{c} isn't in this month's tidy-up: do it in the app"]
    assert replies._run(conn, "keep", [str(b)], [], TODAY) == [f"kept #{b} Quiet Two"]
    assert manage.get_contact(conn, a)["archived_at"] and not manage.get_contact(conn, c)["archived_at"]


def test_menu_bar_counts_them(env):
    settings, conn, _ = env
    _person(conn, "Quiet One", "+12065550101", last="2025-06-01")
    tidy.refresh(conn, settings, TODAY)
    s = menubar.read_status(conn, settings, TODAY)
    assert s.tidy == 1 and any(i and i.page == "/suggestions" for i in menubar.items(s, TODAY))


def test_names_from_the_contacts_app(env, monkeypatch):
    _, conn, _ = env
    monkeypatch.setattr(maccontacts, "read", lambda: [
        {"name": "Pat Kim", "phones": [["(206) 555-0199", "mobile"]], "emails": []},
        {"name": "Other", "phones": [["+44 7700 900123", ""]], "emails": [["pat@example.com", ""]]}])
    assert tidy.names_from_contacts(["+12065550199", "pat@example.com", "+19995550000"]) == {
        "+12065550199": "Pat Kim", "pat@example.com": "Other"}


# ---------- API and CLI ----------

def test_api(env, monkeypatch):
    settings, conn, fake = env
    quiet = _person(conn, "Quiet One", "+12065550101", last="2025-06-01")
    _talk(fake, "+12065550199", ["2026-11-01", "2026-11-20"])
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get("/tidy").status_code == 401
    assert client.get("/tidy", headers=H).json()["made_on"] is None
    body = client.post("/tidy/refresh", headers=H).json()
    assert _ids(body["archive"]) == [quiet]                 # (today's real date decides the add window)
    assert client.post(f"/tidy/keep/{quiet}", headers=H).json() == {"ok": True}
    assert client.post(f"/contacts/{quiet}/archive", headers=H).json() == {"skipped": 0}
    assert client.get(f"/contacts/{quiet}", headers=H).json()["archived_at"]
    assert quiet not in _ids(client.get("/contacts", headers=H).json(), "id")
    assert _ids(client.get("/tidy", headers=H).json()["archived"], "id") == [quiet]
    assert client.post(f"/contacts/{quiet}/unarchive", headers=H).json() == {"ok": True}
    assert client.post("/tidy/add", json={"handle": "+12065550199", "name": " "}, headers=H).status_code == 400
    made = client.post("/tidy/add", json={"handle": "+12065550199", "name": "Pat Kim"}, headers=H)
    assert made.status_code == 201 and made.json()["name"] == "Pat Kim"
    assert client.post("/tidy/not", json={"handle": "+12065550188"}, headers=H).json() == {"ok": True}
    monkeypatch.setattr(maccontacts, "read", lambda: [])
    assert client.post("/tidy/names", headers=H).json() == {}
    assert client.patch("/tags/family", json={"protected": True}, headers=H).status_code == 404
    tags.tag_contacts(conn, "family", [quiet])
    assert client.patch("/tags/family", json={"protected": True}, headers=H).json()["protected"] is True


def test_cli(env, capsys, monkeypatch):
    settings, conn, _ = env
    monkeypatch.setattr(config, "load", lambda: settings)
    quiet = _person(conn, "Quiet One", "+12065550101", last="2020-06-01")
    assert cli.main(["tidy"]) == 0 and "No suggestions yet" in capsys.readouterr().out
    assert cli.main(["tidy", "refresh"]) == 0
    out = capsys.readouterr().out
    assert f"archive? #{quiet} Quiet One (last in touch 2020-06-01)" in out
    assert cli.main(["tidy", "archive", str(quiet)]) == 0 and "archived" in capsys.readouterr().out
    assert cli.main(["tidy", "archived"]) == 0 and "Quiet One" in capsys.readouterr().out
    assert cli.main(["tidy", "unarchive", str(quiet)]) == 0 and "back" in capsys.readouterr().out
    assert cli.main(["tidy", "keep", str(quiet)]) == 0 and "kept" in capsys.readouterr().out
    assert cli.main(["tidy", "add", "+12065550199", "Pat Kim"]) == 0 and "Added" in capsys.readouterr().out
    assert cli.main(["tidy", "not", "+12065550188"]) == 0
    tags.tag_contacts(conn, "family", [quiet])
    assert cli.main(["tag", "edit", "family", "--protected"]) == 0 and "protected" in capsys.readouterr().out
    assert cli.main(["tag", "edit", "family"]) == 1
