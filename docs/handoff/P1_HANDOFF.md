# P1 Operational Handoff

- **Current Branches Aligned**: `main`, `develop`, `feature/p1-backend-ml-deployment` (head `d1e7330` prior to this doc commit)
- **Current Milestone**: Live Railway production deployed & verified (`1a5c2ce3-db82-4a94-85fe-d0654c490b5f`, `SUCCESS`) uniting V3 Dual ML models, PR #4 self-registration/credit limits/transfer approval OTP/negotiation floor (`ffc211a`), Groq Document AI (`openai/gpt-oss-120b`), Resend 2FA/OTP, Hardhat local chain inside container, and live Supabase PostgreSQL (`nmeftytqapmavtsxebkk`, `ap-south-1`).
- **Active ML Versions**: `BORROWER_MODEL_VERSION=V3` (`XGBoost`, `SIHCR-V1`, 20 features), `LENDER_MODEL_VERSION=V3` (`Logistic Regression`, `SIFIR-V1`, 19 features, advisory-only).
- **Latest Verified Checks**:
  - `cd frontend && npm run build`: `tsc --noEmit && vite build` **PASS** (`0` errors, 2273 modules).
  - `python -m pytest tests/ backend/ml/tests/ -q`: **88 passed, 0 failed** in `212.43s`.
  - Live Railway `https://trustlend-ai-production.up.railway.app`:
    - `GET /` `200`, `GET /health` `200`, `GET /ready` `200` (`ready: true`, `database: READY`, `ml_status: READY`, both V3 models `READY` with `reference_parity_verified: true`).
    - `POST /api/ml/borrower/predict?loan_id=smoke_v3` `200` (`XGBoost V3`, `0.00017548...`, `LOW`), `POST /api/ml/lender/predict?institution_id=bank_issuing` `200` (`Logistic Regression V3`, `0.00307068...`, `LOW`).
    - `GET /api/ml/artifacts/borrower/roc.png` `200`, `precision_recall.png` `200`, `lender/calibration.png` `200`.
    - `POST /api/document-ai/analyze` (synthetic income PDF) `200` via live Groq `openai/gpt-oss-120b` (`validation_status: VALID`, `confidence: 0.99`).
    - `POST /api/auth/login` (`ananya.rao@borrower.demo`) `200` (`delivery: resend`, redirected via `OTP_DELIVERY_OVERRIDE` to `g******2@gmail.com`).
    - `POST /api/auth/register` live (`422` on empty probe; see Blocker below for arbitrary external recipients).
- **Database Migration Status**: `001`..`007` all applied on live Supabase `nmeftytqapmavtsxebkk`; `get_advisors(security)` shows 0 errors/warnings (only 1 `INFO` lint on `portal_registrations` where RLS intentionally blocks direct client access).
- **Remaining Blockers**:
  1. Resend `EMAIL_FROM=onboarding@resend.dev` is a sandbox sender: Resend rejects emails addressed to real addresses other than the Resend owner email (`g.supriya5492@gmail.com`) unless a verified domain is configured on Resend (`EMAIL_FROM`), or another verified-sender provider (e.g. Brevo) is set.
  2. Supabase currently has the 6 older `borrower_001` loans; run `TRUSTLEND_API_URL=https://trustlend-ai-production.up.railway.app/api python scripts/seed_indian_demo.py` (optionally after cleaning old duplicate demo loans) to populate the 18 Indian MSME scenarios.
- **Next Exact Actions**:
  1. Configure a verified Resend sending domain (`EMAIL_FROM`) or verified single-sender provider if external users need to self-register with arbitrary email addresses.
  2. Reseed `https://trustlend-ai-production.up.railway.app/api` via `scripts/seed_indian_demo.py` if desired for the 18 Indian MSME demo loans.
