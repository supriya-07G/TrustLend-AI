"""Complete Loan Lifecycle, Maker-Checker, Negotiation, Escrow, Documents, and Audit API."""

import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional
from fastapi import APIRouter, Body, Depends, File, Header, HTTPException, Response, UploadFile, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend.api.ml import get_inference_adapter
from backend.auth.dependencies import get_current_user, require_roles
from backend.auth.stepup import require_step_up
from backend.services import credit_limits, pricing
from backend.core.config import settings
from backend.core.logging import correlation_id_ctx
from backend.core.schemas import (
    AdvisoryCreateRequest,
    AuditEvent,
    AuthorizationProposeRequest,
    AuthorizationReviewRequest,
    ChainActionResult,
    DecisionRequest,
    DisburseRequest,
    DisputeCreateRequest,
    DisputeResolveRequest,
    DocumentIntelligenceResponse,
    DocumentReference,
    EscrowFundRequest,
    InternalWorkflowState,
    LoanApplicationCreate,
    LoanApplicationResponse,
    LoanStatus,
    NegotiationCreateRequest,
    NegotiationRespondRequest,
    OfferCreateRequest,
    ParticipationAllocationRequest,
    RepaymentRequest,
    Role,
    UserContext,
    WithdrawRequest,
)
from backend.db.database import get_db
from backend.db.models import (
    AuditEventORM,
    AuditorAdvisoryORM,
    AuthorizationProposalORM,
    LoanProductORM,
    BankParticipationORM,
    DisputeORM,
    DocumentRecordORM,
    LoanApplicationORM,
    LoanOfferORM,
    NegotiationORM,
    RepaymentORM,
    RiskAssessmentORM,
)
from backend.events.bus import publish_to_outbox
from backend.identity_proof.demo import issue as issue_ed25519_demo
from backend.integrations.adapters import (
    BlockchainAdapter,
    DocumentIntelligenceAdapter,
    HardhatLendingBlockchainAdapter,
    HeliaUnixFSStorageAdapter,
    IntegrationUnavailableError,
    RealP2DocumentIntelligenceAdapter,
    StorageAdapter,
    UnconfiguredP3BlockchainAdapter,
    UnconfiguredP3StorageAdapter,
)
from backend.ml.predictor import ModelUnavailableError, RiskInferenceAdapter
from backend.ocr.extractor import DocumentInputError, MAX_DOCUMENT_BYTES
from backend.services.audit import record_audit_event, simulate_tamper, verify_audit_chain
from backend.services.lending import (
    assert_disbursement_ready,
    assert_loan_access,
    compute_proposal_hash,
)
from backend.workflows.state_machine import (
    InvalidStateTransitionError,
    assert_public_transition,
)

router = APIRouter(tags=["loans"])


def get_p2_adapter() -> DocumentIntelligenceAdapter:
    return RealP2DocumentIntelligenceAdapter()


def get_p3_storage_adapter() -> StorageAdapter:
    storage_nm = Path(__file__).resolve().parents[1] / "storage" / "node_modules"
    if settings.ipfs_enabled and storage_nm.exists():
        return HeliaUnixFSStorageAdapter()
    return UnconfiguredP3StorageAdapter()


def get_p3_blockchain_adapter() -> BlockchainAdapter:
    if settings.chain_enabled:
        return HardhatLendingBlockchainAdapter()
    return UnconfiguredP3BlockchainAdapter()


def _compute_ui_stage(row: LoanApplicationORM) -> str:
    if row.internal_state == InternalWorkflowState.AGREEMENT_ACCEPTED.value:
        return "ACCEPTED"
    if row.internal_state == InternalWorkflowState.ESCROW_FUNDED.value:
        return "FUNDED"
    return row.status


def _to_loan_response(db: Session, row: LoanApplicationORM) -> LoanApplicationResponse:
    risk_row = (
        db.query(RiskAssessmentORM)
        .filter(
            RiskAssessmentORM.loan_id == row.loan_id,
            RiskAssessmentORM.subject_type == "BORROWER",
            RiskAssessmentORM.status == "COMPLETED",
            RiskAssessmentORM.is_genuine.is_(True),
        )
        .order_by(RiskAssessmentORM.created_at.desc())
        .first()
    )
    out_snap = risk_row.output_snapshot or {} if risk_row else {}
    risk_dict = (
        {
            "assessment_id": risk_row.assessment_id,
            "assessment_type": "borrower",
            "loan_id": row.loan_id,
            "risk_category": risk_row.risk_category,
            "risk_score": risk_row.risk_score,
            "risk_probability": out_snap.get("risk_probability", risk_row.risk_score),
            "risk_score_pct": out_snap.get(
                "risk_score_pct",
                round(float(risk_row.risk_score) * 100.0, 4)
                if risk_row.risk_score is not None and float(risk_row.risk_score) <= 1.0
                else risk_row.risk_score,
            ),
            "model_name": risk_row.model_name,
            "model_version": risk_row.model_version,
            "training_dataset": risk_row.training_dataset or ("SIHCR-V1" if risk_row.model_version == "V3" else "Home Credit Default Risk"),
            "training_data_type": risk_row.training_data_type or ("synthetic_indian" if risk_row.model_version == "V3" else "historical"),
            "prediction_target": risk_row.prediction_target or "Simulated >=90 DPD within 12 months",
            "prediction_horizon": risk_row.prediction_horizon or "12 months",
            "review_threshold": risk_row.review_threshold,
            "review_flag": bool(risk_row.review_flag),
            "human_review_required": bool(risk_row.human_review_required),
            "calibrated": bool(risk_row.calibrated),
            "explanation_method": risk_row.explanation_method or "baseline_replacement_sensitivity",
            "top_factors": risk_row.top_factors or [],
            "explanation": risk_row.explanation,
            "artifact_checksum": risk_row.artifact_checksum,
            "assessment_timestamp": risk_row.created_at.isoformat(),
            "disclaimer": risk_row.disclaimer or "Synthetic simulation only; not validated for real Indian lending.",
            "is_genuine": risk_row.is_genuine,
        }
        if risk_row
        else None
    )

    doc_rows = db.query(DocumentRecordORM).filter(DocumentRecordORM.loan_id == row.loan_id).all()
    docs = [
        {
            "document_id": d.document_id,
            "filename": d.filename,
            "cid": d.cid,
            "content_hash": d.content_hash,
            "analysis_status": (d.analysis_json or {}).get("validation_status"),
        }
        for d in doc_rows
    ]

    ev_rows = (
        db.query(AuditEventORM)
        .filter(AuditEventORM.loan_id == row.loan_id)
        .order_by(AuditEventORM.timestamp.asc())
        .all()
    )
    events = [
        {
            "event_id": e.event_id,
            "event_type": e.event_type,
            "actor_id": e.actor_id,
            "timestamp": e.timestamp.isoformat(),
            "chain_tx_hash": e.chain_tx_hash or "",
        }
        for e in ev_rows
    ]

    balance = (
        Decimal(row.outstanding_balance)
        if row.status in (LoanStatus.ACTIVE.value, LoanStatus.CLOSED.value)
        else Decimal(row.requested_amount)
    )

    return LoanApplicationResponse(
        loan_id=row.loan_id,
        borrower_id=row.borrower_id,
        issuing_institution_id=row.issuing_institution_id,
        requested_amount=Decimal(row.requested_amount),
        tenure_months=row.tenure_months,
        monthly_income=Decimal(row.monthly_income),
        repayment_history=row.repayment_history,
        purpose=row.purpose,
        document_ids=row.document_ids or [],
        document_cids=row.document_cids or [],
        status=LoanStatus(row.status),
        internal_state=InternalWorkflowState(row.internal_state),
        stage=_compute_ui_stage(row),
        outstanding_balance=Decimal(row.outstanding_balance),
        balance=balance,
        decision_reason=row.decision_reason,
        reason=row.decision_reason,
        risk=risk_dict,
        documents=docs,
        events=events,
        workflow_version=row.workflow_version,
        created_at=row.created_at,
    )


