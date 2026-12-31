"""Ask Carmen: a question answered by the local model (Ollama, faked here) looking things up
with read-only tools. What each tool says (and never says: messages, private people's
notes), the look-up loop, small models' habits (a call written as text, requests to do
something), errors, and the API and CLI. Nothing is changed."""

import json
import urllib.error
import urllib.request
from dataclasses import replace
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from crm import api, ask, ask_help, cli, config, connections, db, family, gifts, manage, notes, prefs, reminders, tags
from crm.errors import UserError

TODAY = date(2026, 12, 18)
TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}


class FakeOllama:
    """Ollama's /api/chat: answers with the next of `replies` (a message dict, or a string:
    the answer) and keeps what it was sent."""

    def __init__(self, monkeypatch):
        self.sent: list[dict] = []
        self.replies: list = []
        self.error: Exception | None = None
        monkeypatch.setattr(urllib.request, "urlopen", self.urlopen)

    def urlopen(self, req, timeout):
        self.sent.append({"url": req.full_url, **json.loads(req.data)})
        if self.error:
            raise self.error
        reply = self.replies.pop(0) if self.replies else "ok"
        message = {"role": "assistant", "content": reply} if isinstance(reply, str) else reply
        body = json.dumps({"message": message}).encode()

        class Resp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return body
        return Resp()


def call(tool, **args):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": tool, "arguments": args}}]}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.setenv("CRM_OLLAMA_MODEL", "llama3.2:3b")
    for name in ("CRM_OLLAMA_URL", "CRM_OLLAMA_ASK_MODEL", "CRM_OLLAMA_ALLOW_REMOTE", "CRM_DEMO"):
        monkeypatch.delenv(name, raising=False)
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn, FakeOllama(monkeypatch)
    conn.close()


def _people(conn):
    """Maya (everything known), Kofi (private), Ben (never in touch), and a group chat."""
    maya = manage.add_contact(conn, "Maya Chen", "+1001", notes="Ran her first marathon this year")
    manage.edit_contact(conn, maya, nickname="May", terms="queen")
    family.add(conn, maya, "husband", name="Sam Rivera")
    connections.set_how_met(conn, maya, TODAY, place="UW", on="2019")
    manage.add_occasion(conn, maya, "birthday", "1996-12-22")
    reminders.add(conn, maya, "Ask how the climbing trip went", TODAY + timedelta(days=2), TODAY)
    gifts.add(conn, maya, "a running vest")
    notes.add_note(conn, maya, "Started a new job", TODAY - timedelta(days=3))
    notes.add_touch(conn, maya, TODAY, "call", day=TODAY - timedelta(days=4))
    kofi = manage.add_contact(conn, "Kofi Mensah", "+1002", notes="SECRET about line")
    manage.edit_contact(conn, kofi, llm_private=True)
    gifts.add(conn, kofi, "a SECRET gift")
    notes.add_note(conn, kofi, "SECRET note", TODAY - timedelta(days=1))
    reminders.add(conn, kofi, "SECRET reminder", TODAY + timedelta(days=1), TODAY)
    notes.add_touch(conn, kofi, TODAY, "other", day=TODAY - timedelta(days=100))
    ben = manage.add_contact(conn, "Ben Carter", "+1003")
    group = manage.add_contact(conn, "Book club", "chat123", kind="group")
    tags._get_or_create(conn, "family")
    tags.tag_contacts(conn, "family", [maya, ben])
    reminders.set_tag_every(conn, "family", 30)
    conn.commit()
    return maya, kofi, ben, group


# ---------- the tools ----------

def test_about_a_person_by_name_or_id(env):
    _, conn, _ = env
    maya, *_ = _people(conn)
    by_name = ask.run_tool(conn, TODAY, "about_person", {"name": "may"})
    assert by_name == ask.run_tool(conn, TODAY, "about_person", {"id": maya})
    lines = by_name.splitlines()
    assert lines[0] == f"Maya Chen (May) (id {maya})"
    for want in ("Tags: family", "You call them: queen", "Their husband: Sam Rivera", "How you met: at UW in 2019",
                 "Birthday: Tue 2026-12-22 (in 4 days)", "Last in touch: 4 days ago (2026-12-14)",
                 "Carmen never sees what messages say", "Keep in touch: every month",
                 "About: Ran her first marathon this year", "Reminder (2026-12-20): Ask how the climbing trip went",
                 "Gift ideas: a running vest", "Latest note (2026-12-15): Started a new job"):
        assert want in by_name, want


def test_private_people_and_basic_settings_keep_notes_out(env):
    _, conn, _ = env
    _, kofi, ben, _ = _people(conn)
    text = ask.run_tool(conn, TODAY, "about_person", {"name": "Kofi"})
    assert "SECRET" not in text and "Marked private" in text and "Last in touch: 100 days ago" in text
    assert "SECRET" not in ask.run_tool(conn, TODAY, "coming_up", {"days": 7})     # their reminder too
    plain = ask.run_tool(conn, TODAY, "about_person", {"name": "Ben"})
    assert "How you met: not recorded" in plain and "Family: none recorded" in plain
    assert "Gift ideas: none saved" in plain and "Last in touch: never" in plain
    prefs.save(conn, {"personalize": "basic"})                    # Settings → Suggestions: only family
    assert "marathon" not in ask.run_tool(conn, TODAY, "about_person", {"name": "Maya"})


