# TrustLend AI — P2 & P3 Integration Guide

## 1. Authentication & Headers
- All protected routes require `Authorization: Bearer <token>`.
- In production/Supabase mode: HS256 Supabase JWT verified against `SUPABASE_JWT_SECRET` (`exp`, `aud`).
- In local/test mode (`ALLOW_DEMO_AUTH=true`):
  - `demo-borrower-token` (`borrower_001`)
  - `demo-lender-token` (`lender_maker_001`, `bank_issuing`, `maker`)
  - `demo-checker-token` (`lender_checker_001`, `bank_issuing`, `checker`)
  - `demo-part-lender-token` (`lender_part_001`, `bank_partner_1`)
  - `demo-auditor-token` (`auditor_001`)
  - `demo-admin-token` (`admin_001`)
- Optional `X-Correlation-ID` header is echoed back on every response.

## 2. OpenAPI / Swagger
- Run `uvicorn backend.main:app --port 8000` and open `/docs` or `/openapi.json`.

## 3. P2 Integration (Document Intelligence)
Implement `DocumentIntelligenceAdapter` in `backend/integrations/adapters.py`:
- Method: `analyze(loan_id, document_id, document_type, content_hash) -> DocumentIntelligenceResponse`
- Required fields: `document_id`, `loan_id`, `document_type`, `extracted_fields`, `evidence` (`[{field, page, quote}]`), `confidence`, `missing_fields`, `validation_status` (`VALID | MISMATCH | INCOMPLETE | REVIEW_REQUIRED`), `discrepancies`, `summary`.
- Wire via FastAPI dependency override on `backend.api.loans.get_p2_adapter`.

## 4. P3 Integration (IPFS, Blockchain/Escrow, Identity)
1. **IPFS Storage** (`StorageAdapter`):
   - `upload(...) -> DocumentReference` (`loan_id, document_id, document_type, cid, content_hash, filename, uploaded_by, uploaded_at`)
   - `verify_hash(cid, expected_hash) -> bool`
   - Wire via `backend.api.loans.get_p3_storage_adapter`.
2. **Blockchain / Escrow** (`BlockchainAdapter`):
   - `fund_escrow(loan_id, amount, idempotency_key) -> ChainActionResult`
   - `disburse(loan_id, amount, idempotency_key) -> ChainActionResult`
   - `record_repayment(loan_id, amount, idempotency_key) -> ChainActionResult`
   - Wire via `backend.api.loans.get_p3_blockchain_adapter`.

## 5. Trust Passport & Dual ML Endpoints
- `GET /loans/{id}/trust-passport`: Aggregated evidence endpoint returning workflow status, genuine borrower risk, advisory lender risk, stored document CIDs/hashes, maker-checker authorization status, participations, advisories, and hash-linked audit verification.
- `POST /loans/{id}/risk-assessment`: Runs Borrower V2 XGBoost model (`models/borrower/portable_model.json`).
- `POST /loans/{id}/lender-risk-assessment`: Runs Lender V2 XGBoost model (`models/lender/portable_model.json`) as **advisory only**.
- `POST /ml/borrower/predict` & `POST /ml/lender/predict`: Direct schema-validated model endpoints.

## 6. Error Codes
- `401`: Missing, invalid, or expired token.
- `403`: Role, institution, ownership, or maker-checker violation.
- `404`: Resource not found.
- `409`: Invalid workflow transition, missing pre-disbursement gate, or duplicate idempotency key.
- `422`: Validation error (e.g. repayment > balance, participation > 100%).
- `503`: Missing ML model (`NOT_AVAILABLE`) or unconfigured P2/P3 adapter (`TECHNICAL_HOLD`).
