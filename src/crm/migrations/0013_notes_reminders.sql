-- 0013: notes, follow-up reminders and reach-out reminders.
-- * contact_notes: dated notes per contact ("Started a new job"), newest first on their
--   page; the latest one comes with reminders and the report.
-- * contact_touches: a call, a catch-up in person, or anything else Messages can't see.
--   Counts as being in touch for reach-out reminders.
-- * reminders: "ask how the interview went" on a given day, until marked done.
-- * tags.every_days: reach out to everyone with this tag at least every N days.
-- * contacts.every_days: their own interval (NULL = from their tags; 0 = never remind).
-- * contacts.snoozed_until: no reach-out reminder for them before this day.

CREATE TABLE contact_notes (
    id          INTEGER PRIMARY KEY,
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    day         TEXT NOT NULL,              -- YYYY-MM-DD the note is about (default today)
    body        TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_contact_notes ON contact_notes (contact_id, day);

CREATE TABLE contact_touches (
    id          INTEGER PRIMARY KEY,
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    day         TEXT NOT NULL,
    kind        TEXT NOT NULL DEFAULT 'other' CHECK (kind IN ('call', 'in-person', 'other')),
    note        TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_contact_touches ON contact_touches (contact_id, day);

CREATE TABLE reminders (
    id          INTEGER PRIMARY KEY,
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    body        TEXT NOT NULL,
    due_on      TEXT NOT NULL,              -- YYYY-MM-DD
    done_at     TEXT,                       -- set when marked done
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_reminders_due ON reminders (done_at, due_on);

ALTER TABLE tags ADD COLUMN every_days INTEGER CHECK (every_days BETWEEN 1 AND 3650);
ALTER TABLE contacts ADD COLUMN every_days INTEGER CHECK (every_days BETWEEN 0 AND 3650);
ALTER TABLE contacts ADD COLUMN snoozed_until TEXT;