def test_about_a_person_who_isnt_there_or_is_several(env):
    _, conn, _ = env
    _people(conn)
    manage.add_contact(conn, "Maya Lopez", "+1009")
    assert ask.run_tool(conn, TODAY, "about_person", {"name": "Zed"}) == "Nobody called 'Zed'."
    several = ask.run_tool(conn, TODAY, "about_person", {"name": "maya"})
    assert several.startswith("Several people match 'maya': Maya Chen (May) (id 1), Maya Lopez (id 5)")
    assert ask.run_tool(conn, TODAY, "about_person", {"id": 999}) == "No contact #999: find_people gives the right id."
    assert ask.run_tool(conn, TODAY, "about_person", {"id": "x"}).startswith("Give the person's id")
    assert "A group chat." in ask.run_tool(conn, TODAY, "about_person", {"name": "Book club"})


def test_the_lists(env):
    _, conn, _ = env
    maya, kofi, ben, _ = _people(conn)
    assert ask.run_tool(conn, TODAY, "find_people", {"name": "chen"}) == f"Maya Chen (May) (id {maya}), tags: family"
    assert ask.run_tool(conn, TODAY, "find_people", {"name": ""}) == "Give a name to look for."
    due = ask.run_tool(conn, TODAY, "who_to_reach_out_to", {})
    assert due.splitlines()[0].startswith(f"Ben Carter (id {ben}): never in touch")
    assert "Maya" not in due                                      # 4 days ago, every month
    assert ask.run_tool(conn, TODAY, "who_to_reach_out_to", {"tag": "nope"}).startswith("No tag")
    lost = ask.run_tool(conn, TODAY, "not_in_touch", {"days": 60})
    assert lost.splitlines() == ["2 not in touch for 60+ days:", f"Ben Carter (id {ben}): never",
                                 f"Kofi Mensah (id {kofi}): 100 days ago (2026-09-09)"]   # never first; no groups
    assert ask.run_tool(conn, TODAY, "not_in_touch", {"days": "lots"}).startswith("2 not in touch for 60+")
    assert ask.run_tool(conn, TODAY, "people_in_tag", {"tag": "family"}) == \
        f"2 in family: Ben Carter (id {ben}), Maya Chen (id {maya})"
    assert ask.run_tool(conn, TODAY, "people_in_tag", {"tag": "x"}) == "No tag 'x'. See `crm tag list`. Tags: family"
    assert ask.run_tool(conn, TODAY, "list_tags", {}) == "family (2)"
    soon = ask.run_tool(conn, TODAY, "coming_up", {"days": 7})
    assert f"Tue 2026-12-22: Maya Chen: Birthday, turns 30 (1 gift idea) (id {maya})" in soon
    assert "Sun 2026-12-20: Maya Chen: Ask how the climbing trip went" in soon
    assert ask.run_tool(conn, TODAY, "coming_up", {"days": 999}) == ask.run_tool(conn, TODAY, "coming_up", {"days": 90})
    assert ask.run_tool(conn, TODAY, "nope", {}).startswith("There's no tool 'nope': use one of find_people")
    assert ask.run_tool(conn, TODAY, "find_people", {"name": "chen", "evil": 1}).startswith("Maya")  # extras dropped


# ---------- asking ----------

def test_it_looks_things_up_then_answers(env):
    settings, conn, fake = env
    maya, *_ = _people(conn)
    fake.replies = [call("about_person", name="Maya"), "Maya would love a running vest."]
    r = ask.ask(conn, settings, "  What should I get   Maya? ", TODAY)
    assert r["answer"] == "Maya would love a running vest." and r["model"] == "llama3.2:3b" and r["about"] is None
    [looked] = r["looked_up"]
    assert (looked["tool"], looked["args"]) == ("about_person", {"name": "Maya"})
    assert looked["label"] == "Read Maya Chen's page"
    assert "Gift ideas: a running vest" in looked["result"] and "(id " not in looked["result"]   # what it saw
    assert r["people"] == [{"id": maya, "name": "Maya Chen", "first": "May", "kind": "person", "photo_id": None,
                            "due": None, "days_since": 4, "never_in_touch": False, "last_in_touch": "2026-12-14",
                            "occasion": {"label": "Birthday", "kind": "birthday", "day": "2026-12-22",
                                         "detail": "turns 30", "gift_ideas": 1}, "drafts": 0}]
    assert r["follow_ups"] == ["How did I meet May?", "Who should I reach out to?", "What's coming up this week?"]
    first, second = fake.sent
    assert first["url"] == "http://127.0.0.1:11434/api/chat" and first["model"] == "llama3.2:3b"
    assert first["think"] is False                               # qwen3 would otherwise think for up to a minute
    assert [t["function"]["name"] for t in first["tools"]] == list(ask.TOOLS)
    assert first["messages"][0]["role"] == "system" and "Today is Friday 2026-12-18" in first["messages"][0]["content"]
    assert first["messages"][-1] == {"role": "user", "content": "What should I get Maya?"}
    tool_msg = second["messages"][-1]
    assert (tool_msg["role"], tool_msg["tool_name"]) == ("tool", "about_person")
    assert "running vest" in tool_msg["content"]
    for sent in fake.sent:                                       # never a message's text, a number, or Kofi's notes
        text = json.dumps(sent)
        assert "SECRET" not in text and "+1001" not in text


def test_follow_ups_get_the_conversation_so_far(env):
    settings, conn, fake = env
    fake.replies = ["Her husband is Sam."]
    history = [{"question": f"q{n}", "answer": f"a{n}"} for n in range(8)]
    ask.ask(conn, settings, "and her husband?", TODAY, history)
    sent = [m["content"] for m in fake.sent[0]["messages"][1:]]
    assert sent == ["q2", "a2", "q3", "a3", "q4", "a4", "q5", "a5", "q6", "a6", "q7", "a7", "and her husband?"]