@router.post("/demo/session/{role_name}")
def create_demo_session(role_name: str) -> dict[str, str]:
    """Issue a signed P3 Ed25519 identity credential for demo UI flows."""
    if not settings.allow_demo_auth or not settings.allow_demo_tokens:
        raise HTTPException(status_code=403, detail="Demo sessions are disabled")
    try:
        role = Role(role_name.lower())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Unknown role") from exc

    subject = "borrower_001" if role == Role.BORROWER else f"demo-{role.value}"
    return {"token": issue_ed25519_demo(subject, role.value)}


@router.get("/identity")
def get_identity(user: UserContext = Depends(get_current_user)) -> dict[str, Any]:
    return {
        "sub": user.user_id,
        "user_id": user.user_id,
        "role": user.role.value,
        "institution_id": user.institution_id,
        "verified_identity": user.verified_identity,
    }


@router.get("/users/me", response_model=UserContext)
def get_me(user: UserContext = Depends(get_current_user)) -> UserContext:
    return user


@router.post("/loans", response_model=LoanApplicationResponse, status_code=status.HTTP_201_CREATED)
def create_loan(
    payload: LoanApplicationCreate,
    user: UserContext = Depends(require_roles(Role.BORROWER)),
    db: Session = Depends(get_db),
    chain: BlockchainAdapter = Depends(get_p3_blockchain_adapter),
) -> LoanApplicationResponse:
    if payload.product_id:
        prod = db.query(LoanProductORM).filter(LoanProductORM.product_id == payload.product_id).first()
        if not prod or not prod.active:
            raise HTTPException(status_code=422, detail="Unknown or inactive loan product")
        if not (Decimal(prod.min_amount) <= payload.requested_amount <= Decimal(prod.max_amount)):
            raise HTTPException(status_code=422, detail=f"{prod.name} allows INR {prod.min_amount:,} to INR {prod.max_amount:,}")
        if payload.tenure_months > prod.max_tenure_months:
            raise HTTPException(status_code=422, detail=f"{prod.name} allows up to {prod.max_tenure_months} months")
    over = credit_limits.check(db, user.user_id, payload.requested_amount)
    if over:
        raise HTTPException(status_code=422, detail=over)
    loan_id = f"loan_{uuid.uuid4().hex[:10]}"
    chain_tx: Optional[str] = None
    if settings.chain_enabled:
        res = chain.record_stage(
            loan_id,
            "apply",
            payload.requested_amount,
            {"borrower": user.user_id, "amount": str(payload.requested_amount)},
        )
        if not res.success:
            raise HTTPException(status_code=409, detail=res.message)
        chain_tx = res.transaction_hash

    row = LoanApplicationORM(
        loan_id=loan_id,
        borrower_id=user.user_id,
        issuing_institution_id=payload.issuing_institution_id,
        requested_amount=payload.requested_amount,
        tenure_months=payload.tenure_months,
        monthly_income=payload.monthly_income,
        repayment_history=payload.repayment_history.model_dump(mode="json"),
        purpose=payload.purpose,
        product_id=payload.product_id,
        status=LoanStatus.SUBMITTED.value,
        internal_state=InternalWorkflowState.RISK_ASSESSMENT_PENDING.value,
        outstanding_balance=Decimal("0.00"),
        escrow_balance=Decimal("0.00"),
    )
    db.add(row)
    publish_to_outbox(
        db,
        event_type="LoanSubmitted",
        aggregate_id=loan_id,
        correlation_id=correlation_id_ctx.get(),
        payload={"borrower_id": user.user_id, "issuing_institution_id": payload.issuing_institution_id},
    )
    db.commit()
    db.refresh(row)

    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="LoanSubmitted",
        actor_id=user.user_id,
        payload={"requested_amount": str(payload.requested_amount), "tenure_months": payload.tenure_months},
        chain_tx_hash=chain_tx,
    )
    return _to_loan_response(db, row)


@router.get("/loans", response_model=list[LoanApplicationResponse])
def list_loans(
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[LoanApplicationResponse]:
    query = db.query(LoanApplicationORM)
    if user.role == Role.BORROWER:
        query = query.filter(LoanApplicationORM.borrower_id == user.user_id)
    elif user.role == Role.LENDER:
        part_ids = [
            p.loan_id
            for p in db.query(BankParticipationORM)
            .filter(BankParticipationORM.institution_id == user.institution_id)
            .all()
        ]
        query = query.filter(
            (LoanApplicationORM.issuing_institution_id == user.institution_id)
            | (LoanApplicationORM.loan_id.in_(part_ids))
        )
    rows = query.order_by(LoanApplicationORM.created_at.desc()).all()
    return [_to_loan_response(db, r) for r in rows]


@router.get("/loans/{loan_id}", response_model=LoanApplicationResponse)
def get_loan(
    loan_id: str,
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LoanApplicationResponse:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)
    return _to_loan_response(db, row)


@router.post("/loans/{loan_id}/risk-assessment")
def assess_risk(
    loan_id: str,
    features: Optional[dict[str, Any]] = Body(default=None),
    user: UserContext = Depends(require_roles(Role.BORROWER, Role.LENDER, Role.ADMIN)),
    db: Session = Depends(get_db),
    adapter: RiskInferenceAdapter = Depends(get_inference_adapter),
    chain: BlockchainAdapter = Depends(get_p3_blockchain_adapter),
) -> dict[str, Any]:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)

    merged_features = {
        "requested_amount": float(row.requested_amount),
        "tenure_months": row.tenure_months,
        "monthly_income": float(row.monthly_income),
        **(row.repayment_history or {}),
        **(features or {}),
    }

    try:
        result = adapter.predict_borrower(loan_id=loan_id, features=merged_features)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ModelUnavailableError as exc:
        pending = RiskAssessmentORM(
            loan_id=loan_id,
            subject_type="BORROWER",
            subject_id=row.borrower_id,
            status="WAITING_FOR_MODEL",
            explanation=str(exc),
            is_genuine=False,
        )
        db.add(pending)
        row.status = LoanStatus.UNDER_REVIEW.value
        row.internal_state = InternalWorkflowState.WAITING_FOR_MODEL.value
        publish_to_outbox(
            db,
            event_type="RiskAssessmentRequested",
            aggregate_id=loan_id,
            correlation_id=correlation_id_ctx.get(),
            payload={"status": "WAITING_FOR_MODEL"},
        )
        db.commit()
        return {
            "loan_id": loan_id,
            "status": "WAITING_FOR_MODEL",
            "is_genuine": False,
            "message": str(exc),
        }

    chain_tx: Optional[str] = None
    if settings.chain_enabled and (row.document_ids or []):
        # Never place raw borrower financial inputs on-chain; only assessment hash/version metadata
        c_res = chain.record_stage(
            loan_id,
            "assess",
            Decimal(0),
            {
                "assessment_id": result.assessment_id,
                "model_name": result.model_name,
                "model_version": result.model_version,
                "artifact_checksum": result.artifact_checksum,
                "risk_category": result.risk_category.value,
                "risk_score": result.risk_score,
            },
        )
        if c_res.success:
            chain_tx = c_res.transaction_hash

    safe_input_snapshot = {
        k: v for k, v in merged_features.items()
        if isinstance(v, (int, float)) or v is None
    }
    output_snapshot = result.model_dump(mode="json")

    assessment = RiskAssessmentORM(
        assessment_id=result.assessment_id,
        loan_id=loan_id,
        subject_type="BORROWER",
        subject_id=row.borrower_id,
        status="COMPLETED",
        risk_category=result.risk_category.value,
        risk_score=result.risk_score,
        model_name=result.model_name,
        model_version=result.model_version,
        training_dataset=result.training_dataset,
        training_data_type=result.training_data_type,
        prediction_target=result.prediction_target,
        prediction_horizon=result.prediction_horizon,
        review_threshold=result.review_threshold,
        review_flag=result.review_flag,
        human_review_required=result.human_review_required,
        calibrated=result.calibrated,
        explanation_method=result.explanation_method,
        artifact_checksum=result.artifact_checksum,
        disclaimer=result.disclaimer,
        input_snapshot=safe_input_snapshot,
        output_snapshot=output_snapshot,
        top_factors=[f.model_dump() for f in result.top_factors],
        explanation=result.explanation,
        is_genuine=result.is_genuine,
    )
    db.add(assessment)
    if row.status == LoanStatus.SUBMITTED.value:
        row.status = LoanStatus.UNDER_REVIEW.value
    row.internal_state = InternalWorkflowState.DOCUMENT_REVIEW_PENDING.value
    db.commit()

    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="RiskAssessed",
        actor_id=user.user_id,
        payload={
            "assessment_id": result.assessment_id,
            "model_name": result.model_name,
            "model_version": result.model_version,
            "artifact_checksum": result.artifact_checksum,
            "risk_category": result.risk_category.value,
            "is_genuine": result.is_genuine,
        },
        chain_tx_hash=chain_tx,
    )
    return output_snapshot


