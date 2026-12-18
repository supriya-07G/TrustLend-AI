"""Authentication and role-based access control (RBAC) dependencies."""

from typing import Optional
from fastapi import Depends, Header, HTTPException, status

from backend.core.schemas import Role, UserContext

DEMO_USERS: dict[str, UserContext] = {
    "demo-borrower-token": UserContext(user_id="borrower_001", role=Role.BORROWER),
    "demo-lender-token": UserContext(
        user_id="lender_001", role=Role.LENDER, institution_id="bank_issuing"
    ),
    "demo-auditor-token": UserContext(user_id="auditor_001", role=Role.AUDITOR),
    "demo-admin-token": UserContext(user_id="admin_001", role=Role.ADMIN),
}


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    x_demo_user: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None),
) -> UserContext:
    """Resolve authenticated demo user from Bearer token or demo headers."""
    if authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ").strip()
        if token in DEMO_USERS:
            return DEMO_USERS[token]
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired demo token",
        )

    if x_demo_user and x_demo_role:
        try:
            role = Role(x_demo_role.lower())
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid role: {x_demo_role}",
            ) from exc
        return UserContext(user_id=x_demo_user, role=role)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing authentication credentials",
    )


def require_roles(*allowed_roles: Role):
    """Dependency factory enforcing role-based access control."""

    def _checker(user: UserContext = Depends(get_current_user)) -> UserContext:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role.value}' is not authorized for this action",
            )
        return user

    return _checker