def test_a_tool_call_written_as_text_counts(env):
    settings, conn, fake = env
    _, _, ben, _ = _people(conn)
    fake.replies = ['```json\n{"name": "not_in_touch", "parameters": {"days": 60}}\n```', "Ben and Kofi."]
    r = ask.ask(conn, settings, "who have I lost touch with?", TODAY)
    assert [(x["tool"], x["args"]) for x in r["looked_up"]] == [("not_in_touch", {"days": 60})]
    assert r["answer"] == "Ben and Kofi."
    assert [p["name"] for p in r["people"]] == ["Ben Carter", "Kofi Mensah"]          # in the order it names them
    fake.replies = ['{"name": "made_up", "arguments": {}}']   # not a tool: it's the answer, so it can't read it
    assert ask.ask(conn, settings, "hm?", TODAY)["answer"] == "I couldn't work that out: try asking another way."


def test_it_stops_looking_after_a_few_rounds(env):
    settings, conn, fake = env
    fake.replies = [call("list_tags")] * ask.ROUNDS + ["Here's what I found."]
    r = ask.ask(conn, settings, "tags?", TODAY)
    assert len(fake.sent) == ask.ROUNDS + 1 and r["answer"] == "Here's what I found."
    assert len(r["looked_up"]) == 1                              # the same look-up again is shown once
    last = fake.sent[-1]
    assert "tools" not in last and last["messages"][-1]["content"] == "Answer now with what you found."


def test_thinking_is_dropped_and_people_are_only_those_it_names(env):
    settings, conn, fake = env
    maya, _, ben, _ = _people(conn)
    fake.replies = [call("people_in_tag", tag="family"), "<think>hmm, Ben too?</think>Maya is in it."]
    r = ask.ask(conn, settings, "who's in family?", TODAY)
    assert r["answer"] == "Maya is in it." and [p["id"] for p in r["people"]] == [maya]


def test_answers_lose_ids_and_bold(env):
    settings, conn, fake = env
    fake.replies = ["- **Diego Alvarez** (id 7): 40 days  \n- Priya Raman (#3): 30 days\nMaya is #1 for gifts."]
    assert ask.ask(conn, settings, "who?", TODAY)["answer"] == \
        "- Diego Alvarez: 40 days\n- Priya Raman: 30 days\nMaya is #1 for gifts."


@pytest.mark.parametrize("question", ["Tell me about Kofi", "tell us who's due", "Remind me who Maya's husband is",
                                      "Who should I text?", "Set up WhatsApp how?"])
def test_questions_that_start_like_requests_still_reach_the_model(env, question):
    settings, conn, fake = env
    fake.replies = ["Here you go."]
    assert ask.ask(conn, settings, question, TODAY)["answer"] == "Here you go." and len(fake.sent) == 1


@pytest.mark.parametrize("question", ["Tell Diego happy birthday", "can you text Maya and Ben?",
                                      "Please remind me to call Kofi", "send it"])
def test_asking_it_to_do_something_never_reaches_the_model(env, question):
    settings, conn, fake = env
    _people(conn)
    r = ask.ask(conn, settings, question, TODAY)
    assert r["answer"] == ask._CANT and r["looked_up"] == [] and fake.sent == []
    if "Maya" in question:
        assert [p["name"] for p in r["people"]] == ["Ben Carter", "Maya Chen"]


def test_refusals_and_setup(env, monkeypatch):
    settings, conn, fake = env
    with pytest.raises(UserError, match="Ask a question"):
        ask.ask(conn, settings, "   ", TODAY)
    with pytest.raises(UserError, match="at most 500"):
        ask.ask(conn, settings, "x" * 501, TODAY)
    with pytest.raises(UserError, match="Ask needs Ollama on this Mac.*CRM_OLLAMA_ASK_MODEL=qwen3:8b"):
        ask.ask(conn, replace(settings, ollama_model=None), "hi", TODAY)
    with pytest.raises(UserError, match="points away from this Mac.*Ask is off"):
        ask.ask(conn, replace(settings, ollama_url="http://10.0.0.5:11434"), "hi", TODAY)
    with pytest.raises(UserError, match="cloud model.*Ask is off"):          # Ask's own model is checked too
        ask.ask(conn, replace(settings, ollama_ask_model="gpt-oss:120b-cloud"), "hi", TODAY)
    assert fake.sent == []
    monkeypatch.setenv("CRM_DEMO", "1")
    monkeypatch.setattr("crm.demo.active", lambda: True)
    with pytest.raises(UserError, match="The demo has no Ollama"):
        ask.ask(conn, settings, "hi", TODAY)
    assert ask.usable(settings) is False


def test_its_own_model(env):
    settings, conn, fake = env
    s = replace(settings, ollama_ask_model="qwen3:8b")
    assert ask.model(s) == "qwen3:8b" and ask.model(settings) == "llama3.2:3b"
    fake.replies = ["Hi!"]
    assert ask.ask(conn, s, "hello", TODAY)["model"] == "qwen3:8b" and fake.sent[0]["model"] == "qwen3:8b"
    assert ask.usable(s) is True


