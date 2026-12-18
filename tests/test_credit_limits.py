"""Borrower borrowing limits: enforcement on apply/approve/offer, role caps, step-up, history."""

import pytest
from fastapi.testclient import TestClient

from backend.auth import accounts, otp, stepup
from backend.db.database import Base, engine
from backend.main import app
from backend.services import credit_limits as cl

B1 = {"Authorization": "Bearer demo-borrower-token"}
B2 = {"Authorization": "Bearer demo-borrower-2-token"}
MAKER = {"Authorization": "Bearer demo-lender-token"}
ADMIN = {"Authorization": "Bearer demo-admin-token"}
AUDITOR = {"Authorization": "Bearer demo-auditor-token"}


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(otp, "OTP_RESEND_COOLDOWN", 0)
    accounts.throttle.reset()
    accounts.ip_limiter.reset()
    otp.challenges.clear()
    stepup.grants.clear()
    yield


def _apply(client, h, amount):
    return client.post("/loans", headers=h, json={
        "requested_amount": str(amount), "tenure_months": 12, "monthly_income": "90000",
        "purpose": "Working capital", "repayment_history": {
            "on_time_payments": 10, "late_payments": 0, "existing_debt": 0, "credit_history_months": 24,
            "essential_monthly_expenditure": 25000, "existing_monthly_emi": 0, "emergency_savings": 120000,
        }})


def _set(client, h, bid, amount, reason="Annual credit review"):
    return client.put(f"/credit-limits/{bid}", headers=h, json={"limit_amount": str(amount), "reason": reason})


def test_default_limit_blocks_over_borrowing_across_loans():
    with TestClient(app) as c:
        me = c.get("/credit-limits/me", headers=B1).json()
        assert me["limit_amount"] == str(cl.DEFAULT_LIMIT) and me["is_default"] is True
        too_big = _apply(c, B1, cl.DEFAULT_LIMIT + 1)
        assert too_big.status_code == 422 and "Borrowing limit exceeded" in too_big.json()["detail"]
        assert _apply(c, B1, 300000).status_code == 201
        # Pending applications count as exposure.
        assert _apply(c, B1, 300000).status_code == 422
        me = c.get("/credit-limits/me", headers=B1).json()
        assert me["used_amount"] == "300000.00" and me["available_amount"] == "200000.00"
        # Limits are per borrower.
        assert _apply(c, B2, 300000).status_code == 201


def test_lender_and_admin_can_raise_limits_with_caps_and_history():
    with TestClient(app) as c:
        assert _set(c, MAKER, "borrower_001", 1500000).status_code == 200
        assert _apply(c, B1, 1200000).status_code == 201
        over_cap = _set(c, MAKER, "borrower_001", cl.ROLE_CAPS[cl.Role.LENDER] + 1)
        assert over_cap.status_code == 403 and "administrator" in over_cap.json()["detail"]
        assert _set(c, ADMIN, "borrower_001", 8000000, "Board-approved exposure").status_code == 200
        detail = c.get("/credit-limits/borrower_001", headers=AUDITOR).json()
        assert [h["new_amount"] for h in detail["history"]] == ["8000000.00", "1500000.00"]
        assert detail["history"][0]["changed_role"] == "admin" and detail["history"][1]["old_amount"] is None


def test_who_can_read_and_write_limits():
    with TestClient(app) as c:
        assert _set(c, B1, "borrower_001", 9999999).status_code == 403
        assert _set(c, AUDITOR, "borrower_001", 100000).status_code == 403
        assert c.get("/credit-limits", headers=B1).status_code == 403
        listing = c.get("/credit-limits", headers=MAKER).json()
        assert {"borrower_001", "borrower_002"} <= {b["borrower_id"] for b in listing["borrowers"]}
        assert listing["can_edit"] is True
        assert c.get("/credit-limits", headers=AUDITOR).json()["can_edit"] is False
        assert _set(c, MAKER, "nobody_999", 100000).status_code == 404
        assert _set(c, MAKER, "borrower_001", 100000, reason="x").status_code == 422
        assert _set(c, MAKER, "borrower_001", -5).status_code == 422


def test_lowering_limit_blocks_approval_and_offers():
    with TestClient(app) as c:
        loan = _apply(c, B1, 400000).json()["loan_id"]
        r = _set(c, MAKER, "borrower_001", 100000, "Risk downgrade after audit")
        assert r.status_code == 200 and "warning" in r.json()
        c.post(f"/loans/{loan}/risk-assessment", headers=B1)
        blocked = c.post(f"/loans/{loan}/decision", headers=MAKER, json={"decision": "APPROVED", "reason": "Strong cash flows"})
        assert blocked.status_code == 409 and "limit" in blocked.json()["detail"].lower()
        offer = c.post(f"/loans/{loan}/offers", headers=MAKER, json={
            "approved_amount": "350000", "interest_rate_bps": 1100, "tenure_months": 12, "conditions": []})
        assert offer.status_code == 409


def test_portal_sessions_need_step_up_to_change_limits():
    import re
    with TestClient(app) as c:
        ch = c.post("/auth/login", json={"email": "priya.menon@bankissuing.demo",
                                         "password": accounts.DEFAULT_DEMO_PASSWORD, "portal": "lender"}).json()
        code = re.search(r"\b(\d{6})\b", c.get(f"/auth/demo-inbox/{ch['challenge_id']}").json()["text"]).group(1)
        token = c.post("/auth/verify-otp", json={"challenge_id": ch["challenge_id"], "code": code}).json()["token"]
        h = {"Authorization": f"Bearer {token}"}
        r = _set(c, h, "borrower_001", 900000)
        assert r.status_code == 428
