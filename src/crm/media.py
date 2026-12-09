"""Photos on messages, kept encrypted.

Photos live in their own database, media.db next to crm.db, encrypted with the same
Keychain key (SQLCipher), so they're never on disk in the clear and don't bloat crm.db's
backups. A message points at its photo with outbox.photo_id.

Sending (service._send_one): Messages only sends a file it can read, which on current
macOS means somewhere like ~/Pictures. A file anywhere else "sends" without an error but
never goes (found by testing on macOS 26). So the photo is written to ~/Pictures/Carmen
just for the send, under a unique name, and deleted once Messages has its own copy.
AppleScript's answer can't be trusted for files either, so whether it went is read from
Messages' database (chatdb.photo_outcome) by that name.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import shutil
import sqlite3
import subprocess
import time
from datetime import timedelta
from pathlib import Path

from .config import Settings
from .errors import UserError

MAX_BYTES = 20 * 1024 * 1024        # iMessage takes more, but a greeting photo needn't
SMS_MAX_BYTES = 900 * 1024          # carriers cap picture messages around 1 MB
TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/gif": "gif", "image/heic": "heic"}
STAGE_KEEP = timedelta(days=1)      # a staged copy whose send was never confirmed

_SCHEMA = """CREATE TABLE IF NOT EXISTS photos (
    id         INTEGER PRIMARY KEY,
    mime       TEXT NOT NULL,
    name       TEXT,
    bytes      INTEGER NOT NULL,
    sha256     TEXT NOT NULL,
    data       BLOB NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
)"""


def sniff(data: bytes) -> str | None:
    """The image type from the file's first bytes (not its name), or None."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[4:8] == b"ftyp" and data[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"heim", b"heis"):
        return "image/heic"
    return None


def connect(settings: Settings):
    """media.db, encrypted with crm.db's key (plain SQLite in insecure dev mode, like crm.db)."""
    path = settings.home / ("media-dev.db" if settings.insecure_dev else "media.db")
    is_new = not path.exists()
    if settings.insecure_dev:
        conn = sqlite3.connect(path, check_same_thread=False)
    else:
        from sqlcipher3 import dbapi2 as sqlcipher

        from .db import _get_or_create_key
        conn = sqlcipher.connect(str(path), check_same_thread=False)
        conn.execute(f"PRAGMA key = \"x'{_get_or_create_key()}'\"")
    conn.execute(_SCHEMA)
    conn.commit()
    if is_new:
        os.chmod(path, 0o600)
    return conn


def check(data: bytes) -> str:
    """The photo's type, or a UserError saying why it can't be used."""
    if not data:
        raise UserError("The photo is empty")
    if len(data) > MAX_BYTES:
        raise UserError(f"The photo is {len(data) / 1e6:.0f} MB: the most is {MAX_BYTES // 2**20} MB")
    mime = sniff(data)
    if mime is None:
        raise UserError("That isn't a photo Carmen can send: use JPEG, PNG, GIF or HEIC")
    return mime


def add(settings: Settings, data: bytes, name: str | None = None) -> int:
    mime = check(data)
    m = connect(settings)
    try:
        cur = m.execute("INSERT INTO photos (mime, name, bytes, sha256, data) VALUES (?, ?, ?, ?, ?)",
                        (mime, Path(name).name if name else None, len(data),
                         hashlib.sha256(data).hexdigest(), data))
        m.commit()
        return cur.lastrowid
    finally:
        m.close()


def get(settings: Settings, photo_id: int) -> tuple[str, bytes] | None:
    """(mime, data), or None if it's gone."""
    m = connect(settings)
    try:
        row = m.execute("SELECT mime, data FROM photos WHERE id = ?", (photo_id,)).fetchone()
        return (row[0], bytes(row[1])) if row else None
    finally:
        m.close()


def info(settings: Settings, photo_id: int) -> dict | None:
    m = connect(settings)
    try:
        row = m.execute("SELECT mime, name, bytes FROM photos WHERE id = ?", (photo_id,)).fetchone()
        return {"mime": row[0], "name": row[1], "bytes": row[2]} if row else None
    finally:
        m.close()


def remove(settings: Settings, photo_id: int) -> None:
    m = connect(settings)
    try:
        m.execute("DELETE FROM photos WHERE id = ?", (photo_id,))
        m.commit()
    finally:
        m.close()


def prune(settings: Settings, conn) -> int:
    """Delete photos no message points at any more (a deleted contact or message), and
    staged copies whose send was never confirmed after a day. Returns photos deleted."""
    used = {r[0] for r in conn.execute("SELECT photo_id FROM outbox WHERE photo_id IS NOT NULL")}
    m = connect(settings)
    try:
        stale = [r[0] for r in m.execute("SELECT id FROM photos") if r[0] not in used]
        m.executemany("DELETE FROM photos WHERE id = ?", [(i,) for i in stale])
        m.commit()
        if stale:
            m.execute("VACUUM")
    finally:
        m.close()
    folder = stage_dir()
    if folder.is_dir():
        cutoff = time.time() - STAGE_KEEP.total_seconds()
        for f in folder.glob("carmen-*"):
            if f.stat().st_mtime < cutoff:
                f.unlink(missing_ok=True)
    return len(stale)


# ---------- staging for a send ----------

def stage_dir() -> Path:
    """Where a photo is put for Messages to read it (CRM_PHOTO_STAGING for tests)."""
    return Path(os.environ.get("CRM_PHOTO_STAGING", Path.home() / "Pictures" / "Carmen")).expanduser()


def stage(settings: Settings, photo_id: int, outbox_id: int, *, sms: bool = False) -> Path:
    """Write the photo where Messages can read it, under a name that's unique to this
    attempt (it's how the send is found in Messages' database). For SMS, a big photo is
    shrunk to a JPEG first (sips, built into macOS), since carriers cap picture messages."""
    got = get(settings, photo_id)
    if got is None:
        raise UserError("The photo is missing")
    mime, data = got
    folder = stage_dir()
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    stem = f"carmen-{outbox_id}-{secrets.token_hex(3)}"
    path = folder / f"{stem}.{TYPES[mime]}"
    path.write_bytes(data)
    os.chmod(path, 0o600)
    if sms and len(data) > SMS_MAX_BYTES and shutil.which("sips"):
        path = _shrink(path, folder / f"{stem}.jpg")
    return path


def _shrink(src: Path, out: Path) -> Path:
    for side, quality in ((1600, 70), (1200, 60), (900, 50)):
        tmp = out.with_suffix(".tmp.jpg")
        subprocess.run(["sips", "-Z", str(side), "-s", "format", "jpeg", "-s", "formatOptions",
                        str(quality), str(src), "--out", str(tmp)], capture_output=True, timeout=60,
                       check=False)
        if tmp.exists() and tmp.stat().st_size <= SMS_MAX_BYTES:
            if src != out:
                src.unlink(missing_ok=True)
            tmp.replace(out)
            os.chmod(out, 0o600)
            return out
        tmp.unlink(missing_ok=True)
    return src            # couldn't get it small enough: send it as it is, the carrier may shrink it


def unstage(path: Path | str | None) -> None:
    if path:
        Path(path).unlink(missing_ok=True)
