"""Core lending, maker-checker, credit-share authorization, and financial safety checks."""

import hashlib
import json
from decimal import Decimal
from typing import Any
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.schemas import Role, UserContext
from backend.db.models import (
    AuthorizationProposalORM,
    BankParticipationORM,
    DisputeORM,
    LoanApplicationORM,
    LoanOfferORM,
    RiskAssessmentORM,
)


def compute_proposal_hash(loan_id: str, action_type: str, version: int, payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        {"loan_id": loan_id, "action_type": action_type, "version": version, "payload": payload},
        sort_keys=True,
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def assert_loan_access(db: Session, loan: LoanApplicationORM, user: UserContext) -> None:
    """Enforce resource-level and institution-scoped access (RBAC + ABAC)."""
    if user.role in (Role.ADMIN, Role.AUDITOR):
        return
    if user.role == Role.BORROWER:
        if loan.borrower_id != user.user_id:
            raise HTTPException(status_code=403, detail="Cannot access another borrower's loan")
        return
    if user.role == Role.LENDER:
        if loan.issuing_institution_id == user.institution_id:
            return
        part = (
            db.query(BankParticipationORM)
            .filter(
                BankParticipationORM.loan_id == loan.loan_id,
                BankParticipationORM.institution_id == user.institution_id,
            )
            .first()
        )
        if not part:
            raise HTTPException(
                status_code=403,
                detail="Institution is not authorized for this loan application",
            )


def assert_disbursement_ready(db: Session, loan: LoanApplicationORM) -> None:
    """Enforce all deterministic pre-disbursement safety gates."""
    genuine_risk = (
        db.query(RiskAssessmentORM)
        .filter(
            RiskAssessmentORM.loan_id == loan.loan_id,
            RiskAssessmentORM.subject_type == "BORROWER",
            RiskAssessmentORM.status == "COMPLETED",
            RiskAssessmentORM.is_genuine.is_(True),
        )
        .first()
    )
    if not genuine_risk:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Disbursement blocked: genuine borrower risk assessment not completed",
        )

    open_dispute = (
        db.query(DisputeORM)
        .filter(DisputeORM.loan_id == loan.loan_id, DisputeORM.status == "OPEN")
        .first()
    )
    if open_dispute:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Disbursement blocked: unresolved dispute exists",
        )

    approved_auth = (
        db.query(AuthorizationProposalORM)
        .filter(
            AuthorizationProposalORM.loan_id == loan.loan_id,
            AuthorizationProposalORM.status == "APPROVED",
        )
        .first()
    )
    if not approved_auth:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Disbursement blocked: maker-checker authorization required",
        )

    accepted_offer = (
        db.query(LoanOfferORM)
        .filter(LoanOfferORM.loan_id == loan.loan_id, LoanOfferORM.status == "ACCEPTED")
        .first()
    )
    if not accepted_offer:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Disbursement blocked: borrower must accept an approved offer",
        )

    if Decimal(loan.escrow_balance) < Decimal(accepted_offer.approved_amount):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Disbursement blocked: insufficient confirmed escrow balance",
        )
