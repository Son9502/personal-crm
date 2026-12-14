"""Contact photos: shrinking, storing (encrypted, in media.db), replacing, removing,
cleaning up, merging, bringing them in from the Contacts app, the API and
`crm contact photo`. (Photos on messages are in test_photos.py.)"""

import hashlib
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from crm import api, cli, config, db, export, maccontacts, manage, media, merge, photos
from crm.errors import UserError

TOKEN = "test-token"
H = {"X-CRM-Token": TOKEN}
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40
JPEG = b"\xff\xd8\xff\xe0" + b"jpeg" * 10
TIFF = b"MM\x00*" + b"\x00" * 40
GIF = b"GIF89a" + b"\x00" * 30
HEIC = b"\x00\x00\x00\x18ftypheic" + b"\x00" * 40


def shrunk(data: bytes) -> bytes:
    """What fake_sips makes of a picture."""
    return b"\xff\xd8\xff\xdb" + hashlib.sha256(data).hexdigest().encode()


def fake_sips(args, **kwargs):
    """Like sips: the picture as a 'JPEG' (its bytes say which picture it came from)."""
    src, out = Path(args[-3]), Path(args[-1])
    out.write_bytes(shrunk(src.read_bytes()))
    return subprocess.CompletedProcess(args, 0)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    monkeypatch.setenv("CRM_DRY_RUN", "1")
    monkeypatch.setattr(photos, "_run", fake_sips)
    settings = config.load()
    conn = db.connect(settings)
    yield settings, conn
    conn.close()


def _people(conn):
    return [manage.add_contact(conn, name, f"+120655501{n:02d}")
            for n, name in enumerate(["Jo Park", "Sam Lee", "Maya Ortiz", "Dan Kim"])]


def _media_ids(settings):
    m = media.connect(settings)
    try:
        return {r[0] for r in m.execute("SELECT id FROM photos")}
    finally:
        m.close()


def _cards(folder, *cards):
    """Fake read_photos: writes each picture and returns its card."""
    out = []
    for i, (data, handles) in enumerate(cards, 1):
        f = Path(folder) / f"{i}.img"
        f.write_bytes(data)
        out.append({"file": f, "handles": handles})
    return out


# ---------- shrinking ----------

def test_prepare(env, monkeypatch):
    assert photos.prepare(PNG) == shrunk(PNG)
    assert photos.prepare(TIFF) == shrunk(TIFF)                         # Contacts hands over TIFFs
    assert photos.prepare(HEIC) == shrunk(HEIC)
    for bad, why in ((b"", "empty"), (b"hello there, not a picture", "isn't a photo"),
                     (b"%PDF-1.7 " + b"x" * 40, "isn't a photo")):
        with pytest.raises(UserError, match=why):
            photos.prepare(bad)

    def no_sips(args, **kwargs):
        raise FileNotFoundError("sips")
    assert photos.prepare(PNG, no_sips) == PNG                         # not a Mac: a small PNG as it is
    assert photos.prepare(JPEG, no_sips) == JPEG
    with pytest.raises(UserError, match="Couldn't read"):
        photos.prepare(HEIC, no_sips)                                    # can't be shown without converting

    def broken(args, **kwargs):
        return subprocess.CompletedProcess(args, 1)                     # sips wrote nothing
    with pytest.raises(UserError, match="Couldn't read"):
        photos.prepare(TIFF, broken)
    monkeypatch.setattr(photos, "MAX_BYTES", 30)
    with pytest.raises(UserError, match="the most is"):
        photos.prepare(PNG)
    assert photos.prepare(PNG, max_bytes=100) == shrunk(PNG)            # Contacts' big TIFFs get more room


# ---------- storing ----------

def test_set_replace_remove(env):
    settings, conn = env
    jo, sam, *_ = _people(conn)
    first = photos.set_photo(conn, settings, jo, PNG)
    c = manage.get_contact(conn, jo)
    assert (c["photo_id"], c["photo_source"]) == (first, "upload")
    assert photos.get(conn, settings, jo) == ("image/jpeg", shrunk(PNG))
    row = next(r for r in manage.list_contacts(conn) if r["id"] == jo)
    assert (row["photo_id"], row["photo_source"]) == (first, "upload")
    second = photos.set_photo(conn, settings, jo, JPEG)                  # replacing: the old one goes
    assert second != first and _media_ids(settings) == {second}
    assert photos.get(conn, settings, sam) is None
    assert photos.remove(conn, settings, jo) is True
    assert photos.get(conn, settings, jo) is None and _media_ids(settings) == set()
    assert photos.remove(conn, settings, jo) is False
    with pytest.raises(UserError, match="No contact"):
        photos.set_photo(conn, settings, 999, PNG)
    with pytest.raises(UserError, match="source"):
        photos.set_photo(conn, settings, jo, PNG, source="web")


