"""The menu bar icon (`crm menubar`). Needs rumps: uv pip install -e '.[menubar]'.

Reads the database every REFRESH_SECONDS and each time you open the menu, opening it only
for that moment. Never sends anything and never reads Messages. Starting and stopping the
web app goes through ops/web.sh: `start` (make up without the build, so no Node is needed)
and `down`. If either fails, what web.sh printed goes to ~/.personal-crm/menubar.log.
"""

from __future__ import annotations

import subprocess
import sys
import threading
import webbrowser
from datetime import date, datetime

import rumps
from Foundation import NSObject

from . import config, db, menubar, sessions

REFRESH_SECONDS = 15


class _MenuWatcher(NSObject):
    """The menu's delegate: refreshes it just before it opens, so it's never out of date."""

    app = None

    def menuNeedsUpdate_(self, menu) -> None:
        if self.app is not None:
            self.app.refresh()


class MenuBar(rumps.App):
    def __init__(self) -> None:
        super().__init__("personal-crm", title=menubar.ICON, quit_button=None)
        self.settings = config.load()
        self.busy: str | None = None     # "Starting…" / "Stopping…" while web.sh runs
        self.problem: str | None = None  # the last start/stop failed
        self.dirty = False               # set by the web.sh thread: redraw on the main thread
        # Timers run on the main thread, where the menu may be changed.
        self.timer = rumps.Timer(lambda _: self.refresh(), REFRESH_SECONDS)
        self.timer.start()
        self.nudge = rumps.Timer(self._redraw_if_dirty, 1)
        self.nudge.start()
        self.watcher = _MenuWatcher.alloc().init()  # kept here: a menu's delegate isn't retained
        self.watcher.app = self
        self.menu._menu.setDelegate_(self.watcher)
        self.refresh()

    # ----- reading -----

    def status(self) -> menubar.Status:
        if not self.settings.db_path.exists():
            return menubar.Status(error="no database yet (crm init)")
        try:
            conn = db.connect(self.settings, migrate_schema=False)
        except BaseException as exc:  # connect raises SystemExit when sqlcipher3 is missing
            return menubar.Status(error=str(exc) or type(exc).__name__)
        try:
            return menubar.read_status(conn, self.settings, date.today())
        except Exception as exc:  # e.g. a newer schema than this code knows: run any crm command
            return menubar.Status(error=str(exc))
        finally:
            conn.close()

    def refresh(self) -> None:
        s = self.status()
        running = menubar.server_running()
        self.title = menubar.title(s)
        self.menu.clear()
        for item in menubar.items(s, datetime.now()):
            if item is None:
                self.menu.add(rumps.separator)
            elif item.page is None:
                self.menu.add(rumps.MenuItem(item.label))  # no callback: shown greyed out
            else:
                self.menu.add(rumps.MenuItem(item.label, callback=self._opener(item.page)))
        self.menu.add(rumps.separator)
        self.menu.add(rumps.MenuItem("Open web app", callback=self._opener("/")))
        script = menubar.web_script()
        if self.problem:
            self.menu.add(rumps.MenuItem(self.problem))
        if self.busy:
            self.menu.add(rumps.MenuItem(self.busy))
        elif script and running:
            self.menu.add(rumps.MenuItem("Stop web app", callback=lambda _: self._web("down")))
        elif script:
            self.menu.add(rumps.MenuItem("Start web app", callback=lambda _: self._web("start")))
        self.menu.add(rumps.MenuItem("Refresh", callback=lambda _: self.refresh()))
        self.menu.add(rumps.separator)
        self.menu.add(rumps.MenuItem("Quit", callback=lambda _: rumps.quit_application()))

    # ----- actions -----

    def _opener(self, page: str):
        def open_page(_) -> None:
            if menubar.server_running():
                webbrowser.open(self._login_url(page))
            else:
                self._web("start", then_open=page)
        return open_page

    def _login_url(self, page: str) -> str:
        """A one-time link that opens the page already logged in (plain URL if that fails)."""
        try:
            conn = db.connect(self.settings, migrate_schema=False)
        except BaseException:   # connect raises SystemExit when sqlcipher3 is missing
            return menubar.APP_URL + page
        try:
            return sessions.link_url(conn, f"http://{menubar.HOST}:{menubar.PORT}", page)
        except Exception:   # an older database without login links: the login page
            return menubar.APP_URL + page
        finally:
            conn.close()

    def _web(self, action: str, then_open: str | None = None) -> None:
        """Run ops/web.sh start|down in the background; the menu says so meanwhile."""
        script = menubar.web_script()
        if script is None or self.busy:
            return
        self.busy = "Starting the web app…" if action == "start" else "Stopping the web app…"
        self.refresh()

        def work() -> None:
            done = subprocess.run([str(script), action], capture_output=True, text=True, check=False)
            if done.returncode != 0:
                verb = "start" if action == "start" else "stop"
                self.problem = f"Couldn't {verb} the web app: see ~/.personal-crm/menubar.log"
                # launchd sends stderr to menubar.log. web.sh's output has no names or text.
                print(f"=== web.sh {action} failed {datetime.now():%Y-%m-%d %H:%M} ===\n"
                      f"{done.stdout}{done.stderr}", file=sys.stderr, flush=True)
            else:
                self.problem = None
                if then_open is not None:
                    webbrowser.open(self._login_url(then_open))
            self.busy = None
            self.dirty = True  # the menu is redrawn on the main thread (see _redraw_if_dirty)
        threading.Thread(target=work, daemon=True).start()

    def _redraw_if_dirty(self, _) -> None:
        if self.dirty:
            self.dirty = False
            self.refresh()


def run() -> None:
    try:
        from AppKit import NSApplication, NSApplicationActivationPolicyAccessory

        # A menu bar icon only: no Dock icon, no app menu.
        NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    except ImportError:
        pass
    MenuBar().run()
