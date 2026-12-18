# V3 Automated Test & Parity Evidence

## 1. Test Command & Result Summary
- **Frontend Build:** `cd frontend && npm run build` (`tsc --noEmit && vite build`) -> **PASS** (`2265` modules transformed, `dist/assets/index-B6Q-fv4g.js`, `0` errors).
- **Backend + ML V3 Suite:** `python -m pytest tests/ backend/ml/tests/ -v` -> **60 passed, 0 failed** in `102.84s`:
  - `tests/test_auth.py`: 26 passed (Portal sessions, email 2FA, step-up codes, lockouts, Resend/Brevo/SendGrid payloads, override/validation rules)
  - `tests/test_backend_flow.py`: 9 passed (Health & V3 readiness, V3 & V2 rollback inference, checksum/missing safety, JWT/RBAC, Maker-Checker, Full Happy Path with V3 + P2 + Trust Passport, Outbox/DLQ/Worker, Ed25519 + Helia IPFS, Reverted blockchain + Escrow safety)
  - `tests/test_document_ai.py`: 17 passed (Grok grounded extraction, OCR fallback, mismatch checks)
  - `backend/ml/tests/test_v3_models.py`: 8 passed (V3 registry, Borrower & Lender reference parity, threshold boundaries & INR engineering, NaN/Inf/ratio/accounting rejection, checksum tampering degradation, DB V3 persistence + V2 preservation, V2 controlled rollback)
- **Resend API Live Auth Verification:** Fixed Cloudflare `403 (error 1010)` missing `User-Agent` in `backend/auth/mailer.py` (`GET https://api.resend.com/domains` verified HTTP `200`).

## 2. Verified V3 Reference Prediction Parity (`sample_predictions.json`)

### Borrower V3 (`XGBoost`, `SIHCR-V1`, `portable_bundle.json` + `xgboost.ubj`)
| Sample | Expected Probability | Runtime Output | Abs Diff | Category | Review Flag | Top Factor Parity |
| :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| 0 | `7.648429693286649e-06` | `7.64842915607368e-06` | `5.37e-13` | `LOW` | `False` | All 5 features & signs match `< 1e-6` |
| 1 | `9.477665077992827e-05` | `9.47766487590654e-05` | `2.02e-12` | `LOW` | `False` | All 5 features & signs match `< 1e-6` |
| 2 | `0.15913288529148217` | `0.159132885412795` | `1.21e-10` | `LOW` | `False` | All 5 features & signs match `< 1e-6` |

### Lender V3 (`Logistic Regression`, `SIFIR-V1`, `portable_bundle.json`)
| Sample | Expected Probability | Runtime Output | Abs Diff | Category | Review Flag | Top Factor Parity |
| :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| 0 | `0.000910189366869807` | `0.000910189366869807` | `0.00e+00` | `LOW` | `False` | Exact bit-for-bit match |
| 1 | `0.002812396542936779` | `0.002812396542936779` | `0.00e+00` | `LOW` | `False` | Exact bit-for-bit match |
| 2 | `0.012734626685911972` | `0.012734626685911972` | `0.00e+00` | `HIGH` | `True` | Exact bit-for-bit match |

## 3. Environment & Docker Limitations
- Local verification executed on Python `3.14.0`; `docker` CLI and `railway` CLI are unavailable on this host (`docker build` not executed locally — see `docs/handoff/P1_BLOCKERS.md`). Inside `Dockerfile` (`python:3.12-slim`), `requirements.txt` pins exact V3 versions (`numpy==2.1.3`, `pandas==2.3.3`, `scikit-learn==1.6.1`, `lightgbm==4.6.0`, `xgboost==3.4.1`, `joblib==1.6.0`).
