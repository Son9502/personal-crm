-- A message's attachment can now be a photo, video, audio file or PDF (outbox.photo_id
-- still points at it in media.db; the column kept its first name). Its kind is kept here
-- so lists and the digest can say what it is without opening media.db.

ALTER TABLE outbox ADD COLUMN attachment_kind TEXT;   -- photo, video, audio, pdf
UPDATE outbox SET attachment_kind = 'photo' WHERE photo_id IS NOT NULL;
