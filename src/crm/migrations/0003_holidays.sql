-- 0003: holidays live in the database instead of a hard-coded list.
-- * holidays: one row per holiday, with one of three date rules:
--     fixed   - same month and day every year (Christmas: 12-25)
--     weekday - nth weekday of a month (Thanksgiving: 4th Thursday of November)
--     listed  - a date listed per year in holiday_dates (Easter, Lunar New Year)
-- * occasions.holiday_id: which holiday a holiday occasion follows. For those rows,
--   occasions.month/day are only a placeholder (the holiday decides the date).
-- * Existing holiday occasions are linked by name. A name not in the seed list becomes
--   a fixed holiday on the date the occasion already had.

CREATE TABLE holidays (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    rule        TEXT NOT NULL CHECK (rule IN ('fixed', 'weekday', 'listed')),
    month       INTEGER CHECK (month BETWEEN 1 AND 12),   -- fixed, weekday
    day         INTEGER CHECK (day BETWEEN 1 AND 31),     -- fixed
    weekday     INTEGER CHECK (weekday BETWEEN 0 AND 6),  -- weekday rule: 0 = Monday
    nth         INTEGER CHECK (nth IN (1, 2, 3, 4, -1)),  -- weekday rule: -1 = last
    greeting    TEXT,                                     -- e.g. "Merry Christmas"; NULL = "Happy <name>"
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK ((rule = 'fixed' AND month IS NOT NULL AND day IS NOT NULL)
        OR (rule = 'weekday' AND month IS NOT NULL AND weekday IS NOT NULL AND nth IS NOT NULL)
        OR rule = 'listed')
);

CREATE TABLE holiday_dates (
    holiday_id  INTEGER NOT NULL REFERENCES holidays(id) ON DELETE CASCADE,
    year        INTEGER NOT NULL,
    month       INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
    day         INTEGER NOT NULL CHECK (day BETWEEN 1 AND 31),
    PRIMARY KEY (holiday_id, year)
);

INSERT INTO holidays (name, rule, month, day, greeting) VALUES
    ('New Year', 'fixed', 1, 1, 'Happy New Year'),
    ('Valentine''s Day', 'fixed', 2, 14, NULL),
    ('Independence Day', 'fixed', 7, 4, 'Happy Fourth of July'),
    ('Halloween', 'fixed', 10, 31, NULL),
    ('Christmas Eve', 'fixed', 12, 24, 'Merry Christmas Eve'),
    ('Christmas', 'fixed', 12, 25, 'Merry Christmas'),
    ('New Year''s Eve', 'fixed', 12, 31, 'Happy New Year''s Eve');

INSERT INTO holidays (name, rule, month, weekday, nth) VALUES
    ('Mother''s Day', 'weekday', 5, 6, 2),   -- 2nd Sunday of May (US)
    ('Father''s Day', 'weekday', 6, 6, 3),   -- 3rd Sunday of June (US)
    ('Thanksgiving', 'weekday', 11, 3, 4);   -- 4th Thursday of November (US)

INSERT INTO holidays (name, rule) VALUES ('Easter', 'listed'), ('Lunar New Year', 'listed');

INSERT INTO holiday_dates (holiday_id, year, month, day)
SELECT h.id, d.column1, d.column2, d.column3
FROM holidays h, (VALUES
    (2026, 4, 5), (2027, 3, 28), (2028, 4, 16), (2029, 4, 1), (2030, 4, 21),
    (2031, 4, 13), (2032, 3, 28), (2033, 4, 17), (2034, 4, 9), (2035, 3, 25)) d
WHERE h.name = 'Easter';

INSERT INTO holiday_dates (holiday_id, year, month, day)
SELECT h.id, d.column1, d.column2, d.column3
FROM holidays h, (VALUES
    (2026, 2, 17), (2027, 2, 6), (2028, 1, 26), (2029, 2, 13), (2030, 2, 3)) d
WHERE h.name = 'Lunar New Year';

INSERT OR IGNORE INTO holidays (name, rule, month, day)
SELECT label, 'fixed', MIN(month), MIN(day) FROM occasions WHERE kind = 'holiday' GROUP BY label;

ALTER TABLE occasions ADD COLUMN holiday_id INTEGER REFERENCES holidays(id) ON DELETE CASCADE;

UPDATE occasions SET holiday_id = (SELECT h.id FROM holidays h WHERE h.name = occasions.label)
WHERE kind = 'holiday';

CREATE INDEX IF NOT EXISTS idx_occasions_holiday ON occasions (holiday_id);
