# P1 Integration Status

| Component | Status | Notes |
|---|---|---|
| Supabase PostgreSQL | Adapter Implemented | SQLAlchemy + SQLite tested locally; `001_initial_schema.sql` ready for live `DATABASE_URL` |
| Supabase Auth (JWT) | Mock Tested | HS256 JWT verification tested in pytest; awaiting live `SUPABASE_JWT_SECRET` |
| Database Migrations & RLS | Adapter Implemented | `001_initial_schema.sql` & `002_rls_policies.sql` created; awaiting live Supabase |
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
