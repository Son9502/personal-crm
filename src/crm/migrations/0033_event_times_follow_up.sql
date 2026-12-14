-- 0033: an event's time, and a message after it.
-- * events.starts_at / ends_at: HH:MM, optional (an end needs a start; an earlier end is
--   past midnight).
-- * events.follow_up: a message drafted for everyone there the day after ({first},
--   {last}, {name}, {event}); NULL = none. Drafts still need approving.
-- * outbox.event_id: which event a message is after (one per person and event).

ALTER TABLE events ADD COLUMN starts_at TEXT;
ALTER TABLE events ADD COLUMN ends_at TEXT;
ALTER TABLE events ADD COLUMN follow_up TEXT;
ALTER TABLE outbox ADD COLUMN event_id INTEGER REFERENCES events(id) ON DELETE SET NULL;
CREATE INDEX idx_outbox_event ON outbox (event_id, contact_id);
