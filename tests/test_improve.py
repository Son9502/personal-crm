"""Improve: suggestions from the local model (Ollama, faked here) for a message. What it's
told (and never told), how its answers are tidied and checked, the facts Personalize may
use and the private switch, errors, and the API and CLI. Nothing changes until you pick one."""

import json
import urllib.error
import urllib.request
from dataclasses import replace
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from crm import (
    api,
    cli,
    config,
    connections,
    db,
    events,
    family,
    gifts,
    improve,
    manage,
    notes,
    prefs,
    reminders,
    service,
)
from crm.errors import UserError

TODAY = date(2026, 12, 18)
TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}


class FakeOllama:
    """Answers with `reply` (a string, or a list: JSON versions) and keeps what it was sent."""

    def __init__(self, monkeypatch):
        self.sent: list[dict] = []
        self.reply: object = "ok"
        self.error: Exception | None = None
        monkeypatch.setattr(urllib.request, "urlopen", self.urlopen)

    def urlopen(self, req, timeout):
        self.sent.append({"url": req.full_url, **json.loads(req.data)})
        if self.error:
            raise self.error
        reply = json.dumps({"versions": self.reply}) if isinstance(self.reply, list) else self.reply
        body = json.dumps({"response": reply}).encode()

        class Resp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return body
        return Resp()

    @property
    def prompt(self) -> str:
        return self.sent[-1]["prompt"]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.setenv("CRM_OLLAMA_MODEL", "llama3.2:3b")
    monkeypatch.delenv("CRM_OLLAMA_URL", raising=False)
    monkeypatch.delenv("CRM_DEMO", raising=False)
    settings = config.load()
    conn = db.connect(settings)
    fake = FakeOllama(monkeypatch)
    yield settings, conn, fake
    conn.close()


def _maya(conn):
    """Maya, with everything Personalize could use, and things it must never use."""
    maya = manage.add_contact(conn, "Maya Chen", "+1001", notes="Ran her first marathon this year")
    family.add(conn, maya, "husband", name="Sam Rivera")
    family.add(conn, maya, "daughter", name="Ava")
    connections.set_how_met(conn, maya, TODAY, place="UW", on="2019-09-23")
    reminders.add(conn, maya, "Ask how the climbing trip went", TODAY + timedelta(days=2), TODAY)
    notes.add_touch(conn, maya, TODAY, "call", day=TODAY - timedelta(days=3))
    events.add(conn, "Book club dinner", (TODAY - timedelta(days=10)).isoformat(), TODAY, people=[maya])
    gifts.add(conn, maya, "a SECRET running vest")
    notes.add_note(conn, maya, "DATED private note about a hospital visit", TODAY - timedelta(days=5))
    manage.add_occasion(conn, maya, "birthday", "1996-12-20")
    return maya


# ---------- the modes ----------

def test_fix_sends_the_message_and_first_name_only_to_this_mac(env):
    settings, conn, fake = env
    maya = _maya(conn)
    fake.reply = "Happy birthday, Maya! Hope it's a great one."
    r = improve.suggest(conn, settings, "happy bday maya!! hope its a grate one", maya, "fix", TODAY)
    assert r["suggestions"] == [{"text": "Happy birthday, Maya! Hope it's a great one.", "used": []}]
    assert (r["mode"], r["model"], r["unchanged"]) == ("fix", "llama3.2:3b", False)
    sent = fake.sent[0]
    assert sent["url"] == "http://127.0.0.1:11434/api/generate" and sent["options"]["temperature"] == 0.0
    assert "Fix only spelling" in sent["prompt"] and "They are: Maya." in sent["prompt"]
    assert "format" not in sent
    for never in ("marathon", "Sam", "UW", "climbing", "SECRET", "DATED", "+1001", "Chen"):
        assert never not in fake.prompt                    # fix needs none of what Carmen knows


