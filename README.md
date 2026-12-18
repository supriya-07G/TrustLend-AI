# TrustLend AI

**AI-Powered Blockchain-Based Smart Lending and Financial Trust Platform**  
*FinChain Forge 2K26 — Official Prototype Submission*

---

## 1. Architecture Overview

```
React / Vite / TypeScript UI (frontend/)
        │  REST + Bearer Token (Ed25519 / Supabase ES256 & HS256 JWT)
        ▼
FastAPI Backend (backend/main.py) ──► PostgreSQL Outbox + SKIP LOCKED Queues ──► Python Worker (backend/worker.py)
   ├── Dual ML V2 Inference (models/borrower/, models/lender/ — XGBoost + SHA-256 manifest)
   ├── Supabase PostgreSQL + RLS (supabase/migrations/001..004)
   ├── P3 Smart Contract Adapter (blockchain/Lending.sol on Hardhat EVM chainId 31337)
   ├── P3 Decentralized Storage (backend/storage/ipfs.py via @helia/unixfs)
   └── P2 Document Intelligence Adapter (backend/integrations/adapters.py)
```

Editable & rendered architecture diagrams:
- [docs/architecture/TrustLend.png](docs/architecture/TrustLend.png)
- [docs/architecture/TrustLend.drawio](docs/architecture/TrustLend.drawio)

---

## 2. Technologies Used

- **Frontend (P3)**: React 19, Vite 7, TypeScript, CSS, Lucide Icons (`frontend/`)
- **Backend & Database (P1)**: Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.0, `psycopg[binary]`, Supabase PostgreSQL + Auth + Row Level Security (`supabase/migrations/`)
- **Event-Driven Reliability (P1)**: PostgreSQL Transactional Outbox + `FOR UPDATE SKIP LOCKED` persistent job queues + idempotent deduplication + DLQ replay (`backend/events/bus.py`, `backend/worker.py`)
- **AI / Machine Learning**: Frozen V2 native XGBoost models (`portable_model.json` + `native_model.ubj`) with SHA-256 checksum verification (`models/borrower/`, `models/lender/`)
- **Blockchain & Smart Contracts (P3)**: Solidity `^0.8.28` (`blockchain/Lending.sol`), Hardhat (`chainId 31337`), `ethers` v6, `web3.py` v8
- **Decentralized Document Storage (P3)**: `@helia/unixfs` (`blockstore-fs`, `multiformats`) via `backend/storage/ipfs.py`
- **Digital Identity (P3 + P1)**: Ed25519 signed demo credentials (`backend/identity_proof/demo.py`) + Supabase ES256 JWKS / HS256 JWT (`backend/auth/dependencies.py`)

---

## 3. Setup & Run Instructions

### Prerequisites
- Python 3.12+
- Node.js 22+ & npm

### Step 1 — Environment & Python Dependencies
```bash
cp .env.example .env
pip install -r requirements.txt
```
Fill in `DATABASE_URL` and Supabase keys in `.env` (already pre-configured in local `.env` for project `nmeftytqapmavtsxebkk`).

### Step 2 — Start Local Blockchain (Hardhat EVM, chainId 31337)
```bash
cd blockchain
npm ci
npm run node        # terminal 1: starts http://127.0.0.1:8545
npm run deploy      # terminal 2: deploys Lending.sol -> deployment.local.json
```

### Step 3 — Install Helia UnixFS Storage
```bash
cd backend/storage
npm ci
```

### Step 4 — Start FastAPI Backend & Worker
```bash
# Terminal 3 (set CHAIN_ENABLED=true in .env if running Hardhat)
uvicorn backend.main:app --host 0.0.0.0 --port 8000

# Terminal 4
python -m backend.worker
```

### Step 5 — Start Frontend UI
```bash
cd frontend
npm ci
# Demo simulation mode (no backend): npm run dev
# Connected mode:
VITE_API_URL=http://127.0.0.1:8000 npm run dev
```

---

## 4. Test Credentials (Synthetic Demo Only)

### UI Demo Workspace Roles
Select any role directly from the UI role switcher (`POST /demo/session/{role}` issues an Ed25519 signed credential):
- `borrower` — submit applications, upload synthetic PDFs, run ML risk, accept terms, make simulated repayments
- `lender` — review applications, record approval/rejection with reason, fund escrow, disburse
- `admin` — manage loan products (`/admin/loan-products`), demo users (`/admin/users`), model registry, and failed job DLQ replay
- `auditor` — inspect event timeline, Trust Passport (`/loans/{id}/trust-passport`), and verify/tamper-check audit history

