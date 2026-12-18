"""Comprehensive backend pytest suite for TrustLend AI (P1)."""

import base64
import hashlib
import hmac
import json
import time
import pytest
from fastapi.testclient import TestClient

from backend.api.loans import (
    get_p2_adapter,
    get_p3_blockchain_adapter,
    get_p3_storage_adapter,
)
from backend.api.ml import get_inference_adapter
from backend.core import config as core_config
from backend.db.database import Base, SessionLocal, engine
from backend.events.bus import (
    claim_next_job,
    dispatch_outbox_events,
    fail_job,
    mark_event_processed_idempotent,
    publish_to_outbox,
    replay_dead_letter_job,
)
from backend.integrations.adapters import (
    TestOnlyP2Adapter,
    TestOnlyP3BlockchainAdapter,
    TestOnlyP3StorageAdapter,
)
from backend.main import app
from backend.ml.predictor import TestOnlyMockInferenceAdapter

BORROWER_HEADERS = {"Authorization": "Bearer demo-borrower-token"}
BORROWER_2_HEADERS = {"Authorization": "Bearer demo-borrower-2-token"}
MAKER_HEADERS = {"Authorization": "Bearer demo-lender-token"}
CHECKER_HEADERS = {"Authorization": "Bearer demo-checker-token"}
PARTNER_HEADERS = {"Authorization": "Bearer demo-part-lender-token"}
AUDITOR_HEADERS = {"Authorization": "Bearer demo-auditor-token"}
ADMIN_HEADERS = {"Authorization": "Bearer demo-admin-token"}


