-- 0032: events: a party, a dinner, a wedding. Where you were and who you saw or met there.
-- * events: what, which day, and optionally where and your notes. calendar_uid is set when
--   it came from the Calendar app, so importing again doesn't add it twice.
-- * event_people: who was there. met = 1 when you met them there for the first time;
--   note: a line about them at this event ("talked about her new job").
-- Being at an event with someone counts as being in touch (like a logged catch-up).

CREATE TABLE events (
    id            INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,
    day           TEXT NOT NULL,                -- YYYY-MM-DD
    place         TEXT,
    notes         TEXT,
    calendar_uid  TEXT UNIQUE,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX idx_events_day ON events (day);

CREATE TABLE event_people (
    event_id    INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    contact_id  INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    met         INTEGER NOT NULL DEFAULT 0 CHECK (met IN (0, 1)),
    note        TEXT,
    PRIMARY KEY (event_id, contact_id)
);
CREATE INDEX idx_event_people_contact ON event_people (contact_id);
