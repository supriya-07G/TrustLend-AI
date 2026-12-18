# P1 Operational Handoff

- **Current Branches Aligned**: `feature/p1-backend-ml-deployment`, `develop`, `main`
- **Current Milestone**: V3 Dual ML Models Integrated & Activated (Borrower V3 XGBoost on `SIHCR-V1`, Lender V3 Logistic Regression on `SIFIR-V1`), V2 Archived for Controlled Rollback, Frontend & Trust Passport & Schema Updated, All 60 Backend/Auth/DocAI/V3 Parity Tests Passing.
- **Active ML Versions**: `BORROWER_MODEL_VERSION=V3` (`XGBoost`, 20 features), `LENDER_MODEL_VERSION=V3` (`Logistic Regression`, 19 features, advisory-only).
- **Latest Verified Checks**:
  - `cd frontend && npm run build`: `tsc --noEmit && vite build` **PASS** (2265 modules, `0` errors).
  - `python -m pytest tests/ backend/ml/tests/ -v`: **60 passed, 0 failed** in `102.84s` (26 auth/2FA + 9 flow/chain/IPFS/worker + 17 P2 doc AI + 8 V3 parity & safety).
  - Reference parity (`sample_predictions.json`): Borrower max diff `1.21e-10`; Lender exact `0.00e+00`.
  - Resend API auth fix (`User-Agent: TrustLend-AI/1.0`): `GET https://api.resend.com/domains` **200 OK**.
- **Database Migration Status**: `001`..`004` applied previously on Supabase; additive `supabase/migrations/005_v3_risk_assessments.sql` created (SQLite auto-upgrades via `ensure_schema_upgrades()`; apply `005` to Supabase when DB connection is active).
- **Remaining Blockers**:
  1. `docker` CLI, `railway` CLI, and `render` CLI are unavailable on this host (`docker build` & hosted live Railway/Render deploy must be triggered in CI/Dashboard).
  2. Live Supabase Postgres (`005_v3_risk_assessments.sql`) & Railway/Render environment secret entry (`EMAIL_API_KEY`, `GROK_API_KEY`, `SUPABASE_*`).
- **Next Exact Actions**:
  1. Deploy updated `main` to Railway (`railway.toml`) and Render (`render.yaml`) and run `/health` + `/ready` smoke checks.
  2. Apply `supabase/migrations/005_v3_risk_assessments.sql` to live Supabase PostgreSQL.
