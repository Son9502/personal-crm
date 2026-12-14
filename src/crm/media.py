"""Attachments on messages (a photo, video, audio file or PDF), kept encrypted.

They live in their own database, media.db next to crm.db, encrypted with the same
Keychain key (SQLCipher), so they're never on disk in the clear and don't bloat crm.db's
backups. A message points at its attachment with outbox.photo_id (named when only photos
existed) and says which kind it is in outbox.attachment_kind.

Sending (service._send_one): Messages only sends a file it can read, which on current
macOS means somewhere like ~/Pictures. A file anywhere else "sends" without an error but
never goes (found by testing on macOS 26; PDFs and audio from ~/Pictures go too). So the
file is written to ~/Pictures/Carmen just for the send, under a unique name, and deleted
once Messages has its own copy. AppleScript's answer can't be trusted for files either,
so whether it went is read from Messages' database (chatdb.photo_outcome) by that name.
A voice recording goes as an audio file (Messages can't be made to send a voice note).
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

MB = 1024 * 1024
# mime -> (kind, file extension). Known by the file's bytes, never its name.
TYPES = {
    "image/jpeg": ("photo", "jpg"), "image/png": ("photo", "png"), "image/gif": ("photo", "gif"),
    "image/heic": ("photo", "heic"),
    "video/mp4": ("video", "mp4"), "video/quicktime": ("video", "mov"), "video/x-m4v": ("video", "m4v"),
    "audio/mp4": ("audio", "m4a"), "audio/mpeg": ("audio", "mp3"), "audio/wav": ("audio", "wav"),
    "audio/aac": ("audio", "aac"), "audio/x-caf": ("audio", "caf"), "audio/amr": ("audio", "amr"),
    "application/pdf": ("pdf", "pdf"),
}
KINDS = ("photo", "video", "audio", "pdf")
WORDS = {"photo": "photo", "video": "video", "audio": "audio file", "pdf": "PDF"}
# iMessage takes up to about 100 MB; a greeting doesn't need more than this.
MAX_BYTES = {"photo": 20 * MB, "video": 100 * MB, "audio": 25 * MB, "pdf": 25 * MB}
LARGEST = max(MAX_BYTES.values())
SMS_MAX_BYTES = 900 * 1024          # carriers cap picture messages (MMS) around 1 MB
FORMATS = "a photo (JPEG, PNG, GIF, HEIC), video (MP4, MOV), audio (M4A, MP3, WAV, AAC) or PDF"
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


_HEIC = (b"heic", b"heix", b"mif1", b"msf1", b"heim", b"heis")
_M4A = (b"M4A ", b"M4B ")
_M4V = (b"M4V ", b"M4VH", b"M4VP")


def sniff(data: bytes) -> str | None:
    """The file's type from its first bytes (not its name), or None if Carmen can't send it."""
    head, box = data[:12], data[4:8]
    if head[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if box == b"ftyp":
        brand = data[8:12]
        if brand in _HEIC:
            return "image/heic"
        if brand in _M4A:
            return "audio/mp4"
        if brand in _M4V:
            return "video/x-m4v"
        return "video/quicktime" if brand == b"qt  " else "video/mp4"
    if box in (b"moov", b"mdat", b"wide", b"free", b"skip"):    # older QuickTime movies
        return "video/quicktime"
    if head[:5] == b"%PDF-":
        return "application/pdf"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "audio/wav"
    if head[:4] == b"caff":
        return "audio/x-caf"
    if head[:5] == b"#!AMR":
        return "audio/amr"
    if head[:3] == b"ID3":
        return "audio/mpeg"
    if len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0:
        return "audio/aac" if head[1] & 0x06 == 0 else "audio/mpeg"    # ADTS AAC, else an MP3 frame
    return None


def kind_of(mime: str) -> str:
    return TYPES[mime][0]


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
    """The file's type, or a UserError saying why it can't be used."""
    if not data:
        raise UserError("The file is empty")
    mime = sniff(data)
    if mime is None:
        raise UserError(f"That isn't a file Carmen can send: use {FORMATS}")
    kind = kind_of(mime)
    if len(data) > MAX_BYTES[kind]:
        raise UserError(f"The {WORDS[kind]} is {len(data) / 1e6:.0f} MB: the most is "
                        f"{MAX_BYTES[kind] // MB} MB")
    return mime


def sms_problem(kind: str, size: int) -> str | None:
    """Why this can't go by SMS, or None. Big photos are shrunk; other files can't be."""
    if kind == "pdf":
        return "A PDF can't go by SMS: picture messages don't carry them reliably"
    if kind != "photo" and size > SMS_MAX_BYTES:
        return (f"The {WORDS[kind]} is too big for SMS ({size / 1e6:.1f} MB): carriers cap "
                "picture messages around 1 MB")
    return None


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
        return {"kind": kind_of(row[0]), "mime": row[0], "name": row[1], "bytes": row[2]} if row else None
    finally:
        m.close()


def names(settings: Settings, ids) -> dict[int, str | None]:
    """The file names of these attachments, in one go (for lists)."""
    ids = [i for i in ids if i]
    if not ids:
        return {}
    m = connect(settings)
    try:
        return dict(m.execute(f"SELECT id, name FROM photos WHERE id IN ({','.join('?' * len(ids))})", ids))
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
    """Delete attachments no message points at any more (a deleted contact or message) and
    contact photos no contact uses (replaced, removed or merged away), and staged copies
    whose send was never confirmed after a day. Returns photos deleted."""
    used = {r[0] for r in conn.execute("SELECT photo_id FROM outbox WHERE photo_id IS NOT NULL")}
    used |= {r[0] for r in conn.execute("SELECT photo_id FROM contacts WHERE photo_id IS NOT NULL")}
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
                if f.is_dir():
                    shutil.rmtree(f, ignore_errors=True)
                else:
                    f.unlink(missing_ok=True)
    return len(stale)


# ---------- staging for a send ----------

def stage_dir() -> Path:
    """Where an attachment is put for Messages to read it (CRM_PHOTO_STAGING for tests)."""
    return Path(os.environ.get("CRM_PHOTO_STAGING", Path.home() / "Pictures" / "Carmen")).expanduser()


# Other extensions that are the same type, kept as you named the file.
_SAME_TYPE = {"jpg": {"jpeg"}, "heic": {"heif"}, "mov": {"qt"}, "m4a": {"m4b"}, "mp3": {"mpga"}}
_UNNAMED = {"photo": "Photo", "video": "Video", "audio": "Audio", "pdf": "Document"}


def send_name(name: str | None, mime: str) -> str:
    """The file name they see: yours ("Invite.pdf"), made safe for a file name, with the
    right extension for what it really is; "Photo.jpg" and so on if it had none."""
    kind, ext = TYPES[mime]
    base = "".join(ch for ch in Path(name or "").name if ch.isprintable() and ch not in '/:\\')
    base = " ".join(base.split()).lstrip(".")
    stem, dot, suffix = base.rpartition(".")
    if not dot:
        stem, suffix = base, ""
    if suffix.lower() != ext and suffix.lower() not in _SAME_TYPE.get(ext, ()):
        stem, suffix = base, ext          # no extension, or the wrong one: keep it all as the name
    stem = stem.strip()[:80].strip() or _UNNAMED[kind]
    return f"{stem}.{suffix}"


def stage(settings: Settings, photo_id: int, outbox_id: int, *, sms: bool = False) -> Path:
    """Write the attachment where Messages can read it, under its own name in a folder
    that's unique to this attempt. For SMS, a big photo is shrunk to a JPEG first (sips,
    built into macOS), since carriers cap picture messages; other files too big for SMS
    (or a PDF) are refused."""
    m = connect(settings)
    try:
        row = m.execute("SELECT mime, name, data FROM photos WHERE id = ?", (photo_id,)).fetchone()
    finally:
        m.close()
    if row is None:
        raise UserError("The attachment is missing")
    mime, name, data = row[0], row[1], bytes(row[2])
    kind = kind_of(mime)
    if sms and (problem := sms_problem(kind, len(data))):
        raise UserError(problem)
    folder = stage_dir()
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    attempt = folder / f"carmen-{outbox_id}-{secrets.token_hex(3)}"
    attempt.mkdir(mode=0o700)
    path = attempt / send_name(name, mime)
    path.write_bytes(data)
    os.chmod(path, 0o600)
    if sms and kind == "photo" and len(data) > SMS_MAX_BYTES and shutil.which("sips"):
        path = _shrink(path, path.with_suffix(".jpg"))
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
    """Delete a staged copy, and the folder of its attempt."""
    if path:
        path = Path(path)
        path.unlink(missing_ok=True)
        if path.parent.name.startswith("carmen-") and path.parent != stage_dir():
            shutil.rmtree(path.parent, ignore_errors=True)
