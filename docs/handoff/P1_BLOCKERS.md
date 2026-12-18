# P1 Blockers

## BLK-001: Missing Trained ML Model Artifacts
- **Exact Problem**: `models/borrower/borrower_risk_model.pkl` and `models/lender/lender_risk_model.pkl` are currently being trained by a teammate on Kaggle and are not in the repo.
- **Workaround**: Missing-model-safe loader reports `NOT_AVAILABLE` and persists `WAITING_FOR_MODEL` without fabricating scores; test-only DI mock adapter used in pytest.

## BLK-002: Supabase DB Password / JWT Secret & Railway Token
- **Exact Problem**: Supabase project `trustlend-ai` (`nmeftytqapmavtsxebkk`) is created and all 3 migrations + RLS policies are applied via Supabase MCP, and `SUPABASE_URL`/`SUPABASE_ANON_KEY` are in `.env`. However, `DATABASE_URL` (Postgres password) and `SUPABASE_JWT_SECRET` are not exposed by MCP, and `RAILWAY_TOKEN` is not set.
- **Workaround**: Local SQLite tests pass; live Postgres connection from FastAPI/worker needs `DATABASE_URL` + `SUPABASE_JWT_SECRET` pasted into `.env`.

## BLK-003: P2 & P3 Live Services Not Yet Merged
- **Exact Problem**: P2 (`feature/p2-genai-documents`) and P3 (`feature/p3-ui-blockchain-trust`) services are being developed in parallel branches.
- **Workaround**: Strict integration adapters and test-only DI fixtures in `backend/integrations/`.