@pytest.mark.parametrize("error,message", [
    (urllib.error.HTTPError("u", 404, "x", None, None), "Ollama doesn't have llama3.2:3b: ollama pull llama3.2:3b"),
    (urllib.error.HTTPError("u", 400, "x", None, None), "llama3.2:3b can't look things up.*qwen3:8b"),
    (urllib.error.HTTPError("u", 500, "x", None, None), "Ollama answered 500"),
    (urllib.error.URLError("refused"), "Couldn't reach Ollama"),
    (TimeoutError(), "took over 90s"),
])
def test_ollama_errors(env, error, message):
    settings, conn, fake = env
    fake.error = error
    with pytest.raises(UserError, match=message):
        ask.ask(conn, settings, "who's due?", TODAY)


# ---------- API and CLI ----------

def test_api(env):
    settings, conn, fake = env
    maya, *_ = _people(conn)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.post("/ask", json={"question": "hi"}).status_code == 401
    fake.replies = [call("find_people", name="maya"), "Maya Chen is #1."]
    r = client.post("/ask", json={"question": "who's maya?", "history": [{"question": "q", "answer": "a"}]},
                    headers=H)
    assert r.status_code == 200 and [p["id"] for p in r.json()["people"]] == [maya]
    assert r.json()["looked_up"][0]["label"] == "Found Maya Chen"
    assert [m["content"] for m in fake.sent[0]["messages"][1:3]] == ["q", "a"]
    assert client.post("/ask", json={"question": "x" * 501}, headers=H).status_code == 422
    r = client.post("/ask", json={"question": " "}, headers=H)
    assert r.status_code == 400 and "Ask a question" in r.json()["detail"]
    fake.replies = ["Hers is Sam."]
    r = client.post("/ask", json={"question": "partner?", "about": {"contact_id": maya}}, headers=H)
    assert r.json()["about"] == {"kind": "person", "id": maya, "name": "Maya Chen", "first": "May"}
    assert client.post("/ask", json={"question": "x", "about": {"contact_id": 999}}, headers=H).status_code == 404
    status = client.get("/status", headers=H).json()
    assert status["ask"] is True and status["ask_model"] == "llama3.2:3b"


def test_cli(env, capsys):
    _, conn, fake = env
    maya, *_ = _people(conn)
    conn.commit()
    fake.replies = [call("coming_up", days=7), "Maya's birthday is Tuesday."]
    assert cli.main(["--today", "2026-12-18", "ask", "what's", "coming", "up?", "--show"]) == 0
    out = capsys.readouterr()
    assert out.out.splitlines() == ["Maya's birthday is Tuesday.", "(looked up: coming_up(days=7); llama3.2:3b)",
                                    "Next: What should I get May? · How did I meet May? · Who should I reach out to?"]
    assert out.err.splitlines() == ["  · Checked the next 7 days"]                   # as it goes
    assert fake.sent[0]["messages"][-1]["content"] == "what's coming up?"
    fake.replies = ["Nobody."]
    assert cli.main(["ask", "who's due?"]) == 0 and capsys.readouterr().out == "Nobody.\n"
    fake.replies = ["A running vest."]
    assert cli.main(["--today", "2026-12-18", "ask", "what should I get her?", "--about", str(maya)]) == 0
    assert fake.sent[-1]["messages"][2]["role"] == "tool" and "Maya Chen" in fake.sent[-1]["messages"][2]["content"]
    fake.replies = ["Ben."]
    assert cli.main(["ask", "who?", "--tag", "family"]) == 0
    assert "the tag family" in fake.sent[-1]["messages"][0]["content"]
    assert cli.main(["ask"]) == 1 and "Ask a question" in capsys.readouterr().err


# ---------- steps, people, follow-ups, starters, a focus, feedback ----------

def test_steps_say_what_it_is_doing_as_it_goes(env):
    settings, conn, fake = env
    _people(conn)
    fake.replies = [{"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "who_to_reach_out_to", "arguments": {}}},
        {"function": {"name": "about_person", "arguments": {"name": "Zed"}}}]}, "Ben."]
    events = list(ask.steps(conn, settings, "who's due?", TODAY))
    assert [(e["label"], e["done"]) for e in events[:-1]] == [
        ("Reading your question", False), ("Checking who's due", False), ("Checked who's due", True),
        ("Reading Zed's page", False), ("No match for Zed", True), ("Writing the answer", False)]
    assert events[-1]["type"] == "answer" and events[-1]["answer"] == "Ben."


@pytest.mark.parametrize("name,args,result,before,after", [
    ("find_people", {"name": "chen"}, "Maya Chen (May) (id 1), tags: family", "Looking for chen", "Found Maya Chen"),
    ("about_person", {"id": 4}, "Sam Lee (id 4)\nTags: x", "Reading #4's page", "Read Sam Lee's page"),
    ("coming_up", {}, "Nothing.", "Checking the next 14 days", "Checked the next 14 days"),
    ("not_in_touch", {"days": 30}, "x", "Finding who you've lost touch with",
     "Checked who you've not been in touch with for 30+ days"),
    ("people_in_tag", {"tag": "family"}, "2 in family", "Looking at family", "Looked at family"),
    ("list_tags", {}, "family (2)", "Listing your tags", "Listed your tags"),
    ("made_up", {}, "There's no tool", "Using made_up", "Used made_up"),
])
def test_step_labels(name, args, result, before, after):
    assert ask.step_label(name, args) == before and ask.step_label(name, args, result) == after


