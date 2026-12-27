-- Ask Carmen: answers you marked "Not right?", kept on this Mac to look at later.
CREATE TABLE ask_feedback (
    id          INTEGER PRIMARY KEY,
    question    TEXT NOT NULL,
    answer      TEXT NOT NULL,
    looked_up   TEXT NOT NULL DEFAULT '[]',   -- JSON: what it looked up, and what came back
    model       TEXT,
    note        TEXT,                          -- what you said was wrong, if anything
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
