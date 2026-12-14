"""Notes, logged calls and catch-ups, follow-up reminders, and reach-out reminders (who's
due a message by interval or usual rhythm), through the CLI, the API and the digest."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, manage, notes, reminders, tags

TODAY = date(2026, 12, 1)
TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_MY_HANDLE", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _last_message(conn, contact_id, day):
    conn.execute("INSERT INTO contact_stats (contact_id, last_sent_at, synced_at) VALUES (?, ?, ?)",
                 (contact_id, f"{day} 12:00:00", f"{TODAY} 08:00:00"))
    conn.commit()


def _active_days(conn, contact_id, days):
    conn.executemany("INSERT INTO contact_activity_days (contact_id, day, sent, received) VALUES (?, ?, 1, 0)",
                     [(contact_id, d) for d in days])
    _last_message(conn, contact_id, max(days))


def _people(conn):
    """Sam and Bo are close friends (every 30 days); Cy has no interval but a rhythm."""
    sam = manage.add_contact(conn, "Sam", "+12065550101")
    bo = manage.add_contact(conn, "Bo", "+12065550102")
    cy = manage.add_contact(conn, "Cy", "+12065550103")
    tags.tag_contacts(conn, "close friends", [sam, bo])
    reminders.set_tag_every(conn, "close friends", 30)
    _last_message(conn, sam, "2026-10-20")              # 42 days ago: due, 12 over
    _last_message(conn, bo, "2026-11-20")               # 11 days ago: due in 19
    # Cy: every 5 days until Nov 1 (30 days ago): usual gap 5, slipping
    _active_days(conn, cy, [(date(2026, 11, 1) - timedelta(days=5 * i)).isoformat() for i in range(6)])
    return sam, bo, cy


# ---------- intervals ----------

@pytest.mark.parametrize("text,days", [("30d", 30), ("3w", 21), ("2m", 60), ("1y", 365), ("45", 45),
                                       (" 2 W ", 14), ("off", None), ("", None), (None, None)])
def test_parse_every(text, days):
    assert reminders.parse_every(text) == days


@pytest.mark.parametrize("bad", ["0d", "soon", "-3d", "4000d"])
def test_parse_every_refuses(bad):
    with pytest.raises(manage.UserError):
        reminders.parse_every(bad)


def test_date_in_uses_calendar_months():
    assert reminders.date_in(date(2026, 1, 31), "1m") == date(2026, 2, 28)
    assert reminders.date_in(TODAY, "2w") == date(2026, 12, 15)
    assert reminders.date_in(TODAY, "1y") == date(2027, 12, 1)


def test_describe_every():
    assert [reminders.describe_every(d) for d in (None, 0, 1, 7, 14, 30, 60, 365, 10)] == [
        "not set", "never", "every day", "every week", "every 2 weeks", "every month",
        "every 2 months", "every year", "every 10 days"]


def test_the_most_frequent_tag_wins_and_a_persons_own_beats_tags(env):
    _, conn = env
    sam = manage.add_contact(conn, "Sam", "+12065550101")
    tags.tag_contacts(conn, "family", [sam])
    tags.tag_contacts(conn, "close friends", [sam])
    reminders.set_tag_every(conn, "family", 60)
    reminders.set_tag_every(conn, "close friends", 14)
    assert reminders.intervals(conn)[sam] == (14, "close friends")
    reminders.set_contact_every(conn, sam, 45)
    assert reminders.intervals(conn)[sam] == (45, "their own")
    reminders.set_contact_every(conn, sam, None)
    assert reminders.intervals(conn)[sam] == (14, "close friends")


# ---------- who's due ----------

def test_due_by_interval_and_by_rhythm(env):
    _, conn = env
    sam, bo, cy = _people(conn)
    rows = reminders.due(conn, TODAY)
    assert [(r["name"], r["overdue_by"]) for r in rows] == [("Cy", 25), ("Sam", 12)]
    assert rows[0]["reasons"] == ["usually every 5 days"]
    assert rows[1]["reasons"] == ["every month, from close friends"]
    assert reminders.describe_due(rows[1]) == \
        "42 days since you were in touch (every month, from close friends)"
    everyone = reminders.due(conn, TODAY, everyone=True)
    assert [(r["name"], r["due"], r["due_in"]) for r in everyone] == [
        ("Cy", True, None), ("Sam", True, None), ("Bo", False, 19)]
    assert [r["name"] for r in reminders.due(conn, TODAY, tag="close friends")] == ["Sam"]
    conn.execute("UPDATE contacts SET photo_id = 5 WHERE id = ?", (sam,))    # their photo, for the list
    assert {r["name"]: r["photo_id"] for r in reminders.due(conn, TODAY)} == {"Cy": None, "Sam": 5}


def test_never_in_touch_comes_first(env):
    _, conn = env
    _people(conn)
    new = manage.add_contact(conn, "Dee", "+12065550104")
    tags.tag_contacts(conn, "close friends", [new])
    rows = reminders.due(conn, TODAY)
    assert rows[0]["name"] == "Dee" and rows[0]["never_in_touch"]
    assert reminders.describe_due(rows[0]).startswith("never in touch")


def test_a_call_counts_as_being_in_touch(env):
    _, conn = env
    sam, _, cy = _people(conn)
    notes.add_touch(conn, sam, TODAY, "call", "2026-11-28")
    notes.add_touch(conn, cy, TODAY, "in-person")
    assert reminders.due(conn, TODAY) == []
    row = next(r for r in reminders.due(conn, TODAY, everyone=True) if r["id"] == sam)
    assert (row["last_in_touch"], row["last_touch"], row["due_in"]) == ("2026-11-28", "2026-11-28", 27)


def test_snooze_and_never(env):
    _, conn = env
    sam, _, cy = _people(conn)
    reminders.snooze(conn, sam, TODAY + timedelta(days=7))
    reminders.set_contact_every(conn, cy, 0)
    assert reminders.due(conn, TODAY) == []
    everyone = {r["name"]: r for r in reminders.due(conn, TODAY, everyone=True)}
    assert everyone["Sam"]["snoozed_until"] == "2026-12-08" and not everyone["Sam"]["due"]
    assert "Cy" not in everyone                           # never: not even listed
    assert [r["name"] for r in reminders.due(conn, TODAY + timedelta(days=7))] == ["Sam"]  # snooze over


def test_nobody_without_an_interval_or_rhythm(env):
    _, conn = env
    manage.add_contact(conn, "Sam", "+12065550101")
    assert reminders.due(conn, TODAY, everyone=True) == []


# ---------- notes and touches ----------

def test_notes_timeline_and_latest(env):
    _, conn = env
    sam = manage.add_contact(conn, "Sam", "+12065550101")
    old = notes.add_note(conn, sam, "New job", TODAY, "2026-10-01")
    notes.add_note(conn, sam, "Moving to Denver", TODAY)
    notes.add_touch(conn, sam, TODAY, "call", "2026-11-25", "Talked about the move")
    assert [(r["type"], r["day"]) for r in notes.timeline(conn, sam)] == [
        ("note", "2026-12-01"), ("touch", "2026-11-25"), ("note", "2026-10-01")]
    assert notes.latest_notes(conn)[sam]["body"] == "Moving to Denver"
    notes.edit_note(conn, old, TODAY, day="2026-12-01", body="Started the new job")
    assert notes.get_note(conn, old)["body"] == "Started the new job"
    with pytest.raises(manage.UserError, match="future"):
        notes.add_note(conn, sam, "x", TODAY, "2026-12-02")
    with pytest.raises(manage.UserError, match="empty"):
        notes.add_note(conn, sam, "  ", TODAY)
    with pytest.raises(manage.UserError, match="Kind"):
        notes.add_touch(conn, sam, TODAY, "visit")


def test_removing_a_contact_removes_their_notes_and_reminders(env):
    _, conn = env
    sam = manage.add_contact(conn, "Sam", "+12065550101")
    notes.add_note(conn, sam, "x", TODAY)
    notes.add_touch(conn, sam, TODAY)
    reminders.add(conn, sam, "y", TODAY, TODAY)
    manage.remove_contact(conn, sam)
    assert [conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("contact_notes", "contact_touches", "reminders")] == [0, 0, 0]


# ---------- follow-ups ----------

def test_follow_up_reminders(env):
    _, conn = env
    sam = manage.add_contact(conn, "Sam", "+12065550101")
    later = reminders.add(conn, sam, "ask about the apartment", TODAY + timedelta(days=14), TODAY)
    now = reminders.add(conn, sam, "send the recipe", TODAY, TODAY)
    assert [r["id"] for r in reminders.list_reminders(conn, TODAY)] == [now, later]
    assert [r["id"] for r in reminders.list_reminders(conn, TODAY, due_only=True)] == [now]
    assert [r["days_left"] for r in reminders.list_reminders(conn, TODAY + timedelta(days=3))] == [-3, 11]
    assert reminders.mark_done(conn, [now]) == 1 and reminders.mark_done(conn, [now]) == 0
    assert [r["id"] for r in reminders.list_reminders(conn, TODAY)] == [later]
    assert [r["id"] for r in reminders.list_reminders(conn, TODAY, include_done=True)] == [later, now]
    reminders.mark_done(conn, [now], undo=True)
    reminders.edit(conn, later, due_on=TODAY + timedelta(days=1))
    assert reminders.when_text(reminders.list_reminders(conn, TODAY)[1]["days_left"]) == "tomorrow"
    with pytest.raises(manage.UserError, match="passed"):
        reminders.add(conn, sam, "x", TODAY - timedelta(days=1), TODAY)
    reminders.remove(conn, later)
    with pytest.raises(manage.UserError, match="No reminder"):
        reminders.get(conn, later)


@pytest.mark.parametrize("days,text", [(0, "today"), (1, "tomorrow"), (5, "in 5 days"),
                                       (-1, "yesterday"), (-4, "4 days overdue")])
def test_when_text(days, text):
    assert reminders.when_text(days) == text


# ---------- digest ----------

def test_digest_sections(env):
    _, conn = env
    sam, _, cy = _people(conn)
    notes.add_note(conn, sam, "Moving to Denver", TODAY)
    reminders.add(conn, cy, "ask about the race", TODAY, TODAY)
    reminders.add(conn, cy, "later", TODAY + timedelta(days=3), TODAY)
    text = reminders.digest(conn, TODAY)
    assert "Reminders:\n- Cy: ask about the race (reminder 1)" in text and "later" not in text
    assert f"- Cy (#{cy}): 30 days since you were in touch (usually every 5 days)" in text
    assert f"- Sam (#{sam}): 42 days" in text
    assert "  latest note (2026-12-01): Moving to Denver" in text


def test_digest_caps_the_reach_out_list(env):
    _, conn = env
    ids = [manage.add_contact(conn, f"P{i}", f"+1206555{i:04d}") for i in range(7)]
    tags.tag_contacts(conn, "all", ids)
    reminders.set_tag_every(conn, "all", 7)
    text = reminders.digest(conn, TODAY)
    assert text.count("never in touch") == 5 and "…and 2 more: crm due" in text


def test_run_daily_adds_reach_out_to_the_digest(env, capsys):
    _, conn = env
    _people(conn)
    cli.main(["--today", "2026-12-01", "run-daily"])
    out = capsys.readouterr().out
    assert "Reach out:" in out and "- Sam (#1)" in out


def test_empty_digest_when_nothing_is_due(env):
    _, conn = env
    assert reminders.digest(conn, TODAY) == ""


# ---------- CLI ----------

def test_cli_flow(env, capsys):
    _, conn = env
    sam, bo, cy = _people(conn)
    run = lambda *a: (cli.main(["--today", "2026-12-01", *a]), capsys.readouterr())  # noqa: E731
    code, out = run("due")
    assert code == 0 and out.out.index("Cy") < out.out.index("Sam")
    assert run("note", "add", str(sam), "Moving to Denver")[1].out == "Note #1 added\n"
    assert run("touched", str(sam), "--call", "--note", "about the move")[1].out == \
        "Logged: call with Sam on 2026-12-01\n"
    out = run("note", "list", str(sam))[1].out
    assert "#1     2026-12-01  Moving to Denver" in out and "t1     2026-12-01  [Call] about the move" in out
    assert "Removed t1" in run("note", "remove", "t1")[1].out
    assert "Sam: no reach-out reminder until 2026-12-08" in run("snooze", str(sam), "--days", "7")[1].out
    assert "Sam" not in run("due")[1].out
    assert "snoozed until 2026-12-08" in run("due", "--all")[1].out
    assert "Sam: snooze off" in run("snooze", str(sam), "--off")[1].out
    out = run("remind", "add", str(bo), "send the recipe", "--in", "2w")[1].out
    assert out == "Reminder 1: Bo, 2026-12-15 (in 14 days)\n"
    assert "2026-12-15 (in 14 days)" in run("remind", "list")[1].out
    assert "Done: 1" in run("remind", "done", "1")[1].out
    assert "No reminders." in run("remind", "list")[1].out
    assert "every 2 weeks" in run("tag", "edit", "close friends", "--every", "2w")[1].out
    assert run("contact", "edit", str(cy), "--every", "never")[0] == 0
    assert "Cy" not in run("due", "--all")[1].out
    run("contact", "edit", str(cy), "--every", "tags")
    assert manage.get_contact(conn, cy)["every_days"] is None
    code, out = run("remind", "add", str(bo), "x", "--on", "2026-11-01")
    assert code == 1 and "passed" in out.err


# ---------- API ----------

def test_api(env):
    settings, conn = env
    sam, bo, cy = _people(conn)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    q = {"today": "2026-12-01"}
    assert client.get("/due").status_code == 401
    due = client.get("/due", params=q, headers=H).json()
    assert [r["name"] for r in due] == ["Cy", "Sam"] and due[1]["summary"].startswith("42 days")

    r = client.post(f"/contacts/{sam}/notes", params=q, json={"body": "Moving"}, headers=H)
    assert r.status_code == 201
    nid = r.json()["id"]
    assert client.patch(f"/notes/{nid}", params=q, json={"body": "Moving to Denver"},
                        headers=H).json()["body"] == "Moving to Denver"
    t = client.post(f"/contacts/{sam}/touches", params=q, json={"kind": "call"}, headers=H).json()["id"]
    # Same day; their order depends on whether they were saved in the same second.
    assert sorted(x["type"] for x in client.get(f"/contacts/{sam}/notes", headers=H).json()) == ["note", "touch"]
    assert [x["name"] for x in client.get("/due", params=q, headers=H).json()] == ["Cy"]
    assert client.delete(f"/touches/{t}", headers=H).status_code == 200

    rem = client.post(f"/contacts/{bo}/reminders", params=q, json={"body": "recipe", "in_days": 0},
                      headers=H).json()
    assert (rem["due_on"], rem["days_left"]) == ("2026-12-01", 0)
    assert client.post(f"/contacts/{bo}/reminders", params=q, json={"body": "x"},
                       headers=H).status_code == 400
    assert len(client.get("/reminders", params={**q, "due": True}, headers=H).json()) == 1
    assert client.patch(f"/reminders/{rem['id']}", params=q, json={"done": True},
                        headers=H).json()["done_at"]
    assert client.get("/reminders", params=q, headers=H).json() == []

    detail = client.patch(f"/contacts/{sam}/keep-in-touch", params=q,
                          json={"snoozed_until": "2026-12-20"}, headers=H).json()
    assert detail["keep_in_touch"]["snoozed_until"] == "2026-12-20"
    assert detail["latest_note"]["body"] == "Moving to Denver"
    assert client.patch(f"/contacts/{sam}/keep-in-touch", params=q, json={"snoozed_until": "2026-12-01"},
                        headers=H).status_code == 400
    detail = client.patch(f"/contacts/{bo}/keep-in-touch", params=q, json={"every_days": 7},
                          headers=H).json()["keep_in_touch"]
    assert (detail["every_days"], detail["every_from"], detail["due"]) == (7, "their own", True)

    assert client.patch("/tags/close friends", json={"every_days": None}, headers=H).json()["every_days"] is None
    assert client.patch("/tags/close friends", json={"every_days": 14, "name": "besties"},
                        headers=H).json() == {"name": "besties", "every_days": 14, "protected": False,
                                             "reach_out": True}
    assert next(t for t in client.get("/tags", headers=H).json() if t["name"] == "besties")["every_days"] == 14
    report = client.get("/report", params={"months": 3, **q}, headers=H).json()
    assert next(p for p in report["people"] if p["id"] == sam)["latest_note"]["body"] == "Moving to Denver"


def test_recent_notes_across_everyone_and_search(env):
    settings, conn = env
    sam, bo, _ = _people(conn)
    today = date(2026, 12, 1)
    notes.add_note(conn, sam, "Moving to Denver in March", today, "2026-11-20")
    notes.add_note(conn, bo, "New job at the bakery", today, "2026-11-28")
    notes.add_note(conn, sam, "Loves 100% dark chocolate", today)
    got = notes.recent_notes(conn)
    assert got["total"] == 3
    assert [(r["name"], r["day"]) for r in got["rows"]] == [
        ("Sam", "2026-12-01"), ("Bo", "2026-11-28"), ("Sam", "2026-11-20")]
    assert [r["body"] for r in notes.recent_notes(conn, "denver")["rows"]] == ["Moving to Denver in March"]
    assert notes.recent_notes(conn, "bo job")["total"] == 1          # every word, name or text
    assert notes.recent_notes(conn, "sam")["total"] == 2
    assert notes.recent_notes(conn, "100%")["total"] == 1            # % is literal
    assert notes.recent_notes(conn, "0%")["total"] == 1
    assert notes.recent_notes(conn, "_")["total"] == 0
    assert notes.recent_notes(conn, limit=1)["rows"][0]["day"] == "2026-12-01"

    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.get("/notes").status_code == 401
    body = client.get("/notes", params={"q": "bakery"}, headers=H).json()
    assert body["total"] == 1 and body["rows"][0]["contact_id"] == bo
    assert client.get("/notes", params={"limit": 0}, headers=H).status_code == 422
