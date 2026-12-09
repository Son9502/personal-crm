-- A message can have its own send time, e.g. "good luck tonight" at 17:00 or a birthday
-- text at 00:00. It then goes at that time on its day (in the person's time zone if they
-- have one) instead of at the daily run time, and the 9 PM quiet cutoff doesn't apply.
-- Missed by more than 3 hours (the Mac was asleep): it goes the normal way instead.
-- NULL = the holiday's send time if it has one, else the daily run time, as before.

ALTER TABLE outbox ADD COLUMN send_at TEXT;   -- HH:MM, 24-hour