def test_people_rows_say_why_they_came_up(env):
    _, conn, _ = env
    maya, kofi, ben, group = _people(conn)
    conn.execute("INSERT INTO outbox (contact_id, body, send_on, status) VALUES (?, 'hi', '2026-12-20', 'draft')",
                 (ben,))
    conn.commit()
    rows = {r["id"]: r for r in ask.people(conn, TODAY, [ben, maya, ben, group, 999])}
    assert list(rows) == [ben, maya, group]                         # in order, once each, none missing
    assert rows[ben]["due"].startswith("never in touch") and rows[ben]["never_in_touch"] is True
    assert rows[ben]["drafts"] == 1 and rows[ben]["occasion"] is None and rows[ben]["first"] == "Ben"
    assert rows[maya]["occasion"]["day"] == "2026-12-22" and rows[maya]["due"] is None
    assert rows[group]["first"] == "Book club" and rows[group]["kind"] == "group"
    assert "SECRET" not in json.dumps(ask.people(conn, TODAY, [kofi]))       # never notes
    assert ask.people(conn, TODAY, []) == []


def test_follow_ups_from_the_answer_never_repeat_a_question():
    maya = {"kind": "person", "first": "Maya", "occasion": {"kind": "birthday"}, "due": None}
    diego = {"kind": "person", "first": "Diego", "occasion": None, "due": "40 days"}
    priya = {"kind": "person", "first": "Priya", "occasion": None, "due": "30 days"}
    due = [{"tool": "who_to_reach_out_to", "args": {}}]
    assert ask.follow_ups("Who should I reach out to?", [maya, diego, priya], due) == [
        "What should I get Maya?", "When did I last talk to Diego?", "What's coming up this week?"]   # one of each
    assert ask.follow_ups("What should I get her?", [maya], [{"tool": "about_person", "args": {}}]) == [
        "How did I meet Maya?", "Who should I reach out to?", "What's coming up this week?"]       # "get" asked
    tag = [{"tool": "people_in_tag", "args": {"tag": "college"}}]
    assert ask.follow_ups("Who's in college?", [], tag)[0] == "Who in college is due?"
    assert "Who in college is due?" not in ask.follow_ups("Who's due?", [], tag + due)
    assert ask.follow_ups("hi", [], [], asked=["Who should I reach out to?"]) == [
        "What's coming up this week?", "Who haven't I talked to in two months?"]


def test_starters_from_today(env):
    _, conn, _ = env
    assert ask.starters(conn, TODAY)["starters"] == ["Who should I reach out to?", "What's coming up this week?",
                                                    "Who haven't I talked to in two months?",
                                                    "How do I approve drafts from my phone?"]   # one about Carmen
    maya, *_ = _people(conn)
    got = ask.starters(conn, TODAY)
    assert got == {"about": None, "starters": ["1 person is due: who first?", "1 birthday this week: whose?",
                                                "May turns 30 on Tuesday: gift ideas?",
                                                "How do I approve drafts from my phone?"]}
    person = ask.starters(conn, TODAY, {"contact_id": maya})
    assert person["about"]["name"] == "Maya Chen" and person["starters"][0] == "What should I get May?"
    assert ask.starters(conn, TODAY, {"tag": "FAMILY"})["starters"][0] == "Who in family is due?"
    with pytest.raises(UserError, match="No tag"):
        ask.starters(conn, TODAY, {"tag": "nope"})


def test_about_one_person_looks_them_up_first(env):
    settings, conn, fake = env
    maya, *_ = _people(conn)
    fake.replies = ["Sam."]
    events = list(ask.steps(conn, settings, "who's her husband?", TODAY, about={"contact_id": maya}))
    assert [(e["label"], e["done"]) for e in events[:2]] == [("Reading Maya Chen's page", False),
                                                            ("Read Maya Chen's page", True)]
    sent = fake.sent[0]["messages"]
    assert "This conversation is about Maya Chen" in sent[0]["content"] and "mean May" in sent[0]["content"]
    assert sent[1]["tool_calls"][0]["function"] == {"name": "about_person", "arguments": {"id": maya}}
    assert sent[2]["role"] == "tool" and "Their husband: Sam Rivera" in sent[2]["content"]
    assert sent[3] == {"role": "user", "content": "who's her husband?"}
    answer = events[-1]
    assert answer["people"][0]["id"] == maya and answer["about"]["kind"] == "person"   # her row, though unnamed
    r = ask.ask(conn, settings, "text her", TODAY, about={"contact_id": maya})        # a request: her row too
    assert r["answer"] == ask._CANT and [p["id"] for p in r["people"]] == [maya]


def test_feedback_is_kept_on_this_mac_and_can_be_removed(env):
    _, conn, _ = env
    a = ask.save_feedback(conn, " who's due? ", "Diego.", [{"tool": "who_to_reach_out_to"}], "qwen3:8b",
                          "  Ben is due too ")
    b = ask.save_feedback(conn, "q", "a")
    rows = ask.list_feedback(conn)
    assert [r["id"] for r in rows] == [b, a]
    assert rows[1] | {"created_at": None} == {"id": a, "question": "who's due?", "answer": "Diego.",
                                              "looked_up": [{"tool": "who_to_reach_out_to"}], "model": "qwen3:8b",
                                              "note": "Ben is due too", "created_at": None}
    with pytest.raises(UserError, match="Nothing to save"):
        ask.save_feedback(conn, "q", " ")
    assert ask.remove_feedback(conn, a) == 1
    with pytest.raises(UserError, match=f"No saved answer #{a}"):
        ask.remove_feedback(conn, a)
    assert ask.remove_feedback(conn) == 1 and ask.list_feedback(conn) == []


