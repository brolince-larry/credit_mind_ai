-- Administrators manage staff from the dashboard.
-- A removed account keeps its row, so its name is never reused and old records stay attributable.
ALTER TABLE users ADD COLUMN removed_at timestamptz;
-- set when someone else chose the password; nothing else can be done until the owner replaces it
ALTER TABLE users ADD COLUMN must_change_password boolean NOT NULL DEFAULT false;
