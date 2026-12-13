"""The menu bar icon: what it counts, its title and menu, the daily-run line, and the
`crm menubar` command. The rumps app itself is only checked to load (it needs a screen)."""

import os
import socket
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

from crm import cli, config, db, manage, menubar, reminders, tags

TODAY = date(2026, 12, 2)
NOW = datetime(2026, 12, 2, 10, 0)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.delenv("CRM_PAUSE", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _outbox(conn, contact_id, *statuses):
    conn.executemany("INSERT INTO outbox (contact_id, send_on, body, status) VALUES (?, ?, 'Hi', ?)",
                     [(contact_id, TODAY.isoformat(), s) for s in statuses])
    conn.commit()


def test_read_status_counts(env):
    settings, conn = env
    sam = manage.add_contact(conn, "Sam", "+12065550101")
    bo = manage.add_contact(conn, "Bo", "+12065550102")
    _outbox(conn, sam, "draft", "draft", "draft", "unknown", "failed", "approved", "sent", "skipped")
    reminders.add(conn, sam, "ask about the move", TODAY, TODAY)        # due today
    reminders.add(conn, bo, "recipe", date(2026, 12, 9), TODAY)         # next week: not yet
    done = reminders.add(conn, bo, "call back", TODAY, TODAY)
    reminders.mark_done(conn, [done])
    tags.tag_contacts(conn, "close friends", [sam])
    reminders.set_tag_every(conn, "close friends", 30)
    conn.execute("INSERT INTO contact_stats (contact_id, last_sent_at, synced_at) VALUES (?, ?, ?)",
                 (sam, "2026-10-20 12:00:00", "2026-12-02 08:00:00"))   # 43 days: due
    conn.commit()
    (settings.home / "daily.log").write_text("=== run-daily 2026-12-01 09:05 (live) ===\nSent 0\n"
                                             "=== run-daily 2026-12-02 09:05 (live) ===\nSent 1\n")

    s = menubar.read_status(conn, settings, TODAY)
    assert (s.drafts, s.to_check, s.failed, s.reminders_due, s.reach_out) == (3, 1, 1, 1, 1)
    assert s.dry_run and not s.paused and s.error is None
    assert s.last_run == datetime(2026, 12, 2, 9, 5)


def test_read_status_empty(env):
    settings, conn = env
    s = menubar.read_status(conn, settings, TODAY)
    assert (s.drafts, s.to_check, s.failed, s.reminders_due, s.reach_out, s.last_run) == (0, 0, 0, 0, 0, None)


def test_paused_comes_from_settings(env, monkeypatch):
    _, conn = env
    monkeypatch.setenv("CRM_PAUSE", "1")
    assert menubar.read_status(conn, config.load(), TODAY).paused


def test_last_daily_run(tmp_path):
    assert menubar.last_daily_run(tmp_path) is None                     # no log yet
    (tmp_path / "daily.log").write_text("Sent 0\n")
    assert menubar.last_daily_run(tmp_path) is None                     # no run header
    (tmp_path / "daily.log").write_text("=== run-daily 2026-11-30 09:05 (dry run, paused) ===\n"
                                        "  === run-daily 2026-12-01 09:05 (not at line start) ===\n")
    assert menubar.last_daily_run(tmp_path) == datetime(2026, 11, 30, 9, 5)


@pytest.mark.parametrize("status,text", [
    (menubar.Status(), "✉︎"),
    (menubar.Status(drafts=3), "✉︎ 3"),
    (menubar.Status(drafts=3, failed=1), "✉︎ 3 !"),
    (menubar.Status(to_check=1), "✉︎ !"),
    (menubar.Status(drafts=2, paused=True), "✉︎ 2 ⏸"),
    (menubar.Status(drafts=2, error="locked"), "✉︎ ?"),
])
def test_title(status, text):
    assert menubar.title(status) == text


def _labels(entries):
    return [(e.label, e.page) if e else None for e in entries]


def test_items_everything():
    s = menubar.Status(drafts=3, to_check=1, failed=2, reminders_due=1, reach_out=4,
                       last_run=datetime(2026, 12, 2, 9, 5))
    assert _labels(menubar.items(s, NOW)) == [
        ("3 drafts waiting", "/drafts"),
        ("1 send to check in Messages", "/drafts?tab=attention"),
        ("2 failed sends", "/drafts?tab=attention"),
        ("1 reminder due", "/reach-out"),
        ("4 people to reach out to", "/reach-out"),
        None,
        ("Daily run: today 9:05", None),
    ]


def test_items_quiet_day():
    s = menubar.Status(reach_out=1, dry_run=True, last_run=datetime(2026, 12, 1, 9, 5))
    assert _labels(menubar.items(s, NOW)) == [
        ("No drafts waiting", "/drafts"),
        ("1 person to reach out to", "/reach-out"),
        None,
        ("Dry run: nothing is really sent", None),
        ("Daily run: yesterday 9:05", None),
    ]


def test_items_paused_beats_dry_run_and_late_run():
    s = menubar.Status(drafts=1, paused=True, dry_run=True, last_run=datetime(2026, 11, 30, 9, 5))
    labels = [e.label for e in menubar.items(s, NOW) if e]
    assert labels == ["1 draft waiting", "Sending is paused (CRM_PAUSE)",
                      "Daily run: Nov 30 9:05 (late: check daily.log)"]
    never = [e.label for e in menubar.items(menubar.Status(), NOW) if e]
    assert never[-1] == "Daily run: never"


def test_items_error():
    assert _labels(menubar.items(menubar.Status(error="file is not a database"), NOW)) == [
        ("Couldn't read the database: file is not a database", None)]


def test_when_text():
    assert menubar.when_text(datetime(2026, 12, 2, 0, 7), NOW) == "today 0:07"
    assert menubar.when_text(datetime(2026, 12, 1, 21, 30), NOW) == "yesterday 21:30"
    assert menubar.when_text(datetime(2026, 11, 3, 9, 5), NOW) == "Nov 3 9:05"


def test_no_names_in_the_menu(env):
    """The menu bar is on screen for anyone to see: counts only."""
    settings, conn = env
    sam = manage.add_contact(conn, "Samantha Example", "+12065550101")
    _outbox(conn, sam, "draft", "failed")
    reminders.add(conn, sam, "ask about the move", TODAY, TODAY)
    s = menubar.read_status(conn, settings, TODAY)
    shown = menubar.title(s) + " ".join(e.label for e in menubar.items(s, NOW) if e)
    assert "Samantha" not in shown and "move" not in shown


def test_server_running():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        assert menubar.server_running(port=port)
    assert not menubar.server_running(port=port)


def test_web_script_is_the_repos():
    script = menubar.web_script()
    assert script is not None and script.name == "web.sh" and script.parent.name == "ops"


def test_never_reads_messages_or_sends():
    """The icon only counts what's in the database: it doesn't touch chat.db or send."""
    src = Path(menubar.__file__).parent
    for name in ("menubar.py", "menubar_app.py"):
        text = (src / name).read_text()
        assert "chatdb" not in text and "sender" not in text and "replies" not in text


# ---------- crm menubar ----------

def test_cli_menubar_without_rumps(monkeypatch, capsys):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setitem(sys.modules, "crm.menubar_app", None)   # import fails, as without rumps
    assert cli.main(["menubar"]) == 1
    assert "uv pip install -e '.[menubar]'" in capsys.readouterr().err


def test_cli_menubar_not_on_a_mac(monkeypatch, capsys):
    monkeypatch.setattr(sys, "platform", "linux")
    assert cli.main(["menubar"]) == 1
    assert "macOS" in capsys.readouterr().err


def test_cli_menubar_runs_the_app(monkeypatch, tmp_path):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(sys, "platform", "darwin")
    ran = []
    fake = type(sys)("crm.menubar_app")
    fake.run = lambda: ran.append(True)
    monkeypatch.setitem(sys.modules, "crm.menubar_app", fake)
    import crm
    monkeypatch.setattr(crm, "menubar_app", fake, raising=False)
    assert cli.main(["menubar"]) == 0 and ran == [True]


def test_app_module_loads():
    pytest.importorskip("rumps")
    from crm import menubar_app
    assert menubar_app.REFRESH_SECONDS == 15 and callable(menubar_app.run)


def test_menu_refreshes_when_opened():
    pytest.importorskip("rumps")
    from crm import menubar_app
    calls = []
    watcher = menubar_app._MenuWatcher.alloc().init()
    watcher.menuNeedsUpdate_(None)                  # no app yet: nothing happens
    watcher.app = type("App", (), {"refresh": lambda self: calls.append(1)})()
    watcher.menuNeedsUpdate_(None)
    assert calls == [1]


def test_web_sh_start_skips_the_build():
    """The menu bar starts the web app with `web.sh start`: the last build, no Node (under
    launchd, an older Node can come first on PATH and fail the build)."""
    script = Path(menubar.web_script()).read_text()
    assert "start) up --no-build ;;" in script
    assert 'if [[ "${1:-}" == "--no-build" ]]' in script
    assert "up|start|down|restart|status|logs" in script


def test_help_lists_menubar(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "menubar" in capsys.readouterr().out


def test_only_one_icon_at_a_time(tmp_path):
    first = menubar.claim(tmp_path / "home")
    assert first is not None
    assert menubar.claim(tmp_path / "home") is None             # a second one can't
    assert oct((tmp_path / "home" / menubar.LOCK_NAME).stat().st_mode & 0o777) == "0o600"
    os.close(first)                                             # the first quits (or crashes)
    again = menubar.claim(tmp_path / "home")
    assert again is not None
    os.close(again)


def test_cli_menubar_when_one_is_running(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(sys, "platform", "darwin")
    ran = []
    fake = type(sys)("crm.menubar_app")
    fake.run = lambda: ran.append(True)
    monkeypatch.setitem(sys.modules, "crm.menubar_app", fake)
    import crm
    monkeypatch.setattr(crm, "menubar_app", fake, raising=False)
    held = menubar.claim(tmp_path / "home")                     # the icon from login
    assert cli.main(["menubar"]) == 0 and ran == []
    assert "already running" in capsys.readouterr().out
    os.close(held)
    assert cli.main(["menubar"]) == 0 and ran == [True]
