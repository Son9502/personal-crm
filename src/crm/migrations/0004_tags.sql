-- 0004: tags, and giving holidays to everyone with a tag.
-- * tags / contact_tags: any number of tags per contact ("family", "coworkers").
--   Called tags because "group" already means a group chat.
-- * holiday_tags: a holiday given to everyone with a tag.
-- * holiday_exclusions: people who don't get a holiday even though one of their tags
--   gives it to them.
-- * occasions.source: 'direct' (added for this contact) or 'tag' (created because a tag
--   gives them the holiday; removed again when that stops being true).
-- * holidays.lead_days: default lead days for contacts who get the holiday.

CREATE TABLE tags (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE contact_tags (
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    tag_id      INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (contact_id, tag_id)
);

CREATE TABLE holiday_tags (
    holiday_id  INTEGER NOT NULL REFERENCES holidays(id) ON DELETE CASCADE,
    tag_id      INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (holiday_id, tag_id)
);

CREATE TABLE holiday_exclusions (
    holiday_id  INTEGER NOT NULL REFERENCES holidays(id) ON DELETE CASCADE,
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    PRIMARY KEY (holiday_id, contact_id)
);

CREATE INDEX IF NOT EXISTS idx_contact_tags_tag ON contact_tags (tag_id);

ALTER TABLE holidays ADD COLUMN lead_days INTEGER NOT NULL DEFAULT 3
    CHECK (lead_days BETWEEN 0 AND 365);

ALTER TABLE occasions ADD COLUMN source TEXT NOT NULL DEFAULT 'direct'
    CHECK (source IN ('direct', 'tag'));
