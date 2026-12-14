-- 0035: two more ways people know each other: close friends and acquaintances (with
-- friends, work, family and other). SQLite can't change a CHECK, so the table is rebuilt
-- with the same rows and ids.

CREATE TABLE connections_new (
    id          INTEGER PRIMARY KEY,
    a_id        INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    b_id        INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL CHECK (kind IN ('family', 'friends', 'close', 'work', 'acquaintances', 'other')),
    note        TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (a_id < b_id),
    UNIQUE (a_id, b_id)
);
INSERT INTO connections_new (id, a_id, b_id, kind, note, created_at)
    SELECT id, a_id, b_id, kind, note, created_at FROM connections;
DROP TABLE connections;
ALTER TABLE connections_new RENAME TO connections;
CREATE INDEX idx_connections_b ON connections (b_id);
