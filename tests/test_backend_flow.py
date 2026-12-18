"""Comprehensive backend pytest suite for TrustLend AI (P1 + P2 + P3)."""

import base64
import hashlib
import hmac
import json
import time
from decimal import Decimal
from pathlib import Path
import pymupdf as fitz
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
import jwt as pyjwt
from jwt.algorithms import ECAlgorithm

from backend.api.loans import (
    get_p2_adapter,
    get_p3_blockchain_adapter,
    get_p3_storage_adapter,
)
from backend.api.ml import get_inference_adapter
from backend.core import config as core_config
from backend.core.schemas import ChainActionResult
from backend.db.database import Base, SessionLocal, engine
from backend.db.models import AuditEventORM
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
from backend.ml.predictor import ProductionModelInferenceAdapter
from backend.ml.registry import DualModelRegistry, ModelAvailability
from backend.worker import process_single_cycle

BORROWER_HEADERS = {"Authorization": "Bearer demo-borrower-token"}
BORROWER_2_HEADERS = {"Authorization": "Bearer demo-borrower-2-token"}
MAKER_HEADERS = {"Authorization": "Bearer demo-lender-token"}
CHECKER_HEADERS = {"Authorization": "Bearer demo-checker-token"}
PARTNER_HEADERS = {"Authorization": "Bearer demo-part-lender-token"}
AUDITOR_HEADERS = {"Authorization": "Bearer demo-auditor-token"}
ADMIN_HEADERS = {"Authorization": "Bearer demo-admin-token"}


def make_pdf(text: str) -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), text, fontsize=12)
    content = document.tobytes()
    document.close()
    return content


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


def test_health_and_real_models_readiness():
    with TestClient(app) as client:
        h = client.get("/health")
        assert h.status_code == 200
        assert "X-Correlation-ID" in h.headers

        r = client.get("/ready")
        assert r.status_code == 200
        assert r.json()["database"] == "READY"
        assert r.json()["models"]["borrower"]["status"] == "READY"
        assert r.json()["models"]["lender"]["status"] == "READY"

        ml_h = client.get("/ml/health")
        assert ml_h.status_code == 200
        assert ml_h.json()["overall_status"] == "READY"

        bm = client.get("/ml/borrower/metrics", headers=ADMIN_HEADERS)
        assert bm.status_code == 200
        assert bm.json()["metrics"]["champion"] == "XGBoost"
        assert bm.json()["model_version"] == "V3"

        lm = client.get("/ml/lender/metrics", headers=ADMIN_HEADERS)
        assert lm.status_code == 200
        assert lm.json()["metrics"]["champion"] == "Logistic Regression"
        assert lm.json()["model_version"] == "V3"


