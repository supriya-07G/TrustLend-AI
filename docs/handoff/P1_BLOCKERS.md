# P1 Blockers

## BLK-001: Railway, Render, and Docker CLIs / Tokens Unavailable Locally
- **Exact Problem**: Neither `docker` CLI, `railway` CLI / `RAILWAY_TOKEN`, nor `render` CLI is installed on this Windows host, so `docker build` parity testing inside `python:3.12-slim` and automated remote redeploys to Railway / Render cannot be executed locally.
- **Workaround**: Push updated `main` branch to GitHub (`supriya-07G/TrustLend-AI`) and deploy via Railway (`railway.toml`) and Render (`render.yaml` Blueprint) dashboards, then run `pytest` parity check inside CI / container build.

## BLK-002: Live Supabase Migration 005 & Hosted Secret Variables
- **Exact Problem**: Additive migration `supabase/migrations/005_v3_risk_assessments.sql` must be applied to the live Supabase PostgreSQL instance (`nmeftytqapmavtsxebkk`) if running with `DATABASE_URL` pointing to Supabase instead of container SQLite; Resend/Grok/Supabase secrets must be pasted directly by the project owner in Railway/Render dashboards.
- **Workaround**: Local SQLite automatically applies additive V3 schema upgrades via `ensure_schema_upgrades()` in `backend/db/database.py`.

## BLK-003: Optional xAI Grok API Key
- **Exact Problem**: When `GROK_API_KEY` is blank, P2 Document AI runs its deterministic PyMuPDF/OCR grounded extraction fallback cleanly without crashing.