@router.post("/loans/{loan_id}/lender-risk-assessment")
def assess_lender_advisory_risk(
    loan_id: str,
    features: dict[str, Any],
    user: UserContext = Depends(require_roles(Role.LENDER, Role.AUDITOR, Role.ADMIN)),
    db: Session = Depends(get_db),
    adapter: RiskInferenceAdapter = Depends(get_inference_adapter),
) -> dict[str, Any]:
    """Run advisory lender institutional risk assessment; never overrides authorization."""
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)

    try:
        result = adapter.predict_lender(institution_id=row.issuing_institution_id, features=features)
    except ModelUnavailableError as exc:
        pending = RiskAssessmentORM(
            loan_id=loan_id,
            subject_type="LENDER",
            subject_id=row.issuing_institution_id,
            status="WAITING_FOR_MODEL",
            explanation=str(exc),
            is_genuine=False,
        )
        db.add(pending)
        db.commit()
        return {
            "loan_id": loan_id,
            "institution_id": row.issuing_institution_id,
            "status": "WAITING_FOR_MODEL",
            "advisory_only": True,
            "is_genuine": False,
            "message": str(exc),
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    safe_input = {k: v for k, v in features.items() if isinstance(v, (int, float)) or v is None}
    out_snap = result.model_dump(mode="json")

    db.add(
        RiskAssessmentORM(
            assessment_id=result.assessment_id,
            loan_id=loan_id,
            subject_type="LENDER",
            subject_id=row.issuing_institution_id,
            status="COMPLETED",
            risk_category=result.risk_category.value,
            risk_score=result.risk_score,
            model_name=result.model_name,
            model_version=result.model_version,
            training_dataset=result.training_dataset,
            training_data_type=result.training_data_type,
            prediction_target=result.prediction_target,
            prediction_horizon=result.prediction_horizon,
            review_threshold=result.review_threshold,
            review_flag=result.review_flag,
            human_review_required=result.human_review_required,
            calibrated=result.calibrated,
            explanation_method=result.explanation_method,
            artifact_checksum=result.artifact_checksum,
            disclaimer=result.disclaimer,
            input_snapshot=safe_input,
            output_snapshot=out_snap,
            top_factors=[f.model_dump() for f in result.top_factors],
            explanation=result.explanation,
            is_genuine=result.is_genuine,
        )
    )
    db.commit()
    return {**out_snap, "advisory_only": True}


@router.post("/loans/{loan_id}/documents/upload", response_model=DocumentReference)
async def upload_document(
    loan_id: str,
    file: UploadFile = File(...),
    document_type: str = "income_proof",
    user: UserContext = Depends(require_roles(Role.BORROWER, Role.LENDER)),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_p3_storage_adapter),
    p2: DocumentIntelligenceAdapter = Depends(get_p2_adapter),
    chain: BlockchainAdapter = Depends(get_p3_blockchain_adapter),
) -> DocumentReference:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)

    content = await file.read(MAX_DOCUMENT_BYTES + 1)
    if len(content) > MAX_DOCUMENT_BYTES:
        raise HTTPException(status_code=422, detail="Documents must be 5 MB or smaller.")

    doc_id = f"doc_{uuid.uuid4().hex[:10]}"
    expected = {
        "monthly_income": float(row.monthly_income),
        "requested_amount": float(row.requested_amount),
        "tenure_months": row.tenure_months,
    }
    try:
        analysis = await run_in_threadpool(
            p2.analyze_bytes,
            content=content,
            filename=file.filename or "document.pdf",
            content_type=file.content_type,
            loan_id=loan_id,
            document_id=doc_id,
            document_type=document_type,
            expected_fields=expected,
        )
    except DocumentInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrationUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        ref = storage.upload(
            loan_id=loan_id,
            document_id=doc_id,
            document_type=document_type,
            filename=file.filename or "document.pdf",
            content=content,
            uploaded_by=user.user_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrationUnavailableError as exc:
        row.internal_state = InternalWorkflowState.TECHNICAL_HOLD.value
        db.commit()
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    chain_tx: Optional[str] = None
    if settings.chain_enabled:
        c_res = chain.record_stage(
            loan_id, "upload", Decimal(0), {"cid": ref.cid, "content_hash": ref.content_hash}
        )
        if c_res.success:
            chain_tx = c_res.transaction_hash

    doc = DocumentRecordORM(
        document_id=ref.document_id,
        loan_id=loan_id,
        document_type=ref.document_type,
        cid=ref.cid,
        content_hash=ref.content_hash,
        filename=ref.filename,
        uploaded_by=user.user_id,
        analysis_json=analysis.model_dump(mode="json"),
    )
    db.add(doc)
    row.document_ids = (row.document_ids or []) + [ref.document_id]
    row.document_cids = (row.document_cids or []) + [ref.cid]
    publish_to_outbox(
        db,
        event_type="DocumentUploaded",
        aggregate_id=loan_id,
        correlation_id=correlation_id_ctx.get(),
        payload={"document_id": ref.document_id, "cid": ref.cid},
    )
    db.commit()

    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="DocumentUploaded",
        actor_id=user.user_id,
        payload={
            "document_id": ref.document_id,
            "cid": ref.cid,
            "content_hash": ref.content_hash,
            "validation_status": analysis.validation_status.value,
        },
        chain_tx_hash=chain_tx,
    )
    return ref


