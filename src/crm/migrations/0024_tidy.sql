-- Monthly tidy-up: archive people you've fallen out of touch with, add people you talk to.
-- * contacts.archived_at: archived (no drafts, no reach-out reminders, out of lists and
--   reports; everything kept). NULL = active.
-- * tags.protected: people with this tag (e.g. family) get the longer cutoff before they're
--   suggested for archiving, like people with a birthday or anniversary.
-- * tidy_suggestions: this month's suggestions, replaced each month. For "add", the number
--   and counts only (messages sent/received in the last 3 months), never text or names.
-- * tidy_decisions: your answers. keep (archive): not asked again until the cutoff passes
--   again from that day. not (add): never asked again.

ALTER TABLE contacts ADD COLUMN archived_at TEXT;
ALTER TABLE tags ADD COLUMN protected INTEGER NOT NULL DEFAULT 0;

CREATE TABLE tidy_suggestions (
    kind        TEXT NOT NULL CHECK (kind IN ('archive', 'add')),
    key         TEXT NOT NULL,                 -- contact id (archive) or normalized handle (add)
    detail      TEXT NOT NULL DEFAULT '{}',    -- JSON: last contact, counts, hints
    made_on     TEXT NOT NULL,                 -- the day this month's list was made
    PRIMARY KEY (kind, key)
);

CREATE TABLE tidy_decisions (
    kind        TEXT NOT NULL CHECK (kind IN ('archive', 'add')),
    key         TEXT NOT NULL,
    decision    TEXT NOT NULL CHECK (decision IN ('keep', 'not')),
    decided_on  TEXT NOT NULL,
    PRIMARY KEY (kind, key)
);

CREATE TABLE tidy_runs (
    month       TEXT PRIMARY KEY               -- YYYY-MM: this month's list was made
);
