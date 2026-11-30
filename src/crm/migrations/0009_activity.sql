-- 0009: monthly activity, from your Messages history (counts only, never text).
-- * contact_activity: messages you sent and received per contact per month (local
--   time). People: their one-to-one conversation only (group chats aren't credited to
--   a person). Group-chat contacts: everything in that chat.
--   Refilled by `crm sync-stats` and the daily run for the last ACTIVITY_MONTHS months;
--   older months are kept as they were.

CREATE TABLE contact_activity (
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    month       TEXT NOT NULL,                 -- YYYY-MM
    sent        INTEGER NOT NULL DEFAULT 0,
    received    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (contact_id, month)
);
