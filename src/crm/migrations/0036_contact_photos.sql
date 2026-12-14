-- 0036: a photo for each contact (photos.py). The picture itself is in media.db, encrypted
-- like message attachments; contacts.photo_id points at it (another database, so no
-- foreign key: media.prune keeps every photo a contact uses). photo_source: 'upload' (you
-- chose it) or 'contacts' (from the Contacts app, which a later import may refresh, but
-- never over one you chose). Never in texts, the digest, the menu bar or exports.

ALTER TABLE contacts ADD COLUMN photo_id INTEGER;
ALTER TABLE contacts ADD COLUMN photo_source TEXT CHECK (photo_source IN ('upload', 'contacts'));
