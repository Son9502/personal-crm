"""Smoke tests: the built web app in a real (headless) Chromium, against a fresh demo.

They start their own demo server on a free port, in a temporary folder, with the demo's
made-up people, always dry run. Nothing touches your data, your demo or Messages.

    uv pip install -e ".[smoke]" && .venv/bin/playwright install chromium   # once
    cd web && npm run build && cd ..                                         # after web/ changes
    pytest -m smoke

Plain `pytest` leaves them out (see pyproject.toml), so the everyday run stays quick.
"""

from __future__ import annotations

import os
import re
import socket
import threading
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pytest

playwright_sync = pytest.importorskip("playwright.sync_api", reason="pip install -e '.[smoke]' for the smoke tests")

from crm.api import WEB_DIST  # noqa: E402

PHONE = {"width": 390, "height": 844}
DESKTOP = {"width": 1280, "height": 800}
FAILURES = Path(os.environ.get("CRM_SMOKE_SHOTS", "smoke-failures"))


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@dataclass
class Demo:
    base: str
    ids: dict[str, int]
    link: callable


@pytest.fixture(scope="session")
def demo_server(tmp_path_factory):
    """A seeded demo, served on a free port for the whole run."""
    if not (WEB_DIST / "index.html").exists():
        pytest.skip("build the web app first: cd web && npm run build")
    saved = dict(os.environ)
    os.environ["CRM_DEMO_HOME"] = str(tmp_path_factory.mktemp("demo"))
    import uvicorn

    from crm import config, db, demo, sessions
    from crm.api import HOST, api_token, create_app

    demo.use_environment(reset=True)
    settings = config.load()
    conn = db.connect(settings)
    demo.seed(conn, settings, date.today())
    one = lambda sql: conn.execute(sql).fetchone()[0]   # noqa: E731
    ids = {
        "maya": one("SELECT id FROM contacts WHERE name = 'Maya Chen'"),
        "noor": one("SELECT id FROM contacts WHERE name = 'Noor Haddad'"),
        "grace": one("SELECT id FROM contacts WHERE name = 'Grace Liu'"),
        "kofi": one("SELECT id FROM contacts WHERE name = 'Kofi Mensah'"),
        "ben": one("SELECT id FROM contacts WHERE name = 'Ben Carter'"),
        "book_club": one("SELECT id FROM events WHERE name = 'Book club dinner'"),
        "christmas": one("SELECT id FROM holidays WHERE name = 'Christmas'"),
    }
    book_club_day = one("SELECT day FROM events WHERE name = 'Book club dinner'")
    conn.close()

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(settings, api_token(settings), port=port),
                                           host=HOST, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 20
    while not server.started:
        if time.time() > deadline:
            raise RuntimeError("the demo server didn't start")
        time.sleep(0.05)
    base = f"http://{HOST}:{port}"

    def link(page: str = "/") -> str:
        c = db.connect(settings)
        try:
            return sessions.link_url(c, base, page)
        finally:
            c.close()

    yield Demo(base=base, ids={**ids, "book_club_day": book_club_day}, link=link)
    server.should_exit = True
    thread.join(timeout=10)
    os.environ.clear()
    os.environ.update(saved)


@pytest.fixture(scope="session")
def browser():
    with playwright_sync.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:   # the browser itself isn't installed
            pytest.skip(f"no Chromium for Playwright ({e.__class__.__name__}): playwright install chromium")
        yield b
        b.close()


@pytest.fixture(scope="session")
def logged_in(browser, demo_server):
    """The cookies of a logged-in browser, reused by every test."""
    context = browser.new_context()
    page = context.new_page()
    page.goto(demo_server.link("/today"))
    page.wait_for_url("**/app/today")
    state = context.storage_state()
    context.close()
    return state


@dataclass
class Problems:
    """Everything that went wrong on a page: script errors, console errors, failed API calls."""
    items: list[str] = field(default_factory=list)

    def watch(self, page, base: str) -> None:
        page.on("pageerror", lambda e: self.items.append(f"page error: {e}"))
        page.on("console", lambda m: m.type == "error" and self.items.append(f"console: {m.text}"))
        page.on("response", lambda r: r.url.startswith(base) and r.status >= 500
                and self.items.append(f"{r.status} from {r.url[len(base):]}"))


def _open(browser, demo_server, logged_in, request, viewport):
    context = browser.new_context(storage_state=logged_in, viewport=viewport)
    page = context.new_page()
    page.set_default_timeout(10_000)
    problems = Problems()
    problems.watch(page, demo_server.base)
    page.problems = problems
    page.app = lambda path: page.goto(demo_server.base + "/app" + path)
    yield page
    rep = getattr(request.node, "rep_call", None)
    if rep is not None and rep.failed:   # leave a picture of what went wrong
        FAILURES.mkdir(exist_ok=True)
        name = re.sub(r"[^\w.-]+", "_", request.node.name).strip("_")
        page.screenshot(path=str(FAILURES / f"{name}.png"), full_page=True)
    context.close()


@pytest.fixture
def page(browser, demo_server, logged_in, request):
    """A logged-in desktop page; page.app('/drafts') opens a page of the app."""
    yield from _open(browser, demo_server, logged_in, request, DESKTOP)


@pytest.fixture
def phone(browser, demo_server, logged_in, request):
    """The same, phone-sized."""
    yield from _open(browser, demo_server, logged_in, request, PHONE)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    """Remember each test's result, so a failing one can leave a screenshot behind."""
    rep = yield
    if rep.when == "call":
        item.rep_call = rep
    return rep
