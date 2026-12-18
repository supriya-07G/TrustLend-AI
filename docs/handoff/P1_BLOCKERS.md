# P1 Blockers

## BLK-001: Missing Trained ML Model Artifacts
- **Exact Problem**: `models/borrower/borrower_risk_model.pkl` and `models/lender/lender_risk_model.pkl` are currently being trained by a teammate on Kaggle and are not in the repo.
- **Evidence**: Directory listing shows no `.pkl` files for borrower or lender models.
- **Work Attempted**: Verified workspace; designed missing-model-safe loader and registry.
- **Workaround**: Test-only DI mock adapter for pytest; deployed/runtime mode reports `NOT_AVAILABLE` and persists `WAITING_FOR_MODEL` without fabricating scores.
- **Remaining Independent Tasks**: All backend, DB, auth, workflow, queue, worker, deployment, and test tasks.

## BLK-002: Missing Supabase & Railway Credentials
- **Exact Problem**: `SUPABASE_URL`, `DATABASE_URL`, `SUPABASE_JWT_SECRET`, and `RAILWAY_TOKEN` are not set in the local environment.
- **Evidence**: Environment check returned `False` for all three.
- **Work Attempted**: Checked environment variables and workspace root for `.env`.
- **Workaround**: Use SQLite/PostgreSQL-compatible SQLAlchemy for local automated tests, generate versioned Supabase SQL migrations + RLS policies for immediate application once credentials are supplied, and prepare complete Railway/Docker configs.
- **Remaining Independent Tasks**: Full local implementation and pytest verification.

## BLK-003: P2 & P3 Live Services Not Yet Merged
- **Exact Problem**: P2 (`feature/p2-genai-documents`) and P3 (`feature/p3-ui-blockchain-trust`) services are being developed in parallel branches.
- **Workaround**: Implement strict integration adapters with schema validation and test-only fixtures in `backend/integrations/`.
