"""Role-based portal login: email + password -> signed Ed25519 session credential."""

from __future__ import annotations

import os
import time
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator

from backend.auth import accounts, mailer, otp, stepup, registration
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


REGISTRATION_OPEN = os.getenv("ALLOW_SELF_REGISTRATION", "true").lower() in ("1", "true", "yes")


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)
    portal: Literal["borrower", "lender", "auditor", "admin"]

    @field_validator("email")
    @classmethod
    def _valid_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not mailer._EMAIL_RE.match(v) or any(c in v for c in "\r\n<>,;\"'"):
            raise ValueError("Enter a valid email address")
        return v


class VerifyRequest(BaseModel):
    challenge_id: str = Field(min_length=8, max_length=64)
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class ResendRequest(BaseModel):
    challenge_id: str = Field(min_length=8, max_length=64)


def _client_ip(request: Request) -> str:
    # Railway/most proxies append the real peer as the last X-Forwarded-For hop.
    xff = request.headers.get("x-forwarded-for", "")
    hop = xff.split(",")[-1].strip() if xff else ""
    return hop or (request.client.host if request.client else "unknown")


def _guard(email: Optional[str], ip: str) -> None:
    """429 if this IP or this account is temporarily locked."""
    wait = accounts.ip_limiter.blocked_for(ip)
    if wait:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail=f"Too many failed attempts from this network. Try again in {wait} seconds.",
                            headers={"Retry-After": str(wait)})
    wait = accounts.throttle.locked_for(email) if email else 0
    if wait:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail=f"Too many failed attempts. Account locked for {wait} more seconds.",
                            headers={"Retry-After": str(wait)})


def _code_failed(acc: accounts.Account, ch: otp.Challenge, left: int, ip: str) -> HTTPException:
    """Every wrong code counts toward the account lock, so codes can't be farmed by logging in again."""
    accounts.ip_limiter.fail(ip)
    acct_left = accounts.throttle.fail(acc.email)
    if acct_left == 0:
        otp.challenges.drop_for(acc.email)
        mailer.demo_inbox.drop(ch.challenge_id)
        return HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                             detail=f"Too many wrong codes. Account locked for {accounts.LOCKOUT_SECONDS} seconds.",
                             headers={"Retry-After": str(accounts.LOCKOUT_SECONDS)})
    if left == 0:
        mailer.demo_inbox.drop(ch.challenge_id)
        return HTTPException(status_code=status.HTTP_410_GONE,
                             detail="Too many wrong codes. This code is cancelled; request a new one.")
    n = min(left, acct_left)
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                         detail=f"Incorrect code. {n} attempt{'s' if n != 1 else ''} left.")


def _send_cooldown(email: str, purpose: str) -> None:
    prev = otp.challenges.latest(email, purpose)
    wait = int(prev.last_sent + otp.OTP_RESEND_COOLDOWN - time.time()) if prev else 0
    if wait > 0:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail=f"A code was just sent. Wait {wait} seconds before requesting another.",
                            headers={"Retry-After": str(wait)})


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
        "registration_open": REGISTRATION_OPEN,
        "second_factor": {
            "method": "email_otp",
            "delivery": mailer.delivery_channel(),  # channel for real addresses
            "code_ttl_seconds": otp.OTP_TTL_SECONDS,
            "max_attempts": otp.OTP_MAX_ATTEMPTS,
        },
        "portals": [
            {
                "key": key,
                "label": p["label"],
                "role": p["role"].value,
                "accounts": [
                    {"email": a.email, "name": a.name, "title": a.title}
                    for a in accounts.ACCOUNTS.values()
                    if a.role == p["role"] and a.persona_key != "registered"  # never list real sign-ups
                ],
                "self_registration": REGISTRATION_OPEN and p["role"] == Role.BORROWER,
            }
            for key, p in PORTALS.items()
        ],
    }


registration_limit = accounts.IpLimiter(limit=15, window=300)


