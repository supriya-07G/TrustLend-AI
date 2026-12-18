# P1 Integration Status

| Component | Status | Notes |
|---|---|---|
| Supabase PostgreSQL | Real Integration Tested | Live `trustlend-ai` (`nmeftytqapmavtsxebkk`, `ap-south-1`) verified via `/ready`, loan CRUD, risk persistence, and worker cycle |
| Supabase Auth (JWT) | Mock Tested | ES256 JWKS + HS256 JWT verification tested in pytest; live keys configured in `.env` |
| Database Migrations & RLS | Real Integration Tested | 3 migrations applied; 16 tables with RLS; 0 security lints |
| Borrower ML Model (V2) | Real Integration Tested | `models/borrower/portable_model.json` + `native_model.ubj` loaded, SHA-256 verified, tested in API + Hardhat E2E |
| Lender ML Model (V2) | Real Integration Tested | `models/lender/portable_model.json` + `native_model.ubj` loaded, SHA-256 verified, tested as advisory-only |
| P2 Document Intelligence | Mock Tested | `UnconfiguredP2Adapter` raises `503`; `TestOnlyP2Adapter` tested; awaiting P2 branch |
| P3 Blockchain / Escrow | Real Integration Tested | `HardhatLendingBlockchainAdapter` + `Lending.sol` (`31337`) verified end-to-end (`disburse`, `repay`, `reconcile_tx`) |
| P3 Digital Identity | Real Integration Tested | `backend/identity_proof/demo.py` Ed25519 signing/verification wired to `/demo/session/{role}` & `/identity` |
| P3 IPFS Storage | Real Integration Tested | `HeliaUnixFSStorageAdapter` (`@helia/unixfs`) verified for PDF upload, CID, download, and SHA-256 hash check |
| P3 Frontend UI | Adapter Implemented | `tsc --noEmit && vite build` pass; P1 endpoints aligned (`stage`, `balance`, `documents`, `events`, `/accept`, `/fund`) |
| Persistent Queues & Outbox | Real Integration Tested | Tested in pytest AND live Supabase `process_single_cycle` (`WORKER_PROCESSED=3`) |
| Background Worker | Real Integration Tested | `backend/worker.py` verified against live Supabase Postgres |
| Railway Deployment | Interface Defined | `railway.toml` & `Procfile` ready; blocked on `railway` CLI / `RAILWAY_TOKEN` |
| Docker | Adapter Implemented | Non-root `deployment/Dockerfile` & `docker-compose.yml` ready; blocked locally on `docker` CLI |
