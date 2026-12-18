"""End-to-end backend integration tests for TrustLend AI (P1)."""

import pymupdf as fitz
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)

BORROWER_HEADERS = {"Authorization": "Bearer demo-borrower-token"}
LENDER_HEADERS = {"Authorization": "Bearer demo-lender-token"}


def make_pdf(text: str) -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), text, fontsize=12)
    content = document.tobytes()
    document.close()
    return content


def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_auth_required_and_rbac_enforced():
    # Unauthenticated
    res = client.get("/users/me")
    assert res.status_code == 401

    # Borrower cannot call lender-only decision endpoint (T11)
    res = client.post(
        "/loans/nonexistent/decision",
        json={"decision": "APPROVED", "reason": "test"},
        headers=BORROWER_HEADERS,
    )
    assert res.status_code == 403


def test_end_to_end_loan_lifecycle(monkeypatch):
    monkeypatch.delenv("GROK_API_KEY", raising=False)

    # T02: Borrower submits loan
    create_res = client.post(
        "/loans",
        json={
            "requested_amount": 10000,
            "tenure_months": 12,
            "monthly_income": 5000,
            "repayment_history": {
                "on_time_payments": 18,
                "late_payments": 0,
                "existing_debt": 1000,
                "credit_history_months": 36,
            },
        },
        headers=BORROWER_HEADERS,
    )
    assert create_res.status_code == 201
    loan_id = create_res.json()["loan_id"]
    assert create_res.json()["status"] == "SUBMITTED"

    # T03: Run ML risk assessment
    risk_res = client.post(f"/loans/{loan_id}/risk-assessment", headers=BORROWER_HEADERS)
    assert risk_res.status_code == 200
    risk_data = risk_res.json()
    assert risk_data["risk_category"] in ("LOW", "MEDIUM", "HIGH")
    assert len(risk_data["top_factors"]) > 0

    # T04: Upload document & analyze
    upload_res = client.post(
        f"/loans/{loan_id}/documents/upload",
        files={
            "file": (
                "income_proof.pdf",
                make_pdf("Monthly Income: INR 5,000"),
                "application/pdf",
            )
        },
        headers=BORROWER_HEADERS,
    )
    assert upload_res.status_code == 200
    doc_id = upload_res.json()["document_id"]
    assert upload_res.json()["cid"].startswith("bafy")

    analyze_res = client.post(
        f"/loans/{loan_id}/documents/analyze?document_id={doc_id}",
        headers=LENDER_HEADERS,
    )
    assert analyze_res.status_code == 200
    analysis = analyze_res.json()
    assert analysis["document_id"] == doc_id
    assert analysis["extracted_fields"]["monthly_income"] == 5000.0
    assert analysis["evidence"][0]["page"] == 1
    assert analysis["validation_status"] == "REVIEW_REQUIRED"
    assert "Grok is not configured" in analysis["summary"]

    # T06: Attempt disbursement before approval -> 409
    bad_disburse = client.post(
        f"/loans/{loan_id}/disburse",
        json={"escrow_funded": True},
        headers=LENDER_HEADERS,
    )
    assert bad_disburse.status_code == 409

    # T05: Lender approves with reason
    decide_res = client.post(
        f"/loans/{loan_id}/decision",
        json={"decision": "APPROVED", "reason": "Strong repayment history"},
        headers=LENDER_HEADERS,
    )
    assert decide_res.status_code == 200
    assert decide_res.json()["status"] == "APPROVED"

    # T07: Lender disburses
    disburse_res = client.post(
        f"/loans/{loan_id}/disburse",
        json={"escrow_funded": True},
        headers=LENDER_HEADERS,
    )
    assert disburse_res.status_code == 200
    assert disburse_res.json()["success"] is True

    # T08: Borrower makes repayment
    repay_res = client.post(
        f"/loans/{loan_id}/repayments",
        json={"amount": 2500},
        headers=BORROWER_HEADERS,
    )
    assert repay_res.status_code == 200
    assert "7500.0" in repay_res.json()["message"]

    # T10: Audit events & hash-chain verification
    events_res = client.get(f"/loans/{loan_id}/events", headers=LENDER_HEADERS)
    assert events_res.status_code == 200
    assert len(events_res.json()) >= 5

    verify_res = client.get(f"/loans/{loan_id}/verify", headers=LENDER_HEADERS)
    assert verify_res.status_code == 200
    assert verify_res.json()["verified"] is True
