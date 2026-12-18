# P1 Test Evidence

## Run 3 (Full P1 + Real V2 ML Models + Live Supabase Smoke Test)
- **Date**: 2026-12-18

### 1. Automated Pytest Suite (`python -m pytest -v` against isolated SQLite test DB)
- **Passed**: 7 / 7 (`0 failed`, `0 skipped`)
  1. `test_health_and_real_models_readiness`
  2. `test_real_v2_borrower_and_lender_inference`
  3. `test_missing_model_and_checksum_mismatch_safety`
  4. `test_jwt_verification_and_rbac_abac`
  5. `test_maker_checker_negotiation_dispute_and_credit_share`
  6. `test_full_happy_path_with_real_ml_and_trust_passport` (uses real Borrower V2 + Lender V2 XGBoost models; test-only DI mocks for P2/P3)
  7. `test_outbox_durable_queue_idempotency_dlq_and_worker_cycle`

### 2. Standalone V2 Model Package Verification
- **Borrower V2 (`models/borrower/portable_model.json`)**: `risk_score=0.08606652170419693`, `risk_category=MEDIUM`, `match=True` vs `sample_output.json`.
- **Lender V2 (`models/lender/portable_model.json`)**: `risk_score=4.306174014345743e-05`, `risk_category=LOW`, `match=True` vs `sample_output.json`.

### 3. Live Supabase Postgres + API + Worker Smoke Test
- **Target**: `nmeftytqapmavtsxebkk` (`ap-south-1`, Postgres 17)
- **Verified**: `GET /ready` -> `200 OK` (`database=READY`, both models `READY`); `POST /loans` -> `201 Created`; `POST /loans/{id}/risk-assessment` -> `200 OK` (`RISK_SCORE=1.7371`, `is_genuine=True`); `GET /loans/{id}/trust-passport` -> `200 OK`; `process_single_cycle(db)` -> `WORKER_PROCESSED=3` (`SKIP LOCKED` queues on live Postgres). Smoke rows cleaned up afterward.