@router.get("/documents/{document_id}")
def get_document(
    document_id: str,
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_p3_storage_adapter),
):
    doc = db.query(DocumentRecordORM).filter(DocumentRecordORM.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    loan = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == doc.loan_id).first()
    if loan:
        assert_loan_access(db, loan, user)
    try:
        content = storage.retrieve_bytes(doc.cid, doc.content_hash)
        return Response(
            content=content,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={doc.filename}"},
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except IntegrationUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/documents/{document_id}/metadata", response_model=DocumentReference)
def get_document_metadata(
    document_id: str,
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentReference:
    doc = db.query(DocumentRecordORM).filter(DocumentRecordORM.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    loan = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == doc.loan_id).first()
    if loan:
        assert_loan_access(db, loan, user)
    return DocumentReference(
        loan_id=doc.loan_id,
        document_id=doc.document_id,
        document_type=doc.document_type,
        cid=doc.cid,
        content_hash=doc.content_hash,
        filename=doc.filename,
        uploaded_by=doc.uploaded_by,
        uploaded_at=doc.uploaded_at,
    )


@router.post("/loans/{loan_id}/documents/analyze", response_model=DocumentIntelligenceResponse)
def analyze_document(
    loan_id: str,
    document_id: Optional[str] = None,
    user: UserContext = Depends(require_roles(Role.BORROWER, Role.LENDER, Role.AUDITOR)),
    db: Session = Depends(get_db),
    p2: DocumentIntelligenceAdapter = Depends(get_p2_adapter),
    storage: StorageAdapter = Depends(get_p3_storage_adapter),
) -> DocumentIntelligenceResponse:
    query = db.query(DocumentRecordORM).filter(DocumentRecordORM.loan_id == loan_id)
    if document_id:
        query = query.filter(DocumentRecordORM.document_id == document_id)
    else:
        query = query.order_by(DocumentRecordORM.uploaded_at.desc())
    doc = query.first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    if doc.analysis_json:
        return DocumentIntelligenceResponse.model_validate(doc.analysis_json)

    loan = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    expected = (
        {
            "monthly_income": float(loan.monthly_income),
            "requested_amount": float(loan.requested_amount),
            "tenure_months": loan.tenure_months,
        }
        if loan
        else {}
    )
    try:
        raw_bytes = storage.retrieve_bytes(doc.cid, doc.content_hash)
        res = p2.analyze_bytes(
            content=raw_bytes,
            filename=doc.filename,
            content_type="application/pdf",
            loan_id=loan_id,
            document_id=doc.document_id,
            document_type=doc.document_type,
            expected_fields=expected,
        )
    except IntegrationUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    doc.analysis_json = res.model_dump(mode="json")
    db.commit()
    return res


@router.post("/loans/{loan_id}/decision", response_model=LoanApplicationResponse)
def decide_loan(
    loan_id: str,
    payload: DecisionRequest,
    user: UserContext = Depends(require_roles(Role.LENDER)),
    db: Session = Depends(get_db),
    chain: BlockchainAdapter = Depends(get_p3_blockchain_adapter),
) -> LoanApplicationResponse:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)

    target = LoanStatus(payload.decision)
    try:
        assert_public_transition(LoanStatus(row.status), target)
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if target == LoanStatus.APPROVED:
        over = credit_limits.check(db, row.borrower_id, Decimal(row.requested_amount), exclude_loan=loan_id)
        if over:
            raise HTTPException(status_code=409, detail=f"Cannot approve. {over}")

    chain_tx: Optional[str] = None
    if settings.chain_enabled:
        act = "approve" if target == LoanStatus.APPROVED else "reject"
        c_res = chain.record_stage(loan_id, act, Decimal(0), {"decision": payload.decision})
        if not c_res.success:
            raise HTTPException(status_code=409, detail=c_res.message)
        chain_tx = c_res.transaction_hash

    row.status = target.value
    row.decision_reason = payload.reason
    row.decided_by = user.user_id
    row.workflow_version += 1
    row.internal_state = (
        InternalWorkflowState.OFFER_PENDING.value
        if target == LoanStatus.APPROVED
        else InternalWorkflowState.REJECTED.value
    )
    publish_to_outbox(
        db,
        event_type="LoanDecisionRecorded",
        aggregate_id=loan_id,
        correlation_id=correlation_id_ctx.get(),
        payload={"decision": payload.decision, "actor": user.user_id},
    )
    db.commit()
    db.refresh(row)

    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="LenderDecided",
        actor_id=user.user_id,
        payload={"decision": payload.decision, "reason": payload.reason},
        chain_tx_hash=chain_tx,
    )
    return _to_loan_response(db, row)


@router.post("/loans/{loan_id}/accept")
def accept_terms_from_ui(
    loan_id: str,
    user: UserContext = Depends(require_roles(Role.BORROWER)),
    db: Session = Depends(get_db),
    chain: BlockchainAdapter = Depends(get_p3_blockchain_adapter),
) -> dict[str, Any]:
    """UI-compatible borrower agreement acceptance route."""
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)
    if row.status != LoanStatus.APPROVED.value:
        raise HTTPException(status_code=409, detail="Loan must be APPROVED before acceptance")

    offer = (
        db.query(LoanOfferORM)
        .filter(LoanOfferORM.loan_id == loan_id, LoanOfferORM.status == "PROPOSED")
        .first()
    )
    if not offer:
        offer = LoanOfferORM(
            offer_id=f"off_{uuid.uuid4().hex[:10]}",
            loan_id=loan_id,
            approved_amount=row.requested_amount,
            interest_rate_bps=0,
            tenure_months=row.tenure_months,
            conditions=[],
            status="ACCEPTED",
            created_by=row.decided_by or "lender",
        )
        db.add(offer)
    else:
        offer.status = "ACCEPTED"

    chain_tx: Optional[str] = None
    if settings.chain_enabled:
        c_res = chain.record_stage(loan_id, "accept", Decimal(0), {"offer_id": offer.offer_id})
        if not c_res.success:
            raise HTTPException(status_code=409, detail=c_res.message)
        chain_tx = c_res.transaction_hash

    row.internal_state = InternalWorkflowState.AGREEMENT_ACCEPTED.value
    db.commit()
    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="OfferAccepted",
        actor_id=user.user_id,
        payload={"offer_id": offer.offer_id},
        chain_tx_hash=chain_tx,
    )
    return {"loan_id": loan_id, "offer_id": offer.offer_id, "stage": "ACCEPTED"}


@router.post("/loans/{loan_id}/fund", response_model=ChainActionResult)
def fund_escrow_from_ui(
    loan_id: str,
    user: UserContext = Depends(require_roles(Role.LENDER)),
    _step_up: UserContext = Depends(require_step_up),
    db: Session = Depends(get_db),
    chain: BlockchainAdapter = Depends(get_p3_blockchain_adapter),
) -> ChainActionResult:
    """UI-compatible escrow funding route for full requested_amount."""
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    return fund_escrow(
        loan_id=loan_id,
        payload=EscrowFundRequest(
            amount=Decimal(row.requested_amount),
            idempotency_key=f"fund-{loan_id}-v{row.workflow_version}",
        ),
        user=user,
        db=db,
        chain=chain,
    )