def test_fix_with_nothing_to_fix(env):
    settings, conn, fake = env
    maya = _maya(conn)
    fake.reply = "see u friday!"
    r = improve.suggest(conn, settings, "see u friday!", maya, "fix", TODAY)
    assert r["suggestions"] == [] and r["unchanged"] is True


def test_versions_ask_for_json_and_come_back_as_a_list(env):
    settings, conn, fake = env
    maya = _maya(conn)
    fake.reply = ["Merry Christmas, Maya! 🎄", "Have a lovely Christmas, Maya!", "Merry Christmas, Maya! 🎄",
                  "Happy holidays!"]
    r = improve.suggest(conn, settings, "Merry Christmas, Maya!", maya, "versions", TODAY)
    assert [s["text"] for s in r["suggestions"]] == ["Merry Christmas, Maya! 🎄", "Have a lovely Christmas, Maya!"]
    assert fake.sent[0]["format"]["required"] == ["versions"]   # repeats and the one without her name dropped
    assert fake.sent[0]["options"]["temperature"] == 0.9


@pytest.mark.parametrize("raw,want", [
    ('{"versions": ["A, Maya", "B, Maya"]}', ["A, Maya", "B, Maya"]),
    ('["A, Maya", "B, Maya"]', ["A, Maya", "B, Maya"]),
    ("1. A, Maya\n2) B, Maya\n- C, Maya", ["A, Maya", "B, Maya", "C, Maya"]),   # not JSON after all
])
def test_versions_read_whatever_comes_back(env, raw, want):
    settings, conn, fake = env
    maya = _maya(conn)
    fake.reply = raw
    r = improve.suggest(conn, settings, "Hi Maya", maya, "versions", TODAY)
    assert [s["text"] for s in r["suggestions"]] == want


def test_shorter_and_warmer(env):
    settings, conn, fake = env
    maya = _maya(conn)
    long = "Hey Maya, I just wanted to say I hope you have a really wonderful Christmas this year!"
    fake.reply = "Merry Christmas, Maya!"
    assert improve.suggest(conn, settings, long, maya, "shorter", TODAY)["suggestions"][0]["text"] == \
        "Merry Christmas, Maya!"
    fake.reply = long + " And the year after, and the one after that, forever and ever, Maya."
    assert improve.suggest(conn, settings, long, maya, "shorter", TODAY)["suggestions"] == []   # not shorter
    fake.reply = "Merry Christmas, Maya! Thinking of you ❤️"
    assert improve.suggest(conn, settings, "Merry Christmas, Maya!", maya, "warmer", TODAY)["suggestions"]
    assert "warmer" in fake.prompt


@pytest.mark.parametrize("raw,want", [
    ('Here\'s your message: "Merry Christmas, Maya!"', "Merry Christmas, Maya!"),
    ("Sure! Here is a fixed version:\nMerry Christmas, Maya!", "Merry Christmas, Maya!"),
    ("“Merry Christmas, Maya!”", "Merry Christmas, Maya!"),
    ('"Maya said "hi" to me"', '"Maya said "hi" to me"'),        # quotes inside: left alone
    ("'cause it's Christmas, Maya'", "'cause it's Christmas, Maya'"),
    ("Message: Merry Christmas, Maya!", "Merry Christmas, Maya!"),
])
def test_tidy(raw, want):
    assert improve.tidy(raw) == want


@pytest.mark.parametrize("suggestion,mode,ok", [
    ("", "fix", False),
    ("hi maya", "fix", False),                                   # the same
    ("Hi Maya!", "fix", True),
    ("Hi there!", "warmer", False),                              # lost her name
    ("Hi Maya! " + "so much " * 30, "warmer", False),            # far too long
    ("Hi Maya, hope the year was kind to you and yours", "warmer", True),
    ("Hi Maya, hello", "shorter", False),                        # longer
])
def test_keep(suggestion, mode, ok):
    assert improve.keep("hi maya", suggestion, "Maya", mode) is ok


# ---------- personalize ----------

