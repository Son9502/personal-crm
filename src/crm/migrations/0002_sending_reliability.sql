-- 0002: sending reliability.
-- * outbox.status gains 'unknown': the send timed out, so Messages may or may not have
--   sent it. Never retried automatically (that could double-send).
-- * outbox.attempted_at / verified_at: when a send was tried, and when chat.db confirmed
--   the outcome (crm verify).
-- * contacts.service: 'imessage' or 'sms' set by hand; NULL means use what sync-stats
--   detected from chat.db (contact_stats.service), else iMessage.
-- * contacts.timezone: IANA name like 'Europe/London'. Stored only; not used yet.
--
-- SQLite can't change a CHECK constraint in place, so outbox is rebuilt.

CREATE TABLE outbox_new (
    id           INTEGER PRIMARY KEY,
    contact_id   INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    occasion_id  INTEGER REFERENCES occasions(id) ON DELETE SET NULL,
    send_on      TEXT NOT NULL,              -- ISO date
    body         TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'draft'
                 CHECK (status IN ('draft', 'approved', 'sent', 'skipped', 'failed', 'unknown')),
    error        TEXT,
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at   TEXT NOT NULL DEFAULT (datetime('now')),
    attempted_at TEXT,                       -- last time a real send was tried (UTC)
    sent_at      TEXT,
    verified_at  TEXT,                       -- chat.db confirmed the outcome
    UNIQUE (occasion_id, send_on)
);

INSERT INTO outbox_new (id, contact_id, occasion_id, send_on, body, status, error,
                        created_at, updated_at, sent_at)
SELECT id, contact_id, occasion_id, send_on, body, status, error,
       created_at, updated_at, sent_at
FROM outbox;

DROP TABLE outbox;
ALTER TABLE outbox_new RENAME TO outbox;
CREATE INDEX IF NOT EXISTS idx_outbox_status_date ON outbox (status, send_on);

ALTER TABLE contacts ADD COLUMN service TEXT CHECK (service IN ('imessage', 'sms'));
ALTER TABLE contacts ADD COLUMN timezone TEXT;

-- What chat.db says the conversation uses: 'imessage', 'sms' or 'rcs'.
ALTER TABLE contact_stats ADD COLUMN service TEXT;