@router.post("/loans/{loan_id}/offers")
def create_offer(
    loan_id: str,
    payload: OfferCreateRequest,
    user: UserContext = Depends(require_roles(Role.LENDER)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)
    over = credit_limits.check(db, row.borrower_id, Decimal(payload.approved_amount), exclude_loan=loan_id)
    if over:
        raise HTTPException(status_code=409, detail=f"Offer exceeds the borrower's limit. {over}")
    low = pricing.below_floor_message(payload.interest_rate_bps, pricing.floor_for(db, row))
    if low:
        raise HTTPException(status_code=422, detail=low)

    db.query(LoanOfferORM).filter(LoanOfferORM.loan_id == loan_id).update({"status": "SUPERSEDED"})
    offer_id = f"off_{uuid.uuid4().hex[:10]}"
    offer = LoanOfferORM(
        offer_id=offer_id,
        loan_id=loan_id,
        approved_amount=payload.approved_amount,
        interest_rate_bps=payload.interest_rate_bps,
        tenure_months=payload.tenure_months,
        conditions=payload.conditions,
        status="PROPOSED",
        created_by=user.user_id,
    )
    db.add(offer)
    db.commit()
    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="OfferProposed",
        actor_id=user.user_id,
        payload={
            "offer_id": offer_id,
            "approved_amount": str(payload.approved_amount),
            "interest_rate_bps": payload.interest_rate_bps,
            "tenure_months": payload.tenure_months,
        },
    )
    return {"offer_id": offer_id, "loan_id": loan_id, "status": "PROPOSED"}


@router.post("/loans/{loan_id}/offers/accept")
def accept_offer(
    loan_id: str,
    offer_id: str,
    user: UserContext = Depends(require_roles(Role.BORROWER)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)

    offer = (
        db.query(LoanOfferORM)
        .filter(LoanOfferORM.offer_id == offer_id, LoanOfferORM.loan_id == loan_id)
        .first()
    )
    if not offer or offer.status != "PROPOSED":
        raise HTTPException(status_code=409, detail="Offer is not available for acceptance")

    offer.status = "ACCEPTED"
    row.internal_state = InternalWorkflowState.AGREEMENT_ACCEPTED.value
    db.commit()
    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="OfferAccepted",
        actor_id=user.user_id,
        payload={"offer_id": offer_id},
    )
    return {"offer_id": offer_id, "status": "ACCEPTED"}


@router.post("/loans/{loan_id}/authorization/propose")
def propose_authorization(
    loan_id: str,
    payload: AuthorizationProposeRequest,
    user: UserContext = Depends(require_roles(Role.LENDER)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)

    db.query(AuthorizationProposalORM).filter(
        AuthorizationProposalORM.loan_id == loan_id,
        AuthorizationProposalORM.action_type == payload.action_type,
        AuthorizationProposalORM.status.in_(["PENDING", "APPROVED"]),
    ).update({"status": "INVALIDATED"})

    proposal_id = f"prop_{uuid.uuid4().hex[:10]}"
    p_hash = compute_proposal_hash(loan_id, payload.action_type, 1, payload.payload)
    prop = AuthorizationProposalORM(
        proposal_id=proposal_id,
        loan_id=loan_id,
        action_type=payload.action_type,
        maker_id=user.user_id,
        payload=payload.payload,
        proposal_hash=p_hash,
        reason=payload.reason,
        status="PENDING",
    )
    db.add(prop)
    row.internal_state = InternalWorkflowState.CHECKER_PENDING.value
    db.commit()

    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="MakerProposed",
        actor_id=user.user_id,
        payload={"proposal_id": proposal_id, "proposal_hash": p_hash},
    )
    return {"proposal_id": proposal_id, "status": "PENDING", "proposal_hash": p_hash}


@router.post("/loans/{loan_id}/authorization/review")
def review_authorization(
    loan_id: str,
    payload: AuthorizationReviewRequest,
    user: UserContext = Depends(require_roles(Role.LENDER)),
    _step_up: UserContext = Depends(require_step_up),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prop = (
        db.query(AuthorizationProposalORM)
        .filter(
            AuthorizationProposalORM.proposal_id == payload.proposal_id,
            AuthorizationProposalORM.loan_id == loan_id,
        )
        .first()
    )
    if not prop:
        raise HTTPException(status_code=404, detail="Authorization proposal not found")
    if prop.maker_id == user.user_id:
        raise HTTPException(
            status_code=403,
            detail="Maker-checker violation: same user cannot propose and authorize",
        )
    if prop.status != "PENDING":
        raise HTTPException(status_code=409, detail=f"Proposal is {prop.status}, not PENDING")

    prop.checker_id = user.user_id
    prop.checker_reason = payload.reason
    prop.status = payload.decision
    db.commit()

    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="CheckerReviewed",
        actor_id=user.user_id,
        payload={"proposal_id": prop.proposal_id, "decision": payload.decision},
    )
    return {"proposal_id": prop.proposal_id, "status": prop.status, "checker_id": user.user_id}


@router.post("/loans/{loan_id}/participations")
def add_participation(
    loan_id: str,
    payload: ParticipationAllocationRequest,
    user: UserContext = Depends(require_roles(Role.LENDER, Role.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")

    existing = db.query(BankParticipationORM).filter(BankParticipationORM.loan_id == loan_id).all()
    total = sum(Decimal(p.share_percent) for p in existing) + payload.share_percent
    if total > Decimal("100.00"):
        raise HTTPException(status_code=422, detail="Total participation shares cannot exceed 100%")

    part = BankParticipationORM(
        loan_id=loan_id,
        institution_id=payload.institution_id,
        share_percent=payload.share_percent,
        status="ACCEPTED",
    )
    db.add(part)
    db.commit()
    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="ParticipationAllocated",
        actor_id=user.user_id,
        payload={"institution_id": payload.institution_id, "share_percent": str(payload.share_percent)},
    )
    return {"loan_id": loan_id, "institution_id": payload.institution_id, "total_allocated": str(total)}


@router.post("/loans/{loan_id}/escrow/fund", response_model=ChainActionResult)
def fund_escrow(
    loan_id: str,
    payload: EscrowFundRequest,
    user: UserContext = Depends(require_roles(Role.LENDER)),
    _step_up: UserContext = Depends(require_step_up),
    db: Session = Depends(get_db),
    chain: BlockchainAdapter = Depends(get_p3_blockchain_adapter),
) -> ChainActionResult:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)

    try:
        res = chain.fund_escrow(loan_id=loan_id, amount=payload.amount, idempotency_key=payload.idempotency_key)
    except IntegrationUnavailableError as exc:
        row.internal_state = InternalWorkflowState.TECHNICAL_HOLD.value
        db.commit()
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if not res.success:
        raise HTTPException(status_code=409, detail=res.message)

    row.escrow_balance = Decimal(row.escrow_balance) + payload.amount
    row.internal_state = InternalWorkflowState.ESCROW_FUNDED.value
    db.commit()
    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="EscrowFunded",
        actor_id=user.user_id,
        payload={"amount": str(payload.amount)},
        chain_tx_hash=res.transaction_hash,
    )
    return res


