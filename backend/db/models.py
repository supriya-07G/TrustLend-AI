"""SQLAlchemy ORM models for TrustLend AI."""

from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Float, Integer, JSON, String, Text

from backend.db.database import Base


def _utcnow():
    return datetime.now(timezone.utc)


class LoanApplicationORM(Base):
    __tablename__ = "loan_applications"

    loan_id = Column(String(64), primary_key=True, index=True)
    borrower_id = Column(String(64), nullable=False, index=True)
    requested_amount = Column(Float, nullable=False)
    tenure_months = Column(Integer, nullable=False)
    monthly_income = Column(Float, nullable=False)
    repayment_history = Column(JSON, nullable=False, default=dict)
    purpose = Column(String(200), nullable=False, default="working_capital")
    document_ids = Column(JSON, nullable=False, default=list)
    document_cids = Column(JSON, nullable=False, default=list)
    status = Column(String(32), nullable=False, default="SUBMITTED")
    outstanding_balance = Column(Float, nullable=False, default=0.0)
    decision_reason = Column(Text, nullable=True)
    decided_by = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class RiskAssessmentORM(Base):
    __tablename__ = "risk_assessments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    loan_id = Column(String(64), nullable=False, index=True)
    risk_category = Column(String(16), nullable=False)
    risk_score = Column(Float, nullable=False)
    model_name = Column(String(64), nullable=False)
    model_version = Column(String(32), nullable=False)
    top_factors = Column(JSON, nullable=False, default=list)
    explanation = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class DocumentRecordORM(Base):
    __tablename__ = "documents"

    document_id = Column(String(64), primary_key=True, index=True)
    loan_id = Column(String(64), nullable=False, index=True)
    document_type = Column(String(64), nullable=False)
    cid = Column(String(128), nullable=False)
    content_hash = Column(String(128), nullable=False)
    filename = Column(String(256), nullable=False)
    uploaded_by = Column(String(64), nullable=False)
    analysis_json = Column(JSON, nullable=True)
    uploaded_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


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
