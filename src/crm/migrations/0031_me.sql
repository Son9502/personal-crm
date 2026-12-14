-- Which contact is you. 1: you (at most one); 0: you said this one isn't; NULL: not
-- decided, so the contact with your own number (CRM_MY_HANDLE) is taken to be you.
-- You get no drafts, reach-out reminders, tidy-up or merge suggestions, and aren't
-- counted in the Report; you can still write to yourself.

ALTER TABLE contacts ADD COLUMN is_me INTEGER;
CREATE UNIQUE INDEX contacts_one_me ON contacts(is_me) WHERE is_me = 1;