@router.post("/loans/{loan_id}/disburse", response_model=ChainActionResult)
def disburse_loan(
    loan_id: str,
    payload: DisburseRequest,
    user: UserContext = Depends(require_roles(Role.LENDER)),
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
    chain: BlockchainAdapter = Depends(get_p3_blockchain_adapter),
) -> ChainActionResult:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)
    if row.status != LoanStatus.APPROVED.value:
        raise HTTPException(status_code=409, detail=f"Cannot disburse from status {row.status}")

    assert_disbursement_ready(db, row)
    # Money leaves escrow: this exact transfer must be approved with a fresh emailed code.
    from backend.api.transfers import require_payout_approval
    require_payout_approval(row, authorization)

    try:
        res = chain.disburse(
            loan_id=loan_id, amount=Decimal(row.requested_amount), idempotency_key=payload.idempotency_key
        )
    except IntegrationUnavailableError as exc:
        row.internal_state = InternalWorkflowState.TECHNICAL_HOLD.value
        db.commit()
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if not res.success:
        raise HTTPException(status_code=409, detail=res.message)

    row.status = LoanStatus.ACTIVE.value
    row.internal_state = InternalWorkflowState.REPAYING.value
    row.outstanding_balance = Decimal(row.requested_amount)
    db.commit()

    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="LoanDisbursed",
        actor_id=user.user_id,
        payload={"amount": str(row.requested_amount)},
        chain_tx_hash=res.transaction_hash,
    )
    return res


@router.post("/loans/{loan_id}/repayments", response_model=ChainActionResult)
def record_repayment(
    loan_id: str,
    payload: RepaymentRequest,
    user: UserContext = Depends(require_roles(Role.BORROWER)),
    _step_up: UserContext = Depends(require_step_up),
    db: Session = Depends(get_db),
    chain: BlockchainAdapter = Depends(get_p3_blockchain_adapter),
) -> ChainActionResult:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)
    if row.status != LoanStatus.ACTIVE.value:
        raise HTTPException(status_code=409, detail="Repayments only allowed on ACTIVE loans")
    if payload.amount > Decimal(row.outstanding_balance):
        raise HTTPException(status_code=422, detail="Repayment exceeds outstanding balance")

    idem_key = payload.idempotency_key or f"rep-{uuid.uuid4().hex[:12]}"
    try:
        res = chain.record_repayment(
            loan_id=loan_id, amount=payload.amount, idempotency_key=idem_key
        )
    except IntegrationUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if not res.success:
        raise HTTPException(status_code=409, detail=res.message)

    rep = RepaymentORM(
        repayment_id=f"rep_{uuid.uuid4().hex[:10]}",
        loan_id=loan_id,
        payer_id=user.user_id,
        amount=payload.amount,
        idempotency_key=idem_key,
        chain_tx_hash=res.transaction_hash,
    )
    try:
        db.add(rep)
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Duplicate repayment idempotency_key") from exc

    row.outstanding_balance = Decimal(row.outstanding_balance) - payload.amount
    if row.outstanding_balance == Decimal("0.00"):
        row.status = LoanStatus.CLOSED.value
        row.internal_state = InternalWorkflowState.COMPLETED.value
    db.commit()

    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="RepaymentRecorded",
        actor_id=user.user_id,
        payload={"amount": str(payload.amount), "remaining": str(row.outstanding_balance)},
        chain_tx_hash=res.transaction_hash,
    )
    return res


@router.get("/loans/{loan_id}/repayments")
def list_repayments(
    loan_id: str,
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)
    reps = db.query(RepaymentORM).filter(RepaymentORM.loan_id == loan_id).all()
    return [
        {
            "repayment_id": r.repayment_id,
            "amount": str(r.amount),
            "chain_tx_hash": r.chain_tx_hash,
            "created_at": r.created_at.isoformat(),
        }
        for r in reps
    ]


@router.get("/loans/{loan_id}/reconcile/{tx_hash}")
def reconcile_tx(
    loan_id: str,
    tx_hash: str,
    user: UserContext = Depends(get_current_user),
    chain: BlockchainAdapter = Depends(get_p3_blockchain_adapter),
) -> dict[str, Any]:
    return {"loan_id": loan_id, **chain.reconcile_transaction(tx_hash)}


@router.post("/loans/{loan_id}/disputes")
def open_dispute(
    loan_id: str,
    payload: DisputeCreateRequest,
    user: UserContext = Depends(require_roles(Role.BORROWER, Role.LENDER, Role.AUDITOR)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)
    if row.status in (LoanStatus.REJECTED.value, LoanStatus.CLOSED.value):
        raise HTTPException(status_code=409, detail=f"Cannot dispute a {row.status} loan")
    dispute_id = f"disp_{uuid.uuid4().hex[:10]}"
    db.add(
        DisputeORM(
            dispute_id=dispute_id,
            loan_id=loan_id,
            raised_by=user.user_id,
            disputed_field=payload.disputed_field,
            reason=payload.reason,
        )
    )
    row.status = LoanStatus.DISPUTED.value
    row.internal_state = InternalWorkflowState.NEGOTIATING.value
    db.commit()
    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="DisputeOpened",
        actor_id=user.user_id,
        payload={"dispute_id": dispute_id, "field": payload.disputed_field, "reason": payload.reason},
    )
    return {"dispute_id": dispute_id, "status": "OPEN"}


