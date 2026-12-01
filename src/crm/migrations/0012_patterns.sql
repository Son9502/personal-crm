-- 0012: conversation patterns per contact, from Messages (never text): who starts
-- conversations, how quickly replies come back, when you talk (hour, weekday), the kinds
-- of messages exchanged (photos, links, reactions, ...), and the sent / received balance.
-- One row per contact, recomputed by `crm sync-stats` and the daily run over the last
-- year; only the totals are stored, not individual messages.

CREATE TABLE contact_patterns (
    contact_id   INTEGER PRIMARY KEY REFERENCES contacts(id) ON DELETE CASCADE,
    since        TEXT NOT NULL,             -- YYYY-MM-DD: first day counted
    computed_at  TEXT NOT NULL DEFAULT (datetime('now')),
    data         TEXT NOT NULL              -- JSON, see patterns.py
);
