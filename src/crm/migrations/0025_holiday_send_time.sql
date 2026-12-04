-- A holiday can have its own send time, e.g. New Year's at 00:00 or Christmas at 08:00.
-- Its messages then go at that time on the day (in the person's time zone if they have
-- one) instead of at the daily run time, and the 9 PM quiet cutoff doesn't apply. Missed
-- by more than 3 hours (the Mac was asleep): it goes the normal way instead.
-- NULL = the daily run time, as before.

ALTER TABLE holidays ADD COLUMN send_at TEXT;   -- HH:MM, 24-hour
