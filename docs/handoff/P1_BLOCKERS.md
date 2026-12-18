# P1 Blockers

## BLK-001: Railway & Docker CLIs / Tokens Unavailable Locally
- **Exact Problem**: Neither `railway` CLI / `RAILWAY_TOKEN` nor `docker` CLI is installed locally.
- **Work Attempted**: Verified CLI availability; completed `railway.toml`, `Procfile`, `deployment/Dockerfile`, `deployment/docker-compose.yml`, `.dockerignore`.
- **Available Workaround**: Deploy directly in Railway Dashboard from GitHub repo `supriya-07G/TrustLend-AI` (Web + Worker services) using `.env` variables.
- **Required Human Action**: Link repo in Railway, add Web + Worker services, paste Supabase/app env vars, and verify live `/ready` and worker logs.

## BLK-002: P2 GenAI Document Intelligence Not Yet Pushed
- **Exact Problem**: `backend/document_ai/`, `backend/ocr/`, `genai/`, and `sample_documents/` contain only `.gitkeep` across all remote branches.
- **Workaround**: `UnconfiguredP2Adapter` returns `503` without fabricating extraction results; `TestOnlyP2Adapter` exercises the contract in pytest.
- **Required Team Action**: P2 pushes GenAI service and wires `get_p2_adapter` in `backend/api/loans.py`.
