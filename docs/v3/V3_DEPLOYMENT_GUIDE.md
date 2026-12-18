# V3 Docker & Railway Deployment Guide

## 1. Environment Variables
Set in Railway Variables (non-secret runtime defaults are already baked into [`Dockerfile`](../../Dockerfile)):
- `BORROWER_MODEL_VERSION=V3`
- `LENDER_MODEL_VERSION=V3`
- `BORROWER_MODEL_PATH=backend/ml/artifacts/v3/borrower/portable_bundle.json`
- `LENDER_MODEL_PATH=backend/ml/artifacts/v3/lender/portable_bundle.json`
- `MODEL_MANIFEST_PATH=backend/ml/artifacts/manifest.json`
- Preserve existing Supabase (`DATABASE_URL`, `SUPABASE_*`), Resend 2FA (`EMAIL_PROVIDER=resend`, `EMAIL_API_KEY`, `EMAIL_FROM`, `OTP_DELIVERY_OVERRIDE`), Hardhat EVM, and IPFS variables.

## 2. Dependency Strategy (`requirements.txt`)
- Container base image is `python:3.12-slim` (`Dockerfile`), which installs exact V3 pinned packages: `numpy==2.1.3`, `pandas==2.3.3`, `scikit-learn==1.6.1`, `lightgbm==4.6.0`, `xgboost==3.4.1`, `joblib==1.6.0`.
- Python `>=3.14` local development uses compatible wheels while executing the checksum-verified pure NumPy/SciPy + `xgboost.ubj` `portable_bundle.json` adapter cleanly.

## 3. Supabase Database Migration
Apply [`supabase/migrations/005_v3_risk_assessments.sql`](../../supabase/migrations/005_v3_risk_assessments.sql) (additive `ALTER TABLE risk_assessments ADD COLUMN IF NOT EXISTS ...`). Local SQLite runs the equivalent upgrade automatically via `ensure_schema_upgrades()` in `backend/db/database.py`.

## 4. Docker Build & Parity Verification
```bash
docker build -t trustlend-v3 .
docker run --rm trustlend-v3 python -m pytest backend/ml/tests/test_v3_models.py -v
```
*(Or copy `tests/` into an evaluation build since `.dockerignore` excludes `tests/` from production runtime images.)*