def test_api_stream_starters_and_feedback(env):
    settings, conn, fake = env
    maya, *_ = _people(conn)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    fake.replies = [call("who_to_reach_out_to"), "Ben is due."]
    r = client.post("/ask/stream", json={"question": "who's due?"}, headers=H)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/x-ndjson")
    events = [json.loads(line) for line in r.text.splitlines()]
    assert [e.get("label") for e in events] == ["Reading your question", "Checking who's due", "Checked who's due",
                                                "Writing the answer", None]
    assert events[-1]["type"] == "answer" and events[-1]["answer"] == "Ben is due."
    fake.error = urllib.error.URLError("refused")                    # it fails after the stream has started
    r = client.post("/ask/stream", json={"question": "hi"}, headers=H)
    last = json.loads(r.text.splitlines()[-1])
    assert last["type"] == "error" and "Couldn't reach" in last["detail"]
    fake.error = None
    assert client.post("/ask/stream", json={"question": " "}, headers=H).status_code == 400      # before it starts
    assert client.post("/ask/stream", json={"question": "x", "about": {"tag": "nope"}}, headers=H).status_code == 404
    assert client.post("/ask/stream", json={"question": "hi"}).status_code == 401

    assert client.get("/ask/starters", headers=H).json()["starters"][0] == "1 person is due: who first?"
    assert client.get(f"/ask/starters?contact_id={maya}", headers=H).json()["about"]["id"] == maya
    assert client.get("/ask/starters?tag=family", headers=H).json()["about"] == {"kind": "tag", "name": "family"}

    r = client.post("/ask/feedback", json={"question": "q", "answer": "a", "note": "wrong date"}, headers=H)
    fid = r.json()["id"]
    assert client.get("/ask/feedback", headers=H).json()[0]["note"] == "wrong date"
    assert client.delete(f"/ask/feedback/{fid}", headers=H).json() == {"removed": 1}
    assert client.delete(f"/ask/feedback/{fid}", headers=H).status_code == 400
    client.post("/ask/feedback", json={"question": "q", "answer": "a"}, headers=H)
    assert client.delete("/ask/feedback", headers=H).json() == {"removed": 1}


def test_cli_feedback(env, capsys):
    _, conn, _ = env
    ask.save_feedback(conn, "who's due?", "Diego.\nPriya.", model_name="qwen3:8b", note="Ben too")
    assert cli.main(["ask", "--feedback"]) == 0
    out = capsys.readouterr().out
    assert "Q: who's due?" in out and "A: Diego. / Priya." in out and "what was wrong: Ben too" in out
    assert out.endswith("1 saved\n")
    assert cli.main(["ask", "--clear-feedback"]) == 0 and capsys.readouterr().out == "Removed 1 saved answer(s)\n"
    assert cli.main(["ask", "--feedback"]) == 0 and "Nothing saved" in capsys.readouterr().out


# ---------- about Carmen itself: how-tos, commands, the Report ----------

@pytest.mark.parametrize(("asked", "first"), [
    ("how do I pause sending", "Pausing all sending"), ("a send says unknown", "A send says “unknown”"),
    ("set up whatsapp", "Sending on WhatsApp"), ("who's slipping", "The Report"),
    ("back up my data", "Exporting and backups"),
    ("my reply to the digest did nothing", "A reply to the digest did nothing"),
    ("add a photo", "Photos and attachments"), ("dark mode", "Settings"),
])
def test_how_tos_are_found_by_what_you_ask(asked, first):
    assert ask_help.find_topics(asked)[0][0] == first


def test_how_to_answers_from_help_and_says_where_to_read_more():
    got = ask_help.how_to(None, TODAY, "pause sending")
    assert got.startswith("Pausing all sending: Put CRM_PAUSE=1 in .env")
    assert "Carmen shows links to Help → When something goes wrong under your answer" in got
    assert "WhatsApp" not in got                                   # only the close ones
    assert ask_help.topic_links("pause sending")[0] == {"label": "Help → When something goes wrong",
                                                       "to": "/help?section=trouble"}
    nothing = ask_help.how_to(None, TODAY, "make coffee")          # one loose word isn't a match
    assert nothing.startswith("Nothing in Carmen's help matches 'make coffee'") and "Say you don't know" in nothing


def test_every_how_to_links_somewhere_real():
    from pathlib import Path
    help_page = (Path(__file__).parents[1] / "web/src/pages/Help.tsx").read_text()
    app = (Path(__file__).parents[1] / "web/src/App.tsx").read_text()
    settings_page = (Path(__file__).parents[1] / "web/src/pages/Settings.tsx").read_text()
    for key, title in ask_help.HELP_SECTIONS.items():
        assert f"['{key}', '{title}']" in help_page, f"Help has no section {key}"
    for to in ask_help.PAGES:
        path, _, query = to.partition("?")
        assert f'path="{path}"' in app, f"no page {path}"
        if query:
            assert f"key: '{query.split('=')[1]}'" in settings_page, f"Settings has no section {query}"
    for title, _, answer, links in ask_help.TOPICS:
        assert links and all(ask_help.link(x) for x in links), title
        assert not ask_help.unknown_commands(answer), f"{title} names a crm command that doesn't exist"


def test_commands_come_from_the_cli_itself():
    cmds = ask_help.commands()
    assert {"approve", "tag call", "contact edit", "ask"} <= set(cmds)
    assert "--add" in " ".join(f for f, _ in cmds["tag call"]["options"])
    assert cmds["tag call"]["examples"] and cmds["tag call"]["summary"].startswith("set what you call everyone")
    assert ask_help.find_commands("tag call") == ["tag call"] == ask_help.find_commands("crm tag call --add")
    assert ask_help.find_commands("time zone for a tag")[0] == "tag zone"
    assert ask_help.find_commands("pause sending") == []           # there's no such command: it's CRM_PAUSE
    got = ask_help.crm_command(None, TODAY, "tag call")
    assert got.startswith("crm tag call: set what you call everyone") and "Examples: crm tag call" in got
    assert "Use only these commands" in got
    assert ask_help.crm_command(None, TODAY, "frobnicate").startswith("There's no crm command for 'frobnicate'")


