-- Web app logins that survive a restart, and one-click login links from the Mac.
-- * web_sessions: one row per logged-in browser or phone. Only a hash of the cookie is kept,
--   so a copy of the database can't be used to log in. Each lasts 30 days.
-- * login_links: `crm open` and the menu bar's "Open" make one; it works once, for a
--   minute, and only on this Mac (never through Tailscale). Only a hash is kept.

CREATE TABLE web_sessions (
    id_hash     TEXT PRIMARY KEY,
    via_phone   INTEGER NOT NULL DEFAULT 0,    -- logged in through Tailscale
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    expires_at  TEXT NOT NULL                  -- UTC
);

CREATE TABLE login_links (
    code_hash   TEXT PRIMARY KEY,
    expires_at  TEXT NOT NULL                  -- UTC
);
