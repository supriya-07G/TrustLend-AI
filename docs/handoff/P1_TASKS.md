# P1 Task Checklist

| ID | Description | Priority | Status | Dependencies | Relevant Files | Acceptance Criteria |
|---|---|---|---|---|---|---|
| T-01 | Repo audit, branch sync with P3 `origin/main`, handoff docs | P0 | TESTED | None | `AGENTS.md`, `docs/handoff/*` | Merged `origin/main`, all 7 handoff files updated |
| T-02 | Dual V2 ML integration (Borrower + Lender native XGBoost + checksums) | P0 | TESTED | T-01 | `backend/ml/*`, `models/manifest.json` | `/ml/health` `READY`; matches `sample_output.json`; missing/tamper tests pass |
| T-03 | Live Supabase Postgres + 3 SQL migrations + RLS | P0 | TESTED | T-01 | `backend/db/*`, `supabase/migrations/*` | Applied to `nmeftytqapmavtsxebkk`, 0 security lints, live `/ready` & CRUD pass |
| T-04 | Supabase JWT (ES256/HS256) + P3 Ed25519 Identity + RBAC/ABAC | P0 | TESTED | T-03 | `backend/auth/*`, `backend/identity_proof/*` | JWT + Ed25519 + tamper 401 + cross-user/institution 403 pass |
| T-05 | Workflow state machine, maker-checker, negotiation, escrow, Trust Passport | P0 | TESTED | T-03, T-04 | `backend/workflows/*`, `backend/services/*`, `backend/api/loans.py` | Maker!=checker, share<=100%, Trust Passport, UI routes & tamper detection pass |
| T-06 | Transactional outbox, pub/sub, `SKIP LOCKED` queues, DLQ, worker | P1 | TESTED | T-03 | `backend/events/*`, `backend/worker.py` | Tested locally AND live worker cycle (`WORKER_PROCESSED=3`) on Supabase |
| T-07 | P3 Hardhat Blockchain + Helia UnixFS IPFS integration | P0 | TESTED | T-01 | `backend/integrations/adapters.py`, `blockchain/*`, `backend/storage/*` | Contract tests + full API->Hardhat E2E + Helia upload/retrieve pass |
| T-08 | P2 GenAI Document Intelligence adapter | P0 | BLOCKED | P2 branch | `backend/integrations/adapters.py` | Interface defined & mock tested; awaiting P2 implementation |
| T-09 | P3 Frontend build & API compatibility | P0 | TESTED | T-05, T-07 | `frontend/*`, `backend/api/loans.py` | `tsc --noEmit && vite build` pass; UI routes aligned |
| T-10 | Railway & Docker deployment | P0 | BLOCKED | T-09 | `railway.toml`, `Procfile`, `deployment/*` | Configs complete; live deploy blocked on `railway`/`docker` CLI & token |