def test_prune_keeps_contact_photos(env):
    settings, conn = env
    jo, sam, *_ = _people(conn)
    kept = photos.set_photo(conn, settings, jo, PNG)
    photos.set_photo(conn, settings, sam, JPEG)
    manage.remove_contact(conn, sam)                                     # their photo nobody uses now
    assert media.prune(settings, conn) == 1
    assert _media_ids(settings) == {kept}


def test_merge_moves_photo(env):
    settings, conn = env
    jo, sam, maya, dan = _people(conn)
    theirs = photos.set_photo(conn, settings, sam, PNG)
    assert "their photo" in merge.plan(conn, jo, sam)["moves"]
    merge.merge(conn, jo, sam)
    c = manage.get_contact(conn, jo)
    assert (c["photo_id"], c["photo_source"]) == (theirs, "upload")
    mine = photos.set_photo(conn, settings, maya, JPEG)                  # the one kept has its own: it stays
    photos.set_photo(conn, settings, dan, TIFF)
    assert "their photo" not in merge.plan(conn, maya, dan)["moves"]
    merge.merge(conn, maya, dan)
    assert manage.get_contact(conn, maya)["photo_id"] == mine
    media.prune(settings, conn)
    assert _media_ids(settings) == {theirs, mine}


def test_not_in_exports(env, tmp_path):
    settings, conn = env
    jo, *_ = _people(conn)
    photos.set_photo(conn, settings, jo, PNG)
    out = tmp_path / "export"
    export.export_all(conn, out)
    for f in out.iterdir():
        text = f.read_text()
        assert "photo" not in text.lower() and shrunk(PNG).decode("latin-1") not in text


# ---------- from the Contacts app ----------

def test_from_contacts(env):
    settings, conn = env
    jo, sam, maya, dan = _people(conn)
    manage.edit_contact(conn, maya, other_handles=["maya@example.com"])
    photos.set_photo(conn, settings, sam, JPEG)                          # you chose Sam's
    old_dan = photos.set_photo(conn, settings, dan, GIF, source="contacts")
    seen = {}

    def read(folder):
        seen["folder"] = Path(folder)
        assert Path(folder).stat().st_mode & 0o777 == 0o700
        return _cards(folder,
                      (PNG, ["(206) 555-0100"]),                          # Jo, written another way
                      (TIFF, ["+12065550101"]),                           # Sam: yours stays
                      (PNG, ["MAYA@example.com", "+19995550000"]),        # Maya by her email
                      (GIF, ["+12065550103"]),                            # Dan: the same as before
                      (PNG, ["+15555550000"]),                            # nobody here
                      (TIFF, ["+12065550100"]))                           # Jo again: the first card wins
    r = photos.from_contacts(conn, settings, dry_run=True, read=read)
    assert {k: r[k] for k in ("cards", "added", "updated", "same", "kept", "unmatched", "failed")} == \
        {"cards": 6, "added": 2, "updated": 0, "same": 1, "kept": 1, "unmatched": 1, "failed": 0}
    assert r["names"] == ["Jo Park", "Maya Ortiz"] and r["dry_run"] is True
    assert manage.get_contact(conn, jo)["photo_id"] is None              # a dry run changes nothing
    assert not seen["folder"].exists()                                   # the pictures are deleted after

    r = photos.from_contacts(conn, settings, read=read)
    assert (r["added"], r["kept"], r["same"]) == (2, 1, 1)
    assert photos.get(conn, settings, jo) == ("image/jpeg", shrunk(PNG))
    assert manage.get_contact(conn, jo)["photo_source"] == "contacts"
    assert photos.get(conn, settings, sam)[1] == shrunk(JPEG)
    assert manage.get_contact(conn, dan)["photo_id"] == old_dan

    def changed(folder):
        return _cards(folder, (TIFF, ["+12065550100"]), (b"not a picture", ["+12065550103"]))
    r = photos.from_contacts(conn, settings, read=changed)
    assert (r["updated"], r["failed"], r["names"]) == (1, 1, ["Jo Park"])  # a newer one from Contacts replaces it
    assert photos.get(conn, settings, jo)[1] == shrunk(TIFF)
    media.prune(settings, conn)
    assert len(_media_ids(settings)) == 4                                # Jo, Sam, Maya, Dan


