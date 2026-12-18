#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../frontend"
if [[ -n "${CODESPACE_NAME:-}" ]]; then
  export __VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS="${CODESPACE_NAME}-5173.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
fi
nohup npm run dev -- --host 0.0.0.0 --port 5173 --strictPort > /tmp/trustlend-vite.log 2>&1 < /dev/null &
