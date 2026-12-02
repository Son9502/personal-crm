-- 0016: WhatsApp activity, read-only, from the WhatsApp desktop app's database on this Mac.
-- Counts and times only (never text), one-to-one chats only, matched to contacts by
-- phone number. Kept apart from the Messages tables so reports can show each app; the
-- views below add the two together wherever "in touch" is asked (last contact, usual
-- rhythm, reach-out reminders, "most in touch").
-- * whatsapp_activity_days / whatsapp_activity: like contact_activity_days / contact_activity.
-- * whatsapp_stats: like contact_stats (last sent / received, UTC).

CREATE TABLE whatsapp_activity_days (
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    day         TEXT NOT NULL,                 -- YYYY-MM-DD, local time
    sent        INTEGER NOT NULL DEFAULT 0,
    received    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (contact_id, day)
);

CREATE TABLE whatsapp_activity (
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    month       TEXT NOT NULL,                 -- YYYY-MM
    sent        INTEGER NOT NULL DEFAULT 0,
    received    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (contact_id, month)
);

CREATE TABLE whatsapp_stats (
    contact_id        INTEGER PRIMARY KEY REFERENCES contacts(id) ON DELETE CASCADE,
    last_sent_at      TEXT,
    last_received_at  TEXT,
    synced_at         TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Messages and WhatsApp added together.
CREATE VIEW all_activity_days AS
SELECT contact_id, day, SUM(sent) AS sent, SUM(received) AS received FROM (
    SELECT contact_id, day, sent, received FROM contact_activity_days
    UNION ALL
    SELECT contact_id, day, sent, received FROM whatsapp_activity_days
) GROUP BY contact_id, day;

CREATE VIEW all_activity AS
SELECT contact_id, month, SUM(sent) AS sent, SUM(received) AS received FROM (
    SELECT contact_id, month, sent, received FROM contact_activity
    UNION ALL
    SELECT contact_id, month, sent, received FROM whatsapp_activity
) GROUP BY contact_id, month;

-- The latest of either app (MAX over rows skips NULLs, unlike MAX(a, b)).
CREATE VIEW all_stats AS
SELECT contact_id, MAX(last_sent_at) AS last_sent_at, MAX(last_received_at) AS last_received_at
FROM (
    SELECT contact_id, last_sent_at, last_received_at FROM contact_stats
    UNION ALL
    SELECT contact_id, last_sent_at, last_received_at FROM whatsapp_stats
) GROUP BY contact_id;
