"""Email one-time-code challenges (second factor after the password).

Codes are 6 random digits from `secrets`, stored only as an HMAC with a per-process key,
expire after OTP_TTL_SECONDS, allow OTP_MAX_ATTEMPTS guesses and are burned on success.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Optional

OTP_TTL_SECONDS = int(os.getenv("OTP_TTL_SECONDS", "300"))
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN = 30
OTP_MAX_SENDS = 4

_KEY = secrets.token_bytes(32)


def _digest(challenge_id: str, code: str) -> bytes:
    return hmac.new(_KEY, f"{challenge_id}:{code}".encode(), hashlib.sha256).digest()


def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


@dataclass
class Challenge:
    challenge_id: str
    email: str
    portal: str
    code_hash: bytes
    expires_at: float
    last_sent: float
    sends: int = 1
    attempts: int = 0
    purpose: str = "login"
    session_id: str = ""
    registration: object | None = None


class ChallengeStore:
    def __init__(self) -> None:
        self._items: dict[str, Challenge] = {}
        self._lock = threading.Lock()

    def create(self, email: str, portal: str, purpose: str = "login", session_id: str = "") -> tuple[Challenge, str]:
        cid = secrets.token_urlsafe(18)
        code = new_code()
        now = time.time()
        ch = Challenge(cid, email, portal, _digest(cid, code), now + OTP_TTL_SECONDS, now,
                       purpose=purpose, session_id=session_id)
        with self._lock:
            self._items = {k: v for k, v in self._items.items() if v.expires_at > now}
            # One live challenge per account and purpose: a new request replaces the old code.
            self._items = {k: v for k, v in self._items.items() if not (v.email == email and v.purpose == purpose)}
            self._items[cid] = ch
        return ch, code

    def latest(self, email: str, purpose: str) -> Optional[Challenge]:
        with self._lock:
            now = time.time()
            live = [v for v in self._items.values() if v.email == email and v.purpose == purpose and v.expires_at > now]
            return max(live, key=lambda c: c.last_sent) if live else None

    def drop_for(self, email: str) -> None:
        with self._lock:
            self._items = {k: v for k, v in self._items.items() if v.email != email}

    def get(self, cid: str) -> Optional[Challenge]:
        with self._lock:
            ch = self._items.get(cid)
            if ch and ch.expires_at <= time.time():
                self._items.pop(cid, None)
                return None
            return ch

    def rotate(self, ch: Challenge) -> str:
        code = new_code()
        now = time.time()
        with self._lock:
            ch.code_hash = _digest(ch.challenge_id, code)
            ch.expires_at = now + OTP_TTL_SECONDS
            ch.last_sent = now
            ch.sends += 1
            ch.attempts = 0
        return code

    def check(self, ch: Challenge, code: str) -> tuple[bool, int]:
        """Returns (ok, attempts_left). Burns the challenge on success or when attempts run out."""
        with self._lock:
            ch.attempts += 1
            ok = hmac.compare_digest(ch.code_hash, _digest(ch.challenge_id, code.strip()))
            left = OTP_MAX_ATTEMPTS - ch.attempts
            if ok or left <= 0:
                self._items.pop(ch.challenge_id, None)
            return ok, max(0, left)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


challenges = ChallengeStore()


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if len(local) <= 2:
        shown = local[:1] + "*"
    else:
        shown = local[0] + "*" * min(6, len(local) - 2) + local[-1]
    return f"{shown}@{domain}"