def test_personal_uses_what_carmen_knows_and_says_what_it_used(env):
    settings, conn, fake = env
    maya = _maya(conn)
    fake.reply = ["Merry Christmas to you, Sam and Ava, Maya!",
                  "Merry Christmas, Maya! How was the climbing trip?",
                  "Merry Christmas, Maya!"]
    r = improve.suggest(conn, settings, "Merry Christmas, Maya!", maya, "personal", TODAY)
    assert [s["used"] for s in r["suggestions"]] == [
        [{"key": "partner", "label": "partner Sam"}, {"key": "kids", "label": "kids' names"}],
        [{"key": "reminder", "label": "a reminder"}]]
    p = fake.prompt
    for told in ("Maya's husband is Sam (not you)", "Maya's kids: Ava", "You met Maya at UW, 7 years ago",
                 "About Maya: Ran her first marathon", "You wanted to: Ask how the climbing trip went",
                 "You had a call 3 days ago", "You and Maya were both at Book club dinner"):
        assert told in p
    for never in ("SECRET", "running vest", "DATED", "hospital", "+1001", "turn 30"):
        assert never not in p                     # no gift ideas, dated notes, number; age only on a birthday


def test_personal_on_a_birthday_says_the_age(env):
    settings, conn, fake = env
    maya = _maya(conn)
    fake.reply = ["Happy 30th, Maya!"]
    r = improve.suggest(conn, settings, "Happy birthday, Maya!", maya, "personal", TODAY, birthday=True,
                        on=date(2026, 12, 20))
    assert "they turn 30" in fake.prompt and r["suggestions"][0]["used"] == [{"key": "age", "label": "turning 30"}]


def test_private_keeps_the_about_line_reminders_and_catch_ups_out(env):
    settings, conn, fake = env
    maya = _maya(conn)
    manage.edit_contact(conn, maya, llm_private=True)
    fake.reply = ["Merry Christmas, Maya and Sam!"]
    improve.suggest(conn, settings, "Merry Christmas, Maya!", maya, "personal", TODAY)
    assert "Maya's husband is Sam" in fake.prompt and "You met Maya at UW" in fake.prompt
    for never in ("marathon", "climbing", "call", "Book club"):
        assert never not in fake.prompt


def test_settings_basic_and_off(env):
    settings, conn, fake = env
    maya = _maya(conn)
    fake.reply = ["Merry Christmas, Maya and Sam!"]
    prefs.save(conn, {"personalize": "basic"})
    improve.suggest(conn, settings, "Merry Christmas, Maya!", maya, "personal", TODAY)
    assert "Maya's husband is Sam" in fake.prompt and "marathon" not in fake.prompt
    prefs.save(conn, {"personalize": "off"})
    with pytest.raises(UserError, match="Personalize is off in Settings"):
        improve.suggest(conn, settings, "Merry Christmas, Maya!", maya, "personal", TODAY)


def test_nothing_known_says_what_to_add(env):
    settings, conn, fake = env
    kofi = manage.add_contact(conn, "Kofi Mensah", "+1002")
    with pytest.raises(UserError, match="doesn't know enough about Kofi to personalize it yet"):
        improve.suggest(conn, settings, "Hi Kofi", kofi, "personal", TODAY)
    assert fake.sent == []
    group = manage.add_contact(conn, "Book club", "iMessage;+;chat1", kind="group")
    fake.reply = "Hi everyone!"
    assert improve.suggest(conn, settings, "hi everyone", group, "fix", TODAY)["suggestions"]
    assert "They are: a group chat." in fake.prompt


def test_old_events_reminders_and_touches_dont_count(env):
    _, conn, _ = env
    jo = manage.add_contact(conn, "Jo", "+1003")
    reminders.add(conn, jo, "Ask about the move", TODAY + timedelta(days=30), TODAY)   # not yet
    notes.add_touch(conn, jo, TODAY, "call", day=TODAY - timedelta(days=20))
    events.add(conn, "Old party", (TODAY - timedelta(days=90)).isoformat(), TODAY, people=[jo])
    assert [f["key"] for f in improve.facts_for(conn, jo, TODAY)] == []      # "x" has no words to look for


