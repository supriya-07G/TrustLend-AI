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


def _utc_iso(ts: datetime) -> str:
    """Canonical timestamp used in the event hash (SQLite drops tzinfo, Postgres may shift it)."""
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc).isoformat()


def _event_dict(ev: AuditEventORM) -> dict[str, Any]:
    return {
        "event_id": ev.event_id,
        "loan_id": ev.loan_id,
        "event_type": ev.event_type,
        "actor_id": ev.actor_id,
        "payload_hash": ev.payload_hash,
        "previous_event_hash": ev.previous_event_hash,
        "event_hash": ev.event_hash,
        "timestamp": _utc_iso(ev.timestamp),
        "chain_tx_hash": ev.chain_tx_hash,
    }


def _recompute_hash(ev: dict[str, Any]) -> str:
    return _sha256_hex(
        {
            "event_id": ev["event_id"],
            "loan_id": ev["loan_id"],
            "event_type": ev["event_type"],
            "actor_id": ev["actor_id"],
            "payload_hash": ev["payload_hash"],
            "previous_event_hash": ev["previous_event_hash"],
            "timestamp": ev["timestamp"],
        }
    )


def _verify_events(loan_id: str, events: list[dict[str, Any]]) -> dict[str, Any]:
    """Recompute every event hash and check each link to its predecessor."""
    expected_prev = "0" * 64
    checks: list[dict[str, Any]] = []
    failure: dict[str, Any] | None = None
    for ev in events:
        recomputed = _recompute_hash(ev)
        link_ok = ev["previous_event_hash"] == expected_prev
        hash_ok = recomputed == ev["event_hash"]
        checks.append(
            {
                "event_id": ev["event_id"],
                "event_type": ev["event_type"],
                "stored_hash": ev["event_hash"],
                "recomputed_hash": recomputed,
                "link_ok": link_ok,
                "hash_ok": hash_ok,
            }
        )
        if failure is None and not (link_ok and hash_ok):
            failure = {
                "tampered_event_id": ev["event_id"],
                "reason": (
                    "event content changed: recomputed SHA-256 does not match stored event_hash"
                    if not hash_ok
                    else "broken link: previous_event_hash does not match the prior event"
                ),
            }
        expected_prev = ev["event_hash"]

    return {
        "loan_id": loan_id,
        "verified": failure is None,
        "event_count": len(events),
        "tampered_event_id": failure["tampered_event_id"] if failure else None,
        "reason": failure["reason"] if failure else "all events hash-linked and every hash recomputes",
        "head_hash": events[-1]["event_hash"] if events else None,
        "checks": checks,
    }


def _load_events(db: Session, loan_id: str) -> list[dict[str, Any]]:
    rows = (
        db.query(AuditEventORM)
        .filter(AuditEventORM.loan_id == loan_id)
        .order_by(AuditEventORM.timestamp.asc())
        .all()
    )
    return [_event_dict(r) for r in rows]


def verify_audit_chain(db: Session, loan_id: str) -> dict[str, Any]:
    """Verify hash-link integrity and recompute every stored event hash for a loan."""
    return _verify_events(loan_id, _load_events(db, loan_id))


def simulate_tamper(db: Session, loan_id: str) -> dict[str, Any]:
    """Alter an in-memory copy of the history and run the same verifier on it.

    The stored history is never modified; the result shows which event the verifier flags.
    """
    events = _load_events(db, loan_id)
    if not events:
        return {
            "loan_id": loan_id,
            "verified": True,
            "event_count": 0,
            "tampered_event_id": None,
            "reason": "no events to tamper with",
            "simulation": None,
            "checks": [],
        }
    copy = [dict(e) for e in events]
    target = copy[len(copy) // 2]
    original_actor = target["actor_id"]
    target["actor_id"] = "attacker_999"
    result = _verify_events(loan_id, copy)
    original = _verify_events(loan_id, events)
    return {
        **result,
        "simulation": {
            "altered_event_id": target["event_id"],
            "altered_field": "actor_id",
            "original_value": original_actor,
            "altered_value": "attacker_999",
            "original_history_verified": original["verified"],
        },
    }
