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


def _int(name: str, default: int) -> int:
    value = os.environ.get(name, "").strip()
    if not value:
        return default
    try:
        number = int(value)
    except ValueError:
        raise SystemExit(f"{name} must be a whole number, got {value!r}") from None
    if number < 0:
        raise SystemExit(f"{name} can't be negative")
    return number


@dataclass(frozen=True)
class Settings:
    home: Path
    db_path: Path
    dry_run: bool          # default ON: prints instead of sending until you turn it off
    paused: bool           # kill switch: plan drafts as usual but send nothing
    max_sends: int         # cap on messages sent per run; the rest wait for the next run
    insecure_dev: bool     # plain SQLite (no encryption) for local experiments only
    my_handle: str | None  # your own phone/email, for daily digest texts to yourself
    ollama_model: str | None
    ollama_url: str
    api_token: str | None
    chat_db: Path
    ollama_allow_remote: bool = False  # CRM_OLLAMA_ALLOW_REMOTE=1: let rewording leave this Mac
    ollama_ask_model: str | None = None   # CRM_OLLAMA_ASK_MODEL: for Ask (needs tools); else ollama_model
    whatsapp_dirs: tuple[Path, ...] = ()  # WhatsApp desktop data folders to count; () = off
    call_db: Path | None = None           # macOS call history to count; None = off


def load() -> Settings:
    home = Path(os.environ.get("CRM_HOME", Path.home() / ".personal-crm")).expanduser()
    home.mkdir(parents=True, exist_ok=True)
    os.chmod(home, 0o700)
    insecure = _flag("CRM_INSECURE_DEV", False)
    return Settings(
        home=home,
        db_path=home / ("crm-dev.db" if insecure else "crm.db"),
        dry_run=_flag("CRM_DRY_RUN", True),
        paused=_flag("CRM_PAUSE", False),
        max_sends=_int("CRM_MAX_SENDS", 25),
        insecure_dev=insecure,
        my_handle=os.environ.get("CRM_MY_HANDLE") or None,
        ollama_model=os.environ.get("CRM_OLLAMA_MODEL") or None,
        ollama_url=os.environ.get("CRM_OLLAMA_URL", "http://127.0.0.1:11434"),
        ollama_allow_remote=_flag("CRM_OLLAMA_ALLOW_REMOTE", False),
        ollama_ask_model=os.environ.get("CRM_OLLAMA_ASK_MODEL") or None,
        api_token=os.environ.get("CRM_API_TOKEN") or None,
        chat_db=Path(
            os.environ.get("CRM_CHAT_DB", Path.home() / "Library/Messages/chat.db")
        ).expanduser(),
        whatsapp_dirs=_whatsapp_dirs(),
        call_db=_call_db(),
    )


CALL_DB = "~/Library/Application Support/CallHistoryDB/CallHistory.storedata"


def _call_db() -> Path | None:
    """CRM_CALLS=0 turns call counting off; CRM_CALL_DB points it at another file."""
    if not _flag("CRM_CALLS", True):
        return None
    return Path(os.environ.get("CRM_CALL_DB") or CALL_DB).expanduser()


# WhatsApp and WhatsApp Business keep their chats here (the Mac App Store apps).
WHATSAPP_DIRS = (
    "~/Library/Group Containers/group.net.whatsapp.WhatsApp.shared",
    "~/Library/Group Containers/group.net.whatsapp.WhatsAppSMB.shared",
)


def _whatsapp_dirs() -> tuple[Path, ...]:
    """CRM_WHATSAPP=0 turns WhatsApp counting off; CRM_WHATSAPP_DIRS (separated by :)
    points it elsewhere."""
    if not _flag("CRM_WHATSAPP", True):
        return ()
    custom = os.environ.get("CRM_WHATSAPP_DIRS")
    dirs = custom.split(os.pathsep) if custom else WHATSAPP_DIRS
    return tuple(Path(d).expanduser() for d in dirs if d.strip())
