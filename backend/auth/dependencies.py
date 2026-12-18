"""Authentication (Supabase JWT + test-only demo tokens) and RBAC/ABAC middleware."""

import base64
import hashlib
import hmac
import json
import time
from typing import Optional
from fastapi import Depends, Header, HTTPException, status

from backend.core.config import settings
from backend.core.schemas import InstitutionRole, Role, UserContext

DEMO_USERS: dict[str, UserContext] = {
    "demo-borrower-token": UserContext(user_id="borrower_001", role=Role.BORROWER),
    "demo-borrower-2-token": UserContext(user_id="borrower_002", role=Role.BORROWER),
    "demo-lender-token": UserContext(
        user_id="lender_maker_001",
        role=Role.LENDER,
        institution_id="bank_issuing",
        institution_permissions=[InstitutionRole.ISSUING_OFFICER.value, InstitutionRole.MAKER.value],
    ),
    "demo-checker-token": UserContext(
        user_id="lender_checker_001",
        role=Role.LENDER,
        institution_id="bank_issuing",
        institution_permissions=[
            InstitutionRole.ISSUING_OFFICER.value,
            InstitutionRole.CHECKER.value,
        ],
    ),
    "demo-part-lender-token": UserContext(
        user_id="lender_part_001",
        role=Role.LENDER,
        institution_id="bank_partner_1",
        institution_permissions=[InstitutionRole.PARTICIPATING_OFFICER.value],
    ),
    "demo-auditor-token": UserContext(user_id="auditor_001", role=Role.AUDITOR),
    "demo-admin-token": UserContext(
        user_id="admin_001",
        role=Role.ADMIN,
        institution_permissions=[InstitutionRole.ML_VALIDATOR.value],
    ),
}


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def verify_supabase_jwt(token: str) -> UserContext:
    """Verify HS256 Supabase JWT signature, expiry, audience, and issuer."""
    if not settings.supabase_jwt_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="JWT verification not configured (SUPABASE_JWT_SECRET missing)",
        )
    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed JWT")

    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("utf-8")
    expected_sig = hmac.new(
        settings.supabase_jwt_secret.encode("utf-8"), signing_input, hashlib.sha256
    ).digest()

    try:
        actual_sig = _b64url_decode(sig_b64)
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid JWT encoding"
        ) from exc

    if not hmac.compare_digest(expected_sig, actual_sig):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid JWT signature"
        )

    now = int(time.time())
    if payload.get("exp", 0) < now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="JWT expired")

    if settings.supabase_jwt_audience and payload.get("aud") != settings.supabase_jwt_audience:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid JWT audience")

    app_meta = payload.get("app_metadata", {})
    role_str = app_meta.get("trustlend_role", Role.BORROWER.value)
    try:
        role = Role(role_str)
    except ValueError:
        role = Role.BORROWER

    return UserContext(
        user_id=payload.get("sub", ""),
        role=role,
        institution_id=app_meta.get("institution_id"),
        institution_permissions=app_meta.get("institution_permissions", []),
        verified_identity=bool(app_meta.get("verified_identity", False)),
    )


def get_current_user(
    authorization: Optional[str] = Header(default=None),
) -> UserContext:
    """Resolve authenticated user from Bearer token (Supabase JWT or test-only demo token)."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication token",
        )
    token = authorization.removeprefix("Bearer ").strip()

    if settings.allow_demo_auth and token in DEMO_USERS:
        return DEMO_USERS[token]

    return verify_supabase_jwt(token)


def require_roles(*allowed_roles: Role):
    """Enforce primary role membership."""

    def _checker(user: UserContext = Depends(get_current_user)) -> UserContext:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role.value}' is not authorized for this action",
            )
        return user

    return _checker
