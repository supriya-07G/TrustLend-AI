# AGENTS.md — TrustLend AI Permanent Project Instructions

## 1. Project Objective
**TrustLend AI** (FinChain Forge 2K26): A secure, explainable, auditable digital lending prototype with borrower/lender registration, digital identity verification, RBAC/ABAC/RLS, dual-sided ML risk assessment (borrower + lender), GenAI document intelligence, conditional loan agreements, maker-checker authorization, institutional participation & credit-share authorization, human-in-the-loop negotiation, happy/normal/disrupted paths, blockchain audit verification, IPFS document storage, and PostgreSQL-backed event-driven processing.

## 2. Technology Stack
- **Backend**: Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.0
- **Database & Auth**: Supabase PostgreSQL, Supabase Auth (JWT), Row Level Security (RLS), versioned SQL migrations (`supabase/migrations/`)
- **Event-Driven**: PostgreSQL transactional outbox + `FOR UPDATE SKIP LOCKED` persistent job queues + Python background worker (SNS/SQS-inspired patterns; **NO AWS / NO boto3**)
- **ML Inference**: Versioned dual-model loader (`BORROWER_MODEL_VERSION=V3` -> XGBoost on `SIHCR-V1`; `LENDER_MODEL_VERSION=V3` -> Logistic Regression on `SIFIR-V1` via `backend/ml/artifacts/v3/` with archived V2 rollback in `backend/ml/artifacts/v2/`) — SHA-256 verified, missing-model-safe. See also `docs/v3/`.
- **Deployment**: Railway (web + worker) + Docker / Docker Compose
- **Testing**: Pytest + FastAPI TestClient

## 3. Ownership Boundaries
- **P1 (`feature/p1-backend-ml-deployment`)**: Backend architecture, FastAPI, Supabase DB & migrations, Auth/RBAC/ABAC/RLS, credit-share auth, workflow state machine, maker-checker, negotiation, escrow/repayment orchestration, ML inference loader/registry, outbox/queues/worker, P2/P3 adapters, Railway/Docker, backend tests, `docs/api-contracts/`.
- **P2 (`feature/p2-genai-documents`)**: Grok API, OCR, PDF extraction, GenAI document intelligence, discrepancy analysis, `backend/document_ai/`, `backend/ocr/`, `genai/`, `sample_documents/`.
- **P3 (`feature/p3-ui-blockchain-trust`)**: React/Vite UI (`frontend/`), Solidity smart contracts (`blockchain/`), `backend/chain/`, `backend/storage/` (IPFS), `backend/identity_proof/`.

## 4. Branch Conventions
- `main`: Stable release branch (PRs from `develop` only).
- `develop`: Integration branch (PRs from feature branches only).
- `feature/p1-backend-ml-deployment`: P1 active branch. Never commit directly to `main` or `develop`.

## 5. Security Requirements
- Never commit `.env`, API keys, Supabase service-role keys, or private keys.
- Never use floating-point arithmetic for financial balances (use `Decimal` / integer minor units).
- Never fabricate ML risk scores, transaction hashes, CIDs, or verification results in deployed mode.
- Always enforce RBAC, ABAC, institution membership, and maker-checker separation on backend endpoints.

## 6. Development & Testing Commands
```bash
# Run API locally
uvicorn backend.main:app --reload --port 8000

# Run background worker locally
python -m backend.worker

# Run backend test suite
python -m pytest -v
```

## 7. Handoff File Locations & Context Recovery Procedure
All P1 operational state lives in:
- `docs/handoff/P1_HANDOFF.md`
- `docs/handoff/P1_TASKS.md`
- `docs/handoff/P1_DECISIONS.md`
- `docs/handoff/P1_BLOCKERS.md`
- `docs/handoff/P1_TEST_EVIDENCE.md`
- `docs/handoff/P1_INTEGRATION_STATUS.md`

**On Resumption**:
1. Read `AGENTS.md`.
2. Read `docs/handoff/P1_HANDOFF.md`.
3. Run `git status` and `git branch`.
4. Read only relevant supporting handoff files.
5. Resume the recorded next task without re-scanning the entire repo.
