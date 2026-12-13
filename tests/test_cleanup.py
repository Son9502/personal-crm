"""Deleting in bulk, deleting every contact, starting over, and the import page's
"start with everyone / no one ticked" setting."""

import builtins
import stat
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from crm import api, cleanup, cli, config, db, family, manage, phone, prefs, reminders, service, sessions, tags
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
TODAY = date.today()


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _msg(conn, cid, status, days, body="Hi"):
    when = TODAY + timedelta(days=days)
    mid = service.write_message(conn, cid, f"{body} {status} {days}", when, min(when, TODAY))
    conn.execute("UPDATE outbox SET status = ? WHERE id = ?", (status, mid))
    conn.commit()
    return mid


def _count(conn, key):
    return next(k["count"] for k in cleanup.counts(conn) if k["key"] == key)


def _ids(conn):
    return {r[0] for r in conn.execute("SELECT id FROM outbox")}


# ---------- bulk clean-up ----------

def test_old_messages_go_but_ones_still_to_come_stay(env):
    _, conn = env
    cid = manage.add_contact(conn, "Sam Lee", "+12065550101")
    old_skip, new_skip = _msg(conn, cid, "skipped", -3), _msg(conn, cid, "skipped", 5)
    old_draft, today_draft = _msg(conn, cid, "draft", -3), _msg(conn, cid, "draft", -1)   # yesterday can still go
    old_fail, fresh_fail = _msg(conn, cid, "failed", -5), _msg(conn, cid, "failed", -1)
    old_sent, recent_sent = _msg(conn, cid, "sent", -400), _msg(conn, cid, "sent", -30)
    assert [_count(conn, k) for k in ("skipped", "old_drafts", "failed", "sent_old")] == [1, 1, 1, 1]
    done = cleanup.delete(conn, ["skipped", "old_drafts", "failed", "sent_old"])
    assert done == {"skipped": 1, "old_drafts": 1, "failed": 1, "sent_old": 1}
    assert _ids(conn) == {new_skip, today_draft, fresh_fail, recent_sent}
    assert not {old_skip, old_draft, old_fail, old_sent} & _ids(conn)


def test_unused_holidays_and_empty_tags_and_done_reminders(env):
    _, conn = env
    cid = manage.add_contact(conn, "Sam Lee", "+12065550101")
    manage.add_holiday(conn, "Unused Day", date_value="03-14")
    manage.add_holiday(conn, "Their Day", date_value="04-14")
    manage.add_holiday(conn, "Tag Day", date_value="05-14")
    manage.add_occasion(conn, cid, "holiday", label="Their Day")
    tags.tag_contacts(conn, "family", [cid])
    tags.assign(conn, "Tag Day", ["family"])
    conn.execute("INSERT INTO tags (name) VALUES ('nobody')")
    conn.commit()
    r1 = reminders.add(conn, cid, "ask", TODAY, TODAY)
    reminders.add(conn, cid, "still open", TODAY, TODAY)
    reminders.mark_done(conn, [r1])
    before = {h[0] for h in conn.execute("SELECT name FROM holidays")}
    unused = _count(conn, "unused_holidays")
    assert unused >= 1 and _count(conn, "empty_tags") == 1 and _count(conn, "done_reminders") == 1
    cleanup.delete(conn, ["unused_holidays", "empty_tags", "done_reminders"])
    after = {h[0] for h in conn.execute("SELECT name FROM holidays")}
    assert "Unused Day" in before - after and {"Their Day", "Tag Day"} <= after
    assert [t[0] for t in conn.execute("SELECT name FROM tags")] == ["family"]
    assert [r[0] for r in conn.execute("SELECT body FROM reminders")] == ["still open"]


def test_unknown_or_no_kinds_are_refused(env):
    _, conn = env
    for bad in ([], ["contacts"]):
        with pytest.raises(UserError, match="Pick from"):
            cleanup.delete(conn, bad)


# ---------- every contact, and everything ----------

