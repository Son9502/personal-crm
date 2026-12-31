"""Settings: choices, defaults and checks; the daily run at your chosen time (once a day,
checked every 5 minutes); `crm settings`; the API; and exporting contacts as a .vcf file
that Apple Contacts (and `crm import-vcard`) can read back."""

import plistlib
import stat
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, export, manage, prefs, tags, vcard
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
REPO = Path(__file__).resolve().parents[1]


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


# ---------- settings ----------

def test_defaults_and_saving(env):
    _, conn = env
    assert prefs.load(conn) == {"font": "system", "text_size": "medium", "theme": "system", "accent": "green",
                                "date_format": "mdy_text", "time_format": "12h", "week_start": "sunday",
                                "send_spread": "0", "page_size": "25", "import_ticked": "all", "reach_out": "on",
                                "tidy_archive_months": "12", "tidy_protected_months": "36", "tidy_add_min": "10",
                                "whatsapp_nudges": "on", "nudge_night": "send",
                                "erase_skipped_days": "30", "daily_run_time": "09:05",
                                "personalize": "all", "match_style": "off", "reword_drafts": "off"}
    values = prefs.save(conn, {"theme": "DARK", "page_size": "all", "daily_run_time": "8:30"})
    assert (values["theme"], values["page_size"], values["daily_run_time"]) == ("dark", "0", "08:30")
    assert prefs.load(conn)["theme"] == "dark"


def test_nothing_saved_when_one_change_is_wrong(env):
    _, conn = env
    with pytest.raises(UserError, match="accent must be one of"):
        prefs.save(conn, {"theme": "dark", "accent": "neon"})
    assert prefs.load(conn)["theme"] == "system"
    with pytest.raises(UserError, match="No setting"):
        prefs.save(conn, {"wallpaper": "cats"})


def test_an_old_stored_value_falls_back_to_the_default(env):
    _, conn = env
    conn.execute("INSERT INTO preferences (key, value) VALUES ('font', 'comic sans'), ('old_key', 'x')")
    conn.commit()
    assert prefs.load(conn)["font"] == "system" and "old_key" not in prefs.load(conn)


def test_reset(env):
    _, conn = env
    prefs.save(conn, {"theme": "dark", "accent": "blue"})
    assert prefs.reset(conn, ["theme"])["accent"] == "blue"
    assert prefs.load(conn)["theme"] == "system"
    assert prefs.reset(conn) == prefs.defaults()
    with pytest.raises(UserError):
        prefs.reset(conn, ["nope"])


@pytest.mark.parametrize("text,hhmm", [("9:05", "09:05"), ("09:05", "09:05"), ("6:00", "06:00"),
                                       ("12:00", "12:00"), ("8:30am", "08:30"), ("7 AM", "07:00"),
                                       ("11:45 a.m.", "11:45"), ("12 pm", "12:00")])
def test_run_time(text, hhmm):
    assert prefs.parse_run_time(text) == hhmm


@pytest.mark.parametrize("text", ["5:59", "12:01", "1 pm", "13:00", "midnight", "25:00", "9:75", "0 am", ""])
def test_run_time_refused(text):
    with pytest.raises(UserError):
        prefs.parse_run_time(text)


def test_describe_time():
    assert [prefs.describe_time(t) for t in ("06:00", "09:05", "12:00")] == ["6:00 AM", "9:05 AM", "12:00 PM"]


# ---------- the daily run at your time ----------

def test_run_due_once_a_day_at_or_after_the_time(env):
    _, conn = env
    assert not prefs.run_due(conn, datetime(2026, 12, 3, 9, 0))
    assert prefs.run_due(conn, datetime(2026, 12, 3, 9, 5))
    assert not prefs.run_due(conn, datetime(2026, 12, 3, 9, 10))     # already ran today
    assert not prefs.run_due(conn, datetime(2026, 12, 3, 22, 0))
    assert prefs.run_due(conn, datetime(2026, 12, 4, 14, 0))         # Mac asleep all morning: on wake
    prefs.save(conn, {"daily_run_time": "07:00"})
    assert prefs.run_due(conn, datetime(2026, 12, 5, 7, 0))
    assert prefs.last_scheduled_run(conn) is not None