def test_real_v3_and_v2_rollback_inference(monkeypatch):
    b_v3 = json.loads(Path("backend/ml/artifacts/v3/borrower/sample_predictions.json").read_text(encoding="utf-8"))[0]
    l_v3 = json.loads(Path("backend/ml/artifacts/v3/lender/sample_predictions.json").read_text(encoding="utf-8"))[0]

    with TestClient(app) as client:
        b_res = client.post(
            "/ml/borrower/predict?loan_id=loan_sample_v3",
            json=b_v3["input"],
            headers=MAKER_HEADERS,
        )
        assert b_res.status_code == 200
        b_data = b_res.json()
        assert b_data["is_genuine"] is True
        assert b_data["model_name"] == "XGBoost"
        assert b_data["model_version"] == "V3"
        assert b_data["risk_category"] == "LOW"
        assert b_data["disclaimer"] == "Synthetic simulation only; not validated for real Indian lending."
        assert len(b_data["top_factors"]) == 5

        l_res = client.post(
            "/ml/lender/predict?institution_id=bank_issuing",
            json=l_v3["input"],
            headers=AUDITOR_HEADERS,
        )
        assert l_res.status_code == 200
        l_data = l_res.json()
        assert l_data["is_genuine"] is True
        assert l_data["model_name"] == "Logistic Regression"
        assert l_data["model_version"] == "V3"
        assert l_data["risk_category"] == "LOW"
        assert "Advisory only" in l_data["explanation"]

    # Explicit V2 rollback verification
    monkeypatch.setattr(core_config.settings, "borrower_model_version", "V2")
    monkeypatch.setattr(core_config.settings, "lender_model_version", "V2")
    b_sample = json.loads(Path("models/borrower/sample_input.json").read_text(encoding="utf-8"))
    l_sample = json.loads(Path("models/lender/sample_input.json").read_text(encoding="utf-8"))
    rb_reg = DualModelRegistry()
    rb_reg.initialize()
    app.dependency_overrides[get_inference_adapter] = lambda: ProductionModelInferenceAdapter(rb_reg)
    with TestClient(app) as client:
        b_rb = client.post("/ml/borrower/predict?loan_id=loan_rb", json=b_sample, headers=MAKER_HEADERS)
        assert b_rb.status_code == 200 and b_rb.json()["model_version"] == "2.0"
        l_rb = client.post("/ml/lender/predict?institution_id=bank_issuing", json=l_sample, headers=AUDITOR_HEADERS)
        assert l_rb.status_code == 200 and l_rb.json()["model_version"] == "2.0"


