# TrustLend frontend

Use Node 22.12+ and run `npm ci`, then `npm run dev`. Run `npm run build` for a production bundle.

With no VITE_API_URL, the browser simulates eight loans in memory. Reload to reset. Verification, funding and identity are simulated. Use sample documents only.

To use the local API on port 8013, set `VITE_API_URL=/api` in .env.local and restart Vite. For a hosted API set VITE_API_URL to its HTTPS base URL without a trailing slash before building. The Vite dev proxy does not run in production. Never put secrets in VITE variables.

For the browser smoke test, install Python Playwright and Chromium and run `python smoke.py` with the dev server on port 5173 in demo mode.
