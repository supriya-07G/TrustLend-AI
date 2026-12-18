-- TrustLend AI - Migration 001: Initial PostgreSQL / Supabase Schema
-- Monetary balances use NUMERIC(18, 2) (no floating-point arithmetic).

CREATE TABLE IF NOT EXISTS institutions (
    institution_id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(128) NOT NULL,
    institution_type VARCHAR(32) NOT NULL DEFAULT 'ISSUING_BANK',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS institution_memberships (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(64) NOT NULL,
    institution_id VARCHAR(64) NOT NULL REFERENCES institutions(institution_id),
    primary_role VARCHAR(32) NOT NULL CHECK (primary_role IN ('borrower', 'lender', 'auditor', 'admin')),
    permissions JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_user_inst UNIQUE (user_id, institution_id)
);
CREATE INDEX IF NOT EXISTS idx_inst_memberships_user ON institution_memberships(user_id);

CREATE TABLE IF NOT EXISTS loan_applications (
    loan_id VARCHAR(64) PRIMARY KEY,
    borrower_id VARCHAR(64) NOT NULL,
    issuing_institution_id VARCHAR(64) NOT NULL DEFAULT 'bank_issuing',
    requested_amount NUMERIC(18, 2) NOT NULL CHECK (requested_amount > 0),
    tenure_months INTEGER NOT NULL CHECK (tenure_months > 0 AND tenure_months <= 360),
    monthly_income NUMERIC(18, 2) NOT NULL CHECK (monthly_income > 0),
    repayment_history JSONB NOT NULL DEFAULT '{}'::jsonb,
    purpose VARCHAR(200) NOT NULL DEFAULT 'working_capital',
    document_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    document_cids JSONB NOT NULL DEFAULT '[]'::jsonb,
    status VARCHAR(32) NOT NULL DEFAULT 'SUBMITTED'
        CHECK (status IN ('SUBMITTED', 'UNDER_REVIEW', 'APPROVED', 'REJECTED', 'ACTIVE', 'CLOSED', 'DISPUTED')),
    internal_state VARCHAR(48) NOT NULL DEFAULT 'RISK_ASSESSMENT_PENDING',
    outstanding_balance NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (outstanding_balance >= 0),
    escrow_balance NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (escrow_balance >= 0),
    decision_reason TEXT,
    decided_by VARCHAR(64),
    workflow_version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_loans_borrower ON loan_applications(borrower_id);
CREATE INDEX IF NOT EXISTS idx_loans_inst ON loan_applications(issuing_institution_id);
CREATE INDEX IF NOT EXISTS idx_loans_status ON loan_applications(status);

CREATE TABLE IF NOT EXISTS risk_assessments (
    id SERIAL PRIMARY KEY,
    loan_id VARCHAR(64) NOT NULL REFERENCES loan_applications(loan_id),
    subject_type VARCHAR(16) NOT NULL DEFAULT 'BORROWER' CHECK (subject_type IN ('BORROWER', 'LENDER')),
    status VARCHAR(32) NOT NULL DEFAULT 'COMPLETED' CHECK (status IN ('COMPLETED', 'WAITING_FOR_MODEL')),
    risk_category VARCHAR(16),
    risk_score DOUBLE PRECISION,
    model_name VARCHAR(64),
    model_version VARCHAR(32),
    top_factors JSONB NOT NULL DEFAULT '[]'::jsonb,
    explanation TEXT NOT NULL,
    is_genuine BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_risk_loan ON risk_assessments(loan_id);

CREATE TABLE IF NOT EXISTS loan_offers (
    offer_id VARCHAR(64) PRIMARY KEY,
    loan_id VARCHAR(64) NOT NULL REFERENCES loan_applications(loan_id),
    version INTEGER NOT NULL DEFAULT 1,
    approved_amount NUMERIC(18, 2) NOT NULL CHECK (approved_amount > 0),
    interest_rate_bps INTEGER NOT NULL CHECK (interest_rate_bps >= 0),
    tenure_months INTEGER NOT NULL CHECK (tenure_months > 0),
    conditions JSONB NOT NULL DEFAULT '[]'::jsonb,
    status VARCHAR(32) NOT NULL DEFAULT 'PROPOSED',
    created_by VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS authorization_proposals (
    proposal_id VARCHAR(64) PRIMARY KEY,
    loan_id VARCHAR(64) NOT NULL REFERENCES loan_applications(loan_id),
    action_type VARCHAR(32) NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    maker_id VARCHAR(64) NOT NULL,
    checker_id VARCHAR(64),
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    proposal_hash VARCHAR(128) NOT NULL,
    reason TEXT NOT NULL,
    checker_reason TEXT,
    status VARCHAR(32) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'RETURNED', 'INVALIDATED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reviewed_at TIMESTAMPTZ,
    CONSTRAINT chk_maker_checker_distinct CHECK (checker_id IS NULL OR checker_id <> maker_id)
);

CREATE TABLE IF NOT EXISTS bank_participations (
    id SERIAL PRIMARY KEY,
    loan_id VARCHAR(64) NOT NULL REFERENCES loan_applications(loan_id),
    institution_id VARCHAR(64) NOT NULL,
    share_percent NUMERIC(5, 2) NOT NULL CHECK (share_percent > 0 AND share_percent <= 100),
    status VARCHAR(32) NOT NULL DEFAULT 'PROPOSED',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_loan_inst_part UNIQUE (loan_id, institution_id)
);

CREATE TABLE IF NOT EXISTS auditor_advisories (
    advisory_id VARCHAR(64) PRIMARY KEY,
    loan_id VARCHAR(64) NOT NULL REFERENCES loan_applications(loan_id),
    author_id VARCHAR(64) NOT NULL,
    author_role VARCHAR(32) NOT NULL,
    recommendation VARCHAR(32) NOT NULL,
    advisory_text TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS negotiations (
    negotiation_id VARCHAR(64) PRIMARY KEY,
    loan_id VARCHAR(64) NOT NULL REFERENCES loan_applications(loan_id),
    proposer_id VARCHAR(64) NOT NULL,
    proposed_amount NUMERIC(18, 2),
    proposed_rate_bps INTEGER,
    proposed_tenure_months INTEGER,
    message TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'OPEN',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS disputes (
    dispute_id VARCHAR(64) PRIMARY KEY,
    loan_id VARCHAR(64) NOT NULL REFERENCES loan_applications(loan_id),
    raised_by VARCHAR(64) NOT NULL,
    disputed_field VARCHAR(64),
    reason TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'OPEN',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS documents (
    document_id VARCHAR(64) PRIMARY KEY,
    loan_id VARCHAR(64) NOT NULL REFERENCES loan_applications(loan_id),
    document_type VARCHAR(64) NOT NULL,
    cid VARCHAR(128) NOT NULL,
    content_hash VARCHAR(128) NOT NULL,
    filename VARCHAR(256) NOT NULL,
    uploaded_by VARCHAR(64) NOT NULL,
    analysis_json JSONB,
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS repayments (
    repayment_id VARCHAR(64) PRIMARY KEY,
    loan_id VARCHAR(64) NOT NULL REFERENCES loan_applications(loan_id),
    payer_id VARCHAR(64) NOT NULL,
    amount NUMERIC(18, 2) NOT NULL CHECK (amount > 0),
    idempotency_key VARCHAR(128) NOT NULL UNIQUE,
    chain_tx_hash VARCHAR(128),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_events (
    event_id VARCHAR(64) PRIMARY KEY,
    loan_id VARCHAR(64) NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    actor_id VARCHAR(64) NOT NULL,
    payload_hash VARCHAR(128) NOT NULL,
    previous_event_hash VARCHAR(128) NOT NULL,
    event_hash VARCHAR(128) NOT NULL,
    chain_tx_hash VARCHAR(128),
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_audit_loan ON audit_events(loan_id);

CREATE TABLE IF NOT EXISTS event_outbox (
    event_id VARCHAR(64) PRIMARY KEY,
    event_type VARCHAR(64) NOT NULL,
    event_version INTEGER NOT NULL DEFAULT 1,
    aggregate_id VARCHAR(64) NOT NULL,
    correlation_id VARCHAR(64) NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    published_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_outbox_status ON event_outbox(status);

CREATE TABLE IF NOT EXISTS job_queue (
    job_id VARCHAR(64) PRIMARY KEY,
    queue_name VARCHAR(64) NOT NULL,
    event_id VARCHAR(64) NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    correlation_id VARCHAR(64) NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(24) NOT NULL DEFAULT 'QUEUED',
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 5,
    next_run_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    lease_expires_at TIMESTAMPTZ,
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_event_queue UNIQUE (event_id, queue_name)
);
CREATE INDEX IF NOT EXISTS idx_job_queue_poll ON job_queue(queue_name, status, next_run_at);

CREATE TABLE IF NOT EXISTS processed_events (
    id SERIAL PRIMARY KEY,
    event_id VARCHAR(64) NOT NULL,
    consumer_name VARCHAR(64) NOT NULL,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_processed_consumer UNIQUE (event_id, consumer_name)
);