def test_a_made_up_command_is_caught_and_real_ones_are_kept_to_copy():
    answer = "Run `crm approve 4 5`, or crm skip 6. Then crm frobnicate --now; `crm tag call family fam`."
    assert ask_help.unknown_commands(answer) == ["crm frobnicate"]
    assert ask_help.commands_in(answer) == ["crm approve 4 5", "crm tag call family fam", "crm skip 6"]
    prose = "crm settings shows when it last ran; run crm run-daily, or crm retry 12 --now."
    assert ask_help.commands_in(prose) == ["crm settings", "crm run-daily", "crm retry 12 --now"]   # no prose


def test_the_report_in_numbers_never_notes(env):
    _, conn, _ = env
    maya, kofi, ben, _ = _people(conn)
    got = ask_help.report(conn, TODAY)
    assert got.startswith("Report, the last 6 months:") and "people:" in got and "Messages: 0 sent, 0 received" in got
    assert "Messages haven't been read yet (crm sync-stats)" in got
    assert "SECRET" not in got and "marathon" not in got and "Started a new job" not in got
    assert ask_help.report(conn, TODAY, 3, "family").startswith("Report, the last 3 months, tag family:")
    assert ask_help.report(conn, TODAY, tag="nope").startswith("That didn't work")
    by_tag = ask_help.report(conn, TODAY, tag="all")
    assert by_tag.startswith("By tag, the last 6 months") and "- family: 2 people" in by_tag
    assert ask_help.report_links({"tag": "old friends"}) == [{"label": "Report → old friends",
                                                             "to": "/report?tag=old%20friends"}]
    assert ask_help.report_links({}) == [{"label": "Report", "to": "/report"}]


def test_a_question_about_carmen_gets_links_commands_and_no_people_follow_ups(env):
    settings, conn, fake = env
    fake.replies = [call("how_to", topic="pause sending"), call("crm_command", name="settings"),
                    "Put CRM_PAUSE=1 in .env, then restart. To check: crm settings. Or crm pausify."]
    r = ask.ask(conn, settings, "How do I pause sending?", TODAY)
    assert [x["label"] for x in r["looked_up"]] == ["Read Help: Pausing all sending", "Looked up crm settings"]
    assert "Put CRM_PAUSE=1 in .env" in r["looked_up"][0]["result"]
    assert r["links"] == [{"label": "Help → When something goes wrong", "to": "/help?section=trouble"},
                          {"label": "Help → Commands", "to": "/help?section=commands"}]
    assert r["commands"] == ["crm settings"]
    assert r["answer"].endswith("(Carmen has no crm pausify command: that's a mistake. `crm help` lists the "
                                "real ones.)")
    assert r["follow_ups"] == [] and r["people"] == []
    system = fake.sent[0]["messages"][0]["content"]
    assert "→ how_to" in system
    assert "Never name a command, option, setting or page that a tool didn't give you" in system
    assert {"how_to", "crm_command", "report"} <= {t["function"]["name"] for t in fake.sent[0]["tools"]}


def test_the_report_names_people_so_they_get_rows(env):
    settings, conn, fake = env
    maya, *_ = _people(conn)
    conn.execute("INSERT INTO contact_stats (contact_id, last_sent_at, service) VALUES (?, ?, 'iMessage')",
                 (maya, f"{TODAY - timedelta(days=4)}T10:00:00"))
    fake.replies = [call("report", months=6), "Maya Chen was in touch most recently."]
    r = ask.ask(conn, settings, "How am I doing this year?", TODAY)
    assert r["looked_up"][0]["label"] == "Read the Report" and r["links"] == [{"label": "Report", "to": "/report"}]
    assert [p["name"] for p in r["people"]] == ["Maya Chen"]


@pytest.mark.parametrize(("name", "args", "result", "before", "after"), [
    ("how_to", {"topic": "pause sending"}, "Pausing all sending: …", "Looking in Help for “pause sending”",
     "Read Help: Pausing all sending"),
    ("how_to", {"topic": "make coffee"}, "Nothing…", "Looking in Help for “make coffee”", "Nothing in Help matched"),
    ("crm_command", {"name": "tag call"}, "crm tag call: …", "Looking up the command for “tag call”",
     "Looked up crm tag call"),
    ("crm_command", {"name": "frobnicate"}, "There's no…", "Looking up the command for “frobnicate”",
     "No such command"),
    ("report", {"tag": "all"}, "By tag…", "Reading the Report", "Read the Report by tag"),
    ("report", {"tag": "family"}, "Report…", "Reading the Report", "Read the Report for family"),
])
def test_help_step_labels(name, args, result, before, after):
    assert (ask.step_label(name, args), ask.step_label(name, args, result)) == (before, after)


def test_cli_says_where_to_read_more(env, capsys):
    settings, conn, fake = env
    fake.replies = [call("how_to", topic="whatsapp"), "Edit → Send with → WhatsApp."]
    assert cli.main(["ask", "how do I send on WhatsApp?"]) == 0
    out = capsys.readouterr().out
    assert out == ("Edit → Send with → WhatsApp.\nMore: Help → Sending on WhatsApp (/help?section=whatsapp)"
                   " · Settings → Daily run (/settings?section=daily-run)\n")


