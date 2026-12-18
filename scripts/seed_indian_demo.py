"""Seed TrustLend AI with realistic (fictional) Indian business lending scenarios.

Eight synthetic MSMEs (19 loans), traders, exporters, a clinic and an IT services firm, each with a
borrowing limit, applying for commercial products (working capital, invoice discounting,
equipment term loans, export packing credit, vehicle and healthcare finance) across every
workflow stage, plus a live rate negotiation and two refusals that show the rules working:
one application over the borrower's limit and one counter-offer under the product base rate.

All names, firms, GSTINs-style figures and amounts are fictional: no real KYC, PAN, Aadhaar
or bank data. Safe to rerun: products, limits and loans that already exist are skipped.

    TRUSTLEND_API_URL=https://<host>/api python scripts/seed_indian_demo.py
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

import pymupdf as fitz

BASE_URL = os.getenv("TRUSTLEND_API_URL", "http://127.0.0.1:8000/api").rstrip("/")
ADMIN = "demo-admin-token"
MAKER = "demo-lender-token"
CHECKER = "demo-checker-token"
BORROWER_TOKENS = {
    "borrower_001": "demo-borrower-token",
    "borrower_002": "demo-borrower-2-token",
    **{f"borrower_00{i}": f"demo-borrower-{i}-token" for i in range(3, 9)},
}


class ApiError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(f"{status}: {detail}")
        self.status, self.detail = status, detail


def api(path: str, token: str, payload: dict | None = None, method: str | None = None):
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f"{BASE_URL}/{path}", data=data, headers=headers,
                                 method=method or ("POST" if payload is not None else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            return json.loads(res.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            detail = json.loads(body).get("detail", body)
        except ValueError:
            detail = body
        raise ApiError(e.code, detail if isinstance(detail, str) else json.dumps(detail)) from None


def statement_pdf(firm: str, city: str, lines: list[str]) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    y = 64
    for text, size in [("TrustLend AI - SYNTHETIC DEMO BUSINESS FINANCIAL SUMMARY", 12),
                       (f"{firm} - {city}, India", 11), ("", 6)] + [(l, 10.5) for l in lines] + [
                       ("", 6), ("Fictional demonstration data only. Not a real GST return or bank statement.", 9)]:
        if text:
            page.insert_text((56, y), text, fontsize=size)
        y += size + 11
    data = doc.tobytes()
    doc.close()
    return data


def upload_pdf(loan_id: str, token: str, filename: str, pdf: bytes) -> None:
    boundary = "----TrustLendSeedBoundary7890"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
            "Content-Type: application/pdf\r\n\r\n").encode() + pdf + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{BASE_URL}/loans/{loan_id}/documents/upload", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {token}",
                                          "Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as res:
        res.read()


# ---------------------------------------------------------------- products (rate / base rate in bps)
PRODUCTS = [
    {"key": "WC", "name": "MSME Working Capital Line", "min_amount": 100000, "max_amount": 2500000,
     "max_tenure_months": 36, "interest_rate_bps": 1350, "base_rate_bps": 1100},
    {"key": "INV", "name": "GST Invoice Discounting", "min_amount": 50000, "max_amount": 1500000,
     "max_tenure_months": 6, "interest_rate_bps": 1200, "base_rate_bps": 1050},
    {"key": "EQ", "name": "Machinery & Equipment Term Loan", "min_amount": 200000, "max_amount": 5000000,
     "max_tenure_months": 60, "interest_rate_bps": 1150, "base_rate_bps": 1000},
    {"key": "PCFC", "name": "Export Packing Credit (Pre-shipment)", "min_amount": 500000, "max_amount": 4000000,
     "max_tenure_months": 12, "interest_rate_bps": 950, "base_rate_bps": 850},
    {"key": "CV", "name": "Commercial Vehicle & Reefer Truck Loan", "min_amount": 300000, "max_amount": 3000000,
     "max_tenure_months": 60, "interest_rate_bps": 1250, "base_rate_bps": 1075},
    {"key": "HC", "name": "Healthcare Equipment Finance", "min_amount": 200000, "max_amount": 3000000,
     "max_tenure_months": 60, "interest_rate_bps": 1100, "base_rate_bps": 975},
    {"key": "MICRO", "name": "Kirana & Micro-Retail Credit", "min_amount": 10000, "max_amount": 200000,
     "max_tenure_months": 24, "interest_rate_bps": 1400, "base_rate_bps": 1200},
]

# ---------------------------------------------------------------- borrowing limits (INR)
LIMITS = [
    ("borrower_001", 4000000, ADMIN, "Annual review: GST turnover INR 3.2 Cr (FY 2025-26), tier-2 supplier to two auto OEMs, 0 DPD in 36 months."),
    ("borrower_002", 3500000, ADMIN, "Export track record 6 years; confirmed LCs from UAE and UK buyers; turnover INR 4.1 Cr."),
    ("borrower_003", 2500000, MAKER, "Fleet of 6 reefer trucks, contracted with two dairy co-ops; limit capped pending FY26 audited accounts."),
    ("borrower_004", 1500000, MAKER, "New LLP (3 years), steady retail and quick-commerce orders; collateral-free CGTMSE-style cover assumed."),
    ("borrower_005", 2000000, MAKER, "Seasonal business; rabi pre-season peak in working capital; 8 years with the bank."),
    ("borrower_006", 3000000, MAKER, "NABL-accredited lab, 22% EBITDA margin, existing equipment loan repaid on time."),
    ("borrower_007", 1200000, MAKER, "Reduced after 3 months of delayed GST filings; review again once returns are current."),
    # borrower_008 stays on the platform default to show how a new-to-credit firm starts.
]

C = "chain"  # marker for steps that touch the chain (escrow, disbursement, repayment)
SCENARIOS = [
    # Rao Precision Auto Components, Pune (auto-parts MSME)
    dict(b="borrower_001", firm="Rao Precision Auto Components", city="Pune, MH", product="EQ", target="ACTIVE",
         purpose="5-axis CNC machining centre for OEM brake-caliper order (Chakan plant)",
         amount=1800000, tenure=48, income=650000, repay=120000,
         history=dict(on_time_payments=34, late_payments=1, existing_debt=450000, credit_history_months=72),
         reason="OEM purchase orders cover 70% of EMI; machine hypothecated; clean 6-year banking.",
         docs=["GST turnover FY 2025-26: INR 3,21,40,000", "Average monthly bank credits: INR 26,80,000",
               "Order book: INR 1.4 Cr (two OEM POs)", "Existing term loan outstanding: INR 4,50,000"]),
    dict(b="borrower_001", firm="Rao Precision Auto Components", city="Pune, MH", product="INV", target="CLOSED",
         purpose="Discounting of 45-day GST e-invoices raised on a Tier-1 auto OEM",
         amount=600000, tenure=3, income=650000, repay=600000,
         history=dict(on_time_payments=34, late_payments=1, existing_debt=450000, credit_history_months=72),
         reason="E-invoices verified on GST portal (synthetic); buyer pays on 45-day terms.",
         docs=["Invoices discounted: 4 e-invoices, total INR 6,48,000", "Buyer payment history: on time, 24 months"]),
    dict(b="borrower_001", firm="Rao Precision Auto Components", city="Pune, MH", product="WC", target="NEGOTIATION",
         purpose="Steel billet and alloy inventory ahead of festive-season production run",
         amount=800000, tenure=12, income=650000,
         history=dict(on_time_payments=34, late_payments=1, existing_debt=450000, credit_history_months=72),
         docs=["Inventory holding: 38 days", "Creditor days: 52", "Quarterly GST paid on time: 8 of 8"]),
    # Shah Textiles & Exports, Surat
    dict(b="borrower_002", firm="Shah Textiles & Exports", city="Surat, GJ", product="PCFC", target="FUNDED",
         purpose="Pre-shipment credit for cotton-blend fabric export order to a Dubai buyer (LC backed)",
         amount=2200000, tenure=9, income=900000,
         history=dict(on_time_payments=48, late_payments=0, existing_debt=600000, credit_history_months=96),
         reason="Irrevocable LC (synthetic) for USD 41,000; IEC active; export realisations within 60 days.",
         docs=["Export turnover FY 2025-26: INR 2,74,00,000", "LC value: USD 41,000 (sight)",
               "Average EBRC realisation: 54 days"]),
    dict(b="borrower_002", firm="Shah Textiles & Exports", city="Surat, GJ", product="INV", target="SUBMITTED",
         purpose="Discounting domestic invoices raised on Mumbai garment wholesalers",
         amount=450000, tenure=3, income=900000,
         history=dict(on_time_payments=48, late_payments=0, existing_debt=600000, credit_history_months=96),
         docs=["Invoices: 6 e-invoices, total INR 4,92,000", "Buyer concentration: top buyer 31%"]),
    # Qureshi Cold Chain Logistics, Nagpur
    dict(b="borrower_003", firm="Qureshi Cold Chain Logistics", city="Nagpur, MH", product="CV", target="ACTIVE",
         purpose="Seventh 19-ft refrigerated truck for dairy and pharma cold-chain routes (Nagpur-Hyderabad)",
         amount=1600000, tenure=60, income=420000, repay=45000,
         history=dict(on_time_payments=40, late_payments=2, existing_debt=900000, credit_history_months=60),
         reason="Route contracts with two dairy co-ops; vehicle hypothecated; FASTag and GPS telematics data shared.",
         docs=["Fleet: 6 reefer trucks, avg utilisation 81%", "Contracted monthly revenue: INR 11,40,000",
               "Fuel and toll spend (FASTag): INR 3,10,000 per month"]),
    dict(b="borrower_003", firm="Qureshi Cold Chain Logistics", city="Nagpur, MH", product="WC", target="OVER_LIMIT",
         purpose="Working capital for diesel and driver advances on new pharma contract",
         amount=1200000, tenure=12, income=420000,
         history=dict(on_time_payments=40, late_payments=2, existing_debt=900000, credit_history_months=60)),
    # Annapurna Millet Foods LLP, Coimbatore (food processing)
    dict(b="borrower_004", firm="Annapurna Millet Foods LLP", city="Coimbatore, TN", product="EQ", target="UNDER_REVIEW",
         purpose="Millet flaking, roasting and nitrogen-flush packaging line for ready-to-cook products",
         amount=950000, tenure=60, income=310000,
         history=dict(on_time_payments=20, late_payments=1, existing_debt=150000, credit_history_months=36),
         docs=["Turnover FY 2025-26: INR 1,12,00,000 (38% quick-commerce)", "FSSAI licence: active (synthetic)",
               "Gross margin: 29%"]),
    # Gill Agro Implements, Ludhiana
    dict(b="borrower_005", firm="Gill Agro Implements", city="Ludhiana, PB", product="WC", target="ACTIVE",
         purpose="Pre-season steel and gearbox stock for rotavators and seed drills (rabi season)",
         amount=750000, tenure=12, income=380000, repay=200000,
         history=dict(on_time_payments=52, late_payments=3, existing_debt=250000, credit_history_months=96),
         reason="Dealer orders from 14 districts; seasonal peak cleared every year since 2018.",
         docs=["Turnover FY 2025-26: INR 1,46,00,000", "Dealer network: 42 dealers in Punjab and Haryana"]),
    dict(b="borrower_005", firm="Gill Agro Implements", city="Ludhiana, PB", product="INV", target="CLOSED",
         purpose="Discounting dealer invoices for kharif-season implement sales",
         amount=300000, tenure=3, income=380000, repay=300000,
         history=dict(on_time_payments=52, late_payments=3, existing_debt=250000, credit_history_months=96),
         reason="Dealer invoices verified; repaid in full when dealers settled.",
         docs=["Invoices: 9 dealer invoices, total INR 3,26,000"]),
    # CareFirst Diagnostics, Indore (healthcare)
    dict(b="borrower_006", firm="CareFirst Diagnostics", city="Indore, MP", product="HC", target="FUNDED",
         purpose="Fully automated biochemistry analyser and DR digital X-ray for second collection centre",
         amount=2400000, tenure=60, income=720000,
         history=dict(on_time_payments=46, late_payments=0, existing_debt=300000, credit_history_months=84),
         reason="NABL-accredited; 22% EBITDA; equipment vendor buy-back clause; prior loan closed on time.",
         docs=["Revenue FY 2025-26: INR 2,05,00,000", "Daily test volume: 640", "EBITDA margin: 22%"]),
    # Malabar Spice Exports, Kochi
    dict(b="borrower_007", firm="Malabar Spice Exports", city="Kochi, KL", product="PCFC", target="REJECTED",
         purpose="Pre-shipment credit for black pepper and cardamom consignment to a Rotterdam importer",
         amount=900000, tenure=6, income=260000,
         history=dict(on_time_payments=14, late_payments=6, existing_debt=520000, credit_history_months=30),
         reason="GST returns pending for 3 months and buyer LC not yet confirmed. Resubmit with confirmed LC.",
         docs=["Export turnover FY 2025-26: INR 88,00,000", "GSTR-3B pending: 3 months", "Buyer LC: awaited"]),
    # Brightpath Software Services, Kolkata (IT services startup)
    dict(b="borrower_008", firm="Brightpath Software Services", city="Kolkata, WB", product="WC", target="SUBMITTED",
         purpose="Bridge 60-day payment cycle on a US client SaaS implementation contract (salaries and cloud costs)",
         amount=350000, tenure=12, income=280000,
         history=dict(on_time_payments=10, late_payments=0, existing_debt=0, credit_history_months=18),
         docs=["Contract value: USD 38,000 over 9 months", "Team size: 14", "Monthly cloud spend: INR 1,10,000"]),
    # ---- more lifecycle variety: sanction letters, a dispute, a resubmission and repeat business
    dict(b="borrower_002", firm="Shah Textiles & Exports", city="Surat, GJ", product="WC", target="APPROVED",
         purpose="Reactive dyes and polyester yarn stock for a 90-day domestic saree order book",
         amount=500000, tenure=12, income=900000,
         history=dict(on_time_payments=48, late_payments=0, existing_debt=600000, credit_history_months=96),
         reason="Sanctioned within limit: 8-year relationship, nil DPD, stock statement monthly.",
         docs=["Domestic order book: INR 62,00,000 (Mumbai and Kolkata wholesalers)", "Stock turnover: 6.1x per year"]),
    dict(b="borrower_006", firm="CareFirst Diagnostics", city="Indore, MP", product="WC", target="DISPUTED",
         purpose="Reagent and consumables stock for new corporate health-check contracts",
         amount=400000, tenure=12, income=720000,
         history=dict(on_time_payments=46, late_payments=0, existing_debt=300000, credit_history_months=84),
         reason="Contracts with three Indore employers (synthetic); consumables move in under 30 days.",
         dispute=("interest_rate", "Sanction letter shows 13.50% but the term sheet we agreed on said 12.75%. Please correct before we accept."),
         docs=["Corporate contracts: 3 employers, 2,100 employees", "Reagent spend: INR 1,85,000 per month"]),
    dict(b="borrower_007", firm="Malabar Spice Exports", city="Kochi, KL", product="PCFC", target="UNDER_REVIEW",
         purpose="Resubmitted: pre-shipment credit for cardamom consignment, now LC-confirmed (Rotterdam importer)",
         amount=650000, tenure=6, income=260000,
         history=dict(on_time_payments=17, late_payments=6, existing_debt=520000, credit_history_months=33),
         docs=["GSTR-3B: filed and current (all 12 months)", "Buyer LC: confirmed, EUR 7,600 (synthetic)",
               "Spices Board registration: active (synthetic)"]),
    dict(b="borrower_004", firm="Annapurna Millet Foods LLP", city="Coimbatore, TN", product="INV", target="CLOSED",
         purpose="Discounting quick-commerce platform invoices (30-day settlement cycle)",
         amount=250000, tenure=2, income=310000, repay=250000,
         history=dict(on_time_payments=20, late_payments=1, existing_debt=150000, credit_history_months=36),
         reason="Platform settlement reports reconcile with invoices; repaid on settlement.",
         docs=["Invoices: 11 platform invoices, total INR 2,71,000", "Average settlement: 27 days"]),
    dict(b="borrower_005", firm="Gill Agro Implements", city="Ludhiana, PB", product="EQ", target="ACTIVE",
         purpose="CNC plasma cutter and robotic welding cell for rotavator blade line",
         amount=1100000, tenure=48, income=380000, repay=32000,
         history=dict(on_time_payments=52, late_payments=3, existing_debt=250000, credit_history_months=96),
         reason="Cuts outsourced fabrication cost by ~18%; machine hypothecated; seasonal EMI holiday not needed.",
         docs=["Outsourced fabrication spend FY 2025-26: INR 23,00,000", "Quotation: INR 12,40,000 (incl. GST)"]),
    dict(b="borrower_008", firm="Brightpath Software Services", city="Kolkata, WB", product="MICRO", target="ACTIVE",
         purpose="Laptops and UPS for four new developer hires",
         amount=140000, tenure=18, income=280000, repay=8600,
         history=dict(on_time_payments=10, late_payments=0, existing_debt=0, credit_history_months=18),
         reason="Small ticket within platform default limit; founders' personal guarantee.",
         docs=["Hiring letters: 4 (synthetic)", "Vendor quote: INR 1,52,000"]),
]


def seed_all() -> None:
    print(f"Seeding {BASE_URL}")
    have = {p["name"]: p for p in api("admin/loan-products", ADMIN)}
    pid: dict[str, str] = {}
    for p in PRODUCTS:
        body = {k: v for k, v in p.items() if k != "key"}
        if p["name"] in have:
            pid[p["key"]] = have[p["name"]]["product_id"]
            if have[p["name"]].get("base_rate_bps") is None:
                api(f"admin/loan-products/{pid[p['key']]}", ADMIN, {"base_rate_bps": p["base_rate_bps"]}, "PATCH")
            print(f"  product exists   {p['name']}")
        else:
            pid[p["key"]] = api("admin/loan-products", ADMIN, body)["product_id"]
            print(f"  product created  {p['name']}  {p['interest_rate_bps'] / 100:.2f}% (base {p['base_rate_bps'] / 100:.2f}%)")

    for bid, amount, tok, reason in LIMITS:
        cur = api(f"credit-limits/{bid}", ADMIN)
        if cur["is_default"] or float(cur["limit_amount"]) != amount:
            api(f"credit-limits/{bid}", tok, {"limit_amount": str(amount), "reason": reason}, "PUT")
        print(f"  limit            {bid}  INR {amount:,}")

    existing = {(l["borrower_id"], l["purpose"]) for l in api("loans", ADMIN)}
    out = []
    for i, s in enumerate(SCENARIOS, 1):
        b_tok = BORROWER_TOKENS[s["b"]]
        if (s["b"], s["purpose"]) in existing:
            out.append(("skip", s["target"], s["firm"], "already seeded"))
            continue
        hist = dict(s["history"])
        hist.setdefault("essential_monthly_expenditure", round(s["income"] * 0.35))
        hist.setdefault("existing_monthly_emi", round(hist.get("existing_debt", 0) * 0.03))
        hist.setdefault("emergency_savings", round(s["income"] * 2.5))
        body = {"purpose": s["purpose"], "requested_amount": s["amount"], "monthly_income": s["income"],
                "tenure_months": s["tenure"], "repayment_history": hist, "product_id": pid[s["product"]]}
        if s["target"] == "OVER_LIMIT":
            try:
                api("loans", b_tok, body)
                out.append(("WARN", s["target"], s["firm"], "expected the borrowing limit to refuse this"))
            except ApiError as e:
                out.append(("refused", "OVER_LIMIT", s["firm"], e.detail[:110]))
            continue

        loan_id = api("loans", b_tok, body)["loan_id"]
        if s.get("docs"):
            upload_pdf(loan_id, b_tok, f"{s['b']}_financial_summary_{i}.pdf", statement_pdf(s["firm"], s["city"], s["docs"]))
        if s["target"] == "SUBMITTED":
            out.append((loan_id, "SUBMITTED", s["firm"], s["purpose"]))
            continue

        api(f"loans/{loan_id}/risk-assessment", b_tok, {})
        if s["target"] == "UNDER_REVIEW":
            out.append((loan_id, "UNDER_REVIEW", s["firm"], s["purpose"]))
            continue
        if s["target"] == "NEGOTIATION":
            product = next(p for p in PRODUCTS if p["key"] == s["product"])
            try:
                api(f"loans/{loan_id}/negotiations", b_tok, {"proposed_rate_bps": product["base_rate_bps"] - 75,
                                                            "message": "Could you do 10.25%? Our margins are thin this quarter."})
                out.append(("WARN", "NEGOTIATION", s["firm"], "expected the base rate to refuse a sub-floor counter-offer"))
            except ApiError as e:
                out.append(("refused", "BELOW_BASE", s["firm"], e.detail[:110]))
            neg = api(f"loans/{loan_id}/negotiations", b_tok, {
                "proposed_rate_bps": product["base_rate_bps"] + 25, "proposed_tenure_months": 15,
                "message": "Requesting 11.25% over 15 months; we have 8 years of on-time GST payments."})
            api(f"loans/{loan_id}/negotiations/respond", MAKER, {"negotiation_id": neg["negotiation_id"], "action": "COUNTER",
                                                                 "message": "We can meet you partway."})
            api(f"loans/{loan_id}/negotiations", MAKER, {"proposed_rate_bps": 1225, "proposed_tenure_months": 12,
                                                         "message": "12.25% over 12 months, with a stock statement every month."})
            out.append((loan_id, "NEGOTIATION", s["firm"], "borrower 11.25% / lender 12.25%, base 11.00%"))
            continue

        decision = "REJECTED" if s["target"] == "REJECTED" else "APPROVED"
        api(f"loans/{loan_id}/decision", MAKER, {"decision": decision, "reason": s["reason"]})
        if decision == "REJECTED":
            out.append((loan_id, "REJECTED", s["firm"], s["reason"][:80]))
            continue

        if s["target"] == "APPROVED":
            out.append((loan_id, "APPROVED", s["firm"], "sanctioned, awaiting borrower acceptance"))
            continue
        if s["target"] == "DISPUTED":
            field, why = s["dispute"]
            api(f"loans/{loan_id}/disputes", b_tok, {"disputed_field": field, "reason": why})
            out.append((loan_id, "DISPUTED", s["firm"], f"borrower disputes {field}"))
            continue
        api(f"loans/{loan_id}/accept", b_tok, {})
        prop = api(f"loans/{loan_id}/authorization/propose", MAKER, {
            "action_type": "DISBURSEMENT", "payload": {"amount": s["amount"]}, "reason": "Maker: sanction within limit and policy"})
        api(f"loans/{loan_id}/authorization/review", CHECKER, {
            "proposal_id": prop["proposal_id"], "decision": "APPROVED", "reason": "Checker: documents and limit verified"})
        api(f"loans/{loan_id}/fund", MAKER, {})
        if s["target"] == "FUNDED":
            out.append((loan_id, "FUNDED", s["firm"], "escrow funded, awaiting disbursement"))
            continue
        api(f"loans/{loan_id}/disburse", MAKER, {"idempotency_key": f"seed-disb-{loan_id}"})
        if s.get("repay"):
            api(f"loans/{loan_id}/repayments", b_tok, {"amount": s["repay"]})
        out.append((loan_id, s["target"], s["firm"], s["purpose"][:70]))

    print()
    print("  The 8 borrowers above all sign in with the shared demo password (DEMO_ACCOUNT_PASSWORD).")
    for row in out:
        print(f"  {row[0]:<16} {row[1]:<12} {row[2]:<32} {row[3]}")


if __name__ == "__main__":
    seed_all()
