"""Model-backed credit risk inference and feature-importance explanation."""

import json
from pathlib import Path
from typing import Any
import joblib
import numpy as np
import pandas as pd

from backend.core.config import settings
from backend.core.schemas import MLPredictionResponse, RiskCategory, TopFactor

_cached_bundle: dict[str, Any] | None = None


def _load_bundle() -> dict[str, Any]:
    global _cached_bundle
    if _cached_bundle is not None:
        return _cached_bundle

    model_path = Path(settings.model_path)
    features_path = Path(settings.features_path)
    if not model_path.exists() or not features_path.exists():
        raise RuntimeError(
            f"Trained model artifacts not found at {model_path} / {features_path}. "
            "Run `python ml/train.py` first."
        )

    pipeline = joblib.load(model_path)
    meta = json.loads(features_path.read_text(encoding="utf-8"))
    _cached_bundle = {"pipeline": pipeline, "meta": meta}
    return _cached_bundle


def predict_risk(
    loan_id: str,
    requested_amount: float,
    tenure_months: int,
    monthly_income: float,
    repayment_history: dict[str, Any],
) -> MLPredictionResponse:
    """Run trained sklearn pipeline and return calibrated risk category + explanation."""
    bundle = _load_bundle()
    pipeline = bundle["pipeline"]
    meta = bundle["meta"]
    feature_names: list[str] = meta["features"]

    on_time = float(repayment_history.get("on_time_payments", 12))
    late = float(repayment_history.get("late_payments", 0))
    existing_debt = float(repayment_history.get("existing_debt", 0.0))
    credit_months = float(repayment_history.get("credit_history_months", 24))

    total_payments = max(on_time + late, 1.0)
    late_ratio = late / total_payments
    debt_to_income = (existing_debt + (requested_amount / max(tenure_months, 1))) / max(
        monthly_income, 1.0
    )
    loan_to_annual_income = requested_amount / max(monthly_income * 12.0, 1.0)

    row = {
        "requested_amount": requested_amount,
        "tenure_months": float(tenure_months),
        "monthly_income": monthly_income,
        "on_time_payments": on_time,
        "late_payments": late,
        "existing_debt": existing_debt,
        "credit_history_months": credit_months,
        "late_ratio": late_ratio,
        "debt_to_income": debt_to_income,
        "loan_to_annual_income": loan_to_annual_income,
    }
    df = pd.DataFrame([[row[f] for f in feature_names]], columns=feature_names)

    prob_default = float(pipeline.predict_proba(df)[0][1])
    risk_score = round(prob_default * 100.0, 2)

    if prob_default < 0.30:
        category = RiskCategory.LOW
    elif prob_default < 0.65:
        category = RiskCategory.MEDIUM
    else:
        category = RiskCategory.HIGH

    # Extract linear/tree feature contributions
    clf = pipeline.named_steps["classifier"]
    scaler = pipeline.named_steps["scaler"]
    scaled_x = scaler.transform(df)[0]

    if hasattr(clf, "coef_"):
        coefs = clf.coef_[0]
        contributions = scaled_x * coefs
    elif hasattr(clf, "feature_importances_"):
        contributions = clf.feature_importances_ * np.sign(scaled_x)
    else:
        contributions = np.zeros(len(feature_names))

    ranked = sorted(
        zip(feature_names, contributions),
        key=lambda item: abs(item[1]),
        reverse=True,
    )[:4]

    top_factors = [
        TopFactor(
            feature=name,
            importance_or_contribution=round(float(abs(val)), 4),
            direction="increases_risk" if val >= 0 else "decreases_risk",
        )
        for name, val in ranked
    ]

    factor_summary = ", ".join(
        f"{f.feature} ({'↑risk' if f.direction == 'increases_risk' else '↓risk'})"
        for f in top_factors[:3]
    )
    explanation = (
        f"Model {meta['model_name']} ({meta['model_version']}) estimates "
        f"{risk_score:.1f}% default probability ({category.value} risk). "
        f"Top drivers: {factor_summary}."
    )

    return MLPredictionResponse(
        loan_id=loan_id,
        risk_category=category,
        risk_score=risk_score,
        model_name=meta["model_name"],
        model_version=meta["model_version"],
        top_factors=top_factors,
        explanation=explanation,
    )
