-- TrustLend AI - Migration 004: Loan Products table + RLS for Platform Administrator

CREATE TABLE IF NOT EXISTS loan_products (
    product_id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(128) NOT NULL,
    min_amount NUMERIC(18, 2) NOT NULL DEFAULT 1000.00 CHECK (min_amount > 0),
    max_amount NUMERIC(18, 2) NOT NULL DEFAULT 500000.00 CHECK (max_amount >= min_amount),
    max_tenure_months INTEGER NOT NULL DEFAULT 60 CHECK (max_tenure_months > 0),
    interest_rate_bps INTEGER NOT NULL DEFAULT 850 CHECK (interest_rate_bps >= 0),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE loan_products ENABLE ROW LEVEL SECURITY;

CREATE POLICY select_loan_products_authenticated ON loan_products
    FOR SELECT TO authenticated USING (true);

INSERT INTO loan_products (product_id, name, min_amount, max_amount, max_tenure_months, interest_rate_bps)
VALUES
  ('prod_micro_wc', 'Micro-Enterprise Working Capital', 5000.00, 250000.00, 36, 850),
  ('prod_edu_demo', 'Student & Skill Demo Credit', 1000.00, 100000.00, 48, 650)
ON CONFLICT (product_id) DO NOTHING;