class RegisterRequest(LoginRequest):
    """Any portal may register. Borrowers are active once the email code is verified;
    lender, auditor and admin requests stay pending until an operator approves the role."""
    portal: Literal["borrower", "lender", "auditor", "admin"] = "borrower"
    name: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=12, max_length=128)
    business_name: Optional[str] = Field(default=None, max_length=120)
    city: Optional[str] = Field(default=None, max_length=60)
    model_config = {"extra": "forbid"}

    @field_validator("name")
    @classmethod
    def valid_name(cls, name: str) -> str:
        name = " ".join(name.split())
        if len(name) < 2 or not name.isprintable() or any(c in name for c in "<>{}\\"):
            raise ValueError("Enter your full name")
        return name

    @field_validator("business_name", "city")
    @classmethod
    def _clean_text(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = " ".join(v.split())
        if not v.isprintable() or any(c in v for c in "<>{}\\"):
            raise ValueError("Use letters, numbers and basic punctuation only")
        return v or None


@router.post("/register")
def register(body: RegisterRequest, request: Request) -> dict[str, Any]:
    _require_demo_login()
    if not REGISTRATION_OPEN:
        raise HTTPException(status_code=403, detail="Self-registration is turned off. Ask your lender for an invite.")
    ip = _client_ip(request)
    _guard(body.email, ip)
    if registration_limit.blocked_for(ip):
        raise HTTPException(429, "Too many registration requests. Try again later.")
    registration_limit.fail(ip)
    if body.password == accounts.DEFAULT_DEMO_PASSWORD:
        raise HTTPException(422, "Choose a unique password instead of the sample password.")
    weak = accounts.password_problems(body.password, body.email, body.name)
    if weak:
        raise HTTPException(status_code=422, detail="Password needs " + ", ".join(weak) + ".")
    if accounts.lookup(body.email):
        raise HTTPException(409, "This email is registered. Sign in to continue.")
    _send_cooldown(body.email, "register")
    role = PORTALS[body.portal]["role"]
    account = registration.prepare(body.email, body.name, body.password, role,
                                   business=body.business_name, city=body.city)
    ch, code = otp.challenges.create(body.email, body.portal, purpose="register")
    ch.registration = account
    _send_code(account, ch, code)
    return _challenge_response(account, ch)


@router.post("/register/verify")
def verify_registration(body: VerifyRequest, request: Request) -> dict[str, Any]:
    _require_demo_login()
    ip = _client_ip(request)
    ch, acc = _get_challenge(body.challenge_id, "register")
    _guard(acc.email, ip)
    ok, left = otp.challenges.check(ch, body.code)
    if not ok:
        raise _code_failed(acc, ch, left, ip)
    mailer.demo_inbox.drop(ch.challenge_id)
    if not registration.save(acc):
        raise HTTPException(409, "This email is registered. Sign in to continue.")
    if acc.role != Role.BORROWER:
        return {"status": "pending"}
    # Borrowers proved the email and password just now: sign them straight in.
    return {"status": "active", **_issue_session(registration.lookup(acc.email) or acc)}


@router.post("/login")
def login(body: LoginRequest, request: Request) -> dict[str, Any]:
    _require_demo_login()
    email = body.email
    ip = _client_ip(request)
    _guard(email, ip)

    acc = accounts.authenticate(email, body.password)
    if acc is None:
        accounts.ip_limiter.fail(ip)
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

    if not acc.active:
        raise HTTPException(403, "Your account is awaiting role approval.")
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

    # Password is right and the portal matches: start the email one-time-code step.
    # No session credential is issued until the code is verified.
    _send_cooldown(acc.email, "login")
    ch, code = otp.challenges.create(acc.email, body.portal)
    _send_code(acc, ch, code)
    return _challenge_response(acc, ch)


def ttl_label(seconds: int) -> str:
    m, s = divmod(int(seconds), 60)
    parts = ([f"{m} minute{'s' if m != 1 else ''}"] if m else []) + ([f"{s} seconds"] if s else [])
    return " ".join(parts) or "1 minute"


def _send_code(acc: accounts.Account, ch: otp.Challenge, code: str) -> None:
    subject, text, html = mailer.otp_email(
        acc.name, code, PORTALS[ch.portal]["label"], ttl_label(otp.OTP_TTL_SECONDS),
        purpose=ch.purpose, window_minutes=max(1, stepup.STEP_UP_WINDOW_SECONDS // 60),
    )
    try:
        mailer.send(ch.challenge_id, mailer.delivery_address(acc.email), subject, text, html)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not send the verification email. Try again in a moment.",
        ) from exc


def _challenge_response(acc: accounts.Account, ch: otp.Challenge) -> dict[str, Any]:
    return {
        "mfa_required": True,
        "method": "email_otp",
        "purpose": ch.purpose,
        "challenge_id": ch.challenge_id,
        "sent_to": otp.mask_email(mailer.delivery_address(acc.email)),
        "delivery": mailer.channel_for(mailer.delivery_address(acc.email)),
        "expires_in": int(ch.expires_at - time.time()),
        "resend_after": max(0, int(ch.last_sent + otp.OTP_RESEND_COOLDOWN - time.time())),
        "sends_left": otp.OTP_MAX_SENDS - ch.sends,
        "user": {"name": acc.name, "role": acc.role.value},
    }


def _get_challenge(cid: str, purpose: Optional[str] = None) -> tuple[otp.Challenge, accounts.Account]:
    ch = otp.challenges.get(cid)
    acc = (ch.registration or accounts.lookup(ch.email)) if ch else None
    if not ch or not acc or (purpose and ch.purpose != purpose):
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="This verification code has expired or was already used. Sign in again.",
        )
    return ch, acc


