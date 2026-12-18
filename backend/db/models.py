"""SQLAlchemy ORM models using Numeric(18, 2) for all monetary balances."""

from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)

from backend.db.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class InstitutionORM(Base):
    __tablename__ = "institutions"

    institution_id = Column(String(64), primary_key=True)
    name = Column(String(128), nullable=False)
    institution_type = Column(String(32), nullable=False, default="ISSUING_BANK")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class LoanProductORM(Base):
    __tablename__ = "loan_products"

    product_id = Column(String(64), primary_key=True)
    name = Column(String(128), nullable=False)
    min_amount = Column(Numeric(18, 2), nullable=False, default=Decimal("1000.00"))
    max_amount = Column(Numeric(18, 2), nullable=False, default=Decimal("500000.00"))
    max_tenure_months = Column(Integer, nullable=False, default=60)
    interest_rate_bps = Column(Integer, nullable=False, default=850)
    # Negotiation floor: no counter-proposal or offer may go below this rate.
    base_rate_bps = Column(Integer, nullable=True)
    active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class InstitutionMembershipORM(Base):
    __tablename__ = "institution_memberships"
    __table_args__ = (UniqueConstraint("user_id", "institution_id", name="uq_user_inst"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(64), nullable=False, index=True)
    institution_id = Column(String(64), ForeignKey("institutions.institution_id"), nullable=False)
    primary_role = Column(String(32), nullable=False)
    permissions = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class LoanApplicationORM(Base):
    __tablename__ = "loan_applications"

    loan_id = Column(String(64), primary_key=True, index=True)
    borrower_id = Column(String(64), nullable=False, index=True)
    issuing_institution_id = Column(String(64), nullable=False, default="bank_issuing", index=True)
    requested_amount = Column(Numeric(18, 2), nullable=False)
    tenure_months = Column(Integer, nullable=False)
    monthly_income = Column(Numeric(18, 2), nullable=False)
    repayment_history = Column(JSON, nullable=False, default=dict)
    purpose = Column(String(200), nullable=False, default="working_capital")
    product_id = Column(String(64), nullable=True, index=True)
    document_ids = Column(JSON, nullable=False, default=list)
    document_cids = Column(JSON, nullable=False, default=list)
    status = Column(String(32), nullable=False, default="SUBMITTED", index=True)
    internal_state = Column(String(48), nullable=False, default="RISK_ASSESSMENT_PENDING")
    outstanding_balance = Column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    escrow_balance = Column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    decision_reason = Column(Text, nullable=True)
    decided_by = Column(String(64), nullable=True)
    workflow_version = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class RiskAssessmentORM(Base):
    __tablename__ = "risk_assessments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    assessment_id = Column(String(64), nullable=True, index=True)
    loan_id = Column(String(64), ForeignKey("loan_applications.loan_id"), nullable=False, index=True)
    subject_type = Column(String(16), nullable=False, default="BORROWER")  # BORROWER | LENDER
    subject_id = Column(String(64), nullable=True)
    status = Column(String(32), nullable=False, default="COMPLETED")  # COMPLETED | WAITING_FOR_MODEL | FAILED
    risk_category = Column(String(16), nullable=True)
    risk_score = Column(Float, nullable=True)
    model_name = Column(String(64), nullable=True)
    model_version = Column(String(32), nullable=True)
    training_dataset = Column(String(64), nullable=True)
    training_data_type = Column(String(32), nullable=True)
    prediction_target = Column(String(128), nullable=True)
    prediction_horizon = Column(String(32), nullable=True)
    review_threshold = Column(Float, nullable=True)
    review_flag = Column(Boolean, nullable=False, default=False)
    human_review_required = Column(Boolean, nullable=False, default=True)
    calibrated = Column(Boolean, nullable=False, default=True)
    explanation_method = Column(String(64), nullable=True)
    artifact_checksum = Column(String(128), nullable=True)
    disclaimer = Column(Text, nullable=True)
    input_snapshot = Column(JSON, nullable=False, default=dict)
    output_snapshot = Column(JSON, nullable=False, default=dict)
    top_factors = Column(JSON, nullable=False, default=list)
    explanation = Column(Text, nullable=False)
    is_genuine = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class LoanOfferORM(Base):
    __tablename__ = "loan_offers"

    offer_id = Column(String(64), primary_key=True)
    loan_id = Column(String(64), ForeignKey("loan_applications.loan_id"), nullable=False, index=True)
    version = Column(Integer, nullable=False, default=1)
    approved_amount = Column(Numeric(18, 2), nullable=False)
    interest_rate_bps = Column(Integer, nullable=False)
    tenure_months = Column(Integer, nullable=False)
    conditions = Column(JSON, nullable=False, default=list)
    status = Column(String(32), nullable=False, default="PROPOSED")  # PROPOSED | ACCEPTED | SUPERSEDED
    created_by = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class AuthorizationProposalORM(Base):
    __tablename__ = "authorization_proposals"

    proposal_id = Column(String(64), primary_key=True)
    loan_id = Column(String(64), ForeignKey("loan_applications.loan_id"), nullable=False, index=True)
    action_type = Column(String(32), nullable=False)
    version = Column(Integer, nullable=False, default=1)
    maker_id = Column(String(64), nullable=False)
    checker_id = Column(String(64), nullable=True)
    payload = Column(JSON, nullable=False, default=dict)
    proposal_hash = Column(String(128), nullable=False)
    reason = Column(Text, nullable=False)
    checker_reason = Column(Text, nullable=True)
    status = Column(String(32), nullable=False, default="PENDING")  # PENDING | APPROVED | REJECTED | RETURNED | INVALIDATED
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)


