-- 0020: calls, read-only, from macOS's call history on this Mac (phone calls through
-- your iPhone, FaceTime audio and video). Times, directions and lengths only: never the
-- name or location columns. One-to-one calls only (group FaceTime credits nobody), matched
-- to contacts by number or email. A call that connected (lasted more than 0 seconds)
-- counts as being in touch: last contact, usual rhythm and Reach out. Missed calls are
-- counted but don't count as being in touch.
-- * call_days: per contact per local day: connected calls you made and got, missed
--   calls (to you), and total seconds.
-- * call_stats: the last connected call, and the last each way (UTC).

CREATE TABLE call_days (
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    day         TEXT NOT NULL,                 -- YYYY-MM-DD, local time
    outgoing    INTEGER NOT NULL DEFAULT 0,    -- connected calls you made
    incoming    INTEGER NOT NULL DEFAULT 0,    -- connected calls to you
    missed      INTEGER NOT NULL DEFAULT 0,    -- calls to you that didn't connect
    seconds     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (contact_id, day)
);

CREATE TABLE call_stats (
    contact_id        INTEGER PRIMARY KEY REFERENCES contacts(id) ON DELETE CASCADE,
    last_call_at      TEXT,
    last_outgoing_at  TEXT,
    last_incoming_at  TEXT,
    synced_at         TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Days you were in touch, any way: a message either way (Messages or WhatsApp), or a call
-- that connected. For the usual rhythm.
CREATE VIEW in_touch_days AS
SELECT contact_id, day FROM all_activity_days WHERE sent > 0 OR received > 0
UNION
SELECT contact_id, day FROM call_days WHERE outgoing > 0 OR incoming > 0;
