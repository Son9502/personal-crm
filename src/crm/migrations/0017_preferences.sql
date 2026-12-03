-- 0017: settings you choose in the web app's Settings page (or `crm settings`).
-- * preferences: one row per setting you've changed (key -> value); anything not here
--   uses its default (prefs.py). Same in every browser, since it's in the database.
-- * daily_runs: the days the scheduled daily run has started, so `crm run-daily --if-due`
--   (checked every 15 minutes) runs once a day, at or after the time you chose.

CREATE TABLE preferences (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE daily_runs (
    day         TEXT PRIMARY KEY,                          -- YYYY-MM-DD, local
    started_at  TEXT NOT NULL DEFAULT (datetime('now'))    -- UTC
);
