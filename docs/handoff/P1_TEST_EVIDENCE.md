# P1 Test Evidence

## Run 5 (Official Compliance Audit)
- **Date**: 2026-12-18

### 1. Automated Pytest Suite (`python -m pytest -v`)
- **Passed**: 9 / 9 (`0 failed`, `0 skipped`) — includes Admin `/admin/loan-products` + sequential UI-style repayments without explicit `idempotency_key` + `purpose` + `repayment_history`.

### 2. Full Compliance E2E (`Hardhat + Helia + Ed25519 + V2 ML + Admin`)
- **Passed**: `COMPLIANCE_E2E_PASS=True`, `LOAN=loan_3603740452`, `CID=bafkreighfnpogrigtdput3ffe6d2uebduap24gnbx4ggyhisz6kywj7eeq`, `EVENTS=11` (Admin loan product creation -> Borrower Ed25519 -> Apply -> Helia PDF upload & exact byte download -> Borrower V2 + Lender V2 ML -> Lender approval with reason -> Borrower accept -> Maker-Checker -> Fund -> Disburse -> 2 sequential repayments -> Audit verify + `?tamper=1` -> Trust Passport `CLOSED`).

### 3. Live Supabase Postgres & RLS
- **Project**: `nmeftytqapmavtsxebkk` (`ap-south-1`), 4 migrations (`001`..`004`), `get_advisors(security)` = **0 lints**.

### 4. Smart Contract & Frontend Build
- **`blockchain/deploy.cjs --test`**: **PASS** (`chainId=31337`).
- **`frontend/` `npm run build`**: **PASS** (`tsc --noEmit && vite build`).
