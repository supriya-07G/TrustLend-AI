"""Borrower credit limits: total open exposure a borrower may carry.

Exposure = requested amount of loans still in the pipeline (SUBMITTED, UNDER_REVIEW,
APPROVED, DISPUTED) + outstanding balance of ACTIVE loans. CLOSED and REJECTED loans
don't count. All arithmetic uses Decimal.
"""

from __future__ import annotations

import os
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.core.schemas import Role
from backend.db.models import BorrowerCreditLimitORM, BorrowerLimitChangeORM, LoanApplicationORM

DEFAULT_LIMIT = Decimal(os.getenv("DEFAULT_BORROWER_LIMIT", "500000"))
# Governance caps: a lender officer may set up to 50 lakh; above that needs an admin.
ROLE_CAPS = {
    Role.LENDER: Decimal(os.getenv("LENDER_LIMIT_CAP", "5000000")),
    Role.ADMIN: Decimal(os.getenv("ADMIN_LIMIT_CAP", "50000000")),
}
PIPELINE = {"SUBMITTED", "UNDER_REVIEW", "APPROVED", "DISPUTED"}


def exposure(db: Session, borrower_id: str, exclude_loan: Optional[str] = None) -> Decimal:
    total = Decimal("0")
    q = db.query(LoanApplicationORM).filter(LoanApplicationORM.borrower_id == borrower_id)
    for row in q.all():
        if row.loan_id == exclude_loan:
            continue
        if row.status in PIPELINE:
            total += Decimal(row.requested_amount)
        elif row.status == "ACTIVE":
            total += Decimal(row.outstanding_balance)
    return total


def limit_row(db: Session, borrower_id: str) -> Optional[BorrowerCreditLimitORM]:
    return db.query(BorrowerCreditLimitORM).filter(BorrowerCreditLimitORM.borrower_id == borrower_id).first()


def summary(db: Session, borrower_id: str) -> dict[str, Any]:
    row = limit_row(db, borrower_id)
    limit = Decimal(row.limit_amount) if row else DEFAULT_LIMIT
    used = exposure(db, borrower_id)
    return {
        "borrower_id": borrower_id,
        "limit_amount": str(limit),
        "used_amount": str(used),
        "available_amount": str(max(Decimal("0"), limit - used)),
        "utilisation_pct": float(round(used / limit * 100, 1)) if limit > 0 else 100.0,
        "is_default": row is None,
        "updated_by": row.updated_by if row else None,
        "updated_role": row.updated_role if row else None,
        "reason": row.reason if row else "Platform default limit",
        "updated_at": row.updated_at.isoformat() if row else None,
    }


def check(db: Session, borrower_id: str, amount: Decimal, exclude_loan: Optional[str] = None) -> Optional[str]:
    """Return an error message if `amount` on top of current exposure exceeds the limit."""
    row = limit_row(db, borrower_id)
    limit = Decimal(row.limit_amount) if row else DEFAULT_LIMIT
    used = exposure(db, borrower_id, exclude_loan)
    if used + Decimal(amount) > limit:
        avail = max(Decimal("0"), limit - used)
        return (
            f"Borrowing limit exceeded: limit INR {limit:,.2f}, already used INR {used:,.2f}, "
            f"available INR {avail:,.2f}, requested INR {Decimal(amount):,.2f}."
        )
    return None


def set_limit(db: Session, borrower_id: str, amount: Decimal, actor_id: str, role: Role, reason: str) -> dict[str, Any]:
    row = limit_row(db, borrower_id)
    old = Decimal(row.limit_amount) if row else None
    if row is None:
        row = BorrowerCreditLimitORM(borrower_id=borrower_id)
        db.add(row)
    row.limit_amount = amount
    row.updated_by = actor_id
    row.updated_role = role.value
    row.reason = reason
    from backend.db.models import _utcnow
    row.updated_at = _utcnow()
    db.add(BorrowerLimitChangeORM(
        borrower_id=borrower_id, old_amount=old, new_amount=amount,
        changed_by=actor_id, changed_role=role.value, reason=reason,
    ))
    db.commit()
    return summary(db, borrower_id)


def history(db: Session, borrower_id: str) -> list[dict[str, Any]]:
    rows = (db.query(BorrowerLimitChangeORM)
            .filter(BorrowerLimitChangeORM.borrower_id == borrower_id)
            .order_by(BorrowerLimitChangeORM.id.desc()).all())
    return [{
        "old_amount": str(r.old_amount) if r.old_amount is not None else None,
        "new_amount": str(r.new_amount), "changed_by": r.changed_by, "changed_role": r.changed_role,
        "reason": r.reason, "created_at": r.created_at.isoformat(),
    } for r in rows]
