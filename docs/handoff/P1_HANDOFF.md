# P1 Operational Handoff

- **Current Branch**: `feature/p1-backend-ml-deployment` (branched from `develop`)
- **Current Implementation Milestone**: Phases 1–13 Complete (all actionable P1 work before ML artifacts, Supabase creds, Railway token, and P2/P3 merges)
- **Completed Work**:
  - Missing-model-safe dual ML registry (`backend/ml/registry.py`, `backend/ml/predictor.py`, `models/manifest.json`)
  - Full SQLAlchemy ORM with `Numeric(18, 2)` monetary fields (`backend/db/models.py`) + versioned Supabase SQL migrations & RLS (`supabase/migrations/001_initial_schema.sql`, `002_rls_policies.sql`)
  - Supabase HS256 JWT verification + RBAC/ABAC/institution-scoped access (`backend/auth/dependencies.py`)
  - Workflow state machine (`backend/workflows/state_machine.py`), maker-checker, offers, escrow, repayments, negotiations, disputes, advisories, credit-share authorization (`backend/services/lending.py`, `backend/api/loans.py`)
  - PostgreSQL-backed SNS/SQS-inspired outbox, pub/sub routing, `SKIP LOCKED` durable queues, retry/DLQ, and standalone worker (`backend/events/bus.py`, `backend/worker.py`)
  - P2/P3 integration adapters (`backend/integrations/adapters.py`) + `docs/api-contracts/P2_P3_INTEGRATION_GUIDE.md`
  - Railway (`railway.toml`, `Procfile`) + non-root Docker (`deployment/Dockerfile`, `deployment/docker-compose.yml`)
- **Latest Test Results**: `python -m pytest -v` -> **6 passed, 0 failed** (local SQLite + DI test-only adapters for happy path)
- **Outstanding Dependencies**:
  1. Teammate ML `.pkl` artifacts (`borrower_risk_model.pkl`, `lender_risk_model.pkl`)
  2. Supabase `DATABASE_URL` / `SUPABASE_URL` / `SUPABASE_JWT_SECRET`
  3. Railway token for live deploy
  4. P2 & P3 live service merges
- **Exact Next Action**: When ML `.pkl` files arrive, follow `models/README.md` (place `.pkl` files, update `models/manifest.json` SHA-256 + `input_schema.features`, verify `GET /ml/health` -> `READY`). When Supabase credentials are in `.env`, run `python -m backend.db.migrate` to apply `supabase/migrations/`. When `RAILWAY_TOKEN` is available, deploy web + worker.