# ---------- refusals and errors ----------

def test_only_this_mac_and_never_a_cloud_model(env, monkeypatch):
    settings, conn, fake = env
    maya = _maya(conn)
    with pytest.raises(UserError, match="points away from this Mac.*Improve is off"):
        improve.suggest(conn, replace(settings, ollama_url="http://10.0.0.5:11434"), "hi Maya", maya, "fix", TODAY)
    with pytest.raises(UserError, match="cloud model.*Improve is off"):
        improve.suggest(conn, replace(settings, ollama_model="gpt-oss:120b-cloud"), "hi Maya", maya, "fix", TODAY)
    with pytest.raises(UserError, match="Improve needs Ollama on this Mac"):
        improve.suggest(conn, replace(settings, ollama_model=None), "hi Maya", maya, "fix", TODAY)
    monkeypatch.setenv("CRM_DEMO", "1")
    with pytest.raises(UserError, match="The demo has no Ollama"):
        improve.suggest(conn, settings, "hi Maya", maya, "fix", TODAY)
    assert fake.sent == []


@pytest.mark.parametrize("error,message", [
    (urllib.error.URLError("refused"), "Couldn't reach Ollama at http://127.0.0.1:11434: is it running"),
    (TimeoutError(), "took over 60s"),
    (urllib.error.HTTPError("u", 404, "nf", {}, None), "ollama pull llama3.2:3b"),
    (urllib.error.HTTPError("u", 500, "err", {}, None), "Ollama answered 500"),
])
def test_ollama_errors_say_what_to_do(env, error, message):
    settings, conn, fake = env
    maya = _maya(conn)
    fake.error = error
    with pytest.raises(UserError, match=message):
        improve.suggest(conn, settings, "hi Maya", maya, "fix", TODAY)


def test_bad_input(env):
    settings, conn, fake = env
    maya = _maya(conn)
    with pytest.raises(UserError, match="Mode must be one of"):
        improve.suggest(conn, settings, "hi", maya, "poem", TODAY)
    with pytest.raises(UserError, match="Write something first"):
        improve.suggest(conn, settings, "  ", maya, "fix", TODAY)
    with pytest.raises(UserError, match="over 1000 characters"):
        improve.suggest(conn, settings, "x" * 1001, maya, "fix", TODAY)
    with pytest.raises(UserError, match="No contact #999"):
        improve.suggest(conn, settings, "hi", 999, "fix", TODAY)
    assert fake.sent == []


# ---------- a message in the outbox, the API and the CLI ----------

def _message(conn, maya, body="happy bday maya"):
    return service.write_message(conn, maya, body, TODAY, TODAY)


def test_for_a_message_uses_its_text_and_occasion(env):
    settings, conn, fake = env
    maya = _maya(conn)
    service.plan_drafts(conn, settings, TODAY)
    bday = conn.execute("SELECT id FROM outbox WHERE contact_id = ?", (maya,)).fetchone()[0]
    fake.reply = ["Happy 30th, Maya!"]
    r = improve.for_message(conn, settings, bday, "personal", TODAY)
    assert "It's for: Birthday." in fake.prompt and "they turn 30" in fake.prompt
    assert r["suggestions"][0]["text"] == "Happy 30th, Maya!"
    body = conn.execute("SELECT body FROM outbox WHERE id = ?", (bday,)).fetchone()[0]
    assert "30th" not in body                      # nothing changed
    service.set_status(conn, bday, "skipped")
    with pytest.raises(UserError, match="is skipped: only unsent messages"):
        improve.for_message(conn, settings, bday, "fix", TODAY)
    with pytest.raises(UserError, match="No message #999"):
        improve.for_message(conn, settings, 999, "fix", TODAY)