def test_delete_all_contacts_needs_delete_and_keeps_a_copy(env):
    settings, conn = env
    a = manage.add_contact(conn, "Sam Lee", "+12065550101")
    b = manage.add_contact(conn, "Bo Diddley", "+12065550102")
    manage.add_occasion(conn, a, "birthday", "1990-03-14")
    family.add(conn, a, "husband", other_id=b)
    _msg(conn, a, "sent", -10)
    manage.add_holiday(conn, "Our Day", date_value="06-01")
    for wrong in (None, "", "delete", "yes"):
        with pytest.raises(UserError, match="Type DELETE"):
            cleanup.delete_all_contacts(conn, settings, wrong)
    done = cleanup.delete_all_contacts(conn, settings, "DELETE")
    assert done["contacts"] == 2
    for table in ("contacts", "occasions", "outbox", "relations"):
        assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM holidays WHERE name = 'Our Day'").fetchone()[0] == 1
    copy = settings.db_path.with_name(done["backup"].rsplit("/", 1)[1])
    assert copy.exists() and stat.S_IMODE(copy.stat().st_mode) == 0o600
    with pytest.raises(UserError, match="no contacts"):
        cleanup.delete_all_contacts(conn, settings, "DELETE")


def test_factory_reset_moves_the_old_one_aside(env, monkeypatch):
    settings, conn = env
    manage.add_contact(conn, "Sam Lee", "+12065550101")
    manage.add_holiday(conn, "Our Day", date_value="06-01")
    prefs.save(conn, {"theme": "dark"})
    sessions.create(conn)
    conn.execute("INSERT INTO phone_access (id, host, login) VALUES (1, 'my-mac.ts.net', 'me@example.com')")
    conn.commit()
    holidays_new = None
    conn.close()
    calls = []
    monkeypatch.setattr(phone, "_run", lambda *a: calls.append(a) or "")
    with pytest.raises(UserError, match="Type DELETE"):
        cleanup.factory_reset(settings, "nope")
    done = cleanup.factory_reset(settings, "DELETE")
    assert done["contacts"] == 1 and ("serve", "--https=443", "off") in calls   # tailscale serve stopped
    old = settings.db_path.with_name(done["backup"].rsplit("/", 1)[1])
    assert old.exists() and stat.S_IMODE(old.stat().st_mode) == 0o600
    fresh = db.connect(settings)
    try:
        assert fresh.execute("SELECT COUNT(*) FROM contacts").fetchone()[0] == 0
        assert fresh.execute("SELECT COUNT(*) FROM web_sessions").fetchone()[0] == 0
        assert fresh.execute("SELECT COUNT(*) FROM phone_access").fetchone()[0] == 0
        assert prefs.load(fresh)["theme"] == "system"
        holidays_new = {r[0] for r in fresh.execute("SELECT name FROM holidays")}
    finally:
        fresh.close()
    assert "Our Day" not in holidays_new and "Christmas" in holidays_new     # the defaults are back


# ---------- API ----------

def test_api(env):
    settings, conn = env
    cid = manage.add_contact(conn, "Sam Lee", "+12065550101")
    _msg(conn, cid, "skipped", -3)
    manage.add_holiday(conn, "Our Day", date_value="06-01")
    manage.add_holiday(conn, "Their Day", date_value="07-01")
    manage.add_occasion(conn, cid, "holiday", label="Their Day")
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get("/cleanup").status_code == 401
    kinds = {k["key"]: k["count"] for k in client.get("/cleanup", headers=H).json()}
    assert kinds["skipped"] == 1
    assert client.post("/cleanup", json={"keys": ["skipped"]}, headers=H).json() == {"deleted": {"skipped": 1}}
    assert client.post("/cleanup", json={"keys": ["nope"]}, headers=H).status_code == 400
    # several holidays at once, taken off whoever has them
    ids = [r[0] for r in conn.execute("SELECT id FROM holidays WHERE name IN ('Our Day', 'Their Day')")]
    assert client.post("/holidays/delete", json={"ids": [*ids, 99999]}, headers=H).status_code == 404
    assert conn.execute("SELECT COUNT(*) FROM holidays WHERE id IN (?, ?)", ids).fetchone()[0] == 2   # nothing went
    assert client.post("/holidays/delete", json={"ids": ids}, headers=H).json() == {"deleted": 2, "occasions": 1}
    # every contact
    assert client.post("/contacts/delete-all", json={"confirm": "yes"}, headers=H).status_code == 400
    assert client.post("/contacts/delete-all", json={"confirm": "DELETE"}, headers=H).json()["contacts"] == 1
    # everything (logs this browser out too)
    client.post("/session", json={"token": TOKEN})
    assert client.post("/reset", json={"confirm": "DELETE"}).status_code == 200
    assert client.get("/contacts").status_code == 401


# ---------- CLI ----------

