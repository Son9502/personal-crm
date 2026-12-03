-- 0019: family (who's related to whom) and gift ideas.
-- * relations: one row per direction. A relative is either another contact (other_id,
--   and the reverse row is kept in step: partner<->partner, child<->parent,
--   sibling<->sibling, other<->other) or just a name with an optional birthday, for
--   someone who isn't a contact (a child without a phone). label: your own word for it
--   ("stepson", "best friend"). share_anniversary (partners): if only one of them has an
--   anniversary, the other gets it too (occasions.shared_from), so both get a message.
-- * gift_ideas: ideas per person; given_on is set when you've given it.
-- * gift_nudges: which "birthday coming up, here are your gift ideas" digest lines went
--   out (14 and 7 days before), so each shows once.

CREATE TABLE relations (
    id                 INTEGER PRIMARY KEY,
    contact_id         INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    relation           TEXT NOT NULL CHECK (relation IN ('partner', 'child', 'parent', 'sibling', 'other')),
    label              TEXT,
    other_id           INTEGER REFERENCES contacts(id) ON DELETE CASCADE,
    name               TEXT,
    month              INTEGER CHECK (month BETWEEN 1 AND 12),
    day                INTEGER CHECK (day BETWEEN 1 AND 31),
    year               INTEGER,
    share_anniversary  INTEGER NOT NULL DEFAULT 1 CHECK (share_anniversary IN (0, 1)),
    created_at         TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK ((other_id IS NULL) != (name IS NULL)),
    CHECK (other_id IS NULL OR month IS NULL),
    CHECK (other_id IS NULL OR other_id != contact_id)
);
CREATE UNIQUE INDEX relations_pair ON relations (contact_id, other_id) WHERE other_id IS NOT NULL;
CREATE INDEX relations_other ON relations (other_id);

ALTER TABLE occasions ADD COLUMN shared_from INTEGER REFERENCES occasions(id) ON DELETE CASCADE;

CREATE TABLE gift_ideas (
    id          INTEGER PRIMARY KEY,
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    body        TEXT NOT NULL,
    given_on    TEXT,                                      -- YYYY-MM-DD, when you gave it
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE gift_nudges (
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    birthday_on TEXT NOT NULL,                             -- the birthday it was about
    stage       INTEGER NOT NULL CHECK (stage IN (14, 7)), -- days before
    PRIMARY KEY (contact_id, birthday_on, stage)
);
