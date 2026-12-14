"""Database access. Encrypted with SQLCipher; the key lives in the macOS Keychain."""

from __future__ import annotations

import os
import re
import secrets
import shutil
import sqlite3
from importlib import resources
from pathlib import Path

from .config import Settings

KEYRING_SERVICE = "personal-crm"
KEYRING_USER = "db-key"
KEYRING_API_TOKEN = "api-token"


def get_or_create_secret(name: str) -> str:
    """32 random bytes (hex), generated once and stored in the Keychain (never on disk)."""
    import keyring

    value = keyring.get_password(KEYRING_SERVICE, name)
    if value is None:
        value = secrets.token_hex(32)
        keyring.set_password(KEYRING_SERVICE, name, value)
    return value


def _get_or_create_key() -> str:
    return get_or_create_secret(KEYRING_USER)


def connect(settings: Settings, *, migrate_schema: bool = True):
    """Open the database and bring its schema up to date (see `migrate`).

    check_same_thread=False: the API opens a connection in one worker thread and may use
    it in another within the same request. Connections are never shared between requests.
    """
    is_new = not settings.db_path.exists()

    if settings.insecure_dev:
        conn = sqlite3.connect(settings.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
    else:
        try:
            from sqlcipher3 import dbapi2 as sqlcipher
        except ImportError as exc:
            raise SystemExit(
                "sqlcipher3 is not installed. See README > Setup, "
                "or set CRM_INSECURE_DEV=1 to experiment with an unencrypted dev DB."
            ) from exc
        conn = sqlcipher.connect(str(settings.db_path), check_same_thread=False)
        conn.row_factory = sqlcipher.Row
        # Raw hex key: skips SQLCipher's passphrase KDF since the key is already random.
        conn.execute(f"PRAGMA key = \"x'{_get_or_create_key()}'\"")
        # Fails loudly here if the key is wrong, instead of on the first real query.
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()

    conn.execute("PRAGMA foreign_keys = ON")
    if is_new:
        os.chmod(settings.db_path, 0o600)
    if migrate_schema:
        migrate(conn, backup_path=None if is_new else settings.db_path)
        if settings.my_handle:
            from .manage import claim_me
            claim_me(conn, settings.my_handle)
    return conn


# ---------- migrations ----------
#
# Each file in crm/migrations/ is named NNNN_description.sql and numbered from 0001 with
# no gaps. The database's `PRAGMA user_version` records the last one applied. Pending
# migrations run in order, each in its own transaction together with the version bump,
# so a failing migration leaves the database exactly as it was.
# Rules for migration files: never edit one that has shipped (add a new one instead),
# and don't put BEGIN/COMMIT in them.

_MIGRATION_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


def migrations() -> list[tuple[int, str, str]]:
    """All migrations as (version, filename, sql), sorted and checked for gaps."""
    found = []
    for entry in resources.files("crm").joinpath("migrations").iterdir():
        match = _MIGRATION_NAME.match(entry.name)
        if match:
            found.append((int(match.group(1)), entry.name, entry.read_text()))
    found.sort()
    versions = [v for v, _, _ in found]
    if versions != list(range(1, len(found) + 1)):
        raise RuntimeError(f"Migrations must be numbered 0001, 0002, ... with no gaps: {versions}")
    return found


def schema_version(conn) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def migrate(conn, backup_path: Path | None = None) -> list[str]:
    """Apply pending migrations. Returns the filenames applied.

    If `backup_path` is given and there is something to apply, that file is copied to
    `<name>.backup-v<current version>` first (still encrypted, still owner-only).
    """
    current = schema_version(conn)
    available = migrations()
    latest = available[-1][0] if available else 0
    if current > latest:
        raise SystemExit(
            f"Database schema is v{current} but this code only knows up to v{latest}. "
            "Update Carmen (personal-crm) before using this database."
        )
    pending = [m for m in available if m[0] > current]
    if not pending:
        return []

    if backup_path is not None and backup_path.exists():
        conn.commit()
        backup = backup_path.with_name(f"{backup_path.name}.backup-v{current}")
        shutil.copy2(backup_path, backup)
        os.chmod(backup, 0o600)

    applied = []
    for version, name, sql in pending:
        try:
            conn.executescript(f"BEGIN;\n{sql}\n;PRAGMA user_version = {version};\nCOMMIT;")
        except Exception as exc:
            conn.rollback()
            raise RuntimeError(f"Migration {name} failed and was rolled back: {exc}") from exc
        applied.append(name)
    return applied
