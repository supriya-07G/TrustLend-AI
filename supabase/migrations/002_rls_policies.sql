-- TrustLend AI - Migration 002: Supabase Row Level Security (RLS) Policies
-- Enables RLS on ALL tables in public schema and uses TO authenticated + (select auth.uid()).

ALTER TABLE institutions ENABLE ROW LEVEL SECURITY;
ALTER TABLE institution_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE loan_applications ENABLE ROW LEVEL SECURITY;
ALTER TABLE risk_assessments ENABLE ROW LEVEL SECURITY;
ALTER TABLE loan_offers ENABLE ROW LEVEL SECURITY;
ALTER TABLE authorization_proposals ENABLE ROW LEVEL SECURITY;
ALTER TABLE bank_participations ENABLE ROW LEVEL SECURITY;
ALTER TABLE auditor_advisories ENABLE ROW LEVEL SECURITY;
ALTER TABLE negotiations ENABLE ROW LEVEL SECURITY;
ALTER TABLE disputes ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE repayments ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE event_outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE job_queue ENABLE ROW LEVEL SECURITY;
ALTER TABLE processed_events ENABLE ROW LEVEL SECURITY;

-- Borrowers can view and create their own loan applications
CREATE POLICY borrower_select_own_loans ON loan_applications
    FOR SELECT
    TO authenticated
    USING ((select auth.uid())::text = borrower_id);

CREATE POLICY borrower_insert_own_loans ON loan_applications
    FOR INSERT
    TO authenticated
    WITH CHECK ((select auth.uid())::text = borrower_id);

-- Lenders can view loans assigned to their institution or explicitly shared via bank_participations
CREATE POLICY lender_select_institution_loans ON loan_applications
    FOR SELECT
    TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM institution_memberships m
            WHERE m.user_id = (select auth.uid())::text
              AND m.primary_role = 'lender'
              AND (
                  m.institution_id = loan_applications.issuing_institution_id
                  OR EXISTS (
                      SELECT 1 FROM bank_participations bp
                      WHERE bp.loan_id = loan_applications.loan_id
                        AND bp.institution_id = m.institution_id
                  )
              )
        )
    );

-- Auditors and Admins have read access to loan applications
CREATE POLICY auditor_admin_select_loans ON loan_applications
    FOR SELECT
    TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM institution_memberships m
            WHERE m.user_id = (select auth.uid())::text
              AND m.primary_role IN ('auditor', 'admin')
        )
    );

-- Documents: Borrower owns their docs; issuing bank lender can view; participating banks require explicit grant
CREATE POLICY borrower_select_own_docs ON documents
    FOR SELECT
    TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM loan_applications la
            WHERE la.loan_id = documents.loan_id
              AND la.borrower_id = (select auth.uid())::text
        )
    );

CREATE POLICY issuing_lender_select_docs ON documents
    FOR SELECT
    TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM loan_applications la
            JOIN institution_memberships m ON m.institution_id = la.issuing_institution_id
            WHERE la.loan_id = documents.loan_id
              AND m.user_id = (select auth.uid())::text
              AND m.primary_role = 'lender'
        )
    );

-- Audit events: read-only for authorized borrower, lender, auditor, admin
CREATE POLICY audit_events_select ON audit_events
    FOR SELECT
    TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM loan_applications la
            WHERE la.loan_id = audit_events.loan_id
              AND la.borrower_id = (select auth.uid())::text
        )
        OR EXISTS (
            SELECT 1 FROM institution_memberships m
            WHERE m.user_id = (select auth.uid())::text
              AND m.primary_role IN ('lender', 'auditor', 'admin')
        )
    );
