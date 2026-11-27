"""Bulk approve / skip by holiday, tag and source."""

from datetime import date

import pytest

from crm import cli, config, db, manage, messages, service, tags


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


@pytest.fixture
def season(env):
    """Christmas and New Year drafts for family (Ann, Bo) and coworkers (Cy); Ann has a
    personal Christmas message, Bo wants one but has none (flagged)."""
    settings, conn = env
    people = {}
    for name, handle, tag in (("Ann", "+1001", "family"), ("Bo", "+1002", "family"),
                              ("Cy", "+1003", "coworkers")):
        people[name] = manage.add_contact(conn, name, handle)
        tags.tag_contacts(conn, tag, [people[name]])
    tags.assign(conn, "Christmas", ["family", "coworkers"])
    tags.assign(conn, "New Year", ["family"])
    messages.add(conn, "Christmas", "For Ann", contact_id=people["Ann"])
    messages.add(conn, "Christmas", "Pool {first}", pool=True)
    manage.edit_contact(conn, people["Bo"], wants_personal=True)
    service.plan_drafts(conn, settings, date(2026, 12, 23))
    service.plan_drafts(conn, settings, date(2026, 12, 30))
    return conn, people


def _status(conn):
    return {(r["name"], r["label"]): r["status"] for r in conn.execute(
        "SELECT c.name, o.label, x.status FROM outbox x JOIN contacts c ON c.id = x.contact_id "
        "JOIN occasions o ON o.id = x.occasion_id")}


def test_select_messages_filters_combine(season):
    conn, _ = season
    hid = manage.get_holiday(conn, "Christmas").id
    fam = tags.get(conn, "family")["id"]
    pick = lambda **kw: sorted(r["name"] for r in service.select_messages(conn, ("draft",), **kw))
    assert pick(holiday_id=hid) == ["Ann", "Bo", "Cy"]
    assert pick(holiday_id=hid, tag_id=fam) == ["Ann", "Bo"]
    assert pick(holiday_id=hid, source="pool") == ["Bo", "Cy"]
    assert pick(holiday_id=hid, tag_id=fam, source="personal") == ["Ann"]
    assert pick(tag_id=fam) == ["Ann", "Ann", "Bo", "Bo"]  # both holidays


def test_bulk_approve_leaves_flagged_drafts_out(season, capsys):
    conn, _ = season
    assert cli.main(["approve", "--holiday", "Christmas", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "Approved 2 message(s)" in out and "Left out 1 flagged draft(s)" in out
    status = _status(conn)
    assert status[("Ann", "Christmas")] == status[("Cy", "Christmas")] == "approved"
    assert status[("Bo", "Christmas")] == "draft"
    assert status[("Ann", "New Year")] == "draft"  # other holiday untouched

    assert cli.main(["approve", "--holiday", "Christmas", "--include-flagged", "--yes"]) == 0
    assert _status(conn)[("Bo", "Christmas")] == "approved"


def test_bulk_approve_by_tag_and_source(season, capsys):
    conn, _ = season
    assert cli.main(["approve", "--tag", "coworkers", "--source", "pool", "--yes"]) == 0
    assert "Approved 1 message(s)" in capsys.readouterr().out
    assert [k for k, v in _status(conn).items() if v == "approved"] == [("Cy", "Christmas")]


def test_bulk_approve_only_touches_drafts(season, capsys):
    conn, _ = season
    conn.execute("UPDATE outbox SET status = 'failed' WHERE id = 1")
    conn.commit()
    cli.main(["approve", "--tag", "family", "--include-flagged", "--yes"])
    assert _status(conn)[("Ann", "Christmas")] == "failed"  # retry is separate


def test_bulk_skip_includes_approved_and_failed(season, capsys):
    conn, _ = season
    service.set_status(conn, 1, "approved")
    conn.execute("UPDATE outbox SET status = 'failed' WHERE id = 2")
    conn.commit()
    assert cli.main(["skip", "--holiday", "Christmas", "--yes"]) == 0
    assert "Skipped 3 message(s)" in capsys.readouterr().out
    assert {v for (n, h), v in _status(conn).items() if h == "Christmas"} == {"skipped"}


def test_bulk_needs_confirmation(season, capsys, monkeypatch):
    conn, _ = season
    assert cli.main(["approve", "--holiday", "Christmas"]) == 1  # not a terminal
    assert "add --yes" in capsys.readouterr().err

    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    assert cli.main(["approve", "--holiday", "Christmas"]) == 1
    assert "Cancelled" in capsys.readouterr().out
    assert "approved" not in _status(conn).values()

    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    assert cli.main(["approve", "--holiday", "Christmas"]) == 0
    assert "approved" in _status(conn).values()


def test_bulk_argument_errors(season, capsys):
    assert cli.main(["approve"]) == 1
    assert "Which messages?" in capsys.readouterr().err
    assert cli.main(["approve", "1", "--holiday", "Christmas"]) == 1
    assert "not both" in capsys.readouterr().err
    assert cli.main(["approve", "--tag", "nope", "--yes"]) == 1
    assert "No tag 'nope'" in capsys.readouterr().err
    assert cli.main(["approve", "--holiday", "Halloween", "--yes"]) == 0
    assert "No drafts match." in capsys.readouterr().out


def test_approve_by_id_still_works(season, capsys):
    conn, _ = season
    assert cli.main(["approve", "1", "2"]) == 0
    assert "#1: approved" in capsys.readouterr().out
