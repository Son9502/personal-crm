"""Database access. Encrypted with SQLCipher; the key lives in the macOS Keychain."""

from __future__ import annotations

import os
import secrets
import sqlite3
from importlib import resources

from .config import Settings

KEYRING_SERVICE = "personal-crm"
KEYRING_USER = "db-key"


def _get_or_create_key() -> str:
    """32-byte random key, generated once and stored in the Keychain (never on disk)."""
    import keyring

    key = keyring.get_password(KEYRING_SERVICE, KEYRING_USER)
    if key is None:
        key = secrets.token_hex(32)
        keyring.set_password(KEYRING_SERVICE, KEYRING_USER, key)
    return key


def connect(settings: Settings):
    is_new = not settings.db_path.exists()

    if settings.insecure_dev:
        conn = sqlite3.connect(settings.db_path)
        conn.row_factory = sqlite3.Row
    else:
        try:
            from sqlcipher3 import dbapi2 as sqlcipher
        except ImportError as exc:
            raise SystemExit(
                "sqlcipher3 is not installed. See README > Setup, "
                "or set CRM_INSECURE_DEV=1 to experiment with an unencrypted dev DB."
            ) from exc
        conn = sqlcipher.connect(str(settings.db_path))
        conn.row_factory = sqlcipher.Row
        # Raw hex key: skips SQLCipher's passphrase KDF since the key is already random.
        conn.execute(f"PRAGMA key = \"x'{_get_or_create_key()}'\"")
        # Fails loudly here if the key is wrong, instead of on the first real query.
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()

    conn.execute("PRAGMA foreign_keys = ON")
    if is_new:
        os.chmod(settings.db_path, 0o600)
    return conn


def init_schema(conn) -> None:
    sql = resources.files("crm").joinpath("schema.sql").read_text()
    conn.executescript(sql)
    conn.commit()