@router.post("/loans/{loan_id}/disputes/{dispute_id}/resolve")
def resolve_dispute(
    loan_id: str,
    dispute_id: str,
    payload: DisputeResolveRequest,
    user: UserContext = Depends(require_roles(Role.LENDER, Role.AUDITOR, Role.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Human review closes a dispute; the loan returns to the stage its evidence supports."""
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)
    dispute = (
        db.query(DisputeORM)
        .filter(DisputeORM.dispute_id == dispute_id, DisputeORM.loan_id == loan_id)
        .first()
    )
    if not dispute:
        raise HTTPException(status_code=404, detail="Dispute not found")
    if dispute.status != "OPEN":
        raise HTTPException(status_code=409, detail=f"Dispute is already {dispute.status}")
    if dispute.raised_by == user.user_id:
        raise HTTPException(status_code=403, detail="The party that raised a dispute cannot resolve it")

    dispute.status = "RESOLVED"
    still_open = (
        db.query(DisputeORM)
        .filter(DisputeORM.loan_id == loan_id, DisputeORM.status == "OPEN", DisputeORM.dispute_id != dispute_id)
        .count()
    )
    if not still_open and row.status == LoanStatus.DISPUTED.value:
        accepted = (
            db.query(LoanOfferORM)
            .filter(LoanOfferORM.loan_id == loan_id, LoanOfferORM.status == "ACCEPTED")
            .first()
        )
        if row.decided_by and accepted:
            row.status = LoanStatus.APPROVED.value
            row.internal_state = (
                InternalWorkflowState.ESCROW_FUNDED.value
                if Decimal(row.escrow_balance) > 0
                else InternalWorkflowState.AGREEMENT_ACCEPTED.value
            )
        elif row.decided_by:
            row.status = LoanStatus.APPROVED.value
            row.internal_state = InternalWorkflowState.OFFER_PENDING.value
        else:
            row.status = LoanStatus.UNDER_REVIEW.value
            row.internal_state = InternalWorkflowState.DOCUMENT_REVIEW_PENDING.value
    db.commit()
    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="DisputeResolved",
        actor_id=user.user_id,
        payload={"dispute_id": dispute_id, "resolution": payload.resolution},
    )
    return {"dispute_id": dispute_id, "status": "RESOLVED", "loan_status": row.status}


@router.post("/loans/{loan_id}/negotiations")
def create_negotiation(
    loan_id: str,
    payload: NegotiationCreateRequest,
    user: UserContext = Depends(require_roles(Role.BORROWER, Role.LENDER)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)
    if payload.proposed_rate_bps is not None:
        low = pricing.below_floor_message(payload.proposed_rate_bps, pricing.floor_for(db, row))
        if low:
            raise HTTPException(status_code=422, detail=low)
    neg_id = f"neg_{uuid.uuid4().hex[:10]}"
    db.add(
        NegotiationORM(
            negotiation_id=neg_id,
            loan_id=loan_id,
            proposer_id=user.user_id,
            proposed_amount=payload.proposed_amount,
            proposed_rate_bps=payload.proposed_rate_bps,
            proposed_tenure_months=payload.proposed_tenure_months,
            message=payload.message,
        )
    )
    db.commit()
    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="NegotiationProposed",
        actor_id=user.user_id,
        payload={
            "negotiation_id": neg_id,
            "amount": str(payload.proposed_amount) if payload.proposed_amount else None,
            "rate_bps": payload.proposed_rate_bps,
            "tenure_months": payload.proposed_tenure_months,
        },
    )
    return {"negotiation_id": neg_id, "status": "OPEN"}


@router.post("/loans/{loan_id}/negotiations/respond")
def respond_negotiation(
    loan_id: str,
    payload: NegotiationRespondRequest,
    user: UserContext = Depends(require_roles(Role.BORROWER, Role.LENDER)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    neg = (
        db.query(NegotiationORM)
        .filter(NegotiationORM.negotiation_id == payload.negotiation_id, NegotiationORM.loan_id == loan_id)
        .first()
    )
    if not neg:
        raise HTTPException(status_code=404, detail="Negotiation not found")
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if row:
        assert_loan_access(db, row, user)
    if neg.status != "OPEN":
        raise HTTPException(status_code=409, detail=f"Negotiation is already {neg.status}")
    if neg.proposer_id == user.user_id:
        raise HTTPException(status_code=403, detail="The proposer cannot respond to their own proposal")
    if payload.action == "ACCEPT" and neg.proposed_rate_bps is not None and row is not None:
        low = pricing.below_floor_message(neg.proposed_rate_bps, pricing.floor_for(db, row))
        if low:
            raise HTTPException(status_code=409, detail=f"Cannot accept. {low}")
    neg.status = {"ACCEPT": "ACCEPTED", "COUNTER": "COUNTERED", "REJECT": "REJECTED"}[payload.action]
    db.commit()
    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="NegotiationResponded",
        actor_id=user.user_id,
        payload={"negotiation_id": neg.negotiation_id, "action": payload.action, "message": payload.message},
    )
    return {"negotiation_id": neg.negotiation_id, "status": neg.status}


@router.post("/loans/{loan_id}/withdraw")
def withdraw_loan(
    loan_id: str,
    payload: WithdrawRequest,
    user: UserContext = Depends(require_roles(Role.BORROWER, Role.LENDER)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)
    if row.status in (LoanStatus.ACTIVE.value, LoanStatus.CLOSED.value, LoanStatus.REJECTED.value):
        raise HTTPException(status_code=409, detail=f"Cannot withdraw a {row.status} loan")
    row.status = LoanStatus.DISPUTED.value
    row.internal_state = InternalWorkflowState.WITHDRAWAL_REVIEW.value
    row.decision_reason = payload.reason
    db.commit()
    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="WithdrawalRequested",
        actor_id=user.user_id,
        payload={"reason": payload.reason},
    )
    return {"loan_id": loan_id, "internal_state": row.internal_state}


@router.post("/loans/{loan_id}/advisories")
def create_advisory(
    loan_id: str,
    payload: AdvisoryCreateRequest,
    user: UserContext = Depends(require_roles(Role.AUDITOR, Role.LENDER)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)
    adv_id = f"adv_{uuid.uuid4().hex[:10]}"
    db.add(
        AuditorAdvisoryORM(
            advisory_id=adv_id,
            loan_id=loan_id,
            author_id=user.user_id,
            author_role=user.role.value,
            recommendation=payload.recommendation,
            advisory_text=payload.advisory_text,
        )
    )
    db.commit()
    record_audit_event(
        db,
        loan_id=loan_id,
        event_type="AdvisoryRecorded",
        actor_id=user.user_id,
        payload={"advisory_id": adv_id, "recommendation": payload.recommendation},
    )
    return {"advisory_id": adv_id, "recommendation": payload.recommendation}


@router.get("/loans/{loan_id}/workflow")
def get_loan_workflow(
    loan_id: str,
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Offers, maker-checker proposals, negotiations, disputes, advisories, shares and repayments."""
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)

    def _all(model, order_col):
        return db.query(model).filter(model.loan_id == loan_id).order_by(order_col.desc()).all()

    return {
        "loan_id": loan_id,
        "escrow_balance": str(row.escrow_balance),
        "offers": [
            {
                "offer_id": o.offer_id,
                "approved_amount": str(o.approved_amount),
                "interest_rate_bps": o.interest_rate_bps,
                "tenure_months": o.tenure_months,
                "conditions": o.conditions or [],
                "status": o.status,
                "created_by": o.created_by,
                "created_at": o.created_at.isoformat(),
            }
            for o in _all(LoanOfferORM, LoanOfferORM.created_at)
        ],
        "proposals": [
            {
                "proposal_id": p.proposal_id,
                "action_type": p.action_type,
                "maker_id": p.maker_id,
                "checker_id": p.checker_id,
                "proposal_hash": p.proposal_hash,
                "reason": p.reason,
                "checker_reason": p.checker_reason,
                "status": p.status,
                "created_at": p.created_at.isoformat(),
            }
            for p in _all(AuthorizationProposalORM, AuthorizationProposalORM.created_at)
        ],
        "negotiations": [
            {
                "negotiation_id": n.negotiation_id,
                "proposer_id": n.proposer_id,
                "proposed_amount": str(n.proposed_amount) if n.proposed_amount is not None else None,
                "proposed_rate_bps": n.proposed_rate_bps,
                "proposed_tenure_months": n.proposed_tenure_months,
                "message": n.message,
                "status": n.status,
                "created_at": n.created_at.isoformat(),
            }
            for n in _all(NegotiationORM, NegotiationORM.created_at)
        ],
        "disputes": [
            {
                "dispute_id": d.dispute_id,
                "raised_by": d.raised_by,
                "disputed_field": d.disputed_field,
                "reason": d.reason,
                "status": d.status,
                "created_at": d.created_at.isoformat(),
            }
            for d in _all(DisputeORM, DisputeORM.created_at)
        ],
        "advisories": [
            {
                "advisory_id": a.advisory_id,
                "author_id": a.author_id,
                "author_role": a.author_role,
                "recommendation": a.recommendation,
                "advisory_text": a.advisory_text,
                "created_at": a.created_at.isoformat(),
            }
            for a in _all(AuditorAdvisoryORM, AuditorAdvisoryORM.created_at)
        ],
        "participations": [
            {
                "institution_id": p.institution_id,
                "share_percent": str(p.share_percent),
                "status": p.status,
            }
            for p in _all(BankParticipationORM, BankParticipationORM.created_at)
        ],
        "repayments": [
            {
                "repayment_id": r.repayment_id,
                "amount": str(r.amount),
                "chain_tx_hash": r.chain_tx_hash,
                "created_at": r.created_at.isoformat(),
            }
            for r in _all(RepaymentORM, RepaymentORM.created_at)
        ],
    }


@router.get("/loans/{loan_id}/events", response_model=list[AuditEvent])
def get_loan_events(
    loan_id: str,
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuditEvent]:
    loan = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, loan, user)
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
    tamper: int = 0,
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    loan = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, loan, user)
    if tamper == 1:
        res = simulate_tamper(db, loan_id)
        return {**res, "valid": res["verified"]}
    res = verify_audit_chain(db, loan_id)
    return {**res, "valid": res["verified"]}


