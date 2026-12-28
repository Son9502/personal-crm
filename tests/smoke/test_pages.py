"""Every page opens without errors, on a desktop and a phone, and the main journeys work.

Run with `pytest -m smoke` (see conftest.py)."""

import json
import re

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.smoke

# path (ids filled in from the demo), what its heading says
PAGES = [
    ("/today", "Today"),
    ("/drafts", "Drafts"),
    ("/reach-out", "Reach out"),
    ("/contacts", "Contacts"),
    ("/contacts/{maya}", "Maya Chen"),
    ("/contacts/{maya}?tab=activity", "Maya Chen"),
    ("/contacts/{maya}?tab=timeline", "Maya Chen"),
    ("/contacts/{maya}?tab=messages", "Maya Chen"),
    ("/contacts/{maya}?tab=people", "Maya Chen"),
    ("/contacts/duplicates", "Duplicates"),
    ("/connections", "Connections"),
    ("/tags", "Tags"),
    ("/tags/family", "family"),
    ("/tags/family?tab=holidays", "family"),
    ("/tags/family?tab=report", "family"),
    ("/calendar", r"\w+ \d{4}"),
    ("/calendar?view=week", r"\w+"),
    ("/events", "Events"),
    ("/events/{book_club}", "Book club dinner"),
    ("/holidays", "Holidays"),
    ("/holidays/{christmas}", "Christmas"),
    ("/report", "Report"),
    ("/report?view=tags", "Report"),
    ("/ask", "Ask"),
    ("/suggestions", "Suggestions"),
    ("/settings", "Settings"),
    ("/help", "Help"),
    ("/help?section=privacy", "Help"),
    ("/help?section=ask", "Help"),
]


def _check(page, demo_server, path, heading):
    page.app(path.format(**demo_server.ids))
    expect(page.locator("h1").first).to_have_text(re.compile(heading))
    page.wait_for_load_state("networkidle")
    assert page.problems.items == []


@pytest.mark.parametrize(("path", "heading"), PAGES, ids=[p for p, _ in PAGES])
def test_page_opens_on_a_desktop(page, demo_server, path, heading):
    _check(page, demo_server, path, heading)
    expect(page.locator("nav").first).to_be_visible()


@pytest.mark.parametrize(("path", "heading"), PAGES, ids=[p for p, _ in PAGES])
def test_page_opens_on_a_phone(phone, demo_server, path, heading):
    _check(phone, demo_server, path, heading)
    width = phone.evaluate("document.documentElement.scrollWidth")
    assert width <= 390, f"the page is {width}px wide on a 390px phone: something sticks out sideways"


def test_ask_in_the_demo_says_it_needs_your_own_carmen(page):
    page.app("/today")
    page.get_by_role("link", name="Ask", exact=True).first.click()
    expect(page.locator("h1").first).to_have_text("Ask")
    expect(page.get_by_role("note")).to_contain_text("The demo has no model")
    expect(page.get_by_label("Ask Carmen")).to_be_disabled()
    assert page.problems.items == []


def _ask_on(page, maya: int):
    """The demo has no model: say Ask is set up, and answer from a script, so the page can be seen working."""
    def status(route):
        r = route.fetch()
        route.fulfill(response=r, json={**r.json(), "ask": True, "ask_model": "qwen3:8b"})

    answer = {"type": "answer", "answer": "Maya Chen is due: it's been a while.", "model": "qwen3:8b", "about": None,
              "looked_up": [{"tool": "who_to_reach_out_to", "args": {}, "label": "Checked who’s due",
                             "result": "Maya Chen: due"}],
              "people": [{"id": maya, "name": "Maya Chen", "first": "May", "kind": "person", "photo_id": None,
                          "due": "every 30 days, 40 days since", "days_since": 40, "never_in_touch": False,
                          "last_in_touch": None, "occasion": None, "drafts": 0}],
              "follow_ups": ["How did I meet May?", "What’s coming up this week?"]}
    lines = [{"type": "step", "label": "Read your question", "done": True}, answer]
    page.route("**/status", status)
    page.route("**/ask/stream", lambda route: route.fulfill(
        content_type="application/x-ndjson", body="".join(json.dumps(x) + "\n" for x in lines)))


