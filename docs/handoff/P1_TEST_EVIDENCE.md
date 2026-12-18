# P1 Test Evidence

## Run 4 (Post-P3 Merge & Full Integration)
- **Date**: 2026-12-18

### 1. Automated Pytest Suite (`python -m pytest -v`)
- **Passed**: 9 / 9 (`0 failed`, `0 skipped`)
  1. `test_health_and_real_models_readiness`
  2. `test_real_v2_borrower_and_lender_inference`
  3. `test_missing_model_and_checksum_mismatch_safety`
  4. `test_jwt_verification_and_rbac_abac`
  5. `test_maker_checker_negotiation_dispute_and_credit_share`
  6. `test_full_happy_path_with_real_ml_and_trust_passport`
  7. `test_outbox_durable_queue_idempotency_dlq_and_worker_cycle`
  8. `test_p3_ed25519_identity_helia_ipfs_and_ui_routes` (Real P3 Ed25519 + Real P3 Helia UnixFS IPFS + UI routes)
  9. `test_failed_blockchain_and_insufficient_escrow_safety` (Insufficient escrow 409, reverted tx 409, unreachable chain 503 TECHNICAL_HOLD)

### 2. Smart Contract & Hardhat E2E Evidence
- **`blockchain/deploy.cjs --test`** against Hardhat (`chainId=31337`): **PASS** (`rejection, document locking, references lifecycle, early release, unauthorized approval, duplicate release, excess payment, closure`).
- **Full FastAPI -> Hardhat E2E (`CHAIN_ENABLED=true`)**: **PASS** (`Lending.sol` deployed at `0x5FbDB2315678afecb367f032d93F642f64180aa3`, `DISBURSE_TX=0x9da70580c327d74b3e8643cbe4b88efd08ee22f957d27f7d53af16d9838df580`, `REPAY_TX=0x09f7101beec6765affd6d155487fee0227ae83d44bfd2240cb45b30ec49eb4d1`, `reconcile_tx=CONFIRMED`, `TrustPassport status=CLOSED`).

### 3. Frontend Production Build
- **`frontend/` `npm run build` (`tsc --noEmit && vite build`)**: **PASS** (`dist/index.html`, `dist/assets/*.js`).

### 4. Live Supabase Postgres + Worker Smoke Test
- **`nmeftytqapmavtsxebkk` (`ap-south-1`)**: `GET /ready` `200 OK` (`database=READY`), `POST /loans` `201`, `POST /loans/{id}/risk-assessment` `200` (`RISK_SCORE=1.7371`), `process_single_cycle` `WORKER_PROCESSED=3`.
