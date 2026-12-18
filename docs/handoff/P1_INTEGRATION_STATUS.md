# P1 Integration Status

| Component | Status | Notes |
|---|---|---|
| Supabase PostgreSQL | Real Integration Tested | Live `trustlend-ai` (`nmeftytqapmavtsxebkk`, `ap-south-1`) verified via `/ready`, loan CRUD, risk persistence, and worker cycle |
| Supabase Auth (JWT) | Mock Tested | ES256 JWKS + HS256 JWT verification tested in pytest; live keys configured in `.env` |
| Database Migrations & RLS | Real Integration Tested | 3 migrations applied; 16 tables with RLS; 0 security lints |
| Borrower ML Model (V2) | Real Integration Tested | `models/borrower/portable_model.json` + `native_model.ubj` loaded, SHA-256 verified, tested in API + Trust Passport |
| Lender ML Model (V2) | Real Integration Tested | `models/lender/portable_model.json` + `native_model.ubj` loaded, SHA-256 verified, tested as advisory-only |
| P2 Document Intelligence | Mock Tested | `DocumentIntelligenceAdapter` + test-only DI mock tested; awaiting P2 branch |
| P3 Blockchain / Escrow | Mock Tested | `BlockchainAdapter` + test-only DI mock tested; awaiting P3 branch |
| P3 Digital Identity | Interface Defined | `IdentityAdapter` defined; awaiting P3 branch |
| P3 IPFS Storage | Mock Tested | `StorageAdapter` + test-only DI mock tested; awaiting P3 branch |
| Persistent Queues & Outbox | Real Integration Tested | Tested in pytest AND live Supabase `process_single_cycle` (`WORKER_PROCESSED=3`) |
| Background Worker | Real Integration Tested | `backend/worker.py` `process_single_cycle` verified against live Supabase Postgres |
| Railway Deployment | Interface Defined | `railway.toml` & `Procfile` ready; blocked on `railway` CLI / `RAILWAY_TOKEN` |
| Docker | Adapter Implemented | Non-root `deployment/Dockerfile` & `docker-compose.yml` ready; blocked locally on missing `docker` CLI |
