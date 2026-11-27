"""crm export: plain CSV copy of everything, owner-only, re-importable contacts."""

import csv
import stat
from datetime import date

import pytest

from crm import cli, config, db, export, manage, messages, service, tags
from crm.errors import UserError


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_OLLAMA_MODEL", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


@pytest.fixture
def data(env):
    settings, conn = env
    rob = manage.add_contact(conn, "Robert Smith", "+1001", notes="Gym, buddy", nickname="Rob")
    manage.add_occasion(conn, rob, "birthday", "1990-06-02")
    manage.add_occasion(conn, rob, "anniversary", "09-18")
    manage.add_occasion(conn, rob, "holiday", "Christmas")
    manage.add_occasion(conn, rob, "custom", "05-01", label="Graduation", template="Congrats {first}")
    tags.tag_contacts(conn, "family", [rob])
    tags.tag_contacts(conn, "gym", [rob])
    tags.assign(conn, "Thanksgiving", ["family"])  # tag-given: not in contacts.csv holidays
    group = manage.add_contact(conn, "Fam Chat", "iMessage;+;chat1", kind="group")
    tags.exclude(conn, "Thanksgiving", group)
    manage.add_holiday(conn, "Diwali", listed=["2026-11-08", "2027-10-29"])
    messages.add(conn, "Christmas", 'Merry Christmas, {first}! "quoted", with commas', pool=True)
    messages.add(conn, "Christmas", "For Rob", contact_id=rob, year=2026)
    service.plan_drafts(conn, settings, date(2026, 12, 22))
    return settings, conn


def _read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_export_writes_every_file_owner_only(data, tmp_path):
    _, conn = data
    out = tmp_path / "out"
    counts = export.export_all(conn, out)
    assert set(counts) == set(export.FILES)
    assert stat.S_IMODE(out.stat().st_mode) == 0o700
    for name in export.FILES:
        assert stat.S_IMODE((out / name).stat().st_mode) == 0o600
    assert counts["contacts.csv"] == 2 and counts["outbox.csv"] == 1


def test_export_contents(data, tmp_path):
    _, conn = data
    out = tmp_path / "out"
    export.export_all(conn, out)
    [rob] = [r for r in _read(out / "contacts.csv") if r["handle"] == "+1001"]
    assert (rob["nickname"], rob["birthday"], rob["anniversary"]) == ("Rob", "1990-06-02", "09-18")
    assert (rob["holidays"], rob["tags"], rob["notes"]) == ("Christmas", "family;gym", "Gym, buddy")

    occasions = {r["label"]: r for r in _read(out / "occasions.csv")}
    assert occasions["Graduation"]["template"] == "Congrats {first}"
    assert (occasions["Thanksgiving"]["source"], occasions["Thanksgiving"]["date"]) == ("tag", "")

    hol = {r["name"]: r for r in _read(out / "holidays.csv")}
    assert hol["Diwali"]["listed_dates"] == "2026-11-08;2027-10-29"
    assert (hol["Thanksgiving"]["tags"], hol["Thanksgiving"]["excluded"]) == ("family", "Fam Chat")
    assert hol["Thanksgiving"]["when"] == "4th Thursday of November"

    msgs = _read(out / "messages.csv")
    assert {m["body"] for m in msgs} == {'Merry Christmas, {first}! "quoted", with commas', "For Rob"}
    [sent] = _read(out / "outbox.csv")
    assert (sent["contact"], sent["body"], sent["status"]) == ("Robert Smith", "For Rob", "draft")


def test_exported_contacts_import_again(data, tmp_path, monkeypatch):
    _, conn = data
    out = tmp_path / "out"
    export.export_all(conn, out)

    monkeypatch.setenv("CRM_HOME", str(tmp_path / "fresh"))
    fresh = db.connect(config.load())
    assert service.import_csv(fresh, out / "contacts.csv") == 2
    rob = next(c for c in manage.list_contacts(fresh) if c["handle"] == "+1001")
    assert (rob["nickname"], rob["notes"]) == ("Rob", "Gym, buddy")
    labels = sorted(o["label"] for o in manage.list_occasions(fresh, rob["id"]))
    assert labels == ["Anniversary", "Birthday", "Christmas"]
    assert tags.tags_by_contact(fresh)[rob["id"]] == ["family", "gym"]
    fresh.close()


def test_export_refuses_a_non_empty_folder(data, tmp_path):
    _, conn = data
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep.txt").write_text("mine")
    with pytest.raises(UserError, match="isn't empty"):
        export.export_all(conn, out)
    assert (out / "keep.txt").read_text() == "mine"


def test_cli_export_default_folder(data, capsys):
    settings, _ = data
    assert cli.main(["export"]) == 0
    out = capsys.readouterr().out
    assert "Exported to" in out and "NOT encrypted" in out and "contacts.csv" in out
    [folder] = (settings.home / "exports").iterdir()
    assert sorted(p.name for p in folder.iterdir()) == sorted(export.FILES)
