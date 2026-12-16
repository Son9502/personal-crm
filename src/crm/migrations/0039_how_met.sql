-- 0039: how you met someone, beyond who introduced you (0034's met_through, met_note and
-- met_event_id): where (met_place, "UW", "a conference in Austin") and when (met_on:
-- "2019", "2019-06" or "2019-06-14", as precise as you remember). Either can be set with
-- nobody introducing you. Stays here, like the rest of connections.

ALTER TABLE contacts ADD COLUMN met_place TEXT;
ALTER TABLE contacts ADD COLUMN met_on TEXT;
