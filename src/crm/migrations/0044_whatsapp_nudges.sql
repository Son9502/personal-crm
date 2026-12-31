-- WhatsApp nudges (nudges.py): when Carmen texted you that this WhatsApp message was due,
-- so it's only texted once. NULL: not nudged (no nudge for it, or not yet).
ALTER TABLE outbox ADD COLUMN nudged_at TEXT;
