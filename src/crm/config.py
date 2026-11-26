"""Settings, read from environment variables (and a local .env if python-dotenv is installed)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:  # optional convenience for local dev
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


def _flag(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    home: Path
    db_path: Path
    dry_run: bool          # default ON: prints instead of sending until you turn it off
    insecure_dev: bool     # plain SQLite (no encryption) for local experiments only
    my_handle: str | None  # your own phone/email, for daily digest texts to yourself
    ollama_model: str | None
    ollama_url: str
    api_token: str | None
    chat_db: Path


def load() -> Settings:
    home = Path(os.environ.get("CRM_HOME", Path.home() / ".personal-crm")).expanduser()
    home.mkdir(parents=True, exist_ok=True)
    os.chmod(home, 0o700)
    insecure = _flag("CRM_INSECURE_DEV", False)
    return Settings(
        home=home,
        db_path=home / ("crm-dev.db" if insecure else "crm.db"),
        dry_run=_flag("CRM_DRY_RUN", True),
        insecure_dev=insecure,
        my_handle=os.environ.get("CRM_MY_HANDLE") or None,
        ollama_model=os.environ.get("CRM_OLLAMA_MODEL") or None,
        ollama_url=os.environ.get("CRM_OLLAMA_URL", "http://127.0.0.1:11434"),
        api_token=os.environ.get("CRM_API_TOKEN") or None,
        chat_db=Path(
            os.environ.get("CRM_CHAT_DB", Path.home() / "Library/Messages/chat.db")
        ).expanduser(),
    )
