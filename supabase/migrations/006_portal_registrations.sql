CREATE TABLE IF NOT EXISTS portal_registrations (
  email varchar(254) PRIMARY KEY,
  user_id varchar(64) UNIQUE NOT NULL,
  name varchar(80) NOT NULL,
  role varchar(16) NOT NULL CHECK (role IN ('borrower','lender','auditor','admin')),
  salt bytea NOT NULL,
  password_hash bytea NOT NULL,
  active boolean NOT NULL DEFAULT false
);
ALTER TABLE portal_registrations ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON portal_registrations FROM PUBLIC, anon, authenticated;
