"""Using the web app from your phone, over Tailscale (a private network of your own
devices), never the open internet.

`crm phone on` asks Tailscale to serve https://<this-mac>.<tailnet>.ts.net to the web app
(`tailscale serve`, with a real certificate; reachable only by devices signed in to your
Tailscale account) and remembers that address and your Tailscale login. crm serve keeps
listening on this Mac only; Tailscale passes requests through and says who sent them
(Tailscale-User-Login), and the app answers only that address, from that login.

The phone logs in once with a pairing code (10 minutes, works once) instead of the long
token. Funnel (Tailscale's public sharing) is never used, and `crm phone status` warns if
it's on for this address.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .errors import UserError

PORT = 8765
CODE_MINUTES = 10
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"   # no 0/O, 1/I/L
_APP_CLI = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"


@dataclass(frozen=True)
class Access:
    host: str
    login: str | None

    @property
    def url(self) -> str:
        return f"https://{self.host}/app/"


# ---------- the Tailscale command ----------

def cli() -> str:
    """The tailscale command: CRM_TAILSCALE, else on PATH, else inside the Mac app."""
    found = os.environ.get("CRM_TAILSCALE") or shutil.which("tailscale")
    if found:
        return found
    if Path(_APP_CLI).exists():
        return _APP_CLI
    raise UserError("Tailscale isn't installed: get it from tailscale.com/download (Mac and phone), "
                    "sign in to the same account on both, then run this again")


def _run(*args: str) -> subprocess.CompletedProcess:
    from .demo import refuse
    refuse("use Tailscale")
    try:
        return subprocess.run([cli(), *args], capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        raise UserError("Tailscale didn't answer within 30 seconds: is it running?") from None


def tailscale_self() -> tuple[str, str | None]:
    """This Mac's Tailscale name (my-mac.tail1234.ts.net) and your login."""
    r = _run("status", "--json")
    if r.returncode != 0:
        raise UserError(f"Tailscale isn't running or signed in: {(r.stderr or r.stdout).strip()}")
    try:
        st = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise UserError("Tailscale's status wasn't readable") from None
    if st.get("BackendState") != "Running":
        raise UserError(f"Tailscale is {st.get('BackendState') or 'not running'}: open it and sign in")
    me = st.get("Self") or {}
    host = (me.get("DNSName") or "").rstrip(".")
    if not host:
        raise UserError("This Mac has no Tailscale name: turn on MagicDNS in the Tailscale admin console")
    user = (st.get("User") or {}).get(str(me.get("UserID")), {})
    return host, user.get("LoginName")


def funnel_on(host: str) -> bool:
    """Whether Tailscale Funnel (public internet) is on for this address."""
    r = _run("funnel", "status", "--json")
    if r.returncode != 0:
        return False
    try:
        allowed = (json.loads(r.stdout or "{}") or {}).get("AllowFunnel") or {}
    except json.JSONDecodeError:
        return False
    return any(k.startswith(host) and v for k, v in allowed.items())


# ---------- turning it on and off ----------

def load(conn) -> Access | None:
    row = conn.execute("SELECT host, login FROM phone_access WHERE id = 1").fetchone()
    return Access(row["host"], row["login"]) if row else None


def enable(conn) -> Access:
    """Serve the web app on this Mac's Tailscale address (HTTPS, your devices only)."""
    host, login = tailscale_self()
    r = _run("serve", "--bg", "--https=443", f"http://127.0.0.1:{PORT}")
    if r.returncode != 0:
        why = (r.stderr or r.stdout).strip()
        hint = (" Turn on HTTPS certificates in the Tailscale admin console (DNS page), then try again."
                if "cert" in why.lower() or "https" in why.lower() else "")
        raise UserError(f"Tailscale couldn't serve the app: {why}.{hint}")
    if funnel_on(host):
        _run("serve", "--https=443", "off")
        raise UserError("Tailscale Funnel (public internet) is on for this Mac's address, so the app "
                        "would be public: turn Funnel off (tailscale funnel --https=443 off), then try again")
    conn.execute("""INSERT INTO phone_access (id, host, login) VALUES (1, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET host = excluded.host, login = excluded.login,
                      enabled_at = datetime('now')""", (host, login))
    conn.commit()
    return Access(host, login)


def disable(conn) -> bool:
    """Stop serving the app over Tailscale and forget the address. Returns whether it was on."""
    was = load(conn) is not None
    try:
        _run("serve", "--https=443", "off")
    except UserError:
        pass   # Tailscale gone: forgetting the address is enough
    conn.execute("DELETE FROM phone_access")
    conn.execute("DELETE FROM pairing_codes")
    conn.execute("DELETE FROM web_sessions WHERE via_phone = 1")   # phones are logged out
    conn.commit()
    return was


# ---------- pairing codes ----------

def _hash(code: str) -> str:
    clean = "".join(ch for ch in code.upper() if ch in _ALPHABET)
    return hashlib.sha256(clean.encode()).hexdigest()


def new_code(conn) -> tuple[str, int]:
    """A one-time code to log a phone in: "ABCD-2345", valid CODE_MINUTES. Only its hash is
    kept. Making one cancels any earlier code."""
    code = "".join(secrets.choice(_ALPHABET) for _ in range(8))
    expires = (datetime.now(UTC) + timedelta(minutes=CODE_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("DELETE FROM pairing_codes")
    conn.execute("INSERT INTO pairing_codes (code_hash, expires_at) VALUES (?, ?)", (_hash(code), expires))
    conn.commit()
    return f"{code[:4]}-{code[4:]}", CODE_MINUTES


def use_code(conn, code: str) -> bool:
    """Whether the code is the current one, unexpired and unused (then it's used up)."""
    cur = conn.execute("""UPDATE pairing_codes SET used_at = datetime('now')
                          WHERE code_hash = ? AND used_at IS NULL AND expires_at > datetime('now')""",
                       (_hash(code),))
    conn.commit()
    return cur.rowcount == 1


def cancel_codes(conn) -> None:
    conn.execute("DELETE FROM pairing_codes")
    conn.commit()
