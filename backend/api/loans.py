"""Core loan lifecycle, ML risk, decision, disbursement, repayment, and audit routes."""

import hashlib
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend.auth.dependencies import get_current_user, require_roles
from backend.core.schemas import (
    AuditEvent,
    ChainActionResult,
    DecisionRequest,
    DisburseRequest,
    DocumentIntelligenceResponse,
    DocumentReference,
    LoanApplicationCreate,
    LoanApplicationResponse,
    LoanStatus,
    MLPredictionResponse,
    RepaymentRequest,
    Role,
    UserContext,
)
from backend.db.database import get_db
from backend.db.models import (
    AuditEventORM,
    DocumentRecordORM,
    LoanApplicationORM,
    RiskAssessmentORM,
)
from backend.document_ai.service import (
    GenAIServiceError,
    analyze_document as analyze_document_content,
)
from backend.ml.predictor import predict_risk
from backend.ocr.extractor import (
    MAX_DOCUMENT_BYTES,
    DocumentInputError,
    TextExtractionError,
)
from backend.services.audit import record_audit_event, verify_audit_chain

router = APIRouter(tags=["loans"])


def _to_loan_response(row: LoanApplicationORM) -> LoanApplicationResponse:
    return LoanApplicationResponse(
        loan_id=row.loan_id,
        borrower_id=row.borrower_id,
        requested_amount=row.requested_amount,
        tenure_months=row.tenure_months,
        monthly_income=row.monthly_income,
        repayment_history=row.repayment_history,
        document_ids=row.document_ids or [],
        document_cids=row.document_cids or [],
        status=LoanStatus(row.status),
        outstanding_balance=row.outstanding_balance,
        decision_reason=row.decision_reason,
        created_at=row.created_at,
    )


@router.get("/users/me", response_model=UserContext)
def get_me(user: UserContext = Depends(get_current_user)) -> UserContext:
    return user


@router.post("/loans", response_model=LoanApplicationResponse, status_code=status.HTTP_201_CREATED)
def create_loan(
    payload: LoanApplicationCreate,
    user: UserContext = Depends(require_roles(Role.BORROWER)),
    db: Session = Depends(get_db),
) -> LoanApplicationResponse:
    loan_id = f"loan_{uuid.uuid4().hex[:10]}"
    row = LoanApplicationORM(
        loan_id=loan_id,
        borrower_id=user.user_id,
        requested_amount=payload.requested_amount,
        tenure_months=payload.tenure_months,
        monthly_income=payload.monthly_income,
        repayment_history=payload.repayment_history.model_dump(),
        purpose=payload.purpose,
        status=LoanStatus.SUBMITTED.value,
        outstanding_balance=0.0,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="LoanSubmitted",
        actor_id=user.user_id,
        payload={"requested_amount": payload.requested_amount, "tenure_months": payload.tenure_months},
    )
    return _to_loan_response(row)


@router.get("/loans/{loan_id}", response_model=LoanApplicationResponse)
def get_loan(
    loan_id: str,
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LoanApplicationResponse:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    if user.role == Role.BORROWER and row.borrower_id != user.user_id:
        raise HTTPException(status_code=403, detail="Cannot view another borrower's loan")
    return _to_loan_response(row)


@router.post("/loans/{loan_id}/risk-assessment", response_model=MLPredictionResponse)
def assess_risk(
    loan_id: str,
    user: UserContext = Depends(require_roles(Role.BORROWER, Role.LENDER, Role.ADMIN)),
    db: Session = Depends(get_db),
) -> MLPredictionResponse:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")

    result = predict_risk(
        loan_id=row.loan_id,
        requested_amount=row.requested_amount,
        tenure_months=row.tenure_months,
        monthly_income=row.monthly_income,
        repayment_history=row.repayment_history or {},
    )

    assessment = RiskAssessmentORM(
        loan_id=row.loan_id,
        risk_category=result.risk_category.value,
        risk_score=result.risk_score,
        model_name=result.model_name,
        model_version=result.model_version,
        top_factors=[f.model_dump() for f in result.top_factors],
        explanation=result.explanation,
    )
    db.add(assessment)
    if row.status == LoanStatus.SUBMITTED.value:
        row.status = LoanStatus.UNDER_REVIEW.value
    db.commit()

    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="RiskAssessed",
        actor_id=user.user_id,
        payload={"risk_category": result.risk_category.value, "risk_score": result.risk_score},
    )
    return result


