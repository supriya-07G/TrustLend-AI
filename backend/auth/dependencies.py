"""Authentication (Supabase ES256 JWKS / HS256 JWT + P3 Ed25519 identity + demo tokens)."""

import json
from typing import Any, Optional
import jwt
from jwt.algorithms import ECAlgorithm
from fastapi import Depends, Header, HTTPException, status

from backend.core.config import settings
from backend.core.schemas import InstitutionRole, Role, UserContext
from backend.identity_proof.demo import verify as verify_ed25519_demo
from backend.auth.accounts import revoked

DEMO_USERS: dict[str, UserContext] = {
    "demo-borrower-token": UserContext(user_id="borrower_001", role=Role.BORROWER),
    "demo-borrower-2-token": UserContext(user_id="borrower_002", role=Role.BORROWER),
    "demo-borrower-3-token": UserContext(user_id="borrower_003", role=Role.BORROWER),
    "demo-borrower-4-token": UserContext(user_id="borrower_004", role=Role.BORROWER),
    "demo-borrower-5-token": UserContext(user_id="borrower_005", role=Role.BORROWER),
    "demo-borrower-6-token": UserContext(user_id="borrower_006", role=Role.BORROWER),
    "demo-borrower-7-token": UserContext(user_id="borrower_007", role=Role.BORROWER),
    "demo-borrower-8-token": UserContext(user_id="borrower_008", role=Role.BORROWER),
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


def _resolve_es256_key(kid: Optional[str]) -> Any:
    if not settings.supabase_jwks_json:
        return None
    try:
        jwks = json.loads(settings.supabase_jwks_json)
        for key_dict in jwks.get("keys", []):
            if kid and key_dict.get("kid") != kid:
                continue
            if key_dict.get("kty") == "EC":
                return ECAlgorithm.from_jwk(json.dumps(key_dict))
    except Exception:
        return None
    return None


def verify_supabase_jwt(token: str) -> UserContext:
    """Verify Supabase JWT (ES256 via JWKS or HS256 via secret) with exp/aud/iss checks."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed JWT header"
        ) from exc

    alg = header.get("alg", "")
    kid = header.get("kid")
    decode_kwargs: dict[str, Any] = {
        "options": {"require": ["exp", "sub"]},
    }
    if settings.supabase_jwt_audience:
        decode_kwargs["audience"] = settings.supabase_jwt_audience
    if settings.supabase_jwt_issuer:
        decode_kwargs["issuer"] = settings.supabase_jwt_issuer

    try:
        if alg == "ES256":
            pub_key = _resolve_es256_key(kid)
            if not pub_key:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="ES256 JWKS key not configured",
                )
            payload = jwt.decode(token, pub_key, algorithms=["ES256"], **decode_kwargs)
        elif alg == "HS256":
            if not settings.supabase_jwt_secret:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="HS256 JWT verification not configured",
                )
            payload = jwt.decode(
                token, settings.supabase_jwt_secret, algorithms=["HS256"], **decode_kwargs
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Unsupported JWT algorithm: {alg}",
            )
    except HTTPException:
        raise
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="JWT expired") from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid JWT: {exc}"
        ) from exc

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
    """Resolve authenticated user from Supabase JWT, P3 Ed25519 credential, or demo token."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication token",
        )
    token = authorization.removeprefix("Bearer ").strip()

    if settings.allow_demo_auth:
        if token in DEMO_USERS:
            if not settings.allow_demo_tokens:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Demo tokens are disabled")
            return DEMO_USERS[token]
        if "." not in token:
            # Verify P3 Ed25519 signed credential
            try:
                claims = verify_ed25519_demo(token)
                if revoked.is_revoked(claims.get("jti")):
                    raise ValueError("signed out")
                if "otp" not in claims.get("amr", []) and not settings.allow_demo_tokens:
                    raise ValueError("demo credential without second factor")
                role = Role(claims["role"])
                default_inst = "bank_issuing" if role == Role.LENDER else None
                return UserContext(
                    user_id=claims["sub"],
                    role=role,
                    institution_id=claims.get("inst", default_inst),
                    institution_permissions=list(claims.get("perms", [])),
                    verified_identity=True,
                )
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired signed identity credential",
                ) from exc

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
