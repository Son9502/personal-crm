-- A message can have a photo (iMessage/SMS people only, for now). The photo itself is in
-- media.db, encrypted with the same key; this is just the link and how its send went.
-- photo_name: the unique file name of the last attempt, how Messages' database shows it.
-- photo_sent_at: the photo went (the text may not have): a retry sends only the text.

ALTER TABLE outbox ADD COLUMN photo_id INTEGER;
ALTER TABLE outbox ADD COLUMN photo_name TEXT;
ALTER TABLE outbox ADD COLUMN photo_sent_at TEXT;