def test_a_how_to_question_looks_in_help_before_the_model_answers(env):
    settings, conn, fake = env
    fake.replies = ["Check the daily log, then run crm run-daily."]
    r = ask.ask(conn, settings, "My daily run didn't happen", TODAY)
    assert [x["label"] for x in r["looked_up"]] == ["Read Help: The daily run didn't run"]
    sent = fake.sent[0]["messages"]                               # already in front of it, as if it had asked
    assert sent[1]["tool_calls"][0]["function"]["name"] == "how_to" and sent[2]["role"] == "tool"
    assert "crm run-daily" in sent[2]["content"]
    assert sent[-1] == {"role": "user", "content": "My daily run didn't happen"}
    assert r["commands"] == ["crm run-daily"] and r["links"][0]["to"] == "/help?section=trouble"


def test_a_command_question_looks_up_the_command_first(env):
    settings, conn, fake = env
    fake.replies = [call("crm_command", name="tag zone"), "`crm tag zone family Europe/London`"]
    r = ask.ask(conn, settings, "Which command sets a time zone for everyone in a tag?", TODAY)
    labels = [x["label"] for x in r["looked_up"]]
    assert labels[0] == "Read Help: Time zones" and labels[1].startswith("Looked up crm tag zone")
    assert labels[2] == "Looked up crm tag zone"                  # its own look-up: narrower, so shown too
    assert r["commands"] == ["crm tag zone family Europe/London"]


@pytest.mark.parametrize("question", ["Who should I reach out to?", "What does Maya like?", "Tell me about Kofi"])
def test_questions_about_people_dont_look_in_help(env, question):
    settings, conn, fake = env
    fake.replies = ["Here you go."]
    r = ask.ask(conn, settings, question, TODAY)
    assert r["looked_up"] == [] and len(fake.sent[0]["messages"]) == 2      # the system prompt and the question


@pytest.mark.parametrize("asked", ["What crm commands are there?", "list all the commands", "what commands do you have",
                                   "all", "every command"])
def test_asking_for_every_command_lists_them_all(asked):
    assert ask_help.wants_all(asked) and ask_help.find_commands(asked) == ["help"]
    got = ask_help.crm_command(None, TODAY, asked)
    top = [p for p in ask_help.commands() if " " not in p]
    assert got.startswith(f"Every crm command ({len(top)}, with subcommands in brackets):")
    assert "- crm help: list every command" in got and "(crm tag list | tag add" not in got
    assert "- crm tag: " in got and "(crm tag list | add | remove | rename | edit | call | zone | delete)" in got
    assert "That's all of them" in got and len(got) < 7000           # short lines: what each does, not all of it


def test_which_commands_for_something_is_a_search_not_the_list():
    assert not ask_help.wants_all("which commands set time zones?")
    assert not ask_help.wants_all("Are those all of them?")


def test_a_group_lists_its_own_commands():
    got = ask_help.crm_command(None, TODAY, "tag")
    assert got.startswith("crm tag: ") and "Subcommands: crm tag list: " in got and "crm tag zone: " in got
    assert ask_help.find_commands("Which ones are for tags?")[0] == "tag"


def test_crm_help_is_real_and_plain_words_after_crm_arent_commands():
    assert "help" in ask_help.commands()
    plain = "Run `crm help`, or crm help tag call. There are 59 crm commands; crm is local. crm settings shows it."
    assert ask_help.unknown_commands(plain) == []                  # settings runs alone: "shows" is prose
    made_up = "- `crm tag apply`\n- `crm tag remove-from`\n- `crm tag call family fam`\n- `crm tag` groups them"
    assert ask_help.unknown_commands(made_up) == ["crm tag apply", "crm tag remove-from"]   # tag is real; these aren't
    assert ask_help.commands_in(made_up) == ["crm tag call family fam"]                     # nor is a bare group
    assert ask_help.commands_in("Use `crm help <command>` or `crm tag add [tag]`.") == []    # placeholders


def test_every_command_then_are_those_all_then_which_for_tags(env):
    settings, conn, fake = env
    fake.replies = ["There are many: `crm approve`, `crm tag list`…"]
    r = ask.ask(conn, settings, "What crm commands are there?", TODAY)
    assert [x["label"] for x in r["looked_up"]] == ["Listed every command"]
    assert fake.sent[0]["messages"][2]["content"].startswith("Every crm command")
    history = [{"question": "What crm commands are there?", "answer": r["answer"]}]
    fake.replies = ["Yes: crm help lists them."]
    r = ask.ask(conn, settings, "Are those all of them?", TODAY, history)
    assert [x["label"] for x in r["looked_up"]] == ["Listed every command"]      # looked again, not a guess
    fake.replies = ["`crm tag call` and `crm tag zone`."]
    r = ask.ask(conn, settings, "Which ones are for tags?", TODAY, history)
    assert [x["label"] for x in r["looked_up"]][0].startswith("Looked up crm tag")
    assert r["commands"] == ["crm tag call", "crm tag zone"]
    fake.replies = ["Here you go."]
    r = ask.ask(conn, settings, "Who should I reach out to?", TODAY, history)  # a people question still isn't
    assert r["looked_up"] == []


def test_help_knows_about_whatsapp_nudges_and_city_time_zones():
    q = "Will Carmen text me when to send a WhatsApp message?"
    assert ask_help.find_topics(q, question=q)[0][0] == "Sending on WhatsApp"
    q = "Can I type a city for a time zone?"
    [(title, answer, _)] = ask_help.find_topics(q, question=q)
    assert title == "Time zones" and "type their city" in answer