def test_a_later_time_set_before_todays_run_waits(env):
    _, conn = env
    prefs.save(conn, {"daily_run_time": "11:30"})
    assert not prefs.run_due(conn, datetime(2026, 12, 3, 9, 5))
    assert prefs.run_due(conn, datetime(2026, 12, 3, 11, 30))


class _Clock(datetime):
    at = datetime(2026, 12, 3, 8, 0)

    @classmethod
    def now(cls, tz=None):
        return cls.at


def test_run_daily_if_due(env, monkeypatch, capsys):
    _, conn = env
    monkeypatch.setattr(cli, "datetime", _Clock)
    _Clock.at = datetime(2026, 12, 3, 8, 0)
    assert cli.main(["--today", "2026-12-03", "run-daily", "--if-due"]) == 0
    assert capsys.readouterr().out == ""                  # not yet: quiet, nothing in the log
    _Clock.at = datetime(2026, 12, 3, 9, 5)
    assert cli.main(["--today", "2026-12-03", "run-daily", "--if-due"]) == 0
    assert "=== run-daily" in capsys.readouterr().out
    assert cli.main(["--today", "2026-12-03", "run-daily", "--if-due"]) == 0
    assert capsys.readouterr().out == ""                  # once a day
    assert cli.main(["--today", "2026-12-03", "run-daily"]) == 0
    assert "=== run-daily" in capsys.readouterr().out     # by hand: always runs


def test_the_daily_job_checks_every_five_minutes_with_if_due():
    plist = plistlib.loads((REPO / "ops/com.personal-crm.daily.plist").read_bytes())
    assert plist["ProgramArguments"][-2:] == ["run-daily", "--if-due"]
    assert [d["Minute"] for d in plist["StartCalendarInterval"]] == list(range(0, 60, 5))
    assert all(set(d) == {"Minute"} for d in plist["StartCalendarInterval"])


# ---------- crm settings ----------

def test_cli_settings(env, capsys):
    assert cli.main(["settings"]) == 0
    out = capsys.readouterr().out
    assert "daily_run_time   9:05 AM" in out and "(changed)" not in out and "not yet" in out
    assert cli.main(["settings", "set", "daily_run_time", "7:45 am"]) == 0
    assert "daily_run_time = 7:45 AM" in capsys.readouterr().out
    assert cli.main(["settings", "set", "theme", "dark"]) == 0
    capsys.readouterr()
    assert cli.main(["settings"]) == 0
    assert "theme            dark   (changed)" in capsys.readouterr().out
    assert cli.main(["settings", "set", "daily_run_time", "5:00"]) == 1
    assert "6:00 AM to 12:00 noon" in capsys.readouterr().err
    assert cli.main(["settings", "reset", "theme"]) == 0
    assert "theme            system\n" in capsys.readouterr().out
    assert cli.main(["settings", "reset"]) == 0
    assert "(changed)" not in capsys.readouterr().out


# ---------- API ----------

def _client(settings):
    return TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")


def test_api_preferences(env):
    settings, conn = env
    client = _client(settings)
    assert client.get("/preferences").status_code == 401
    assert client.patch("/preferences", json={"theme": "dark"}).status_code == 401
    got = client.get("/preferences", headers=H).json()
    assert got["values"] == got["defaults"] == prefs.defaults()
    assert {"value": "0", "label": "All"} in got["choices"]["page_size"]
    assert got["daily_run"] == {"earliest": "06:00", "latest": "12:00", "early": "08:00",
                                "last_scheduled_run": None}
    r = client.patch("/preferences", json={"theme": "dark", "daily_run_time": "08:15"}, headers=H)
    assert r.status_code == 200 and r.json()["values"]["daily_run_time"] == "08:15"
    r = client.patch("/preferences", json={"accent": "blue", "daily_run_time": "04:00"}, headers=H)
    assert r.status_code == 400 and "6:00 AM" in r.json()["detail"]
    assert prefs.load(conn)["accent"] == "green"           # nothing saved
    assert client.post("/preferences/reset", json={"keys": ["theme"]}, headers=H).json()["values"]["theme"] == "system"
    assert client.post("/preferences/reset", json={}, headers=H).json()["values"] == prefs.defaults()


