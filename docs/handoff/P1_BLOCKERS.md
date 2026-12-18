# P1 Blockers

## BLK-001: Railway & Docker CLIs / Tokens Unavailable Locally
- **Exact Problem**: Neither `railway` CLI / `RAILWAY_TOKEN` nor `docker` CLI is installed in the local Windows environment.
- **Evidence**: `Get-Command docker` and `Get-Command railway` returned no executable.
- **Work Attempted**: Verified CLI availability; completed `railway.toml`, `Procfile`, `deployment/Dockerfile`, `deployment/docker-compose.yml`, and `.dockerignore`.
- **Available Workaround**: Deploy directly from GitHub repo `supriya-07G/TrustLend-AI` (`feature/p1-backend-ml-deployment` or merged `main`) inside the Railway dashboard using `railway.toml` / `Procfile`.
- **Required Human Action**: Log into Railway, create Web + Worker services linked to the repo, copy `.env` variables, and verify live `/ready` and worker logs.

## BLK-002: P2 & P3 Live Services Not Yet Merged
- **Exact Problem**: P2 (`feature/p2-genai-documents`) and P3 (`feature/p3-ui-blockchain-trust`) modules are developed in parallel branches.
- **Evidence**: `backend/document_ai/`, `backend/chain/`, `backend/storage/`, `backend/identity_proof/`, `frontend/`, `blockchain/` currently contain `.gitkeep` only.
- **Workaround**: Integration adapters in `backend/integrations/adapters.py` raise `503` (`TECHNICAL_HOLD`) when unconfigured and use explicit test-only DI mocks in pytest.
- **Required Human / Team Action**: Merge P2 & P3 PRs into `develop` and wire `get_p2_adapter`, `get_p3_storage_adapter`, and `get_p3_blockchain_adapter`.