def test_missing_model_and_checksum_mismatch_safety(monkeypatch, tmp_path):
    monkeypatch.setattr(core_config.settings, "borrower_model_path", str(tmp_path / "missing.json"))
    monkeypatch.setattr(core_config.settings, "lender_model_path", str(tmp_path / "missing_l.json"))
    missing_reg = DualModelRegistry()
    missing_reg.initialize()
    assert missing_reg.get("borrower").status == ModelAvailability.NOT_AVAILABLE

    app.dependency_overrides[get_inference_adapter] = lambda: ProductionModelInferenceAdapter(missing_reg)

    with TestClient(app) as client:
        loan_id = client.post(
            "/loans",
            json={"requested_amount": 5000, "tenure_months": 12, "monthly_income": 3000},
            headers=BORROWER_HEADERS,
        ).json()["loan_id"]

        risk = client.post(f"/loans/{loan_id}/risk-assessment", headers=BORROWER_HEADERS)
        assert risk.status_code == 200
        assert risk.json()["status"] == "WAITING_FOR_MODEL"
        assert risk.json()["is_genuine"] is False

        client.post(
            f"/loans/{loan_id}/decision",
            json={"decision": "APPROVED", "reason": "Manual review"},
            headers=MAKER_HEADERS,
        )
        disb = client.post(
            f"/loans/{loan_id}/disburse",
            json={"idempotency_key": "disb-blocked"},
            headers=MAKER_HEADERS,
        )
        assert disb.status_code == 409
        assert "genuine borrower risk assessment" in disb.json()["detail"]

    fake_model = tmp_path / "tampered.json"
    fake_model.write_text("{}", encoding="utf-8")
    fake_manifest = tmp_path / "manifest.json"
    fake_manifest.write_text(
        json.dumps({"borrower": {"sha256": "0" * 64}, "lender": {"sha256": "0" * 64}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(core_config.settings, "borrower_model_path", str(fake_model))
    monkeypatch.setattr(core_config.settings, "model_manifest_path", str(fake_manifest))
    tamper_reg = DualModelRegistry()
    tamper_reg.initialize()
    assert tamper_reg.get("borrower").status == ModelAvailability.INVALID_CHECKSUM


def test_jwt_verification_and_rbac_abac(monkeypatch):
    monkeypatch.setattr(core_config.settings, "supabase_jwt_secret", "super-secret-test-key")
    monkeypatch.setattr(core_config.settings, "supabase_jwt_issuer", "")
    client = TestClient(app)

    assert client.get("/users/me").status_code == 401

    expired = _make_hs256_jwt("super-secret-test-key", "u1", "borrower", exp_offset=-60)
    assert client.get("/users/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    valid = _make_hs256_jwt("super-secret-test-key", "u1", "borrower")
    me = client.get("/users/me", headers={"Authorization": f"Bearer {valid}"})
    assert me.status_code == 200
    assert me.json()["user_id"] == "u1"

    priv_key = ec.generate_private_key(ec.SECP256R1())
    jwk_dict = json.loads(ECAlgorithm.to_jwk(priv_key.public_key()))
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
    assert es_me.json()["role"] == "lender"

    loan_id = client.post(
        "/loans",
        json={"requested_amount": 4000, "tenure_months": 12, "monthly_income": 2500},
        headers=BORROWER_HEADERS,
    ).json()["loan_id"]

    assert client.get(f"/loans/{loan_id}", headers=BORROWER_2_HEADERS).status_code == 403
    assert client.get(f"/loans/{loan_id}", headers=PARTNER_HEADERS).status_code == 403
    assert client.post(
        f"/loans/{loan_id}/decision",
        json={"decision": "APPROVED", "reason": "test"},
        headers=AUDITOR_HEADERS,
    ).status_code == 403


def test_maker_checker_negotiation_dispute_and_credit_share():
    client = TestClient(app)
    loan_id = client.post(
        "/loans",
        json={"requested_amount": 10000, "tenure_months": 12, "monthly_income": 5000},
        headers=BORROWER_HEADERS,
    ).json()["loan_id"]

    prop_id = client.post(
        f"/loans/{loan_id}/authorization/propose",
        json={"action_type": "LOAN_APPROVAL", "payload": {"amount": 10000}, "reason": "Meets policy"},
        headers=MAKER_HEADERS,
    ).json()["proposal_id"]

    assert client.post(
        f"/loans/{loan_id}/authorization/review",
        json={"proposal_id": prop_id, "decision": "APPROVED", "reason": "Self approve"},
        headers=MAKER_HEADERS,
    ).status_code == 403

    assert client.post(
        f"/loans/{loan_id}/authorization/review",
        json={"proposal_id": prop_id, "decision": "APPROVED", "reason": "Verified"},
        headers=CHECKER_HEADERS,
    ).status_code == 200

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

    neg = client.post(
        f"/loans/{loan_id}/negotiations",
        json={"proposed_amount": 9000, "message": "Request lower principal"},
        headers=BORROWER_HEADERS,
    )
    assert neg.status_code == 200
    assert client.post(
        f"/loans/{loan_id}/negotiations/respond",
        json={"negotiation_id": neg.json()["negotiation_id"], "action": "ACCEPT", "message": "Agreed"},
        headers=MAKER_HEADERS,
    ).status_code == 200

    disp = client.post(
        f"/loans/{loan_id}/disputes",
        json={"reason": "Verify document mismatch"},
        headers=AUDITOR_HEADERS,
    )
    assert disp.status_code == 200
    assert client.get(f"/loans/{loan_id}", headers=MAKER_HEADERS).json()["status"] == "DISPUTED"


def test_full_happy_path_with_real_ml_p2_and_trust_passport(monkeypatch):
    monkeypatch.delenv("GROK_API_KEY", raising=False)
    app.dependency_overrides[get_p3_storage_adapter] = lambda: TestOnlyP3StorageAdapter()
    app.dependency_overrides[get_p3_blockchain_adapter] = lambda: TestOnlyP3BlockchainAdapter()

    l_sample = json.loads(Path("backend/ml/artifacts/v3/lender/sample_predictions.json").read_text(encoding="utf-8"))[0]["input"]

    with TestClient(app) as client:
        loan_id = client.post(
            "/loans",
            json={
                "requested_amount": 10000,
                "tenure_months": 12,
                "monthly_income": 5000,
                "repayment_history": {
                    "on_time_payments": 12,
                    "late_payments": 0,
                    "existing_debt": 0,
                    "credit_history_months": 24,
                    "essential_monthly_expenditure": 1800,
                    "existing_monthly_emi": 0,
                    "emergency_savings": 12000,
                },
            },
            headers=BORROWER_HEADERS,
        ).json()["loan_id"]

        risk = client.post(f"/loans/{loan_id}/risk-assessment", headers=BORROWER_HEADERS)
        assert risk.status_code == 200
        assert risk.json()["is_genuine"] is True
        assert risk.json()["model_name"] == "XGBoost"
        assert risk.json()["model_version"] == "V3"

        l_risk = client.post(
            f"/loans/{loan_id}/lender-risk-assessment",
            json=l_sample,
            headers=AUDITOR_HEADERS,
        )
        assert l_risk.status_code == 200
        assert l_risk.json()["advisory_only"] is True
        assert l_risk.json()["is_genuine"] is True
        assert l_risk.json()["model_name"] == "Logistic Regression"

        # Real P2 document intelligence extraction on PDF upload & analyze
        up = client.post(
            f"/loans/{loan_id}/documents/upload",
            files={"file": ("income_proof.pdf", make_pdf("Monthly Income: INR 5,000"), "application/pdf")},
            headers=BORROWER_HEADERS,
        )
        assert up.status_code == 200
        doc_id = up.json()["document_id"]
        an = client.post(
            f"/loans/{loan_id}/documents/analyze?document_id={doc_id}",
            headers=MAKER_HEADERS,
        )
        assert an.status_code == 200
        assert an.json()["extracted_fields"]["monthly_income"] == 5000.0
        assert an.json()["evidence"][0]["page"] == 1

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

        assert client.post(
            f"/loans/{loan_id}/repayments",
            json={"amount": 15000, "idempotency_key": "rep-too-big"},
            headers=BORROWER_HEADERS,
        ).status_code == 422
        assert client.post(
            f"/loans/{loan_id}/repayments",
            json={"amount": 4000},
            headers=BORROWER_HEADERS,
        ).status_code == 200
        assert client.post(
            f"/loans/{loan_id}/repayments",
            json={"amount": 6000, "idempotency_key": "rep-1"},
            headers=BORROWER_HEADERS,
        ).status_code == 200
        assert client.post(
            f"/loans/{loan_id}/repayments",
            json={"amount": 100, "idempotency_key": "rep-1"},
            headers=BORROWER_HEADERS,
        ).status_code == 409

        prod = client.post(
            "/admin/loan-products",
            json={"name": "Demo Equipment Loan", "min_amount": 1000, "max_amount": 100000},
            headers=ADMIN_HEADERS,
        )
        assert prod.status_code == 200
        assert len(client.get("/admin/loan-products", headers=ADMIN_HEADERS).json()) >= 1

        tp = client.get(f"/loans/{loan_id}/trust-passport", headers=AUDITOR_HEADERS)
        assert tp.status_code == 200
        tp_data = tp.json()
        assert tp_data["trust_checks"]["genuine_borrower_risk_completed"] is True
        assert tp_data["trust_checks"]["maker_checker_authorized"] is True
        assert tp_data["trust_checks"]["audit_chain_verified"] is True
        assert tp_data["lender_advisory_risk"]["advisory_only"] is True
        assert tp_data["documents"][0]["analysis_status"] in ("VALID", "REVIEW_REQUIRED")

        with SessionLocal() as db:
            ev = (
                db.query(AuditEventORM)
                .filter(AuditEventORM.loan_id == loan_id)
                .order_by(AuditEventORM.timestamp.desc())
                .first()
            )
            ev.previous_event_hash = "tampered_hash"
            db.commit()

        verify_tampered = client.get(f"/loans/{loan_id}/verify", headers=AUDITOR_HEADERS)
        assert verify_tampered.status_code == 200
        assert verify_tampered.json()["verified"] is False


def test_outbox_durable_queue_idempotency_dlq_and_worker_cycle():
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
        assert mark_event_processed_idempotent(db, ev.event_id, "risk.queue") is False

        fail_job(db, job, "Simulated fatal error", retryable=False)
        assert job.status == "DEAD_LETTER"

        replayed = replay_dead_letter_job(db, job.job_id)
        assert replayed is not None
        assert replayed.status == "QUEUED"

        processed = process_single_cycle(db)
        assert processed >= 1


def test_p3_ed25519_identity_helia_ipfs_p2_and_ui_routes(monkeypatch):
    monkeypatch.delenv("GROK_API_KEY", raising=False)

    with TestClient(app) as client:
        b_tok = client.post("/demo/session/borrower").json()["token"]
        l_tok = client.post("/demo/session/lender").json()["token"]
        b_h = {"Authorization": f"Bearer {b_tok}"}
        l_h = {"Authorization": f"Bearer {l_tok}"}

        ident = client.get("/identity", headers=b_h)
        assert ident.status_code == 200
        assert ident.json()["role"] == "borrower"

        tampered = b_tok[:-4] + ("AAAA" if not b_tok.endswith("AAAA") else "BBBB")
        assert client.get("/identity", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401

        loan_id = client.post(
            "/loans",
            json={
                "requested_amount": 8000,
                "tenure_months": 12,
                "monthly_income": 4000,
                "repayment_history": {
                    "on_time_payments": 10,
                    "late_payments": 0,
                    "existing_debt": 0,
                    "credit_history_months": 18,
                    "essential_monthly_expenditure": 1500,
                    "existing_monthly_emi": 0,
                    "emergency_savings": 10000,
                },
            },
            headers=b_h,
        ).json()["loan_id"]

        pdf_bytes = make_pdf("Monthly Income: INR 4,000\nPay Period: Monthly")
        up = client.post(
            f"/loans/{loan_id}/documents/upload",
            files={"file": ("sample.pdf", pdf_bytes, "application/pdf")},
            headers=b_h,
        )
        assert up.status_code == 200
        doc_id = up.json()["document_id"]
        assert up.json()["cid"].startswith("baf")

        dl = client.get(f"/documents/{doc_id}", headers=b_h)
        assert dl.status_code == 200
        assert dl.content == pdf_bytes

        an = client.post(f"/loans/{loan_id}/documents/analyze", json={}, headers=b_h)
        assert an.status_code == 200
        assert an.json()["extracted_fields"]["monthly_income"] == 4000.0

        assert client.post(f"/loans/{loan_id}/risk-assessment", headers=b_h).status_code == 200
        assert client.post(
            f"/loans/{loan_id}/decision",
            json={"decision": "APPROVED", "reason": "Verified"},
            headers=l_h,
        ).status_code == 200
        assert client.post(f"/loans/{loan_id}/accept", headers=b_h).status_code == 200

        loan_detail = client.get(f"/loans/{loan_id}", headers=b_h).json()
        assert loan_detail["stage"] == "ACCEPTED"
        assert len(loan_detail["documents"]) == 1
        assert loan_detail["risk"] is not None

        assert client.get(f"/loans/{loan_id}/verify?tamper=1", headers=b_h).json()["valid"] is False
        assert client.get(f"/loans/{loan_id}/verify", headers=b_h).json()["valid"] is True


def test_failed_blockchain_and_insufficient_escrow_safety():
    class _RevertingChainAdapter(TestOnlyP3BlockchainAdapter):
        def disburse(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult:
            return ChainActionResult(
                success=False,
                action="disburse",
                loan_id=loan_id,
                error_code="REVERTED",
                message="Transaction reverted on-chain",
            )

    app.dependency_overrides[get_p2_adapter] = lambda: TestOnlyP2Adapter()
    app.dependency_overrides[get_p3_storage_adapter] = lambda: TestOnlyP3StorageAdapter()
    app.dependency_overrides[get_p3_blockchain_adapter] = lambda: _RevertingChainAdapter()

    with TestClient(app) as client:
        loan_id = client.post(
            "/loans",
            json={
                "requested_amount": 5000,
                "tenure_months": 12,
                "monthly_income": 3000,
                "repayment_history": {
                    "on_time_payments": 8,
                    "late_payments": 0,
                    "existing_debt": 0,
                    "credit_history_months": 12,
                    "essential_monthly_expenditure": 1200,
                    "existing_monthly_emi": 0,
                    "emergency_savings": 8000,
                },
            },
            headers=BORROWER_HEADERS,
        ).json()["loan_id"]

        assert client.post(f"/loans/{loan_id}/risk-assessment", headers=BORROWER_HEADERS).status_code == 200
        assert client.post(
            f"/loans/{loan_id}/decision",
            json={"decision": "REJECTED", "reason": "Policy fail"},
            headers=MAKER_HEADERS,
        ).status_code == 200
        assert client.post(
            f"/loans/{loan_id}/decision",
            json={"decision": "APPROVED", "reason": "Cannot re-approve"},
            headers=MAKER_HEADERS,
        ).status_code == 409

        loan_2 = client.post(
            "/loans",
            json={
                "requested_amount": 5000,
                "tenure_months": 12,
                "monthly_income": 3000,
                "repayment_history": {
                    "on_time_payments": 8,
                    "late_payments": 0,
                    "existing_debt": 0,
                    "credit_history_months": 12,
                    "essential_monthly_expenditure": 1200,
                    "existing_monthly_emi": 0,
                    "emergency_savings": 8000,
                },
            },
            headers=BORROWER_HEADERS,
        ).json()["loan_id"]
        client.post(f"/loans/{loan_2}/risk-assessment", headers=BORROWER_HEADERS)
        assert client.post(
            f"/loans/{loan_2}/decision",
            json={"decision": "APPROVED", "reason": "Approved for test"},
            headers=MAKER_HEADERS,
        ).status_code == 200
        assert client.post(f"/loans/{loan_2}/accept", headers=BORROWER_HEADERS).status_code == 200
        prop_id = client.post(
            f"/loans/{loan_2}/authorization/propose",
            json={"action_type": "DISBURSEMENT", "payload": {"amount": 5000}, "reason": "Ready"},
            headers=MAKER_HEADERS,
        ).json()["proposal_id"]
        client.post(
            f"/loans/{loan_2}/authorization/review",
            json={"proposal_id": prop_id, "decision": "APPROVED", "reason": "Checked"},
            headers=CHECKER_HEADERS,
        )

        assert client.post(
            f"/loans/{loan_2}/escrow/fund",
            json={"amount": 1000, "idempotency_key": "esc-low"},
            headers=MAKER_HEADERS,
        ).status_code == 200
        assert client.post(
            f"/loans/{loan_2}/disburse",
            json={"idempotency_key": "disb-low"},
            headers=MAKER_HEADERS,
        ).status_code == 409

        assert client.post(
            f"/loans/{loan_2}/escrow/fund",
            json={"amount": 4000, "idempotency_key": "esc-topup"},
            headers=MAKER_HEADERS,
        ).status_code == 200
        assert client.post(
            f"/loans/{loan_2}/disburse",
            json={"idempotency_key": "disb-rev"},
            headers=MAKER_HEADERS,
        ).status_code == 409
        assert client.get(f"/loans/{loan_2}", headers=MAKER_HEADERS).json()["status"] == "APPROVED"

        app.dependency_overrides.pop(get_p3_blockchain_adapter, None)
        res_503 = client.post(
            f"/loans/{loan_2}/disburse",
            json={"idempotency_key": "disb-503"},
            headers=MAKER_HEADERS,
        )
        assert res_503.status_code == 503
        assert client.get(f"/loans/{loan_2}", headers=MAKER_HEADERS).json()["internal_state"] == "TECHNICAL_HOLD"
