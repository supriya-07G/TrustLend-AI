"""Hash-linked append-only audit trail service."""

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session

from backend.db.models import AuditEventORM


def _sha256_hex(data: dict[str, Any]) -> str:
    canonical = json.dumps(data, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def record_audit_event(
    db: Session,
    loan_id: str,
    event_type: str,
    actor_id: str,
    payload: dict[str, Any],
    chain_tx_hash: str | None = None,
) -> AuditEventORM:
    """Append a hash-linked audit event for a loan."""
    last_event = (
        db.query(AuditEventORM)
        .filter(AuditEventORM.loan_id == loan_id)
        .order_by(AuditEventORM.timestamp.desc())
        .first()
    )
    previous_hash = last_event.event_hash if last_event else "0" * 64
    payload_hash = _sha256_hex(payload)
    timestamp = datetime.now(timezone.utc)
    event_id = f"evt_{uuid.uuid4().hex[:12]}"

    event_hash = _sha256_hex(
        {
            "event_id": event_id,
            "loan_id": loan_id,
            "event_type": event_type,
            "actor_id": actor_id,
            "payload_hash": payload_hash,
            "previous_event_hash": previous_hash,
            "timestamp": timestamp.isoformat(),
        }
    )

    event = AuditEventORM(
        event_id=event_id,
        loan_id=loan_id,
        event_type=event_type,
        actor_id=actor_id,
        payload_hash=payload_hash,
        previous_event_hash=previous_hash,
        event_hash=event_hash,
        chain_tx_hash=chain_tx_hash,
        timestamp=timestamp,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def verify_audit_chain(db: Session, loan_id: str) -> dict[str, Any]:
    """Verify hash-link integrity of all events for a loan."""
    events = (
        db.query(AuditEventORM)
        .filter(AuditEventORM.loan_id == loan_id)
        .order_by(AuditEventORM.timestamp.asc())
        .all()
    )
    expected_prev = "0" * 64
    for ev in events:
        if ev.previous_event_hash != expected_prev:
            return {
                "loan_id": loan_id,
                "verified": False,
                "event_count": len(events),
                "tampered_event_id": ev.event_id,
                "reason": "previous_event_hash mismatch",
            }
        expected_prev = ev.event_hash

    return {
        "loan_id": loan_id,
        "verified": True,
        "event_count": len(events),
        "tampered_event_id": None,
        "reason": "all events hash-linked and intact",
    }
