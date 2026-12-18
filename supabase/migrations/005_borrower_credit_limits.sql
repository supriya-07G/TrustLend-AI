-- TrustLend AI - Migration 005: Borrower credit limits + append-only change history

CREATE TABLE IF NOT EXISTS borrower_credit_limits (
    borrower_id VARCHAR(64) PRIMARY KEY,
    limit_amount NUMERIC(18, 2) NOT NULL CHECK (limit_amount >= 0),
    updated_by VARCHAR(64) NOT NULL,
    updated_role VARCHAR(32) NOT NULL CHECK (updated_role IN ('lender', 'admin')),
    reason TEXT NOT NULL CHECK (length(reason) >= 5),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS borrower_limit_changes (
    id BIGSERIAL PRIMARY KEY,
    borrower_id VARCHAR(64) NOT NULL,
    old_amount NUMERIC(18, 2),
    new_amount NUMERIC(18, 2) NOT NULL CHECK (new_amount >= 0),
    changed_by VARCHAR(64) NOT NULL,
    changed_role VARCHAR(32) NOT NULL,
    reason TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_limit_changes_borrower ON borrower_limit_changes (borrower_id, created_at DESC);

ALTER TABLE borrower_credit_limits ENABLE ROW LEVEL SECURITY;
ALTER TABLE borrower_limit_changes ENABLE ROW LEVEL SECURITY;

-- Borrowers read only their own limit; lenders, admins and auditors read all.
CREATE POLICY select_own_or_staff_limit ON borrower_credit_limits FOR SELECT TO authenticated USING (
    borrower_id = auth.uid()::text
    OR (auth.jwt() -> 'app_metadata' ->> 'trustlend_role') IN ('lender', 'admin', 'auditor')
);
CREATE POLICY select_staff_limit_history ON borrower_limit_changes FOR SELECT TO authenticated USING (
    (auth.jwt() -> 'app_metadata' ->> 'trustlend_role') IN ('lender', 'admin', 'auditor')
);
-- Writes go through the API (service role), which enforces role caps and step-up verification.
-- History is append-only: no UPDATE or DELETE policies are granted.

-- Negotiation floor: product base rate; loans remember which product they were applied under.
ALTER TABLE loan_products ADD COLUMN IF NOT EXISTS base_rate_bps INTEGER CHECK (base_rate_bps IS NULL OR (base_rate_bps >= 0 AND base_rate_bps <= interest_rate_bps));
ALTER TABLE loan_applications ADD COLUMN IF NOT EXISTS product_id VARCHAR(64) REFERENCES loan_products(product_id);
CREATE INDEX IF NOT EXISTS idx_loan_applications_product ON loan_applications (product_id);

-- Admin-tunable platform settings (email code lifetime) + append-only change log.
CREATE TABLE IF NOT EXISTS platform_settings (
    key VARCHAR(64) PRIMARY KEY,
    value VARCHAR(256) NOT NULL,
    updated_by VARCHAR(64) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS platform_setting_changes (
    id BIGSERIAL PRIMARY KEY,
    key VARCHAR(64) NOT NULL,
    old_value VARCHAR(256),
    new_value VARCHAR(256) NOT NULL,
    changed_by VARCHAR(64) NOT NULL,
    reason TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE platform_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE platform_setting_changes ENABLE ROW LEVEL SECURITY;
CREATE POLICY select_settings_staff ON platform_settings FOR SELECT TO authenticated USING (
    (auth.jwt() -> 'app_metadata' ->> 'trustlend_role') IN ('admin', 'auditor')
);
CREATE POLICY select_setting_changes_staff ON platform_setting_changes FOR SELECT TO authenticated USING (
    (auth.jwt() -> 'app_metadata' ->> 'trustlend_role') IN ('admin', 'auditor')
);

-- Self-registered borrower accounts (demo portal auth). Passwords only as PBKDF2 salt + hash.
CREATE TABLE IF NOT EXISTS user_accounts (
    user_id VARCHAR(64) PRIMARY KEY,
    email VARCHAR(254) NOT NULL UNIQUE,
    name VARCHAR(80) NOT NULL,
    business_name VARCHAR(120) NOT NULL,
    city VARCHAR(60),
    role VARCHAR(32) NOT NULL DEFAULT 'borrower' CHECK (role = 'borrower'),
    password_salt VARCHAR(64) NOT NULL,
    password_hash VARCHAR(128) NOT NULL,
    email_verified_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE user_accounts ENABLE ROW LEVEL SECURITY;
-- No SELECT policy for end users: only the API (service role) reads password hashes.
