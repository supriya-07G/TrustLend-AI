# P1 Operational Handoff

- **Current Branches Aligned**: `feature/p1-backend-ml-deployment`, `develop`, `main`
- **Current Milestone**: Unified Single-Container Build (UI + API + Auth/2FA/Step-Up + Hardhat EVM + Helia IPFS + Frozen V2 ML + Brand Assets + Render Blueprint `render.yaml`), Verified 59/59 pytest & Frontend Build PASS.
- **Latest Test & Build Evidence**:
  - `cd frontend && npm run build`: `tsc --noEmit && vite build` **PASS** (2265 modules, `dist/index.html`).
  - `python -m pytest -v`: **59 passed, 0 failed** (26 auth/2FA/OTP/step-up + 9 P1/P3 backend/ML/chain/IPFS + 17 P2 document AI + 7 synthetic India dataset tests).
  - Live Supabase Postgres (`nmeftytqapmavtsxebkk`, `ap-south-1`): 4 migrations applied (`001`..`004`), `/ready` verified previously.
- **Deployment Configs**:
  - **Railway**: `railway.toml` (`builder = "DOCKERFILE"`, `dockerfilePath = "Dockerfile"`, `healthcheckPath = "/health"`) + `deployment/start.sh`.
  - **Render**: `render.yaml` (`runtime: docker`, `dockerfilePath: ./Dockerfile`, `branch: main`, `healthCheckPath: /health`).
- **Remaining Blockers**:
  1. **Hosted Railway & Render Dashboards (`BLOCKED` locally)**: `railway` and `render` CLIs / API tokens are not installed on this machine; trigger/verify live deploy from Railway & Render web dashboards connected to `supriya-07G/TrustLend-AI` (`main`).
  2. **Optional Keys**: `EMAIL_PROVIDER`/`EMAIL_API_KEY`/`OTP_DELIVERY_OVERRIDE` and `GROK_API_KEY` must be configured in Railway/Render Variables UI (never committed).