def test_api(env):
    settings, conn, fake = env
    maya = _maya(conn)
    mid = _message(conn, maya)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.post(f"/outbox/{mid}/improve", json={"mode": "fix"}).status_code == 401
    fake.reply = "Happy bday, Maya!"
    r = client.post(f"/outbox/{mid}/improve", json={"mode": "fix"}, headers=H)
    assert r.status_code == 200 and r.json()["suggestions"][0]["text"] == "Happy bday, Maya!"
    assert client.post(f"/outbox/{mid}/improve", json={"mode": "poem"}, headers=H).status_code == 422
    r = client.post("/improve", json={"mode": "fix", "text": "hi maya", "contact_id": maya}, headers=H)
    assert r.json()["suggestions"][0]["text"] == "Happy bday, Maya!"
    fake.error = urllib.error.URLError("down")
    r = client.post("/improve", json={"mode": "fix", "text": "hi maya", "contact_id": maya}, headers=H)
    assert r.status_code == 400 and "Couldn't reach Ollama" in r.json()["detail"]
    r = client.patch(f"/contacts/{maya}", json={"llm_private": True}, headers=H)
    assert r.json()["llm_private"] == 1


def test_cli(env, capsys):
    settings, conn, fake = env
    maya = _maya(conn)
    mid = _message(conn, maya)
    fake.reply = "Happy bday, Maya!"
    assert cli.main(["improve", str(mid)]) == 0
    assert capsys.readouterr().out == f'1. Happy bday, Maya!\nUse one: crm edit {mid} "..."\n'
    fake.reply = ["Happy bday to you and Sam, Maya!", "Happy bday, Maya!"]
    cli.main(["improve", str(mid), "--mode", "personal"])
    out = capsys.readouterr().out
    assert "1. Happy bday to you and Sam, Maya!  (used: partner Sam)\n2. Happy bday, Maya!\n" in out
    fake.reply = "happy bday maya"
    cli.main(["improve", str(mid)])
    assert capsys.readouterr().out == f"#{mid}: nothing to fix (llama3.2:3b)\n"
    assert cli.main(["contact", "edit", str(maya), "--private"]) == 0
    assert manage.get_contact(conn, maya)["llm_private"] == 1


# ---------- rewording default drafts: now a setting, off by default ----------

def test_rewording_drafts_is_off_until_you_turn_it_on_and_private_keeps_notes_out(env):
    settings, conn, fake = env
    maya = manage.add_contact(conn, "Maya Chen", "+1001", notes="Ran her first marathon")
    manage.add_occasion(conn, maya, "birthday", "12-20")
    service.plan_drafts(conn, settings, TODAY)
    assert fake.sent == []                         # off: drafts are the template
    conn.execute("DELETE FROM outbox")
    prefs.save(conn, {"reword_drafts": "on"})
    fake.reply = "Happy birthday, Maya!! 🎉"
    service.plan_drafts(conn, settings, TODAY)
    assert "marathon" in fake.prompt
    conn.execute("DELETE FROM outbox")
    manage.edit_contact(conn, maya, llm_private=True)
    service.plan_drafts(conn, settings, TODAY)
    assert "marathon" not in fake.prompt and "My notes about them: none" in fake.prompt


# ---------- match my style ----------

def _sent(conn, contact, body, days_ago=5, source="personal"):
    i = service.write_message(conn, contact, body, TODAY, TODAY)
    conn.execute("UPDATE outbox SET status = 'sent', source = ?, send_on = ? WHERE id = ?",
                 (source, (TODAY - timedelta(days=days_ago)).isoformat(), i))
    conn.commit()