def test_read_photos(tmp_path, monkeypatch):
    def runner(args, **kwargs):
        assert args[:2] == ["osascript", "-e"] and "image of" in args[2]
        folder = Path(args[3])
        (folder / "1.img").write_bytes(TIFF)
        (folder / "3.img").write_bytes(TIFF)
        out = "1\x1f+1 206 555 0100\x1fjo@example.com\n2\x1f\x1f\n3\x1f\x1f\nnonsense\n"
        return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")
    cards = maccontacts.read_photos(tmp_path, runner)
    assert [(c["file"].name, c["handles"]) for c in cards] == \
        [("1.img", ["+1 206 555 0100", "jo@example.com"]), ("3.img", [])]   # 2: its file wasn't written

    def denied(args, **kwargs):
        return subprocess.CompletedProcess(args, 1, stdout="", stderr="Not authorized to send Apple events (-1743)")
    with pytest.raises(UserError, match="didn't allow"):
        maccontacts.read_photos(tmp_path, denied)
    monkeypatch.setattr(maccontacts.sys, "platform", "darwin")         # (CI isn't a Mac)
    with pytest.raises(RuntimeError, match="never read the real Contacts"):
        maccontacts.read_photos(tmp_path)                                 # conftest blocks the real one
    monkeypatch.setattr(maccontacts.sys, "platform", "linux")
    with pytest.raises(UserError, match="needs a Mac"):
        maccontacts.read_photos(tmp_path)


# ---------- API and CLI ----------

def test_api(env, monkeypatch):
    settings, conn = env
    jo, sam, *_ = _people(conn)
    client = TestClient(api.create_app(settings, TOKEN), base_url="http://127.0.0.1:8765")
    assert client.put(f"/contacts/{jo}/photo", content=PNG).status_code == 401
    r = client.put(f"/contacts/{jo}/photo", headers=H, content=PNG)
    assert r.status_code == 200 and r.json()["photo_source"] == "upload"
    pid = r.json()["photo_id"]
    got = client.get(f"/contacts/{jo}/photo", headers=H)
    assert (got.content, got.headers["content-type"], got.headers["cache-control"]) == \
        (shrunk(PNG), "image/jpeg", "private, no-store")
    detail = client.get(f"/contacts/{jo}", headers=H).json()
    assert (detail["photo_id"], detail["photo_source"]) == (pid, "upload")
    listed = {c["id"]: c["photo_id"] for c in client.get("/contacts", headers=H).json()}
    assert listed[jo] == pid and listed[sam] is None
    assert client.get("/contacts/photo-ids", headers=H).json() == {str(jo): pid}
    assert client.get(f"/contacts/{sam}/photo", headers=H).status_code == 404
    assert client.put(f"/contacts/{sam}/photo", headers=H, content=b"plain text").status_code == 400
    assert client.delete(f"/contacts/{jo}/photo", headers=H).json() == {"removed": True}
    assert client.get(f"/contacts/{jo}/photo", headers=H).status_code == 404

    monkeypatch.setattr(maccontacts, "read_photos", lambda folder: _cards(folder, (PNG, ["+12065550101"])))
    r = client.post("/contacts/photos/from-contacts?dry_run=true", headers=H).json()
    assert (r["added"], r["names"], r["dry_run"]) == (1, ["Sam Lee"], True)
    r = client.post("/contacts/photos/from-contacts", headers=H).json()
    assert r["added"] == 1 and client.get(f"/contacts/{sam}/photo", headers=H).status_code == 200


def test_cli(env, tmp_path, capsys, monkeypatch):
    settings, conn = env
    jo, sam, *_ = _people(conn)
    pic = tmp_path / "jo.png"
    pic.write_bytes(PNG)
    run = lambda *a: cli.main(["contact", "photo", *map(str, a)])  # noqa: E731
    assert run(jo) == 0 and "Jo Park: no photo" in capsys.readouterr().out
    assert run(jo, pic) == 0 and "Set Jo Park's photo" in capsys.readouterr().out
    assert run(jo) == 0 and "a photo you chose" in capsys.readouterr().out
    saved = tmp_path / "out.jpg"
    assert run(jo, "--save", saved) == 0 and saved.read_bytes() == shrunk(PNG)
    capsys.readouterr()
    assert run(jo, pic, "--remove") == 1 and "One at a time" in capsys.readouterr().err
    assert run(jo, "--remove") == 0 and "Removed Jo Park's photo" in capsys.readouterr().out
    assert run(jo, "--save", saved) == 1 and "has no photo" in capsys.readouterr().err
    assert run(jo, tmp_path / "missing.png") == 1 and "Couldn't read" in capsys.readouterr().err
    assert run() == 1 and "Give a contact id" in capsys.readouterr().err

    monkeypatch.setattr(maccontacts, "read_photos", lambda folder: _cards(folder, (PNG, ["+12065550101"]),
                                                                          (PNG, ["+15555550000"])))
    assert run("--from-contacts", "--dry-run") == 0
    out = capsys.readouterr().out
    assert "2 card(s) with a picture: Would add 1" in out and "1 not anyone here" in out and "  Sam Lee" in out
    assert manage.get_contact(conn, sam)["photo_id"] is None
    assert run("--from-contacts") == 0 and "Added 1" in capsys.readouterr().out
    assert run(jo, "--from-contacts") == 1 and "for everyone" in capsys.readouterr().err
