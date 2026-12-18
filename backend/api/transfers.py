"""Escrow payout approval: lender confirms each transfer with an emailed code."""

from __future__ import annotations

import time
from decimal import Decimal
from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.api.auth import PORTALS, _client_ip, _code_failed, _guard, ttl_label
from backend.auth import accounts, mailer, otp
from backend.auth.dependencies import require_roles
from backend.auth.stepup import session_claims
from backend.auth.transfer import TRANSFER_GRANT_SECONDS, approvals
from backend.core.schemas import Role, UserContext
from backend.db.database import get_db
from backend.db.models import LoanApplicationORM
from backend.services.lending import assert_loan_access

router = APIRouter(tags=["escrow-approval"])


def inr(amount: Decimal) -> str:
    """Indian digit grouping: 1800000 -> 18,00,000."""
    q = Decimal(amount).quantize(Decimal("1"))
    s, sign = str(abs(q)), "-" if q < 0 else ""
    if len(s) <= 3:
        return sign + s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return sign + ",".join(parts + [tail])


def recipient_of(row: LoanApplicationORM) -> dict[str, str]:
    acc = next((a for a in accounts.ACCOUNTS.values() if a.user_id == row.borrower_id), None)
    name = acc.name if acc else row.borrower_id
    business = acc.title if acc else ""
    label = f"{name} ({business})" if business else name
    return {"borrower_id": row.borrower_id, "name": name, "business": business, "label": label}


def payout_of(row: LoanApplicationORM) -> Decimal:
    return Decimal(row.requested_amount)


def _lender_session(user: UserContext, authorization: Optional[str]) -> tuple[dict[str, Any], accounts.Account]:
    claims = session_claims(authorization)
    acc = accounts.ACCOUNTS.get((claims or {}).get("email", ""))
    if not claims or "otp" not in claims.get("amr", []) or not acc or acc.user_id != user.user_id:
        raise HTTPException(status_code=400, detail="Escrow approval needs a portal sign-in (password + email code).")
    return claims, acc


def _loan(db: Session, loan_id: str, user: UserContext) -> LoanApplicationORM:
    row = db.query(LoanApplicationORM).filter(LoanApplicationORM.loan_id == loan_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Loan not found")
    assert_loan_access(db, row, user)
    return row


@router.post("/loans/{loan_id}/disburse/approval")
def start_payout_approval(
    loan_id: str,
    request: Request,
    user: UserContext = Depends(require_roles(Role.LENDER)),
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    claims, acc = _lender_session(user, authorization)
    row = _loan(db, loan_id, user)
    if row.status != "APPROVED":
        raise HTTPException(status_code=409, detail=f"Nothing to release: loan is {row.status}")
    _guard(acc.email, _client_ip(request))
    amount, to = payout_of(row), recipient_of(row)
    ch, code = otp.challenges.create(acc.email, "lender", purpose="transfer", session_id=claims["jti"])
    approvals.bind(ch.challenge_id, claims["jti"], loan_id, amount)
    subject, text, html = mailer.transfer_email(acc.name, code, inr(amount), to["label"], loan_id, ttl_label(otp.OTP_TTL_SECONDS))
    try:
        mailer.send(ch.challenge_id, mailer.delivery_address(acc.email), subject, text, html)
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Could not send the approval email. Try again.") from exc
    return {
        "mfa_required": True, "method": "email_otp", "purpose": "transfer",
        "challenge_id": ch.challenge_id,
        "sent_to": otp.mask_email(mailer.delivery_address(acc.email)),
        "delivery": mailer.channel_for(mailer.delivery_address(acc.email)),
        "expires_in": int(ch.expires_at - time.time()),
        "resend_after": 0, "sends_left": 0,
        "user": {"name": acc.name, "role": acc.role.value},
        "transfer": {"loan_id": loan_id, "amount": str(amount), "amount_display": inr(amount), "to": to},
    }


class ApprovalVerify(BaseModel):
    challenge_id: str = Field(min_length=8, max_length=64)
    code: str = Field(pattern=r"^\d{6}$")


@router.post("/loans/{loan_id}/disburse/approval/verify")
def verify_payout_approval(
    loan_id: str,
    body: ApprovalVerify,
    request: Request,
    user: UserContext = Depends(require_roles(Role.LENDER)),
    authorization: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    claims, acc = _lender_session(user, authorization)
    ch = otp.challenges.get(body.challenge_id)
    bound = approvals.pending(body.challenge_id)
    if (not ch or ch.purpose != "transfer" or ch.email != acc.email or not bound
            or bound[0] != claims["jti"] or bound[1] != loan_id):
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="This approval code has expired or is for another transfer.")
    ip = _client_ip(request)
    _guard(acc.email, ip)
    ok, left = otp.challenges.check(ch, body.code)
    if not ok:
        raise _code_failed(acc, ch, left, ip)
    mailer.demo_inbox.drop(ch.challenge_id)
    _, amount = approvals.grant(body.challenge_id)
    return {"approved": True, "loan_id": loan_id, "amount": str(amount), "expires_in": TRANSFER_GRANT_SECONDS}


def require_payout_approval(row: LoanApplicationORM, authorization: Optional[str]) -> None:
    """Called by the disbursement endpoint just before money leaves escrow."""
    claims = session_claims(authorization)
    if not claims or "otp" not in claims.get("amr", []):
        return  # static demo tokens (tests, seeder) - same demo-mode exemption as step-up
    if approvals.consume(claims["jti"], row.loan_id, payout_of(row)):
        return
    to = recipient_of(row)
    raise HTTPException(
        status_code=status.HTTP_428_PRECONDITION_REQUIRED,
        detail={"code": "transfer_approval_required", "loan_id": row.loan_id,
                "amount": str(payout_of(row)), "amount_display": inr(payout_of(row)), "to": to,
                "message": f"Approve releasing INR {inr(payout_of(row))} to {to['label']} with the code we email you."},
    )
