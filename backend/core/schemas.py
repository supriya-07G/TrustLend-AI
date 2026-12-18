"""Frozen shared Pydantic schemas + full P1 domain schemas for TrustLend AI."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class Role(str, Enum):
    BORROWER = "borrower"
    LENDER = "lender"
    AUDITOR = "auditor"
    ADMIN = "admin"


class InstitutionRole(str, Enum):
    ISSUING_OFFICER = "issuing_officer"
    PARTICIPATING_OFFICER = "participating_officer"
    MAKER = "maker"
    CHECKER = "checker"
    ML_VALIDATOR = "ml_validator"


class LoanStatus(str, Enum):
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    ACTIVE = "ACTIVE"
    CLOSED = "CLOSED"
    DISPUTED = "DISPUTED"


class InternalWorkflowState(str, Enum):
    RISK_ASSESSMENT_PENDING = "RISK_ASSESSMENT_PENDING"
    WAITING_FOR_MODEL = "WAITING_FOR_MODEL"
    DOCUMENT_REVIEW_PENDING = "DOCUMENT_REVIEW_PENDING"
    MAKER_PROPOSED = "MAKER_PROPOSED"
    CHECKER_PENDING = "CHECKER_PENDING"
    OFFER_PENDING = "OFFER_PENDING"
    AGREEMENT_ACCEPTED = "AGREEMENT_ACCEPTED"
    ESCROW_PENDING = "ESCROW_PENDING"
    ESCROW_FUNDED = "ESCROW_FUNDED"
    TECHNICAL_HOLD = "TECHNICAL_HOLD"
    NEGOTIATING = "NEGOTIATING"
    DISBURSEMENT_PENDING = "DISBURSEMENT_PENDING"
    REPAYING = "REPAYING"
    WITHDRAWAL_REVIEW = "WITHDRAWAL_REVIEW"
    COMPLETED = "COMPLETED"
    REJECTED = "REJECTED"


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
    institution_permissions: list[str] = Field(default_factory=list)
    verified_identity: bool = True


class RepaymentHistoryInput(BaseModel):
    on_time_payments: int = Field(ge=0, default=12)
    late_payments: int = Field(ge=0, default=0)
    existing_debt: Decimal = Field(ge=Decimal("0"), default=Decimal("0.00"))
    credit_history_months: int = Field(ge=0, default=24)
    # V3 Raw Household Financial Fields (INR monthly/annual distinction preserved)
    annual_income: Optional[Decimal] = Field(default=None, gt=Decimal("0"))
    essential_monthly_expenditure: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    existing_monthly_emi: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    emergency_savings: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    proposed_emi: Optional[Decimal] = Field(default=None, gt=Decimal("0"))
    interest_rate_annual: Optional[float] = Field(default=None, gt=0.0, le=1.0)
    requested_goods_price: Optional[Decimal] = Field(default=None, gt=Decimal("0"))
    historical_income_variability: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    prior_credit_count: Optional[int] = Field(default=None, ge=0)
    active_credit_count: Optional[int] = Field(default=None, ge=0)
    max_overdue_days: Optional[float] = Field(default=None, ge=0.0)
    late_payment_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    paid_installment_count: Optional[int] = Field(default=None, ge=0)
    bureau_delinquent_month_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    previous_refusal_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    pos_mean_days_past_due: Optional[float] = Field(default=None, ge=0.0)
    card_mean_utilization: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    mean_payment_delay: Optional[float] = Field(default=None, ge=0.0)


class LoanApplicationCreate(BaseModel):
    requested_amount: Decimal = Field(gt=Decimal("0"))
    tenure_months: int = Field(gt=0, le=360)
    monthly_income: Decimal = Field(gt=Decimal("0"))
    repayment_history: RepaymentHistoryInput = Field(default_factory=RepaymentHistoryInput)
    purpose: str = Field(default="working_capital", max_length=200)
    issuing_institution_id: str = Field(default="bank_issuing", max_length=64)
    product_id: Optional[str] = Field(default=None, max_length=64)


class LoanApplicationResponse(BaseModel):
    loan_id: str
    borrower_id: str
    issuing_institution_id: str
    requested_amount: Decimal
    tenure_months: int
    monthly_income: Decimal
    repayment_history: dict[str, Any]
    purpose: str = "working_capital"
    document_ids: list[str] = Field(default_factory=list)
    document_cids: list[str] = Field(default_factory=list)
    status: LoanStatus
    internal_state: InternalWorkflowState
    stage: str = "SUBMITTED"
    outstanding_balance: Decimal = Decimal("0.00")
    balance: Decimal = Decimal("0.00")
    decision_reason: Optional[str] = None
    reason: Optional[str] = None
    risk: Optional[dict[str, Any]] = None
    documents: list[dict[str, Any]] = Field(default_factory=list)
    events: list[dict[str, Any]] = Field(default_factory=list)
    workflow_version: int = 1
    created_at: datetime


class TopFactor(BaseModel):
    feature: str
    importance_or_contribution: float
    delta_probability: Optional[float] = None
    direction: Literal["increases_risk", "decreases_risk"]


class MLPredictionResponse(BaseModel):
    assessment_id: Optional[str] = None
    assessment_type: str = "borrower"
    loan_id: str
    risk_category: RiskCategory
    risk_score: float = Field(ge=0.0, le=100.0)
    risk_probability: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    risk_score_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    model_name: str
    model_version: str
    training_dataset: str = "SIHCR-V1"
    training_data_type: str = "synthetic_indian"
    prediction_target: str = "Simulated >=90 DPD within 12 months"
    prediction_horizon: str = "12 months"
    review_threshold: Optional[float] = None
    review_flag: bool = False
    human_review_required: bool = True
    calibrated: bool = True
    explanation_method: str = "baseline_replacement_sensitivity"
    top_factors: list[TopFactor] = Field(default_factory=list)
    explanation: str
    artifact_checksum: Optional[str] = None
    assessment_timestamp: Optional[datetime] = None
    disclaimer: str = "Synthetic simulation only; not validated for real Indian lending."
    is_genuine: bool = True


class LenderRiskPredictionResponse(BaseModel):
    assessment_id: Optional[str] = None
    assessment_type: str = "lender"
    institution_id: str
    risk_category: RiskCategory
    risk_score: float = Field(ge=0.0, le=100.0)
    risk_probability: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    risk_score_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    model_name: str
    model_version: str
    training_dataset: str = "SIFIR-V1"
    training_data_type: str = "synthetic_indian"
    prediction_target: str = "Simulated institutional distress within 4 quarters"
    prediction_horizon: str = "4 quarters"
    review_threshold: Optional[float] = None
    review_flag: bool = False
    human_review_required: bool = True
    calibrated: bool = True
    explanation_method: str = "baseline_replacement_sensitivity"
    top_factors: list[TopFactor] = Field(default_factory=list)
    explanation: str
    artifact_checksum: Optional[str] = None
    assessment_timestamp: Optional[datetime] = None
    disclaimer: str = "Synthetic simulation only; not validated for real Indian lending."
    is_genuine: bool = True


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


class OfferCreateRequest(BaseModel):
    approved_amount: Decimal = Field(gt=Decimal("0"))
    interest_rate_bps: int = Field(ge=0, le=10000)
    tenure_months: int = Field(gt=0, le=360)
    conditions: list[str] = Field(default_factory=list)


class AuthorizationProposeRequest(BaseModel):
    action_type: Literal["LOAN_APPROVAL", "LOAN_REJECTION", "DISBURSEMENT", "AMENDMENT", "REFUND"]
    payload: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(min_length=3, max_length=500)


class AuthorizationReviewRequest(BaseModel):
    proposal_id: str
    decision: Literal["APPROVED", "REJECTED", "RETURNED"]
    reason: str = Field(min_length=3, max_length=500)


class EscrowFundRequest(BaseModel):
    amount: Decimal = Field(gt=Decimal("0"))
    idempotency_key: str = Field(min_length=4, max_length=128)


class DisburseRequest(BaseModel):
    idempotency_key: str = Field(default="disburse-default", min_length=4, max_length=128)


class RepaymentRequest(BaseModel):
    amount: Decimal = Field(gt=Decimal("0"))
    idempotency_key: Optional[str] = Field(default=None, min_length=4, max_length=128)


class DisputeCreateRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    disputed_field: Optional[str] = None


class DisputeResolveRequest(BaseModel):
    resolution: str = Field(min_length=3, max_length=500)


class NegotiationCreateRequest(BaseModel):
    proposed_amount: Optional[Decimal] = Field(default=None, gt=Decimal("0"))
    proposed_rate_bps: Optional[int] = Field(default=None, ge=0, le=10000)
    proposed_tenure_months: Optional[int] = Field(default=None, gt=0, le=360)
    message: str = Field(min_length=3, max_length=500)


class NegotiationRespondRequest(BaseModel):
    negotiation_id: str
    action: Literal["ACCEPT", "COUNTER", "REJECT"]
    message: str = Field(min_length=2, max_length=500)


class WithdrawRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class AdvisoryCreateRequest(BaseModel):
    advisory_text: str = Field(min_length=3, max_length=1000)
    recommendation: Literal["PROCEED", "HOLD", "REQUEST_EVIDENCE"]


class ParticipationAllocationRequest(BaseModel):
    institution_id: str
    share_percent: Decimal = Field(gt=Decimal("0"), le=Decimal("100"))
