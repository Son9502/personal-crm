-- 0011: more than one phone number or email per person.
-- * contact_handles: a person's other numbers and emails (contacts.handle stays the one
--   messages are sent to). Activity, last-contacted dates and imports match on all of
--   them, so a friend who iMessages from their email still counts.

CREATE TABLE contact_handles (
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    handle      TEXT NOT NULL,
    PRIMARY KEY (contact_id, handle)
);
