-- 0018: pairs of contacts you said aren't the same person, so "Find duplicates" stops
-- suggesting them. Always stored with the smaller id first. Merging or removing either
-- contact removes the pair.

CREATE TABLE not_duplicates (
    a           INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    b           INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (a, b),
    CHECK (a < b)
);
