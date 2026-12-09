-- A holiday's send time is spread out like the daily run (the send_spread setting): with
-- Christmas at 18:00 and a 30-minute spread, each person gets theirs at their own minute
-- between 18:00 and 18:30 (their time, if they have a time zone). send_exact = 1 sends
-- them all at exactly that time instead (New Year's at midnight). A message's own send
-- time is always exact.
-- Holidays that already have a send time keep going at exactly that time.

ALTER TABLE holidays ADD COLUMN send_exact INTEGER NOT NULL DEFAULT 0;
UPDATE holidays SET send_exact = 1 WHERE send_at IS NOT NULL;
