-- 0015: approving by replying to the digest text.
-- * digests: each digest texted to you, with what it listed. A reply can only approve a
--   draft a recent digest showed you, and only while its text is unchanged (body_hash).
-- * replies: each reply already acted on (by Messages' message guid, so it's never acted
--   on twice), with the command it was read as and what happened. The reply's own text
--   isn't stored: only the parsed command ("approve 4 5").

CREATE TABLE digests (
    id          INTEGER PRIMARY KEY,
    sent_at     TEXT NOT NULL DEFAULT (datetime('now')),   -- UTC
    handle      TEXT NOT NULL,                             -- who it went to (CRM_MY_HANDLE)
    drafts      TEXT NOT NULL DEFAULT '{}'                 -- JSON {outbox id: body hash}
);
CREATE INDEX idx_digests_sent ON digests (sent_at);

CREATE TABLE replies (
    id          INTEGER PRIMARY KEY,
    message_guid TEXT NOT NULL UNIQUE,
    received_at TEXT NOT NULL,                             -- UTC, from Messages
    command     TEXT NOT NULL,                             -- e.g. "approve 4 5"
    result      TEXT NOT NULL,                             -- what was done, or why not
    handled_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
