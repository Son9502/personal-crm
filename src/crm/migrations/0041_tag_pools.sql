-- A tag can have several messages for a holiday (a pool of its own): one is picked per
-- person, like the holiday's pool. Only an exact repeat (same tag, holiday, year and text)
-- is refused. Personal messages stay one per contact, holiday and year.
DROP INDEX idx_messages_tag;
CREATE UNIQUE INDEX idx_messages_tag ON messages (holiday_id, tag_id, IFNULL(year, 0), body)
    WHERE scope = 'tag';
