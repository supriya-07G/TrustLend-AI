# V3 to V2 Controlled Rollback Guide

Rollback restores the **entire V2 stack** (artifact path + V2 input schemas + V2 preprocessing + V2 predict.py). Never feed V3 engineered ratios into V2 or V2 Home Credit/FDIC features into V3.

## Rollback Steps
1. Set environment variables (Railway Variables UI or `.env`):
   ```env
   BORROWER_MODEL_VERSION=V2
   LENDER_MODEL_VERSION=V2
   BORROWER_MODEL_PATH=backend/ml/artifacts/v2/borrower/portable_model.json
   LENDER_MODEL_PATH=backend/ml/artifacts/v2/lender/portable_model.json
   MODEL_MANIFEST_PATH=backend/ml/artifacts/manifest.json
   ```
   *(You may rollback a single engine independently, e.g., `LENDER_MODEL_VERSION=V2`, while keeping the other on `V3`, because `ProductionModelInferenceAdapter` inspects each loaded entry's version independently.)*
2. Restart the FastAPI service and background worker so `DualModelRegistry.initialize()` verifies V2 SHA-256 checksums and swaps adapters cleanly.
3. Verify `GET /ready` and `GET /ml/health` report `"model_version": "2.0"` for rolled-back engines.
4. Historical `risk_assessments` database rows retain their original `model_version` (`"V3"` or `"2.0"`), `artifact_checksum`, and `output_snapshot` without mutation.
