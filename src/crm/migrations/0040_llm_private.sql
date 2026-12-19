-- 0040: contacts.llm_private: leave their about line, reminders and recent touches out of
-- what the local model is told (Improve → Personalize, and rewording default drafts).
-- Their name, family and how you met can still be used.
ALTER TABLE contacts ADD COLUMN llm_private INTEGER NOT NULL DEFAULT 0 CHECK (llm_private IN (0, 1));
