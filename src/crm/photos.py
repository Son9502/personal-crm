"""Contact photos: one picture per contact, shown in the web app (lists, their page, the
connections graph).

You choose one (a JPEG, PNG, HEIC, GIF or TIFF), or bring them in from the Contacts app
(from_contacts): a card's picture goes to the contact with one of its numbers or emails.
That fills gaps and refreshes pictures that came from Contacts before, but never replaces
one you chose.

Each is shrunk to a JPEG at most SIDE pixels across (sips, on a Mac), so a page of
contacts stays light, then kept in media.db with message attachments: encrypted with the
same Keychain key, never on disk in the clear. contacts.photo_id points at it; media.prune
deletes pictures nobody uses any more. Never in texts, the digest, the menu bar or exports.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import maccontacts, manage, media
from .chatdb import normalize_handle
from .config import Settings
from .errors import UserError

SIDE = 512                    # pixels across, at most
QUALITY = 82
MAX_BYTES = 25 * media.MB     # what you can give; what's kept is far smaller
CONTACTS_MAX_BYTES = 100 * media.MB   # Contacts hands over uncompressed TIFFs (a big one is ~27 MB)
KEEP_AS_IS = 2 * media.MB     # no sips (not a Mac): a JPEG or PNG this small is kept as it is
SOURCES = ("upload", "contacts")
FORMATS = "a JPEG, PNG, HEIC, GIF or TIFF"
_run = subprocess.run         # tests replace this

_JPEG = b"\xff\xd8\xff"


def _kind(data: bytes) -> str | None:
    """What sort of picture, by its bytes (never its name)."""
    if data.startswith(_JPEG):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return "tiff"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if media.sniff(data) == "image/heic":
        return "heic"
    return None


def prepare(data: bytes, runner=None, *, max_bytes: int | None = None) -> bytes:
    """The picture as a small JPEG (or, without sips, a small JPEG or PNG as it came)."""
    limit = MAX_BYTES if max_bytes is None else max_bytes
    if not data:
        raise UserError("The file is empty")
    if len(data) > limit:
        raise UserError(f"The photo is {len(data) / 1e6:.0f} MB: the most is {limit // media.MB} MB")
    kind = _kind(data)
    if kind is None:
        raise UserError(f"That isn't a photo: use {FORMATS}")
    with tempfile.TemporaryDirectory(prefix="carmen-photo-") as d:
        src = Path(d) / f"in.{kind}"
        out = Path(d) / "out.jpg"
        src.write_bytes(data)
        try:
            (runner or _run)(["sips", "-Z", str(SIDE), "-s", "format", "jpeg", "-s", "formatOptions",
                              str(QUALITY), str(src), "--out", str(out)],
                             capture_output=True, timeout=60, check=False)
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        if out.is_file() and out.read_bytes().startswith(_JPEG):
            return out.read_bytes()
    if kind in ("jpeg", "png") and len(data) <= KEEP_AS_IS:
        return data
    raise UserError(f"Couldn't read that photo: try {FORMATS} (a smaller one, if it's large)")


def _person(conn, contact_id: int):
    return manage.get_contact(conn, contact_id)


def set_photo(conn, settings: Settings, contact_id: int, data: bytes, *, source: str = "upload",
              runner=None) -> int:
    """Give them this picture (replacing any). Returns its id in media.db."""
    if source not in SOURCES:
        raise UserError(f"source must be one of: {', '.join(SOURCES)}")
    c = _person(conn, contact_id)
    pid = media.add(settings, prepare(data, runner), "photo.jpg")
    conn.execute("UPDATE contacts SET photo_id = ?, photo_source = ? WHERE id = ?", (pid, source, contact_id))
    conn.commit()
    if c["photo_id"]:
        media.remove(settings, c["photo_id"])
    return pid


def remove(conn, settings: Settings, contact_id: int) -> bool:
    """Take their picture away. False if they had none."""
    c = _person(conn, contact_id)
    if not c["photo_id"]:
        return False
    conn.execute("UPDATE contacts SET photo_id = NULL, photo_source = NULL WHERE id = ?", (contact_id,))
    conn.commit()
    media.remove(settings, c["photo_id"])
    return True


def get(conn, settings: Settings, contact_id: int) -> tuple[str, bytes] | None:
    """(mime, data) of their picture, or None."""
    c = _person(conn, contact_id)
    return media.get(settings, c["photo_id"]) if c["photo_id"] else None


def ids(conn) -> dict[int, int]:
    """Everyone with a photo: contact id -> photo id (for lists that show a face by a name)."""
    return {r[0]: r[1] for r in conn.execute("SELECT id, photo_id FROM contacts WHERE photo_id IS NOT NULL")}


def _sha(settings: Settings, photo_id: int) -> str | None:
    m = media.connect(settings)
    try:
        row = m.execute("SELECT sha256 FROM photos WHERE id = ?", (photo_id,)).fetchone()
        return row[0] if row else None
    finally:
        m.close()


def from_contacts(conn, settings: Settings, *, dry_run: bool = False, runner=None, read=None) -> dict:
    """Pictures from the Contacts app for the contacts they belong to (one of the card's
    numbers or emails). Fills gaps and refreshes earlier ones from Contacts; never replaces
    one you chose. Returns counts: cards (with a picture), added, updated, same (no
    change), kept (yours stays), unmatched (no contact has its numbers or emails), failed
    (a picture that couldn't be read); and names (who got a new or changed one)."""
    owner: dict[str, int] = {}
    for cid, handles in manage.all_handles(conn).items():
        for h in handles:
            owner.setdefault(normalize_handle(h), cid)
    rows = {r["id"]: r for r in conn.execute("SELECT id, name, photo_id, photo_source FROM contacts")}
    counts = {"cards": 0, "added": 0, "updated": 0, "same": 0, "kept": 0, "unmatched": 0, "failed": 0}
    names: list[str] = []
    done: set[int] = set()
    folder = Path(tempfile.mkdtemp(prefix="carmen-contacts-photos-"))
    try:
        folder.chmod(0o700)
        cards = (read or maccontacts.read_photos)(folder)
        counts["cards"] = len(cards)
        for card in cards:
            cid = next((owner[n] for n in map(normalize_handle, card["handles"]) if n in owner), None)
            if cid is None:
                counts["unmatched"] += 1
                continue
            if cid in done:            # two cards for one contact: the first wins
                continue
            done.add(cid)
            row = rows[cid]
            if row["photo_id"] and row["photo_source"] == "upload":
                counts["kept"] += 1
                continue
            try:
                jpeg = prepare(Path(card["file"]).read_bytes(), runner, max_bytes=CONTACTS_MAX_BYTES)
            except (UserError, OSError):
                counts["failed"] += 1
                continue
            if row["photo_id"] and _sha(settings, row["photo_id"]) == hashlib.sha256(jpeg).hexdigest():
                counts["same"] += 1
                continue
            counts["updated" if row["photo_id"] else "added"] += 1
            names.append(row["name"])
            if not dry_run:
                pid = media.add(settings, jpeg, "photo.jpg")
                conn.execute("UPDATE contacts SET photo_id = ?, photo_source = 'contacts' WHERE id = ?", (pid, cid))
                conn.commit()
                if row["photo_id"]:
                    media.remove(settings, row["photo_id"])
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return {**counts, "names": sorted(names, key=str.lower), "dry_run": dry_run}
