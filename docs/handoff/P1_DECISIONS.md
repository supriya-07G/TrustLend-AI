# P1 Architectural Decisions

## DEC-001: No AWS Services — PostgreSQL-Backed Event-Driven Architecture
- **Decision**: Implement SNS/SQS-inspired pub/sub and durable queues using PostgreSQL (`event_outbox`, `job_queue`, `processed_events`) with `FOR UPDATE SKIP LOCKED` rather than AWS SNS/SQS or Redis/RabbitMQ.
- **Reason**: Explicit project mandate to avoid AWS dependencies and extra infrastructure.
- **Affected Components**: `backend/events/bus.py`, `backend/worker.py`, `supabase/migrations/`.

## DEC-002: Portable Native XGBoost Inference Primary, PKL Retained for Reproducibility
- **Decision**: Load `models/borrower/portable_model.json` + `native_model.ubj` and `models/lender/portable_model.json` + `native_model.ubj` via each package's `predict.py` as primary inference, while retaining `.pkl` files in `models/*/` for reproducibility.
- **Reason**: Direct `joblib.load()` on the `.pkl` files fails on Python 3.14 / scikit-learn 1.10.0 / Windows (`XGBoostError: input stream corrupted` because they were pickled on Python 3.13 / scikit-learn 1.6.1 / Linux), whereas `portable_model.json` + `native_model.ubj` executes natively with SHA-256 verification and matches `sample_output.json`.
- **Affected Components**: `backend/ml/registry.py`, `backend/ml/predictor.py`, `models/manifest.json`.

## DEC-003: Numeric(18, 2) / Decimal for Financial Balances
- **Decision**: Store and compute monetary amounts using `Numeric(18, 2)` / `Decimal` (never `float`).
- **Affected Components**: `backend/db/models.py`, `backend/core/schemas.py`, `supabase/migrations/`.

## DEC-004: Dual Supabase JWT Verification (ES256 JWKS + HS256)
- **Decision**: Support both ECC P-256 (`ES256` via `SUPABASE_JWKS_JSON`) and legacy `HS256` (`SUPABASE_JWT_SECRET`) in `backend/auth/dependencies.py`.
- **Reason**: Supabase project `nmeftytqapmavtsxebkk` uses ES256 signing keys alongside legacy HS256 support.

## DEC-005: V3 Portable Serving Bundle + Versioned Registry (`V3` Active / `V2` Rollback)
- **Decision**: Extract `trustlend_borrower_v3.zip` (`XGBoost`, 20 features, `SIHCR-V1`) and `trustlend_lender_v3.zip` (`Logistic Regression`, 19 features, `SIFIR-V1`) into `backend/ml/artifacts/v3/`, archive V2 in `backend/ml/artifacts/v2/`, and serve V3 via checksum-verified `portable_bundle.json` + native `xgboost.ubj` + linear LR + Platt calibrator in pure NumPy/SciPy (`backend/ml/adapters/v3.py`), while pinning exact V3 dependencies (`scikit-learn==1.6.1`, `numpy==2.1.3`, `pandas==2.3.3`, `lightgbm==4.6.0`, `xgboost==3.4.1`, `joblib==1.6.0`) in `requirements.txt` for Python 3.12 containers.
- **Reason**: Direct `joblib.load()` on `model_bundle.pkl` triggers `XGBoostError: input stream corrupted` on Python 3.14 and `SimpleImputer._fill_dtype` / `LogisticRegression.alpha` version drift on scikit-learn `1.10.0` vs `1.6.1`, whereas `portable_bundle.json` + `xgboost.ubj` reproduces `sample_predictions.json` within `1.21e-10` (borrower) and `0.00e+00` (lender).
- **Affected Components**: `backend/ml/registry.py`, `backend/ml/adapters/v3.py`, `backend/ml/schemas/v3.py`, `backend/ml/services/feature_engineering.py`, `requirements.txt`, `Dockerfile`.
