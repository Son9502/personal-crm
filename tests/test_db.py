"""Schema migrations, on unencrypted temp databases."""

import sqlite3
import stat

import pytest

from crm import config, db


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    return config.load()


def _tables(conn):
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def test_new_database_gets_latest_schema(settings):
    conn = db.connect(settings)
    assert db.schema_version(conn) == len(db.migrations())
    assert {"contacts", "occasions", "outbox", "contact_stats"} <= _tables(conn)
    # a brand-new database has nothing to back up
    assert not list(settings.home.glob("*.backup-v*"))


def test_connecting_again_applies_nothing(settings):
    db.connect(settings).close()
    conn = db.connect(settings)
    assert db.migrate(conn, settings.db_path) == []


def test_pre_migration_database_is_adopted_and_backed_up(settings):
    # A database made by the old `crm init` (schema.sql, user_version 0) with real data
    legacy = sqlite3.connect(settings.db_path)
    legacy.executescript(db.migrations()[0][2])
    legacy.execute("INSERT INTO contacts (name, handle) VALUES ('Alex Kim', '+12065550101')")
    legacy.commit()
    legacy.close()

    conn = db.connect(settings)
    assert db.schema_version(conn) == len(db.migrations())
    assert conn.execute("SELECT name FROM contacts").fetchone()[0] == "Alex Kim"

    backup = settings.db_path.with_name(settings.db_path.name + ".backup-v0")
    assert backup.exists()
    assert stat.S_IMODE(backup.stat().st_mode) == 0o600


def test_failed_migration_rolls_back(settings, monkeypatch):
    conn = db.connect(settings)
    good = db.migrations()
    bad = (len(good) + 1, "9999_bad.sql", "CREATE TABLE half_done (a);\nINSERT INTO missing VALUES (1);")
    monkeypatch.setattr(db, "migrations", lambda: [*good, bad])

    with pytest.raises(RuntimeError, match="rolled back"):
        db.migrate(conn)
    assert db.schema_version(conn) == len(good)
    assert "half_done" not in _tables(conn)


def test_database_newer_than_code_is_refused(settings):
    conn = db.connect(settings)
    conn.execute("PRAGMA user_version = 999")
    with pytest.raises(SystemExit, match="v999"):
        db.migrate(conn)


def test_migration_numbering_has_no_gaps():
    versions = [v for v, _, _ in db.migrations()]
    assert versions == list(range(1, len(versions) + 1))


def test_encrypted_database(tmp_path, monkeypatch):
    sqlcipher = pytest.importorskip("sqlcipher3.dbapi2")
    monkeypatch.setenv("CRM_HOME", str(tmp_path))
    monkeypatch.setenv("CRM_INSECURE_DEV", "0")
    # A throwaway key, so the test never reads or writes the real Keychain item
    monkeypatch.setattr(db, "_get_or_create_key", lambda: "ab" * 32)
    settings = config.load()

    conn = db.connect(settings)
    assert db.schema_version(conn) == len(db.migrations())
    conn.execute("INSERT INTO contacts (name, handle) VALUES ('Alex Kim', '+12065550101')")
    conn.commit()
    conn.close()

    raw = settings.db_path.read_bytes()
    assert b"SQLite format 3" not in raw and b"Alex Kim" not in raw

    # The wrong key is refused when connecting, not on some later query
    monkeypatch.setattr(db, "_get_or_create_key", lambda: "cd" * 32)
    with pytest.raises(sqlcipher.DatabaseError):
        db.connect(settings)