@router.post("/loans/{loan_id}/documents/upload", response_model=DocumentReference)
async def upload_document(
    loan_id: str,
    file: UploadFile = File(...),
    document_type: str = "income_proof",
    user: UserContext = Depends(require_roles(Role.BORROWER, Role.LENDER)),
    db: Session = Depends(get_db),
) -> DocumentReference:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")

    content = await file.read(MAX_DOCUMENT_BYTES + 1)
    if len(content) > MAX_DOCUMENT_BYTES:
        raise HTTPException(status_code=422, detail="Documents must be 5 MB or smaller.")

    doc_id = f"doc_{uuid.uuid4().hex[:10]}"
    try:
        analysis = await run_in_threadpool(
            analyze_document_content,
            content=content,
            filename=file.filename or "",
            content_type=file.content_type,
            loan_id=loan_id,
            document_type=document_type,
            expected_fields={
                "monthly_income": row.monthly_income,
                "requested_amount": row.requested_amount,
                "tenure_months": row.tenure_months,
            },
            document_id=doc_id,
        )
    except DocumentInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except TextExtractionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GenAIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    content_hash = hashlib.sha256(content).hexdigest()
    # Stub CID until P3 IPFS adapter is merged
    cid = f"bafybeimock{content_hash[:38]}"

    doc = DocumentRecordORM(
        document_id=doc_id,
        loan_id=loan_id,
        document_type=document_type,
        cid=cid,
        content_hash=content_hash,
        filename=file.filename or "document.pdf",
        uploaded_by=user.user_id,
        analysis_json=analysis.model_dump(mode="json"),
    )
    db.add(doc)
    row.document_ids = (row.document_ids or []) + [doc_id]
    row.document_cids = (row.document_cids or []) + [cid]
    db.commit()
    db.refresh(doc)

    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="DocumentUploaded",
        actor_id=user.user_id,
        payload={"document_id": doc_id, "cid": cid, "content_hash": content_hash},
    )

    return DocumentReference(
        loan_id=loan_id,
        document_id=doc_id,
        document_type=document_type,
        cid=cid,
        content_hash=content_hash,
        filename=doc.filename,
        uploaded_by=user.user_id,
        uploaded_at=doc.uploaded_at,
    )


