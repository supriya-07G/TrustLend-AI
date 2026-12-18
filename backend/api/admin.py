"""Administrative endpoints for users, institutions, model registry, jobs, and DLQ replay."""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.auth.dependencies import DEMO_USERS, require_roles
from backend.core.schemas import Role, UserContext
from backend.db.database import get_db
from backend.db.models import InstitutionORM, JobQueueORM
from backend.events.bus import replay_dead_letter_job
from backend.ml.registry import model_registry

router = APIRouter(prefix="/admin", tags=["admin"])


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
