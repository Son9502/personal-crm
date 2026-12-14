-- 0034: connections between people, for the connections graph.
-- * contacts.met_through: who introduced you to them (another contact); met_note: where or
--   when ("2021, Jo's birthday"); met_event_id: the event it was at. One per person.
-- * connections: two people who know each other: friends, work, family or other, with an
--   optional note. a_id < b_id, one link per pair. (Partners, parents and children linked
--   under Family show on the graph too, from relations.)
-- * connection_dismissals: "not related" for a suggested pair, so it isn't suggested again.
-- Stays here: never in texts, the digest, the menu bar or exports.

ALTER TABLE contacts ADD COLUMN met_through INTEGER REFERENCES contacts(id) ON DELETE SET NULL;
ALTER TABLE contacts ADD COLUMN met_note TEXT;
ALTER TABLE contacts ADD COLUMN met_event_id INTEGER REFERENCES events(id) ON DELETE SET NULL;

CREATE TABLE connections (
    id          INTEGER PRIMARY KEY,
    a_id        INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    b_id        INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL CHECK (kind IN ('friends', 'work', 'family', 'other')),
    note        TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (a_id < b_id),
    UNIQUE (a_id, b_id)
);
CREATE INDEX idx_connections_b ON connections (b_id);

CREATE TABLE connection_dismissals (
    a_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    b_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    CHECK (a_id < b_id),
    PRIMARY KEY (a_id, b_id)
);
