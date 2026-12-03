-- 0021: using the web app from your phone over Tailscale.
-- * phone_access: at most one row, set by `crm phone on`: this Mac's Tailscale address
--   (host) and your Tailscale login. Requests that come in through Tailscale must be for
--   that host and from that login.
-- * pairing_codes: one-time codes to log the phone in (instead of pasting the long
--   token). Only a hash is kept; each lasts 10 minutes and works once.

CREATE TABLE phone_access (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    host        TEXT NOT NULL,                 -- e.g. my-mac.tail1234.ts.net
    login       TEXT,                          -- e.g. you@example.com (Tailscale-User-Login)
    enabled_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE pairing_codes (
    code_hash   TEXT PRIMARY KEY,
    expires_at  TEXT NOT NULL,                 -- UTC
    used_at     TEXT
);
