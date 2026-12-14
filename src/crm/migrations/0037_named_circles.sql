-- 0037: circles you name yourself ("Uni friends", "Book club"), with whoever you put in
-- them. They show on the connections graph beside the circles it finds on its own.

CREATE TABLE named_circles (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE named_circle_members (
    circle_id   INTEGER NOT NULL REFERENCES named_circles(id) ON DELETE CASCADE,
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    added_at    TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (circle_id, contact_id)
);
CREATE INDEX idx_named_circle_members_contact ON named_circle_members (contact_id);
