"""Step-up verification for money actions.

Escrow funding, disbursement, repayments and the checker's authorisation need a fresh
email code on top of the signed-in session. One verified code opens a short window
(STEP_UP_WINDOW_SECONDS, default 10 minutes) bound to that session id, so a user doing
several money actions in a row is asked once, not every time.

Only portal sessions (credentials whose `amr` includes "otp") are subject to step-up.
Static demo tokens used by tests and the seeder are a demo-mode backdoor and are not.
"""

from __future__ import annotations

import os
import threading
import time
from typing import Any, Optional

from fastapi import Depends, Header, HTTPException, status

from backend.auth.dependencies import get_current_user
from backend.core.schemas import UserContext
from backend.identity_proof.demo import verify as verify_ed25519

STEP_UP_WINDOW_SECONDS = int(os.getenv("STEP_UP_WINDOW_SECONDS", "600"))


class StepUpGrants:
    def __init__(self) -> None:
        self._until: dict[str, float] = {}
        self._lock = threading.Lock()

    def grant(self, session_id: str) -> float:
        until = time.time() + STEP_UP_WINDOW_SECONDS
        with self._lock:
            now = time.time()
            self._until = {k: v for k, v in self._until.items() if v > now}
            self._until[session_id] = until
        return until

    def remaining(self, session_id: Optional[str]) -> int:
        if not session_id:
            return 0
        with self._lock:
            return max(0, int(self._until.get(session_id, 0) - time.time()))

    def revoke(self, session_id: str) -> None:
        with self._lock:
            self._until.pop(session_id, None)

    def clear(self) -> None:
        with self._lock:
            self._until.clear()


grants = StepUpGrants()


def session_claims(authorization: Optional[str]) -> Optional[dict[str, Any]]:
    token = (authorization or "").removeprefix("Bearer ").strip()
    if not token or "." in token:
        return None
    try:
        return verify_ed25519(token)
    except Exception:
        return None


def require_step_up(
    user: UserContext = Depends(get_current_user),
    authorization: Optional[str] = Header(default=None),
) -> UserContext:
    claims = session_claims(authorization)
    if not claims or "otp" not in claims.get("amr", []):
        return user
    if grants.remaining(claims.get("jti")) > 0:
        return user
    raise HTTPException(
        status_code=status.HTTP_428_PRECONDITION_REQUIRED,
        detail={
            "code": "step_up_required",
            "message": "Confirm this money action with the code we email you.",
            "window_seconds": STEP_UP_WINDOW_SECONDS,
        },
    )
