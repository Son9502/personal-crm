"""Regenerate the README's screenshots and tour GIF from the demo (made-up people only).

    uv pip install -e ".[smoke]" pillow && .venv/bin/playwright install chromium
    ops/screenshots.sh            # starts a fresh demo, shoots, stops it

Writes docs/images/*.png and docs/images/tour.gif. Never touches your real data: it only
talks to `crm demo` on port 8767, which has its own folder and token.

Usage: python ops/screenshots.py <output folder> <demo home>
"""

import os
import sys
import time
import urllib.request


def wait_for(url: str, seconds: float = 40) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            urllib.request.urlopen(url)
            return
        except Exception:
            time.sleep(0.5)
    raise SystemExit(f"The demo didn't start at {url}")


def main(out: str, demo_home: str) -> None:
    os.environ["CRM_DEMO_HOME"] = demo_home
    from crm import demo
    demo.use_environment()
    from PIL import Image
    from playwright.sync_api import sync_playwright

    from crm import config, db, sessions

    base = f"http://127.0.0.1:{demo.PORT}"
    wait_for(base + "/app/")

    def login_link() -> str:
        conn = db.connect(config.load())
        try:
            return sessions.link_url(conn, base, "/drafts")
        finally:
            conn.close()

    conn = db.connect(config.load())
    maya = conn.execute("SELECT id FROM contacts WHERE name = 'Maya Chen'").fetchone()[0]
    conn.close()

    frames = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=2).new_page()
        page.goto(login_link())
        page.wait_for_timeout(1500)

        def shot(name: str, path: str | None = None) -> str:
            if path:
                page.goto(base + path)
                page.wait_for_timeout(1500)
            file = os.path.join(out, f"{name}.png")
            page.screenshot(path=file)
            return file

        shot("drafts")
        shot("today", "/app/")
        shot("contact", f"/app/contacts/{maya}")
        shot("calendar", "/app/calendar")
        shot("connections", "/app/connections")
        shot("report", "/app/report")
        shot("suggestions", "/app/suggestions")

        # the tour: today -> review -> approve -> approved -> calendar -> a contact -> connections -> the report
        frames.append(shot("tour-0", "/app/"))
        frames.append(shot("tour-1", "/app/drafts"))
        page.get_by_role("button", name="Approve").first.click()
        page.wait_for_timeout(1200)
        frames.append(shot("tour-2"))
        page.get_by_role("tab", name="Approved").click()
        page.wait_for_timeout(1000)
        frames.append(shot("tour-3"))
        frames.append(shot("tour-4", "/app/calendar"))
        frames.append(shot("tour-5", f"/app/contacts/{maya}"))
        frames.append(shot("tour-5b", "/app/connections"))
        frames.append(shot("tour-6", "/app/report"))

        phone = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=3,
                                    is_mobile=True).new_page()
        phone.goto(login_link())
        phone.wait_for_timeout(1500)
        phone.screenshot(path=os.path.join(out, "phone.png"))
        browser.close()

    images = [Image.open(f).convert("RGB").resize((1280, 800), Image.LANCZOS)
              .quantize(colors=128, method=Image.Quantize.MEDIANCUT) for f in frames]
    images[0].save(os.path.join(out, "tour.gif"), save_all=True, append_images=images[1:],
                   duration=1800, loop=0, optimize=True)
    for f in frames:
        os.remove(f)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