### API Bearer Tokens (`ALLOW_DEMO_AUTH=true`)
- `Authorization: Bearer demo-borrower-token` (`borrower_001`)
- `Authorization: Bearer demo-borrower-2-token` (`borrower_002` — cross-user isolation tests)
- `Authorization: Bearer demo-lender-token` (`lender_maker_001`, `bank_issuing`, `maker`)
- `Authorization: Bearer demo-checker-token` (`lender_checker_001`, `bank_issuing`, `checker`)
- `Authorization: Bearer demo-auditor-token` (`auditor_001`)
- `Authorization: Bearer demo-admin-token` (`admin_001`)

---

## 5. AI / ML Model Description & Sample Input / Output

TrustLend AI runs two frozen **V2 XGBoost** models loaded via `portable_model.json` + `native_model.ubj` with SHA-256 checksum verification (`models/manifest.json`):
1. **Borrower Credit Risk Model (`models/borrower/`)**
   - Trained on Home Credit Default Risk (`test_rows = 61,503`, `roc_auc = 0.7092`, `average_precision = 0.1950`, `brier = 0.0702`, calibrated).
   - **Sample Input** (`models/borrower/sample_input.json`):
     `AMT_INCOME_TOTAL: 180000`, `AMT_CREDIT: 350000`, `AMT_ANNUITY: 25000`, `AMT_GOODS_PRICE: 320000`, `DAYS_EMPLOYED: -900`
   - **Sample Output** (`models/borrower/sample_output.json` & `/ml/borrower/predict`):
     `risk_category: "MEDIUM"`, `risk_score: 0.0861` (`8.6067 / 100`), `model_name: "XGBoost"`, `model_version: "2.0"`, `top_factors: [DAYS_EMPLOYED, credit_income, annuity_income, credit_goods, AMT_CREDIT]`.
2. **Lender Institutional Risk Model (`models/lender/`) — Advisory Only**
   - Trained on FDIC financial & failure data (`test_rows = 81,486`, `roc_auc = 0.6936`, `average_precision = 0.0342`, calibrated).
   - **Sample Input** (`models/lender/sample_input.json`):
     `ASSET: 500000`, `LIAB: 450000`, `DEP: 400000`, `EQTOT: 50000`, `NETINC: 5000`, `ROA: 1.0`, `ROE: 10.0`, `NIMY: 3.0`
   - **Sample Output** (`models/lender/sample_output.json` & `/ml/lender/predict`):
     `risk_category: "LOW"`, `risk_score: 0.000043`, `explanation: "Advisory only — Baseline replacement sensitivity; not causal or SHAP."`.

---

## 6. Verification & Test Evidence

- **Backend & Integration Suite (`python -m pytest -v`)**: **9 / 9 passing** (`tests/test_backend_flow.py`), covering readiness, real V2 borrower/lender ML inference, missing/tampered checksum safety, ES256/HS256 JWT & Ed25519 signature verification, cross-user/institution isolation (`403`), maker-checker enforcement (`403` self-approval), Helia UnixFS upload & byte-exact PDF download, insufficient escrow & reverted tx handling (`409` / `503`), audit tamper detection, and outbox/queue DLQ replay.
- **Smart Contract Tests (`blockchain/deploy.cjs --test`)**: Verified on Hardhat `chainId 31337` (`docs/contract-tests/run.txt`) — covers valid lifecycle, early disbursement rejection, wrong-role rejection, duplicate disbursement rejection, excess repayment rejection, and closure.
- **Live Hardhat + FastAPI End-to-End Run**: Verified full flow against `Lending.sol` (`0x5FbDB2315678afecb367f032d93F642f64180aa3`) including `reconcile_tx = CONFIRMED` and `TrustPassport status = CLOSED`.
- **Live Supabase Postgres**: Verified on project `nmeftytqapmavtsxebkk` (`ap-south-1`), 4 migrations applied, RLS enabled on all tables, **0 security lints**.

---

## 7. Known Limitations

- **Hackathon Prototype Only**: Uses synthetic financial profiles and test tokens; never connect real Aadhaar/PAN, bank accounts, or real funds.
- **ML Scope**: Models are trained on Home Credit and FDIC datasets (not India-validated or CIBIL/FICO scores); lender model is strictly advisory due to low failure prevalence.
- **P2 GenAI Document Intelligence**: Merged (`backend/document_ai/`, `backend/ocr/`, `document_schemas/`). Runs real grounded PyMuPDF/OCR extraction & discrepancy detection locally (`REVIEW_REQUIRED`/`MISMATCH`/`INCOMPLETE`); set `GROK_API_KEY` in `.env` to enable live xAI Grok extraction.
- **Local Chain & Storage**: Blockchain (`Hardhat chainId 31337`) and IPFS (`@helia/unixfs` local blockstore) are local test environments, not public mainnet or multi-validator consensus.
- **Hosting**: Railway configs (`railway.toml`, `Procfile`) and Docker (`deployment/`) are ready; public Railway deployment awaits Railway CLI/token login.
