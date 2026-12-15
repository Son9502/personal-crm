-- 0038: choosing how to reach each person.
-- * contact_stats.imessage_year / sms_year: one-to-one messages either way in the last
--   12 months, by service (RCS counted as SMS). Counts only, so "auto" can say why it
--   picked iMessage or SMS.
-- * contacts.whatsapp_kept_at: you chose to keep someone on Messages although most of your
--   messages with them are on WhatsApp, so that suggestion leaves them alone.
-- * A detected "rcs" becomes "sms": Messages sends to RCS contacts as texts through your
--   iPhone, and "rcs" was never a service it could send with.
ALTER TABLE contact_stats ADD COLUMN imessage_year INTEGER;
ALTER TABLE contact_stats ADD COLUMN sms_year INTEGER;
ALTER TABLE contacts ADD COLUMN whatsapp_kept_at TEXT;
UPDATE contact_stats SET service = 'sms' WHERE service = 'rcs';
