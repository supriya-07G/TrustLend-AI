"""Admin-tunable runtime settings. Currently: lifetime of emailed sign-in / step-up codes."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from backend.auth import otp
from backend.db.models import PlatformSettingChangeORM, PlatformSettingORM, _utcnow

OTP_TTL_KEY = "otp_ttl_seconds"
OTP_TTL_MIN, OTP_TTL_MAX, OTP_TTL_STEP = 60, 600, 30


def load_into_runtime(db: Session) -> None:
    """Apply persisted settings at startup (env value stays the default if none saved)."""
    row = db.get(PlatformSettingORM, OTP_TTL_KEY)
    if row and row.value.isdigit() and OTP_TTL_MIN <= int(row.value) <= OTP_TTL_MAX:
        otp.OTP_TTL_SECONDS = int(row.value)


def otp_settings(db: Session) -> dict[str, Any]:
    row = db.get(PlatformSettingORM, OTP_TTL_KEY)
    history = (db.query(PlatformSettingChangeORM).filter(PlatformSettingChangeORM.key == OTP_TTL_KEY)
               .order_by(PlatformSettingChangeORM.id.desc()).limit(10).all())
    return {
        "otp_ttl_seconds": otp.OTP_TTL_SECONDS,
        "min_seconds": OTP_TTL_MIN, "max_seconds": OTP_TTL_MAX, "step_seconds": OTP_TTL_STEP,
        "updated_by": row.updated_by if row else None,
        "updated_at": row.updated_at.isoformat() if row else None,
        "history": [{"old": h.old_value, "new": h.new_value, "by": h.changed_by, "reason": h.reason,
                     "at": h.created_at.isoformat()} for h in history],
    }


def set_otp_ttl(db: Session, seconds: int, actor: str, reason: str) -> dict[str, Any]:
    old = str(otp.OTP_TTL_SECONDS)
    row = db.get(PlatformSettingORM, OTP_TTL_KEY)
    if row is None:
        row = PlatformSettingORM(key=OTP_TTL_KEY)
        db.add(row)
    row.value, row.updated_by, row.updated_at = str(seconds), actor, _utcnow()
    db.add(PlatformSettingChangeORM(key=OTP_TTL_KEY, old_value=old, new_value=str(seconds),
                                    changed_by=actor, reason=reason))
    db.commit()
    otp.OTP_TTL_SECONDS = seconds  # applies to codes issued from now on
    return otp_settings(db)