class BankParticipationORM(Base):
    __tablename__ = "bank_participations"
    __table_args__ = (UniqueConstraint("loan_id", "institution_id", name="uq_loan_inst_part"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    loan_id = Column(String(64), ForeignKey("loan_applications.loan_id"), nullable=False, index=True)
    institution_id = Column(String(64), nullable=False)
    share_percent = Column(Numeric(5, 2), nullable=False)
    status = Column(String(32), nullable=False, default="PROPOSED")  # PROPOSED | ACCEPTED | DECLINED
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class AuditorAdvisoryORM(Base):
    __tablename__ = "auditor_advisories"

    advisory_id = Column(String(64), primary_key=True)
    loan_id = Column(String(64), ForeignKey("loan_applications.loan_id"), nullable=False, index=True)
    author_id = Column(String(64), nullable=False)
    author_role = Column(String(32), nullable=False)
    recommendation = Column(String(32), nullable=False)
    advisory_text = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class NegotiationORM(Base):
    __tablename__ = "negotiations"

    negotiation_id = Column(String(64), primary_key=True)
    loan_id = Column(String(64), ForeignKey("loan_applications.loan_id"), nullable=False, index=True)
    proposer_id = Column(String(64), nullable=False)
    proposed_amount = Column(Numeric(18, 2), nullable=True)
    proposed_rate_bps = Column(Integer, nullable=True)
    proposed_tenure_months = Column(Integer, nullable=True)
    message = Column(Text, nullable=False)
    status = Column(String(32), nullable=False, default="OPEN")  # OPEN | ACCEPTED | COUNTERED | REJECTED
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class DisputeORM(Base):
    __tablename__ = "disputes"

    dispute_id = Column(String(64), primary_key=True)
    loan_id = Column(String(64), ForeignKey("loan_applications.loan_id"), nullable=False, index=True)
    raised_by = Column(String(64), nullable=False)
    disputed_field = Column(String(64), nullable=True)
    reason = Column(Text, nullable=False)
    status = Column(String(32), nullable=False, default="OPEN")  # OPEN | RESOLVED
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class DocumentRecordORM(Base):
    __tablename__ = "documents"

    document_id = Column(String(64), primary_key=True, index=True)
    loan_id = Column(String(64), ForeignKey("loan_applications.loan_id"), nullable=False, index=True)
    document_type = Column(String(64), nullable=False)
    cid = Column(String(128), nullable=False)
    content_hash = Column(String(128), nullable=False)
    filename = Column(String(256), nullable=False)
    uploaded_by = Column(String(64), nullable=False)
    analysis_json = Column(JSON, nullable=True)
    uploaded_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class RepaymentORM(Base):
    __tablename__ = "repayments"

    repayment_id = Column(String(64), primary_key=True)
    loan_id = Column(String(64), ForeignKey("loan_applications.loan_id"), nullable=False, index=True)
    payer_id = Column(String(64), nullable=False)
    amount = Column(Numeric(18, 2), nullable=False)
    idempotency_key = Column(String(128), nullable=False, unique=True)
    chain_tx_hash = Column(String(128), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class AuditEventORM(Base):
    __tablename__ = "audit_events"

    event_id = Column(String(64), primary_key=True, index=True)
    loan_id = Column(String(64), nullable=False, index=True)
    event_type = Column(String(64), nullable=False)
    actor_id = Column(String(64), nullable=False)
    payload_hash = Column(String(128), nullable=False)
    previous_event_hash = Column(String(128), nullable=False)
    event_hash = Column(String(128), nullable=False)
    chain_tx_hash = Column(String(128), nullable=True)
    timestamp = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class EventOutboxORM(Base):
    __tablename__ = "event_outbox"

    event_id = Column(String(64), primary_key=True)
    event_type = Column(String(64), nullable=False, index=True)
    event_version = Column(Integer, nullable=False, default=1)
    aggregate_id = Column(String(64), nullable=False, index=True)
    correlation_id = Column(String(64), nullable=False)
    payload = Column(JSON, nullable=False, default=dict)
    status = Column(String(24), nullable=False, default="PENDING", index=True)  # PENDING | PUBLISHED
    occurred_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    published_at = Column(DateTime(timezone=True), nullable=True)


class JobQueueORM(Base):
    __tablename__ = "job_queue"
    __table_args__ = (UniqueConstraint("event_id", "queue_name", name="uq_event_queue"),)

    job_id = Column(String(64), primary_key=True)
    queue_name = Column(String(64), nullable=False, index=True)
    event_id = Column(String(64), nullable=False, index=True)
    event_type = Column(String(64), nullable=False)
    correlation_id = Column(String(64), nullable=False)
    payload = Column(JSON, nullable=False, default=dict)
    status = Column(String(24), nullable=False, default="QUEUED", index=True)  # QUEUED | PROCESSING | COMPLETED | DEAD_LETTER
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=5)
    next_run_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)
    lease_expires_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class ProcessedEventORM(Base):
    __tablename__ = "processed_events"
    __table_args__ = (UniqueConstraint("event_id", "consumer_name", name="uq_processed_consumer"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_id = Column(String(64), nullable=False, index=True)
    consumer_name = Column(String(64), nullable=False)
    processed_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class BorrowerCreditLimitORM(Base):
    """Maximum total exposure a borrower may carry across all open loans (INR, Numeric)."""

    __tablename__ = "borrower_credit_limits"

    borrower_id = Column(String(64), primary_key=True)
    limit_amount = Column(Numeric(18, 2), nullable=False)
    updated_by = Column(String(64), nullable=False)
    updated_role = Column(String(32), nullable=False)
    reason = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class BorrowerLimitChangeORM(Base):
    """Append-only history of every limit change (who, when, why, old -> new)."""

    __tablename__ = "borrower_limit_changes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    borrower_id = Column(String(64), nullable=False, index=True)
    old_amount = Column(Numeric(18, 2), nullable=True)
    new_amount = Column(Numeric(18, 2), nullable=False)
    changed_by = Column(String(64), nullable=False)
    changed_role = Column(String(32), nullable=False)
    reason = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class PlatformSettingORM(Base):
    """Admin-tunable runtime settings (e.g. email code lifetime), persisted across restarts."""

    __tablename__ = "platform_settings"

    key = Column(String(64), primary_key=True)
    value = Column(String(256), nullable=False)
    updated_by = Column(String(64), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class PlatformSettingChangeORM(Base):
    """Append-only log of setting changes."""

    __tablename__ = "platform_setting_changes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(64), nullable=False, index=True)
    old_value = Column(String(256), nullable=True)
    new_value = Column(String(256), nullable=False)
    changed_by = Column(String(64), nullable=False)
    reason = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
