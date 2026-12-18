"""Borrower borrowing limits: borrowers read their own; lenders and admins set them."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.auth import accounts
from backend.auth.dependencies import DEMO_USERS, require_roles
from backend.auth.stepup import require_step_up
from backend.core.schemas import Role, UserContext
from backend.db.database import get_db
from backend.db.models import BorrowerCreditLimitORM, LoanApplicationORM
from backend.services import credit_limits as cl

router = APIRouter(prefix="/credit-limits", tags=["credit-limits"])


class LimitUpdate(BaseModel):
    limit_amount: Decimal = Field(ge=Decimal("0"), max_digits=14, decimal_places=2)
    reason: str = Field(min_length=5, max_length=300)


def _profiles() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for a in accounts.ACCOUNTS.values():
        if a.role == Role.BORROWER:
            out[a.user_id] = {"name": a.name, "business": a.title, "email": a.email}
    from backend.auth.registration import active_borrowers
    for a in active_borrowers():
        out.setdefault(a.user_id, {"name": a.name, "business": a.title, "email": a.email})
    for u in DEMO_USERS.values():
        if u.role == Role.BORROWER:
            out.setdefault(u.user_id, {"name": u.user_id, "business": None, "email": None})
    return out


def _known_borrowers(db: Session) -> dict[str, dict[str, Any]]:
    profiles = _profiles()
    for (bid,) in db.query(LoanApplicationORM.borrower_id).distinct().all():
        profiles.setdefault(bid, {"name": bid, "business": None, "email": None})
    for (bid,) in db.query(BorrowerCreditLimitORM.borrower_id).all():
        profiles.setdefault(bid, {"name": bid, "business": None, "email": None})
    return profiles


@router.get("/me")
def my_limit(
    user: UserContext = Depends(require_roles(Role.BORROWER)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return cl.summary(db, user.user_id)


@router.get("")
def list_limits(
    user: UserContext = Depends(require_roles(Role.LENDER, Role.ADMIN, Role.AUDITOR)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = []
    for bid, prof in sorted(_known_borrowers(db).items()):
        s = cl.summary(db, bid)
        s.update(prof)
        rows.append(s)
    return {
        "default_limit": str(cl.DEFAULT_LIMIT),
        "your_cap": str(cl.ROLE_CAPS.get(user.role, Decimal("0"))),
        "can_edit": user.role in cl.ROLE_CAPS,
        "borrowers": rows,
    }


@router.get("/{borrower_id}")
def get_limit(
    borrower_id: str,
    user: UserContext = Depends(require_roles(Role.LENDER, Role.ADMIN, Role.AUDITOR)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    known = _known_borrowers(db)
    if borrower_id not in known:
        raise HTTPException(status_code=404, detail="Unknown borrower")
    s = cl.summary(db, borrower_id)
    s.update(known[borrower_id])
    s["history"] = cl.history(db, borrower_id)
    return s


@router.put("/{borrower_id}")
def update_limit(
    borrower_id: str,
    body: LimitUpdate,
    user: UserContext = Depends(require_roles(Role.LENDER, Role.ADMIN)),
    _step_up: UserContext = Depends(require_step_up),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if borrower_id not in _known_borrowers(db):
        raise HTTPException(status_code=404, detail="Unknown borrower")
    cap = cl.ROLE_CAPS[user.role]
    if body.limit_amount > cap:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"A {user.role.value} can set limits up to INR {cap:,.2f}. Ask an administrator for more.",
        )
    s = cl.set_limit(db, borrower_id, body.limit_amount, user.user_id, user.role, body.reason.strip())
    if Decimal(s["used_amount"]) > body.limit_amount:
        s["warning"] = "Limit is below current exposure: new applications are blocked until it is repaid."
    return s
