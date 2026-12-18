# V3 ML API Response Contract

Applies to:
- `POST /api/ml/borrower/predict?loan_id=...` (Roles: `lender`, `admin`)
- `POST /api/ml/lender/predict?institution_id=...` (Roles: `auditor`, `admin`)
- `POST /api/loans/{loan_id}/risk-assessment` (Roles: `borrower`, `lender`, `admin`)
- `POST /api/loans/{loan_id}/lender-risk-assessment` (Roles: `lender`, `auditor`, `admin`)

## Response Schema Fields
```json
{
  "assessment_id": "asmt_...",
  "assessment_type": "borrower",
  "loan_id": "loan_...",
  "risk_category": "LOW",
  "risk_score": 0.159132885412795,
  "risk_probability": 0.159132885412795,
  "risk_score_pct": 15.9133,
  "model_name": "XGBoost",
  "model_version": "V3",
  "training_dataset": "SIHCR-V1",
  "training_data_type": "synthetic_indian",
  "prediction_target": "Simulated >=90 DPD within 12 months",
  "prediction_horizon": "12 months",
  "review_threshold": 0.279637872769304,
  "review_flag": false,
  "human_review_required": true,
  "calibrated": true,
  "explanation_method": "baseline_replacement_sensitivity",
  "top_factors": [
    {
      "feature": "net_disposable_margin_ratio",
      "importance_or_contribution": 0.15067799,
      "delta_probability": 0.150677992326,
      "direction": "increases_risk"
    }
  ],
  "explanation": "Simulated 12-month >=90 DPD probability: 15.91% (LOW)...",
  "artifact_checksum": "sha256...",
  "assessment_timestamp": "2026-12-18T...",
  "disclaimer": "Synthetic simulation only; not validated for real Indian lending.",
  "is_genuine": true
}
```

## Threshold Boundaries
- **Borrower (`XGBoost`, V3):** `review_threshold = medium = 0.279637872769304`, `high = 0.559275745538608`.
- **Lender (`Logistic Regression`, V3):** `review_threshold = medium = 0.006046620294048134`, `high = 0.012093240588096268`.
- Classification rule: `< medium -> LOW`, `[medium, high) -> MEDIUM`, `>= high -> HIGH`; `review_flag = (risk_probability >= review_threshold)`. Every prediction sets `human_review_required = true`.
