# TrustLend AI — Agent Handoff

> **Purpose**: Start any new agent session from here without reading the full PDFs or prior chat history.

## 1. Current State
- **Repo**: `https://github.com/supriya-07G/TrustLend-AI`
- **Active Branch**: `main` (P1 works here; P2 works in `feature/p2-genai-documents`; P3 works in `feature/p3-ui-blockchain-trust`)
- **Completed**:
  - Initialized git repository on `main` with `origin` remote.
  - Created full monorepo folder structure (`frontend/`, `backend/*`, `ml/`, `models/`, `genai/`, `sample_documents/`, `blockchain/`, `deployment/`, `docs/*`, `tests/`).
  - Added `.gitignore`, `.env.example`, `README.md`, and `HANDOFF.md`.

## 2. Ownership Boundaries (Do Not Cross Without Coordination)
- **P1 (You / `main`)**: `backend/api/`, `backend/core/`, `backend/db/`, `backend/auth/`, `backend/services/`, `backend/ml/`, `ml/`, `models/`, `deployment/`, `docs/ml-report/`
- **P2 (`feature/p2-genai-documents`)**: `backend/document_ai/`, `backend/ocr/`, `genai/`, `sample_documents/`, `docs/document-ai/`
- **P3 (`feature/p3-ui-blockchain-trust`)**: `frontend/`, `blockchain/`, `backend/chain/`, `backend/storage/`, `backend/identity_proof/`, `docs/ui/`, `docs/contract-tests/`

## 3. Frozen Shared Interfaces
1. **LoanApplication**: `loan_id`, `borrower_id`, `requested_amount`, `tenure_months`, `monthly_income`, `repayment_history`, `document_ids`, `document_cids`, `status` (`SUBMITTED | UNDER_REVIEW | APPROVED | REJECTED | ACTIVE | CLOSED | DISPUTED`), `created_at`
2. **P1 ML Prediction**: `loan_id`, `risk_category` (`LOW | MEDIUM | HIGH`), `risk_score`, `model_name`, `model_version`, `top_factors` (`[{feature, importance_or_contribution, direction}]`), `explanation`, `disclaimer`
3. **P2 Document Intelligence**: `document_id`, `loan_id`, `document_type`, `extracted_fields`, `evidence` (`[{field, page, quote}]`), `confidence`, `missing_fields`, `validation_status` (`VALID | MISMATCH | INCOMPLETE | REVIEW_REQUIRED`), `discrepancies`, `summary`
4. **P3 Storage & Chain**:
   - `DocumentReference`: `{loan_id, document_id, document_type, cid, content_hash, filename, uploaded_by, uploaded_at}`
   - `ChainActionResult`: `{success, action, loan_id, transaction_hash, contract_address, block_number, error_code, message}`
   - `AuditEvent`: `{event_id, loan_id, event_type, actor_id, timestamp, payload_hash, previous_event_hash, event_hash, chain_tx_hash}`
5. **Core API Routes (P1)**:
   - `POST /loans`, `GET /loans/{id}`
   - `POST /loans/{id}/risk-assessment`
   - `POST /loans/{id}/documents/analyze`, `POST /loans/{id}/documents/upload`, `GET /documents/{id}`
   - `POST /loans/{id}/decision`, `POST /loans/{id}/disburse`, `POST /loans/{id}/repayments`
   - `GET /loans/{id}/events`, `GET /loans/{id}/verify`

## 4. Next Steps for P1 (Next Session)
1. **Backend Foundation**: Create `backend/main.py` (FastAPI app + health check + CORS), `backend/core/config.py`, `backend/core/schemas.py` (frozen Pydantic schemas), and `backend/db/` (PostgreSQL/Supabase models).
2. **Auth Middleware**: Implement role-based access (`borrower`, `lender`, `auditor`, `admin`) in `backend/auth/`.
3. **ML Pipeline (`ml/`)**: Train Logistic Regression / Random Forest on synthetic or Home Credit / Give Me Some Credit data; export `models/model.joblib` + `models/features.json` + `docs/ml-report/metrics.json`; wire `backend/ml/` inference + SHAP/feature-importance explanation.
4. **Deployment**: Add `deployment/Dockerfile` and `deployment/docker-compose.yml`.
