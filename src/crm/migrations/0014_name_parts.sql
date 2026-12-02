-- 0014: first and last names alongside the full name.
-- Both are optional overrides: when empty, the first name is the first word of the full
-- name and the last name is its last word (for names of two words or more). Filled from a
-- vCard's N field on import, or set with `crm contact edit --first / --last` for names
-- that don't split that way ("Mary Ann Lee", "Ana van der Berg").

ALTER TABLE contacts ADD COLUMN first_name TEXT;
ALTER TABLE contacts ADD COLUMN last_name TEXT;
