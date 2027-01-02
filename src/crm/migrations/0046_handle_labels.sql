-- 0046: names for a person's numbers and emails (Mobile, Home, Work, or your own words),
-- like the Contacts app's. Kept by the number or email itself (in the form Messages
-- matches: "+12065550101", emails in lower case), not by where it's stored, so a name
-- stays put when the number becomes the one messages go to, or moves in a merge.

CREATE TABLE handle_labels (
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    handle      TEXT NOT NULL,
    label       TEXT NOT NULL,
    PRIMARY KEY (contact_id, handle)
);
