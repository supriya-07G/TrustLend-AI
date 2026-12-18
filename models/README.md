# Model Artifacts Drop-In Procedure

Both models are trained externally (Kaggle) and are **not** included until delivered:
1. `models/borrower/borrower_risk_model.pkl`
2. `models/lender/lender_risk_model.pkl`

## Installation Steps When Artifacts Arrive
1. Place `borrower_risk_model.pkl` in `models/borrower/` and `lender_risk_model.pkl` in `models/lender/`.
2. Compute SHA-256 checksums and update `models/manifest.json` (`sha256`, `model_name`, `model_version`, `input_schema.features`, `metrics`).
3. Verify dependency compatibility against `requirements.txt`.
4. Run standalone reload & inference checks, then `python -m pytest -v`.
5. Confirm `GET /ml/health` reports `READY` for both models.
