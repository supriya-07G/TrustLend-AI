# P1 Task Checklist

| ID | Description | Priority | Status | Dependencies | Relevant Files | Acceptance Criteria |
|---|---|---|---|---|---|---|
| T-01 | Repo audit, branch setup, persistent handoff docs | P0 | TESTED | None | `AGENTS.md`, `docs/handoff/*` | Branch active, all 7 handoff files current |
| T-02 | Dual V2 ML integration (Borrower + Lender native XGBoost + checksums + missing-safe) | P0 | TESTED | T-01 | `backend/ml/*`, `models/manifest.json` | `/ml/health` `READY`; matches `sample_output.json`; missing/tamper tests pass |
| T-03 | Live Supabase Postgres + 3 SQL migrations + RLS + `migrate.py` | P0 | TESTED | T-01 | `backend/db/*`, `supabase/migrations/*` | Applied to `nmeftytqapmavtsxebkk`, 0 security lints, live `/ready` & CRUD pass |
| T-04 | Supabase JWT Auth (ES256 JWKS + HS256) + RBAC + ABAC | P0 | TESTED | T-03 | `backend/auth/*` | HS256, ES256, expired JWT, cross-borrower & cross-institution tests pass |
| T-05 | Workflow state machine, maker-checker, negotiation, escrow, Trust Passport | P0 | TESTED | T-03, T-04 | `backend/workflows/*`, `backend/services/*`, `backend/api/loans.py` | Maker!=checker, share<=100%, Trust Passport & tamper detection pass |
| T-06 | Transactional outbox, pub/sub, `SKIP LOCKED` queues, DLQ, worker | P1 | TESTED | T-03 | `backend/events/*`, `backend/worker.py` | Tested locally AND live worker cycle (`WORKER_PROCESSED=3`) on Supabase |
| T-07 | P2 & P3 integration adapters | P0 | TESTED | T-01 | `backend/integrations/*` | Unconfigured raises 503; test-only DI mocks pass happy path |
| T-08 | Full FastAPI endpoints + correlation IDs + structured logging | P0 | TESTED | T-02..T-07 | `backend/api/*`, `backend/main.py` | All routes wired, `/health`, `/ready`, `/ml/health` verified |
| T-09 | Railway & Docker deployment config | P0 | BLOCKED | T-08 | `railway.toml`, `Procfile`, `deployment/*` | Configs complete; live build/deploy blocked on missing `docker`/`railway` CLI & token |
| T-10 | Comprehensive pytest suite & `docs/api-contracts/` | P0 | TESTED | T-08 | `tests/*`, `docs/api-contracts/*` | 7/7 pytest tests + live Supabase smoke test pass |
