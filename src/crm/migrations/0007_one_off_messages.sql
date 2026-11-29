-- 0007: one-off messages you write yourself (`crm write`, or "Write a message" in the
-- web app), not tied to an occasion.
-- * outbox.label: what such a message is for ("Message", "Congrats"). Messages for an
--   occasion keep using the occasion's label.

ALTER TABLE outbox ADD COLUMN label TEXT;
