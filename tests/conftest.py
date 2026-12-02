"""Shared test setup."""

import pytest


@pytest.fixture(autouse=True)
def _never_read_the_real_messages_database(tmp_path, monkeypatch):
    """Tests never touch this Mac's real Messages history. Tests that need one build a
    fake chat.db and point CRM_CHAT_DB (or settings.chat_db) at it themselves."""
    monkeypatch.setenv("CRM_CHAT_DB", str(tmp_path / "no-messages-here" / "chat.db"))
    # Nor this Mac's real WhatsApp history: tests that need one build a fake ChatStorage.sqlite.
    monkeypatch.setenv("CRM_WHATSAPP_DIRS", str(tmp_path / "no-whatsapp-here"))
