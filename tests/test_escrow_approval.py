"""Money leaving escrow needs a per-transfer emailed code showing amount and recipient."""

import re

import pytest
from fastapi.testclient import TestClient

from backend.auth import accounts, otp, stepup
from backend.auth.transfer import approvals
from backend.db.database import Base, engine
from backend.api.loans import get_p3_blockchain_adapter
from backend.integrations.adapters import TestOnlyP3BlockchainAdapter
from backend.main import app

B1 = {"Authorization": "Bearer demo-borrower-token"}
MAKER = {"Authorization": "Bearer demo-lender-token"}
CHECKER = {"Authorization": "Bearer demo-checker-token"}


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(otp, "OTP_RESEND_COOLDOWN", 0)
    for x in (accounts.throttle, accounts.ip_limiter):
        x.reset()
    otp.challenges.clear(); stepup.grants.clear(); approvals.clear()
    chain = TestOnlyP3BlockchainAdapter()
    app.dependency_overrides[get_p3_blockchain_adapter] = lambda: chain
    yield
    app.dependency_overrides.clear()


def _code(c, cid):
    return re.search(r"\b(\d{6})\b", c.get(f"/auth/demo-inbox/{cid}").json()["text"]).group(1)


def _portal_lender(c):
    ch = c.post("/auth/login", json={"email": "priya.menon@bankissuing.demo",
                                     "password": accounts.DEFAULT_DEMO_PASSWORD, "portal": "lender"}).json()
    tok = c.post("/auth/verify-otp", json={"challenge_id": ch["challenge_id"], "code": _code(c, ch["challenge_id"])}).json()["token"]
    return {"Authorization": f"Bearer {tok}"}


def _ready_loan(c, amount="250000"):
    loan = c.post("/loans", headers=B1, json={
        "requested_amount": amount, "tenure_months": 12, "monthly_income": "90000",
        "purpose": "Machine purchase", "repayment_history": {
            "on_time_payments": 10, "late_payments": 0, "existing_debt": 0, "credit_history_months": 24,
            "essential_monthly_expenditure": 25000, "existing_monthly_emi": 0, "emergency_savings": 120000,
        },
    }).json()["loan_id"]
    assert c.post(f"/loans/{loan}/risk-assessment", headers=B1).status_code == 200
    assert c.post(f"/loans/{loan}/decision", headers=MAKER, json={"decision": "APPROVED", "reason": "Strong cash flows"}).status_code == 200
    c.post(f"/loans/{loan}/accept", headers=B1)
    prop = c.post(f"/loans/{loan}/authorization/propose", headers=MAKER, json={
        "action_type": "DISBURSEMENT", "payload": {"amount": int(amount)}, "reason": "Maker proposal"}).json()
    c.post(f"/loans/{loan}/authorization/review", headers=CHECKER, json={
        "proposal_id": prop["proposal_id"], "decision": "APPROVED", "reason": "Checker ok"})
    assert c.post(f"/loans/{loan}/fund", headers=MAKER, json={}).status_code == 200
    return loan


def test_payout_needs_code_with_amount_and_recipient_and_is_single_use():
    with TestClient(app) as c:
        loan = _ready_loan(c)
        h = _portal_lender(c)
        r = c.post(f"/loans/{loan}/disburse", headers=h, json={"idempotency_key": "key-1"})
        assert r.status_code == 428 and r.json()["detail"]["code"] == "transfer_approval_required"
        assert r.json()["detail"]["amount_display"] == "2,50,000" and r.json()["detail"]["to"]["name"] == "Ananya Rao"
        ch = c.post(f"/loans/{loan}/disburse/approval", headers=h).json()
        mail = c.get(f"/auth/demo-inbox/{ch['challenge_id']}").json()
        assert "INR 2,50,000" in mail["subject"] and "Ananya Rao" in mail["text"] and loan in mail["text"]
        assert c.post("/auth/resend-otp", json={"challenge_id": ch["challenge_id"]}).status_code == 409
        assert c.post(f"/loans/{loan}/disburse/approval/verify", headers=h,
                      json={"challenge_id": ch["challenge_id"], "code": _code(c, ch["challenge_id"])}).status_code == 200
        assert c.post(f"/loans/{loan}/disburse", headers=h, json={"idempotency_key": "key-1"}).status_code == 200
        # The grant is spent: a second payout attempt would need a new code.
        assert not approvals._grants


def test_general_step_up_window_does_not_cover_payouts_and_codes_dont_transfer():
    with TestClient(app) as c:
        a, b = _ready_loan(c, "100000"), _ready_loan(c, "120000")
        h = _portal_lender(c)
        # Open the 10-minute money-action window: still not enough to release escrow.
        st = c.post("/auth/step-up/start", headers=h).json()
        c.post("/auth/step-up/verify", headers=h, json={"challenge_id": st["challenge_id"], "code": _code(c, st["challenge_id"])})
        assert c.post(f"/loans/{a}/disburse", headers=h, json={"idempotency_key": "key-a"}).status_code == 428
        # A code approved for loan A cannot release loan B, and can't be verified against B.
        ch = c.post(f"/loans/{a}/disburse/approval", headers=h).json()
        code = _code(c, ch["challenge_id"])
        assert c.post(f"/loans/{b}/disburse/approval/verify", headers=h, json={"challenge_id": ch["challenge_id"], "code": code}).status_code == 410
        assert c.post(f"/loans/{a}/disburse/approval/verify", headers=h, json={"challenge_id": ch["challenge_id"], "code": code}).status_code == 200
        assert c.post(f"/loans/{b}/disburse", headers=h, json={"idempotency_key": "key-b"}).status_code == 428
        assert c.post(f"/loans/{a}/disburse", headers=h, json={"idempotency_key": "key-a"}).status_code == 200


def test_wrong_code_and_non_portal_sessions():
    with TestClient(app) as c:
        loan = _ready_loan(c)
        h = _portal_lender(c)
        ch = c.post(f"/loans/{loan}/disburse/approval", headers=h).json()
        assert c.post(f"/loans/{loan}/disburse/approval/verify", headers=h, json={"challenge_id": ch["challenge_id"], "code": "000000"}).status_code == 401
        assert c.post(f"/loans/{loan}/disburse", headers=h, json={"idempotency_key": "key-z"}).status_code == 428
        assert c.post(f"/loans/{loan}/disburse/approval", headers=MAKER).status_code == 400  # static token: no email to send to
        assert c.post(f"/loans/{loan}/disburse/approval", headers=B1).status_code == 403
