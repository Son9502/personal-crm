"""Holidays stored in the database: fixed, weekday-rule and listed-per-year dates."""

import sqlite3
from datetime import date

import pytest

from crm import cli, config, db, holidays, manage, service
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


def _outbox(conn, outbox_id):
    return conn.execute("SELECT * FROM outbox WHERE id = ?", (outbox_id,)).fetchone()


def _easter(year):  # anonymous Gregorian algorithm, to check the seeded dates
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (b - (b + 8) // 25 + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    return date(year, (h + l_ - 7 * m + 114) // 31, (h + l_ - 7 * m + 114) % 31 + 1)


# ---------- date rules ----------

@pytest.mark.parametrize("year, month, weekday, nth, expected", [
    (2026, 11, 3, 4, date(2026, 11, 26)),   # Thanksgiving
    (2027, 5, 6, 2, date(2027, 5, 9)),      # Mother's Day
    (2026, 5, 0, -1, date(2026, 5, 25)),    # Memorial Day (last Monday)
    (2026, 9, 0, 1, date(2026, 9, 7)),      # Labor Day; Sept 1 is a Tuesday
    (2026, 3, 6, -1, date(2026, 3, 29)),    # last Sunday when the month ends on a Tuesday
])
def test_nth_weekday(year, month, weekday, nth, expected):
    assert holidays.nth_weekday(year, month, weekday, nth) == expected


@pytest.mark.parametrize("text, expected", [
    ("4th thu nov", (4, 3, 11)),
    ("4th Thursday of November", (4, 3, 11)),
    ("last mon may", (-1, 0, 5)),
    ("second sun, may", (2, 6, 5)),
])
def test_parse_rule(text, expected):
    assert holidays.parse_rule(text) == expected


@pytest.mark.parametrize("text", ["5th mon may", "4th xyz nov", "4th thu", "4th t nov", "mon may"])
def test_parse_rule_rejects_bad_rules(text):
    with pytest.raises(UserError, match="Can't read rule"):
        holidays.parse_rule(text)


def test_listed_holiday_has_no_date_for_unlisted_year():
    h = holidays.Holiday(1, "Diwali", "listed", dates={2026: date(2026, 11, 8)})
    assert h.on(2026) == date(2026, 11, 8)
    assert h.on(2027) is None
    assert h.next_on(date(2026, 11, 1)) == date(2026, 11, 8)
    assert h.next_on(date(2026, 11, 9)) is None


def test_next_on_wraps_into_next_year():
    h = holidays.Holiday(1, "Thanksgiving", "weekday", month=11, weekday=3, nth=4)
    assert h.next_on(date(2026, 11, 27)) == date(2027, 11, 25)


# ---------- seeded holidays and migration ----------

def test_seeded_holidays(env):
    _, conn = env
    by_name = {h.name: h for h in holidays.load(conn)}
    assert {"Christmas", "Thanksgiving", "Mother's Day", "Easter", "Lunar New Year"} <= set(by_name)
    assert by_name["Thanksgiving"].on(2026) == date(2026, 11, 26)
    assert by_name["Christmas"].greeting == "Merry Christmas"
    easter = by_name["Easter"]
    assert easter.dates and all(d == _easter(y) for y, d in easter.dates.items())


def test_migration_links_existing_holiday_occasions(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    settings = config.load()
    legacy = sqlite3.connect(settings.db_path)
    first, second = db.migrations()[0][2], db.migrations()[1][2]
    legacy.executescript(first + "\n" + second + "\nPRAGMA user_version = 2;")
    legacy.execute("INSERT INTO contacts (name, handle) VALUES ('A', '+1001')")
    legacy.executemany(
        "INSERT INTO occasions (contact_id, kind, label, month, day) VALUES (1, ?, ?, ?, ?)",
        [("holiday", "Christmas", 12, 25), ("holiday", "Festivus", 12, 23),
         ("birthday", "Birthday", 3, 14)],
    )
    legacy.commit()
    legacy.close()

    conn = db.connect(settings)
    rows = {r["label"]: r for r in conn.execute(
        "SELECT o.label, o.holiday_id, h.name, h.rule, h.month, h.day FROM occasions o "
        "LEFT JOIN holidays h ON h.id = o.holiday_id")}
    assert rows["Christmas"]["name"] == "Christmas"
    assert (rows["Festivus"]["rule"], rows["Festivus"]["month"], rows["Festivus"]["day"]) == (
        "fixed", 12, 23)
    assert rows["Birthday"]["holiday_id"] is None


# ---------- add ----------

def test_add_each_kind_of_holiday(env):
    _, conn = env
    pi = manage.get_holiday(conn, str(manage.add_holiday(conn, "Pi Day", date_value="03-14")))
    labor = manage.get_holiday(conn, str(manage.add_holiday(conn, "Labor Day", rule="1st mon sep")))
    diwali = manage.get_holiday(
        conn, str(manage.add_holiday(conn, "Diwali", listed=["2026-11-08", "2027-10-29"])))
    assert pi.on(2027) == date(2027, 3, 14)
    assert labor.on(2027) == date(2027, 9, 6)
    assert diwali.on(2027) == date(2027, 10, 29) and diwali.on(2028) is None
    assert manage.add_holiday(conn, "Holi", listed=[])  # dates can come later


@pytest.mark.parametrize("kwargs, error", [
    ({"name": "christmas", "date_value": "12-25"}, "already a holiday"),
    ({"name": "Christmas’s", "date_value": "12-25"}, None),  # different name: allowed
    ({"name": "  ", "date_value": "12-25"}, "can't be empty"),
    ({"name": "2027", "date_value": "12-25"}, "just a number"),
    ({"name": "X"}, "Give the holiday's date"),
    ({"name": "X", "date_value": "2026-12-25"}, "MM-DD"),
    ({"name": "X", "date_value": "02-30"}, "Bad date"),
    ({"name": "X", "date_value": "12-25", "rule": "1st mon sep"}, "only one"),
    ({"name": "X", "listed": ["12-25"]}, "YYYY-MM-DD"),
    ({"name": "X", "listed": ["2026-11-08", "2026-11-09"]}, "Two dates for 2026"),
])
def test_add_holiday_validation(env, kwargs, error):
    _, conn = env
    if error is None:
        manage.add_holiday(conn, **kwargs)
    else:
        with pytest.raises(UserError, match=error):
            manage.add_holiday(conn, **kwargs)


def test_find_by_name_or_id_ignores_case_and_apostrophe_style(env):
    _, conn = env
    h = manage.get_holiday(conn, "mother’s day")
    assert h.name == "Mother's Day"
    assert manage.get_holiday(conn, str(h.id)).name == "Mother's Day"
    with pytest.raises(UserError, match="No holiday 'Festivus'"):
        manage.get_holiday(conn, "Festivus")


# ---------- drafting ----------

def test_weekday_holiday_is_drafted_on_its_date(env):
    settings, conn = env
    cid = manage.add_contact(conn, "Sam Rivera", "+1001")
    oid = manage.add_occasion(conn, cid, "holiday", "thanksgiving")
    assert manage.get_occasion(conn, oid)["label"] == "Thanksgiving"
    assert service.plan_drafts(conn, settings, date(2026, 11, 22)) == []  # 4 days out
    [draft] = service.plan_drafts(conn, settings, date(2026, 11, 23))
    row = _outbox(conn, draft)
    assert (row["send_on"], row["body"]) == (
        "2026-11-26", "Happy Thanksgiving, Sam! Hope you're doing well.")


def test_listed_holiday_without_a_date_is_not_drafted_and_warns(env):
    settings, conn = env
    manage.add_holiday(conn, "Diwali", listed=["2026-11-08"])
    cid = manage.add_contact(conn, "Sam", "+1001")
    manage.add_occasion(conn, cid, "holiday", "Diwali", lead_days=30)
    today = date(2027, 10, 20)
    assert service.plan_drafts(conn, settings, today) == []
    [warning] = manage.holiday_warnings(conn, today)
    assert "Diwali has no date listed" in warning and "--add-date" in warning

    manage.edit_holiday(conn, "Diwali", add_dates=["2027-10-29"])
    assert manage.holiday_warnings(conn, today) == []
    [draft] = service.plan_drafts(conn, settings, today)
    assert _outbox(conn, draft)["send_on"] == "2027-10-29"


def test_unused_holiday_without_dates_does_not_warn(env):
    _, conn = env
    manage.add_holiday(conn, "Holi", listed=[])
    assert manage.holiday_warnings(conn, date(2026, 1, 1)) == []


def test_greeting_is_used_and_can_be_changed(env):
    settings, conn = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    manage.add_occasion(conn, cid, "holiday", "Christmas")
    manage.edit_holiday(conn, "Christmas", greeting="Happy holidays")
    [draft] = service.plan_drafts(conn, settings, date(2026, 12, 23))
    assert _outbox(conn, draft)["body"] == "Happy holidays, Sam! Hope you're doing well."


# ---------- edit ----------

def test_changing_the_date_skips_pending_messages_for_the_old_date(env):
    settings, conn = env
    manage.add_holiday(conn, "Pi Day", date_value="03-14")
    cid = manage.add_contact(conn, "Sam", "+1001")
    manage.add_occasion(conn, cid, "holiday", "Pi Day")
    [draft] = service.plan_drafts(conn, settings, date(2027, 3, 12))
    service.set_status(conn, draft, "approved")

    assert manage.edit_holiday(conn, "Pi Day", rule="2nd sat mar") == 1  # Mar 13, 2027
    row = _outbox(conn, draft)
    assert (row["status"], row["error"]) == ("skipped", "holiday date changed")
    [redraft] = service.plan_drafts(conn, settings, date(2027, 3, 12))
    assert _outbox(conn, redraft)["send_on"] == "2027-03-13"


def test_edit_that_keeps_the_date_leaves_messages_alone(env):
    settings, conn = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    manage.add_occasion(conn, cid, "holiday", "Easter")
    [draft] = service.plan_drafts(conn, settings, date(2027, 3, 26))
    assert manage.edit_holiday(conn, "Easter", add_dates=["2036-04-13"]) == 0
    assert manage.edit_holiday(conn, "Easter", remove_years=[2028]) == 0
    assert _outbox(conn, draft)["status"] == "draft"
    assert manage.edit_holiday(conn, "Easter", remove_years=[2027]) == 1
    assert _outbox(conn, draft)["status"] == "skipped"


def test_rename_updates_contacts_occasions(env):
    _, conn = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    oid = manage.add_occasion(conn, cid, "holiday", "Independence Day")
    manage.edit_holiday(conn, "Independence Day", name="Fourth of July")
    assert manage.get_occasion(conn, oid)["label"] == "Fourth of July"
    with pytest.raises(UserError, match="already a holiday"):
        manage.edit_holiday(conn, "Fourth of July", name="christmas")


@pytest.mark.parametrize("kwargs, error", [
    ({}, "Nothing to change"),
    ({"add_dates": ["2027-12-25"]}, "isn't a listed holiday"),
    ({"date_value": "12-26", "listed": True}, "only one"),
])
def test_edit_holiday_validation(env, kwargs, error):
    _, conn = env
    with pytest.raises(UserError, match=error):
        manage.edit_holiday(conn, "Christmas", **kwargs)


def test_switching_to_listed_then_adding_dates(env):
    _, conn = env
    manage.edit_holiday(conn, "Halloween", listed=True, add_dates=["2027-10-30"])
    h = manage.get_holiday(conn, "Halloween")
    assert (h.rule, h.on(2027), h.on(2028)) == ("listed", date(2027, 10, 30), None)


# ---------- remove ----------

def test_remove_holiday_in_use_needs_force(env):
    settings, conn = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    manage.add_occasion(conn, cid, "holiday", "Christmas")
    [old] = service.plan_drafts(conn, settings, date(2025, 12, 23))
    conn.execute("UPDATE outbox SET status = 'sent' WHERE id = ?", (old,))
    [pending] = service.plan_drafts(conn, settings, date(2026, 12, 23))

    with pytest.raises(UserError, match="--force"):
        manage.remove_holiday(conn, "Christmas")
    result = manage.remove_holiday(conn, "Christmas", force=True)
    assert result == {"name": "Christmas", "occasions": 1, "retired": 1}
    assert _outbox(conn, pending)["status"] == "skipped"
    assert _outbox(conn, old)["status"] == "sent"  # history kept
    with pytest.raises(UserError, match="No holiday"):
        manage.get_holiday(conn, "Christmas")


def test_remove_unused_holiday(env):
    _, conn = env
    assert manage.remove_holiday(conn, "Halloween")["occasions"] == 0


# ---------- CSV and CLI ----------

def test_csv_import_accepts_any_holiday_in_any_case(env, tmp_path):
    _, conn = env
    csv = tmp_path / "c.csv"
    csv.write_text("name,kind,handle,birthday,anniversary,holidays,notes\n"
                   "Sam,person,+1001,,,thanksgiving;Easter,\n")
    service.import_csv(conn, csv)
    labels = sorted(r["label"] for r in manage.list_occasions(conn))
    assert labels == ["Easter", "Thanksgiving"]

    csv.write_text("name,kind,handle,birthday,anniversary,holidays,notes\n"
                   "Sam,person,+1001,,,Festivus,\n")
    with pytest.raises(UserError, match="Unknown holiday 'Festivus' for Sam"):
        service.import_csv(conn, csv)


def test_cli_holiday_commands(env, capsys):
    _, conn = env
    assert cli.main(["--today", "2026-11-01", "holiday", "add", "Labor Day",
                     "--rule", "1st mon sep"]) == 0
    assert "1st Monday of September, next 2027-09-06" in capsys.readouterr().out

    assert cli.main(["--today", "2026-11-01", "holiday", "list"]) == 0
    out = capsys.readouterr().out
    assert "Thanksgiving" in out and "4th Thursday of November" in out
    assert "next 2026-11-26" in out

    assert cli.main(["holiday", "edit", "Labor Day", "--name", "Labour Day"]) == 0
    assert "Labour Day: updated" in capsys.readouterr().out
    assert cli.main(["holiday", "remove", "labour day"]) == 0
    assert "Removed Labour Day" in capsys.readouterr().out

    assert cli.main(["holiday", "add", "X", "--rule", "5th mon may"]) == 1
    assert "Can't read rule" in capsys.readouterr().err


def test_cli_plan_prints_holiday_warnings(env, capsys):
    _, conn = env
    cid = manage.add_contact(conn, "Sam", "+1001")
    manage.add_occasion(conn, cid, "holiday", "Lunar New Year")
    assert cli.main(["--today", "2031-01-01", "plan"]) == 0
    assert "! Lunar New Year has no date listed" in capsys.readouterr().out


def _ids(out):
    return [int(line.split()[0][1:]) for line in out.splitlines() if line.startswith("#")]


def test_cli_list_sorting(env, capsys):
    _, conn = env
    manage.add_holiday(conn, "Holi", listed=[])  # no date: sorts last by date
    cli.main(["--today", "2026-11-27", "holiday", "list"])
    out = capsys.readouterr().out.splitlines()
    names = [line[6:26].strip() for line in out]
    assert names[:2] == ["Christmas Eve", "Christmas"] and names[-1] == "Holi"
    cli.main(["holiday", "list", "--sort", "id"])
    ids = _ids(capsys.readouterr().out)
    assert ids == sorted(ids)

    cid = manage.add_contact(conn, "Sam", "+1001")
    manage.add_occasion(conn, cid, "birthday", "01-05")
    manage.add_occasion(conn, cid, "holiday", "Thanksgiving")
    manage.add_occasion(conn, cid, "holiday", "Christmas")
    cli.main(["--today", "2026-11-27", "occasion", "list", "--sort", "date"])
    labels = [line.split()[3] for line in capsys.readouterr().out.splitlines()]
    assert labels == ["Christmas", "Birthday", "Thanksgiving"]
