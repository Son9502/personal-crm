-- 0045: labels on events (Work, Family, Wedding), to sort and find them. An event's own
-- words, not contact tags: a label does nothing for the people there. The same label on
-- several events is kept in one spelling (the first one used).

CREATE TABLE event_labels (
    event_id  INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    label     TEXT NOT NULL COLLATE NOCASE,
    PRIMARY KEY (event_id, label)
);
CREATE INDEX idx_event_labels_label ON event_labels (label);