@router.post("/loans/{loan_id}/documents/analyze", response_model=DocumentIntelligenceResponse)
def analyze_document(
    loan_id: str,
    document_id: str,
    user: UserContext = Depends(require_roles(Role.BORROWER, Role.LENDER, Role.AUDITOR)),
    db: Session = Depends(get_db),
) -> DocumentIntelligenceResponse:
    doc = (
        db.query(DocumentRecordORM)
        .filter(DocumentRecordORM.document_id == document_id, DocumentRecordORM.loan_id == loan_id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not doc.analysis_json:
        raise HTTPException(
            status_code=409,
            detail="Document analysis is unavailable; upload the document again to analyze it.",
        )
    return DocumentIntelligenceResponse.model_validate(doc.analysis_json)


@router.post("/loans/{loan_id}/decision", response_model=LoanApplicationResponse)
def decide_loan(
    loan_id: str,
    payload: DecisionRequest,
    user: UserContext = Depends(require_roles(Role.LENDER)),
    db: Session = Depends(get_db),
) -> LoanApplicationResponse:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    if row.status in (LoanStatus.ACTIVE.value, LoanStatus.CLOSED.value):
        raise HTTPException(status_code=409, detail="Cannot decide on an already disbursed/closed loan")

    row.status = payload.decision
    row.decision_reason = payload.reason
    row.decided_by = user.user_id
    db.commit()
    db.refresh(row)

    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="LenderDecided",
        actor_id=user.user_id,
        payload={"decision": payload.decision, "reason": payload.reason},
    )
    return _to_loan_response(row)


@router.post("/loans/{loan_id}/disburse", response_model=ChainActionResult)
def disburse_loan(
    loan_id: str,
    payload: DisburseRequest,
    user: UserContext = Depends(require_roles(Role.LENDER)),
    db: Session = Depends(get_db),
) -> ChainActionResult:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    if row.status != LoanStatus.APPROVED.value:
        raise HTTPException(
            status_code=409,
            detail=f"Disbursement requires APPROVED status, current status is {row.status}",
        )
    if not payload.escrow_funded:
        raise HTTPException(status_code=409, detail="Escrow must be funded before disbursement")

    tx_hash = f"0x{uuid.uuid4().hex}"
    row.status = LoanStatus.ACTIVE.value
    row.outstanding_balance = row.requested_amount
    db.commit()

    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="LoanDisbursed",
        actor_id=user.user_id,
        payload={"amount": row.requested_amount},
        chain_tx_hash=tx_hash,
    )
    return ChainActionResult(
        success=True,
        action="disburse",
        loan_id=loan_id,
        transaction_hash=tx_hash,
        contract_address="0xMockContractAddress",
        block_number=1,
        message="Simulated disbursement executed",
    )


@router.post("/loans/{loan_id}/repayments", response_model=ChainActionResult)
def record_repayment(
    loan_id: str,
    payload: RepaymentRequest,
    user: UserContext = Depends(require_roles(Role.BORROWER)),
    db: Session = Depends(get_db),
) -> ChainActionResult:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    if row.status != LoanStatus.ACTIVE.value:
        raise HTTPException(status_code=409, detail="Repayments only allowed on ACTIVE loans")
    if payload.amount > row.outstanding_balance:
        raise HTTPException(status_code=422, detail="Repayment exceeds outstanding balance")

    row.outstanding_balance = round(row.outstanding_balance - payload.amount, 2)
    if row.outstanding_balance == 0:
        row.status = LoanStatus.CLOSED.value
    db.commit()

    tx_hash = f"0x{uuid.uuid4().hex}"
    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="RepaymentRecorded",
        actor_id=user.user_id,
        payload={"amount": payload.amount, "outstanding_balance": row.outstanding_balance},
        chain_tx_hash=tx_hash,
    )
    return ChainActionResult(
        success=True,
        action="repayment",
        loan_id=loan_id,
        transaction_hash=tx_hash,
        contract_address="0xMockContractAddress",
        block_number=2,
        message=f"Repayment recorded. Remaining balance: {row.outstanding_balance}",
    )


@router.get("/loans/{loan_id}/events", response_model=list[AuditEvent])
def get_loan_events(
    loan_id: str,
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuditEvent]:
    rows = (
        db.query(AuditEventORM)
        .filter(AuditEventORM.loan_id == loan_id)
        .order_by(AuditEventORM.timestamp.asc())
        .all()
    )
    return [
        AuditEvent(
            event_id=r.event_id,
            loan_id=r.loan_id,
            event_type=r.event_type,
            actor_id=r.actor_id,
            timestamp=r.timestamp,
            payload_hash=r.payload_hash,
            previous_event_hash=r.previous_event_hash,
            event_hash=r.event_hash,
            chain_tx_hash=r.chain_tx_hash,
        )
        for r in rows
    ]


@router.get("/loans/{loan_id}/verify")
def verify_loan_audit(
    loan_id: str,
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return verify_audit_chain(db, loan_id)
