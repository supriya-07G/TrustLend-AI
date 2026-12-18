"""Administrative endpoints for users, institutions, model registry, jobs, and DLQ replay."""

from decimal import Decimal
import uuid
from typing import Any, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.auth.dependencies import DEMO_USERS, require_roles
from backend.core.schemas import Role, UserContext
from backend.db.database import get_db
from backend.db.models import InstitutionORM, JobQueueORM, LoanProductORM
from backend.events.bus import replay_dead_letter_job
from backend.ml.registry import model_registry
from backend.auth.stepup import require_step_up
from backend.services import platform_settings as ps

router = APIRouter(prefix="/admin", tags=["admin"])


class LoanProductCreate(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    min_amount: Decimal = Field(gt=Decimal("0"), default=Decimal("1000.00"))
    max_amount: Decimal = Field(gt=Decimal("0"), default=Decimal("500000.00"))
    max_tenure_months: int = Field(gt=0, le=360, default=60)
    interest_rate_bps: int = Field(ge=0, le=10000, default=850)
    base_rate_bps: Optional[int] = Field(default=None, ge=0, le=10000)


class LoanProductUpdate(BaseModel):
    interest_rate_bps: Optional[int] = Field(default=None, ge=0, le=10000)
    base_rate_bps: Optional[int] = Field(default=None, ge=0, le=10000)
    active: Optional[bool] = None


@router.get("/loan-products")
def list_loan_products(
    user: UserContext = Depends(require_roles(Role.ADMIN, Role.LENDER, Role.BORROWER)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.query(LoanProductORM).all()
    return [
        {
            "product_id": p.product_id,
            "name": p.name,
            "min_amount": str(p.min_amount),
            "max_amount": str(p.max_amount),
            "max_tenure_months": p.max_tenure_months,
            "interest_rate_bps": p.interest_rate_bps,
            "base_rate_bps": p.base_rate_bps,
            "active": p.active,
        }
        for p in rows
    ]


@router.post("/loan-products")
def create_loan_product(
    payload: LoanProductCreate,
    user: UserContext = Depends(require_roles(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if payload.max_amount < payload.min_amount:
        raise HTTPException(status_code=422, detail="max_amount must be at least min_amount")
    if payload.base_rate_bps is not None and payload.base_rate_bps > payload.interest_rate_bps:
        raise HTTPException(status_code=422, detail="Base rate cannot be above the product's list rate")
    pid = f"prod_{uuid.uuid4().hex[:8]}"
    row = LoanProductORM(
        product_id=pid,
        name=payload.name,
        min_amount=payload.min_amount,
        max_amount=payload.max_amount,
        max_tenure_months=payload.max_tenure_months,
        interest_rate_bps=payload.interest_rate_bps,
        base_rate_bps=payload.base_rate_bps,
    )
    db.add(row)
    db.commit()
    return {"product_id": pid, "name": row.name, "active": row.active}


@router.patch("/loan-products/{product_id}")
def update_loan_product(
    product_id: str,
    payload: LoanProductUpdate,
    user: UserContext = Depends(require_roles(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.query(LoanProductORM).filter(LoanProductORM.product_id == product_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Unknown loan product")
    rate = payload.interest_rate_bps if payload.interest_rate_bps is not None else row.interest_rate_bps
    base = payload.base_rate_bps if payload.base_rate_bps is not None else row.base_rate_bps
    if base is not None and base > rate:
        raise HTTPException(status_code=422, detail="Base rate cannot be above the product's list rate")
    row.interest_rate_bps, row.base_rate_bps = rate, base
    if payload.active is not None:
        row.active = payload.active
    db.commit()
    return {"product_id": row.product_id, "interest_rate_bps": row.interest_rate_bps,
            "base_rate_bps": row.base_rate_bps, "active": row.active}


@router.get("/users")
def list_demo_users(
    user: UserContext = Depends(require_roles(Role.ADMIN)),
) -> list[dict[str, Any]]:
    return [u.model_dump() for u in DEMO_USERS.values()]


@router.get("/institutions")
def list_institutions(
    user: UserContext = Depends(require_roles(Role.ADMIN, Role.AUDITOR)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.query(InstitutionORM).all()
    return [
        {
            "institution_id": r.institution_id,
            "name": r.name,
            "institution_type": r.institution_type,
        }
        for r in rows
    ]


@router.get("/model-registry")
def get_model_registry(
    user: UserContext = Depends(require_roles(Role.ADMIN, Role.AUDITOR)),
) -> dict[str, Any]:
    return model_registry.readiness_summary()


@router.get("/system-status")
def get_system_status(
    user: UserContext = Depends(require_roles(Role.ADMIN, Role.AUDITOR)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    queued = db.query(JobQueueORM).filter(JobQueueORM.status == "QUEUED").count()
    dlq = db.query(JobQueueORM).filter(JobQueueORM.status == "DEAD_LETTER").count()
    return {
        "models": model_registry.readiness_summary(),
        "queue_counts": {"queued": queued, "dead_letter": dlq},
    }


@router.get("/jobs")
def list_jobs(
    user: UserContext = Depends(require_roles(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.query(JobQueueORM).order_by(JobQueueORM.created_at.desc()).limit(100).all()
    return [
        {
            "job_id": j.job_id,
            "queue_name": j.queue_name,
            "event_type": j.event_type,
            "status": j.status,
            "attempts": j.attempts,
            "correlation_id": j.correlation_id,
        }
        for j in rows
    ]


@router.get("/failed-jobs")
def list_failed_jobs(
    user: UserContext = Depends(require_roles(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        db.query(JobQueueORM)
        .filter(JobQueueORM.status == "DEAD_LETTER")
        .order_by(JobQueueORM.created_at.desc())
        .all()
    )
    return [
        {
            "job_id": j.job_id,
            "queue_name": j.queue_name,
            "event_type": j.event_type,
            "attempts": j.attempts,
            "last_error": j.last_error,
        }
        for j in rows
    ]


@router.post("/failed-jobs/{job_id}/replay")
def replay_failed_job(
    job_id: str,
    user: UserContext = Depends(require_roles(Role.ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = replay_dead_letter_job(db, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Dead-letter job not found")
    return {"replayed": True, "job_id": job.job_id, "status": job.status}


class OtpTtlUpdate(BaseModel):
    seconds: int = Field(ge=ps.OTP_TTL_MIN, le=ps.OTP_TTL_MAX)
    reason: str = Field(min_length=5, max_length=300)


@router.get("/settings/otp")
def get_otp_settings(
    user: UserContext = Depends(require_roles(Role.ADMIN, Role.AUDITOR)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return ps.otp_settings(db)


@router.put("/settings/otp")
def update_otp_settings(
    payload: OtpTtlUpdate,
    user: UserContext = Depends(require_roles(Role.ADMIN)),
    _step_up: UserContext = Depends(require_step_up),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if payload.seconds % ps.OTP_TTL_STEP:
        raise HTTPException(status_code=422, detail=f"Use steps of {ps.OTP_TTL_STEP} seconds")
    return ps.set_otp_ttl(db, payload.seconds, user.user_id, payload.reason.strip())
