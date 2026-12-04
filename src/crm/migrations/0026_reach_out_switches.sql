-- Turning reach-out reminders ("it's been a while with …") off for everyone with a tag,
-- e.g. coworkers. People with their own interval still get theirs. (The switch for
-- everyone is a setting, reach_out, in the preferences table.)

ALTER TABLE tags ADD COLUMN reach_out INTEGER NOT NULL DEFAULT 1;   -- 0 = no reach-out reminders
