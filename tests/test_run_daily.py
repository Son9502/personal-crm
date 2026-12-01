"""crm run-daily: what the daily launchd job runs."""

import pytest

from crm import cli, config, db, manage, sender


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.setenv("CRM_CHAT_DB", str(tmp_path / "missing-chat.db"))
    monkeypatch.delenv("CRM_PAUSE", raising=False)
    monkeypatch.delenv("CRM_MY_HANDLE", raising=False)
    monkeypatch.delenv("CRM_OLLAMA_MODEL", raising=False)
    conn = db.connect(config.load())
    yield conn, monkeypatch
    conn.close()


def _birthday_today(conn):
    cid = manage.add_contact(conn, "Sam Rivera", "+1001")
    manage.add_occasion(conn, cid, "birthday", "06-02", lead_days=0)


def test_run_daily_logs_a_dated_header_and_survives_missing_chat_db(env, capsys):
    conn, _ = env
    _birthday_today(conn)
    assert cli.main(["--today", "2027-06-02", "run-daily"]) == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("=== run-daily ") and "(dry run) ===" in captured.out
    assert "chat.db sync/verify skipped" in captured.err  # e.g. no Full Disk Access
    assert "New drafts to review:" in captured.out and "Sam Rivera" in captured.out


def test_digest_is_texted_to_you(env, capsys):
    conn, mp = env
    mp.setenv("CRM_MY_HANDLE", "+19995550000")
    sent = []
    mp.setattr(sender, "send", lambda kind, handle, body, **kw: sent.append((handle, body, kw)))
    _birthday_today(conn)
    cli.main(["--today", "2027-06-02", "run-daily"])
    [(handle, body, kw)] = sent
    assert handle == "+19995550000" and "Sam Rivera" in body and kw["dry_run"] is True


def test_paused_run_says_so_and_texts_nothing(env, capsys):
    conn, mp = env
    mp.setenv("CRM_MY_HANDLE", "+19995550000")
    mp.setenv("CRM_PAUSE", "1")
    sent = []
    mp.setattr(sender, "send", lambda *a, **kw: sent.append(a))
    _birthday_today(conn)
    cli.main(["--today", "2027-06-02", "run-daily"])
    assert "(dry run, paused) ===" in capsys.readouterr().out
    assert sent == []


def test_nothing_new_prints_no_digest(env, capsys):
    cli.main(["--today", "2027-06-02", "run-daily"])
    assert "New drafts" not in capsys.readouterr().out


# ---------- the daily log stays short and private ----------

def test_trim_log_keeps_the_last_runs_and_is_owner_only(tmp_path):
    import os
    import stat

    from crm import cli
    log = tmp_path / "daily.log"
    runs = [f"=== run-daily 2026-11-{d:02d} 09:05 (live) ===\nNew drafts: #{d} Hi Sam\nSent 1\n"
            for d in range(1, 31)]
    log.write_text("chat.db sync/verify skipped: no access\n" + "".join(runs))
    os.chmod(log, 0o644)
    cli.trim_log(log, keep_runs=3)
    text = log.read_text()
    assert text.startswith("=== run-daily 2026-11-28")
    assert text.count("=== run-daily") == 3 and "2026-11-27" not in text
    assert stat.S_IMODE(os.stat(log).st_mode) == 0o600
    cli.trim_log(log, keep_runs=3)          # nothing more to trim
    assert log.read_text() == text
    cli.trim_log(tmp_path / "missing.log")  # no log yet: fine
