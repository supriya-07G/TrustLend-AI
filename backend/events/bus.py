"""PostgreSQL-backed SNS/SQS-inspired transactional outbox, pub/sub routing, and durable queues.

NOTE: Uses PostgreSQL/SQLAlchemy only (NO AWS SNS/SQS, NO boto3).
"""

import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.db.models import EventOutboxORM, JobQueueORM, ProcessedEventORM

SUBSCRIBER_ROUTING: dict[str, list[str]] = {
    "LoanSubmitted": ["risk.queue", "audit.queue", "notification.queue"],
    "RiskAssessmentRequested": ["risk.queue"],
    "DocumentUploaded": ["document.queue", "audit.queue"],
    "LoanDecisionRecorded": ["notification.queue", "ledger.queue"],
    "DisbursementRequested": ["ledger.queue", "reconciliation.queue"],
    "RepaymentRequested": ["ledger.queue", "reconciliation.queue"],
    "DisputeOpened": ["notification.queue", "audit.queue"],
    "TechnicalFailureDetected": ["notification.queue"],
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def publish_to_outbox(
    db: Session,
    event_type: str,
    aggregate_id: str,
    correlation_id: str,
    payload: dict[str, Any],
    event_version: int = 1,
) -> EventOutboxORM:
    """Persist an outbox event in the caller's active database transaction."""
    ev = EventOutboxORM(
        event_id=f"ev_{uuid.uuid4().hex[:14]}",
        event_type=event_type,
        event_version=event_version,
        aggregate_id=aggregate_id,
        correlation_id=correlation_id,
        payload=payload,
        status="PENDING",
    )
    db.add(ev)
    return ev


def dispatch_outbox_events(db: Session, batch_size: int = 50) -> int:
    """Fan out PENDING outbox events to durable subscriber queues."""
    pending = (
        db.query(EventOutboxORM)
        .filter(EventOutboxORM.status == "PENDING")
        .order_by(EventOutboxORM.occurred_at.asc())
        .limit(batch_size)
        .all()
    )
    dispatched = 0
    for ev in pending:
        queues = SUBSCRIBER_ROUTING.get(ev.event_type, ["audit.queue"])
        for q in queues:
            job = JobQueueORM(
                job_id=f"job_{uuid.uuid4().hex[:14]}",
                queue_name=q,
                event_id=ev.event_id,
                event_type=ev.event_type,
                correlation_id=ev.correlation_id,
                payload={"aggregate_id": ev.aggregate_id, **ev.payload},
                status="QUEUED",
                max_attempts=settings.max_job_attempts,
            )
            try:
                with db.begin_nested():
                    db.add(job)
                    db.flush()
            except IntegrityError:
                # Duplicate (event_id, queue_name) safely ignored
                pass
        ev.status = "PUBLISHED"
        ev.published_at = _utcnow()
        dispatched += 1
    db.commit()
    return dispatched


def claim_next_job(
    db: Session, queue_name: str, lease_seconds: int = settings.worker_lease_seconds
) -> Optional[JobQueueORM]:
    """Claim one available job using FOR UPDATE SKIP LOCKED (when supported)."""
    now = _utcnow()
    query = (
        db.query(JobQueueORM)
        .filter(
            JobQueueORM.queue_name == queue_name,
            JobQueueORM.status.in_(["QUEUED", "PROCESSING"]),
            JobQueueORM.next_run_at <= now,
        )
        .order_by(JobQueueORM.next_run_at.asc())
    )
    if db.bind and db.bind.dialect.name == "postgresql":
        query = query.with_for_update(skip_locked=True)

    candidates = query.limit(10).all()
    for job in candidates:
        if job.status == "PROCESSING" and job.lease_expires_at:
            lease = job.lease_expires_at
            if lease.tzinfo is None:
                lease = lease.replace(tzinfo=timezone.utc)
            if lease > now:
                continue
        job.status = "PROCESSING"
        job.attempts += 1
        job.lease_expires_at = now + timedelta(seconds=lease_seconds)
        db.commit()
        db.refresh(job)
        return job
    return None


def mark_event_processed_idempotent(db: Session, event_id: str, consumer_name: str) -> bool:
    """Return True if newly recorded; False if already processed (idempotency guard)."""
    try:
        with db.begin_nested():
            db.add(ProcessedEventORM(event_id=event_id, consumer_name=consumer_name))
            db.flush()
        return True
    except IntegrityError:
        return False


def complete_job(db: Session, job: JobQueueORM) -> None:
    job.status = "COMPLETED"
    job.lease_expires_at = None
    db.commit()


def fail_job(db: Session, job: JobQueueORM, error: str, retryable: bool = True) -> None:
    job.last_error = error[:1000]
    job.lease_expires_at = None
    if not retryable or job.attempts >= job.max_attempts:
        job.status = "DEAD_LETTER"
    else:
        backoff = (2 ** job.attempts) + random.uniform(0.1, 1.0)
        job.status = "QUEUED"
        job.next_run_at = _utcnow() + timedelta(seconds=backoff)
    db.commit()


def replay_dead_letter_job(db: Session, job_id: str) -> Optional[JobQueueORM]:
    job = (
        db.query(JobQueueORM)
        .filter(JobQueueORM.job_id == job_id, JobQueueORM.status == "DEAD_LETTER")
        .first()
    )
    if not job:
        return None
    job.status = "QUEUED"
    job.attempts = 0
    job.next_run_at = _utcnow()
    job.last_error = None
    db.commit()
    db.refresh(job)
    return job
