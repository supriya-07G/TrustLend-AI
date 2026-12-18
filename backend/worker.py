"""Standalone Python background worker for TrustLend AI outbox and durable queues."""

import logging
import time
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.core.logging import configure_logging
from backend.db.database import SessionLocal
from backend.events.bus import (
    claim_next_job,
    complete_job,
    dispatch_outbox_events,
    fail_job,
    mark_event_processed_idempotent,
)
from backend.ml.registry import model_registry

logger = logging.getLogger("trustlend.worker")

QUEUES = [
    "risk.queue",
    "document.queue",
    "ledger.queue",
    "reconciliation.queue",
    "audit.queue",
    "notification.queue",
]


def process_single_cycle(db: Session) -> int:
    """Run one outbox dispatch + one poll across all durable queues."""
    dispatch_outbox_events(db)
    processed_count = 0

    for q in QUEUES:
        job = claim_next_job(db, q)
        if not job:
            continue
        try:
            is_new = mark_event_processed_idempotent(db, job.event_id, consumer_name=q)
            if not is_new:
                complete_job(db, job)
                processed_count += 1
                continue

            if q == "risk.queue":
                # Do not continuously retry unavailable models
                borrower_status = model_registry.get("borrower").status.value
                if borrower_status != "READY":
                    logger.info(
                        "Borrower model %s; leaving risk request %s in WAITING_FOR_MODEL",
                        borrower_status,
                        job.payload.get("aggregate_id"),
                    )
            complete_job(db, job)
            processed_count += 1
        except Exception as exc:
            logger.exception("Job %s on %s failed", job.job_id, q)
            fail_job(db, job, str(exc), retryable=True)

    return processed_count


def run_worker_forever() -> None:
    configure_logging()
    model_registry.initialize()
    logger.info("TrustLend AI background worker started")
    while True:
        db = SessionLocal()
        try:
            process_single_cycle(db)
        finally:
            db.close()
        time.sleep(settings.worker_poll_interval_sec)


if __name__ == "__main__":
    run_worker_forever()