def test_ask_from_find_someone_then_about_one_person_on_a_phone(phone, demo_server):
    _ask_on(phone, demo_server.ids["maya"])
    phone.app("/today")
    expect(phone.locator("h1").first).to_have_text("Today")
    # The header's search button (a phone has no ⌘K; a key pressed straight after the first paint can also
    # beat the shortcut's listener on a slow runner).
    phone.get_by_role("button", name="Find someone", exact=True).click()
    box = phone.get_by_placeholder("Find someone or a page, or ask a question")
    expect(box).to_be_visible()
    box.fill("who is due?")
    expect(phone.get_by_role("option").first).to_have_text(re.compile("Ask Carmen: “who is due\\?”"))
    box.press("Enter")
    expect(phone).to_have_url(re.compile(r"/app/ask$"))
    person = phone.get_by_label("People in the answer").get_by_role("listitem")
    expect(person).to_contain_text("Due · 40 days")
    expect(person.get_by_role("link", name="Write a message")).to_be_visible()
    phone.get_by_role("button", name="Show what it saw").click()
    expect(phone.get_by_text("Maya Chen: due")).to_be_visible()
    expect(phone.get_by_role("button", name="How did I meet May?")).to_be_visible()
    width = phone.evaluate("document.documentElement.scrollWidth")
    assert width <= 390, f"Ask is {width}px wide on a 390px phone"

    phone.app(f"/contacts/{demo_server.ids['maya']}")
    phone.get_by_role("link", name="Ask about May").click()
    expect(phone.get_by_label("Try asking")).to_contain_text("About Maya Chen")
    expect(phone.get_by_label("Ask about Maya Chen")).to_be_enabled()
    assert phone.problems.items == []


def test_an_unknown_page_says_so(page):
    page.app("/no-such-page")
    expect(page.locator("h1")).to_have_text("Not found")


def test_logged_out_you_get_the_login_page(browser, demo_server):
    context = browser.new_context()
    try:
        page = context.new_page()
        page.goto(demo_server.base + "/app/drafts")
        expect(page.locator("h1")).to_have_text("Carmen")
        expect(page.get_by_role("button", name="Log in")).to_be_visible()
    finally:
        context.close()


def test_the_sidebar_goes_to_each_page(page):
    page.app("/today")
    for name, heading in [("Contacts", "Contacts"), ("Calendar", r"\w+ \d{4}"), ("Report", "Report"),
                          ("Drafts", "Drafts"), ("Today", "Today")]:
        page.locator("nav").get_by_role("link", name=re.compile(rf"^{name}\b")).first.click()   # "Drafts 4"
        expect(page.locator("h1").first).to_have_text(re.compile(heading))
    assert page.problems.items == []


def test_find_someone_opens_their_page(page, demo_server):
    page.app("/today")
    expect(page.locator("h1").first).to_have_text("Today")   # the app is up and listening
    page.keyboard.press("ControlOrMeta+k")
    box = page.get_by_placeholder("Find someone, or a page")
    box.fill("Maya")
    expect(page.get_by_role("option", name=re.compile("Maya Chen"))).to_be_visible()
    box.press("Enter")
    expect(page).to_have_url(re.compile(rf"/app/contacts/{demo_server.ids['maya']}"))
    expect(page.locator("h1").first).to_have_text(re.compile("Maya Chen"))


def test_a_calendar_item_opens_its_page(page, demo_server):
    page.app(f"/calendar?day={demo_server.ids['book_club_day']}")
    page.locator(f".cal-chip[href$='/events/{demo_server.ids['book_club']}']").first.click()
    expect(page.locator("h1").first).to_have_text(re.compile("Book club dinner"))
    assert page.problems.items == []


def test_the_phone_tab_bar_goes_to_drafts(phone):
    phone.app("/today")
    phone.get_by_role("link", name=re.compile("^Drafts")).last.click()
    expect(phone.locator("h1").first).to_have_text("Drafts")


def test_report_views_switch(page):
    page.app("/report")
    for view in ["By tag", "Compare", "People"]:
        page.get_by_role("button", name=view).click()
        page.wait_for_load_state("networkidle")
    expect(page.locator("h1")).to_have_text("Report")
    assert page.problems.items == []


def test_approving_a_draft_moves_it_to_approved(page):
    """The core flow. The demo is always dry run: nothing is sent."""
    page.app("/drafts")
    page.wait_for_load_state("networkidle")              # the tabs (and their counts) are in before looking
    expect(page.get_by_role("button", name="Approve", exact=True).first).to_be_visible()
    approved = page.get_by_role("tab", name=re.compile("^Approved"))
    if approved.count() == 0:                             # counted only once the page is up: a slow runner
        approved = page.get_by_role("button", name=re.compile("^Approved"))   # could count 0 tabs too soon
    before = approved.first.inner_text()
    page.get_by_role("button", name="Approve", exact=True).first.click()
    expect(approved.first).not_to_have_text(before)
    assert page.problems.items == []


# The demo has one of each of these on purpose (demo.py); these only look, never switch.

