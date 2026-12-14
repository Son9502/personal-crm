"""Shared test setup."""

import pytest


@pytest.fixture(autouse=True)
def _never_read_the_real_messages_database(tmp_path, monkeypatch):
    """Tests never touch this Mac's real Messages history. Tests that need one build a
    fake chat.db and point CRM_CHAT_DB (or settings.chat_db) at it themselves."""
    monkeypatch.setenv("CRM_CHAT_DB", str(tmp_path / "no-messages-here" / "chat.db"))
    # Nor this Mac's real WhatsApp history: tests that need one build a fake ChatStorage.sqlite.
    monkeypatch.setenv("CRM_WHATSAPP_DIRS", str(tmp_path / "no-whatsapp-here"))
    # Nor its real call history: tests that need one build a fake CallHistory.storedata.
    monkeypatch.setenv("CRM_CALL_DB", str(tmp_path / "no-calls-here" / "CallHistory.storedata"))
    # Nor the real Contacts app: reading it goes through maccontacts._run, blocked here.
    # Tests that need it replace _run with a fake (or pass a runner).
    from crm import maccontacts

    def _blocked(*args, **kwargs):
        raise RuntimeError("tests must never read the real Contacts app")
    monkeypatch.setattr(maccontacts, "_run", _blocked)
    # Nor the real Calendar app (maccalendar._run, the same way).
    from crm import maccalendar

    def _no_calendar(*args, **kwargs):
        raise RuntimeError("tests must never read the real Calendar app")
    monkeypatch.setattr(maccalendar, "_run", _no_calendar)
    # Nor open a real browser (crm open): tests that need it replace cli._browse.
    from crm import cli

    def _no_browser(url):
        raise RuntimeError("tests must never open a browser")
    monkeypatch.setattr(cli, "_browse", _no_browser)
