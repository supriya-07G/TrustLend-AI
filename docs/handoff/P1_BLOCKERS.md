# P1 Blockers

## BLK-001: Railway & Docker CLIs / Tokens Unavailable Locally
- **Exact Problem**: Neither `railway` CLI / `RAILWAY_TOKEN` nor `docker` CLI is installed locally.
- **Available Workaround**: Deploy directly in Railway Dashboard from GitHub repo `supriya-07G/TrustLend-AI` (Web + Worker services) using `railway.toml` / `Procfile`.

## BLK-002: Optional xAI Grok API Key
- **Exact Problem**: `GROK_API_KEY` is blank in `.env`, so P2's `document_ai` runs its transparent local PyMuPDF/OCR grounded fallback (`REVIEW_REQUIRED` / `MISMATCH` / `INCOMPLETE`) without failing.
- **Available Workaround**: Add a valid `GROK_API_KEY` to `.env` to enable live Grok LLM extraction.