def test_whatsapp_is_suggested_for_someone_who_talks_there(page, demo_server):
    page.app("/contacts")
    box = page.get_by_role("region", name="Mostly on WhatsApp")
    expect(box).to_contain_text("1 person you mostly talk to on WhatsApp")
    box.get_by_role("button", name="Review").click()
    expect(box.get_by_role("link", name="Noor Haddad")).to_be_visible()
    expect(box.get_by_text(re.compile(r"WhatsApp \d+ · Messages \d+"))).to_be_visible()
    page.app(f"/contacts/{demo_server.ids['noor']}")
    expect(page.get_by_text(re.compile("Most of your messages with Noor this year were on WhatsApp"))).to_be_visible()
    expect(page.get_by_role("button", name="Send on WhatsApp")).to_be_visible()
    assert page.problems.items == []


def test_send_with_shows_the_messages_history(page, demo_server):
    page.app(f"/contacts/{demo_server.ids['grace']}")
    expect(page.get_by_text(re.compile(r"auto: iMessage \(\d+ of \d+ messages this year\)")).first).to_be_visible()
    assert page.problems.items == []


def test_holiday_only_shows_on_reach_out_and_their_page(page, demo_server):
    page.app("/reach-out")
    page.get_by_label("Also who isn’t due yet").check()     # due or not, depending on the date
    item = page.locator(".reach-item").filter(has_text="Kofi Mensah")
    expect(item).to_contain_text(re.compile(r"Only in touch around .+: 3 of 3 days this year\. Worth a message"))
    page.app(f"/contacts/{demo_server.ids['kofi']}")
    expect(page.get_by_text(re.compile("only in touch around", re.I)).first).to_be_visible()
    expect(page.get_by_text("No interval set.")).to_be_visible()
    assert page.problems.items == []


def test_how_you_met_becomes_an_event_on_the_timeline(page, demo_server):
    """Adds to the shared demo (Ben, and an event in 2019): nothing else looks at either."""
    page.app(f"/contacts/{demo_server.ids['ben']}")
    card = page.get_by_role("region", name="How you met")
    expect(card).to_contain_text("You met Ben through Alex Kim.")      # from the demo
    card.get_by_role("button", name="Change").click()
    card.get_by_label("Where").fill("UW")
    card.get_by_label("When").fill("2019-09-23")
    card.get_by_role("button", name="Save").click()
    expect(card).to_contain_text(re.compile(r"You met Ben at UW on .*2019, through Alex Kim\."))
    card.get_by_role("button", name="Make it an event").click()
    card.get_by_label("Event name").fill("Orientation week")
    card.get_by_label("Description (optional)").fill("Same dorm floor; Alex introduced us.")
    card.get_by_role("button", name="Make the event").click()
    expect(card.get_by_role("link", name="Orientation week")).to_be_visible()
    page.get_by_role("tab", name="Timeline").click()
    expect(page.get_by_role("link", name="Met at Orientation week")).to_be_visible()
    page.get_by_role("link", name="Met at Orientation week").click()
    expect(page.get_by_role("region", name="Description")).to_contain_text("Same dorm floor; Alex introduced us.")
    assert page.problems.items == []


def test_a_tag_gives_a_holiday_and_writes_for_it(page):
    """Adds to the shared demo (close-friends gets Easter): nothing else looks at it."""
    page.app("/tags/close-friends?tab=holidays")
    card = page.get_by_role("region", name="Holidays it gives")
    expect(card).to_contain_text("Christmas")
    give = card.get_by_label("Give a holiday")
    give.select_option(give.locator("option", has_text="Easter").get_attribute("value"))   # "Easter (in … days)"
    card.get_by_role("button", name="Give").click()
    expect(page.get_by_text(re.compile("close-friends gives Easter now"))).to_be_visible()
    expect(card.get_by_role("link", name="Easter")).to_be_visible()
    page.get_by_role("button", name="Write one").click()
    options = page.get_by_label("Holiday", exact=True).locator("option").all_inner_texts()
    assert "Easter" in options and "Halloween" not in options       # only the ones it gives
    page.get_by_role("tab", name="Report").click()
    expect(page.get_by_text("In touch", exact=True)).to_be_visible()
    assert page.problems.items == []