@router.post("/verify-otp")
def verify_otp(body: VerifyRequest, request: Request) -> dict[str, Any]:
    _require_demo_login()
    ip = _client_ip(request)
    ch, acc = _get_challenge(body.challenge_id, "login")
    _guard(acc.email, ip)
    ok, left = otp.challenges.check(ch, body.code)
    if not ok:
        raise _code_failed(acc, ch, left, ip)

    mailer.demo_inbox.drop(ch.challenge_id)
    return _issue_session(acc)


def _issue_session(acc: accounts.Account) -> dict[str, Any]:
    accounts.throttle.reset(acc.email)
    token = issue_ed25519(
        acc.user_id,
        acc.role.value,
        ttl_seconds=SESSION_TTL_SECONDS,
        inst=acc.institution_id,
        perms=acc.permissions or None,
        email=acc.email,
        name=acc.name,
        amr=["pwd", "otp"],
    )
    claims = verify_ed25519(token)
    return {
        "token": token,
        "token_type": "Ed25519-signed credential",
        "expires_at": claims["exp"],
        "issued_at": claims["iat"],
        "session_id": claims["jti"],
        "auth_methods": claims["amr"],
        "user": _public_user(acc),
    }


@router.post("/resend-otp")
def resend_otp(body: ResendRequest, request: Request) -> dict[str, Any]:
    _require_demo_login()
    ch, acc = _get_challenge(body.challenge_id)
    if ch.purpose == "transfer":
        raise HTTPException(status_code=409, detail="Transfer codes can't be resent. Cancel and start the approval again.")
    _guard(acc.email, _client_ip(request))
    wait = int(ch.last_sent + otp.OTP_RESEND_COOLDOWN - time.time())
    if wait > 0:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Wait {wait} seconds before asking for a new code.",
            headers={"Retry-After": str(wait)},
        )
    if ch.sends >= otp.OTP_MAX_SENDS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Code resend limit reached. Sign in again to start over.",
        )
    code = otp.challenges.rotate(ch)
    _send_code(acc, ch, code)
    return _challenge_response(acc, ch)


@router.get("/demo-inbox/{challenge_id}")
def demo_inbox(challenge_id: str) -> dict[str, Any]:
    """Simulated mailbox, only while no SMTP server is configured (demo mode)."""
    _require_demo_login()
    mail = mailer.demo_inbox.get(challenge_id)
    if not mail:
        raise HTTPException(status_code=404, detail="No message for this sign-in.")
    return {"to": mail.to, "subject": mail.subject, "text": mail.text, "html": mail.html, "sent_at": mail.sent_at}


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
        "auth_methods": claims.get("amr", []),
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
        stepup.grants.revoke(claims["jti"])
        return {"signed_out": True, "session_id": claims["jti"]}
    return {"signed_out": True, "session_id": None}


# ---------- step-up for money actions ----------

def _portal_session(user: UserContext, authorization: Optional[str]) -> tuple[dict[str, Any], accounts.Account]:
    claims = stepup.session_claims(authorization)
    acc = accounts.lookup((claims or {}).get("email", ""))
    if not claims or not acc or acc.user_id != user.user_id:
        raise HTTPException(status_code=400, detail="Step-up verification needs a portal sign-in session.")
    return claims, acc


@router.get("/step-up")
def step_up_status(
    user: UserContext = Depends(get_current_user),
    authorization: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    claims = stepup.session_claims(authorization) or {}
    required = "otp" in claims.get("amr", [])
    left = stepup.grants.remaining(claims.get("jti"))
    return {"required": required, "active": (not required) or left > 0, "expires_in": left,
            "window_seconds": stepup.STEP_UP_WINDOW_SECONDS}


@router.post("/step-up/start")
def step_up_start(
    request: Request,
    user: UserContext = Depends(get_current_user),
    authorization: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    claims, acc = _portal_session(user, authorization)
    _guard(acc.email, _client_ip(request))
    _send_cooldown(acc.email, "step_up")
    portal = next(k for k, p in PORTALS.items() if p["role"] == acc.role)
    ch, code = otp.challenges.create(acc.email, portal, purpose="step_up", session_id=claims["jti"])
    _send_code(acc, ch, code)
    return _challenge_response(acc, ch)


@router.post("/step-up/verify")
def step_up_verify(
    body: VerifyRequest,
    request: Request,
    user: UserContext = Depends(get_current_user),
    authorization: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    claims, acc = _portal_session(user, authorization)
    ip = _client_ip(request)
    _guard(acc.email, ip)
    ch, _ = _get_challenge(body.challenge_id, "step_up")
    if ch.session_id != claims["jti"]:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="This code belongs to a different session.")
    ok, left = otp.challenges.check(ch, body.code)
    if not ok:
        raise _code_failed(acc, ch, left, ip)
    mailer.demo_inbox.drop(ch.challenge_id)
    until = stepup.grants.grant(claims["jti"])
    return {"verified": True, "expires_in": int(until - time.time()), "window_seconds": stepup.STEP_UP_WINDOW_SECONDS}
