"""Frozen shared Pydantic schemas for TrustLend AI (P1/P2/P3 contract)."""

from datetime import datetime
from enum import Enum
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class Role(str, Enum):
    BORROWER = "borrower"
    LENDER = "lender"
    AUDITOR = "auditor"
    ADMIN = "admin"


class LoanStatus(str, Enum):
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    ACTIVE = "ACTIVE"
    CLOSED = "CLOSED"
    DISPUTED = "DISPUTED"


class RiskCategory(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class ValidationStatus(str, Enum):
    VALID = "VALID"
    MISMATCH = "MISMATCH"
    INCOMPLETE = "INCOMPLETE"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"


class UserContext(BaseModel):
    user_id: str
    role: Role
    institution_id: Optional[str] = None
    verified_identity: bool = True


class RepaymentHistoryInput(BaseModel):
    on_time_payments: int = Field(ge=0, default=12)
    late_payments: int = Field(ge=0, default=0)
    existing_debt: float = Field(ge=0, default=0.0)
    credit_history_months: int = Field(ge=0, default=24)


class LoanApplicationCreate(BaseModel):
    requested_amount: float = Field(gt=0)
    tenure_months: int = Field(gt=0, le=360)
    monthly_income: float = Field(gt=0)
    repayment_history: RepaymentHistoryInput = Field(default_factory=RepaymentHistoryInput)
    purpose: str = Field(default="working_capital", max_length=200)


class LoanApplicationResponse(BaseModel):
    loan_id: str
    borrower_id: str
    requested_amount: float
    tenure_months: int
    monthly_income: float
    repayment_history: dict[str, Any]
    document_ids: list[str] = Field(default_factory=list)
    document_cids: list[str] = Field(default_factory=list)
    status: LoanStatus
    outstanding_balance: float = 0.0
    decision_reason: Optional[str] = None
    created_at: datetime


class TopFactor(BaseModel):
    feature: str
    importance_or_contribution: float
    direction: Literal["increases_risk", "decreases_risk"]


class MLPredictionResponse(BaseModel):
    loan_id: str
    risk_category: RiskCategory
    risk_score: float = Field(ge=0.0, le=100.0)
    model_name: str
    model_version: str
    top_factors: list[TopFactor]
    explanation: str
    disclaimer: str = "demo risk indication only"


class EvidenceItem(BaseModel):
    field: str
    page: int = 1
    quote: str


class DocumentIntelligenceResponse(BaseModel):
    document_id: str
    loan_id: str
    document_type: str
    extracted_fields: dict[str, Any]
    evidence: list[EvidenceItem]
    confidence: float
    missing_fields: list[str]
    validation_status: ValidationStatus
    discrepancies: list[str]
    summary: str


class DocumentReference(BaseModel):
    loan_id: str
    document_id: str
    document_type: str
    cid: str
    content_hash: str
    filename: str
    uploaded_by: str
    uploaded_at: datetime


class ChainActionResult(BaseModel):
    success: bool
    action: str
    loan_id: str
    transaction_hash: Optional[str] = None
    contract_address: Optional[str] = None
    block_number: Optional[int] = None
    error_code: Optional[str] = None
    message: str


class AuditEvent(BaseModel):
    event_id: str
    loan_id: str
    event_type: str
    actor_id: str
    timestamp: datetime
    payload_hash: str
    previous_event_hash: str
    event_hash: str
    chain_tx_hash: Optional[str] = None


class DecisionRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    reason: str = Field(min_length=3, max_length=500)


class DisburseRequest(BaseModel):
    escrow_funded: bool = True


class RepaymentRequest(BaseModel):
    amount: float = Field(gt=0)
