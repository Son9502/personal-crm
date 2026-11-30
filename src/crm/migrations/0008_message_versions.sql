-- 0008: notice when a written message is edited after drafts were made from it.
-- * messages.version: goes up by one on every edit.
-- * outbox.message_version: the version a draft's text was written from (when planned,
--   redrafted, or edited by hand). A draft whose message has a newer version is offered
--   for redrafting. Approving or skipping doesn't change it.
-- Existing drafts start settled.

ALTER TABLE messages ADD COLUMN version INTEGER NOT NULL DEFAULT 1;
ALTER TABLE outbox ADD COLUMN message_version INTEGER;
UPDATE outbox SET message_version = 1 WHERE message_id IS NOT NULL;
