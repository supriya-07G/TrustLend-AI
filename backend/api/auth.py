"""Role-based portal login: email + password -> signed Ed25519 session credential."""

from __future__ import annotations

import os
import time
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field

from backend.auth import accounts
from backend.auth.dependencies import get_current_user
from backend.core.config import settings
from backend.core.schemas import Role, UserContext
from backend.identity_proof.demo import issue as issue_ed25519, verify as verify_ed25519

router = APIRouter(prefix="/auth", tags=["auth"])

SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", "3600"))

PORTALS: dict[str, dict[str, Any]] = {
    "borrower": {"role": Role.BORROWER, "label": "Borrower portal"},
    "lender": {"role": Role.LENDER, "label": "Lender portal"},
    "auditor": {"role": Role.AUDITOR, "label": "Auditor portal"},
    "admin": {"role": Role.ADMIN, "label": "Admin console"},
}


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)
    portal: Literal["borrower", "lender", "auditor", "admin"]


def _require_demo_login() -> None:
    if not settings.allow_demo_auth:
        raise HTTPException(status_code=403, detail="Portal login is disabled; sign in with Supabase Auth")


def _public_user(acc: accounts.Account) -> dict[str, Any]:
    return {
        "user_id": acc.user_id,
        "email": acc.email,
        "name": acc.name,
        "title": acc.title,
        "role": acc.role.value,
        "persona_key": acc.persona_key,
        "institution_id": acc.institution_id,
        "permissions": acc.permissions,
    }


@router.get("/portals")
def list_portals() -> dict[str, Any]:
    """Portals and the synthetic demo accounts that may sign in to each (no secrets)."""
    _require_demo_login()
    default_pw = "DEMO_ACCOUNT_PASSWORD" not in os.environ
    return {
        "session_ttl_seconds": SESSION_TTL_SECONDS,
        "max_failed_attempts": accounts.MAX_FAILED_ATTEMPTS,
        "lockout_seconds": accounts.LOCKOUT_SECONDS,
        # Only reveal the password hint while the published demo default is in use.
        "demo_password_hint": accounts.DEFAULT_DEMO_PASSWORD if default_pw else None,
        "portals": [
            {
                "key": key,
                "label": p["label"],
                "role": p["role"].value,
                "accounts": [
                    {"email": a.email, "name": a.name, "title": a.title}
                    for a in accounts.ACCOUNTS.values()
                    if a.role == p["role"]
                ],
            }
            for key, p in PORTALS.items()
        ],
    }


@router.post("/login")
def login(body: LoginRequest) -> dict[str, Any]:
    _require_demo_login()
    email = body.email.strip().lower()

    wait = accounts.throttle.locked_for(email)
    if wait:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed attempts. Account locked for {wait} more seconds.",
            headers={"Retry-After": str(wait)},
        )

    acc = accounts.authenticate(email, body.password)
    if acc is None:
        left = accounts.throttle.fail(email)
        if left == 0:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed attempts. Account locked for {accounts.LOCKOUT_SECONDS} seconds.",
                headers={"Retry-After": str(accounts.LOCKOUT_SECONDS)},
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid email or password. {left} attempt{'s' if left != 1 else ''} left before a temporary lock.",
        )

    portal_role = PORTALS[body.portal]["role"]
    if acc.role != portal_role:
        # Correct password, wrong door: say which portal this account belongs to.
        right = next(k for k, p in PORTALS.items() if p["role"] == acc.role)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": f"This is a {acc.role.value} account. It cannot sign in to the {PORTALS[body.portal]['label'].lower()}.",
                "correct_portal": right,
            },
        )

    accounts.throttle.reset(email)
    token = issue_ed25519(
        acc.user_id,
        acc.role.value,
        ttl_seconds=SESSION_TTL_SECONDS,
        inst=acc.institution_id,
        perms=acc.permissions or None,
        email=acc.email,
        name=acc.name,
    )
    claims = verify_ed25519(token)
    return {
        "token": token,
        "token_type": "Ed25519-signed credential",
        "expires_at": claims["exp"],
        "issued_at": claims["iat"],
        "session_id": claims["jti"],
        "user": _public_user(acc),
    }


def _claims(authorization: Optional[str]) -> Optional[dict[str, Any]]:
    token = (authorization or "").removeprefix("Bearer ").strip()
    if not token or "." in token:
        return None
    try:
        return verify_ed25519(token)
    except Exception:
        return None


@router.get("/session")
def current_session(
    user: UserContext = Depends(get_current_user),
    authorization: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    claims = _claims(authorization) or {}
    exp = claims.get("exp")
    return {
        "authenticated": True,
        "user_id": user.user_id,
        "role": user.role.value,
        "institution_id": user.institution_id,
        "permissions": user.institution_permissions,
        "verified_identity": user.verified_identity,
        "email": claims.get("email"),
        "name": claims.get("name"),
        "session_id": claims.get("jti"),
        "expires_at": exp,
        "expires_in": max(0, int(exp - time.time())) if exp else None,
    }


@router.post("/logout")
def logout(
    _user: UserContext = Depends(get_current_user),
    authorization: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    claims = _claims(authorization)
    if claims and claims.get("jti"):
        accounts.revoked.revoke(claims["jti"], claims["exp"])
        return {"signed_out": True, "session_id": claims["jti"]}
    return {"signed_out": True, "session_id": None}