@router.get("/loans/{loan_id}/trust-passport")
def get_trust_passport(
    loan_id: str,
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Aggregate verifiable Trust Passport evidence for borrower, lender, or auditor."""
    loan = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, loan, user)

    risks = (
        db.query(RiskAssessmentORM)
        .filter(RiskAssessmentORM.loan_id == loan_id)
        .order_by(RiskAssessmentORM.created_at.desc())
        .all()
    )
    docs = db.query(DocumentRecordORM).filter(DocumentRecordORM.loan_id == loan_id).all()
    proposals = (
        db.query(AuthorizationProposalORM)
        .filter(AuthorizationProposalORM.loan_id == loan_id)
        .order_by(AuthorizationProposalORM.created_at.desc())
        .all()
    )
    participations = (
        db.query(BankParticipationORM).filter(BankParticipationORM.loan_id == loan_id).all()
    )
    advisories = (
        db.query(AuditorAdvisoryORM).filter(AuditorAdvisoryORM.loan_id == loan_id).all()
    )
    disputes = db.query(DisputeORM).filter(DisputeORM.loan_id == loan_id).all()
    audit_status = verify_audit_chain(db, loan_id)

    borrower_risk = next((r for r in risks if r.subject_type == "BORROWER"), None)
    lender_risk = next((r for r in risks if r.subject_type == "LENDER"), None)
    approved_auth = any(p.status == "APPROVED" for p in proposals)
    open_disputes = [d for d in disputes if d.status == "OPEN"]

    return {
        "loan_id": loan.loan_id,
        "status": loan.status,
        "internal_state": loan.internal_state,
        "issuing_institution_id": loan.issuing_institution_id,
        "requested_amount": str(loan.requested_amount),
        "escrow_balance": str(loan.escrow_balance),
        "outstanding_balance": str(loan.outstanding_balance),
        "trust_checks": {
            "identity_verified": user.verified_identity,
            "genuine_borrower_risk_completed": bool(
                borrower_risk and borrower_risk.status == "COMPLETED" and borrower_risk.is_genuine
            ),
            "documents_stored_count": len(docs),
            "maker_checker_authorized": approved_auth,
            "escrow_funded": Decimal(loan.escrow_balance) >= Decimal(loan.requested_amount),
            "open_disputes_count": len(open_disputes),
            "audit_chain_verified": audit_status["verified"],
        },
        "borrower_risk": (
            {
                "assessment_id": borrower_risk.assessment_id,
                "assessment_type": "borrower",
                "status": borrower_risk.status,
                "risk_category": borrower_risk.risk_category,
                "risk_score": borrower_risk.risk_score,
                "risk_probability": (borrower_risk.output_snapshot or {}).get("risk_probability", borrower_risk.risk_score),
                "risk_score_pct": (borrower_risk.output_snapshot or {}).get(
                    "risk_score_pct",
                    round(float(borrower_risk.risk_score) * 100.0, 4)
                    if borrower_risk.risk_score is not None and float(borrower_risk.risk_score) <= 1.0
                    else borrower_risk.risk_score,
                ),
                "model_name": borrower_risk.model_name,
                "model_version": borrower_risk.model_version,
                "training_dataset": borrower_risk.training_dataset or ("SIHCR-V1" if borrower_risk.model_version == "V3" else "Home Credit Default Risk"),
                "training_data_type": borrower_risk.training_data_type or ("synthetic_indian" if borrower_risk.model_version == "V3" else "historical"),
                "prediction_target": borrower_risk.prediction_target or "Simulated >=90 DPD within 12 months",
                "top_factors": borrower_risk.top_factors or [],
                "explanation_method": borrower_risk.explanation_method or "baseline_replacement_sensitivity",
                "human_review_required": bool(borrower_risk.human_review_required),
                "review_flag": bool(borrower_risk.review_flag),
                "integrity_reference": borrower_risk.artifact_checksum,
                "disclaimer": borrower_risk.disclaimer or "Synthetic simulation only; not validated for real Indian lending.",
                "is_genuine": borrower_risk.is_genuine,
                "timestamp": borrower_risk.created_at.isoformat(),
            }
            if borrower_risk
            else None
        ),
        "lender_advisory_risk": (
            {
                "assessment_id": lender_risk.assessment_id,
                "assessment_type": "lender",
                "status": lender_risk.status,
                "risk_category": lender_risk.risk_category,
                "risk_score": lender_risk.risk_score,
                "risk_probability": (lender_risk.output_snapshot or {}).get("risk_probability", lender_risk.risk_score),
                "risk_score_pct": (lender_risk.output_snapshot or {}).get(
                    "risk_score_pct",
                    round(float(lender_risk.risk_score) * 100.0, 4)
                    if lender_risk.risk_score is not None and float(lender_risk.risk_score) <= 1.0
                    else lender_risk.risk_score,
                ),
                "model_name": lender_risk.model_name,
                "model_version": lender_risk.model_version,
                "training_dataset": lender_risk.training_dataset or ("SIFIR-V1" if lender_risk.model_version == "V3" else "FDIC Historical Bank Failures"),
                "training_data_type": lender_risk.training_data_type or ("synthetic_indian" if lender_risk.model_version == "V3" else "historical"),
                "prediction_target": lender_risk.prediction_target or "Simulated institutional distress within 4 quarters",
                "top_factors": lender_risk.top_factors or [],
                "explanation_method": lender_risk.explanation_method or "baseline_replacement_sensitivity",
                "human_review_required": bool(lender_risk.human_review_required),
                "review_flag": bool(lender_risk.review_flag),
                "integrity_reference": lender_risk.artifact_checksum,
                "disclaimer": lender_risk.disclaimer or "Synthetic simulation only; not validated for real Indian lending.",
                "advisory_only": True,
                "is_genuine": lender_risk.is_genuine,
                "timestamp": lender_risk.created_at.isoformat(),
            }
            if lender_risk
            else None
        ),
        "model_limitations": [
            "Synthetic simulation only; not validated for real Indian lending.",
            "ML outputs are advisory risk indicators and require human review; they never auto-approve or auto-reject loans.",
            "Lender institutional engine (Logistic Regression V3 on SIFIR-V1) has low precision (~2.55%) and reduced stress discrimination (0.631 AUC).",
        ],
        "documents": [
            {
                "document_id": d.document_id,
                "document_type": d.document_type,
                "cid": d.cid,
                "content_hash": d.content_hash,
                "analysis_status": (d.analysis_json or {}).get("validation_status"),
                "discrepancies": (d.analysis_json or {}).get("discrepancies", []),
                "summary": (d.analysis_json or {}).get("summary"),
            }
            for d in docs
        ],
        "participations": [
            {"institution_id": p.institution_id, "share_percent": str(p.share_percent), "status": p.status}
            for p in participations
        ],
        "advisories": [
            {"advisory_id": a.advisory_id, "recommendation": a.recommendation, "author_role": a.author_role}
            for a in advisories
        ],
        "audit_verification": audit_status,
    }


@router.get("/loans/{loan_id}/pricing")
def get_loan_pricing(
    loan_id: str,
    user: UserContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Base (floor) rate for negotiation and offers on this loan."""
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)
    return pricing.floor_for(db, row)