@pytest.fixture(autouse=True)
def reset_db_and_overrides():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def _make_hs256_jwt(secret: str, sub: str, role: str, exp_offset: int = 3600) -> str:
    header = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()).rstrip(b"=").decode()
    payload = base64.urlsafe_b64encode(
        json.dumps(
            {
                "sub": sub,
                "aud": "authenticated",
                "exp": int(time.time()) + exp_offset,
                "app_metadata": {"trustlend_role": role, "verified_identity": True},
            }
        ).encode()
    ).rstrip(b"=").decode()
    sig = hmac.new(secret.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=").decode()
    return f"{header}.{payload}.{sig_b64}"


def test_health_and_missing_models_readiness():
    client = TestClient(app)
    h = client.get("/health")
    assert h.status_code == 200
    assert "X-Correlation-ID" in h.headers

    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json()["database"] == "READY"
    assert r.json()["models"]["borrower"]["status"] == "NOT_AVAILABLE"
    assert r.json()["models"]["lender"]["status"] == "NOT_AVAILABLE"

    ml_h = client.get("/ml/health")
    assert ml_h.status_code == 200
    assert ml_h.json()["overall_status"] == "PARTIAL_OR_NOT_AVAILABLE"

    # Borrower metrics must not be fabricated
    m = client.get("/ml/borrower/metrics", headers=ADMIN_HEADERS)
    assert m.status_code == 200
    assert m.json()["metrics"] is None


def test_missing_model_persists_waiting_and_blocks_disbursement():
    client = TestClient(app)
    res = client.post(
        "/loans",
        json={"requested_amount": 5000, "tenure_months": 12, "monthly_income": 3000},
        headers=BORROWER_HEADERS,
    )
    assert res.status_code == 201
    loan_id = res.json()["loan_id"]

    # Production adapter (no .pkl) -> WAITING_FOR_MODEL, no fake score
    risk = client.post(f"/loans/{loan_id}/risk-assessment", headers=BORROWER_HEADERS)
    assert risk.status_code == 200
    assert risk.json()["status"] == "WAITING_FOR_MODEL"
    assert risk.json()["is_genuine"] is False

    # Approve loan, but disbursement must be blocked without genuine risk
    dec = client.post(
        f"/loans/{loan_id}/decision",
        json={"decision": "APPROVED", "reason": "Manual review"},
        headers=MAKER_HEADERS,
    )
    assert dec.status_code == 200

    disb = client.post(
        f"/loans/{loan_id}/disburse",
        json={"idempotency_key": "disb-1"},
        headers=MAKER_HEADERS,
    )
    assert disb.status_code == 409
    assert "genuine borrower risk assessment" in disb.json()["detail"]


def test_jwt_verification_and_rbac_abac(monkeypatch):
    monkeypatch.setattr(core_config.settings, "supabase_jwt_secret", "super-secret-test-key")
    monkeypatch.setattr(core_config.settings, "supabase_jwt_issuer", "")
    client = TestClient(app)

    # Missing token -> 401
    assert client.get("/users/me").status_code == 401

    # Expired JWT -> 401
    expired = _make_hs256_jwt("super-secret-test-key", "u1", "borrower", exp_offset=-60)
    assert client.get("/users/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    # Valid HS256 JWT -> 200
    valid = _make_hs256_jwt("super-secret-test-key", "u1", "borrower")
    me = client.get("/users/me", headers={"Authorization": f"Bearer {valid}"})
    assert me.status_code == 200
    assert me.json()["user_id"] == "u1"

    # Valid ES256 JWKS JWT -> 200
    import jwt as pyjwt
    from cryptography.hazmat.primitives.asymmetric import ec
    from jwt.algorithms import ECAlgorithm

    priv_key = ec.generate_private_key(ec.SECP256R1())
    jwk_str = ECAlgorithm.to_jwk(priv_key.public_key())
    jwk_dict = json.loads(jwk_str)
    jwk_dict.update({"kid": "test-es256-kid", "alg": "ES256"})
    monkeypatch.setattr(core_config.settings, "supabase_jwks_json", json.dumps({"keys": [jwk_dict]}))
    es_token = pyjwt.encode(
        {
            "sub": "u_es256",
            "aud": "authenticated",
            "exp": int(time.time()) + 3600,
            "app_metadata": {"trustlend_role": "lender", "institution_id": "bank_issuing"},
        },
        priv_key,
        algorithm="ES256",
        headers={"kid": "test-es256-kid"},
    )
    es_me = client.get("/users/me", headers={"Authorization": f"Bearer {es_token}"})
    assert es_me.status_code == 200
    assert es_me.json()["user_id"] == "u_es256"
    assert es_me.json()["role"] == "lender"

    # Cross-borrower & cross-institution isolation
    loan = client.post(
        "/loans",
        json={"requested_amount": 4000, "tenure_months": 12, "monthly_income": 2500},
        headers=BORROWER_HEADERS,
    ).json()
    loan_id = loan["loan_id"]

    assert client.get(f"/loans/{loan_id}", headers=BORROWER_2_HEADERS).status_code == 403
    assert client.get(f"/loans/{loan_id}", headers=PARTNER_HEADERS).status_code == 403
    assert client.post(
        f"/loans/{loan_id}/decision",
        json={"decision": "APPROVED", "reason": "test"},
        headers=AUDITOR_HEADERS,
    ).status_code == 403


def test_maker_checker_and_credit_share_limits():
    client = TestClient(app)
    loan_id = client.post(
        "/loans",
        json={"requested_amount": 10000, "tenure_months": 12, "monthly_income": 5000},
        headers=BORROWER_HEADERS,
    ).json()["loan_id"]

    # Maker proposes
    prop = client.post(
        f"/loans/{loan_id}/authorization/propose",
        json={"action_type": "LOAN_APPROVAL", "payload": {"amount": 10000}, "reason": "Meets policy"},
        headers=MAKER_HEADERS,
    )
    assert prop.status_code == 200
    prop_id = prop.json()["proposal_id"]

    # Same maker cannot approve -> 403
    self_review = client.post(
        f"/loans/{loan_id}/authorization/review",
        json={"proposal_id": prop_id, "decision": "APPROVED", "reason": "Self approve"},
        headers=MAKER_HEADERS,
    )
    assert self_review.status_code == 403

    # Distinct checker succeeds -> 200
    ok_review = client.post(
        f"/loans/{loan_id}/authorization/review",
        json={"proposal_id": prop_id, "decision": "APPROVED", "reason": "Verified"},
        headers=CHECKER_HEADERS,
    )
    assert ok_review.status_code == 200
    assert ok_review.json()["status"] == "APPROVED"

    # Participation share > 100% rejected -> 422
    assert client.post(
        f"/loans/{loan_id}/participations",
        json={"institution_id": "bank_partner_1", "share_percent": 60},
        headers=MAKER_HEADERS,
    ).status_code == 200
    assert client.post(
        f"/loans/{loan_id}/participations",
        json={"institution_id": "bank_partner_2", "share_percent": 50},
        headers=MAKER_HEADERS,
    ).status_code == 422


def test_full_happy_path_with_test_only_adapters():
    class _HappyPathTestAdapter(TestOnlyMockInferenceAdapter):
        def predict_borrower(self, loan_id: str, features: dict):
            res = super().predict_borrower(loan_id, features)
            res.is_genuine = True
            return res

    app.dependency_overrides[get_inference_adapter] = lambda: _HappyPathTestAdapter()
    app.dependency_overrides[get_p2_adapter] = lambda: TestOnlyP2Adapter()
    app.dependency_overrides[get_p3_storage_adapter] = lambda: TestOnlyP3StorageAdapter()
    app.dependency_overrides[get_p3_blockchain_adapter] = lambda: TestOnlyP3BlockchainAdapter()

    client = TestClient(app)

    # 1. Create loan
    loan_id = client.post(
        "/loans",
        json={"requested_amount": 10000, "tenure_months": 12, "monthly_income": 5000},
        headers=BORROWER_HEADERS,
    ).json()["loan_id"]

    # 2. Risk assessment (test-only mock)
    risk = client.post(f"/loans/{loan_id}/risk-assessment", headers=BORROWER_HEADERS)
    assert risk.status_code == 200

    # 3. Upload & analyze doc
    up = client.post(
        f"/loans/{loan_id}/documents/upload",
        files={"file": ("income.pdf", b"%PDF-1.4 demo", "application/pdf")},
        headers=BORROWER_HEADERS,
    )
    assert up.status_code == 200
    doc_id = up.json()["document_id"]
    assert client.post(f"/loans/{loan_id}/documents/analyze?document_id={doc_id}", headers=MAKER_HEADERS).status_code == 200

    # 4. Lender decision + Offer + Borrower accept + Maker-Checker
    assert client.post(
        f"/loans/{loan_id}/decision",
        json={"decision": "APPROVED", "reason": "Approved under demo policy"},
        headers=MAKER_HEADERS,
    ).status_code == 200

    offer_id = client.post(
        f"/loans/{loan_id}/offers",
        json={"approved_amount": 10000, "interest_rate_bps": 850, "tenure_months": 12},
        headers=MAKER_HEADERS,
    ).json()["offer_id"]

    assert client.post(
        f"/loans/{loan_id}/offers/accept?offer_id={offer_id}",
        headers=BORROWER_HEADERS,
    ).status_code == 200

    prop_id = client.post(
        f"/loans/{loan_id}/authorization/propose",
        json={"action_type": "DISBURSEMENT", "payload": {"amount": 10000}, "reason": "Ready"},
        headers=MAKER_HEADERS,
    ).json()["proposal_id"]

    assert client.post(
        f"/loans/{loan_id}/authorization/review",
        json={"proposal_id": prop_id, "decision": "APPROVED", "reason": "Checked"},
        headers=CHECKER_HEADERS,
    ).status_code == 200

    # 5. Fund escrow -> Disburse -> Repay -> Verify
    assert client.post(
        f"/loans/{loan_id}/escrow/fund",
        json={"amount": 10000, "idempotency_key": "esc-1"},
        headers=MAKER_HEADERS,
    ).status_code == 200

    assert client.post(
        f"/loans/{loan_id}/disburse",
        json={"idempotency_key": "disb-ok"},
        headers=MAKER_HEADERS,
    ).status_code == 200

    # Repayment exceeding balance -> 422
    assert client.post(
        f"/loans/{loan_id}/repayments",
        json={"amount": 15000, "idempotency_key": "rep-too-big"},
        headers=BORROWER_HEADERS,
    ).status_code == 422

    # Valid repayment -> 200; duplicate idempotency_key -> 409
    assert client.post(
        f"/loans/{loan_id}/repayments",
        json={"amount": 10000, "idempotency_key": "rep-1"},
        headers=BORROWER_HEADERS,
    ).status_code == 200
    assert client.post(
        f"/loans/{loan_id}/repayments",
        json={"amount": 100, "idempotency_key": "rep-1"},
        headers=BORROWER_HEADERS,
    ).status_code == 409

    # Audit verification passes
    verify = client.get(f"/loans/{loan_id}/verify", headers=AUDITOR_HEADERS)
    assert verify.status_code == 200
    assert verify.json()["verified"] is True


def test_outbox_durable_queue_idempotency_and_dlq_replay():
    with SessionLocal() as db:
        ev = publish_to_outbox(
            db,
            event_type="LoanSubmitted",
            aggregate_id="loan_q_1",
            correlation_id="corr_1",
            payload={"test": True},
        )
        db.commit()
        assert dispatch_outbox_events(db) == 1

        job = claim_next_job(db, "risk.queue")
        assert job is not None
        assert mark_event_processed_idempotent(db, ev.event_id, "risk.queue") is True
        # Duplicate delivery must be ignored
        assert mark_event_processed_idempotent(db, ev.event_id, "risk.queue") is False

        # Non-retryable failure sends to DEAD_LETTER
        fail_job(db, job, "Simulated fatal error", retryable=False)
        assert job.status == "DEAD_LETTER"

        replayed = replay_dead_letter_job(db, job.job_id)
        assert replayed is not None
        assert replayed.status == "QUEUED"