def test_api_vcf_download(env):
    settings, conn = env
    manage.add_contact(conn, "Sam Lee", "+12065550101")
    client = _client(settings)
    assert client.get("/export/contacts.vcf").status_code == 401
    r = client.get("/export/contacts.vcf", headers=H)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/vcard")
    assert r.headers["content-disposition"].startswith('attachment; filename="contacts-')
    assert r.headers["cache-control"] == "no-store"
    assert "FN:Sam Lee" in r.text


# ---------- .vcf export ----------

def _people(conn):
    sam = manage.add_contact(conn, "Sam Lee", "+12065550101", nickname="Sammy")
    manage.set_other_handles(conn, sam, ["sam@example.com", "+12065550199"])
    manage.add_occasion(conn, sam, "birthday", "1990-06-02")
    manage.add_occasion(conn, sam, "anniversary", "06-20")
    tags.tag_contacts(conn, "close friends", [sam])
    tags.tag_contacts(conn, "college", [sam])
    bo = manage.add_contact(conn, "Bo, the; Builder", "+12065550102")
    manage.add_occasion(conn, bo, "birthday", "12-25")
    manage.add_contact(conn, "Book club", "chat123456789", kind="group")
    return sam, bo


def test_vcf_round_trips_through_the_vcard_reader(env):
    _, conn = env
    _people(conn)
    text, count = export.contacts_vcf(conn)
    assert count == 2 and "Book club" not in text            # group chats aren't people
    assert text.count("BEGIN:VCARD") == 2 and "\r\n" in text
    cards = {c.name: c for c in vcard.parse(text)}
    sam = cards["Sam Lee"]
    assert (sam.first_name, sam.last_name, sam.nickname) == ("Sam", "Lee", "Sammy")
    assert [p for p, _ in sam.phones] == ["+12065550101", "+12065550199"]
    assert [e for e, _ in sam.emails] == ["sam@example.com"]
    assert (sam.birthday, sam.anniversary) == ("1990-06-02", "06-20")
    assert sorted(sam.groups) == ["close friends", "college"]
    bo = cards["Bo, the; Builder"]                           # commas and semicolons escaped
    assert bo.birthday == "12-25"
    assert "BDAY;X-APPLE-OMIT-YEAR=1604:1604-12-25" in text   # Apple's no-year birthday


def test_vcf_imports_into_an_empty_database(env, tmp_path, monkeypatch):
    _, conn = env
    _people(conn)
    text, _ = export.contacts_vcf(conn)
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "other"))
    fresh = db.connect(config.load())
    try:
        vcard.apply(fresh, text, range(len(vcard.parse(text))), groups_as_tags=True)
        names = sorted(r["name"] for r in fresh.execute("SELECT name FROM contacts"))
        assert names == ["Bo, the; Builder", "Sam Lee"]
        sam = fresh.execute("SELECT id FROM contacts WHERE name = 'Sam Lee'").fetchone()["id"]
        assert sorted(tags.tags_by_contact(fresh)[sam]) == ["close friends", "college"]
        kinds = sorted(r["kind"] for r in fresh.execute("SELECT kind FROM occasions WHERE contact_id = ?", (sam,)))
        assert kinds == ["anniversary", "birthday"]
    finally:
        fresh.close()


def test_vcf_in_crm_export_is_owner_only(env, tmp_path):
    _, conn = env
    _people(conn)
    folder = tmp_path / "out"
    counts = export.export_all(conn, folder)
    assert counts["contacts.vcf"] == 2
    mode = stat.S_IMODE((folder / "contacts.vcf").stat().st_mode)
    assert mode == 0o600


def test_no_people_no_cards(env):
    _, conn = env
    assert export.contacts_vcf(conn) == ("", 0)


@pytest.mark.parametrize("plist", sorted(p.name for p in (REPO / "ops").glob("*.plist")))
def test_every_plist_is_strict_xml(plist):
    """plutil accepts things a strict XML parser doesn't (like -- inside a comment)."""
    plistlib.loads((REPO / "ops" / plist).read_bytes())
