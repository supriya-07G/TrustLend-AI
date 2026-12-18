# V3 Versioned Model Registry & Artifact Inventory

## Directory Structure
- `backend/ml/artifacts/v2/{borrower,lender}/` — Archived V2 Home Credit & FDIC bundles (preserved intact for rollback; never modified or deleted).
- `backend/ml/artifacts/v3/{borrower,lender}/` — Extracted V3 packages (16 original files per engine + verified `portable_bundle.json`).
- `backend/ml/artifacts/manifest.json` — Unified SHA-256 registry sealing every V2 and V3 artifact file.

## Registered Champions & Verified Artifacts

| Engine | Version | Champion | Artifact Entry Point | SHA-256 (first 16 hex) | Original Bundle SHA-256 (first 16 hex) | Native Binary SHA-256 |
| :--- | :---: | :--- | :--- | :---: | :---: | :---: |
| **Borrower** | `V3` | `XGBoost` | `backend/ml/artifacts/v3/borrower/portable_bundle.json` | Verified in `manifest.json` | `71185006b32c6faf...` (`model_bundle.pkl`) | `b1700e5170ed4be4...` (`xgboost.ubj`) |
| **Lender** | `V3` | `Logistic Regression` | `backend/ml/artifacts/v3/lender/portable_bundle.json` | Verified in `manifest.json` | `37b63cb65331a937...` (`model_bundle.pkl`) | `0c824e3d784932ce...` (`xgboost.ubj` companion) |

## Integrity & Startup Gates (`backend/ml/registry.py`)
1. Reads `manifest.json` once on application startup (`lifespan`).
2. Computes live SHA-256 on active artifact AND every companion file listed in `files_sha256` (`model_bundle.pkl`, `xgboost.ubj`, `metrics.csv`, `input_schema.json`, `sample_predictions.json`).
3. Verifies exact feature list ordering against `BORROWER_V3_FEATURES` (20) and `LENDER_V3_FEATURES` (19).
4. Runs startup smoke parity against `sample_predictions.json[0]` (`reference_parity_verified = True`).
5. Any checksum mismatch sets status `INVALID_CHECKSUM`, marks `/ready` degraded (`ready: false`, `ml_status: "DEGRADED"`), and blocks genuine assessments cleanly without falling back to random scores or V2 substitution.
6. User uploads cannot introduce or load `.pkl` files; models are immutable build artifacts.
