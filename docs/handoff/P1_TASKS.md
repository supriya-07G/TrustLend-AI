# P1 Task Checklist

| ID | Description | Priority | Status | Dependencies | Relevant Files | Acceptance Criteria |
|---|---|---|---|---|---|---|
| T-01 | Repo audit, branch setup, persistent handoff docs | P0 | TESTED | None | `AGENTS.md`, `docs/handoff/*` | Branch active, all 7 handoff files created |
| T-02 | Missing-model-safe dual ML registry & loader | P0 | TESTED | T-01 | `backend/ml/*`, `models/manifest.json` | Starts without `.pkl`, reports `NOT_AVAILABLE`, blocks disbursement, no fake scores |
| T-03 | Full DB schema (`Numeric(18,2)`) + Supabase SQL migrations & RLS | P0 | IMPLEMENTED | T-01 | `backend/db/*`, `supabase/migrations/*` | SQLAlchemy tested locally; Supabase SQL migrations ready for live DB |
| T-04 | Supabase JWT Auth + RBAC + ABAC + institution & credit-share auth | P0 | TESTED | T-03 | `backend/auth/*` | HS256 JWT, 4 roles, cross-borrower & cross-institution checks pass |
| T-05 | Workflow state machine, maker-checker, negotiation, escrow/repayment | P0 | TESTED | T-03, T-04 | `backend/workflows/*`, `backend/services/*` | Maker!=checker, share<=100%, disbursement gates & repayments pass |
| T-06 | Transactional outbox, SNS/SQS-inspired pub/sub, durable queues, worker | P1 | TESTED | T-03 | `backend/events/*`, `backend/worker.py` | Outbox dispatch, idempotent deduplication, DLQ & replay pass |
| T-07 | P2 & P3 integration adapters | P0 | TESTED | T-01 | `backend/integrations/*` | Unconfigured raises 503; test-only DI mocks pass happy path |
| T-08 | Full FastAPI endpoints + correlation IDs + structured logging | P0 | TESTED | T-02..T-07 | `backend/api/*`, `backend/main.py` | All routes wired, `/health`, `/ready`, `/ml/health` verified |
| T-09 | Railway & Docker deployment config | P0 | IMPLEMENTED | T-08 | `railway.toml`, `Procfile`, `deployment/*` | Configs ready; live Railway deploy blocked on `RAILWAY_TOKEN` |
| T-10 | Comprehensive pytest suite & `docs/api-contracts/` | P0 | TESTED | T-08 | `tests/*`, `docs/api-contracts/*` | 6/6 pytest tests pass; P2/P3 integration guide published |
