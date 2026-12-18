"""Seed TrustLend AI with synthetic Indian demonstration loans across all workflow stages.

Uses strictly synthetic/fictional Indian MSME, student, and micro-enterprise profiles
with INR values (no real Aadhaar/PAN, bank details, or personal records).
"""

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
import pymupdf as fitz

BASE_URL = os.getenv("TRUSTLEND_API_URL", "http://127.0.0.1:8000/api")


def make_indian_income_pdf(applicant_alias: str, city: str, monthly_income: int, business: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    lines = [
        "TrustLend AI - SYNTHETIC DEMO INCOME STATEMENT (NO REAL KYC)",
        f"Applicant Alias: {applicant_alias} ({city}, India)",
        f"Activity: {business}",
        f"Monthly Income: INR {monthly_income:,}",
        "Pay Period: Monthly",
        "Note: Fictional demonstration data only. Do not use for real credit.",
    ]
    y = 72
    for line in lines:
        page.insert_text((60, y), line, fontsize=11)
        y += 24
    data = doc.tobytes()
    doc.close()
    return data


def api_json(path: str, token: str | None = None, payload: dict | None = None) -> dict | list:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    method = "POST" if payload is not None else "GET"
    req = urllib.request.Request(f"{BASE_URL}/{path}", data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.loads(res.read().decode("utf-8"))


def upload_pdf(loan_id: str, token: str, filename: str, pdf_bytes: bytes) -> dict:
    boundary = "----TrustLendSeedBoundary7890"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        "Content-Type: application/pdf\r\n\r\n"
    ).encode("utf-8") + pdf_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    req = urllib.request.Request(
        f"{BASE_URL}/loans/{loan_id}/documents/upload",
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.loads(res.read().decode("utf-8"))


def seed_all() -> None:
    b_tok = api_json("demo/session/borrower", payload={})["token"]
    l_tok = api_json("demo/session/lender", payload={})["token"]
    c_tok = "demo-checker-token"
    adm_tok = "demo-admin-token"

    # Seed Indian demo loan products
    for prod in [
        {"name": "PM-SVANidhi Style Micro Kirana Credit (Demo)", "min_amount": 10000, "max_amount": 100000, "max_tenure_months": 24, "interest_rate_bps": 750},
        {"name": "Rural Dairy & Agri Equipment Demo Loan", "min_amount": 25000, "max_amount": 300000, "max_tenure_months": 36, "interest_rate_bps": 850},
        {"name": "Skill India Student Tuition Micro-Loan (Demo)", "min_amount": 5000, "max_amount": 150000, "max_tenure_months": 48, "interest_rate_bps": 650},
    ]:
        api_json("admin/loan-products", token=adm_tok, payload=prod)

    scenarios = [
        {
            "target": "ACTIVE",
            "alias": "Aarav Kirana Stores (Demo)",
            "city": "Vijayawada, AP",
            "purpose": "Kirana Store Inventory Restock (Vijayawada)",
            "requested_amount": 60000,
            "monthly_income": 42000,
            "tenure_months": 12,
            "repayment_history": {
                "on_time_payments": 18, "late_payments": 0, "existing_debt": 5000, "credit_history_months": 30,
                "essential_monthly_expenditure": 14000, "existing_monthly_emi": 1500, "emergency_savings": 85000,
                "prior_credit_count": 3, "active_credit_count": 1, "historical_income_variability": 0.08,
            },
            "reason": "Consistent UPI merchant cashflow and clean repayment record.",
            "repay": 15000,
        },
        {
            "target": "CLOSED",
            "alias": "Lakshmi Handloom Weaver Co-op (Demo)",
            "city": "Mangalagiri, AP",
            "purpose": "Handloom Yarn & Loom Upgrade (Mangalagiri)",
            "requested_amount": 40000,
            "monthly_income": 35000,
            "tenure_months": 12,
            "repayment_history": {
                "on_time_payments": 24, "late_payments": 0, "existing_debt": 0, "credit_history_months": 36,
                "essential_monthly_expenditure": 11500, "existing_monthly_emi": 0, "emergency_savings": 95000,
                "prior_credit_count": 2, "active_credit_count": 0, "historical_income_variability": 0.07,
            },
            "reason": "Strong co-op track record; full principal repaid early.",
            "repay": 40000,
        },
        {
            "target": "FUNDED",
            "alias": "Meera Tailoring & Boutique (Demo)",
            "city": "Hyderabad, TS",
            "purpose": "Industrial Sewing Machines (Hyderabad)",
            "requested_amount": 75000,
            "monthly_income": 48000,
            "tenure_months": 18,
            "repayment_history": {
                "on_time_payments": 15, "late_payments": 1, "existing_debt": 8000, "credit_history_months": 24,
                "essential_monthly_expenditure": 16500, "existing_monthly_emi": 2000, "emergency_savings": 72000,
                "prior_credit_count": 3, "active_credit_count": 1, "historical_income_variability": 0.11,
            },
            "reason": "Escrow funded; ready for simulated disbursement release.",
        },
        {
            "target": "UNDER_REVIEW",
            "alias": "Rohan Dairy Chiller Unit (Demo)",
            "city": "Guntur, AP",
            "purpose": "Solar Milk Chiller Unit (Guntur)",
            "requested_amount": 120000,
            "monthly_income": 55000,
            "tenure_months": 24,
            "repayment_history": {
                "on_time_payments": 10, "late_payments": 2, "existing_debt": 18000, "credit_history_months": 18,
                "essential_monthly_expenditure": 19000, "existing_monthly_emi": 3500, "emergency_savings": 64000,
                "prior_credit_count": 4, "active_credit_count": 2, "historical_income_variability": 0.16,
            },
        },
        {
            "target": "SUBMITTED",
            "alias": "Ananya Skill Certification (Demo)",
            "city": "Kakinada, AP",
            "purpose": "Cloud & Data Analytics Certification (Kakinada)",
            "requested_amount": 30000,
            "monthly_income": 25000,
            "tenure_months": 12,
            "repayment_history": {
                "on_time_payments": 6, "late_payments": 0, "existing_debt": 2000, "credit_history_months": 12,
                "essential_monthly_expenditure": 9500, "existing_monthly_emi": 500, "emergency_savings": 35000,
                "prior_credit_count": 1, "active_credit_count": 1, "historical_income_variability": 0.14,
            },
        },
        {
            "target": "REJECTED",
            "alias": "Vikram Agro Trading (Demo)",
            "city": "Tirupati, AP",
            "purpose": "Unsecured Working Capital Top-Up (Tirupati)",
            "requested_amount": 250000,
            "monthly_income": 22000,
            "tenure_months": 12,
            "repayment_history": {
                "on_time_payments": 4, "late_payments": 5, "existing_debt": 95000, "credit_history_months": 10,
                "essential_monthly_expenditure": 11000, "existing_monthly_emi": 6500, "emergency_savings": 6000,
                "prior_credit_count": 5, "active_credit_count": 4, "historical_income_variability": 0.34,
            },
            "reason": "High debt-to-income ratio and multiple late installments.",
        },
    ]

    created_summary = []
    for idx, s in enumerate(scenarios, start=1):
        loan = api_json(
            "loans",
            token=b_tok,
            payload={
                "purpose": s["purpose"],
                "requested_amount": s["requested_amount"],
                "monthly_income": s["monthly_income"],
                "tenure_months": s["tenure_months"],
                "repayment_history": s["repayment_history"],
            },
        )
        loan_id = loan["loan_id"]

        pdf = make_indian_income_pdf(s["alias"], s["city"], s["monthly_income"], s["purpose"])
        upload_pdf(loan_id, b_tok, f"indian_demo_{idx}.pdf", pdf)

        if s["target"] == "SUBMITTED":
            created_summary.append((loan_id, s["target"], s["purpose"]))
            continue

        api_json(f"loans/{loan_id}/risk-assessment", token=b_tok, payload={})
        if s["target"] == "UNDER_REVIEW":
            created_summary.append((loan_id, s["target"], s["purpose"]))
            continue

        decision = "REJECTED" if s["target"] == "REJECTED" else "APPROVED"
        api_json(
            f"loans/{loan_id}/decision",
            token=l_tok,
            payload={"decision": decision, "reason": s["reason"]},
        )
        if decision == "REJECTED":
            created_summary.append((loan_id, "REJECTED", s["purpose"]))
            continue

        api_json(f"loans/{loan_id}/accept", token=b_tok, payload={})
        prop = api_json(
            f"loans/{loan_id}/authorization/propose",
            token=l_tok,
            payload={"action_type": "DISBURSEMENT", "payload": {"amount": s["requested_amount"]}, "reason": "Demo maker proposal"},
        )
        api_json(
            f"loans/{loan_id}/authorization/review",
            token=c_tok,
            payload={"proposal_id": prop["proposal_id"], "decision": "APPROVED", "reason": "Demo checker authorization"},
        )
        api_json(f"loans/{loan_id}/fund", token=l_tok, payload={})
        if s["target"] == "FUNDED":
            created_summary.append((loan_id, "FUNDED", s["purpose"]))
            continue

        api_json(f"loans/{loan_id}/disburse", token=l_tok, payload={"idempotency_key": f"seed-disb-{loan_id}"})
        if s.get("repay"):
            api_json(f"loans/{loan_id}/repayments", token=b_tok, payload={"amount": s["repay"]})

        created_summary.append((loan_id, s["target"], s["purpose"]))

    for row in created_summary:
        print("SEEDED:", row[0], row[1], "-", row[2])


if __name__ == "__main__":
    seed_all()
