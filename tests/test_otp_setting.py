"""Admin-configurable email code time limit."""

import re
import time

import pytest
from fastapi.testclient import TestClient

from backend.auth import accounts, otp, stepup
from backend.db.database import Base, SessionLocal, engine
from backend.main import app
from backend.services import platform_settings as ps

ADMIN = {"Authorization": "Bearer demo-admin-token"}
AUDITOR = {"Authorization": "Bearer demo-auditor-token"}
MAKER = {"Authorization": "Bearer demo-lender-token"}


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(otp, "OTP_TTL_SECONDS", 180)
    monkeypatch.setattr(otp, "OTP_RESEND_COOLDOWN", 0)
    accounts.throttle.reset()
    accounts.ip_limiter.reset()
    otp.challenges.clear()
    stepup.grants.clear()
    yield


def test_default_is_three_minutes_and_admin_can_change_it():
    with TestClient(app) as c:
        assert c.get("/admin/settings/otp", headers=AUDITOR).json()["otp_ttl_seconds"] == 180
        r = c.put("/admin/settings/otp", headers=ADMIN, json={"seconds": 300, "reason": "Rural users on slow networks"})
        assert r.status_code == 200 and r.json()["otp_ttl_seconds"] == 300
        assert r.json()["history"][0] == {**r.json()["history"][0], "old": "180", "new": "300", "by": "admin_001"}
        ch = c.post("/auth/login", json={"email": "priya.menon@bankissuing.demo",
                                         "password": accounts.DEFAULT_DEMO_PASSWORD, "portal": "lender"}).json()
        assert 295 <= ch["expires_in"] <= 300
        assert "5 minutes" in c.get(f"/auth/demo-inbox/{ch['challenge_id']}").json()["text"]


def test_bounds_roles_and_persistence():
    with TestClient(app) as c:
        for bad in (30, 601, 95):
            assert c.put("/admin/settings/otp", headers=ADMIN, json={"seconds": bad, "reason": "testing bounds"}).status_code == 422
        assert c.put("/admin/settings/otp", headers=MAKER, json={"seconds": 120, "reason": "not allowed"}).status_code == 403
        assert c.put("/admin/settings/otp", headers=AUDITOR, json={"seconds": 120, "reason": "not allowed"}).status_code == 403
        assert c.put("/admin/settings/otp", headers=ADMIN, json={"seconds": 120, "reason": "Tighter for audit"}).status_code == 200
    otp.OTP_TTL_SECONDS = 180  # simulate restart: runtime reset, value reloaded from the DB
    with SessionLocal() as db:
        ps.load_into_runtime(db)
    assert otp.OTP_TTL_SECONDS == 120


def test_portal_admin_needs_step_up_to_change_it():
    with TestClient(app) as c:
        ch = c.post("/auth/login", json={"email": "admin@trustlend.demo",
                                         "password": accounts.DEFAULT_DEMO_PASSWORD, "portal": "admin"}).json()
        code = re.search(r"\b(\d{6})\b", c.get(f"/auth/demo-inbox/{ch['challenge_id']}").json()["text"]).group(1)
        token = c.post("/auth/verify-otp", json={"challenge_id": ch["challenge_id"], "code": code}).json()["token"]
        r = c.put("/admin/settings/otp", headers={"Authorization": f"Bearer {token}"}, json={"seconds": 240, "reason": "Change please"})
        assert r.status_code == 428
