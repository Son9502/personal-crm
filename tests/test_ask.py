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

from crm import api, ask, cli, config, connections, db, family, gifts, manage, notes, prefs, reminders, tags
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
    assert r == {"answer": "Maya would love a running vest.", "looked_up": [{"tool": "about_person",
                 "args": {"name": "Maya"}}], "people": [{"id": maya, "name": "Maya Chen"}], "model": "llama3.2:3b"}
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
    assert r["looked_up"] == [{"tool": "not_in_touch", "args": {"days": 60}}] and r["answer"] == "Ben and Kofi."
    assert {p["name"] for p in r["people"]} == {"Ben Carter", "Kofi Mensah"}
    fake.replies = ['{"name": "made_up", "arguments": {}}']   # not a tool: it's the answer, so it can't read it
    assert ask.ask(conn, settings, "hm?", TODAY)["answer"] == "I couldn't work that out: try asking another way."


def test_it_stops_looking_after_a_few_rounds(env):
    settings, conn, fake = env
    fake.replies = [call("list_tags")] * ask.ROUNDS + ["Here's what I found."]
    r = ask.ask(conn, settings, "tags?", TODAY)
    assert len(r["looked_up"]) == ask.ROUNDS and r["answer"] == "Here's what I found."
    last = fake.sent[-1]
    assert "tools" not in last and last["messages"][-1]["content"] == "Answer now with what you found."


def test_thinking_is_dropped_and_people_are_only_those_it_names(env):
    settings, conn, fake = env
    maya, _, ben, _ = _people(conn)
    fake.replies = [call("people_in_tag", tag="family"), "<think>hmm, Ben too?</think>Maya is in it."]
    r = ask.ask(conn, settings, "who's in family?", TODAY)
    assert r["answer"] == "Maya is in it." and r["people"] == [{"id": maya, "name": "Maya Chen"}]


def test_answers_lose_ids_and_bold(env):
    settings, conn, fake = env
    fake.replies = ["- **Diego Alvarez** (id 7): 40 days  \n- Priya Raman (#3): 30 days\nMaya is #1 for gifts."]
    assert ask.ask(conn, settings, "who?", TODAY)["answer"] == \
        "- Diego Alvarez: 40 days\n- Priya Raman: 30 days\nMaya is #1 for gifts."


@pytest.mark.parametrize("question", ["Tell me about Kofi", "tell us who's due", "Remind me who Maya's husband is",
                                      "Who should I text?"])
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
    assert r.status_code == 200 and r.json()["people"] == [{"id": maya, "name": "Maya Chen"}]
    assert [m["content"] for m in fake.sent[0]["messages"][1:3]] == ["q", "a"]
    assert client.post("/ask", json={"question": "x" * 501}, headers=H).status_code == 422
    r = client.post("/ask", json={"question": " "}, headers=H)
    assert r.status_code == 400 and "Ask a question" in r.json()["detail"]
    status = client.get("/status", headers=H).json()
    assert status["ask"] is True and status["ask_model"] == "llama3.2:3b"


def test_cli(env, capsys):
    _, conn, fake = env
    _people(conn)
    conn.commit()
    fake.replies = [call("coming_up", days=7), "Maya's birthday is Tuesday."]
    assert cli.main(["--today", "2026-12-18", "ask", "what's", "coming", "up?", "--show"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out == ["Maya's birthday is Tuesday.", "(looked up: coming_up(days=7); llama3.2:3b)"]
    assert fake.sent[0]["messages"][-1]["content"] == "what's coming up?"
    fake.replies = ["Nobody."]
    assert cli.main(["ask", "who's due?"]) == 0 and capsys.readouterr().out == "Nobody.\n"
