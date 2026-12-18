#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
if [[ -z "${TRUSTLEND_API_URL:-}" ]]; then
  export TRUSTLEND_API_URL=http://127.0.0.1:8018
  ALLOW_DEMO_TOKENS=false DATABASE_URL=sqlite:///./codespaces.db nohup .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8018 > /tmp/trustlend-api.log 2>&1 < /dev/null &
fi
cd frontend
if [[ -n "${CODESPACE_NAME:-}" ]]; then
  export __VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS="${CODESPACE_NAME}-5173.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
fi
nohup npm run dev -- --host 0.0.0.0 --port 5173 --strictPort > /tmp/trustlend-vite.log 2>&1 < /dev/null &
