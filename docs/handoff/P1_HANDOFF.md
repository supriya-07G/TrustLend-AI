# P1 Operational Handoff

- **Current Branch**: `feature/p1-backend-ml-deployment` (branched from `develop`)
- **Current Implementation Milestone**: Supabase project `trustlend-ai` (`nmeftytqapmavtsxebkk`, `ap-south-1`) provisioned and all 3 SQL migrations + RLS policies applied & verified via Supabase MCP (`0` security lints).
- **Completed Work**:
  - Missing-model-safe dual ML registry (`backend/ml/registry.py`, `backend/ml/predictor.py`, `models/manifest.json`)
  - Full SQLAlchemy ORM (`backend/db/models.py`) + 3 applied Supabase SQL migrations (`001_initial_schema.sql`, `002_rls_policies.sql`, `003_indexes_and_rls_polish.sql`) + seeded institutions (`bank_issuing`, `bank_partner_1`)
  - Supabase HS256 JWT verification + RBAC/ABAC/institution-scoped access (`backend/auth/dependencies.py`)
  - Workflow state machine, maker-checker, offers, escrow, repayments, negotiations, disputes, advisories, credit-share authorization (`backend/services/lending.py`, `backend/api/loans.py`)
  - PostgreSQL-backed SNS/SQS-inspired outbox, pub/sub routing, `SKIP LOCKED` durable queues, retry/DLQ, and standalone worker (`backend/events/bus.py`, `backend/worker.py`)
  - P2/P3 integration adapters (`backend/integrations/adapters.py`) + `docs/api-contracts/P2_P3_INTEGRATION_GUIDE.md`
  - Railway (`railway.toml`, `Procfile`) + non-root Docker (`deployment/Dockerfile`, `deployment/docker-compose.yml`)
  - Local `.env` configured with `SUPABASE_URL` and `SUPABASE_ANON_KEY` (gitignored)
- **Latest Test Results**: `python -m pytest -v` -> **6 passed, 0 failed** (local SQLite + DI test-only adapters for happy path)
- **Outstanding Dependencies**:
  1. `DATABASE_URL` Postgres password + `SUPABASE_JWT_SECRET` in `.env` (for direct SQLAlchemy/worker connection to Supabase)
  2. Teammate ML `.pkl` artifacts (`borrower_risk_model.pkl`, `lender_risk_model.pkl`)
  3. Railway token for live deploy
  4. P2 & P3 live service merges
- **Exact Next Action**: Paste `DATABASE_URL` and `SUPABASE_JWT_SECRET` from Supabase Dashboard into `.env` and test `GET /ready` against live Postgres. When ML `.pkl` files arrive, follow `models/README.md`.
