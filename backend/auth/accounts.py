"""Demo login accounts for the role-based portals.

Synthetic people only. Passwords are never stored in clear: each account keeps a
per-account random salt and a PBKDF2-HMAC-SHA256 hash computed at start-up from
DEMO_ACCOUNT_PASSWORD (demo mode only). In integrated mode Supabase Auth replaces this.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

from backend.core.schemas import InstitutionRole, Role

PBKDF2_ITERATIONS = 200_000
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 300
DEFAULT_DEMO_PASSWORD = "TrustLend@2026"


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)


@dataclass
class Account:
    email: str
    name: str
    title: str
    user_id: str
    role: Role
    persona_key: str
    institution_id: Optional[str] = None
    permissions: list[str] = field(default_factory=list)
    salt: bytes = b""
    password_hash: bytes = b""

    def check_password(self, password: str) -> bool:
        return hmac.compare_digest(_hash(password, self.salt), self.password_hash)


_SPECS = [
    # Fictional Indian businesses (synthetic demo data, no real KYC).
    ("ananya.rao@borrower.demo", "Ananya Rao", "Rao Precision Auto Components · Pune", "borrower_001", Role.BORROWER, "borrower", None, []),
    ("vikram.shah@borrower.demo", "Vikram Shah", "Shah Textiles & Exports · Surat", "borrower_002", Role.BORROWER, "borrower2", None, []),
    ("farhan.qureshi@borrower.demo", "Farhan Qureshi", "Qureshi Cold Chain Logistics · Nagpur", "borrower_003", Role.BORROWER, "borrower3", None, []),
    ("lakshmi.iyer@borrower.demo", "Lakshmi Iyer", "Annapurna Millet Foods LLP · Coimbatore", "borrower_004", Role.BORROWER, "borrower4", None, []),
    ("harpreet.gill@borrower.demo", "Harpreet Gill", "Gill Agro Implements · Ludhiana", "borrower_005", Role.BORROWER, "borrower5", None, []),
    ("neha.kulkarni@borrower.demo", "Dr. Neha Kulkarni", "CareFirst Diagnostics · Indore", "borrower_006", Role.BORROWER, "borrower6", None, []),
    ("arjun.menon@borrower.demo", "Arjun Menon", "Malabar Spice Exports · Kochi", "borrower_007", Role.BORROWER, "borrower7", None, []),
    ("sneha.das@borrower.demo", "Sneha Das", "Brightpath Software Services · Kolkata", "borrower_008", Role.BORROWER, "borrower8", None, []),
    ("priya.menon@bankissuing.demo", "Priya Menon", "Credit officer (maker)", "lender_maker_001", Role.LENDER, "maker",
     "bank_issuing", [InstitutionRole.ISSUING_OFFICER.value, InstitutionRole.MAKER.value]),
    ("rahul.iyer@bankissuing.demo", "Rahul Iyer", "Authoriser (checker)", "lender_checker_001", Role.LENDER, "checker",
     "bank_issuing", [InstitutionRole.ISSUING_OFFICER.value, InstitutionRole.CHECKER.value]),
    ("meera.das@bankpartner.demo", "Meera Das", "Partner bank co-lender", "lender_part_001", Role.LENDER, "partner",
     "bank_partner_1", [InstitutionRole.PARTICIPATING_OFFICER.value]),
    ("karan.bose@audit.demo", "Karan Bose", "Auditor / verifier", "auditor_001", Role.AUDITOR, "auditor", None, []),
    ("admin@trustlend.demo", "Platform admin", "Administrator", "admin_001", Role.ADMIN, "admin",
     None, [InstitutionRole.ML_VALIDATOR.value]),
]


def _build() -> dict[str, Account]:
    password = os.getenv("DEMO_ACCOUNT_PASSWORD", DEFAULT_DEMO_PASSWORD)
    out: dict[str, Account] = {}
    for email, name, title, uid, role, key, inst, perms in _SPECS:
        salt = os.urandom(16)
        out[email] = Account(email, name, title, uid, role, key, inst, list(perms), salt, _hash(password, salt))
    return out


ACCOUNTS: dict[str, Account] = _build()
# Same work as a real check, so a wrong email takes as long as a wrong password.
_DUMMY = Account("", "", "", "", Role.BORROWER, "", salt=os.urandom(16), password_hash=b"\0" * 32)


class LoginThrottle:
    """Per-email failed-attempt counter with temporary lockout (in-memory, single process)."""

    def __init__(self) -> None:
        self._fails: dict[str, list[float]] = {}
        self._locked_until: dict[str, float] = {}
        self._lock = threading.Lock()

    def locked_for(self, email: str) -> int:
        with self._lock:
            until = self._locked_until.get(email, 0)
            return max(0, int(until - time.time() + 0.999))

    def fail(self, email: str) -> int:
        """Record a failure; returns attempts left before lockout (0 means now locked)."""
        with self._lock:
            now = time.time()
            if len(self._fails) > 10_000:  # bound memory against random-email floods
                self._fails = {k: v for k, v in self._fails.items() if v and now - v[-1] < LOCKOUT_SECONDS}
                self._locked_until = {k: v for k, v in self._locked_until.items() if v > now}
            recent = [t for t in self._fails.get(email, []) if now - t < LOCKOUT_SECONDS] + [now]
            self._fails[email] = recent
            if len(recent) >= MAX_FAILED_ATTEMPTS:
                self._locked_until[email] = now + LOCKOUT_SECONDS
                self._fails[email] = []
                return 0
            return MAX_FAILED_ATTEMPTS - len(recent)

    def reset(self, email: str | None = None) -> None:
        with self._lock:
            if email is None:
                self._fails.clear()
                self._locked_until.clear()
            else:
                self._fails.pop(email, None)
                self._locked_until.pop(email, None)


throttle = LoginThrottle()


class IpLimiter:
    """Sliding-window failure counter per client IP (stops spraying many accounts from one host)."""

    def __init__(self, limit: int = 30, window: int = 300) -> None:
        self.limit, self.window = limit, window
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def blocked_for(self, ip: str) -> int:
        with self._lock:
            now = time.time()
            hits = [t for t in self._hits.get(ip, []) if now - t < self.window]
            self._hits[ip] = hits
            return int(hits[0] + self.window - now) + 1 if len(hits) >= self.limit else 0

    def fail(self, ip: str) -> None:
        with self._lock:
            now = time.time()
            if len(self._hits) > 10_000:
                self._hits = {k: v for k, v in self._hits.items() if v and now - v[-1] < self.window}
            self._hits.setdefault(ip, []).append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


ip_limiter = IpLimiter()


class RevokedSessions:
    """Token ids (jti) signed out before expiry. Cleared on restart, like the signing key."""

    def __init__(self) -> None:
        self._jtis: dict[str, float] = {}
        self._lock = threading.Lock()

    def revoke(self, jti: str, exp: float) -> None:
        with self._lock:
            now = time.time()
            self._jtis = {j: e for j, e in self._jtis.items() if e > now}
            self._jtis[jti] = exp

    def is_revoked(self, jti: Optional[str]) -> bool:
        if not jti:
            return False
        with self._lock:
            return jti in self._jtis


revoked = RevokedSessions()


def authenticate(email: str, password: str) -> Optional[Account]:
    account = ACCOUNTS.get(email.strip().lower())
    if account is None:
        _DUMMY.check_password(password)
        return None
    return account if account.check_password(password) else None


# ---------------------------------------------------------------- self-registration (borrowers only)
_COMMON = {"password", "password1", "password123", "qwerty123", "letmein123", "welcome123", "trustlend",
           "trustlend123", "admin12345", "india12345", "iloveyou12"}
PENDING_TTL = 15 * 60


def password_problems(password: str, email: str, name: str) -> list[str]:
    """Server-side strength rules (mirrored in the sign-up form)."""
    out = []
    if len(password) < 10:
        out.append("at least 10 characters")
    if not any(c.islower() for c in password) or not any(c.isupper() for c in password):
        out.append("upper and lower case letters")
    if not any(c.isdigit() for c in password):
        out.append("a number")
    if not any(not c.isalnum() for c in password):
        out.append("a symbol")
    low = password.lower()
    local = email.split("@")[0].lower()
    if low in _COMMON or (len(local) >= 4 and local in low) or any(len(p) >= 4 and p.lower() in low for p in name.split()):
        out.append("not your name, email or a common password")
    return out


class PendingRegistrations:
    """Accounts waiting for their email code. Nothing is stored permanently until verified."""

    def __init__(self) -> None:
        self._items: dict[str, tuple[Account, str, Optional[str], float]] = {}
        self._lock = threading.Lock()

    def put(self, acc: Account, business: str, city: Optional[str]) -> None:
        with self._lock:
            now = time.time()
            if len(self._items) > 5000:
                self._items = {k: v for k, v in self._items.items() if now - v[3] < PENDING_TTL}
            self._items[acc.email] = (acc, business, city, now)

    def get(self, email: str) -> Optional[tuple[Account, str, Optional[str]]]:
        with self._lock:
            v = self._items.get(email)
            if not v or time.time() - v[3] > PENDING_TTL:
                return None
            return v[0], v[1], v[2]

    def pop(self, email: str) -> None:
        with self._lock:
            self._items.pop(email, None)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


pending = PendingRegistrations()


def new_borrower(email: str, name: str, business: str, city: Optional[str], password: str) -> Account:
    salt = os.urandom(16)
    title = f"{business} · {city}" if city else business
    uid = f"borrower_{os.urandom(5).hex()}"
    return Account(email, name, title, uid, Role.BORROWER, "registered", None, [], salt, _hash(password, salt))


def to_row(acc: Account, business: str, city: Optional[str]):
    from backend.db.models import UserAccountORM
    return UserAccountORM(user_id=acc.user_id, email=acc.email, name=acc.name, business_name=business, city=city,
                          role=acc.role.value, password_salt=acc.salt.hex(), password_hash=acc.password_hash.hex())


def load_registered(db) -> int:
    """Put verified self-registered accounts back into the login table after a restart."""
    from backend.db.models import UserAccountORM
    n = 0
    for r in db.query(UserAccountORM).all():
        if r.email in ACCOUNTS:
            continue
        title = f"{r.business_name} · {r.city}" if r.city else r.business_name
        ACCOUNTS[r.email] = Account(r.email, r.name, title, r.user_id, Role(r.role), "registered", None, [],
                                    bytes.fromhex(r.password_salt), bytes.fromhex(r.password_hash))
        n += 1
    return n