def test_style_examples_are_your_own_sent_messages_with_names_masked(env):
    settings, conn, fake = env
    _maya(conn)
    tomi = manage.add_contact(conn, "Tomi Ade", "+1002")
    hope = manage.add_contact(conn, "Hope Lee", "+1003")
    priv = manage.add_contact(conn, "Kai Private", "+1004")
    manage.edit_contact(conn, priv, llm_private=True)
    _sent(conn, tomi, "yo tomi!! congrats on the job, so proud of u Tomi Ade 🎉", days_ago=3)
    _sent(conn, tomi, "hope Maya and Sam had fun lol", days_ago=4)  # Maya (contact), Sam (family): masked
    _sent(conn, hope, "happy bday hope!! see u fri", days_ago=6)                 # to Hope: any case
    _sent(conn, tomi, "Happy birthday, Tomi! Wishing you a great year.", days_ago=2, source="default")
    _sent(conn, priv, "kai's secret plans are on", days_ago=2)                   # private: never
    _sent(conn, tomi, "way back when", days_ago=800)                             # over two years
    _sent(conn, tomi, "ok", days_ago=1)                                          # too short
    _sent(conn, tomi, "YO [name]!! congrats on the job, so proud of u [name] 🎉", days_ago=9)   # same as one
    service.write_message(conn, tomi, "an unsent draft to tomi", TODAY, TODAY)

    assert improve.style_examples(conn, TODAY) == []                             # off until Settings says
    prefs.save(conn, {"match_style": "on"})
    assert improve.style_examples(conn, TODAY) == [
        "yo [name]!! congrats on the job, so proud of u [name] 🎉",
        "hope [name] and [name] had fun lol",                                    # "hope" the word stays
        "happy bday [name]!! see u fri",
    ]
    assert len(improve.style_examples(conn, TODAY, limit=1)) == 1


def test_style_is_shown_for_rewording_never_for_fix_and_copies_are_dropped(env):
    settings, conn, fake = env
    maya = _maya(conn)
    tomi = manage.add_contact(conn, "Tomi Ade", "+1002")
    _sent(conn, tomi, "omg congrats!!! drinks at Rocco's friday, my treat 🍻")
    prefs.save(conn, {"match_style": "on"})
    fake.reply = ["merry xmas maya!! 🎄", "merry xmas maya!! drinks at Rocco's?", "merry xmas [name]!!",
                  "merry xmas maya!! hugs to Sam"]
    r = improve.suggest(conn, settings, "Merry Christmas, Maya!", maya, "versions", TODAY, occasion="Christmas")
    assert "Messages I've sent before" in fake.prompt and "- omg congrats!!! drinks at Rocco's friday" in fake.prompt
    assert "Tomi" not in fake.prompt
    # Rocco's and the [name] mask came from an example: dropped. Sam isn't in an example: kept.
    assert [s["text"] for s in r["suggestions"]] == ["merry xmas maya!! 🎄", "merry xmas maya!! hugs to Sam"]
    assert r["style"] == 1
    fake.reply = "Merry Christmas, Maya!!"
    r = improve.suggest(conn, settings, "Merry Christmas, Maya", maya, "fix", TODAY)
    assert "sent before" not in fake.prompt and r["style"] == 0
    fake.reply = ["Merry Christmas, Maya! Hugs to Sam and Ava from Rocco's"]
    r = improve.suggest(conn, settings, "Merry Christmas, Maya!", maya, "personal", TODAY)
    assert r["suggestions"] == []                                                # Rocco's again


def test_style_on_the_cli_and_api(env, capsys):
    settings, conn, fake = env
    maya = _maya(conn)
    _sent(conn, maya, "omg see u soon!! 💛")
    i = service.write_message(conn, maya, "Merry Christmas, Maya!", TODAY + timedelta(days=6), TODAY)
    prefs.save(conn, {"match_style": "on"})
    fake.reply = ["merry xmas maya!! 💛"]
    cli.main(["improve", str(i), "--mode", "versions"])
    assert "(matching your style from 1 of your sent messages)" in capsys.readouterr().out
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    r = client.post(f"/outbox/{i}/improve", json={"mode": "warmer"}, headers=H)
    assert r.status_code == 200 and r.json()["style"] == 1
    assert client.get("/preferences", headers=H).json()["values"]["match_style"] == "on"
