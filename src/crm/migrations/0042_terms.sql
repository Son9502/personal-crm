-- What you call someone ("bro", "sis", "queen"): a few words, comma-separated. {term} in a
-- message becomes one of them (a different one on different dates). Set by you, never guessed.
ALTER TABLE contacts ADD COLUMN terms TEXT;
