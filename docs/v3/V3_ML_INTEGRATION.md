# TrustLend AI — V3 Machine Learning Integration Architecture

## 1. Overview
TrustLend AI V3 integrates two independent, synthetic-Indian-data-trained financial risk engines into the existing FastAPI + React + Hardhat EVM + Helia IPFS + Supabase backend without disturbing the lending lifecycle, maker-checker governance, escrow release gates, or P2 Document AI pipeline.

| Engine | Selected Champion | Training Dataset | Features | Model Version | Prediction Target & Horizon |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **Borrower Risk** | **XGBoost** | `SIHCR-V1` (Synthetic Indian Household Credit Risk) | 20 | `V3` | Simulated `>= 90` DPD within 12 months |
| **Lender Institutional Risk** | **Logistic Regression** | `SIFIR-V1` (Synthetic Indian Financial Institution Risk) | 19 | `V3` | Simulated financial distress within 4 quarters |

## 2. Why Different Algorithms Were Selected (And Not Ensembled)
- Three candidate algorithms (`XGBoost`, `LightGBM`, `Logistic Regression`) were trained and evaluated independently on each dataset. They are **not** combined into an ensemble at serving time.
- **Borrower (`SIHCR-V1`):** Tree-based non-linear interactions between FOIR, disposable income margins, emergency savings cover, and bureau delinquency ratios produced top discrimination with **XGBoost** (Validation AUC `0.9839`, Test AUC `0.9871`, Test Avg Precision `0.7360`, Test Recall `0.7400`, Stress-test AUC `0.9678`).
- **Lender (`SIFIR-V1`):** Institutional distress occurs in ~1% of synthetic bank-quarters. Smooth linear separation on solvency, liquidity, and profitability ratios gave **Logistic Regression** the highest out-of-sample generalization over tree models (Validation AUC `0.7941`, Test AUC `0.8477`, Test Avg Precision `0.1533`, Test Recall `0.7727`, Test Precision `0.0255`, Stress-test AUC `0.6309`). Because precision is low and stress discrimination drops under severe regime shift, Lender V3 outputs are strictly **advisory only**.

## 3. Why Models Were Retrained Instead of Direct Fine-Tuning
1. **Currency & Monetary Unit Incompatibility:** Historical V2 used Home Credit native units and FDIC thousands of USD, whereas `SIHCR-V1` (`INR`) and `SIFIR-V1` (`INR Lakhs`) use Indian financial scales and dimensionless financial ratios (`total_foir`, `net_disposable_margin_ratio`, `crar_pct`, `gnpa_pct`).
2. **Non-Equivalent Targets:** Home Credit default and US FDIC bank closure definitions differ semantically from simulated Indian 90+ DPD and 4-quarter PCA-like capital/liquidity distress events.

## 4. Verified Runtime Loading & Dependency Compatibility
- V3 training artifacts specify `numpy==2.1.3`, `pandas==2.3.3`, `scikit-learn==1.6.1`, `lightgbm==4.6.0`, `xgboost==3.4.1`, `joblib==1.6.0` (pinned for Python <3.14 / `python:3.12-slim` Docker runtime).
- During Python 3.14 verification, `XGBClassifier.__setstate__` inside raw `model_bundle.pkl` raised `XGBoostError: input stream corrupted` while native `xgboost.ubj` loaded cleanly, and `SimpleImputer` / `LogisticRegression` pickled under `scikit-learn==1.6.1` hit version drift on `1.10.0`.
- Therefore, `backend/ml/adapters/v3.py` executes verified preprocessing parameters (`imputer_medians`, `scaler_mean`, `scaler_scale`), native `xgboost.ubj` Booster (Borrower), linear coefficients (Lender), and fitted Platt `LogisticRegression(C=1e6)` logit calibration in pure NumPy/SciPy + `xgboost.Booster` via `portable_bundle.json`, sealed by SHA-256 checksums against `manifest.json` and cross-checked at `< 1e-9` parity against `sample_predictions.json`.