def test_a_link_is_edited_in_place_and_the_graph_glides(page, demo_server):
    """Changes the shared demo's Maya–Tomi link (friends → close): nothing else looks at it."""
    page.app(f"/contacts/{demo_server.ids['maya']}?tab=people")
    row = page.locator("li.event-person", has=page.get_by_role("link", name="Tomi Adeyemi"))
    expect(row).to_contain_text("friends")
    row.get_by_role("button", name="Edit").click()
    form = page.get_by_role("form", name="Edit the link with Tomi Adeyemi")
    form.get_by_label("How they know each other").select_option("close")
    form.get_by_label("Note (empty: none)").fill("book club")
    form.get_by_role("button", name="Save").click()
    expect(page.get_by_role("status")).to_have_text("Saved: close friends with Tomi Adeyemi.")
    expect(row).to_contain_text("book club")
    expect(form).to_have_count(0)

    page.app("/connections")
    node = page.locator("g.cg-node", has=page.locator("title", has_text="Tomi Adeyemi"))
    before = node.get_attribute("transform")
    spacing = page.get_by_role("group", name="Spacing")
    other = spacing.get_by_role("button", name="Spread out")   # a fresh browser: Normal until now
    other.click()
    expect(other).to_have_attribute("aria-pressed", "true")
    expect(node).not_to_have_attribute("transform", before)
    page.wait_for_timeout(600)                       # the glide is over: it stays put
    settled = node.get_attribute("transform")
    page.wait_for_timeout(200)
    assert node.get_attribute("transform") == settled
    assert page.problems.items == []


def test_a_group_chat_takes_an_attachment_and_a_circle_offers_one(page):
    """Adds a group chat (by its id: the demo never looks in Messages) with a draft to the shared
    demo; nothing else looks at either. Opens no link: Messages isn't touched."""
    page.app("/contacts")
    page.get_by_role("button", name="New contact").click()
    page.get_by_label("Name", exact=True).fill("Smoke group")
    page.get_by_label("Kind").select_option("group")
    expect(page.get_by_text("the demo doesn't look in Messages")).to_be_visible()
    page.get_by_label("Chat id (filled in when you pick a chat)").fill("iMessage;+;chatsmoke1")
    page.get_by_role("button", name="Add", exact=True).click()
    expect(page.get_by_role("heading", name="Smoke group")).to_be_visible()
    page.get_by_label("Message to Smoke group").fill("The menu for Friday")
    page.get_by_label("Attachment (optional)").set_input_files(
        {"name": "menu.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.7\n" + b"\0" * 40})
    page.get_by_role("button", name="Save as draft").click()
    expect(page.get_by_text(re.compile(r"Saved as draft #\d+"))).to_be_visible()
    expect(page.get_by_role("link", name="📄 menu.pdf")).to_be_visible()

    page.app("/connections")
    page.get_by_role("button", name="A group chat with Book club").click()
    panel = page.get_by_role("region", name="Group chat")
    expect(panel).to_contain_text("Start one with Maya, Priya, Tomi")
    href = panel.get_by_role("link", name="Open in Messages").get_attribute("href")
    assert href.startswith("sms://open?addresses=+1") and href.count(",") == 2
    panel.get_by_role("button", name="Close").click()
    expect(panel).to_have_count(0)
    assert page.problems.items == []


def test_improve_in_the_demo_says_it_has_no_ollama_and_settings_has_suggestions(page):
    """Only looks: the demo has no Ollama, so Improve says so (and asks nothing)."""
    page.app("/drafts")
    cards = page.locator("article.draft")
    expect(cards.first).to_be_visible()
    first = next(i for i in range(cards.count()) if cards.nth(i).get_by_role("button", name="Improve").count())
    card = cards.nth(first)                      # by position: its Improve button goes while the panel is open
    card.get_by_role("button", name="Improve").click()
    expect(card.get_by_role("region", name="Improve")).to_contain_text("The demo has no Ollama")
    card.get_by_role("button", name="Close").click()
    expect(card.get_by_role("region", name="Improve")).to_have_count(0)
    page.app("/settings?section=suggestions")
    expect(page.get_by_role("heading", name="Suggestions (Improve)")).to_be_visible()
    expect(page.get_by_text("Ollama isn’t set up yet")).to_be_visible()
    assert page.problems.items == []


def test_one_time_zone_for_the_people_picked(page):
    """Changes the shared demo (Tomi gets Tokyo): nothing else looks at his time zone."""
    page.app("/contacts")
    page.get_by_role("checkbox", name="Select Tomi Adeyemi").check()
    bar = page.get_by_role("form", name="With the people picked")
    bar.get_by_label("What to do").select_option("zone")
    zone = bar.get_by_label("Time zone", exact=True)
    expect(zone.locator("option", has_text="Tokyo")).to_have_count(1)
    zone.select_option("Asia/Tokyo")
    bar.get_by_role("button", name="Apply").click()
    expect(page.get_by_text("Tomi Adeyemi: messages go at their time in Asia/Tokyo.")).to_be_visible()
    page.get_by_role("link", name="Tomi Adeyemi").first.click()
    expect(page.get_by_text(re.compile(r"Time zone\s*Asia/Tokyo"))).to_be_visible()
    assert page.problems.items == []
