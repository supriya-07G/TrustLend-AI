# P1 Integration Status

| Component | Status | Notes |
|---|---|---|
| Supabase PostgreSQL | Real Integration Connected | Project `trustlend-ai` (`nmeftytqapmavtsxebkk`, `ap-south-1`) `ACTIVE_HEALTHY`; awaiting `DATABASE_URL` password in `.env` for FastAPI/worker |
| Supabase Auth (JWT) | Mock Tested | ES256 JWKS + HS256 JWT verification tested in pytest; `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_JWKS_JSON`, and `SUPABASE_JWT_SECRET` configured in `.env` |
| Database Migrations & RLS | Real Integration Tested | 3 migrations (`initial_schema`, `rls_policies`, `indexes_and_rls_polish`) applied; 16 tables with RLS enabled; 0 security lints |
| Borrower ML Model | Adapter Implemented | Missing-model-safe loader tested (`NOT_AVAILABLE` / `WAITING_FOR_MODEL`); awaiting `.pkl` |
| Lender ML Model | Adapter Implemented | Missing-model-safe loader tested (`NOT_AVAILABLE`); awaiting `.pkl` |
| P2 Document Intelligence | Mock Tested | `DocumentIntelligenceAdapter` + test-only DI mock tested; awaiting P2 branch |
| P3 Blockchain / Escrow | Mock Tested | `BlockchainAdapter` + test-only DI mock tested; awaiting P3 branch |
| P3 Digital Identity | Interface Defined | `IdentityAdapter` defined; awaiting P3 branch |
| P3 IPFS Storage | Mock Tested | `StorageAdapter` + test-only DI mock tested; awaiting P3 branch |
| Persistent Queues & Outbox | Mock Tested | Outbox, fan-out, idempotency, DLQ & replay tested locally |
| Background Worker | Adapter Implemented | `backend/worker.py` implemented; ready for `python -m backend.worker` |
| Railway Deployment | Interface Defined | `railway.toml` & `Procfile` ready; blocked on `RAILWAY_TOKEN` |
| Docker | Adapter Implemented | Non-root `deployment/Dockerfile` & `docker-compose.yml` (web + worker) ready |
