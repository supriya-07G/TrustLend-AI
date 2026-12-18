-- TrustLend AI - Migration 003: Covering Foreign-Key Indexes & Consolidated RLS Policies

-- 1. Covering indexes for foreign keys
CREATE INDEX IF NOT EXISTS idx_auditor_advisories_loan ON auditor_advisories(loan_id);
CREATE INDEX IF NOT EXISTS idx_auth_proposals_loan ON authorization_proposals(loan_id);
CREATE INDEX IF NOT EXISTS idx_disputes_loan ON disputes(loan_id);
CREATE INDEX IF NOT EXISTS idx_documents_loan ON documents(loan_id);
CREATE INDEX IF NOT EXISTS idx_inst_memberships_inst ON institution_memberships(institution_id);
CREATE INDEX IF NOT EXISTS idx_loan_offers_loan ON loan_offers(loan_id);
CREATE INDEX IF NOT EXISTS idx_negotiations_loan ON negotiations(loan_id);
CREATE INDEX IF NOT EXISTS idx_repayments_loan ON repayments(loan_id);

-- 2. Consolidate multiple permissive SELECT policies into single policies
DROP POLICY IF EXISTS borrower_select_own_loans ON loan_applications;
DROP POLICY IF EXISTS lender_select_institution_loans ON loan_applications;
DROP POLICY IF EXISTS auditor_admin_select_loans ON loan_applications;

CREATE POLICY select_authorized_loans ON loan_applications
    FOR SELECT
    TO authenticated
    USING (
        (select auth.uid())::text = borrower_id
        OR EXISTS (
            SELECT 1 FROM institution_memberships m
            WHERE m.user_id = (select auth.uid())::text
              AND (
                  m.primary_role IN ('auditor', 'admin')
                  OR (
                      m.primary_role = 'lender'
                      AND (
                          m.institution_id = loan_applications.issuing_institution_id
                          OR EXISTS (
                              SELECT 1 FROM bank_participations bp
                              WHERE bp.loan_id = loan_applications.loan_id
                                AND bp.institution_id = m.institution_id
                          )
                      )
                  )
              )
        )
    );

DROP POLICY IF EXISTS borrower_select_own_docs ON documents;
DROP POLICY IF EXISTS issuing_lender_select_docs ON documents;

CREATE POLICY select_authorized_docs ON documents
    FOR SELECT
    TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM loan_applications la
            WHERE la.loan_id = documents.loan_id
              AND (
                  la.borrower_id = (select auth.uid())::text
                  OR EXISTS (
                      SELECT 1 FROM institution_memberships m
                      WHERE m.user_id = (select auth.uid())::text
                        AND (
                            m.primary_role IN ('auditor', 'admin')
                            OR (m.primary_role = 'lender' AND m.institution_id = la.issuing_institution_id)
                        )
                  )
              )
        )
    );

-- 3. Explicit policies for remaining domain & internal queue tables
CREATE POLICY select_institutions_authenticated ON institutions
    FOR SELECT TO authenticated USING (true);

CREATE POLICY select_own_memberships ON institution_memberships
    FOR SELECT TO authenticated USING ((select auth.uid())::text = user_id);

CREATE POLICY select_authorized_risk ON risk_assessments
    FOR SELECT TO authenticated
    USING (EXISTS (SELECT 1 FROM loan_applications la WHERE la.loan_id = risk_assessments.loan_id));

CREATE POLICY select_authorized_offers ON loan_offers
    FOR SELECT TO authenticated
    USING (EXISTS (SELECT 1 FROM loan_applications la WHERE la.loan_id = loan_offers.loan_id));

CREATE POLICY select_authorized_proposals ON authorization_proposals
    FOR SELECT TO authenticated
    USING (EXISTS (SELECT 1 FROM loan_applications la WHERE la.loan_id = authorization_proposals.loan_id));

CREATE POLICY select_authorized_participations ON bank_participations
    FOR SELECT TO authenticated
    USING (EXISTS (SELECT 1 FROM loan_applications la WHERE la.loan_id = bank_participations.loan_id));

CREATE POLICY select_authorized_advisories ON auditor_advisories
    FOR SELECT TO authenticated
    USING (EXISTS (SELECT 1 FROM loan_applications la WHERE la.loan_id = auditor_advisories.loan_id));

CREATE POLICY select_authorized_negotiations ON negotiations
    FOR SELECT TO authenticated
    USING (EXISTS (SELECT 1 FROM loan_applications la WHERE la.loan_id = negotiations.loan_id));

CREATE POLICY select_authorized_disputes ON disputes
    FOR SELECT TO authenticated
    USING (EXISTS (SELECT 1 FROM loan_applications la WHERE la.loan_id = disputes.loan_id));

CREATE POLICY select_authorized_repayments ON repayments
    FOR SELECT TO authenticated
    USING (EXISTS (SELECT 1 FROM loan_applications la WHERE la.loan_id = repayments.loan_id));

-- Internal event/queue tables: deny direct Data API access (backend Postgres role only)
CREATE POLICY deny_client_event_outbox ON event_outbox
    FOR ALL TO authenticated USING (false) WITH CHECK (false);

CREATE POLICY deny_client_job_queue ON job_queue
    FOR ALL TO authenticated USING (false) WITH CHECK (false);

CREATE POLICY deny_client_processed_events ON processed_events
    FOR ALL TO authenticated USING (false) WITH CHECK (false);
