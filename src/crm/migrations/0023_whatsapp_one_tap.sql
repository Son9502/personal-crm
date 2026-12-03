-- One-tap send on WhatsApp.
-- * contacts.send_via: 'messages' (the daily run sends through Messages, as before) or
--   'whatsapp': approved messages wait in a "To send on WhatsApp" list from their day, each
--   with a link that opens WhatsApp with the message filled in. You press send.
-- * outbox.sent_via: NULL for Messages; 'whatsapp' when you marked it sent there. Those
--   are never checked against Messages (crm verify).

ALTER TABLE contacts ADD COLUMN send_via TEXT NOT NULL DEFAULT 'messages'
    CHECK (send_via IN ('messages', 'whatsapp'));
ALTER TABLE outbox ADD COLUMN sent_via TEXT CHECK (sent_via IN ('whatsapp'));
