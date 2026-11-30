-- 0010: daily activity, so "most in touch" can use any timeframe (7 days, 30 days, ...).
-- * contact_activity_days: messages you sent and received per contact per day (local
--   time), counts only, never text. Same rules and window as contact_activity, which
--   stays the monthly view. Filled by the next `crm sync-stats` or daily run.

CREATE TABLE contact_activity_days (
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    day         TEXT NOT NULL,                 -- YYYY-MM-DD
    sent        INTEGER NOT NULL DEFAULT 0,
    received    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (contact_id, day)
);
