-- 0005: written messages, and which one each person gets.
-- * messages: text written ahead of time for a holiday, as one of
--     personal - for one contact
--     tag      - for everyone with a tag
--     pool     - general messages, one picked per person
--   year NULL = reused every year; a year = that year only (and wins over the
--   every-year one for that year).
-- * tag_choices: when several of someone's tags have a message for a holiday, the tag
--   you picked (crm message choose). Without one, the alphabetically first tag is used
--   and the draft is flagged.
-- * outbox.source / message_id: where a draft's text came from. outbox.note: something
--   to look at before approving (a tag tie, or a missing personal message).
-- * contacts.wants_personal: flag the draft when there's no personal message for them.

CREATE TABLE messages (
    id          INTEGER PRIMARY KEY,
    holiday_id  INTEGER NOT NULL REFERENCES holidays(id) ON DELETE CASCADE,
    scope       TEXT NOT NULL CHECK (scope IN ('personal', 'tag', 'pool')),
    contact_id  INTEGER REFERENCES contacts(id) ON DELETE CASCADE,
    tag_id      INTEGER REFERENCES tags(id) ON DELETE CASCADE,
    year        INTEGER,
    body        TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK ((scope = 'personal' AND contact_id IS NOT NULL AND tag_id IS NULL)
        OR (scope = 'tag' AND tag_id IS NOT NULL AND contact_id IS NULL)
        OR (scope = 'pool' AND contact_id IS NULL AND tag_id IS NULL))
);

-- One personal message per contact, holiday and year (or every-year); same for tags.
CREATE UNIQUE INDEX idx_messages_personal ON messages (holiday_id, contact_id, IFNULL(year, 0))
    WHERE scope = 'personal';
CREATE UNIQUE INDEX idx_messages_tag ON messages (holiday_id, tag_id, IFNULL(year, 0))
    WHERE scope = 'tag';

CREATE TABLE tag_choices (
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    holiday_id  INTEGER NOT NULL REFERENCES holidays(id) ON DELETE CASCADE,
    tag_id      INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (contact_id, holiday_id)
);

ALTER TABLE outbox ADD COLUMN source TEXT
    CHECK (source IN ('personal', 'tag', 'pool', 'default'));
ALTER TABLE outbox ADD COLUMN message_id INTEGER REFERENCES messages(id) ON DELETE SET NULL;
ALTER TABLE outbox ADD COLUMN note TEXT;

ALTER TABLE contacts ADD COLUMN wants_personal INTEGER NOT NULL DEFAULT 0
    CHECK (wants_personal IN (0, 1));
