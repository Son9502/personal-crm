"""Web app logins, kept in the (encrypted) database so a restart doesn't log anyone out.

The browser holds a random session id in an HttpOnly cookie; the database keeps only its
SHA-256, so a copy of the database (a backup, say) can't be used to log in. Each login lasts
SESSION_DAYS from when it was made.

Login links let the Mac open the app already logged in (`crm open`, the menu bar): a random
code in the URL, kept as a hash, that works once, for LINK_SECONDS, and only on 127.0.0.1.
The token itself never goes in a URL.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

SESSION_DAYS = 30
SESSION_SECONDS = SESSION_DAYS * 24 * 3600
LINK_SECONDS = 60
LINK_PATH = "/session/link"


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _utc(seconds: int) -> str:
    return (datetime.now(UTC) + timedelta(seconds=seconds)).strftime("%Y-%m-%d %H:%M:%S")


def create(conn, *, via_phone: bool = False) -> str:
    """A new login. Returns the id for the cookie (never stored as is)."""
    sid = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM web_sessions WHERE expires_at <= datetime('now')")
    conn.execute("INSERT INTO web_sessions (id_hash, via_phone, expires_at) VALUES (?, ?, ?)",
                 (_hash(sid), int(via_phone), _utc(SESSION_SECONDS)))
    conn.commit()
    return sid


def valid(conn, sid: str | None) -> bool:
    if not sid:
        return False
    return conn.execute("SELECT 1 FROM web_sessions WHERE id_hash = ? AND expires_at > datetime('now')",
                        (_hash(sid),)).fetchone() is not None


def end(conn, sid: str | None) -> None:
    if sid:
        conn.execute("DELETE FROM web_sessions WHERE id_hash = ?", (_hash(sid),))
        conn.commit()


def end_others(conn, sid: str | None) -> int:
    """Log out every login except this one. Returns how many."""
    cur = conn.execute("DELETE FROM web_sessions WHERE id_hash != ? AND expires_at > datetime('now')",
                       (_hash(sid or ""),))
    conn.execute("DELETE FROM web_sessions WHERE expires_at <= datetime('now')")
    conn.commit()
    return cur.rowcount


def end_phone(conn) -> int:
    """Log out every phone (when phone access is turned off)."""
    cur = conn.execute("DELETE FROM web_sessions WHERE via_phone = 1")
    conn.commit()
    return cur.rowcount


def count(conn) -> int:
    return conn.execute("SELECT COUNT(*) FROM web_sessions WHERE expires_at > datetime('now')").fetchone()[0]


# ---------- login links (on the Mac) ----------

def new_link(conn) -> str:
    """A one-time code for a login link. Older unused codes stay valid until they expire
    (two menu clicks in a row both work)."""
    code = secrets.token_urlsafe(24)
    conn.execute("DELETE FROM login_links WHERE expires_at <= datetime('now')")
    conn.execute("INSERT INTO login_links (code_hash, expires_at) VALUES (?, ?)", (_hash(code), _utc(LINK_SECONDS)))
    conn.commit()
    return code


def use_link(conn, code: str | None) -> bool:
    """Whether the code is unexpired and unused (then it's used up)."""
    if not code:
        return False
    cur = conn.execute("DELETE FROM login_links WHERE code_hash = ? AND expires_at > datetime('now')",
                       (_hash(code),))
    conn.commit()
    return cur.rowcount == 1


def link_url(conn, base: str, page: str = "/") -> str:
    """http://127.0.0.1:8765/session/link?code=…&next=/app/<page>"""
    from urllib.parse import urlencode

    page = "/" + page.strip("/")
    return f"{base}{LINK_PATH}?" + urlencode({"code": new_link(conn), "next": "/app" + page})
