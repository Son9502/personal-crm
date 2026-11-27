-- 0001: initial schema (contacts, occasions, outbox, contact_stats).
-- Uses IF NOT EXISTS so databases created before migrations existed (user_version 0)
-- adopt this version without changes.
-- Design rule: store dates, notes and contact metadata. Never message bodies from chat.db.

CREATE TABLE IF NOT EXISTS contacts (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    kind        TEXT NOT NULL DEFAULT 'person' CHECK (kind IN ('person', 'group')),
    handle      TEXT NOT NULL,              -- phone/email for a person, Messages chat id for a group
    notes       TEXT,                       -- your private notes (encrypted at rest with the DB)
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (kind, handle)
);

CREATE TABLE IF NOT EXISTS occasions (
    id          INTEGER PRIMARY KEY,
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL CHECK (kind IN ('birthday', 'anniversary', 'holiday', 'custom')),
    label       TEXT NOT NULL,              -- "Birthday", "Christmas", "Wedding anniversary"...
    month       INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
    day         INTEGER NOT NULL CHECK (day BETWEEN 1 AND 31),
    year        INTEGER,                    -- optional: birth year / wedding year, used for {years}
    lead_days   INTEGER NOT NULL DEFAULT 3, -- how many days ahead to draft + remind you
    template    TEXT,                       -- optional per-occasion template, else a default
    UNIQUE (contact_id, kind, label)
);

-- Every message goes through here. Nothing is sent unless status = 'approved'.
CREATE TABLE IF NOT EXISTS outbox (
    id          INTEGER PRIMARY KEY,
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    occasion_id INTEGER REFERENCES occasions(id) ON DELETE SET NULL,
    send_on     TEXT NOT NULL,              -- ISO date
    body        TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'draft'
                CHECK (status IN ('draft', 'approved', 'sent', 'skipped', 'failed')),
    error       TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
    sent_at     TEXT,
    UNIQUE (occasion_id, send_on)
);

-- Metadata only, synced read-only from ~/Library/Messages/chat.db.
CREATE TABLE IF NOT EXISTS contact_stats (
    contact_id        INTEGER PRIMARY KEY REFERENCES contacts(id) ON DELETE CASCADE,
    last_sent_at      TEXT,
    last_received_at  TEXT,
    synced_at         TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_outbox_status_date ON outbox (status, send_on);
