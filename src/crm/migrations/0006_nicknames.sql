-- 0006: contacts.nickname, what you call them ("Rob" for Robert Smith). {first} in
-- messages uses it when set, else the first word of the name.

ALTER TABLE contacts ADD COLUMN nickname TEXT;
