# P1 Test Evidence

## Run 6 (Post-P2 PR #3 Merge — Full P1 + P2 + P3 + Frozen V2 ML)
- **Date**: 2026-12-18

### 1. Automated Pytest Suite (`python -m pytest -v`)
- **Passed**: 26 / 26 (`0 failed`, `0 skipped`)
  - 9 tests in `tests/test_backend_flow.py` (readiness, Borrower/Lender V2 ML, missing/tampered safety, ES256/HS256 JWT + RBAC/ABAC, maker-checker & credit shares, full happy path with real V2 ML + real P2 extraction + Trust Passport + Admin loan products + tamper detection, outbox/queues/DLQ/worker, real P3 Ed25519 + Helia IPFS + P2 + UI routes, reverted tx & insufficient escrow).
  - 17 tests in `tests/test_document_ai.py` (P2 extraction, mismatch detection, missing-field non-fabrication, Grok HTTP client & grounded evidence validation, OCR page numbers, unsupported file rejection).

## Run 7 (V3 Dual ML Integration + Auth/2FA + Full Pipeline Regression)
- **Date**: 2026-12-19 (2026-12-18 UTC)
- **Frontend Build (`cd frontend && npm run build`)**: **PASS** (`✓ 2265 modules transformed`, `0` errors).
- **Automated Pytest Suite (`python -m pytest tests/ backend/ml/tests/ -v`)**: **60 passed, 0 failed** in `102.84s`:
  - `tests/test_auth.py` (26/26 PASSED)
  - `tests/test_backend_flow.py` (9/9 PASSED — V3 defaults, V2 rollback, JWT/RBAC, Maker-Checker, Full Happy Path w/ V3 ML + P2 Document AI + Hardhat + Trust Passport, Outbox/Worker, Ed25519 + Helia IPFS, Reverted Tx)
  - `tests/test_document_ai.py` (17/17 PASSED)
  - `backend/ml/tests/test_v3_models.py` (8/8 PASSED — Registry SHA-256 verification, Borrower V3 3/3 reference parity `< 1.21e-10`, Lender V3 3/3 reference parity `0.00e+00`, threshold classification & INR engineering, NaN/Inf/ratio/accounting rejection, checksum tampering degradation, DB V3 persistence + V2 preservation, V2 controlled rollback).
