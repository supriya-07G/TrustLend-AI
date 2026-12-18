# V3 Evaluator Guide

1. **Synthetic-Only Disclosure:** Both V3 models (`XGBoost` on `SIHCR-V1`; `Logistic Regression` on `SIFIR-V1`) predict **simulated outcomes** under synthetic Indian benchmarks. Neither is validated against real CIBIL records or real Indian bank failures.
2. **Independent Champions (No Ensemble):** Inspect `AI Model Lab` (`/model-lab` in UI or `GET /ml/borrower/metrics`, `GET /ml/lender/metrics`) to view all 3 candidates (`XGBoost`, `LightGBM`, `Logistic Regression`) across validation leaderboard, held-out test, and independent stress-test splits, alongside actual training plots (`ROC.png`, `Precision–recall.png`, `Calibration.png`).
3. **Human-in-the-Loop Lending:** Verify in `/loans/{id}` tabs (`AI risk` -> `Documents` -> `Review & decision` -> `Terms & maker-checker` -> `Escrow` -> `Audit` -> `Trust passport`) that:
   - Risk assessment requires valid borrower financial inputs and produces baseline-replacement sensitivity factors (not causal proofs or SHAP).
   - Lender advisory risk (`Logistic Regression`, precision ~2.55%) cannot authorize loans or unlock escrow.
   - Maker-checker two-person authorization, borrower offer acceptance, full escrow funding, and zero open disputes remain deterministic prerequisites for smart-contract disbursement.
4. **Tamper-Evident On-Chain Evidence:** Risk assessment metadata (`assessment_id`, `model_name`, `model_version`, `artifact_checksum`, `risk_category`, `risk_score`) is hashed via `Lending.recordStage` (`assess`), keeping raw borrower finances off-chain.