def test_cli_cleanup(env, monkeypatch, capsys):
    _, conn = env
    cid = manage.add_contact(conn, "Sam Lee", "+12065550101")
    _msg(conn, cid, "skipped", -3)
    assert cli.main(["cleanup"]) == 0
    out = capsys.readouterr().out
    assert "skipped" in out and "Skipped messages whose day has passed" in out and "Sam" not in out
    answers = iter(["n", "y"])
    monkeypatch.setattr(builtins, "input", lambda _: next(answers))
    assert cli.main(["cleanup", "skipped"]) == 0 and "Cancelled" in capsys.readouterr().out
    assert cli.main(["cleanup", "skipped"]) == 0 and "Deleted 1 skipped" in capsys.readouterr().out
    assert cli.main(["cleanup", "skipped"]) == 0 and "Nothing to delete" in capsys.readouterr().out
    assert cli.main(["cleanup", "everything"]) == 1


def test_cli_reset(env, monkeypatch, capsys):
    settings, conn = env
    manage.add_contact(conn, "Sam Lee", "+12065550101")
    conn.close()
    answers = iter(["delete", "DELETE", "DELETE"])
    monkeypatch.setattr(builtins, "input", lambda _: next(answers))
    assert cli.main(["reset", "contacts"]) == 0 and "Cancelled" in capsys.readouterr().out
    assert cli.main(["reset", "contacts"]) == 0 and "Deleted 1 contact(s)" in capsys.readouterr().out
    assert cli.main(["reset", "everything"]) == 0 and "Started over" in capsys.readouterr().out
    assert len(list(settings.db_path.parent.glob(f"{settings.db_path.name}.before-*"))) == 2


def test_import_start_ticked_setting(env):
    _, conn = env
    assert prefs.load(conn)["import_ticked"] == "all"
    prefs.save(conn, {"import_ticked": "none"})
    assert prefs.load(conn)["import_ticked"] == "none"
    with pytest.raises(UserError):
        prefs.save(conn, {"import_ticked": "some"})


# ---------- erasing old skipped messages (the daily run) ----------

def test_old_skipped_messages_are_erased_after_the_setting(env):
    _, conn = env
    today = date(2026, 12, 12)
    cid = manage.add_contact(conn, "Sam Lee", "+12065550109")

    def skipped(on):
        mid = conn.execute("INSERT INTO outbox (contact_id, send_on, body, status, source, label) "
                           "VALUES (?, ?, 'hi', 'skipped', 'personal', 'Message')", (cid, on)).lastrowid
        conn.commit()
        return mid
    old, recent, coming = skipped("2026-10-01"), skipped("2026-12-01"), skipped("2026-12-25")
    sent = service.write_message(conn, cid, "sent one", date(2026, 12, 12), date(2026, 12, 12))
    conn.execute("UPDATE outbox SET status = 'sent', send_on = '2026-01-01' WHERE id = ?", (sent,))
    assert prefs.load(conn)["erase_skipped_days"] == "30"
    assert cleanup.erase_old_skipped(conn, 30, today) == 1
    left = {r[0] for r in conn.execute("SELECT id FROM outbox")}
    assert old not in left and {recent, coming, sent} <= left   # never one still to come, nor sent ones
    assert cleanup.erase_old_skipped(conn, 0, today) == 0       # never
    assert cleanup.erase_old_skipped(conn, 7, today) == 1         # Dec 1 is 11 days ago
    assert coming in {r[0] for r in conn.execute("SELECT id FROM outbox")}


def test_the_daily_run_erases_them(env, capsys):
    _, conn = env
    cid = manage.add_contact(conn, "Sam Lee", "+12065550109")
    conn.execute("INSERT INTO outbox (contact_id, send_on, body, status, source, label) "
                 "VALUES (?, '2026-10-01', 'hi', 'skipped', 'personal', 'Message')", (cid,))
    conn.commit()
    prefs.save(conn, {"erase_skipped_days": "90"})
    cli.main(["--today", "2026-12-12", "run-daily"])
    assert "Erased" not in capsys.readouterr().out                 # 72 days: kept
    prefs.save(conn, {"erase_skipped_days": "30"})
    cli.main(["--today", "2026-12-12", "run-daily"])
    assert "Erased 1 skipped message(s) more than 30 days old" in capsys.readouterr().out
    assert conn.execute("SELECT COUNT(*) FROM outbox WHERE status = 'skipped'").fetchone()[0] == 0
